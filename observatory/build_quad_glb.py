#!/usr/bin/env python3
"""Generate clean, self-contained PBR glTF 2.0 (.glb) 5-inch X-frame quadrotor meshes
for native Metal/Bevy Elodin Editor rendering (zero git-lfs dependencies).
"""

from __future__ import annotations

import json
import math
import struct
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
ASSETS_DIR = REPO_ROOT / "observatory/assets"


def _box_mesh(cx: float, cy: float, cz: float, sx: float, sy: float, sz: float) -> tuple[list[tuple[float, float, float]], list[tuple[float, float, float]], list[int]]:
    hx, hy, hz = sx * 0.5, sy * 0.5, sz * 0.5
    faces = [
        ((0, 0, 1), [(-hx, -hy, hz), (hx, -hy, hz), (hx, hy, hz), (-hx, hy, hz)]),
        ((0, 0, -1), [(-hx, hy, -hz), (hx, hy, -hz), (hx, -hy, -hz), (-hx, -hy, -hz)]),
        ((1, 0, 0), [(hx, -hy, -hz), (hx, hy, -hz), (hx, hy, hz), (hx, -hy, hz)]),
        ((-1, 0, 0), [(-hx, hy, -hz), (-hx, -hy, -hz), (-hx, -hy, hz), (-hx, hy, hz)]),
        ((0, 1, 0), [(hx, hy, -hz), (-hx, hy, -hz), (-hx, hy, hz), (hx, hy, hz)]),
        ((0, -1, 0), [(-hx, -hy, -hz), (hx, -hy, -hz), (hx, -hy, hz), (-hx, -hy, hz)]),
    ]
    verts, norms, idxs = [], [], []
    for n, quad in faces:
        base = len(verts)
        for vx, vy, vz in quad:
            verts.append((cx + vx, cy + vy, cz + vz))
            norms.append(n)
        idxs.extend([base, base + 1, base + 2, base, base + 2, base + 3])
    return verts, norms, idxs


def _disc_mesh(cx: float, cy: float, cz: float, r: float, h: float, segs: int = 16) -> tuple[list[tuple[float, float, float]], list[tuple[float, float, float]], list[int]]:
    verts, norms, idxs = [], [], []
    # Top disc
    top_c = len(verts)
    verts.append((cx, cy, cz + h * 0.5))
    norms.append((0.0, 0.0, 1.0))
    for i in range(segs):
        a = 2.0 * math.pi * i / segs
        verts.append((cx + r * math.cos(a), cy + r * math.sin(a), cz + h * 0.5))
        norms.append((0.0, 0.0, 1.0))
    for i in range(segs):
        idxs.extend([top_c, top_c + 1 + i, top_c + 1 + ((i + 1) % segs)])
    # Bottom disc
    bot_c = len(verts)
    verts.append((cx, cy, cz - h * 0.5))
    norms.append((0.0, 0.0, -1.0))
    for i in range(segs):
        a = 2.0 * math.pi * i / segs
        verts.append((cx + r * math.cos(a), cy + r * math.sin(a), cz - h * 0.5))
        norms.append((0.0, 0.0, -1.0))
    for i in range(segs):
        idxs.extend([bot_c, bot_c + 1 + ((i + 1) % segs), bot_c + 1 + i])
    return verts, norms, idxs


def _rotate_z(verts: list[tuple[float, float, float]], norms: list[tuple[float, float, float]], deg: float):
    rad = math.radians(deg)
    c, s = math.cos(rad), math.sin(rad)
    rv = [(c * x - s * y, s * x + c * y, z) for x, y, z in verts]
    rn = [(c * x - s * y, s * x + c * y, z) for x, y, z in norms]
    return rv, rn


