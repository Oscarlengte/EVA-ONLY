"""Additional sculpted 3D meshes for Extra Gameplay Modes: Mass-Production EVA, Israfel Twins, Core Drones, Supply Pods & HQ Core."""

from __future__ import annotations

import math
from src.angel_models import SculptBuilder
from src.config import EVA_BLACK, EVA_GREEN, EVA_ORANGE, EVA_STEEL
from src.engine3d import Mesh
from src.maps import ArchBuilder


def _build_mp_eva_striker() -> Mesh:
    """Mass-Production EVA (EVA量产机 — iconic bone-white sleek winged striker carrying twin-blade white spear)."""
    sb = SculptBuilder()
    white = (0.92, 0.92, 0.95)
    ivory = (0.82, 0.81, 0.86)
    crimson = (0.86, 0.10, 0.14)
    dark = (0.16, 0.16, 0.20)
    spear_gray = (0.76, 0.78, 0.84)

    # Torso & hunched feral pelvis/chest
    sb.add_ellipsoid((0.0, 5.4, 0.0), 1.35, 2.2, 1.05, white)
    sb.add_ellipsoid((0.0, 3.0, 0.0), 1.05, 1.4, 0.90, ivory)
    # Iconic elongated eyeless smooth white head with grinning red lips!
    sb.add_ellipsoid((0.0, 8.2, 0.55), 0.85, 0.95, 1.65, white)
    sb.add_ellipsoid((0.0, 7.85, 1.55), 0.68, 0.26, 0.58, crimson)
    # Long predatory arms & splayed legs
    for side in (-1.0, 1.0):
        sb.add_swept_tube(
            [(side * 1.4, 6.6, 0.1), (side * 2.2, 4.6, 0.6), (side * 1.8, 2.8, 1.4)],
            [(0.42, 0.42), (0.34, 0.34), (0.28, 0.28)],
            white,
            sides=8,
        )
        sb.add_swept_tube(
            [(side * 0.7, 2.4, 0.0), (side * 0.95, 1.1, -0.35), (side * 0.85, -0.4, 0.25)],
            [(0.46, 0.46), (0.36, 0.36), (0.24, 0.32)],
            ivory,
            sides=8,
        )
        # Giant Sweeping Angelic White Wings (iconic EVA-MP silhouette!)
        sb.add_swept_tube(
            [(side * 1.1, 6.4, -0.6), (side * 4.2, 8.8, -1.4), (side * 7.6, 10.2, -2.0), (side * 9.2, 8.4, -2.4)],
            [(0.45, 0.16), (0.95, 0.18), (0.82, 0.14), (0.18, 0.08)],
            white,
            sides=8,
        )
        sb.add_swept_tube(
            [(side * 1.6, 5.8, -0.7), (side * 4.4, 7.0, -1.3), (side * 6.8, 7.2, -1.7)],
            [(0.35, 0.12), (0.68, 0.14), (0.14, 0.06)],
            ivory,
            sides=8,
        )

    # Replica Heavy Double-Bladed Grey-White Spear held horizontally forward
    sb.add_swept_tube(
        [(1.8, 3.0, -3.5), (1.8, 3.0, 1.5), (1.8, 3.0, 6.8)],
        [(0.12, 0.12), (0.18, 0.18), (0.34, 0.12)],
        spear_gray,
        sides=8,
    )
    sb.add_ellipsoid((0.0, 5.2, 0.88), 0.48, 0.48, 0.32, dark)
    return sb.build(pre_smooth=True)


