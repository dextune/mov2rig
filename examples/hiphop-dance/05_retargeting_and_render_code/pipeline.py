#!/usr/bin/env python3
"""
MOV2RIG v2 — Integrated Offline Bundler, Parallel WebGL Renderer & Visual QA Pipeline
Owner: W4 (Render Pipeline & Visual QA Engineer)

CLI:
  python3 pipeline.py --mode test   # Bundle + render [0, 120, 260, 390] + composite QA previews + strict console/pageerror check
  python3 pipeline.py --mode full   # Bundle + 4-worker parallel render (425 frames) + FFmpeg MP4 + 3x3 contact sheet + ffprobe
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

# ---------------------------------------------------------------------------
# Relative Paths (override via environment variables if needed)
# ---------------------------------------------------------------------------
CODE_DIR = Path(__file__).resolve().parent
EXAMPLE_DIR = CODE_DIR.parent
REPO_ROOT = EXAMPLE_DIR.parent.parent
V2_DIR = CODE_DIR
ORIG_CROPPED_MP4 = Path(
    os.environ.get(
        "MOV2RIG_SOURCE_MP4",
        str(EXAMPLE_DIR / "01_videos/commercial_free_hiphop_cropped.mp4"),
    )
)
OUT_MP4 = Path(
    os.environ.get(
        "MOV2RIG_OUT_MP4",
        str(EXAMPLE_DIR / "01_videos/mov2rig_white_leggings_3d_comparison.mp4"),
    )
)

THREE_DIR = Path(
    os.environ.get("MOV2RIG_THREE_DIR", str(REPO_ROOT / "web/node_modules/three"))
)
THREE_CORE_JS = THREE_DIR / "build/three.core.js"
THREE_MODULE_JS = THREE_DIR / "build/three.module.js"
BUFFER_GEO_UTILS_JS = THREE_DIR / "examples/jsm/utils/BufferGeometryUtils.js"
GLTF_LOADER_JS = THREE_DIR / "examples/jsm/loaders/GLTFLoader.js"
MOTION_DATA_JSON = EXAMPLE_DIR / "03_rigging_and_motion/motion_data.json"
MICHELLE_GLB = EXAMPLE_DIR / "04_3d_model/Michelle.glb"

STUDIO_LAYOUT_HTML = CODE_DIR / "studio_layout.html"
RETARGET_MODULE_JS = CODE_DIR / "retarget_module.js"
LOOKDEV_MODULE_JS = CODE_DIR / "lookdev_module.js"
UI_SKELETON_MODULE_JS = CODE_DIR / "ui_skeleton_module.js"
STANDALONE_HTML = CODE_DIR / "bundle_standalone.html"
FRAMES_DIR = CODE_DIR / "rendered_frames"
QA_CONTACT_SHEET = CODE_DIR / "qa_final_3x3.jpg"


def _resolve_chromium_executable() -> Optional[str]:
    env_path = os.environ.get("MOV2RIG_CHROMIUM")
    if env_path:
        return env_path
    if os.path.exists("/usr/bin/chromium"):
        return "/usr/bin/chromium"
    return (
        shutil.which("chromium")
        or shutil.which("chromium-browser")
        or shutil.which("google-chrome")
    )


CHROMIUM_EXECUTABLE = _resolve_chromium_executable()
CHROMIUM_ARGS = [
    "--use-gl=angle",
    "--use-angle=swiftshader",
    "--enable-webgl",
    "--ignore-gpu-blocklist",
    "--no-sandbox",
]

VIEWPORT_WIDTH = 1280
VIEWPORT_HEIGHT = 1080
OVERLAY_WIDTH = 640
OVERLAY_HEIGHT = 720
TEST_FRAMES = [0, 120, 260, 390]
TOTAL_FRAMES = 425
FPS = 25
DEFAULT_WORKERS = 4

BADGE_TEXT = "ORIGINAL · CROPPED"
BADGE_FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]


def _pick_font_path() -> Optional[str]:
    for p in BADGE_FONT_CANDIDATES:
        if os.path.exists(p):
            return p
    return None


def _js_string_literal(text: str) -> str:
    """Serialize Python string to a JSON string safe for inline <script> embedding."""
    s = json.dumps(text)
    # Prevent premature </script> closing inside inline HTML script tags
    return re.sub(r"</script", r"<\\/script", s, flags=re.IGNORECASE)


# ---------------------------------------------------------------------------
# Import Rewrite Helpers (verified against Three.js v0.173.0)
#   three.core.js               -> no imports
#   three.module.js             -> from './three.core.js' (import + re-export)
#   BufferGeometryUtils.js      -> from 'three'
#   GLTFLoader.js               -> from 'three'
#                               -> from '../utils/BufferGeometryUtils.js'
# ---------------------------------------------------------------------------
RE_FROM_THREE_BARE = re.compile(r"""(\bfrom\s*)(['"])three\2""")
RE_FROM_THREE_CORE = re.compile(r"""(\bfrom\s*)(['"])\./three\.core\.js\2""")
RE_FROM_BGU = re.compile(r"""(\bfrom\s*)(['"])(?:\.\./utils/BufferGeometryUtils\.js|three/(?:examples/jsm|addons)/utils/BufferGeometryUtils\.js)\2""")
RE_FROM_GLTF = re.compile(r"""(\bfrom\s*)(['"])(?:[^'"]*GLTFLoader\.js)\2""")
RE_FROM_LOCAL_MOD = {
    "retarget_module.js": re.compile(r"""(\bfrom\s*)(['"])(?:\./)?retarget_module\.js\2"""),
    "lookdev_module.js": re.compile(r"""(\bfrom\s*)(['"])(?:\./)?lookdev_module\.js\2"""),
    "ui_skeleton_module.js": re.compile(r"""(\bfrom\s*)(['"])(?:\./)?ui_skeleton_module\.js\2"""),
}


def rewrite_module_specifiers(
    source: str,
    replacements: Dict[str, str],
) -> str:
    """
    Replace ES module import/export specifiers in JS source using resolved URLs
    (typically Blob URLs during bundling/runtime). Exact quote-bounded regexes
    prevent accidental corruption of 'three/examples/...' or comment text.
    """
    out = source
    if "three_core" in replacements:
        url = replacements["three_core"]
        out = RE_FROM_THREE_CORE.sub(rf"\1'{url}'", out)
    if "three" in replacements:
        url = replacements["three"]
        out = RE_FROM_THREE_BARE.sub(rf"\1'{url}'", out)
    if "buffer_geo_utils" in replacements:
        url = replacements["buffer_geo_utils"]
        out = RE_FROM_BGU.sub(rf"\1'{url}'", out)
    if "gltf_loader" in replacements:
        url = replacements["gltf_loader"]
        out = RE_FROM_GLTF.sub(rf"\1'{url}'", out)
    for mod_name, pattern in RE_FROM_LOCAL_MOD.items():
        if mod_name in replacements:
            url = replacements[mod_name]
            out = pattern.sub(rf"\1'{url}'", out)
    return out


def validate_no_unresolved_relative_imports(source: str, label: str) -> List[str]:
    """Return any remaining bare/relative ES import/export specifiers after rewriting."""
    issues: List[str] = []
    # Match only real ES module clauses (lines starting with import/export/})
    es_from_re = re.compile(r"""^\s*(?:(?:import|export)\b.*|\})\s*from\s*(['"])([^'"]+)\1""")
    for lineno, line in enumerate(source.splitlines(), start=1):
        stripped = line.strip()
        if stripped.startswith("//") or stripped.startswith("*"):
            continue
        m = es_from_re.match(line)
        if m:
            spec = m.group(2)
            if not (spec.startswith("blob:") or spec.startswith("http://") or spec.startswith("https://") or spec.startswith("data:")):
                issues.append(f"{label}:{lineno}: unresolved specifier '{spec}'")
    return issues


def rewrite_studio_module_script(script_body: str) -> str:
    """
    Convert static ES module imports inside studio_layout.html's inline
    <script type="module"> into dynamic await import(...) against the Blob URLs
    prepared by the offline bootstrap script.
    """
    out = script_body

    # 1. import * as THREE from '...' (matches 'three' or any .../three.module.js)
    out = re.sub(
        r"""import\s*\*\s*as\s+(\w+)\s+from\s*(['"])(?:three|[^'"]*three\.module(?:\.min)?\.js)\2\s*;?""",
        r"""const \1 = await import(window.__THREE_MOD_URL);""",
        out,
    )

    # 2. import { ... } from '.../GLTFLoader.js'
    out = re.sub(
        r"""import\s*\{([^}]+)\}\s*from\s*(['"])[^'"]*GLTFLoader\.js\2\s*;?""",
        r"""const {\1} = await import(window.__GLTF_LOADER_URL);""",
        out,
    )

    # 3. import { ... } from '.../BufferGeometryUtils.js'
    out = re.sub(
        r"""import\s*\{([^}]+)\}\s*from\s*(['"])[^'"]*BufferGeometryUtils\.js\2\s*;?""",
        r"""const {\1} = await import(window.__BGU_URL);""",
        out,
    )

    # 4. Local v2 modules: retarget_module.js, lookdev_module.js, ui_skeleton_module.js
    mod_url_vars = {
        "retarget_module.js": "window.__RETARGET_URL",
        "lookdev_module.js": "window.__LOOKDEV_URL",
        "ui_skeleton_module.js": "window.__UI_SKELETON_URL",
    }
    for filename, url_var in mod_url_vars.items():
        esc = re.escape(filename)
        # import * as NS from './file.js'
        out = re.sub(
            rf"""import\s*\*\s*as\s+(\w+)\s+from\s*(['"])(?:\./)?{esc}\2\s*;?""",
            rf"""const \1 = await import({url_var});""",
            out,
        )
        # import { a, b } from './file.js'
        out = re.sub(
            rf"""import\s*\{{([^}}]+)\}}\s*from\s*(['"])(?:\./)?{esc}\2\s*;?""",
            rf"""const {{\1}} = await import({url_var});""",
            out,
        )
        # import DefaultExport from './file.js'
        out = re.sub(
            rf"""import\s+(\w+)\s+from\s*(['"])(?:\./)?{esc}\2\s*;?""",
            rf"""const \1 = (await import({url_var})).default;""",
            out,
        )

    # 5. Replace fetch('./motion_data.json').then(r => r.json()) with inlined window.__MOTION
    out = re.sub(
        r"""await\s+fetch\(\s*(['"])(?:\./)?motion_data\.json\1\s*\)\s*\.then\(\s*\w+\s*=>\s*\w+\.json\(\s*\)\s*\)""",
        "window.__MOTION",
        out,
    )

    return out


def _escape_script_close(code: str) -> str:
    """Prevent premature </script> closing inside inline <script> tags."""
    return re.sub(r"</script", r"<\\/script", code, flags=re.IGNORECASE)


def _build_js_bootstrap_script(
    three_core: str,
    three_mod: str,
    bgu_src: str,
    gltf_src: str,
    retarget_src: str,
    lookdev_src: str,
    ui_skel_src: str,
    motion_json_raw: str,
    glb_b64: str,
) -> str:
    """
    Contract v2 inline <script> injection (executed in order before <script type="module">):
      Block 1: window.__THREE_CORE, window.__THREE_MOD, window.__BUFFER_GEO_UTILS,
               window.__GLTF_LOADER, window.__GLB_B64, window.__MOTION
      Block 2: retarget_module.js body (registers window.RetargetModule)
      Block 3: lookdev_module.js body (registers window.LookdevModule)
      Block 4: ui_skeleton_module.js body (registers window.SkeletonModule)
    """
    block1 = (
        "<script>\n"
        f"window.__THREE_CORE = {_js_string_literal(three_core)};\n"
        f"window.__THREE_MOD = {_js_string_literal(three_mod)};\n"
        f"window.__BUFFER_GEO_UTILS = {_js_string_literal(bgu_src)};\n"
        f"window.__GLTF_LOADER = {_js_string_literal(gltf_src)};\n"
        f"window.__GLB_B64 = {_js_string_literal(glb_b64)};\n"
        f"window.__MOTION = {_escape_script_close(motion_json_raw)};\n"
        "</script>\n"
    )
    block2 = f"<script>\n{_escape_script_close(retarget_src)}\n</script>\n"
    block3 = f"<script>\n{_escape_script_close(lookdev_src)}\n</script>\n"
    block4 = f"<script>\n{_escape_script_close(ui_skel_src)}\n</script>\n"
    return block1 + block2 + block3 + block4


def build_standalone_html(
    output_path: Path = STANDALONE_HTML,
    check_required: bool = True,
) -> Path:
    """
    Bundle studio_layout.html with Three.js core/module, BufferGeometryUtils,
    GLTFLoader, retarget/lookdev/ui_skeleton modules, motion_data.json, and
    base64-encoded Michelle.glb into a single offline standalone HTML file
    following Contract v2 (4 inline <script> blocks; studio_layout.html's
    <script type="module"> is preserved untouched).
    """
    required_files = [
        STUDIO_LAYOUT_HTML,
        THREE_CORE_JS,
        THREE_MODULE_JS,
        BUFFER_GEO_UTILS_JS,
        GLTF_LOADER_JS,
        RETARGET_MODULE_JS,
        LOOKDEV_MODULE_JS,
        UI_SKELETON_MODULE_JS,
        MOTION_DATA_JSON,
        MICHELLE_GLB,
    ]
    if check_required:
        missing = [str(p) for p in required_files if not p.exists()]
        if missing:
            raise FileNotFoundError(
                "Missing required files for bundling:\n  - " + "\n  - ".join(missing)
            )

    html = STUDIO_LAYOUT_HTML.read_text(encoding="utf-8")
    three_core = THREE_CORE_JS.read_text(encoding="utf-8")
    three_mod = THREE_MODULE_JS.read_text(encoding="utf-8")
    bgu_src = BUFFER_GEO_UTILS_JS.read_text(encoding="utf-8")
    gltf_src = GLTF_LOADER_JS.read_text(encoding="utf-8")
    retarget_src = RETARGET_MODULE_JS.read_text(encoding="utf-8")
    lookdev_src = LOOKDEV_MODULE_JS.read_text(encoding="utf-8")
    ui_skel_src = UI_SKELETON_MODULE_JS.read_text(encoding="utf-8")
    motion_json_raw = MOTION_DATA_JSON.read_text(encoding="utf-8")
    glb_b64 = base64.b64encode(MICHELLE_GLB.read_bytes()).decode("ascii")

    # Sanity-check Python-side rewrite rules on GLTFLoader.js & BufferGeometryUtils.js
    dummy_bgu = rewrite_module_specifiers(bgu_src, {"three": "blob:three-mod"})
    bgu_issues = validate_no_unresolved_relative_imports(dummy_bgu, "BufferGeometryUtils.js")
    dummy_gltf = rewrite_module_specifiers(
        gltf_src,
        {"three": "blob:three-mod", "buffer_geo_utils": "blob:bgu"},
    )
    gltf_issues = validate_no_unresolved_relative_imports(dummy_gltf, "GLTFLoader.js")
    if bgu_issues or gltf_issues:
        raise RuntimeError(
            "Unresolved imports detected during GLTFLoader preflight:\n"
            + "\n".join(bgu_issues + gltf_issues)
        )

    bootstrap = _build_js_bootstrap_script(
        three_core=three_core,
        three_mod=three_mod,
        bgu_src=bgu_src,
        gltf_src=gltf_src,
        retarget_src=retarget_src,
        lookdev_src=lookdev_src,
        ui_skel_src=ui_skel_src,
        motion_json_raw=motion_json_raw,
        glb_b64=glb_b64,
    )

    # Inject the 4 inline <script> blocks immediately before the very first <script tag
    # (matches both <script> and <script type="module">) without mutating studio_layout.html's script.
    first_script_match = re.search(r"""<script\b""", html, flags=re.IGNORECASE)
    if first_script_match:
        idx = first_script_match.start()
        html = html[:idx] + bootstrap + html[idx:]
    elif "</body>" in html:
        html = html.replace("</body>", bootstrap + "</body>", 1)
    else:
        html = html + "\n" + bootstrap

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(html, encoding="utf-8")
    print(f"[BUNDLE] Wrote {output_path} ({output_path.stat().st_size / 1e6:.2f} MB)")
    return output_path


# ---------------------------------------------------------------------------
# Original Video Frame + Sleek Badge Compositor (for --mode test previews)
# ---------------------------------------------------------------------------
def _extract_orig_frame_bgr(video_path: Path, frame_idx: int) -> np.ndarray:
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"Failed to open original video: {video_path}")
    cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
    ok, frame = cap.read()
    cap.release()
    if not ok or frame is None:
        raise RuntimeError(f"Failed to read frame {frame_idx} from {video_path}")
    return frame


def _fit_and_pad_bgr(frame_bgr: np.ndarray, target_w: int, target_h: int, bg_rgb=(11, 15, 23)) -> np.ndarray:
    h, w = frame_bgr.shape[:2]
    scale = min(target_w / w, target_h / h)
    nw = max(1, int(round(w * scale)))
    nh = max(1, int(round(h * scale)))
    resized = cv2.resize(frame_bgr, (nw, nh), interpolation=cv2.INTER_AREA)
    canvas = np.zeros((target_h, target_w, 3), dtype=np.uint8)
    # BGR order for OpenCV
    canvas[:, :] = (bg_rgb[2], bg_rgb[1], bg_rgb[0])
    ox = (target_w - nw) // 2
    oy = (target_h - nh) // 2
    canvas[oy : oy + nh, ox : ox + nw] = resized
    return canvas


def _composite_preview_with_badge(
    render_img_path: Path,
    orig_frame_bgr: np.ndarray,
    out_path: Path,
    badge_text: str = BADGE_TEXT,
) -> Path:
    base = Image.open(render_img_path).convert("RGBA")
    tile_bgr = _fit_and_pad_bgr(orig_frame_bgr, OVERLAY_WIDTH, OVERLAY_HEIGHT, bg_rgb=(11, 15, 23))
    tile_rgb = cv2.cvtColor(tile_bgr, cv2.COLOR_BGR2RGB)
    tile = Image.fromarray(tile_rgb).convert("RGBA")

    # Draw sleek pill badge on top-left of the cropped original panel
    overlay = Image.new("RGBA", tile.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    font_path = _pick_font_path()
    font = ImageFont.truetype(font_path, 12) if font_path else ImageFont.load_default()
    bbox = draw.textbbox((0, 0), badge_text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    pad_x, pad_y = 11, 6
    bx0, by0 = 14, 14
    bx1, by1 = bx0 + tw + pad_x * 2, by0 + th + pad_y * 2
    draw.rounded_rectangle(
        [bx0, by0, bx1, by1],
        radius=6,
        fill=(15, 23, 42, 218),
        outline=(148, 163, 184, 110),
        width=1,
    )
    draw.text((bx0 + pad_x, by0 + pad_y - bbox[1]), badge_text, font=font, fill=(248, 250, 252, 255))
    tile = Image.alpha_composite(tile, overlay)

    base.paste(tile, (0, 0))
    base.convert("RGB").save(out_path, format="JPEG", quality=92)
    return out_path


# ---------------------------------------------------------------------------
# Playwright Rendering Workers
# ---------------------------------------------------------------------------
def _attach_error_listeners(page, console_errors: List[str], page_errors: List[str]) -> None:
    def _on_console(msg):
        if msg.type == "error":
            loc = msg.location.get("url", "") if isinstance(msg.location, dict) else ""
            console_errors.append(f"[console.error] {msg.text} ({loc})" if loc else f"[console.error] {msg.text}")

    def _on_pageerror(err):
        page_errors.append(f"[pageerror] {err}")

    page.on("console", _on_console)
    page.on("pageerror", _on_pageerror)


PANEL_ROIS: List[Tuple[str, int, int, int, int]] = [
    ("Top-Right", 640, 1280, 0, 720),
    ("Bottom-Left", 0, 426, 720, 1044),
    ("Bottom-Mid", 426, 853, 720, 1044),
    ("Bottom-Right", 853, 1280, 720, 1044),
]
MIN_PANEL_RGB_STD = 8.0


def _verify_non_blank_panels(preview_path: Path, min_std: float = MIN_PANEL_RGB_STD) -> bool:
    """
    Verify that none of the 4 rendered QA panels in qa_preview_f0.jpg are blank.
    Prints RGB std for each panel and returns False if any panel has std < min_std.
    """
    arr = np.asarray(Image.open(preview_path).convert("RGB"), dtype=np.float32)
    print(f"[QA] Non-blank panel RGB std check on {preview_path.name} (threshold >= {min_std:.1f}):")
    ok = True
    for name, x0, x1, y0, y1 in PANEL_ROIS:
        roi = arr[y0:y1, x0:x1, :]
        std_val = float(roi.std())
        status = "OK" if std_val >= min_std else "BLANK/FAIL"
        print(f"  - {name:12s} ({x0}:{x1}, {y0}:{y1}): RGB std = {std_val:.2f} [{status}]")
        if std_val < min_std:
            print(
                f"[FAIL] Panel '{name}' appears blank (RGB std {std_val:.2f} < {min_std:.1f}).",
                file=sys.stderr,
            )
            ok = False
    return ok


def run_test_mode(frames: List[int] = TEST_FRAMES) -> int:
    from playwright.sync_api import sync_playwright

    t0 = time.time()
    build_standalone_html(STANDALONE_HTML)
    html = STANDALONE_HTML.read_text(encoding="utf-8")

    console_errors: List[str] = []
    page_errors: List[str] = []

    target_browser = CHROMIUM_EXECUTABLE or "Playwright Chromium"
    print(f"[TEST] Rendering representative frames {frames} via {target_browser}...")
    launch_kwargs = {"headless": True, "args": CHROMIUM_ARGS}
    if CHROMIUM_EXECUTABLE:
        launch_kwargs["executable_path"] = CHROMIUM_EXECUTABLE
    with sync_playwright() as p:
        browser = p.chromium.launch(**launch_kwargs)
        page = browser.new_page(viewport={"width": VIEWPORT_WIDTH, "height": VIEWPORT_HEIGHT})
        _attach_error_listeners(page, console_errors, page_errors)
        page.set_content(html)
        page.wait_for_function("window.__READY === true", timeout=60000)

        for f in frames:
            page.evaluate(f"window.renderFrame({f})")
            raw_path = V2_DIR / f"_tmp_raw_f{f}.jpg"
            page.screenshot(path=str(raw_path), type="jpeg", quality=93)
            orig_bgr = _extract_orig_frame_bgr(ORIG_CROPPED_MP4, f)
            out_path = V2_DIR / f"qa_preview_f{f}.jpg"
            _composite_preview_with_badge(raw_path, orig_bgr, out_path)
            raw_path.unlink(missing_ok=True)
            print(f"  [QA] Saved {out_path} ({out_path.stat().st_size / 1024:.1f} KB)")

        browser.close()

    all_errors = console_errors + page_errors
    if all_errors:
        print(f"[FAIL] Detected {len(all_errors)} browser error(s):", file=sys.stderr)
        for e in all_errors:
            print(f"  {e}", file=sys.stderr)
        return 1

    preview_f0 = V2_DIR / "qa_preview_f0.jpg"
    if preview_f0.exists():
        if not _verify_non_blank_panels(preview_f0, MIN_PANEL_RGB_STD):
            return 1

    print(
        f"[PASS] All {len(frames)} QA previews rendered with 0 console/page errors "
        f"and all 4 panels non-blank ({time.time() - t0:.1f}s)."
    )
    return 0


def _render_chunk(args: Tuple[int, int, int, str, str]) -> Tuple[int, int, List[str]]:
    from playwright.sync_api import sync_playwright

    worker_id, start_f, end_f, html_path_str, frames_dir_str = args
    html = Path(html_path_str).read_text(encoding="utf-8")
    frames_dir = Path(frames_dir_str)
    console_errors: List[str] = []
    page_errors: List[str] = []

    launch_kwargs = {"headless": True, "args": CHROMIUM_ARGS}
    if CHROMIUM_EXECUTABLE:
        launch_kwargs["executable_path"] = CHROMIUM_EXECUTABLE
    with sync_playwright() as p:
        browser = p.chromium.launch(**launch_kwargs)
        page = browser.new_page(viewport={"width": VIEWPORT_WIDTH, "height": VIEWPORT_HEIGHT})
        _attach_error_listeners(page, console_errors, page_errors)
        page.set_content(html)
        page.wait_for_function("window.__READY === true", timeout=60000)

        for f in range(start_f, end_f):
            page.evaluate(f"window.renderFrame({f})")
            page.screenshot(path=str(frames_dir / f"f_{f:04d}.jpg"), type="jpeg", quality=92)

        browser.close()

    return worker_id, end_f - start_f, console_errors + page_errors


def _run_ffmpeg_composite(frames_dir: Path, orig_mp4: Path, out_mp4: Path) -> None:
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    font_path = _pick_font_path()
    font_opt = f":fontfile='{font_path}'" if font_path else ""
    drawtext = (
        f"drawtext=text='ORIGINAL  ·  CROPPED'{font_opt}"
        ":fontcolor=#f8fafc:fontsize=12:x=25:y=22"
    )
    filter_complex = (
        f"[1:v]scale={OVERLAY_WIDTH}:{OVERLAY_HEIGHT}:force_original_aspect_ratio=decrease,"
        f"pad={OVERLAY_WIDTH}:{OVERLAY_HEIGHT}:(ow-iw)/2:(oh-ih)/2:color=#0b0f17,"
        "drawbox=x=14:y=14:w=166:h=26:color=#0f172a@0.85:t=fill,"
        "drawbox=x=14:y=14:w=166:h=26:color=#94a3b8@0.45:t=1,"
        f"{drawtext}[orig];"
        "[0:v][orig]overlay=0:0:shortest=1[out]"
    )
    cmd = [
        "ffmpeg", "-y",
        "-framerate", str(FPS),
        "-i", str(frames_dir / "f_%04d.jpg"),
        "-i", str(orig_mp4),
        "-filter_complex", filter_complex,
        "-map", "[out]",
        "-c:v", "libx264",
        "-crf", "17",
        "-preset", "medium",
        "-pix_fmt", "yuv420p",
        "-r", str(FPS),
        "-movflags", "+faststart",
        "-v", "error",
        str(out_mp4),
    ]
    subprocess.run(cmd, check=True)


def _create_contact_sheet(mp4_path: Path, out_jpg: Path) -> None:
    cmd = [
        "ffmpeg", "-y",
        "-i", str(mp4_path),
        "-vf", "fps=9/17,scale=426:-1,tile=3x3",
        "-frames:v", "1",
        "-v", "error",
        str(out_jpg),
    ]
    subprocess.run(cmd, check=True)


def _verify_with_ffprobe(mp4_path: Path) -> str:
    cmd = [
        "ffprobe", "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "stream=codec_name,pix_fmt,width,height,r_frame_rate,nb_frames,duration",
        "-of", "default=noprint_wrappers=1",
        str(mp4_path),
    ]
    res = subprocess.run(cmd, check=True, capture_output=True, text=True)
    return res.stdout.strip()


def run_full_mode(total_frames: int = TOTAL_FRAMES, n_workers: int = DEFAULT_WORKERS) -> int:
    t0 = time.time()
    build_standalone_html(STANDALONE_HTML)
    FRAMES_DIR.mkdir(parents=True, exist_ok=True)

    chunk = (total_frames + n_workers - 1) // n_workers
    tasks = [
        (i, i * chunk, min((i + 1) * chunk, total_frames), str(STANDALONE_HTML), str(FRAMES_DIR))
        for i in range(n_workers)
        if i * chunk < total_frames
    ]

    print(f"[FULL] Rendering {total_frames} frames across {len(tasks)} Chromium workers...")
    all_errors: List[str] = []
    with ProcessPoolExecutor(max_workers=len(tasks)) as ex:
        for wid, cnt, errs in ex.map(_render_chunk, tasks):
            print(f"  Worker {wid} finished {cnt} frames ({time.time() - t0:.1f}s) | errors={len(errs)}")
            if errs:
                all_errors.extend([f"[worker {wid}] {e}" for e in errs])

    if all_errors:
        print(f"[FAIL] Detected {len(all_errors)} browser error(s) during full render:", file=sys.stderr)
        for e in all_errors[:30]:
            print(f"  {e}", file=sys.stderr)
        return 1

    print("[FULL] Compositing final MP4 with FFmpeg (libx264, CRF 17, yuv420p, 25fps, +faststart)...")
    _run_ffmpeg_composite(FRAMES_DIR, ORIG_CROPPED_MP4, OUT_MP4)

    print(f"[FULL] Generating 3x3 QA contact sheet -> {QA_CONTACT_SHEET}...")
    _create_contact_sheet(OUT_MP4, QA_CONTACT_SHEET)

    probe_out = _verify_with_ffprobe(OUT_MP4)
    size_mb = OUT_MP4.stat().st_size / 1e6
    print(f"[FULL] DONE in {time.time() - t0:.1f}s")
    print(f"[FFPROBE] {OUT_MP4} ({size_mb:.2f} MB)\n{probe_out}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="MOV2RIG v2 Render Pipeline & Visual QA")
    parser.add_argument(
        "--mode",
        choices=["test", "full"],
        required=True,
        help="Execution mode: 'test' (4 QA preview frames) or 'full' (all 425 frames + MP4 + contact sheet)",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=DEFAULT_WORKERS,
        help=f"Number of parallel Chromium workers for --mode full (default: {DEFAULT_WORKERS})",
    )
    args = parser.parse_args()

    if args.mode == "test":
        return run_test_mode(TEST_FRAMES)
    return run_full_mode(TOTAL_FRAMES, n_workers=max(1, args.workers))


if __name__ == "__main__":
    raise SystemExit(main())
