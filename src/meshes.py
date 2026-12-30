"""Master 3D asset loader: Authentic 25.5K-tri 78-bone EVA-01, Sculpted Angels & High-Poly Tokyo-3 City."""

from __future__ import annotations

import math
from pathlib import Path
import numpy as np

from src.angel_models import (
    SculptBuilder,
    build_authentic_12th_angel,
    build_authentic_anti_universe,
    build_authentic_bardiel,
    build_authentic_eva13,
    build_authentic_ramiel,
    build_authentic_sachiel,
    build_authentic_zeruel,
)
from src.animator import SkinnedRig, load_skinned_eva01_fbx
from src.config import EVA_BLACK, EVA_GREEN, EVA_ORANGE, EVA_STEEL, EVA_UNITS, get_app_root
from src.engine3d import Mesh
from src.extra_meshes import build_extra_mode_meshes
from src.glb_loader import _upload_pygame_texture, load_glb_mesh
from src.maps import build_all_map_meshes
from src.math3d import mat4_trs
import pygame

MODELS_DIR = get_app_root() / "assets" / "models"
MODELS_RAW_DIR = get_app_root() / "assets" / "models_raw"

# Global V5 Easter Egg Filter: mounts Tomori Penguin's signature ahoge + Haneoka bow on ALL EVAs & Angels!
_AHOGE_FILTER_ACTIVE: bool = False


def set_ahoge_filter(enabled: bool) -> None:
    global _AHOGE_FILTER_ACTIVE
    _AHOGE_FILTER_ACTIVE = bool(enabled)


def is_ahoge_filter_active() -> bool:
    return _AHOGE_FILTER_ACTIVE


class MeshBuilder:
    """Lightweight helper for simple VFX & environment meshes."""

    def __init__(self) -> None:
        self.pos: list[list[float]] = []
        self.nrm: list[list[float]] = []
        self.col: list[list[float]] = []

    def add_tri(self, a, b, c, color) -> None:
        va = np.asarray(a, dtype=np.float32)
        vb = np.asarray(b, dtype=np.float32)
        vc = np.asarray(c, dtype=np.float32)
        n = np.cross(vb - va, vc - va)
        ln = float(np.linalg.norm(n))
        n = (n / ln) if ln > 1e-7 else np.array([0.0, 1.0, 0.0], dtype=np.float32)
        for v in (va, vb, vc):
            self.pos.append([float(v[0]), float(v[1]), float(v[2])])
            self.nrm.append([float(n[0]), float(n[1]), float(n[2])])
            self.col.append([float(color[0]), float(color[1]), float(color[2])])

    def add_quad(self, a, b, c, d, color) -> None:
        self.add_tri(a, b, c, color)
        self.add_tri(a, c, d, color)

    def add_box(self, center, size, color, taper_top: float = 1.0) -> None:
        cx, cy, cz = center
        hx, hy, hz = size[0] * 0.5, size[1] * 0.5, size[2] * 0.5
        tx, tz = hx * taper_top, hz * taper_top
        p000, p100, p101, p001 = (cx - hx, cy - hy, cz - hz), (cx + hx, cy - hy, cz - hz), (cx + hx, cy - hy, cz + hz), (cx - hx, cy - hy, cz + hz)
        p010, p110, p111, p011 = (cx - tx, cy + hy, cz - tz), (cx + tx, cy + hy, cz - tz), (cx + tx, cy + hy, cz + tz), (cx - tx, cy + hy, cz + tz)
        self.add_quad(p001, p101, p111, p011, color)
        self.add_quad(p100, p000, p010, p110, color)
        self.add_quad(p101, p100, p110, p111, color)
        self.add_quad(p000, p001, p011, p010, color)
        self.add_quad(p011, p111, p110, p010, color)
        self.add_quad(p000, p100, p101, p001, color)

    def add_prism_y(self, center, radius_bot, radius_top, height, sides, color) -> None:
        cx, cy, cz = center
        y0, y1 = cy - height * 0.5, cy + height * 0.5
        bot, top = [], []
        for i in range(sides):
            ang = 2.0 * math.pi * i / sides
            ca, sa = math.cos(ang), math.sin(ang)
            bot.append((cx + radius_bot * ca, y0, cz + radius_bot * sa))
            top.append((cx + radius_top * ca, y1, cz + radius_top * sa))
        for i in range(sides):
            j = (i + 1) % sides
            self.add_quad(bot[i], bot[j], top[j], top[i], color)
            if radius_top > 1e-4:
                self.add_tri((cx, y1, cz), top[i], top[j], color)
            if radius_bot > 1e-4:
                self.add_tri((cx, y0, cz), bot[j], bot[i], color)

    def add_sphere(self, center, radius, color, rings: int = 10, sectors: int = 16) -> None:
        cx, cy, cz = center
        pts = []
        for r in range(rings + 1):
            phi = math.pi * r / rings
            y = cy + radius * math.cos(phi)
            sr = radius * math.sin(phi)
            row = []
            for s in range(sectors):
                theta = 2.0 * math.pi * s / sectors
                row.append((cx + sr * math.cos(theta), y, cz + sr * math.sin(theta)))
            pts.append(row)
        for r in range(rings):
            for s in range(sectors):
                ns = (s + 1) % sectors
                a, b, c, d = pts[r][s], pts[r][ns], pts[r + 1][ns], pts[r + 1][s]
                if r != 0:
                    self.add_tri(a, d, b, color)
                if r != rings - 1:
                    self.add_tri(b, d, c, color)

    def build(self) -> Mesh:
        return Mesh(
            np.array(self.pos, dtype=np.float32),
            np.array(self.nrm, dtype=np.float32),
            np.array(self.col, dtype=np.float32),
        )


def build_spear_of_longinus() -> Mesh:
    """Sculpt iconic crimson double-helix Spear of Longinus (双螺旋缠绕红枪身 + 巨型双叉枪尖), pointing +Z."""
    sb = SculptBuilder()
    crimson = (0.86, 0.08, 0.14)
    crimson_bright = (1.00, 0.22, 0.28)
    crimson_dark = (0.52, 0.04, 0.09)

    # Twin intertwined helical shafts from z = -5.8 to z = +2.8 (3.2 full twists!)
    steps = 36
    for phase_off in (0.0, math.pi):
        pts, rads = [], []
        for i in range(steps):
            t = i / (steps - 1)
            z = -5.8 + t * 8.6
            ang = t * math.pi * 6.4 + phase_off
            hel_r = 0.14 + 0.12 * math.sin(t * math.pi)
            pts.append((math.cos(ang) * hel_r, math.sin(ang) * hel_r, z))
            thick = 0.16 * (0.65 + 0.55 * t)
            rads.append((thick, thick))
        sb.add_swept_tube(pts, rads, crimson if phase_off == 0.0 else crimson_dark, sides=10, cap_ends=True)

    # Iconic twin sweeping curved fork prongs splitting at z = +2.6 -> sharp points at z = +9.8!
    for side in (-1.0, 1.0):
        prong_pts = [
            (side * 0.14, 0.0, 2.5),
            (side * 0.72, 0.0, 3.6),
            (side * 1.12, 0.0, 5.2),
            (side * 0.98, 0.0, 7.1),
            (side * 0.52, 0.0, 8.8),
            (side * 0.24, 0.0, 10.2),
        ]
        prong_rads = [(0.24, 0.18), (0.28, 0.18), (0.24, 0.15), (0.18, 0.12), (0.10, 0.08), (0.02, 0.02)]
        sb.add_swept_tube(prong_pts, prong_rads, crimson_bright, sides=10, cap_ends=True)

    return sb.build(pre_smooth=True)


def build_spear_of_cassius() -> Mesh:
    """Sculpt iconic golden-crimson twisted Spear of Cassius (卡西乌斯之枪 — 单尖螺旋希望之枪), pointing +Z."""
    sb = SculptBuilder()
    gold = (1.00, 0.78, 0.26)
    crimson = (0.94, 0.16, 0.24)
    steps = 36
    # Twin golden-crimson braided helical shafts converging into one razor lance blade!
    for phase_off, col in ((0.0, gold), (math.pi, crimson)):
        pts, rads = [], []
        for i in range(steps):
            t = i / (steps - 1)
            z = -5.6 + t * 14.8
            ang = t * math.pi * 8.0 + phase_off
            hel_r = (0.18 if t < 0.72 else 0.18 * (1.0 - (t - 0.72) / 0.28)) * math.sin(max(0.05, t) * math.pi)
            pts.append((math.cos(ang) * hel_r, math.sin(ang) * hel_r, z))
            thick = 0.20 * (1.0 - 0.85 * max(0.0, t - 0.65) / 0.35)
            rads.append((thick, thick))
        sb.add_swept_tube(pts, rads, col, sides=10, cap_ends=True)
    # Sleek tapered central golden-crimson spearhead tip (+5.4 -> +10.6)
    sb.add_swept_tube(
        [(0.0, 0.0, 5.2), (0.0, 0.0, 7.6), (0.0, 0.0, 9.4), (0.0, 0.0, 10.8)],
        [(0.32, 0.14), (0.24, 0.10), (0.11, 0.05), (0.01, 0.01)],
        gold,
        sides=8,
        cap_ends=True,
    )
    return sb.build(pre_smooth=True)


