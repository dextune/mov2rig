# MOV2RIG

**MOV2RIG is an agent-first project for video motion capture and 3D animation.** The AI agent studies the footage, chooses which tools to use, decides which corrections to keep and reviews the final animation against the source.

**The four-performer demo was created with GPT Astra 6.3.** You can use other agents or run the tools locally from the command line.

Track **one to four performers**, transfer their motion to robots or custom characters, and export a synchronized **MP4** or an **offline HTML viewer**.

[Agent setup](#use-it-with-an-agent) · [Quick start](#quick-start) · [Motion files](#motion-files-and-review) · [Custom characters](#follow-one-performer) · [Quality checks](#review-the-motion) · [Validation](#four-performer-validation) · [Licensing](#licensing)

**Commercial use** is permitted for the [MIT core](LICENSE) and the [GPL-3.0-or-later Blender adapter](scripts/retarget.py) under their respective terms. Check [asset exclusions and model terms](docs/licensing.md) before publishing or redistributing a result.

![Four fictional dancers with color-coded skeletons above their matching robots A, B, C and D](docs/screenshots/four-robots.jpg)

*At 1.60 seconds, the dancers appear in the order A, B, C, D. Each robot follows the dancer of the same color.*

Both illustrations use AI-generated fictional dancers. The robots, timeline and track panels come from a custom MOV2RIG demo. The validation recording stays private.

## What’s new

| Feature | How it works |
| --- | --- |
| [Gesture review](references/performance.md) | Compare lifts, reaches, claps, kicks, jumps and turns against source timing. Preview the character at those frames before a full render. |
| Fixed proportions | An optional upper-body solve coordinates the chest, shoulders and elbows. Check the result against the character's rest dimensions, including the first frame. |
| Multi-person tracking | MOV2RIG estimates the cast size, assigns IDs from left to right in the first clear frame and follows 33 landmarks per person through the shot. |
| Shared stage | `--formation` preserves changes in floor position and relative order, estimates depth, follows turns and detects airborne intervals. Omit it for fixed lanes. |
| Motion correction | The solver tests corrections for sudden twists, arms passing through the torso or head, and sliding feet. It adjusts the knees when locking a foot and rechecks each correction. |
| Targeted retries and comparison | `--retry` revisits uncertain joints with shifted and mirrored crops. With a reviewed baseline, MOV2RIG compares each track separately and falls back to the reviewed motion if a check fails. |
| One-command export | [run.py](scripts/run.py) takes a source video through capture, retargeting, checks and rendering. Use `--format both` to build HTML and MP4 from the same motion. |

## Use it with an agent

Give the agent the entire repository, including [SKILL.md](SKILL.md), scripts, assets and reference guides. Attach the **source video**. You can also attach a model or describe a character for the agent to build.

> Track the four dancers in this clip through both crossings. Give each one a different colored robot and keep them together on one stage. Show the footage above the robots, preserve the music and export both an MP4 and an offline HTML viewer. Flag any frames I should inspect.

### Keep the agent in control

Start by identifying crossings, intentional contacts and fast gestures. The agent can use individual tools, bring corrected poses with `--pose`, or retain a solved track with `--rig-input`. The [review guide](references/decisions.md) explains how to compare proposals and approve the exact files after inspection.

- Use `--agent --format qa` for a staged review. The initial detector landmarks may be noisy. Optional changes stay separate until selected by actor, stage and interval. The standard batch example below still applies automatic processing.
- For fast gestures or a character with short arms, try [the performance review](#review-fast-gestures) before rendering. The agent can keep its own solution at every stage.
- When a reference fallback conflicts with an edit, inspect both versions. Resume an edited, exported or agent job with `--resume --fork NEW_JOB` to preserve its parent.
- A `checked` export starts **pending agent review**. Use `delivery.py OUTPUT --origin JOB --require-approved` to verify the recorded decision. Keep inspection files private.

## Quick start

The example uses Linux x86-64, Python 3.12, FFmpeg with libx264 and AAC, ffprobe, Node.js and npm. The built-in robot MP4 renderer needs OpenGL 3.3 with EGL. The offline viewer needs a WebGL2 browser.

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
| Specify the number of performers or provide [manual tracks](references/capture.md) | `--count 4` or `--anchors anchors.json` |
| Show the footage without skeletons | `--reference source` |
| Put the stage beside the footage in MP4 | `--layout right` |
| Show only the 3D stage | `--layout solo` |
| Choose a single output or run checks without rendering | `--format mp4` (default), `--format html` or `--format qa` |

For the best tracking, use a steady shot with both feet visible. Split clips at cuts or cast changes. Stabilize pans and zooms before using `--formation`. Depth and hidden joints are estimates from one camera.

## Motion files and review

Use `--refine` on a fresh take for an extra identity audit, bounded joint repair proposals and body support checks. The standard tracker remains active. The dense candidate missed the crossing tolerance on the four-person test. The viewer now shows per-person issues, frame numbers and pose provenance.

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

## Follow one performer

![The teal dancer is second from the left, with four motion tracks below and the mint robot for A on the right](docs/screenshots/track-a.jpg)

*At 10.40 seconds, the order is B, A, D, C. The mint robot still follows A, now second from the left.*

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

Compare the source and character in `samples/`. For short synchronized movies, add `--kinds contact reach --clips --padding 6` and choose a fresh output directory. Read `tracks.A.performance` in `draft/qa.json` for missed events, extra lifts, timing offsets and body checks. The selected motion stays unchanged until the agent accepts intervals. Inspect a custom mesh through its own viewer or renderer. The [guide](references/performance.md) covers contact annotations, model dimensions and interval decisions.

In a [two-character replay](docs/validation.md#two-character-gesture-review), the first proposal reproduced five of eight reviewed claps. After the agent checked hidden wrists and corrected the source landmarks and contact intervals, it reproduced all eight while preserving the original proportions. This was one recording with a custom character adapter. The new tools remain optional.

### Compare with an approved take

Keep the reviewed job in a separate directory such as `approved/`. It must contain `pose.npz` and matching per-performer rig archives from the same normalized source. Follow the [comparison guide](references/automation.md#compare-with-reviewed-work) to label visible joints independently in `checks.json`. Include at least 12 distinct points across three or more frames per performer.

```bash
python "$S/scripts/run.py" dance.mp4 comparison --formation --retry \
  --baseline approved --checks checks.json --strict
```

MOV2RIG evaluates the 2D poses and 3D motion separately. If a new pose track fails comparison or lacks enough labels, it keeps the reviewed track. See [tracking and quality control](references/automation.md) for the acceptance criteria, manual edits and how to reuse captured landmarks with `--resume`.

## Four-performer validation

On one 17.93-second recording (538 frames at 30 fps), automatic tracking found all four performers and recovered the final order **B, A, D, C**. It placed the two crossings five frames late and three frames early. Across 287 visible landmarks, mean error fell from 11.16 px to 11.08 px after retries. The reviewed poses averaged 6.76 px of error.

**The comparison rejected all four new pose tracks and all four new 3D solves.** MOV2RIG kept the reviewed motion and tested corrections on the same shared stage.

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
| Third-party tools, model weights and user media | Check the [component inventory](THIRD_PARTY_NOTICES.md) and the terms for the files you use. |

Credit in an app or video is welcome and optional. Suggested wording is “Motion capture powered by [MOV2RIG](https://github.com/dextune/mov2rig).” Keep required software notices when sharing code or an offline viewer.

Read the [licensing guide](docs/licensing.md) for paid apps, exports and redistribution. Contributors should follow the [change checklist](AGENTS.md) and [release plan](docs/plan/licensing.md).

## Development and testing

The [v0.2 and v0.3 plan](docs/plan/v0.2-v0.3/index.md) covers motion quality, reusable animation, BVH and optional FBX export. It includes a [dependency review](docs/plan/v0.2-v0.3/dependencies.md) and [acceptance tests](docs/plan/v0.2-v0.3/verification.md). See the [implementation results and remaining limits](docs/validation.md#combined-development-checks) before evaluating an export.

The [agent-first improvement plan](docs/plan/agent-first/index.md) tracks the implemented safeguards and remaining [comparison limits](docs/validation.md#agent-first-evaluation). Read the [decision record](docs/plan/agent-first/decisions.md) for the evidence and trade-offs, and the [evaluation protocol](docs/plan/agent-first/verification.md) for comparisons with an agent working independently.