def _build_angel_drone() -> Mesh:
    """Floating Angelic Sub-Core Orb (使徒子体核心球 — glowing crimson S2 core orb + geometric orbiting halo blades)."""
    ab = ArchBuilder()
    crimson = (1.00, 0.18, 0.26)
    dark = (0.14, 0.12, 0.22)
    cyan = (0.34, 0.85, 1.00)
    # Central faceted S2 core octahedron
    ab.add_prism_y((0.0, 1.1, 0.0), 1.6, 0.02, 2.2, 6, crimson)
    ab.add_prism_y((0.0, -1.1, 0.0), 0.02, 1.6, 2.2, 6, crimson)
    # Armored equatorial shield fins
    for i in range(4):
        ang = math.pi * 0.5 * i
        fx, fz = math.cos(ang) * 2.4, math.sin(ang) * 2.4
        ab.add_box((fx, 0.0, fz), (0.65, 1.25, 0.65), dark, taper_top=0.65)
        ab.add_box((fx * 1.15, 0.0, fz * 1.15), (0.28, 0.45, 0.28), cyan)
    return ab.build(pre_smooth=False)


def _build_israfel_twin(primary_col: tuple[float, float, float], secondary_col: tuple[float, float, float]) -> Mesh:
    """7th Angel ISRAFEL (音乐天使 甲/乙 — iconic split Yin-Yang bipedal Angel with twin curved scythe arms & glowing core)."""
    sb = SculptBuilder()
    mask_white = (0.95, 0.94, 0.92)
    core_red = (1.00, 0.16, 0.22)
    gold_eye = (1.00, 0.88, 0.28)

    # Tall sleek rhythmic torso & waist
    sb.add_ellipsoid((0.0, 6.2, 0.0), 2.1, 2.8, 1.35, primary_col)
    sb.add_ellipsoid((0.0, 3.3, 0.0), 1.35, 1.6, 1.1, secondary_col)
    # Iconic Yin-Yang curved shoulder pauldrons
    for side in (-1.0, 1.0):
        sb.add_ellipsoid((side * 2.6, 7.6, 0.0), 1.3, 1.5, 1.15, secondary_col if side > 0 else primary_col)
        # Sweeping twin curved blade-claw arms!
        sb.add_swept_tube(
            [(side * 2.8, 7.0, 0.2), (side * 3.8, 4.6, 1.2), (side * 3.0, 2.2, 2.8)],
            [(0.52, 0.42), (0.48, 0.28), (0.14, 0.58)],
            mask_white,
            sides=8,
        )
        # Long athletic legs
        sb.add_swept_tube(
            [(side * 0.95, 2.6, 0.0), (side * 1.05, 0.6, 0.15), (side * 0.95, -1.8, -0.1)],
            [(0.58, 0.58), (0.42, 0.42), (0.28, 0.36)],
            primary_col,
            sides=8,
        )
    # Iconic Dual-Face Yin-Yang Mask
    sb.add_ellipsoid((0.0, 9.6, 0.35), 1.15, 1.45, 1.15, mask_white)
    sb.add_ellipsoid((-0.45, 9.8, 1.35), 0.22, 0.30, 0.18, gold_eye)
    sb.add_ellipsoid((0.45, 9.8, 1.35), 0.22, 0.30, 0.18, gold_eye)
    # Glowing crimson S2 Core right on chest
    sb.add_ellipsoid((0.0, 6.2, 1.25), 0.85, 0.85, 0.55, core_red)
    return sb.build(pre_smooth=True)


def _build_nerv_supply_pod() -> Mesh:
    """Glowing NERV Orbital Weapon/Power Drop Pod (空投补给舱) for Survival Wave Mode."""
    ab = ArchBuilder()
    ab.add_prism_y((0.0, 1.6, 0.0), 1.9, 1.5, 3.2, 8, EVA_ORANGE)
    ab.add_prism_y((0.0, 0.35, 0.0), 2.3, 1.9, 0.7, 8, EVA_STEEL)
    ab.add_prism_y((0.0, 3.45, 0.0), 1.5, 0.6, 0.75, 8, EVA_BLACK)
    ab.add_prism_y((0.0, 4.2, 0.0), 0.55, 0.25, 1.1, 8, EVA_GREEN)
    # Vertical side armor ribs
    for i in range(4):
        a = math.pi * 0.5 * i
        ab.add_box((math.cos(a) * 1.75, 1.7, math.sin(a) * 1.75), (0.35, 2.8, 0.35), EVA_BLACK)
    return ab.build(pre_smooth=False)


