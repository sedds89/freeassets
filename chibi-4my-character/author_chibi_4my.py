"""Author the '4MY' Chibi Toddler Character using StitchPro 6.1 MCP operators.

Builds the character from scratch with:
- Pure smooth_union SDF watertight chibi body (~2.3 heads tall, ~0.80 m) with 5-finger hands
- 23-joint humanoid + twin-pigtail skeleton & 2 animation clips (happy_wave, idle_breathe)
- Surface-measured glossy dark-brown chibi eyes with dual white catchlights, 3D lashes, brows, smile, rosy blush
- Sculpted wavy chestnut hair dome + bangs, twin curly pigtails (bound to pigtail_L/R), pastel striped ties, 3D hair flowers
- Pastel pink knit sweater, sage-green overalls with bib, pocket, embroidered flower, X-back straps, silver buckles,
  back pockets, rolled ankle cuffs, cream '4MY' left-shin patch, and chunky dusty-rose sneakers with cream soles.
"""
import argparse
import io
import json
import math
import os
import struct
import subprocess
import time
from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter

CLI_DLL = Path(r"F:\Frankenstein-Codex-Handoff\workspaces\stitchpro-6.1-lab\repo\csharp_sdk\samples\StitchLab.Prometheus.Cli\bin\Release\net8.0\StitchLab.Prometheus.Cli.dll")
WORKSPACE = Path(r"F:\Frankenstein-Codex-Handoff")
OUT_ROOT = WORKSPACE / "generated_assets" / "chibi_4my_character"


class McpClient:
    def __init__(self, log_path: Path):
        log_path.parent.mkdir(parents=True, exist_ok=True)
        self.log = log_path.open("w", encoding="utf-8", buffering=1)
        self.seq = 0
        self.proc = subprocess.Popen(
            ["dotnet", str(CLI_DLL), "--mcp-stdio", "--workspace", str(WORKSPACE), "--mcp-profile", "full_research"],
            cwd=WORKSPACE,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            env={**os.environ, "PYTHONUTF8": "1"},
        )
        self.rpc("initialize", {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {"name": "chibi-4my-author", "version": "6.1"},
        })
        self.notify("notifications/initialized", {})

    def notify(self, method: str, params: dict):
        self.proc.stdin.write(json.dumps({"jsonrpc": "2.0", "method": method, "params": params}, separators=(",", ":")) + "\n")
        self.proc.stdin.flush()

    def rpc(self, method: str, params: dict):
        self.seq += 1
        req = {"jsonrpc": "2.0", "id": self.seq, "method": method, "params": params}
        t0 = time.perf_counter()
        self.proc.stdin.write(json.dumps(req, allow_nan=False, separators=(",", ":")) + "\n")
        self.proc.stdin.flush()
        for line in self.proc.stdout:
            msg = json.loads(line.lstrip("\ufeff"))
            if msg.get("id") != self.seq:
                continue
            dt = (time.perf_counter() - t0) * 1000.0
            res = msg.get("result")
            logged_res = {k: v for k, v in res.items() if k != "content"} if isinstance(res, dict) else res
            self.log.write(json.dumps({"request": req, "elapsed_ms": round(dt, 2), "result": logged_res, "error": msg.get("error")}) + "\n")
            if "error" in msg:
                raise RuntimeError(f"MCP RPC error in {method}: {msg['error']}")
            return res
        err_tail = self.proc.stderr.read() if self.proc.stderr else ""
        raise RuntimeError(f"MCP closed unexpectedly (poll={self.proc.poll()}): {err_tail}")

    def call(self, name: str, args: dict):
        res = self.rpc("tools/call", {"name": name, "arguments": args})
        payload = res.get("structuredContent") if isinstance(res, dict) else None
        if payload is None and isinstance(res, dict):
            for c in res.get("content", []):
                if c.get("type") == "text":
                    try:
                        payload = json.loads(c["text"])
                    except Exception:
                        payload = {"text": c["text"]}
                    break
        if isinstance(res, dict) and res.get("isError"):
            raise RuntimeError(f"MCP tool {name} error: {json.dumps(payload)}")
        if isinstance(payload, dict) and payload.get("ok") is False:
            raise RuntimeError(f"MCP tool {name} failed: {json.dumps(payload)}")
        return payload

    def close(self):
        try:
            self.proc.terminate()
            self.proc.wait(timeout=5)
        except Exception:
            pass
        self.log.close()


def clean(path_str: str):
    p = Path(path_str)
    if p.exists():
        p.unlink()


def read_glb_json_bin(glb_path: Path):
    data = glb_path.read_bytes()
    off = 12
    gltf_json, bin_chunk = None, b""
    while off < len(data):
        clen, ctype = struct.unpack_from("<II", data, off)
        off += 8
        cdata = data[off:off + clen]
        off += clen
        if ctype == 0x4E4F534A:
            gltf_json = json.loads(cdata.decode("utf-8").rstrip("\x00 "))
        elif ctype == 0x004E4942:
            bin_chunk = cdata
    return gltf_json, bin_chunk


def read_accessor(doc: dict, bin_chunk: bytes, acc_idx: int):
    acc = doc["accessors"][acc_idx]
    bv = doc["bufferViews"][acc["bufferView"]]
    off = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
    stride = bv.get("byteStride", 0)
    ncomp = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}[acc["type"]]
    fmt_char = {5120: "b", 5121: "B", 5122: "h", 5123: "H", 5125: "I", 5126: "f"}[acc["componentType"]]
    csize = struct.calcsize("<" + fmt_char)
    elem_stride = stride if stride else ncomp * csize
    out = []
    for i in range(acc["count"]):
        vals = struct.unpack_from("<" + fmt_char * ncomp, bin_chunk, off + i * elem_stride)
        out.append(vals[0] if ncomp == 1 else list(vals))
    return out


def extract_body_positions(glb_path: Path):
    doc, bin_chunk = read_glb_json_bin(glb_path)
    verts = []
    for mesh in doc.get("meshes", []):
        for prim in mesh.get("primitives", []):
            if "POSITION" in prim.get("attributes", {}):
                verts.extend(read_accessor(doc, bin_chunk, prim["attributes"]["POSITION"]))
    return verts


def query_front_z(verts: list[list[float]], x: float, y: float, radius: float = 0.016, fallback: float = 0.095) -> float:
    r2 = radius * radius
    best = None
    for vx, vy, vz in verts:
        dx = vx - x
        dy = vy - y
        if dx * dx + dy * dy <= r2 and vz > 0.0:
            if best is None or vz > best:
                best = vz
    if best is None:
        r2w = (radius * 2.2) ** 2
        for vx, vy, vz in verts:
            dx = vx - x
            dy = vy - y
            if dx * dx + dy * dy <= r2w and vz > 0.0:
                if best is None or vz > best:
                    best = vz
    return best if best is not None else fallback


def query_bounds(verts: list[list[float]]):
    xs = [v[0] for v in verts]
    ys = [v[1] for v in verts]
    zs = [v[2] for v in verts]
    return [min(xs), min(ys), min(zs)], [max(xs), max(ys), max(zs)]


def halfspace_plane(point: list[float], normal: list[float], blend_m: float, radius_m: float = 0.65) -> dict:
    """Return a smooth_intersect sphere acting as a C2 half-space plane keeping half-space opposite `normal`."""
    nx, ny, nz = normal
    inv = 1.0 / math.sqrt(nx * nx + ny * ny + nz * nz)
    ux, uy, uz = nx * inv, ny * inv, nz * inv
    return {
        "op": "smooth_intersect",
        "shape": "sphere",
        "center": [point[0] - radius_m * ux, point[1] - radius_m * uy, point[2] - radius_m * uz],
        "ra": radius_m,
        "blend_radius_m": blend_m,
    }


def bind_v3(mcp: McpClient, glb_in: str, glb_out: str, graph: dict, resolution: int = 1024):
    clean(glb_out)
    mcp.call("surface_bind_mesh_material_v3", {
        "target_glb_path": glb_in,
        "out_glb_path": glb_out,
        "graph_json": graph,
        "resolution": resolution,
        "bake_resolution": resolution,
        "ao_rays": 16,
        "calibrate_patch_scale": False,
    })


def solid_color_graph(graph_id: str, rgb: list[float], rough: float = 0.84, metallic: float = 0.0, seed: int = 101):
    hi = [min(1.0, c * 1.12 + 0.03) for c in rgb]
    lo = [min(1.0, c * 0.82 + 0.02) for c in rgb]
    return {
        "graph_id": graph_id,
        "patch_size_mm": 180.0,
        "resolution": 512,
        "nodes": [
            {"id": "fbm_hi", "op": "fbm_noise", "scale_mm": 5.0, "octaves": 4, "seed": seed},
            {"id": "fbm_lo", "op": "fbm_noise", "scale_mm": 11.0, "octaves": 4, "seed": seed + 13},
            {"id": "base_c", "op": "const_color", "color": rgb},
            {"id": "hi_c", "op": "const_color", "color": hi},
            {"id": "lo_c", "op": "const_color", "color": lo},
        ],
        "outputs": {"base_color": "base_c", "roughness": rough, "metallic": metallic, "height_mm": 0.0},
        "material_layers": [
            {"mask": "fbm_hi", "base_color": "hi_c", "roughness": max(0.35, rough - 0.06), "height_delta_mm": 0.02},
            {"mask": "fbm_lo", "base_color": "lo_c", "roughness": min(0.95, rough + 0.06), "height_delta_mm": -0.02, "cavity_ao_offset": -0.02},
        ],
    }


def woven_cloth_graph(graph_id: str, rgb: list[float], hi_rgb: list[float], lo_rgb: list[float],
                      rough: float = 0.88, warp_mm: float = 2.0, seed: int = 202):
    soft_hi = [0.72 * rgb[0] + 0.28 * hi_rgb[0], 0.72 * rgb[1] + 0.28 * hi_rgb[1], 0.72 * rgb[2] + 0.28 * hi_rgb[2]]
    soft_lo = [0.70 * rgb[0] + 0.30 * lo_rgb[0], 0.70 * rgb[1] + 0.30 * lo_rgb[1], 0.70 * rgb[2] + 0.30 * lo_rgb[2]]
    return {
        "graph_id": graph_id,
        "patch_size_mm": 380.0,
        "resolution": 1024,
        "nodes": [
            {"id": "weave", "op": "woven_lattice", "warp_pitch_mm": warp_mm, "weft_pitch_mm": warp_mm, "twill_over": 2, "twill_under": 1, "crimp_amp": 0.06, "seed": seed},
            {"id": "fbm", "op": "fbm_noise", "scale_mm": 32.0, "octaves": 4, "seed": seed + 17},
            {"id": "base_c", "op": "const_color", "color": rgb},
            {"id": "hi_c", "op": "const_color", "color": soft_hi},
            {"id": "lo_c", "op": "const_color", "color": soft_lo},
        ],
        "outputs": {"base_color": "base_c", "roughness": rough, "metallic": 0.0, "height_mm": 0.0},
        "material_layers": [
            {"mask": "weave.warp_mask", "base_color": "hi_c", "roughness": max(0.55, rough - 0.04), "height_delta_mm": 0.003},
            {"mask": "weave.gap_mask", "base_color": "lo_c", "roughness": min(0.95, rough + 0.04), "height_delta_mm": -0.003, "cavity_ao_offset": -0.02},
            {"mask": "fbm", "base_color": "lo_c", "roughness": min(0.95, rough + 0.02), "height_delta_mm": -0.001},
        ],
    }


def hair_graph(graph_id: str, rgb: list[float], hi_rgb: list[float], lo_rgb: list[float], rough: float = 0.76, seed: int = 404):
    return {
        "graph_id": graph_id,
        "patch_size_mm": 320.0,
        "resolution": 1024,
        "nodes": [
            {"id": "strand", "op": "fbm_noise", "scale_mm": 18.0, "octaves": 4, "anisotropy_ratio": 5.5, "rotation_deg": 0.0, "seed": seed},
            {"id": "fbm", "op": "fbm_noise", "scale_mm": 12.0, "octaves": 4, "seed": seed + 19},
            {"id": "base_c", "op": "const_color", "color": rgb},
            {"id": "hi_c", "op": "const_color", "color": hi_rgb},
            {"id": "lo_c", "op": "const_color", "color": lo_rgb},
        ],
        "outputs": {"base_color": "base_c", "roughness": rough, "metallic": 0.0, "height_mm": 0.0},
        "material_layers": [
            {"mask": "strand", "base_color": "hi_c", "roughness": max(0.58, rough - 0.06), "height_delta_mm": 0.004},
            {"mask": "fbm", "base_color": "lo_c", "roughness": min(0.90, rough + 0.06), "height_delta_mm": -0.003, "cavity_ao_offset": -0.02},
        ],
    }


def metal_graph(graph_id: str, rgb: list[float], wear_rgb: list[float], crev_rgb: list[float], rough: float = 0.45, metallic: float = 0.32, seed: int = 101):
    soft_wear = [0.80 * rgb[0] + 0.20 * wear_rgb[0], 0.80 * rgb[1] + 0.20 * wear_rgb[1], 0.80 * rgb[2] + 0.20 * wear_rgb[2]]
    soft_crev = [0.85 * rgb[0] + 0.15 * crev_rgb[0], 0.85 * rgb[1] + 0.15 * crev_rgb[1], 0.85 * rgb[2] + 0.15 * crev_rgb[2]]
    return {
        "graph_id": graph_id,
        "patch_size_mm": 220.0,
        "resolution": 512,
        "nodes": [
            {"id": "fbm_fine", "op": "fbm_noise", "scale_mm": 10.0, "octaves": 3, "anisotropy_ratio": 2.5, "seed": seed},
            {"id": "fbm", "op": "fbm_noise", "scale_mm": 28.0, "octaves": 3, "seed": seed + 17},
            {"id": "base_c", "op": "const_color", "color": rgb},
            {"id": "wear_c", "op": "const_color", "color": soft_wear},
            {"id": "crev_c", "op": "const_color", "color": soft_crev},
        ],
        "outputs": {"base_color": "base_c", "roughness": rough, "metallic": metallic, "height_mm": 0.0},
        "material_layers": [
            {"mask": "fbm", "base_color": "crev_c", "roughness": min(0.75, rough + 0.08), "height_delta_mm": -0.002},
            {"mask": "fbm_fine", "base_color": "wear_c", "roughness": max(0.28, rough - 0.06), "height_delta_mm": 0.002},
        ],
    }


def make_sdf_part(mcp: McpClient, raw_dir: Path, name: str, mat_name: str,
                  min_m: list[float], max_m: list[float], cell_size_m: float,
                  prims: list[dict], target_edge_m: float, graph: dict,
                  resolution: int = 1024, smooth_iters: int = 0, target_triangles: int = 0) -> str:
    p_raw = str(raw_dir / f"{name}_raw.glb")
    p_clean = str(raw_dir / f"{name}_clean.glb")
    p_dec = str(raw_dir / f"{name}_dec.glb")
    p_ref = str(raw_dir / f"{name}_ref.glb")
    p_tex = str(raw_dir / f"{name}_tex.glb")
    for p in (p_raw, p_clean, p_dec, p_ref, p_tex):
        clean(p)
    mcp.call("organic_manifold_cage_v1", {
        "out_glb_path": p_raw,
        "material_name": mat_name,
        "base_color_srgb": [0.80, 0.72, 0.68],
        "roughness": 0.55,
        "pack_unique_atlas": True,
        "ops": [{
            "op": "init_field_surface",
            "region": name.lower(),
            "min_m": min_m,
            "max_m": max_m,
            "cell_size_m": cell_size_m,
            "field_primitives": prims,
        }],
    })
    if target_triangles > 0:
        mcp.call("studio_refine_mesh_geometry", {
            "input_glb_path": p_raw,
            "out_glb_path": p_clean,
            "prune_small_islands_ratio": 0.05,
            "fix_winding": True,
        })
        mcp.call("asset_reduce_surface", {
            "glb_path": p_clean,
            "out_glb_path": p_dec,
            "target_triangles": target_triangles,
        })
        ref_in = p_dec
        ref_args = {
            "input_glb_path": ref_in,
            "out_glb_path": p_ref,
            "fix_winding": True,
            "pack_unique_atlas": True,
            "atlas_invalid_uv_policy": "reproject",
        }
    else:
        ref_args = {
            "input_glb_path": p_raw,
            "out_glb_path": p_ref,
            "remesh_isotropic": True,
            "target_edge_length_m": target_edge_m,
            "remesh_iterations": 3,
            "fix_winding": True,
            "pack_unique_atlas": True,
            "atlas_invalid_uv_policy": "reproject",
        }
    if smooth_iters > 0:
        ref_args["smooth_boundary_iterations"] = smooth_iters
    mcp.call("studio_refine_mesh_geometry", ref_args)
    bind_v3(mcp, p_ref, p_tex, graph, resolution=resolution)
    return p_tex


def make_spline_textured(mcp: McpClient, raw_dir: Path, slug_part: str, mat_name: str, path_points: list,
                         rx: float, ry: float, profile_type: str, graph: dict, path_samples: int = 24,
                         scale_profile: list = None, closed: bool = False, chamfer_m: float = 0.002,
                         resolution: int = 512):
    p_raw = str(raw_dir / f"{slug_part}_raw.glb")
    p_uv = str(raw_dir / f"{slug_part}_uv.glb")
    p_tex = str(raw_dir / f"{slug_part}_tex.glb")
    for p in (p_raw, p_uv, p_tex):
        clean(p)
    args = {
        "op": "spline_sweep",
        "name": slug_part,
        "material_name": mat_name,
        "path_points": path_points,
        "path_samples": path_samples,
        "profile_type": profile_type,
        "rx": rx,
        "ry": ry,
        "chamfer_m": chamfer_m,
        "cap_ends": not closed,
        "closed": closed,
        "out_glb_path": p_raw,
    }
    if scale_profile:
        args["scale_profile"] = scale_profile
    mcp.call("studio_construct_parametric_mesh", args)
    mcp.call("studio_refine_mesh_geometry", {
        "input_glb_path": p_raw,
        "out_glb_path": p_uv,
        "pack_unique_atlas": True,
        "atlas_invalid_uv_policy": "reproject",
        "atlas_textured_material_policy": "allow",
    })
    bind_v3(mcp, p_uv, p_tex, graph, resolution=resolution)
    return p_tex


def make_batched_splines_textured(mcp: McpClient, raw_dir: Path, slug_part: str, mat_name: str,
                                  specs: list[dict], graph: dict, path_samples: int = 20, resolution: int = 512):
    raw_paths = []
    for idx, sp in enumerate(specs):
        sp_raw = str(raw_dir / f"{slug_part}_{idx}_raw.glb")
        clean(sp_raw)
        args = {
            "op": "spline_sweep",
            "name": f"{slug_part}_{idx}",
            "material_name": mat_name,
            "path_points": sp["path_points"],
            "path_samples": sp.get("path_samples", path_samples),
            "profile_type": sp.get("profile_type", "ellipse"),
            "rx": sp["rx"],
            "ry": sp["ry"],
            "chamfer_m": sp.get("chamfer_m", 0.0015),
            "cap_ends": not sp.get("closed", False),
            "closed": sp.get("closed", False),
            "out_glb_path": sp_raw,
        }
        if sp.get("scale_profile"):
            args["scale_profile"] = sp["scale_profile"]
        mcp.call("studio_construct_parametric_mesh", args)
        raw_paths.append(sp_raw)

    grp_raw = str(raw_dir / f"{slug_part}_grp_raw.glb")
    grp_uv = str(raw_dir / f"{slug_part}_grp_uv.glb")
    grp_tex = str(raw_dir / f"{slug_part}_tex.glb")
    for p in (grp_raw, grp_uv, grp_tex):
        clean(p)
    mcp.call("organic_component_fit_v1", {"mode": "merge_components", "component_glb_paths": raw_paths, "out_glb_path": grp_raw})
    mcp.call("studio_refine_mesh_geometry", {
        "input_glb_path": grp_raw,
        "out_glb_path": grp_uv,
        "pack_unique_atlas": True,
        "atlas_invalid_uv_policy": "reproject",
        "atlas_textured_material_policy": "allow",
    })
    bind_v3(mcp, grp_uv, grp_tex, graph, resolution=resolution)
    return grp_tex


