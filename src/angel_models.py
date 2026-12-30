"""Ultra-refined, anatomy-accurate sculpted 3D Evangelion Boss Angels (Sachiel, Ramiel, Zeruel)."""

from __future__ import annotations

import math
import numpy as np

from src.engine3d import Mesh


class SculptBuilder:
    """High-detail smooth-shaded organic 3D sculptor (lofts, swept curved tubes, ellipsoids, bevels)."""

    def __init__(self) -> None:
        self.pos: list[np.ndarray] = []
        self.nrm: list[np.ndarray] = []
        self.col: list[np.ndarray] = []

    def add_tri(self, a, b, c, color, na=None, nb=None, nc=None) -> None:
        va = np.asarray(a, dtype=np.float32)
        vb = np.asarray(b, dtype=np.float32)
        vc = np.asarray(c, dtype=np.float32)
        col = np.asarray(color, dtype=np.float32)
        fn = np.cross(vb - va, vc - va)
        if na is None or nb is None or nc is None:
            ln = float(np.linalg.norm(fn))
            fn_u = (fn / ln) if ln > 1e-7 else np.array([0.0, 1.0, 0.0], dtype=np.float32)
            na = nb = nc = fn_u
        else:
            na = np.asarray(na, dtype=np.float32)
            nb = np.asarray(nb, dtype=np.float32)
            nc = np.asarray(nc, dtype=np.float32)
            # Guarantee outward CCW winding matching smooth normal so GL_BACK never culls front faces!
            if float(np.dot(fn, na + nb + nc)) < 0.0:
                vb, vc = vc, vb
                nb, nc = nc, nb
        self.pos.extend([va, vb, vc])
        self.nrm.extend([na, nb, nc])
        self.col.extend([col, col, col])

    def add_ellipsoid(
        self,
        center,
        rx: float,
        ry: float,
        rz: float,
        color,
        rings: int = 14,
        sectors: int = 20,
        taper_bottom: float = 1.0,
        beak_z: float = 0.0,
    ) -> None:
        """Smooth sculpted ellipsoid with optional lower taper & front ridge beak (ideal for Sachiel's skull mask!)."""
        cx, cy, cz = center
        grid = []
        norms = []
        for r in range(rings + 1):
            phi = math.pi * r / rings
            cp, sp = math.cos(phi), math.sin(phi)
            # Lower-half taper for skull/jaw/mask contours
            taper = 1.0 if cp >= 0 else (1.0 - (-cp) * (1.0 - taper_bottom))
            row_p, row_n = [], []
            for s in range(sectors):
                th = 2.0 * math.pi * s / sectors
                ct, st = math.cos(th), math.sin(th)
                # Subtle central vertical ridge along +Z (sin(th) > 0 or cos(th) > 0)
                ridge = 0.0
                if beak_z != 0.0 and st > 0.0:
                    ridge = beak_z * (st ** 3) * (0.4 + 0.6 * max(0.0, -cp))
                x = cx + rx * sp * ct * taper
                y = cy + ry * cp
                z = cz + rz * sp * st * taper + ridge
                nx = (sp * ct) / max(rx, 1e-4)
                ny = cp / max(ry, 1e-4)
                nz = (sp * st) / max(rz, 1e-4)
                nv = np.array([nx, ny, nz], dtype=np.float32)
                ln = float(np.linalg.norm(nv))
                nv = nv / ln if ln > 1e-6 else np.array([0.0, 1.0, 0.0], dtype=np.float32)
                row_p.append((x, y, z))
                row_n.append(nv)
            grid.append(row_p)
            norms.append(row_n)

        for r in range(rings):
            for s in range(sectors):
                ns = (s + 1) % sectors
                a, b = grid[r][s], grid[r][ns]
                c, d = grid[r + 1][ns], grid[r + 1][s]
                na, nb = norms[r][s], norms[r][ns]
                nc, nd = norms[r + 1][ns], norms[r + 1][s]
                if r != 0:
                    self.add_tri(a, d, b, color, na, nd, nb)
                if r != rings - 1:
                    self.add_tri(b, d, c, color, nb, nd, nc)

    def add_loft_y(
        self,
        sections: list[tuple[float, float, float, float, float, tuple[float, float, float]]],
        sectors: int = 20,
        cap_bottom: bool = True,
        cap_top: bool = True,
    ) -> None:
        """
        Smooth organic loft along Y axis.
        Each section: (y, cx, cz, rx, rz, color).
        Computes smooth continuous vertex normals across rings!
        """
        rings_pts = []
        rings_cols = []
        for y, cx, cz, rx, rz, col in sections:
            pts = []
            for s in range(sectors):
                th = 2.0 * math.pi * s / sectors
                pts.append(np.array([cx + rx * math.cos(th), y, cz + rz * math.sin(th)], dtype=np.float32))
            rings_pts.append(pts)
            rings_cols.append(col)

        n_rings = len(rings_pts)
        # Compute smooth normals per grid vertex
        rings_nrm = []
        for r in range(n_rings):
            n_row = []
            r_prev = max(0, r - 1)
            r_next = min(n_rings - 1, r + 1)
            for s in range(sectors):
                s_prev = (s - 1) % sectors
                s_next = (s + 1) % sectors
                tang_u = rings_pts[r][s_next] - rings_pts[r][s_prev]
                tang_v = rings_pts[r_next][s] - rings_pts[r_prev][s]
                # Outward normal: radial vector points away from ring center (cx, y, cz)
                n = np.cross(tang_u, tang_v)
                ln = float(np.linalg.norm(n))
                n = n / ln if ln > 1e-6 else np.array([0.0, 1.0, 0.0], dtype=np.float32)
                radial = rings_pts[r][s] - np.array([sections[r][1], sections[r][0], sections[r][2]], dtype=np.float32)
                if float(np.dot(n, radial)) < 0.0:
                    n = -n
                n_row.append(n)
            rings_nrm.append(n_row)

        for r in range(n_rings - 1):
            col = rings_cols[r]
            for s in range(sectors):
                ns = (s + 1) % sectors
                p00, p01 = rings_pts[r][s], rings_pts[r][ns]
                p10, p11 = rings_pts[r + 1][s], rings_pts[r + 1][ns]
                n00, n01 = rings_nrm[r][s], rings_nrm[r][ns]
                n10, n11 = rings_nrm[r + 1][s], rings_nrm[r + 1][ns]
                self.add_tri(p00, p01, p11, col, n00, n01, n11)
                self.add_tri(p00, p11, p10, col, n00, n11, n10)

        if cap_bottom and n_rings > 0:
            y0, cx0, cz0, _, _, c0 = sections[0]
            ctr = np.array([cx0, y0, cz0], dtype=np.float32)
            dn = np.array([0.0, -1.0, 0.0], dtype=np.float32)
            for s in range(sectors):
                ns = (s + 1) % sectors
                self.add_tri(ctr, rings_pts[0][ns], rings_pts[0][s], c0, dn, dn, dn)

        if cap_top and n_rings > 0:
            y1, cx1, cz1, _, _, c1 = sections[-1]
            ctr = np.array([cx1, y1, cz1], dtype=np.float32)
            un = np.array([0.0, 1.0, 0.0], dtype=np.float32)
            for s in range(sectors):
                ns = (s + 1) % sectors
                self.add_tri(ctr, rings_pts[-1][s], rings_pts[-1][ns], c1, un, un, un)

    def add_swept_tube(
        self,
        centers: list[tuple[float, float, float]],
        radii: list[tuple[float, float]],
        color,
        sides: int = 14,
        cap_ends: bool = True,
    ) -> None:
        """Smooth swept curved organic tube along an arbitrary 3D spline (shoulder arches, ribs, tentacles, claws!)."""
        pts_c = [np.asarray(p, dtype=np.float32) for p in centers]
        n = len(pts_c)
        if n < 2:
            return
        rings = []
        nrms = []
        ref_up = np.array([0.0, 1.0, 0.0], dtype=np.float32)
        for i in range(n):
            if i == 0:
                tang = pts_c[1] - pts_c[0]
            elif i == n - 1:
                tang = pts_c[-1] - pts_c[-2]
            else:
                tang = pts_c[i + 1] - pts_c[i - 1]
            tl = float(np.linalg.norm(tang))
            tang = tang / tl if tl > 1e-6 else np.array([0.0, 1.0, 0.0], dtype=np.float32)
            up = ref_up if abs(float(np.dot(tang, ref_up))) < 0.94 else np.array([0.0, 0.0, 1.0], dtype=np.float32)
            right = np.cross(up, tang)
            rl = float(np.linalg.norm(right))
            right = right / rl if rl > 1e-6 else np.array([1.0, 0.0, 0.0], dtype=np.float32)
            binorm = np.cross(tang, right)

            rx, ry = radii[i]
            ring_p, ring_n = [], []
            for s in range(sides):
                th = 2.0 * math.pi * s / sides
                ct, st = math.cos(th), math.sin(th)
                local_n = right * ct + binorm * st
                ln = float(np.linalg.norm(local_n))
                local_n = local_n / ln if ln > 1e-6 else right
                ring_p.append(pts_c[i] + right * (rx * ct) + binorm * (ry * st))
                ring_n.append(local_n)
            rings.append(ring_p)
            nrms.append(ring_n)

        for i in range(n - 1):
            for s in range(sides):
                ns = (s + 1) % sides
                self.add_tri(rings[i][s], rings[i][ns], rings[i + 1][ns], color, nrms[i][s], nrms[i][ns], nrms[i + 1][ns])
                self.add_tri(rings[i][s], rings[i + 1][ns], rings[i + 1][s], color, nrms[i][s], nrms[i + 1][ns], nrms[i + 1][s])

        if cap_ends:
            for s in range(sides):
                ns = (s + 1) % sides
                self.add_tri(pts_c[0], rings[0][ns], rings[0][s], color)
                self.add_tri(pts_c[-1], rings[-1][s], rings[-1][ns], color)

    def add_octahedron(self, center, rx, ry, rz, color) -> None:
        cx, cy, cz = center
        top = (cx, cy + ry, cz)
        bot = (cx, cy - ry, cz)
        e, w, n, s = (cx + rx, cy, cz), (cx - rx, cy, cz), (cx, cy, cz - rz), (cx, cy, cz + rz)
        for tri in (
            (top, s, e), (top, e, n), (top, n, w), (top, w, s),
            (bot, e, s), (bot, n, e), (bot, w, n), (bot, s, w),
        ):
            self.add_tri(*tri, color)

    def build(self, pre_smooth: bool = True) -> Mesh:
        return Mesh(
            np.array(self.pos, dtype=np.float32),
            np.array(self.nrm, dtype=np.float32),
            np.array(self.col, dtype=np.float32),
            pre_smooth=pre_smooth,
        )


