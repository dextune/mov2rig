# Third-party components and notices

This is the dependency inventory for the source workflow. The exact binaries, transitive libraries and weights vary by installation. Prepare the notices and license texts for the actual release before redistributing any of them. The [project licensing guide](docs/licensing.md) covers MOV2RIG's own files.

## Content included in exports

**Dance review inputs:** [the per-file inventory](examples/dance-clips/README.md) supplies the original titles, creators, source revisions, license links and edits for the seven silent MP4 excerpts. SwingNellia and vincefry100: CC BY 3.0. Tcshaw427: CC BY-SA 3.0. Sdkb: CC BY-SA 4.0. Retain the applicable credits and license terms with redistributed clips, including footage embedded in exports. No model releases or rights to imply endorsement are included. These clips are separate from the hip-hop pack below.

- **[Three.js](https://github.com/mrdoob/three.js), including GLTFLoader and OrbitControls.** The documented build uses `three@0.173.0` under MIT. [viewer.py](scripts/viewer.py) reads the installed `three/LICENSE` and embeds its full notice in the HTML. Keep that notice, the MOV2RIG viewer notice and applicable notices from bundled modules after minification. Review the resolved bundle when upgrading.
- **Media and characters.** A viewer can embed GLB files, textures, audio and the reference clip. An MP4 can include both the recording and its soundtrack. Check permission for each delivery format. The software licenses do not cover third-party content.

## Model files

The documented setup downloads the [MediaPipe 0.10.21 wheel](https://pypi.org/project/mediapipe/0.10.21/) separately. The [MediaPipe project](https://github.com/google-ai-edge/mediapipe) uses Apache-2.0. Record the wheel platform, digest and extracted file digests before clearing a specific package.

| File inside the wheel | Used by | Evidence still needed for a release |
| --- | --- | --- |
| `mediapipe/modules/pose_detection/pose_detection.tflite` | [detect.py](scripts/detect.py) | Verify the detector's exact distribution, terms and notices independently. |
| `mediapipe/modules/pose_landmark/pose_landmark_full.tflite` | [capture.py](scripts/capture.py) and optional [crop retries](scripts/recrop.py) through the same predictor | Match the artifact to the [BlazePose GHUM 3D model card](https://developers.google.com/ml-kit/images/vision/pose-detection/pose_model_card.pdf) and confirm the applicable terms. |

The [v0.2 and v0.3 review](docs/plan/v0.2-v0.3/dependencies.md) records the inspected Linux wheel hashes and matches both extracted files to the upstream build manifest. Exact model permissions remain under review. No new dependencies are introduced by the plan.

The model card identifies Apache-2.0. A model family name alone cannot establish which binary a user selected. Review replacement files supplied through `--model`, `--detector` or `MOV2RIG_MODEL` separately. Do not bundle unverified weights. When redistributing Apache-2.0 material, follow [section 4](https://www.apache.org/licenses/LICENSE-2.0), including license delivery, change notices, retained attributions and relevant NOTICE content where applicable.

## Installed tools and libraries

| Stage | Components | What to check |
| --- | --- | --- |
| Numerical processing | [Python](https://docs.python.org/3/license.html), [NumPy](https://numpy.org/doc/stable/license.html), [SciPy](https://scipy.org/) | Resolve actual versions and bundled numerical libraries. Retain wheel license files for binary distributions. |
| Capture | [opencv-python-headless](https://pypi.org/project/opencv-python-headless/), [ai-edge-litert](https://pypi.org/project/ai-edge-litert/) | Inspect wheel contents, runtime and codec notices in addition to package metadata. |
| Robot rendering | [ModernGL](https://github.com/moderngl/moderngl), glcontext, OpenGL and EGL providers | Check the installed native libraries and drivers before including them in a container. |
| Media processing | [FFmpeg and ffprobe](https://ffmpeg.org/legal.html) | Record build configuration and enabled codecs. [native.py](scripts/native.py) uses libx264. Check GPL obligations if distributing that build. |
| Custom characters | [Blender](https://www.blender.org/about/license/) 4.3, bpy and mathutils | Installed separately. The [adapter](scripts/retarget.py) has its own [GPL terms](LICENSES/GPL-3.0-or-later.txt). Check add-ons and bundled components independently. |
| Viewer build | [Node.js](https://nodejs.org/), [npm](https://www.npmjs.com/), [esbuild](https://github.com/evanw/esbuild) 0.25.0 | Distinguish build dependencies from code copied to HTML. Inspect the final bundle and any installer. |
| Browser recording | [Playwright](https://github.com/microsoft/playwright-python), [Chromium](https://www.chromium.org/) | Record the browser revision, executable source and third-party notices if packaging a browser. |

The optional [performance solver](scripts/performance.py) uses the existing NumPy and SciPy dependencies. [Preview](scripts/preview.py) uses OpenCV and the installed native renderer or browser route. Local JPEG pairs contain source frames and rendered artwork. Optional comparison clips use the same FFmpeg, libx264 and AAC route and can include source audio. Keep them and the JSON review manifest private. This workflow adds no packaged dependencies, models, media or browser binaries.

## Update this inventory

For every addition or upgrade, identify the feature, version or commit, source, terms, integration method and affected artifacts. Record separate decisions for commercial use, redistribution and outputs. Use the [release plan](docs/plan/licensing.md) for evidence requirements. Preserve all applicable upstream notices alongside this summary.

## Motion review and interchange

The implementation uses the [reviewed local stack](docs/plan/v0.2-v0.3/dependencies.md). There are no new required packages, model downloads or vendor SDKs. The original BVH writer, archive code, neutral mapping logic and synthetic fixture generators are MIT project code. Blender inspection, evaluated geometry and FBX operations stay in the GPL adapter. The optional integration test invokes an installed Blender executable.

The verification environment used a locally installed Chromium test binary via [@sparticuz/chromium 133.0.0](https://www.npmjs.com/package/@sparticuz/chromium/v/133.0.0) with Playwright. That test executable and its components are excluded from distribution. No new weights or browser binaries enter the checkout, archives or HTML. Review the actual skeleton, animation, character and embedded content before sharing any output.

## Example data pack (`examples/hiphop-dance/`)

| Path(s) | Origin / terms | Distribution & output notes |
| --- | --- | --- |
| `01_videos/mov2rig_white_leggings_3d_comparison_trap_bgm.mp4`, `01_videos/preview.jpg`, `03_rigging_and_motion/sheet.jpg`, `05_retargeting_and_render_code/qa_final_3x3.jpg` | Derived frames from [Pexels #2795752](https://www.pexels.com/video/2795752/) ("Hip-Hop Dancer" by cottonbro studio, Pexels License) and renders of `Michelle.glb`. The MP4 also muxes the AI-generated `trap_beat_83bpm` (Google Gemini / Lyria) audio track listed below. | Check Pexels, Mixamo/Three.js, and Google Terms of Service separately before commercial redistribution of the video or derived stills. |
| `04_3d_model/Michelle.glb` | Sourced from [`mrdoob/three.js`](https://github.com/mrdoob/three.js/blob/dev/examples/models/gltf/Michelle.glb); originates from Adobe Mixamo (`Ch03_Body`). | Not covered by MOV2RIG's MIT License. Verify upstream and Mixamo terms before redistributing the standalone `.glb` commercially. |
| `02_audio/trap_beat_83bpm_full_25s.m4a`, `02_audio/trap_beat_83bpm_synced_17s.m4a`, and the AAC audio stream inside the comparison MP4 | AI-generated instrumental trap beat (83 BPM / 166 BPM halftime; no vocals/lyrics, no reference to real artists or songs) created on 2026-12-20 via Google Gemini's music generation feature powered by Google DeepMind's Lyria model. Subject to the [Google Terms of Service](https://policies.google.com/terms) and [Generative AI Prohibited Use Policy](https://policies.google.com/terms/generative-ai/use-policy). | Google does not claim ownership of original generated outputs, but no separate open-source or Creative Commons license (MIT/CC0/CC-BY) is granted and copyright eligibility may vary by jurisdiction. Embedded with Google's inaudible SynthID watermark. Must remain disclosed as AI-generated and must not be represented as human-authored. |
| `05_retargeting_and_render_code/*` and `03_rigging_and_motion/*.npz`, `*.json` | Original MOV2RIG example scripts and capture/solve outputs. Rendering uses Three.js (`three@0.173.0`, MIT), Playwright/Chromium, OpenCV, Pillow, and FFmpeg (`libx264`). | Original code is MIT. No new package dependencies, model weights, or browser binaries are added to the repository. |