def build_eye_pair(mcp: McpClient, verts: list[list[float]], raw_dir: Path):
    """Build large glossy dark-brown chibi eyes with dual white catchlights, curved 3D lashes with flick, and curved brows."""
    eye_x = 0.056
    eye_y = 0.586
    radii = [0.028, 0.032, 0.015]
    brow_y = 0.630

    eye_paths = {}
    lash_specs = []
    brow_specs = []

    for side, sx, yaw_deg in [("L", 1, -6.0), ("R", -1, 6.0)]:
        cx = sx * eye_x
        z_surf = query_front_z(verts, cx, eye_y, radius=0.010, fallback=0.118)
        eye_z = z_surf - radii[2] * 0.60
        eye_raw = str(raw_dir / f"Amy_eye_{side}_raw.glb")
        eye_uv = str(raw_dir / f"Amy_eye_{side}_uv.glb")
        eye_tex = str(raw_dir / f"Amy_eye_{side}_tex.glb")
        for p in (eye_raw, eye_uv, eye_tex):
            clean(p)

        mcp.call("organic_manifold_cage_v1", {
            "out_glb_path": eye_raw,
            "material_name": f"Amy_Eye_{side}",
            "base_color_srgb": [0.97, 0.96, 0.95],
            "roughness": 0.08,
            "ops": [{
                "op": "init_ellipsoid",
                "center": [cx, eye_y, eye_z],
                "radii": radii,
                "cube_grid": 8,
                "uv_mode": "anterior_polar",
                "yaw_gaze_deg": yaw_deg,
            }],
        })
        mcp.call("studio_refine_mesh_geometry", {
            "input_glb_path": eye_raw,
            "out_glb_path": eye_uv,
            "pack_unique_atlas": True,
            "atlas_invalid_uv_policy": "reproject",
        })

        # Crisp layered iris + honey crescent + pupil + primary & secondary catchlights in world space
        iris_cx = cx - sx * 0.0015
        iris_z = eye_z + radii[2] * 0.65
        eye_graph = {
            "graph_id": f"amy_eye_{side.lower()}",
            "patch_size_mm": 80.0,
            "resolution": 512,
            "nodes": [
                {"id": "micro", "op": "fbm_noise", "scale_mm": 1.6, "octaves": 3, "seed": 601 + sx},
                {"id": "sclera_c", "op": "const_color", "color": [0.97, 0.96, 0.95]},
                {"id": "sclera_warm", "op": "const_color", "color": [0.92, 0.89, 0.88]},
                {"id": "iris_c", "op": "const_color", "color": [0.23, 0.10, 0.05]},
                {"id": "amber_c", "op": "const_color", "color": [0.46, 0.24, 0.10]},
                {"id": "pupil_c", "op": "const_color", "color": [0.05, 0.02, 0.01]},
                {"id": "catch_c", "op": "const_color", "color": [1.0, 1.0, 1.0]},
                {"id": "iris_m", "op": "region_mask_3d", "coord_space": "world", "shape": "ellipsoid",
                 "center": [iris_cx, eye_y - 0.001, iris_z], "radii": [0.0228, 0.0268, 0.024], "falloff": 0.10},
                {"id": "amber_m", "op": "region_mask_3d", "coord_space": "world", "shape": "ellipsoid",
                 "center": [iris_cx, eye_y - 0.010, iris_z + 0.002], "radii": [0.0168, 0.0135, 0.018], "falloff": 0.35},
                {"id": "pupil_m", "op": "region_mask_3d", "coord_space": "world", "shape": "ellipsoid",
                 "center": [iris_cx, eye_y, iris_z + 0.003], "radii": [0.0115, 0.0138, 0.018], "falloff": 0.14},
                # Primary upper-left catchlight (viewer's upper-left -> +X slightly on screen, +Y)
                {"id": "catch1_m", "op": "region_mask_3d", "coord_space": "world", "shape": "sphere",
                 "center": [iris_cx + 0.0085, eye_y + 0.0095, iris_z + 0.006], "radius": 0.0066, "falloff": 0.18},
                # Secondary tiny lower-right catchlight
                {"id": "catch2_m", "op": "region_mask_3d", "coord_space": "world", "shape": "sphere",
                 "center": [iris_cx - 0.0075, eye_y - 0.0095, iris_z + 0.006], "radius": 0.0034, "falloff": 0.22},
            ],
            "outputs": {"base_color": "sclera_c", "roughness": 0.12, "metallic": 0.0, "height_mm": 0.0},
            "material_layers": [
                {"mask": "micro", "base_color": "sclera_warm", "roughness": 0.22, "height_delta_mm": 0.04, "opacity": 0.35},
                {"mask": "iris_m", "base_color": "iris_c", "roughness": 0.05, "coat_weight": 0.92, "coat_roughness": 0.03, "height_delta_mm": -0.002},
                {"mask": "amber_m", "base_color": "amber_c", "roughness": 0.05, "coat_weight": 0.92},
                {"mask": "pupil_m", "base_color": "pupil_c", "roughness": 0.04, "coat_weight": 0.95},
                {"mask": "catch1_m", "base_color": "catch_c", "roughness": 0.02, "emissive_color": [0.35, 0.35, 0.35]},
                {"mask": "catch2_m", "base_color": "catch_c", "roughness": 0.02, "emissive_color": [0.30, 0.30, 0.30]},
            ],
        }
        bind_v3(mcp, eye_uv, eye_tex, eye_graph, resolution=512)
        eye_paths[side] = eye_tex

        # Upper eyelash arch hugging upper iris + cute outer flick
        z_in = query_front_z(verts, cx - sx * radii[0] * 0.82, eye_y + radii[1] * 0.22, radius=0.016, fallback=z_surf - 0.006)
        z_mid = eye_z + radii[2] * 0.94
        z_out = query_front_z(verts, cx + sx * radii[0] * 0.92, eye_y + radii[1] * 0.20, radius=0.016, fallback=z_surf - 0.011)
        lash_pts = [
            [cx - sx * radii[0] * 0.84, eye_y + radii[1] * 0.16, z_in + 0.002],
            [cx - sx * radii[0] * 0.34, eye_y + radii[1] * 0.74, z_mid + 0.0025],
            [cx + sx * radii[0] * 0.16, eye_y + radii[1] * 0.78, z_mid + 0.0030],
            [cx + sx * radii[0] * 0.74, eye_y + radii[1] * 0.54, z_mid - 0.002],
            [cx + sx * radii[0] * 1.10, eye_y + radii[1] * 0.48, z_out + 0.003],
        ]
        if sx < 0:
            lash_pts = list(reversed(lash_pts))
        lash_specs.append({
            "path_points": lash_pts,
            "rx": 0.0044,
            "ry": 0.0036,
            "scale_profile": [[0.0, 0.50], [0.35, 1.05], [0.75, 1.15], [1.0, 0.40]],
        })

        # Cute flick winglet on outer eye corner
        flick_pts = [
            [cx + sx * radii[0] * 0.84, eye_y + radii[1] * 0.40, z_out + 0.002],
            [cx + sx * radii[0] * 1.15, eye_y + radii[1] * 0.62, z_out + 0.003],
        ]
        if sx < 0:
            flick_pts = list(reversed(flick_pts))
        lash_specs.append({
            "path_points": flick_pts,
            "rx": 0.0030,
            "ry": 0.0024,
            "scale_profile": [[0.0, 1.0], [1.0, 0.25]],
        })

        # Curved soft chestnut eyebrows
        bx_in = cx - sx * radii[0] * 0.75
        bx_mid = cx + sx * radii[0] * 0.08
        bx_out = cx + sx * radii[0] * 0.90
        bz_in = query_front_z(verts, bx_in, brow_y - 0.002, radius=0.015, fallback=z_surf)
        bz_mid = query_front_z(verts, bx_mid, brow_y + 0.008, radius=0.015, fallback=z_surf)
        bz_out = query_front_z(verts, bx_out, brow_y - 0.004, radius=0.015, fallback=z_surf - 0.010)
        brow_pts = [
            [bx_in, brow_y - 0.002, bz_in + 0.0038],
            [bx_mid, brow_y + 0.008, bz_mid + 0.0042],
            [bx_out, brow_y - 0.005, bz_out + 0.0038],
        ]
        if sx < 0:
            brow_pts = list(reversed(brow_pts))
        brow_specs.append({
            "path_points": brow_pts,
            "rx": 0.0046,
            "ry": 0.0030,
            "scale_profile": [[0.0, 0.85], [0.45, 1.10], [1.0, 0.40]],
        })

    lashes_tex = make_batched_splines_textured(
        mcp, raw_dir, "Amy_Eyelashes", "Amy_LashMat", lash_specs,
        solid_color_graph("amy_lashes", [0.16, 0.08, 0.04], rough=0.68, seed=710),
        resolution=256,
    )
    brows_tex = make_batched_splines_textured(
        mcp, raw_dir, "Amy_Eyebrows", "Amy_BrowMat", brow_specs,
        hair_graph("amy_brows", [0.36, 0.19, 0.09], [0.50, 0.29, 0.16], [0.22, 0.11, 0.05], rough=0.76, seed=720),
        resolution=256,
    )
    return eye_paths, lashes_tex, brows_tex


def build_smile_ribbon(mcp: McpClient, verts: list[list[float]], raw_dir: Path) -> str:
    mouth_y = 0.528
    half_w = 0.018
    lift_y = 0.0062
    pts = []
    for t in (-1.0, -0.5, 0.0, 0.5, 1.0):
        px = t * half_w
        py = mouth_y + lift_y * (t * t)
        pz = query_front_z(verts, px, py, radius=0.016, fallback=0.116) + 0.0025
        pts.append([px, py, pz])
    return make_spline_textured(
        mcp, raw_dir, "Amy_Smile", "Amy_SmileMat", pts,
        rx=0.0028, ry=0.0024, profile_type="ellipse",
        scale_profile=[[0.0, 0.45], [0.5, 1.05], [1.0, 0.45]],
        graph=solid_color_graph("amy_smile", [0.86, 0.42, 0.39], rough=0.58, seed=730),
        resolution=256,
    )


def build_flower_cluster_sdf(mcp: McpClient, raw_dir: Path, name: str,
                             center_pos: list[float], normal_dir: list[float],
                             petal_radius: float, petal_len: float,
                             petal_rgb: list[float], center_rgb: list[float],
                             seed: int) -> str:
    """Build a sculpted 3D 5-petal flower SDF facing along `normal_dir` with world-space petal/center coloring."""
    nx, ny, nz = normal_dir
    nlen = math.sqrt(nx * nx + ny * ny + nz * nz)
    ux, uy, uz = nx / nlen, ny / nlen, nz / nlen
    # Orthonormal tangent frame around normal
    ref = [0.0, 1.0, 0.0] if abs(uy) < 0.9 else [0.0, 0.0, 1.0]
    tx = ref[1] * uz - ref[2] * uy
    ty = ref[2] * ux - ref[0] * uz
    tz = ref[0] * uy - ref[1] * ux
    tlen = math.sqrt(tx * tx + ty * ty + tz * tz)
    tx, ty, tz = tx / tlen, ty / tlen, tz / tlen
    bx = uy * tz - uz * ty
    by = uz * tx - ux * tz
    bz = ux * ty - uy * tx

    prims = [
        {"op": "smooth_union", "shape": "sphere",
         "center": [center_pos[0] + ux * petal_radius * 0.35,
                    center_pos[1] + uy * petal_radius * 0.35,
                    center_pos[2] + uz * petal_radius * 0.35],
         "ra": petal_radius * 0.72, "blend_radius_m": petal_radius * 0.25}
    ]
    for k in range(5):
        ang = 2.0 * math.pi * k / 5.0 + 0.18
        ca, sa = math.cos(ang), math.sin(ang)
        dx = tx * ca + bx * sa
        dy = ty * ca + by * sa
        dz = tz * ca + bz * sa
        a = [center_pos[0] + dx * petal_radius * 0.55,
             center_pos[1] + dy * petal_radius * 0.55,
             center_pos[2] + dz * petal_radius * 0.55]
        b = [center_pos[0] + dx * petal_len + ux * petal_radius * 0.15,
             center_pos[1] + dy * petal_len + uy * petal_radius * 0.15,
             center_pos[2] + dz * petal_len + uz * petal_radius * 0.15]
        prims.append({
            "op": "smooth_union", "shape": "capsule", "a": a, "b": b,
            "ra": petal_radius * 0.52, "rb": petal_radius * 0.62, "blend_radius_m": petal_radius * 0.25,
        })

    pad = petal_len + petal_radius * 1.4 + 0.012
    min_m = [center_pos[0] - pad, center_pos[1] - pad, center_pos[2] - pad]
    max_m = [center_pos[0] + pad, center_pos[1] + pad, center_pos[2] + pad]
    cell = max(0.0020, petal_radius * 0.22)

    f_graph = {
        "graph_id": f"{name.lower()}_graph",
        "patch_size_mm": 80.0,
        "resolution": 256,
        "nodes": [
            {"id": "petal_fbm", "op": "fbm_noise", "scale_mm": 2.2, "octaves": 3, "seed": seed},
            {"id": "petal_c", "op": "const_color", "color": petal_rgb},
            {"id": "petal_hi", "op": "const_color", "color": [min(1.0, c * 1.10 + 0.03) for c in petal_rgb]},
            {"id": "center_c", "op": "const_color", "color": center_rgb},
            {"id": "center_m", "op": "region_mask_3d", "coord_space": "world", "shape": "sphere",
             "center": [center_pos[0] + ux * petal_radius * 0.35,
                        center_pos[1] + uy * petal_radius * 0.35,
                        center_pos[2] + uz * petal_radius * 0.35],
             "radius": petal_radius * 0.85, "falloff": 0.22},
        ],
        "outputs": {"base_color": "petal_c", "roughness": 0.58, "metallic": 0.0, "height_mm": 0.0},
        "material_layers": [
            {"mask": "petal_fbm", "base_color": "petal_hi", "roughness": 0.44, "height_delta_mm": 0.05},
            {"mask": "center_m", "base_color": "center_c", "roughness": 0.72, "height_delta_mm": 0.04},
        ],
    }
    return make_sdf_part(mcp, raw_dir, name, f"{name}_Mat", min_m, max_m, cell, prims,
                         target_edge_m=max(0.0038, cell * 1.6), graph=f_graph, resolution=256, target_triangles=800)