# ---------------------------------------------------------------------------
# 1. AUTHENTIC 4TH ANGEL — SACHIEL (真·第4使徒 水天使, Articulated & Smooth Sculpted!)
# ---------------------------------------------------------------------------

def build_authentic_sachiel() -> dict[str, Mesh]:
    """Build anatomy-accurate, multi-part articulated Sachiel (Water Angel) with iconic beak mask & manta shoulders."""
    parts: dict[str, Mesh] = {}

    obs = (0.16, 0.16, 0.22)
    obs_hi = (0.26, 0.25, 0.34)
    muscle_rib = (0.44, 0.43, 0.50)
    bone = (0.96, 0.94, 0.88)
    bone_sh = (0.84, 0.81, 0.75)
    gill_red = (0.92, 0.14, 0.22)
    core_red = (1.00, 0.12, 0.20)
    eye_dark = (0.04, 0.02, 0.05)

    # === A. TORSO + MANTA SHOULDERS + ICONIC BIRD-SKULL MASK + S2 CORE (Origin at hip center y=0) ===
    sb = SculptBuilder()
    # Sculpted curved athletic pelvis -> slender striated waist -> broad curved ribcage -> hunched upper back
    sb.add_loft_y([
        (-0.4, 0.0, -0.1, 1.55, 1.15, obs),
        (0.5,  0.0,  0.0, 1.38, 1.02, obs),
        (1.4,  0.0,  0.05, 1.15, 0.88, obs_hi),
        (2.4,  0.0,  0.10, 1.42, 1.05, obs),
        (3.4,  0.0,  0.15, 2.05, 1.48, obs_hi),
        (4.5,  0.0,  0.18, 2.55, 1.72, obs),
        (5.6,  0.0,  0.05, 2.75, 1.78, obs),
        (6.4,  0.0, -0.20, 2.15, 1.45, obs_hi),
        (7.1,  0.0, -0.45, 1.25, 0.98, obs),
    ], sectors=24)

    # 6 Iconic Biomechanical Striated Rib Bands wrapping smoothly around Sachiel's torso & waist!
    for ry, rx, rz in ((1.0, 1.32, 0.98), (1.7, 1.22, 0.94), (2.4, 1.50, 1.12), (3.15, 1.98, 1.42), (3.95, 2.42, 1.66), (4.85, 2.66, 1.76)):
        ring_pts = []
        ring_rad = []
        for k in range(17):
            th = math.radians(-165 + 330 * k / 16)
            ring_pts.append((math.sin(th) * rx, ry + math.cos(th) * 0.14, math.cos(th) * rz + 0.12))
            ring_rad.append((0.18, 0.16))
        sb.add_swept_tube(ring_pts, ring_rad, muscle_rib, sides=10, cap_ends=True)

    # Exposed Glossy Jewel-Like Crimson S2 Core nestled in chest cradle!
    sb.add_ellipsoid((0.0, 3.85, 1.55), 1.38, 1.38, 0.95, obs_hi, rings=12, sectors=20)
    sb.add_ellipsoid((0.0, 3.85, 1.88), 1.12, 1.12, 1.02, core_red, rings=16, sectors=24)

    # ICONIC TOWERING ARCHED MANTA-WING SHOULDER ARMOR + PALE BONE GILL CRESTS!
    for side in (-1.0, 1.0):
        # Sweeping organic black shoulder arch rising dramatically beside the head
        sh_curve = [
            (side * 1.8, 5.2, -0.1),
            (side * 2.8, 6.2,  0.0),
            (side * 3.8, 7.1,  0.1),
            (side * 4.5, 6.6,  0.0),
            (side * 4.6, 5.4, -0.15),
        ]
        sh_rads = [(0.95, 1.25), (1.28, 1.62), (1.22, 1.55), (0.95, 1.28), (0.65, 0.95)]
        sb.add_swept_tube(sh_curve, sh_rads, obs, sides=16)

        # Gleaming Pale-Bone Ribbed Shoulder Crest Blades crowning each shoulder (Sachiel's #1 silhouette!)
        for idx_c, (y_off, z_off, r_scale) in enumerate(((0.95, 0.0, 1.0), (0.65, 0.72, 0.78), (0.65, -0.72, 0.78))):
            crest = [
                (side * 1.9, 5.8 + y_off * 0.6, z_off),
                (side * 2.9, 7.0 + y_off, z_off * 1.05),
                (side * 3.9, 7.8 + y_off * 0.95, z_off * 1.1),
                (side * 4.7, 7.2 + y_off * 0.5, z_off * 0.9),
            ]
            c_rad = [(0.22 * r_scale, 0.34 * r_scale), (0.34 * r_scale, 0.48 * r_scale), (0.28 * r_scale, 0.42 * r_scale), (0.10, 0.16)]
            sb.add_swept_tube(crest, c_rad, bone if idx_c == 0 else bone_sh, sides=12)

        # Recessed glowing crimson gill-vents along inner shoulder slope
        for gy in (5.3, 5.8, 6.3):
            sb.add_ellipsoid((side * 2.35, gy, 0.95), 0.45, 0.14, 0.25, gill_red, rings=8, sectors=12)

    # ICONIC PALE-BONE BIRD-SKULL / OWL-BEAK MASK (recessed dramatically between the towering shoulders!)
    # Main rounded mask plate tapering down into a sharp central beak ridge
    sb.add_ellipsoid((0.0, 5.95, 1.48), 1.46, 1.72, 0.90, bone, rings=18, sectors=24, taper_bottom=0.28, beak_z=0.52)
    # Sculpted curved eyebrow ridge across upper mask
    brow = [(-1.05, 6.55, 2.22), (-0.45, 6.38, 2.48), (0.0, 6.22, 2.60), (0.45, 6.38, 2.48), (1.05, 6.55, 2.22)]
    sb.add_swept_tube(brow, [(0.14, 0.14), (0.20, 0.18), (0.22, 0.20), (0.20, 0.18), (0.14, 0.14)], bone_sh, sides=10)
    # Iconic upper secondary skull crown plate (Rebuild / Ep.02 twin-face detail!)
    sb.add_ellipsoid((0.0, 7.18, 0.96), 1.12, 0.85, 0.78, bone_sh, rings=12, sectors=18, taper_bottom=0.65)
    # Prominent Recessed Dark Owl-Eye Sockets & Piercing Crimson Angel Eyes (proud of mask front!)
    for side in (-1.0, 1.0):
        sb.add_ellipsoid((side * 0.56, 6.08, 2.38), 0.42, 0.25, 0.18, eye_dark, rings=10, sectors=14)
        sb.add_ellipsoid((side * 0.56, 6.08, 2.52), 0.24, 0.14, 0.12, core_red, rings=10, sectors=14)
    # Vertical dark central beak fissure
    sb.add_ellipsoid((0.0, 5.25, 2.46), 0.08, 0.52, 0.14, eye_dark, rings=8, sectors=10)

    parts["sachiel_torso"] = sb.build(pre_smooth=True)

    # === B. ARTICULATED SACHIEL ARM (Origin at shoulder joint, hangs down -Y, with triple bone elbow gill-fins!) ===
    sb = SculptBuilder()
    sb.add_loft_y([
        (-5.2, 0.0, 0.45, 0.42, 0.48, obs),        # wrist
        (-4.0, 0.0, 0.32, 0.64, 0.72, obs_hi),     # muscular forearm
        (-2.6, 0.0, 0.10, 0.76, 0.82, obs),        # elbow bulge
        (-1.4, 0.0, 0.00, 0.62, 0.66, obs_hi),     # upper arm
        (0.0,  0.0, 0.00, 0.82, 0.84, obs),        # shoulder deltoid cap
    ], sectors=18)
    # Iconic 3 pale-bone curved gill blades protruding from Sachiel's elbow!
    for k, ey in enumerate((-2.2, -2.75, -3.3)):
        fin = [
            (0.0, ey, -0.35),
            (0.0, ey - 0.18, -0.95),
            (0.0, ey - 0.45, -1.42 + k * 0.12),
        ]
        sb.add_swept_tube(fin, [(0.26, 0.18), (0.18, 0.14), (0.06, 0.05)], bone, sides=10)
    # Sculpted clawed biomechanical hand
    sb.add_ellipsoid((0.0, -5.65, 0.55), 0.48, 0.58, 0.52, obs_hi, rings=10, sectors=14)
    for fx in (-0.28, 0.0, 0.28):
        sb.add_swept_tube([(fx, -5.95, 0.62), (fx * 1.15, -6.75, 0.88), (fx * 0.9, -7.35, 0.72)], [(0.11, 0.11), (0.08, 0.08), (0.02, 0.02)], bone_sh, sides=8)
    parts["sachiel_arm"] = sb.build(pre_smooth=True)

    # Translucent Glowing Crimson Light Lance (光矛) extending from Sachiel's wrist when attacking!
    sb = SculptBuilder()
    sb.add_loft_y([
        (0.0, 0.0, 0.0, 0.08, 0.08, core_red),
        (1.2, 0.0, 0.0, 0.34, 0.34, core_red),
        (5.5, 0.0, 0.0, 0.18, 0.18, (1.0, 0.45, 0.48)),
        (7.2, 0.0, 0.0, 0.01, 0.01, (1.0, 0.95, 0.95)),
    ], sectors=12)
    parts["sachiel_spear"] = sb.build(pre_smooth=True)

    # === C. ARTICULATED SACHIEL THIGH & SHIN (True bending knee stalking gait!) ===
    sb = SculptBuilder()
    sb.add_loft_y([
        (-3.2, 0.0, 0.18, 0.68, 0.74, obs_hi),
        (-2.0, 0.0, 0.10, 0.88, 0.96, obs),
        (-0.8, 0.0, 0.02, 1.02, 1.08, obs),
        (0.0,  0.0, 0.00, 0.92, 0.96, obs_hi),
    ], sectors=18)
    # Pale-bone curved kneecap crest
    sb.add_ellipsoid((0.0, -3.1, 0.78), 0.52, 0.68, 0.38, bone_sh, rings=10, sectors=14, taper_bottom=0.5)
    parts["sachiel_thigh"] = sb.build(pre_smooth=True)

    sb = SculptBuilder()
    sb.add_loft_y([
        (-3.6, 0.0, -0.05, 0.58, 0.68, obs),
        (-2.5, 0.0, -0.15, 0.66, 0.78, obs_hi),
        (-1.2, 0.0, -0.08, 0.82, 0.90, obs),
        (0.0,  0.0,  0.00, 0.70, 0.76, obs_hi),
    ], sectors=18)
    # Sculpted cloven armored foot
    sb.add_ellipsoid((-0.26, -3.85, 0.55), 0.34, 0.36, 0.95, obs, rings=10, sectors=14)
    sb.add_ellipsoid((0.26,  -3.85, 0.55), 0.34, 0.36, 0.95, obs, rings=10, sectors=14)
    sb.add_ellipsoid((0.0,   -3.82, -0.45), 0.36, 0.34, 0.68, bone_sh, rings=8, sectors=12)
    parts["sachiel_shin"] = sb.build(pre_smooth=True)

    return parts


