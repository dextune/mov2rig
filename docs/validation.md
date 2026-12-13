# Motion validation

## Four-performer recording

The evaluation used one continuous 1406 × 696 recording with audio, 538 frames at 30 fps (17.93 seconds). There were two crossing pairs. The source, validation points, earlier reviewed work and all derived media remain private. The illustrations in the README use fictional performers.

The initial detection and capture used the normalized video and the local MediaPipe wheel. The earlier agent's manually adjusted landmarks and 29-link animation were available only for comparison and fallback. The run sampled 136 frames for detection and evaluated poses on all 538 frames. Motion checks covered 2,152 performer-frames.

### Tracking and landmarks

The count estimate was four. Automatic motion reached the correct final order. It placed the two order changes at frames 95 and 100. The reviewed positions put them at 90 and 103. The accepted stage moves from A B C D to A B D C and then B A D C at the reviewed frames. Automatic assignment through an occlusion can be several frames early or late.

An agent marked 287 visible joints by inspecting ten frames of the recording, without drawing either candidate over the image. These sparse labels were used for evaluation and selection. They were excluded from capture and coordinate fitting. PCK uses a radius of 5% of each performer's reviewed standing height. Results describe this clip only.

| Candidate | Mean distance in source pixels | Points inside the radius | Decision |
| --- | ---: | ---: | --- |
| Automatic capture | 11.16 | 261 / 287 | Reject |
| Automatic retry and local correction | 11.08 | 262 / 287 | Reject |
| Earlier reviewed pose | 6.76 | 285 / 287 | Retain all four tracks |

In the unassisted run, the checker reported overlapping pose estimates for both crossing pairs and two large rotation steps on track C. Its status was `review`. The comparison run also rejected all four fresh 3D solves. The final render uses the earlier reviewed motion with shared stage travel and the accepted corrections.

### Physical checks

| Metric | Earlier fixed lanes | Same motion on the shared stage | Accepted stage |
| --- | ---: | ---: | ---: |
| Mean sole displacement per supported frame transition | 2.849 mm | 3.303 mm | 2.492 mm |
| Mean projected limb direction error | 3.753° | 3.753° | 3.530° |
| Performer-frames with a torso or helmet proximity alert | 26 | 26 | 0 |

Sole drift uses 2,779 adjacent frame pairs inside inferred support intervals in model coordinates. The direction error averages four performer means for visible projected upper and lower limb directions. A proximity alert tests elbow and wrist centers against padded head and torso ellipsoids. These metrics do not measure real-world depth, detect every mesh intersection or prove perceptual equivalence.

The first arm-clearance proposal for C increased peak angular change and was discarded. A second pass used larger clearance and constrained angular speed. The accepted peak changed from 24.74° to 23.75° per frame. The final comparison reported no unresolved warnings. Repeating it with alternate-crop retries produced the same selected pose and track arrays.

## Runnable checks

Run the synthetic suite from the repository root after installing the [capture dependencies](../references/capture.md).

```bash
python -m unittest discover -s tests -v
```

The tests exercise cast estimation, crossing with missed observations, a full turn, a bilateral jump, single-foot rejection, contact stability, sudden twists, duplicate poses, manual corrections, stale baselines and rejection rules. The recording did not include a verified full revolution. The 360° and jump tests use generated coordinates with known motion.

For a local recording, follow the [comparison workflow](../references/automation.md). Inspect the exact overlap frames in the overlay, switch to a side view and replay the interval. Include high-speed gestures and both stationary and moving support in the check points. Never count a fallback as an automatic win.

## Output checks

A fresh 48-frame segment exercised automatic detection through robot HTML and MP4 export. The review flags persisted in the output name. A separate nine-frame run assigned a test Blender humanoid to A and produced an animated GLB, HTML and a decoded MP4. This checks the adapter and timing on that fixture. It does not establish skin quality for arbitrary assets.

The full-length comparison uses the same checked motion archives for both formats. The offline viewer was opened in Chromium, played, scrubbed through both crossings and the final frame, rotated and reset. The native MP4 path checks frame count, rate and audio length and decodes every frame.
