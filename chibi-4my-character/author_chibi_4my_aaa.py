"""Author AAA-rigged Chibi '4MY' variants (3 hair options, fixed wave, drawing-object grip & acting).

Generates local candidates under generated_assets/chibi_4my_character/aaa_options/ WITHOUT touching git:
  - Option A: Chibi_4MY_AAA_OptionA_SculptedLocks.glb (high-craft sculpted wavy locks + curls)
  - Option B: Chibi_4MY_AAA_OptionB_3DStrands.glb     (StitchPro 6.1 organic_layered_groom_v1 3D tapered prisms)
  - Option C: Chibi_4MY_AAA_OptionC_FeatheredCards.glb (StitchPro 6.1 organic_layered_groom_v1 feathered alpha cards)
  - Preview:  Chibi_4MY_AAA_DrawPreview.glb            (Option A + stylized paintbrush bound to prop_hand_R)
"""
import argparse
import copy
import json
import math
import shutil
import struct
import sys
from pathlib import Path
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import author_chibi_4my as v1

AAA_DIR = v1.OUT_ROOT / "aaa_options"
TMP_AAA = AAA_DIR / "_tmp"
BASE_TMP = v1.OUT_ROOT / "_tmp"


# ---------------- Exact FK Math Matching GeneralGlbGeodesicSkinner.cs ----------------
def _quat_from_ypr_deg(rx_deg: float, ry_deg: float, rz_deg: float) -> tuple[float, float, float, float]:
    """Match .NET Quaternion.CreateFromYawPitchRoll(yaw=ry, pitch=rx, roll=rz) -> (x, y, z, w)."""
    hy = math.radians(ry_deg) * 0.5
    hx = math.radians(rx_deg) * 0.5
    hz = math.radians(rz_deg) * 0.5
    cy, sy = math.cos(hy), math.sin(hy)
    cx, sx = math.cos(hx), math.sin(hx)
    cz, sz = math.cos(hz), math.sin(hz)
    # .NET System.Numerics CreateFromYawPitchRoll:
    w = cy * cx * cz + sy * sx * sz
    x = cy * sx * cz + sy * cx * sz
    y = sy * cx * cz - cy * sx * sz
    z = cy * cx * sz - sy * sx * cz
    n = math.sqrt(x * x + y * y + z * z + w * w) or 1.0
    return (x / n, y / n, z / n, w / n)


def _qmul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (
        aw * bx + ax * bw + ay * bz - az * by,
        aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw,
        aw * bw - ax * bx - ay * by - az * bz,
    )


def _qrot(q, v):
    qx, qy, qz, qw = q
    vx, vy, vz = v
    tx = 2.0 * (qy * vz - qz * vy)
    ty = 2.0 * (qz * vx - qx * vz)
    tz = 2.0 * (qx * vy - qy * vx)
    return [
        vx + qw * tx + (qy * tz - qz * ty),
        vy + qw * ty + (qz * tx - qx * tz),
        vz + qw * tz + (qx * ty - qy * tx),
    ]


def _interp_channel(times: list[float], vals: list[list[float]], t_sec: float) -> list[float]:
    if t_sec <= times[0]:
        return list(vals[0])
    if t_sec >= times[-1]:
        return list(vals[-1])
    for i in range(len(times) - 1):
        if times[i] <= t_sec <= times[i + 1]:
            u = (t_sec - times[i]) / max(1e-8, times[i + 1] - times[i])
            return [vals[i][k] * (1.0 - u) + vals[i + 1][k] * u for k in range(len(vals[i]))]
    return list(vals[-1])


def fk_check_clip(joints: list[dict], anim: dict, times_check: list[float]):
    """Log world FK joint positions at sample timestamps to verify wave height and drawing grip before rendering."""
    by_name = {j["name"]: j for j in joints}
    ch_rot = {}
    ch_trn = {}
    for ch in anim["channels"]:
        jn = ch["joint_name"]
        if "euler_xyz_deg" in ch:
            ch_rot[jn] = (ch["times_s"], ch["euler_xyz_deg"])
        if "translations_offset_m" in ch:
            ch_trn[jn] = (ch["times_s"], ch["translations_offset_m"])

    print(f"[FK Check] clip='{anim['name']}'", flush=True)
    for t in times_check:
        wpos = {}
        wrot = {}
        for j in joints:
            nm = j["name"]
            pnm = j.get("parent_name")
            rest_local = [j["head"][k] - by_name[pnm]["head"][k] for k in range(3)] if pnm else list(j["head"])
            if nm in ch_trn:
                off = _interp_channel(*ch_trn[nm], t)
                local_t = [rest_local[k] + off[k] for k in range(3)]
            else:
                local_t = rest_local
            if nm in ch_rot:
                ex, ey, ez = _interp_channel(*ch_rot[nm], t)
                local_q = _quat_from_ypr_deg(ex, ey, ez)
            else:
                local_q = (0.0, 0.0, 0.0, 1.0)
            if pnm:
                pr = wrot[pnm]
                pp = wpos[pnm]
                rt = _qrot(pr, local_t)
                wpos[nm] = [pp[k] + rt[k] for k in range(3)]
                wrot[nm] = _qmul(pr, local_q)
            else:
                wpos[nm] = local_t
                wrot[nm] = local_q
        hl = wpos["hand_L"]
        hr = wpos["hand_R"]
        pr = wpos["prop_hand_R"]
        hd = wpos["head"]
        print(
            f"  t={t:.2f}s head=({hd[0]:+.3f},{hd[1]:+.3f},{hd[2]:+.3f}) "
            f"hand_L=({hl[0]:+.3f},{hl[1]:+.3f},{hl[2]:+.3f}) "
            f"hand_R=({hr[0]:+.3f},{hr[1]:+.3f},{hr[2]:+.3f}) "
            f"prop_R=({pr[0]:+.3f},{pr[1]:+.3f},{pr[2]:+.3f})",
            flush=True,
        )


# ---------------- Step 1: High-Craft Sculpted Layered Hair (Option A) ----------------
def build_aaa_sculpted_hair(mcp: v1.McpClient, raw_dir: Path):
    """Build higher-resolution sculpted hair with center part, wispy tapered bangs, S-wave locks & spiral pigtails."""
    chestnut = [0.55, 0.31, 0.16]
    chestnut_hi = [0.77, 0.51, 0.28]
    chestnut_lo = [0.29, 0.14, 0.07]
    hair_g = lambda idx: v1.hair_graph(f"amy_hair_{idx}", chestnut, chestnut_hi, chestnut_lo, rough=0.76, seed=850 + idx)

    hair_prims = [
        # Inner scalp volume cap (keeps zero silhouette holes beneath layered lock ribbons)
        {"op": "smooth_union", "shape": "oriented_ellipsoid", "center": [0.0, 0.662, -0.024],
         "radii": [0.138, 0.132, 0.140], "axis_u": [1, 0, 0], "axis_v": [0, 0.99, 0.14], "axis_w": [0, -0.14, 0.99],
         "blend_radius_m": 0.018},
        # Sculpted crown halves framing a gentle natural center part crease
        {"op": "smooth_union", "shape": "oriented_ellipsoid", "center": [0.052, 0.686, -0.022],
         "radii": [0.104, 0.100, 0.122], "axis_u": [1, 0, 0], "axis_v": [0, 0.98, 0.18], "axis_w": [0, -0.18, 0.98],
         "mirror_x": True, "blend_radius_m": 0.014},
        # Subtle shallow parting dimple without exposing scalp
        {"op": "smooth_subtract", "shape": "capsule", "a": [0.0, 0.794, 0.046], "b": [0.0, 0.788, -0.080],
         "ra": 0.0045, "rb": 0.0045, "blend_radius_m": 0.005},

        # Back layered wavy ribbons & nape curls
        {"op": "smooth_union", "shape": "oriented_ellipsoid", "center": [0.0, 0.620, -0.056],
         "radii": [0.136, 0.116, 0.114], "axis_u": [1, 0, 0], "axis_v": [0, 1, 0], "axis_w": [0, 0, 1],
         "blend_radius_m": 0.018},
        {"op": "smooth_union", "shape": "capsule", "a": [0.030, 0.720, -0.104], "b": [0.044, 0.522, -0.136],
         "ra": 0.036, "rb": 0.024, "mirror_x": True, "blend_radius_m": 0.012},
        {"op": "smooth_union", "shape": "capsule", "a": [0.082, 0.694, -0.084], "b": [0.092, 0.530, -0.114],
         "ra": 0.034, "rb": 0.022, "mirror_x": True, "blend_radius_m": 0.012},
        {"op": "smooth_union", "shape": "capsule", "a": [0.120, 0.654, -0.048], "b": [0.124, 0.542, -0.072],
         "ra": 0.028, "rb": 0.018, "mirror_x": True, "blend_radius_m": 0.011},
        {"op": "smooth_union", "shape": "capsule", "a": [0.0, 0.680, -0.112], "b": [0.0, 0.514, -0.132],
         "ra": 0.038, "rb": 0.028, "blend_radius_m": 0.014},

        # Sweeping layered foreground bangs with tapered wispy points
        # Central wispy fringe strands
        {"op": "smooth_union", "shape": "capsule", "a": [0.008, 0.742, 0.056], "b": [-0.010, 0.658, 0.126],
         "ra": 0.026, "rb": 0.014, "blend_radius_m": 0.008},
        {"op": "smooth_union", "shape": "capsule", "a": [-0.010, 0.658, 0.126], "b": [-0.025, 0.640, 0.129],
         "ra": 0.014, "rb": 0.0055, "blend_radius_m": 0.005},
        # Asymmetric overlapping left/right bang locks
        {"op": "smooth_union", "shape": "capsule", "a": [0.018, 0.738, 0.054], "b": [0.038, 0.658, 0.123],
         "ra": 0.028, "rb": 0.016, "mirror_x": True, "blend_radius_m": 0.008},
        {"op": "smooth_union", "shape": "capsule", "a": [0.038, 0.658, 0.123], "b": [0.060, 0.642, 0.118],
         "ra": 0.016, "rb": 0.006, "mirror_x": True, "blend_radius_m": 0.005},
        {"op": "smooth_union", "shape": "capsule", "a": [0.042, 0.722, 0.044], "b": [0.098, 0.652, 0.088],
         "ra": 0.028, "rb": 0.016, "mirror_x": True, "blend_radius_m": 0.009},
        {"op": "smooth_union", "shape": "capsule", "a": [0.098, 0.652, 0.088], "b": [0.124, 0.608, 0.052],
         "ra": 0.016, "rb": 0.0065, "mirror_x": True, "blend_radius_m": 0.006},
        # Sideburn S-wave locks tucking behind ears cleanly
        {"op": "smooth_union", "shape": "capsule", "a": [0.106, 0.686, 0.024], "b": [0.140, 0.614, 0.014],
         "ra": 0.026, "rb": 0.014, "mirror_x": True, "blend_radius_m": 0.008},
        {"op": "smooth_union", "shape": "capsule", "a": [0.132, 0.618, 0.006], "b": [0.136, 0.562, -0.024],
         "ra": 0.018, "rb": 0.011, "mirror_x": True, "blend_radius_m": 0.007},
        # Clear opening for brows/eyes/face
        {"op": "smooth_subtract", "shape": "ellipsoid", "center": [0.0, 0.578, 0.080],
         "radii": [0.120, 0.062, 0.096], "blend_radius_m": 0.012},
    ]
    hair_main = v1.make_sdf_part(
        mcp, raw_dir, "Amy_HairMain_AAA", "Amy_HairMat",
        min_m=[-0.22, 0.43, -0.22], max_m=[0.22, 0.84, 0.20], cell_size_m=0.0040,
        prims=hair_prims, target_edge_m=0.0085, graph=hair_g(0), resolution=1024, target_triangles=12000,
    )

    pigtails = {}
    for side, sx in [("L", 1), ("R", -1)]:
        neck_pt = [sx * 0.136, 0.542, -0.036]
        mid_c = [sx * 0.180, 0.525, -0.048]
        tip_c = [sx * 0.228, 0.506, -0.056]
        puff_prims = [
            {"op": "smooth_union", "shape": "capsule", "a": [sx * 0.118, 0.550, -0.032], "b": neck_pt,
             "ra": 0.020, "rb": 0.016, "blend_radius_m": 0.008},
            {"op": "smooth_union", "shape": "capsule", "a": neck_pt, "b": mid_c,
             "ra": 0.024, "rb": 0.042, "blend_radius_m": 0.012},
            # Layered spiral curls wrapping outward toward tip
            {"op": "smooth_union", "shape": "capsule", "a": mid_c, "b": [sx * 0.230, 0.548, -0.034],
             "ra": 0.034, "rb": 0.020, "blend_radius_m": 0.011},
            {"op": "smooth_union", "shape": "capsule", "a": mid_c, "b": [sx * 0.236, 0.510, -0.052],
             "ra": 0.036, "rb": 0.022, "blend_radius_m": 0.011},
            {"op": "smooth_union", "shape": "capsule", "a": tip_c, "b": [sx * 0.214, 0.474, -0.042],
             "ra": 0.030, "rb": 0.016, "blend_radius_m": 0.010},
            {"op": "smooth_union", "shape": "capsule", "a": tip_c, "b": [sx * 0.186, 0.476, -0.082],
             "ra": 0.028, "rb": 0.016, "blend_radius_m": 0.010},
            {"op": "smooth_union", "shape": "capsule", "a": mid_c, "b": [sx * 0.198, 0.554, -0.086],
             "ra": 0.028, "rb": 0.016, "blend_radius_m": 0.010},
            {"op": "smooth_union", "shape": "capsule", "a": tip_c, "b": [sx * 0.244, 0.488, -0.068],
             "ra": 0.024, "rb": 0.012, "blend_radius_m": 0.008},
        ]
        pigtails[side] = v1.make_sdf_part(
            mcp, raw_dir, f"Amy_Pigtail_{side}_AAA", f"Amy_PigtailMat_{side}",
            min_m=[min(sx * 0.09, sx * 0.29) - 0.02, 0.40, -0.15],
            max_m=[max(sx * 0.09, sx * 0.29) + 0.02, 0.62, 0.04],
            cell_size_m=0.0038, prims=puff_prims, target_edge_m=0.0075,
            graph=hair_g(1 if sx > 0 else 2), resolution=512, target_triangles=3600,
        )
    return hair_main, pigtails


