"""Fast zero-dependency glTF 2.0 (.glb) 3D model loader with embedded textures and vectorized smooth normals."""

from __future__ import annotations

import io
import json
import math
from pathlib import Path
import struct
import numpy as np
from OpenGL.GL import (
    GL_CLAMP_TO_EDGE,
    GL_LINEAR,
    GL_LINEAR_MIPMAP_LINEAR,
    GL_REPEAT,
    GL_RGBA,
    GL_TEXTURE_2D,
    GL_TEXTURE_MAG_FILTER,
    GL_TEXTURE_MIN_FILTER,
    GL_TEXTURE_WRAP_S,
    GL_TEXTURE_WRAP_T,
    GL_UNSIGNED_BYTE,
    glBindTexture,
    glGenTextures,
    glGenerateMipmap,
    glTexImage2D,
    glTexParameteri,
)
import pygame

from src.engine3d import Mesh


_COMP_DTYPE = {
    5120: np.int8,
    5121: np.uint8,
    5122: np.int16,
    5123: np.uint16,
    5125: np.uint32,
    5126: np.float32,
}

_TYPE_COUNT = {
    "SCALAR": 1,
    "VEC2": 2,
    "VEC3": 3,
    "VEC4": 4,
    "MAT4": 16,
}


def _quat_to_mat4(q) -> np.ndarray:
    x, y, z, w = float(q[0]), float(q[1]), float(q[2]), float(q[3])
    m = np.identity(4, dtype=np.float32)
    m[0, 0] = 1 - 2 * (y * y + z * z)
    m[0, 1] = 2 * (x * y - z * w)
    m[0, 2] = 2 * (x * z + y * w)
    m[1, 0] = 2 * (x * y + z * w)
    m[1, 1] = 1 - 2 * (x * x + z * z)
    m[1, 2] = 2 * (y * z - x * w)
    m[2, 0] = 2 * (x * z - y * w)
    m[2, 1] = 2 * (y * z + x * w)
    m[2, 2] = 1 - 2 * (x * x + y * y)
    return m


def _node_local_matrix(node: dict) -> np.ndarray:
    if "matrix" in node:
        # glTF matrices are column-major
        return np.array(node["matrix"], dtype=np.float32).reshape(4, 4).T
    t = node.get("translation", [0.0, 0.0, 0.0])
    r = node.get("rotation", [0.0, 0.0, 0.0, 1.0])
    s = node.get("scale", [1.0, 1.0, 1.0])
    mt = np.identity(4, dtype=np.float32)
    mt[0, 3], mt[1, 3], mt[2, 3] = t[0], t[1], t[2]
    mr = _quat_to_mat4(r)
    ms = np.diag([s[0], s[1], s[2], 1.0]).astype(np.float32)
    return (mt @ mr @ ms).astype(np.float32)


def _read_accessor(gltf: dict, bin_blob: bytes, acc_idx: int) -> np.ndarray:
    acc = gltf["accessors"][acc_idx]
    bv = gltf["bufferViews"][acc["bufferView"]]
    comp_dt = np.dtype(_COMP_DTYPE[acc["componentType"]])
    n_comp = _TYPE_COUNT[acc["type"]]
    count = acc["count"]
    byte_off = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
    byte_stride = bv.get("byteStride", 0)
    elem_bytes = comp_dt.itemsize * n_comp

    if byte_stride == 0 or byte_stride == elem_bytes:
        arr = np.frombuffer(bin_blob, dtype=comp_dt, count=count * n_comp, offset=byte_off)
        return arr.reshape(count, n_comp) if n_comp > 1 else arr.copy()

    out = np.empty((count, n_comp), dtype=comp_dt)
    for i in range(count):
        off = byte_off + i * byte_stride
        out[i] = np.frombuffer(bin_blob, dtype=comp_dt, count=n_comp, offset=off)
    return out if n_comp > 1 else out.reshape(count)


def _upload_pygame_texture(surf: pygame.Surface) -> int:
    w, h = surf.get_size()
    raw = pygame.image.tobytes(surf, "RGBA", False)
    tid = glGenTextures(1)
    glBindTexture(GL_TEXTURE_2D, tid)
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR_MIPMAP_LINEAR)
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR)
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_REPEAT)
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_REPEAT)
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, w, h, 0, GL_RGBA, GL_UNSIGNED_BYTE, raw)
    glGenerateMipmap(GL_TEXTURE_2D)
    glBindTexture(GL_TEXTURE_2D, 0)
    return int(tid)