# ---------------------------------------------------------------------------
# 2. AUTHENTIC 6TH ANGEL — RAMIEL (真·第6使徒 雷天使, Rebuild 1.0 Faceted Jewel)
# ---------------------------------------------------------------------------

def build_authentic_ramiel() -> dict[str, Mesh]:
    parts: dict[str, Mesh] = {}
    sb = SculptBuilder()
    sapphire = (0.10, 0.42, 0.96)
    cyan_edge = (0.52, 0.88, 1.00)
    rx, ry, rz = 8.4, 10.2, 8.4
    sb.add_octahedron((0.0, 0.0, 0.0), rx, ry, rz, sapphire)
    # Precision metallic cyan bevel struts tracing all 12 crystal edges of the octahedron!
    verts = [(0, ry, 0), (0, -ry, 0), (rx, 0, 0), (-rx, 0, 0), (0, 0, rz), (0, 0, -rz)]
    edges = [
        (0, 2), (0, 3), (0, 4), (0, 5),
        (1, 2), (1, 3), (1, 4), (1, 5),
        (2, 4), (4, 3), (3, 5), (5, 2),
    ]
    for i, j in edges:
        sb.add_swept_tube([verts[i], verts[j]], [(0.24, 0.24), (0.24, 0.24)], cyan_edge, sides=6, cap_ends=False)
    parts["ramiel"] = sb.build(pre_smooth=False)

    # 8 Morphing Geometric Crystalline Petal Plates (slide apart when firing particle beam!)
    sb = SculptBuilder()
    for i in range(8):
        ang = math.radians(i * 45)
        ca, sa = math.cos(ang), math.sin(ang)
        y_off = 3.0 if i % 2 == 0 else -3.0
        sb.add_octahedron((ca * 7.8, y_off, sa * 7.8), 1.65, 3.6, 1.65, (0.36, 0.78, 1.0))
    parts["ramiel_petals"] = sb.build(pre_smooth=False)

    # Blazing Pulsing Crimson Internal S2 Core
    sb = SculptBuilder()
    sb.add_ellipsoid((0.0, 0.0, 0.0), 2.1, 2.1, 2.1, (1.0, 0.10, 0.20), rings=16, sectors=24)
    parts["s2_core"] = sb.build(pre_smooth=True)
    return parts


