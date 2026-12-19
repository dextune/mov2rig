"""Optional fixed-proportion upper-body proposal for a symmetric humanoid.

All positions use the solver's world axes. The caller supplies the trusted rest
dimensions, never dimensions estimated from the animation being checked.
"""

from dataclasses import dataclass
import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.optimize import minimize
from scipy.spatial.transform import Rotation
from solve import X, Y, Z, around, axes, parallel, col, dot, norm, unit
from constraints import SIDES, consistent
from gestures import contact_windows


@dataclass(frozen=True)
class Profile:
    upper: float = 0.25
    lower: float = 0.223
    half_width: float = 0.166
    socket_y: float = 0
    socket_z: float = 0
    pad: float = 0.055
    tip: float = 0.05
    head_radius: float = 0.20
    torso_radius: float = 0.135
    eye: tuple = (0.0, 0.025, 0.16)
    thigh: float = 0.36
    shin: float = 0.343
    socket_travel: float = 0.0

    def __post_init__(self):
        if (
            len(self.eye) != 3
            or not np.isfinite(
                [
                    self.upper,
                    self.lower,
                    self.half_width,
                    self.socket_y,
                    self.socket_z,
                    self.pad,
                    self.tip,
                    self.head_radius,
                    self.torso_radius,
                    *self.eye,
                    self.thigh,
                    self.shin,
                    self.socket_travel,
                ]
            ).all()
            or min(
                self.upper,
                self.lower,
                self.half_width,
                self.pad,
                self.head_radius,
                self.torso_radius,
                self.thigh,
                self.shin,
            )
            <= 0
            or min(self.tip, self.socket_travel) < 0
        ):
            raise ValueError("Invalid rest profile")

    @property
    def length(self):
        return self.upper + self.lower

    def sockets(self, chest, rotation):
        offsets = np.array(
            [[sign * self.half_width, self.socket_y, self.socket_z] for sign in (1, -1)]
        )
        return chest[:, None] + offsets @ rotation.transpose(0, 2, 1)


ROBOT = Profile()


def rest_check(keys, profile=ROBOT):
    """Check absolute lengths and chest-local sockets on every frame, including frame zero."""
    chest = keys["chest"]
    sockets = profile.sockets(
        chest[:, :3], Rotation.from_quat(chest[:, 3:]).as_matrix()
    )
    errors = {}
    for k, s in enumerate(SIDES):
        shift = norm(keys["arm" + s][:, :3] - sockets[:, k])
        errors["socket" + s] = np.maximum(0, shift - profile.socket_travel)
        for a, b, length in (
            ("arm", "fore", profile.upper),
            ("fore", "hand", profile.lower),
            ("thigh", "shin", profile.thigh),
            ("shin", "boot", profile.shin),
        ):
            actual = norm(keys[b + s][:, :3] - keys[a + s][:, :3])
            errors[a + s] = abs(actual - length)
    worst = np.stack(list(errors.values()))
    if not np.isfinite(worst).all():
        raise ValueError("Nonfinite body dimensions")
    i, f = np.unravel_index(np.argmax(worst), worst.shape)
    return dict(
        ok=bool(worst.max() <= profile.length * 1e-4),
        max_error=float(worst.max()),
        joint=list(errors)[i],
        frame=int(f),
    )


def ramp(a, b, x):
    u = np.clip((x - a) / (b - a), 0, 1)
    return u * u * (3 - 2 * u)


def mix(a, b, amount):
    return a + (b - a) * col(amount)


def smooth(x, rate, seconds):
    return gaussian_filter1d(x, max(0.15, seconds * rate), axis=0, mode="nearest")


def adaptive(path, confidence, rate):
    """Keep a fast trusted accent while damping uncertain frame-to-frame changes."""
    speed = (
        norm(np.gradient(path[..., :2], axis=0)) * rate
        if len(path) > 1
        else np.zeros_like(confidence)
    )
    support = ramp(0.14, 0.72, confidence)
    fast = ramp(0.24, 1.9, smooth(speed, rate, 0.022)) * support
    y = mix(
        smooth(path, rate, 0.038),
        smooth(path, rate, 0.014),
        0.15 + 0.35 * support + 0.49 * fast,
    )
    return y + (y - smooth(y, rate, 0.045)) * col(0.10 * support + 0.27 * fast), fast


