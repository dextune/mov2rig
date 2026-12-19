"""Source-timed gesture hypotheses and independent per-event checks. Y is up after projection."""

import numpy as np
from scipy.ndimage import maximum_filter1d
from capture import spans
from solve import norm, unit, dot
from recrop import ambiguity
import stage


def contact_windows(p, boxes, rate):
    """Infer possible contact from approach, separation and forearm geometry.

    A projected overlap is not proof of contact. Retain uncertain intervals for review.
    """
    h = boxes[:, 2]
    gap = norm(p[:, 15, :2] - p[:, 16, :2]) / h
    elbows = norm(p[:, 13, :2] - p[:, 14, :2]) / h
    visible = p[:, 15:17, 3].min(1) > 0.28
    # A profile turn projects opposite hands together at very different depths.
    # Suppress only confident depth separations, keep the crossing for inspection.
    visible &= abs(p[:, 15, 2] - p[:, 16, 2]) < 0.36
    twin, flip = ambiguity(p, boxes, rate)
    window = max(1, round(0.30 * rate))
    contact = np.zeros(len(p), bool)
    width = max(1, round(0.06 * rate))
    for a, b in spans(maximum_filter1d(gap < 0.116, size=2 * width + 1)):
        left, right = max(0, a - window), min(len(p), b + window + 1)
        close = (
            (gap[a : b + 1] < 0.116) & visible[a : b + 1] & ~(twin | flip)[a : b + 1]
        )
        if not close.any() or b - a > rate * 0.60:
            continue
        nearest = gap[a : b + 1][close].min()
        if min(gap[left : a + 1].max(), gap[b:right].max()) < nearest + 0.075:
            continue
        # Keep hands apart during a long occlusion of one sleeve.
        reliable = (elbows[a : b + 1] > 0.068) & close
        if reliable.sum() < max(2, round(0.05 * rate)):
            continue
        indices = np.flatnonzero(reliable) + a
        contact[indices[0] : indices[-1] + 1] = True
    return contact


def contact_masks(path, meta, ids):
    """Optional complete contact intervals by actor, tied to this source and clock."""
    import json
    from pathlib import Path

    if path is None:
        return {}
    doc = json.loads(Path(path).read_text())
    actors = doc.get("contacts")
    if (
        doc.get("source") != meta["sha256"]
        or doc.get("rate") != meta["rate"]
        or not isinstance(actors, dict)
        or set(actors) - set(ids)
    ):
        raise ValueError("Unknown actor or different contact timeline")
    result = {}
    for name, rows in actors.items():
        if not isinstance(rows, list):
            raise ValueError("Expected a list of contact intervals")
        mask = result[name] = np.zeros(meta["frames"], bool)
        for lo, hi in rows:
            if (
                type(lo) is not int
                or type(hi) is not int
                or not 0 <= lo <= hi < len(mask)
                or mask[lo : hi + 1].any()
            ):
                raise ValueError("Invalid or overlapping contact interval")
            mask[lo : hi + 1] = True
    return result


def observations(p, boxes, rate, contacts=None):
    """Collect evidence on the original clock, independently of any proposed motion."""
    h = boxes[:, 2]
    rows = []

    def add(kind, mask, weight, side=None):
        for a, b in spans(mask):
            peak = a + int(np.argmax(weight[a : b + 1]))
            rows.append(dict(kind=kind, start=a, peak=peak, end=b, side=side))

    for k in range(2):
        s, e, w = [p[:, i + k, :2] for i in (11, 13, 15)]
        valid = p[:, np.array([11, 13, 15]) + k, 3].min(1) > 0.5
        height = (p[:, [2, 5], 1].mean(1) - w[:, 1]) / h
        add("lift", valid & (height > 0), height, k)
        straight = dot(unit(e - s), unit(w - e)) > 0.84
        reach = norm(w - s) / h
        add(
            "reach",
            valid
            & straight
            & (reach > 0.235)
            & (abs(w[:, 0] - s[:, 0]) > 0.78 * norm(w - s)),
            reach,
            k,
        )
        foot = (p[:, 28 - k, 1] - p[:, 27 + k, 1]) / h
        add("kick", (p[:, [27, 28], 3].min(1) > 0.32) & (foot > 0.18), foot, k)
    gap = norm(p[:, 15, :2] - p[:, 16, :2]) / h
    add(
        "contact",
        contact_windows(p, boxes, rate) if contacts is None else contacts,
        -gap,
    )
    overlap, swap = ambiguity(p, boxes, rate)
    add("overlap", overlap | swap, -gap)
    if len(p) > 1:
        jump = stage.airborne(p, h, rate)
        add("jump", jump > 0.035, jump)
        turn = abs(np.gradient(stage.heading(p, h, rate)) * rate)
        add("turn", turn > 1.35, turn)
    return sorted(rows, key=lambda e: e["peak"])