# ---------------------------------------------------------------------------
# 3. AUTHENTIC 10TH ANGEL — ZERUEL (真·第10使徒 力天使, Iconic Skull & Razor Ribbons!)
# ---------------------------------------------------------------------------

def build_authentic_zeruel() -> dict[str, Mesh]:
    """Build anatomy-accurate Zeruel (Strongest Angel): skull visage, monolithic mantle, huge S2 core & ribbon arms."""
    parts: dict[str, Mesh] = {}

    obs = (0.16, 0.15, 0.22)
    obs_hi = (0.27, 0.25, 0.34)
    ivory = (0.96, 0.94, 0.88)
    ivory_sh = (0.84, 0.80, 0.74)
    core_red = (1.00, 0.10, 0.20)
    gold_eye = (1.00, 0.80, 0.18)
    dark = (0.04, 0.03, 0.06)

    # === A. ZERUEL MONOLITHIC FLOATING BODY + SKULL MASK + EXPOSED CORE ===
    sb = SculptBuilder()
    # Sweeping floating lower armored mantle/skirt -> broad upper torso carapace
    sb.add_loft_y([
        (0.0,  0.0, 0.0, 1.65, 1.10, obs),
        (1.8,  0.0, 0.0, 2.55, 1.65, obs_hi),
        (4.0,  0.0, 0.0, 3.15, 1.95, obs),
        (6.4,  0.0, 0.1, 3.55, 2.25, obs_hi),
        (8.6,  0.0, 0.1, 4.15, 2.45, obs),
        (10.6, 0.0, 0.0, 3.85, 2.20, obs_hi),
        (12.0, 0.0, -0.2, 2.25, 1.55, obs),
    ], sectors=24)

    # Towering Layered Ivory & Obsidian Monolithic Shoulder Armor Pauldrons
    for side in (-1.0, 1.0):
        sh_pts = [
            (side * 2.5, 8.8, 0.0),
            (side * 4.2, 10.6, 0.1),
            (side * 5.2, 12.2, 0.0),
            (side * 5.6, 9.8, -0.2),
            (side * 4.8, 6.2, -0.1),
        ]
        sh_rad = [(1.2, 1.8), (1.5, 2.1), (1.3, 1.9), (1.1, 1.7), (0.7, 1.2)]
        sb.add_swept_tube(sh_pts, sh_rad, obs, sides=16)
        # Heavy curved white bone shoulder crests framing Zeruel's silhouette
        crest = [
            (side * 2.8, 10.4, 0.4),
            (side * 4.5, 12.6, 0.35),
            (side * 5.7, 13.0, 0.1),
            (side * 6.0, 10.6, -0.1),
        ]
        sb.add_swept_tube(crest, [(0.45, 0.65), (0.62, 0.85), (0.48, 0.72), (0.28, 0.42)], ivory, sides=12)

        # Protective curved bone chest shutters flanking the giant crimson S2 Core
        rib = [
            (side * 1.45, 5.2, 2.15),
            (side * 2.45, 7.6, 2.35),
            (side * 1.65, 10.0, 2.15),
        ]
        sb.add_swept_tube(rib, [(0.42, 0.32), (0.58, 0.40), (0.42, 0.32)], ivory_sh, sides=12)

    # Colossal Exposed Glossy Crimson S2 Core!
    sb.add_ellipsoid((0.0, 7.65, 2.35), 1.88, 1.88, 1.55, core_red, rings=18, sectors=24)

    # Iconic Recessed Pale-Ivory Zeruel Skull Visage (sharp brow + fierce golden eyes + angular skull jaw!)
    sb.add_ellipsoid((0.0, 11.45, 1.85), 1.72, 1.78, 1.10, ivory, rings=18, sectors=24, taper_bottom=0.42, beak_z=0.30)
    # Fierce furrowed skull brow ridge
    z_brow = [(-1.30, 12.15, 2.65), (-0.55, 11.95, 2.95), (0.0, 11.75, 3.05), (0.55, 11.95, 2.95), (1.30, 12.15, 2.65)]
    sb.add_swept_tube(z_brow, [(0.16, 0.18), (0.24, 0.22), (0.26, 0.22), (0.24, 0.22), (0.16, 0.18)], ivory_sh, sides=10)
    for side in (-1.0, 1.0):
        sb.add_ellipsoid((side * 0.66, 11.62, 2.86), 0.48, 0.26, 0.18, dark, rings=10, sectors=14)
        sb.add_ellipsoid((side * 0.66, 11.62, 2.98), 0.28, 0.15, 0.12, gold_eye, rings=10, sectors=14)
    # Dark skull jaw & vertical brow fissure
    sb.add_ellipsoid((0.0, 10.45, 2.74), 0.78, 0.28, 0.22, dark, rings=8, sectors=12)
    sb.add_ellipsoid((0.0, 12.55, 2.78), 0.10, 0.48, 0.16, dark, rings=8, sectors=10)

    parts["zeruel_body"] = sb.build(pre_smooth=True)

    # === B. ARTICULATED RAZOR PAPER-RIBBON ARM (伸缩折叠缎带利刃, attached at shoulders & animated smoothly!) ===
    sb = SculptBuilder()
    pts, rads = [], []
    for k in range(18):
        t = k / 17.0
        # Flat wide razor ribbon curving smoothly forward (+Z) with wavy accordion folds
        z = t * 11.5
        y = math.sin(t * math.pi * 2.5) * 0.95
        x = math.cos(t * math.pi * 1.5) * 0.45
        pts.append((x, y, z))
        w = 0.72 * (1.0 - 0.55 * t)
        rads.append((0.12, w))
    sb.add_swept_tube(pts, rads, ivory, sides=10, cap_ends=True)
    # Razor-sharp glowing crimson edge tip!
    sb.add_swept_tube(pts[-5:], [(0.14, 0.52), (0.12, 0.44), (0.10, 0.34), (0.06, 0.20), (0.02, 0.04)], core_red, sides=8, cap_ends=True)
    parts["zeruel_ribbon"] = sb.build(pre_smooth=True)

    return parts