def load_glb_mesh(
    path: Path | str,
    target_height: float | None = None,
    center_xz: bool = True,
    ground_y: bool = True,
    rotate_y_deg: float = 0.0,
    recolor_eva01: bool = False,
) -> Mesh:
    """Load a binary glTF 2.0 (.glb) file into an OpenGL cel-shaded Mesh with embedded texture."""
    data = Path(path).read_bytes()
    magic, version, _total_len = struct.unpack_from("<4sII", data, 0)
    if magic != b"glTF" or version != 2:
        raise ValueError(f"Unsupported GLB file: {path}")

    offset = 12
    gltf = None
    bin_blob = b""
    while offset < len(data):
        chunk_len, chunk_type = struct.unpack_from("<I4s", data, offset)
        offset += 8
        chunk_data = data[offset : offset + chunk_len]
        offset += chunk_len
        if chunk_type == b"JSON":
            gltf = json.loads(chunk_data.decode("utf-8"))
        elif chunk_type == b"BIN\x00":
            bin_blob = chunk_data

    if gltf is None:
        raise ValueError(f"Missing JSON chunk in {path}")

    # Walk scene graph to collect (mesh_idx, world_matrix)
    nodes = gltf.get("nodes", [])
    scenes = gltf.get("scenes", [])
    root_indices = scenes[gltf.get("scene", 0)].get("nodes", []) if scenes else list(range(len(nodes)))

    mesh_instances: list[tuple[int, np.ndarray]] = []

    def visit(n_idx: int, parent_m: np.ndarray) -> None:
        node = nodes[n_idx]
        world_m = (parent_m @ _node_local_matrix(node)).astype(np.float32)
        if "mesh" in node:
            mesh_instances.append((node["mesh"], world_m))
        for ch in node.get("children", []):
            visit(ch, world_m)

    ident = np.identity(4, dtype=np.float32)
    for r in root_indices:
        visit(r, ident)

    all_pos = []
    all_nrm = []
    all_col = []
    all_uv = []
    chosen_tex_id: int | None = None
    materials = gltf.get("materials", [])
    textures = gltf.get("textures", [])
    images = gltf.get("images", [])

    for mesh_idx, world_m in mesh_instances:
        mesh_def = gltf["meshes"][mesh_idx]
        nrm_m = np.linalg.inv(world_m[:3, :3]).T if abs(np.linalg.det(world_m[:3, :3])) > 1e-8 else np.identity(3, dtype=np.float32)

        for prim in mesh_def.get("primitives", []):
            if prim.get("mode", 4) != 4:
                continue  # TRIANGLES only
            attrs = prim["attributes"]
            if "POSITION" not in attrs:
                continue

            pos_raw = _read_accessor(gltf, bin_blob, attrs["POSITION"]).astype(np.float32)
            n_verts = len(pos_raw)

            if "NORMAL" in attrs:
                nrm_raw = _read_accessor(gltf, bin_blob, attrs["NORMAL"]).astype(np.float32)
            else:
                nrm_raw = np.tile(np.array([0.0, 1.0, 0.0], dtype=np.float32), (n_verts, 1))

            if "TEXCOORD_0" in attrs:
                uv_raw = _read_accessor(gltf, bin_blob, attrs["TEXCOORD_0"]).astype(np.float32)
            else:
                uv_raw = np.zeros((n_verts, 2), dtype=np.float32)

            # Material base color & texture
            base_col = np.array([0.85, 0.85, 0.90], dtype=np.float32)
            mat_idx = prim.get("material")
            if mat_idx is not None and mat_idx < len(materials):
                pbr = materials[mat_idx].get("pbrMetallicRoughness", {})
                bcf = pbr.get("baseColorFactor")
                if bcf:
                    base_col = np.array(bcf[:3], dtype=np.float32)
                if chosen_tex_id is None and "baseColorTexture" in pbr:
                    tex_idx = pbr["baseColorTexture"]["index"]
                    if tex_idx < len(textures):
                        src_idx = textures[tex_idx].get("source")
                        if src_idx is not None and src_idx < len(images):
                            img_def = images[src_idx]
                            if "bufferView" in img_def:
                                bv = gltf["bufferViews"][img_def["bufferView"]]
                                off = bv.get("byteOffset", 0)
                                img_bytes = bin_blob[off : off + bv["byteLength"]]
                                try:
                                    surf = pygame.image.load(io.BytesIO(img_bytes)).convert_alpha()
                                    if recolor_eva01:
                                        surf = _recolor_surface_eva01(surf)
                                    chosen_tex_id = _upload_pygame_texture(surf)
                                except Exception:
                                    pass

            if "COLOR_0" in attrs:
                c_raw = _read_accessor(gltf, bin_blob, attrs["COLOR_0"]).astype(np.float32)
                if c_raw.max() > 1.5:
                    c_raw = c_raw / 255.0
                col_raw = c_raw[:, :3] * base_col
            else:
                col_raw = np.tile(base_col, (n_verts, 1))

            # Transform positions & normals
            ones = np.ones((n_verts, 1), dtype=np.float32)
            p_world = (np.hstack([pos_raw, ones]) @ world_m.T)[:, :3]
            n_world = nrm_raw @ nrm_m.T
            n_len = np.linalg.norm(n_world, axis=1, keepdims=True)
            n_world = np.where(n_len > 1e-6, n_world / np.maximum(n_len, 1e-6), np.array([0.0, 1.0, 0.0], dtype=np.float32))

            if "indices" in prim:
                idx = _read_accessor(gltf, bin_blob, prim["indices"]).astype(np.int64).reshape(-1)
                p_tri = p_world[idx]
                n_tri = n_world[idx]
                c_tri = col_raw[idx]
                uv_tri = uv_raw[idx]
            else:
                p_tri, n_tri, c_tri, uv_tri = p_world, n_world, col_raw, uv_raw

            # Recompute geometric normals if source normals were missing
            if "NORMAL" not in attrs and len(p_tri) >= 3:
                tris = p_tri.reshape(-1, 3, 3)
                fn = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
                fl = np.linalg.norm(fn, axis=1, keepdims=True)
                fn = np.where(fl > 1e-6, fn / np.maximum(fl, 1e-6), np.array([0.0, 1.0, 0.0], dtype=np.float32))
                n_tri = np.repeat(fn, 3, axis=0)

            all_pos.append(p_tri)
            all_nrm.append(n_tri)
            all_col.append(c_tri)
            all_uv.append(uv_tri)

    if not all_pos:
        raise ValueError(f"No triangle primitives found in {path}")

    pos = np.vstack(all_pos).astype(np.float32)
    nrm = np.vstack(all_nrm).astype(np.float32)
    col = np.vstack(all_col).astype(np.float32)
    uv = np.vstack(all_uv).astype(np.float32)

    # Optional Y rotation to align forward axis with +Z
    if abs(rotate_y_deg) > 1e-3:
        rad = math.radians(rotate_y_deg)
        c, s = math.cos(rad), math.sin(rad)
        ry = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]], dtype=np.float32)
        pos = pos @ ry.T
        nrm = nrm @ ry.T

    # Normalize center & scale
    pmin = pos.min(axis=0)
    pmax = pos.max(axis=0)
    if center_xz:
        pos[:, 0] -= (pmin[0] + pmax[0]) * 0.5
        pos[:, 2] -= (pmin[2] + pmax[2]) * 0.5
    if ground_y:
        pos[:, 1] -= pmin[1]
    if target_height is not None:
        cur_h = max(float(pmax[1] - pmin[1]), 1e-4)
        pos *= (target_height / cur_h)

    return Mesh(pos, nrm, col, uvs=uv, texture_id=chosen_tex_id, pre_smooth=True)


