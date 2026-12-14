"""Check, repair and remeasure a capture. Keep independent check points out of the solver."""

from pathlib import Path
import json
import numpy as np
from capture import spans
from solve import norm
from constraints import BONES, validate
from source import digest

JOINTS = (0, 11, 12, 13, 14, 15, 16, 23, 24, 25, 26, 27, 28)
EDGES = (
    (11, 13, 0.225),
    (12, 14, 0.225),
    (13, 15, 0.21),
    (14, 16, 0.21),
    (23, 25, 0.335),
    (24, 26, 0.335),
    (25, 27, 0.35),
    (26, 28, 0.35),
)


def suspect(p, b, rate):
    h = b[:, 2]
    bad = p[:, :, 3] < 0.32
    for a, k, limit in EDGES:
        bad[:, k] |= norm(p[:, a, :2] - p[:, k, :2]) > h * limit
    acc = norm(np.diff(p[:, :, :2], n=2, axis=0)) / h[1:-1, None]
    bad[1:-1] |= acc > max(0.038, 0.074 * (30 / rate) ** 1.5)
    off = norm(p[:, 23:25, :2].mean(1) - b[:, :2]) > 0.132 * h
    bad[off] = True
    return bad


def repair(p, boxes, rate):
    # Score a trial on the affected interval plus both boundaries. Only trusted
    # samples outside that interval can supply endpoints. Never promote confidence.
    def energy(x):
        accel = norm(np.diff(x[:, :2], n=2, axis=0))
        return float(accel.sum() + np.abs(np.diff(x[:, 2], n=2)).sum() * h0)

    h0 = np.median(boxes[:, 2])
    out = p.copy()
    logs = []
    for iteration in range(2):
        bad = suspect(out, boxes, rate)
        changed = 0
        for k in JOINTS:
            for a, b in spans(bad[:, k]):
                if a == 0 or b == len(p) - 1 or (b - a + 1) > 0.24 * rate:
                    continue
                if (p[a : b + 1, k, 3] >= 0.999999).any():
                    continue
                lo = max(0, a - 3)
                hi = min(len(p), b + 4)
                src = out[lo:hi, k]
                trial = src.copy()
                trial[a - lo : b - lo + 1, :3] = np.linspace(
                    out[a - 1, k, :3], out[b + 1, k, :3], b - a + 3
                )[1:-1]
                before = energy(src)
                after = energy(trial)
                accept = after + 0.001 < before * 0.92
                if accept:
                    out[a : b + 1, k, :3] = trial[a - lo : b - lo + 1, :3]
                    out[a : b + 1, k, 3] = 0
                    changed += 1
                logs.append(
                    dict(
                        pass_number=iteration + 1,
                        joint=k,
                        frames=[a, b],
                        before=before,
                        after=after,
                        accepted=accept,
                    )
                )
        if not changed:
            break
    remaining = suspect(out, boxes, rate)
    return (
        out,
        logs,
        {str(k): spans(remaining[:, k]) for k in JOINTS if remaining[:, k].any()},
    )


def bounded(p, boxes, rate, alternate=None, locked=None):
    """Score each affected joint with local temporal and anatomical checks."""
    import hashlib

    out = p.copy()
    locked = p[..., 3] >= 0.999999 if locked is None else locked
    logs = []
    bad = suspect(p, boxes, rate)
    for k in JOINTS:
        for a, b in spans(bad[:, k] & ~locked[:, k]):
            sl = slice(a, b + 1)
            window = slice(max(0, a - 3), min(len(p), b + 4))
            center = slice(a - window.start, b + 1 - window.start)
            height = boxes[window, 2]

            def score(sample):
                flags = suspect(sample, boxes[window], rate)
                trajectory = sample[:, k, :3] / np.array([np.median(height)] * 2 + [1])
                jerk = norm(np.diff(trajectory, n=2, axis=0)).sum()
                return flags, float(jerk + 0.025 * flags[:, k].sum())

            def fingerprint(x):
                return hashlib.sha256(x.tobytes()).hexdigest()

            seen = {fingerprint(out[sl, k])}
            for step in (1, 2):
                sample = out[window].copy()
                trial = sample.copy()
                before, old = score(sample)
                reason = None
                if step == 1:
                    if alternate is None:
                        continue
                    trial[center, k] = alternate[sl, k]
                elif (
                    a == 0
                    or b == len(p) - 1
                    or b - a + 1 > 0.24 * rate
                    or before[center.start - 1, k]
                    or before[center.stop, k]
                ):
                    reason = "unsupported gap"
                else:
                    trial[center, k, :3] = np.linspace(
                        out[a - 1, k, :3], out[b + 1, k, :3], b - a + 3
                    )[1:-1]
                    trial[center, k, 3] = 0
                key = fingerprint(trial[center, k])
                after, new = score(trial)
                if reason is None:
                    if key in seen:
                        reason = "repeated proposal"
                    elif np.any(after & ~before):
                        reason = "new warning"
                    elif not new < old - 0.0001:
                        reason = "no improvement"
                logs.append(
                    dict(
                        pass_number=step,
                        joint=k,
                        frames=[a, b],
                        before=old,
                        after=new,
                        accepted=reason is None,
                        hash=key,
                        method="alternate crop" if step == 1 else "interpolation",
                        reason=reason or "improved",
                    )
                )
                if reason:
                    break
                seen.add(key)
                out[sl, k] = trial[center, k]
                if not after[center, k].any():
                    break
    remaining = suspect(out, boxes, rate)
    return (
        out,
        logs,
        {str(k): spans(remaining[:, k]) for k in JOINTS if remaining[:, k].any()},
    )


