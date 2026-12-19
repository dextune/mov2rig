"""Render source-timed comparison frames before paying for a full movie."""

import argparse
from fractions import Fraction
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import cv2
import numpy as np

from gestures import contact_masks, observations, sample_frames
from source import digest, load, probe
from quality import read_pose


def plan(pose, boxes, ids, rate, kinds=None, contacts=None):
    events = []
    for j, name in enumerate(ids):
        for row in observations(
            pose[:, j], boxes[:, j], rate, (contacts or {}).get(name)
        ):
            if kinds is None or row["kind"] in kinds:
                events.append(dict(id=name, **row))
    return sorted(events, key=lambda e: e["peak"])


def windows(events, n, padding, extra):
    """Merge adjacent intervals. Keep cuts on the original frame grid."""
    ranges = [(e["start"], e["end"]) for e in events] + [(i, i) for i in extra]
    result = []
    for start, end in sorted(ranges):
        a, b = max(0, start - padding), min(n - 1, end + padding)
        if result and a <= result[-1][1] + 1:
            result[-1][1] = max(result[-1][1], b)
        else:
            result.append([a, b])
    return result


def samples(events, n, padding, extra, clips):
    if not clips:
        return sorted(set(sample_frames(events, n, padding)) | set(extra))
    frames = {0, n - 1}
    for a, b in windows(events, n, padding, extra):
        frames.update(range(a, b + 1))
    return sorted(frames)


def encode_window(job, out, m, a, b):
    """Encode a single uninterrupted comparison with the matching source audio."""
    rate = Fraction(m["rate"])
    clip = out / f"{a:06d}-{b:06d}.mp4"
    cmd = [
        "ffmpeg",
        "-nostdin",
        "-loglevel",
        "error",
        "-xerror",
        "-f",
        "image2pipe",
        "-framerate",
        str(rate),
        "-vcodec",
        "mjpeg",
        "-i",
        "pipe:0",
    ]
    if m.get("audio"):
        cmd += [
            "-ss",
            f"{float(a/rate):.9f}",
            "-i",
            str(job / "source.mp4"),
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:a",
            "aac",
        ]
    cmd += [
        "-t",
        f"{float((b-a+1)/rate):.9f}",
        "-map_metadata",
        "-1",
        "-vf",
        "pad=ceil(iw/2)*2:ceil(ih/2)*2,setsar=1",
        "-pix_fmt",
        "yuv420p",
        "-c:v",
        "libx264",
        "-crf",
        "16",
        "-movflags",
        "+faststart",
        str(clip),
    ]
    # Pipe exactly this window. A numbered input pattern may read into the next gap.
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as process:
        with process.stdin:
            for i in range(a, b + 1):
                process.stdin.write((out / f"{i:06d}.jpg").read_bytes())
        if process.wait():
            raise subprocess.CalledProcessError(process.returncode, cmd)
    streams = probe(clip)["streams"]
    video = next(s for s in streams if s["codec_type"] == "video")
    audio = any(s["codec_type"] == "audio" for s in streams)
    if (
        int(video["nb_frames"]) != b - a + 1
        or Fraction(video["avg_frame_rate"]) != rate
        or audio != bool(m.get("audio"))
    ):
        raise ValueError("Preview clock or streams differ from the source")
    return dict(file=clip.name, start=a, end=b, sha256=digest(clip))


def compare(
    job, out, events, render, *, padding=1, extra=(), target="external", clips=False
):
    """render(index) reads the actual character frame as uint8 BGR. Never issue approval."""
    job, out = Path(job), Path(out)
    m = load(job)
    n = m["frames"]
    if padding < 0 or any(not 0 <= i < n for i in extra):
        raise ValueError("Invalid padding or sample")
    for e in events:
        if not 0 <= e["start"] <= e["peak"] <= e["end"] < n:
            raise ValueError("Invalid source event")
    frames = samples(events, n, padding, extra, clips)
    out.mkdir(parents=True, exist_ok=False)
    images = {}
    source = cv2.VideoCapture(str(job / "source.mp4"))

    def fit(image):
        height, width = image.shape[:2]
        return cv2.resize(
            image,
            (max(1, round(width * 360 / height)), 360),
            interpolation=cv2.INTER_AREA,
        )

    try:
        wanted = set(frames)
        for i in range(n):
            if not source.grab():
                raise ValueError("Incomplete source preview")
            if i not in wanted:
                continue
            ok, original = source.retrieve()
            rendered = render(i)
            if (
                not ok
                or not isinstance(rendered, np.ndarray)
                or rendered.ndim != 3
                or rendered.shape[2] != 3
                or rendered.dtype != np.uint8
            ):
                raise ValueError(f"Missing or invalid rendered frame {i}")
            pair = np.hstack([fit(original), fit(rendered)])
            title = np.full((30, pair.shape[1], 3), 29, np.uint8)
            names = sorted(
                {
                    e["id"] + " " + e["kind"]
                    for e in events
                    if e["start"] <= i <= e["end"]
                }
            )
            label = f"{i}   {i/float(Fraction(m['rate'])):.3f} s    " + "    ".join(
                names
            )
            cv2.putText(
                title,
                label,
                (10, 20),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.46,
                (246, 246, 246),
                1,
                cv2.LINE_AA,
            )
            file = out / f"{i:06d}.jpg"
            if not cv2.imwrite(
                str(file), np.vstack([title, pair]), [cv2.IMWRITE_JPEG_QUALITY, 94]
            ):
                raise OSError(file)
            images[file.name] = digest(file)
    finally:
        source.release()
    report = dict(
        source=m["sha256"],
        rate=m["rate"],
        target=target,
        frames=frames,
        events=events,
        images=images,
        status="pending inspection",
    )
    if clips:
        report["clips"] = [
            encode_window(job, out, m, a, b)
            for a, b in windows(events, n, padding, extra)
        ]
    (out / "preview.json").write_text(json.dumps(report, indent=2))
    return report


