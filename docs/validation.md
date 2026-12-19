# Motion validation

The [four-performer demo](../README.md) used **GPT Astra 6.3** as the lead agent. MOV2RIG’s [agent-first review process](../references/decisions.md) gives the agent responsibility for selecting motion and inspecting the final animation. The measurements below distinguish automatic estimates from reviewed results.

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

## Agent-first evaluation

**14 December 2026 · [Review guide](../references/decisions.md) · [Decision](plan/agent-first/decisions.md#d6--preserve-reviewed-work-and-keep-new-motion-selection-optional)**

### What was measured

| Case | Observation | Decision |
| --- | --- | --- |
| Edit conflict | A synthetic fixture and a copy of the four-performer job both exercised a 10 px change at A's left wrist, frame 90. With the reference selected, the candidate retained the change and QA exposed the two values. The offline viewer identified the conflict at frame 90. | Keep conflict reporting. Withhold delivery approval until resolved. |
| Proposal isolation | On the 538-frame job, generating a smoothing proposal without accepting it left the selected poses and all four sets of transforms identical to the unfiltered control. An experiment accepting smoothing across the shot retained the explicit wrist coordinate. | Keep interval choices optional. |
| Order changes on that edited trial | Unfiltered observations changed order at 89, 90, 96, 100, 106 and 108. Applying the smoothing proposal across the shot gave 95 and 105. The reviewed animation changed order at 90 and 103. | Neither estimate met the earlier one-frame target. Keep both as review material. |
| Existing 2D work | Reimporting the selected 33-landmark poses with the same source and stage settings reproduced the poses and all 29 part transforms per actor without running a detector. | Allow direct input on matching jobs. |
| Existing 3D work | The saved reviewed viewer supplied 29 world-transform arrays for each of four performers. All 116 arrays matched the supplied values across 538 frames after selection and packing. The selected stage retained the 90 and 103 crossings. | Count as preservation. The original reviewed pose archive was unavailable, so the supplied rigs retained a 2D evidence warning. |
| File inspection | A draft MP4 decoded all 538 frames. Chromium sought the wrist conflict and the supplied track. A separate offline synthetic viewer received a local test verdict. A short fresh run declined proposals and exercised HTML, MP4, BVH and source-free replay. | Keep inspection separate from internal QA. No private dance draft received approval. |

### Independent editing trial

Three pairs of fresh Astra 6.3 low agent contexts received equivalent copies of synthetic 120-frame, three-actor arrays and explicit corrections. Actor order was B, A, C. Each case had two inclusive occlusions and four point assignments, including a hidden point that becomes visible, a first-frame correction and a last-frame correction. One side used Python and NumPy independently. The other could use the repository. A third assisted assignment reported a path problem and was repeated with an absolute path. The discarded output was also correct.

An independent array check applied the stated visibility and coordinate rules to each input. All three pairs matched the expected keys, shapes, dtypes and array bytes, including untouched samples. NPZ compression differed. The observed median time from dispatch preparation to file creation was approximately 19.7 seconds independently and 22.9 seconds in the assisted contexts. These times include scheduling and exclude subsequent inspection. Individual agent tool use was not instrumented. This is a workflow comparison on a small edit task. It cannot isolate script runtime or establish a speed benefit.

**Promotion remains on hold.** The original dance recording is a regression case. No independent held-out video set, complete paired time and memory measurements, or blind assessment of newly extracted dance motion was available for this evaluation. Run the [paired protocol](plan/agent-first/verification.md) before promoting a motion-changing helper. Retain independent agent work when it performs better.

### Reproduction and distribution

Use the [wrist reproducer](plan/agent-first/verification.md#wrist-selection-reproducer) on the historical revision. Run the current [agent regressions](../tests/test_agent.py) with the suite above. For a private recording, preserve the original job, use `run.py` with `--agent --resume --fork` and compare selected arrays before and after each interval decision. Use `review.py --packet` to inspect nearby frames. Reopen exports and run `delivery.py` with the matching origin and target files.

The changes use existing local dependencies. No new weights, assets, services or Blender imports were introduced. HTML retained the project and Three.js notices. The fresh fixture excluded reviewer notes from the viewer, output QA and portable manifest. Keep inspection receipts, decisions, model inputs, recordings and generated media local.

The implementation run passed all 61 tests with Blender enabled, including 12 agent review regressions. The standard command skips the two Blender integration tests.

## Two-character gesture review

**19 December 2026.** A development replay used one private recording with two performers, 612 frames at 30 fps (20.4 s). The comparison used an earlier reviewed animation (V4) of the same recording. The agent knew this reference during development. This exercise measures reproduction on one shot. It does not establish the result of an independent paired trial.

### Fresh capture and target results

The replay kept the cast framing, the two short-limbed character designs and the stage. It decoded the original again, ran fresh landmark inference with mirrored crops, and used additional views on the full shot through the crop helper. A private adapter mapped the solve to the characters' leg lengths, rest dimensions and camera. The first proposal used the [common solver](../scripts/performance.py) with inferred contacts. For the reviewed version the agent inspected the source, corrected occluded landmarks, marked contact intervals and adjusted jump and kick timing. The adapter used no earlier animation track as a motion input. The previous tracks were read for measurement only.

| Measure | Reviewed V4 | First proposal | After source review |
| --- | ---: | ---: | ---: |
| Matching high wrists, A | 54/57 | 54/57 | 54/57 |
| Matching high wrists, B | 20/24 | 24/24 | 20/24 |
| Extra high-wrist frames, A / B | 6 / 10 | 5 / 7 | 5 / 9 |
| Claps within contact tolerance, both actors | 8/8 | 5/8 | 8/8 |
| Largest jump apex difference from V4, frames | 0 | 2 | 1 |
| 90th percentile wrist speed, A / B | 4.400 / 4.169 | 4.418 / 4.026 | 4.318 / 4.013 |
| Frames within rest tolerance, each actor | 612/612 | 612/612 | 612/612 |

- For comparability, all versions used the same source mask from the earlier review, frames 80 through 539 inclusive. A visible side required shoulder, elbow and wrist confidence above 0.5. A lift required a wrist above the eye midpoint on that side in the source and target camera. Count at most once per actor-frame. The reviewed result missed the same frames as V4. These labels come from a reviewed track and can contain errors.
- Check four claps per actor. Compare the median 3D distance between hand centers in each four-frame window to two pad radii, allowing 0.35 radii in either direction. In one side clap the initial gap exceeded seven radii on B even though B passed every lift. After review, the nearest approach in each window was within two frames of V4. For each actor, four reviewed jump windows used the peak of the adapter's vertical displacement.
- Wrist speed uses frame differences relative to the shoulder, in model units per second across both sides on the same 460-frame range. The final 90th percentiles were about 2% and 4% lower than V4. The solver preserved arm and leg lengths and chest-local shoulder offsets across all frames. The measurement is independent of mesh appearance.
- The agent generated 311 paired source and target preview frames, then rendered the full custom 1920 × 1200 MP4 and a synchronized comparison. Both movies decoded through frame 611. The copied AAC packets matched the original over the video duration. Private source footage, artwork, sampling coordinates, cues, reviewer notes and edits are excluded from this repository.

### Runner and export checks

A separate run of `run.py VIDEO JOB --agent --performance --retry --anchors ANCHORS --mirror --model MODEL --format qa` on the same source used the standard characters and targeted retries. Its initial tracks missed 15 and 23 inferred events. The unselected performance proposals missed 4 and 8. The selected tracks stayed at their inputs. These are counts against the runner's own event hypotheses and cannot be compared across captures as ground truth.

A second runner test supplied the newly corrected pose and source-bound contacts. It selected the middle interval on both characters and retained the lead-in and exit. All 29 transform channels matched the intended input or proposal on each interval. No adjacent rotation exceeded 85 degrees after selection. The report retained four missed events on A and one on B, uncertain landmarks and physical warnings. Its status remained `review`.

- `preview.py JOB --native --proposal` and `preview.py JOB --viewer HTML` produced source-aligned JPEGs and private manifests. The solo viewer contained the two embedded characters and license text. It omitted the comparison video, working directory and private decision reasons.
- `preview.py JOB --native --proposal --kinds contact --clips` and a procedural renderer callback were exercised with source audio. The clip checks compare duration in frames, rational rate and stream presence. The silent synthetic regression also covers a fractional frame rate.
- `MOV2RIG_TEST_BLENDER=1 python -m unittest discover -s tests -v` includes body stretch, socket motion, agreement across crops, gesture timing, protected intervals, twist continuity and a synthetic Blender bake with target rest checks after GLB reimport. All 79 tests passed in the development environment. The three [licensing checks](../AGENTS.md#licensing-and-distribution) also passed in a separate run. The dependency set and distribution model are unchanged.

See [the decision record](plan/agent-first/decisions.md#d7--review-gestures-on-the-target) for the scope and rollback path.
