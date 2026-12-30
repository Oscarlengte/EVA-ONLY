"""GPU-skinned authentic 3D rigs for Tomori Penguin, EVA Pen Pen, Anime Misato & Asuka, and Misato's canonical 3LDK Condo."""

from __future__ import annotations

import math
import numpy as np
import pygame

from src.angel_models import SculptBuilder
from src.config import get_app_root
from src.engine3d import Mesh
from src.glb_loader import _upload_pygame_texture
from src.meshes import MeshBuilder


def _euler_to_mat3(rx: float, ry: float, rz: float) -> np.ndarray:
    """Right-handed Euler rotation R = Ry @ Rx @ Rz (matches mat4_trs convention in src/math3d.py)."""
    cx, sx = math.cos(rx), math.sin(rx)
    cy, sy = math.cos(ry), math.sin(ry)
    cz, sz = math.cos(rz), math.sin(rz)
    rx_m = np.array([[1.0, 0.0, 0.0], [0.0, cx, -sx], [0.0, sx, cx]], dtype=np.float32)
    ry_m = np.array([[cy, 0.0, sy], [0.0, 1.0, 0.0], [-sy, 0.0, cy]], dtype=np.float32)
    rz_m = np.array([[cz, -sz, 0.0], [sz, cz, 0.0], [0.0, 0.0, 1.0]], dtype=np.float32)
    return (ry_m @ rx_m @ rz_m).astype(np.float32)


def compute_skin_matrices(
    bone_parents: np.ndarray,
    bone_heads: np.ndarray,
    local_rots: dict[int, tuple[float, float, float]] | None = None,
) -> np.ndarray:
    """Compute GPU skinning palette (N, 4, 4) where rest pose (all zero rots) yields exact identity."""
    n = len(bone_parents)
    worlds = np.zeros((n, 4, 4), dtype=np.float32)
    skins = np.zeros((n, 4, 4), dtype=np.float32)
    rots = local_rots or {}
    for i in range(n):
        p = int(bone_parents[i])
        hi = bone_heads[i]
        rel = hi if p < 0 else (hi - bone_heads[p])
        loc = np.identity(4, dtype=np.float32)
        if i in rots:
            rx, ry, rz = rots[i]
            if abs(rx) > 1e-5 or abs(ry) > 1e-5 or abs(rz) > 1e-5:
                loc[:3, :3] = _euler_to_mat3(rx, ry, rz)
        loc[0, 3], loc[1, 3], loc[2, 3] = float(rel[0]), float(rel[1]), float(rel[2])
        worlds[i] = loc if p < 0 else (worlds[p] @ loc)
        inv_bind = np.identity(4, dtype=np.float32)
        inv_bind[0, 3], inv_bind[1, 3], inv_bind[2, 3] = -float(hi[0]), -float(hi[1]), -float(hi[2])
        skins[i] = worlds[i] @ inv_bind
    return skins


def _load_tex(path) -> int:
    surf = pygame.image.load(str(path)).convert_alpha()
    return _upload_pygame_texture(surf)


