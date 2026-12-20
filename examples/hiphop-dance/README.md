# Hip-Hop Dance 3D Retargeting Example Pack

This example pack demonstrates capturing a single-performer hip-hop dance clip (Pexels #2795752) with [MOV2RIG](../../README.md), solving a 29-bone 3D motion track, and retargeting the result onto a 65-bone Mixamo humanoid (`Michelle.glb`) with synchronized 2D/3D skeleton telemetry.

[![Side-by-side hip-hop 3D retargeting comparison preview](01_videos/preview.jpg)](01_videos/mov2rig_white_leggings_3d_comparison_trap_bgm.mp4)

*Frame 061 of 425 (00:02.40 / 00:17.00, 1280×1080, 25 fps). Click the preview to open the comparison MP4.*

## Contents

### `01_videos/`

- [`mov2rig_white_leggings_3d_comparison_trap_bgm.mp4`](01_videos/mov2rig_white_leggings_3d_comparison_trap_bgm.mp4) — Final side-by-side 3D comparison video with 83 BPM trap beat audio (1280×1080, H.264/AAC, 25 fps, 17.00 s, 425 frames).
- [`preview.jpg`](01_videos/preview.jpg) — Still frame extracted from the comparison MP4 at `00:02.40`.

> The uncomposited cropped source video (`commercial_free_hiphop_cropped.mp4`) and the silent comparison render (`mov2rig_white_leggings_3d_comparison.mp4`) are not bundled in this checkout. To re-run `pipeline.py`, supply a cropped source clip derived from Pexels #2795752 and set `MOV2RIG_SOURCE_MP4`.

### `02_audio/`

- [`trap_beat_83bpm_synced_17s.m4a`](02_audio/trap_beat_83bpm_synced_17s.m4a) — 17-second BGM track trimmed from `5.42 s` to `17.00 s` with a `0.8 s` fade-out to align with the first bounce (`0.08 s`).
- [`trap_beat_83bpm_full_25s.m4a`](02_audio/trap_beat_83bpm_full_25s.m4a) — Full 25-second 83 BPM (166 BPM half-time) AI-generated instrumental trap beat source track.

### `03_rigging_and_motion/`

- [`A.npz`](03_rigging_and_motion/A.npz) — Final 29-bone 3D rig/motion solve for performer `A`.
- [`pose.npz`](03_rigging_and_motion/pose.npz) — Extracted 33-landmark 2D pose data.
- [`raw.npz`](03_rigging_and_motion/raw.npz), [`candidate.npz`](03_rigging_and_motion/candidate.npz) — Raw capture and candidate solve arrays.
- [`motion_data.json`](03_rigging_and_motion/motion_data.json) — 425-frame 3D joint motion JSON for Three.js / web retargeting.
- [`anchors_manual.json`](03_rigging_and_motion/anchors_manual.json), [`take.json`](03_rigging_and_motion/take.json), [`qa.json`](03_rigging_and_motion/qa.json), [`gaps.json`](03_rigging_and_motion/gaps.json) — Manual anchors, normalized take metadata, QA metrics, and gap records.
- [`sheet.jpg`](03_rigging_and_motion/sheet.jpg) — Extracted motion keyframe sheet.

### `04_3d_model/`

- [`Michelle.glb`](04_3d_model/Michelle.glb) — 65-bone Mixamo-rigged 3D humanoid model sourced from Three.js examples.

### `05_retargeting_and_render_code/`

- [`retarget_module.js`](05_retargeting_and_render_code/retarget_module.js) — Quaternion retargeting module mapping MOV2RIG 29-bone output to the Mixamo 65-bone rig.
- [`lookdev_module.js`](05_retargeting_and_render_code/lookdev_module.js) — Studio lighting and white-leggings material lookdev module.
- [`ui_skeleton_module.js`](05_retargeting_and_render_code/ui_skeleton_module.js) — Bottom 3-panel 2D/3D skeleton telemetry overlay module.
- [`studio_layout.html`](05_retargeting_and_render_code/studio_layout.html) — Unified 1280×1080 WebGL studio layout.
- [`pipeline.py`](05_retargeting_and_render_code/pipeline.py) — Offline bundler, parallel Playwright/Chromium WebGL renderer, and FFmpeg compositor.
- [`qa_final_3x3.jpg`](05_retargeting_and_render_code/qa_final_3x3.jpg) — 3×3 visual QA contact sheet across the 17-second take.

## Quality Check Summary (`qa.json`)

| Field | Value |
| --- | --- |
| Frames / rate | 425 frames at 25 fps (17.00 s), single performer (`A`), `--formation` enabled |
| `status` | `review` |
| `warnings` | `A has an unresolved landmark interval`; `A needs a physical check` |
| `flip_frames` | `0` |
| Mean sole drift (`contact_mm`) | `9.13 mm` → `3.56 mm` (after `settle` correction) |
| Mean projected limb direction error (`direction_deg`) | `5.28°` → `5.14°` |
| `body_frames` (proximity alerts) | `27` |
| `floor_mm` | `0.0 mm` |
| `turn_range_deg` | `446.96°` |

The `status` remains `review` with both recorded warnings preserved. Inspect the flagged landmark intervals and physical contact before treating the motion as visually approved.

## Reproducing with `pipeline.py`

`pipeline.py` resolves paths relative to this directory and supports environment overrides:

| Variable | Default |
| --- | --- |
| `MOV2RIG_SOURCE_MP4` | `01_videos/commercial_free_hiphop_cropped.mp4` |
| `MOV2RIG_OUT_MP4` | `01_videos/mov2rig_white_leggings_3d_comparison.mp4` |
| `MOV2RIG_THREE_DIR` | `../../web/node_modules/three` (Three.js `0.173.0`) |
| `MOV2RIG_CHROMIUM` | Auto-detected (`/usr/bin/chromium` or `PATH`) |

Requires Python with `opencv-python`, `numpy`, `Pillow`, and `playwright`, plus `ffmpeg`, `ffprobe`, and Three.js `0.173.0`.

```bash
python examples/hiphop-dance/05_retargeting_and_render_code/pipeline.py --mode test
python examples/hiphop-dance/05_retargeting_and_render_code/pipeline.py --mode full --workers 4
```

## Provenance and Licensing

- **Original scripts and data pipeline code** (`05_retargeting_and_render_code/`): Covered by the repository [MIT License](../../LICENSE) for original project code.
- **Source footage**: Derived frames in `01_videos/mov2rig_white_leggings_3d_comparison_trap_bgm.mp4`, `01_videos/preview.jpg`, `03_rigging_and_motion/sheet.jpg`, and `05_retargeting_and_render_code/qa_final_3x3.jpg` come from Pexels #2795752 ("Hip-Hop Dancer" by cottonbro studio) under the Pexels License.
- **3D character model**: [`04_3d_model/Michelle.glb`](04_3d_model/Michelle.glb) comes from [`mrdoob/three.js`](https://github.com/mrdoob/three.js/blob/dev/examples/models/gltf/Michelle.glb) (originating from Adobe Mixamo, `Ch03_Body`). It is **not** covered by MOV2RIG's MIT License; check upstream/Mixamo terms before commercial redistribution.
- **Audio (`trap_beat_83bpm_synced_17s.m4a`, `trap_beat_83bpm_full_25s.m4a`, and BGM track in `mov2rig_white_leggings_3d_comparison_trap_bgm.mp4`)**
  - **Source**: AI-generated instrumental trap beat (83 BPM / 166 BPM halftime) created on 2026-12-20 using Google Gemini's music generation feature powered by Google DeepMind's Lyria model.
  - **Terms / License**: Subject to the Google Terms of Service (https://policies.google.com/terms) and Generative AI Prohibited Use Policy (https://policies.google.com/terms/generative-ai/use-policy). Google does not claim ownership of original generated outputs; however, no separate open-source or Creative Commons license (e.g., CC0/CC-BY/MIT) is granted, and AI-generated audio may not be eligible for copyright protection depending on jurisdiction.
  - **Disclosure & Watermark**: Embedded with Google's inaudible SynthID watermark. Must remain disclosed as AI-generated and must not be represented as human-authored.

See the root [licensing guide](../../docs/licensing.md) and [third-party inventory](../../THIRD_PARTY_NOTICES.md) for full details.