def build_quad_glb(out_path: Path, accent_rgba: tuple[float, float, float, float], body_rgba: tuple[float, float, float, float]) -> None:
    """Build a 2-material binary glTF 2.0 (.glb) 5-inch racing quadrotor."""
    # Primitive 0: carbon fuselage + diagonal X arms
    b_v, b_n, b_i = _box_mesh(0.0, 0.0, 0.0, 0.09, 0.055, 0.032)
    for angle in (45.0, -45.0):
        av, an, ai = _box_mesh(0.0, 0.0, -0.005, 0.25, 0.016, 0.010)
        av, an = _rotate_z(av, an, angle)
        off = len(b_v)
        b_v.extend(av)
        b_n.extend(an)
        b_i.extend([x + off for x in ai])

    # Primitive 1: 4 colored rotor discs + forward nose bar
    r_v, r_n, r_i = _box_mesh(0.055, 0.0, 0.018, 0.025, 0.035, 0.012)
    arm_xy = 0.088
    for sx in (-arm_xy, arm_xy):
        for sy in (-arm_xy, arm_xy):
            dv, dn, di = _disc_mesh(sx, sy, 0.014, 0.058, 0.004, segs=18)
            off = len(r_v)
            r_v.extend(dv)
            r_n.extend(dn)
            r_i.extend([x + off for x in di])

    blob = bytearray()
    buffer_views = []
    accessors = []

    def add_vec3(arr: list[tuple[float, float, float]]) -> int:
        while len(blob) % 4:
            blob.append(0)
        offset = len(blob)
        xs = [p[0] for p in arr]
        ys = [p[1] for p in arr]
        zs = [p[2] for p in arr]
        for x, y, z in arr:
            blob.extend(struct.pack("<fff", x, y, z))
        bv_idx = len(buffer_views)
        buffer_views.append({"buffer": 0, "byteOffset": offset, "byteLength": len(arr) * 12, "target": 34962})
        acc_idx = len(accessors)
        accessors.append({
            "bufferView": bv_idx,
            "componentType": 5126,
            "count": len(arr),
            "type": "VEC3",
            "min": [min(xs), min(ys), min(zs)],
            "max": [max(xs), max(ys), max(zs)],
        })
        return acc_idx

    def add_u16(arr: list[int]) -> int:
        while len(blob) % 4:
            blob.append(0)
        offset = len(blob)
        for v in arr:
            blob.extend(struct.pack("<H", v))
        bv_idx = len(buffer_views)
        buffer_views.append({"buffer": 0, "byteOffset": offset, "byteLength": len(arr) * 2, "target": 34963})
        acc_idx = len(accessors)
        accessors.append({
            "bufferView": bv_idx,
            "componentType": 5123,
            "count": len(arr),
            "type": "SCALAR",
            "min": [min(arr)],
            "max": [max(arr)],
        })
        return acc_idx

    p0_pos, p0_norm, p0_idx = add_vec3(b_v), add_vec3(b_n), add_u16(b_i)
    p1_pos, p1_norm, p1_idx = add_vec3(r_v), add_vec3(r_n), add_u16(r_i)
    while len(blob) % 4:
        blob.append(0)

    gltf = {
        "asset": {"version": "2.0", "generator": "aleph-godel-quad-glb"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0}],
        "materials": [
            {"name": "carbon", "pbrMetallicRoughness": {"baseColorFactor": list(body_rgba), "metallicFactor": 0.45, "roughnessFactor": 0.5}},
            {"name": "accent", "pbrMetallicRoughness": {"baseColorFactor": list(accent_rgba), "metallicFactor": 0.2, "roughnessFactor": 0.35}, "emissiveFactor": [accent_rgba[0]*0.35, accent_rgba[1]*0.35, accent_rgba[2]*0.35]},
        ],
        "meshes": [
            {
                "primitives": [
                    {"attributes": {"POSITION": p0_pos, "NORMAL": p0_norm}, "indices": p0_idx, "material": 0},
                    {"attributes": {"POSITION": p1_pos, "NORMAL": p1_norm}, "indices": p1_idx, "material": 1},
                ]
            }
        ],
        "buffers": [{"byteLength": len(blob)}],
        "bufferViews": buffer_views,
        "accessors": accessors,
    }
    json_bytes = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
    while len(json_bytes) % 4:
        json_bytes += b" "

    total_len = 12 + 8 + len(json_bytes) + 8 + len(blob)
    header = struct.pack("<III", 0x46546C67, 2, total_len)
    chunk0 = struct.pack("<II", len(json_bytes), 0x4E4F534A) + json_bytes
    chunk1 = struct.pack("<II", len(blob), 0x004E4942) + bytes(blob)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(header + chunk0 + chunk1)


if __name__ == "__main__":
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    build_quad_glb(ASSETS_DIR / "quad_champ_cyan.glb", (0.13, 0.83, 0.93, 1.0), (0.12, 0.13, 0.14, 1.0))
    build_quad_glb(ASSETS_DIR / "quad_gen0_crimson.glb", (0.94, 0.27, 0.27, 1.0), (0.14, 0.11, 0.11, 1.0))
    build_quad_glb(ASSETS_DIR / "quad_leica_ivory.glb", (0.96, 0.95, 0.92, 1.0), (0.20, 0.20, 0.19, 1.0))
    print("Built 3 PBR quadrotor GLB assets in", ASSETS_DIR)
