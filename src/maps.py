"""Distinct Evangelion Chapter Maps: Tokyo-3 Dusk, Mt. Futago Operation Yashima Midnight, GeoFront NERV Pyramid HQ."""

from __future__ import annotations

from dataclasses import dataclass
import math
import random
import numpy as np
import pygame

from src.config import ARENA_RADIUS, EVA_BLACK, EVA_GREEN, EVA_ORANGE, EVA_STEEL, UMBILICAL_PYLON_POS
from src.engine3d import Mesh
from src.glb_loader import _upload_pygame_texture


# ---------------------------------------------------------------------------
# Data Structures
# ---------------------------------------------------------------------------

@dataclass
class BuildingCover:
    """Destructible tactical cover object on the battlefield (skyscraper, capacitor, basalt crag, blast-wall)."""
    x: float
    z: float
    w: float
    d: float
    max_h: float
    h: float
    hp: float = 100.0
    destroyed: bool = False
    mesh_key: str = "building"
    ruined_key: str = "building_ruined"
    yaw: float = 0.0
    tint: tuple[float, float, float] = (0.86, 0.89, 0.98)
    ruined_tint: tuple[float, float, float] = (0.82, 0.72, 0.70)
    width_ratio: float = 2.1


@dataclass
class MapProp:
    """Static high-detail architectural landmark, perimeter structure, or volumetric light beam."""
    mesh_key: str
    pos: tuple[float, float, float]
    rot_xyz: tuple[float, float, float] = (0.0, 0.0, 0.0)
    scale: tuple[float, float, float] = (1.0, 1.0, 1.0)
    tint: tuple[float, float, float] = (1.0, 1.0, 1.0)
    emissive: float = 0.0
    outline_width: float = 0.0
    fog_density: float = 0.0040
    is_fx: bool = False
    fx_color: tuple[float, float, float, float] = (0.4, 0.85, 1.0, 0.25)


@dataclass
class PowerCableSpan:
    """3D overhead catenary power transmission cable spanning between high-voltage towers."""
    start: tuple[float, float, float]
    end: tuple[float, float, float]
    sag: float = 5.5
    color: tuple[float, float, float, float] = (0.30, 0.82, 1.0, 0.82)
    width: float = 2.2


# ---------------------------------------------------------------------------
# Per-Chapter Evangelion Map Atmospheres & Metadata
# ---------------------------------------------------------------------------

CHAPTER_MAP_SPECS: dict[int, dict] = {
    1: {
        "name_cn": "第3新東京市・市街地迎撃エリア（夕暮れ）",
        "name_en": "SECTOR-01 // TOKYO-3 DOWNTOWN",
        "ground_key": "ground_ep1",
        "backdrop_key": "mountains_ep1",
        "pylon_tint": (1.00, 0.98, 0.96),
        "atmosphere": {
            "sky_mode": 0,
            "sky_zenith": (0.14, 0.09, 0.25),
            "sky_mid": (0.54, 0.19, 0.29),
            "sky_horizon": (0.98, 0.47, 0.18),
            "cloud_color": (1.00, 0.64, 0.34),
            "sun_color": (1.00, 0.88, 0.55),
            "fog_color": (0.56, 0.25, 0.26),
            "rim_color": (1.00, 0.54, 0.22),
            "shadow_tint": (0.44, 0.36, 0.52),
            "sun_dir": (0.55, 0.48, -0.68),
        },
    },
    2: {
        "name_cn": "箱根・二子山特設狙撃陣地（ヤシマ作戦）",
        "name_en": "SECTOR-02 // MT. FUTAGO — OPERATION YASHIMA",
        "ground_key": "ground_ep2",
        "backdrop_key": "mountains_ep2",
        "pylon_tint": (0.76, 0.96, 1.18),
        "atmosphere": {
            "sky_mode": 1,
            "sky_zenith": (0.02, 0.04, 0.12),
            "sky_mid": (0.06, 0.13, 0.27),
            "sky_horizon": (0.14, 0.35, 0.56),
            "cloud_color": (0.24, 0.56, 0.82),
            "sun_color": (0.52, 0.84, 1.00),
            "fog_color": (0.08, 0.16, 0.28),
            "rim_color": (0.34, 0.82, 1.00),
            "shadow_tint": (0.28, 0.34, 0.50),
            "sun_dir": (-0.42, 0.62, -0.66),
        },
    },
    3: {
        "name_cn": "松代・第2実験場／夕闇の高速道（参号機迎撃）",
        "name_en": "SECTOR-03 // MATSUSHIRO TEST SITE — BARDIEL",
        "ground_key": "ground_ep1",
        "backdrop_key": "mountains_ep1",
        "pylon_tint": (1.12, 0.76, 0.68),
        "atmosphere": {
            "sky_mode": 0,
            "sky_zenith": (0.22, 0.05, 0.12),
            "sky_mid": (0.68, 0.16, 0.14),
            "sky_horizon": (1.00, 0.38, 0.10),
            "cloud_color": (1.00, 0.48, 0.22),
            "sun_color": (1.00, 0.72, 0.28),
            "fog_color": (0.58, 0.18, 0.15),
            "rim_color": (1.00, 0.38, 0.14),
            "shadow_tint": (0.42, 0.22, 0.26),
            "sun_dir": (0.68, 0.32, -0.66),
        },
    },
    4: {
        "name_cn": "ジオフロント・NERV本部ピラミッド（地下空洞）",
        "name_en": "SECTOR-04 // GEOFRONT — NERV PYRAMID HQ",
        "ground_key": "ground_ep3",
        "backdrop_key": "mountains_ep3",
        "pylon_tint": (1.14, 0.82, 0.84),
        "atmosphere": {
            "sky_mode": 2,
            "sky_zenith": (0.10, 0.02, 0.05),
            "sky_mid": (0.42, 0.07, 0.11),
            "sky_horizon": (0.86, 0.24, 0.13),
            "cloud_color": (0.98, 0.36, 0.20),
            "sun_color": (1.00, 0.58, 0.26),
            "fog_color": (0.34, 0.09, 0.12),
            "rim_color": (1.00, 0.34, 0.18),
            "shadow_tint": (0.38, 0.22, 0.30),
            "sun_dir": (0.18, 0.86, -0.48),
        },
    },
    5: {
        "name_cn": "NERV本部最深部・セントラルドグマ（14年後）",
        "name_en": "SECTOR-05 // CENTRAL DOGMA — LILITH CHAMBER",
        "ground_key": "ground_ep4",
        "backdrop_key": "mountains_ep3",
        "pylon_tint": (1.18, 0.65, 0.72),
        "atmosphere": {
            "sky_mode": 2,
            "sky_zenith": (0.06, 0.01, 0.06),
            "sky_mid": (0.32, 0.04, 0.14),
            "sky_horizon": (0.78, 0.14, 0.20),
            "cloud_color": (0.94, 0.24, 0.34),
            "sun_color": (1.00, 0.38, 0.42),
            "fog_color": (0.28, 0.05, 0.12),
            "rim_color": (1.00, 0.26, 0.42),
            "shadow_tint": (0.32, 0.14, 0.26),
            "sun_dir": (0.12, 0.90, -0.42),
        },
    },
    6: {
        "name_cn": "フォースインパクト・ガフの扉（赤い大地）",
        "name_en": "SECTOR-06 // FOURTH IMPACT — DOOR OF GUF",
        "ground_key": "ground_ep4",
        "backdrop_key": "mountains_ep4",
        "pylon_tint": (1.25, 0.72, 0.66),
        "atmosphere": {
            "sky_mode": 3,
            "sky_zenith": (0.16, 0.02, 0.04),
            "sky_mid": (0.58, 0.06, 0.09),
            "sky_horizon": (0.96, 0.22, 0.12),
            "cloud_color": (1.00, 0.42, 0.22),
            "sun_color": (1.00, 0.82, 0.32),
            "fog_color": (0.42, 0.07, 0.09),
            "rim_color": (1.00, 0.32, 0.22),
            "shadow_tint": (0.36, 0.12, 0.18),
            "sun_dir": (0.05, 0.92, -0.38),
        },
    },
    7: {
        "name_cn": "マイナス宇宙・ゴルゴダオブジェクト（終焉決戦）",
        "name_en": "SECTOR-07 // ANTI-UNIVERSE — NEGATIVE SPACE",
        "ground_key": "ground_ep5",
        "backdrop_key": "mountains_ep5",
        "pylon_tint": (1.16, 1.04, 0.82),
        "atmosphere": {
            "sky_mode": 4,
            "sky_zenith": (0.03, 0.02, 0.07),
            "sky_mid": (0.14, 0.05, 0.16),
            "sky_horizon": (0.58, 0.16, 0.22),
            "cloud_color": (1.00, 0.78, 0.34),
            "sun_color": (1.00, 0.90, 0.56),
            "fog_color": (0.16, 0.06, 0.14),
            "rim_color": (1.00, 0.80, 0.32),
            "shadow_tint": (0.28, 0.22, 0.38),
            "sun_dir": (0.25, 0.88, -0.40),
        },
    },
}


# ---------------------------------------------------------------------------
# Fast Outward-Wound Geometry Builder for Architectural Landmarks
# ---------------------------------------------------------------------------

class ArchBuilder:
    """Clean outward-normal 3D architectural mesh builder with UV support."""

    def __init__(self) -> None:
        self.pos: list[list[float]] = []
        self.nrm: list[list[float]] = []
        self.col: list[list[float]] = []
        self.uv: list[list[float]] = []

    def add_tri(self, a, b, c, color, uv_abc=((0.0, 0.0), (1.0, 0.0), (0.5, 1.0))) -> None:
        va = np.asarray(a, dtype=np.float32)
        vb = np.asarray(b, dtype=np.float32)
        vc = np.asarray(c, dtype=np.float32)
        n = np.cross(vb - va, vc - va)
        ln = float(np.linalg.norm(n))
        n = (n / ln) if ln > 1e-7 else np.array([0.0, 1.0, 0.0], dtype=np.float32)
        for v, uv in zip((va, vb, vc), uv_abc):
            self.pos.append([float(v[0]), float(v[1]), float(v[2])])
            self.nrm.append([float(n[0]), float(n[1]), float(n[2])])
            self.col.append([float(color[0]), float(color[1]), float(color[2])])
            self.uv.append([float(uv[0]), float(uv[1])])

    def add_quad(self, a, b, c, d, color, uv_abcd=((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))) -> None:
        self.add_tri(a, b, c, color, (uv_abcd[0], uv_abcd[1], uv_abcd[2]))
        self.add_tri(a, c, d, color, (uv_abcd[0], uv_abcd[2], uv_abcd[3]))

    def add_box(self, center, size, color, taper_top: float = 1.0) -> None:
        cx, cy, cz = center
        hx, hy, hz = size[0] * 0.5, size[1] * 0.5, size[2] * 0.5
        tx, tz = hx * taper_top, hz * taper_top
        p000 = (cx - hx, cy - hy, cz - hz)
        p100 = (cx + hx, cy - hy, cz - hz)
        p101 = (cx + hx, cy - hy, cz + hz)
        p001 = (cx - hx, cy - hy, cz + hz)
        p010 = (cx - tx, cy + hy, cz - tz)
        p110 = (cx + tx, cy + hy, cz - tz)
        p111 = (cx + tx, cy + hy, cz + tz)
        p011 = (cx - tx, cy + hy, cz + tz)
        self.add_quad(p001, p101, p111, p011, color)
        self.add_quad(p100, p000, p010, p110, color)
        self.add_quad(p101, p100, p110, p111, color)
        self.add_quad(p000, p001, p011, p010, color)
        self.add_quad(p011, p111, p110, p010, color)
        self.add_quad(p000, p100, p101, p001, color)

    def add_prism_y(
        self, center, radius_bot, radius_top, height, sides, color, rot_offset: float = 0.0, cap_top: bool = True, cap_bot: bool = True
    ) -> None:
        cx, cy, cz = center
        y0, y1 = cy - height * 0.5, cy + height * 0.5
        bot, top = [], []
        for i in range(sides):
            ang = 2.0 * math.pi * i / sides + rot_offset
            ca, sa = math.cos(ang), math.sin(ang)
            bot.append((cx + radius_bot * ca, y0, cz + radius_bot * sa))
            top.append((cx + radius_top * ca, y1, cz + radius_top * sa))
        for i in range(sides):
            j = (i + 1) % sides
            # Counter-clockwise outward winding around +Y axis
            self.add_quad(bot[j], bot[i], top[i], top[j], color)
            if cap_top and radius_top > 1e-4:
                self.add_tri((cx, y1, cz), top[j], top[i], color)
            if cap_bot and radius_bot > 1e-4:
                self.add_tri((cx, y0, cz), bot[i], bot[j], color)

    def build(self, texture_id: int | None = None, pre_smooth: bool = False) -> Mesh:
        return Mesh(
            np.array(self.pos, dtype=np.float32),
            np.array(self.nrm, dtype=np.float32),
            np.array(self.col, dtype=np.float32),
            uvs=np.array(self.uv, dtype=np.float32),
            texture_id=texture_id,
            pre_smooth=pre_smooth,
        )