# ---------------------------------------------------------------------------
# 4. AUTHENTIC 9TH ANGEL — BARDIEL / CORRUPTED EVA-03 (第9使徒 · 霰天使 / 侵蚀三号机)
# ---------------------------------------------------------------------------

def build_authentic_bardiel() -> dict[str, Mesh]:
    """Build corrupted obsidian-black EVA-03 overtaken by Bardiel: angular pylons, amber-red visor & bio-tendrils."""
    parts: dict[str, Mesh] = {}

    charcoal = (0.11, 0.11, 0.15)
    armor_hi = (0.20, 0.21, 0.28)
    ivory = (0.90, 0.90, 0.94)
    crimson = (0.98, 0.14, 0.22)
    amber = (1.00, 0.62, 0.14)
    corrupt_violet = (0.36, 0.08, 0.24)

    # === A. CORRUPTED EVA-03 TORSO + TALL SHOULDER PYLONS + INFECTED ENTRY PLUG CORE ===
    sb = SculptBuilder()
    # Sleek lean Evangelion pelvis -> wasp waist -> muscular broad chest -> hunched neck
    sb.add_loft_y([
        (-0.5, 0.0, 0.0, 1.35, 1.00, charcoal),
        (0.7,  0.0, 0.0, 1.12, 0.85, armor_hi),
        (1.8,  0.0, 0.05, 0.98, 0.78, corrupt_violet),
        (3.0,  0.0, 0.12, 1.48, 1.05, charcoal),
        (4.3,  0.0, 0.18, 2.25, 1.42, armor_hi),
        (5.4,  0.0, 0.12, 2.52, 1.52, charcoal),
        (6.3,  0.0, -0.05, 1.55, 1.10, charcoal),
        (7.1,  0.0, 0.15, 0.90, 0.85, armor_hi),
    ], sectors=20)

    # Corrupted pulsing crimson Angelic mycelium veins & bulging core on chest
    sb.add_ellipsoid((0.0, 4.1, 1.42), 1.05, 1.15, 0.72, crimson, rings=14, sectors=20)
    for side in (-1.0, 1.0):
        # Iconic EVA-03 tall angular white-and-black shoulder restraint pylons!
        pylon = [
            (side * 2.35, 4.9, 0.0),
            (side * 2.85, 6.4, 0.05),
            (side * 2.95, 8.6, 0.10),
            (side * 2.65, 9.6, 0.05),
        ]
        sb.add_swept_tube(pylon, [(0.48, 0.88), (0.44, 0.95), (0.38, 0.82), (0.18, 0.42)], charcoal, sides=10)
        # Crisp white EVA-03 stripe along outer pylon edge
        stripe = [
            (side * 2.95, 5.4, 0.15),
            (side * 3.25, 7.2, 0.18),
            (side * 3.12, 9.1, 0.12),
        ]
        sb.add_swept_tube(stripe, [(0.16, 0.34), (0.16, 0.36), (0.10, 0.22)], ivory, sides=8)
        # Erupting corrupted secondary parasitic Angel tendrils curving from back shoulders!
        tend = [
            (side * 1.4, 5.2, -0.9),
            (side * 3.6, 6.8, -1.6),
            (side * 5.2, 5.6, -0.2),
            (side * 4.4, 4.2, 1.9),
        ]
        sb.add_swept_tube(tend, [(0.36, 0.36), (0.30, 0.30), (0.24, 0.24), (0.10, 0.10)], corrupt_violet, sides=10)

    # Angular Evangelion Unit-03 Helmet Head + Fierce Glowing Crimson-Amber Visor Eyes!
    sb.add_ellipsoid((0.0, 7.65, 0.42), 1.05, 1.25, 1.45, charcoal, rings=14, sectors=18, taper_bottom=0.52, beak_z=0.38)
    sb.add_ellipsoid((0.0, 7.95, 1.52), 0.84, 0.24, 0.32, amber, rings=10, sectors=16)
    sb.add_ellipsoid((0.0, 7.05, 1.48), 0.72, 0.26, 0.34, ivory, rings=8, sectors=12)
    # Crimson corrupted crest horn
    sb.add_swept_tube([(0.0, 8.65, 0.65), (0.0, 9.45, 0.10), (0.0, 9.85, -0.55)], [(0.22, 0.32), (0.14, 0.22), (0.04, 0.08)], crimson, sides=8)

    parts["bardiel_torso"] = sb.build(pre_smooth=True)

    # === B. STRETCHING CORRUPTED BIO-TENDRIL ARM ===
    sb = SculptBuilder()
    sb.add_loft_y([
        (-6.8, 0.0, 0.85, 0.36, 0.38, corrupt_violet),
        (-5.2, 0.0, 0.55, 0.48, 0.52, charcoal),
        (-3.2, 0.0, 0.15, 0.56, 0.60, armor_hi),
        (-1.4, 0.0, 0.00, 0.52, 0.56, charcoal),
        (0.0,  0.0, 0.00, 0.74, 0.76, charcoal),
    ], sectors=16)
    # Glowing crimson forearm veins & elongated jagged claws
    sb.add_ellipsoid((0.0, -7.25, 0.95), 0.44, 0.52, 0.46, crimson, rings=10, sectors=12)
    for fx in (-0.28, 0.0, 0.28):
        sb.add_swept_tube(
            [(fx, -7.5, 1.0), (fx * 1.2, -8.6, 1.45), (fx * 0.9, -9.4, 1.15)],
            [(0.10, 0.10), (0.07, 0.07), (0.02, 0.02)],
            ivory,
            sides=8,
        )
    parts["bardiel_arm"] = sb.build(pre_smooth=True)

    # === C. LITHE CORRUPTED EVA-03 THIGH & SHIN ===
    sb = SculptBuilder()
    sb.add_loft_y([
        (-3.4, 0.0, 0.15, 0.58, 0.64, armor_hi),
        (-1.8, 0.0, 0.06, 0.76, 0.82, charcoal),
        (0.0,  0.0, 0.00, 0.80, 0.84, charcoal),
    ], sectors=16)
    sb.add_ellipsoid((0.0, -3.3, 0.68), 0.42, 0.55, 0.32, ivory, rings=8, sectors=12)
    parts["bardiel_thigh"] = sb.build(pre_smooth=True)

    sb = SculptBuilder()
    sb.add_loft_y([
        (-3.8, 0.0, 0.00, 0.46, 0.56, charcoal),
        (-2.0, 0.0, -0.08, 0.62, 0.72, armor_hi),
        (0.0,  0.0, 0.00, 0.60, 0.66, charcoal),
    ], sectors=16)
    sb.add_ellipsoid((0.0, -4.0, 0.45), 0.48, 0.34, 1.05, charcoal, rings=8, sectors=12)
    parts["bardiel_shin"] = sb.build(pre_smooth=True)

    # === D. BONE-LOCKED CORRUPTED MYCELIUM SHOULDER TENDRILS (Mounted on real 78-bone FBX EVA-03!) ===
    sb = SculptBuilder()
    for side in (-1.0, 1.0):
        # Sweeping parasitic black-violet Angelic tendril erupting forward (+Z) from EVA-03 back shoulders
        t_pts = [
            (side * 1.05, 0.4, -0.55),
            (side * 2.15, 1.3, -0.15),
            (side * 2.65, 0.9, 1.45),
            (side * 2.10, 0.4, 3.40),
            (side * 1.45, 0.2, 5.10),
        ]
        t_rads = [(0.34, 0.34), (0.28, 0.28), (0.24, 0.24), (0.18, 0.18), (0.06, 0.06)]
        sb.add_swept_tube(t_pts, t_rads, corrupt_violet, sides=10, cap_ends=True)
        # Glowing crimson infection nodes along each tendril
        sb.add_ellipsoid((side * 2.55, 0.92, 1.55), 0.32, 0.32, 0.32, crimson, rings=8, sectors=12)
        sb.add_ellipsoid((side * 1.52, 0.24, 4.85), 0.26, 0.26, 0.34, amber, rings=8, sectors=12)
    parts["bardiel_tendrils"] = sb.build(pre_smooth=True)

    return parts


