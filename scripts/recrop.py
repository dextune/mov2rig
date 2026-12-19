"""Local landmark hypotheses from one camera. No files or model downloads."""

import cv2
import numpy as np
from scipy.ndimage import maximum_filter1d
from capture import spans
from solve import norm


def ambiguity(p, boxes, rate):
    """Look for duplicate arms and transient left/right label swaps.

    A close pair of wrists alone is not evidence of a swap. Keep sustained
    turns and converging hands with two distinct elbows out of this mask.
    """
    h = boxes[:, 2]

    def gap(k):
        return norm(p[:, k, :2] - p[:, k + 1, :2]) / h

    def width(k):
        return (p[:, k, 0] - p[:, k + 1, 0]) / h

    shoulders, hips = width(11), width(23)
    flip = np.zeros(len(p), bool)
    for sign in (-1, 1):
        for a, b in spans((sign * shoulders < 0) & (sign * hips < 0)):
            if a and b + 1 < len(p) and b - a + 1 <= max(2, round(rate * 0.16)):
                outer = [a - 1, b + 1]
                if np.all(sign * (shoulders[outer] + hips[outer]) > 0):
                    flip[a : b + 1] = True
    similar = (
        norm((p[:, 15, :2] - p[:, 13, :2]) - (p[:, 16, :2] - p[:, 14, :2])) / h < 0.07
    )
    twin = (gap(15) < 0.062) & (gap(13) < 0.066) & similar
    twin |= (gap(15) < 0.09) & (gap(13) < 0.105) & flip
    # Opposite arms during a real side view have separated depth estimates.
    apart = (abs(p[:, 13, 2] - p[:, 14, 2]) > 0.25) & (
        abs(p[:, 15, 2] - p[:, 16, 2]) > 0.35
    )
    return twin & ~apart, flip


def retry_mask(p, boxes, rate):
    twin, flip = ambiguity(p, boxes, rate)
    mask = np.zeros(p.shape[:2], bool)
    radius = max(1, round(0.07 * rate))
    mask[:, 13:17] = maximum_filter1d(twin | flip, size=2 * radius + 1)[:, None]
    mask[:, [11, 12, 23, 24]] = flip[:, None]
    return mask


def alternatives(image, boxes, j, predict):
    """Change scale, roll and context, then invert each crop in source pixels."""
    x, y, h = boxes[j]
    others = np.delete(boxes, j, axis=0)
    variants = [
        (0.91, 0, False, False),
        (1.03, 0, True, True),
        (1.07, -12, False, True),
        (0.94, 11, True, False),
        (1.18, 4, False, False),
    ]
    results = []
    for size, angle, mirror, mask in variants:
        scale = 320 / (h * size * 1.24)
        matrix = cv2.getRotationMatrix2D((float(x), float(y)), angle, scale)
        matrix[:, 2] += [160 - x, 160 - y]
        crop = cv2.warpAffine(image, matrix, (320, 320))
        if mask and len(others):
            other = others[np.argmin(norm(others[:, :2] - [x, y]))]
            offset = int(np.clip((other[0] - x) * scale * 0.69, -139, 139))
            if abs(offset) > 24:
                strip = (
                    crop[:, : 160 + offset] if offset < 0 else crop[:, 160 + offset :]
                )
                strip[:] = cv2.addWeighted(strip, 0.17, strip, 0, 85)
        q = predict(crop, [160, 160, 320 / 1.24], mirror).copy()
        q[:, :2] = (q[:, :2] - 160) @ matrix[:, :2] / scale**2 + [x, y]
        center = q[23:25, :2].mean(0)
        distance = norm(center - [x, y])
        if (
            not np.isfinite(q).all()
            or distance > 0.2 * h
            or distance > min(norm(center - boxes[:, :2])) + 0.028 * h
        ):
            q[:] = 0
        results.append(q)
    return np.stack(results)


def consensus(observations, boxes):
    """Robust hip-weighted estimate. Input (..., views, 33, 4), no smoothing in time."""
    v = np.asarray(observations, float)
    h = boxes[..., None, 2]
    offset = norm(v[..., 23:25, :2].mean(-2) - boxes[..., None, :2]) / h
    conf = (
        v[..., 3] * np.exp(-((np.maximum(0, offset - 0.065) / 0.105) ** 2))[..., None]
    )

    def mean(w):
        return (v * w[..., None]).sum(-3) / np.maximum(1e-8, w.sum(-2)[..., None])

    x = mean(conf**1.55)
    for _ in range(3):
        distance = norm(v[..., :2] - x[..., None, :, :2]) / h[..., None]
        x = mean(conf**1.4 / (1 + (distance / 0.048) ** 2))
    x[..., 3] = np.max(conf, axis=-2) * np.minimum(1, (conf.sum(-2) + 1.4) / 2.9)
    return x


def retry(image, boxes, j, predict, pose):
    views = alternatives(image, boxes, j, predict)
    # A single confident outlier cannot displace a plausible observed arm.
    alt = consensus(views, boxes[j])
    h = boxes[j, 2]
    close = norm(views[..., :2] - alt[None, :, :2]) < 0.048 * h
    votes = (close & (views[..., 3] > 0.46)).sum(0)
    trusted = (votes >= 2) & (alt[:, 3] > 0.58)
    delta = norm(alt[:, :2] - pose[:, :2]) / h
    valid = (
        (alt[:, 0] >= 0)
        & (alt[:, 0] < image.shape[1])
        & (alt[:, 1] >= 0)
        & (alt[:, 1] < image.shape[0])
    )
    # A lost arm needs a distinct alternative on both linked joints.
    arms = alt[13:17, :2]
    separated = (
        norm(arms[0] - arms[1]) > 0.085 * h and norm(arms[2] - arms[3]) > 0.09 * h
    )
    ok = (delta < 0.115) & (alt[:, 3] > pose[:, 3] + 0.12)
    if separated:
        for k in (0, 1):
            joints = [13 + k, 15 + k]
            if (
                trusted[joints].all()
                and valid[joints].all()
                and norm(arms[k] - alt[11 + k, :2]) < 0.25 * h
                and norm(arms[2 + k] - arms[k]) < 0.23 * h
            ):
                ok[joints] = True
    return alt, valid & trusted & ok
