#!/usr/bin/env python3
"""
US Airways Flight 1549 ("Miracle on the Hudson") — Blender 4.5+ 3D Short Builder
--------------------------------------------------------------------------------
Builds a complete, animation-ready vertical 9:16 (30 FPS) .blend scene strictly
synced to the user's Hindi voiceover duration (nin_3e387e.wav, ~63s).

Usage:
  blender -b --factory-startup --python build_flight_1549.py -- \
    --out /content/flight_1549.blend \
    --total-frames 1890 \
    --fps 30 \
    --engine BLENDER_EEVEE_NEXT \
    --res-x 720 --res-y 1280 \
    --cycles-samples 20 \
    --eevee-samples 24 \
    --render-previews /content/previews
"""

import argparse
import math
import os
import random
import sys

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector


# ---------------------------------------------------------------------------
# CLI Argument Parsing (after `--`)
# ---------------------------------------------------------------------------
def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []

    p = argparse.ArgumentParser(description="Build Flight 1549 Blender 4.5 scene")
    p.add_argument("--out", default="/content/flight_1549.blend")
    p.add_argument("--total-frames", type=int, default=1890)
    p.add_argument("--fps", type=int, default=30)
    p.add_argument(
        "--engine",
        default="BLENDER_EEVEE_NEXT",
        choices=["BLENDER_EEVEE_NEXT", "CYCLES"],
    )
    p.add_argument("--res-x", type=int, default=720)
    p.add_argument("--res-y", type=int, default=1280)
    p.add_argument("--cycles-samples", type=int, default=20)
    p.add_argument("--eevee-samples", type=int, default=24)
    p.add_argument("--render-previews", default="")
    return p.parse_args(argv)


# ---------------------------------------------------------------------------
# Safe Helpers (Blender 4.5+ & forwards-compatible)
# ---------------------------------------------------------------------------
def set_input(node, name, value):
    sock = node.inputs.get(name)
    if sock is not None:
        sock.default_value = value


