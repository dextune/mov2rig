# MOV2RIG

MOV2RIG is an agent skill for turning a video into 3D character animation. It tracks each performer separately, transfers their motion to a character, and exports an interactive HTML viewer or an MP4.

![Four fictional dancers in teal, yellow, rose and lavender above their color-matched robots A, B, C and D](docs/screenshots/four-robots.jpg)

*At 1.60 seconds, the four tracks run from A to D, left to right. Match each skeleton to its robot by color.*

Both examples use AI-generated images of fictional dancers in a studio. The robots, timeline and motion track panels come from the MOV2RIG demo.

## Use it with an agent

Clone the repository and give your agent access to the entire folder. [SKILL.md](SKILL.md) is the entry point. The agent also needs the scripts, assets and reference guides alongside it.

```bash
git clone https://github.com/dextune/mov2rig.git
```

Attach a source video. Add a character model if you have one, or describe the character you want the agent to build.

> Use MOV2RIG to track the four dancers in this clip. Give each dancer a different colored robot. Show the original footage above the robots, keep the music in sync and export an MP4.

> Transfer only the performer who starts on the far left to my GLB character. Make an offline HTML viewer with the source footage, frame seeking and camera controls.

## Run a full take

After [capture setup](references/capture.md) and [renderer setup](references/export.md), point `POSE_MODEL` at the local MediaPipe 0.10.21 wheel. Run this from a working directory outside the repository. Set `S` to the absolute repository path.

```bash
python "$S/scripts/run.py" dance.mp4 take --model "$POSE_MODEL" \
  --formation --retry --reference overlay --format both --web web
```

The command detects up to four performers, tracks each ID across the shot, estimates a shared stage, rechecks uncertain joints and renders both formats. An assigned model such as `--actor A=hero.glb` uses Blender. Unassigned performers receive color-matched robots.

- Use `--format qa` for tracking and numerical checks only.
- Use `--baseline approved --checks checks.json --strict` to compare with a reviewed job. Weaker proposals yield to the approved motion. An unresolved warning stops a strict export.
- Open `take/qa.json` for frame ranges and per-track decisions. Outputs marked `review` require inspection.

Read the [automation guide](references/automation.md) for stage coordinates, correction rules, validation points, replay and limitations. See [validation results](docs/validation.md) for a four-person recording where the gate rejected all four automatic pose tracks.

## Follow one performer

![The dancer in teal is now second from the left, with four motion tracks below and the mint robot for track A on the right](docs/screenshots/track-a.jpg)

*At 10.40 seconds, the dancers appear in order B, A, D, C. The mint robot still follows A, now second from the left.*

The demo uses a custom timeline and track panels. The included renderers can show the 3D stage alone, below the footage or beside it.

## How it works

| Stage | What the agent does | Guide |
| --- | --- | --- |
| Capture | Detect each performer or use manual anchors, estimate 33 landmarks and revisit uncertain intervals. | [Capture and correction](references/capture.md) |
| Retarget | Solve full-body motion in separate lanes or on a shared stage and animate robots or supplied models. | [Rigging and retargeting](references/rig.md) |
| Quality | Compare poses and measured motion, reject regressions and retain the reviewed track when needed. | [Quality control](references/automation.md) |
| Export | Build animated GLBs, package the offline viewer, or render an MP4 and verify the timing. | [Rendering and delivery](references/export.md) |

The built-in renderer handles one to four robots. The Blender adapter can inspect GLB, glTF, FBX, BLEND and OBJ files. A rigged humanoid needs compatible bones and skin weights. For an unrigged mesh, the agent fits a [joint guide](assets/guide.example.json) before binding the character.

## Local setup

The capture workflow was tested on Linux x86-64 with Python 3.12, FFmpeg and ffprobe. The [capture guide](references/capture.md) includes commands for the Python packages and pose model. Install the additional tools for the output you want.

| Output | Additional tools |
| --- | --- |
| Robot MP4 | ModernGL and an OpenGL 3.3 EGL context |
| Interactive HTML | Node.js, npm, Three.js and esbuild at build time, plus a WebGL2 browser for playback |
| MP4 from the HTML viewer | Playwright and Chromium |
| Custom humanoid animation | Blender 4.3 with glTF export |

## Capture tips

Keep the full body and both feet in view. A steady camera makes it easier to separate the dancer's movement from camera motion. Review crossings, fast turns and hidden hands before rendering. A single camera leaves depth and occluded joints uncertain, so those positions are estimates.
