# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 DEXTUNE
#
# This Blender adapter is free software. You may redistribute it and/or
# modify it under the GNU General Public License as published by the Free
# Software Foundation, either version 3 or (at your option) any later version.
# It comes without any warranty, including merchantability or fitness for a
# particular purpose. See ../LICENSES/GPL-3.0-or-later.txt for the full terms.

"""Blender background adapter for a simple, weighted humanoid. Inspect before baking."""

import argparse
import json
import sys
from fractions import Fraction
from pathlib import Path
import bpy
import numpy as np
from mathutils import Quaternion, Vector, Matrix
from math import pi


def parse():
    p = argparse.ArgumentParser()
    p.add_argument("model", type=Path)
    p.add_argument("--inspect", action="store_true")
    p.add_argument("--rig")
    p.add_argument("--map", type=Path)
    p.add_argument("--motion", type=Path)
    p.add_argument("--out", type=Path)
    p.add_argument("--bind", type=Path)
    return p.parse_args(sys.argv[sys.argv.index("--") + 1 :])


def fail(msg):
    raise ValueError(msg)


def open_model(path):
    src = str(path.resolve(strict=True))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    ext = path.suffix.lower()
    if ext in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=src)
    elif ext == ".fbx":
        bpy.ops.import_scene.fbx(filepath=src, use_anim=False)
    elif ext == ".blend":
        bpy.ops.wm.open_mainfile(filepath=src, load_ui=False, use_scripts=False)
    elif ext == ".obj":
        bpy.ops.wm.obj_import(filepath=src)
    else:
        fail("Convert to an uncompressed GLB, FBX, OBJ or Blend first")
    return bpy.context.scene


def inspect(scene):
    for o in scene.objects:
        if o.type == "ARMATURE":
            print("ARMATURE", o.name, "world transform", o.matrix_world)
            for b in o.data.bones:
                print(
                    "BONE",
                    b.name,
                    b.parent.name if b.parent else "-",
                    b.use_deform,
                    len(o.pose.bones[b.name].constraints),
                )
        if o.type == "MESH":
            bb = [o.matrix_world @ Vector(v) for v in o.bound_box]
            print(
                "MESH",
                o.name,
                "vertex groups",
                len(o.vertex_groups),
                "armature",
                getattr(o.find_armature(), "name", None),
                "bounds",
                [
                    tuple(round(v, 4) for v in bounds)
                    for bounds in (map(min, zip(*bb)), map(max, zip(*bb)))
                ],
            )


def bind(scene, guide):
    if any(o.type == "ARMATURE" for o in scene.objects):
        fail("Existing skeleton detected. Keep it.")
    meshes = [o for o in scene.objects if o.type == "MESH"]
    if not meshes:
        fail("No geometry to bind")
    data = bpy.data.armatures.new("Skeleton")
    rig = bpy.data.objects.new("Rig", data)
    scene.collection.objects.link(rig)
    bpy.ops.object.select_all(action="DESELECT")
    rig.select_set(True)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    for name, (parent, head, tail) in guide.items():
        b = data.edit_bones.new(name)
        b.head = head
        b.tail = tail
        if parent:
            b.parent = data.edit_bones[parent]
        if b.length < 1e-5:
            fail("Degenerate guide bone " + name)
    bpy.ops.object.mode_set(mode="OBJECT")
    for m in meshes:
        m.select_set(True)
    bpy.ops.object.parent_set(type="ARMATURE_AUTO")
    return rig


def key(source):
    return "".join(
        c for c in source.lower().split(":")[-1].replace("mixamorig", "") if c.isalnum()
    )


aliases = {
    "pelvis": ["hips", "pelvis"],
    "core": ["spine", "spine01"],
    "chest": ["chest", "spine2", "upperchest", "spine02", "spine1"],
    "neck": ["neck"],
    "head": ["head"],
}
for side, idx in [("left", "1"), ("right", "-1")]:
    for role, base in [
        ("arm", "arm"),
        ("fore", "forearm"),
        ("hand", "hand"),
        ("thigh", "upleg"),
        ("shin", "leg"),
        ("boot", "foot"),
    ]:
        alt = dict(
            arm="upperarm",
            fore="lowerarm",
            hand="hand",
            thigh="thigh",
            shin="shin",
            boot="foot",
        )[role]
        human = dict(thigh="upperleg", shin="lowerleg").get(role, alt)
        aliases[role + idx] = [side + base, side + alt, alt + side[0], side + human]


def mapping(rig, specified):
    lookup = {}
    for b in rig.pose.bones:
        lookup.setdefault(key(b.name), []).append(b.name)
    names = {}
    for role, choices in aliases.items():
        if role in specified:
            chosen = specified[role]
        else:
            matches = [lookup[a][0] for a in choices if len(lookup.get(a, [])) == 1]
            chosen = matches[0] if matches else None
            if role in rig.pose.bones:
                chosen = role
        if chosen:
            if chosen not in rig.pose.bones:
                fail("No such bone " + chosen)
            names[role] = chosen
    missing = (
        set(aliases)
        - set(names)
        - {"core", "neck", "hand1", "hand-1", "boot1", "boot-1"}
    )
    if missing or len(names) != len(set(names.values())):
        fail(f"Check --map. Missing {missing}, resolved {names}")
    return names