def build_hair_and_accessories(mcp: McpClient, raw_dir: Path):
    """Build main wavy hair dome+bangs, twin curly pigtails, pastel rainbow ties, and 3D flower hair clips."""
    chestnut = [0.55, 0.31, 0.16]
    chestnut_hi = [0.77, 0.51, 0.28]
    chestnut_lo = [0.29, 0.14, 0.07]
    hair_g = lambda idx: hair_graph(f"amy_hair_{idx}", chestnut, chestnut_hi, chestnut_lo, rough=0.76, seed=800 + idx)

    # 1. Main Wavy Hair Dome + Scalloped Bangs + Back Waves
    hair_prims = [
        # Twin upper crown lobes forming subtle center part at top
        {"op": "smooth_union", "shape": "oriented_ellipsoid", "center": [0.044, 0.674, -0.020],
         "radii": [0.114, 0.104, 0.126], "axis_u": [1, 0, 0], "axis_v": [0, 0.98, 0.18], "axis_w": [0, -0.18, 0.98],
         "mirror_x": True, "blend_radius_m": 0.020},
        # Rounded rear hair shell curving neatly at nape above collar
        {"op": "smooth_union", "shape": "oriented_ellipsoid", "center": [0.0, 0.626, -0.044],
         "radii": [0.142, 0.122, 0.124], "axis_u": [1, 0, 0], "axis_v": [0, 1, 0], "axis_w": [0, 0, 1],
         "blend_radius_m": 0.024},
        # Soft rounded lower back hair lobes curving inward above collar (leaving ears clear)
        {"op": "smooth_union", "shape": "capsule", "a": [0.068, 0.600, -0.088], "b": [0.056, 0.514, -0.112],
         "ra": 0.064, "rb": 0.046, "mirror_x": True, "blend_radius_m": 0.022},
        {"op": "smooth_union", "shape": "capsule", "a": [0.0, 0.620, -0.098], "b": [0.0, 0.510, -0.118],
         "ra": 0.068, "rb": 0.050, "blend_radius_m": 0.022},
        # Wavy sculpted back texture ridges (leaving gentle center part valley)
        {"op": "smooth_union", "shape": "capsule", "a": [0.046, 0.688, -0.112], "b": [0.052, 0.535, -0.142],
         "ra": 0.032, "rb": 0.026, "mirror_x": True, "blend_radius_m": 0.015},
        {"op": "smooth_union", "shape": "capsule", "a": [0.102, 0.662, -0.082], "b": [0.106, 0.542, -0.108],
         "ra": 0.030, "rb": 0.024, "mirror_x": True, "blend_radius_m": 0.015},

        # Sweeping scalloped forehead bangs (center part down across brow ridge, cleanly above brows)
        {"op": "smooth_union", "shape": "capsule", "a": [0.008, 0.728, 0.068], "b": [-0.012, 0.656, 0.124],
         "ra": 0.026, "rb": 0.016, "blend_radius_m": 0.010},
        {"op": "smooth_union", "shape": "capsule", "a": [-0.012, 0.656, 0.124], "b": [-0.028, 0.638, 0.128],
         "ra": 0.016, "rb": 0.009, "blend_radius_m": 0.007},
        {"op": "smooth_union", "shape": "capsule", "a": [0.016, 0.724, 0.066], "b": [0.036, 0.654, 0.122],
         "ra": 0.028, "rb": 0.018, "mirror_x": True, "blend_radius_m": 0.010},
        {"op": "smooth_union", "shape": "capsule", "a": [0.036, 0.654, 0.122], "b": [0.056, 0.640, 0.118],
         "ra": 0.018, "rb": 0.010, "mirror_x": True, "blend_radius_m": 0.007},
        # Outer temple bangs & cheek-framing curls above ears
        {"op": "smooth_union", "shape": "capsule", "a": [0.044, 0.710, 0.048], "b": [0.104, 0.646, 0.084],
         "ra": 0.030, "rb": 0.020, "mirror_x": True, "blend_radius_m": 0.012},
        {"op": "smooth_union", "shape": "capsule", "a": [0.104, 0.646, 0.084], "b": [0.130, 0.602, 0.048],
         "ra": 0.020, "rb": 0.012, "mirror_x": True, "blend_radius_m": 0.008},
        {"op": "smooth_union", "shape": "capsule", "a": [0.118, 0.658, 0.012], "b": [0.142, 0.612, 0.010],
         "ra": 0.024, "rb": 0.015, "mirror_x": True, "blend_radius_m": 0.010},
        # Carve clear opening for the face/eyes/brows so zero hair blocks face
        {"op": "smooth_subtract", "shape": "ellipsoid", "center": [0.0, 0.578, 0.078],
         "radii": [0.118, 0.062, 0.095], "blend_radius_m": 0.014},
    ]
    hair_main = make_sdf_part(
        mcp, raw_dir, "Amy_HairMain", "Amy_HairMat",
        min_m=[-0.22, 0.43, -0.22], max_m=[0.22, 0.84, 0.20], cell_size_m=0.0050,
        prims=hair_prims, target_edge_m=0.011, graph=hair_g(0), resolution=1024, target_triangles=8000,
    )

    # 2. Twin Low Curly Pigtails + Pastel Rainbow Hair Ties (separately skinned to pigtail_L & pigtail_R!)
    pigtails = {}
    hair_ties = {}
    for side, sx in [("L", 1), ("R", -1)]:
        neck_pt = [sx * 0.136, 0.542, -0.036]
        puff_c = [sx * 0.184, 0.522, -0.048]
        puff_prims = [
            {"op": "smooth_union", "shape": "capsule",
             "a": [sx * 0.116, 0.550, -0.032], "b": neck_pt,
             "ra": 0.022, "rb": 0.018, "blend_radius_m": 0.010},
            {"op": "smooth_union", "shape": "sphere", "center": puff_c, "ra": 0.048, "blend_radius_m": 0.018},
            # Lush rounded curly puff curls (smooth plump curls, no sharp spikes)
            {"op": "smooth_union", "shape": "capsule",
             "a": puff_c, "b": [sx * 0.228, 0.544, -0.036],
             "ra": 0.038, "rb": 0.026, "blend_radius_m": 0.018},
            {"op": "smooth_union", "shape": "capsule",
             "a": puff_c, "b": [sx * 0.232, 0.506, -0.056],
             "ra": 0.040, "rb": 0.028, "blend_radius_m": 0.018},
            {"op": "smooth_union", "shape": "capsule",
             "a": puff_c, "b": [sx * 0.212, 0.478, -0.046],
             "ra": 0.036, "rb": 0.024, "blend_radius_m": 0.018},
            {"op": "smooth_union", "shape": "capsule",
             "a": puff_c, "b": [sx * 0.184, 0.478, -0.078],
             "ra": 0.034, "rb": 0.024, "blend_radius_m": 0.018},
            {"op": "smooth_union", "shape": "capsule",
             "a": puff_c, "b": [sx * 0.198, 0.548, -0.082],
             "ra": 0.032, "rb": 0.024, "blend_radius_m": 0.018},
        ]
        pigtails[side] = make_sdf_part(
            mcp, raw_dir, f"Amy_Pigtail_{side}", f"Amy_PigtailMat_{side}",
            min_m=[min(sx * 0.09, sx * 0.28) - 0.02, 0.40, -0.14],
            max_m=[max(sx * 0.09, sx * 0.28) + 0.02, 0.62, 0.04],
            cell_size_m=0.0044, prims=puff_prims, target_edge_m=0.0095,
            graph=hair_g(1 if sx > 0 else 2), resolution=512, target_triangles=2400,
        )

        # Striped pastel rainbow hair tie wrapping snugly at neck_pt
        tie_pts = []
        r_ring = 0.024
        for k in range(8):
            ang = 2.0 * math.pi * k / 8.0
            tie_pts.append([
                neck_pt[0] - sx * 0.003,
                neck_pt[1] + r_ring * math.cos(ang),
                neck_pt[2] + r_ring * math.sin(ang),
            ])
        tie_graph = {
            "graph_id": f"amy_hairtie_{side.lower()}",
            "patch_size_mm": 60.0,
            "resolution": 256,
            "nodes": [
                {"id": "tie_fbm", "op": "fbm_noise", "scale_mm": 1.8, "octaves": 3, "seed": 815 + sx},
                {"id": "pink_c", "op": "const_color", "color": [0.96, 0.66, 0.72]},
                {"id": "mint_c", "op": "const_color", "color": [0.64, 0.88, 0.78]},
                {"id": "yel_c", "op": "const_color", "color": [0.96, 0.88, 0.54]},
                {"id": "top_m", "op": "region_mask_3d", "coord_space": "world", "shape": "sphere",
                 "center": [neck_pt[0], neck_pt[1] + 0.022, neck_pt[2]], "radius": 0.022, "falloff": 0.25},
                {"id": "front_m", "op": "region_mask_3d", "coord_space": "world", "shape": "sphere",
                 "center": [neck_pt[0], neck_pt[1] - 0.010, neck_pt[2] + 0.020], "radius": 0.022, "falloff": 0.25},
            ],
            "outputs": {"base_color": "yel_c", "roughness": 0.84, "metallic": 0.0, "height_mm": 0.0},
            "material_layers": [
                {"mask": "tie_fbm", "base_color": "yel_c", "roughness": 0.80, "height_delta_mm": 0.02},
                {"mask": "top_m", "base_color": "pink_c", "roughness": 0.84, "height_delta_mm": -0.01},
                {"mask": "front_m", "base_color": "mint_c", "roughness": 0.82, "height_delta_mm": 0.01},
            ],
        }
        hair_ties[side] = make_spline_textured(
            mcp, raw_dir, f"Amy_HairTie_{side}", f"Amy_HairTieMat_{side}",
            tie_pts, rx=0.0075, ry=0.0075, profile_type="ellipse", closed=True,
            graph=tie_graph, path_samples=20, resolution=256,
        )

    # 3. Sculpted 3D Hair Flowers & Leaves (seated cleanly outside the hair dome surface!)
    # Left side (+X): larger pastel pink flower + smaller pastel blue flower + 2 sage leaves
    fl_pink = build_flower_cluster_sdf(
        mcp, raw_dir, "Amy_Flower_Pink_L",
        center_pos=[0.136, 0.706, 0.040], normal_dir=[0.74, 0.54, 0.40],
        petal_radius=0.0125, petal_len=0.022,
        petal_rgb=[1.00, 0.65, 0.71], center_rgb=[1.00, 0.84, 0.32], seed=830,
    )
    fl_blue_l = build_flower_cluster_sdf(
        mcp, raw_dir, "Amy_Flower_Blue_L",
        center_pos=[0.148, 0.668, 0.034], normal_dir=[0.84, 0.32, 0.43],
        petal_radius=0.0095, petal_len=0.0165,
        petal_rgb=[0.56, 0.82, 0.98], center_rgb=[1.00, 0.84, 0.32], seed=832,
    )
    leaves_l = make_batched_splines_textured(
        mcp, raw_dir, "Amy_FlowerLeaves_L", "Amy_LeafMat_L",
        [
            {"path_points": [[0.132, 0.698, 0.026], [0.146, 0.704, 0.002], [0.154, 0.708, -0.016]],
             "rx": 0.0075, "ry": 0.0030, "scale_profile": [[0.0, 0.35], [0.5, 1.15], [1.0, 0.15]]},
            {"path_points": [[0.140, 0.684, 0.046], [0.154, 0.688, 0.062], [0.160, 0.690, 0.072]],
             "rx": 0.0065, "ry": 0.0028, "scale_profile": [[0.0, 0.35], [0.5, 1.15], [1.0, 0.15]]},
        ],
        solid_color_graph("amy_leaf_l", [0.43, 0.72, 0.38], rough=0.82, seed=834),
        resolution=256,
    )
    # Right side (-X): small pastel blue flower tucked near temple
    fl_blue_r = build_flower_cluster_sdf(
        mcp, raw_dir, "Amy_Flower_Blue_R",
        center_pos=[-0.138, 0.672, 0.044], normal_dir=[-0.82, 0.36, 0.44],
        petal_radius=0.0100, petal_len=0.0175,
        petal_rgb=[0.56, 0.82, 0.98], center_rgb=[1.00, 0.84, 0.32], seed=836,
    )
    hair_flowers_glb = str(raw_dir / "Amy_HairFlowers_tex.glb")
    clean(hair_flowers_glb)
    mcp.call("organic_component_fit_v1", {
        "mode": "merge_components",
        "component_glb_paths": [fl_pink, fl_blue_l, leaves_l, fl_blue_r],
        "out_glb_path": hair_flowers_glb,
    })

    return hair_main, pigtails, hair_ties, hair_flowers_glb


def build_outfit_and_shoes(mcp: McpClient, raw_dir: Path):
    """Build sweater, sage overalls (bib, pockets, straps, hardware, bib flower, 4MY shin patch, rolled cuffs), and sneakers."""
    # 1. Pastel Dusty-Pink Knit Sweater (torso + blousy sleeves + collar + cuffs)
    sweater_prims = [
        # Torso sweater body
        {"op": "smooth_union", "shape": "capsule", "a": [0.0, 0.432, 0.002], "b": [0.0, 0.285, 0.006],
         "ra": 0.086, "rb": 0.094, "blend_radius_m": 0.022},
        # Ribbed crew collar ring at neck base
        {"op": "smooth_union", "shape": "oriented_ellipsoid", "center": [0.0, 0.448, -0.002],
         "radii": [0.056, 0.018, 0.054], "axis_u": [1, 0, 0], "axis_v": [0, 1, 0], "axis_w": [0, 0, 1],
         "blend_radius_m": 0.012},
        # Blousy raglan sleeves
        {"op": "smooth_union", "shape": "capsule", "a": [0.045, 0.416, 0.0], "b": [0.118, 0.402, 0.0],
         "ra": 0.056, "rb": 0.050, "mirror_x": True, "blend_radius_m": 0.020},
        {"op": "smooth_union", "shape": "capsule", "a": [0.118, 0.402, 0.0], "b": [0.174, 0.326, 0.002],
         "ra": 0.048, "rb": 0.044, "mirror_x": True, "blend_radius_m": 0.016},
        {"op": "smooth_union", "shape": "capsule", "a": [0.174, 0.326, 0.002], "b": [0.204, 0.278, 0.012],
         "ra": 0.044, "rb": 0.036, "mirror_x": True, "blend_radius_m": 0.014},
        # Plump ribbed sleeve cuffs at wrist
        {"op": "smooth_union", "shape": "sphere", "center": [0.205, 0.276, 0.012],
         "ra": 0.034, "mirror_x": True, "blend_radius_m": 0.008},
        # Cut open neck hole & wrist openings cleanly
        {"op": "smooth_subtract", "shape": "capsule", "a": [0.0, 0.505, -0.005], "b": [0.0, 0.435, -0.004],
         "ra": 0.038, "rb": 0.042, "blend_radius_m": 0.006},
        {"op": "smooth_subtract", "shape": "capsule", "a": [0.214, 0.262, 0.014], "b": [0.255, 0.210, 0.024],
         "ra": 0.024, "rb": 0.028, "mirror_x": True, "blend_radius_m": 0.006},
    ]
    sweater_tex = make_sdf_part(
        mcp, raw_dir, "Amy_PinkSweater", "Amy_PinkSweaterMat",
        min_m=[-0.30, 0.14, -0.17], max_m=[0.30, 0.56, 0.17], cell_size_m=0.0050,
        prims=sweater_prims, target_edge_m=0.011,
        graph=woven_cloth_graph("amy_sweater", [0.96, 0.71, 0.75], [0.99, 0.83, 0.85], [0.79, 0.47, 0.53], rough=0.90, warp_mm=1.8, seed=901),
        resolution=1024, target_triangles=7000,
    )

    # 2. Sage-Green Denim Overalls (waist/shorts, wide legs, front chest bib, front pocket, 2 back pockets)
    overalls_prims = [
        # Pelvis / hips shorts block
        {"op": "smooth_union", "shape": "capsule", "a": [0.0, 0.328, 0.004], "b": [0.0, 0.242, 0.006],
         "ra": 0.106, "rb": 0.112, "blend_radius_m": 0.022},
        # Legs down to rolled cuff line (y = 0.075 m)
        {"op": "smooth_union", "shape": "capsule", "a": [0.056, 0.258, 0.004], "b": [0.062, 0.068, 0.002],
         "ra": 0.066, "rb": 0.052, "mirror_x": True, "blend_radius_m": 0.018},
        # Front chest bib panel (centered on +Z chest)
        {"op": "smooth_union", "shape": "oriented_ellipsoid", "center": [0.0, 0.365, 0.088],
         "radii": [0.072, 0.056, 0.024], "axis_u": [1, 0, 0], "axis_v": [0, 0.98, -0.20], "axis_w": [0, 0.20, 0.98],
         "blend_radius_m": 0.010},
        # Flatten top of front bib neatly at y = 0.408 m
        {"op": "smooth_union", "shape": "capsule", "a": [-0.054, 0.402, 0.088], "b": [0.054, 0.402, 0.088],
         "ra": 0.012, "rb": 0.012, "blend_radius_m": 0.008},
        # Raised front bib pocket
        {"op": "smooth_union", "shape": "oriented_ellipsoid", "center": [0.0, 0.354, 0.108],
         "radii": [0.036, 0.028, 0.011], "axis_u": [1, 0, 0], "axis_v": [0, 1, 0], "axis_w": [0, 0, 1],
         "blend_radius_m": 0.005},
        # Two raised flat back hip patch pockets
        {"op": "smooth_union", "shape": "oriented_ellipsoid", "center": [0.052, 0.264, -0.100],
         "radii": [0.028, 0.026, 0.005], "axis_u": [1, 0, 0], "axis_v": [0, 1, 0], "axis_w": [0, 0, 1],
         "mirror_x": True, "blend_radius_m": 0.003},
        # Flat hem cut at ankles (y >= 0.074 m)
        halfspace_plane([0.0, 0.074, 0.0], [0.0, -1.0, 0.0], blend_m=0.004),
    ]
    overalls_tex = make_sdf_part(
        mcp, raw_dir, "Amy_SageOveralls", "Amy_SageOverallsMat",
        min_m=[-0.19, 0.04, -0.17], max_m=[0.19, 0.46, 0.17], cell_size_m=0.0048,
        prims=overalls_prims, target_edge_m=0.011,
        graph=woven_cloth_graph("amy_overalls", [0.51, 0.67, 0.55], [0.65, 0.78, 0.67], [0.29, 0.44, 0.34], rough=0.88, warp_mm=2.2, seed=910),
        resolution=1024, target_triangles=7000,
    )

    # 3. Rolled-up lighter-sage ankle cuffs
    cuff_graph = woven_cloth_graph("amy_pant_cuff", [0.66, 0.78, 0.67], [0.77, 0.87, 0.77], [0.45, 0.58, 0.48], rough=0.86, warp_mm=2.0, seed=920)
    cuffs = {}
    for side, sx in [("L", 1), ("R", -1)]:
        cx = sx * 0.062
        cz = 0.002
        cuff_pts = []
        r_cuff = 0.051
        for k in range(8):
            ang = 2.0 * math.pi * k / 8.0
            cuff_pts.append([cx + r_cuff * math.cos(ang), 0.074, cz + r_cuff * math.sin(ang)])
        cuffs[side] = make_spline_textured(
            mcp, raw_dir, f"Amy_PantCuff_{side}", f"Amy_PantCuffMat_{side}",
            cuff_pts, rx=0.0115, ry=0.0145, profile_type="ellipse", closed=True,
            graph=cuff_graph, path_samples=20, resolution=256,
        )

    # 4. Overalls Shoulder Straps (tucked cleanly behind front bib buckles, over shoulders, crossing in an X on the back!)
    strap_specs = [
        {
            "path_points": [
                [0.056, 0.392, 0.090],
                [0.060, 0.432, 0.044],
                [0.066, 0.444, -0.025],
                [0.036, 0.415, -0.074],
                [0.0, 0.376, -0.098],
                [-0.036, 0.342, -0.104],
                [-0.064, 0.314, -0.100],
            ],
            "rx": 0.011, "ry": 0.0055, "profile_type": "rect_chamfered", "chamfer_m": 0.002,
        },
        {
            "path_points": [
                [-0.056, 0.392, 0.090],
                [-0.060, 0.432, 0.044],
                [-0.066, 0.444, -0.025],
                [-0.036, 0.415, -0.074],
                [0.0, 0.376, -0.104],
                [0.036, 0.342, -0.104],
                [0.064, 0.314, -0.100],
            ],
            "rx": 0.011, "ry": 0.0055, "profile_type": "rect_chamfered", "chamfer_m": 0.002,
        },
    ]
    straps_tex = make_batched_splines_textured(
        mcp, raw_dir, "Amy_OverallStraps", "Amy_OverallStrapsMat", strap_specs,
        woven_cloth_graph("amy_straps", [0.51, 0.67, 0.55], [0.65, 0.78, 0.67], [0.29, 0.44, 0.34], rough=0.88, warp_mm=2.2, seed=925),
        path_samples=24, resolution=512,
    )

    # 5. Pewter-Silver Buckles & Round Buttons on Bib Top Corners
    hw_prims = []
    for sx in (1, -1):
        bx = sx * 0.056
        # Square buckle frame + center button
        hw_prims.extend([
            {"op": "smooth_union", "shape": "capsule", "a": [bx - 0.011, 0.408, 0.100], "b": [bx + 0.011, 0.408, 0.100],
             "ra": 0.0035, "rb": 0.0035, "blend_radius_m": 0.0015},
            {"op": "smooth_union", "shape": "capsule", "a": [bx - 0.011, 0.394, 0.102], "b": [bx + 0.011, 0.394, 0.102],
             "ra": 0.0035, "rb": 0.0035, "blend_radius_m": 0.0015},
            {"op": "smooth_union", "shape": "capsule", "a": [bx - 0.011, 0.394, 0.101], "b": [bx - 0.011, 0.408, 0.101],
             "ra": 0.0035, "rb": 0.0035, "blend_radius_m": 0.0015},
            {"op": "smooth_union", "shape": "capsule", "a": [bx + 0.011, 0.394, 0.101], "b": [bx + 0.011, 0.408, 0.101],
             "ra": 0.0035, "rb": 0.0035, "blend_radius_m": 0.0015},
            {"op": "smooth_union", "shape": "sphere", "center": [bx, 0.396, 0.103], "ra": 0.0065, "blend_radius_m": 0.002},
        ])
    hardware_tex = make_sdf_part(
        mcp, raw_dir, "Amy_OverallHardware", "Amy_HardwareMat",
        min_m=[-0.10, 0.37, 0.08], max_m=[0.10, 0.43, 0.13], cell_size_m=0.0022,
        prims=hw_prims, target_edge_m=0.0038,
        graph=metal_graph("amy_hw_metal", [0.85, 0.75, 0.54], [0.95, 0.89, 0.74], [0.55, 0.42, 0.26], rough=0.45, metallic=0.32, seed=930),
        resolution=256, target_triangles=800,
    )

    # 6. Embroidered Flower on Front Bib Pocket
    bib_flower = build_flower_cluster_sdf(
        mcp, raw_dir, "Amy_BibFlower",
        center_pos=[0.0, 0.359, 0.119], normal_dir=[0.0, 0.08, 0.99],
        petal_radius=0.0065, petal_len=0.0115,
        petal_rgb=[1.00, 0.65, 0.66], center_rgb=[1.00, 0.84, 0.32], seed=935,
    )
    bib_stem = make_batched_splines_textured(
        mcp, raw_dir, "Amy_BibFlowerStem", "Amy_BibStemMat",
        [
            {"path_points": [[0.0, 0.354, 0.118], [0.0, 0.340, 0.117]], "rx": 0.0022, "ry": 0.0020},
            {"path_points": [[0.0, 0.345, 0.117], [0.009, 0.349, 0.118]], "rx": 0.0032, "ry": 0.0018, "scale_profile": [[0.0, 0.4], [0.5, 1.1], [1.0, 0.2]]},
            {"path_points": [[0.0, 0.345, 0.117], [-0.009, 0.349, 0.118]], "rx": 0.0032, "ry": 0.0018, "scale_profile": [[0.0, 0.4], [0.5, 1.1], [1.0, 0.2]]},
        ],
        solid_color_graph("amy_bib_stem", [0.38, 0.68, 0.38], rough=0.82, seed=937),
        resolution=256,
    )
    bib_emblem = str(raw_dir / "Amy_BibFlower_all.glb")
    clean(bib_emblem)
    mcp.call("organic_component_fit_v1", {
        "mode": "merge_components",
        "component_glb_paths": [bib_flower, bib_stem],
        "out_glb_path": bib_emblem,
    })

    # 7. Cream "4MY" Patch on Front of Left Shin (+X leg)
    # Left leg at y=0.132 is centered around x=0.062, z=0.002 with outer front surface ~ z = 0.056
    patch_center = [0.062, 0.132, 0.055]
    patch_prims = [
        {"op": "smooth_union", "shape": "oriented_ellipsoid",
         "center": patch_center, "radii": [0.024, 0.014, 0.0045],
         "axis_u": [0.985, 0.174, 0.0], "axis_v": [-0.174, 0.985, 0.0], "axis_w": [0.0, 0.0, 1.0],
         "blend_radius_m": 0.0025},
    ]
    patch_base = make_sdf_part(
        mcp, raw_dir, "Amy_ShinPatchBase", "Amy_ShinPatchMat",
        min_m=[0.02, 0.10, 0.03], max_m=[0.105, 0.165, 0.08], cell_size_m=0.0024,
        prims=patch_prims, target_edge_m=0.0040,
        graph=solid_color_graph("amy_patch_cream", [0.96, 0.92, 0.83], rough=0.88, seed=940),
        resolution=256, target_triangles=600,
    )
    # Raised stitched "4MY" strokes in dark brown on the patch face (tilted +10 deg in XY)
    ca, sa = math.cos(math.radians(10.0)), math.sin(math.radians(10.0))
    def p_pt(lx, ly):
        return [patch_center[0] + lx * ca - ly * sa,
                patch_center[1] + lx * sa + ly * ca,
                patch_center[2] + 0.0048]

    letter_strokes = [
        # '4'
        {"path_points": [p_pt(-0.013, 0.006), p_pt(-0.017, -0.001), p_pt(-0.009, -0.001)], "rx": 0.0013, "ry": 0.0013},
        {"path_points": [p_pt(-0.011, 0.006), p_pt(-0.011, -0.006)], "rx": 0.0013, "ry": 0.0013},
        # 'M'
        {"path_points": [p_pt(-0.005, -0.006), p_pt(-0.004, 0.006), p_pt(0.0, -0.002), p_pt(0.004, 0.006), p_pt(0.005, -0.006)], "rx": 0.0013, "ry": 0.0013},
        # 'Y'
        {"path_points": [p_pt(0.009, 0.006), p_pt(0.013, 0.0), p_pt(0.017, 0.006)], "rx": 0.0013, "ry": 0.0013},
        {"path_points": [p_pt(0.013, 0.0), p_pt(0.013, -0.006)], "rx": 0.0013, "ry": 0.0013},
    ]
    patch_letters = make_batched_splines_textured(
        mcp, raw_dir, "Amy_ShinPatchText", "Amy_ShinPatchTextMat", letter_strokes,
        solid_color_graph("amy_patch_ink", [0.24, 0.14, 0.09], rough=0.78, seed=942),
        path_samples=10, resolution=256,
    )
    shin_patch_glb = str(raw_dir / "Amy_ShinPatch_all.glb")
    clean(shin_patch_glb)
    mcp.call("organic_component_fit_v1", {
        "mode": "merge_components",
        "component_glb_paths": [patch_base, patch_letters],
        "out_glb_path": shin_patch_glb,
    })

    # 8. Chunky Dusty-Rose Canvas Sneakers with Cream Rubber Soles & Cream Tongue/Laces
    sneakers = {}
    for side, sx in [("L", 1), ("R", -1)]:
        cx = sx * 0.062
        sn_prims = [
            # Heel + midfoot + chunky rounded toe box
            {"op": "smooth_union", "shape": "capsule", "a": [cx, 0.032, -0.022], "b": [cx, 0.030, 0.056],
             "ra": 0.044, "rb": 0.046, "blend_radius_m": 0.016},
            # Ankle collar
            {"op": "smooth_union", "shape": "capsule", "a": [cx, 0.066, -0.012], "b": [cx, 0.038, -0.006],
             "ra": 0.042, "rb": 0.044, "blend_radius_m": 0.012},
            # Slightly wider rubber sole rim
            {"op": "smooth_union", "shape": "capsule", "a": [cx, 0.012, -0.024], "b": [cx, 0.012, 0.060],
             "ra": 0.047, "rb": 0.049, "blend_radius_m": 0.010},
            # Flat ground plane cut at y = 0.000 m
            halfspace_plane([cx, 0.000, 0.0], [0.0, -1.0, 0.0], blend_m=0.003),
        ]
        sn_graph = {
            "graph_id": f"amy_sneaker_{side.lower()}",
            "patch_size_mm": 220.0,
            "resolution": 512,
            "nodes": [
                {"id": "weave", "op": "woven_lattice", "warp_pitch_mm": 1.6, "weft_pitch_mm": 1.6, "twill_over": 2, "twill_under": 1, "crimp_amp": 0.06, "seed": 950 + sx},
                {"id": "rose_c", "op": "const_color", "color": [0.78, 0.40, 0.37]},
                {"id": "rose_lo", "op": "const_color", "color": [0.54, 0.24, 0.22]},
                {"id": "cream_c", "op": "const_color", "color": [0.98, 0.95, 0.89]},
                {"id": "sole_m", "op": "region_mask_3d", "coord_space": "world", "shape": "box",
                 "center": [cx, 0.008, 0.018], "half_extents": [0.10, 0.015, 0.14], "falloff": 0.08},
                {"id": "tongue_m", "op": "region_mask_3d", "coord_space": "world", "shape": "ellipsoid",
                 "center": [cx, 0.066, 0.028], "radii": [0.022, 0.020, 0.030], "falloff": 0.18},
            ],
            "outputs": {"base_color": "rose_c", "roughness": 0.86, "metallic": 0.0, "height_mm": 0.0},
            "material_layers": [
                {"mask": "weave.gap_mask", "base_color": "rose_lo", "roughness": 0.90, "height_delta_mm": -0.008},
                {"mask": "tongue_m", "base_color": "cream_c", "roughness": 0.84, "height_delta_mm": 0.008},
                {"mask": "sole_m", "base_color": "cream_c", "roughness": 0.68, "height_delta_mm": 0.012},
            ],
        }
        sneakers[side] = make_sdf_part(
            mcp, raw_dir, f"Amy_Sneaker_{side}", f"Amy_SneakerMat_{side}",
            min_m=[cx - 0.085, -0.025, -0.10], max_m=[cx + 0.085, 0.135, 0.135],
            cell_size_m=0.0040, prims=sn_prims, target_edge_m=0.0085,
            graph=sn_graph, resolution=512, target_triangles=2200,
        )

    return {
        "sweater": sweater_tex,
        "overalls": overalls_tex,
        "cuff_L": cuffs["L"],
        "cuff_R": cuffs["R"],
        "straps": straps_tex,
        "hardware": hardware_tex,
        "bib_flower": bib_emblem,
        "shin_patch": shin_patch_glb,
        "sneaker_L": sneakers["L"],
        "sneaker_R": sneakers["R"],
    }


