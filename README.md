<p align="center">
  <a href="examples/hiphop-dance/01_videos/mov2rig_white_leggings_3d_comparison_trap_bgm.mp4">
    <img src="examples/hiphop-dance/01_videos/preview.jpg" alt="Hip-hop motion capture: source footage, retargeted 3D character and skeleton views" width="100%">
  </a>
</p>

<h1 align="center">MOV2RIG</h1>

<p align="center">
  <strong>Capture motion from video and bring 3D characters to life with an AI agent.</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Workflow-Agent--First-6366F1?style=flat-square&amp;labelColor=172033" alt="Workflow: Agent-first">
  <img src="https://img.shields.io/badge/Tracking-Multi--Person-0E7490?style=flat-square&amp;labelColor=172033" alt="Tracking: Multi-person">
  <img src="https://img.shields.io/badge/Pose-33%20Landmarks-047857?style=flat-square&amp;labelColor=172033" alt="Pose: 33 landmarks">
  <img src="https://img.shields.io/badge/Export-MP4%20%2B%20HTML-B45309?style=flat-square&amp;labelColor=172033" alt="Export: MP4 and HTML">
</p>

<p align="center">
  <a href="#hip-hop-3d-retargeting-example">Example Pack</a> ·
  <a href="#use-it-with-an-agent">Agent Setup</a> ·
  <a href="#quick-start">Quick Start</a> ·
  <a href="#motion-files-and-review">Motion Review</a> ·
  <a href="#licensing">Licensing</a>
</p>

---

## Overview