def read_pose(job, m, ids=None):
    with np.load(job / "pose.npz", allow_pickle=False) as f:
        p, b, names = f["pose"], f["boxes"], f["ids"].tolist()
        if str(f["source"]) != m["sha256"] or (ids is not None and ids != names):
            raise ValueError("Different source or track order in " + str(job))
        dims = (m["frames"], len(names))
        if (
            p.shape != dims + (33, 4)
            or b.shape != dims + (3,)
            or not (np.isfinite(p).all() and np.isfinite(b).all())
            or (b[:, :, 2] < 32).any()
        ):
            raise ValueError("Invalid pose archive")
        return p, b, names


def approved_rig(job, name, m):
    with np.load(job / (name + ".npz"), allow_pickle=False) as f:
        if (
            str(f["pose_hash"]) != digest(job / "pose.npz")
            or str(f["source"]) != m["sha256"]
            or str(f["rate"]) != m["rate"]
        ):
            raise ValueError("Unrelated or stale approved motion")
        keys = {k: f[k] for k in BONES}
        validate(keys, m["frames"])
        return keys, bool(f.get("formation", False))


def checks(path, m, ids):
    result = {i: [] for i in ids}
    if path:
        doc = json.loads(Path(path).read_text())
        if doc["source"] != m["sha256"]:
            raise ValueError("Check points belong to a different clip")
        seen = set()
        for f, who, k, x, y in doc["points"]:
            if (
                not (
                    type(f) is int
                    and type(k) is int
                    and who in ids
                    and 0 <= f < m["frames"]
                    and 0 <= k < 33
                    and 0 <= x < m["width"]
                    and 0 <= y < m["height"]
                )
                or (f, who, k) in seen
            ):
                raise ValueError("Invalid or repeated check point")
            result[who].append((f, k, x, y))
            seen.add((f, who, k))
    return result


def evaluate(p, labels, h):
    if not labels:
        return None
    f, k, x, y = np.array(labels).T
    f, k = f.astype(int), k.astype(int)
    err = norm(p[f, k, :2] - np.c_[x, y])
    fraction = err / h[f]
    return dict(
        points=len(f),
        frames=len(set(f)),
        mean_px=float(err.mean()),
        p95_px=float(np.percentile(err, 95)),
        pck05=float(np.mean(fraction <= 0.05)),
        joint_px={str(j): float(err[k == j].mean()) for j in np.unique(k)},
    )


def wins(new, old):
    if not new or not old or new["frames"] < 3 or new["points"] < 12:
        return False
    return (
        new["mean_px"] <= old["mean_px"]
        and new["p95_px"] <= old["p95_px"]
        and new["pck05"] >= old["pck05"]
        and all(v <= old["joint_px"][k] for k, v in new["joint_px"].items())
    )


def agreement(p, reference, boxes):
    error = norm(p[:, JOINTS, :2] - reference[:, JOINTS, :2]) / boxes[:, 2, None]
    return dict(
        mean_fraction=float(error.mean()),
        pck05=float(np.mean(error <= 0.05)),
        joint_pck05={
            str(k): float(np.mean(error[:, i] <= 0.05)) for i, k in enumerate(JOINTS)
        },
        mismatch_intervals=spans((error > 0.1).any(1)),
    )