def _load_tomori_rig() -> dict:
    """Load exact baked 企鹅高松灯.blend model (16-bone body + 5-material anime head + 4 shape-key expressions)."""
    base_dir = get_app_root() / "assets" / "models_raw" / "tomori_penguin"
    d = np.load(base_dir / "tomori_penguin.npz", allow_pickle=False)
    tex_eye = _load_tex(base_dir / "eye.png")
    tex_face = _load_tex(base_dir / "face.png")
    tex_hair = _load_tex(base_dir / "hair.png")
    tex_body = _load_tex(base_dir / "private.png")

    b_pos = d["body_pos"]
    body_mesh = Mesh(
        b_pos,
        d["body_nrm"],
        np.ones((len(b_pos), 3), dtype=np.float32),
        uvs=d["body_uv"],
        texture_id=tex_body,
        pre_smooth=True,
        bone_ids=d["body_bids"],
        bone_weights=d["body_bwts"],
    )

    mat_tex = [tex_eye, tex_face, tex_face, tex_face, tex_hair]
    mat_outline = [0.0, 0.011, 0.0, 0.0, 0.013]
    head_meshes: dict[str, list[tuple[Mesh, float]]] = {}
    for ename in ("normal", "happy", "happy_open", "cry"):
        subs: list[tuple[Mesh, float]] = []
        for m in range(5):
            hp = d[f"head_pos_{ename}_m{m}"]
            hn = d[f"head_nrm_{ename}_m{m}"]
            huv = d[f"head_uv_m{m}"]
            bids = np.zeros((len(hp), 4), dtype=np.int32)
            bids[:, 0] = 3  # head_x bone
            bwts = np.zeros((len(hp), 4), dtype=np.float32)
            bwts[:, 0] = 1.0
            mesh = Mesh(
                hp,
                hn,
                np.ones((len(hp), 3), dtype=np.float32),
                uvs=huv,
                texture_id=mat_tex[m],
                pre_smooth=True,
                bone_ids=bids,
                bone_weights=bwts,
            )
            subs.append((mesh, mat_outline[m]))
        head_meshes[ename] = subs

    return {
        "body_mesh": body_mesh,
        "head_meshes": head_meshes,
        "bone_parents": d["bone_parents"].astype(np.int32),
        "bone_heads": d["bone_heads"].astype(np.float32),
    }


def _load_penpen_rig() -> dict:
    """Load authentic high-poly CC0 Rockhopper Penguin tuned into canonical EVA Pen Pen (6-bone GPU-skinned)."""
    base_dir = get_app_root() / "assets" / "models_raw" / "penpen"
    d = np.load(base_dir / "penpen.npz", allow_pickle=False)
    tex_main = _load_tex(base_dir / "penpen_tex.png")
    tex_tag = _load_tex(base_dir / "penpen_tag.png")

    mp = d["main_pos"]
    main_mesh = Mesh(
        mp,
        d["main_nrm"],
        np.ones((len(mp), 3), dtype=np.float32),
        uvs=d["main_uv"],
        texture_id=tex_main,
        pre_smooth=True,
        bone_ids=d["main_bids"],
        bone_weights=d["main_bwts"],
    )
    acc_mesh = Mesh(
        d["acc_pos"],
        d["acc_nrm"],
        d["acc_col"],
        pre_smooth=True,
        bone_ids=d["acc_bids"],
        bone_weights=d["acc_bwts"],
    )
    tag_mesh = Mesh(
        d["tag_pos"],
        d["tag_nrm"],
        d["tag_col"],
        uvs=d["tag_uv"],
        texture_id=tex_tag,
        pre_smooth=True,
        bone_ids=d["tag_bids"],
        bone_weights=d["tag_bwts"],
    )
    return {
        "main_mesh": main_mesh,
        "acc_mesh": acc_mesh,
        "tag_mesh": tag_mesh,
        "bone_parents": d["bone_parents"].astype(np.int32),
        "bone_heads": d["bone_heads"].astype(np.float32),
    }


def _load_patrol_char_rig(name: str) -> dict:
    """Load canonical 6-bone GPU-skinned anime Misato or Asuka rig."""
    base_dir = get_app_root() / "assets" / "models_raw" / "patrol_chars"
    d = np.load(base_dir / f"{name}.npz", allow_pickle=False)
    tex_main = _load_tex(base_dir / f"{name}_tex.png")
    mp = d["main_pos"]
    main_mesh = Mesh(
        mp,
        d["main_nrm"],
        np.ones((len(mp), 3), dtype=np.float32),
        uvs=d["main_uv"],
        texture_id=tex_main,
        pre_smooth=True,
        bone_ids=d["main_bids"],
        bone_weights=d["main_bwts"],
    )
    acc_mesh = Mesh(
        d["acc_pos"],
        d["acc_nrm"],
        d["acc_col"],
        pre_smooth=True,
        bone_ids=d["acc_bids"],
        bone_weights=d["acc_bwts"],
    )
    return {
        "main_mesh": main_mesh,
        "acc_mesh": acc_mesh,
        "bone_parents": d["bone_parents"].astype(np.int32),
        "bone_heads": d["bone_heads"].astype(np.float32),
    }