def shift(x, rate, seconds):
    return x[np.clip(np.arange(len(x)) + round(rate * seconds), 0, len(x) - 1)]


def swivel(spine, body, d, high, contact, side, rate):
    """Let the chest lead lateral motion, with recoil on a release."""
    extension = smooth(np.tanh(4 * d[:, :, 0].sum(1)), rate, 0.04)
    swing = shift(extension, rate, 0.033) - smooth(extension, rate, 0.12)
    lift = smooth(ramp(-0.028, 0.145, d[:, :, 1]) * (1 - contact[:, None]), rate, 0.038)
    lift = np.maximum(lift, high)
    asymmetric = shift(lift[:, 0] - lift[:, 1], rate, 0.033)
    beat = np.gradient(d[:, :, 1].mean(1)) * rate if len(d) > 1 else np.zeros(len(d))
    roll = 0.23 * asymmetric - 0.08 * extension - 0.08 * swing + 0.23 * side
    yaw = 0.073 * extension + 0.105 * swing + 0.20 * side
    recoil = (
        -0.088 * np.tanh(0.72 * smooth(beat, rate, 0.04))
        - 0.21 * contact
        - 0.07 * lift.mean(1)
    )
    tilt = around(Z, roll) @ around(X, recoil)
    s = unit(spine * [1.18, 1.0, 1.14] + 0.4 * (spine - smooth(spine, rate, 0.11)))
    up = (tilt @ s[..., None])[..., 0]
    turned = tilt @ around(Y, yaw) @ body
    return up, axes(turned[:, :, 0], unit(0.70 * up + 0.30 * turned[:, :, 1]))


def solve_arms(
    socket,
    goal,
    hint,
    head,
    torso,
    profile,
    rate,
    weight,
    confidence,
    fast,
    contact,
    body,
):
    """Initialize analytic two-link IK, then optimize unit directions over time."""
    a, b = profile.upper, profile.lower
    length = a + b
    direction = unit(goal - socket)
    direction = np.where(col(norm(direction) < 0.5), -Y, direction)
    distance = np.clip(
        norm(goal - socket), abs(a - b) + 0.001 * min(a, b), length * 0.999
    )
    axis = hint - socket
    pole = axis - direction * col(dot(axis, direction))
    pole = (
        smooth(pole, rate, 0.031)
        + (0.04 * length) * body[:, None, :, 0] * np.array([1.0, -1.0])[None, :, None]
        - 0.06 * length * Y
    )
    pole = unit(pole - direction * col(dot(pole, direction)))
    fallback = np.cross(direction, np.eye(3)[np.argmin(abs(direction), axis=-1)])
    pole = np.where(col(norm(pole) < 0.5), unit(fallback), pole)
    along = (a * a - b * b + distance**2) / (2 * distance)
    elbow = (
        socket
        + direction * col(along)
        + pole * col(np.sqrt(np.maximum(0, a * a - along**2)))
    )
    wrist = socket + direction * col(distance)
    initial = np.stack([unit(elbow - socket), unit(wrist - elbow)], 2)
    # Normalize temporal penalties to seconds. Both arms share the same contact loss.
    dt = rate / 30
    acc = (
        col(0.65 + 2.35 * (1 - fast) ** 2 + 1.7 * (1 - confidence))[1:-1]
        * [1.0, 1.0, 1.7]
        * dt**4
    )
    drag = col(0.042 + 0.10 * (1 - fast))[1:] * dt**2
    separation = profile.pad * 2

    def cost(x):
        raw = x.reshape(initial.shape)
        lengths = np.maximum(col(norm(raw)), 1e-9)
        directions = raw / lengths
        u, v = directions[:, :, 0], directions[:, :, 1]
        e = socket + a * u
        w = e + b * v
        loss = 0.0

        def residual(diff, importance):
            nonlocal loss
            gradient = diff * importance
            loss += np.sum(diff * gradient)
            return gradient

        ge = residual(e - hint, 0.65)
        gw = residual(w - goal, weight)
        for pos, g in ((e, ge), (w, gw)):
            tension = residual(np.diff(pos, 2, axis=0), acc)
            g[2:] += tension
            g[1:-1] -= 2 * tension
            g[:-2] += tension
            velocity = np.diff(pos, axis=0)
            # Penalize only implausibly fast single-frame reversals. The
            # threshold is a fraction of arm length per second.
            limit = (9.0 if pos is e else 11.5) * length / rate
            excess = np.maximum(0, norm(velocity) - limit)
            damping = residual(velocity, drag) + unit(velocity) * col(
                residual(excess, 12.0 * dt**2)
            )
            g[1:] += damping
            g[:-1] -= damping
        twist = residual(np.diff(e - w, 2, axis=0), 0.53 * dt**4)
        for g, sign in ((ge, 1), (gw, -1)):
            g[2:] += sign * twist
            g[1:-1] -= 2 * sign * twist
            g[:-2] += sign * twist

        def outside(point, center, radius, importance):
            delta = point - center[:, None]
            return unit(delta) * residual(
                col(np.minimum(0, norm(delta) - radius)), importance
            )

        for center, radius in (
            (head, profile.head_radius),
            (torso, profile.torso_radius),
        ):
            ge += outside(e, center, radius + 0.80 * profile.pad, 14.0)
            gw += outside(w, center, radius + profile.pad, 18.0)
            mid = outside(0.5 * (e + w), center, radius + 0.88 * profile.pad, 10.0)
            ge += mid * 0.5
            gw += mid * 0.5
        end = w + profile.tip * v
        gp = outside(end, head, profile.head_radius + profile.pad, 26.0)
        gp += outside(end, torso, profile.torso_radius + profile.pad, 30.0)
        diff = end[:, 0] - end[:, 1]
        error = norm(diff) - separation
        push = unit(diff) * col(residual(error, 16 * np.where(error < 0, 1.0, contact)))
        gp += np.stack([push, -push], 1)
        gw += gp
        g = np.stack([(ge + gw) * a, gw * b + gp * profile.tip], 2)
        g = (g - directions * col(dot(directions, g))) / lengths
        g += directions * residual(lengths - 1, 1.4 * length**2)
        return loss / length**2, 2 * g.ravel() / length**2

    result = minimize(
        cost,
        initial.ravel(),
        method="L-BFGS-B",
        jac=True,
        options=dict(maxiter=450, ftol=1.0e-8, gtol=2.0e-5),
    )
    if not np.isfinite(result.fun) or not np.isfinite(result.x).all():
        raise ValueError("Invalid arm fit")
    out = unit(result.x.reshape(initial.shape))
    e = socket + a * out[:, :, 0]
    return (
        e,
        e + b * out[:, :, 1],
        dict(converged=bool(result.success), iterations=int(result.nit)),
    )