# ---------------------------------------------------------------------------
# 5. AUTHENTIC 12TH ANGEL — COILED OBSIDIAN-CRIMSON CORE (第12使徒 · 黑丝茧核)
# ---------------------------------------------------------------------------

def build_authentic_12th_angel() -> dict[str, Mesh]:
    """Build 12th Angel (Evangelion 3.0 Central Dogma): coiled black-crimson bio-ribbon cocoon + blazing scarlet core."""
    parts: dict[str, Mesh] = {}

    obsidian = (0.09, 0.05, 0.10)
    crimson = (0.96, 0.10, 0.20)
    gold = (1.00, 0.78, 0.22)

    # Inner pulsing crimson-obsidian core woven by 8 tight 3D torus-knot ribbons
    sb = SculptBuilder()
    sb.add_ellipsoid((0.0, 0.0, 0.0), 3.6, 3.6, 3.6, crimson, rings=16, sectors=24)
    for k in range(8):
        phase = k * math.pi * 0.25
        pts, rads = [], []
        for i in range(28):
            t = 2.0 * math.pi * i / 27.0
            r = 5.4 + 1.4 * math.sin(t * 3.0 + phase)
            x = math.cos(t + phase) * r
            y = math.sin(t * 2.0 + phase) * 4.8
            z = math.sin(t + phase) * r
            pts.append((x, y, z))
            rads.append((0.46, 0.26))
        sb.add_swept_tube(pts, rads, obsidian if k % 2 == 0 else (0.28, 0.05, 0.12), sides=10, cap_ends=False)
    # 6 eerie glowing golden-crimson core eyes studded around the cocoon
    for i in range(6):
        ang = 2.0 * math.pi * i / 6
        sb.add_ellipsoid((math.cos(ang) * 5.2, math.sin(ang * 2.0) * 1.6, math.sin(ang) * 5.2), 0.72, 0.72, 0.72, gold, rings=10, sectors=14)
    parts["twelfth_body"] = sb.build(pre_smooth=True)

    # Outer counter-rotating geometric crimson ribbon halo & Mark.06 golden crown ring
    sb = SculptBuilder()
    for ring_idx, (rad, y_off, col, tilt) in enumerate((
        (9.2, 0.0, obsidian, 0.35),
        (9.6, 0.0, crimson, -0.35),
        (6.4, 7.6, gold, 0.0),
    )):
        pts, rads = [], []
        for i in range(33):
            th = 2.0 * math.pi * i / 32.0
            x = math.cos(th) * rad
            z = math.sin(th) * rad
            y = y_off + math.sin(th) * rad * tilt
            pts.append((x, y, z))
            thick = 0.28 if ring_idx == 2 else 0.42
            rads.append((thick, thick * 0.6))
        sb.add_swept_tube(pts, rads, col, sides=8, cap_ends=False)
    parts["twelfth_ring"] = sb.build(pre_smooth=True)
    return parts


