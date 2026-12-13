"""Find persistent performers and assign IDs using MediaPipe pose detections."""

import argparse
import json
import zipfile
from pathlib import Path
from fractions import Fraction
import numpy as np
import cv2
from scipy.ndimage import gaussian_filter1d, median_filter
from scipy.optimize import linear_sum_assignment
from source import load


def detector(path):
    from ai_edge_litert.interpreter import Interpreter

    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            data = z.read("mediapipe/modules/pose_detection/pose_detection.tflite")
    else:
        data = Path(path).read_bytes()
    net = Interpreter(model_content=data, num_threads=1)
    net.allocate_tensors()
    inp = net.get_input_details()[0]
    outs = {int(np.prod(d["shape"])): d["index"] for d in net.get_output_details()}
    if list(inp["shape"]) != [1, 224, 224, 3] or not {2254, 2254 * 12} <= outs.keys():
        raise ValueError(
            "Expected the float 224x224 MediaPipe pose detector or its wheel"
        )
    centers = np.array(
        [
            [(x + 0.5) * s, (y + 0.5) * s]
            for s, k in [(8, 2), (16, 2), (32, 6)]
            for y in range(224 // s)
            for x in range(224 // s)
            for _ in range(k)
        ]
    )

    def predict(im, center, side):
        sc = 224 / side
        mat = np.column_stack((np.eye(2) * sc, 112 - np.array(center) * sc))
        tile = cv2.warpAffine(im, mat, (224, 224))
        net.set_tensor(
            inp["index"],
            np.ascontiguousarray(tile[None, :, :, ::-1], dtype="f") / 127.5 - 1,
        )
        net.invoke()
        scores = net.get_tensor(outs[2254]).ravel()
        coords = net.get_tensor(outs[2254 * 12]).reshape(-1, 6, 2)
        keep = scores > -0.65
        pts = (coords[keep, 2:] + centers[keep, None, :] - 112) / sc + center
        return np.column_stack(
            (
                pts[:, 0],
                2 * np.linalg.norm(pts[:, 0] - pts[:, 1], axis=1),
                1 / (1 + np.exp(-scores[keep])),
                pts[:, 2],
            )
        )

    return predict


def people(im, predict):
    h, w = im.shape[:2]
    tiles = [((w / 2, h / 2), max(w, h))]
    if w > h * 1.1:
        tiles += [
            ((x, h / 2), h * 1.04)
            for x in np.linspace(h * 0.49, w - h * 0.49, int(np.ceil(w / h * 2)) - 1)
        ]
    cand = np.vstack([predict(im, c, s) for c, s in tiles])
    cand = cand[
        (cand[:, 0] >= 0)
        & (cand[:, 0] < w)
        & (cand[:, 1] >= 0)
        & (cand[:, 1] < h)
        & (cand[:, 2] > max(h * 0.14, 32))
        & (cand[:, 2] < h * 1.7)
    ]
    out = []
    while len(cand):
        best = cand[cand[:, 3].argmax()]
        d = np.linalg.norm(cand[:, :2] - best[:2], axis=1)
        close = (d < 0.12 * np.minimum(cand[:, 2], best[2])) & (
            np.linalg.norm(cand[:, 4:] - best[4:], axis=1) < 0.14 * best[2]
        )
        row = np.average(cand[close], weights=cand[close, 3] ** 3, axis=0)
        row[3] = best[3]
        out.append(row)
        cand = cand[~close]
    return np.asarray(out).reshape(-1, 6)


def select(candidates):
    keep = []
    for d in sorted(np.asarray(candidates), key=lambda a: -a[3]):
        if d[3] < 0.51:
            continue
        if any(np.linalg.norm(d[:2] - v[:2]) < max(d[2], v[2]) * 0.157 for v in keep):
            continue
        keep.append(d)
    return np.asarray(keep).reshape(-1, 6)


def track(rows, rate, count=None):
    # Only complete, confident detections vote for cast size. Reject transient duplicates.
    if len(rows) < 2 or not np.isfinite(rate) or rate <= 0:
        raise ValueError("Use two or more sampled frames and a positive rate")
    obs = {f: select(np.array(r)) for f, r in rows.items()}
    frames = sorted(obs)
    votes = np.array([sum(r[:, 3] >= 0.81) for r in obs.values()])
    if count is None:
        count = int(np.percentile(votes, 65, method="nearest"))
    if not 1 <= count <= 4:
        raise ValueError(
            "Cannot establish a persistent cast of 1 to 4 performers. Inspect the clip and provide anchors."
        )
    choices = [
        i
        for i, f in enumerate(frames)
        if len(obs[f]) >= count and obs[f][count - 1, 3] > 0.68
    ]
    if not choices:
        raise ValueError("No clear frame for all performers. Provide manual anchors.")
    seed = choices[0]
    first = obs[frames[seed]][:count]
    first = first[np.argsort(first[:, 0])]
    tracks = [{frames[seed]: d} for d in first]
    for steps in (range(seed + 1, len(frames)), range(seed - 1, -1, -1)):
        last = np.repeat(frames[seed], count)
        state = first[:, :3].copy()
        v = np.zeros((count, 2))
        for i in steps:
            f = frames[i]
            det = obs[f]
            dt = (f - last) / rate
            predict = state[:, :2] + v * np.clip(dt[:, None], -0.36, 0.36)
            delta = det[None, :, :2] - predict[:, None]
            height = state[:, None, 2]
            distance = np.linalg.norm(delta * [1, 1.18], axis=2) / height
            size = np.abs(np.log(det[None, :, 2] / height))
            cost = distance + 0.24 * size + 0.14 * (1 - det[None, :, 3])
            gate = 0.156 + np.minimum(abs(dt), 0.7) * 0.27
            cost = np.column_stack(
                (cost, np.broadcast_to(gate[:, None], (count, count)))
            )
            for j, k in zip(*linear_sum_assignment(cost)):
                if k >= len(det):
                    continue
                row = det[k]
                tracks[j][f] = row
                speed = (row[:2] - state[j, :2]) / dt[j]
                v[j] = 0.5 * v[j] + 0.5 * speed
                state[j, :2] = row[:2]
                state[j, 2] += 0.23 * (row[2] - state[j, 2])
                last[j] = f
    result = {}
    report = {"seed": frames[seed], "count": count, "tracks": {}}
    step = max(1, np.median(np.diff(frames)))
    for j, t in enumerate(tracks):
        name = chr(65 + j)
        keys = sorted(t)
        a = np.stack(
            [np.interp(frames, keys, [t[f][k] for f in keys]) for k in range(3)], 1
        )
        # The detector's circumscribed diameter includes a margin above and below the body.
        s = max(0.4, rate / step)
        a[:, :2] = gaussian_filter1d(
            a[:, :2], max(0.45, 0.082 * s), axis=0, mode="nearest"
        )
        a[:, 2] = 0.91 * gaussian_filter1d(
            median_filter(a[:, 2], size=2 * round(0.25 * s) + 1, mode="nearest"),
            max(0.8, 0.3 * s),
            mode="nearest",
        )
        a[:, 2] = np.maximum(32, a[:, 2])
        result[name] = [[int(f), *row.round(3).tolist()] for f, row in zip(frames, a)]
        gaps = [
            [x + 1, y - 1]
            for x, y in zip([-1] + keys, keys + [frames[-1] + 1])
            if y - x > 1.5 * step
        ]
        report["tracks"][name] = {
            "hits": len(t),
            "samples": len(frames),
            "missed_intervals": gaps,
        }
    return result, report


def detect(job, model, count=None, stride=None):
    m = load(job)
    rate = float(Fraction(m["rate"]))
    step = stride if stride is not None else max(1, round(rate / 8))
    if step < 1:
        raise ValueError("Stride must be positive")
    predict = detector(model)
    cap = cv2.VideoCapture(str(job / "source.mp4"))
    rows = {}
    try:
        for f in range(m["frames"]):
            if not cap.grab():
                raise ValueError(f"Frame {f} could not be read")
            if f % step == 0 or f == m["frames"] - 1:
                rows[f] = people(cap.retrieve()[1], predict)
    finally:
        cap.release()
    anchors, report = track(rows, rate, count)
    (job / "anchors.auto.json").write_text(json.dumps(anchors))
    (job / "tracking.json").write_text(
        json.dumps(dict(report, source=m["sha256"]), indent=2)
    )
    print(report)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("job", type=Path)
    p.add_argument("--model", type=Path, required=True)
    p.add_argument("--count", type=int)
    p.add_argument("--stride", type=int)
    detect(**vars(p.parse_args()))