def build_positron_rifle() -> Mesh:
    """Build iconic Operation Yashima Positron Sniper Rifle (屋岛作战阳电子狙击步枪), pointing +Z."""
    mb = MeshBuilder()
    steel = (0.18, 0.21, 0.28)
    dark = (0.09, 0.10, 0.14)
    coil_cyan = (0.25, 0.85, 1.00)
    # Heavy rear superconducting receiver & shoulder stock
    mb.add_box((0.0, 0.05, 0.8), (0.48, 0.78, 2.4), steel)
    mb.add_box((0.0, -0.35, -0.3), (0.40, 0.50, 1.4), dark)
    # Long twin superconducting accelerator rails extending to z = 6.6
    mb.add_box((-0.18, 0.14, 3.8), (0.14, 0.34, 4.8), steel)
    mb.add_box((0.18, 0.14, 3.8), (0.14, 0.34, 4.8), steel)
    mb.add_box((0.0, 0.14, 6.35), (0.52, 0.44, 0.42), dark)  # magnetic collimator muzzle
    # Glowing cobalt-cyan high-energy capacitor coils between rails
    for cz in (2.2, 3.0, 3.8, 4.6, 5.4):
        mb.add_box((0.0, 0.14, cz), (0.30, 0.26, 0.22), coil_cyan)
    # Large NERV optical target acquisition scope on top
    mb.add_box((0.0, 0.62, 1.4), (0.24, 0.30, 1.85), dark)
    mb.add_box((0.0, 0.62, 2.38), (0.28, 0.28, 0.18), EVA_ORANGE)
    # Power grid high-voltage conduit block on left flank
    mb.add_box((0.36, 0.02, 1.0), (0.26, 0.44, 1.45), EVA_ORANGE)
    return mb.build()