def bake(scene, rig, names, motion):
    # Coordinates are Blender world. Character faces -Y with anatomical left at +X.
    if any(len(rig.pose.bones[b].constraints) for b in names.values()):
        fail("Use an unconstrained export rig or solve the control rig")
    if (
        rig.matrix_world.determinant() <= 0
        or np.ptp(rig.matrix_world.to_scale()) > 1.0e-4
    ):
        fail("Resolve negative or nonuniform scale on a working copy first")
    linked = [m for m in scene.objects if m.type == "MESH" and m.find_armature() == rig]
    if not linked:
        fail("No skinned meshes connected to this armature")
    for m in linked:
        cols = {
            g.index
            for g in m.vertex_groups
            if g.name in rig.data.bones and rig.data.bones[g.name].use_deform
        }
        bad = sum(
            not any(g.group in cols and g.weight > 1.0e-6 for g in v.groups)
            for v in m.data.vertices
        )
        if bad:
            fail(
                f"{m.name} contains {bad} unweighted vertices. Correct weights or rigid parenting before export."
            )
    for o in scene.objects:
        o.animation_data_clear()
        if o.type == "MESH" and o.data.shape_keys:
            o.data.shape_keys.animation_data_clear()
    for b in rig.pose.bones:
        b.matrix_basis = Matrix.Identity(4)
    bpy.context.view_layer.update()
    hz = Fraction(str(motion["rate"]))
    n = len(motion["pelvis"])
    scene.render.fps = round(hz)
    scene.render.fps_base = round(hz) / float(hz)
    scene.frame_start = 0
    scene.frame_end = n - 1
    axes = Quaternion((1, 0, 0), pi / 2)
    world = rig.matrix_world.copy()
    iq = world.to_quaternion().inverted()
    order = sorted(names, key=lambda k: len(rig.pose.bones[names[k]].parent_recursive))
    bindrot = {}
    base = {}
    for label in order:
        bone = rig.pose.bones[names[label]]
        bone.rotation_mode = "QUATERNION"
        mat = world @ bone.bone.matrix_local
        bindrot[label] = mat.to_quaternion()
        if label.startswith(("arm", "fore", "thigh", "shin", "hand")):
            # Remove the rest A/T-pose swing, keeping the binding roll.
            down = mat.to_quaternion() @ Vector((0, 1, 0))
            base[label] = Vector((0, 0, -1)).rotation_difference(down)
        else:
            base[label] = Quaternion()
    origin = Vector(motion["pelvis"][0, :3])
    root = rig.pose.bones[names["pelvis"]]
    leg = sum(rig.data.bones[names[role]].length for role in ("thigh1", "shin1"))
    scale = leg / 0.703
    if "formation" in motion and bool(motion["formation"]):
        # Bake the shared horizontal origin into the GLB. The viewer converts
        # the armature's authored units back to stage metres.
        local_ground = axes.inverted() @ (world @ root.bone.head_local)
        units = scale * world.to_scale().x
        if units <= 0:
            fail("The mapped legs must have positive length")
        origin.x = local_ground.x / units
        origin.z = local_ground.z / units
        rig["mov2rigMeters"] = 1.0 / units
    last = {}
    for i in range(n):
        scene.frame_set(i)
        for label in order:
            bone = rig.pose.bones[names[label]]
            data = motion[label][i]
            target = axes @ Quaternion((data[6], *data[3:6])) @ axes.inverted()
            q = iq @ target @ base[label].inverted() @ bindrot[label]
            head = bone.head.copy()
            if label == "pelvis":
                head = (
                    root.bone.head_local
                    + iq @ (axes @ (Vector(data[:3]) - origin)) * scale
                )
            bone.matrix = Matrix.LocRotScale(head, q, Vector((1, 1, 1)))
            if label != "pelvis":
                bone.location = (0, 0, 0)
            bone.scale = (1, 1, 1)
            if label in last and bone.rotation_quaternion.dot(last[label]) < 0:
                bone.rotation_quaternion.negate()
            last[label] = bone.rotation_quaternion.copy()
            bone.keyframe_insert(data_path="rotation_quaternion", frame=i)
            if label == "pelvis":
                bone.keyframe_insert(data_path="location", frame=i)
            bpy.context.view_layer.update()
    scene.frame_set(0)


def main():
    args = parse()
    scene = open_model(args.model)
    if args.inspect:
        inspect(scene)
        return
    if not args.out or args.out.exists() or args.out.suffix.lower() != ".glb":
        fail("Give a new .glb output path.")
    if args.bind:
        rig = bind(scene, json.loads(args.bind.read_text()))
    else:
        rigs = [
            o
            for o in scene.objects
            if o.type == "ARMATURE" and (not args.rig or args.rig == o.name)
        ]
        if len(rigs) != 1:
            fail(
                "Select one armature, or supply an anatomical bind guide for an unskinned character"
            )
        rig = rigs[0]
    names = mapping(rig, json.loads(args.map.read_text()) if args.map else {})
    print("MAP", json.dumps(names))
    bake(scene, rig, names, np.load(args.motion, allow_pickle=False))
    bpy.ops.object.select_all(action="DESELECT")
    for o in scene.objects:
        if o == rig or (
            o.type == "MESH"
            and (o.find_armature() == rig or o in rig.children_recursive)
        ):
            o.select_set(True)
    kw = dict(
        filepath=str(args.out.resolve()),
        export_format="GLB",
        use_selection=True,
        export_animations=True,
        export_frame_range=True,
        export_frame_step=1,
        export_force_sampling=True,
        export_yup=True,
        export_animation_mode="SCENE",
        export_skins=True,
        export_extras=True,
    )
    ok = bpy.ops.export_scene.gltf(**kw)
    if "FINISHED" not in ok or not args.out.exists():
        fail("GLB export failed")


if __name__ == "__main__":
    main()