def _build_hq_reactor_core() -> Mesh:
    """Central NERV Tactical Energy Core Reactor to defend in Survival Wave Defense."""
    ab = ArchBuilder()
    ab.add_prism_y((0.0, 1.4, 0.0), 6.2, 4.8, 2.8, 8, EVA_STEEL)
    ab.add_prism_y((0.0, 5.2, 0.0), 3.6, 2.8, 5.2, 8, (0.16, 0.20, 0.28))
    ab.add_prism_y((0.0, 5.2, 0.0), 3.9, 3.9, 1.2, 8, (0.28, 0.88, 1.00))
    ab.add_prism_y((0.0, 8.8, 0.0), 2.6, 1.0, 2.2, 8, EVA_ORANGE)
    ab.add_prism_y((0.0, 11.4, 0.0), 1.6, 1.6, 3.0, 10, EVA_GREEN)
    return ab.build(pre_smooth=False)


def _build_sahaquiel() -> Mesh:
    """8th Angel SAHAQUIEL (空天使 — colossal cosmic curved wing-arc body + giant central glowing eye & red S2 core!)."""
    sb = SculptBuilder()
    amber = (0.98, 0.56, 0.14)
    crimson = (0.92, 0.14, 0.20)
    black = (0.10, 0.09, 0.15)
    ivory = (0.95, 0.92, 0.86)
    gold = (1.00, 0.86, 0.26)

    # Massive curved sweeping cosmic wing-arc (32m wide span!)
    arc_pts = []
    arc_rads = []
    steps = 17
    for i in range(steps):
        t = (i / (steps - 1)) * 2.0 - 1.0  # -1..+1
        x = t * 18.0
        y = 3.5 * (1.0 - t * t) + 1.2 * abs(t)
        z = -4.2 * (t * t)
        arc_pts.append((x, y, z))
        w = 3.2 * (1.0 - 0.58 * abs(t)) + 0.6
        h = 1.45 * (1.0 - 0.52 * abs(t)) + 0.35
        arc_rads.append((h, w))
    sb.add_swept_tube(arc_pts, arc_rads, amber, sides=12, cap_ends=True)

    # Concentric eye-spot bands along the wings
    for sx in (-1.0, 1.0):
        for ox, oy, oz, r in ((6.5, 3.6, -0.6, 1.9), (12.2, 2.6, -2.1, 1.4)):
            sb.add_ellipsoid((sx * ox, oy - 1.0, oz), r, 0.8, r * 0.9, crimson)
            sb.add_ellipsoid((sx * ox, oy - 1.45, oz), r * 0.55, 0.55, r * 0.55, ivory)
            sb.add_ellipsoid((sx * ox, oy - 1.75, oz), r * 0.25, 0.40, r * 0.25, black)

    # Giant Iconic Central Eye + Descending Glowing Red S2 Core Sphere underneath!
    sb.add_ellipsoid((0.0, 3.4, 0.0), 4.6, 2.2, 4.4, crimson)
    sb.add_ellipsoid((0.0, 1.5, 0.0), 3.6, 1.6, 3.6, ivory)
    sb.add_ellipsoid((0.0, 0.2, 0.0), 2.1, 1.4, 2.1, gold)
    sb.add_ellipsoid((0.0, -1.2, 0.0), 1.65, 1.65, 1.65, crimson)
    return sb.build(pre_smooth=True)