def build_eva01_assets() -> tuple[SkinnedRig, dict[str, int | None], dict[str, Mesh]]:
    """Load authentic 25.5K-tri 78-bone EVA rig + EVA-01/00/02 textures + weapons (Rifle, Knife, Positron, Longinus)."""
    fbx_path = MODELS_RAW_DIR / "Robot_eva_02.fbx"
    tex_path = MODELS_RAW_DIR / "T_EVA_v2_DIFF.png"
    rig = load_skinned_eva01_fbx(fbx_path, tex_path, target_height=11.4)

    # Load dedicated GPU textures for playable EVAs (01/00/02/08) AND 78-bone Boss EVAs (03/13/Anti-Universe)!
    unit_textures: dict[str, int | None] = {"eva01": rig.mesh.texture_id}
    for uid in ("eva00", "eva02", "eva08"):
        tp = MODELS_RAW_DIR / EVA_UNITS[uid]["tex_file"]
        if tp.exists():
            surf = pygame.image.load(str(tp)).convert_alpha()
            unit_textures[uid] = _upload_pygame_texture(surf)
        else:
            unit_textures[uid] = rig.mesh.texture_id
    for bkey, bfile in (("boss_eva03", "T_EVA03_DIFF.png"), ("boss_eva13", "T_EVA13_DIFF.png"), ("boss_anti", "T_ANTI_EVA_DIFF.png")):
        tp = MODELS_RAW_DIR / bfile
        if tp.exists():
            surf = pygame.image.load(str(tp)).convert_alpha()
            unit_textures[bkey] = _upload_pygame_texture(surf)
        else:
            unit_textures[bkey] = rig.mesh.texture_id

    # Generate dedicated scarred-crimson & glowing neon-green vein texture for EVA-02 THE BEAST!
    tp_02 = MODELS_RAW_DIR / EVA_UNITS["eva02"]["tex_file"]
    if tp_02.exists():
        try:
            s02 = pygame.image.load(str(tp_02)).convert_alpha()
            arr = pygame.surfarray.array3d(s02).astype(np.float32)
            r_c, g_c, b_c = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
            # Bright orange/yellow/white trim -> blazing radioactive neon-green Beast veins!
            is_trim = ((r_c > 155) & (g_c > 95) & (b_c < 135)) | ((r_c > 190) & (g_c > 190) & (b_c > 180))
            # Red armor -> deeper savage blood-crimson biological armor
            is_red = (r_c > 105) & (r_c > g_c * 1.35)
            out = arr.copy()
            out[is_red, 0] = np.clip(r_c[is_red] * 1.15, 0, 255)
            out[is_red, 1] = np.clip(g_c[is_red] * 0.42, 0, 255)
            out[is_red, 2] = np.clip(b_c[is_red] * 0.45, 0, 255)
            # Dark under-armor -> dark exposed organic muscle
            is_dark = (~is_red) & (~is_trim)
            out[is_dark, 0] = np.clip(r_c[is_dark] * 0.72 + 24.0, 0, 255)
            out[is_dark, 1] = np.clip(g_c[is_dark] * 0.48, 0, 255)
            out[is_dark, 2] = np.clip(b_c[is_dark] * 0.50, 0, 255)
            # Convert trim lines & core seams into blazing emerald green overdrive!
            out[is_trim, 0] = 44.0
            out[is_trim, 1] = 255.0
            out[is_trim, 2] = 108.0
            beast_surf = pygame.surfarray.make_surface(out.astype(np.uint8)).convert_alpha()
            unit_textures["eva02_beast"] = _upload_pygame_texture(beast_surf)
        except Exception:
            unit_textures["eva02_beast"] = unit_textures.get("eva02", rig.mesh.texture_id)
    else:
        unit_textures["eva02_beast"] = unit_textures.get("eva02", rig.mesh.texture_id)

    weapons: dict[str, Mesh] = {}

    # 1. Pallet Rifle
    mb = MeshBuilder()
    mb.add_box((0.0, 0.08, 1.35), (0.28, 0.48, 2.75), (0.22, 0.24, 0.30))
    mb.add_box((0.0, 0.34, 1.55), (0.18, 0.20, 2.15), EVA_BLACK)
    mb.add_box((0.0, 0.14, 3.05), (0.14, 0.16, 1.15), (0.16, 0.18, 0.22))
    mb.add_box((0.0, 0.14, 3.62), (0.20, 0.22, 0.28), EVA_BLACK)
    mb.add_box((0.0, -0.32, 0.62), (0.20, 0.62, 0.44), EVA_ORANGE)
    mb.add_box((0.0, 0.50, 1.05), (0.16, 0.22, 0.88), EVA_GREEN)
    mb.add_box((0.0, -0.18, 2.15), (0.22, 0.24, 0.92), EVA_STEEL)
    weapons["rifle"] = mb.build()

    # 2. Progressive Knife
    mb = MeshBuilder()
    mb.add_box((0.0, 0.0, 0.25), (0.18, 0.26, 0.72), EVA_BLACK)
    mb.add_box((0.0, 0.0, 0.65), (0.30, 0.36, 0.14), EVA_ORANGE)
    mb.add_box((0.0, 0.0, 2.05), (0.07, 0.36, 2.75), (0.94, 0.97, 1.00), taper_top=0.45)
    mb.add_box((0.0, 0.17, 2.05), (0.10, 0.10, 2.65), (1.00, 0.56, 0.12))
    weapons["knife"] = mb.build()

    # 3. Crescent Plasma Slash Arc
    mb = MeshBuilder()
    segs = 16
    r_in, r_out = 4.0, 7.8
    for i in range(segs):
        a0 = math.radians(-78 + 156 * i / segs)
        a1 = math.radians(-78 + 156 * (i + 1) / segs)
        p0 = (math.sin(a0) * r_in, 0.0, math.cos(a0) * r_in)
        p1 = (math.sin(a0) * r_out, 0.0, math.cos(a0) * r_out)
        p2 = (math.sin(a1) * r_out, 0.0, math.cos(a1) * r_out)
        p3 = (math.sin(a1) * r_in, 0.0, math.cos(a1) * r_in)
        mb.add_quad(p0, p1, p2, p3, (1.0, 0.68, 0.18))
    weapons["slash_arc"] = mb.build()

    # 4. Spear of Longinus (朗基努斯之枪!) & Spear of Cassius (卡西乌斯之枪!)
    weapons["longinus"] = build_spear_of_longinus()
    weapons["cassius"] = build_spear_of_cassius()

    # 5. Operation Yashima Positron Sniper Rifle (阳电子狙击步枪!)
    weapons["positron"] = build_positron_rifle()

    # 6. Authentic EVA-02 THE BEAST (CODE: 777) 3D Anatomical Transformation Attachments!
    # 6a) Roaring Fanged Beast Jaw + 4 Blazing Emerald-Amber Feral Eyes + Spiked Cranial Crest (Head bone)
    sb = SculptBuilder()
    b_crim = (0.86, 0.10, 0.14)
    b_dark = (0.18, 0.04, 0.08)
    b_green = (0.20, 1.00, 0.44)
    b_ivory = (0.98, 0.96, 0.90)
    b_amber = (1.00, 0.74, 0.16)
    # Solid predatory crimson skull cranium & dark neck collar (since EVA-02 strips EVA-01's unicorn-horned head!)
    sb.add_swept_tube([(0.0, 0.30, 0.42), (0.0, 0.44, 0.04), (0.0, 0.36, -0.56)], [(0.28, 0.24), (0.32, 0.28), (0.14, 0.16)], b_crim, sides=8, cap_ends=True)
    sb.add_ellipsoid((0.0, -0.05, 0.04), 0.22, 0.18, 0.24, b_dark, rings=8, sectors=10)
    # Sleek angular armored EVA-02 feral predator snout + spiky cranial beast horn crest!
    sb.add_swept_tube([(0.0, 0.22, 0.34), (0.0, 0.14, 0.78), (0.0, 0.08, 1.04)], [(0.30, 0.14), (0.24, 0.11), (0.12, 0.07)], b_crim, sides=8, cap_ends=True)
    sb.add_swept_tube([(0.0, 0.48, 0.25), (0.0, 1.02, -0.20), (0.0, 1.48, -0.78)], [(0.12, 0.20), (0.08, 0.14), (0.02, 0.04)], b_green, sides=8)
    # Wide-open unhinged roaring angular lower jawbone (dropped dramatically down & forward!)
    sb.add_swept_tube([(0.0, -0.10, 0.24), (0.0, -0.52, 0.62), (0.0, -0.62, 1.04)], [(0.26, 0.13), (0.22, 0.12), (0.11, 0.08)], b_crim, sides=8, cap_ends=True)
    # Dark crimson inner maw cavity
    sb.add_ellipsoid((0.0, -0.22, 0.56), 0.19, 0.22, 0.34, (0.58, 0.06, 0.12), rings=8, sectors=10)
    # 10 Gleaming Razor White Fangs (upper row pointing down, lower row pointing up!)
    for fx, fz in ((-0.20, 0.68), (-0.11, 0.86), (0.0, 0.94), (0.11, 0.86), (0.20, 0.68)):
        sb.add_swept_tube([(fx, 0.05, fz), (fx * 0.95, -0.18, fz + 0.04)], [(0.042, 0.042), (0.010, 0.010)], b_ivory, sides=6)
        sb.add_swept_tube([(fx * 0.88, -0.50, fz - 0.03), (fx * 0.86, -0.26, fz + 0.03)], [(0.040, 0.040), (0.010, 0.010)], b_ivory, sides=6)
    # 4 Blazing Feral Eyes + jagged swept ear-fins
    for side in (-1.0, 1.0):
        sb.add_ellipsoid((side * 0.30, 0.26, 0.72), 0.14, 0.07, 0.10, b_green, rings=8, sectors=10)
        sb.add_ellipsoid((side * 0.26, 0.11, 0.82), 0.13, 0.06, 0.10, b_amber, rings=8, sectors=10)
        sb.add_swept_tube([(side * 0.44, 0.28, 0.15), (side * 0.78, 0.58, -0.35), (side * 0.96, 0.90, -0.92)], [(0.09, 0.14), (0.06, 0.10), (0.02, 0.03)], b_crim, sides=6)
    weapons["beast_head"] = sb.build(pre_smooth=True)

    # 6b) Iconic Ejected Dorsal Green Limiter Control-Rod Spikes + Ruptured Shoulder Vents (Spine2 bone!)
    sb = SculptBuilder()
    # 8 Massive jagged glowing neon-green dorsal limiter rods bursting savagely out of EVA-02's curved spine!
    rod_specs = [
        (0.0, 1.15, -0.45, 0.0, 3.65, -2.15, 0.18),
        (0.0, 0.55, -0.52, 0.0, 2.75, -2.85, 0.16),
        (0.0, -0.10, -0.48, 0.0, 1.55, -2.95, 0.15),
        (0.0, -0.75, -0.42, 0.0, 0.35, -2.65, 0.14),
        (-0.58, 0.95, -0.42, -1.65, 3.45, -1.85, 0.15),
        (0.58, 0.95, -0.42, 1.65, 3.45, -1.85, 0.15),
        (-0.72, 0.25, -0.46, -2.05, 2.15, -2.35, 0.14),
        (0.72, 0.25, -0.46, 2.05, 2.15, -2.35, 0.14),
    ]
    for x0, y0, z0, x1, y1, z1, r0 in rod_specs:
        mx, my, mz = (x0 + x1) * 0.5, (y0 + y1) * 0.5 + 0.18, (z0 + z1) * 0.5
        # Dark metallic snapped collar at base + blazing neon-green extruded control-rod spike!
        sb.add_swept_tube([(x0, y0, z0), (mx, my, mz), (x1, y1, z1)], [(r0 * 1.15, r0 * 1.15), (r0 * 0.85, r0 * 0.85), (0.04, 0.04)], b_green, sides=8, cap_ends=True)
        sb.add_ellipsoid((x0, y0, z0), r0 * 1.6, r0 * 1.6, r0 * 1.6, b_dark, rings=6, sectors=8)
        sb.add_ellipsoid((mx, my, mz), r0 * 1.35, r0 * 1.35, r0 * 1.35, (0.75, 1.00, 0.82), rings=6, sectors=8)
    # Torn flared crimson Beast shoulder wing-plates venting emerald energy!
    for side in (-1.0, 1.0):
        sb.add_swept_tube(
            [(side * 1.25, 0.65, -0.10), (side * 2.35, 1.85, -0.55), (side * 2.85, 2.95, -1.25)],
            [(0.34, 0.52), (0.26, 0.42), (0.06, 0.14)],
            b_crim,
            sides=8,
        )
        sb.add_swept_tube(
            [(side * 1.45, 0.72, -0.05), (side * 2.48, 1.92, -0.48), (side * 2.95, 2.88, -1.15)],
            [(0.12, 0.18), (0.10, 0.16), (0.04, 0.06)],
            b_green,
            sides=6,
        )
    weapons["beast_dorsal"] = sb.build(pre_smooth=True)

    # 6c) Elongated Feral Razor Beast Claws (mounted on BOTH LeftHand and RightHand during THE BEAST!)
    sb = SculptBuilder()
    # Swollen crimson bio-gauntlet palm
    sb.add_ellipsoid((0.0, -0.18, 0.10), 0.36, 0.42, 0.38, b_crim, rings=8, sectors=10)
    # 4 Massive curved razor talons + blazing neon-green energy tear blades!
    for cx, cz, ln in ((-0.26, 0.16, 2.05), (-0.09, 0.24, 2.45), (0.09, 0.24, 2.45), (0.26, 0.16, 2.05)):
        sb.add_swept_tube(
            [(cx, -0.35, cz), (cx * 1.32, -0.35 - ln * 0.55, cz + 0.58), (cx * 1.05, -0.35 - ln, cz + 0.22)],
            [(0.09, 0.11), (0.06, 0.08), (0.015, 0.02)],
            b_ivory,
            sides=6,
            cap_ends=True,
        )
        sb.add_swept_tube(
            [(cx, -0.45, cz + 0.12), (cx * 1.34, -0.45 - ln * 0.55, cz + 0.72), (cx * 1.05, -0.45 - ln, cz + 0.34)],
            [(0.04, 0.06), (0.035, 0.05), (0.01, 0.01)],
            b_green,
            sides=5,
            cap_ends=True,
        )
    weapons["beast_claw"] = sb.build(pre_smooth=True)

    # 7. EVA-01 400% PSEUDO-EVOLUTION (拟神化觉醒) 3D Sculpted Attachments!
    # 7a) Iconic Rebuild 2.0 Blazing Golden-White Angelic God Halo (Head bone)
    sb = SculptBuilder()
    gold_hi = (1.00, 0.88, 0.36)
    crim_hi = (1.00, 0.22, 0.28)
    for rad, yc, col in ((2.9, 2.75, gold_hi), (1.85, 2.75, (1.0, 0.96, 0.78))):
        pts, rads = [], []
        for i in range(29):
            th = math.tau * i / 28.0
            pts.append((math.cos(th) * rad, yc, math.sin(th) * rad - 0.35))
            rads.append((0.18, 0.12))
        sb.add_swept_tube(pts, rads, col, sides=8, cap_ends=False)
    # 4 Radiant cross spokes on halo + blazing scarlet awakening eyes!
    for i in range(4):
        th = i * math.pi * 0.5
        sb.add_swept_tube([(math.cos(th) * 1.85, 2.75, math.sin(th) * 1.85 - 0.35), (math.cos(th) * 3.4, 2.75, math.sin(th) * 3.4 - 0.35)], [(0.10, 0.08), (0.02, 0.02)], gold_hi, sides=6)
    for sx in (-1.0, 1.0):
        sb.add_ellipsoid((sx * 0.24, 0.16, 0.68), 0.14, 0.07, 0.10, crim_hi, rings=8, sectors=10)
    weapons["god_halo"] = sb.build(pre_smooth=True)

    # 7b) Sleek Bone-Aligned Radiant Crimson-Gold A.T. Energy Left-Forearm Cuff & Halo Rings (mounted on LeftForeArm!)
    # Exact LeftForeArm -> LeftHand bone vector is (0.056, -1.394, +0.442), so rings & sheath hug the bending forearm cleanly!
    sb = SculptBuilder()
    fore_vec = np.array([0.056, -1.394, 0.442], dtype=np.float32)
    fore_dir = fore_vec / float(np.linalg.norm(fore_vec))
    up_ref = np.array([1.0, 0.0, 0.0], dtype=np.float32)
    u_ax = np.cross(fore_dir, up_ref)
    u_ax = u_ax / float(np.linalg.norm(u_ax))
    v_ax = np.cross(fore_dir, u_ax)
    # Two sleek glowing golden-crimson A.T. energy rings encircling the left forearm & wrist
    for frac, ring_r, col_r in ((0.38, 0.34, crim_hi), (0.82, 0.30, gold_hi)):
        ctr = fore_vec * frac
        rpts, rrads = [], []
        for i in range(19):
            th = math.tau * i / 18.0
            pt = ctr + (u_ax * math.cos(th) + v_ax * math.sin(th)) * ring_r
            rpts.append((float(pt[0]), float(pt[1]), float(pt[2])))
            rrads.append((0.042, 0.042))
        sb.add_swept_tube(rpts, rrads, col_r, sides=6, cap_ends=False)
    # Four razor-thin radiant crimson energy veins running strictly along the forearm surface
    for k in range(4):
        th = k * math.pi * 0.5 + 0.4
        rad_v = (u_ax * math.cos(th) + v_ax * math.sin(th)) * 0.25
        p0 = fore_vec * 0.16 + rad_v
        p1 = fore_vec * 0.55 + rad_v * 1.05
        p2 = fore_vec * 0.92 + rad_v * 0.85
        sb.add_swept_tube(
            [(float(p0[0]), float(p0[1]), float(p0[2])), (float(p1[0]), float(p1[1]), float(p1[2])), (float(p2[0]), float(p2[1]), float(p2[2]))],
            [(0.032, 0.032), (0.038, 0.038), (0.022, 0.022)],
            crim_hi,
            sides=6,
            cap_ends=True,
        )
    weapons["god_arm"] = sb.build(pre_smooth=True)

    # Compact glowing S2 Chest Core nestled cleanly into EVA-01's breastplate
    sb = SculptBuilder()
    sb.add_ellipsoid((0.0, 0.22, 0.72), 0.42, 0.46, 0.22, crim_hi, rings=12, sectors=16)
    sb.add_ellipsoid((0.0, 0.22, 0.84), 0.24, 0.26, 0.14, gold_hi, rings=10, sectors=14)
    weapons["god_core"] = sb.build(pre_smooth=True)

    # 8. EVA-00 OPERATION YASHIMA GIANT ESV ELECTROMAGNETIC SHIELD & N2 TACTICAL DEPTH CHARGE!
    mb = MeshBuilder()
    sh_white = (0.86, 0.90, 0.96)
    sh_cyan = (0.24, 0.88, 1.00)
    sh_dark = (0.16, 0.20, 0.28)
    # Massive 4.2m x 7.2m curved-bevel NERV alloy riot shield held in LeftHand
    mb.add_box((0.0, -0.4, 0.72), (3.8, 6.8, 0.34), sh_white, taper_top=0.88)
    mb.add_box((-1.65, -0.4, 0.82), (0.65, 6.2, 0.32), sh_dark)
    mb.add_box((1.65, -0.4, 0.82), (0.65, 6.2, 0.32), sh_dark)
    mb.add_box((0.0, 2.95, 0.80), (3.2, 0.52, 0.38), EVA_ORANGE)
    mb.add_box((0.0, -3.55, 0.80), (3.6, 0.52, 0.38), EVA_ORANGE)
    mb.add_box((0.0, -0.4, 0.92), (0.55, 5.2, 0.16), sh_cyan)  # central electromagnetic emitter strip
    mb.add_box((0.0, 0.8, 0.94), (2.4, 0.36, 0.18), sh_cyan)
    weapons["eva00_shield"] = mb.build()

    mb = MeshBuilder()
    mb.add_prism_y((0.0, 0.0, 0.0), 1.45, 1.25, 3.2, 12, (0.26, 0.30, 0.28))
    mb.add_prism_y((0.0, 0.0, 0.0), 1.56, 1.56, 0.65, 12, EVA_ORANGE)
    mb.add_sphere((0.0, 1.75, 0.0), 0.72, (1.0, 0.18, 0.22), rings=8, sectors=12)
    weapons["n2_bomb"] = mb.build()

    # 9. EVA-08 WILLE SLEEK SAKURA-PINK & CHARCOAL PRECISION TWIN AUTOCANNON!
    mb = MeshBuilder()
    pink = (0.96, 0.42, 0.72)
    e8_wht = (0.94, 0.95, 0.98)
    gun_dark = (0.14, 0.14, 0.20)
    gun_steel = (0.28, 0.30, 0.38)
    gun_cyan = (0.28, 0.90, 1.00)
    # Sleek tapered receiver body + white upper rail shroud
    mb.add_box((0.0, 0.06, 1.25), (0.26, 0.38, 2.35), pink, taper_top=0.86)
    mb.add_box((0.0, 0.28, 1.35), (0.20, 0.14, 2.15), e8_wht)
    mb.add_box((0.0, -0.26, 0.85), (0.20, 0.44, 0.65), gun_dark)
    # Slim WILLE optical target scope on top
    mb.add_box((0.0, 0.44, 1.15), (0.14, 0.18, 1.10), gun_dark)
    mb.add_box((0.0, 0.44, 1.72), (0.14, 0.14, 0.10), (0.20, 1.00, 0.52))
    # Twin long slender metallic precision barrels + slim glowing cyan rail strip
    for bx in (-0.075, 0.075):
        mb.add_box((bx, 0.14, 3.15), (0.075, 0.085, 2.55), gun_steel)
        mb.add_box((bx, 0.14, 4.42), (0.095, 0.105, 0.22), gun_dark)
    mb.add_box((0.0, 0.02, 2.95), (0.14, 0.08, 2.05), gun_dark)
    mb.add_box((0.0, 0.02, 3.25), (0.17, 0.05, 1.40), gun_cyan)
    weapons["eva08_twin_gun"] = mb.build()

    # 10. AUTHENTIC STUDIO KHARA REBUILD 3.0 / 3.0+1.0 EVA-08 ALPHA/BETA DEDICATED 3D MODEL!
    # 10a) Sleek Slender Angular Sakura-Pink & White 8-Eyed Mecha Helmet (NO EVA-01 Horn! Authentic Rebuild 3.0+1.0 EVA-08!)
    sb = SculptBuilder()
    e8_pink = (0.96, 0.40, 0.70)
    e8_pink_hi = (1.00, 0.58, 0.80)
    e8_white = (0.95, 0.96, 0.99)
    e8_dark = (0.12, 0.09, 0.18)
    e8_green = (0.16, 1.00, 0.50)
    e8_gold = (0.98, 0.86, 0.42)
    # Main sleek elongated fighter-canopy cranium helmet in authentic vivid sakura-pink!
    sb.add_swept_tube(
        [(0.0, 0.24, 0.52), (0.0, 0.46, 0.28), (0.0, 0.58, -0.14), (0.0, 0.44, -0.64)],
        [(0.23, 0.27), (0.29, 0.34), (0.30, 0.31), (0.11, 0.13)],
        e8_pink,
        sides=10,
        cap_ends=True,
    )
    # Crisp snow-white central forehead stripe & streamlined upper crown hood
    sb.add_swept_tube(
        [(0.0, 0.56, 0.46), (0.0, 0.68, 0.14), (0.0, 0.64, -0.44)],
        [(0.12, 0.12), (0.15, 0.14), (0.08, 0.09)],
        e8_white,
        sides=8,
        cap_ends=True,
    )
    # Pointed angular snow-white mecha jawline & dark neck collar seal
    sb.add_swept_tube(
        [(0.0, 0.22, 0.10), (0.0, 0.08, 0.40), (0.0, 0.00, 0.56)],
        [(0.22, 0.20), (0.17, 0.15), (0.09, 0.08)],
        e8_white,
        sides=8,
        cap_ends=True,
    )
    sb.add_ellipsoid((0.0, -0.05, 0.04), 0.21, 0.16, 0.24, e8_dark, rings=8, sectors=10)
    # Slim recessed dark visor faceplate housing the 8 emerald precision optic lenses
    sb.add_ellipsoid((0.0, 0.34, 0.46), 0.25, 0.23, 0.17, e8_dark, rings=10, sectors=12)
    # Sleek low-profile gold-white crown sensor crest (aerodynamic, ZERO unicorn horn!)
    sb.add_swept_tube(
        [(0.0, 0.68, 0.32), (0.0, 0.76, -0.06), (0.0, 0.62, -0.52)],
        [(0.042, 0.045), (0.046, 0.050), (0.025, 0.025)],
        e8_gold,
        sides=6,
        cap_ends=True,
    )
    # Sharp sleek swept-back white-trimmed aero cheek-blade fins
    for side in (-1.0, 1.0):
        sb.add_swept_tube(
            [(side * 0.26, 0.30, 0.32), (side * 0.36, 0.38, -0.08), (side * 0.32, 0.45, -0.60)],
            [(0.045, 0.12), (0.045, 0.11), (0.015, 0.04)],
            e8_white,
            sides=6,
            cap_ends=True,
        )
        sb.add_ellipsoid((side * 0.29, 0.34, 0.18), 0.04, 0.09, 0.12, e8_pink_hi, rings=6, sectors=8)
    # ICONIC 8 CRYSTAL-CLEAR EMERALD-GREEN OPTIC LENSES (authentic 3+3+2 precision visor cluster!)
    eight_eyes = [
        (-0.14, 0.47, 0.58, 0.042), (0.00, 0.51, 0.62, 0.046), (0.14, 0.47, 0.58, 0.042),
        (-0.18, 0.34, 0.60, 0.044), (0.00, 0.36, 0.65, 0.048), (0.18, 0.34, 0.60, 0.044),
        (-0.10, 0.21, 0.61, 0.040), (0.10, 0.21, 0.61, 0.040),
    ]
    for ex, ey, ez, er in eight_eyes:
        sb.add_ellipsoid((ex, ey, ez), er, er, er * 0.65, e8_green, rings=8, sectors=10)
    weapons["eva08_head"] = sb.build(pre_smooth=True)

    # 10b) Sleek Angular EVA-08 Swept Shoulder Fin-Pylons + Slim V-Collar + Twin V-Wing WILLE Aerial Boosters (Spine2 bone!)
    sb = SculptBuilder()
    e8_cyan = (0.26, 0.90, 1.00)
    for side in (-1.0, 1.0):
        # Sleek angled narrow EVA-08 Beta crescent shoulder blades (tucked cleanly onto shoulder joint, sharp mecha bevel!)
        sb.add_swept_tube(
            [
                (side * 0.98, 0.18, 0.08),
                (side * 1.24, 0.68, -0.02),
                (side * 1.38, 1.32, -0.22),
                (side * 1.56, 1.92, -0.68),
            ],
            [(0.18, 0.34), (0.22, 0.40), (0.16, 0.34), (0.04, 0.10)],
            e8_pink,
            sides=6,
            cap_ends=True,
        )
        # Crisp snow-white front leading-edge armor strip on each shoulder pylon
        sb.add_swept_tube(
            [(side * 1.06, 0.26, 0.26), (side * 1.28, 0.92, 0.14), (side * 1.48, 1.68, -0.36)],
            [(0.09, 0.16), (0.09, 0.18), (0.03, 0.07)],
            e8_white,
            sides=6,
            cap_ends=True,
        )
        sb.add_ellipsoid((side * 1.28, 1.02, 0.20), 0.06, 0.16, 0.06, e8_green, rings=6, sectors=8)
        # Sleek Twin Swept V-Wing WILLE Aerial Thruster Blades on back (iconic 3rd-person Unit-08 silhouette!)
        sb.add_swept_tube(
            [(side * 0.36, 0.28, -0.48), (side * 1.08, 0.62, -1.08), (side * 1.88, 1.12, -1.62)],
            [(0.20, 0.18), (0.24, 0.14), (0.08, 0.07)],
            e8_white,
            sides=6,
            cap_ends=True,
        )
        sb.add_swept_tube(
            [(side * 0.56, 0.16, -0.58), (side * 1.34, 0.28, -1.16), (side * 2.04, 0.48, -1.66)],
            [(0.14, 0.12), (0.16, 0.10), (0.06, 0.05)],
            e8_pink,
            sides=6,
            cap_ends=True,
        )
        # Glowing cyan WILLE vernier exhaust nozzle
        sb.add_ellipsoid((side * 0.84, 0.18, -0.98), 0.16, 0.16, 0.22, e8_dark, rings=6, sectors=10)
        sb.add_ellipsoid((side * 0.84, 0.18, -1.14), 0.12, 0.12, 0.12, e8_cyan, rings=6, sectors=10)
        # Slim sharp snow-white shoulder collar straps framing the FBX sculpted chest (NO bulky marshmallow chest ball!)
        sb.add_swept_tube(
            [(side * 0.54, 0.58, 0.10), (side * 0.38, 0.44, 0.48), (side * 0.12, 0.14, 0.64)],
            [(0.11, 0.09), (0.10, 0.08), (0.08, 0.06)],
            e8_white,
            sides=6,
            cap_ends=True,
        )
    # Slim glowing emerald sternum emblem & sleek rear Entry-Plug spine housing
    sb.add_ellipsoid((0.0, 0.16, 0.68), 0.10, 0.14, 0.07, e8_green, rings=8, sectors=10)
    sb.add_swept_tube([(0.0, 0.60, -0.42), (0.0, 0.06, -0.72), (0.0, -0.62, -0.54)], [(0.20, 0.18), (0.24, 0.20), (0.16, 0.16)], e8_white, sides=6, cap_ends=True)
    weapons["eva08_armor"] = sb.build(pre_smooth=True)

    # 11. AUTHENTIC EVA-00 PROTOTYPE / KAI (零号机·改 苍蓝白单眼原型机) DEDICATED 3D MODEL!
    # 11a) Iconic Smooth Rounded Cobalt-Blue & White Cyclops Mono-Eye Helmet (ZERO horn! Mounted on Head bone!)
    sb = SculptBuilder()
    e0_blue = (0.20, 0.44, 0.80)
    e0_blue_dk = (0.12, 0.26, 0.52)
    e0_white = (0.94, 0.96, 1.00)
    e0_dark = (0.10, 0.12, 0.18)
    e0_cyan = (0.28, 0.94, 1.00)
    e0_amber = (1.00, 0.72, 0.18)
    # Sleek rounded aerodynamic cobalt-blue cranium dome curving smoothly back (classic EVA-00 smooth profile!)
    sb.add_swept_tube(
        [(0.0, 0.26, 0.50), (0.0, 0.48, 0.26), (0.0, 0.60, -0.14), (0.0, 0.44, -0.60)],
        [(0.24, 0.26), (0.31, 0.34), (0.31, 0.30), (0.12, 0.14)],
        e0_blue,
        sides=10,
        cap_ends=True,
    )
    # Classic EVA-00 snow-white upper forehead brow band & rear white crown stripe
    sb.add_swept_tube(
        [(0.0, 0.56, 0.46), (0.0, 0.68, 0.14), (0.0, 0.62, -0.42)],
        [(0.16, 0.12), (0.19, 0.14), (0.10, 0.09)],
        e0_white,
        sides=8,
        cap_ends=True,
    )
    # Smooth closed mechanical snow-white lower faceplate (no sharp EVA-01 snout!) & dark neck seal
    sb.add_swept_tube(
        [(0.0, 0.22, 0.14), (0.0, 0.08, 0.44), (0.0, 0.02, 0.56)],
        [(0.24, 0.20), (0.20, 0.16), (0.13, 0.10)],
        e0_white,
        sides=8,
        cap_ends=True,
    )
    sb.add_ellipsoid((0.0, -0.05, 0.04), 0.22, 0.16, 0.24, e0_dark, rings=8, sectors=10)
    # Recessed dark steel rectangular Cyclops visor housing across center face
    sb.add_ellipsoid((0.0, 0.34, 0.47), 0.26, 0.18, 0.16, e0_dark, rings=10, sectors=12)
    # THE ICONIC GIANT CENTRAL CYCLOPS MONO-EYE (bright glowing cyan-white optical camera lens + amber brow sub-sensor!)
    sb.add_ellipsoid((0.0, 0.34, 0.59), 0.135, 0.135, 0.08, e0_blue_dk, rings=8, sectors=14)
    sb.add_ellipsoid((0.0, 0.34, 0.62), 0.105, 0.105, 0.07, e0_cyan, rings=10, sectors=14)
    sb.add_ellipsoid((0.0, 0.34, 0.65), 0.052, 0.052, 0.05, (0.94, 1.00, 1.00), rings=8, sectors=12)
    # Signature EVA-00 upper forehead amber optical sensor window right above the mono-eye!
    sb.add_ellipsoid((0.0, 0.54, 0.56), 0.055, 0.045, 0.04, e0_amber, rings=6, sectors=10)
    # Classic flat circular white prototype ear-pods on left/right temples
    for side in (-1.0, 1.0):
        sb.add_ellipsoid((side * 0.29, 0.34, 0.14), 0.07, 0.15, 0.18, e0_white, rings=8, sectors=10)
        sb.add_ellipsoid((side * 0.33, 0.34, 0.14), 0.04, 0.08, 0.10, e0_blue_dk, rings=6, sectors=8)
    weapons["eva00_head"] = sb.build(pre_smooth=True)

    # 11b) Iconic EVA-00' Heavy Squared-Bevel Cobalt-Blue & White Prototype Shoulders + High Collar + Cryo-Capacitor Pack!
    sb = SculptBuilder()
    for side in (-1.0, 1.0):
        # Sturdy shorter squared-bevel Prototype shoulder pylon towers (distinctly blockier & broader than EVA-01/02/08!)
        sb.add_swept_tube(
            [(side * 1.06, 0.08, 0.02), (side * 1.16, 0.72, -0.02), (side * 1.18, 1.48, -0.06)],
            [(0.28, 0.44), (0.30, 0.46), (0.24, 0.38)],
            e0_blue,
            sides=4,
            cap_ends=True,
        )
        # Heavy snow-white armored top cap + amber/cyan A.T. stabilizer vents on each pylon!
        sb.add_swept_tube(
            [(side * 1.18, 1.40, -0.06), (side * 1.18, 1.72, -0.06)],
            [(0.26, 0.42), (0.20, 0.34)],
            e0_white,
            sides=4,
            cap_ends=True,
        )
        sb.add_ellipsoid((side * 1.16, 0.96, 0.34), 0.12, 0.24, 0.08, e0_white, rings=6, sectors=8)
        sb.add_ellipsoid((side * 1.16, 0.96, 0.39), 0.07, 0.15, 0.05, e0_amber, rings=6, sectors=8)
        # Rear Twin Vertical Cryo-Coolant / A.T. Capacitor Canisters (distinctive support-unit backpack!)
        sb.add_swept_tube(
            [(side * 0.48, -0.45, -0.68), (side * 0.50, 0.20, -0.78), (side * 0.48, 0.88, -0.72)],
            [(0.22, 0.22), (0.24, 0.24), (0.18, 0.18)],
            e0_white,
            sides=8,
            cap_ends=True,
        )
        sb.add_ellipsoid((side * 0.48, 0.92, -0.72), 0.15, 0.10, 0.15, e0_cyan, rings=6, sectors=8)
        sb.add_ellipsoid((side * 0.50, 0.20, -0.98), 0.12, 0.22, 0.08, e0_blue, rings=6, sectors=8)
        # Classic EVA-00 tall angled snow-white defensive collar guard
        sb.add_swept_tube(
            [(side * 0.52, 0.58, -0.06), (side * 0.42, 0.52, 0.38), (side * 0.16, 0.24, 0.62)],
            [(0.12, 0.10), (0.11, 0.09), (0.09, 0.07)],
            e0_white,
            sides=6,
            cap_ends=True,
        )
    # Central glowing cyan A.T. phase core & rear white spine housing
    sb.add_ellipsoid((0.0, 0.18, 0.66), 0.12, 0.12, 0.08, e0_cyan, rings=8, sectors=10)
    sb.add_swept_tube([(0.0, 0.64, -0.44), (0.0, 0.02, -0.74), (0.0, -0.65, -0.56)], [(0.22, 0.20), (0.26, 0.22), (0.18, 0.16)], e0_blue, sides=6, cap_ends=True)
    weapons["eva00_armor"] = sb.build(pre_smooth=True)

    # 12. AUTHENTIC EVA-02 PRODUCTION MODEL (二号机 猩红四目实战型) DEDICATED 3D MODEL!
    # 12a) Iconic Sleek Angular Crimson-Red Four-Eyed Helmet (NO EVA-01 Horn! Authentic 4 Emerald Eyes + Twin Crown Fins!)
    sb = SculptBuilder()
    e2_red = (0.86, 0.14, 0.14)
    e2_orange = (0.98, 0.56, 0.12)
    e2_white = (0.95, 0.95, 0.98)
    e2_dark = (0.12, 0.07, 0.10)
    e2_green = (0.18, 1.00, 0.44)
    # Sleek aggressively raked crimson-red Production Model cranium sweeping sharply back
    sb.add_swept_tube(
        [(0.0, 0.24, 0.56), (0.0, 0.46, 0.28), (0.0, 0.58, -0.18), (0.0, 0.48, -0.74)],
        [(0.22, 0.24), (0.28, 0.32), (0.28, 0.28), (0.09, 0.11)],
        e2_red,
        sides=8,
        cap_ends=True,
    )
    # Signature EVA-02 snow-white central crown V-vent & sleek twin swept white Rebuild-2.0 head-crest fins!
    sb.add_swept_tube(
        [(0.0, 0.58, 0.40), (0.0, 0.68, 0.04), (0.0, 0.62, -0.48)],
        [(0.10, 0.10), (0.11, 0.11), (0.05, 0.06)],
        e2_white,
        sides=6,
        cap_ends=True,
    )
    for side in (-1.0, 1.0):
        # Twin sleek swept-back white-and-orange miniature forehead wing-crests (unmistakable EVA-02 silhouette!)
        sb.add_swept_tube(
            [(side * 0.14, 0.62, 0.32), (side * 0.24, 0.84, 0.02), (side * 0.30, 0.96, -0.34)],
            [(0.045, 0.08), (0.038, 0.07), (0.014, 0.025)],
            e2_white,
            sides=6,
            cap_ends=True,
        )
        # Sleek swept crimson-orange side temple cheek-wings
        sb.add_swept_tube(
            [(side * 0.25, 0.28, 0.34), (side * 0.36, 0.36, -0.12), (side * 0.34, 0.44, -0.68)],
            [(0.055, 0.12), (0.050, 0.11), (0.018, 0.04)],
            e2_orange,
            sides=6,
            cap_ends=True,
        )
    # Sharp pointed angular crimson-and-white EVA-02 jawline + dark neck collar
    sb.add_swept_tube(
        [(0.0, 0.20, 0.12), (0.0, 0.06, 0.44), (0.0, -0.02, 0.60)],
        [(0.22, 0.19), (0.17, 0.14), (0.08, 0.08)],
        e2_white,
        sides=8,
        cap_ends=True,
    )
    sb.add_ellipsoid((0.0, -0.05, 0.04), 0.21, 0.16, 0.24, e2_dark, rings=8, sectors=10)
    # Dark recessed 4-eye optical mask framing EVA-02's iconic 2x2 emerald eyes!
    sb.add_ellipsoid((0.0, 0.34, 0.48), 0.24, 0.20, 0.16, e2_dark, rings=8, sectors=12)
    # ICONIC 4 BLAZING EMERALD-GREEN EYES (upper fierce pair + lower tactical pair!)
    four_eyes = [
        (-0.14, 0.41, 0.61, 0.052, 0.038),
        (0.14, 0.41, 0.61, 0.052, 0.038),
        (-0.12, 0.26, 0.62, 0.044, 0.032),
        (0.12, 0.26, 0.62, 0.044, 0.032),
    ]
    for ex, ey, ez, rx, ry in four_eyes:
        sb.add_ellipsoid((ex, ey, ez), rx, ry, 0.04, e2_green, rings=8, sectors=10)
    weapons["eva02_head"] = sb.build(pre_smooth=True)

    # 12b) Iconic EVA-02 Forward-Raked Crimson & Golden-Orange Knife-Sheath Shoulder Pylons + Rear Aero Stabilizers!
    sb = SculptBuilder()
    for side in (-1.0, 1.0):
        # Sleek aggressive forward-canted red-and-orange Production Model shoulder pylons (distinct angle vs EVA-01/00/08!)
        sb.add_swept_tube(
            [
                (side * 1.02, 0.14, -0.06),
                (side * 1.18, 0.85, 0.06),
                (side * 1.24, 1.68, 0.22),
                (side * 1.26, 2.24, 0.14),
            ],
            [(0.20, 0.40), (0.22, 0.44), (0.18, 0.36), (0.06, 0.16)],
            e2_red,
            sides=6,
            cap_ends=True,
        )
        # Iconic golden-orange leading edge chevron & snow-white top Progressive Knife bay cap!
        sb.add_swept_tube(
            [(side * 1.16, 0.72, 0.34), (side * 1.24, 1.62, 0.46), (side * 1.26, 2.16, 0.30)],
            [(0.11, 0.14), (0.11, 0.14), (0.05, 0.08)],
            e2_orange,
            sides=6,
            cap_ends=True,
        )
        sb.add_swept_tube(
            [(side * 1.24, 1.88, 0.06), (side * 1.26, 2.34, 0.16)],
            [(0.14, 0.24), (0.06, 0.14)],
            e2_white,
            sides=6,
            cap_ends=True,
        )
        # Streamlined twin rear crimson-and-white vertical winglet stabilizers (distinct rear combat silhouette!)
        sb.add_swept_tube(
            [(side * 0.42, 0.24, -0.52), (side * 0.68, 0.62, -1.04), (side * 0.82, 1.24, -1.36)],
            [(0.14, 0.22), (0.12, 0.20), (0.04, 0.08)],
            e2_red,
            sides=6,
            cap_ends=True,
        )
        sb.add_swept_tube(
            [(side * 0.46, 0.26, -0.60), (side * 0.74, 0.78, -1.16)],
            [(0.06, 0.10), (0.04, 0.08)],
            e2_orange,
            sides=6,
            cap_ends=True,
        )
        # Sleek golden-orange collar accent framing chest
        sb.add_swept_tube(
            [(side * 0.54, 0.56, 0.08), (side * 0.36, 0.42, 0.48), (side * 0.12, 0.14, 0.64)],
            [(0.10, 0.08), (0.09, 0.07), (0.07, 0.05)],
            e2_orange,
            sides=6,
            cap_ends=True,
        )
    # Central bright emerald-orange Production Model chest prism & sleek rear red spine fin
    sb.add_ellipsoid((0.0, 0.16, 0.68), 0.10, 0.13, 0.07, e2_green, rings=8, sectors=10)
    sb.add_swept_tube([(0.0, 0.62, -0.44), (0.0, 0.04, -0.74), (0.0, -0.62, -0.54)], [(0.20, 0.18), (0.24, 0.20), (0.16, 0.16)], e2_red, sides=6, cap_ends=True)
    weapons["eva02_armor"] = sb.build(pre_smooth=True)

    # 13) Global V5 Easter Egg Accessories: Tomori Penguin Ahoge + Crimson Haneoka Sailor Bow Tie!
    sb = SculptBuilder()
    tomori_hair = (0.56, 0.65, 0.74)
    tomori_hi = (0.72, 0.80, 0.88)
    # Main sweeping heart-like ahoge arching up, forward, and gently curving right
    sb.add_swept_tube(
        [
            (0.0, -0.05, 0.0),
            (0.04, 0.42, 0.06),
            (0.28, 0.82, 0.20),
            (0.60, 0.94, 0.28),
            (0.84, 0.72, 0.24),
            (0.76, 0.46, 0.18),
        ],
        [(0.12, 0.10), (0.15, 0.11), (0.14, 0.10), (0.10, 0.08), (0.06, 0.05), (0.025, 0.025)],
        tomori_hair,
        sides=8,
        cap_ends=True,
    )
    # Smaller twin wispy cowlick curling left for unmistakable Tomori silhouette
    sb.add_swept_tube(
        [
            (-0.02, 0.0, 0.02),
            (-0.14, 0.34, 0.08),
            (-0.36, 0.56, 0.16),
            (-0.54, 0.48, 0.14),
        ],
        [(0.09, 0.07), (0.08, 0.06), (0.055, 0.045), (0.02, 0.02)],
        tomori_hi,
        sides=7,
        cap_ends=True,
    )
    weapons["tomori_ahoge"] = sb.build(pre_smooth=True)

    sb = SculptBuilder()
    bow_red = (0.78, 0.18, 0.28)
    bow_dark = (0.56, 0.10, 0.18)
    sb.add_ellipsoid((0.0, 0.0, 0.0), 0.16, 0.14, 0.12, bow_dark, rings=8, sectors=10)
    for side in (-1.0, 1.0):
        sb.add_swept_tube(
            [(side * 0.08, 0.0, 0.0), (side * 0.46, 0.14, -0.04), (side * 0.62, 0.0, -0.06), (side * 0.42, -0.18, -0.02)],
            [(0.10, 0.07), (0.20, 0.09), (0.18, 0.08), (0.08, 0.06)],
            bow_red,
            sides=6,
            cap_ends=True,
        )
        sb.add_swept_tube(
            [(side * 0.06, -0.08, 0.02), (side * 0.22, -0.44, 0.08), (side * 0.30, -0.68, 0.10)],
            [(0.09, 0.04), (0.12, 0.04), (0.06, 0.03)],
            bow_red,
            sides=6,
            cap_ends=True,
        )
    weapons["tomori_ribbon"] = sb.build(pre_smooth=True)

    return rig, unit_textures, weapons