def follow_twist(axis, guide, original, rate):
    """Constrain the new Y axis and retain the reference roll around it.

    Parallel transport on a different arm path can accumulate half a turn.
    Resolve the free twist against the old local X and Z, skipping singular
    reversed directions, so an interval can return to its parent cleanly.
    """
    basis = parallel(axis, guide)
    delta = basis.transpose(0, 2, 1) @ original
    x = delta[:, 0, 0] + delta[:, 2, 2]
    y = delta[:, 0, 2] - delta[:, 2, 0]
    valid = np.hypot(x, y) > 0.12
    if not valid.any():
        return basis
    twist = np.unwrap(np.arctan2(y[valid], x[valid]))
    angle = np.interp(np.arange(len(basis)), np.flatnonzero(valid), twist)
    return basis @ around(Y, smooth(angle, rate, 0.054))


def propose(keys, p, boxes, rate, profile=ROBOT, contacts=None):
    """Return a new rig and diagnostics. No time keys, character IDs or decisions are inferred from names."""
    before = rest_check(keys, profile)
    if not before["ok"]:
        raise ValueError("Input disagrees with rest profile: " + str(before))
    out = {k: v.copy() for k, v in keys.items()}

    def pos(k):
        return keys[k][:, :3].astype(float)

    def rotation(k):
        return Rotation.from_quat(keys[k][:, 3:]).as_matrix()

    def put(k, x, r):
        out[k] = np.c_[x, consistent(Rotation.from_matrix(r).as_quat())].astype(
            keys[k].dtype
        )

    def carry(k, parent, delta):
        if k in keys:
            put(
                k,
                out[parent][:, :3]
                + (delta @ (pos(k) - pos(parent))[..., None])[..., 0],
                delta @ rotation(k),
            )

    h = smooth(boxes[:, 2], rate, 0.06)
    length = profile.length
    signs = np.array([1.0, -1.0])[None, :, None]

    def measured(i):
        q = p[:, i : i + 2, :3] - p[:, 11:13, :3]
        return np.concatenate(
            [q[..., :2] * [1.0, -1.0] / h[:, None, None], q[..., 2:]], -1
        )

    confidence = np.minimum(p[:, 15:17, 3], p[:, 11:13, 3])
    d, fast = adaptive(measured(15), confidence, rate)
    e, _ = adaptive(measured(13), p[:, 13:15, 3], rate)
    eyes = p[:, [2, 5], :2].mean(1)
    gap = smooth((eyes[:, None, 1] - p[:, 15:17, 1]) / h[:, None], rate, 0.016)
    if contacts is None:
        contacts = contact_windows(p, boxes, rate)
    if np.shape(contacts) != (len(p),) or np.asarray(contacts).dtype != bool:
        raise ValueError("Expected one boolean contact cue per frame")
    contact = smooth(np.asarray(contacts, float), rate, 0.032)
    offset = (p[:, 15:17, 0].mean(1) - p[:, 11:13, 0].mean(1)) / h
    side = smooth(
        contact * np.tanh(offset * 14) * ramp(-0.085, 0.018, d[:, :, 1].mean(1)),
        rate,
        0.04,
    )
    high = (
        ramp(-0.073, -0.004, gap)
        * ramp(-0.036, 0.05, d[:, :, 1])
        * (1 - contact[:, None])
    )
    reach = ramp(0.14, 0.26, abs(d[:, :, 0])) * ramp(0.16, 0.036, abs(d[:, :, 1]))
    root = pos("pelvis")
    spine = pos("chest") - root
    chest_rotation = rotation("chest")
    # Brief edge-on orientation jumps should not jerk the arm sockets. Smooth
    # only the affected chest axes, never crossfade root motion or foot contacts.
    jitter = norm(np.diff(chest_rotation[:, :, 0], axis=0)) * rate > 30
    if jitter.any():
        flagged = np.r_[jitter, False] | np.r_[False, jitter]
        lateral = chest_rotation[:, :, 0].copy()
        lateral[flagged] = smooth(lateral, rate, 0.042)[flagged]
        chest_rotation = axes(lateral, chest_rotation[:, :, 1])
    up, body = swivel(unit(spine), chest_rotation, d, high, contact, side, rate)
    # A lifted far shoulder can disappear behind a large head during a
    # forward lean. Bring that shoulder around the chest, never away from it.
    blocked = (
        ramp(0.23, 0.52, -body[:, 1, 2])[:, None]
        * high
        * ramp(0.4, 0.86, body[:, None, 2, 2])
    )
    blocked = smooth(blocked, rate, 0.036)
    swivel_angle = 0.40 * (blocked[:, 1] - blocked[:, 0])
    body = around(Y, swivel_angle) @ body
    chest = root + up * col(norm(spine))
    put("chest", chest, body)
    delta = body @ rotation("chest").transpose(0, 2, 1)
    if "core" in keys:
        put("core", root + (chest - root) * 0.39, axes(body[:, :, 0], up))
    neck = pos("head") - pos("chest")
    lag = (shift(up, rate, -0.065) - up) * 0.32
    neck_dir = unit(
        0.56 * up
        + 0.44 * unit(neck)
        + lag
        - 0.21 * col(side) * X
        - 0.12 * col(contact) * Z
        - 0.17 * col(blocked.max(1)) * Z
    )
    head = chest + neck_dir * col(norm(neck))
    follow = around(Z, -0.18 * side - 0.14 * up[:, 0]) @ around(
        Y, 0.085 * side - 0.10 * lag[:, 0]
    )
    put("head", head, follow @ rotation("head"))
    if "neck" in keys:
        put(
            "neck",
            mix(chest, head, np.full(len(p), 0.46)),
            axes(rotation("head")[:, :, 0], neck_dir),
        )
    for s in SIDES:
        carry("ear" + s, "head", follow)
        carry("clavicle" + s, "chest", delta)
    socket = profile.sockets(chest, body)
    bend = dot(unit(e * [1.69, 1.69, 0.86]), unit((d - e) * [1.69, 1.69, 0.86]))
    opened = ramp(0.09, 0.81, smooth(bend, rate, 0.023))
    accent = np.maximum(high, reach)
    setup = smooth(np.maximum(0, shift(accent, rate, 0.10) - accent), rate, 0.028) * (
        1 - opened
    )
    stretch = np.maximum(
        reach,
        ramp(0.177, 0.268, norm(d[:, :, :2]))
        * ramp(0.32, 0.10, abs(d[:, :, 2]))
        * ramp(-0.331, -0.105, d[:, :, 1]),
    ) * (0.73 + 0.27 * opened)
    path = np.empty_like(d)
    path[:, :, 0] = d[:, :, 0] * (3.4 + 0.31 * reach + 0.32 * fast)
    path[:, :, 1] = d[:, :, 1] * (3.24 + 0.41 * fast + 0.25 * high)
    path[:, :, 2] = 0.78 * np.tanh(4.9 * d[:, :, 2]) * (1 - 0.69 * reach)
    extent = np.minimum(
        0.895 + 0.103 * opened - 0.22 * setup, norm(path) * (0.80 + 0.20 * opened)
    )
    extent += stretch * (1.045 + 0.081 * reach - extent)
    goal = socket + length * unit(path) * col(extent)
    signed = (p[:, 15:17, 0] - eyes[:, None, 0]) / h[:, None]
    lateral = np.tanh(
        8.4 * smooth(signed, rate, 0.038) + 2.6 * signs[:, :, 0] * body[:, None, 0, 0]
    )
    raised = goal.copy()
    raised[:, :, 1] = (
        head[:, 1, None]
        + profile.eye[1]
        + length * np.clip(0.25 + gap * 3.6, 0.11, 0.56)
    )
    raised[:, :, 0] = head[:, 0, None] + lateral * (
        profile.head_radius
        + 0.87 * profile.pad
        + 0.17 * length * ramp(0.095, 0.27, abs(signed))
    )
    raised[:, :, 2] = head[:, 2, None] + length * (
        0.27 + 0.46 * (1 - abs(lateral)) + 0.14 * np.tanh(5 * d[:, :, 2])
    )
    raised[:, :, 2] += 0.51 * length * blocked
    goal = mix(goal, raised, high)
    low = ramp(-0.045, -0.16, d[:, :, 1].mean(1))
    lat, vertical, front = [body[:, None, :, k] for k in range(3)]
    meet = (
        socket.mean(1, keepdims=True)
        + (profile.pad * signs + 0.09 * length * col(side)[:, None]) * lat
    )
    lift = 0.11 + 0.49 * abs(side) - 0.43 * low
    meet += length * (
        col(lift)[:, None] * vertical + col(0.92 - 0.075 * abs(side))[:, None] * front
    )
    goal = mix(goal, meet, contact[:, None])
    torso = 0.49 * root + 0.51 * chest
    for center, radius in [(torso, profile.torso_radius), (head, profile.head_radius)]:
        diff = goal - center[:, None]
        distance = norm(diff[:, :, :2])
        clearance = radius + profile.pad
        need = np.sqrt(np.maximum(0, clearance**2 - distance**2))
        sign = np.tanh(5 * (smooth(diff[:, :, 2], rate, 0.035) / length + 0.18))
        sign += (1 - sign) * np.maximum(high, contact[:, None])
        goal[:, :, 2] += (
            sign
            * np.maximum(0, need - abs(diff[:, :, 2]))
            * (1 - 0.89 * contact[:, None])
        )
    base = np.stack([pos("fore" + s) - pos("arm" + s) for s in SIDES], 1)
    pole = unit(0.39 * unit(base) + 0.61 * unit(e * [1.73, 1.73, 1.0]))
    pole = unit(pole + 0.28 * col(fast) * (shift(pole, rate, 0.033) - pole))
    pole = mix(pole, unit(goal - socket), 0.8 * stretch)
    pole = mix(
        pole,
        unit(unit(goal - socket) + lateral[..., None] * X * 0.33 - 0.16 * Y),
        high * 0.81,
    )
    pole = mix(
        pole,
        unit(meet - socket + 0.24 * length * signs * lat - 0.29 * length * vertical),
        contact[:, None],
    )
    weight = col(
        1 + 0.65 * fast + 0.6 * high + 0.75 * stretch + 0.45 * contact[:, None]
    ) * [3.0, 3.45, 1.03]
    weight[:, :, 1] += 3 * high
    weight[:, :, 2] += 4.5 * blocked
    weight += col(contact)[:, None] * [3.0, 4.0, 7.0]
    elbow, wrist, fit = solve_arms(
        socket,
        goal,
        socket + profile.upper * pole,
        head,
        torso,
        profile,
        rate,
        weight,
        confidence,
        fast,
        contact,
        body,
    )
    for k, s in enumerate(SIDES):
        sh, el, w = socket[:, k], elbow[:, k], wrist[:, k]
        put(
            "arm" + s,
            sh,
            follow_twist(sh - el, body[:, :, 0], rotation("arm" + s), rate),
        )
        fore = follow_twist(el - w, body[:, :, 0], rotation("fore" + s), rate)
        put("fore" + s, el, fore)
        # Preserve the wrist's articulation relative to the forearm and transport the fingers.
        turn = fore @ rotation("fore" + s).transpose(0, 2, 1)
        put("hand" + s, w, turn @ rotation("hand" + s))
        for i in range(5):
            carry(f"f{s}.{i}", "hand" + s, turn)
    if not rest_check(out, profile)["ok"]:
        raise ValueError("Proposed rig violates rest dimensions")
    return out, fit