def _recolor_surface_eva01(surf: pygame.Surface) -> pygame.Surface:
    """Remap generic mecha diffuse texture into iconic EVA-01 Purple + Neon Green + Dark Armor + Orange accents."""
    out = surf.copy()
    rgb = pygame.surfarray.pixels3d(out).astype(np.float32) / 255.0
    r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    sat = np.maximum(np.maximum(r, g), b) - np.minimum(np.minimum(r, g), b)

    # Map bright primary armor -> EVA-01 Royal Purple; accent bright saturated -> Acid Neon Green;
    # warm accents -> EVA Orange; dark joints -> Matte Carbon Black
    is_dark = lum < 0.26
    is_accent = (sat > 0.28) & (lum > 0.35)
    is_warm = is_accent & (r > b + 0.15)
    is_cool_accent = is_accent & (~is_warm)

    nr = np.where(is_dark, lum * 0.65, np.where(is_warm, 0.98, np.where(is_cool_accent, 0.22, 0.44 * lum + 0.18)))
    ng = np.where(is_dark, lum * 0.62, np.where(is_warm, 0.44, np.where(is_cool_accent, 0.96, 0.19 * lum + 0.06)))
    nb = np.where(is_dark, lum * 0.85, np.where(is_warm, 0.08, np.where(is_cool_accent, 0.34, 0.72 * lum + 0.24)))

    res = np.stack([nr, ng, nb], axis=2)
    pygame.surfarray.pixels3d(out)[:] = np.clip(res * 255.0, 0, 255).astype(np.uint8)
    return out