def draw_tomori_ahoge_accessory(
    renderer,
    head_m: np.ndarray,
    eva_weapons: dict[str, Mesh],
    scale: float = 1.0,
    y_offset: float = 0.88,
    ribbon_offset: tuple[float, float, float] | None = (0.0, -0.42, 0.56),
    elapsed: float = 0.0,
) -> None:
    """Render bouncy Tomori Penguin ahoge + optional Haneoka crimson bow attached in head bone space."""
    ahoge = eva_weapons.get("tomori_ahoge")
    if ahoge is not None:
        wob_z = math.sin(elapsed * 5.2) * 0.14
        wob_x = math.cos(elapsed * 3.8) * 0.08
        m_ah = head_m @ mat4_trs((0.0, y_offset, 0.0), rot_xyz=(wob_x, 0.0, wob_z), scale=(scale, scale, scale))
        renderer.draw_cel_mesh(ahoge, m_ah, emissive=0.18, outline_width=0.04, outline_color=(0.14, 0.18, 0.26))
    ribbon = eva_weapons.get("tomori_ribbon")
    if ribbon is not None and ribbon_offset is not None:
        m_rb = head_m @ mat4_trs(ribbon_offset, rot_xyz=(0.0, 0.0, math.sin(elapsed * 2.6) * 0.05), scale=(scale * 0.92, scale * 0.92, scale * 0.92))
        renderer.draw_cel_mesh(ribbon, m_rb, emissive=0.22, outline_width=0.035, outline_color=(0.24, 0.04, 0.08))