def review_proposal(
    job,
    name,
    keys,
    p,
    boxes,
    rate,
    detail,
    rows,
    warnings,
    protected,
    source_pose,
    source_boxes,
    contacts=None,
):
    """A second, separately bound decision after the conventional rig stage."""
    import choices
    import gestures
    from source import digest
    from capture import spans

    inferred = gestures.contact_windows(source_pose, source_boxes, rate)
    active = inferred if contacts is None else contacts
    source_events = gestures.observations(source_pose, source_boxes, rate, active)
    check = rest_check(keys)
    result = detail["performance"] = dict(
        rest=check,
        changed=False,
        events=source_events,
        inferred_contacts=spans(inferred),
        contact_source="inferred" if contacts is None else "supplied",
        frames=gestures.sample_frames(source_events, len(p)),
        initial=gestures.assess(
            keys, source_events, ROBOT, rate, source_pose=source_pose
        ),
    )
    selected = keys
    if not check["ok"] or detail["solve"] != "automatic":
        result["skipped"] = (
            "preserved supplied or approved rig"
            if detail["solve"] != "automatic"
            else "rest mismatch"
        )
        if not check["ok"]:
            warnings.append(name + " differs from the reference body")
        if any(r["id"] == name and r["stage"] == "performance" for r in rows):
            raise ValueError("Performance decisions cannot replace a preserved rig")
    else:
        candidate, result["fit"] = propose(keys, p, boxes, rate, contacts=active)
        locked = protected.copy()
        for row in rows:
            if (
                row["id"] == name
                and row["stage"] != "performance"
                and row["decision"] == "protect"
            ):
                a, b = row["frames"]
                locked[a : b + 1] = True
        result["protected"] = spans(locked)
        for k in candidate:
            candidate[k][locked] = keys[k][locked]
        for suffix, values in (("performance-input", keys), ("performance", candidate)):
            path = job / (name + "." + suffix + ".npz")
            np.savez_compressed(path, **values)
            result[suffix + "_hash"] = digest(path)
        result["proposed"] = gestures.assess(
            candidate, source_events, ROBOT, rate, source_pose=source_pose
        )
        selected, choice = choices.choose(
            rows,
            name,
            "performance",
            keys,
            candidate,
            evidence=(
                p,
                boxes,
                source_pose,
                source_boxes,
                locked,
                active,
                np.array([float(rate)]),
            ),
        )
        detail["performance_choice"] = choice
        result["changed"] = choice["input"] != choice["selected"]
        for a, b, action in choice["events"]:
            if action == "accept" and locked[a : b + 1].any():
                raise ValueError("Performance acceptance overlaps a protected interval")
        if result["changed"] and not result["fit"]["converged"]:
            warnings.append(name + " arm fit reached its iteration limit")
    result["final_rest"] = rest_check(selected)
    result["selected"] = gestures.assess(
        selected, source_events, ROBOT, rate, source_pose=source_pose
    )
    if result["selected"]["missed"] or result["selected"]["hand_overlap"]:
        warnings.append(name + " needs gesture review")
    return selected
