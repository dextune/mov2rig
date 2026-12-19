# Gesture review on the target character

Use this optional route when a source accent disappears, a hand hides behind a large head, or a short arm looks stretched. Keep the independent solve. An agent can use each Python helper separately or request an additional proposal after the pose and rig stages.

## Start with a draft

Use the [quick start](../README.md#quick-start) environment. Work outside the checkout. Set `INPUT` to the source and `S` to the checkout.

```bash
POSE_MODEL=$(find deps -name 'mediapipe-0.10.21-*.whl' -print -quit)
python "$S/scripts/run.py" "$INPUT" draft --agent --performance --retry --model "$POSE_MODEL" --format qa
python "$S/scripts/preview.py" draft --native --out before
python "$S/scripts/preview.py" draft --native --proposal --out proposed
```

Keep the same anchor file and stage options on each revision. Pass the model explicitly on a retry after resuming. Omit `--retry` to skip extra inference. With `--pose`, supply a [source-bound capture](decisions.md#start-from-the-strongest-input). A supplied rig, a selected approved rig or an incompatible rest profile skips the upper-body proposal for that performer. The report records the reason. The ordinary batch path and the independent tools remain available.

## What to inspect

| Check | Evidence and action |
| --- | --- |
| Body proportions | Check the shoulders relative to the chest and all upper and lower limb lengths against trusted rest dimensions on every frame. A uniformly stretched initial pose can pass a variation test. Compare `rest` and `final_rest` and inspect the worst joint and frame. |
| Gesture timing | Read the source intervals for lifts, lateral reaches, contacts, kicks, jumps and turns. Compare `initial`, `proposed` and `selected` per actor. Inspect `missed`, `extra_lift_frames`, `hand_overlap` and each event's `offset_ms`. |
| Character preview | Compare the source and target at the same frame. Inspect silhouette, wrist clearance, front/back ordering, actual paw contact and the feet. Include unflagged frames and both sides of edit boundaries. |
| Coordinated motion | The solver rotates the upper body and solves both arms together, including elbow direction and head clearance. It preserves lengths and carries hand and finger articulation. Check for collisions and any sudden twist after splicing. |
| Filtering | Fast, confident observations receive less smoothing than uncertain ones. Check that the accent still peaks on the right beat. This weighting is local to the proposal and separate from `--propose-smoothing`. |
| Occlusion | With `--retry`, ambiguous samples can trigger additional crops. Inspect competing arm estimates, duplicate elbows, brief side swaps and unresolved gaps. A projected overlap alone is weak evidence for a clap. |

The report lives under `tracks.A.performance` in `qa.json`. The timing evidence uses the capture before proposal selection. A lift compares the corresponding wrist to eye height and counts at most once per performer-frame. A contact compares 3D hand centers against twice the pad radius with a tolerance of 0.35 radii. Overlaps mark inspection points. A match requires a threshold crossing in the source interval. The peak search includes about 100 ms on each side, so a missed event can still show an offset. A positive offset means the target peaked later. A missing peak has a null offset. Inspect uncertain source landmarks before trusting these comparisons.

## Correct a contact

A private JSON file can replace inferred contact intervals for individual actors. Copy `source` and the exact string `rate` from the report. Use disjoint, zero-based, inclusive frames. Omitted actors retain inference. An empty list suppresses contact for that actor.

```json
{
  "source": "NORMALIZED_SOURCE_SHA256",
  "rate": "30",
  "contacts": {"A": [[23, 25], [48, 49]], "B": []}
}
```

```bash
python "$S/scripts/run.py" "$INPUT" draft --resume --fork timed \
  --agent --performance --retry --model "$POSE_MODEL" --contacts cues.json --format qa
python "$S/scripts/preview.py" timed --native --proposal --kinds contact reach overlap \
  --clips --padding 6 --at 12 40 --out timed-preview
```

The fork keeps `contacts.json` and records its digest. Supply the file again on later forks or explicitly supply an empty contacts object with the same source and rate to return to inference. Check the `inferred_contacts` entry against the supplied cues. Correct an occluded landmark at the pose stage if timing alone cannot restore the movement.

## Choose intervals and inspect the target

Use the [decision file](decisions.md#inspect-and-choose-intervals) with stage `performance` and the latest `tracks.A.performance_choice.proposal`. Compare `A.performance-input.npz` with `A.performance.npz`. Each choice applies to all channels in the interval. Earlier protected intervals remain in force. A landmark edit fixes the pose observation. To freeze the 3D interval, mark it as protected. Unselected frames keep their input. A stale decision fails if the input, proposal, timeline evidence, locks or active contacts change. Supply the complete decision list on every revision.

```bash
python "$S/scripts/run.py" "$INPUT" timed --resume --fork selected \
  --agent --performance --retry --model "$POSE_MODEL" --contacts cues.json --decisions choices.json \
  --format html --layout solo --web web
# Use the actual HTML file produced, motion.html or review.html.
python "$S/scripts/preview.py" selected --viewer selected/output/review.html \
  --out mesh-preview --kinds lift reach contact jump turn kick overlap
```

Use `--actor` and the [asset setup](rig.md#inspect-and-animate-a-supplied-asset) to review an imported character. The native preview draws built-in robots. The viewer path samples the supplied stage HTML with Playwright and Chromium. Use a solo stage from the same job. Inspect the chosen file and camera. File hashes identify inputs but cannot prove the viewer depicts the intended character. Each new preview directory contains private paired JPEGs and `preview.json`. Add `--clips` to render all frames inside each selected interval. Overlapping or adjacent windows merge into one continuous MP4 at source speed with the corresponding audio when available. Use `--kinds` to limit work and `--padding` to include the approach and release. Watch the full result at normal speed as well. [Delivery approval](decisions.md#approve-the-inspected-export) remains separate.

## Use a custom renderer

The runner solves in the built-in character space before retargeting. For a procedural character, adapt the original 29 transforms to its rest geometry first. Define a symmetric [Profile](../scripts/performance.py) from the model, in the same units as the transforms. Include socket offsets, eye position, hand center offset along the forearm (`tip`), pad radius, head and torso radii and both leg lengths. Keep this profile fixed across revisions. Use an independent solver for asymmetric anatomy or other joint conventions.

With `scripts/` on the Python import path, the following calls use one performer's pose of shape `(frames, 33, 4)`, boxes of shape `(frames, 3)`, a numeric frame rate and an optional boolean contact mask.

```python
import gestures, performance, preview

events = gestures.observations(pose, boxes, rate, contacts)
trial, diagnostics = performance.propose(keys, pose, boxes, rate, profile, contacts)
rest = performance.rest_check(trial, profile)
metrics = gestures.assess(trial, events, profile, rate, project=project, source_pose=pose)
preview.compare(job, out, [dict(id=actor, **e) for e in events], render)
```

Provide `project(points)` for the target camera, mapping per-frame XYZ to XY with Y up in compatible world units. The default uses a frontal orthographic approximation. Supply `render(index)` to draw the actual trial mesh as a uint8 BGR image. Use the source job and a new output directory. The agent decides which trial to keep. Capture errors, ambiguous depth, cloth, paw shape and perspective still require visual review.