def proposal_job(job, report, ids, tmp):
    """Stage only the proposed transforms in a temporary native render job."""
    from constraints import BONES, validate
    from motion import check_ids

    check_ids(ids)
    if not report.get("performance"):
        raise ValueError("Expected a performance job")
    tmp.mkdir()
    for file in ("source.mp4", "pose.npz", "take.json"):
        shutil.copyfile(job / file, tmp / file)
    for name in ids:
        detail = report["tracks"][name]
        selected = job / (name + ".npz")
        if digest(selected) != detail["rig_hash"]:
            raise ValueError("Changed selected rig")
        stage = detail["performance"]
        if "skipped" in stage:
            shutil.copyfile(selected, tmp / selected.name)
            continue
        candidate = job / (name + ".performance.npz")
        if digest(candidate) != stage["performance_hash"]:
            raise ValueError("Changed performance proposal")
        with np.load(selected, allow_pickle=False) as data:
            draft = dict(data)
        with np.load(candidate, allow_pickle=False) as data:
            keys = {k: data[k] for k in BONES}
        validate(keys, report["frames"])
        draft.update(keys)
        np.savez_compressed(tmp / selected.name, **draft)
    return tmp


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("job", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    backend = parser.add_mutually_exclusive_group(required=True)
    backend.add_argument("--native", action="store_true")
    backend.add_argument("--viewer", type=Path)
    parser.add_argument(
        "--proposal",
        action="store_true",
        help="Preview the performance proposal on native robots without accepting it",
    )
    parser.add_argument("--chromium")
    parser.add_argument(
        "--kinds",
        nargs="+",
        choices=["contact", "lift", "reach", "jump", "turn", "kick", "overlap"],
    )
    parser.add_argument("--at", type=int, nargs="*", default=[])
    parser.add_argument(
        "--clips",
        action="store_true",
        help="Render full event intervals and write timed MP4 comparisons with source audio when available",
    )
    parser.add_argument("--padding", type=int, default=1)
    args = parser.parse_args()
    if args.proposal and not args.native:
        parser.error("Use --proposal with --native")
    job = args.job
    m = load(job)
    p, b, ids = read_pose(job, m)
    report = (
        json.loads((job / "qa.json").read_text()) if (job / "qa.json").is_file() else {}
    )
    if report and (
        report["source"] != m["sha256"]
        or report.get("pose_hash") != digest(job / "pose.npz")
    ):
        raise ValueError("Stale preview source")
    contacts = None
    if report.get("contact_hash"):
        if report["contact_hash"] != digest(job / "contacts.json"):
            raise ValueError("Stale contacts")
        contacts = contact_masks(job / "contacts.json", m, ids)
    if report.get("performance"):
        if digest(job / "candidate.npz") != report["candidate_hash"]:
            raise ValueError("Stale source events")
        with np.load(job / "candidate.npz", allow_pickle=False) as capture:
            p, b = capture["pose"], capture["boxes"]
    events = plan(p, b, ids, float(Fraction(m["rate"])), args.kinds, contacts)
    if args.padding < 0 or any(not 0 <= i < m["frames"] for i in args.at):
        parser.error("Invalid padding or sample")
    frames = samples(events, m["frames"], args.padding, args.at, args.clips)
    if args.out.exists():
        raise FileExistsError(args.out)
    here = Path(__file__).resolve().parent
    inputs = [job / "pose.npz", job / "source.mp4"]
    if args.viewer:
        inputs.append(args.viewer)
    else:
        from motion import check_ids

        check_ids(ids)
        for name in ids:
            path = job / (name + ".npz")
            if report and report["tracks"][name].get("rig_hash") != digest(path):
                raise ValueError("Changed selected rig")
            inputs.append(path)
    if report:
        inputs.append(job / "qa.json")
        if report.get("contact_hash"):
            inputs.append(job / "contacts.json")
        if args.proposal:
            inputs.extend(
                job / (name + ".performance.npz")
                for name in ids
                if "performance_hash" in report["tracks"][name].get("performance", {})
            )
    hashes = [digest(k) for k in inputs]
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp) / "stage"
        if args.viewer:
            cmd = [
                here / "movie.py",
                job,
                args.viewer,
                "--size",
                "768",
                "480",
                "--preview",
                "--at",
                *frames,
            ]
            if args.chromium:
                cmd += ["--chromium", args.chromium]
            suffix = ".jpg"
        else:
            native_job = (
                proposal_job(job, report, ids, Path(tmp) / "draft")
                if args.proposal
                else job
            )
            cmd = [
                here / "native.py",
                native_job,
                "--width",
                "640",
                "--ss",
                "1",
                "--blink",
                "--samples",
                *frames,
            ]
            suffix = ".png"
        subprocess.run(
            [sys.executable, *map(str, cmd), "--out", str(folder)], check=True
        )
        if hashes != [digest(k) for k in inputs]:
            raise ValueError("Inputs changed during preview")
        compare(
            job,
            args.out,
            events,
            lambda i: cv2.imread(str(folder / (str(i) + suffix))),
            padding=args.padding,
            extra=args.at,
            clips=args.clips,
            target=dict(
                backend="viewer" if args.viewer else "native",
                proposal=args.proposal,
                inputs=hashes,
            ),
        )


if __name__ == "__main__":
    main()