def get_weapon_grip_matrix(wpn_key: str, left_hand: bool = False, scale: float = 1.0) -> np.ndarray:
    """Return anatomically palm-centered weapon transform in RightHand/LeftHand bone space (grip sits inside curled fingers!)."""
    sx = -1.0 if left_hand else 1.0
    if wpn_key == "rifle":
        # Orange pistol grip (0, -0.32, +0.62) sits dead-center inside curled fist (+0.22*sx, -0.50, +0.40); receiver & barrel cleanly ABOVE fist!
        off = (0.22 * sx, 0.12, 0.72)
    elif wpn_key == "eva08_twin_gun":
        # Dark grip (0, -0.26, +0.85) sits dead-center inside curled fist; twin sakura barrels cleanly ABOVE fist!
        off = (0.22 * sx, 0.34, 0.64)
    elif wpn_key == "positron":
        # Heavy receiver grip sits cleanly inside curled fist, superconducting rails extend forward above forearm
        off = (0.22 * sx, -0.02, 0.74)
    elif wpn_key == "knife":
        # Progressive Knife handle (0, 0, +0.25) centered inside clenched fist
        off = (0.22 * sx, -0.28, 0.24)
    elif wpn_key in ("longinus", "cassius"):
        off = (0.22 * sx, -0.32, 0.22)
    else:
        off = (0.22 * sx, 0.12, 0.68)
    return mat4_trs(off, rot_xyz=(math.pi * 0.5, 0.0, 0.0), scale=(scale, scale, scale))