def build_base_body(mcp: McpClient, raw_dir: Path):
    """Build watertight chibi toddler base body (~2.3 heads tall) with 5-finger hands, skin it (23 joints), and paint blush."""
    body_raw = str(raw_dir / "amy_body_raw.glb")
    body_clay = str(raw_dir / "amy_body_clay.glb")
    body_skin = str(raw_dir / "amy_body_skinned.glb")
    body_tex = str(raw_dir / "amy_body_tex.glb")
    for p in (body_raw, body_clay, body_skin, body_tex):
        clean(p)

    # Hand palm center & arm axis for clean 5-finger fan
    # Forearm runs [0.172, 0.325, 0.0] -> [0.214, 0.262, 0.014]
    prims = [
        # Plump chibi head: wide round cranium + soft chubby cheeks + rounded chin + button nose + cute toddler ears
        {"op": "smooth_union", "shape": "oriented_ellipsoid", "center": [0.0, 0.635, -0.005],
         "radii": [0.136, 0.130, 0.132], "axis_u": [1, 0, 0], "axis_v": [0, 0.99, 0.12], "axis_w": [0, -0.12, 0.99],
         "blend_radius_m": 0.022},
        # Plump lower cheek cushions
        {"op": "smooth_union", "shape": "sphere", "center": [0.062, 0.562, 0.060],
         "ra": 0.062, "mirror_x": True, "blend_radius_m": 0.036},
        # Soft rounded toddler chin
        {"op": "smooth_union", "shape": "sphere", "center": [0.0, 0.520, 0.048],
         "ra": 0.056, "blend_radius_m": 0.032},
        # Tiny cute rounded button nose
        {"op": "smooth_union", "shape": "sphere", "center": [0.0, 0.560, 0.138],
         "ra": 0.013, "blend_radius_m": 0.006},
        # Rounded toddler ears (slightly forward of hair ties)
        {"op": "smooth_union", "shape": "oriented_ellipsoid", "center": [0.136, 0.570, 0.004],
         "radii": [0.022, 0.026, 0.015], "axis_u": [0.96, 0, -0.28], "axis_v": [0, 1, 0], "axis_w": [0.28, 0, 0.96],
         "mirror_x": True, "blend_radius_m": 0.009},

        # Short snug neck + chubby pear-shaped torso
        {"op": "smooth_union", "shape": "capsule", "a": [0.0, 0.500, -0.008], "b": [0.0, 0.435, -0.004],
         "ra": 0.035, "rb": 0.044, "blend_radius_m": 0.012},
        {"op": "smooth_union", "shape": "capsule", "a": [0.0, 0.428, 0.002], "b": [0.0, 0.265, 0.006],
         "ra": 0.076, "rb": 0.096, "blend_radius_m": 0.028},
        {"op": "smooth_union", "shape": "capsule", "a": [0.0, 0.415, 0.0], "b": [0.105, 0.405, 0.0],
         "ra": 0.046, "rb": 0.040, "mirror_x": True, "blend_radius_m": 0.022},

        # A-pose arms + chubby palm + 5 distinct fanned stubby fingers
        {"op": "smooth_union", "shape": "capsule", "a": [0.105, 0.405, 0.0], "b": [0.172, 0.325, 0.0],
         "ra": 0.038, "rb": 0.032, "mirror_x": True, "blend_radius_m": 0.015},
        {"op": "smooth_union", "shape": "capsule", "a": [0.172, 0.325, 0.0], "b": [0.214, 0.262, 0.014],
         "ra": 0.032, "rb": 0.026, "mirror_x": True, "blend_radius_m": 0.014},
        # Palm
        {"op": "smooth_union", "shape": "oriented_ellipsoid", "center": [0.228, 0.244, 0.018],
         "radii": [0.023, 0.023, 0.016], "axis_u": [0.80, -0.60, 0], "axis_v": [0.60, 0.80, 0], "axis_w": [0, 0, 1],
         "mirror_x": True, "blend_radius_m": 0.010},
        # Thumb (forward/inward)
        {"op": "smooth_union", "shape": "capsule", "a": [0.218, 0.248, 0.026], "b": [0.212, 0.226, 0.044],
         "ra": 0.0095, "rb": 0.0075, "mirror_x": True, "blend_radius_m": 0.005},
        # Index finger
        {"op": "smooth_union", "shape": "capsule", "a": [0.228, 0.236, 0.026], "b": [0.242, 0.210, 0.036],
         "ra": 0.0090, "rb": 0.0070, "mirror_x": True, "blend_radius_m": 0.005},
        # Middle finger
        {"op": "smooth_union", "shape": "capsule", "a": [0.236, 0.236, 0.018], "b": [0.254, 0.208, 0.022],
         "ra": 0.0092, "rb": 0.0070, "mirror_x": True, "blend_radius_m": 0.005},
        # Ring finger
        {"op": "smooth_union", "shape": "capsule", "a": [0.238, 0.238, 0.008], "b": [0.256, 0.214, 0.006],
         "ra": 0.0088, "rb": 0.0068, "mirror_x": True, "blend_radius_m": 0.005},
        # Pinky finger
        {"op": "smooth_union", "shape": "capsule", "a": [0.236, 0.244, -0.002], "b": [0.252, 0.226, -0.006],
         "ra": 0.0084, "rb": 0.0064, "mirror_x": True, "blend_radius_m": 0.005},

        # Sturdy toddler legs & rounded feet
        {"op": "smooth_union", "shape": "capsule", "a": [0.056, 0.255, 0.004], "b": [0.060, 0.145, 0.006],
         "ra": 0.054, "rb": 0.044, "mirror_x": True, "blend_radius_m": 0.020},
        {"op": "smooth_union", "shape": "capsule", "a": [0.060, 0.145, 0.006], "b": [0.062, 0.055, 0.0],
         "ra": 0.042, "rb": 0.036, "mirror_x": True, "blend_radius_m": 0.014},
        {"op": "smooth_union", "shape": "capsule", "a": [0.062, 0.038, -0.008], "b": [0.062, 0.036, 0.054],
         "ra": 0.034, "rb": 0.030, "mirror_x": True, "blend_radius_m": 0.012},
    ]

    mcp.call("organic_manifold_cage_v1", {
        "out_glb_path": body_raw,
        "material_name": "Amy_BodyClay",
        "base_color_srgb": [0.97, 0.83, 0.74],
        "roughness": 0.62,
        "pack_unique_atlas": True,
        "ops": [{
            "op": "init_field_surface",
            "region": "body",
            "min_m": [-0.31, -0.02, -0.20],
            "max_m": [0.31, 0.84, 0.22],
            "cell_size_m": 0.0044,
            "field_primitives": prims,
        }],
    })
    body_clean = str(raw_dir / "amy_body_clean.glb")
    body_dec = str(raw_dir / "amy_body_dec.glb")
    for p in (body_clean, body_dec):
        clean(p)

    mcp.call("studio_refine_mesh_geometry", {
        "input_glb_path": body_raw,
        "out_glb_path": body_clean,
        "prune_small_islands_ratio": 0.05,
        "fix_winding": True,
    })
    mcp.call("asset_reduce_surface", {
        "glb_path": body_clean,
        "out_glb_path": body_dec,
        "target_triangles": 22000,
    })
    r_ref = mcp.call("studio_refine_mesh_geometry", {
        "input_glb_path": body_dec,
        "out_glb_path": body_clay,
        "fix_winding": True,
        "pack_unique_atlas": True,
        "atlas_invalid_uv_policy": "reproject",
    })
    verts = extract_body_positions(Path(body_clay))
    bmin, bmax = query_bounds(verts)
    print(f"[Amy base body] tris={r_ref['output_triangles']} boundsY=[{bmin[1]:.3f}, {bmax[1]:.3f}]", flush=True)

    # 23-joint skeleton (21 humanoid + pigtail_L/pigtail_R with tiny radius so no face weight bleed)
    joints = [
        {"name": "pelvis", "parent": -1, "head": [0, 0.255, 0.0], "tail": [0, 0.315, 0.0], "radius_m": 0.095},
        {"name": "spine", "parent_name": "pelvis", "head": [0, 0.315, 0.0], "tail": [0, 0.375, 0.0], "radius_m": 0.095},
        {"name": "chest", "parent_name": "spine", "head": [0, 0.375, 0.0], "tail": [0, 0.440, 0.0], "radius_m": 0.095},
        {"name": "neck", "parent_name": "chest", "head": [0, 0.440, -0.004], "tail": [0, 0.488, -0.006], "radius_m": 0.050},
        {"name": "head", "parent_name": "neck", "head": [0, 0.488, -0.006], "tail": [0, 0.760, 0.0], "radius_m": 0.145},
        {"name": "pigtail_L", "parent_name": "head", "head": [0.135, 0.542, -0.036], "tail": [0.220, 0.510, -0.052], "radius_m": 0.006},
        {"name": "pigtail_R", "parent_name": "head", "head": [-0.135, 0.542, -0.036], "tail": [-0.220, 0.510, -0.052], "radius_m": 0.006},

        {"name": "clavicle_L", "parent_name": "chest", "head": [0.02, 0.415, 0.0], "tail": [0.114, 0.408, 0.0], "radius_m": 0.044},
        {"name": "upperarm_L", "parent_name": "clavicle_L", "head": [0.114, 0.408, 0.0], "tail": [0.172, 0.325, 0.0], "radius_m": 0.038},
        {"name": "forearm_L", "parent_name": "upperarm_L", "head": [0.172, 0.325, 0.0], "tail": [0.214, 0.262, 0.014], "radius_m": 0.034},
        {"name": "hand_L", "parent_name": "forearm_L", "head": [0.214, 0.262, 0.014], "tail": [0.248, 0.216, 0.020], "radius_m": 0.030},

        {"name": "clavicle_R", "parent_name": "chest", "head": [-0.02, 0.415, 0.0], "tail": [-0.114, 0.408, 0.0], "radius_m": 0.044},
        {"name": "upperarm_R", "parent_name": "clavicle_R", "head": [-0.114, 0.408, 0.0], "tail": [-0.172, 0.325, 0.0], "radius_m": 0.038},
        {"name": "forearm_R", "parent_name": "upperarm_R", "head": [-0.172, 0.325, 0.0], "tail": [-0.214, 0.262, 0.014], "radius_m": 0.034},
        {"name": "hand_R", "parent_name": "forearm_R", "head": [-0.214, 0.262, 0.014], "tail": [-0.248, 0.216, 0.020], "radius_m": 0.030},

        {"name": "thigh_L", "parent_name": "pelvis", "head": [0.056, 0.255, 0.004], "tail": [0.060, 0.145, 0.006], "radius_m": 0.058},
        {"name": "calf_L", "parent_name": "thigh_L", "head": [0.060, 0.145, 0.006], "tail": [0.062, 0.055, 0.0], "radius_m": 0.046},
        {"name": "foot_L", "parent_name": "calf_L", "head": [0.062, 0.042, -0.006], "tail": [0.062, 0.034, 0.046], "radius_m": 0.042},
        {"name": "toe_L", "parent_name": "foot_L", "head": [0.062, 0.034, 0.046], "tail": [0.062, 0.032, 0.072], "radius_m": 0.032},

        {"name": "thigh_R", "parent_name": "pelvis", "head": [-0.056, 0.255, 0.004], "tail": [-0.060, 0.145, 0.006], "radius_m": 0.058},
        {"name": "calf_R", "parent_name": "thigh_R", "head": [-0.060, 0.145, 0.006], "tail": [-0.062, 0.055, 0.0], "radius_m": 0.046},
        {"name": "foot_R", "parent_name": "calf_R", "head": [-0.062, 0.042, -0.006], "tail": [-0.062, 0.034, 0.046], "radius_m": 0.042},
        {"name": "toe_R", "parent_name": "foot_R", "head": [-0.062, 0.034, 0.046], "tail": [-0.062, 0.032, 0.072], "radius_m": 0.032},
    ]

    animations = [
        {
            "name": "happy_wave",
            "channels": [
                {"joint_name": "spine", "times_s": [0.0, 0.6, 1.2], "euler_xyz_deg": [[0, 0, 0], [-4, 6, -4], [0, 0, 0]]},
                {"joint_name": "neck", "times_s": [0.0, 0.6, 1.2], "euler_xyz_deg": [[0, 0, 0], [-4, 8, -4], [0, 0, 0]]},
                {"joint_name": "head", "times_s": [0.0, 0.6, 1.2], "euler_xyz_deg": [[0, 0, 0], [-3, 10, -5], [0, 0, 0]]},
                {"joint_name": "pigtail_L", "times_s": [0.0, 0.6, 1.2], "euler_xyz_deg": [[0, 0, 0], [-4, 0, -6], [0, 0, 0]]},
                {"joint_name": "pigtail_R", "times_s": [0.0, 0.6, 1.2], "euler_xyz_deg": [[0, 0, 0], [-4, 0, -8], [0, 0, 0]]},
                {"joint_name": "clavicle_L", "times_s": [0.0, 0.6, 1.2], "euler_xyz_deg": [[0, 0, 0], [0, 0, 12], [0, 0, 0]]},
                {"joint_name": "upperarm_L", "times_s": [0.0, 0.6, 1.2], "euler_xyz_deg": [[0, 0, 0], [-16, 10, 66], [0, 0, 0]]},
                {"joint_name": "forearm_L", "times_s": [0.0, 0.6, 1.2], "euler_xyz_deg": [[0, 0, 0], [-10, 0, 32], [0, 0, 0]]},
                {"joint_name": "hand_L", "times_s": [0.0, 0.3, 0.6, 0.9, 1.2], "euler_xyz_deg": [[0, 0, 0], [0, 0, 14], [0, 0, -10], [0, 0, 14], [0, 0, 0]]},
                {"joint_name": "upperarm_R", "times_s": [0.0, 0.6, 1.2], "euler_xyz_deg": [[0, 0, 0], [6, 0, -14], [0, 0, 0]]},
                {"joint_name": "thigh_L", "times_s": [0.0, 0.6, 1.2], "euler_xyz_deg": [[0, 0, 0], [-28, 0, 6], [0, 0, 0]]},
                {"joint_name": "calf_L", "times_s": [0.0, 0.6, 1.2], "euler_xyz_deg": [[0, 0, 0], [44, 0, 0], [0, 0, 0]]},
                {"joint_name": "foot_L", "times_s": [0.0, 0.6, 1.2], "euler_xyz_deg": [[0, 0, 0], [12, 0, 0], [0, 0, 0]]},
            ],
        },
        {
            "name": "idle_breathe",
            "channels": [
                {"joint_name": "chest", "times_s": [0.0, 1.0, 2.0], "euler_xyz_deg": [[0, 0, 0], [-3, 0, 0], [0, 0, 0]]},
                {"joint_name": "head", "times_s": [0.0, 1.0, 2.0], "euler_xyz_deg": [[0, 0, 0], [2, 5, 3], [0, 0, 0]]},
                {"joint_name": "pigtail_L", "times_s": [0.0, 1.0, 2.0], "euler_xyz_deg": [[0, 0, 0], [0, 0, 6], [0, 0, 0]]},
                {"joint_name": "pigtail_R", "times_s": [0.0, 1.0, 2.0], "euler_xyz_deg": [[0, 0, 0], [0, 0, -6], [0, 0, 0]]},
            ],
        },
    ]

    mcp.call("studio_geodesic_skin_glb_v1", {
        "input_glb_path": body_clay,
        "out_glb_path": body_skin,
        "joints": joints,
        "smooth_iters": 3,
        "falloff": 3.0,
        "animations": animations,
    })

    # Soft silky peach-cream skin + rosy cheek blush + nose warmth (applied AFTER skinning so skins/animations remain intact)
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
    bind_v3(mcp, body_skin, body_tex, skin_graph, resolution=1024)
    return body_clay, body_tex, verts