def get_bsdf_mat(
    name,
    base_color=(0.8, 0.8, 0.8, 1.0),
    metallic=0.0,
    roughness=0.5,
    ior=1.45,
    coat_weight=0.0,
    coat_roughness=0.05,
    transmission_weight=0.0,
    emission_color=(0.0, 0.0, 0.0, 1.0),
    emission_strength=0.0,
    alpha=1.0,
    specular_ior=0.5,
):
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (400, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (0, 0)

    set_input(bsdf, "Base Color", base_color)
    set_input(bsdf, "Metallic", metallic)
    set_input(bsdf, "Roughness", roughness)
    set_input(bsdf, "IOR", ior)
    set_input(bsdf, "Specular IOR Level", specular_ior)
    set_input(bsdf, "Coat Weight", coat_weight)
    set_input(bsdf, "Coat Roughness", coat_roughness)
    set_input(bsdf, "Transmission Weight", transmission_weight)
    set_input(bsdf, "Emission Color", emission_color)
    set_input(bsdf, "Emission Strength", emission_strength)
    set_input(bsdf, "Alpha", alpha)

    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def get_collection(name, parent=None):
    col = bpy.data.collections.get(name)
    if col is None:
        col = bpy.data.collections.new(name)
        target = parent if parent is not None else bpy.context.scene.collection
        target.children.link(col)
    return col


def link_to_collection(obj, col):
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    col.objects.link(obj)


def set_smooth(obj):
    if obj.type == "MESH" and obj.data:
        mesh = obj.data
        mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
        mesh.update()


def iter_action_fcurves(action):
    """Works on Blender 4.5 LTS legacy actions and slotted actions."""
    if action is None:
        return []
    if hasattr(action, "fcurves") and len(action.fcurves) > 0:
        return list(action.fcurves)
    out = []
    if hasattr(action, "layers"):
        for layer in action.layers:
            for strip in getattr(layer, "strips", []):
                for cb in getattr(strip, "channelbags", []):
                    out.extend(getattr(cb, "fcurves", []))
    return out


def set_key_interp(obj, frame, interp="BEZIER"):
    ad = getattr(obj, "animation_data", None)
    if not ad or not ad.action:
        return
    for fc in iter_action_fcurves(ad.action):
        for kp in fc.keyframe_points:
            if abs(kp.co.x - frame) < 0.01:
                kp.interpolation = interp


def key_transform(obj, frame, loc=None, rot_deg=None, scale=None, interp="BEZIER"):
    if loc is not None:
        obj.location = Vector(loc)
        obj.keyframe_insert(data_path="location", frame=frame)
    if rot_deg is not None:
        obj.rotation_euler = Euler(
            (math.radians(rot_deg[0]), math.radians(rot_deg[1]), math.radians(rot_deg[2])),
            "XYZ",
        )
        obj.keyframe_insert(data_path="rotation_euler", frame=frame)
    if scale is not None:
        obj.scale = Vector(scale)
        obj.keyframe_insert(data_path="scale", frame=frame)
    set_key_interp(obj, frame, interp)


def key_visible(obj, frame, visible):
    obj.hide_render = not visible
    obj.hide_viewport = not visible
    obj.keyframe_insert(data_path="hide_render", frame=frame)
    obj.keyframe_insert(data_path="hide_viewport", frame=frame)
    set_key_interp(obj, frame, "CONSTANT")


def set_object_visibility_ranges(obj, total_frames, ranges):
    """ranges = list of (start_f, end_f) inclusive where obj is visible."""
    key_visible(obj, 1, False)
    for (s, e) in ranges:
        s = max(1, int(s))
        e = min(total_frames, int(e))
        key_visible(obj, s, True)
        if e < total_frames:
            key_visible(obj, e + 1, False)


def create_mesh_obj(name, bm, mat=None, col=None, smooth=True):
    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    if mat is not None:
        obj.data.materials.append(mat)
    if col is not None:
        col.objects.link(obj)
    else:
        bpy.context.scene.collection.objects.link(obj)
    if smooth:
        set_smooth(obj)
    return obj


def add_empty(name, parent=None, col=None, loc=(0, 0, 0)):
    emp = bpy.data.objects.new(name, None)
    emp.location = Vector(loc)
    if col is not None:
        col.objects.link(emp)
    else:
        bpy.context.scene.collection.objects.link(emp)
    if parent is not None:
        emp.parent = parent
    return emp


def set_camera_look_at(cam, pos, target, lens=35.0, frame=1, interp="BEZIER"):
    cam.data.lens = lens
    cam.data.keyframe_insert(data_path="lens", frame=frame)
    direction = Vector(target) - Vector(pos)
    rot_quat = direction.to_track_quat("-Z", "Y")
    cam.location = Vector(pos)
    cam.rotation_euler = rot_quat.to_euler()
    cam.keyframe_insert(data_path="location", frame=frame)
    cam.keyframe_insert(data_path="rotation_euler", frame=frame)
    set_key_interp(cam, frame, interp)
    ad = getattr(cam.data, "animation_data", None)
    if ad and ad.action:
        for fc in iter_action_fcurves(ad.action):
            for kp in fc.keyframe_points:
                if abs(kp.co.x - frame) < 0.01:
                    kp.interpolation = interp


# ---------------------------------------------------------------------------
# Clear Scene & Configure Render Pipeline (Blender 4.5+ AgX / T4 Safe)
# ---------------------------------------------------------------------------
def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def configure_render(args):
    scene = bpy.context.scene
    scene.render.fps = args.fps
    scene.frame_start = 1
    scene.frame_end = args.total_frames
    scene.render.resolution_x = args.res_x
    scene.render.resolution_y = args.res_y
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.use_persistent_data = True

    # Engine selection (BLENDER_EEVEE_NEXT fast default for mobile Colab T4)
    try:
        scene.render.engine = args.engine
    except TypeError:
        scene.render.engine = "BLENDER_EEVEE" if args.engine != "CYCLES" else "CYCLES"

    if scene.render.engine == "CYCLES":
        cycles = scene.cycles
        cycles.samples = args.cycles_samples
        cycles.use_adaptive_sampling = True
        cycles.adaptive_threshold = 0.03
        cycles.use_denoising = True
        cycles.denoiser = "OPENIMAGEDENOISE"
        cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
        cycles.max_bounces = 6
        cycles.diffuse_bounces = 2
        cycles.glossy_bounces = 3
        cycles.transmission_bounces = 4
        cycles.volume_bounces = 0
        cycles.transparent_max_bounces = 4
        cycles.caustics_reflective = False
        cycles.caustics_refractive = False

        # Safe CUDA setup with CPU fallback (avoid OptiX crashes on T4)
        try:
            prefs = bpy.context.preferences.addons["cycles"].preferences
            prefs.compute_device_type = "CUDA"
            prefs.get_devices()
            found_gpu = False
            for d in prefs.devices:
                if d.type == "CUDA":
                    d.use = True
                    found_gpu = True
                else:
                    d.use = False
            cycles.device = "GPU" if found_gpu else "CPU"
            print(f"[Cycles] device={cycles.device}, found_cuda={found_gpu}")
        except Exception as exc:
            cycles.device = "CPU"
            print(f"[Cycles] GPU setup fallback to CPU: {exc}")
    else:
        eevee = scene.eevee
        if hasattr(eevee, "taa_render_samples"):
            eevee.taa_render_samples = args.eevee_samples
        if hasattr(eevee, "use_raytracing"):
            eevee.use_raytracing = True
        if hasattr(eevee, "use_shadows"):
            eevee.use_shadows = True
        if hasattr(eevee, "shadow_ray_count"):
            eevee.shadow_ray_count = 2
        if hasattr(eevee, "shadow_step_count"):
            eevee.shadow_step_count = 6

    # Color management: AgX + Medium High Contrast (fallback None)
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except TypeError:
        scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0


def setup_compositor():
    scene = bpy.context.scene
    if hasattr(scene, "compositing_node_group") and not hasattr(scene, "node_tree"):
        # Blender 5.x compatibility guard
        tree = bpy.data.node_groups.new("Flight1549Comp", "CompositorNodeTree")
        scene.compositing_node_group = tree
        nt = tree
        nt.nodes.clear()
        rl = nt.nodes.new("CompositorNodeRLayers")
        glare = nt.nodes.new("CompositorNodeGlare")
        set_input(glare, "Type", "Bloom")
        set_input(glare, "Threshold", 1.25)
        set_input(glare, "Strength", 0.35)
        set_input(glare, "Size", 0.45)
        out = nt.nodes.new("NodeGroupOutput")
        tree.interface.new_socket(
            name="Image", in_out="OUTPUT", socket_type="NodeSocketColor"
        )
        nt.links.new(rl.outputs["Image"], glare.inputs["Image"])
        nt.links.new(glare.outputs["Image"], out.inputs["Image"])
        return

    # Primary Blender 4.5 LTS path
    scene.use_nodes = True
    nt = scene.node_tree
    nt.nodes.clear()

    rl = nt.nodes.new("CompositorNodeRLayers")
    rl.location = (-400, 0)

    glare = nt.nodes.new("CompositorNodeGlare")
    glare.location = (-100, 0)
    glare.glare_type = "BLOOM"
    glare.quality = "HIGH"
    glare.threshold = 1.25
    glare.mix = -0.55
    glare.size = 7

    cb = nt.nodes.new("CompositorNodeColorBalance")
    cb.location = (180, 0)
    cb.correction_method = "LIFT_GAMMA_GAIN"
    cb.lift = (0.96, 0.99, 1.03)   # crisp cool winter shadows
    cb.gamma = (1.00, 1.00, 1.00)
    cb.gain = (1.03, 1.01, 0.98)   # warm highlight kiss

    comp = nt.nodes.new("CompositorNodeComposite")
    comp.location = (480, 0)

    nt.links.new(rl.outputs["Image"], glare.inputs["Image"])
    nt.links.new(glare.outputs["Image"], cb.inputs["Image"])
    nt.links.new(cb.outputs["Image"], comp.inputs["Image"])


# ---------------------------------------------------------------------------
# Procedural Materials Library (US Airways A320, Hudson River, NYC, VFX)
# ---------------------------------------------------------------------------
def build_materials():
    m = {}

    # US Airways Livery — Clearcoat white/silver, navy belly/tail, crisp red stripe
    m["a320_white"] = get_bsdf_mat(
        "A320_White_Coat",
        base_color=(0.90, 0.92, 0.95, 1.0),
        metallic=0.08,
        roughness=0.16,
        coat_weight=1.0,
        coat_roughness=0.05,
    )
    m["a320_navy"] = get_bsdf_mat(
        "A320_Navy_Coat",
        base_color=(0.03, 0.08, 0.21, 1.0),
        metallic=0.12,
        roughness=0.18,
        coat_weight=0.95,
        coat_roughness=0.06,
    )
    m["a320_red"] = get_bsdf_mat(
        "A320_Red_Cheatline",
        base_color=(0.76, 0.06, 0.08, 1.0),
        metallic=0.05,
        roughness=0.18,
        coat_weight=0.90,
        coat_roughness=0.06,
    )
    m["a320_metal"] = get_bsdf_mat(
        "CFM56_Titanium",
        base_color=(0.74, 0.77, 0.81, 1.0),
        metallic=0.95,
        roughness=0.28,
        coat_weight=0.2,
        coat_roughness=0.15,
    )
    m["a320_dark_metal"] = get_bsdf_mat(
        "Engine_Core_DarkMetal",
        base_color=(0.14, 0.16, 0.19, 1.0),
        metallic=0.90,
        roughness=0.34,
    )
    m["a320_glass"] = get_bsdf_mat(
        "Cockpit_Glass",
        base_color=(0.06, 0.14, 0.22, 1.0),
        metallic=0.0,
        roughness=0.04,
        ior=1.52,
        transmission_weight=0.55,
        coat_weight=1.0,
        coat_roughness=0.02,
    )
    m["cutaway_shell"] = get_bsdf_mat(
        "Engine_Cutaway_Glass",
        base_color=(0.55, 0.72, 0.88, 1.0),
        metallic=0.1,
        roughness=0.10,
        ior=1.45,
        transmission_weight=0.78,
        alpha=0.28,
    )
    m["cabin_window"] = get_bsdf_mat(
        "Cabin_Window_Warm",
        base_color=(0.15, 0.18, 0.24, 1.0),
        roughness=0.08,
        emission_color=(1.0, 0.78, 0.48, 1.0),
        emission_strength=1.8,
    )
    m["nav_red"] = get_bsdf_mat(
        "Nav_Red_Emit",
        base_color=(1.0, 0.1, 0.08, 1.0),
        emission_color=(1.0, 0.10, 0.06, 1.0),
        emission_strength=14.0,
    )
    m["nav_green"] = get_bsdf_mat(
        "Nav_Green_Emit",
        base_color=(0.1, 1.0, 0.3, 1.0),
        emission_color=(0.08, 1.0, 0.28, 1.0),
        emission_strength=14.0,
    )
    m["strobe_white"] = get_bsdf_mat(
        "Strobe_White_Emit",
        base_color=(1.0, 1.0, 1.0, 1.0),
        emission_color=(1.0, 0.96, 0.90, 1.0),
        emission_strength=0.0,  # animated
    )
    m["beacon_red"] = get_bsdf_mat(
        "Beacon_Red_Emit",
        base_color=(1.0, 0.08, 0.05, 1.0),
        emission_color=(1.0, 0.08, 0.05, 1.0),
        emission_strength=0.0,  # animated
    )

    # VFX Materials
    m["fire_orange"] = get_bsdf_mat(
        "Engine_Fire_Orange",
        base_color=(1.0, 0.45, 0.08, 1.0),
        emission_color=(1.0, 0.42, 0.06, 1.0),
        emission_strength=22.0,
    )
    m["alert_red"] = get_bsdf_mat(
        "Alert_Ring_Red",
        base_color=(1.0, 0.08, 0.08, 1.0),
        emission_color=(1.0, 0.10, 0.08, 1.0),
        emission_strength=9.5,
    )
    m["vector_cyan"] = get_bsdf_mat(
        "Return_Vector_Cyan",
        base_color=(0.08, 0.85, 1.0, 1.0),
        emission_color=(0.08, 0.86, 1.0, 1.0),
        emission_strength=7.5,
    )
    m["smoke_grey"] = get_bsdf_mat(
        "Engine_Smoke_Grey",
        base_color=(0.30, 0.33, 0.37, 1.0),
        roughness=0.95,
        alpha=0.58,
    )
    m["splash_white"] = get_bsdf_mat(
        "Hudson_Splash_Foam",
        base_color=(0.86, 0.93, 0.98, 1.0),
        roughness=0.35,
        coat_weight=0.5,
        coat_roughness=0.12,
        emission_color=(0.75, 0.88, 0.98, 1.0),
        emission_strength=0.25,
    )
    m["ice_floe"] = get_bsdf_mat(
        "Hudson_Ice_Floe",
        base_color=(0.76, 0.84, 0.92, 1.0),
        roughness=0.28,
        coat_weight=0.6,
        coat_roughness=0.10,
    )

    # Goose Materials
    m["goose_body"] = get_bsdf_mat(
        "Goose_Body_Brown", base_color=(0.24, 0.19, 0.14, 1.0), roughness=0.78
    )
    m["goose_dark"] = get_bsdf_mat(
        "Goose_Head_Black", base_color=(0.05, 0.05, 0.06, 1.0), roughness=0.65
    )

    # Cockpit & Pilot Materials
    m["cockpit_panel"] = get_bsdf_mat(
        "Cockpit_DarkPanel", base_color=(0.07, 0.09, 0.12, 1.0), roughness=0.55
    )
    m["cockpit_screen_cyan"] = get_bsdf_mat(
        "Cockpit_PFD_Cyan",
        base_color=(0.05, 0.25, 0.35, 1.0),
        emission_color=(0.14, 0.82, 1.0, 1.0),
        emission_strength=5.5,
    )
    m["cockpit_screen_amber"] = get_bsdf_mat(
        "Cockpit_ECAM_Amber",
        base_color=(0.35, 0.18, 0.04, 1.0),
        emission_color=(1.0, 0.56, 0.12, 1.0),
        emission_strength=6.0,
    )
    m["pilot_suit"] = get_bsdf_mat(
        "Pilot_Uniform_Navy", base_color=(0.04, 0.06, 0.12, 1.0), roughness=0.62
    )
    m["pilot_skin"] = get_bsdf_mat(
        "Pilot_Skin_Warm", base_color=(0.72, 0.53, 0.42, 1.0), roughness=0.55
    )
    m["evac_yellow"] = get_bsdf_mat(
        "Evac_Slide_Yellow", base_color=(0.94, 0.68, 0.08, 1.0), roughness=0.38
    )

    # Hudson River Water — Glossy icy slate-blue with animated ripple bump
    water = bpy.data.materials.new("Hudson_River_Water")
    water.use_nodes = True
    nt = water.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (600, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (260, 0)
    set_input(bsdf, "Base Color", (0.025, 0.065, 0.105, 1.0))
    set_input(bsdf, "Metallic", 0.08)
    set_input(bsdf, "Roughness", 0.06)
    set_input(bsdf, "IOR", 1.333)
    set_input(bsdf, "Coat Weight", 0.85)
    set_input(bsdf, "Coat Roughness", 0.04)

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    tex_coord.location = (-780, 0)
    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.name = "WaterRippleMapping"
    mapping.location = (-560, 0)
    noise1 = nt.nodes.new("ShaderNodeTexNoise")
    noise1.location = (-320, 120)
    noise1.inputs["Scale"].default_value = 36.0
    noise1.inputs["Detail"].default_value = 6.0
    noise1.inputs["Roughness"].default_value = 0.55

    noise2 = nt.nodes.new("ShaderNodeTexNoise")
    noise2.location = (-320, -140)
    noise2.inputs["Scale"].default_value = 110.0
    noise2.inputs["Detail"].default_value = 4.0

    mix_n = nt.nodes.new("ShaderNodeMath")
    mix_n.operation = "ADD"
    mix_n.location = (-120, 0)

    bump = nt.nodes.new("ShaderNodeBump")
    bump.location = (70, -120)
    bump.inputs["Strength"].default_value = 0.16
    bump.inputs["Distance"].default_value = 0.18

    nt.links.new(tex_coord.outputs["Object"], mapping.inputs["Vector"])
    nt.links.new(mapping.outputs["Vector"], noise1.inputs["Vector"])
    nt.links.new(mapping.outputs["Vector"], noise2.inputs["Vector"])
    nt.links.new(noise1.outputs["Fac"], mix_n.inputs[0])
    nt.links.new(noise2.outputs["Fac"], mix_n.inputs[1])
    nt.links.new(mix_n.outputs["Value"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    m["water"] = water

    # NYC Skyscrapers — Concrete/Glass with procedural glowing window grids
    for idx, (col_base, rough, emit_str) in enumerate(
        [
            ((0.18, 0.22, 0.28, 1.0), 0.18, 1.6),
            ((0.28, 0.30, 0.34, 1.0), 0.36, 1.1),
            ((0.12, 0.18, 0.26, 1.0), 0.14, 2.2),
        ]
    ):
        bmat = bpy.data.materials.new(f"NYC_Tower_{idx}")
        bmat.use_nodes = True
        nt = bmat.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        out.location = (620, 0)
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        bsdf.location = (300, 0)
        set_input(bsdf, "Base Color", col_base)
        set_input(bsdf, "Metallic", 0.38 if idx != 1 else 0.12)
        set_input(bsdf, "Roughness", rough)
        set_input(bsdf, "Coat Weight", 0.45)
        set_input(bsdf, "Coat Roughness", 0.10)

        tc = nt.nodes.new("ShaderNodeTexCoord")
        tc.location = (-860, -160)
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        sep.location = (-680, -160)
        add_xy = nt.nodes.new("ShaderNodeMath")
        add_xy.operation = "ADD"
        add_xy.location = (-500, -110)
        comb = nt.nodes.new("ShaderNodeCombineXYZ")
        comb.location = (-340, -160)
        brick = nt.nodes.new("ShaderNodeTexBrick")
        brick.location = (-160, -160)
        brick.offset = 0.0
        brick.inputs["Scale"].default_value = 0.42
        brick.inputs["Brick Width"].default_value = 0.85
        brick.inputs["Row Height"].default_value = 0.55
        brick.inputs["Mortar Size"].default_value = 0.24
        brick.inputs["Mortar Smooth"].default_value = 0.02
        brick.inputs["Color1"].default_value = (1.0, 0.80, 0.48, 1.0)
        brick.inputs["Color2"].default_value = (0.04, 0.06, 0.09, 1.0)
        brick.inputs["Mortar"].default_value = (0.0, 0.0, 0.0, 1.0)

        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.location = (60, -160)
        ramp.color_ramp.elements[0].position = 0.62
        ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
        ramp.color_ramp.elements[1].position = 0.82
        ramp.color_ramp.elements[1].color = (1.0, 0.78, 0.46, 1.0)

        nt.links.new(tc.outputs["Object"], sep.inputs["Vector"])
        nt.links.new(sep.outputs["X"], add_xy.inputs[0])
        nt.links.new(sep.outputs["Y"], add_xy.inputs[1])
        nt.links.new(add_xy.outputs["Value"], comb.inputs["X"])
        nt.links.new(sep.outputs["Z"], comb.inputs["Y"])
        nt.links.new(comb.outputs["Vector"], brick.inputs["Vector"])
        nt.links.new(brick.outputs["Color"], ramp.inputs["Fac"])
        nt.links.new(ramp.outputs["Color"], bsdf.inputs["Emission Color"])
        set_input(bsdf, "Emission Strength", emit_str)
        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
        m[f"tower_{idx}"] = bmat

    m["ground_city"] = get_bsdf_mat(
        "NYC_Ground_Concrete", base_color=(0.13, 0.15, 0.18, 1.0), roughness=0.78
    )
    m["runway_light"] = get_bsdf_mat(
        "LaGuardia_Runway_Light",
        base_color=(1.0, 0.88, 0.55, 1.0),
        emission_color=(1.0, 0.86, 0.46, 1.0),
        emission_strength=11.0,
    )

    # Globe Materials (Beat 2: India -> New York arc)
    m["globe_ocean"] = get_bsdf_mat(
        "Globe_Ocean",
        base_color=(0.02, 0.07, 0.18, 1.0),
        metallic=0.15,
        roughness=0.22,
        coat_weight=0.8,
        coat_roughness=0.06,
    )
    m["globe_land"] = get_bsdf_mat(
        "Globe_Land",
        base_color=(0.14, 0.30, 0.24, 1.0),
        roughness=0.65,
        emission_color=(0.08, 0.22, 0.18, 1.0),
        emission_strength=0.35,
    )
    m["globe_pin_india"] = get_bsdf_mat(
        "Globe_Pin_India",
        base_color=(1.0, 0.62, 0.12, 1.0),
        emission_color=(1.0, 0.58, 0.08, 1.0),
        emission_strength=14.0,
    )
    m["globe_pin_ny"] = get_bsdf_mat(
        "Globe_Pin_NY",
        base_color=(0.14, 0.88, 1.0, 1.0),
        emission_color=(0.12, 0.86, 1.0, 1.0),
        emission_strength=14.0,
    )
    return m


# ---------------------------------------------------------------------------
# World Sky & Key Lighting (Cool Winter Slate-Cyan vs Warm Practicals)
# ---------------------------------------------------------------------------
def setup_world_and_lights(total_frames):
    scene = bpy.context.scene
    world = bpy.data.worlds.new("Hudson_Winter_World")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputWorld")
    out.location = (560, 0)
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.location = (300, 0)
    bg.inputs["Strength"].default_value = 1.35

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-540, 0)
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep.location = (-340, 0)
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.location = (-60, 0)
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (0.34, 0.44, 0.56, 1.0)  # hazy slate horizon
    e_mid = ramp.color_ramp.elements.new(0.28)
    e_mid.color = (0.20, 0.30, 0.44, 1.0)
    ramp.color_ramp.elements[2].position = 0.85
    ramp.color_ramp.elements[2].color = (0.06, 0.11, 0.21, 1.0)  # moody cool winter zenith

    nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    # Soft Winter Key Sun (angle ~6.5 deg for soft grounded shadows)
    lcol = get_collection("Lighting")
    sun_data = bpy.data.lights.new("Winter_Key_Sun", type="SUN")
    sun_data.energy = 3.2
    sun_data.angle = math.radians(6.5)
    sun_data.color = (1.0, 0.91, 0.80)
    sun_obj = bpy.data.objects.new("Winter_Key_Sun", sun_data)
    lcol.objects.link(sun_obj)
    sun_obj.rotation_euler = Euler((math.radians(68), math.radians(12), math.radians(-38)), "XYZ")

    # Subtle cool sky rim / fill sun
    rim_data = bpy.data.lights.new("Cool_Sky_Rim", type="SUN")
    rim_data.energy = 0.9
    rim_data.angle = math.radians(24.0)
    rim_data.color = (0.58, 0.78, 1.0)
    rim_obj = bpy.data.objects.new("Cool_Sky_Rim", rim_data)
    lcol.objects.link(rim_obj)
    rim_obj.rotation_euler = Euler((math.radians(52), math.radians(0), math.radians(145)), "XYZ")

    # Animate brighter hopeful sunlight break during Beat 13-14 (Miracle ending)
    f_56 = max(1, int(total_frames * (56.0 / 63.0)))
    sun_data.energy = 2.6
    sun_data.keyframe_insert(data_path="energy", frame=1)
    sun_data.energy = 3.8
    sun_data.keyframe_insert(data_path="energy", frame=int(total_frames * (15.0 / 63.0)))
    sun_data.energy = 2.3
    sun_data.keyframe_insert(data_path="energy", frame=int(total_frames * (45.0 / 63.0)))
    sun_data.energy = 4.5
    sun_data.keyframe_insert(data_path="energy", frame=f_56)
    sun_data.energy = 3.6
    sun_data.keyframe_insert(data_path="energy", frame=total_frames)
    return sun_obj, bg


# ---------------------------------------------------------------------------
# Build Hero Airbus A320 (US Airways Flight 1549 Livery)
# Nose faces +Y, wings along +/-X, up is +Z
# ---------------------------------------------------------------------------
def build_fuselage_mesh(mats, col, parent):
    """Multi-station A320 fuselage (~37.5m long) with multi-material US Airways livery."""
    # (y_pos, radius_x, radius_z, z_offset)
    stations = [
        (-18.8, 0.12, 0.12, 0.85),
        (-16.0, 0.72, 0.85, 0.55),
        (-12.5, 1.38, 1.48, 0.25),
        (-8.5, 1.92, 1.98, 0.04),
        (-4.0, 2.02, 2.06, 0.0),
        (5.5, 2.02, 2.06, 0.0),
        (11.0, 2.00, 2.04, 0.0),
        (13.8, 1.72, 1.75, -0.06),
        (16.0, 1.18, 1.16, -0.18),
        (17.7, 0.55, 0.52, -0.32),
        (18.6, 0.08, 0.08, -0.40),
    ]
    segs = 32
    bm = bmesh.new()
    rings = []
    for (y, rx, rz, zo) in stations:
        ring = []
        for s in range(segs):
            ang = 2.0 * math.pi * s / segs
            x = rx * math.cos(ang)
            z = rz * math.sin(ang) + zo
            ring.append(bm.verts.new((x, y, z)))
        rings.append(ring)

    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        for s in range(segs):
            sn = (s + 1) % segs
            f = bm.faces.new((r0[s], r0[sn], r1[sn], r1[s]))
            center = f.calc_center_median()
            # Material indices: 0=white, 1=navy, 2=red, 3=glass
            if center.y > 14.2 and center.y < 16.4 and center.z > 0.25 and abs(center.x) < 1.25:
                f.material_index = 3  # cockpit windshield
            elif center.z < -0.35:
                f.material_index = 1  # US Airways dark navy belly
            elif -0.35 <= center.z < -0.08:
                f.material_index = 2  # crisp crimson cheatline stripe
            else:
                f.material_index = 0  # glossy clearcoat white upper fuselage

    # Cap ends
    bm.faces.new(rings[0][::-1]).material_index = 1
    bm.faces.new(rings[-1]).material_index = 1

    mesh = bpy.data.meshes.new("A320_Fuselage_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("A320_Fuselage", mesh)
    for k in ["a320_white", "a320_navy", "a320_red", "a320_glass"]:
        obj.data.materials.append(mats[k])
    col.objects.link(obj)
    set_smooth(obj)
    obj.parent = parent
    return obj


def build_swept_surface(name, root_pts, tip_pts, mat, col, parent):
    """Builds a closed airfoil-like slab between root and tip profiles."""
    bm = bmesh.new()
    rv = [bm.verts.new(p) for p in root_pts]
    tv = [bm.verts.new(p) for p in tip_pts]
    n = len(rv)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((rv[i], rv[j], tv[j], tv[i]))
    bm.faces.new(rv[::-1])
    bm.faces.new(tv)
    obj = create_mesh_obj(name, bm, mat=mat, col=col, smooth=True)
    obj.parent = parent
    return obj


def build_engine(name_prefix, x_pos, mats, col, parent):
    """Builds a CFM56 turbofan nacelle + spinning 18-blade titanium fan + pylon."""
    eng_root = add_empty(f"{name_prefix}_Root", parent=parent, col=col, loc=(x_pos, 3.2, -1.55))

    # Outer Nacelle (hollow tapered tube)
    bm = bmesh.new()
    segs = 28
    profile = [
        (-2.35, 0.80, 0.92),  # exhaust rear
        (-1.40, 1.05, 1.15),
        (0.0, 1.18, 1.24),
        (1.60, 1.16, 1.20),
        (2.35, 1.02, 1.06),   # intake lip outer
    ]
    inner_profile = [
        (2.35, 0.90, 0.95),
        (1.40, 0.94, 0.98),
        (0.0, 0.88, 0.92),
        (-1.60, 0.72, 0.78),
        (-2.35, 0.62, 0.66),
    ]
    rings = []
    for (y, r, _) in profile + inner_profile:
        ring = []
        for s in range(segs):
            ang = 2.0 * math.pi * s / segs
            ring.append(bm.verts.new((r * math.cos(ang), y, r * math.sin(ang))))
        rings.append(ring)

    n_out = len(profile)
    for i in range(len(rings)):
        ni = (i + 1) % len(rings)
        for s in range(segs):
            sn = (s + 1) % segs
            f = bm.faces.new((rings[i][s], rings[i][sn], rings[ni][sn], rings[ni][s]))
            if i == n_out - 1 or i == 0:
                f.material_index = 1  # brushed titanium intake lip & nozzle
            elif i >= n_out:
                f.material_index = 2  # dark metallic interior duct
            else:
                f.material_index = 0  # white/silver cowling

    mesh = bpy.data.meshes.new(f"{name_prefix}_Nacelle_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    nac = bpy.data.objects.new(f"{name_prefix}_Nacelle", mesh)
    for k in ["a320_white", "a320_metal", "a320_dark_metal"]:
        nac.data.materials.append(mats[k])
    col.objects.link(nac)
    set_smooth(nac)
    nac.parent = eng_root

    # Engine pylon connecting to wing
    bm_p = bmesh.new()
    bmesh.ops.create_cube(bm_p, size=1.0)
    bmesh.ops.scale(bm_p, vec=(0.36, 3.3, 1.35), verts=bm_p.verts)
    bmesh.ops.translate(bm_p, vec=(0.0, -0.35, 1.28), verts=bm_p.verts)
    pyl = create_mesh_obj(f"{name_prefix}_Pylon", bm_p, mat=mats["a320_white"], col=col, smooth=False)
    pyl.parent = eng_root

    # Spinning Fan Hub + 18 Twisted Titanium Blades
    fan_hub = add_empty(f"{name_prefix}_Fan", parent=eng_root, col=col, loc=(0, 1.68, 0))
    bm_sp = bmesh.new()
    bmesh.ops.create_cone(
        bm_sp, cap_ends=True, cap_tris=False, segments=20, radius1=0.28, radius2=0.04, depth=0.65
    )
    bmesh.ops.rotate(
        bm_sp, cent=(0, 0, 0), matrix=Matrix.Rotation(math.radians(-90), 3, "X"), verts=bm_sp.verts
    )
    spinner = create_mesh_obj(f"{name_prefix}_Spinner", bm_sp, mat=mats["a320_dark_metal"], col=col)
    spinner.parent = fan_hub

    bm_bl = bmesh.new()
    for b in range(18):
        ang = 2.0 * math.pi * b / 18.0
        g = bmesh.ops.create_cube(bm_bl, size=1.0)
        verts = g["verts"]
        bmesh.ops.scale(bm_bl, vec=(0.055, 0.24, 0.72), verts=verts)
        bmesh.ops.rotate(
            bm_bl, cent=(0, 0, 0), matrix=Matrix.Rotation(math.radians(28), 3, "Z"), verts=verts
        )
        bmesh.ops.translate(bm_bl, vec=(0.0, 0.0, 0.56), verts=verts)
        bmesh.ops.rotate(bm_bl, cent=(0, 0, 0), matrix=Matrix.Rotation(ang, 3, "Y"), verts=verts)
    blades = create_mesh_obj(f"{name_prefix}_Blades", bm_bl, mat=mats["a320_metal"], col=col, smooth=False)
    blades.parent = fan_hub

    return eng_root, fan_hub


def build_a320(mats):
    col = get_collection("A320_Aircraft")
    rig = add_empty("A320_Rig", col=col, loc=(0, 0, 26))

    build_fuselage_mesh(mats, col, rig)

    # Cabin windows along both sides (emissive warm strip dots)
    bm_w = bmesh.new()
    for side in (-1, 1):
        for i in range(28):
            y = -11.0 + i * 0.88
            g = bmesh.ops.create_cube(bm_w, size=1.0)
            bmesh.ops.scale(bm_w, vec=(0.08, 0.28, 0.36), verts=g["verts"])
            bmesh.ops.translate(bm_w, vec=(side * 1.98, y, 0.42), verts=g["verts"])
    win_obj = create_mesh_obj("A320_CabinWindows", bm_w, mat=mats["cabin_window"], col=col, smooth=False)
    win_obj.parent = rig

    # Main Swept Wings (~34m wingspan)
    def airfoil(x, y_le, chord, z, thick):
        return [
            (x, y_le, z),
            (x, y_le - chord * 0.28, z + thick * 0.65),
            (x, y_le - chord * 0.72, z + thick * 0.36),
            (x, y_le - chord, z + thick * 0.03),
            (x, y_le - chord * 0.68, z - thick * 0.22),
            (x, y_le - chord * 0.24, z - thick * 0.32),
        ]

    for side, tag in [(-1, "L"), (1, "R")]:
        build_swept_surface(
            f"A320_Wing_{tag}",
            airfoil(side * 1.75, 4.9, 6.2, -0.58, 0.62),
            airfoil(side * 16.9, -2.7, 1.85, 0.78, 0.22),
            mats["a320_white"],
            col,
            rig,
        )
        # Wingtip fence (US Airways red accent)
        bm_f = bmesh.new()
        bmesh.ops.create_cube(bm_f, size=1.0)
        bmesh.ops.scale(bm_f, vec=(0.10, 1.65, 1.55), verts=bm_f.verts)
        bmesh.ops.translate(bm_f, vec=(side * 17.0, -3.55, 0.85), verts=bm_f.verts)
        wf = create_mesh_obj(f"A320_WingtipFence_{tag}", bm_f, mat=mats["a320_red"], col=col, smooth=False)
        wf.parent = rig

        # Horizontal stabilizer
        build_swept_surface(
            f"A320_HStab_{tag}",
            airfoil(side * 0.85, -14.2, 3.6, 0.92, 0.30),
            airfoil(side * 6.3, -17.3, 1.35, 1.35, 0.12),
            mats["a320_white"],
            col,
            rig,
        )

    # Vertical Stabilizer (US Airways Deep Navy Tail + Red accent stripe)
    v_root = [
        (-0.26, -12.0, 1.25),
        (0.0, -10.8, 1.25),
        (0.26, -12.0, 1.25),
        (0.18, -18.0, 1.15),
        (-0.18, -18.0, 1.15),
    ]
    v_tip = [
        (-0.14, -15.8, 7.65),
        (0.0, -15.2, 7.65),
        (0.14, -15.8, 7.65),
        (0.08, -19.2, 7.65),
        (-0.08, -19.2, 7.65),
    ]
    build_swept_surface("A320_VerticalTail", v_root, v_tip, mats["a320_navy"], col, rig)

    bm_ts = bmesh.new()
    bmesh.ops.create_cube(bm_ts, size=1.0)
    bmesh.ops.scale(bm_ts, vec=(0.36, 4.4, 0.55), verts=bm_ts.verts)
    bmesh.ops.rotate(
        bm_ts, cent=(0, 0, 0), matrix=Matrix.Rotation(math.radians(-38), 3, "X"), verts=bm_ts.verts
    )
    bmesh.ops.translate(bm_ts, vec=(0, -15.6, 4.6), verts=bm_ts.verts)
    ts = create_mesh_obj("A320_TailStripe", bm_ts, mat=mats["a320_red"], col=col, smooth=False)
    ts.parent = rig

    # Twin CFM56 Engines
    eng_l, fan_l = build_engine("Eng_L", -5.8, mats, col, rig)
    eng_r, fan_r = build_engine("Eng_R", 5.8, mats, col, rig)

    # Navigation & Strobe Lights (practical emissives + tiny point lights)
    nav_specs = [
        ("Nav_Port_Red", (-17.15, -3.55, 0.82), mats["nav_red"], (1.0, 0.12, 0.08), 80.0),
        ("Nav_Stbd_Green", (17.15, -3.55, 0.82), mats["nav_green"], (0.12, 1.0, 0.30), 80.0),
        ("Strobe_L", (-17.15, -3.85, 0.88), mats["strobe_white"], (1.0, 0.96, 0.92), 0.0),
        ("Strobe_R", (17.15, -3.85, 0.88), mats["strobe_white"], (1.0, 0.96, 0.92), 0.0),
        ("Beacon_Top", (0.0, -1.5, 2.22), mats["beacon_red"], (1.0, 0.08, 0.05), 0.0),
        ("Beacon_Bottom", (0.0, 1.2, -2.18), mats["beacon_red"], (1.0, 0.08, 0.05), 0.0),
    ]
    light_objs = {}
    for (nm, pos, mat, lcol, energy) in nav_specs:
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=10, v_segments=8, radius=0.22)
        sp = create_mesh_obj(nm, bm, mat=mat, col=col)
        sp.location = Vector(pos)
        sp.parent = rig

        ld = bpy.data.lights.new(nm + "_Pt", type="POINT")
        ld.color = lcol
        ld.energy = energy
        ld.shadow_soft_size = 0.25
        lo = bpy.data.objects.new(nm + "_Pt", ld)
        lo.location = Vector(pos)
        col.objects.link(lo)
        lo.parent = rig
        light_objs[nm] = (sp, ld)

    return rig, fan_l, fan_r, light_objs, eng_l, eng_r


# ---------------------------------------------------------------------------
# Cutaway CFM56 Engine Set (Beat 5: 25-30s, isolated clean studio space)
# ---------------------------------------------------------------------------
def build_cutaway_engine(mats, total_frames):
    col = get_collection("Cutaway_Engine_Set")
    origin = Vector((420.0, 0.0, 180.0))
    rig = add_empty("Cutaway_Rig", col=col, loc=origin)

    # Outer transparent shell (half-cutaway cylinder so internals clearly read)
    bm = bmesh.new()
    segs = 32
    arc_segs = 22
    rings = []
    for y in [-2.6, -1.4, 0.2, 1.6, 2.6]:
        r = 1.28 if abs(y) < 1.8 else 1.06
        ring = []
        for s in range(arc_segs + 1):
            ang = math.radians(-115) + math.radians(230) * (s / arc_segs)
            ring.append(bm.verts.new((r * math.cos(ang), y, r * math.sin(ang))))
        rings.append(ring)
    for i in range(len(rings) - 1):
        for s in range(arc_segs):
            bm.faces.new((rings[i][s], rings[i][s + 1], rings[i + 1][s + 1], rings[i + 1][s]))
    shell = create_mesh_obj("Cutaway_OuterShell", bm, mat=mats["cutaway_shell"], col=col)
    shell.parent = rig

    # Internal core shaft + compressor disks
    bm_c = bmesh.new()
    bmesh.ops.create_cone(
        bm_c, cap_ends=True, cap_tris=False, segments=20, radius1=0.32, radius2=0.22, depth=4.6
    )
    bmesh.ops.rotate(
        bm_c, cent=(0, 0, 0), matrix=Matrix.Rotation(math.radians(-90), 3, "X"), verts=bm_c.verts
    )
    for y_disk, rad in [(-1.5, 0.72), (-0.8, 0.78), (-0.1, 0.84), (0.6, 0.90)]:
        g = bmesh.ops.create_cone(
            bm_c, cap_ends=True, cap_tris=False, segments=24, radius1=rad, radius2=rad, depth=0.14
        )
        bmesh.ops.rotate(
            bm_c, cent=(0, 0, 0), matrix=Matrix.Rotation(math.radians(-90), 3, "X"), verts=g["verts"]
        )
        bmesh.ops.translate(bm_c, vec=(0, y_disk, 0), verts=g["verts"])
    core = create_mesh_obj("Cutaway_Core", bm_c, mat=mats["a320_dark_metal"], col=col)
    core.parent = rig

    # Front Fan Hub + Individual Shattering Blade Shards
    fan_pivot = add_empty("Cutaway_FanPivot", parent=rig, col=col, loc=(0, 1.85, 0))
    shards = []
    rng = random.Random(1549)
    for b in range(16):
        ang = 2.0 * math.pi * b / 16.0
        bm_b = bmesh.new()
        bmesh.ops.create_cube(bm_b, size=1.0)
        bmesh.ops.scale(bm_b, vec=(0.06, 0.28, 0.78), verts=bm_b.verts)
        bmesh.ops.rotate(
            bm_b, cent=(0, 0, 0), matrix=Matrix.Rotation(math.radians(26), 3, "Z"), verts=bm_b.verts
        )
        bmesh.ops.translate(bm_b, vec=(0, 0, 0.62), verts=bm_b.verts)
        bmesh.ops.rotate(bm_b, cent=(0, 0, 0), matrix=Matrix.Rotation(ang, 3, "Y"), verts=bm_b.verts)
        bo = create_mesh_obj(f"Cutaway_Blade_{b:02d}", bm_b, mat=mats["a320_metal"], col=col, smooth=False)
        bo.parent = fan_pivot
        shards.append((bo, ang, rng.uniform(0.4, 1.5), rng.uniform(-0.8, 0.8)))

    # Glowing Red Failure Highlight Ring
    bpy.ops.mesh.primitive_torus_add(
        major_radius=1.40, minor_radius=0.055, location=origin + Vector((0, 1.80, 0)),
        rotation=(math.radians(90), 0, 0)
    )
    ring = bpy.context.active_object
    ring.name = "Cutaway_AlertRing"
    ring.data.materials.append(mats["alert_red"])
    link_to_collection(ring, col)

    # Cyan airflow arrows entering intake
    arrows = []
    for k, (ax, az) in enumerate([(-0.45, 0.35), (0.0, 0.55), (0.45, 0.35), (-0.35, -0.35)]):
        bm_a = bmesh.new()
        bmesh.ops.create_cone(
            bm_a, cap_ends=True, cap_tris=False, segments=8, radius1=0.07, radius2=0.0, depth=0.95
        )
        bmesh.ops.rotate(
            bm_a, cent=(0, 0, 0), matrix=Matrix.Rotation(math.radians(90), 3, "X"), verts=bm_a.verts
        )
        ao = create_mesh_obj(f"Cutaway_AirArrow_{k}", bm_a, mat=mats["vector_cyan"], col=col)
        ao.parent = rig
        ao.location = Vector((ax, 3.6, az))
        arrows.append((ao, ax, az))

    # Fire pulse sphere inside combustor
    bm_f = bmesh.new()
    bmesh.ops.create_uvsphere(bm_f, u_segments=14, v_segments=10, radius=0.68)
    fire = create_mesh_obj("Cutaway_FirePulse", bm_f, mat=mats["fire_orange"], col=col)
    fire.parent = rig
    fire.location = Vector((0.0, 0.0, 0.0))

    # Animate Beat 5 (25s -> 30s)
    f_s = max(1, int(total_frames * (25.0 / 63.0)))
    f_m = max(f_s + 1, int(total_frames * (27.2 / 63.0)))
    f_e = min(total_frames, int(total_frames * (30.0 / 63.0)))

    # Fan spin-down to dead stop
    key_transform(fan_pivot, f_s, rot_deg=(0, 0, 0), interp="BEZIER")
    key_transform(fan_pivot, f_m, rot_deg=(0, 620, 0), interp="BEZIER")
    key_transform(fan_pivot, f_e, rot_deg=(0, 665, 0), interp="BEZIER")

    # Select blades shatter outward right around f_m
    for idx, (bo, ang, spread, dy) in enumerate(shards):
        if idx % 3 == 0:
            key_transform(bo, f_s, loc=(0, 0, 0), rot_deg=(0, 0, 0), interp="BEZIER")
            key_transform(bo, f_m - 6, loc=(0, 0, 0), rot_deg=(0, 0, 0), interp="BEZIER")
            dx = math.cos(ang) * spread * 1.4
            dz = math.sin(ang) * spread * 1.4
            key_transform(bo, f_e, loc=(dx, dy * 1.6, dz), rot_deg=(180, 90, 220), interp="BEZIER")

    # Fire flash pulse
    key_transform(fire, f_s, scale=(0.01, 0.01, 0.01), interp="BEZIER")
    key_transform(fire, f_m, scale=(1.25, 1.85, 1.25), interp="BEZIER")
    key_transform(fire, f_e, scale=(0.05, 0.05, 0.05), interp="BEZIER")

    # Airflow arrows stream into engine then stall
    for k, (ao, ax, az) in enumerate(arrows):
        key_transform(ao, f_s, loc=(ax, 4.1 - k * 0.2, az), interp="LINEAR")
        key_transform(ao, f_m, loc=(ax, 1.2, az), interp="LINEAR")
        key_transform(ao, f_e, loc=(ax * 1.8, 0.3, az * 1.8), interp="LINEAR")

    # Pulsing ring scale
    key_transform(ring, f_s, scale=(0.94, 0.94, 0.94), interp="BEZIER")
    key_transform(ring, f_m, scale=(1.08, 1.08, 1.08), interp="BEZIER")
    key_transform(ring, f_e, scale=(0.96, 0.96, 0.96), interp="BEZIER")

    # Point light inside cutaway
    ld = bpy.data.lights.new("Cutaway_Fire_Light", type="POINT")
    ld.color = (1.0, 0.45, 0.12)
    ld.energy = 1200.0
    lo = bpy.data.objects.new("Cutaway_Fire_Light", ld)
    lo.location = origin + Vector((0, 0.5, 0.6))
    col.objects.link(lo)

    return origin


# ---------------------------------------------------------------------------
# Build 3D Globe Transition Set (Beat 2: India -> Atlantic -> New York)
# ---------------------------------------------------------------------------
def latlon_to_vec(lat_deg, lon_deg, radius):
    lat = math.radians(lat_deg)
    lon = math.radians(lon_deg)
    x = radius * math.cos(lat) * math.cos(lon)
    y = radius * math.cos(lat) * math.sin(lon)
    z = radius * math.sin(lat)
    return Vector((x, y, z))


def build_globe_set(mats, total_frames):
    col = get_collection("Globe_Set")
    origin = Vector((-420.0, 0.0, 220.0))
    radius = 12.0

    # Ocean sphere
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=32, radius=radius)
    globe = create_mesh_obj("Earth_Globe", bm, mat=mats["globe_ocean"], col=col)
    globe.location = origin

    # Stylized continent patches (India, Europe/Africa, North America) for crisp silhouette
    land_blobs = [
        # (lat, lon, sx, sy, sz)
        (21.0, 79.0, 2.2, 2.0, 0.45),     # India
        (36.0, 95.0, 4.4, 3.8, 0.42),     # Asia
        (48.0, 12.0, 2.8, 2.6, 0.40),     # Europe
        (8.0, 20.0, 3.6, 4.2, 0.42),      # Africa
        (40.0, -98.0, 4.8, 3.4, 0.42),    # North America
        (-14.0, -58.0, 2.6, 3.6, 0.40),   # South America
    ]
    for i, (lat, lon, sx, sy, sz) in enumerate(land_blobs):
        p = latlon_to_vec(lat, lon, radius + 0.08)
        bm_l = bmesh.new()
        bmesh.ops.create_uvsphere(bm_l, u_segments=16, v_segments=12, radius=1.0)
        bmesh.ops.scale(bm_l, vec=(sx, sy, sz), verts=bm_l.verts)
        lo = create_mesh_obj(f"Globe_Land_{i}", bm_l, mat=mats["globe_land"], col=col)
        lo.location = origin + p
        lo.rotation_euler = p.to_track_quat("Z", "Y").to_euler()

    # Beacon Pins: India (21N, 78E) -> New York (40.7N, -74W)
    p_ind = latlon_to_vec(21.0, 78.0, radius + 0.35)
    p_ny = latlon_to_vec(40.7, -74.0, radius + 0.35)

    for nm, pv, mat in [("Pin_India", p_ind, mats["globe_pin_india"]), ("Pin_NY", p_ny, mats["globe_pin_ny"])]:
        bm_p = bmesh.new()
        bmesh.ops.create_uvsphere(bm_p, u_segments=14, v_segments=10, radius=0.42)
        po = create_mesh_obj(nm, bm_p, mat=mat, col=col)
        po.location = origin + pv

    # Luminous great-circle arc (~12,000 km)
    curve_data = bpy.data.curves.new("India_NY_Arc", type="CURVE")
    curve_data.dimensions = "3D"
    curve_data.bevel_depth = 0.14
    curve_data.bevel_resolution = 4
    spline = curve_data.splines.new("POLY")
    steps = 48
    spline.points.add(steps)
    for i in range(steps + 1):
        t = i / steps
        # Spherical lerp with altitude arch
        v = p_ind.normalized().lerp(p_ny.normalized(), t).normalized()
        arch = math.sin(t * math.pi) * 4.2
        pt = origin + v * (radius + 0.35 + arch)
        spline.points[i].co = (pt.x, pt.y, pt.z, 1.0)
    arc_obj = bpy.data.objects.new("India_NY_Arc", curve_data)
    arc_obj.data.materials.append(mats["globe_pin_india"])
    col.objects.link(arc_obj)

    # Animate curve draw-on during Beat 2 (9-12s)
    f_s = max(1, int(total_frames * (9.0 / 63.0)))
    f_e = min(total_frames, int(total_frames * (12.0 / 63.0)))
    curve_data.bevel_factor_end = 0.0
    curve_data.keyframe_insert(data_path="bevel_factor_end", frame=f_s)
    curve_data.bevel_factor_end = 1.0
    curve_data.keyframe_insert(data_path="bevel_factor_end", frame=f_e)

    # Gentle key light illuminating the Atlantic/India/NY globe arc
    ld = bpy.data.lights.new("Globe_Sun", type="AREA")
    ld.energy = 16000.0
    ld.size = 18.0
    ld.color = (0.85, 0.94, 1.0)
    lo = bpy.data.objects.new("Globe_Sun", ld)
    lo.location = origin + Vector((20, 12, 24))
    lo.rotation_euler = (origin - lo.location).to_track_quat("-Z", "Y").to_euler()
    col.objects.link(lo)

    return origin, p_ind, p_ny


# ---------------------------------------------------------------------------
# Build Hudson River, Ice Floes, Manhattan/NJ Skylines, LaGuardia Corridor
# ---------------------------------------------------------------------------
def build_hudson_environment(mats, total_frames):
    col = get_collection("Hudson_Environment")

    # Massive reflective icy river surface (Z = 0)
    bm_w = bmesh.new()
    bmesh.ops.create_grid(bm_w, x_segments=64, y_segments=96, size=1.0)
    bmesh.ops.scale(bm_w, vec=(160.0, 950.0, 1.0), verts=bm_w.verts)
    river = create_mesh_obj("Hudson_River", bm_w, mat=mats["water"], col=col, smooth=True)

    # Animate ripple translation along river (-Y flow)
    w_nt = mats["water"].node_tree
    mp = w_nt.nodes.get("WaterRippleMapping")
    if mp:
        mp.inputs["Location"].default_value = (0.0, 0.0, 0.0)
        mp.inputs["Location"].keyframe_insert(data_path="default_value", frame=1)
        mp.inputs["Location"].default_value = (0.0, 18.0, 0.0)
        mp.inputs["Location"].keyframe_insert(data_path="default_value", frame=total_frames)

    # Winter slush/ice floes hugging riverbanks
    rng = random.Random(2009)
    bm_ice = bmesh.new()
    for _ in range(90):
        side = rng.choice([-1, 1])
        x = side * rng.uniform(52.0, 98.0)
        y = rng.uniform(-340.0, 340.0)
        sx = rng.uniform(4.0, 13.0)
        sy = rng.uniform(5.0, 16.0)
        g = bmesh.ops.create_grid(bm_ice, x_segments=1, y_segments=1, size=1.0)
        bmesh.ops.scale(bm_ice, vec=(sx, sy, 1.0), verts=g["verts"])
        bmesh.ops.translate(bm_ice, vec=(x, y, 0.06), verts=g["verts"])
    create_mesh_obj("Hudson_IceFloes", bm_ice, mat=mats["ice_floe"], col=col, smooth=False)

    # Ground land slabs on both Manhattan (East, +X) and New Jersey (West, -X) banks
    for side, tag in [(1, "Manhattan"), (-1, "NewJersey")]:
        bm_g = bmesh.new()
        bmesh.ops.create_cube(bm_g, size=1.0)
        bmesh.ops.scale(bm_g, vec=(240.0, 960.0, 4.0), verts=bm_g.verts)
        bmesh.ops.translate(bm_g, vec=(side * 226.0, 0.0, 1.2), verts=bm_g.verts)
        create_mesh_obj(f"{tag}_Ground", bm_g, mat=mats["ground_city"], col=col, smooth=False)

    # Procedural NYC Skyscrapers (batched by material for ultra-fast EEVEE/Cycles renders)
    tower_bms = [bmesh.new(), bmesh.new(), bmesh.new()]
    beacon_bm = bmesh.new()

    for side in (1, -1):
        # Manhattan (+X) is taller & denser; NJ (-X) is slightly lower waterfront skyline
        max_h = 148.0 if side == 1 else 78.0
        cols_x = 5 if side == 1 else 3
        for row_y in range(-380, 420, 28):
            for cx in range(cols_x):
                bx = side * (118.0 + cx * 26.0 + rng.uniform(-6, 6))
                by = row_y + rng.uniform(-7, 7)
                w = rng.uniform(14.0, 24.0)
                d = rng.uniform(14.0, 24.0)
                h = rng.uniform(24.0, max_h) * (1.25 if (side == 1 and -90 < by < 140) else 0.78)
                t_idx = rng.randint(0, 2)

                g = bmesh.ops.create_cube(tower_bms[t_idx], size=1.0)
                bmesh.ops.scale(tower_bms[t_idx], vec=(w, d, h), verts=g["verts"])
                bmesh.ops.translate(tower_bms[t_idx], vec=(bx, by, 3.0 + h * 0.5), verts=g["verts"])

                # Setback crown on tall buildings
                if h > 68.0:
                    g2 = bmesh.ops.create_cube(tower_bms[t_idx], size=1.0)
                    bmesh.ops.scale(tower_bms[t_idx], vec=(w * 0.62, d * 0.62, 16.0), verts=g2["verts"])
                    bmesh.ops.translate(tower_bms[t_idx], vec=(bx, by, 3.0 + h + 8.0), verts=g2["verts"])

                    # Red aviation warning beacon on rooftops
                    gb = bmesh.ops.create_uvsphere(beacon_bm, u_segments=6, v_segments=4, radius=0.9)
                    bmesh.ops.translate(beacon_bm, vec=(bx, by, 3.0 + h + 17.5), verts=gb["verts"])

    for i, tbm in enumerate(tower_bms):
        create_mesh_obj(f"NYC_Skyscrapers_{i}", tbm, mat=mats[f"tower_{i}"], col=col, smooth=False)
    create_mesh_obj("NYC_RooftopBeacons", beacon_bm, mat=mats["nav_red"], col=col, smooth=True)

    # Distant LaGuardia runway lights for Beat 3 takeoff climb look-dev
    bm_rw = bmesh.new()
    for i in range(18):
        for sx in (-16.0, 16.0):
            g = bmesh.ops.create_uvsphere(bm_rw, u_segments=8, v_segments=6, radius=0.65)
            bmesh.ops.translate(bm_rw, vec=(sx, -390.0 + i * 24.0, 1.4), verts=g["verts"])
    create_mesh_obj("LaGuardia_RunwayLights", bm_rw, mat=mats["runway_light"], col=col)


# ---------------------------------------------------------------------------
# Build Cockpit Micro-Set + Pilot Silhouette (Beats 7, 9, 14)
# ---------------------------------------------------------------------------
def build_cockpit_set(mats):
    col = get_collection("Cockpit_Set")
    origin = Vector((0.0, 460.0, 260.0))
    rig = add_empty("Cockpit_Rig", col=col, loc=origin)

    # Glare shield / instrument console
    bm_d = bmesh.new()
    bmesh.ops.create_cube(bm_d, size=1.0)
    bmesh.ops.scale(bm_d, vec=(3.4, 1.1, 0.9), verts=bm_d.verts)
    bmesh.ops.translate(bm_d, vec=(0.0, 1.4, -0.38), verts=bm_d.verts)
    dash = create_mesh_obj("Cockpit_Dash", bm_d, mat=mats["cockpit_panel"], col=col, smooth=False)
    dash.parent = rig

    # Overhead panel
    bm_o = bmesh.new()
    bmesh.ops.create_cube(bm_o, size=1.0)
    bmesh.ops.scale(bm_o, vec=(2.6, 1.6, 0.22), verts=bm_o.verts)
    bmesh.ops.rotate(bm_o, cent=(0, 0, 0), matrix=Matrix.Rotation(math.radians(-18), 3, "X"), verts=bm_o.verts)
    bmesh.ops.translate(bm_o, vec=(0.0, 0.65, 1.18), verts=bm_o.verts)
    ovh = create_mesh_obj("Cockpit_Overhead", bm_o, mat=mats["cockpit_panel"], col=col, smooth=False)
    ovh.parent = rig

    # Glowing PFD/ND glass displays
    for idx, (x, mat) in enumerate(
        [(-0.92, mats["cockpit_screen_cyan"]), (-0.32, mats["cockpit_screen_cyan"]), (0.28, mats["cockpit_screen_amber"]), (0.88, mats["cockpit_screen_cyan"])]
    ):
        bm_s = bmesh.new()
        bmesh.ops.create_cube(bm_s, size=1.0)
        bmesh.ops.scale(bm_s, vec=(0.44, 0.06, 0.34), verts=bm_s.verts)
        bmesh.ops.rotate(bm_s, cent=(0, 0, 0), matrix=Matrix.Rotation(math.radians(-16), 3, "X"), verts=bm_s.verts)
        bmesh.ops.translate(bm_s, vec=(x, 0.96, -0.02), verts=bm_s.verts)
        scr = create_mesh_obj(f"Cockpit_Display_{idx}", bm_s, mat=mat, col=col, smooth=False)
        scr.parent = rig

    # Windshield structural pillars
    for px in (-1.45, -0.52, 0.52, 1.45):
        bm_p = bmesh.new()
        bmesh.ops.create_cube(bm_p, size=1.0)
        bmesh.ops.scale(bm_p, vec=(0.11, 0.14, 1.45), verts=bm_p.verts)
        bmesh.ops.rotate(bm_p, cent=(0, 0, 0), matrix=Matrix.Rotation(math.radians(-26), 3, "X"), verts=bm_p.verts)
        bmesh.ops.translate(bm_p, vec=(px, 1.62, 0.62), verts=bm_p.verts)
        pil = create_mesh_obj(f"Cockpit_Pillar_{px:.1f}", bm_p, mat=mats["cockpit_panel"], col=col, smooth=False)
        pil.parent = rig

    # Captain Sully silhouette (left seat)
    pilot = add_empty("Pilot_Sully", parent=rig, col=col, loc=(-0.72, 0.10, -0.05))
    bm_torso = bmesh.new()
    bmesh.ops.create_cube(bm_torso, size=1.0)
    bmesh.ops.scale(bm_torso, vec=(0.56, 0.34, 0.72), verts=bm_torso.verts)
    torso = create_mesh_obj("Pilot_Torso", bm_torso, mat=mats["pilot_suit"], col=col)
    torso.parent = pilot

    bm_head = bmesh.new()
    bmesh.ops.create_uvsphere(bm_head, u_segments=16, v_segments=12, radius=0.17)
    bmesh.ops.scale(bm_head, vec=(0.92, 1.0, 1.12), verts=bm_head.verts)
    bmesh.ops.translate(bm_head, vec=(0.0, 0.0, 0.54), verts=bm_head.verts)
    head = create_mesh_obj("Pilot_Head", bm_head, mat=mats["pilot_skin"], col=col)
    head.parent = pilot

    # Warm instrument bounce light & cool windshield rim light
    lw = bpy.data.lights.new("Cockpit_WarmGlow", type="AREA")
    lw.color = (1.0, 0.62, 0.24)
    lw.energy = 110.0
    lw.size = 1.6
    lwo = bpy.data.objects.new("Cockpit_WarmGlow", lw)
    lwo.location = origin + Vector((-0.2, 0.85, 0.05))
    lwo.rotation_euler = Euler((math.radians(82), 0, math.radians(180)), "XYZ")
    col.objects.link(lwo)

    lc = bpy.data.lights.new("Cockpit_RimCyan", type="AREA")
    lc.color = (0.58, 0.82, 1.0)
    lc.energy = 180.0
    lc.size = 2.4
    lco = bpy.data.objects.new("Cockpit_RimCyan", lc)
    lco.location = origin + Vector((-1.1, 2.2, 1.1))
    lco.rotation_euler = (origin + Vector((-0.72, 0.1, 0.45)) - lco.location).to_track_quat("-Z", "Y").to_euler()
    col.objects.link(lco)

    return origin


# ---------------------------------------------------------------------------
# Dynamic VFX (Geese Flock, Sparks, Smoke, Return/Risk Arcs, Touchdown Splash)
# ---------------------------------------------------------------------------
def build_geese_flock(mats, total_frames):
    col = get_collection("VFX_Geese")
    flock_root = add_empty("Geese_Flock", col=col, loc=(0, 80, 56))
    rng = random.Random(1549)

    for i in range(22):
        # V-formation scatter
        row = i // 2
        side = -1 if i % 2 == 0 else 1
        gx = side * (row * 1.45 + rng.uniform(-0.4, 0.5))
        gy = -row * 1.2 + rng.uniform(-0.5, 0.5)
        gz = rng.uniform(-1.3, 1.4)

        b_root = add_empty(f"Goose_{i:02d}", parent=flock_root, col=col, loc=(gx, gy, gz))
        bm_b = bmesh.new()
        bmesh.ops.create_cone(bm_b, cap_ends=True, cap_tris=False, segments=8, radius1=0.22, radius2=0.05, depth=0.95)
        bmesh.ops.rotate(bm_b, cent=(0, 0, 0), matrix=Matrix.Rotation(math.radians(90), 3, "X"), verts=bm_b.verts)
        body = create_mesh_obj(f"Goose_Body_{i:02d}", bm_b, mat=mats["goose_body"], col=col)
        body.parent = b_root

        for wside, wtag in [(-1, "L"), (1, "R")]:
            bm_w = bmesh.new()
            bmesh.ops.create_cube(bm_w, size=1.0)
            bmesh.ops.scale(bm_w, vec=(1.05, 0.34, 0.045), verts=bm_w.verts)
            bmesh.ops.translate(bm_w, vec=(wside * 0.54, 0.0, 0.0), verts=bm_w.verts)
            wing = create_mesh_obj(f"Goose_Wing_{i:02d}_{wtag}", bm_w, mat=mats["goose_dark"], col=col, smooth=False)
            wing.parent = b_root
            # Wing flap keyframes during Beat 4
            f_s = max(1, int(total_frames * (19.0 / 63.0)))
            f_e = min(total_frames, int(total_frames * (25.0 / 63.0)))
            phase = i * 2
            for f in range(f_s, f_e + 1, 6):
                ang = 32.0 if ((f + phase) // 6) % 2 == 0 else -26.0
                key_transform(wing, f, rot_deg=(0, wside * ang, 0), interp="BEZIER")

    f_19 = max(1, int(total_frames * (19.0 / 63.0)))
    f_22 = int(total_frames * (22.4 / 63.0))
    f_25 = min(total_frames, int(total_frames * (25.0 / 63.0)))
    set_object_visibility_ranges(flock_root, total_frames, [(f_19, f_25)])
    for child in flock_root.children_recursive:
        set_object_visibility_ranges(child, total_frames, [(f_19, f_25)])

    # Flock crosses directly into both wing engines at Beat 4
    key_transform(flock_root, f_19, loc=(14.0, 62.0, 59.0), interp="LINEAR")
    key_transform(flock_root, f_22, loc=(0.0, 8.0, 54.0), interp="LINEAR")
    key_transform(flock_root, f_25, loc=(-12.0, -34.0, 49.0), interp="LINEAR")
    return flock_root


def build_smoke_and_sparks(mats, a320_rig, total_frames):
    col = get_collection("VFX_EngineFail")
    f_21 = int(total_frames * (21.5 / 63.0))
    f_25 = int(total_frames * (25.0 / 63.0))
    f_40 = int(total_frames * (40.0 / 63.0))

    # Impact sparks/fire flashes attached to both engine intakes
    for side, tag in [(-1, "L"), (1, "R")]:
        bm_sp = bmesh.new()
        bmesh.ops.create_icosphere(bm_sp, subdivisions=1, radius=1.55)
        sp = create_mesh_obj(f"Impact_Spark_{tag}", bm_sp, mat=mats["fire_orange"], col=col)
        sp.parent = a320_rig
        sp.location = Vector((side * 5.8, 5.1, -1.55))
        set_object_visibility_ranges(sp, total_frames, [(f_21, f_25)])
        key_transform(sp, f_21, scale=(0.05, 0.05, 0.05), interp="BEZIER")
        key_transform(sp, f_21 + 14, scale=(1.35, 1.85, 1.35), interp="BEZIER")
        key_transform(sp, f_21 + 36, scale=(0.1, 0.1, 0.1), interp="BEZIER")
        key_transform(sp, f_21 + 58, scale=(1.05, 1.35, 1.05), interp="BEZIER")
        key_transform(sp, f_25, scale=(0.02, 0.02, 0.02), interp="BEZIER")

        # Soft smoke puff trail behind each engine
        for k in range(10):
            bm_sm = bmesh.new()
            bmesh.ops.create_uvsphere(bm_sm, u_segments=10, v_segments=8, radius=0.85 + k * 0.28)
            sm = create_mesh_obj(f"Smoke_{tag}_{k:02d}", bm_sm, mat=mats["smoke_grey"], col=col)
            sm.parent = a320_rig
            sm.location = Vector((side * 5.8, -0.5 - k * 3.4, -1.4 + k * 0.22))
            set_object_visibility_ranges(sm, total_frames, [(f_21, f_40)])


def build_tactical_arcs(mats, total_frames):
    """Beat 7 (33-36s) Cyan return vector + Beat 8 (36-39s) Red Manhattan collision risk arc."""
    col = get_collection("VFX_TacticalArcs")

    def make_dashed_arc(name, pts, mat, vis_range):
        objs = []
        for i in range(0, len(pts) - 1, 2):
            cd = bpy.data.curves.new(f"{name}_{i}", type="CURVE")
            cd.dimensions = "3D"
            cd.bevel_depth = 1.15
            sp = cd.splines.new("POLY")
            sp.points.add(1)
            sp.points[0].co = (*pts[i], 1.0)
            sp.points[1].co = (*pts[i + 1], 1.0)
            o = bpy.data.objects.new(f"{name}_{i}", cd)
            o.data.materials.append(mat)
            col.objects.link(o)
            set_object_visibility_ranges(o, total_frames, [vis_range])
            objs.append(o)
        return objs

    # Cyan return arc curving east/right toward LaGuardia corridor
    cyan_pts = []
    for i in range(28):
        t = i / 27.0
        ang = t * math.pi * 0.85
        x = 12.0 + math.sin(ang) * 95.0
        y = 10.0 + math.cos(ang) * 95.0 - 95.0
        z = 54.0 + t * 18.0
        cyan_pts.append((x, y, z))

    f_33 = int(total_frames * (33.0 / 63.0))
    f_36 = int(total_frames * (36.0 / 63.0))
    f_39 = int(total_frames * (39.0 / 63.0))

    make_dashed_arc("Return_Vector_Cyan", cyan_pts, mats["vector_cyan"], (f_33, f_36))

    # Red collision risk arc intersecting Manhattan skyscraper wall
    red_pts = []
    for i in range(28):
        t = i / 27.0
        x = t * 142.0
        y = -15.0 + math.sin(t * math.pi) * 65.0
        z = 44.0
        red_pts.append((x, y, z))
    make_dashed_arc("Collision_Risk_Red", red_pts, mats["alert_red"], (f_36, f_39))


def build_splash_and_rescue(mats, a320_rig, total_frames):
    col = get_collection("VFX_Splash_Rescue")
    f_52 = int(total_frames * (52.0 / 63.0))
    f_56 = int(total_frames * (56.0 / 63.0))
    f_end = total_frames

    # Twin sculpted white splash walls exploding on touchdown (Beat 12)
    rng = random.Random(15490)
    for side, tag in [(-1, "L"), (1, "R")]:
        splash_root = add_empty(f"Splash_Wall_{tag}", col=col, loc=(side * 3.8, -6.0, 0.2))
        bm = bmesh.new()
        for k in range(18):
            ang = -0.35 + k * 0.045
            rad = rng.uniform(2.6, 5.2)
            g = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=rad)
            bmesh.ops.scale(bm, vec=(0.75, 1.35, 1.45), verts=g["verts"])
            bmesh.ops.translate(
                bm,
                vec=(side * (2.5 + rng.uniform(0.0, 7.5)), -18.0 + k * 2.3 + rng.uniform(-1, 1), rad * 0.85),
                verts=g["verts"],
            )
        wall = create_mesh_obj(f"Splash_Mesh_{tag}", bm, mat=mats["splash_white"], col=col, smooth=True)
        wall.parent = splash_root

        set_object_visibility_ranges(wall, total_frames, [(f_52, f_56 + 18)])
        key_transform(splash_root, f_52, loc=(side * 3.0, -4.0, -1.5), scale=(0.25, 0.35, 0.12), interp="BEZIER")
        key_transform(splash_root, f_52 + 28, loc=(side * 9.5, -2.0, 0.6), scale=(1.35, 1.25, 1.55), interp="BEZIER")
        key_transform(splash_root, f_56 + 14, loc=(side * 15.0, -10.0, -1.8), scale=(1.6, 1.4, 0.25), interp="BEZIER")

    # Emergency inflatable slides + calm wing passengers hint (Beats 13-14)
    rescue_root = add_empty("Rescue_Slides", parent=a320_rig, col=col, loc=(0, 0, 0))
    bm_sl = bmesh.new()
    for side in (-1, 1):
        g = bmesh.ops.create_cube(bm_sl, size=1.0)
        bmesh.ops.scale(bm_sl, vec=(5.6, 2.1, 0.42), verts=g["verts"])
        bmesh.ops.translate(bm_sl, vec=(side * 4.7, 9.8, -0.45), verts=g["verts"])
    slides = create_mesh_obj("Evac_Slides", bm_sl, mat=mats["evac_yellow"], col=col, smooth=False)
    slides.parent = rescue_root
    set_object_visibility_ranges(slides, total_frames, [(f_56, f_end)])

    bm_px = bmesh.new()
    for side in (-1, 1):
        for p in range(7):
            wx = 3.8 + p * 1.15
            wz = -0.35 + (wx - 1.75) * 0.085 + 0.82
            g = bmesh.ops.create_cone(bm_px, cap_ends=True, segments=8, radius1=0.22, radius2=0.14, depth=1.65)
            bmesh.ops.translate(bm_px, vec=(side * wx, 2.0 - p * 0.45, wz), verts=g["verts"])
    px_obj = create_mesh_obj("Wing_Survivors_Hint", bm_px, mat=mats["pilot_suit"], col=col)
    px_obj.parent = rescue_root
    set_object_visibility_ranges(px_obj, total_frames, [(f_56, f_end)])


# ---------------------------------------------------------------------------
# Full 14-Beat Audio-Synced Animation & Camera Timeline
# ---------------------------------------------------------------------------
def animate_timeline(
    total_frames, a320_rig, fan_l, fan_r, light_objs, cutaway_origin, globe_info, cockpit_origin
):
    globe_origin, p_ind, p_ny = globe_info
    fps_scale = total_frames / 63.0

    def F(sec):
        return max(1, min(total_frames, int(round(sec * fps_scale))))

    # Camera setup (vertical 9:16 sensor)
    cam_col = get_collection("Cameras")
    cam_data = bpy.data.cameras.new("Main_Camera")
    cam_data.clip_start = 0.2
    cam_data.clip_end = 2500.0
    cam_data.sensor_fit = "VERTICAL"
    cam_data.sensor_height = 36.0
    cam = bpy.data.objects.new("Main_Camera", cam_data)
    cam_col.objects.link(cam)
    bpy.context.scene.camera = cam

    # Animate engine fan rotation: spinning fast 0-21s, slowing 21-25s, dead stop 25s+
    for fan in (fan_l, fan_r):
        key_transform(fan, 1, rot_deg=(0, 0, 0), interp="LINEAR")
        key_transform(fan, F(21.0), rot_deg=(0, 12600, 0), interp="BEZIER")
        key_transform(fan, F(25.0), rot_deg=(0, 13400, 0), interp="BEZIER")
        key_transform(fan, total_frames, rot_deg=(0, 13400, 0), interp="CONSTANT")

    # Blinking warning strobes & red anti-collision beacons (point lights + emissive bulbs)
    def get_emit_sock(mat_name):
        mat = bpy.data.materials.get(mat_name)
        if not mat or not mat.use_nodes:
            return None
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        return bsdf.inputs.get("Emission Strength") if bsdf else None

    strobe_sock = get_emit_sock("Strobe_White_Emit")
    beacon_sock = get_emit_sock("Beacon_Red_Emit")

    f_step = max(8, int(round(fps_scale * 0.65)))
    for f in range(1, total_frames + 1, f_step):
        on = ((f // f_step) % 2 == 0)
        for nm in ("Strobe_L", "Strobe_R"):
            _, ld = light_objs[nm]
            ld.energy = 260.0 if on else 0.0
            ld.keyframe_insert(data_path="energy", frame=f)
        for nm in ("Beacon_Top", "Beacon_Bottom"):
            _, ld = light_objs[nm]
            ld.energy = 190.0 if not on else 0.0
            ld.keyframe_insert(data_path="energy", frame=f)
        if strobe_sock is not None:
            strobe_sock.default_value = 32.0 if on else 0.0
            strobe_sock.keyframe_insert(data_path="default_value", frame=f)
        if beacon_sock is not None:
            beacon_sock.default_value = 24.0 if not on else 0.0
            beacon_sock.keyframe_insert(data_path="default_value", frame=f)

    # ---- SHOT-BY-SHOT CHOREOGRAPHY (CONSTANT cuts + BEZIER moves) ----
    def cut_plane(f_start, f_end, p0, r0, p1, r1):
        key_transform(a320_rig, f_start, loc=p0, rot_deg=r0, interp="BEZIER")
        key_transform(a320_rig, f_end, loc=p1, rot_deg=r1, interp="CONSTANT")

    def cut_cam(f_start, f_end, c0, t0, lens0, c1, t1, lens1):
        set_camera_look_at(cam, c0, t0, lens=lens0, frame=f_start, interp="BEZIER")
        set_camera_look_at(cam, c1, t1, lens=lens1, frame=f_end, interp="CONSTANT")

    # Beat 1 (00:00-00:09): Cold-open hook — low-angle glide over icy dark Hudson, slow pull-back
    cut_plane(F(0), F(9), (0, -36, 20), (3, -5, 0), (0, 20, 14), (2, -2, 0))
    cut_cam(F(0), F(9), (-19, -10, 5.5), (0, -32, 18), 32, (-34, 48, 9.0), (0, 18, 13), 26)

    # Beat 2 (00:09-00:12): Fast 3D globe zoom transition — India -> Atlantic -> New York arc
    cut_plane(F(9) + 1, F(12), (0, 0, -400), (0, 0, 0), (0, 0, -400), (0, 0, 0))
    cam_g0 = globe_origin + p_ind.normalized() * 34.0
    cam_g1 = globe_origin + p_ny.normalized() * 30.0
    cut_cam(F(9) + 1, F(12), cam_g0, globe_origin, 30, cam_g1, globe_origin, 28)

    # Beat 3 (00:12-00:19): LaGuardia crisp winter takeoff climb
    cut_plane(F(12) + 1, F(19), (0, -240, 18), (11, 0, 0), (0, -70, 52), (10, -2, 0))
    cut_cam(F(12) + 1, F(19), (26, -212, 14), (0, -236, 20), 34, (32, -32, 48), (0, -68, 52), 32)

    # Beat 4 (00:19-00:25): Geese strike both engines — dynamic front-3/4 tracking + shake
    f19, f25 = F(19) + 1, F(25)
    key_transform(a320_rig, f19, loc=(0, -18, 56), rot_deg=(4, 0, 0), interp="BEZIER")
    key_transform(a320_rig, F(22.5), loc=(0, 8, 54), rot_deg=(2, 3, -1), interp="BEZIER")
    key_transform(a320_rig, f25, loc=(0, 32, 48), rot_deg=(-2, -4, 1), interp="CONSTANT")
    cut_cam(f19, f25, (20, 12, 60), (0, -12, 56), 30, (17, 54, 49), (0, 30, 48), 28)

    # Beat 5 (00:25-00:30): Cutaway CFM56 turbine cross-section — red ring, shattering blades, spin-down
    cut_plane(F(25) + 1, F(30), (0, 0, -400), (0, 0, 0), (0, 0, -400), (0, 0, 0))
    cut_cam(
        F(25) + 1, F(30),
        cutaway_origin + Vector((-4.8, 3.6, 1.4)), cutaway_origin + Vector((0, 0.8, 0)), 38,
        cutaway_origin + Vector((-3.9, 1.2, 0.7)), cutaway_origin + Vector((0, 0.6, 0)), 44,
    )

    # Beat 6 (00:30-00:33): Eerie quiet glide silhouette — wide side profile above river
    cut_plane(F(30) + 1, F(33), (0, -35, 58), (-4, 0, 0), (0, 8, 46), (-5, 0, 0))
    cut_cam(F(30) + 1, F(33), (-56, -24, 52), (0, -28, 56), 36, (-52, 18, 42), (0, 8, 46), 34)

    # Beat 7 (00:33-00:36): Over-the-shoulder cockpit + dashed cyan return vector
    cut_plane(F(33) + 1, F(36), (0, -4, 46), (-3, -4, 0), (0, 22, 42), (-3, -6, 0))
    cut_cam(
        F(33) + 1, F(36),
        cockpit_origin + Vector((-0.25, -0.55, 0.65)), cockpit_origin + Vector((-0.35, 1.2, 0.02)), 24,
        cockpit_origin + Vector((-0.10, -0.35, 0.62)), cockpit_origin + Vector((-0.25, 1.2, 0.05)), 26,
    )

    # Beat 8 (00:36-00:39): High top-down aerial reveal — aircraft vs Manhattan skyscrapers + red risk arc
    cut_plane(F(36) + 1, F(39), (0, -30, 44), (-3, -6, 0), (0, 12, 38), (-3, -2, 0))
    cut_cam(F(36) + 1, F(39), (12, -25, 225), (36, 0, 32), 26, (20, 8, 255), (42, 6, 30), 24)

    # Beat 9 (00:39-00:41): Tight cockpit medium close-up — pilot silhouette tension (208s stake)
    cut_plane(F(39) + 1, F(41), (0, 0, -400), (0, 0, 0), (0, 0, -400), (0, 0, 0))
    cut_cam(
        F(39) + 1, F(41),
        cockpit_origin + Vector((-0.35, 1.05, 0.42)), cockpit_origin + Vector((-0.72, 0.12, 0.46)), 42,
        cockpit_origin + Vector((-0.44, 0.90, 0.44)), cockpit_origin + Vector((-0.72, 0.12, 0.48)), 48,
    )

    # Beat 10 (00:41-00:45): Decisive banking glide straightening directly over Hudson corridor
    cut_plane(F(41) + 1, F(45), (-24, -48, 34), (-3, -18, -10), (0, 10, 22), (0, -2, 0))
    cut_cam(F(41) + 1, F(45), (-6, 52, 42), (-14, -22, 26), 28, (6, 66, 26), (0, 8, 20), 30)

    # Beat 11 (00:45-00:52): Low river-skimming parallel shot (~10 deg nose-up, crisp water reflection!)
    cut_plane(F(45) + 1, F(52), (0, -56, 11.5), (10.2, 0, 0), (0, 12, 2.3), (10.5, 0, 0))
    cut_cam(F(45) + 1, F(52), (34, -46, 3.2), (0, -54, 6.2), 34, (32, 20, 2.4), (0, 12, 2.0), 36)

    # Beat 12 (00:52-00:56): Dynamic touchdown impact — twin massive white splash walls + float settle
    cut_plane(F(52) + 1, F(56), (0, -6, 1.6), (8.5, 0, 0), (0, 18, 0.35), (0.8, 0, 0))
    cut_cam(F(52) + 1, F(56), (-28, 18, 7.2), (0, -4, 3.0), 28, (-38, 42, 10.5), (0, 14, 2.2), 26)

    # Beat 13 (00:56-01:00): Miracle — slow heroic orbiting pull-back, calm floating A320 + survivors hint
    cut_plane(F(56) + 1, F(60), (0, 18, 0.35), (0.5, 0, 0), (0, 18, 0.35), (0.5, 0, 0))
    cut_cam(F(56) + 1, F(60), (34, 42, 14.0), (0, 18, 2.0), 30, (48, -14, 26.0), (0, 18, 2.0), 26)

    # Beat 14 (01:00-end): Final dignified reveal — warm cockpit rim-light Sully -> serene river fade
    cut_plane(F(60) + 1, total_frames, (0, 18, 0.35), (0.5, 0, 0), (0, 18, 0.35), (0.5, 0, 0))
    cut_cam(
        F(60) + 1, total_frames,
        cockpit_origin + Vector((-0.26, 0.92, 0.50)), cockpit_origin + Vector((-0.72, 0.12, 0.45)), 46,
        cockpit_origin + Vector((-0.18, 1.12, 0.56)), cockpit_origin + Vector((-0.72, 0.12, 0.44)), 38,
    )


# ---------------------------------------------------------------------------
# Render 6 Key-Beat Contact Sheet Preview Stills
# ---------------------------------------------------------------------------
def render_previews(out_dir, total_frames):
    os.makedirs(out_dir, exist_ok=True)
    scene = bpy.context.scene
    beats = [
        ("beat01_coldopen", 4.0),
        ("beat02_globe", 10.5),
        ("beat04_geese", 22.0),
        ("beat05_cutaway", 27.2),
        ("beat11_noseup", 49.5),
        ("beat13_miracle", 58.0),
    ]
    for label, sec in beats:
        fr = max(1, min(total_frames, int(round(total_frames * (sec / 63.0)))))
        scene.frame_set(fr)
        fp = os.path.join(out_dir, f"{label}_f{fr:04d}.png")
        scene.render.filepath = fp
        print(f"[Preview] Rendering {label} @ frame {fr} -> {fp}")
        bpy.ops.render.render(write_still=True)


# ---------------------------------------------------------------------------
# Main Entry
# ---------------------------------------------------------------------------
def main():
    args = parse_args()
    clear_scene()
    configure_render(args)
    setup_compositor()
    mats = build_materials()
    setup_world_and_lights(args.total_frames)

    build_hudson_environment(mats, args.total_frames)
    a320_rig, fan_l, fan_r, light_objs, _, _ = build_a320(mats)
    cutaway_origin = build_cutaway_engine(mats, args.total_frames)
    globe_info = build_globe_set(mats, args.total_frames)
    cockpit_origin = build_cockpit_set(mats)

    build_geese_flock(mats, args.total_frames)
    build_smoke_and_sparks(mats, a320_rig, args.total_frames)
    build_tactical_arcs(mats, args.total_frames)
    build_splash_and_rescue(mats, a320_rig, args.total_frames)

    animate_timeline(
        args.total_frames,
        a320_rig,
        fan_l,
        fan_r,
        light_objs,
        cutaway_origin,
        globe_info,
        cockpit_origin,
    )

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=args.out)
    print(f"[Done] Saved scene: {args.out} ({args.total_frames} frames @ {args.fps} fps, {args.res_x}x{args.res_y}, {args.engine})")

    if args.render_previews:
        render_previews(args.render_previews, args.total_frames)


if __name__ == "__main__":
    main()
