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

## Combined development checks

The [development plan](plan/v0.2-v0.3/index.md) defines the targets. The following results describe the December 2026 implementation on Linux x86-64. The private recording and its derivatives remain outside the repository.

### Tracking decision

The source digest matched the previous four-actor job. The original annotated pose archive and held-out label coordinates were unavailable for this rerun. The earlier QA report and the animation embedded in the saved viewer established the reviewed stage order. The earlier pixel error table above describes that prior evaluation only.

| Path on the same 538 frames | First crossing | Second crossing | Decision |
| --- | ---: | ---: | --- |
| Reviewed stage | 90 | 103 | Reference |
| Standard automatic rerun with retries | 95 | 104 | Review |
| Dense candidate with multi-rate recovery and experimental correction | 95 | 108 | Exclude from automatic selection |
| Standard crops with experimental repair before the final gate | 95 | 100 | Exclude unverified repairs |
| Final run with the audit enabled | 95 | 104 | Review, standard motion retained |

An early dense trial lost the cast after frame 79. A slower reference track now guides reacquisition and the report distinguishes disputed intervals from observations. The revised dense trial recovered the final B A D C ordering but failed the one-frame target. The final runner keeps the standard crops. It evaluates dense assignments only for diagnostics. In the absence of independent labels, all four new pose proposals fell back to the standard repair. All four extra support trials failed the comparison with standard correction. All 29 transform arrays per actor in the final selection matched the standard rerun exactly. This was no automatic accuracy win. The one-frame crossing goal and independent held-out comparison remain open.

### Interchange and delivery

- The offline browser test loaded four actors, selected C, sought frame 100, advanced to issue 102, stepped back, played, paused and reset the camera. Both source-free playback and an embedded reference were exercised. A draft MP4 from the development run decoded all 538 frames. A short final run also exercised both output formats.
- A source-free edit combined trim, half speed, mirroring and a two-cycle loop. The resulting 241 samples drove a separate test character. The archive contained four NPZ files and a JSON manifest. No source media or weights were included.
- Reimporting four 17-joint BVH files in Blender 4.3.2 over 538 samples gave maximum world pivot differences below 0.00065 mm relative to the canonical skeleton. Blender reported coincident torso pivots. This measures interchange fidelity only. Check the separate part-to-pivot fit report for each job.
- A custom fixture completed a 538-frame FBX round trip with a maximum bone-head difference below 0.0014 mm. The optional automated tests also bind a generated OBJ and reopen animation-only FBX and skinned GLB at 24, 30 and 30000/1001 fps. An intentionally lowered boot triggered a floor warning in both baked and reopened geometry and blocked strict delivery. These checks apply to Blender 4.3.2 and the tested fixtures. Production rigs, other importers and held-out dance recordings require independent verification.

Run the standard suite and then opt into the Blender tests from the repository root. The viewer control test uses Node.js.

```bash
python -m unittest discover -s tests -v
MOV2RIG_TEST_BLENDER=1 python -m unittest discover -s tests -v
```

The implementation run passed 49 tests with Blender enabled. The regular command skips the two optional Blender tests. Preserve the previous job or return to the [pre-implementation revision](https://github.com/dextune/mov2rig/tree/9d030d31c85e0a94b654929bd1d28b376fffb30b) when comparing behavior. Run new revisions in separate directories.