def revisit(job, m, p, boxes, ids, rate, model, edits=None):
    """Retry failed observations with a shifted, mirrored crop on the original timeline."""
    import cv2
    from capture import model as predictor
    from scipy.ndimage import gaussian_filter1d

    out = p.copy()
    masks = np.stack(
        [
            suspect(a, b, rate)
            for a, b in zip(p.transpose(1, 0, 2, 3), boxes.transpose(1, 0, 2))
        ],
        axis=1,
    )
    masks &= p[..., 3] < 0.999999
    masks[:, :, [i for i in range(33) if i not in JOINTS]] = False
    if edits:
        manual = json.loads(Path(edits).read_text())
        for name, lo, hi in manual.get("hide", []):
            masks[lo : hi + 1, ids.index(name)] = False
        for name, i, k, *_ in manual.get("set", []):
            masks[i, ids.index(name), k] = False
    retry = masks.any(axis=2)
    if retry.any():
        predict = predictor(model)
        cap = cv2.VideoCapture(str(job / "source.mp4"))
        try:
            for i in range(len(p)):
                if not cap.grab():
                    raise ValueError("Incomplete decode during retry")
                if not retry[i].any():
                    continue
                im = cap.retrieve()[1]
                for j in np.flatnonzero(retry[i]):
                    x, y, h = boxes[i, j]
                    alt = predict(im, [x, y - 0.032 * h, h * 0.94], True)
                    if not np.isfinite(alt).all():
                        continue
                    # Reject another actor even when individual joint confidence is high.
                    center = alt[23:25, :2].mean(0)
                    if (
                        norm(center - [x, y]) > 0.12 * h
                        or np.median(alt[[11, 12, 23, 24], 3]) < 0.68
                    ):
                        continue
                    if (
                        norm(center - [x, y])
                        > np.min(norm(center - boxes[i, :, :2])) + 0.028 * h
                    ):
                        continue
                    dist = norm(alt[:, :2] - p[i, j, :, :2]) / h
                    ok = (
                        masks[i, j]
                        & (alt[:, 3] > 0.62)
                        & (dist < 0.105)
                        & (alt[:, 3] > p[i, j, :, 3] + 0.18)
                    )
                    ok &= (
                        (alt[:, 0] >= 0)
                        & (alt[:, 0] < m["width"])
                        & (alt[:, 1] >= 0)
                        & (alt[:, 1] < m["height"])
                    )
                    out[i, j, ok] = alt[ok]
        finally:
            cap.release()
    accepted = out[..., 3] != p[..., 3]
    # Blend only changed samples. Endpoints outside a retry remain bit-identical.
    filt = gaussian_filter1d(
        out[..., :3], max(0.46, 0.023 * rate), axis=0, mode="nearest"
    )
    out[..., :3][accepted] = filt[accepted]
    return out, {
        n: dict(
            requested_frames=int(retry[:, j].sum()),
            rescued_points=int(accepted[:, j].sum()),
            accepted_frames=spans(accepted[:, j].any(1)),
        )
        for j, n in enumerate(ids)
    }