The AI agent inspects the footage, decides whom to track and flags motion it cannot reliably recover. MOV2RIG transfers the selected motion to robots or [custom characters](#custom-characters). The agent can [review the animation](#review-the-motion) against the source before exporting a synchronized MP4 or an offline HTML viewer. You can also run the tools locally from the command line.

**Commercial use** is permitted for the [MIT core](LICENSE) and the [GPL-3.0-or-later Blender adapter](scripts/retarget.py) under their respective terms. Check [asset exclusions and model terms](docs/licensing.md) before publishing or redistributing a result.

## What’s new

Try the [seven short dance inputs](examples/dance-clips/README.md) to compare a solo step, a partner crossing and difficult captures. They include failure cases, not just successful renders. See [recorded results](docs/validation.md#dance-clip-checks) and the individual media licenses before reuse.

| Feature | How it works |
| --- | --- |
| [Gesture review](references/performance.md) | Check which gestures the character reproduces and how closely their timing matches the source. Preview flagged intervals before rendering the full take. |
| Fixed proportions | The optional solver coordinates the upper body and both arms. It checks limb lengths and shoulder positions against the character’s rest pose. |
| Multi-person tracking | MOV2RIG estimates the cast size, assigns IDs from left to right in the first clear frame and follows 33 landmarks per person through the shot. |
| Shared stage | `--formation` preserves changes in floor position and relative order, estimates depth, follows turns and detects airborne intervals. Omit it for fixed lanes. |
| Motion correction | The solver tests corrections for sudden twists, arms passing through the torso or head, and sliding feet. It adjusts the knees when locking a foot and rechecks each correction. |
| Targeted retries and comparison | `--retry` revisits uncertain joints with shifted and mirrored crops. With a reviewed baseline, MOV2RIG compares each track separately and falls back to the reviewed motion if a check fails. |
| One-command export | [run.py](scripts/run.py) takes a source video through capture, retargeting, checks and rendering. Use `--format both` to build HTML and MP4 from the same motion. |

## Hip-hop 3D retargeting example

[Watch the comparison MP4](examples/hiphop-dance/01_videos/mov2rig_white_leggings_3d_comparison_trap_bgm.mp4) · [Browse the example pack](examples/hiphop-dance/README.md)

The preview above shows frame 61 at 2.40 seconds. MOV2RIG transfers the dancer’s motion from Pexels #2795752 through a 29-bone rig to a 65-bone Mixamo character.

The [`examples/hiphop-dance/`](examples/hiphop-dance/README.md) pack includes the comparison render, audio tracks, captured poses, solved 3D motion, `Michelle.glb`, and the retargeting/render modules for a 17.00-second clip (425 frames at 25 fps).

| Folder | Contents |
| --- | --- |
| [`01_videos/`](examples/hiphop-dance/01_videos/mov2rig_white_leggings_3d_comparison_trap_bgm.mp4) | Side-by-side comparison MP4 (1280×1080, 25 fps, H.264/AAC) and [`preview.jpg`](examples/hiphop-dance/01_videos/preview.jpg). |
| `02_audio/` | 83 BPM trap beat tracks (`synced_17s` and `full_25s` M4A), AI-generated via Google Gemini (Lyria) with SynthID watermark (subject to Google Terms of Service; not MIT). |
| `03_rigging_and_motion/` | `A.npz`, `pose.npz`, `raw.npz`, `candidate.npz`, `motion_data.json`, `qa.json`, `take.json`, `gaps.json`, `anchors_manual.json`, and `sheet.jpg`. |
| [`04_3d_model/`](examples/hiphop-dance/04_3d_model/Michelle.glb) | 65-bone Mixamo humanoid (`Michelle.glb`, sourced from Three.js examples). |
| [`05_retargeting_and_render_code/`](examples/hiphop-dance/05_retargeting_and_render_code/pipeline.py) | `retarget_module.js`, `lookdev_module.js`, `ui_skeleton_module.js`, `studio_layout.html`, `pipeline.py`, and `qa_final_3x3.jpg`. |

In [`qa.json`](examples/hiphop-dance/03_rigging_and_motion/qa.json), the `settle` correction reduced mean sole drift (`contact_mm`) from **9.13 mm to 3.56 mm** and mean projected limb direction error (`direction_deg`) from **5.28° to 5.14°**, with `flip_frames: 0`. The take stays at `status: "review"` with two warnings (`A has an unresolved landmark interval`, `A needs a physical check`) so reviewers can inspect those intervals directly.

Check [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) and [docs/licensing.md](docs/licensing.md) before redistributing third-party or AI-generated assets from the example pack (`Michelle.glb` and the Google Gemini / Lyria `trap_beat_83bpm` audio tracks are not covered by MOV2RIG's MIT License).

## Use it with an agent

Give the agent the entire repository, including [SKILL.md](SKILL.md), scripts, assets and reference guides. Attach the **source video**. You can also attach a model or describe a character for the agent to build.

> Identify the dancers in this clip and follow them through the crossings. Give each dancer a different colored robot on a shared stage. Show the footage above the robots, preserve the music and export both an MP4 and an offline HTML viewer. Flag any frames I should inspect.

### Keep the agent in control

Start by identifying crossings, intentional contacts and fast gestures. The agent can use individual tools, bring corrected poses with `--pose`, or retain a solved track with `--rig-input`. The [review guide](references/decisions.md) explains how to compare proposals and approve the exact files after inspection.

- Use `--agent --format qa` for a staged review. The initial detector landmarks may be noisy. Optional changes stay separate until selected by actor, stage and interval. The standard batch example below still applies automatic processing.
- Use [gesture review](#review-fast-gestures) to inspect timing and proportions after retargeting. The agent decides which intervals to keep.
- When a reference fallback conflicts with an edit, inspect both versions. Resume an edited, exported or agent job with `--resume --fork NEW_JOB` to preserve its parent.
- A `checked` export starts **pending agent review**. Use `delivery.py OUTPUT --origin JOB --require-approved` to verify the recorded decision. Keep inspection files private.

## Quick start

The example uses Linux x86-64, Python 3.12, FFmpeg with libx264 and AAC, ffprobe, Node.js and npm. The built-in robot MP4 renderer needs OpenGL 3.3. It uses EGL on Linux and ModernGL's default standalone context on Windows. The offline viewer needs a WebGL2 browser.

Start in a working folder containing `dance.mp4`. Keep the source, dependencies and output outside the cloned repository. Review the [artwork exclusions](docs/licensing.md) before sharing renders of the demo robots.

```bash
git clone https://github.com/dextune/mov2rig.git
S="$PWD/mov2rig"
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install numpy scipy opencv-python-headless ai-edge-litert moderngl
python -m pip download --only-binary=:all: --no-deps --dest deps mediapipe==0.10.21
npm install --prefix web --ignore-scripts --no-audit --no-fund three@0.173.0 esbuild@0.25.0
```

MOV2RIG reads the pose models directly from the wheel in `deps/`. Run the following command in the same folder, using a fresh job directory named `take`.

```bash
python "$S/scripts/run.py" dance.mp4 take --formation --retry --format both
```

Open `take/qa.json` for the tracking decisions and `take/output/` for the exports. The default view places the footage with skeletons above the robots and preserves the source audio. In HTML, slow down playback, seek to a frame, orbit the stage or reset the camera.

| To change the result | Option |
| --- | --- |
| Provide [manual tracks](references/capture.md) when automatic tracking loses an identity | `--anchors anchors.json` |
| Show the footage without skeletons | `--reference source` |
| Put the stage beside the footage in MP4 | `--layout right` |
| Show only the 3D stage | `--layout solo` |
| Choose a single output or run checks without rendering | `--format mp4` (default), `--format html` or `--format qa` |

For the best tracking, use a steady shot with both feet visible. Split clips at cuts or cast changes. Stabilize pans and zooms before using `--formation`. Depth and hidden joints are estimates from one camera.

## Motion files and review

`review.py --packet` includes all explicit edit conflicts first, even if they exceed `--limit`. Identity disputes and detection gaps take the next available slots, then other intervals in time order. Inspect the index and the full source before accepting changes. Packet order does not change motion or approval.

Use `--refine` on a fresh take for an extra identity audit, bounded joint repair proposals and body support checks. The standard tracker remains active. The dense candidate missed the crossing tolerance in the [group tracking test](#group-tracking-validation). The viewer shows per-person issues, frame numbers and pose provenance.

After the quick start, package a selected take once and use it without the original video.

```bash
python "$S/scripts/review.py" take --packet --out sheets
python "$S/scripts/motion.py" pack take archive
python "$S/scripts/motion.py" check archive
python "$S/scripts/motion.py" bvh archive bvh-out
python "$S/scripts/replay.py" archive offline --format html --web web
```

Each export needs a new directory. Review warnings follow the archive. Add `--strict` to block drafts. For FBX, supply a skinned character and install Blender 4.3.

```bash
python "$S/scripts/replay.py" archive animation --only A --actor A=hero.glb --auto-map --mesh-qa --format fbx
```

See [editing, custom actors and interchange](references/interchange.md) for trim, speed, mirror, loops, map reuse, mesh checks and output limitations.

## Custom characters

![3x3 quality check contact sheet of the retargeted hip-hop dance comparison on Michelle.glb](examples/hiphop-dance/05_retargeting_and_render_code/qa_final_3x3.jpg)

*3×3 contact sheet across the 17.00-second hip-hop retargeting take on `Michelle.glb` (`05_retargeting_and_render_code/qa_final_3x3.jpg`).*

To animate a rigged humanoid with A’s motion, place `hero.glb` beside the video and install Blender 4.3. The offline viewer shows the unmarked footage above the character driven by A.

```bash
python "$S/scripts/run.py" dance.mp4 solo --actor A=hero.glb --only A --reference source --format html
```

Repeat `--actor` to assign more characters. Remove `--only A` to render the full cast. Unassigned performers use color-matched robots.

The [Blender adapter](references/rig.md) accepts GLB, glTF, FBX, BLEND and OBJ. Rigged humanoids need compatible bones and skin weights. Use `--map A=bones.json` for custom bone names or fit a [joint guide](assets/guide.example.json) and pass `--bind A=guide.json` for a static mesh. [Custom character MP4 export](references/export.md) also requires Playwright and Chromium.

## Review the motion

Read `take/qa.json` before sharing a render. It records which motion each performer uses and flags intervals by zero-based frame number. Inspect crossings, turns, foot contact and the final character mesh. A comparison HTML file embeds the reference footage.

| Status | Export behavior |
| --- | --- |
| `checked` | Writes `motion.mp4` or `motion.html` for the requested formats. Without a baseline, this means the internal checks passed. |
| `review` | Writes drafts named `review.mp4` or `review.html`. Add `--strict` to stop before rendering when warnings remain. |
| `rejected` | Blocks export if the final motion regresses against the reviewed rig. |

### Review fast gestures

Using the quick start environment, make a separate draft and inspect the proposed motion on the built-in characters.

```bash
python "$S/scripts/run.py" dance.mp4 draft --agent --performance --retry --format qa
python "$S/scripts/preview.py" draft --native --proposal --out samples
```

Compare the source and the proposed motion in `samples/`. Add `--clips` and choose a fresh output directory to play the intervals at source speed. For a custom character, preview its own mesh through the viewer or renderer.

Open `tracks.A.performance` in `draft/qa.json` to compare missed gestures, timing offsets and body proportions. The proposal adapts smoothing to motion speed and tracking confidence. With `--retry`, the tracker can compare alternative crops when joints overlap.

The agent can accept, decline or protect individual intervals. Unselected frames keep their original motion. See the [review workflow](references/performance.md) and [validation checks](docs/validation.md#gesture-review).

### Compare with an approved take

Keep the reviewed job in a separate directory such as `approved/`. It must contain `pose.npz` and matching per-performer rig archives from the same normalized source. Follow the [comparison guide](references/automation.md#compare-with-reviewed-work) to label visible joints independently in `checks.json`. Include at least 12 distinct points across three or more frames per performer.

```bash
python "$S/scripts/run.py" dance.mp4 comparison --formation --retry \
  --baseline approved --checks checks.json --strict
```

MOV2RIG evaluates the 2D poses and 3D motion separately. If a new pose track fails comparison or lacks enough labels, it keeps the reviewed track. See [tracking and quality control](references/automation.md) for the acceptance criteria, manual edits and how to reuse captured landmarks with `--resume`.

## Group tracking validation

GPT Astra 6.3 created this validation demo using a separate recording from the hip-hop example above.

On a 17.93-second recording (538 frames at 30 fps), automatic tracking found all performers and recovered their final order. It placed the two crossings five frames late and three frames early. Across 287 visible landmarks, mean error fell from 11.16 px to 11.08 px after retries. The reviewed poses averaged 6.76 px of error.

**The comparison rejected every new pose track and 3D solve.** MOV2RIG kept the reviewed motion and tested corrections on the same shared stage.

| Metric | Before correction | After correction |
| --- | ---: | ---: |
| Mean sole drift per supported frame transition | 3.303 mm | 2.492 mm |
| Mean projected limb direction error | 3.753° | 3.530° |
| Performer-frames with a torso or helmet proximity alert | 26 | 0 |

Drift is measured in model coordinates. Proximity checks approximate the body and can miss mesh intersections. The [full validation report](docs/validation.md) covers the recording, export checks and separate synthetic tests for a full turn and a jump.

Run the regression suite from the same working folder.

```bash
python -m unittest discover -s "$S/tests" -v
```

## Licensing

| Component | Terms |
| --- | --- |
| Original core, viewer code, tests and documentation | [MIT](LICENSE). Include the copyright and permission notice in all copies or substantial portions of the software. |
| [Blender adapter](scripts/retarget.py) | [GPL-3.0-or-later](LICENSES/GPL-3.0-or-later.txt). Preserve its license and provide the applicable source when redistributing it. |
| Screenshots, icon and robot artwork | Separate review. No reuse grant for these assets under the code licenses. |
| [Dance review clips](examples/dance-clips/README.md) | CC BY 3.0, CC BY-SA 3.0 or CC BY-SA 4.0 by file. Keep attribution and applicable ShareAlike terms with the clips. |
| Example pack ([`examples/hiphop-dance/`](examples/hiphop-dance/README.md)) | Original retargeting/render scripts are [MIT](LICENSE). Bundled third-party media (`Pexels #2795752`, `Michelle.glb`) and AI-generated `trap_beat_83bpm` audio (Google Gemini / Lyria, Google Terms of Service, SynthID watermarked) follow their respective terms in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) and [docs/licensing.md](docs/licensing.md). |
| Third-party tools, model weights and user media | Check the [component inventory](THIRD_PARTY_NOTICES.md) and the terms for the files you use. |

On-screen credit for MOV2RIG itself is optional. Suggested wording is “Motion capture powered by [MOV2RIG](https://github.com/dextune/mov2rig).” Keep required software notices and third-party media credits when sharing code, video or an offline viewer.

Read the [licensing guide](docs/licensing.md) for paid apps, exports and redistribution. Contributors should follow the [change checklist](AGENTS.md) and [release plan](docs/plan/licensing.md).

## Development and testing

The [v0.2 and v0.3 plan](docs/plan/v0.2-v0.3/index.md) covers motion quality, reusable animation, BVH and optional FBX export. It includes a [dependency review](docs/plan/v0.2-v0.3/dependencies.md) and [acceptance tests](docs/plan/v0.2-v0.3/verification.md). See the [implementation results and remaining limits](docs/validation.md#combined-development-checks) before evaluating an export.

The [agent-first improvement plan](docs/plan/agent-first/index.md) tracks the implemented safeguards and remaining [comparison limits](docs/validation.md#agent-first-evaluation). Read the [decision record](docs/plan/agent-first/decisions.md) for the evidence and trade-offs, and the [evaluation protocol](docs/plan/agent-first/verification.md) for comparisons with an agent working independently.