# ---------------- Step 2: Stylized Meadow Paintbrush Prop ----------------
def build_draw_brush_prop(mcp: v1.McpClient, raw_dir: Path) -> str:
    """Build a cute stylized wooden meadow paintbrush in Right Hand rest grip pose (prop_hand_R space)."""
    # Hand_R palm grip axis: back end [-0.232, 0.244, -0.026] -> palm [-0.217, 0.223, 0.026] -> tip [-0.194, 0.190, 0.106]
    # Handle + wood ferrule collar + painted cream/coral bristle tip
    p_handle = v1.make_spline_textured(
        mcp, raw_dir, "Amy_BrushHandle", "Amy_BrushHandleMat",
        [[-0.232, 0.244, -0.028], [-0.223, 0.231, 0.004], [-0.215, 0.220, 0.036], [-0.209, 0.212, 0.060]],
        rx=0.0062, ry=0.0062, profile_type="ellipse",
        scale_profile=[[0.0, 0.72], [0.45, 1.05], [0.85, 0.98], [1.0, 0.90]],
        graph=v1.solid_color_graph("amy_brush_wood", [0.82, 0.56, 0.34], rough=0.72, seed=1010),
        path_samples=16, resolution=256,
    )
    p_ferrule = v1.make_spline_textured(
        mcp, raw_dir, "Amy_BrushFerrule", "Amy_BrushFerruleMat",
        [[-0.209, 0.212, 0.059], [-0.203, 0.203, 0.080]],
        rx=0.0060, ry=0.0060, profile_type="ellipse",
        scale_profile=[[0.0, 1.0], [1.0, 0.95]],
        graph=v1.metal_graph("amy_brush_brass", [0.86, 0.75, 0.50], [0.96, 0.89, 0.72], [0.56, 0.42, 0.24], rough=0.42, metallic=0.35, seed=1012),
        path_samples=8, resolution=256,
    )
    p_tip = v1.make_spline_textured(
        mcp, raw_dir, "Amy_BrushBristles", "Amy_BrushBristlesMat",
        [[-0.203, 0.203, 0.079], [-0.198, 0.196, 0.095], [-0.193, 0.189, 0.112]],
        rx=0.0068, ry=0.0068, profile_type="ellipse",
        scale_profile=[[0.0, 0.85], [0.35, 1.15], [0.80, 0.55], [1.0, 0.14]],
        graph=v1.solid_color_graph("amy_brush_paint", [0.98, 0.52, 0.58], rough=0.68, seed=1014),
        path_samples=12, resolution=256,
    )
    brush_glb = str(raw_dir / "Amy_DrawBrush.glb")
    v1.clean(brush_glb)
    mcp.call("organic_component_fit_v1", {
        "mode": "merge_components",
        "component_glb_paths": [p_handle, p_ferrule, p_tip],
        "out_glb_path": brush_glb,
    })
    return brush_glb