def _load_apt_props() -> dict[str, Mesh]:
    """Load all 15 baked high-poly Japanese 3LDK apartment furniture & prop meshes."""
    base_dir = get_app_root() / "assets" / "models_raw" / "apartment_props"
    props: dict[str, Mesh] = {}
    for npz in sorted(base_dir.glob("*.npz")):
        key = npz.stem
        d = np.load(npz, allow_pickle=False)
        pos = d["pos"]
        nrm = d["nrm"]
        uv = d["uv"]
        png = base_dir / f"{key}.png"
        tid = _load_tex(png) if png.exists() else None
        col = np.ones((len(pos), 3), dtype=np.float32) if tid is not None else np.full((len(pos), 3), (0.34, 0.36, 0.40), dtype=np.float32)
        props[key] = Mesh(pos, nrm, col, uvs=uv, texture_id=tid, pre_smooth=True)
    return props


def build_misato_3ldk_apartment() -> tuple[Mesh, list[tuple[float, float, float, float]]]:
    """Build canonical enlarged Evangelion Misato Katsuragi 3LDK Condo (74 x 58) with 6 rooms & cutaway walls."""
    mb = MeshBuilder()
    wall_aabbs: list[tuple[float, float, float, float]] = []

    def add_wall(cx: float, cz: float, sx: float, sz: float, h: float = 2.5, col=(0.56, 0.52, 0.45), cap_col=(0.30, 0.20, 0.14), solid: bool = True):
        mb.add_box((cx, h * 0.5, cz), (sx, h, sz), col)
        mb.add_box((cx, h + 0.08, cz), (sx + 0.10, 0.16, sz + 0.10), cap_col)
        if solid:
            wall_aabbs.append((cx - sx * 0.5, cx + sx * 0.5, cz - sz * 0.5, cz + sz * 0.5))

    # --- 1. Room Floors (74 x 58: X in [-37, 37], Z in [-29, 29]) ---
    # Living / Dining (Central LDK): warm honey hardwood
    mb.add_box((0.0, -0.25, -8.0), (30.0, 0.5, 42.0), (0.56, 0.42, 0.26))
    # Plush LDK coffee rug
    mb.add_box((0.0, 0.03, -15.5), (15.0, 0.06, 10.5), (0.64, 0.56, 0.42))
    # Kitchen (NW): crisp pale ceramic tile
    mb.add_box((-26.0, -0.25, -18.5), (22.0, 0.5, 21.0), (0.54, 0.56, 0.58))
    # Checkered subtle accent strip in kitchen
    for kx in range(-34, -16, 4):
        for kz in range(-26, -10, 4):
            if ((kx + kz) // 4) % 2 == 0:
                mb.add_box((float(kx), 0.015, float(kz)), (3.8, 0.03, 3.8), (0.48, 0.50, 0.52))
    # Bathroom / Washroom (NE): serene aqua Japanese bath tiles
    mb.add_box((26.0, -0.25, -18.5), (22.0, 0.5, 21.0), (0.42, 0.56, 0.62))
    for bx in range(18, 36, 4):
        for bz in range(-26, -10, 4):
            mb.add_box((float(bx), 0.015, float(bz)), (3.7, 0.03, 3.7), (0.36, 0.50, 0.56))
    # Shinji's Tatami Room (SW): authentic woven green tatami mats + dark borders
    mb.add_box((-26.0, -0.25, 16.0), (22.0, 0.5, 26.0), (0.42, 0.48, 0.30))
    for tx in (-31.5, -20.5):
        for tz in (9.5, 22.5):
            mb.add_box((tx, 0.025, tz), (10.2, 0.05, 11.8), (0.46, 0.52, 0.32))
            mb.add_box((tx, 0.032, tz - 5.8), (10.4, 0.06, 0.35), (0.14, 0.16, 0.12))
            mb.add_box((tx, 0.032, tz + 5.8), (10.4, 0.06, 0.35), (0.14, 0.16, 0.12))
    # Asuka's Room (SE): warm wood + bold crimson-orange accent rug
    mb.add_box((26.0, -0.25, 16.0), (22.0, 0.5, 26.0), (0.58, 0.40, 0.25))
    mb.add_box((26.0, 0.03, 16.5), (12.0, 0.06, 12.0), (0.64, 0.22, 0.20))
    # Side connecting hallways (fill Z in [-8..+3.5] between Kitchen/Shinji and Bath/Asuka seamlessly!)
    mb.add_box((-26.0, -0.25, -2.5), (22.0, 0.5, 11.5), (0.50, 0.39, 0.27))
    mb.add_box((26.0, -0.25, -2.5), (22.0, 0.5, 11.5), (0.50, 0.39, 0.27))
    # Central Hallway & Genkan Entry (South center)
    mb.add_box((0.0, -0.25, 21.0), (30.0, 0.5, 16.0), (0.48, 0.38, 0.28))
    mb.add_box((0.0, 0.02, 26.0), (11.0, 0.08, 5.2), (0.30, 0.30, 0.34))  # recessed stone genkan

    # --- 2. Outer Perimeter Walls (Height 6.4 for clean apartment enclosure + sunlit balcony!) ---
    add_wall(-37.0, 0.0, 0.8, 58.8, h=6.2, col=(0.54, 0.50, 0.44), solid=False)
    add_wall(37.0, 0.0, 0.8, 58.8, h=6.2, col=(0.54, 0.50, 0.44), solid=False)
    add_wall(-24.0, -29.0, 26.8, 0.8, h=6.2, col=(0.56, 0.52, 0.46), solid=False)
    add_wall(24.0, -29.0, 26.8, 0.8, h=6.2, col=(0.56, 0.52, 0.46), solid=False)
    # Iconic North Sliding Glass Balcony Doors (X in [-10.6, +10.6], Z = -29.0) + Tokyo-3 Sunset Balcony Deck!
    mb.add_box((0.0, 3.0, -29.0), (21.2, 6.0, 0.25), (0.68, 0.56, 0.44))  # sunset sky glass glow tint
    for gx in (-10.4, -5.2, 0.0, 5.2, 10.4):
        mb.add_box((gx, 3.0, -28.8), (0.32, 6.0, 0.45), (0.28, 0.26, 0.28))
    mb.add_box((0.0, 6.0, -28.8), (21.6, 0.45, 0.55), (0.28, 0.26, 0.28))
    # Balcony concrete deck + railing outside glass doors
    mb.add_box((0.0, -0.25, -32.2), (24.0, 0.5, 6.0), (0.44, 0.42, 0.40))
    mb.add_box((0.0, 1.5, -35.0), (24.0, 0.25, 0.35), (0.30, 0.32, 0.36))
    for rx in range(-11, 12, 2):
        mb.add_box((float(rx), 0.75, -35.0), (0.14, 1.5, 0.14), (0.30, 0.32, 0.36))
    # South Outer Wall (low front cutaway so camera looks cleanly in, plus Entry Front Door!)
    add_wall(-22.0, 29.0, 30.8, 0.8, h=1.8, col=(0.50, 0.46, 0.40), solid=False)
    add_wall(22.0, 29.0, 30.8, 0.8, h=1.8, col=(0.50, 0.46, 0.40), solid=False)
    mb.add_box((0.0, 1.4, 28.9), (6.4, 2.8, 0.5), (0.28, 0.22, 0.18))  # apartment steel entry door

    # --- 3. Low Cutaway Interior Partition Walls (Height 2.5, wide 7.5+ doorways for crystal-clear stealth & sightlines!) ---
    # Kitchen <-> LDK divider (X = -15.0, Z in [-28.5, -8.5] with wide doorway at Z in [-18..-10.5])
    add_wall(-15.0, -24.5, 0.7, 8.2, h=2.5)
    add_wall(-15.0, -8.0, 0.7, 5.2, h=2.5)
    # Kitchen <-> Shinji Hall divider (Z = -4.0, X in [-36.6, -15.0] with doorway X in [-29..-21.5])
    add_wall(-33.0, -4.0, 7.6, 0.7, h=2.5)
    add_wall(-18.2, -4.0, 6.8, 0.7, h=2.5)
    # Bath <-> LDK divider (X = +15.0, doorway Z in [-18..-10.5])
    add_wall(15.0, -24.5, 0.7, 8.2, h=2.5, col=(0.52, 0.62, 0.66))
    add_wall(15.0, -8.0, 0.7, 5.2, h=2.5, col=(0.52, 0.62, 0.66))
    # Bath <-> Asuka Hall divider (Z = -4.0, doorway X in [+21.5..+29])
    add_wall(18.2, -4.0, 6.8, 0.7, h=2.5, col=(0.52, 0.62, 0.66))
    add_wall(33.0, -4.0, 7.6, 0.7, h=2.5, col=(0.52, 0.62, 0.66))
    # Shinji's Room North shoji divider (Z = +3.5, doorway X in [-29..-21.5])
    add_wall(-33.0, 3.5, 7.6, 0.65, h=2.5, col=(0.68, 0.64, 0.54))
    add_wall(-18.2, 3.5, 6.8, 0.65, h=2.5, col=(0.68, 0.64, 0.54))
    # Shinji's Room East wall (X = -15.0, doorway Z in [+10..+18])
    add_wall(-15.0, 6.5, 0.65, 6.0, h=2.5, col=(0.68, 0.64, 0.54))
    add_wall(-15.0, 23.5, 0.65, 11.0, h=2.5, col=(0.68, 0.64, 0.54))
    # Asuka's Room North divider (Z = +3.5, doorway X in [+21.5..+29])
    add_wall(18.2, 3.5, 6.8, 0.65, h=2.5, col=(0.66, 0.56, 0.52))
    add_wall(33.0, 3.5, 7.6, 0.65, h=2.5, col=(0.66, 0.56, 0.52))
    # Asuka's Room West wall (X = +15.0, doorway Z in [+10..+18])
    add_wall(15.0, 6.5, 0.65, 6.0, h=2.5, col=(0.66, 0.56, 0.52))
    add_wall(15.0, 23.5, 0.65, 11.0, h=2.5, col=(0.66, 0.56, 0.52))

    # --- 4. Built-in Kitchen L-Counter & Decorative Posters & Shoe Rack ---
    mb.add_box((-27.5, 0.95, -26.8), (15.0, 1.9, 2.8), (0.62, 0.58, 0.52))
    mb.add_box((-27.5, 1.94, -26.8), (15.4, 0.14, 3.1), (0.72, 0.74, 0.76))
    wall_aabbs.append((-35.0, -20.0, -28.4, -25.2))
    mb.add_box((-34.8, 0.95, -18.5), (2.8, 1.9, 13.0), (0.62, 0.58, 0.52))
    mb.add_box((-34.8, 1.94, -18.5), (3.1, 0.14, 13.4), (0.72, 0.74, 0.76))
    wall_aabbs.append((-36.4, -33.2, -25.0, -12.0))
    # Framed posters on back walls (Eva red/orange/blue accents)
    mb.add_box((-22.0, 3.8, -28.5), (4.2, 2.8, 0.15), (0.82, 0.18, 0.20))
    mb.add_box((22.0, 3.8, -28.5), (3.6, 2.4, 0.15), (0.22, 0.56, 0.82))
    # Entry shoe rack (getabako) beside Genkan
    mb.add_box((-9.0, 1.0, 26.8), (4.2, 2.0, 1.4), (0.42, 0.28, 0.18))
    # Hot bath water plane inside NE bathtub (placed at bathtub center (29.5, 0, -23.0))
    mb.add_box((29.5, 1.08, -23.0), (3.5, 0.12, 1.55), (0.22, 0.68, 0.82))

    # Solid collision footprints for big furniture (matched with render_3d placements!)
    wall_aabbs.extend([
        (-17.8, -15.4, -27.8, -25.2),  # main fridge
        (-2.6, 2.6, -2.6, 2.6),        # dining table
        (-2.4, 2.4, -13.6, -11.0),     # sofa
        (-2.6, 2.6, -25.6, -23.8),     # tv stand
        (27.2, 31.8, -24.2, -21.8),    # bathtub
        (-34.2, -30.8, 19.8, 23.0),    # shinji futon
        (30.8, 34.2, 19.8, 23.0),      # asuka futon
    ])

    return mb.build(), wall_aabbs


def build_penpen_and_tomori_assets() -> dict:
    """Build GPU-skinned Tomori Penguin, EVA Pen Pen, Anime Misato & Asuka, 15 furniture props & 3LDK Condo."""
    assets: dict = {}

    # 1. Authentic GPU-skinned characters
    assets["penpen_rig"] = _load_penpen_rig()
    assets["tomori_rig"] = _load_tomori_rig()
    assets["misato_rig"] = _load_patrol_char_rig("misato")
    assets["asuka_rig"] = _load_patrol_char_rig("asuka")
    assets["shinji_rig"] = _load_patrol_char_rig("shinji")

    # 2. Enlarged canonical Misato 3LDK apartment + 15 baked high-poly furniture props!
    assets["apartment"], assets["wall_aabbs"] = build_misato_3ldk_apartment()
    assets["props"] = _load_apt_props()

    # Snowy Winter Pavilion Backdrop for BV1GPAJzAEUG Dance Stage (soft twilight snow albedo so bloom never glares!)
    mb = MeshBuilder()
    mb.add_box((0.0, -0.25, 0.0), (96.0, 0.5, 96.0), (0.28, 0.31, 0.42))
    mb.add_box((0.0, 0.04, 2.0), (8.5, 0.08, 44.0), (0.20, 0.16, 0.18))
    p_wood = (0.34, 0.22, 0.15)
    for px in (-4.8, 4.8):
        for pz in (-9.5, -14.5):
            mb.add_box((px, 3.0, pz), (0.55, 6.0, 0.55), p_wood)
    mb.add_box((0.0, 6.3, -12.0), (12.4, 0.7, 7.6), (0.36, 0.24, 0.16), taper_top=0.78)
    mb.add_box((0.0, 6.72, -12.0), (11.2, 0.25, 6.8), (0.34, 0.38, 0.48))
    mb.add_box((0.0, 1.0, -14.0), (8.6, 1.6, 0.8), (0.40, 0.26, 0.16))
    assets["snow_stage"] = mb.build()

    # Golden-red Yebisu Beer Can
    sb = SculptBuilder()
    sb.add_swept_tube([(0.0, 0.0, 0.0), (0.0, 0.96, 0.0)], [(0.36, 0.36), (0.36, 0.36)], (0.98, 0.76, 0.12), sides=14, cap_ends=True)
    sb.add_swept_tube([(0.0, 0.32, 0.0), (0.0, 0.66, 0.0)], [(0.38, 0.38), (0.38, 0.38)], (0.90, 0.16, 0.16), sides=14, cap_ends=False)
    sb.add_ellipsoid((0.0, 0.98, 0.0), 0.34, 0.06, 0.34, (0.82, 0.84, 0.88), rings=6, sectors=12)
    assets["beer_can"] = sb.build(pre_smooth=True)

    # Tomori collectible relics
    sb = SculptBuilder()
    sb.add_ellipsoid((0.0, 0.45, 0.0), 0.62, 0.36, 0.50, (0.56, 0.84, 0.98), rings=10, sectors=12)
    sb.add_ellipsoid((0.18, 0.58, 0.14), 0.22, 0.14, 0.20, (0.92, 0.98, 1.00), rings=6, sectors=8)
    assets["tomori_stone"] = sb.build(pre_smooth=True)

    mb = MeshBuilder()
    mb.add_box((0.0, 0.55, 0.0), (1.35, 0.14, 0.46), (0.96, 0.82, 0.66))
    mb.add_box((0.0, 0.62, 0.0), (0.48, 0.08, 0.38), (0.98, 0.98, 0.96))
    mb.add_box((0.0, 0.67, 0.0), (0.18, 0.04, 0.22), (0.28, 0.66, 0.96))
    assets["tomori_bandaid"] = mb.build()

    mb = MeshBuilder()
    mb.add_box((0.0, 0.55, 0.0), (0.95, 0.20, 1.25), (0.36, 0.52, 0.86))
    mb.add_box((0.04, 0.55, 0.0), (0.86, 0.14, 1.18), (0.96, 0.95, 0.90))
    mb.add_box((-0.44, 0.55, 0.0), (0.12, 0.22, 1.26), (0.22, 0.34, 0.64))
    assets["tomori_notebook"] = mb.build()

    return assets
