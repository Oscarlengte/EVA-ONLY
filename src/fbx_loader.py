"""Pure-Python binary FBX 7.x (7100..7700) mesh & skeletal cluster loader using struct + zlib + NumPy."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import struct
import zlib
import numpy as np
import pygame

from src.engine3d import Mesh
from src.glb_loader import _upload_pygame_texture


@dataclass
class FBXNode:
    name: str
    props: list = field(default_factory=list)
    children: list["FBXNode"] = field(default_factory=list)

    def child(self, name: str) -> "FBXNode | None":
        for c in self.children:
            if c.name == name:
                return c
        return None

    def children_named(self, name: str) -> list["FBXNode"]:
        return [c for c in self.children if c.name == name]


def _read_prop(data: bytes, pos: int) -> tuple[object, int]:
    tc = chr(data[pos])
    pos += 1
    if tc == "Y":
        return struct.unpack_from("<h", data, pos)[0], pos + 2
    if tc == "C":
        return bool(data[pos]), pos + 1
    if tc == "I":
        return struct.unpack_from("<i", data, pos)[0], pos + 4
    if tc == "F":
        return struct.unpack_from("<f", data, pos)[0], pos + 4
    if tc == "D":
        return struct.unpack_from("<d", data, pos)[0], pos + 8
    if tc == "L":
        return struct.unpack_from("<q", data, pos)[0], pos + 8
    if tc in ("S", "R"):
        ln = struct.unpack_from("<I", data, pos)[0]
        pos += 4
        raw = data[pos : pos + ln]
        return (raw.decode("utf-8", errors="ignore") if tc == "S" else raw), pos + ln
    if tc in ("f", "d", "l", "i", "b"):
        arr_len, enc, comp_len = struct.unpack_from("<III", data, pos)
        pos += 12
        raw = data[pos : pos + comp_len]
        pos += comp_len
        if enc == 1:
            raw = zlib.decompress(raw)
        dt = {"f": np.float32, "d": np.float64, "l": np.int64, "i": np.int32, "b": np.uint8}[tc]
        return np.frombuffer(raw, dtype=dt, count=arr_len), pos
    raise ValueError(f"Unknown FBX property type: {tc!r} at {pos - 1}")


def parse_binary_fbx(path: Path | str) -> list[FBXNode]:
    data = Path(path).read_bytes()
    if not data.startswith(b"Kaydara FBX Binary  \x00"):
        raise ValueError(f"Not a binary FBX file: {path}")
    version = struct.unpack_from("<I", data, 23)[0]
    is_64 = version >= 7500
    hdr_fmt = "<QQQB" if is_64 else "<IIIB"
    hdr_size = struct.calcsize(hdr_fmt)
    null_size = 25 if is_64 else 13

    def read_node(pos: int) -> tuple[FBXNode | None, int]:
        end_off, num_props, prop_list_len, name_len = struct.unpack_from(hdr_fmt, data, pos)
        pos += hdr_size
        if end_off == 0:
            return None, pos
        name = data[pos : pos + name_len].decode("utf-8", errors="ignore")
        pos += name_len
        props = []
        for _ in range(num_props):
            val, pos = _read_prop(data, pos)
            props.append(val)
        children = []
        if pos < end_off:
            while pos < end_off - null_size:
                ch, pos = read_node(pos)
                if ch is None:
                    break
                children.append(ch)
            pos = end_off
        return FBXNode(name, props, children), pos

    pos = 27
    roots: list[FBXNode] = []
    while pos < len(data) - null_size:
        nd, pos = read_node(pos)
        if nd is None:
            break
        roots.append(nd)
    return roots


def load_fbx_mesh(
    path: Path | str,
    texture_path: Path | str | None = None,
    target_height: float | None = 11.0,
    rotate_x_deg: float = 0.0,
    rotate_y_deg: float = 0.0,
) -> tuple[Mesh, dict]:
    """Load geometry from a binary FBX 7.x file into an OpenGL Mesh + metadata summary."""
    roots = parse_binary_fbx(path)
    objects = next((r for r in roots if r.name == "Objects"), None)
    if objects is None:
        raise ValueError(f"No Objects section in {path}")

    all_pos, all_nrm, all_uv = [], [], []
    geo_names = []

    for geom in objects.children_named("Geometry"):
        if len(geom.props) >= 3 and geom.props[2] != "Mesh":
            continue
        v_node = geom.child("Vertices")
        i_node = geom.child("PolygonVertexIndex")
        if not v_node or not i_node:
            continue
        verts = np.asarray(v_node.props[0], dtype=np.float32).reshape(-1, 3)
        pvi = np.asarray(i_node.props[0], dtype=np.int32)
        geo_names.append(str(geom.props[1]) if len(geom.props) > 1 else "mesh")

        # Extract optional UV layer
        uv_arr = None
        uv_idx_arr = None
        uv_mapping = "ByPolygonVertex"
        l_uv = geom.child("LayerElementUV")
        if l_uv:
            uv_n = l_uv.child("UV")
            uvi_n = l_uv.child("UVIndex")
            map_n = l_uv.child("MappingInformationType")
            if map_n and map_n.props:
                uv_mapping = str(map_n.props[0])
            if uv_n and uv_n.props:
                uv_arr = np.asarray(uv_n.props[0], dtype=np.float32).reshape(-1, 2)
            if uvi_n and uvi_n.props:
                uv_idx_arr = np.asarray(uvi_n.props[0], dtype=np.int32)

        # Triangulate polygons (negative index bitwise ~idx marks polygon end)
        tri_v_idx = []
        tri_pv_idx = []
        poly_v = []
        poly_pv = []
        for pv_i, raw_idx in enumerate(pvi):
            end = raw_idx < 0
            vi = (~raw_idx) if end else int(raw_idx)
            poly_v.append(vi)
            poly_pv.append(pv_i)
            if end:
                if len(poly_v) >= 3:
                    for k in range(1, len(poly_v) - 1):
                        tri_v_idx.extend([poly_v[0], poly_v[k], poly_v[k + 1]])
                        tri_pv_idx.extend([poly_pv[0], poly_pv[k], poly_pv[k + 1]])
                poly_v.clear()
                poly_pv.clear()

        if not tri_v_idx:
            continue

        tv = np.array(tri_v_idx, dtype=np.int64)
        tpv = np.array(tri_pv_idx, dtype=np.int64)
        p_tri = verts[tv]

        # Compute crisp smooth vertex normals from faces
        tris = p_tri.reshape(-1, 3, 3)
        fn = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
        acc = np.zeros_like(verts, dtype=np.float32)
        np.add.at(acc, tv.reshape(-1, 3)[:, 0], fn)
        np.add.at(acc, tv.reshape(-1, 3)[:, 1], fn)
        np.add.at(acc, tv.reshape(-1, 3)[:, 2], fn)
        al = np.linalg.norm(acc, axis=1, keepdims=True)
        acc = np.where(al > 1e-7, acc / np.maximum(al, 1e-7), np.array([0.0, 1.0, 0.0], dtype=np.float32))
        n_tri = acc[tv]

        # Map UVs (flip V for OpenGL/Pygame top-down texture coordinates)
        if uv_arr is not None:
            if uv_idx_arr is not None and len(uv_idx_arr) > int(tpv.max()):
                u_tri = uv_arr[uv_idx_arr[tpv]].copy()
            elif uv_mapping == "ByVertice" and len(uv_arr) > int(tv.max()):
                u_tri = uv_arr[tv].copy()
            elif len(uv_arr) > int(tpv.max()):
                u_tri = uv_arr[tpv].copy()
            else:
                u_tri = np.zeros((len(p_tri), 2), dtype=np.float32)
            u_tri[:, 1] = 1.0 - u_tri[:, 1]
        else:
            u_tri = np.zeros((len(p_tri), 2), dtype=np.float32)

        all_pos.append(p_tri)
        all_nrm.append(n_tri)
        all_uv.append(u_tri)

    if not all_pos:
        raise ValueError(f"No mesh geometry in FBX: {path}")

    pos = np.vstack(all_pos).astype(np.float32)
    nrm = np.vstack(all_nrm).astype(np.float32)
    uv = np.vstack(all_uv).astype(np.float32)

    if abs(rotate_x_deg) > 1e-3:
        r = np.deg2rad(rotate_x_deg)
        c, s = float(np.cos(r)), float(np.sin(r))
        rx = np.array([[1, 0, 0], [0, c, -s], [0, s, c]], dtype=np.float32)
        pos = pos @ rx.T
        nrm = nrm @ rx.T
    if abs(rotate_y_deg) > 1e-3:
        r = np.deg2rad(rotate_y_deg)
        c, s = float(np.cos(r)), float(np.sin(r))
        ry = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]], dtype=np.float32)
        pos = pos @ ry.T
        nrm = nrm @ ry.T

    pmin, pmax = pos.min(axis=0), pos.max(axis=0)
    pos[:, 0] -= (pmin[0] + pmax[0]) * 0.5
    pos[:, 2] -= (pmin[2] + pmax[2]) * 0.5
    pos[:, 1] -= pmin[1]
    if target_height is not None:
        h = max(float(pmax[1] - pmin[1]), 1e-4)
        pos *= (target_height / h)

    tex_id = None
    if texture_path and Path(texture_path).exists():
        surf = pygame.image.load(str(texture_path)).convert_alpha()
        tex_id = _upload_pygame_texture(surf)

    col = np.ones((len(pos), 3), dtype=np.float32) * (1.0 if tex_id else 0.72)
    mesh = Mesh(pos, nrm, col, uvs=uv, texture_id=tex_id, pre_smooth=True)
    meta = {
        "triangles": len(pos) // 3,
        "geometries": geo_names,
        "bones": len([m for m in objects.children_named("Model") if len(m.props) >= 3 and m.props[2] == "LimbNode"]),
        "extents": (pos.max(axis=0) - pos.min(axis=0)).tolist(),
    }
    return mesh, meta