# ---------------- Step 3: AAA 39-Joint Skeleton & 4 Acting Animations ----------------
def aaa_joints_and_animations():
    joints = [
        # Core Spine (5)
        {"name": "pelvis", "parent": -1, "head": [0.0, 0.255, 0.0], "tail": [0.0, 0.315, 0.0], "radius_m": 0.095},
        {"name": "spine", "parent_name": "pelvis", "head": [0.0, 0.315, 0.0], "tail": [0.0, 0.375, 0.0], "radius_m": 0.095},
        {"name": "chest", "parent_name": "spine", "head": [0.0, 0.375, 0.0], "tail": [0.0, 0.440, 0.0], "radius_m": 0.095},
        {"name": "neck", "parent_name": "chest", "head": [0.0, 0.440, -0.004], "tail": [0.0, 0.488, -0.006], "radius_m": 0.048},
        {"name": "head", "parent_name": "neck", "head": [0.0, 0.488, -0.006], "tail": [0.0, 0.760, 0.0], "radius_m": 0.145},

        # Facial Acting Rig (5) - tiny radius so body skin doesn't bleed
        {"name": "eye_L", "parent_name": "head", "head": [0.056, 0.586, 0.110], "tail": [0.056, 0.586, 0.132], "radius_m": 0.003},
        {"name": "eye_R", "parent_name": "head", "head": [-0.056, 0.586, 0.110], "tail": [-0.056, 0.586, 0.132], "radius_m": 0.003},
        {"name": "brow_L", "parent_name": "head", "head": [0.056, 0.634, 0.116], "tail": [0.056, 0.638, 0.130], "radius_m": 0.003},
        {"name": "brow_R", "parent_name": "head", "head": [-0.056, 0.634, 0.116], "tail": [-0.056, 0.638, 0.130], "radius_m": 0.003},
        {"name": "mouth_ctrl", "parent_name": "head", "head": [0.0, 0.528, 0.116], "tail": [0.0, 0.528, 0.132], "radius_m": 0.003},

        # 2-Bone Secondary-Motion Pigtails (4)
        {"name": "pigtail_L_0", "parent_name": "head", "head": [0.135, 0.542, -0.036], "tail": [0.184, 0.522, -0.048], "radius_m": 0.005},
        {"name": "pigtail_L_1", "parent_name": "pigtail_L_0", "head": [0.184, 0.522, -0.048], "tail": [0.232, 0.502, -0.058], "radius_m": 0.005},
        {"name": "pigtail_R_0", "parent_name": "head", "head": [-0.135, 0.542, -0.036], "tail": [-0.184, 0.522, -0.048], "radius_m": 0.005},
        {"name": "pigtail_R_1", "parent_name": "pigtail_R_0", "head": [-0.184, 0.522, -0.048], "tail": [-0.232, 0.502, -0.058], "radius_m": 0.005},

        # Left Arm + 3 Finger Grip Chains + Prop Socket (8)
        {"name": "clavicle_L", "parent_name": "chest", "head": [0.020, 0.415, 0.0], "tail": [0.114, 0.408, 0.0], "radius_m": 0.044},
        {"name": "upperarm_L", "parent_name": "clavicle_L", "head": [0.114, 0.408, 0.0], "tail": [0.172, 0.325, 0.0], "radius_m": 0.038},
        {"name": "forearm_L", "parent_name": "upperarm_L", "head": [0.172, 0.325, 0.0], "tail": [0.214, 0.262, 0.014], "radius_m": 0.034},
        {"name": "hand_L", "parent_name": "forearm_L", "head": [0.214, 0.262, 0.014], "tail": [0.236, 0.234, 0.018], "radius_m": 0.026},
        {"name": "thumb_L", "parent_name": "hand_L", "head": [0.218, 0.248, 0.026], "tail": [0.212, 0.224, 0.045], "radius_m": 0.011},
        {"name": "index_L", "parent_name": "hand_L", "head": [0.228, 0.236, 0.026], "tail": [0.244, 0.208, 0.036], "radius_m": 0.010},
        {"name": "fingers_L", "parent_name": "hand_L", "head": [0.236, 0.237, 0.010], "tail": [0.254, 0.212, 0.010], "radius_m": 0.014},
        {"name": "prop_hand_L", "parent_name": "hand_L", "head": [0.215, 0.222, 0.026], "tail": [0.194, 0.190, 0.106], "radius_m": 0.002},

        # Right Arm + 3 Finger Grip Chains + Prop Socket (8)
        {"name": "clavicle_R", "parent_name": "chest", "head": [-0.020, 0.415, 0.0], "tail": [-0.114, 0.408, 0.0], "radius_m": 0.044},
        {"name": "upperarm_R", "parent_name": "clavicle_R", "head": [-0.114, 0.408, 0.0], "tail": [-0.172, 0.325, 0.0], "radius_m": 0.038},
        {"name": "forearm_R", "parent_name": "upperarm_R", "head": [-0.172, 0.325, 0.0], "tail": [-0.214, 0.262, 0.014], "radius_m": 0.034},
        {"name": "hand_R", "parent_name": "forearm_R", "head": [-0.214, 0.262, 0.014], "tail": [-0.236, 0.234, 0.018], "radius_m": 0.026},
        {"name": "thumb_R", "parent_name": "hand_R", "head": [-0.218, 0.248, 0.026], "tail": [-0.212, 0.224, 0.045], "radius_m": 0.011},
        {"name": "index_R", "parent_name": "hand_R", "head": [-0.228, 0.236, 0.026], "tail": [-0.244, 0.208, 0.036], "radius_m": 0.010},
        {"name": "fingers_R", "parent_name": "hand_R", "head": [-0.236, 0.237, 0.010], "tail": [-0.254, 0.212, 0.010], "radius_m": 0.014},
        {"name": "prop_hand_R", "parent_name": "hand_R", "head": [-0.215, 0.222, 0.026], "tail": [-0.194, 0.190, 0.106], "radius_m": 0.002},

        # Legs & Feet (8)
        {"name": "thigh_L", "parent_name": "pelvis", "head": [0.056, 0.255, 0.004], "tail": [0.060, 0.145, 0.006], "radius_m": 0.058},
        {"name": "calf_L", "parent_name": "thigh_L", "head": [0.060, 0.145, 0.006], "tail": [0.062, 0.055, 0.0], "radius_m": 0.046},
        {"name": "foot_L", "parent_name": "calf_L", "head": [0.062, 0.042, -0.006], "tail": [0.062, 0.034, 0.046], "radius_m": 0.042},
        {"name": "toe_L", "parent_name": "foot_L", "head": [0.062, 0.034, 0.046], "tail": [0.062, 0.032, 0.072], "radius_m": 0.032},

        {"name": "thigh_R", "parent_name": "pelvis", "head": [-0.056, 0.255, 0.004], "tail": [-0.060, 0.145, 0.006], "radius_m": 0.058},
        {"name": "calf_R", "parent_name": "thigh_R", "head": [-0.060, 0.145, 0.006], "tail": [-0.062, 0.055, 0.0], "radius_m": 0.046},
        {"name": "foot_R", "parent_name": "calf_R", "head": [-0.062, 0.042, -0.006], "tail": [-0.062, 0.034, 0.046], "radius_m": 0.042},
        {"name": "toe_R", "parent_name": "foot_R", "head": [-0.062, 0.034, 0.046], "tail": [-0.062, 0.032, 0.072], "radius_m": 0.032},
    ]

    # Grip keyframes for Right Hand holding a stylus/paintbrush cleanly between thumb, index, and curled fingers
    grip_thumb_R = [-22, 8, 28]
    grip_index_R = [-38, -6, 36]
    grip_fingers_R = [-42, 0, 52]

    animations = [
        # Clip 0: Expressive Joyful Wave (2.0 s, 7 keyframes) - forward-bent elbow beside cheek, open palm, cheerful bounce
        {
            "name": "happy_wave",
            "channels": [
                {"joint_name": "pelvis", "times_s": [0.0, 0.25, 0.55, 0.90, 1.25, 1.65, 2.0],
                 "translations_offset_m": [[0,0,0], [0.003,-0.005,0], [-0.008,0.009,0], [-0.010,0.011,0], [-0.008,0.008,0], [-0.003,0.003,0], [0,0,0]],
                 "euler_xyz_deg": [[0,0,0], [1,-3,2], [-2,5,-2], [-2,6,-3], [-2,5,-2], [0,3,-1], [0,0,0]]},
                {"joint_name": "spine", "times_s": [0.0, 0.25, 0.55, 0.90, 1.25, 1.65, 2.0],
                 "euler_xyz_deg": [[0,0,0], [2,-2,1], [-2,5,-2], [-2,6,-3], [-2,5,-2], [-1,2,-1], [0,0,0]]},
                {"joint_name": "chest", "times_s": [0.0, 0.25, 0.55, 0.90, 1.25, 1.65, 2.0],
                 "euler_xyz_deg": [[0,0,0], [1,0,1], [-2,4,-2], [-2,4,-2], [-2,4,-2], [-1,2,-1], [0,0,0]]},
                {"joint_name": "neck", "times_s": [0.0, 0.25, 0.55, 0.90, 1.25, 1.65, 2.0],
                 "euler_xyz_deg": [[0,0,0], [1,2,1], [0,-4,-3], [1,-5,-3], [0,-4,-2], [0,-2,-1], [0,0,0]]},
                {"joint_name": "head", "times_s": [0.0, 0.25, 0.55, 0.90, 1.25, 1.65, 2.0],
                 "euler_xyz_deg": [[0,0,0], [2,3,2], [1,-6,-6], [2,-7,-7], [1,-6,-5], [0,-2,-2], [0,0,0]]},
                # Eye contact tracking forward
                {"joint_name": "eye_L", "times_s": [0.0, 0.55, 0.90, 1.25, 2.0],
                 "euler_xyz_deg": [[0,0,0], [0,-3,0], [0,-3,0], [0,-3,0], [0,0,0]]},
                {"joint_name": "eye_R", "times_s": [0.0, 0.55, 0.90, 1.25, 2.0],
                 "euler_xyz_deg": [[0,0,0], [0,-3,0], [0,-3,0], [0,-3,0], [0,0,0]]},
                {"joint_name": "brow_L", "times_s": [0.0, 0.35, 0.90, 1.45, 2.0],
                 "translations_offset_m": [[0,0,0], [0,0.003,0], [0,0.004,0], [0,0.003,0], [0,0,0]]},
                {"joint_name": "brow_R", "times_s": [0.0, 0.35, 0.90, 1.45, 2.0],
                 "translations_offset_m": [[0,0,0], [0,0.003,0], [0,0.004,0], [0,0.003,0], [0,0,0]]},
                {"joint_name": "mouth_ctrl", "times_s": [0.0, 0.45, 0.90, 1.45, 2.0],
                 "translations_offset_m": [[0,0,0], [0,0.002,0.001], [0,0.0025,0.001], [0,0.002,0.001], [0,0,0]]},
                # 2-bone Pigtail overlapping bounce & drag
                {"joint_name": "pigtail_L_0", "times_s": [0.0, 0.30, 0.65, 1.00, 1.35, 1.70, 2.0],
                 "euler_xyz_deg": [[0,0,0], [0,0,6], [-3,0,-8], [-4,2,-10], [-2,0,-6], [0,0,4], [0,0,0]]},
                {"joint_name": "pigtail_L_1", "times_s": [0.0, 0.38, 0.72, 1.08, 1.42, 1.76, 2.0],
                 "euler_xyz_deg": [[0,0,0], [0,0,10], [-4,0,-12], [-5,0,-14], [-3,0,-9], [0,0,6], [0,0,0]]},
                {"joint_name": "pigtail_R_0", "times_s": [0.0, 0.30, 0.65, 1.00, 1.35, 1.70, 2.0],
                 "euler_xyz_deg": [[0,0,0], [0,0,-6], [-2,0,-8], [-3,0,-10], [-2,0,-6], [0,0,-4], [0,0,0]]},
                {"joint_name": "pigtail_R_1", "times_s": [0.0, 0.38, 0.72, 1.08, 1.42, 1.76, 2.0],
                 "euler_xyz_deg": [[0,0,0], [0,0,-9], [-3,0,-12], [-4,0,-14], [-2,0,-9], [0,0,-5], [0,0,0]]},

                # Left Arm Wave: arm angled slightly forward (+Z) and elbow bent cleanly up beside cheek (ry<0 on L swings forward!)
                {"joint_name": "clavicle_L", "times_s": [0.0, 0.25, 0.55, 0.90, 1.25, 1.65, 2.0],
                 "euler_xyz_deg": [[0,0,0], [0,-4,4], [0,-12,14], [0,-12,15], [0,-12,14], [0,-6,7], [0,0,0]]},
                {"joint_name": "upperarm_L", "times_s": [0.0, 0.25, 0.55, 0.90, 1.25, 1.65, 2.0],
                 "euler_xyz_deg": [[0,0,0], [-14,-10,16], [-34,-30,44], [-36,-32,46], [-34,-30,44], [-18,-14,22], [0,0,0]]},
                {"joint_name": "forearm_L", "times_s": [0.0, 0.25, 0.55, 0.90, 1.25, 1.65, 2.0],
                 "euler_xyz_deg": [[0,0,0], [6,-6,26], [18,-14,76], [16,-14,52], [18,-14,78], [8,-8,38], [0,0,0]]},
                {"joint_name": "hand_L", "times_s": [0.0, 0.25, 0.55, 0.90, 1.25, 1.65, 2.0],
                 "euler_xyz_deg": [[0,0,0], [0,8,6], [0,12,12], [0,10,-16], [0,12,14], [0,6,4], [0,0,0]]},
                {"joint_name": "thumb_L", "times_s": [0.0, 0.55, 1.25, 2.0],
                 "euler_xyz_deg": [[0,0,0], [8,-10,-10], [8,-10,-10], [0,0,0]]},
                {"joint_name": "index_L", "times_s": [0.0, 0.55, 1.25, 2.0],
                 "euler_xyz_deg": [[0,0,0], [6,0,-6], [6,0,-6], [0,0,0]]},
                {"joint_name": "fingers_L", "times_s": [0.0, 0.55, 1.25, 2.0],
                 "euler_xyz_deg": [[0,0,0], [10,0,-8], [10,0,-8], [0,0,0]]},

                # Relaxed Natural Counter-Balance Right Arm
                {"joint_name": "clavicle_R", "times_s": [0.0, 0.55, 1.25, 2.0],
                 "euler_xyz_deg": [[0,0,0], [0,4,-3], [0,4,-3], [0,0,0]]},
                {"joint_name": "upperarm_R", "times_s": [0.0, 0.55, 0.90, 1.25, 2.0],
                 "euler_xyz_deg": [[0,0,0], [-4,6,-6], [-5,8,-8], [-4,6,-6], [0,0,0]]},
                {"joint_name": "forearm_R", "times_s": [0.0, 0.55, 1.25, 2.0],
                 "euler_xyz_deg": [[0,0,0], [-12,8,-4], [-14,8,-6], [0,0,0]]},

                # Gentle playful left-knee lift (smooth hip flexion keeps overalls clean)
                {"joint_name": "thigh_L", "times_s": [0.0, 0.25, 0.55, 0.90, 1.25, 2.0],
                 "euler_xyz_deg": [[0,0,0], [2,0,0], [-9,1,3], [-11,1,4], [-8,1,3], [0,0,0]]},
                {"joint_name": "calf_L", "times_s": [0.0, 0.25, 0.55, 0.90, 1.25, 2.0],
                 "euler_xyz_deg": [[0,0,0], [2,0,0], [16,0,0], [19,0,0], [15,0,0], [0,0,0]]},
                {"joint_name": "foot_L", "times_s": [0.0, 0.55, 0.90, 1.25, 2.0],
                 "euler_xyz_deg": [[0,0,0], [6,0,0], [8,0,0], [6,0,0], [0,0,0]]},
                {"joint_name": "thigh_R", "times_s": [0.0, 0.55, 1.25, 2.0],
                 "euler_xyz_deg": [[0,0,0], [2,0,1], [2,0,1], [0,0,0]]},
                {"joint_name": "calf_R", "times_s": [0.0, 0.55, 1.25, 2.0],
                 "euler_xyz_deg": [[0,0,0], [4,0,0], [4,0,0], [0,0,0]]},
                {"joint_name": "foot_R", "times_s": [0.0, 0.55, 1.25, 2.0],
                 "euler_xyz_deg": [[0,0,0], [-5,0,0], [-5,0,0], [0,0,0]]},
            ],
        },

        # Clip 1: Drawing & Sketching with Object Held in Right Hand in front of chest/easel (2.8 s, 8 keyframes)
        {
            "name": "draw_sketch",
            "channels": [
                {"joint_name": "pelvis", "times_s": [0.0, 0.35, 0.95, 1.65, 2.35, 2.8],
                 "translations_offset_m": [[0,0,0], [-0.004,-0.004,0.003], [-0.007,-0.006,0.006], [-0.003,-0.004,0.004], [0.004,0.005,-0.002], [0,0,0]],
                 "euler_xyz_deg": [[0,0,0], [2,-5,0], [3,-7,-1], [2,-4,-1], [-2,4,2], [0,0,0]]},
                {"joint_name": "spine", "times_s": [0.0, 0.35, 0.95, 1.65, 2.35, 2.8],
                 "euler_xyz_deg": [[0,0,0], [3,-5,0], [4,-7,-1], [3,-4,-1], [-2,4,2], [0,0,0]]},
                {"joint_name": "chest", "times_s": [0.0, 0.35, 0.95, 1.65, 2.35, 2.8],
                 "euler_xyz_deg": [[0,0,0], [2,-5,0], [3,-8,-1], [2,-5,-1], [-2,4,2], [0,0,0]]},
                {"joint_name": "neck", "times_s": [0.0, 0.35, 0.95, 1.65, 2.35, 2.8],
                 "euler_xyz_deg": [[0,0,0], [2,3,0], [4,5,-1], [3,3,1], [-2,-3,3], [0,0,0]]},
                {"joint_name": "head", "times_s": [0.0, 0.35, 0.95, 1.65, 2.35, 2.8],
                 "euler_xyz_deg": [[0,0,0], [3,4,1], [4,6,-3], [3,4,1], [-3,-4,6], [0,0,0]]},
                # Expressive gaze down at her brush strokes -> bright forward look
                {"joint_name": "eye_L", "times_s": [0.0, 0.35, 0.95, 1.65, 2.35, 2.8],
                 "euler_xyz_deg": [[0,0,0], [6,-6,0], [10,-10,0], [6,-4,0], [2,2,0], [0,0,0]]},
                {"joint_name": "eye_R", "times_s": [0.0, 0.35, 0.95, 1.65, 2.35, 2.8],
                 "euler_xyz_deg": [[0,0,0], [6,-6,0], [10,-10,0], [6,-4,0], [2,2,0], [0,0,0]]},
                {"joint_name": "brow_L", "times_s": [0.0, 0.35, 0.95, 1.65, 2.35, 2.8],
                 "translations_offset_m": [[0,0,0], [0,-0.001,0], [0,-0.002,0], [0,-0.001,0], [0,0.004,0], [0,0,0]]},
                {"joint_name": "brow_R", "times_s": [0.0, 0.35, 0.95, 1.65, 2.35, 2.8],
                 "translations_offset_m": [[0,0,0], [0,-0.001,0], [0,-0.002,0], [0,-0.001,0], [0,0.004,0], [0,0,0]]},
                {"joint_name": "mouth_ctrl", "times_s": [0.0, 0.95, 2.35, 2.8],
                 "translations_offset_m": [[0,0,0], [0,-0.001,0], [0,0.003,0.001], [0,0,0]]},
                # Secondary pigtail drift while leaning forward & admiring
                {"joint_name": "pigtail_L_0", "times_s": [0.0, 0.45, 1.10, 1.80, 2.40, 2.8],
                 "euler_xyz_deg": [[0,0,0], [-3,0,2], [-5,0,4], [-3,0,2], [3,0,-5], [0,0,0]]},
                {"joint_name": "pigtail_L_1", "times_s": [0.0, 0.55, 1.20, 1.90, 2.50, 2.8],
                 "euler_xyz_deg": [[0,0,0], [-5,0,4], [-8,0,6], [-5,0,3], [5,0,-7], [0,0,0]]},
                {"joint_name": "pigtail_R_0", "times_s": [0.0, 0.45, 1.10, 1.80, 2.40, 2.8],
                 "euler_xyz_deg": [[0,0,0], [-3,0,-2], [-5,0,-4], [-3,0,-2], [3,0,5], [0,0,0]]},
                {"joint_name": "pigtail_R_1", "times_s": [0.0, 0.55, 1.20, 1.90, 2.50, 2.8],
                 "euler_xyz_deg": [[0,0,0], [-5,0,-4], [-8,0,-6], [-5,0,-3], [5,0,7], [0,0,0]]},

                # Right Arm raised forward IN FRONT OF TORSO (+Z, sweeping across x=-0.12..-0.21)
                {"joint_name": "clavicle_R", "times_s": [0.0, 0.35, 0.95, 1.65, 2.35, 2.8],
                 "euler_xyz_deg": [[0,0,0], [0,10,-3], [0,14,-4], [0,10,-4], [0,6,-2], [0,0,0]]},
                {"joint_name": "upperarm_R", "times_s": [0.0, 0.35, 0.65, 0.95, 1.30, 1.65, 2.35, 2.8],
                 "euler_xyz_deg": [[0,0,0], [-36,18,-16], [-42,28,-14], [-44,34,-14], [-38,24,-16], [-36,18,-18], [-22,12,-14], [0,0,0]]},
                {"joint_name": "forearm_R", "times_s": [0.0, 0.35, 0.65, 0.95, 1.30, 1.65, 2.35, 2.8],
                 "euler_xyz_deg": [[0,0,0], [-36,20,-14], [-40,28,-10], [-42,32,-8], [-38,24,-12], [-36,20,-14], [-22,12,-10], [0,0,0]]},
                {"joint_name": "hand_R", "times_s": [0.0, 0.35, 0.65, 0.95, 1.30, 1.65, 2.35, 2.8],
                 "euler_xyz_deg": [[0,0,0], [10,6,-4], [8,10,8], [8,12,10], [10,8,-4], [10,6,-6], [6,4,0], [0,0,0]]},
                # Sustained precision tripod grip holding the drawing object cleanly across the entire clip
                {"joint_name": "thumb_R", "times_s": [0.0, 0.25, 2.55, 2.8],
                 "euler_xyz_deg": [grip_thumb_R, grip_thumb_R, grip_thumb_R, grip_thumb_R]},
                {"joint_name": "index_R", "times_s": [0.0, 0.25, 2.55, 2.8],
                 "euler_xyz_deg": [grip_index_R, grip_index_R, grip_index_R, grip_index_R]},
                {"joint_name": "fingers_R", "times_s": [0.0, 0.25, 2.55, 2.8],
                 "euler_xyz_deg": [grip_fingers_R, grip_fingers_R, grip_fingers_R, grip_fingers_R]},

                # Left Arm relaxed balance pose
                {"joint_name": "upperarm_L", "times_s": [0.0, 0.35, 0.95, 1.65, 2.35, 2.8],
                 "euler_xyz_deg": [[0,0,0], [4,-6,8], [8,-8,10], [6,-6,9], [-6,-4,12], [0,0,0]]},
                {"joint_name": "forearm_L", "times_s": [0.0, 0.35, 0.95, 1.65, 2.35, 2.8],
                 "euler_xyz_deg": [[0,0,0], [-14,8,6], [-18,10,8], [-14,8,6], [-14,6,8], [0,0,0]]},
                # Grounded steady stance with gentle weight shift
                {"joint_name": "thigh_L", "times_s": [0.0, 0.95, 2.35, 2.8],
                 "euler_xyz_deg": [[0,0,0], [-4,0,2], [3,0,2], [0,0,0]]},
                {"joint_name": "calf_L", "times_s": [0.0, 0.95, 2.35, 2.8],
                 "euler_xyz_deg": [[0,0,0], [6,0,0], [2,0,0], [0,0,0]]},
                {"joint_name": "thigh_R", "times_s": [0.0, 0.95, 2.35, 2.8],
                 "euler_xyz_deg": [[0,0,0], [3,0,-2], [-5,0,-2], [0,0,0]]},
                {"joint_name": "calf_R", "times_s": [0.0, 0.95, 2.35, 2.8],
                 "euler_xyz_deg": [[0,0,0], [4,0,0], [7,0,0], [0,0,0]]},
            ],
        },

        # Clip 2: Game Loop Idle Holding Drawing Object Ready in Hand_R (2.0 s, 5 keyframes)
        {
            "name": "hold_tool_idle",
            "channels": [
                {"joint_name": "pelvis", "times_s": [0.0, 0.5, 1.0, 1.5, 2.0],
                 "translations_offset_m": [[0,0,0], [0.004,-0.003,0], [0,0.003,0], [-0.004,-0.003,0], [0,0,0]]},
                {"joint_name": "chest", "times_s": [0.0, 0.5, 1.0, 1.5, 2.0],
                 "euler_xyz_deg": [[0,0,0], [-2,-3,0], [-3,0,0], [-1,3,0], [0,0,0]]},
                {"joint_name": "head", "times_s": [0.0, 0.5, 1.0, 1.5, 2.0],
                 "euler_xyz_deg": [[0,0,0], [2,6,3], [1,0,0], [2,-5,-3], [0,0,0]]},
                {"joint_name": "clavicle_R", "times_s": [0.0, 1.0, 2.0], "euler_xyz_deg": [[0,8,-3], [0,10,-3], [0,8,-3]]},
                {"joint_name": "upperarm_R", "times_s": [0.0, 0.5, 1.0, 1.5, 2.0],
                 "euler_xyz_deg": [[-32,16,-14], [-34,18,-15], [-30,14,-13], [-33,17,-14], [-32,16,-14]]},
                {"joint_name": "forearm_R", "times_s": [0.0, 0.5, 1.0, 1.5, 2.0],
                 "euler_xyz_deg": [[-30,18,-12], [-34,20,-13], [-28,16,-10], [-32,18,-12], [-30,18,-12]]},
                {"joint_name": "hand_R", "times_s": [0.0, 0.5, 1.0, 1.5, 2.0],
                 "euler_xyz_deg": [[8,8,4], [10,10,6], [6,6,2], [9,8,5], [8,8,4]]},
                {"joint_name": "thumb_R", "times_s": [0.0, 2.0], "euler_xyz_deg": [grip_thumb_R, grip_thumb_R]},
                {"joint_name": "index_R", "times_s": [0.0, 2.0], "euler_xyz_deg": [grip_index_R, grip_index_R]},
                {"joint_name": "fingers_R", "times_s": [0.0, 2.0], "euler_xyz_deg": [grip_fingers_R, grip_fingers_R]},
                {"joint_name": "pigtail_L_0", "times_s": [0.0, 1.0, 2.0], "euler_xyz_deg": [[0,0,0], [0,0,5], [0,0,0]]},
                {"joint_name": "pigtail_L_1", "times_s": [0.0, 1.15, 2.0], "euler_xyz_deg": [[0,0,0], [0,0,7], [0,0,0]]},
                {"joint_name": "pigtail_R_0", "times_s": [0.0, 1.0, 2.0], "euler_xyz_deg": [[0,0,0], [0,0,-5], [0,0,0]]},
                {"joint_name": "pigtail_R_1", "times_s": [0.0, 1.15, 2.0], "euler_xyz_deg": [[0,0,0], [0,0,-7], [0,0,0]]},
            ],
        },

        # Clip 3: Standard Idle Breathe (2.4 s, 5 keyframes)
        {
            "name": "idle_breathe",
            "channels": [
                {"joint_name": "pelvis", "times_s": [0.0, 0.6, 1.2, 1.8, 2.4],
                 "translations_offset_m": [[0,0,0], [0.003,-0.002,0], [0,0.002,0], [-0.003,-0.002,0], [0,0,0]]},
                {"joint_name": "chest", "times_s": [0.0, 0.6, 1.2, 1.8, 2.4],
                 "euler_xyz_deg": [[0,0,0], [-2,2,0], [-3,0,0], [-2,-2,0], [0,0,0]]},
                {"joint_name": "head", "times_s": [0.0, 0.6, 1.2, 1.8, 2.4],
                 "euler_xyz_deg": [[0,0,0], [2,5,3], [0,0,0], [2,-5,-3], [0,0,0]]},
                {"joint_name": "pigtail_L_0", "times_s": [0.0, 1.2, 2.4], "euler_xyz_deg": [[0,0,0], [0,0,6], [0,0,0]]},
                {"joint_name": "pigtail_L_1", "times_s": [0.0, 1.35, 2.4], "euler_xyz_deg": [[0,0,0], [0,0,8], [0,0,0]]},
                {"joint_name": "pigtail_R_0", "times_s": [0.0, 1.2, 2.4], "euler_xyz_deg": [[0,0,0], [0,0,-6], [0,0,0]]},
                {"joint_name": "pigtail_R_1", "times_s": [0.0, 1.35, 2.4], "euler_xyz_deg": [[0,0,0], [0,0,-8], [0,0,0]]},
            ],
        },
    ]
    return joints, animations