def draw_eva_unit_attachments(
    renderer,
    unit_id: str,
    root: np.ndarray,
    eva_anim,
    eva_weapons: dict[str, Mesh],
    tint: tuple[float, float, float] = (1.0, 1.0, 1.0),
    emissive: float = 0.0,
    outline_width: float = 0.036,
    beast_mode: bool = False,
) -> None:
    """Render each EVA unit's own authentic 3D head helmet, shoulder pylons & back armor kit (EVA-00 / EVA-02 / EVA-08)!"""
    if _AHOGE_FILTER_ACTIVE and "tomori_ahoge" in eva_weapons:
        hm = root @ eva_anim.get_bone_world_matrix("Head")
        t_sec = pygame.time.get_ticks() * 0.001
        y_off = 1.05 if unit_id == "eva01" else 0.92
        draw_tomori_ahoge_accessory(
            renderer, hm, eva_weapons, scale=1.18, y_offset=y_off,
            ribbon_offset=(0.0, -0.46, 0.62), elapsed=t_sec,
        )
    if unit_id == "eva01":
        return
    if unit_id == "eva02" and beast_mode:
        # Beast Mode replaces EVA-02's sleek 4-eyed helmet & pylons with the roaring fanged maw & ejected green dorsal rods!
        return
    head_key = f"{unit_id}_head"
    armor_key = f"{unit_id}_armor"
    if head_key not in eva_weapons or armor_key not in eva_weapons:
        return
    out_col_map = {
        "eva00": (0.04, 0.08, 0.18),
        "eva02": (0.16, 0.02, 0.04),
        "eva08": (0.14, 0.04, 0.10),
    }
    oc = out_col_map.get(unit_id, (0.06, 0.04, 0.08))
    head_m = root @ eva_anim.get_bone_world_matrix("Head")
    spine_m = root @ eva_anim.get_bone_world_matrix("Spine2")
    renderer.draw_cel_mesh(
        eva_weapons[head_key],
        head_m,
        tint=tint,
        emissive=max(0.18, emissive),
        outline_width=outline_width,
        outline_color=oc,
    )
    renderer.draw_cel_mesh(
        eva_weapons[armor_key],
        spine_m,
        tint=tint,
        emissive=max(0.08, emissive),
        outline_width=outline_width,
        outline_color=oc,
    )