def sample_frames(events, n, padding=1):
    """Keep approach, peak, release and immediate neighbors, even on a short beat."""
    frames = {0, n - 1}
    for row in events:
        for field in ("start", "peak", "end"):
            i = row[field]
            frames.update(range(max(i - padding, 0), min(i + padding + 1, n)))
    return sorted(frames)


def assess(keys, events, profile, rate, project=None, source_pose=None):
    """Compare events in the target camera or the front orthographic approximation.

    Report contact separately, in 3D. Never trade a missed gesture for a better mean.
    """
    from scipy.spatial.transform import Rotation

    xy = project if project is not None else lambda v: v[:, :2]
    root = keys["pelvis"][:, :3]
    head = keys["head"]
    eye = xy(head[:, :3] + Rotation.from_quat(head[:, 3:]).apply(profile.eye))[:, 1]

    def pair(key):
        return np.stack([keys[key + s][:, :3] for s in ("1", "-1")], 1)

    def screen(points):
        return np.stack([xy(points[:, k]) for k in range(2)], 1)

    sh, e, w = map(pair, ("arm", "fore", "hand"))
    end = w + profile.tip * unit(w - e)
    margin = norm(end[:, 0] - end[:, 1]) - 2 * profile.pad
    feet = screen(pair("boot"))[:, :, 1]
    target = screen(w)
    height = target[:, :, 1] - eye[:, None]
    n = len(root)
    actual = height > 0
    known = np.zeros_like(actual)
    if source_pose is not None:
        for k in range(2):
            known[:, k] = source_pose[:, np.array([11, 13, 15]) + k, 3].min(1) > 0.5
    wanted = np.zeros((n, 2), bool)
    relative = norm(target - screen(sh)) / profile.length
    flight = feet.min(1) - np.percentile(feet.min(1), 15)
    axes = Rotation.from_quat(keys["chest"][:, 3:]).as_matrix()[:, :, 0]
    turn = (
        abs(np.gradient(np.unwrap(np.arctan2(-axes[:, 2], axes[:, 0]))) * rate)
        if n > 1
        else np.zeros(n)
    )
    checks = []
    for event in events:
        kind, k = event["kind"], event["side"]
        lo, hi = event["start"], event["end"] + 1
        if kind == "lift":
            wanted[lo:hi, k] = True
            score = height[:, k]
        elif kind == "reach":
            score = relative[:, k] - 0.84
        elif kind == "contact":
            score = 0.35 * profile.pad - abs(margin)
        elif kind == "jump":
            score = flight - 0.07 * profile.length
        elif kind == "kick":
            score = feet[:, k] - feet[:, 1 - k] - 0.30 * profile.length
        elif kind == "turn":
            score = turn - 0.95
        else:
            continue
        radius = max(1, round(rate * 0.10))
        a, b = max(0, lo - radius), min(n, hi + radius)
        peak = a + int(np.argmax(score[a:b]))
        matched = bool(score[lo:hi].max() >= 0)
        checks.append(
            dict(
                **event,
                matched=matched,
                offset_ms=(
                    round((peak - event["peak"]) * 1000 / rate, 2)
                    if score[peak] >= 0
                    else None
                )
            )
        )
    return dict(
        projection="custom" if project else "front",
        events=checks,
        lift_frames=int(wanted.any(1).sum()),
        matched_lifts=int((wanted & actual).any(1).sum()),
        extra_lift_frames=(
            int((actual & ~wanted & known).any(1).sum())
            if source_pose is not None
            else None
        ),
        hand_overlap=spans(margin < -0.35 * profile.pad),
        missed=[e for e in checks if not e["matched"]],
    )