def select_poses(
    job, m, baseline=None, labels=None, retry_model=None, edits=None, refine=False
):
    from fractions import Fraction

    rate = float(Fraction(m["rate"]))
    p, b, ids = read_pose(job, m)
    if baseline:
        if baseline.resolve() == job.resolve():
            raise ValueError("Keep the approved job separate")
        ref, box, _ = read_pose(baseline, m, ids)
    checks_by_id = checks(labels, m, ids)
    revised, extra = (
        revisit(job, m, p, b, ids, rate, retry_model, edits) if retry_model else (p, {})
    )
    chosen, chosen_boxes = p.copy(), b.copy()
    manual = json.loads(Path(edits).read_text()) if edits else {}
    tracking = job / "tracking.json"
    disputed = {}
    if tracking.exists():
        info = json.loads(tracking.read_text())
        if info["source"] != m["sha256"]:
            raise ValueError("Stale automatic tracking report")
        disputed = info.get("disputed", {})
    proposals = p.copy()
    details = {}
    for j, name in enumerate(ids):
        edits_at = [[f, k] for who, f, k, *_ in manual.get("set", []) if who == name]
        if refine:
            locked = p[:, j, :, 3] >= 0.999999
            for who, lo, hi in manual.get("hide", []):
                if who == name:
                    locked[lo : hi + 1] = True
            proposal, attempts, gaps = bounded(
                p[:, j], b[:, j], rate, revised[:, j] if retry_model else None, locked
            )
        else:
            proposal, attempts, gaps = repair(revised[:, j], b[:, j], rate)
        proposals[:, j] = proposal
        scale = box[:, j, 2] if baseline else b[:, j, 2]
        points = checks_by_id[name]
        original = evaluate(p[:, j], points, scale)
        after = evaluate(proposal, points, scale)
        improved = not points or wins(after, original)
        candidate = proposal if improved else p[:, j]
        standard_fallback = False
        if refine:
            # Local smoothness alone cannot establish fidelity. Require
            # independent evidence before replacing the standard repair.
            standard, _, standard_gaps = repair(revised[:, j], b[:, j], rate)
            standard_score = evaluate(standard, points, scale)
            if not points or not wins(after, standard_score):
                standard_fallback = True
                improved = not points or wins(standard_score, original)
                candidate = standard if improved else p[:, j]
                gaps = standard_gaps
        if not improved:
            old_flags = suspect(candidate, b[:, j], rate)
            gaps = {
                str(k): spans(old_flags[:, k]) for k in JOINTS if old_flags[:, k].any()
            }
        score = evaluate(candidate, points, scale)
        entry = dict(
            edited=edits_at,
            auto=original,
            repaired=after,
            correction_kept=improved and not standard_fallback,
            standard_fallback=standard_fallback,
            candidate_score=score,
            redetection=extra.get(name),
            retries=attempts,
            review=gaps,
            selected="automatic",
        )
        if baseline:
            old = evaluate(ref[:, j], points, scale)
            fidelity = agreement(candidate, ref[:, j], box[:, j])
            entry.update(approved=old, agreement=fidelity)
            if (
                not wins(score, old)
                or fidelity["mismatch_intervals"]
                or gaps
                or disputed.get(name)
            ):
                chosen[:, j], chosen_boxes[:, j] = ref[:, j], box[:, j]
                entry["selected"] = "approved"
            else:
                chosen[:, j] = candidate
        else:
            chosen[:, j] = candidate
        if entry["selected"] == "approved":
            entry["reasons"] = [
                reason
                for flag, reason in (
                    (not wins(score, old), "reference check"),
                    (bool(fidelity["mismatch_intervals"]), "joint divergence"),
                    (bool(gaps or disputed.get(name)), "unresolved"),
                )
                if flag
            ]
        details[name] = entry
    np.savez_compressed(
        job / "candidate.npz",
        pose=p,
        proposal=proposals,
        boxes=b,
        ids=ids,
        source=m["sha256"],
    )
    np.savez_compressed(
        job / "pose.npz", pose=chosen, boxes=chosen_boxes, ids=ids, source=m["sha256"]
    )
    return chosen, chosen_boxes, ids, details