def draw_eva08_attachments(
    renderer,
    root: np.ndarray,
    eva_anim,
    eva_weapons: dict[str, Mesh],
    tint: tuple[float, float, float] = (1.0, 1.0, 1.0),
    emissive: float = 0.0,
    outline_width: float = 0.036,
) -> None:
    """Backwards-compatible wrapper forwarding to draw_eva_unit_attachments for EVA-08."""
    draw_eva_unit_attachments(renderer, "eva08", root, eva_anim, eva_weapons, tint=tint, emissive=emissive, outline_width=outline_width)


def build_angel_meshes() -> dict[str, Mesh]:
    """Build all 7 authentic, high-detail, articulated Evangelion Boss Angels (Ep 1 through Fourth Impact & Anti-Universe!)."""
    meshes: dict[str, Mesh] = {}
    meshes.update(build_authentic_sachiel())
    meshes.update(build_authentic_ramiel())
    meshes.update(build_authentic_bardiel())
    meshes.update(build_authentic_zeruel())
    meshes.update(build_authentic_12th_angel())
    meshes.update(build_authentic_eva13())
    meshes.update(build_authentic_anti_universe())
    return meshes


def build_environment_and_vfx_meshes() -> dict[str, Mesh]:
    meshes: dict[str, Mesh] = {}

    # 1. All 3 Distinct Chapter Grounds (1536x1536 UV-Textured), Sculpted Mountains, GeoFront Cavern & Landmarks!
    meshes.update(build_all_map_meshes())
    meshes.update(build_extra_mode_meshes())

    # 2. High-Poly 19.7K-tri Tokyo-3 Glass Skyscraper & 19.6K-tri Ruined Skyscraper
    sky_glb = MODELS_DIR / "tokyo3_skyscraper.glb"
    if sky_glb.exists():
        meshes["building"] = load_glb_mesh(sky_glb, target_height=1.0, center_xz=True, ground_y=True)
    else:
        mb = MeshBuilder()
        mb.add_box((0.0, 0.5, 0.0), (1.0, 1.0, 1.0), (0.24, 0.30, 0.42))
        meshes["building"] = mb.build()

    ruined_glb = MODELS_DIR / "ruined_skyscraper.glb"
    meshes["building_ruined"] = (
        load_glb_mesh(ruined_glb, target_height=1.0, center_xz=True, ground_y=True)
        if ruined_glb.exists()
        else meshes["building"]
    )

    # 3. VFX Primitives
    mb = MeshBuilder()
    mb.add_sphere((0.0, 0.0, 0.0), 1.0, (1.0, 1.0, 1.0), rings=8, sectors=12)
    meshes["sphere"] = mb.build()

    mb = MeshBuilder()
    mb.add_box((0.0, 0.0, 0.5), (1.0, 1.0, 1.0), (1.0, 1.0, 1.0))
    meshes["beam_box"] = mb.build()

    mb = MeshBuilder()
    mb.add_box((0.0, 0.5, 0.0), (0.14, 1.0, 0.14), (1.0, 0.85, 0.65))
    mb.add_box((0.0, 0.68, 0.0), (0.74, 0.11, 0.14), (1.0, 0.85, 0.65))
    mb.add_box((0.0, 0.68, 0.0), (0.14, 0.11, 0.74), (1.0, 0.85, 0.65))
    meshes["cross_pillar"] = mb.build()

    # 4. Interactive Battlefield Tactical Gimmick Meshes (Elevated Sniper Deck + Subterranean Power Well!)
    mb = MeshBuilder()
    # 16m x 16m elevated NERV armored overpass firing platform at y = 6.5m
    mb.add_box((0.0, 6.15, 0.0), (16.0, 0.70, 16.0), (0.24, 0.28, 0.36))
    mb.add_box((0.0, 6.52, 0.0), (15.2, 0.10, 15.2), (0.18, 0.22, 0.30))
    for sx in (-7.6, 7.6):
        mb.add_box((sx, 6.72, 0.0), (0.45, 0.38, 15.8), EVA_ORANGE)
        mb.add_box((0.0, 6.72, sx), (15.8, 0.38, 0.45), EVA_ORANGE)
    for px in (-6.2, 6.2):
        for pz in (-6.2, 6.2):
            mb.add_box((px, 3.0, pz), (1.5, 6.0, 1.5), (0.16, 0.18, 0.24))
    meshes["tactical_platform"] = mb.build()

    mb = MeshBuilder()
    # Hexagonal glowing emerald-cyan Subterranean Backup Umbilical Power Well
    mb.add_prism_y((0.0, 0.35, 0.0), 4.6, 4.2, 0.70, 6, (0.14, 0.20, 0.26))
    mb.add_prism_y((0.0, 0.78, 0.0), 3.4, 3.4, 0.22, 6, (0.20, 0.96, 0.68))
    mb.add_prism_y((0.0, 1.15, 0.0), 1.4, 0.9, 0.85, 6, (0.30, 0.90, 1.00))
    meshes["power_well"] = mb.build()

    return meshes