def render_4panel_sheet(mcp: McpClient, glb_path: Path, out_png: Path, frames_spec: list[tuple[str, list[float], list[float], float]], panel_size: int = 448):
    out_png.parent.mkdir(parents=True, exist_ok=True)
    frames = []
    for tag, eye, aim, fov in frames_spec:
        fp = out_png.parent / f"_tmp_panel_{tag}.png"
        clean(str(fp))
        frames.append({"eye": eye, "aim": aim, "fov_deg": fov, "out_png_path": str(fp)})
    mcp.call("asset_render_turntable_v1", {
        "glb_path": str(glb_path),
        "out_png_path": str(out_png),
        "camera_mode": "studio_pbr_hdri",
        "lighting_preset": "studio_warm",
        "panel_size": panel_size,
        "ssaa": 2,
        "camera_frames": frames,
        "contact_ground_plane": True,
        "draw_metric_scale_grid": True,
    })
    imgs = [Image.open(fr["out_png_path"]).convert("RGBA") for fr in frames]
    stitched = Image.new("RGBA", (sum(im.width for im in imgs), max(im.height for im in imgs)))
    x = 0
    for im, fr in zip(imgs, frames):
        stitched.paste(im, (x, 0))
        x += im.width
        im.close()
        clean(fr["out_png_path"])
    stitched.save(out_png)


def unify_single_skin_and_animations(glb_path: Path):
    """Collapse duplicated per-component skins/animations into one shared 23-joint skin and 2 animation clips."""
    doc, bin_chunk = read_glb_json_bin(glb_path)
    nodes = doc.get("nodes", [])
    skins = doc.get("skins", [])
    anims = doc.get("animations", [])
    if not skins:
        return
    if len(skins) == 1 and len(anims) <= 2:
        for nd in nodes:
            if "mesh" in nd:
                nd["skin"] = 0
        return

    skin0 = skins[0]
    joint_indices = list(skin0.get("joints", []))
    root_joint = skin0.get("skeleton", joint_indices[0] if joint_indices else 0)
    mesh_indices = [i for i, nd in enumerate(nodes) if "mesh" in nd]

    keep_old = []
    seen = set()
    for idx in joint_indices + mesh_indices:
        if idx not in seen:
            seen.add(idx)
            keep_old.append(idx)
    remap = {old: new for new, old in enumerate(keep_old)}

    new_nodes = []
    for old_idx in keep_old:
        nd = dict(nodes[old_idx])
        if "children" in nd:
            nd["children"] = [remap[c] for c in nd["children"] if c in remap]
            if not nd["children"]:
                del nd["children"]
        if "mesh" in nd:
            nd["skin"] = 0
        new_nodes.append(nd)

    new_skin0 = dict(skin0)
    new_skin0["joints"] = [remap[j] for j in joint_indices]
    if root_joint in remap:
        new_skin0["skeleton"] = remap[root_joint]

    # Keep first unique occurrence of each animation clip (happy_wave, idle_breathe) targeting skin0 joints
    new_anims = []
    seen_anim_names = set()
    for anim in anims:
        aname = anim.get("name", f"anim_{len(new_anims)}")
        if aname in seen_anim_names:
            continue
        new_chans = []
        for ch in anim.get("channels", []):
            tgt = dict(ch.get("target", {}))
            old_t = tgt.get("node")
            if old_t in remap:
                tgt["node"] = remap[old_t]
                nch = dict(ch)
                nch["target"] = tgt
                new_chans.append(nch)
        if new_chans:
            na = dict(anim)
            na["channels"] = new_chans
            new_anims.append(na)
            seen_anim_names.add(aname)

    doc["nodes"] = new_nodes
    doc["skins"] = [new_skin0]
    doc["animations"] = new_anims
    if doc.get("scenes"):
        doc["scenes"][0]["nodes"] = ([remap[root_joint]] if root_joint in remap else []) + [remap[m] for m in mesh_indices]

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
    print(f"[UnifySkin] compacted {len(skins)} skins -> 1 shared skin ({len(new_skin0['joints'])} joints), {len(anims)} -> {len(new_anims)} anims, {len(nodes)} -> {len(new_nodes)} nodes", flush=True)


def sanitize_garment_weights(glb_path: Path):
    """Strip spurious arm/head/pigtail weights across all JOINTS_k/WEIGHTS_k sets and renormalize to 1.0."""
    doc, bin_chunk = read_glb_json_bin(glb_path)
    nodes = doc.get("nodes", [])
    skins = doc.get("skins", [])
    if not skins:
        return
    disallow_by_node = {
        "Amy_SageOveralls": {"clavicle_L", "upperarm_L", "forearm_L", "hand_L", "clavicle_R", "upperarm_R", "forearm_R", "hand_R", "neck", "head", "pigtail_L", "pigtail_R"},
        "Amy_OverallStraps": {"upperarm_L", "forearm_L", "hand_L", "upperarm_R", "forearm_R", "hand_R", "head", "pigtail_L", "pigtail_R"},
        "Amy_PantCuff_L": {"clavicle_L", "upperarm_L", "forearm_L", "hand_L", "clavicle_R", "upperarm_R", "forearm_R", "hand_R", "neck", "head", "pigtail_L", "pigtail_R"},
        "Amy_PantCuff_R": {"clavicle_L", "upperarm_L", "forearm_L", "hand_L", "clavicle_R", "upperarm_R", "forearm_R", "hand_R", "neck", "head", "pigtail_L", "pigtail_R"},
        "Amy_Sneaker_L": {"clavicle_L", "upperarm_L", "forearm_L", "hand_L", "clavicle_R", "upperarm_R", "forearm_R", "hand_R", "neck", "head", "pigtail_L", "pigtail_R"},
        "Amy_Sneaker_R": {"clavicle_L", "upperarm_L", "forearm_L", "hand_L", "clavicle_R", "upperarm_R", "forearm_R", "hand_R", "neck", "head", "pigtail_L", "pigtail_R"},
        "Amy_PinkSweater": {"head", "pigtail_L", "pigtail_R"},
        "Amy_BodyClay": {"upperarm_L", "forearm_L", "hand_L", "upperarm_R", "forearm_R", "hand_R"},
    }
    bpad = bytearray(bin_chunk)
    changed = 0
    for nd in nodes:
        nm = nd.get("name", "")
        if "mesh" not in nd:
            continue
        matched_key = next((k for k in disallow_by_node if nm == k or nm.startswith(k + "_")), None)
        if matched_key is None:
            continue
        sk_idx = nd.get("skin", 0)
        if sk_idx < 0 or sk_idx >= len(skins):
            continue
        jnames = [nodes[jni].get("name", "") for jni in skins[sk_idx].get("joints", [])]
        jidx_map = {n: i for i, n in enumerate(jnames)}
        disallowed = {jidx_map[k] for k in disallow_by_node[matched_key] if k in jidx_map}
        fallback_idx = jidx_map.get("chest", 0)

        prim = doc["meshes"][nd["mesh"]]["primitives"][0]
        attrs = prim.get("attributes", {})
        sets = []
        s_idx = 0
        while f"JOINTS_{s_idx}" in attrs and f"WEIGHTS_{s_idx}" in attrs:
            j_acc = doc["accessors"][attrs[f"JOINTS_{s_idx}"]]
            w_acc = doc["accessors"][attrs[f"WEIGHTS_{s_idx}"]]
            j_bv = doc["bufferViews"][j_acc["bufferView"]]
            w_bv = doc["bufferViews"][w_acc["bufferView"]]
            sets.append((
                j_bv.get("byteOffset", 0) + j_acc.get("byteOffset", 0),
                j_bv.get("byteStride", 0) or 8,
                w_bv.get("byteOffset", 0) + w_acc.get("byteOffset", 0),
                w_bv.get("byteStride", 0) or 16,
                w_acc["count"],
            ))
            s_idx += 1
        if not sets:
            continue
        vcount = sets[0][4]
        pos_arr = None
        if nm == "Amy_BodyClay" and "POSITION" in attrs:
            pos_arr = read_accessor(doc, bpad, attrs["POSITION"])
        for vi in range(vcount):
            if pos_arr is not None:
                vx, vy, _ = pos_arr[vi]
                if not (abs(vx) < 0.096 and vy < 0.39):
                    continue
                node_disallowed = {jidx_map[k] for k in ("upperarm_L", "forearm_L", "hand_L", "upperarm_R", "forearm_R", "hand_R") if k in jidx_map}
            else:
                node_disallowed = disallowed
            all_js = []
            all_ws = []
            touched = False
            for j_off, j_st, w_off, w_st, _ in sets:
                js = list(struct.unpack_from("<4H", bpad, j_off + vi * j_st))
                ws = list(struct.unpack_from("<4f", bpad, w_off + vi * w_st))
                for k in range(4):
                    if js[k] in node_disallowed and ws[k] > 0.0:
                        ws[k] = 0.0
                        touched = True
                all_js.append(js)
                all_ws.append(ws)
            if not touched:
                continue
            total_w = sum(sum(ws) for ws in all_ws)
            if total_w > 1e-6:
                for ws in all_ws:
                    for k in range(4):
                        ws[k] /= total_w
            else:
                for si_k in range(len(sets)):
                    all_js[si_k] = [fallback_idx if si_k == 0 else 0, 0, 0, 0]
                    all_ws[si_k] = [1.0 if si_k == 0 else 0.0, 0.0, 0.0, 0.0]
                for si_k, (j_off, j_st, w_off, w_st, _) in enumerate(sets):
                    struct.pack_into("<4H", bpad, j_off + vi * j_st, *all_js[si_k])
            for si_k, (j_off, j_st, w_off, w_st, _) in enumerate(sets):
                struct.pack_into("<4f", bpad, w_off + vi * w_st, *all_ws[si_k])
            changed += 1
    if changed > 0:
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
    print(f"[Sanitize] adjusted {changed} garment vertex weights across all weight sets", flush=True)


def _hex_rgb(h: str) -> np.ndarray:
    h = h.lstrip("#")
    return np.array([int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)], dtype=np.float32) / 255.0


def _smoothstep(e0: float, e1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - e0) / (e1 - e0 + 1e-8), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _lerp_rgb(c0: np.ndarray, c1: np.ndarray, t: np.ndarray) -> np.ndarray:
    t_ex = np.clip(t, 0.0, 1.0)[..., None]
    return c0 * (1.0 - t_ex) + c1 * t_ex


def _hash3_int(ix: np.ndarray, iy: np.ndarray, iz: np.ndarray, seed: int) -> np.ndarray:
    h = (ix.astype(np.int64) * 374761393 + iy.astype(np.int64) * 668265263 +
         iz.astype(np.int64) * 2147483647 + np.int64(seed) * 1274126177)
    h = (h ^ (h >> 13)) * 1274126177
    h = h ^ (h >> 16)
    return (h & 0xFFFFFF).astype(np.float32) / 16777215.0


def _noise3d(pos: np.ndarray, freq: float, seed: int = 0) -> np.ndarray:
    p = pos * freq
    i0 = np.floor(p).astype(np.int64)
    f = p - i0.astype(np.float32)
    f = f * f * (3.0 - 2.0 * f)
    ix, iy, iz = i0[..., 0], i0[..., 1], i0[..., 2]
    fx, fy, fz = f[..., 0], f[..., 1], f[..., 2]
    c000 = _hash3_int(ix, iy, iz, seed)
    c100 = _hash3_int(ix + 1, iy, iz, seed)
    c010 = _hash3_int(ix, iy + 1, iz, seed)
    c110 = _hash3_int(ix + 1, iy + 1, iz, seed)
    c001 = _hash3_int(ix, iy, iz + 1, seed)
    c101 = _hash3_int(ix + 1, iy, iz + 1, seed)
    c011 = _hash3_int(ix, iy + 1, iz + 1, seed)
    c111 = _hash3_int(ix + 1, iy + 1, iz + 1, seed)
    c00 = c000 * (1.0 - fx) + c100 * fx
    c10 = c010 * (1.0 - fx) + c110 * fx
    c01 = c001 * (1.0 - fx) + c101 * fx
    c11 = c011 * (1.0 - fx) + c111 * fx
    c0 = c00 * (1.0 - fy) + c10 * fy
    c1 = c01 * (1.0 - fy) + c11 * fy
    return c0 * (1.0 - fz) + c1 * fz


def _fbm3d(pos: np.ndarray, base_freq: float, octaves: int = 3, seed: int = 0) -> np.ndarray:
    acc = np.zeros(pos.shape[:-1], dtype=np.float32)
    amp = 0.5
    norm = 0.0
    freq = base_freq
    for oi in range(octaves):
        acc += amp * _noise3d(pos, freq, seed + oi * 97)
        norm += amp
        amp *= 0.5
        freq *= 2.03
    return acc / max(norm, 1e-6)


def _dilate_field(arr: np.ndarray, mask: np.ndarray, iters: int = 10) -> np.ndarray:
    """Propagate valid texel values into uncovered gutter texels so mipmaps never bleed dark seams."""
    out = arr.copy()
    valid = mask.copy()
    is_2d = (out.ndim == 2)
    if is_2d:
        out = out[..., None]
    H, W, C = out.shape
    for _ in range(iters):
        if valid.all():
            break
        acc = np.zeros_like(out)
        wsum = np.zeros((H, W, 1), dtype=np.float32)
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            ys_dst = slice(max(0, dy), H + min(0, dy))
            ys_src = slice(max(0, -dy), H + min(0, -dy))
            xs_dst = slice(max(0, dx), W + min(0, dx))
            xs_src = slice(max(0, -dx), W + min(0, -dx))
            v_nb = valid[ys_src, xs_src, None].astype(np.float32)
            acc[ys_dst, xs_dst] += out[ys_src, xs_src] * v_nb
            wsum[ys_dst, xs_dst] += v_nb
        fill = (~valid) & (wsum[..., 0] > 0.0)
        if not fill.any():
            break
        out[fill] = acc[fill] / wsum[fill]
        valid = valid | fill
    return out[..., 0] if is_2d else out


def _read_doc_image_arr(doc: dict, bin_chunk: bytes, tex_idx: int | None) -> np.ndarray | None:
    if tex_idx is None or tex_idx < 0 or tex_idx >= len(doc.get("textures", [])):
        return None
    src = doc["textures"][tex_idx].get("source")
    if src is None or src < 0 or src >= len(doc.get("images", [])):
        return None
    bv_idx = doc["images"][src].get("bufferView")
    if bv_idx is None:
        return None
    bv = doc["bufferViews"][bv_idx]
    raw = bin_chunk[bv.get("byteOffset", 0):bv.get("byteOffset", 0) + bv["byteLength"]]
    return np.array(Image.open(io.BytesIO(raw)).convert("RGBA"), dtype=np.uint8)


