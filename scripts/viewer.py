"""Build a standalone motion viewer from embedded animated GLBs and optional media."""

import argparse
import base64
import json
import os
import subprocess as sp
import struct
from pathlib import Path
from fractions import Fraction
from source import load, probe

assets = Path(__file__).resolve().parents[1] / "assets"


def encoded(b):
    return base64.b64encode(b).decode("ascii")


def main(args):
    j = args.job
    m = load(j)
    if args.out.exists():
        raise FileExistsError(args.out)
    modules = (args.web / "node_modules").resolve()
    bundle = sp.check_output(
        [
            str(modules / ".bin/esbuild"),
            str(assets / "viewer.js"),
            "--bundle",
            "--platform=browser",
            "--minify",
            "--legal-comments=inline",
        ],
        env=dict(os.environ, NODE_PATH=str(modules)),
    ).decode()
    license = (modules / "three/LICENSE").read_text()
    bundle = "/* " + license + " */\n" + bundle.replace("</script", "<\\/script")
    actors = []
    for i, p in enumerate(args.actors):
        raw = p.read_bytes()
        if raw[:4] != b"glTF" or struct.unpack_from("<I", raw, 8)[0] != len(raw):
            raise ValueError("Provide a valid binary glTF")
        meta = json.loads(raw[20 : 20 + struct.unpack_from("<I", raw, 12)[0]])
        if len(meta.get("animations", [])) != 1:
            raise ValueError("Bake exactly one motion clip into each GLB")
        if any(
            "uri" in item and not item["uri"].startswith("data:")
            for k in ["images", "buffers"]
            for item in meta.get(k, [])
        ):
            raise ValueError("Pack external resources first")
        robo = meta.get("asset", {}).get("generator") == "MOV2RIG"
        index = "ABCD".index(p.stem) if p.stem in list("ABCD") else i
        unit = None
        if args.formation and not robo:
            scales = [
                n["extras"]["mov2rigMeters"]
                for n in meta.get("nodes", [])
                if "mov2rigMeters" in n.get("extras", {})
            ]
            if len(scales) != 1:
                raise ValueError(
                    "Bake this actor with a formation motion before combining it"
                )
            unit = float(scales[0])
        actors.append(
            dict(name=p.stem, b64=encoded(raw), robot=robo, index=index, meters=unit)
        )
    data = dict(
        actors=actors,
        formation=args.formation,
        rate=float(Fraction(m["rate"])),
        n=m["frames"],
        hash=m["sha256"],
    )
    if args.compare:
        video = j / ("source.mp4" if args.compare == "source" else "overlay.mp4")
        v = probe(video)["streams"][0]
        if int(v["nb_frames"]) != m["frames"] or Fraction(
            v["r_frame_rate"]
        ) != Fraction(m["rate"]):
            raise ValueError("Timeline mismatch")
        data.update(mime="video/mp4", media=encoded(video.read_bytes()))
    elif m["audio"] and not args.mute:
        audio = sp.check_output(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-i",
                str(j / "source.mp4"),
                "-vn",
                "-c:a",
                "libmp3lame",
                "-b:a",
                "192k",
                "-f",
                "mp3",
                "pipe:1",
            ]
        )
        data.update(mime="audio/mpeg", media=encoded(audio))
    html = (
        (assets / "viewer.html")
        .read_text()
        .replace("__BUNDLE__", bundle)
        .replace(
            "__PAYLOAD__",
            json.dumps(data, separators=(",", ":")).replace("<", "\\u003c"),
        )
    )
    args.out.write_text(html, encoding="utf8")
    print(args.out, len(html), "bytes")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("job", type=Path)
    p.add_argument("actors", type=Path, nargs="+")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--formation", action="store_true")
    p.add_argument("--web", type=Path, required=True)
    group = p.add_mutually_exclusive_group()
    group.add_argument("--compare", choices=["source", "overlay"])
    group.add_argument("--mute", action="store_true")
    main(p.parse_args())