def motion(
    job,
    m,
    formation,
    baseline=None,
    labels=None,
    retry_model=None,
    edits=None,
    refine=False,
):
    from fractions import Fraction
    from constraints import correct, measure, no_regression, angles
    from solve import solve
    import stage

    rate = float(Fraction(m["rate"]))
    p, boxes, ids, details = select_poses(
        job, m, baseline, labels, retry_model, edits, refine
    )
    report = dict(
        candidate_hash=digest(job / "candidate.npz"),
        source=m["sha256"],
        rate=m["rate"],
        frames=len(p),
        formation=formation,
        tracks=details,
        pose_hash=digest(job / "pose.npz"),
        refine=refine,
        comparison="approved job" if baseline else "internal checks only",
    )
    warnings = []
    report["regressions"] = []
    meta = job / "tracking.json"
    if meta.exists():
        info = json.loads(meta.read_text())
        if info["source"] != m["sha256"]:
            raise ValueError("Stale automatic tracking report")
        report["detection"] = info
        for name, intervals in info.get("disputed", {}).items():
            if name in details and intervals:
                details[name]["identity"] = intervals
                warnings.append(name + " has disputed identity assignments")
    if len(ids) > 1:
        report["overlap"] = {}
        for i in range(len(ids)):
            for j in range(i):
                scale = np.minimum(boxes[:, i, 2], boxes[:, j, 2])
                delta = norm(p[:, i, JOINTS, :2] - p[:, j, JOINTS, :2])
                match = np.median(delta, axis=1) < 0.038 * scale
                if match.any():
                    report["overlap"][ids[j] + "/" + ids[i]] = spans(match)
                    if any(
                        hi - lo + 1 >= max(2, 0.1 * rate) for lo, hi in spans(match)
                    ):
                        warnings.append(
                            ids[j] + "/" + ids[i] + " may share the same detected body"
                        )
    if formation:
        tracks = stage.paths(p, boxes, rate)
        report["order"] = []
        for frame, line in enumerate(tracks):
            order = [ids[k] for k in np.argsort(line[:, 0])]
            if not report["order"] or report["order"][-1]["ids"] != order:
                report["order"].append(dict(frame=frame, ids=order))
        if len(ids) > 1:
            distance = np.stack(
                [
                    norm(tracks[:, i] - tracks[:, j])
                    for j in range(len(ids))
                    for i in range(j)
                ]
            )
            report["closest_roots_m"] = float(distance.min())
            if distance.min() < 0.48:
                warnings.append("Inspect overlapping performers")
            if refine:
                for i, name in enumerate(ids):
                    for k in range(i):
                        near = norm(tracks[:, i] - tracks[:, k]) < 0.85
                        if near.any():
                            report.setdefault("interactions", {})[
                                ids[k] + "/" + name
                            ] = spans(near)
                if report.get("interactions"):
                    warnings.append("Inspect possible contact between performers")
    for j, name in enumerate(ids):
        a, b = p[:, j], boxes[:, j]
        h = b[:, 2]
        detail = details[name]
        keys = solve(a, b, rate, False, spatial=formation)
        if formation:
            stage.place(keys, tracks[:, j])
        detail["solve"] = "automatic"
        if baseline:
            old, is_stage = approved_rig(baseline, name, m)
            if is_stage and not formation:
                raise ValueError("Use --formation to retain an approved stage path")
            detail["original_rig"] = measure(old, a, h, rate)
            if formation and not is_stage:
                stage.place(old, tracks[:, j])
            previous = measure(old, a, h, rate)
            score = measure(keys, a, h, rate)
            detail.update(approved_rig=previous, automatic_rig=score)
            if not no_regression(score, previous):
                detail["solve"] = "approved"
                keys = old
        protected = np.zeros(len(p), bool)
        for pair, spans_ in report.get("interactions", {}).items():
            if name in pair.split("/"):
                for start, end in spans_:
                    protected[start : end + 1] = True
        if refine:
            standard, standard_log = correct(
                {k: v.copy() for k, v in keys.items()}, a, h, rate
            )
        keys, log = correct(keys, a, h, rate, refine=refine, protected=protected)
        if refine:
            if not no_regression(log["after"], standard_log["after"]):
                detail["discarded_support_trial"] = log
                keys, log = standard, standard_log
            else:
                detail["standard_metrics"] = standard_log["after"]
        detail["rig"] = log
        detail["provenance"] = dict(
            pose=detail["selected"],
            rig=detail["solve"],
            accepted=[k for k, v in log["trials"].items() if v["accepted"]],
        )
        detail["turn_range_deg"] = float(np.degrees(np.ptp(stage.heading(a, h, rate))))
        detail["flight_candidates"] = spans(stage.airborne(a, h, rate) > 0.035)
        detail["angular_alerts"] = spans(np.r_[False, angles(keys) > 85])
        if baseline and not no_regression(log["after"], detail["original_rig"]):
            report["regressions"].append(name)
        if detail["selected"] == "automatic":
            tracking = report.get("detection", {}).get("tracks", {}).get(name, {})
            if any(
                hi - lo + 1 > 0.28 * rate
                for lo, hi in tracking.get("missed_intervals", [])
            ):
                warnings.append(name + " has an extended detection gap")

            if any(
                end - start + 1 >= rate * 0.15
                for intervals in detail["review"].values()
                for start, end in intervals
            ):
                warnings.append(name + " has an unresolved landmark interval")
        if (
            log["after"]["body_frames"]
            or log["after"]["floor_mm"] > 8
            or log["after"]["flip_frames"]
            or log["after"]["length_range_mm"] > 1
        ):
            warnings.append(name + " needs a physical check")
        np.savez_compressed(
            job / (name + ".npz"),
            source=m["sha256"],
            rate=m["rate"],
            formation=formation,
            pose_hash=digest(job / "pose.npz"),
            **keys,
        )
        detail["rig_hash"] = digest(job / (name + ".npz"))
        print(name, detail["selected"], detail["solve"], log["after"], flush=True)
    report["warnings"] = warnings
    report["status"] = (
        "rejected" if report["regressions"] else ("review" if warnings else "checked")
    )
    (job / "qa.json").write_text(json.dumps(report, indent=2, allow_nan=False))
    return report