def _rasterize_material_world_maps(prim_entries: list, H: int, W: int):
    """Rasterize world POSITION and NORMAL into UV space (glTF top-left origin py = v*(H-1))."""
    pos_map = np.zeros((H, W, 3), dtype=np.float32)
    nrm_map = np.zeros((H, W, 3), dtype=np.float32)
    cov_map = np.zeros((H, W), dtype=bool)
    for pos, nrm, uv, tris in prim_entries:
        ux = np.clip(uv[:, 0], 0.0, 1.0) * (W - 1)
        vy = np.clip(uv[:, 1], 0.0, 1.0) * (H - 1)
        tx = ux[tris]
        ty = vy[tris]
        x0s = np.maximum(0, np.floor(tx.min(axis=1)).astype(np.int32))
        x1s = np.minimum(W - 1, np.ceil(tx.max(axis=1)).astype(np.int32))
        y0s = np.maximum(0, np.floor(ty.min(axis=1)).astype(np.int32))
        y1s = np.minimum(H - 1, np.ceil(ty.max(axis=1)).astype(np.int32))
        for ti in range(len(tris)):
            i0, i1, i2 = int(tris[ti, 0]), int(tris[ti, 1]), int(tris[ti, 2])
            ax, bx, cx = float(ux[i0]), float(ux[i1]), float(ux[i2])
            ay, by, cy = float(vy[i0]), float(vy[i1]), float(vy[i2])
            denom = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
            if abs(denom) < 1e-8:
                continue
            inv_d = 1.0 / denom
            x0, x1, y0, y1 = int(x0s[ti]), int(x1s[ti]), int(y0s[ti]), int(y1s[ti])
            xs = np.arange(x0, x1 + 1, dtype=np.float32)[None, :]
            ys = np.arange(y0, y1 + 1, dtype=np.float32)[:, None]
            l0 = ((by - cy) * (xs - cx) + (cx - bx) * (ys - cy)) * inv_d
            l1 = ((cy - ay) * (xs - cx) + (ax - cx) * (ys - cy)) * inv_d
            l2 = 1.0 - l0 - l1
            inside = (l0 >= -0.02) & (l1 >= -0.02) & (l2 >= -0.02)
            if not inside.any():
                continue
            iy, ix = np.where(inside)
            wy = iy + y0
            wx = ix + x0
            w0, w1, w2 = l0[iy, ix, None], l1[iy, ix, None], l2[iy, ix, None]
            pos_map[wy, wx] = pos[i0] * w0 + pos[i1] * w1 + pos[i2] * w2
            nrm_map[wy, wx] = nrm[i0] * w0 + nrm[i1] * w1 + nrm[i2] * w2
            cov_map[wy, wx] = True

    if cov_map.any():
        pos_map = _dilate_field(pos_map, cov_map, iters=12)
        nrm_map = _dilate_field(nrm_map, cov_map, iters=12)
        nlen = np.linalg.norm(nrm_map, axis=-1, keepdims=True)
        good = nlen[..., 0] > 1e-5
        nrm_map[good] /= nlen[good]
        nrm_map[~good] = np.array([0.0, 1.0, 0.0], dtype=np.float32)
    else:
        nrm_map[..., 1] = 1.0
    return pos_map, nrm_map, cov_map


def _bake_stylized_shading(lit_rgb: np.ndarray, crev_rgb: np.ndarray, sun_rgb: np.ndarray,
                           ao: np.ndarray, nrm: np.ndarray, brush: np.ndarray,
                           sun_strength: float = 0.24, crev_strength: float = 0.72) -> np.ndarray:
    """Apply warm hue-shifted sunlit highlights & warm crevice/underside shading (no grey mud)."""
    up = np.clip(nrm[..., 1] * 0.65 + nrm[..., 2] * 0.25 + 0.15, 0.0, 1.0)
    up = np.clip(up + (brush - 0.5) * 0.16, 0.0, 1.0)
    # Sunlight lift on upward/front-facing planes
    col = _lerp_rgb(lit_rgb, sun_rgb, up * sun_strength)
    # Crevice + downward warm shadow shift
    underside = np.clip(-nrm[..., 1] * 0.55 - nrm[..., 2] * 0.20, 0.0, 1.0)
    crev = np.clip((1.0 - ao) * 1.65 + underside * 0.42, 0.0, 1.0)
    col = _lerp_rgb(col, crev_rgb, crev * crev_strength)
    return np.clip(col, 0.0, 1.0)


def _paint_dashed_stitch(col: np.ndarray, dist: np.ndarray, coord: np.ndarray,
                         half_w: float, period: float, stitch_col: np.ndarray,
                         shadow_col: np.ndarray | None = None, opacity: float = 0.92) -> np.ndarray:
    dash = 0.5 + 0.5 * np.sin(coord * (2.0 * math.pi / max(period, 1e-5)))
    dash_mask = _smoothstep(0.08, 0.42, dash)
    line = np.exp(-((dist / max(half_w, 1e-5)) ** 2))
    if shadow_col is not None:
        sh = np.exp(-(((dist - half_w * 0.9) / max(half_w * 1.4, 1e-5)) ** 2)) * 0.30 * dash_mask
        col = _lerp_rgb(col, shadow_col, sh)
    return _lerp_rgb(col, stitch_col, line * dash_mask * opacity)


def _soften_normal_arr(old_norm: np.ndarray | None, H: int, W: int, keep_strength: float = 0.24) -> np.ndarray:
    if old_norm is None or old_norm.shape[:2] != (H, W):
        arr = np.zeros((H, W, 3), dtype=np.float32)
        arr[..., 0] = 0.5
        arr[..., 1] = 0.5
        arr[..., 2] = 1.0
        return arr
    n = old_norm[..., :3].astype(np.float32) / 255.0 * 2.0 - 1.0
    n[..., 0] *= keep_strength
    n[..., 1] *= keep_strength
    n[..., 2] = np.maximum(0.35, n[..., 2])
    n /= np.linalg.norm(n, axis=-1, keepdims=True) + 1e-6
    return np.clip(n * 0.5 + 0.5, 0.0, 1.0)


def _encode_png(rgb_or_rgba: np.ndarray, mode: str = "RGB") -> bytes:
    arr = np.clip(np.round(rgb_or_rgba * 255.0), 0, 255).astype(np.uint8)
    buf = io.BytesIO()
    Image.fromarray(arr, mode=mode).save(buf, format="PNG", optimize=False)
    return buf.getvalue()