def _build_nerv_positron_turret() -> Mesh:
    """Automated 3D NERV Positron Defense Turret for RTS Tower Defense & Play-as-Angel mode."""
    ab = ArchBuilder()
    steel = (0.26, 0.30, 0.38)
    dark = (0.14, 0.16, 0.22)
    cyan = (0.28, 0.88, 1.00)
    # Armored octagonal bunker pedestal
    ab.add_prism_y((0.0, 1.4, 0.0), 3.8, 3.0, 2.8, 8, dark)
    ab.add_prism_y((0.0, 3.4, 0.0), 2.6, 2.2, 1.6, 8, steel)
    # Rotating twin-rail Positron cannon head pointing +Z
    ab.add_box((0.0, 5.2, 0.0), (3.2, 2.2, 4.0), steel)
    ab.add_box((-0.75, 5.4, 3.6), (0.55, 0.85, 5.4), dark)
    ab.add_box((0.75, 5.4, 3.6), (0.55, 0.85, 5.4), dark)
    ab.add_box((0.0, 5.4, 3.8), (0.65, 0.55, 4.8), cyan)
    ab.add_box((0.0, 6.7, -0.4), (1.4, 0.7, 1.8), EVA_ORANGE)
    return ab.build(pre_smooth=False)


def _build_nerv_tank() -> Mesh:
    """UN / NERV Heavy Armored Anti-Angel Mobile Tank (for Play-as-Angel rampage!)."""
    ab = ArchBuilder()
    olive = (0.30, 0.34, 0.30)
    dark = (0.15, 0.16, 0.18)
    ab.add_box((0.0, 0.9, 0.0), (4.4, 1.4, 6.4), olive)
    ab.add_box((-2.1, 0.6, 0.0), (0.9, 1.2, 6.8), dark)
    ab.add_box((2.1, 0.6, 0.0), (0.9, 1.2, 6.8), dark)
    ab.add_box((0.0, 2.1, -0.3), (2.8, 1.2, 3.4), olive, taper_top=0.82)
    ab.add_box((0.0, 2.2, 3.4), (0.45, 0.45, 4.8), dark)
    ab.add_box((0.0, 2.8, -0.8), (0.9, 0.35, 0.9), EVA_ORANGE)
    return ab.build(pre_smooth=False)


def _build_highway_barrier() -> Mesh:
    """Tokyo-3 Supersonic Highway Blast Barrier & Hazard Gate for Sahaquiel Sprint."""
    ab = ArchBuilder()
    ab.add_box((0.0, 1.6, 0.0), (7.2, 3.2, 1.8), (0.24, 0.26, 0.32), taper_top=0.82)
    ab.add_box((0.0, 3.4, 0.0), (7.4, 0.65, 1.6), EVA_ORANGE)
    for sx in (-3.2, 3.2):
        ab.add_box((sx, 4.3, 0.0), (0.8, 1.2, 0.8), (1.0, 0.18, 0.22))
    return ab.build(pre_smooth=False)