# ---------------------------------------------------------------------------
# High-Resolution (1536x1536) Custom UV Battlefield Ground Textures
# ---------------------------------------------------------------------------

def _w2px(wx: float, wz: float, size: int, half_span: float = 170.0) -> tuple[int, int]:
    u = (wx + half_span) / (2.0 * half_span)
    v = (wz + half_span) / (2.0 * half_span)
    return int(u * size), int(v * size)


def _draw_hazard_strip(surf: pygame.Surface, rect: pygame.Rect, c1=(238, 138, 22), c2=(24, 22, 28), step: int = 16) -> None:
    pygame.draw.rect(surf, c2, rect)
    clip = surf.get_clip()
    surf.set_clip(rect)
    for x in range(rect.x - rect.h, rect.right + rect.h, step * 2):
        pts = [(x, rect.bottom), (x + step, rect.bottom), (x + step + rect.h, rect.y), (x + rect.h, rect.y)]
        pygame.draw.polygon(surf, c1, pts)
    surf.set_clip(clip)


def _build_ground_texture_ep1(size: int = 1536) -> int:
    """Chapter 1: High-detail Tokyo-3 Downtown asphalt avenues, crosswalks, sidewalks & NERV Launch Hatch 01."""
    surf = pygame.Surface((size, size), pygame.SRCALPHA)
    surf.fill((34, 37, 48, 255))

    # Concrete city block tiles & sidewalk borders
    for bx in range(-154, 155, 22):
        for bz in range(-154, 155, 22):
            p0 = _w2px(bx - 8.5, bz - 8.5, size)
            p1 = _w2px(bx + 8.5, bz + 8.5, size)
            rect = pygame.Rect(p0[0], p0[1], max(2, p1[0] - p0[0]), max(2, p1[1] - p0[1]))
            pygame.draw.rect(surf, (46, 50, 64, 255), rect)
            pygame.draw.rect(surf, (66, 70, 86, 255), rect, 2)
            # Subtle rooftop/courtyard expansion seams
            pygame.draw.line(surf, (38, 41, 54, 255), (rect.centerx, rect.y + 4), (rect.centerx, rect.bottom - 4), 1)
            pygame.draw.line(surf, (38, 41, 54, 255), (rect.x + 4, rect.centery), (rect.right - 4, rect.centery), 1)

    # Major Tokyo-3 Multi-Lane Avenues
    road_col = (26, 29, 38, 255)
    curb_col = (94, 92, 102, 255)
    lane_amber = (232, 142, 42, 255)
    lane_white = (205, 206, 214, 255)
    for axis in (-66.0, -38.0, 0.0, 38.0, 66.0):
        hw = 7.2 if axis == 0.0 else 5.2
        # North-South avenue
        x0, _ = _w2px(axis - hw, 0, size)
        x1, _ = _w2px(axis + hw, 0, size)
        pygame.draw.rect(surf, road_col, (x0, 0, x1 - x0, size))
        pygame.draw.line(surf, curb_col, (x0, 0), (x0, size), 3)
        pygame.draw.line(surf, curb_col, (x1, 0), (x1, size), 3)
        cx = (x0 + x1) // 2
        pygame.draw.line(surf, lane_amber, (cx - 2, 0), (cx - 2, size), 2)
        pygame.draw.line(surf, lane_amber, (cx + 2, 0), (cx + 2, size), 2)
        for y in range(0, size, 32):
            pygame.draw.line(surf, lane_white, ((x0 + cx) // 2, y), ((x0 + cx) // 2, y + 14), 2)
            pygame.draw.line(surf, lane_white, ((x1 + cx) // 2, y), ((x1 + cx) // 2, y + 14), 2)

        # East-West avenue
        _, y0 = _w2px(0, axis - hw, size)
        _, y1 = _w2px(0, axis + hw, size)
        pygame.draw.rect(surf, road_col, (0, y0, size, y1 - y0))
        pygame.draw.line(surf, curb_col, (0, y0), (size, y0), 3)
        pygame.draw.line(surf, curb_col, (0, y1), (size, y1), 3)
        cy = (y0 + y1) // 2
        pygame.draw.line(surf, lane_amber, (0, cy - 2), (size, cy - 2), 2)
        pygame.draw.line(surf, lane_amber, (0, cy + 2), (size, cy + 2), 2)
        for x in range(0, size, 32):
            pygame.draw.line(surf, lane_white, (x, (y0 + cy) // 2), (x + 14, (y0 + cy) // 2), 2)
            pygame.draw.line(surf, lane_white, (x, (y1 + cy) // 2), (x + 14, (y1 + cy) // 2), 2)

    # Zebra crosswalks around major intersections
    for ix in (-38.0, 0.0, 38.0):
        for iz in (-38.0, 0.0, 38.0):
            cx, cy = _w2px(ix, iz, size)
            for off in (-32, 22):
                for s in range(-18, 19, 6):
                    pygame.draw.rect(surf, (212, 210, 206, 235), (cx + s, cy + off, 3, 12))
                    pygame.draw.rect(surf, (212, 210, 206, 235), (cx + off, cy + s, 12, 3))

    # Central Iconic NERV EVA-01 Retractable Armored Launch Hatch!
    p0 = _w2px(-14.5, -14.5, size)
    p1 = _w2px(14.5, 14.5, size)
    hatch = pygame.Rect(p0[0], p0[1], p1[0] - p0[0], p1[1] - p0[1])
    pygame.draw.rect(surf, (44, 48, 58, 255), hatch)
    _draw_hazard_strip(surf, pygame.Rect(hatch.x, hatch.y, hatch.w, 12))
    _draw_hazard_strip(surf, pygame.Rect(hatch.x, hatch.bottom - 12, hatch.w, 12))
    _draw_hazard_strip(surf, pygame.Rect(hatch.x, hatch.y, 12, hatch.h))
    _draw_hazard_strip(surf, pygame.Rect(hatch.right - 12, hatch.y, 12, hatch.h))
    inner = hatch.inflate(-32, -32)
    pygame.draw.rect(surf, (58, 62, 74, 255), inner)
    pygame.draw.rect(surf, (245, 134, 24, 255), inner, 3)
    pygame.draw.line(surf, (24, 26, 32, 255), (inner.centerx, inner.y), (inner.centerx, inner.bottom), 5)
    pygame.draw.circle(surf, (245, 142, 26, 255), inner.center, inner.w // 4, 3)

    # Player Launch Pad markings around (0, +42)
    pc = _w2px(0.0, 42.0, size)
    pygame.draw.circle(surf, (242, 138, 24, 230), pc, 52, 4)
    pygame.draw.circle(surf, (72, 245, 130, 180), pc, 36, 2)

    return _upload_pygame_texture(surf)


def _build_ground_texture_ep2(size: int = 1536) -> int:
    """Chapter 2: Mt. Futago Operation Yashima rocky volcanic ridge, sniper circles, glowing power conduits & drill crater."""
    surf = pygame.Surface((size, size), pygame.SRCALPHA)
    surf.fill((22, 28, 42, 255))

    # Stratified volcanic mountain ridge contour rings & basalt patches
    rng = random.Random(202)
    cx, cy = size // 2, size // 2
    for r in range(740, 120, -48):
        col = (20 + (r % 14), 27 + (r % 16), 42 + (r % 22), 255)
        pts = []
        for i in range(48):
            ang = 2.0 * math.pi * i / 48
            rad = r + rng.uniform(-22, 22)
            pts.append((cx + math.cos(ang) * rad, cy + math.sin(ang) * rad))
        pygame.draw.polygon(surf, col, pts)
        pygame.draw.polygon(surf, (36, 52, 78, 255), pts, 2)

    # Subtle basalt rock speckle texture across Mt. Futago ridge
    for _ in range(900):
        rx = rng.randint(0, size - 1)
        ry = rng.randint(0, size - 1)
        rw = rng.randint(6, 26)
        rh = rng.randint(4, 18)
        shade = rng.randint(-8, 12)
        pygame.draw.ellipse(surf, (max(10, 26 + shade), max(14, 34 + shade), max(24, 52 + shade), 180), (rx, ry, rw, rh))

    # Reinforced concrete Operation Yashima Firing Platform around player spawn (0, +42)
    p_sniper = _w2px(0.0, 42.0, size)
    pygame.draw.circle(surf, (40, 50, 68, 255), p_sniper, 118)
    pygame.draw.circle(surf, (62, 212, 255, 255), p_sniper, 118, 4)
    pygame.draw.circle(surf, (248, 146, 26, 240), p_sniper, 88, 3)
    pygame.draw.circle(surf, (62, 212, 255, 210), p_sniper, 52, 2)
    # Crosshair bearing ticks pointing toward Ramiel (-Z)
    for deg in range(0, 360, 15):
        ang = math.radians(deg)
        r0 = 92 if deg % 45 == 0 else 104
        pygame.draw.line(
            surf, (92, 228, 255, 230),
            (p_sniper[0] + math.cos(ang) * r0, p_sniper[1] + math.sin(ang) * r0),
            (p_sniper[0] + math.cos(ang) * 116, p_sniper[1] + math.sin(ang) * 116),
            3 if deg % 45 == 0 else 1,
        )

    # Glowing 180,000,000 kW Superconducting Power Conduits radiating from perimeter power towers to Pylon & Firing Pad!
    p_pylon = _w2px(UMBILICAL_PYLON_POS[0], UMBILICAL_PYLON_POS[2], size)
    for i in range(12):
        ang = 2.0 * math.pi * i / 12 + 0.14
        tx, tz = math.cos(ang) * 108.0, math.sin(ang) * 108.0
        pt = _w2px(tx, tz, size)
        target = p_pylon if (tz > -10.0) else p_sniper
        pygame.draw.line(surf, (18, 24, 34, 255), pt, target, 14)
        pygame.draw.line(surf, (44, 198, 255, 240), pt, target, 4)
        pygame.draw.line(surf, (175, 245, 255, 255), pt, target, 1)
        # Concrete substation foundation pad under each perimeter tower
        pygame.draw.circle(surf, (44, 54, 72, 255), pt, 24)
        pygame.draw.circle(surf, (245, 142, 26, 240), pt, 24, 3)

    # Central tactical road & Positron cooling trench connecting firing pad to Ramiel valley
    x0, y0 = _w2px(-7.0, -52.0, size)
    x1, y1 = _w2px(7.0, 56.0, size)
    pygame.draw.rect(surf, (34, 42, 58, 220), (x0, y0, x1 - x0, y1 - y0))
    pygame.draw.line(surf, (56, 218, 255, 220), (x0 + 4, y0), (x0 + 4, y1), 3)
    pygame.draw.line(surf, (56, 218, 255, 220), (x1 - 4, y0), (x1 - 4, y1), 3)

    # Scorched GeoFront Drill Crater directly beneath Ramiel (0, -46)!
    p_ram = _w2px(0.0, -46.0, size)
    for r, col in ((96, (16, 22, 34, 255)), (74, (24, 36, 56, 255)), (52, (32, 86, 132, 255)), (28, (96, 218, 255, 255))):
        pygame.draw.circle(surf, col, p_ram, r)
    pygame.draw.circle(surf, (245, 132, 28, 240), p_ram, 98, 4)

    return _upload_pygame_texture(surf)


def _build_ground_texture_ep3(size: int = 1536) -> int:
    """Chapter 3: GeoFront NERV HQ hexagonal armored deck, subterranean lake moat, catapult rails & blast scorch marks."""
    surf = pygame.Surface((size, size), pygame.SRCALPHA)
    surf.fill((28, 20, 26, 255))

    # Outer GeoFront Subterranean Artificial Lake / Crimson-Lit Water Basin
    cx, cy = size // 2, size // 2
    pygame.draw.circle(surf, (22, 46, 54, 255), (cx, cy), int(size * 0.49))
    pygame.draw.circle(surf, (34, 62, 70, 255), (cx, cy), int(size * 0.45), 14)
    # Subtle water ripples reflecting crimson GeoFront sky
    for r in range(int(size * 0.48), int(size * 0.34), -18):
        pygame.draw.circle(surf, (88, 36, 44, 120), (cx, cy), r, 2)

    # Main Octagonal / Circular Armored NERV GeoFront Combat Deck (radius ~116m)
    deck_r = int(size * (118.0 / 340.0))
    pygame.draw.circle(surf, (36, 30, 38, 255), (cx, cy), deck_r)
    pygame.draw.circle(surf, (220, 56, 42, 255), (cx, cy), deck_r, 8)
    pygame.draw.circle(surf, (248, 148, 32, 235), (cx, cy), deck_r - 16, 3)

    # Crisp Hexagonal NERV Structural Armor Grid across the GeoFront deck!
    hex_r = 34
    dx = hex_r * 1.5
    dy = hex_r * math.sqrt(3)
    clip_surf = pygame.Surface((size, size), pygame.SRCALPHA)
    for col_i in range(-14, 15):
        for row_i in range(-14, 15):
            hx = cx + col_i * dx
            hy = cy + row_i * dy + (dy * 0.5 if col_i % 2 != 0 else 0.0)
            if math.hypot(hx - cx, hy - cy) > deck_r - 22:
                continue
            pts = [
                (hx + math.cos(math.radians(60 * k)) * (hex_r - 2), hy + math.sin(math.radians(60 * k)) * (hex_r - 2))
                for k in range(6)
            ]
            # Occasional illuminated red-amber hexagonal conduit cells
            if (col_i * 7 + row_i * 11) % 13 == 0:
                pygame.draw.polygon(clip_surf, (62, 28, 32, 220), pts)
                pygame.draw.polygon(clip_surf, (226, 68, 44, 210), pts, 2)
            else:
                pygame.draw.polygon(clip_surf, (44, 38, 48, 220), pts)
                pygame.draw.polygon(clip_surf, (82, 54, 62, 180), pts, 2)
    surf.blit(clip_surf, (0, 0))

    # Central NERV EVA Catapult Rail Corridor leading straight toward NERV Pyramid HQ (-Z)
    x0, y0 = _w2px(-10.0, -116.0, size)
    x1, y1 = _w2px(10.0, 96.0, size)
    pygame.draw.rect(surf, (24, 20, 26, 255), (x0, y0, x1 - x0, y1 - y0))
    _draw_hazard_strip(surf, pygame.Rect(x0, y0, 10, y1 - y0), c1=(236, 56, 42), c2=(22, 16, 20), step=14)
    _draw_hazard_strip(surf, pygame.Rect(x1 - 10, y0, 10, y1 - y0), c1=(236, 56, 42), c2=(22, 16, 20), step=14)
    # Dual glowing red-amber rail tracks
    pygame.draw.line(surf, (248, 128, 36, 240), (x0 + 22, y0), (x0 + 22, y1), 3)
    pygame.draw.line(surf, (248, 128, 36, 240), (x1 - 22, y0), (x1 - 22, y1), 3)
    for yy in range(y0, y1, 34):
        pygame.draw.line(surf, (175, 42, 46, 200), (x0 + 14, yy), (x1 - 14, yy), 2)

    # Battle-scorched impact craters from Zeruel's 18-armor-plate breakthrough!
    rng = random.Random(303)
    for sx, sz, sr in ((0, -44, 66), (-26, -12, 42), (30, -8, 38), (0, 8, 48)):
        px, py = _w2px(sx, sz, size)
        pygame.draw.circle(surf, (20, 10, 14, 210), (px, py), sr)
        pygame.draw.circle(surf, (210, 62, 34, 180), (px, py), sr, 3)
        for _ in range(10):
            ang = rng.uniform(0, math.tau)
            pygame.draw.line(
                surf, (240, 96, 40, 190),
                (px + math.cos(ang) * sr * 0.25, py + math.sin(ang) * sr * 0.25),
                (px + math.cos(ang) * sr * 1.15, py + math.sin(ang) * sr * 1.15),
                2,
            )

    return _upload_pygame_texture(surf)


def _build_uv_ground_mesh(texture_id: int, half_span: float = 170.0, subdiv: int = 16) -> Mesh:
    """Build crisp subdivided UV-mapped ground mesh (strict +Y CCW winding)."""
    ab = ArchBuilder()
    step = (2.0 * half_span) / subdiv
    white = (1.0, 1.0, 1.0)
    for ix in range(subdiv):
        for iz in range(subdiv):
            x0 = -half_span + ix * step
            x1 = x0 + step
            z0 = -half_span + iz * step
            z1 = z0 + step
            u0, u1 = ix / subdiv, (ix + 1) / subdiv
            v0, v1 = iz / subdiv, (iz + 1) / subdiv
            # Counter-clockwise viewed from +Y: (x0,z1)->(x1,z1)->(x1,z0)->(x0,z0)
            ab.add_quad(
                (x0, 0.0, z1),
                (x1, 0.0, z1),
                (x1, 0.0, z0),
                (x0, 0.0, z0),
                white,
                uv_abcd=((u0, v1), (u1, v1), (u1, v0), (u0, v0)),
            )
    return ab.build(texture_id=texture_id, pre_smooth=True)


# ---------------------------------------------------------------------------
# High-Detail Sculpted Terrain, Landmarks & Chapter-Specific Cover Models
# ---------------------------------------------------------------------------

def _build_mountain_range(
    seed: int,
    inner_r: float,
    outer_r: float,
    min_h: float,
    max_h: float,
    col_low: tuple[float, float, float],
    col_high: tuple[float, float, float],
    segments: int = 72,
) -> Mesh:
    """Build smooth 2-tier layered alpine mountain range ring (replaces primitive 5-sided cones!)."""
    ab = ArchBuilder()
    rng = random.Random(seed)
    for tier in range(2):
        r_base = inner_r if tier == 0 else outer_r
        r_thick = 26.0 if tier == 0 else 44.0
        h_scale = 0.68 if tier == 0 else 1.18
        heights = []
        for i in range(segments):
            ang = 2.0 * math.pi * i / segments
            ridge = (
                0.50
                + 0.28 * math.sin(ang * (5 + tier * 2) + seed)
                + 0.16 * math.cos(ang * (11 + tier * 3) - seed * 0.7)
                + 0.12 * math.sin(ang * 19 + tier * 2.1)
                + rng.uniform(-0.06, 0.06)
            )
            h = (min_h + (max_h - min_h) * max(0.08, min(1.0, ridge))) * h_scale
            heights.append(h)

        for i in range(segments):
            j = (i + 1) % segments
            a0 = 2.0 * math.pi * i / segments
            a1 = 2.0 * math.pi * j / segments
            c0, s0 = math.cos(a0), math.sin(a0)
            c1, s1 = math.cos(a1), math.sin(a1)

            in0 = (c0 * (r_base - r_thick * 0.45), -1.0, s0 * (r_base - r_thick * 0.45))
            in1 = (c1 * (r_base - r_thick * 0.45), -1.0, s1 * (r_base - r_thick * 0.45))
            mid0 = (c0 * (r_base - r_thick * 0.12), heights[i] * 0.56, s0 * (r_base - r_thick * 0.12))
            mid1 = (c1 * (r_base - r_thick * 0.12), heights[j] * 0.56, s1 * (r_base - r_thick * 0.12))
            peak0 = (c0 * (r_base + r_thick * 0.18), heights[i], s0 * (r_base + r_thick * 0.18))
            peak1 = (c1 * (r_base + r_thick * 0.18), heights[j], s1 * (r_base + r_thick * 0.18))

            # Inward-facing slope faces toward center (0,0,0)!
            t = 0.0 if tier == 0 else 0.35
            c_bot = tuple(col_low[k] * (1.0 - t) + col_high[k] * t for k in range(3))
            c_top = col_high
            ab.add_quad(in0, in1, mid1, mid0, c_bot)
            ab.add_quad(mid0, mid1, peak1, peak0, c_top)

    return ab.build(pre_smooth=False)


def _build_geofront_cavern_ring() -> Mesh:
    """Chapter 3 Backdrop: 360-degree GeoFront Subterranean Cavern Wall + 18 Colossal Ribbed Mega-Pillars!"""
    ab = ArchBuilder()
    segs = 64
    r_wall = 206.0
    h_wall = 148.0
    wall_dark = (0.14, 0.08, 0.11)
    wall_mid = (0.22, 0.11, 0.15)
    rib_col = (0.28, 0.18, 0.22)
    red_glow = (0.98, 0.24, 0.16)

    # Outer cavernous rock & reinforced concrete perimeter wall facing inward
    for i in range(segs):
        j = (i + 1) % segs
        a0 = 2.0 * math.pi * i / segs
        a1 = 2.0 * math.pi * j / segs
        c0, s0 = math.cos(a0), math.sin(a0)
        c1, s1 = math.cos(a1), math.sin(a1)
        r0 = r_wall + math.sin(a0 * 9.0) * 6.0
        r1 = r_wall + math.sin(a1 * 9.0) * 6.0
        # Stepped lower wall + inward-curving dome arch
        p_b0, p_b1 = (c0 * r0, -1.0, s0 * r0), (c1 * r1, -1.0, s1 * r1)
        p_m0, p_m1 = (c0 * (r0 - 5.0), h_wall * 0.58, s0 * (r0 - 5.0)), (c1 * (r1 - 5.0), h_wall * 0.58, s1 * (r1 - 5.0))
        p_t0, p_t1 = (c0 * (r0 - 28.0), h_wall, s0 * (r0 - 28.0)), (c1 * (r1 - 28.0), h_wall, s1 * (r1 - 28.0))
        ab.add_quad(p_b0, p_b1, p_m1, p_m0, wall_dark)
        ab.add_quad(p_m0, p_m1, p_t1, p_t0, wall_mid)

    # 18 Colossal Structural GeoFront Support Mega-Pillars with glowing crimson alert bands!
    for i in range(18):
        ang = 2.0 * math.pi * i / 18 + 0.08
        px, pz = math.cos(ang) * 184.0, math.sin(ang) * 184.0
        ab.add_prism_y((px, 72.0, pz), 8.2, 6.0, 146.0, 8, rib_col)
        ab.add_prism_y((px, 6.0, pz), 11.2, 8.6, 12.0, 8, (0.20, 0.16, 0.20))
        # Glowing emergency red bands encircling each mega-pillar
        for by in (28.0, 72.0, 114.0):
            ab.add_prism_y((px, by, pz), 7.8, 7.8, 2.6, 8, red_glow)

    return ab.build(pre_smooth=False)


def _build_nerv_pyramid_hq() -> Mesh:
    """Iconic Monumental NERV Headquarters Black Pyramid Landmark (Chapter 3 GeoFront centerpiece!)."""
    ab = ArchBuilder()
    obsidian = (0.11, 0.11, 0.15)
    dark_steel = (0.19, 0.20, 0.26)
    plinth_col = (0.26, 0.24, 0.29)
    amber_slit = (1.00, 0.48, 0.14)
    crimson_beacon = (1.00, 0.18, 0.22)

    # Wide armored waterfront terrace plinth rising from GeoFront lake
    ab.add_box((0.0, 3.0, 0.0), (108.0, 6.0, 108.0), plinth_col, taper_top=0.92)
    ab.add_box((0.0, 7.2, 0.0), (96.0, 2.6, 96.0), dark_steel, taper_top=0.96)

    # Iconic 4-sided Black NERV Pyramid (stacked precision tiers with glowing light slits between tiers!)
    tiers = [
        (8.5, 22.0, 44.0, 34.0),
        (22.5, 36.0, 33.4, 23.4),
        (36.5, 50.0, 22.8, 12.8),
        (50.5, 65.0, 12.2, 1.4),
    ]
    for y0, y1, r0, r1 in tiers:
        cy = (y0 + y1) * 0.5
        h = y1 - y0
        ab.add_box((0.0, cy, 0.0), (r0 * 2.0, h, r0 * 2.0), obsidian, taper_top=r1 / r0)
        # Glowing orange-crimson recessed architectural window band at tier joint
        if y1 < 62.0:
            ab.add_box((0.0, y1 + 0.25, 0.0), (r1 * 2.04, 0.65, r1 * 2.04), amber_slit)

    # Diagonal structural corner armor ribs climbing all 4 pyramid edges
    for sx in (-1.0, 1.0):
        for sz in (-1.0, 1.0):
            ab.add_box((sx * 44.0, 11.5, sz * 44.0), (12.0, 15.0, 12.0), dark_steel, taper_top=0.65)
            ab.add_box((sx * 44.0, 19.6, sz * 44.0), (6.5, 1.8, 6.5), crimson_beacon)

    # Front grand NERV entrance portal arch facing +Z toward battlefield
    ab.add_box((0.0, 14.5, 42.5), (18.0, 12.0, 8.0), dark_steel, taper_top=0.82)
    ab.add_box((0.0, 13.5, 46.8), (10.5, 8.2, 1.2), amber_slit)

    # Apex MAGI Command Spire Beacon
    ab.add_prism_y((0.0, 68.5, 0.0), 2.2, 0.4, 7.5, 4, crimson_beacon, rot_offset=math.pi * 0.25)

    return ab.build(pre_smooth=False)


def _build_tokyo3_viaduct() -> Mesh:
    """High-detail Tokyo-3 Elevated Monorail / Expressway Viaduct Segment (length 52m along X)."""
    ab = ArchBuilder()
    concrete = (0.38, 0.40, 0.48)
    road_dark = (0.16, 0.18, 0.24)
    steel = (0.24, 0.27, 0.34)
    amber = (1.00, 0.62, 0.18)

    # Main elevated box-girder road deck at y = 13m
    ab.add_box((0.0, 12.4, 0.0), (54.0, 1.8, 9.6), concrete)
    ab.add_box((0.0, 13.4, 0.0), (54.0, 0.35, 8.2), road_dark)
    # Side concrete safety parapets & steel guardrails
    for sz in (-4.4, 4.4):
        ab.add_box((0.0, 14.2, sz), (54.0, 1.5, 0.65), concrete)
        ab.add_box((0.0, 15.1, sz), (54.0, 0.25, 0.35), steel)

    # Heavy fluted concrete support piers
    for px in (-18.0, 0.0, 18.0):
        ab.add_box((px, 6.0, 0.0), (3.4, 12.0, 4.2), concrete, taper_top=1.18)
        ab.add_box((px, 11.2, 0.0), (4.2, 1.4, 8.8), concrete)
        ab.add_box((px, 0.9, 0.0), (4.8, 1.8, 5.4), steel)

    # Overhead expressway gantry arch + glowing amber streetlamp heads
    for gx in (-12.0, 12.0):
        for sz in (-4.4, 4.4):
            ab.add_box((gx, 18.0, sz), (0.55, 6.4, 0.55), steel)
        ab.add_box((gx, 21.0, 0.0), (0.70, 0.70, 9.6), steel)
        ab.add_box((gx, 20.5, 0.0), (0.90, 0.35, 4.6), amber)

    return ab.build(pre_smooth=False)


def _build_eva_power_tower() -> Mesh:
    """Authentic Japanese/Evangelion Steel Lattice High-Voltage Transmission Tower (鉄塔, normalized height 1.0)."""
    ab = ArchBuilder()
    steel = (0.34, 0.37, 0.44)
    steel_dark = (0.20, 0.23, 0.29)
    insulator = (0.76, 0.86, 0.96)
    beacon = (1.00, 0.18, 0.18)

    # 4 concrete footing pedestals at corners
    for sx in (-1.0, 1.0):
        for sz in (-1.0, 1.0):
            ab.add_box((sx * 0.20, 0.03, sz * 0.20), (0.07, 0.06, 0.07), steel_dark)

    # 5 tapered lattice tower tiers with corner girders + horizontal frames + diagonal cross-braces!
    tiers = [
        (0.04, 0.22, 0.20, 0.145),
        (0.22, 0.42, 0.145, 0.105),
        (0.42, 0.62, 0.105, 0.076),
        (0.62, 0.82, 0.076, 0.052),
        (0.82, 0.95, 0.052, 0.022),
    ]
    for y0, y1, r0, r1 in tiers:
        ym = (y0 + y1) * 0.5
        th = y1 - y0
        rm = (r0 + r1) * 0.5
        # 4 inclined corner legs (approximated with clean tapered girder segments)
        for sx in (-1.0, 1.0):
            for sz in (-1.0, 1.0):
                p_bot = (sx * r0, y0, sz * r0)
                p_top = (sx * r1, y1, sz * r1)
                mid = ((p_bot[0] + p_top[0]) * 0.5, ym, (p_bot[2] + p_top[2]) * 0.5)
                ab.add_box(mid, (0.022, th * 1.04, 0.022), steel)
        # Horizontal tie-beams around perimeter at top of tier
        ab.add_box((0.0, y1, r1), (r1 * 2.1, 0.015, 0.015), steel)
        ab.add_box((0.0, y1, -r1), (r1 * 2.1, 0.015, 0.015), steel)
        ab.add_box((r1, y1, 0.0), (0.015, 0.015, r1 * 2.1), steel)
        ab.add_box((-r1, y1, 0.0), (0.015, 0.015, r1 * 2.1), steel)
        # Mid-tier horizontal & inner cross-brace ribs for unmistakable steel lattice silhouette
        ab.add_box((0.0, ym, rm), (rm * 1.95, 0.012, 0.012), steel_dark)
        ab.add_box((0.0, ym, -rm), (rm * 1.95, 0.012, 0.012), steel_dark)
        ab.add_box((rm, ym, 0.0), (0.012, 0.012, rm * 1.95), steel_dark)
        ab.add_box((-rm, ym, 0.0), (0.012, 0.012, rm * 1.95), steel_dark)
        # Internal diamond truss struts
        ab.add_box((0.0, ym, 0.0), (rm * 1.7, 0.012, 0.012), steel_dark)
        ab.add_box((0.0, ym, 0.0), (0.012, 0.012, rm * 1.7), steel_dark)

    # 3 Iconic Wide Sweeping High-Voltage Steel Cross-Arms + Hanging Ceramic Insulators!
    for arm_y, half_span, thick in ((0.56, 0.36, 0.032), (0.72, 0.42, 0.030), (0.86, 0.30, 0.026)):
        ab.add_box((0.0, arm_y, 0.0), (half_span * 2.0, thick, 0.042), steel, taper_top=0.82)
        ab.add_box((0.0, arm_y + 0.026, 0.0), (half_span * 1.55, 0.014, 0.022), steel_dark)
        # Hanging high-voltage insulator strings at both tips
        for side in (-1.0, 1.0):
            ab.add_prism_y((side * (half_span - 0.02), arm_y - 0.045, 0.0), 0.014, 0.018, 0.068, 6, insulator)
            ab.add_prism_y((side * (half_span * 0.62), arm_y - 0.040, 0.0), 0.012, 0.015, 0.056, 6, insulator)

    # Summit lightning spire & glowing red aviation warning beacon
    ab.add_prism_y((0.0, 0.975, 0.0), 0.014, 0.004, 0.06, 6, steel)
    ab.add_prism_y((0.0, 0.995, 0.0), 0.018, 0.010, 0.022, 6, beacon)
    return ab.build(pre_smooth=False)


def _build_tokyo3_fortress_tower() -> Mesh:
    """Authentic Evangelion Tokyo-3 Retractable Brutalist Armored Skyscraper (normalized height 1.0)."""
    ab = ArchBuilder()
    concrete = (0.30, 0.33, 0.42)
    steel_dark = (0.16, 0.19, 0.26)
    glass = (0.20, 0.26, 0.38)
    win_warm = (0.98, 0.64, 0.28)
    orange = EVA_ORANGE

    # Heavy subterranean retractable concrete-and-titanium collar plinth
    ab.add_box((0.0, 0.06, 0.0), (0.58, 0.12, 0.54), steel_dark, taper_top=0.92)
    # Lower armored shaft
    ab.add_box((0.0, 0.30, 0.0), (0.48, 0.40, 0.46), concrete, taper_top=0.95)
    # Recessed upper tower tier
    ab.add_box((0.0, 0.68, 0.0), (0.39, 0.40, 0.38), concrete, taper_top=0.94)
    # Dark glazed curtain-wall recesses & sunset-reflecting window strips on all 4 facades
    for wy in (0.18, 0.26, 0.34, 0.42):
        ab.add_box((0.0, wy, 0.0), (0.50, 0.028, 0.42), glass)
        ab.add_box((0.0, wy, 0.0), (0.44, 0.028, 0.48), glass)
    for wy in (0.56, 0.64, 0.72, 0.80):
        col_w = win_warm if wy in (0.56, 0.72) else glass
        ab.add_box((0.0, wy, 0.0), (0.41, 0.026, 0.34), col_w)
        ab.add_box((0.0, wy, 0.0), (0.35, 0.026, 0.40), col_w)

    # 4 heavy brutalist vertical corner armor buttresses
    for sx in (-1.0, 1.0):
        for sz in (-1.0, 1.0):
            ab.add_box((sx * 0.23, 0.36, sz * 0.22), (0.08, 0.64, 0.08), steel_dark, taper_top=0.80)

    # Rooftop armored crown, HVAC cooling blocks, radar mast & red/orange beacon
    ab.add_box((0.0, 0.90, 0.0), (0.34, 0.05, 0.34), steel_dark)
    ab.add_box((-0.08, 0.94, 0.06), (0.11, 0.06, 0.12), concrete)
    ab.add_box((0.09, 0.935, -0.06), (0.10, 0.05, 0.10), concrete)
    ab.add_prism_y((0.0, 0.96, 0.0), 0.014, 0.005, 0.09, 6, steel_dark)
    ab.add_box((0.0, 0.995, 0.0), (0.032, 0.022, 0.032), orange)
    return ab.build(pre_smooth=False)


def _build_tokyo3_twin_spire() -> Mesh:
    """Authentic Tokyo-3 Twin-Wing Steel & Glass High-Rise with Elevated Skybridge (normalized height 1.0)."""
    ab = ArchBuilder()
    steel = (0.24, 0.28, 0.38)
    dark = (0.14, 0.17, 0.24)
    glass_hi = (0.36, 0.46, 0.62)
    win_gold = (0.98, 0.68, 0.30)

    # Shared armored podium base
    ab.add_box((0.0, 0.07, 0.0), (0.58, 0.14, 0.42), dark, taper_top=0.94)
    # Twin tall offset skyscraper wings (left taller, right stepped)
    ab.add_box((-0.14, 0.50, 0.0), (0.23, 0.78, 0.32), steel, taper_top=0.96)
    ab.add_box((0.15, 0.43, 0.02), (0.21, 0.64, 0.30), steel, taper_top=0.96)
    # Elevated enclosed steel-and-glass skybridge connecting both wings
    ab.add_box((0.0, 0.52, 0.0), (0.16, 0.09, 0.18), glass_hi)
    # Horizontal floor window bands
    for wy in (0.22, 0.32, 0.42, 0.58, 0.68, 0.78):
        col = win_gold if wy in (0.32, 0.68) else glass_hi
        ab.add_box((-0.14, wy, 0.0), (0.25, 0.024, 0.28), col)
        if wy <= 0.68:
            ab.add_box((0.15, wy, 0.02), (0.23, 0.024, 0.26), col)
    # Rooftop crown & broadcast spire
    ab.add_box((-0.14, 0.91, 0.0), (0.18, 0.04, 0.24), dark)
    ab.add_prism_y((-0.14, 0.965, 0.0), 0.012, 0.004, 0.08, 6, steel)
    ab.add_box((0.15, 0.77, 0.02), (0.16, 0.04, 0.22), dark)
    return ab.build(pre_smooth=False)


def _build_nerv_launch_hatch() -> Mesh:
    """3D Recessed Octagonal NERV EVA Underground Launch Hatch Collar (Chapter 1 center landmark)."""
    ab = ArchBuilder()
    steel_dark = (0.18, 0.20, 0.26)
    steel_mid = (0.30, 0.33, 0.40)
    orange = EVA_ORANGE
    # Raised outer beveled blast curb ring (low height 0.55m so EVA steps smoothly over it!)
    for side in (-1.0, 1.0):
        ab.add_box((0.0, 0.26, side * 14.5), (30.0, 0.52, 1.6), steel_mid, taper_top=0.82)
        ab.add_box((side * 14.5, 0.26, 0.0), (1.6, 0.52, 27.6), steel_mid, taper_top=0.82)
    # 4 Corner floodlight warning beacons
    for sx in (-14.5, 14.5):
        for sz in (-14.5, 14.5):
            ab.add_box((sx, 1.2, sz), (1.8, 2.4, 1.8), steel_dark, taper_top=0.72)
            ab.add_box((sx, 2.6, sz), (1.1, 0.55, 1.1), orange)
    return ab.build(pre_smooth=False)


def _build_yashima_capacitor() -> Mesh:
    """Chapter 2 Cover: High-Detail NERV Operation Yashima Superconducting Capacitor Fortress (normalized height ~1.0)."""
    ab = ArchBuilder()
    base_col = (0.22, 0.26, 0.35)
    silo_col = (0.32, 0.38, 0.48)
    dark = (0.12, 0.15, 0.22)
    cyan = (0.28, 0.88, 1.00)
    orange = EVA_ORANGE

    # Flared armored bunker base
    ab.add_prism_y((0.0, 0.12, 0.0), 0.46, 0.38, 0.24, 8, base_col)
    # 4 corner blast-shield buttress fins
    for ang_deg in (45, 135, 225, 315):
        a = math.radians(ang_deg)
        ab.add_box((math.cos(a) * 0.34, 0.22, math.sin(a) * 0.34), (0.14, 0.44, 0.14), dark, taper_top=0.6)
    # Main central superconducting cooling cylinder
    ab.add_prism_y((0.0, 0.52, 0.0), 0.26, 0.22, 0.62, 12, silo_col)
    # 4 glowing cobalt-cyan superconducting coil rings
    for ry in (0.32, 0.46, 0.60, 0.74):
        ab.add_prism_y((0.0, ry, 0.0), 0.29, 0.29, 0.05, 12, cyan)
    # Twin side high-voltage insulator stacks
    for sx in (-0.28, 0.28):
        ab.add_prism_y((sx, 0.44, 0.0), 0.09, 0.07, 0.54, 8, dark)
        ab.add_prism_y((sx, 0.72, 0.0), 0.11, 0.05, 0.08, 8, orange)
    # Top radiator cap & energy discharge spire
    ab.add_prism_y((0.0, 0.86, 0.0), 0.26, 0.14, 0.10, 8, dark)
    ab.add_prism_y((0.0, 0.95, 0.0), 0.05, 0.015, 0.12, 6, cyan)
    return ab.build(pre_smooth=False)


def _build_basalt_crag() -> Mesh:
    """Chapter 2 Cover: Sculpted Mt. Futago Volcanic Basalt Rock Spire Cluster + NERV Sensor Mast (normalized height 1.0)."""
    ab = ArchBuilder()
    rock_dark = (0.18, 0.22, 0.30)
    rock_mid = (0.26, 0.31, 0.42)
    rock_hi = (0.34, 0.40, 0.52)

    # Central stepped basalt spire
    ab.add_prism_y((0.0, 0.24, 0.0), 0.48, 0.32, 0.48, 7, rock_dark, rot_offset=0.2)
    ab.add_prism_y((-0.02, 0.60, 0.02), 0.31, 0.14, 0.38, 7, rock_mid, rot_offset=0.5)
    ab.add_prism_y((-0.03, 0.84, 0.01), 0.14, 0.03, 0.18, 6, rock_hi, rot_offset=0.8)

    # Flanking stratified basalt crag outcrops
    ab.add_prism_y((0.26, 0.28, 0.18), 0.28, 0.11, 0.56, 6, rock_mid, rot_offset=1.1)
    ab.add_prism_y((-0.28, 0.22, -0.16), 0.26, 0.10, 0.44, 6, rock_dark, rot_offset=0.4)
    ab.add_prism_y((0.12, 0.18, -0.28), 0.24, 0.09, 0.36, 5, rock_mid, rot_offset=0.9)

    # Embedded NERV tactical rangefinder mast & orange warning beacon on ridge crest
    ab.add_box((0.02, 0.90, 0.02), (0.04, 0.20, 0.04), EVA_STEEL)
    ab.add_box((0.02, 0.99, 0.02), (0.07, 0.04, 0.07), EVA_ORANGE)
    return ab.build(pre_smooth=False)


def _build_ruined_cover() -> Mesh:
    """Blasted, scorched molten rubble stump when a capacitor or bastion is destroyed (normalized height 1.0)."""
    ab = ArchBuilder()
    charred = (0.14, 0.13, 0.16)
    rubble = (0.24, 0.20, 0.22)
    ember = (1.00, 0.38, 0.10)
    ab.add_prism_y((0.0, 0.28, 0.0), 0.56, 0.40, 0.56, 8, charred)
    ab.add_prism_y((0.18, 0.46, -0.14), 0.26, 0.10, 0.52, 6, rubble, rot_offset=0.4)
    ab.add_prism_y((-0.20, 0.38, 0.16), 0.24, 0.08, 0.44, 5, rubble, rot_offset=1.2)
    ab.add_box((-0.06, 0.65, 0.04), (0.06, 0.55, 0.06), (0.30, 0.26, 0.26))
    ab.add_prism_y((0.0, 0.52, 0.0), 0.22, 0.14, 0.16, 7, ember)
    return ab.build(pre_smooth=False)


def _build_geofront_bastion() -> Mesh:
    """Chapter 3 Cover: Heavy NERV GeoFront Sloped Armored Blast-Shield Fortress (normalized height 1.0)."""
    ab = ArchBuilder()
    armor = (0.24, 0.22, 0.28)
    dark = (0.13, 0.12, 0.17)
    steel = (0.36, 0.34, 0.40)
    crimson = (0.94, 0.20, 0.18)
    amber = EVA_ORANGE

    # Wide sloped fortress plinth
    ab.add_box((0.0, 0.15, 0.0), (0.76, 0.30, 0.72), dark, taper_top=0.86)
    # Main sloped hexagonal/trapezoidal armor citadel
    ab.add_box((0.0, 0.54, 0.0), (0.58, 0.52, 0.54), armor, taper_top=0.72)
    # Heavy vertical blast ribs on all 4 faces
    for sx in (-0.28, 0.28):
        ab.add_box((sx, 0.45, 0.0), (0.09, 0.74, 0.60), steel, taper_top=0.75)
    for sz in (-0.26, 0.26):
        ab.add_box((0.0, 0.45, sz), (0.62, 0.74, 0.09), steel, taper_top=0.75)
    # Glowing crimson-amber NERV security alert visor slit
    ab.add_box((0.0, 0.68, 0.0), (0.50, 0.06, 0.48), crimson)
    # Crown turret cap & antenna fin
    ab.add_box((0.0, 0.87, 0.0), (0.36, 0.14, 0.36), dark, taper_top=0.75)
    ab.add_box((0.0, 0.96, 0.0), (0.12, 0.08, 0.22), amber)
    return ab.build(pre_smooth=False)


def _build_inverted_geofront_tower() -> Mesh:
    """Chapter 3 Iconic GeoFront Ceiling: Upside-Down Retracted Tokyo-3 Skyscraper hanging from cavern ceiling!"""
    ab = ArchBuilder()
    body = (0.20, 0.18, 0.24)
    dark = (0.12, 0.10, 0.15)
    win = (0.98, 0.52, 0.20)
    # Base anchor anchored at y = 0, building hangs DOWNWARD to y = -1.0!
    ab.add_box((0.0, -0.06, 0.0), (0.62, 0.12, 0.62), dark)
    ab.add_box((0.0, -0.46, 0.0), (0.44, 0.72, 0.44), body, taper_top=1.08)
    ab.add_box((0.0, -0.90, 0.0), (0.28, 0.18, 0.28), dark)
    for wy in (-0.22, -0.40, -0.58, -0.74):
        ab.add_box((0.0, wy, 0.0), (0.46, 0.035, 0.46), win)
    return ab.build(pre_smooth=False)


def _build_volumetric_light_cone() -> Mesh:
    """Open tapered volumetric cone pointing +Y (narrow bottom -> wide top, for Midnight Searchlights)."""
    ab = ArchBuilder()
    ab.add_prism_y((0.0, 0.5, 0.0), 0.12, 1.0, 1.0, 14, (1.0, 1.0, 1.0), cap_top=False, cap_bot=False)
    return ab.build(pre_smooth=True)


def _build_breach_light_shaft() -> Mesh:
    """Open tapered volumetric shaft pouring DOWN from ceiling breach (narrow top -> wide ground pool)."""
    ab = ArchBuilder()
    ab.add_prism_y((0.0, 0.5, 0.0), 1.0, 0.22, 1.0, 14, (1.0, 1.0, 1.0), cap_top=False, cap_bot=False)
    return ab.build(pre_smooth=True)


def _build_upgraded_umbilical_pylon() -> Mesh:
    """Upgraded Multi-Tiered NERV Armored Umbilical Power Station (replaces simple 4-box pylon)."""
    ab = ArchBuilder()
    steel_dark = (0.16, 0.18, 0.24)
    steel_mid = (0.28, 0.31, 0.38)
    orange = EVA_ORANGE
    green = EVA_GREEN

    # Heavy octagonal concrete & titanium blast base
    ab.add_prism_y((0.0, 1.1, 0.0), 4.2, 3.3, 2.2, 8, steel_dark)
    ab.add_prism_y((0.0, 2.6, 0.0), 3.1, 2.5, 1.2, 8, steel_mid)
    # 4 armored leg buttresses
    for deg in (45, 135, 225, 315):
        a = math.radians(deg)
        ab.add_box((math.cos(a) * 2.4, 3.6, math.sin(a) * 2.4), (0.85, 5.2, 0.85), steel_mid, taper_top=0.55)
    # Central ribbed power conduit tower
    ab.add_prism_y((0.0, 6.8, 0.0), 1.75, 1.35, 7.6, 8, steel_dark)
    # 4 glowing vertical superconducting power tubes
    for deg in (0, 90, 180, 270):
        a = math.radians(deg)
        ab.add_prism_y((math.cos(a) * 1.55, 6.6, math.sin(a) * 1.55), 0.22, 0.22, 6.8, 6, green)
    # Iconic NERV twin-wing umbilical connector gantry at y = 10.6m
    ab.add_box((0.0, 10.6, 0.0), (5.2, 1.2, 1.8), orange, taper_top=0.88)
    ab.add_box((0.0, 10.6, 0.0), (2.4, 1.5, 2.4), steel_mid)
    # Glowing upper energy capacitor core & communication spire
    ab.add_prism_y((0.0, 12.2, 0.0), 1.1, 0.55, 1.9, 8, green)
    ab.add_prism_y((0.0, 14.0, 0.0), 0.25, 0.06, 2.2, 6, orange)
    return ab.build(pre_smooth=False)


def _build_ground_texture_ep4(size: int = 1536) -> int:
    """Chapters 5-6: Fourth Impact Core-Red L-Field fractured ground with glowing crimson Door-of-Guf seal rings."""
    surf = pygame.Surface((size, size), pygame.SRCALPHA)
    surf.fill((46, 10, 14, 255))
    cx, cy = size // 2, size // 2
    # Deep crimson core-earth concentric strata
    for r, col in (
        (740, (56, 12, 16, 255)),
        (610, (42, 8, 12, 255)),
        (460, (66, 14, 18, 255)),
        (310, (48, 10, 14, 255)),
        (165, (86, 18, 24, 255)),
    ):
        pygame.draw.circle(surf, col, (cx, cy), r)
        pygame.draw.circle(surf, (238, 64, 48, 220), (cx, cy), r, 4)

    # Glowing molten crimson-gold fault cracks & cross fissures radiating across core-earth!
    rng = random.Random(404)
    for _ in range(42):
        ang = rng.uniform(0, math.tau)
        r0 = rng.uniform(40, 220)
        r1 = rng.uniform(360, 740)
        p0 = (cx + math.cos(ang) * r0, cy + math.sin(ang) * r0)
        pm = (cx + math.cos(ang + rng.uniform(-0.12, 0.12)) * ((r0 + r1) * 0.5), cy + math.sin(ang + rng.uniform(-0.12, 0.12)) * ((r0 + r1) * 0.5))
        p1 = (cx + math.cos(ang) * r1, cy + math.sin(ang) * r1)
        pygame.draw.lines(surf, (22, 4, 8, 240), False, [p0, pm, p1], 9)
        pygame.draw.lines(surf, (255, 76, 42, 235), False, [p0, pm, p1], 3)

    # Giant Sacred Fourth Impact Octagram Seal centered beneath the Door of Guf
    for rot in (0.0, 22.5):
        pts = [
            (cx + math.cos(math.radians(rot + k * 45)) * 410, cy + math.sin(math.radians(rot + k * 45)) * 410)
            for k in range(8)
        ]
        pygame.draw.polygon(surf, (255, 184, 62, 210), pts, 4)
    pygame.draw.line(surf, (255, 206, 98, 220), (cx, 120), (cx, size - 120), 4)
    pygame.draw.line(surf, (255, 206, 98, 220), (120, cy), (size - 120, cy), 4)
    return _upload_pygame_texture(surf)


def _build_ground_texture_ep5(size: int = 1536) -> int:
    """Chapter 7: Anti-Universe Negative Space mirror-obsidian conceptual grid with luminous golden Golgotha rings."""
    surf = pygame.Surface((size, size), pygame.SRCALPHA)
    surf.fill((12, 10, 22, 255))
    cx, cy = size // 2, size // 2
    # Crisp glowing gold & crimson Anti-Universe coordinate grid
    step = 64
    for g in range(0, size + 1, step):
        col = (196, 152, 58, 170) if (g // step) % 4 == 0 else (72, 46, 86, 155)
        w = 3 if (g // step) % 4 == 0 else 1
        pygame.draw.line(surf, col, (g, 0), (g, size), w)
        pygame.draw.line(surf, col, (0, g), (size, g), w)
    # Concentric conceptual Golgotha rings radiating from center
    for r, col, w in (
        (580, (255, 72, 92, 195), 4),
        (430, (255, 210, 96, 235), 5),
        (290, (240, 238, 255, 190), 3),
        (145, (255, 72, 92, 220), 4),
    ):
        pygame.draw.circle(surf, col, (cx, cy), r, w)
    # Central luminous Anti-Universe white-gold cross
    pygame.draw.line(surf, (255, 236, 178, 230), (cx - 460, cy), (cx + 460, cy), 4)
    pygame.draw.line(surf, (255, 236, 178, 230), (cx, cy - 460), (cx, cy + 460), 4)
    return _upload_pygame_texture(surf)


def _build_fourth_impact_backdrop() -> Mesh:
    """Chapter 6 Backdrop: Ring of titanic fractured red core-earth spires & floating monolith slabs!"""
    ab = ArchBuilder()
    rng = random.Random(606)
    segs = 48
    for i in range(segs):
        ang = 2.0 * math.pi * i / segs
        r = 166.0 + rng.uniform(-12.0, 18.0)
        h = rng.uniform(38.0, 96.0)
        px, pz = math.cos(ang) * r, math.sin(ang) * r
        col = (0.34, 0.07, 0.10) if i % 2 == 0 else (0.22, 0.05, 0.08)
        ab.add_prism_y((px, h * 0.45, pz), 12.0, 3.2, h, 5, col, rot_offset=ang)
        if i % 3 == 0:
            # Floating crimson-lit monolith slabs hovering around the Impact perimeter!
            fy = rng.uniform(44.0, 92.0)
            ab.add_box((math.cos(ang) * 140.0, fy, math.sin(ang) * 140.0), (8.5, 22.0, 4.2), (0.38, 0.10, 0.14))
            ab.add_box((math.cos(ang) * 140.0, fy + 11.4, math.sin(ang) * 140.0), (8.8, 1.4, 4.5), (1.0, 0.34, 0.20))
    return ab.build(pre_smooth=False)


def _build_anti_universe_backdrop() -> Mesh:
    """Chapter 7 Backdrop: Surreal Anti-Universe Ring of 16 Monumental Floating Golgotha Obelisks & Sky Crosses!"""
    ab = ArchBuilder()
    obsidian = (0.10, 0.09, 0.16)
    gold = (1.00, 0.80, 0.28)
    crimson = (0.98, 0.18, 0.28)
    for i in range(16):
        ang = 2.0 * math.pi * i / 16
        px, pz = math.cos(ang) * 165.0, math.sin(ang) * 165.0
        h = 96.0 if i % 2 == 0 else 68.0
        ab.add_box((px, h * 0.5 + 8.0, pz), (10.0, h, 10.0), obsidian, taper_top=0.42)
        ab.add_box((px, h * 0.72, pz), (10.8, 2.2, 10.8), gold if i % 2 == 0 else crimson)
        # Floating inverted pyramid crown above every other obelisk
        if i % 2 == 0:
            ab.add_prism_y((px, h + 22.0, pz), 1.0, 9.5, 16.0, 4, gold, rot_offset=math.pi * 0.25)
    return ab.build(pre_smooth=False)


def _build_impact_monolith() -> Mesh:
    """Destructible Fourth Impact / Anti-Universe Floating Core-Earth Monolith Slab (normalized height 1.0)."""
    ab = ArchBuilder()
    ab.add_box((0.0, 0.48, 0.0), (0.44, 0.88, 0.34), (0.28, 0.09, 0.14), taper_top=0.88)
    ab.add_box((0.0, 0.50, 0.0), (0.48, 0.06, 0.38), (1.00, 0.34, 0.18))
    ab.add_box((0.0, 0.94, 0.0), (0.34, 0.08, 0.26), (1.00, 0.78, 0.28))
    return ab.build(pre_smooth=False)


def _build_golgotha_obelisk() -> Mesh:
    """Destructible Anti-Universe Obsidian-Gold Golgotha Obelisk Pillar (normalized height 1.0)."""
    ab = ArchBuilder()
    ab.add_box((0.0, 0.12, 0.0), (0.52, 0.24, 0.52), (0.14, 0.12, 0.22), taper_top=0.82)
    ab.add_box((0.0, 0.58, 0.0), (0.36, 0.68, 0.36), (0.94, 0.92, 0.96), taper_top=0.62)
    ab.add_box((0.0, 0.64, 0.0), (0.40, 0.05, 0.40), (1.00, 0.80, 0.28))
    ab.add_prism_y((0.0, 0.95, 0.0), 0.22, 0.02, 0.12, 4, (1.00, 0.18, 0.28), rot_offset=math.pi * 0.25)
    return ab.build(pre_smooth=False)


def build_all_map_meshes() -> dict[str, Mesh]:
    """Build all 5 distinct UV-textured chapter grounds, sculpted terrains, landmarks, and cover models."""
    meshes: dict[str, Mesh] = {}

    # 5 Distinct 1536x1536 UV-Textured Chapter Grounds (Tokyo-3, Mt. Futago, GeoFront, Fourth Impact, Anti-Universe!)
    tex1 = _build_ground_texture_ep1(1536)
    tex2 = _build_ground_texture_ep2(1536)
    tex3 = _build_ground_texture_ep3(1536)
    tex4 = _build_ground_texture_ep4(1536)
    tex5 = _build_ground_texture_ep5(1536)
    meshes["ground_ep1"] = _build_uv_ground_mesh(tex1)
    meshes["ground_ep2"] = _build_uv_ground_mesh(tex2)
    meshes["ground_ep3"] = _build_uv_ground_mesh(tex3)
    meshes["ground_ep4"] = _build_uv_ground_mesh(tex4)
    meshes["ground_ep5"] = _build_uv_ground_mesh(tex5)
    meshes["ground"] = meshes["ground_ep1"]  # backward-compatible default for Main Menu

    # 5 Distinct Multi-Layered Sculpted Backdrops
    meshes["mountains_ep1"] = _build_mountain_range(
        seed=11, inner_r=154.0, outer_r=194.0, min_h=28.0, max_h=72.0,
        col_low=(0.14, 0.11, 0.22), col_high=(0.34, 0.19, 0.29),
    )
    meshes["mountains_ep2"] = _build_mountain_range(
        seed=22, inner_r=148.0, outer_r=190.0, min_h=34.0, max_h=88.0,
        col_low=(0.06, 0.09, 0.18), col_high=(0.14, 0.24, 0.40),
    )
    meshes["mountains_ep3"] = _build_geofront_cavern_ring()
    meshes["mountains_ep4"] = _build_fourth_impact_backdrop()
    meshes["mountains_ep5"] = _build_anti_universe_backdrop()
    meshes["mountains"] = meshes["mountains_ep1"]

    # High-Detail Sculpted Architectural Landmarks & Chapter Cover
    meshes["eva_power_tower"] = _build_eva_power_tower()
    meshes["tokyo3_fortress_tower"] = _build_tokyo3_fortress_tower()
    meshes["tokyo3_twin_spire"] = _build_tokyo3_twin_spire()
    meshes["tokyo3_viaduct"] = _build_tokyo3_viaduct()
    meshes["nerv_launch_hatch"] = _build_nerv_launch_hatch()
    meshes["yashima_capacitor"] = _build_yashima_capacitor()
    meshes["basalt_crag"] = _build_basalt_crag()
    meshes["ruined_cover"] = _build_ruined_cover()
    meshes["nerv_pyramid"] = _build_nerv_pyramid_hq()
    meshes["geofront_bastion"] = _build_geofront_bastion()
    meshes["inverted_tower"] = _build_inverted_geofront_tower()
    meshes["impact_monolith"] = _build_impact_monolith()
    meshes["golgotha_obelisk"] = _build_golgotha_obelisk()
    meshes["light_beam_cone"] = _build_volumetric_light_cone()
    meshes["breach_light_shaft"] = _build_breach_light_shaft()
    meshes["pylon"] = _build_upgraded_umbilical_pylon()

    return meshes


# ---------------------------------------------------------------------------
# Per-Chapter Battlefield Layout Generators
# ---------------------------------------------------------------------------

def generate_chapter_map(
    episode_num: int,
    pylon_pos: np.ndarray,
) -> tuple[list[BuildingCover], list[MapProp], list[PowerCableSpan]]:
    """Generate distinct cover buildings, iconic architectural landmarks & 3D power cables for Episodes 1..7."""
    if episode_num == 1:
        return _gen_ep1_tokyo3_downtown(pylon_pos)
    if episode_num == 2:
        return _gen_ep2_mt_futago_yashima(pylon_pos)
    if episode_num == 3:
        return _gen_ep3_matsushiro_bardiel(pylon_pos)
    if episode_num == 4:
        return _gen_ep3_geofront_nerv_hq(pylon_pos)
    if episode_num in (5, 6):
        return _gen_ep6_fourth_impact_guf(pylon_pos, is_dogma=(episode_num == 5))
    return _gen_ep7_anti_universe(pylon_pos)


def _is_clear_lane(gx: float, gz: float, pylon_pos: np.ndarray, extra_keep: float = 15.0) -> bool:
    if abs(gx) < extra_keep and abs(gz) < extra_keep:
        return False
    if abs(gx) < 13.0 and abs(gz - 42.0) < 19.0:
        return False
    if abs(gx) < 14.0 and abs(gz + 46.0) < 20.0:
        return False
    if math.hypot(gx - float(pylon_pos[0]), gz - float(pylon_pos[2])) < 16.0:
        return False
    if math.hypot(gx, gz) > ARENA_RADIUS - 12.0:
        return False
    return True


def _gen_ep1_tokyo3_downtown(pylon_pos: np.ndarray) -> tuple[list[BuildingCover], list[MapProp], list[PowerCableSpan]]:
    """Chapter 1: Golden Dusk Tokyo-3 Downtown — Dual 19K Skyscrapers, Elevated Monorail Viaducts, Power Towers."""
    rng = random.Random(101)
    covers: list[BuildingCover] = []
    props: list[MapProp] = []
    cables: list[PowerCableSpan] = []

    # 1. Mixed Tri-Model Authentic Tokyo-3 Armored Skyscrapers (19.7K GLB + Fortress Tower + Twin Spire!)
    for gx in range(-78, 79, 22):
        for gz in range(-78, 79, 22):
            if not _is_clear_lane(gx, gz, pylon_pos):
                continue
            if rng.random() > 0.76:
                continue
            bx = gx + rng.uniform(-2.6, 2.6)
            bz = gz + rng.uniform(-2.6, 2.6)
            w = rng.uniform(7.5, 11.2)
            h = rng.uniform(20.0, 42.0)
            roll = rng.random()
            if roll < 0.42:
                mk, wr, tint = "building", 2.15, (0.84, 0.88, 0.99)
            elif roll < 0.74:
                mk, wr, tint = "tokyo3_fortress_tower", 2.35, (0.94, 0.90, 0.96)
            else:
                mk, wr, tint = "tokyo3_twin_spire", 2.40, (0.92, 0.92, 1.00)
            covers.append(
                BuildingCover(
                    x=bx, z=bz, w=w, d=w, max_h=h, h=h, hp=105.0,
                    mesh_key=mk,
                    ruined_key="building_ruined",
                    yaw=rng.choice([0.0, math.pi * 0.5, math.pi, math.pi * 1.5]),
                    tint=tint,
                    width_ratio=wr,
                )
            )

    # 2. Central NERV EVA-01 Underground Launch Hatch Collar
    props.append(MapProp("nerv_launch_hatch", (0.0, 0.0, 0.0), outline_width=0.04))

    # 3. Elevated Tokyo-3 Expressway / Monorail Viaducts framing East & West flanks + North skyline
    for vx, vz, vyaw in ((-96.0, -24.0, math.pi * 0.5), (-96.0, 30.0, math.pi * 0.5), (96.0, -24.0, math.pi * 0.5), (96.0, 30.0, math.pi * 0.5), (-32.0, -98.0, 0.0), (32.0, -98.0, 0.0)):
        props.append(MapProp("tokyo3_viaduct", (vx, 0.0, vz), rot_xyz=(0.0, vyaw, 0.0), tint=(0.94, 0.88, 0.92), outline_width=0.05))

    # 4. Iconic Evangelion Steel Lattice High-Voltage Sunset Power Towers (鉄塔!)
    tower_tops = []
    for i, (tx, tz) in enumerate(((-108.0, -74.0), (-112.0, 4.0), (-106.0, 74.0), (108.0, -74.0), (112.0, 4.0), (106.0, 74.0))):
        props.append(MapProp("eva_power_tower", (tx, 0.0, tz), rot_xyz=(0.0, math.pi * 0.5, 0.0), scale=(44.0, 44.0, 44.0), tint=(0.92, 0.84, 0.88), outline_width=0.04))
        tower_tops.append((tx, 34.0, tz))
    # Overhead dusk power cables linking West & East steel lattice towers
    for a, b in ((0, 1), (1, 2), (3, 4), (4, 5)):
        cables.append(PowerCableSpan(tower_tops[a], tower_tops[b], sag=6.5, color=(0.14, 0.11, 0.16, 0.88), width=2.0))

    # Outer skyline background towers for grand Tokyo-3 depth
    for sx, sz, sh, mk in (
        (-74, -118, 56, "building"), (0, -124, 62, "tokyo3_fortress_tower"), (72, -116, 52, "tokyo3_twin_spire"),
        (-124, -44, 50, "tokyo3_fortress_tower"), (124, -42, 48, "tokyo3_twin_spire"),
        (-62, 118, 44, "building"), (66, 116, 48, "tokyo3_fortress_tower"),
    ):
        w_sc = sh * 0.62
        props.append(MapProp(mk, (sx, -0.4, sz), scale=(w_sc, sh, w_sc), tint=(0.78, 0.74, 0.88), fog_density=0.0046))

    return covers, props, cables


def _gen_ep2_mt_futago_yashima(pylon_pos: np.ndarray) -> tuple[list[BuildingCover], list[MapProp], list[PowerCableSpan]]:
    """Chapter 2: Midnight Mt. Futago — Operation Yashima Power Grid, Capacitors, Basalt Crags & Searchlights."""
    rng = random.Random(202)
    covers: list[BuildingCover] = []
    props: list[MapProp] = []
    cables: list[PowerCableSpan] = []

    # 1. Tactical Cover: Superconducting Capacitor Substations + Volcanic Basalt Ridge Crags (NO city skyscrapers!)
    # Keep wide central sniper sightline open for Operation Yashima Positron Rifle duels!
    candidates = [
        (-36, 18), (36, 18), (-56, 42), (56, 42),
        (-32, -12), (32, -12), (-62, -6), (62, -6),
        (-44, -46), (44, -46), (-72, -38), (72, -38),
        (-28, 66), (34, 68), (-66, 66), (66, 66),
        (-24, -74), (24, -74), (-58, -76), (58, -76),
    ]
    for i, (cx, cz) in enumerate(candidates):
        bx = cx + rng.uniform(-3.0, 3.0)
        bz = cz + rng.uniform(-3.0, 3.0)
        if not _is_clear_lane(bx, bz, pylon_pos, extra_keep=18.0):
            continue
        is_cap = (i % 2 == 0)
        h = rng.uniform(17.0, 28.0) if is_cap else rng.uniform(15.0, 26.0)
        w = rng.uniform(8.2, 10.8)
        covers.append(
            BuildingCover(
                x=bx, z=bz, w=w, d=w, max_h=h, h=h, hp=115.0,
                mesh_key="yashima_capacitor" if is_cap else "basalt_crag",
                ruined_key="ruined_cover",
                yaw=rng.uniform(0.0, math.tau),
                tint=(0.92, 0.98, 1.12) if is_cap else (0.85, 0.92, 1.06),
                ruined_tint=(0.95, 0.72, 0.65),
                width_ratio=2.35,
            )
        )

    # 2. Iconic 12-Tower Operation Yashima 180,000,000 kW Steel Lattice Transmission Grid!
    ring_upper = []
    ring_mid = []
    for i in range(12):
        ang = 2.0 * math.pi * i / 12 + 0.14
        tx, tz = math.cos(ang) * 108.0, math.sin(ang) * 108.0
        props.append(
            MapProp(
                "eva_power_tower", (tx, 0.0, tz),
                rot_xyz=(0.0, -ang, 0.0),
                scale=(50.0, 50.0, 50.0),
                tint=(0.78, 0.92, 1.15),
                outline_width=0.04,
                fog_density=0.0036,
            )
        )
        ring_upper.append((tx, 43.0, tz))
        ring_mid.append((tx, 34.0, tz))

    # Twin-tier high-altitude electric-cyan power cables ringing the entire Mt. Futago skyline!
    for i in range(12):
        nxt = (i + 1) % 12
        cables.append(PowerCableSpan(ring_upper[i], ring_upper[nxt], sag=6.0, color=(0.35, 0.88, 1.0, 0.88), width=2.4))
        cables.append(PowerCableSpan(ring_mid[i], ring_mid[nxt], sag=7.2, color=(0.24, 0.72, 1.0, 0.75), width=1.8))

    # 3. Massive Flanking Operation Yashima Transformer Complexes behind flanks + high-altitude feeder spans
    for sx, sz, sh in ((-92, 62, 34), (92, 62, 34), (-96, -54, 32), (96, -54, 32)):
        props.append(MapProp("yashima_capacitor", (sx, 0.0, sz), scale=(sh * 0.92, sh, sh * 0.92), tint=(0.86, 0.96, 1.15), emissive=0.14, outline_width=0.05))
        nearest = min(ring_mid, key=lambda pt: math.hypot(pt[0] - sx, pt[2] - sz))
        cables.append(PowerCableSpan(nearest, (sx, sh * 0.92, sz), sag=4.5, color=(0.50, 0.94, 1.0, 0.92), width=2.6))

    # 4. 6 Dramatic Volumetric Midnight Anti-Air / Tactical Searchlight Cones sweeping into the starry sky!
    searchlight_spots = [
        (-86, -68, (0.28, 0.0, -0.22)),
        (86, -68, (0.28, 0.0, 0.22)),
        (-92, 36, (-0.22, 0.0, -0.28)),
        (92, 36, (-0.22, 0.0, 0.28)),
        (-46, -98, (0.34, 0.0, -0.10)),
        (46, -98, (0.34, 0.0, 0.10)),
    ]
    for lx, lz, lrot in searchlight_spots:
        props.append(
            MapProp(
                "light_beam_cone",
                (lx, 0.0, lz),
                rot_xyz=lrot,
                scale=(11.5, 135.0, 11.5),
                is_fx=True,
                fx_color=(0.38, 0.86, 1.0, 0.18),
            )
        )

    return covers, props, cables


def _gen_ep3_geofront_nerv_hq(pylon_pos: np.ndarray) -> tuple[list[BuildingCover], list[MapProp], list[PowerCableSpan]]:
    """Chapter 3: GeoFront Crimson Alert — Monumental NERV Pyramid HQ, Bastions, Inverted Hanging City & Breach Beams."""
    rng = random.Random(303)
    covers: list[BuildingCover] = []
    props: list[MapProp] = []
    cables: list[PowerCableSpan] = []

    # 1. MONUMENTAL NERV HEADQUARTERS BLACK PYRAMID dominating the horizon behind Zeruel!
    props.append(
        MapProp(
            "nerv_pyramid",
            (0.0, -0.4, -126.0),
            rot_xyz=(0.0, 0.0, 0.0),
            scale=(1.02, 1.14, 1.02),
            tint=(1.05, 0.96, 0.98),
            emissive=0.08,
            outline_width=0.08,
            fog_density=0.0022,
        )
    )

    # 2. Destructible GeoFront Cover: Heavy NERV Armored Blast-Wall Bastions + Shattered Fallen Skyscrapers!
    ring_spots = [
        (-34, 16), (34, 16), (-60, 26), (60, 26),
        (-38, -16), (38, -16), (-68, -14), (68, -14),
        (-48, -50), (48, -50), (-78, -46), (78, -46),
        (-34, 54), (36, 56), (-64, 58), (64, 58),
        (-28, -74), (28, -74),
    ]
    for i, (cx, cz) in enumerate(ring_spots):
        bx = cx + rng.uniform(-2.5, 2.5)
        bz = cz + rng.uniform(-2.5, 2.5)
        if not _is_clear_lane(bx, bz, pylon_pos, extra_keep=16.0):
            continue
        is_bastion = (i % 3 != 2)
        h = rng.uniform(16.0, 26.0) if is_bastion else rng.uniform(20.0, 32.0)
        w = rng.uniform(8.0, 10.6)
        covers.append(
            BuildingCover(
                x=bx, z=bz, w=w, d=w, max_h=h, h=h, hp=120.0,
                mesh_key="geofront_bastion" if is_bastion else "building_ruined",
                ruined_key="ruined_cover" if is_bastion else "building_ruined",
                yaw=rng.choice([0.0, math.pi * 0.25, math.pi * 0.5, math.pi]),
                tint=(1.02, 0.88, 0.92) if is_bastion else (0.94, 0.72, 0.72),
                ruined_tint=(0.96, 0.56, 0.52),
                width_ratio=2.2 if is_bastion else 1.55,
            )
        )

    # 3. ICONIC GEOFRONT INVERTED HANGING TOKYO-3 SKYSCRAPERS suspended from cavern ceiling visibly overhead!
    for i in range(16):
        ang = 2.0 * math.pi * i / 16 + 0.18
        r = 78.0 + (i % 3) * 20.0
        hx, hz = math.cos(ang) * r, math.sin(ang) * r
        hh = 28.0 + (i * 7) % 20
        hw = 15.0 + (i % 3) * 3.5
        props.append(
            MapProp(
                "inverted_tower",
                (hx, 84.0 + (i % 3) * 8.0, hz),
                rot_xyz=(0.0, ang, 0.0),
                scale=(hw, hh, hw),
                tint=(0.95, 0.72, 0.74),
                emissive=0.18,
                outline_width=0.05,
                fog_density=0.0024,
            )
        )

    # 4. Flanking Elevated GeoFront Emergency Monorail Bridges
    for vx, vz in ((-96.0, 0.0), (96.0, 0.0)):
        props.append(MapProp("tokyo3_viaduct", (vx, 0.0, vz), rot_xyz=(0.0, math.pi * 0.5, 0.0), tint=(0.95, 0.74, 0.76), outline_width=0.05))

    # 5. 3 Apocalyptic Volumetric Crimson-Gold Breach Light Shafts pouring down from Zeruel's shattered 18th Armor Plate!
    for bx, bz, rot_z in ((-18.0, -56.0, -0.18), (6.0, -40.0, -0.10), (26.0, -64.0, -0.22)):
        props.append(
            MapProp(
                "breach_light_shaft",
                (bx, 0.0, bz),
                rot_xyz=(0.08, 0.0, rot_z),
                scale=(16.5, 150.0, 16.5),
                is_fx=True,
                fx_color=(1.00, 0.44, 0.20, 0.16),
            )
        )

    # 6. Overhead red emergency conduit cables linking pylon to GeoFront mega-pillars
    pylon_top = (float(pylon_pos[0]), 11.2, float(pylon_pos[2]))
    cables.append(PowerCableSpan(pylon_top, (86.0, 28.0, 86.0), sag=8.0, color=(1.0, 0.24, 0.18, 0.85), width=2.4))
    cables.append(PowerCableSpan(pylon_top, (-46.0, 28.0, 108.0), sag=8.0, color=(1.0, 0.24, 0.18, 0.85), width=2.4))

    return covers, props, cables


def _gen_ep3_matsushiro_bardiel(pylon_pos: np.ndarray) -> tuple[list[BuildingCover], list[MapProp], list[PowerCableSpan]]:
    """Chapter 3 (Ep 3): Matsushiro EVA-03 Sunset Storm Test Site — Heavy Blast Walls, Basalt Crags & Storm Power Towers."""
    rng = random.Random(309)
    covers: list[BuildingCover] = []
    props: list[MapProp] = []
    cables: list[PowerCableSpan] = []

    spots = [
        (-36, 18), (36, 18), (-62, 34), (62, 34),
        (-34, -18), (34, -18), (-68, -12), (68, -12),
        (-46, -54), (46, -54), (-78, -46), (78, -46),
        (-32, 60), (34, 62), (-66, 62), (66, 62),
    ]
    for i, (cx, cz) in enumerate(spots):
        bx = cx + rng.uniform(-2.5, 2.5)
        bz = cz + rng.uniform(-2.5, 2.5)
        if not _is_clear_lane(bx, bz, pylon_pos, extra_keep=16.0):
            continue
        is_b = (i % 2 == 0)
        h = rng.uniform(16.0, 27.0)
        w = rng.uniform(8.2, 10.6)
        covers.append(
            BuildingCover(
                x=bx, z=bz, w=w, d=w, max_h=h, h=h, hp=110.0,
                mesh_key="geofront_bastion" if is_b else "basalt_crag",
                ruined_key="ruined_cover",
                yaw=rng.uniform(0.0, math.tau),
                tint=(1.08, 0.72, 0.62) if is_b else (0.95, 0.68, 0.62),
                ruined_tint=(0.95, 0.56, 0.45),
                width_ratio=2.25,
            )
        )

    props.append(MapProp("nerv_launch_hatch", (0.0, 0.0, 0.0), tint=(1.05, 0.76, 0.68), outline_width=0.04))
    tower_tops = []
    for i in range(8):
        ang = 2.0 * math.pi * i / 8 + 0.2
        tx, tz = math.cos(ang) * 104.0, math.sin(ang) * 104.0
        props.append(MapProp("eva_power_tower", (tx, 0.0, tz), rot_xyz=(0.0, -ang, 0.0), scale=(46.0, 46.0, 46.0), tint=(1.05, 0.70, 0.62), outline_width=0.04))
        tower_tops.append((tx, 38.0, tz))
    for i in range(8):
        cables.append(PowerCableSpan(tower_tops[i], tower_tops[(i + 1) % 8], sag=7.5, color=(1.0, 0.48, 0.22, 0.85), width=2.0))
    return covers, props, cables


def _gen_ep6_fourth_impact_guf(pylon_pos: np.ndarray, is_dogma: bool = False) -> tuple[list[BuildingCover], list[MapProp], list[PowerCableSpan]]:
    """Chapters 5-6: Central Dogma & Fourth Impact Door of Guf — Crimson Core-Earth, Levitating Monoliths & Cross Shafts!"""
    rng = random.Random(505 if is_dogma else 606)
    covers: list[BuildingCover] = []
    props: list[MapProp] = []
    cables: list[PowerCableSpan] = []

    ring_spots = [
        (-36, 16), (36, 16), (-62, 28), (62, 28),
        (-38, -18), (38, -18), (-68, -14), (68, -14),
        (-48, -50), (48, -50), (-78, -46), (78, -46),
        (-32, 56), (34, 58), (-64, 58), (64, 58),
    ]
    for i, (cx, cz) in enumerate(ring_spots):
        bx = cx + rng.uniform(-2.5, 2.5)
        bz = cz + rng.uniform(-2.5, 2.5)
        if not _is_clear_lane(bx, bz, pylon_pos, extra_keep=17.0):
            continue
        h = rng.uniform(18.0, 32.0)
        w = rng.uniform(7.8, 10.2)
        covers.append(
            BuildingCover(
                x=bx, z=bz, w=w, d=w, max_h=h, h=h, hp=130.0,
                mesh_key="impact_monolith" if (i % 3 != 2) else "geofront_bastion",
                ruined_key="ruined_cover",
                yaw=rng.uniform(0.0, math.tau),
                tint=(1.12, 0.72, 0.76) if not is_dogma else (0.98, 0.62, 0.76),
                ruined_tint=(1.0, 0.44, 0.44),
                width_ratio=2.0,
            )
        )

    # Levitating shattered monolith fragments suspended high in the red Fourth Impact anti-gravity vortex!
    for i in range(14):
        ang = 2.0 * math.pi * i / 14 + 0.12
        r = 76.0 + (i % 3) * 18.0
        mx, mz = math.cos(ang) * r, math.sin(ang) * r
        my = 34.0 + (i * 11) % 36
        props.append(
            MapProp(
                "impact_monolith",
                (mx, my, mz),
                rot_xyz=(0.24 * math.sin(i), ang, 0.22 * math.cos(i)),
                scale=(14.0, 26.0 + (i % 3) * 6.0, 14.0),
                tint=(1.15, 0.68, 0.72),
                emissive=0.22,
                outline_width=0.05,
                fog_density=0.0022,
            )
        )

    # 5 Apocalyptic Volumetric Crimson-Gold Fourth Impact Cross Light Shafts descending from Door of Guf!
    for bx, bz, rot_z in ((0.0, -52.0, 0.0), (-36.0, -44.0, -0.14), (36.0, -44.0, 0.14), (-64.0, 12.0, -0.18), (64.0, 12.0, 0.18)):
        props.append(
            MapProp(
                "breach_light_shaft",
                (bx, 0.0, bz),
                rot_xyz=(0.04, 0.0, rot_z),
                scale=(14.0, 175.0, 14.0),
                is_fx=True,
                fx_color=(1.00, 0.28, 0.24, 0.18) if not is_dogma else (1.00, 0.18, 0.36, 0.16),
            )
        )

    return covers, props, cables


def _gen_ep7_anti_universe(pylon_pos: np.ndarray) -> tuple[list[BuildingCover], list[MapProp], list[PowerCableSpan]]:
    """Chapter 7: Anti-Universe Negative Space — Luminous White-Gold Golgotha Obelisks & Surreal Floating Geometry!"""
    rng = random.Random(707)
    covers: list[BuildingCover] = []
    props: list[MapProp] = []
    cables: list[PowerCableSpan] = []

    spots = [
        (-38, 18), (38, 18), (-64, 30), (64, 30),
        (-40, -18), (40, -18), (-70, -16), (70, -16),
        (-48, -52), (48, -52), (-78, -46), (78, -46),
        (-34, 58), (34, 58),
    ]
    for cx, cz in spots:
        if not _is_clear_lane(cx, cz, pylon_pos, extra_keep=18.0):
            continue
        h = rng.uniform(22.0, 36.0)
        w = rng.uniform(7.5, 9.6)
        covers.append(
            BuildingCover(
                x=cx, z=cz, w=w, d=w, max_h=h, h=h, hp=145.0,
                mesh_key="golgotha_obelisk",
                ruined_key="ruined_cover",
                yaw=rng.choice([0.0, math.pi * 0.25, math.pi * 0.5]),
                tint=(1.05, 1.02, 1.08),
                ruined_tint=(1.0, 0.78, 0.45),
                width_ratio=1.9,
            )
        )

    # Monumental Inverted Golgotha Obelisks & Luminous Golden Light Pillars framing Negative Space!
    for i in range(12):
        ang = 2.0 * math.pi * i / 12
        px, pz = math.cos(ang) * 92.0, math.sin(ang) * 92.0
        props.append(
            MapProp(
                "golgotha_obelisk",
                (px, 46.0 + (i % 3) * 14.0, pz),
                rot_xyz=(math.pi, ang, 0.0),
                scale=(16.0, 32.0, 16.0),
                tint=(1.08, 0.96, 0.88),
                emissive=0.25,
                outline_width=0.05,
                fog_density=0.0020,
            )
        )

    for bx, bz in ((0.0, -56.0), (-48.0, -32.0), (48.0, -32.0)):
        props.append(
            MapProp(
                "breach_light_shaft",
                (bx, 0.0, bz),
                rot_xyz=(0.0, 0.0, 0.0),
                scale=(15.0, 185.0, 15.0),
                is_fx=True,
                fx_color=(1.00, 0.84, 0.36, 0.16),
            )
        )

    # Golden geometric Anti-Universe horizon ley-lines hovering between obelisks
    for i in range(6):
        a0 = 2.0 * math.pi * i / 6
        a1 = 2.0 * math.pi * ((i + 1) % 6) / 6
        cables.append(
            PowerCableSpan(
                (math.cos(a0) * 106.0, 34.0, math.sin(a0) * 106.0),
                (math.cos(a1) * 106.0, 34.0, math.sin(a1) * 106.0),
                sag=0.0,
                color=(1.0, 0.82, 0.32, 0.75),
                width=2.0,
            )
        )

    return covers, props, cables