def apply_painterly_meadow_textures(glb_path: Path):
    """Repaint all 27 materials in world-mapped cozy sunlit-meadow painterly style while keeping geometry/rig/anims intact."""
    t0 = time.perf_counter()
    doc, bin_chunk = read_glb_json_bin(glb_path)

    # 1. Decode old material images BEFORE repacking non-image bufferViews
    mat_old_imgs = {}
    for mi, mat in enumerate(doc.get("materials", [])):
        pbr = mat.get("pbrMetallicRoughness", {})
        mat_old_imgs[mi] = {
            "base": _read_doc_image_arr(doc, bin_chunk, pbr.get("baseColorTexture", {}).get("index")),
            "norm": _read_doc_image_arr(doc, bin_chunk, mat.get("normalTexture", {}).get("index")),
            "occ": _read_doc_image_arr(doc, bin_chunk, mat.get("occlusionTexture", {}).get("index")),
            "em": _read_doc_image_arr(doc, bin_chunk, mat.get("emissiveTexture", {}).get("index")),
        }

    # 2. Collect mesh primitives per material index (local node transforms are identity)
    mat_prims: dict[int, list] = {}
    for nd in doc.get("nodes", []):
        if "mesh" not in nd:
            continue
        mesh = doc["meshes"][nd["mesh"]]
        for prim in mesh.get("primitives", []):
            mi = prim.get("material")
            attrs = prim.get("attributes", {})
            if mi is None or "POSITION" not in attrs or "TEXCOORD_0" not in attrs:
                continue
            pos = np.array(read_accessor(doc, bin_chunk, attrs["POSITION"]), dtype=np.float32)
            if "NORMAL" in attrs:
                nrm = np.array(read_accessor(doc, bin_chunk, attrs["NORMAL"]), dtype=np.float32)
            else:
                nrm = np.tile(np.array([[0.0, 1.0, 0.0]], dtype=np.float32), (len(pos), 1))
            uv = np.array(read_accessor(doc, bin_chunk, attrs["TEXCOORD_0"]), dtype=np.float32)
            if "indices" in prim:
                idx = np.array(read_accessor(doc, bin_chunk, prim["indices"]), dtype=np.int32).reshape(-1, 3)
            else:
                idx = np.arange(len(pos), dtype=np.int32).reshape(-1, 3)
            mat_prims.setdefault(mi, []).append((pos, nrm, uv, idx))

    # 3. Repack all non-image bufferViews cleanly into new_bin
    old_img_bvs = {img["bufferView"] for img in doc.get("images", []) if "bufferView" in img}
    new_bin = bytearray()
    for bvi, bv in enumerate(doc.get("bufferViews", [])):
        if bvi in old_img_bvs:
            continue
        while len(new_bin) % 4 != 0:
            new_bin.append(0)
        old_off = bv.get("byteOffset", 0)
        blen = bv["byteLength"]
        new_off = len(new_bin)
        new_bin.extend(bin_chunk[old_off:old_off + blen])
        bv["byteOffset"] = new_off

    # Keep only non-image bufferViews
    bv_remap = {}
    kept_bvs = []
    for bvi, bv in enumerate(doc.get("bufferViews", [])):
        if bvi not in old_img_bvs:
            bv_remap[bvi] = len(kept_bvs)
            kept_bvs.append(bv)
    for acc in doc.get("accessors", []):
        if "bufferView" in acc:
            acc["bufferView"] = bv_remap[acc["bufferView"]]
    doc["bufferViews"] = kept_bvs

    new_images = []
    new_textures = []
    tex_sampler = doc["textures"][0].get("sampler", 0) if doc.get("textures") else 0
    if not doc.get("samplers"):
        doc["samplers"] = [{"magFilter": 9729, "minFilter": 9987, "wrapS": 10497, "wrapT": 10497}]

    def add_png_texture(png_bytes: bytes, name: str) -> int:
        while len(new_bin) % 4 != 0:
            new_bin.append(0)
        off = len(new_bin)
        new_bin.extend(png_bytes)
        bv_idx = len(doc["bufferViews"])
        doc["bufferViews"].append({"buffer": 0, "byteOffset": off, "byteLength": len(png_bytes)})
        img_idx = len(new_images)
        new_images.append({"bufferView": bv_idx, "mimeType": "image/png", "name": name})
        tex_idx = len(new_textures)
        new_textures.append({"sampler": tex_sampler, "source": img_idx})
        return tex_idx

    # 4. Generate bespoke cozy meadow painterly PBR textures for each material [0..N-1]
    for mi, mat in enumerate(doc.get("materials", [])):
        mname = mat.get("name", f"mat_{mi}")
        old = mat_old_imgs[mi]
        ref_arr = old["base"] if old["base"] is not None else old["occ"]
        H, W = (ref_arr.shape[0], ref_arr.shape[1]) if ref_arr is not None else (512, 512)

        pos, nrm, cov = _rasterize_material_world_maps(mat_prims.get(mi, []), H, W)
        x, y, z = pos[..., 0], pos[..., 1], pos[..., 2]

        if old["occ"] is not None and old["occ"].shape[:2] == (H, W):
            raw_ao = old["occ"][..., 0].astype(np.float32) / 255.0
        else:
            raw_ao = np.ones((H, W), dtype=np.float32)
        raw_ao = _dilate_field(raw_ao, cov, iters=8) if cov.any() else raw_ao

        # Soft painterly gouache noise in world space (seam-free across UVs)
        brush_broad = _fbm3d(pos, base_freq=22.0, octaves=3, seed=100 + mi * 7)
        brush_fine = _fbm3d(pos, base_freq=95.0, octaves=2, seed=500 + mi * 11)
        brush = 0.65 * brush_broad + 0.35 * brush_fine

        # Default material outputs
        rough_val = 0.85
        metal_val = 0.0
        ao_floor = 0.82
        norm_keep = 0.22
        em_png = None

        if mname == "amy_chibi_skin":
            col = _bake_stylized_shading(
                _hex_rgb("F8CCA4"), _hex_rgb("E8A484"), _hex_rgb("FFE4C8"),
                raw_ao, nrm, brush, sun_strength=0.28, crev_strength=0.45,
            )
            # Subtle cheek blush (+-0.070, 0.548, 0.106) & soft diagonal painted blush marks
            d_cheek = np.sqrt(((np.abs(x) - 0.071) / 0.042) ** 2 + ((y - 0.548) / 0.025) ** 2 + ((z - 0.106) / 0.038) ** 2)
            cheek_m = (1.0 - _smoothstep(0.18, 1.05, d_cheek)) * _smoothstep(0.055, 0.095, z)
            col = _lerp_rgb(col, _hex_rgb("F47A72"), cheek_m * 0.68)
            for k in (-1, 0, 1):
                cx_mark = 0.071 + k * 0.0085
                d_mark = np.sqrt(((np.abs(x) - cx_mark) / 0.0018) ** 2 + ((y - (0.548 + (np.abs(x) - cx_mark) * 0.9)) / 0.0060) ** 2)
                mark_m = np.exp(-(d_mark ** 2)) * _smoothstep(0.095, 0.120, z)
                col = _lerp_rgb(col, _hex_rgb("EC5C57"), mark_m * 0.34)
            # Rosy nose tip, ears, and toddler fingertips
            d_nose = np.sqrt((x / 0.017) ** 2 + ((y - 0.560) / 0.015) ** 2 + ((z - 0.140) / 0.018) ** 2)
            col = _lerp_rgb(col, _hex_rgb("F4947A"), (1.0 - _smoothstep(0.20, 1.0, d_nose)) * 0.46)
            d_ear = np.sqrt(((np.abs(x) - 0.136) / 0.025) ** 2 + ((y - 0.570) / 0.026) ** 2 + ((z - 0.004) / 0.020) ** 2)
            col = _lerp_rgb(col, _hex_rgb("ED927A"), (1.0 - _smoothstep(0.25, 1.0, d_ear)) * 0.34)
            finger_m = _smoothstep(0.220, 0.246, np.abs(x)) * _smoothstep(0.255, 0.215, y)
            col = _lerp_rgb(col, _hex_rgb("F09B84"), finger_m * 0.24)
            rough_val = 0.84
            ao_floor = 0.88
            norm_keep = 0.12

        elif mname.startswith("amy_hair_"):
            col = _bake_stylized_shading(
                _hex_rgb("8D4F2B"), _hex_rgb("542915"), _hex_rgb("BF7A44"),
                raw_ao, nrm, brush, sun_strength=0.30, crev_strength=0.66,
            )
            # Soft directional painterly brushwork around crown / pigtail roots
            if mname == "amy_hair_0":
                dx_c = x
                dz_c = z + 0.015
                theta = np.arctan2(dx_c, dz_c)
                strand = 0.5 + 0.5 * np.sin(theta * 28.0 + _fbm3d(pos, 16.0, 2, 811) * 5.2 + y * 22.0)
                col = _lerp_rgb(col, _hex_rgb("A35E34"), strand * 0.16)
                col = _lerp_rgb(col, _hex_rgb("5F3019"), (1.0 - strand) * 0.12)
                # Cozy painted sunlit crown/bang halo highlight band
                halo_y = np.exp(-(((y - 0.685) / 0.034) ** 2))
                halo_top = _smoothstep(-0.15, 0.55, nrm[..., 1])
                halo = halo_y * halo_top * (0.55 + 0.45 * strand)
                col = _lerp_rgb(col, _hex_rgb("D9985A"), halo * 0.36)
            else:
                sx = 1.0 if mname == "amy_hair_1" else -1.0
                ang = np.arctan2(y - 0.525, z + 0.048)
                strand = 0.5 + 0.5 * np.sin(ang * 16.0 + _fbm3d(pos, 24.0, 2, 819) * 4.4 + sx * x * 36.0)
                col = _lerp_rgb(col, _hex_rgb("A56137"), strand * 0.16)
                halo = np.exp(-(((y - 0.552) / 0.028) ** 2)) * _smoothstep(-0.1, 0.6, nrm[..., 1]) * (0.55 + 0.45 * strand)
                col = _lerp_rgb(col, _hex_rgb("D9985A"), halo * 0.34)
            rough_val = 0.78
            ao_floor = 0.80
            norm_keep = 0.22

        elif mname in ("amy_eye_l", "amy_eye_r"):
            sx = 1.0 if mname == "amy_eye_l" else -1.0
            cx = sx * 0.056
            iris_cx = cx - sx * 0.0015
            eye_y = 0.586
            # Warm ivory sclera + soft top lid shadow
            dx_i = (x - iris_cx) / 0.0228
            dy_i = (y - (eye_y - 0.001)) / 0.0268
            r_iris = np.sqrt(dx_i * dx_i + dy_i * dy_i)
            lid_sh = _smoothstep(eye_y + 0.004, eye_y + 0.026, y)
            col = _lerp_rgb(_hex_rgb("FFF9F2"), _hex_rgb("EBD7CE"), lid_sh * 0.55)
            # Outer espresso limbal ring -> warm chestnut iris -> honey-amber lower crescent -> pupil
            iris_mask = (1.0 - _smoothstep(0.92, 1.04, r_iris)) * _smoothstep(0.0, 0.02, z - 0.095)
            iris_grad = _lerp_rgb(_hex_rgb("2D140A"), _hex_rgb("6D3617"), _smoothstep(0.98, 0.72, r_iris))
            amber_w = (1.0 - _smoothstep(0.38, 0.88, np.sqrt(((x - iris_cx) / 0.017) ** 2 + ((y - (eye_y - 0.011)) / 0.013) ** 2)))
            iris_grad = _lerp_rgb(iris_grad, _hex_rgb("D99038"), amber_w * 0.85)
            col = _lerp_rgb(col, iris_grad, iris_mask)
            r_pupil = np.sqrt(((x - iris_cx) / 0.0114) ** 2 + ((y - eye_y) / 0.0136) ** 2)
            pupil_m = (1.0 - _smoothstep(0.88, 1.04, r_pupil)) * iris_mask
            col = _lerp_rgb(col, _hex_rgb("120704"), pupil_m)
            # Crisp white dual catchlights
            c1 = 1.0 - _smoothstep(0.75, 1.02, np.sqrt((x - (iris_cx + 0.0085)) ** 2 + (y - (eye_y + 0.0095)) ** 2) / 0.0066)
            c2 = 1.0 - _smoothstep(0.70, 1.02, np.sqrt((x - (iris_cx - 0.0075)) ** 2 + (y - (eye_y - 0.0095)) ** 2) / 0.0034)
            catch = np.clip(np.maximum(c1, c2) * _smoothstep(0.0, 0.02, z - 0.100), 0.0, 1.0)
            col = _lerp_rgb(col, np.array([1.0, 1.0, 1.0], dtype=np.float32), catch)
            rough_val = 0.08
            ao_floor = 0.94
            norm_keep = 0.05
            em_rgb = np.zeros_like(col)
            em_rgb[..., :] = catch[..., None] * 0.42
            em_png = _encode_png(_dilate_field(em_rgb, cov, iters=6), "RGB")

        elif mname == "amy_lashes":
            col = _bake_stylized_shading(_hex_rgb("2D150C"), _hex_rgb("1A0B05"), _hex_rgb("462415"), raw_ao, nrm, brush, 0.25, 0.55)
            rough_val = 0.68
            ao_floor = 0.85
            norm_keep = 0.15

        elif mname == "amy_brows":
            col = _bake_stylized_shading(_hex_rgb("5E3119"), _hex_rgb("35190B"), _hex_rgb("824927"), raw_ao, nrm, brush, 0.28, 0.60)
            rough_val = 0.76
            ao_floor = 0.85
            norm_keep = 0.18

        elif mname == "amy_smile":
            col = _bake_stylized_shading(_hex_rgb("DC6B64"), _hex_rgb("A6423E"), _hex_rgb("F2938B"), raw_ao, nrm, brush, 0.30, 0.55)
            rough_val = 0.56
            ao_floor = 0.86
            norm_keep = 0.12

        elif mname == "amy_sweater":
            col = _bake_stylized_shading(
                _hex_rgb("F5B5BD"), _hex_rgb("C97785"), _hex_rgb("FDD5DA"),
                raw_ao, nrm, brush, sun_strength=0.28, crev_strength=0.70,
            )
            # Subtle vertical knit ribbing on torso & radial ribbing on collar / wrist cuffs
            rib = 0.5 + 0.5 * np.sin((x + z * 0.4) * (2.0 * math.pi / 0.0085))
            cuff_m = _smoothstep(0.188, 0.205, np.abs(x)) * _smoothstep(0.300, 0.275, y)
            collar_m = _smoothstep(0.436, 0.452, y)
            rib_m = np.maximum(cuff_m, collar_m) * 0.85 + 0.25
            col = _lerp_rgb(col, _hex_rgb("FDE4E7"), rib * rib_m * 0.28)
            col = _lerp_rgb(col, _hex_rgb("D98996"), (1.0 - rib) * rib_m * 0.24)
            rough_val = 0.90
            ao_floor = 0.82
            norm_keep = 0.22

        elif mname == "amy_overalls":
            col = _bake_stylized_shading(
                _hex_rgb("84AD8E"), _hex_rgb("598064"), _hex_rgb("A9CBAE"),
                raw_ao, nrm, brush, sun_strength=0.28, crev_strength=0.62,
            )
            # Subtle diagonal denim twill
            twill = 0.5 + 0.5 * np.sin((x + y * 0.9 + z) * (2.0 * math.pi / 0.0045))
            col = _lerp_rgb(col, _hex_rgb("96BB9D"), twill * 0.14)
            stitch = _hex_rgb("F6EFE0")
            seam_sh = _hex_rgb("41644B")
            # Bib border stitches (front z > 0.060)
            bib_mask = (z > 0.058) & (np.abs(x) < 0.072) & (y > 0.320)
            d_bib_top = np.where(bib_mask & (np.abs(x) < 0.058), np.abs(y - 0.405), 1.0)
            col = _paint_dashed_stitch(col, d_bib_top, x, 0.0018, 0.0095, stitch, seam_sh)
            d_bib_side = np.where(bib_mask & (y < 0.403) & (y > 0.328), np.abs(np.abs(x) - 0.060), 1.0)
            col = _paint_dashed_stitch(col, d_bib_side, y, 0.0018, 0.0095, stitch, seam_sh)
            # Front chest U-pocket + pocket drop shadow
            pkt_front = (z > 0.092) & (np.abs(x) < 0.044) & (y > 0.312) & (y < 0.386)
            d_pkt_top = np.where(pkt_front & (np.abs(x) < 0.030), np.abs(y - 0.377), 1.0)
            col = _paint_dashed_stitch(col, d_pkt_top, x, 0.0017, 0.0085, stitch, seam_sh)
            u_rad = np.sqrt((x / 0.031) ** 2 + (np.maximum(0.0, 0.365 - y) / 0.033) ** 2)
            d_pkt_u = np.where(pkt_front & (y <= 0.375), np.abs(u_rad - 1.0) * 0.031, 1.0)
            col = _paint_dashed_stitch(col, d_pkt_u, x + y, 0.0017, 0.0085, stitch, seam_sh)
            # Waistband seam line (outside chest bib area & around back)
            waist_region = ((z < 0.070) | (np.abs(x) > 0.062)) & (y > 0.305) & (y < 0.340)
            d_waist = np.where(waist_region, np.abs(y - 0.322), 1.0)
            col = _paint_dashed_stitch(col, d_waist, np.arctan2(z, x) * 0.10, 0.0019, 0.010, stitch, seam_sh)
            # Curved front hip pocket seams
            hip_pkt = (z > 0.022) & (np.abs(x) > 0.048) & (np.abs(x) < 0.104) & (y > 0.242) & (y < 0.320)
            hip_curve = np.sqrt(((0.100 - np.abs(x)) / 0.050) ** 2 + ((0.316 - y) / 0.056) ** 2)
            d_hip = np.where(hip_pkt, np.abs(hip_curve - 1.0) * 0.050, 1.0)
            col = _paint_dashed_stitch(col, d_hip, y + np.abs(x), 0.0018, 0.0095, stitch, seam_sh)
            # Outer leg vertical seams
            leg_seam = (np.abs(x) > 0.072) & (y > 0.076) & (y < 0.318)
            d_leg = np.where(leg_seam, np.abs(z - 0.004), 1.0)
            col = _paint_dashed_stitch(col, d_leg, y, 0.0018, 0.010, stitch, seam_sh)
            # Back hip patch pockets (+-0.052, 0.264, z < -0.075)
            bk_region = (z < -0.075) & (np.abs(x) > 0.018) & (np.abs(x) < 0.086) & (y > 0.228) & (y < 0.296)
            lx = np.abs(x) - 0.052
            ly = y - 0.264
            d_bk_top = np.where(bk_region & (np.abs(lx) < 0.023), np.abs(ly - 0.020), 1.0)
            col = _paint_dashed_stitch(col, d_bk_top, lx, 0.0017, 0.0085, stitch, seam_sh)
            bk_rad = np.sqrt((lx / 0.024) ** 2 + (np.maximum(0.0, 0.010 - ly) / 0.028) ** 2)
            d_bk_u = np.where(bk_region & (ly <= 0.019), np.abs(bk_rad - 1.0) * 0.024, 1.0)
            col = _paint_dashed_stitch(col, d_bk_u, lx + ly, 0.0017, 0.0085, stitch, seam_sh)
            rough_val = 0.88
            ao_floor = 0.84
            norm_keep = 0.14

        elif mname == "amy_straps":
            col = _bake_stylized_shading(
                _hex_rgb("82AA8B"), _hex_rgb("4A6F55"), _hex_rgb("A6C8AA"),
                raw_ao, nrm, brush, sun_strength=0.28, crev_strength=0.70,
            )
            # Center & edge trim stitching along strap length
            stitch_band = np.abs(np.abs(nrm[..., 0]) - 0.35)
            dash = 0.5 + 0.5 * np.sin((y * 0.8 + z * 1.1) * (2.0 * math.pi / 0.009))
            edge_l = np.exp(-((stitch_band / 0.14) ** 2)) * _smoothstep(0.15, 0.50, dash)
            col = _lerp_rgb(col, _hex_rgb("F6EFE0"), edge_l * 0.55)
            rough_val = 0.88
            ao_floor = 0.82
            norm_keep = 0.20

        elif mname == "amy_pant_cuff":
            col = _bake_stylized_shading(
                _hex_rgb("A8C8AA"), _hex_rgb("6E9475"), _hex_rgb("C5DFC4"),
                raw_ao, nrm, brush, sun_strength=0.28, crev_strength=0.66,
            )
            d_hem = np.abs(y - 0.072)
            ang_c = np.arctan2(z - 0.002, np.abs(x) - 0.062) * 0.051
            col = _paint_dashed_stitch(col, d_hem, ang_c, 0.0018, 0.009, _hex_rgb("F6EFE0"), _hex_rgb("64876B"))
            rough_val = 0.86
            ao_floor = 0.84
            norm_keep = 0.20

        elif mname == "amy_hw_metal":
            col = _bake_stylized_shading(
                _hex_rgb("D9BE8A"), _hex_rgb("8C6B42"), _hex_rgb("F1E3BC"),
                raw_ao, nrm, brush, sun_strength=0.32, crev_strength=0.65,
            )
            rough_val = 0.46
            metal_val = 0.32
            ao_floor = 0.84
            norm_keep = 0.20

        elif mname == "amy_patch_cream":
            col = _bake_stylized_shading(
                _hex_rgb("F6EBD4"), _hex_rgb("CEB892"), _hex_rgb("FFF7E8"),
                raw_ao, nrm, brush, sun_strength=0.24, crev_strength=0.55,
            )
            # Painted warm brown whip-stitching around rotated oval patch perimeter (+-10 deg at [0.062, 0.132, 0.055])
            dxp, dyp = x - 0.062, y - 0.132
            ca, sa = math.cos(math.radians(-10.0)), math.sin(math.radians(-10.0))
            lx = dxp * ca - dyp * sa
            ly = dxp * sa + dyp * ca
            el_r = np.sqrt((lx / 0.0225) ** 2 + (ly / 0.0128) ** 2)
            d_p = np.where(z > 0.052, np.abs(el_r - 1.0) * 0.013, 1.0)
            col = _paint_dashed_stitch(col, d_p, np.arctan2(ly, lx) * 0.018, 0.0009, 0.0045, _hex_rgb("7A5338"), None, 0.82)
            rough_val = 0.88
            ao_floor = 0.86
            norm_keep = 0.16

        elif mname == "amy_patch_ink":
            col = _bake_stylized_shading(_hex_rgb("3E2417"), _hex_rgb("24120A"), _hex_rgb("593725"), raw_ao, nrm, brush, 0.22, 0.50)
            rough_val = 0.78
            ao_floor = 0.86
            norm_keep = 0.15

        elif mname in ("amy_sneaker_l", "amy_sneaker_r"):
            sx = 1.0 if mname == "amy_sneaker_l" else -1.0
            cx = sx * 0.062
            col = _bake_stylized_shading(
                _hex_rgb("C6655E"), _hex_rgb("8E423E"), _hex_rgb("DF857C"),
                raw_ao, nrm, brush, sun_strength=0.28, crev_strength=0.66,
            )
            cream = _hex_rgb("FAF3E3")
            cream_sh = _hex_rgb("D9CBB2")
            sole_col = _bake_stylized_shading(cream, cream_sh, _hex_rgb("FFFDF6"), raw_ao, nrm, brush, 0.20, 0.42)
            # Cream tongue visible on top instep (y=0.058..0.082, z=0.026..0.062)
            t_dist = np.sqrt(((x - cx) / 0.022) ** 2 + ((y - 0.072) / 0.018) ** 2 + ((z - 0.042) / 0.024) ** 2)
            tongue_m = (1.0 - _smoothstep(0.80, 1.08, t_dist)) * _smoothstep(0.048, 0.058, y)
            col = _lerp_rgb(col, sole_col, tongue_m)
            # 3 crisp painted cream shoelaces + brass eyelets across upper instep
            vamp_mask = (np.abs(x - cx) < 0.025) & (y > 0.052) & (y < 0.086) & (z > 0.025) & (z < 0.076)
            for l_z, l_y in ((0.066, 0.064), (0.053, 0.069), (0.040, 0.073)):
                d_lace = np.where(vamp_mask & (np.abs(x - cx) < 0.018), np.sqrt((z - l_z) ** 2 + (y - l_y) ** 2), 1.0)
                col = _lerp_rgb(col, sole_col, np.exp(-((d_lace / 0.0028) ** 2)) * 0.96)
                d_eye = np.where(vamp_mask, np.sqrt((np.abs(x - cx) - 0.0185) ** 2 + (z - l_z) ** 2 + (y - l_y) ** 2), 1.0)
                col = _lerp_rgb(col, _hex_rgb("D9BE8A"), np.exp(-((d_eye / 0.0026) ** 2)) * 0.92)
            # Neat compact rounded cream rubber toe cap only on very front tip
            toe_cap_m = _smoothstep(0.078, 0.088, z) * (1.0 - _smoothstep(0.032, 0.042, y))
            col = _lerp_rgb(col, sole_col, toe_cap_m)
            # Crisp cream rubber outsole + thin terracotta foxing stripe
            sole_m = 1.0 - _smoothstep(0.0160, 0.0195, y)
            col = _lerp_rgb(col, sole_col, sole_m)
            foxing_m = np.exp(-(((y - 0.0128) / 0.0014) ** 2))
            col = _lerp_rgb(col, _hex_rgb("BA5B54"), foxing_m * 0.88)
            # Heel quarter & side canvas topstitching
            col = _paint_dashed_stitch(col, np.where((y > 0.022) & (z < 0.020), np.abs(z - 0.002), 1.0), y, 0.0015, 0.0065, cream)
            rough_val = 0.86
            ao_floor = 0.84
            norm_keep = 0.14

        elif "flower_pink" in mname or "bibflower" in mname:
            center_p = np.array([0.136, 0.706, 0.040], np.float32) if "flower_pink" in mname else np.array([0.0, 0.359, 0.119], np.float32)
            rad_c = 0.0108 if "flower_pink" in mname else 0.0060
            col = _bake_stylized_shading(_hex_rgb("FFA6B4"), _hex_rgb("DC6E84"), _hex_rgb("FFD2DA"), raw_ao, nrm, brush, 0.30, 0.62)
            d_c = np.linalg.norm(pos - center_p, axis=-1)
            c_m = 1.0 - _smoothstep(rad_c * 0.65, rad_c * 1.15, d_c)
            c_col = _bake_stylized_shading(_hex_rgb("FFD44F"), _hex_rgb("DA9822"), _hex_rgb("FFF09B"), raw_ao, nrm, brush, 0.25, 0.55)
            col = _lerp_rgb(col, c_col, c_m)
            rough_val = 0.82
            ao_floor = 0.84
            norm_keep = 0.18

        elif "flower_blue" in mname:
            center_p = np.array([0.148, 0.668, 0.034], np.float32) if mname.endswith("l_graph") else np.array([-0.138, 0.672, 0.044], np.float32)
            col = _bake_stylized_shading(_hex_rgb("8FD1FA"), _hex_rgb("569AC8"), _hex_rgb("C6E9FF"), raw_ao, nrm, brush, 0.30, 0.62)
            d_c = np.linalg.norm(pos - center_p, axis=-1)
            c_m = 1.0 - _smoothstep(0.0055, 0.0098, d_c)
            c_col = _bake_stylized_shading(_hex_rgb("FFD44F"), _hex_rgb("DA9822"), _hex_rgb("FFF09B"), raw_ao, nrm, brush, 0.25, 0.55)
            col = _lerp_rgb(col, c_col, c_m)
            rough_val = 0.82
            ao_floor = 0.84
            norm_keep = 0.18

        elif "leaf" in mname or "stem" in mname:
            col = _bake_stylized_shading(_hex_rgb("6EB862"), _hex_rgb("42823A"), _hex_rgb("9BD98A"), raw_ao, nrm, brush, 0.28, 0.62)
            rough_val = 0.82
            ao_floor = 0.84
            norm_keep = 0.18

        elif "hairtie" in mname:
            neck_p = np.array([0.136 if mname.endswith("_l") else -0.136, 0.542, -0.036], dtype=np.float32)
            col = _bake_stylized_shading(_hex_rgb("FCE17E"), _hex_rgb("CFA53E"), _hex_rgb("FFF3B8"), raw_ao, nrm, brush, 0.25, 0.55)
            pink_m = 1.0 - _smoothstep(0.010, 0.023, np.linalg.norm(pos - (neck_p + [0.0, 0.022, 0.0]), axis=-1))
            mint_m = 1.0 - _smoothstep(0.010, 0.023, np.linalg.norm(pos - (neck_p + [0.0, -0.010, 0.020]), axis=-1))
            col = _lerp_rgb(col, _hex_rgb("FA9FB1"), pink_m)
            col = _lerp_rgb(col, _hex_rgb("96E3C6"), mint_m)
            rough_val = 0.84
            ao_floor = 0.84
            norm_keep = 0.18

        else:
            col = _bake_stylized_shading(_hex_rgb("E5D5C5"), _hex_rgb("AA9482"), _hex_rgb("FFF5EB"), raw_ao, nrm, brush)

        # Dilate RGB + alpha=1 across UV gutters so bilinear/mipmap sampling never darkens seams
        col = _dilate_field(col, cov, iters=10) if cov.any() else col
        base_rgba = np.ones((H, W, 4), dtype=np.float32)
        base_rgba[..., :3] = col
        base_png = _encode_png(base_rgba, "RGBA")

        # Gentle specular/roughness variation (keep matte surfaces free of plastic glare)
        mr = np.zeros((H, W, 3), dtype=np.float32)
        r_var = np.clip(rough_val + (brush - 0.5) * 0.05, 0.04, 0.98)
        mr[..., 1] = r_var
        mr[..., 2] = metal_val
        mr_png = _encode_png(mr, "RGB")

        # Lifted warm occlusion map
        occ_v = ao_floor + (1.0 - ao_floor) * np.clip(raw_ao, 0.0, 1.0)
        occ_rgb = np.repeat(occ_v[..., None], 3, axis=-1)
        occ_png = _encode_png(occ_rgb, "RGB")

        # Softened normal map
        norm_arr = _soften_normal_arr(old["norm"], H, W, keep_strength=norm_keep)
        norm_png = _encode_png(norm_arr, "RGB")

        # Wire unique fresh textures back onto material
        pbr = mat.setdefault("pbrMetallicRoughness", {})
        pbr["baseColorFactor"] = [1.0, 1.0, 1.0, 1.0]
        pbr["roughnessFactor"] = 1.0
        pbr["metallicFactor"] = 1.0
        pbr["baseColorTexture"] = {"index": add_png_texture(base_png, f"{mname}_base")}
        pbr["metallicRoughnessTexture"] = {"index": add_png_texture(mr_png, f"{mname}_mr")}
        mat["normalTexture"] = {"index": add_png_texture(norm_png, f"{mname}_norm"), "scale": 1.0}
        mat["occlusionTexture"] = {"index": add_png_texture(occ_png, f"{mname}_occ"), "strength": 1.0}
        if em_png is not None:
            mat["emissiveFactor"] = [1.0, 1.0, 1.0]
            mat["emissiveTexture"] = {"index": add_png_texture(em_png, f"{mname}_em")}
        else:
            mat.pop("emissiveTexture", None)
            mat.pop("emissiveFactor", None)

    doc["images"] = new_images
    doc["textures"] = new_textures
    while len(new_bin) % 4 != 0:
        new_bin.append(0)
    doc["buffers"][0]["byteLength"] = len(new_bin)

    jbytes = json.dumps(doc, separators=(",", ":")).encode("utf-8")
    while len(jbytes) % 4 != 0:
        jbytes += b" "
    total = 12 + 8 + len(jbytes) + 8 + len(new_bin)
    with glb_path.open("wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, total))
        f.write(struct.pack("<II", len(jbytes), 0x4E4F534A))
        f.write(jbytes)
        f.write(struct.pack("<II", len(new_bin), 0x004E4942))
        f.write(new_bin)
    print(f"[MeadowTex] repainted {len(doc.get('materials', []))} materials ({len(new_images)} PNGs, {total/1e6:.2f} MB) in {time.perf_counter()-t0:.2f}s", flush=True)


def verify_node_skin_weights(glb_path: Path, node_substrings: list[str], out_json: Path,
                             anim_eval: dict, rest_audit: dict, posed_audit: dict):
    doc, bin_chunk = read_glb_json_bin(glb_path)
    nodes = doc.get("nodes", [])
    skins = doc.get("skins", [])
    joint_names_by_skin = {
        si: [nodes[jni].get("name", f"joint_{jni}") for jni in sk.get("joints", [])]
        for si, sk in enumerate(skins)
    }
    node_reports = []
    for ni, nd in enumerate(nodes):
        nm = nd.get("name", f"node_{ni}")
        if "mesh" not in nd or not any(sub.lower() in nm.lower() for sub in node_substrings):
            continue
        mesh = doc["meshes"][nd["mesh"]]
        skin_idx = nd.get("skin", 0 if skins else -1)
        jnames = joint_names_by_skin.get(skin_idx, [])
        prim = mesh["primitives"][0]
        attrs = prim.get("attributes", {})
        rep = {
            "node_name": nm,
            "skin_index": skin_idx,
            "has_JOINTS_0": "JOINTS_0" in attrs,
            "has_WEIGHTS_0": "WEIGHTS_0" in attrs,
            "has_JOINTS_1": "JOINTS_1" in attrs,
            "has_WEIGHTS_1": "WEIGHTS_1" in attrs,
        }
        if "JOINTS_0" in attrs and "WEIGHTS_0" in attrs:
            j_sets = [read_accessor(doc, bin_chunk, attrs["JOINTS_0"])]
            w_sets = [read_accessor(doc, bin_chunk, attrs["WEIGHTS_0"])]
            if "JOINTS_1" in attrs and "WEIGHTS_1" in attrs:
                j_sets.append(read_accessor(doc, bin_chunk, attrs["JOINTS_1"]))
                w_sets.append(read_accessor(doc, bin_chunk, attrs["WEIGHTS_1"]))
            vcount = len(w_sets[0])
            multi = 0
            joint_mass = {}
            bad_sum = 0
            for vi in range(vcount):
                s = 0.0
                nz = []
                for js_arr, ws_arr in zip(j_sets, w_sets):
                    for j, w in zip(js_arr[vi], ws_arr[vi]):
                        s += float(w)
                        if w > 1e-4:
                            nz.append((int(j), float(w)))
                if abs(s - 1.0) > 1e-2 or math.isnan(s):
                    bad_sum += 1
                if len(nz) > 1:
                    multi += 1
                for j, w in nz:
                    jn = jnames[j] if j < len(jnames) else f"joint_{j}"
                    joint_mass[jn] = joint_mass.get(jn, 0.0) + w
            rep["vertex_count"] = vcount
            rep["bad_weight_sums"] = bad_sum
            rep["multi_joint_fraction"] = round(multi / max(1, vcount), 4)
            rep["dominant_joints"] = sorted(
                ((k, round(v / max(1, vcount), 4)) for k, v in joint_mass.items()),
                key=lambda kv: -kv[1],
            )[:6]
        node_reports.append(rep)
    doc_out = {
        "glb_path": str(glb_path),
        "skin_count": len(skins),
        "joint_count": len(skins[0]["joints"]) if skins else 0,
        "animation_names": [a.get("name") for a in doc.get("animations", [])],
        "verified_nodes": node_reports,
        "animation_evaluation": anim_eval,
        "rest_sweep": rest_audit.get("articulation_sweeps", []),
        "posed_sweep": posed_audit.get("articulation_sweeps", []),
    }
    out_json.write_text(json.dumps(doc_out, indent=2), encoding="utf-8")
    return doc_out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--preview-only", action="store_true")
    parser.add_argument("--retexture-only", action="store_true")
    args = parser.parse_args()

    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    raw = OUT_ROOT / "_tmp"
    raw.mkdir(parents=True, exist_ok=True)
    final_glb = str(OUT_ROOT / "Chibi_4MY_Character.glb")
    mcp = McpClient(OUT_ROOT / "mcp_session.jsonl")
    try:
        if args.retexture_only:
            apply_painterly_meadow_textures(Path(final_glb))
            render_4panel_sheet(mcp, Path(final_glb), OUT_ROOT / "turntable_4view.png", [
                ("front", [0.0, 0.42, 1.85], [0.0, 0.39, 0.0], 30),
                ("left", [1.85, 0.42, 0.0], [0.0, 0.39, 0.0], 30),
                ("back", [0.0, 0.42, -1.85], [0.0, 0.39, 0.0], 30),
                ("right", [-1.85, 0.42, 0.0], [0.0, 0.39, 0.0], 30),
            ], panel_size=448)
            mcp.call("asset_render_turntable_v1", {
                "glb_path": final_glb, "out_png_path": str(OUT_ROOT / "face_closeup.png"),
                "camera_mode": "studio_pbr_hdri", "lighting_preset": "studio_warm", "views": 1,
                "panel_size": 640, "ssaa": 2, "draw_metric_scale_grid": True,
                "eye": [0.16, 0.56, 0.62], "aim": [0.0, 0.51, 0.02], "fov_deg": 32,
            })
            mcp.call("asset_render_turntable_v1", {
                "glb_path": final_glb, "out_png_path": str(OUT_ROOT / "posed_wave.png"),
                "camera_mode": "studio_pbr_hdri", "lighting_preset": "studio_warm", "views": 1,
                "panel_size": 640, "ssaa": 2, "animation_index": 0, "pose_time_sec": 0.6,
                "attachment_pose": "linear_blend_skin", "contact_ground_plane": True, "draw_metric_scale_grid": True,
                "eye": [0.22, 0.44, 1.75], "aim": [0.0, 0.39, 0.0], "fov_deg": 32,
            })
            mcp.call("asset_render_turntable_v1", {
                "glb_path": final_glb, "out_png_path": str(OUT_ROOT / "meadow_cel_preview.png"),
                "camera_mode": "studio_pbr_hdri", "lighting_preset": "golden_hour", "style": "cel", "views": 1,
                "panel_size": 640, "ssaa": 2, "animation_index": 0, "pose_time_sec": 0.6,
                "attachment_pose": "linear_blend_skin", "contact_ground_plane": True, "draw_metric_scale_grid": True,
                "eye": [0.22, 0.44, 1.75], "aim": [0.0, 0.39, 0.0], "fov_deg": 32,
            })
            sweep_cfg = {
                "name": "left_arm_wave_sweep", "kind": "revolute",
                "moving_nodes": ["Amy_PinkSweater"],
                "obstacle_nodes": ["Amy_HairMain", "Amy_Pigtail_L"],
                "hinge_origin_m": [0.105, 0.405, 0.0], "hinge_axis": [0, 0, 1],
                "min_deg": 0.0, "max_deg": 65.0, "overtravel_tol_deg": 0.5, "steps": 14, "min_clearance_mm": 0.2,
            }
            audit_rest = mcp.call("asset_audit_articulation_and_craft_v1", {
                "glb_path": final_glb, "open_surface_nodes": [], "articulations": [sweep_cfg],
            })
            audit_posed = mcp.call("asset_audit_articulation_and_craft_v1", {
                "glb_path": final_glb, "open_surface_nodes": [],
                "pose_clip_index": 0, "pose_time_s": 0.6, "attachment_pose": "linear_blend_skin", "articulations": [sweep_cfg],
            })
            anim_eval = mcp.call("asset_evaluate_animation_v1", {
                "glb_path": final_glb, "animation_index": 0, "frame_count": 3, "attachment_pose": "linear_blend_skin",
            })
            verify_node_skin_weights(
                Path(final_glb),
                ["Body", "Sweater", "Overalls", "Straps", "Hardware", "BibFlower", "ShinPatch", "Sneaker", "Hair", "Pigtail"],
                OUT_ROOT / "rig_and_weights_report.json",
                anim_eval, audit_rest, audit_posed,
            )
            print("RETEXTURE_DONE:", final_glb, flush=True)
            return

        body_clay, body_tex, verts = build_base_body(mcp, raw)
        eye_paths, lashes_tex, brows_tex = build_eye_pair(mcp, verts, raw)
        smile_tex = build_smile_ribbon(mcp, verts, raw)
        hair_main, pigtails, hair_ties, hair_flowers = build_hair_and_accessories(mcp, raw)

        if args.preview_only:
            head_prev_glb = str(raw / "head_preview.glb")
            head_prev_png = OUT_ROOT / "head_preview.png"
            clean(head_prev_glb)
            mcp.call("organic_component_fit_v1", {
                "mode": "merge_components",
                "out_glb_path": head_prev_glb,
                "component_glb_paths": [
                    body_tex,
                    {"path": eye_paths["L"], "name": "Amy_Eye_L", "skin_binding_mode": "rigid_joint", "rigid_joint_name": "head"},
                    {"path": eye_paths["R"], "name": "Amy_Eye_R", "skin_binding_mode": "rigid_joint", "rigid_joint_name": "head"},
                    {"path": lashes_tex, "name": "Amy_Eyelashes", "skin_binding_mode": "rigid_joint", "rigid_joint_name": "head"},
                    {"path": brows_tex, "name": "Amy_Eyebrows", "skin_binding_mode": "rigid_joint", "rigid_joint_name": "head"},
                    {"path": smile_tex, "name": "Amy_Smile", "skin_binding_mode": "rigid_joint", "rigid_joint_name": "head"},
                    {"path": hair_main, "name": "Amy_HairMain", "skin_binding_mode": "rigid_joint", "rigid_joint_name": "head"},
                    {"path": pigtails["L"], "name": "Amy_Pigtail_L", "skin_binding_mode": "rigid_joint", "rigid_joint_name": "pigtail_L"},
                    {"path": pigtails["R"], "name": "Amy_Pigtail_R", "skin_binding_mode": "rigid_joint", "rigid_joint_name": "pigtail_R"},
                    {"path": hair_ties["L"], "name": "Amy_HairTie_L", "skin_binding_mode": "rigid_joint", "rigid_joint_name": "pigtail_L"},
                    {"path": hair_ties["R"], "name": "Amy_HairTie_R", "skin_binding_mode": "rigid_joint", "rigid_joint_name": "pigtail_R"},
                    {"path": hair_flowers, "name": "Amy_HairFlowers", "skin_binding_mode": "rigid_joint", "rigid_joint_name": "head"},
                ],
            })
            render_4panel_sheet(mcp, Path(head_prev_glb), head_prev_png, [
                ("front", [0.0, 0.61, 0.72], [0.0, 0.59, 0.0], 30),
                ("qtr", [0.36, 0.63, 0.62], [0.0, 0.59, 0.0], 30),
                ("left_prof", [0.72, 0.61, 0.0], [0.0, 0.59, 0.0], 30),
                ("back", [0.0, 0.61, -0.72], [0.0, 0.59, 0.0], 30),
            ], panel_size=448)
            print("PREVIEW_DONE:", head_prev_png)
            return

        outfit = build_outfit_and_shoes(mcp, raw)
        final_glb = str(OUT_ROOT / "Chibi_4MY_Character.glb")
        clean(final_glb)

        comps = [
            body_tex,
            {"path": eye_paths["L"], "name": "Amy_Eye_L", "skin_binding_mode": "rigid_joint", "rigid_joint_name": "head"},
            {"path": eye_paths["R"], "name": "Amy_Eye_R", "skin_binding_mode": "rigid_joint", "rigid_joint_name": "head"},
            {"path": lashes_tex, "name": "Amy_Eyelashes", "skin_binding_mode": "rigid_joint", "rigid_joint_name": "head"},
            {"path": brows_tex, "name": "Amy_Eyebrows", "skin_binding_mode": "rigid_joint", "rigid_joint_name": "head"},
            {"path": smile_tex, "name": "Amy_Smile", "skin_binding_mode": "rigid_joint", "rigid_joint_name": "head"},
            {"path": hair_main, "name": "Amy_HairMain", "skin_binding_mode": "rigid_joint", "rigid_joint_name": "head"},
            {"path": pigtails["L"], "name": "Amy_Pigtail_L", "skin_binding_mode": "rigid_joint", "rigid_joint_name": "pigtail_L"},
            {"path": pigtails["R"], "name": "Amy_Pigtail_R", "skin_binding_mode": "rigid_joint", "rigid_joint_name": "pigtail_R"},
            {"path": hair_ties["L"], "name": "Amy_HairTie_L", "skin_binding_mode": "rigid_joint", "rigid_joint_name": "pigtail_L"},
            {"path": hair_ties["R"], "name": "Amy_HairTie_R", "skin_binding_mode": "rigid_joint", "rigid_joint_name": "pigtail_R"},
            {"path": hair_flowers, "name": "Amy_HairFlowers", "skin_binding_mode": "rigid_joint", "rigid_joint_name": "head"},
            {"path": outfit["sweater"], "name": "Amy_PinkSweater", "skin_binding_mode": "interpolate_host"},
            {"path": outfit["overalls"], "name": "Amy_SageOveralls", "skin_binding_mode": "interpolate_host"},
            {"path": outfit["cuff_L"], "name": "Amy_PantCuff_L", "skin_binding_mode": "interpolate_host"},
            {"path": outfit["cuff_R"], "name": "Amy_PantCuff_R", "skin_binding_mode": "interpolate_host"},
            {"path": outfit["straps"], "name": "Amy_OverallStraps", "skin_binding_mode": "interpolate_host"},
            {"path": outfit["hardware"], "name": "Amy_OverallHardware", "skin_binding_mode": "rigid_joint", "rigid_joint_name": "chest"},
            {"path": outfit["bib_flower"], "name": "Amy_BibFlower", "skin_binding_mode": "rigid_joint", "rigid_joint_name": "chest"},
            {"path": outfit["shin_patch"], "name": "Amy_ShinPatch", "skin_binding_mode": "rigid_joint", "rigid_joint_name": "calf_L"},
            {"path": outfit["sneaker_L"], "name": "Amy_Sneaker_L", "skin_binding_mode": "interpolate_host"},
            {"path": outfit["sneaker_R"], "name": "Amy_Sneaker_R", "skin_binding_mode": "interpolate_host"},
        ]

        print("[Merge] merging 22 components...", flush=True)
        mcp.call("organic_component_fit_v1", {
            "mode": "merge_components",
            "out_glb_path": final_glb,
            "component_glb_paths": comps,
        })
        unify_single_skin_and_animations(Path(final_glb))
        sanitize_garment_weights(Path(final_glb))
        apply_painterly_meadow_textures(Path(final_glb))
        print("[Merge] done, rendering turntable...", flush=True)

        # Renders matching the model sheet (front, left profile, back, right profile) + clay + closeup + wave pose
        render_4panel_sheet(mcp, Path(final_glb), OUT_ROOT / "turntable_4view.png", [
            ("front", [0.0, 0.42, 1.85], [0.0, 0.39, 0.0], 30),
            ("left", [1.85, 0.42, 0.0], [0.0, 0.39, 0.0], 30),
            ("back", [0.0, 0.42, -1.85], [0.0, 0.39, 0.0], 30),
            ("right", [-1.85, 0.42, 0.0], [0.0, 0.39, 0.0], 30),
        ], panel_size=448)

        print("[Render] bare_clay...", flush=True)
        mcp.call("asset_render_turntable_v1", {
            "glb_path": final_glb, "out_png_path": str(OUT_ROOT / "bare_clay.png"),
            "camera_mode": "geometry_only_clay", "views": 4, "panel_size": 448, "ssaa": 2,
            "draw_metric_scale_grid": True,
        })
        print("[Render] face_closeup...", flush=True)
        mcp.call("asset_render_turntable_v1", {
            "glb_path": final_glb, "out_png_path": str(OUT_ROOT / "face_closeup.png"),
            "camera_mode": "studio_pbr_hdri", "lighting_preset": "studio_warm", "views": 1,
            "panel_size": 640, "ssaa": 2, "draw_metric_scale_grid": True,
            "eye": [0.16, 0.56, 0.62], "aim": [0.0, 0.51, 0.02], "fov_deg": 32,
        })
        print("[Render] posed_wave...", flush=True)
        mcp.call("asset_render_turntable_v1", {
            "glb_path": final_glb, "out_png_path": str(OUT_ROOT / "posed_wave.png"),
            "camera_mode": "studio_pbr_hdri", "lighting_preset": "studio_warm", "views": 1,
            "panel_size": 640, "ssaa": 2, "animation_index": 0, "pose_time_sec": 0.6,
            "attachment_pose": "linear_blend_skin", "contact_ground_plane": True, "draw_metric_scale_grid": True,
            "eye": [0.22, 0.44, 1.75], "aim": [0.0, 0.39, 0.0], "fov_deg": 32,
        })
        print("[Render] meadow_cel_preview...", flush=True)
        mcp.call("asset_render_turntable_v1", {
            "glb_path": final_glb, "out_png_path": str(OUT_ROOT / "meadow_cel_preview.png"),
            "camera_mode": "studio_pbr_hdri", "lighting_preset": "golden_hour", "style": "cel", "views": 1,
            "panel_size": 640, "ssaa": 2, "animation_index": 0, "pose_time_sec": 0.6,
            "attachment_pose": "linear_blend_skin", "contact_ground_plane": True, "draw_metric_scale_grid": True,
            "eye": [0.22, 0.44, 1.75], "aim": [0.0, 0.39, 0.0], "fov_deg": 32,
        })
        print("[Audit] running craft & animation audits...", flush=True)

        # Technical rigging & craft audits
        sweep_cfg = {
            "name": "left_arm_wave_sweep", "kind": "revolute",
            "moving_nodes": ["Amy_PinkSweater"],
            "obstacle_nodes": ["Amy_HairMain", "Amy_Pigtail_L"],
            "hinge_origin_m": [0.105, 0.405, 0.0], "hinge_axis": [0, 0, 1],
            "min_deg": 0.0, "max_deg": 65.0, "overtravel_tol_deg": 0.5, "steps": 14, "min_clearance_mm": 0.2,
        }
        audit_rest = mcp.call("asset_audit_articulation_and_craft_v1", {
            "glb_path": final_glb, "open_surface_nodes": [], "articulations": [sweep_cfg],
        })
        audit_posed = mcp.call("asset_audit_articulation_and_craft_v1", {
            "glb_path": final_glb, "open_surface_nodes": [],
            "pose_clip_index": 0, "pose_time_s": 0.6, "attachment_pose": "linear_blend_skin", "articulations": [sweep_cfg],
        })
        anim_eval = mcp.call("asset_evaluate_animation_v1", {
            "glb_path": final_glb, "animation_index": 0, "frame_count": 3, "attachment_pose": "linear_blend_skin",
        })
        (OUT_ROOT / "craft_audit_rest.json").write_text(json.dumps(audit_rest, indent=2), encoding="utf-8")
        (OUT_ROOT / "craft_audit_posed.json").write_text(json.dumps(audit_posed, indent=2), encoding="utf-8")
        verify_node_skin_weights(
            Path(final_glb),
            ["Body", "Sweater", "Overalls", "Straps", "Hardware", "BibFlower", "ShinPatch", "Sneaker", "Hair", "Pigtail"],
            OUT_ROOT / "rig_and_weights_report.json",
            anim_eval, audit_rest, audit_posed,
        )
        print("FULL_BUILD_DONE:", final_glb, flush=True)
    finally:
        mcp.close()


if __name__ == "__main__":
    main()