def _build_wunder_flight_deck() -> Mesh:
    """3D Sculpted AAA WUNDER Flying Battleship Flight Deck, Wing Ribs, Main Bridge Tower & Twin Railgun Batteries!"""
    ab = ArchBuilder()
    hull = (0.14, 0.24, 0.38)
    deck = (0.20, 0.28, 0.40)
    dark = (0.09, 0.12, 0.19)
    white = (0.84, 0.88, 0.94)
    cyan = (0.30, 0.86, 1.00)
    amber = EVA_ORANGE

    # Massive armored blue-steel flying carrier central spine flight deck (110m wide x 180m long!)
    ab.add_box((0.0, -3.2, 0.0), (88.0, 6.4, 172.0), hull, taper_top=0.96)
    ab.add_box((0.0, -0.25, 0.0), (78.0, 0.5, 162.0), deck)
    # Glowing cyan runway landing strips & WILLE launch catapult tracks
    for sx in (-22.0, 0.0, 22.0):
        ab.add_box((sx, 0.05, 0.0), (1.8, 0.15, 152.0), cyan if sx == 0.0 else amber)
    # Iconic sweeping avian-ribbed WUNDER Anti-Gravity Wing Ribs extending left & right!
    for side in (-1.0, 1.0):
        for rz in (-46.0, -14.0, 18.0, 50.0):
            ab.add_box((side * 66.0, -2.5, rz), (46.0, 3.2, 7.5), hull)
            ab.add_box((side * 66.0, -0.5, rz), (42.0, 0.9, 2.2), cyan)
        # Wingtip giant anti-gravity turbine nacelles
        ab.add_prism_y((side * 92.0, 2.0, 4.0), 8.5, 6.2, 22.0, 8, dark)
        ab.add_prism_y((side * 92.0, 14.0, 4.0), 5.6, 5.6, 3.0, 8, cyan)
        # Flanking Heavy Wunder Main Battery Triple-Turrets (fire during Captain Misato Cut-In!)
        for tz in (-36.0, 26.0):
            ab.add_box((side * 38.0, 4.0, tz), (9.5, 6.0, 14.0), white, taper_top=0.82)
            ab.add_box((side * 38.0, 6.2, tz - 10.0), (1.4, 1.4, 14.0), dark)
            ab.add_box((side * 38.0 - 2.2, 6.2, tz - 10.0), (1.2, 1.2, 14.0), dark)
            ab.add_box((side * 38.0 + 2.2, 6.2, tz - 10.0), (1.2, 1.2, 14.0), dark)

    # Monumental Rear AAA WUNDER Command Bridge Tower (what you protect!)
    ab.add_box((0.0, 12.0, 68.0), (34.0, 24.0, 22.0), hull, taper_top=0.78)
    ab.add_box((0.0, 26.5, 66.0), (26.0, 8.5, 16.0), white, taper_top=0.88)
    ab.add_box((0.0, 27.5, 57.6), (22.0, 4.2, 1.4), cyan)  # Panoramic glowing bridge viewport!
    ab.add_prism_y((0.0, 38.0, 68.0), 2.8, 0.6, 16.0, 6, dark)
    return ab.build(pre_smooth=False)


def _build_nemesis_drone() -> Mesh:
    """NERV Mark.04 Nemesis Series (Code 4A/4B — razor geometric crimson-black orbital autonomous striker)."""
    sb = SculptBuilder()
    obsidian = (0.09, 0.08, 0.14)
    crimson = (1.00, 0.14, 0.24)
    gold = (1.00, 0.80, 0.22)
    sb.add_octahedron((0.0, 0.0, 0.0), 3.4, 2.2, 3.4, obsidian)
    sb.add_ellipsoid((0.0, 0.0, 0.0), 1.65, 1.65, 1.65, crimson, rings=10, sectors=14)
    # 4 Sweeping glowing red hexagonal razor fins
    for i in range(4):
        ang = i * math.pi * 0.5 + math.pi * 0.25
        ca, sa = math.cos(ang), math.sin(ang)
        sb.add_swept_tube(
            [(ca * 2.2, 0.0, sa * 2.2), (ca * 5.6, 1.4, sa * 5.6), (ca * 7.8, -0.4, sa * 7.8)],
            [(0.55, 0.18), (0.45, 0.14), (0.08, 0.06)],
            crimson if i % 2 == 0 else gold,
            sides=6,
        )
    return sb.build(pre_smooth=False)


def build_extra_mode_meshes() -> dict[str, Mesh]:
    return {
        "mp_eva": _build_mp_eva_striker(),
        "angel_drone": _build_angel_drone(),
        "israfel_alpha": _build_israfel_twin((0.18, 0.36, 0.72), (0.88, 0.24, 0.26)),
        "israfel_beta": _build_israfel_twin((0.86, 0.22, 0.26), (0.20, 0.38, 0.76)),
        "supply_pod": _build_nerv_supply_pod(),
        "hq_core": _build_hq_reactor_core(),
        "sahaquiel": _build_sahaquiel(),
        "nerv_turret": _build_nerv_positron_turret(),
        "nerv_tank": _build_nerv_tank(),
        "road_barrier": _build_highway_barrier(),
        "wunder_deck": _build_wunder_flight_deck(),
        "nemesis_drone": _build_nemesis_drone(),
    }