# ---------------------------------------------------------------------------
# 6. AUTHENTIC EVA-13 AWAKENED — FOURTH IMPACT (第13使徒 · 觉醒第13号机 / 第四次冲击)
# ---------------------------------------------------------------------------

def build_authentic_eva13() -> dict[str, Mesh]:
    """Build towering 4-armed Awakened Evangelion Unit-13 with twin halos, crossed spears & 4 RS Hopper drones."""
    parts: dict[str, Mesh] = {}

    indigo = (0.22, 0.14, 0.48)
    indigo_hi = (0.36, 0.24, 0.68)
    obsidian = (0.10, 0.09, 0.15)
    crimson = (1.00, 0.16, 0.24)
    gold = (1.00, 0.80, 0.24)
    white_glow = (1.00, 0.94, 0.86)

    # === A. FOUR-ARMED AWAKENED EVA-13 BODY ===
    sb = SculptBuilder()
    # Regal levitating Evangelion silhouette: tapered legs -> radiant waist -> broad chest with twin crimson cores
    sb.add_loft_y([
        (-5.2, 0.0, -0.3, 1.05, 0.82, obsidian),
        (-2.2, 0.0, -0.1, 1.38, 1.02, indigo),
        (0.4,  0.0,  0.0, 1.15, 0.86, indigo_hi),
        (2.0,  0.0,  0.08, 1.02, 0.78, obsidian),
        (3.8,  0.0,  0.15, 1.85, 1.25, indigo),
        (5.6,  0.0,  0.18, 2.65, 1.58, indigo_hi),
        (6.8,  0.0,  0.05, 1.75, 1.18, indigo),
        (7.7,  0.0,  0.20, 0.92, 0.88, obsidian),
    ], sectors=22)

    # Radiant exposed awakened chest core (white-gold rim + blazing scarlet heart!)
    sb.add_ellipsoid((0.0, 4.7, 1.48), 1.32, 1.38, 0.82, white_glow, rings=14, sectors=20)
    sb.add_ellipsoid((0.0, 4.7, 1.72), 0.96, 1.02, 0.74, crimson, rings=14, sectors=20)

    # Iconic EVA-13 Horned Crown Helmet + Four Glowing Crimson Eyes!
    sb.add_ellipsoid((0.0, 8.5, 0.42), 1.08, 1.36, 1.48, indigo_hi, rings=16, sectors=20, taper_bottom=0.45, beak_z=0.42)
    sb.add_swept_tube([(0.0, 9.6, 0.85), (0.0, 11.4, 0.35), (0.0, 12.2, -0.15)], [(0.24, 0.38), (0.14, 0.24), (0.03, 0.08)], gold, sides=8)
    for side in (-1.0, 1.0):
        # Upper & lower pair of glowing crimson eyes (EVA-13's signature 4 eyes!)
        sb.add_ellipsoid((side * 0.46, 8.78, 1.66), 0.24, 0.12, 0.14, crimson, rings=8, sectors=10)
        sb.add_ellipsoid((side * 0.42, 8.46, 1.68), 0.22, 0.10, 0.14, gold, rings=8, sectors=10)

        # Towering swept dark-indigo & gold shoulder pylons
        pyl = [
            (side * 2.4, 5.8, -0.1),
            (side * 3.4, 7.6, -0.15),
            (side * 3.9, 10.4, -0.20),
            (side * 3.5, 11.8, -0.35),
        ]
        sb.add_swept_tube(pyl, [(0.55, 1.05), (0.50, 1.02), (0.42, 0.85), (0.16, 0.38)], indigo, sides=10)
        sb.add_swept_tube([(side * 3.85, 7.2, 0.1), (side * 4.22, 9.8, 0.0), (side * 3.82, 11.5, -0.2)], [(0.16, 0.24), (0.16, 0.24), (0.08, 0.14)], crimson, sides=8)

        # UPPER PAIR OF ARMS — outstretched imperiously wielding cosmic spears!
        up_arm = [
            (side * 2.6, 5.5, 0.1),
            (side * 4.6, 5.9, 0.5),
            (side * 6.5, 6.6, 1.4),
            (side * 7.8, 7.2, 2.3),
        ]
        sb.add_swept_tube(up_arm, [(0.56, 0.56), (0.46, 0.46), (0.42, 0.42), (0.30, 0.30)], indigo_hi, sides=12)

        # LOWER SECOND PAIR OF ARMS — emerging from chest sternum, poised forward in Fourth Impact ritual!
        lo_arm = [
            (side * 1.9, 3.6, 0.7),
            (side * 3.6, 2.9, 1.8),
            (side * 4.8, 2.7, 3.2),
            (side * 5.2, 3.1, 4.4),
        ]
        sb.add_swept_tube(lo_arm, [(0.48, 0.48), (0.40, 0.40), (0.36, 0.36), (0.26, 0.26)], obsidian, sides=12)

        # Tapered levitating armored legs crossed gently in midair
        leg = [
            (side * 1.05, -0.6, 0.0),
            (side * 1.35, -3.8, 0.45),
            (side * 1.05, -7.2, -0.25),
            (side * 0.90, -9.4, -0.65),
        ]
        sb.add_swept_tube(leg, [(0.74, 0.78), (0.58, 0.62), (0.44, 0.50), (0.28, 0.36)], indigo, sides=12)

    parts["eva13_body"] = sb.build(pre_smooth=True)

    # === B. TWIN CONCENTRIC FOURTH IMPACT ANGELIC HALOS ===
    sb = SculptBuilder()
    for rad, y_c, col in ((6.2, 12.6, gold), (9.4, 12.6, crimson)):
        pts, rads = [], []
        for i in range(37):
            th = 2.0 * math.pi * i / 36.0
            pts.append((math.cos(th) * rad, y_c, math.sin(th) * rad - 0.6))
            rads.append((0.30, 0.20))
        sb.add_swept_tube(pts, rads, col, sides=8, cap_ends=False)
    parts["eva13_halo"] = sb.build(pre_smooth=True)

    # === C. TRIANGULAR RS HOPPER DEFENSE DRONE ===
    sb = SculptBuilder()
    sb.add_octahedron((0.0, 0.0, 0.0), 1.45, 2.10, 0.85, obsidian)
    sb.add_ellipsoid((0.0, 0.0, 0.55), 0.68, 0.68, 0.38, crimson, rings=10, sectors=14)
    parts["eva13_hopper"] = sb.build(pre_smooth=False)

    # === D. BONE-LOCKED AUTHENTIC EVA-13 ATTACHMENTS (Mounted onto real 25.5K-tri 78-bone FBX rig!) ===
    # 1) EVA-13 Iconic Twin Swept Tall Horns + 4 Glowing Crimson/Gold Eyes (Head bone attachment)
    sb = SculptBuilder()
    sb.add_swept_tube([(0.0, 0.45, 0.35), (0.0, 1.45, 0.18), (0.0, 2.25, -0.15)], [(0.16, 0.24), (0.10, 0.16), (0.02, 0.05)], gold, sides=8)
    for side in (-1.0, 1.0):
        # Twin sweeping curved side-antennas framing EVA-13's iconic horned silhouette
        sb.add_swept_tube([(side * 0.45, 0.38, 0.12), (side * 0.78, 0.92, -0.18), (side * 0.92, 1.48, -0.58)], [(0.10, 0.16), (0.08, 0.12), (0.02, 0.04)], indigo_hi, sides=8)
        # Signature 4 Glowing Eyes (upper crimson pair + lower golden pair!)
        sb.add_ellipsoid((side * 0.28, 0.22, 0.72), 0.15, 0.08, 0.10, crimson, rings=8, sectors=10)
        sb.add_ellipsoid((side * 0.25, 0.05, 0.74), 0.14, 0.07, 0.10, gold, rings=8, sectors=10)
    parts["eva13_head_crest"] = sb.build(pre_smooth=True)

    # 2) EVA-13 Authentic Split Sternum Core + SECOND PAIR OF LOWER ARMS (Spine2 bone attachment!)
    sb = SculptBuilder()
    sb.add_ellipsoid((0.0, 0.35, 0.92), 0.72, 0.76, 0.42, white_glow, rings=12, sectors=18)
    sb.add_ellipsoid((0.0, 0.35, 1.08), 0.50, 0.54, 0.38, crimson, rings=12, sectors=18)
    for side in (-1.0, 1.0):
        # Articulated lower Evangelion pair of arms emerging cleanly from chest sternum and reaching forward!
        lo_arm = [
            (side * 0.78, -0.15, 0.42),
            (side * 1.95, -0.55, 1.15),
            (side * 2.55, -0.35, 2.35),
            (side * 2.15,  0.05, 3.45),
        ]
        sb.add_swept_tube(lo_arm, [(0.34, 0.34), (0.28, 0.28), (0.25, 0.25), (0.18, 0.22)], indigo_hi, sides=12, cap_ends=True)
        # White/crimson lower-arm cuff bands
        sb.add_ellipsoid((side * 2.32, -0.12, 2.95), 0.30, 0.30, 0.28, white_glow, rings=8, sectors=12)
        sb.add_ellipsoid((side * 2.15,  0.05, 3.52), 0.24, 0.24, 0.28, crimson, rings=8, sectors=12)
    parts["eva13_lower_arms"] = sb.build(pre_smooth=True)

    return parts


