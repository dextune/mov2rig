"""Prepare paired raw/overlay frames for occlusions. Store the exact back-projection for edits."""

import argparse
from fractions import Fraction
import json
from pathlib import Path

import cv2
import numpy as np
from source import load


def groups(log, minimum):
    spans = sorted(
        (a, b, key)
        for key, entries in log.items()
        for a, b in entries
        if b - a + 1 >= minimum
    )
    merged = []
    for a, b, key in spans:
        if merged and a <= merged[-1][1] + 1:
            merged[-1][1] = max(b, merged[-1][1])
            merged[-1][2].append(key)
        else:
            merged.append([a, b, [key]])
    return merged


def run(args):
    j = args.job
    m = load(j)
    gaps = json.loads((j / "gaps.json").read_text())
    with np.load(j / "pose.npz") as keys:
        if str(keys["source"]) != m["sha256"]:
            raise ValueError("Stale capture")
        ids = list(keys["ids"])
        boxes = keys["boxes"]
    if args.min_seconds < 0 or args.limit < 1:
        raise ValueError("Choose a positive limit and nonnegative time")
    fps = float(Fraction(m["rate"]))
    tasks = [
        (who, a, b, ks)
        for who, log in gaps.items()
        for a, b, ks in groups(log, max(1, args.min_seconds * fps))
    ]
    tasks.sort(key=lambda t: t[1] - t[2])
    raw = cv2.VideoCapture(str(j / "source.mp4"))
    overlay = cv2.VideoCapture(str(j / "overlay.mp4"))
    if not raw.isOpened() or not overlay.isOpened():
        raise ValueError("Run overlay.py first")
    result = {}
    args.out.mkdir(parents=True, exist_ok=False)
    size = 300
    for who, a, b, ks in tasks[: args.limit]:
        frames = sorted(
            set([max(0, a - 2), a, (a + b) // 2, b, min(m["frames"] - 1, b + 2)])
        )
        sheet = np.zeros((2 * size + 34, len(frames) * size, 3), "uint8")
        fname = f"{who}_{a}-{b}.jpg"
        record = {"id": who, "missing": sorted(set(map(int, ks))), "columns": []}
        for c, i in enumerate(frames):
            x, y, h = boxes[i, ids.index(who)]
            side = 1.28 * h
            x0 = x - side / 2
            y0 = y - side / 2
            sc = size / side
            M = np.float32([[sc, 0, -x0 * sc], [0, sc, -y0 * sc]])
            for cap, offset in [(raw, 34), (overlay, 34 + size)]:
                cap.set(cv2.CAP_PROP_POS_FRAMES, i)
                ok, im = cap.read()
                if not ok:
                    raise ValueError(f"Cannot read frame {i}")
                sheet[offset : offset + size, c * size : (c + 1) * size] = (
                    cv2.warpAffine(im, M, (size, size))
                )
            caption = f"{who}  #{i}  {i / fps:.2f}s"
            cv2.putText(
                sheet,
                caption,
                (c * size + 8, 24),
                0,
                0.6,
                (60, 190, 245) if a <= i <= b else (212, 225, 234),
                1,
                cv2.LINE_AA,
            )
            record["columns"].append(
                dict(
                    frame=i,
                    source_origin=[float(x0), float(y0)],
                    px_per_tile_pixel=float(1 / sc),
                )
            )
        if not cv2.imwrite(
            str(args.out / fname), sheet, [cv2.IMWRITE_JPEG_QUALITY, 95]
        ):
            raise IOError(fname)
        result[fname] = record
    raw.release()
    overlay.release()
    (args.out / "index.json").write_text(json.dumps(result, indent=2))
    print(
        f"{len(result)} of {len(tasks)} flagged intervals in {args.out}. Check all tracks visually, including those without flags."
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("job", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--min-seconds", type=float, default=0.15)
    p.add_argument("--limit", type=int, default=12)
    run(p.parse_args())