# ---------------- Step 4: AAA Weight Partitioning & Socket Append ----------------
def sanitize_aaa_weights(glb_path: Path):
    """Enforce clean AAA weight partitioning: rigid chibi head, finger isolation, 2-bone pigtails, and crisp garments."""
    doc, bin_chunk = v1.read_glb_json_bin(glb_path)
    nodes = doc.get("nodes", [])
    skins = doc.get("skins", [])
    if not skins:
        return
    bpad = bytearray(bin_chunk)
    jnames = [nodes[jni].get("name", "") for jni in skins[0].get("joints", [])]
    jidx = {n: i for i, n in enumerate(jnames)}

    def write_rigid(attrs: dict, target_joint: int):
        vcount = doc["accessors"][attrs["POSITION"]]["count"]
        s_idx = 0
        while f"JOINTS_{s_idx}" in attrs and f"WEIGHTS_{s_idx}" in attrs:
            ja = doc["accessors"][attrs[f"JOINTS_{s_idx}"]]
            wa = doc["accessors"][attrs[f"WEIGHTS_{s_idx}"]]
            jbv = doc["bufferViews"][ja["bufferView"]]
            wbv = doc["bufferViews"][wa["bufferView"]]
            jo = jbv.get("byteOffset", 0) + ja.get("byteOffset", 0)
            wo = wbv.get("byteOffset", 0) + wa.get("byteOffset", 0)
            js = jbv.get("byteStride", 0) or 8
            ws = wbv.get("byteStride", 0) or 16
            j4 = (target_joint if s_idx == 0 else 0, 0, 0, 0)
            w4 = (1.0 if s_idx == 0 else 0.0, 0.0, 0.0, 0.0)
            for vi in range(vcount):
                struct.pack_into("<4H", bpad, jo + vi * js, *j4)
                struct.pack_into("<4f", bpad, wo + vi * ws, *w4)
            s_idx += 1

    def read_sets(attrs: dict):
        sets = []
        si = 0
        while f"JOINTS_{si}" in attrs and f"WEIGHTS_{si}" in attrs:
            ja = doc["accessors"][attrs[f"JOINTS_{si}"]]
            wa = doc["accessors"][attrs[f"WEIGHTS_{si}"]]
            jbv = doc["bufferViews"][ja["bufferView"]]
            wbv = doc["bufferViews"][wa["bufferView"]]
            sets.append((
                jbv.get("byteOffset", 0) + ja.get("byteOffset", 0), jbv.get("byteStride", 0) or 8,
                wbv.get("byteOffset", 0) + wa.get("byteOffset", 0), wbv.get("byteStride", 0) or 16,
                wa["count"],
            ))
            si += 1
        return sets

    def set_single_weight(sets, vi: int, weights_pairs: list[tuple[str, float]]):
        items = [(jidx[jn], float(w)) for jn, w in weights_pairs if jn in jidx and w > 1e-6]
        tot = sum(w for _, w in items) or 1.0
        items = [(ji, w / tot) for ji, w in items]
        for si_k, (jo, js, wo, ws, _) in enumerate(sets):
            chunk = items[si_k * 4:(si_k + 1) * 4]
            j4 = [chunk[k][0] if k < len(chunk) else 0 for k in range(4)]
            w4 = [chunk[k][1] if k < len(chunk) else 0.0 for k in range(4)]
            struct.pack_into("<4H", bpad, jo + vi * js, *j4)
            struct.pack_into("<4f", bpad, wo + vi * ws, *w4)

    def strip_joints_and_renorm(sets, vi: int, banned_idx: set[int], fallback: int):
        all_j, all_w, touched = [], [], False
        for jo, js, wo, ws, _ in sets:
            js_v = list(struct.unpack_from("<4H", bpad, jo + vi * js))
            ws_v = list(struct.unpack_from("<4f", bpad, wo + vi * ws))
            for k in range(4):
                if js_v[k] in banned_idx and ws_v[k] > 0.0:
                    ws_v[k] = 0.0
                    touched = True
            all_j.append(js_v)
            all_w.append(ws_v)
        if not touched:
            return False
        tw = sum(sum(w) for w in all_w)
        if tw > 1e-6:
            for w in all_w:
                for k in range(4):
                    w[k] /= tw
        else:
            for si_k in range(len(sets)):
                all_j[si_k] = [fallback if si_k == 0 else 0, 0, 0, 0]
                all_w[si_k] = [1.0 if si_k == 0 else 0.0, 0.0, 0.0, 0.0]
            for si_k, (jo, js, wo, ws, _) in enumerate(sets):
                struct.pack_into("<4H", bpad, jo + vi * js, *all_j[si_k])
        for si_k, (jo, js, wo, ws, _) in enumerate(sets):
            struct.pack_into("<4f", bpad, wo + vi * ws, *all_w[si_k])
        return True

    facial_prop_banned = {jidx[k] for k in (
        "eye_L", "eye_R", "brow_L", "brow_R", "mouth_ctrl",
        "pigtail_L_0", "pigtail_L_1", "pigtail_R_0", "pigtail_R_1",
        "prop_hand_L", "prop_hand_R",
    ) if k in jidx}

    arms_banned = {jidx[k] for k in (
        "clavicle_L", "upperarm_L", "forearm_L", "hand_L", "thumb_L", "index_L", "fingers_L",
        "clavicle_R", "upperarm_R", "forearm_R", "hand_R", "thumb_R", "index_R", "fingers_R",
    ) if k in jidx}

    for nd in nodes:
        if "mesh" not in nd:
            continue
        nm = nd.get("name", "")
        prim = doc["meshes"][nd["mesh"]]["primitives"][0]
        attrs = prim.get("attributes", {})
        pos_arr = v1.read_accessor(doc, bpad, attrs["POSITION"])

        # Rigid facial bindings
        if nm == "Amy_Eye_L" and "eye_L" in jidx:
            write_rigid(attrs, jidx["eye_L"])
            continue
        if nm == "Amy_Eye_R" and "eye_R" in jidx:
            write_rigid(attrs, jidx["eye_R"])
            continue
        if nm.startswith("Amy_Eyebrows") and "brow_L" in jidx:
            cx = sum(p[0] for p in pos_arr) / max(1, len(pos_arr))
            write_rigid(attrs, jidx["brow_L"] if cx >= 0.0 else jidx["brow_R"])
            continue
        if nm == "Amy_Smile" and "mouth_ctrl" in jidx:
            write_rigid(attrs, jidx["mouth_ctrl"])
            continue
        if nm == "Amy_DrawBrush" and "prop_hand_R" in jidx:
            write_rigid(attrs, jidx["prop_hand_R"])
            continue

        # 2-Bone Pigtail weight blend (root 0 near tie -> tip 1 on outer puff)
        if nm in ("Amy_Pigtail_L", "Amy_Pigtail_R"):
            side = "L" if nm.endswith("_L") else "R"
            sx = 1.0 if side == "L" else -1.0
            sets = read_sets(attrs)
            j0, j1 = f"pigtail_{side}_0", f"pigtail_{side}_1"
            for vi, (vx, vy, vz) in enumerate(pos_arr):
                # Projection from tie [sx*0.136, 0.542, -0.036] outward along sx*X
                t = max(0.0, min(1.0, (sx * vx - 0.145) / (0.228 - 0.145)))
                set_single_weight(sets, vi, [(j0, 1.0 - t * 0.85), (j1, t * 0.85)])
            continue

        sets = read_sets(attrs)
        if not sets:
            continue

        if nm == "Amy_BodyClay":
            all_head_ban = set(jidx.values()) - {jidx["head"]}
            for vi, (vx, vy, vz) in enumerate(pos_arr):
                if vy >= 0.502:
                    set_single_weight(sets, vi, [("head", 1.0)])
                elif vy >= 0.455:
                    t = (vy - 0.455) / (0.502 - 0.455)
                    set_single_weight(sets, vi, [("neck", 1.0 - t), ("head", t)])
                else:
                    strip_joints_and_renorm(sets, vi, facial_prop_banned | {jidx["head"]}, jidx["chest"])
                    # Isolate 5-finger groups cleanly by palm/digit position
                    if abs(vx) > 0.205 and vy < 0.258:
                        s_tag = "L" if vx > 0 else "R"
                        if vz > 0.025 and abs(vx) < 0.226 and vy > 0.218:
                            t = max(0.0, min(1.0, (vz - 0.024) / 0.014))
                            set_single_weight(sets, vi, [(f"hand_{s_tag}", 1.0 - t), (f"thumb_{s_tag}", t)])
                        elif vz > 0.021 and abs(vx) >= 0.225:
                            t = max(0.0, min(1.0, (abs(vx) - 0.224) / 0.018))
                            set_single_weight(sets, vi, [(f"hand_{s_tag}", 1.0 - t), (f"index_{s_tag}", t)])
                        elif abs(vx) > 0.230 and vz <= 0.021:
                            t = max(0.0, min(1.0, (abs(vx) - 0.228) / 0.020))
                            set_single_weight(sets, vi, [(f"hand_{s_tag}", 1.0 - t), (f"fingers_{s_tag}", t)])

        elif nm == "Amy_SageOveralls":
            head_neck = {jidx[k] for k in ("neck", "head") if k in jidx}
            for vi, (vx, vy, vz) in enumerate(pos_arr):
                ban = facial_prop_banned | arms_banned | head_neck
                if vy >= 0.315:
                    # Chest bib follows spine/chest ONLY (zero thigh pull)
                    ban = ban | {jidx[k] for k in ("thigh_L", "calf_L", "foot_L", "toe_L", "thigh_R", "calf_R", "foot_R", "toe_R") if k in jidx}
                    t = max(0.0, min(1.0, (vy - 0.315) / (0.385 - 0.315)))
                    set_single_weight(sets, vi, [("spine", 1.0 - t), ("chest", t)])
                elif vy < 0.235:
                    # Legs strictly same side
                    opp = ("thigh_R", "calf_R", "foot_R", "toe_R") if vx >= 0 else ("thigh_L", "calf_L", "foot_L", "toe_L")
                    ban = ban | {jidx[k] for k in opp if k in jidx}
                    strip_joints_and_renorm(sets, vi, ban, jidx["thigh_L" if vx >= 0 else "thigh_R"])
                else:
                    strip_joints_and_renorm(sets, vi, ban, jidx["pelvis"])

        elif nm == "Amy_PinkSweater":
            for vi, (vx, vy, vz) in enumerate(pos_arr):
                ban = facial_prop_banned | {jidx["head"]}
                if abs(vx) < 0.090 and vy < 0.395:
                    ban = ban | arms_banned
                strip_joints_and_renorm(sets, vi, ban, jidx["chest"])

        elif nm.startswith("Amy_OverallStraps"):
            for vi, (vx, vy, vz) in enumerate(pos_arr):
                ban = facial_prop_banned | {jidx[k] for k in ("head", "upperarm_L", "forearm_L", "hand_L", "upperarm_R", "forearm_R", "hand_R") if k in jidx}
                strip_joints_and_renorm(sets, vi, ban, jidx["chest"])

        elif nm.startswith(("Amy_PantCuff", "Amy_Sneaker")):
            for vi, (vx, vy, vz) in enumerate(pos_arr):
                opp = ("thigh_R", "calf_R", "foot_R", "toe_R") if vx >= 0 else ("thigh_L", "calf_L", "foot_L", "toe_L")
                ban = facial_prop_banned | arms_banned | {jidx[k] for k in ("neck", "head") + opp if k in jidx}
                strip_joints_and_renorm(sets, vi, ban, jidx["calf_L" if vx >= 0 else "calf_R"])

    jbytes = json.dumps(doc, separators=(",", ":")).encode("utf-8")
    while len(jbytes) % 4 != 0:
        jbytes += b" "
    while len(bpad) % 4 != 0:
        bpad.append(0)
    total = 12 + 8 + len(jbytes) + 8 + len(bpad)
    with glb_path.open("wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, total))
        f.write(struct.pack("<II", len(jbytes), 0x4E4F534A))
        f.write(jbytes)
        f.write(struct.pack("<II", len(bpad), 0x004E4942))
        f.write(bpad)
    print(f"[AAAWeights] sanitized weights on {glb_path.name}", flush=True)


def ensure_prop_sockets(glb_path: Path):
    """Add standard empty socket child nodes under prop_hand_R and prop_hand_L for game engine prop attachment."""
    doc, bin_chunk = v1.read_glb_json_bin(glb_path)
    nodes = doc.setdefault("nodes", [])
    name_map = {nd.get("name"): idx for idx, nd in enumerate(nodes) if "name" in nd}
    sockets = [
        ("prop_hand_R", "SOCKET_Hand_R_DrawTool"),
        ("prop_hand_L", "SOCKET_Hand_L_Prop"),
    ]
    added = 0
    for parent_name, sock_name in sockets:
        if sock_name in name_map or parent_name not in name_map:
            continue
        p_idx = name_map[parent_name]
        s_idx = len(nodes)
        nodes.append({"name": sock_name, "translation": [0.0, 0.0, 0.0]})
        ch = nodes[p_idx].setdefault("children", [])
        ch.append(s_idx)
        name_map[sock_name] = s_idx
        added += 1
    if added > 0:
        jbytes = json.dumps(doc, separators=(",", ":")).encode("utf-8")
        while len(jbytes) % 4 != 0:
            jbytes += b" "
        bpad = bytearray(bin_chunk)
        while len(bpad) % 4 != 0:
            bpad.append(0)
        total = 12 + 8 + len(jbytes) + 8 + len(bpad)
        with glb_path.open("wb") as f:
            f.write(struct.pack("<III", 0x46546C67, 2, total))
            f.write(struct.pack("<II", len(jbytes), 0x4E4F534A))
            f.write(jbytes)
            f.write(struct.pack("<II", len(bpad), 0x004E4942))
            f.write(bpad)
    print(f"[Sockets] added {added} socket nodes to {glb_path.name}", flush=True)


def groom_exclusion_spheres():
    """Keep face, eyes, brows, ears, neck/chest, and hair flowers 100% clear of generated hair strands."""
    return [
        {"center_m": [0.0, 0.568, 0.098], "radius_m": 0.114},     # Front face / nose / mouth / cheeks
        {"center_m": [0.056, 0.594, 0.118], "radius_m": 0.044},   # Left eye & brow zone
        {"center_m": [-0.056, 0.594, 0.118], "radius_m": 0.044},  # Right eye & brow zone
        {"center_m": [0.136, 0.570, 0.008], "radius_m": 0.032},   # Left ear
        {"center_m": [-0.136, 0.570, 0.008], "radius_m": 0.032},  # Right ear
        {"center_m": [0.142, 0.692, 0.038], "radius_m": 0.036},   # Left pink/blue hair flowers
        {"center_m": [-0.138, 0.672, 0.044], "radius_m": 0.028},  # Right blue hair flower
        {"center_m": [0.0, 0.440, 0.0], "radius_m": 0.085},       # Neck & sweater collar opening
    ]


def build_hair_option_b_and_c(mcp: v1.McpClient, base_option_a: Path, out_b: Path, out_c: Path):
    """Apply StitchPro 6.1 organic_layered_groom_v1 to generate 3D prism strands (Option B) & feathered cards (Option C)."""
    excl = groom_exclusion_spheres()
    fo_cfg_b = {"model": "marschner_dual_lobe", "cuticle_tilt_deg": 2.5, "ior": 1.55, "melanin": 0.55, "pheomelanin": 0.40, "medulla_scatter": 0.14}
    fo_cfg_c = {"model": "marschner_dual_lobe", "cuticle_tilt_deg": 2.0, "ior": 1.52, "melanin": 0.62, "pheomelanin": 0.42, "medulla_scatter": 0.10}

    # --- Option B: Physical 3D Tapered Prism Hair Strands ---
    b_step1 = TMP_AAA / "_optB_step1.glb"
    b_step2 = TMP_AAA / "_optB_step2.glb"
    for p in (b_step1, b_step2, out_b):
        v1.clean(str(p))

    mcp.call("organic_layered_groom_v1", {
        "host_glb_path": str(base_option_a),
        "out_glb_path": str(b_step1),
        "host_node_name": "Amy_HairMain",
        "preserve_host_mesh": True,
        "layers": [
            {
                "name": "HairMain_BackSides_3DStrands",
                "representation": "3d_tapered_prism",
                "count": 1650,
                "length_mm": 34.0,
                "width_mm": 2.6,
                "fiber_diameter_mm": 2.4,
                "segments": 5,
                "elevation_deg": 3.5,
                "curl_mm": 1.4,
                "gravity_sag_mm": 4.5,
                "clump_factor": 0.72,
                "flow_dir": [0.0, -0.94, -0.34],
                "box_min": [-0.18, 0.50, -0.19],
                "box_max": [0.18, 0.79, 0.08],
                "exclusion_spheres": excl,
                "inherit_host_color": True,
                "host_color_blend": 1.0,
                "root_tint_linear": [0.76, 0.72, 0.68],
                "tip_tint_linear": [1.04, 0.96, 0.88],
                "roughness": 0.64,
                "sheen_weight": 0.12,
                "anisotropy_strength": 0.34,
                "fiber_optics": fo_cfg_b,
                "seed": 6101,
            },
            {
                "name": "HairMain_Bangs_3DStrands",
                "representation": "3d_tapered_prism",
                "count": 560,
                "length_mm": 21.0,
                "width_mm": 2.1,
                "fiber_diameter_mm": 1.9,
                "segments": 4,
                "elevation_deg": 3.2,
                "curl_mm": 1.0,
                "gravity_sag_mm": 3.0,
                "clump_factor": 0.75,
                "flow_dir": [0.0, -0.96, 0.28],
                "box_min": [-0.14, 0.635, 0.04],
                "box_max": [0.14, 0.78, 0.15],
                "normal_ref": [0.0, 0.3, 0.95],
                "normal_min_dot": -0.35,
                "exclusion_spheres": excl,
                "inherit_host_color": True,
                "host_color_blend": 1.0,
                "root_tint_linear": [0.76, 0.72, 0.68],
                "tip_tint_linear": [1.05, 0.97, 0.88],
                "roughness": 0.62,
                "sheen_weight": 0.12,
                "anisotropy_strength": 0.36,
                "fiber_optics": fo_cfg_b,
                "seed": 6102,
            },
        ],
    })
    mcp.call("organic_layered_groom_v1", {
        "host_glb_path": str(b_step1),
        "out_glb_path": str(b_step2),
        "host_node_name": "Amy_Pigtail_L",
        "preserve_host_mesh": True,
        "layers": [{
            "name": "Pigtail_L_3DStrands",
            "representation": "3d_tapered_prism",
            "count": 520,
            "length_mm": 20.0,
            "width_mm": 2.2,
            "fiber_diameter_mm": 2.0,
            "segments": 5,
            "elevation_deg": 4.2,
            "curl_mm": 2.8,
            "gravity_sag_mm": 4.0,
            "clump_factor": 0.70,
            "flow_dir": [0.80, -0.58, -0.16],
            "exclusion_spheres": excl,
            "inherit_host_color": True,
            "host_color_blend": 1.0,
            "root_tint_linear": [0.76, 0.72, 0.68],
            "tip_tint_linear": [1.04, 0.96, 0.88],
            "roughness": 0.64,
            "sheen_weight": 0.12,
            "anisotropy_strength": 0.34,
            "fiber_optics": fo_cfg_b,
            "seed": 6103,
        }],
    })
    mcp.call("organic_layered_groom_v1", {
        "host_glb_path": str(b_step2),
        "out_glb_path": str(out_b),
        "host_node_name": "Amy_Pigtail_R",
        "preserve_host_mesh": True,
        "layers": [{
            "name": "Pigtail_R_3DStrands",
            "representation": "3d_tapered_prism",
            "count": 520,
            "length_mm": 20.0,
            "width_mm": 2.2,
            "fiber_diameter_mm": 2.0,
            "segments": 5,
            "elevation_deg": 4.2,
            "curl_mm": 2.8,
            "gravity_sag_mm": 4.0,
            "clump_factor": 0.70,
            "flow_dir": [-0.80, -0.58, -0.16],
            "exclusion_spheres": excl,
            "inherit_host_color": True,
            "host_color_blend": 1.0,
            "root_tint_linear": [0.76, 0.72, 0.68],
            "tip_tint_linear": [1.04, 0.96, 0.88],
            "roughness": 0.64,
            "sheen_weight": 0.12,
            "anisotropy_strength": 0.34,
            "fiber_optics": fo_cfg_b,
            "seed": 6104,
        }],
    })
    ensure_prop_sockets(out_b)
    print(f"[OptionB] generated {out_b}", flush=True)

    # --- Option C: Soft Silky Feathered Alpha Hair Cards ---
    c_step1 = TMP_AAA / "_optC_step1.glb"
    c_step2 = TMP_AAA / "_optC_step2.glb"
    for p in (c_step1, c_step2, out_c):
        v1.clean(str(p))

    mcp.call("organic_layered_groom_v1", {
        "host_glb_path": str(base_option_a),
        "out_glb_path": str(c_step1),
        "host_node_name": "Amy_HairMain",
        "preserve_host_mesh": True,
        "layers": [
            {
                "name": "HairMain_BackSides_Cards",
                "representation": "feathered_alpha_card",
                "count": 1300,
                "length_mm": 34.0,
                "width_mm": 4.8,
                "card_footprint_width_mm": 4.8,
                "fiber_diameter_mm": 0.7,
                "segments": 5,
                "elevation_deg": 3.0,
                "curl_mm": 1.4,
                "gravity_sag_mm": 4.5,
                "clump_factor": 0.70,
                "flow_dir": [0.0, -0.94, -0.34],
                "box_min": [-0.18, 0.50, -0.19],
                "box_max": [0.18, 0.79, 0.08],
                "exclusion_spheres": excl,
                "inherit_host_color": True,
                "host_color_blend": 1.0,
                "root_tint_linear": [0.68, 0.64, 0.60],
                "tip_tint_linear": [0.96, 0.90, 0.84],
                "roughness": 0.72,
                "sheen_weight": 0.0,
                "anisotropy_strength": 0.22,
                "fiber_optics": fo_cfg_c,
                "seed": 6201,
            },
            {
                "name": "HairMain_Bangs_Cards",
                "representation": "feathered_alpha_card",
                "count": 460,
                "length_mm": 21.0,
                "width_mm": 4.2,
                "card_footprint_width_mm": 4.2,
                "fiber_diameter_mm": 0.6,
                "segments": 4,
                "elevation_deg": 2.8,
                "curl_mm": 1.0,
                "gravity_sag_mm": 3.0,
                "clump_factor": 0.72,
                "flow_dir": [0.0, -0.96, 0.28],
                "box_min": [-0.14, 0.635, 0.04],
                "box_max": [0.14, 0.78, 0.15],
                "normal_ref": [0.0, 0.3, 0.95],
                "normal_min_dot": -0.35,
                "exclusion_spheres": excl,
                "inherit_host_color": True,
                "host_color_blend": 1.0,
                "root_tint_linear": [0.68, 0.64, 0.60],
                "tip_tint_linear": [0.98, 0.92, 0.86],
                "roughness": 0.70,
                "sheen_weight": 0.0,
                "anisotropy_strength": 0.22,
                "fiber_optics": fo_cfg_c,
                "seed": 6202,
            },
        ],
    })
    mcp.call("organic_layered_groom_v1", {
        "host_glb_path": str(c_step1),
        "out_glb_path": str(c_step2),
        "host_node_name": "Amy_Pigtail_L",
        "preserve_host_mesh": True,
        "layers": [{
            "name": "Pigtail_L_Cards",
            "representation": "feathered_alpha_card",
            "count": 380,
            "length_mm": 21.0,
            "width_mm": 4.6,
            "card_footprint_width_mm": 4.6,
            "fiber_diameter_mm": 0.7,
            "segments": 5,
            "elevation_deg": 3.8,
            "curl_mm": 2.4,
            "gravity_sag_mm": 4.0,
            "clump_factor": 0.68,
            "flow_dir": [0.80, -0.58, -0.16],
            "exclusion_spheres": excl,
            "inherit_host_color": True,
            "host_color_blend": 1.0,
            "root_tint_linear": [0.68, 0.64, 0.60],
            "tip_tint_linear": [0.96, 0.90, 0.84],
            "roughness": 0.72,
            "sheen_weight": 0.0,
            "anisotropy_strength": 0.22,
            "fiber_optics": fo_cfg_c,
            "seed": 6203,
        }],
    })
    mcp.call("organic_layered_groom_v1", {
        "host_glb_path": str(c_step2),
        "out_glb_path": str(out_c),
        "host_node_name": "Amy_Pigtail_R",
        "preserve_host_mesh": True,
        "layers": [{
            "name": "Pigtail_R_Cards",
            "representation": "feathered_alpha_card",
            "count": 380,
            "length_mm": 21.0,
            "width_mm": 4.6,
            "card_footprint_width_mm": 4.6,
            "fiber_diameter_mm": 0.7,
            "segments": 5,
            "elevation_deg": 3.8,
            "curl_mm": 2.4,
            "gravity_sag_mm": 4.0,
            "clump_factor": 0.68,
            "flow_dir": [-0.80, -0.58, -0.16],
            "exclusion_spheres": excl,
            "inherit_host_color": True,
            "host_color_blend": 1.0,
            "root_tint_linear": [0.68, 0.64, 0.60],
            "tip_tint_linear": [0.96, 0.90, 0.84],
            "roughness": 0.72,
            "sheen_weight": 0.0,
            "anisotropy_strength": 0.22,
            "fiber_optics": fo_cfg_c,
            "seed": 6204,
        }],
    })
    ensure_prop_sockets(out_c)
    print(f"[OptionC] generated {out_c}", flush=True)


def stitch_png_strip(png_paths: list[Path], out_png: Path):
    imgs = [Image.open(p).convert("RGBA") for p in png_paths]
    stitched = Image.new("RGBA", (sum(im.width for im in imgs), max(im.height for im in imgs)))
    x = 0
    for im in imgs:
        stitched.paste(im, (x, 0))
        x += im.width
        im.close()
    stitched.save(out_png)


def render_comparison_and_acting_sheets(mcp: v1.McpClient, opt_a: Path, opt_b: Path, opt_c: Path, draw_prev: Path):
    # 1. Hair Options Side-by-Side Front 3/4 Closeup (A | B | C)
    front_panels = []
    back_panels = []
    for tag, glb in (("A", opt_a), ("B", opt_b), ("C", opt_c)):
        pf = TMP_AAA / f"_hair_{tag}_front.png"
        pb = TMP_AAA / f"_hair_{tag}_back.png"
        v1.clean(str(pf))
        v1.clean(str(pb))
        mcp.call("asset_render_turntable_v1", {
            "glb_path": str(glb), "out_png_path": str(pf),
            "camera_mode": "studio_pbr_hdri", "lighting_preset": "studio_warm", "views": 1,
            "panel_size": 512, "ssaa": 2, "draw_metric_scale_grid": True,
            "eye": [0.22, 0.65, 0.64], "aim": [0.0, 0.59, 0.0], "fov_deg": 32,
        })
        mcp.call("asset_render_turntable_v1", {
            "glb_path": str(glb), "out_png_path": str(pb),
            "camera_mode": "studio_pbr_hdri", "lighting_preset": "studio_warm", "views": 1,
            "panel_size": 512, "ssaa": 2, "draw_metric_scale_grid": True,
            "eye": [-0.30, 0.65, -0.62], "aim": [0.0, 0.58, -0.02], "fov_deg": 34,
        })
        front_panels.append(pf)
        back_panels.append(pb)
    stitch_png_strip(front_panels, AAA_DIR / "hair_options_compare_front.png")
    stitch_png_strip(back_panels, AAA_DIR / "hair_options_compare_back.png")

    # 2. Fixed Happy Wave 4-Frame Acting Strip (Clip 0: t=0.25, 0.55, 0.90, 1.25)
    wave_panels = []
    for idx, t in enumerate((0.25, 0.55, 0.90, 1.25)):
        pw = TMP_AAA / f"_wave_{idx}.png"
        v1.clean(str(pw))
        mcp.call("asset_render_turntable_v1", {
            "glb_path": str(opt_a), "out_png_path": str(pw),
            "camera_mode": "studio_pbr_hdri", "lighting_preset": "studio_warm", "views": 1,
            "panel_size": 448, "ssaa": 2, "animation_index": 0, "pose_time_sec": t,
            "attachment_pose": "linear_blend_skin", "contact_ground_plane": True, "draw_metric_scale_grid": True,
            "eye": [0.18, 0.44, 1.72], "aim": [0.0, 0.39, 0.0], "fov_deg": 32,
        })
        wave_panels.append(pw)
    stitch_png_strip(wave_panels, AAA_DIR / "acting_wave_sheet.png")

    # 3. Draw Sketch 4-Frame Acting Strip + Brush Grip Closeup (Clip 1 on draw_prev: t=0.35, 0.95, 1.65, 2.35)
    draw_panels = []
    for idx, t in enumerate((0.35, 0.95, 1.65, 2.35)):
        pd = TMP_AAA / f"_draw_{idx}.png"
        v1.clean(str(pd))
        mcp.call("asset_render_turntable_v1", {
            "glb_path": str(draw_prev), "out_png_path": str(pd),
            "camera_mode": "studio_pbr_hdri", "lighting_preset": "studio_warm", "views": 1,
            "panel_size": 448, "ssaa": 2, "animation_index": 1, "pose_time_sec": t,
            "attachment_pose": "linear_blend_skin", "contact_ground_plane": True, "draw_metric_scale_grid": True,
            "eye": [-0.46, 0.46, 1.66], "aim": [-0.04, 0.37, 0.04], "fov_deg": 32,
        })
        draw_panels.append(pd)
    stitch_png_strip(draw_panels, AAA_DIR / "acting_draw_sheet.png")

    # Tight grip closeup of right hand holding the paintbrush at t=0.95s
    mcp.call("asset_render_turntable_v1", {
        "glb_path": str(draw_prev), "out_png_path": str(AAA_DIR / "hand_grip_closeup.png"),
        "camera_mode": "studio_pbr_hdri", "lighting_preset": "studio_warm", "views": 1,
        "panel_size": 640, "ssaa": 2, "animation_index": 1, "pose_time_sec": 0.95,
        "attachment_pose": "linear_blend_skin", "draw_metric_scale_grid": True,
        "eye": [-0.36, 0.44, 0.48], "aim": [-0.14, 0.37, 0.15], "fov_deg": 28,
    })

    # Cozy golden-hour cel preview of the drawing pose (showing brush + expression)
    mcp.call("asset_render_turntable_v1", {
        "glb_path": str(draw_prev), "out_png_path": str(AAA_DIR / "option_best_cel_preview.png"),
        "camera_mode": "studio_pbr_hdri", "lighting_preset": "golden_hour", "style": "cel", "views": 1,
        "panel_size": 640, "ssaa": 2, "animation_index": 1, "pose_time_sec": 0.95,
        "attachment_pose": "linear_blend_skin", "contact_ground_plane": True, "draw_metric_scale_grid": True,
        "eye": [-0.46, 0.46, 1.66], "aim": [-0.04, 0.37, 0.04], "fov_deg": 32,
    })


def verify_all_options(mcp: v1.McpClient, opt_paths: dict[str, Path]):
    report = {}
    for label, glb in opt_paths.items():
        doc, _ = v1.read_glb_json_bin(glb)
        tris = 0
        for nd in doc.get("nodes", []):
            if "mesh" in nd:
                for pr in doc["meshes"][nd["mesh"]].get("primitives", []):
                    if "indices" in pr:
                        tris += doc["accessors"][pr["indices"]]["count"] // 3
                    elif "POSITION" in pr.get("attributes", {}):
                        tris += doc["accessors"][pr["attributes"]["POSITION"]]["count"] // 3
        clips_eval = {}
        for ci, anim in enumerate(doc.get("animations", [])):
            ev = mcp.call("asset_evaluate_animation_v1", {
                "glb_path": str(glb), "animation_index": ci, "frame_count": 3, "attachment_pose": "linear_blend_skin",
            })
            clips_eval[anim.get("name", f"clip_{ci}")] = {"ok": ev.get("ok"), "sha": ev.get("technical_checks", {}).get("glb_sha256")}
        rep_tmp = TMP_AAA / f"_rep_{label}.json"
        wrep = v1.verify_node_skin_weights(
            glb,
            ["Body", "Sweater", "Overalls", "Straps", "Sneaker", "Hair", "Pigtail", "Eye", "Brush"],
            rep_tmp, clips_eval, {}, {},
        )
        bad_sum = sum(n.get("bad_weight_sums", 0) for n in wrep["verified_nodes"])
        report[label] = {
            "path": str(glb),
            "bytes": glb.stat().st_size,
            "triangles": tris,
            "nodes": len(doc.get("nodes", [])),
            "mesh_nodes": sum("mesh" in n for n in doc.get("nodes", [])),
            "skin_count": len(doc.get("skins", [])),
            "joint_count": len(doc["skins"][0]["joints"]) if doc.get("skins") else 0,
            "animations": [a.get("name") for a in doc.get("animations", [])],
            "sockets": [n["name"] for n in doc.get("nodes", []) if str(n.get("name", "")).startswith("SOCKET_")],
            "bad_weight_sums": bad_sum,
            "clips_eval": clips_eval,
        }
    out_rep = AAA_DIR / "aaa_rig_report.json"
    out_rep.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("[VerifyAAA]", json.dumps(report, indent=2), flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repose-only", action="store_true", help="Skip SDF hair/prop rebuild and rebuild skeleton + options from _tmp")
    parser.add_argument("--regroom-only", action="store_true", help="Regenerate Options B & C hair grooms from existing Option A")
    parser.add_argument("--render-only", action="store_true", help="Re-render sheets only from existing aaa_options GLBs")
    args = parser.parse_args()

    AAA_DIR.mkdir(parents=True, exist_ok=True)
    TMP_AAA.mkdir(parents=True, exist_ok=True)

    opt_a = AAA_DIR / "Chibi_4MY_AAA_OptionA_SculptedLocks.glb"
    opt_b = AAA_DIR / "Chibi_4MY_AAA_OptionB_3DStrands.glb"
    opt_c = AAA_DIR / "Chibi_4MY_AAA_OptionC_FeatheredCards.glb"
    draw_prev = AAA_DIR / "Chibi_4MY_AAA_DrawPreview.glb"

    joints, animations = aaa_joints_and_animations()
    fk_check_clip(joints, animations[0], [0.0, 0.55, 0.90, 1.25])
    fk_check_clip(joints, animations[1], [0.0, 0.35, 0.95, 1.65, 2.35])

    mcp = v1.McpClient(AAA_DIR / "mcp_session_aaa.jsonl")
    try:
        if args.regroom_only:
            build_hair_option_b_and_c(mcp, opt_a, opt_b, opt_c)
            verify_all_options(mcp, {"OptionA_SculptedLocks": opt_a, "OptionB_3DStrands": opt_b, "OptionC_FeatheredCards": opt_c, "DrawPreview": draw_prev})
            render_comparison_and_acting_sheets(mcp, opt_a, opt_b, opt_c, draw_prev)
            print("AAA_BUILD_DONE", flush=True)
            return
        if not args.render_only:
            hair_main = str(TMP_AAA / "Amy_HairMain_AAA_tex.glb")
            pig_l = str(TMP_AAA / "Amy_Pigtail_L_AAA_tex.glb")
            pig_r = str(TMP_AAA / "Amy_Pigtail_R_AAA_tex.glb")
            brush_glb = str(TMP_AAA / "Amy_DrawBrush.glb")
            if not args.repose_only or not all(Path(p).exists() for p in (hair_main, pig_l, pig_r, brush_glb)):
                hair_main, pigtails = build_aaa_sculpted_hair(mcp, TMP_AAA)
                pig_l, pig_r = pigtails["L"], pigtails["R"]
                brush_glb = build_draw_brush_prop(mcp, TMP_AAA)

            # Re-skin clean body clay with 39 AAA joints + 4 acting animations + root motion
            body_skin_aaa = str(TMP_AAA / "amy_body_skinned_aaa.glb")
            body_tex_aaa = str(TMP_AAA / "amy_body_tex_aaa.glb")
            for p in (body_skin_aaa, body_tex_aaa):
                v1.clean(p)

            mcp.call("studio_geodesic_skin_glb_v1", {
                "input_glb_path": str(BASE_TMP / "amy_body_clay.glb"),
                "out_glb_path": body_skin_aaa,
                "joints": joints,
                "smooth_iters": 3,
                "falloff": 3.0,
                "animations": animations,
            })
            skin_graph = {
                "graph_id": "amy_chibi_skin",
                "patch_size_mm": 320.0,
                "resolution": 1024,
                "nodes": [
                    {"id": "pores", "op": "fbm_noise", "scale_mm": 4.0, "octaves": 3, "seed": 701},
                    {"id": "fbm", "op": "fbm_noise", "scale_mm": 22.0, "octaves": 3, "seed": 709},
                    {"id": "base_c", "op": "const_color", "color": [0.97, 0.79, 0.65]},
                    {"id": "warm_c", "op": "const_color", "color": [0.85, 0.55, 0.42]},
                    {"id": "hi_c", "op": "const_color", "color": [0.99, 0.88, 0.76]},
                    {"id": "blush_c", "op": "const_color", "color": [0.96, 0.47, 0.45]},
                    {"id": "nose_c", "op": "const_color", "color": [0.95, 0.61, 0.50]},
                    {"id": "cheek_m", "op": "region_mask_3d", "coord_space": "world", "shape": "ellipsoid",
                     "center": [0.072, 0.550, 0.104], "radii": [0.040, 0.026, 0.036], "mirror_x": True, "falloff": 0.72},
                    {"id": "nose_m", "op": "region_mask_3d", "coord_space": "world", "shape": "sphere",
                     "center": [0.0, 0.560, 0.140], "radius": 0.018, "falloff": 0.70},
                    {"id": "ear_m", "op": "region_mask_3d", "coord_space": "world", "shape": "sphere",
                     "center": [0.136, 0.570, 0.004], "radius": 0.028, "mirror_x": True, "falloff": 0.65},
                ],
                "outputs": {"base_color": "base_c", "roughness": 0.82, "metallic": 0.0, "height_mm": 0.0},
                "material_layers": [
                    {"mask": "pores", "base_color": "hi_c", "roughness": 0.78, "height_delta_mm": 0.006},
                    {"mask": "fbm", "base_color": "warm_c", "roughness": 0.86, "height_delta_mm": -0.006},
                    {"mask": "ear_m", "base_color": "nose_c", "roughness": 0.82, "opacity": 0.50},
                    {"mask": "nose_m", "base_color": "nose_c", "roughness": 0.76, "opacity": 0.55},
                    {"mask": "cheek_m", "base_color": "blush_c", "roughness": 0.78, "opacity": 0.90},
                ],
            }
            v1.bind_v3(mcp, body_skin_aaa, body_tex_aaa, skin_graph, resolution=1024)

            comps = [
                body_tex_aaa,
                {"path": str(BASE_TMP / "Amy_eye_L_tex.glb"), "name": "Amy_Eye_L", "skin_binding_mode": "rigid_joint", "rigid_joint_name": "eye_L"},
                {"path": str(BASE_TMP / "Amy_eye_R_tex.glb"), "name": "Amy_Eye_R", "skin_binding_mode": "rigid_joint", "rigid_joint_name": "eye_R"},
                {"path": str(BASE_TMP / "Amy_Eyelashes_tex.glb"), "name": "Amy_Eyelashes", "skin_binding_mode": "rigid_joint", "rigid_joint_name": "head"},
                {"path": str(BASE_TMP / "Amy_Eyebrows_tex.glb"), "name": "Amy_Eyebrows", "skin_binding_mode": "rigid_joint", "rigid_joint_name": "brow_L"},
                {"path": str(BASE_TMP / "Amy_Smile_tex.glb"), "name": "Amy_Smile", "skin_binding_mode": "rigid_joint", "rigid_joint_name": "mouth_ctrl"},
                {"path": hair_main, "name": "Amy_HairMain", "skin_binding_mode": "rigid_joint", "rigid_joint_name": "head"},
                {"path": pig_l, "name": "Amy_Pigtail_L", "skin_binding_mode": "rigid_joint", "rigid_joint_name": "pigtail_L_0"},
                {"path": pig_r, "name": "Amy_Pigtail_R", "skin_binding_mode": "rigid_joint", "rigid_joint_name": "pigtail_R_0"},
                {"path": str(BASE_TMP / "Amy_HairTie_L_tex.glb"), "name": "Amy_HairTie_L", "skin_binding_mode": "rigid_joint", "rigid_joint_name": "pigtail_L_0"},
                {"path": str(BASE_TMP / "Amy_HairTie_R_tex.glb"), "name": "Amy_HairTie_R", "skin_binding_mode": "rigid_joint", "rigid_joint_name": "pigtail_R_0"},
                {"path": str(BASE_TMP / "Amy_HairFlowers_tex.glb"), "name": "Amy_HairFlowers", "skin_binding_mode": "rigid_joint", "rigid_joint_name": "head"},
                {"path": str(BASE_TMP / "Amy_PinkSweater_tex.glb"), "name": "Amy_PinkSweater", "skin_binding_mode": "interpolate_host"},
                {"path": str(BASE_TMP / "Amy_SageOveralls_tex.glb"), "name": "Amy_SageOveralls", "skin_binding_mode": "interpolate_host"},
                {"path": str(BASE_TMP / "Amy_PantCuff_L_tex.glb"), "name": "Amy_PantCuff_L", "skin_binding_mode": "interpolate_host"},
                {"path": str(BASE_TMP / "Amy_PantCuff_R_tex.glb"), "name": "Amy_PantCuff_R", "skin_binding_mode": "interpolate_host"},
                {"path": str(BASE_TMP / "Amy_OverallStraps_tex.glb"), "name": "Amy_OverallStraps", "skin_binding_mode": "interpolate_host"},
                {"path": str(BASE_TMP / "Amy_OverallHardware_tex.glb"), "name": "Amy_OverallHardware", "skin_binding_mode": "rigid_joint", "rigid_joint_name": "chest"},
                {"path": str(BASE_TMP / "Amy_BibFlower_all.glb"), "name": "Amy_BibFlower", "skin_binding_mode": "rigid_joint", "rigid_joint_name": "chest"},
                {"path": str(BASE_TMP / "Amy_ShinPatch_all.glb"), "name": "Amy_ShinPatch", "skin_binding_mode": "rigid_joint", "rigid_joint_name": "calf_L"},
                {"path": str(BASE_TMP / "Amy_Sneaker_L_tex.glb"), "name": "Amy_Sneaker_L", "skin_binding_mode": "interpolate_host"},
                {"path": str(BASE_TMP / "Amy_Sneaker_R_tex.glb"), "name": "Amy_Sneaker_R", "skin_binding_mode": "interpolate_host"},
            ]

            v1.clean(str(opt_a))
            mcp.call("organic_component_fit_v1", {
                "mode": "merge_components",
                "out_glb_path": str(opt_a),
                "component_glb_paths": comps,
            })
            v1.unify_single_skin_and_animations(opt_a)
            sanitize_aaa_weights(opt_a)
            v1.apply_painterly_meadow_textures(opt_a)
            ensure_prop_sockets(opt_a)

            # Build Prop-Attached Drawing Preview GLB
            v1.clean(str(draw_prev))
            mcp.call("organic_component_fit_v1", {
                "mode": "merge_components",
                "out_glb_path": str(draw_prev),
                "component_glb_paths": comps + [{"path": brush_glb, "name": "Amy_DrawBrush", "skin_binding_mode": "rigid_joint", "rigid_joint_name": "prop_hand_R"}],
            })
            v1.unify_single_skin_and_animations(draw_prev)
            sanitize_aaa_weights(draw_prev)
            # Re-apply meadow textures carefully on the shared materials, keep brush custom textures intact by painting opt_a + reusing?
            # Actually apply_painterly_meadow_textures paints unknown materials with neutral cream; let's instead keep brush material OR add brush painting cleanly!
            apply_meadow_plus_brush_textures(draw_prev)
            ensure_prop_sockets(draw_prev)

            # Generate Hair Option B (3D Strands) & Option C (Feathered Alpha Cards) from Option A
            build_hair_option_b_and_c(mcp, opt_a, opt_b, opt_c)

        verify_all_options(mcp, {"OptionA_SculptedLocks": opt_a, "OptionB_3DStrands": opt_b, "OptionC_FeatheredCards": opt_c, "DrawPreview": draw_prev})
        render_comparison_and_acting_sheets(mcp, opt_a, opt_b, opt_c, draw_prev)
        print("AAA_BUILD_DONE", flush=True)
    finally:
        mcp.close()


def apply_meadow_plus_brush_textures(glb_path: Path):
    """Run painterly meadow texture pass while keeping warm painted brush colors for Amy_Brush*."""
    v1.apply_painterly_meadow_textures(glb_path)
    doc, bin_chunk = v1.read_glb_json_bin(glb_path)
    brush_palette = {
        "amy_brush_wood": ([0.82, 0.56, 0.34, 1.0], 0.72, 0.0),
        "amy_brush_brass": ([0.86, 0.75, 0.50, 1.0], 0.42, 0.35),
        "amy_brush_paint": ([0.98, 0.52, 0.58, 1.0], 0.65, 0.0),
    }
    changed = False
    for mat in doc.get("materials", []):
        mn = mat.get("name", "")
        if mn in brush_palette:
            col, rough, met = brush_palette[mn]
            pbr = mat.setdefault("pbrMetallicRoughness", {})
            pbr["baseColorFactor"] = col
            pbr["roughnessFactor"] = rough
            pbr["metallicFactor"] = met
            pbr.pop("baseColorTexture", None)
            pbr.pop("metallicRoughnessTexture", None)
            mat.pop("normalTexture", None)
            changed = True
    if changed:
        jbytes = json.dumps(doc, separators=(",", ":")).encode("utf-8")
        while len(jbytes) % 4 != 0:
            jbytes += b" "
        bpad = bytearray(bin_chunk)
        while len(bpad) % 4 != 0:
            bpad.append(0)
        total = 12 + 8 + len(jbytes) + 8 + len(bpad)
        with glb_path.open("wb") as f:
            f.write(struct.pack("<III", 0x46546C67, 2, total))
            f.write(struct.pack("<II", len(jbytes), 0x4E4F534A))
            f.write(jbytes)
            f.write(struct.pack("<II", len(bpad), 0x004E4942))
            f.write(bpad)


if __name__ == "__main__":
    main()