# ---------------------------------------------------------------------------
# 7. AUTHENTIC FINAL BOSS — ANTI-UNIVERSE IMAGINARY EVA-13 / GENDO (终焉·负宇宙虚构13号机)
# ---------------------------------------------------------------------------

def build_authentic_anti_universe() -> dict[str, Mesh]:
    """Build Radiant White-Gold & Scarlet Imaginary EVA-13 + Bone-Locked Gendo Visor, Wings & Golgotha Rings."""
    parts: dict[str, Mesh] = {}

    pearl = (0.96, 0.94, 0.92)
    gold = (1.00, 0.82, 0.28)
    crimson = (1.00, 0.14, 0.24)
    obsidian = (0.10, 0.08, 0.14)

    sb = SculptBuilder()
    sb.add_loft_y([
        (-5.5, 0.0, 0.0, 1.15, 0.88, obsidian),
        (-1.5, 0.0, 0.0, 1.50, 1.08, pearl),
        (1.6,  0.0, 0.06, 1.12, 0.85, gold),
        (4.0,  0.0, 0.15, 2.15, 1.38, pearl),
        (6.2,  0.0, 0.18, 2.95, 1.65, pearl),
        (7.5,  0.0, 0.05, 1.80, 1.18, gold),
        (8.6,  0.0, 0.20, 0.98, 0.92, pearl),
    ], sectors=24)
    sb.add_ellipsoid((0.0, 5.1, 1.58), 1.48, 1.55, 0.95, crimson, rings=16, sectors=22)
    parts["anti_body"] = sb.build(pre_smooth=True)

    # 1) Bone-Locked Gendo Nebuchadnezzar Glowing Scarlet Visor & Imperial Golden Crown (Head bone!)
    sb = SculptBuilder()
    sb.add_ellipsoid((0.0, 0.18, 0.72), 0.62, 0.16, 0.24, crimson, rings=10, sectors=16)
    sb.add_swept_tube([(0.0, 0.45, 0.42), (0.0, 1.85, 0.15), (0.0, 2.65, -0.20)], [(0.18, 0.28), (0.11, 0.18), (0.02, 0.05)], gold, sides=8)
    parts["anti_head_visor"] = sb.build(pre_smooth=True)

    # 2) Bone-Locked 6-Plume Luminous Cathedral Wings of Light (Spine2 back attachment!)
    sb = SculptBuilder()
    for side in (-1.0, 1.0):
        for wy, wz, span, col in ((0.8, -0.5, 8.8, pearl), (0.0, -0.7, 7.2, gold), (1.7, -0.6, 5.8, crimson)):
            wing = [
                (side * 0.7, wy, wz),
                (side * (span * 0.52), wy + 2.4, wz - 1.1),
                (side * span, wy + 4.4, wz - 2.2),
                (side * (span * 0.90), wy + 1.4, wz - 0.9),
            ]
            sb.add_swept_tube(wing, [(0.34, 0.56), (0.30, 0.48), (0.18, 0.30), (0.06, 0.12)], col, sides=10)
    parts["anti_wings"] = sb.build(pre_smooth=True)

    # 3) Intersecting Anti-Universe Golgotha Conceptual Rings (3 orthogonal spinning rings!)
    sb = SculptBuilder()
    for axis_mode, rad, col in ((0, 9.6, gold), (1, 11.0, crimson), (2, 7.8, pearl)):
        pts, rads = [], []
        for i in range(37):
            th = 2.0 * math.pi * i / 36.0
            c, s = math.cos(th) * rad, math.sin(th) * rad
            if axis_mode == 0:
                pts.append((c, s * 0.35, s))
            elif axis_mode == 1:
                pts.append((c, s, c * 0.35))
            else:
                pts.append((s * 0.4, c, s))
            rads.append((0.22, 0.22))
        sb.add_swept_tube(pts, rads, col, sides=8, cap_ends=False)
    parts["anti_rings"] = sb.build(pre_smooth=True)

    return parts
