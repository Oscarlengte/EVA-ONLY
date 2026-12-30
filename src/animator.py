"""Skinned FBX loader + 78-bone EVA-01 procedural kinematic animator (real running, jumping, aiming, slashing)."""

from __future__ import annotations

from dataclasses import dataclass
import math
from pathlib import Path
import numpy as np
import pygame

from src.engine3d import Mesh
from src.fbx_loader import parse_binary_fbx
from src.glb_loader import _upload_pygame_texture
from src.math3d import mat4_rotate_x, mat4_rotate_y, mat4_rotate_z, mat4_translate


@dataclass
class SkinnedRig:
    mesh: Mesh
    bone_names: list[str]
    parent_idx: list[int]
    bind_pos: np.ndarray          # (N_bones, 3) joint centers in normalized EVA model space
    name_to_idx: dict[str, int]   # short name (without 'bdef:') -> bone index
    mesh_eva08: Mesh | None = None

    def get_mesh(self, unit_id: str) -> Mesh:
        if unit_id in ("eva00", "eva02", "eva08") and self.mesh_eva08 is not None:
            return self.mesh_eva08
        return self.mesh


def load_skinned_eva01_fbx(
    fbx_path: Path | str,
    texture_path: Path | str,
    target_height: float = 11.4,
) -> SkinnedRig:
    """Load authentic 25.5K-tri EVA-01 FBX with full 78-bone hierarchy and per-vertex skin weights."""
    roots = parse_binary_fbx(fbx_path)
    objs = next((r for r in roots if r.name == "Objects"), None)
    conns = next((r for r in roots if r.name == "Connections"), None)
    if objs is None or conns is None:
        raise ValueError(f"Invalid FBX structure: {fbx_path}")

    id_to_node = {c.props[0]: c for c in objs.children if c.props}
    children_of: dict[int, list[int]] = {}
    parent_of: dict[int, list[int]] = {}
    for c in conns.children:
        if len(c.props) >= 3 and c.props[0] == "OO":
            ch, pa = c.props[1], c.props[2]
            children_of.setdefault(pa, []).append(ch)
            parent_of.setdefault(ch, []).append(pa)

    # 1. Collect all LimbNode bones and sort topologically (parent always before child!)
    limb_nodes = [
        m for m in objs.children_named("Model")
        if len(m.props) >= 3 and m.props[2] == "LimbNode"
    ]
    limb_id_set = {m.props[0] for m in limb_nodes}

    raw_parent: dict[int, int | None] = {}
    for m in limb_nodes:
        oid = m.props[0]
        p_limb = None
        for p in parent_of.get(oid, []):
            if p in limb_id_set and p != oid:
                p_limb = p
                break
        raw_parent[oid] = p_limb

    # Topological ordering (BFS from root bones)
    ordered_ids: list[int] = []
    visited: set[int] = set()
    queue = [oid for oid, p in raw_parent.items() if p is None]
    while queue:
        cur = queue.pop(0)
        if cur in visited:
            continue
        visited.add(cur)
        ordered_ids.append(cur)
        for ch in children_of.get(cur, []):
            if ch in limb_id_set and ch not in visited:
                queue.append(ch)
    for oid in limb_id_set:
        if oid not in visited:
            ordered_ids.append(oid)

    # Cap at 80 bones (matches shader uBones[80])
    ordered_ids = ordered_ids[:80]
    oid_to_bidx = {oid: i for i, oid in enumerate(ordered_ids)}

    bone_names: list[str] = []
    name_to_idx: dict[str, int] = {}
    parent_idx: list[int] = []
    for i, oid in enumerate(ordered_ids):
        full_nm = str(id_to_node[oid].props[1]).split("\x00")[0]
        short_nm = full_nm.split(":")[-1]
        bone_names.append(short_nm)
        name_to_idx[short_nm] = i
        p_oid = raw_parent.get(oid)
        parent_idx.append(oid_to_bidx[p_oid] if (p_oid in oid_to_bidx) else -1)

    hips_idx = name_to_idx.get("Hips", 0)

    # 2. Extract bind-pose world joint positions from Cluster TransformLink matrices
    raw_bind_pos = np.zeros((len(ordered_ids), 3), dtype=np.float64)
    has_bind_pos = np.zeros(len(ordered_ids), dtype=bool)

    # Map each Geometry ID -> per-vertex weight list from its Skin deformer's Clusters
    geo_skins: dict[int, list] = {}
    for sk in objs.children_named("Deformer"):
        if len(sk.props) >= 3 and sk.props[2] == "Skin":
            sid = sk.props[0]
            clusters = [
                id_to_node[cid] for cid in children_of.get(sid, [])
                if cid in id_to_node and id_to_node[cid].name == "Deformer"
            ]
            for pid in parent_of.get(sid, []):
                if pid in id_to_node and id_to_node[pid].name == "Geometry":
                    geo_skins[pid] = clusters

            for cl in clusters:
                b_refs = [
                    cid for cid in children_of.get(cl.props[0], [])
                    if cid in oid_to_bidx
                ]
                if not b_refs:
                    continue
                bidx = oid_to_bidx[b_refs[0]]
                tl = cl.child("TransformLink")
                if tl and not has_bind_pos[bidx]:
                    mat = np.asarray(tl.props[0], dtype=np.float64).reshape(4, 4).T
                    raw_bind_pos[bidx] = mat[:3, 3]
                    has_bind_pos[bidx] = True

    # Fill any leaf/end bones that had no cluster from their parent position
    for i in range(len(ordered_ids)):
        if not has_bind_pos[i]:
            p = parent_idx[i]
            raw_bind_pos[i] = raw_bind_pos[p] if p >= 0 else raw_bind_pos[hips_idx]

    # 3. Extract all Geometry meshes + per-vertex top-4 bone weights
    all_pos, all_nrm, all_uv, all_bids, all_bwts = [], [], [], [], []
    for geom in objs.children_named("Geometry"):
        if len(geom.props) >= 3 and geom.props[2] != "Mesh":
            continue
        gid = geom.props[0]
        v_node = geom.child("Vertices")
        i_node = geom.child("PolygonVertexIndex")
        if not v_node or not i_node:
            continue

        verts = np.asarray(v_node.props[0], dtype=np.float32).reshape(-1, 3)
        n_verts = len(verts)
        pvi = np.asarray(i_node.props[0], dtype=np.int32)

        # Build per-vertex bone influences (top-4 strongest weights)
        v_influences: list[list[tuple[float, int]]] = [[] for _ in range(n_verts)]
        for cl in geo_skins.get(gid, []):
            b_refs = [cid for cid in children_of.get(cl.props[0], []) if cid in oid_to_bidx]
            idx_n = cl.child("Indexes")
            wt_n = cl.child("Weights")
            if not b_refs or not idx_n or not wt_n or len(idx_n.props[0]) == 0:
                continue
            bidx = oid_to_bidx[b_refs[0]]
            c_idx = np.asarray(idx_n.props[0], dtype=np.int64)
            c_wts = np.asarray(wt_n.props[0], dtype=np.float64)
            for vi, w in zip(c_idx, c_wts):
                if 0 <= vi < n_verts and w > 1e-4:
                    v_influences[int(vi)].append((float(w), bidx))

        v_bids = np.zeros((n_verts, 4), dtype=np.int32)
        v_bwts = np.zeros((n_verts, 4), dtype=np.float32)
        for vi, infs in enumerate(v_influences):
            if not infs:
                v_bids[vi, 0] = hips_idx
                v_bwts[vi, 0] = 1.0
                continue
            infs.sort(key=lambda x: x[0], reverse=True)
            top4 = infs[:4]
            total = sum(w for w, _ in top4)
            for k, (w, bi) in enumerate(top4):
                v_bids[vi, k] = bi
                v_bwts[vi, k] = float(w / total)

        # UVs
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

        # Triangulate polygons
        tri_v, tri_pv = [], []
        poly_v, poly_pv = [], []
        for pv_i, raw_idx in enumerate(pvi):
            end = raw_idx < 0
            vi = (~raw_idx) if end else int(raw_idx)
            poly_v.append(vi)
            poly_pv.append(pv_i)
            if end:
                if len(poly_v) >= 3:
                    for k in range(1, len(poly_v) - 1):
                        tri_v.extend([poly_v[0], poly_v[k], poly_v[k + 1]])
                        tri_pv.extend([poly_pv[0], poly_pv[k], poly_pv[k + 1]])
                poly_v.clear()
                poly_pv.clear()

        if not tri_v:
            continue

        tv = np.array(tri_v, dtype=np.int64)
        tpv = np.array(tri_pv, dtype=np.int64)
        p_tri = verts[tv]

        # Smooth vertex normals across faces
        tris = p_tri.reshape(-1, 3, 3)
        fn = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
        acc = np.zeros_like(verts, dtype=np.float32)
        np.add.at(acc, tv.reshape(-1, 3)[:, 0], fn)
        np.add.at(acc, tv.reshape(-1, 3)[:, 1], fn)
        np.add.at(acc, tv.reshape(-1, 3)[:, 2], fn)
        al = np.linalg.norm(acc, axis=1, keepdims=True)
        acc = np.where(al > 1e-7, acc / np.maximum(al, 1e-7), np.array([0.0, 1.0, 0.0], dtype=np.float32))
        n_tri = acc[tv]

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
        all_bids.append(v_bids[tv])
        all_bwts.append(v_bwts[tv])

    pos = np.vstack(all_pos).astype(np.float32)
    nrm = np.vstack(all_nrm).astype(np.float32)
    uv = np.vstack(all_uv).astype(np.float32)
    bids = np.vstack(all_bids).astype(np.int32)
    bwts = np.vstack(all_bwts).astype(np.float32)

    # Normalize vertices AND bind joint positions using the EXACT same offset & scale
    pmin, pmax = pos.min(axis=0), pos.max(axis=0)
    cx = float((pmin[0] + pmax[0]) * 0.5)
    cz = float((pmin[2] + pmax[2]) * 0.5)
    my = float(pmin[1])
    scale = float(target_height / max(float(pmax[1] - pmin[1]), 1e-4))

    offset = np.array([cx, my, cz], dtype=np.float32)
    pos = (pos - offset) * scale
    norm_bind_pos = ((raw_bind_pos.astype(np.float32) - offset) * scale).astype(np.float32)

    tex_id = None
    if Path(texture_path).exists():
        surf = pygame.image.load(str(texture_path)).convert_alpha()
        tex_id = _upload_pygame_texture(surf)

    col = np.ones((len(pos), 3), dtype=np.float32)
    mesh = Mesh(pos, nrm, col, uvs=uv, texture_id=tex_id, pre_smooth=True, bone_ids=bids, bone_weights=bwts)

    # Build dedicated sleek EVA-08 base mesh (strips Geom 1 EVA-01 boxy shoulder towers AND EVA-01 unicorn-horned Head!)
    # Sculpted 3D EVA-08 8-Eyed Rounded Helmet + Curved WILLE Shoulders + V-Wing Thruster Pack mount cleanly onto Head & Spine2!
    mesh_eva08 = None
    if len(all_pos) >= 1:
        p0 = (all_pos[0].astype(np.float32) - offset) * scale
        n0 = all_nrm[0].astype(np.float32)
        u0 = all_uv[0].astype(np.float32)
        b0 = all_bids[0].astype(np.int32)
        w0 = all_bwts[0].astype(np.float32)
        n_tris0 = len(p0) // 3
        p0_t = p0.reshape(n_tris0, 3, 3)
        b0_t = b0.reshape(n_tris0, 3, 4)
        head_ids = {name_to_idx.get("Head", -99), name_to_idx.get("HeadTop_End", -99), name_to_idx.get("HeadTop_End_end", -99)}
        is_head_bone = np.isin(b0_t[:, :, 0], list(head_ids)).any(axis=1)
        tri_max_y = p0_t[:, :, 1].max(axis=1)
        tri_ctr_x = np.abs(p0_t[:, :, 0].mean(axis=1))
        # Drop EVA-01's unicorn-horned head & face while keeping the neck cylinder clean below y=9.58!
        drop_head = (is_head_bone & (tri_max_y > 9.56)) | ((tri_max_y > 9.72) & (tri_ctr_x < 0.78))
        keep_idx = np.repeat(~drop_head, 3)
        if np.any(keep_idx):
            kp, kn, ku, kb, kw = p0[keep_idx], n0[keep_idx], u0[keep_idx], b0[keep_idx], w0[keep_idx]
            kc = np.ones((len(kp), 3), dtype=np.float32)
            mesh_eva08 = Mesh(kp, kn, kc, uvs=ku, texture_id=tex_id, pre_smooth=True, bone_ids=kb, bone_weights=kw)

    return SkinnedRig(
        mesh=mesh,
        bone_names=bone_names,
        parent_idx=parent_idx,
        bind_pos=norm_bind_pos,
        name_to_idx=name_to_idx,
        mesh_eva08=mesh_eva08,
    )


class EvaAnimator:
    """Computes smooth 78-bone GPU skinning matrices for realistic EVA-01 running, jumping, guarding & slashing."""

    def __init__(self, rig: SkinnedRig) -> None:
        self.rig = rig
        self.n_bones = len(rig.bone_names)
        self.cur_angles: dict[str, np.ndarray] = {
            nm: np.zeros(3, dtype=np.float32) for nm in rig.bone_names
        }
        self.cur_hips_offset = np.zeros(3, dtype=np.float32)
        self.skin_mats = np.repeat(np.identity(4, dtype=np.float32)[None, :, :], 80, axis=0)
        self.world_poses = np.repeat(np.identity(4, dtype=np.float32)[None, :, :], self.n_bones, axis=0)
        self._compute_matrices()

    def update(
        self,
        dt: float,
        elapsed: float,
        horiz_speed: float,
        stride_phase: float,
        on_ground: bool,
        dash_timer: float,
        at_active: bool,
        knife_swing_timer: float,
        weapon_mode: str,
        rifle_recoil: float,
        berserk: bool,
        spear_throw_timer: float = 0.0,
        sniper_mode: bool = False,
        special_pose: str = "",
        special_param: float = 0.0,
    ) -> None:
        """Compute target humanoid skeletal pose and smoothly blend every joint."""
        tgt: dict[str, tuple[float, float, float]] = {}
        hips_off = np.zeros(3, dtype=np.float32)

        # 0. SPECIAL CINEMATIC CHOREOGRAPHY POSES (Sahaquiel Catch, Skid Brake, Tear A.T. Field, Sky Pierce!)
        if special_pose == "skid_brake":
            # Dramatic supersonic highway power-slide brake!
            hips_off[1] = -1.15
            tgt["Hips"] = (-0.24, 0.35, 0.06)
            tgt["LeftUpLeg"] = (-1.18, 0.12, 0.18)
            tgt["LeftLeg"] = (1.12, 0.0, 0.0)
            tgt["LeftFoot"] = (-0.38, 0.0, 0.0)
            tgt["RightUpLeg"] = (0.48, -0.15, -0.22)
            tgt["RightLeg"] = (0.78, 0.0, 0.0)
            tgt["RightFoot"] = (0.28, 0.0, 0.0)
            tgt["Spine"] = (-0.28, -0.25, 0.0)
            tgt["Spine1"] = (-0.22, -0.20, 0.0)
            tgt["Head"] = (0.22, 0.0, 0.0)
            tgt["LeftArm"] = (-0.85, 0.45, 0.72)
            tgt["LeftForeArm"] = (-0.42, 0.0, 0.0)
            tgt["RightArm"] = (-0.75, -0.45, -0.78)
            tgt["RightForeArm"] = (-0.48, 0.0, 0.0)
        elif special_pose == "sky_catch":
            # Iconic Rebuild 2.0 Barehanded Sahaquiel Sky-Catch Brace!
            # special_param: 0..1 surge/push pulse when player mashes SPACE/Click!
            tremble = math.sin(elapsed * 38.0) * 0.055
            surge = max(0.0, min(1.0, special_param))
            crouch = 1.0 - surge * 0.48
            hips_off[1] = -1.45 * crouch + surge * 0.38
            tgt["Hips"] = (0.10, tremble * 0.4, tremble * 0.5)
            # Wide deeply bent power-stance legs gripping the asphalt!
            tgt["LeftUpLeg"] = (-0.98 * crouch - 0.18, 0.22, 0.28)
            tgt["LeftLeg"] = (1.52 * crouch + 0.22, 0.0, 0.0)
            tgt["LeftFoot"] = (-0.52 * crouch, 0.0, 0.0)
            tgt["RightUpLeg"] = (-0.98 * crouch - 0.18, -0.22, -0.28)
            tgt["RightLeg"] = (1.52 * crouch + 0.22, 0.0, 0.0)
            tgt["RightFoot"] = (-0.52 * crouch, 0.0, 0.0)
            # Spine & head arched back straining UPWARD against 10,000 tons!
            tgt["Spine"] = (-0.24 - surge * 0.10, 0.0, tremble)
            tgt["Spine1"] = (-0.26 - surge * 0.10, 0.0, -tremble)
            tgt["Neck"] = (-0.32, 0.0, 0.0)
            tgt["Head"] = (-0.38, 0.0, 0.0)
            # BOTH arms thrust HIGH OVERHEAD bracing straight UP into the sky A.T. Field!
            arm_up = -2.62 - surge * 0.32 + tremble
            elbow = -0.58 * (1.0 - surge * 0.72)
            tgt["LeftArm"] = (arm_up, 0.24, 0.34 - surge * 0.12)
            tgt["LeftForeArm"] = (elbow, 0.0, 0.0)
            tgt["RightArm"] = (arm_up, -0.24, -0.34 + surge * 0.12)
            tgt["RightForeArm"] = (elbow, 0.0, 0.0)
        elif special_pose == "tear_at":
            # EVA-00 / EVA-02 violently ripping Sahaquiel's A.T. Field wide open!
            p = max(0.0, min(1.0, special_param))
            hips_off[1] = -0.85
            tgt["LeftUpLeg"] = (-0.75, 0.20, 0.24)
            tgt["LeftLeg"] = (1.15, 0.0, 0.0)
            tgt["RightUpLeg"] = (-0.75, -0.20, -0.24)
            tgt["RightLeg"] = (1.15, 0.0, 0.0)
            tgt["Spine"] = (-0.22 - p * 0.18, 0.0, 0.0)
            tgt["Spine1"] = (-0.24 - p * 0.18, 0.0, 0.0)
            tgt["Head"] = (-0.42, 0.0, 0.0)
            tgt["LeftArm"] = (-2.25 + p * 0.45, 0.45 + p * 0.55, 0.65 + p * 0.65)
            tgt["LeftForeArm"] = (-0.20, 0.0, 0.0)
            tgt["RightArm"] = (-2.25 + p * 0.45, -0.45 - p * 0.55, -0.65 - p * 0.65)
            tgt["RightForeArm"] = (-0.20, 0.0, 0.0)
        elif special_pose == "sky_pierce":
            # EVA-01 skyward rocket plunge thrusting blazing Progressive Knife straight UP into Sahaquiel's S2 Core!
            tgt["Hips"] = (-0.18, 0.24, 0.0)
            tgt["LeftUpLeg"] = (0.35, 0.0, 0.10)
            tgt["LeftLeg"] = (0.55, 0.0, 0.0)
            tgt["RightUpLeg"] = (-0.55, 0.0, -0.10)
            tgt["RightLeg"] = (1.15, 0.0, 0.0)
            tgt["Spine"] = (-0.18, -0.28, 0.0)
            tgt["Spine1"] = (-0.18, -0.24, 0.0)
            tgt["Head"] = (-0.48, 0.18, 0.0)
            tgt["RightArm"] = (-3.02, -0.10, -0.08)
            tgt["RightForeArm"] = (-0.08, 0.0, 0.0)
            tgt["LeftArm"] = (0.55, 0.15, 0.42)
            tgt["LeftForeArm"] = (-0.45, 0.0, 0.0)
        elif special_pose == "eva13_levitate":
            # Iconic Rebuild 3.0 Awakened EVA-13 Fourth Impact Divine Levitation!
            # special_param: 0=regal hover, 1=attacking/spear thrust
            atk = max(0.0, min(1.0, special_param))
            sw = math.sin(elapsed * 2.2) * 0.06
            hips_off[1] = 0.25 + math.sin(elapsed * 2.0) * 0.22
            tgt["Hips"] = (-0.12 + atk * 0.18, sw, 0.0)
            # Regal suspended legs angled gently downward
            tgt["LeftUpLeg"] = (0.18, 0.10, 0.12)
            tgt["LeftLeg"] = (0.28, 0.0, 0.0)
            tgt["LeftFoot"] = (0.42, 0.0, 0.0)
            tgt["RightUpLeg"] = (-0.14, -0.08, -0.12)
            tgt["RightLeg"] = (0.48, 0.0, 0.0)
            tgt["RightFoot"] = (0.48, 0.0, 0.0)
            # Chest arched serenely back; upper arms spread wide wielding Longinus & Cassius!
            tgt["Spine"] = (-0.14 + atk * 0.22, 0.0, 0.0)
            tgt["Spine1"] = (-0.16 + atk * 0.24, 0.0, 0.0)
            tgt["Head"] = (0.16 - atk * 0.12, sw * 1.4, 0.0)
            tgt["LeftArm"] = (-0.55 - atk * 0.95, 0.35, 1.05 - atk * 0.65)
            tgt["LeftForeArm"] = (-0.28, 0.0, 0.0)
            tgt["RightArm"] = (-0.55 - atk * 0.95, -0.35, -1.05 + atk * 0.65)
            tgt["RightForeArm"] = (-0.28, 0.0, 0.0)
        elif special_pose == "anti_duel":
            # Iconic 3.0+1.0 Anti-Universe Gendo Imaginary EVA-13 Martial Spear Duel!
            # special_param: 0=combat poise, 1=blink-clash thrust!
            atk = max(0.0, min(1.0, special_param))
            s = math.sin(elapsed * 3.8)
            hips_off[1] = -0.22 + (0.35 if atk > 0.5 else 0.0)
            tgt["Hips"] = (0.12 + atk * 0.24, -0.32 + atk * 0.72, 0.0)
            tgt["LeftUpLeg"] = (-0.55 - atk * 0.45, 0.15, 0.16)
            tgt["LeftLeg"] = (0.85, 0.0, 0.0)
            tgt["RightUpLeg"] = (0.35 + atk * 0.30, -0.15, -0.16)
            tgt["RightLeg"] = (0.55, 0.0, 0.0)
            tgt["Spine"] = (0.14 + atk * 0.20, -0.25 + atk * 0.65, 0.0)
            tgt["Spine1"] = (0.12 + atk * 0.20, -0.22 + atk * 0.55, 0.0)
            tgt["Head"] = (-0.18, 0.28 - atk * 0.35, 0.0)
            # Dynamic spear-fighting arms: right spear thrust forward, left spear poised in sweeping guard!
            tgt["RightArm"] = (-1.15 - atk * 0.55, -0.12 + atk * 0.35, -0.35 + atk * 0.25)
            tgt["RightForeArm"] = (-0.35 + atk * 0.25, 0.0, 0.0)
            tgt["LeftArm"] = (-0.85 + s * 0.18 - atk * 0.45, 0.35, 0.55 - atk * 0.30)
            tgt["LeftForeArm"] = (-0.55, 0.0, 0.0)
        elif special_pose == "bardiel_feral":
            # Corrupted Black EVA-03 (9th Angel Bardiel): Savage hunched beast stride & eerie tilted head!
            # special_param: 0..1 attack/whip lunge intensity
            atk = max(0.0, min(1.0, special_param))
            s = math.sin(stride_phase)
            c = math.cos(stride_phase)
            run_w = min(1.0, horiz_speed / 16.0)
            hips_off[1] = -0.58 + abs(c) * 0.36 * run_w
            tgt["Hips"] = (0.30 + atk * 0.16, -s * 0.18 * run_w, -s * 0.08 * run_w)
            tgt["LeftUpLeg"] = ((-s * 0.85 - 0.25) * run_w - 0.32, 0.08, 0.12)
            tgt["LeftLeg"] = ((max(0.0, -c) * 1.15 + 0.52), 0.0, 0.0)
            tgt["RightUpLeg"] = ((s * 0.85 - 0.25) * run_w - 0.22, -0.08, -0.12)
            tgt["RightLeg"] = ((max(0.0, c) * 1.15 + 0.52), 0.0, 0.0)
            tgt["Spine"] = (0.34 + atk * 0.18, s * 0.16, 0.0)
            tgt["Spine1"] = (0.30 + atk * 0.18, s * 0.14, 0.0)
            # Uncanny crooked corrupted EVA-03 head tilt!
            tgt["Head"] = (-0.42, 0.0, 0.32 * math.sin(elapsed * 2.4))
            tgt["LeftArm"] = (-1.15 - atk * 0.65, 0.25, 0.45 - atk * 0.25)
            tgt["LeftForeArm"] = (-0.55 + atk * 0.40, 0.0, 0.0)
            tgt["RightArm"] = (-1.15 - atk * 0.65, -0.25, -0.45 + atk * 0.25)
            tgt["RightForeArm"] = (-0.55 + atk * 0.40, 0.0, 0.0)
        elif special_pose == "eva02_beast":
            # ICONIC EVANGELION 2.0 EVA-02 THE BEAST (CODE: 777) — Feral crouched quadrupedal-predator stance & wild claw maul!
            # special_param: 0..1 melee claw-slash progress!
            atk = max(0.0, min(1.0, special_param))
            run_w = min(1.0, horiz_speed / 22.0) if on_ground else 0.0
            s = math.sin(stride_phase)
            c = math.cos(stride_phase)
            snarl = math.sin(elapsed * 18.0) * 0.04
            # Deep animal crouch when prowling, explosive bounding panther gallop when sprinting!
            hips_off[1] = (-1.42 + abs(c) * 0.72 * run_w) if on_ground else -0.65
            tgt["Hips"] = (0.48 + run_w * 0.14, -s * 0.18 * run_w, snarl)
            # Spring-loaded deeply bent hind beast legs!
            if not on_ground:
                tgt["LeftUpLeg"] = (-1.35, 0.14, 0.20)
                tgt["LeftLeg"] = (1.85, 0.0, 0.0)
                tgt["RightUpLeg"] = (-0.95, -0.14, -0.20)
                tgt["RightLeg"] = (1.55, 0.0, 0.0)
            elif run_w > 0.12:
                tgt["LeftUpLeg"] = (-s * 1.05 - 0.72, 0.12, 0.18)
                tgt["LeftLeg"] = (max(0.0, -c) * 1.15 + 1.08, 0.0, 0.0)
                tgt["LeftFoot"] = (-0.42, 0.0, 0.0)
                tgt["RightUpLeg"] = (s * 1.05 - 0.72, -0.12, -0.18)
                tgt["RightLeg"] = (max(0.0, c) * 1.15 + 1.08, 0.0, 0.0)
                tgt["RightFoot"] = (-0.42, 0.0, 0.0)
            else:
                tgt["LeftUpLeg"] = (-1.12, 0.22, 0.28)
                tgt["LeftLeg"] = (1.72, 0.0, 0.0)
                tgt["LeftFoot"] = (-0.58, 0.0, 0.0)
                tgt["RightUpLeg"] = (-0.92, -0.22, -0.28)
                tgt["RightLeg"] = (1.58, 0.0, 0.0)
                tgt["RightFoot"] = (-0.58, 0.0, 0.0)
            # Hunched predatory spine pushing dorsal green control rods high into the silhouette, head craned UP roaring!
            twist = (-0.55 + atk * 1.25) if atk > 0.01 else (s * 0.16 * run_w)
            tgt["Spine"] = (0.44, twist * 0.45, snarl)
            tgt["Spine1"] = (0.42, twist * 0.45, -snarl)
            tgt["Neck"] = (-0.54, 0.0, 0.0)
            tgt["Head"] = (-0.46, -twist * 0.35, snarl * 2.0)
            if atk > 0.01:
                # Savage twin-claw X-maul swipe!
                tgt["RightArm"] = (-1.65 + atk * 0.95, -0.55 + atk * 1.45, -0.68)
                tgt["RightForeArm"] = (-0.32, 0.0, 0.0)
                tgt["LeftArm"] = (-1.55 + atk * 0.75, 0.55 - atk * 1.25, 0.68)
                tgt["LeftForeArm"] = (-0.38, 0.0, 0.0)
            else:
                # Feral prowling clawed forearms hung forward & wide like a tiger ready to pounce!
                tgt["LeftArm"] = (-1.28 + s * 0.65 * run_w, 0.28, 0.46)
                tgt["LeftForeArm"] = (-0.62, 0.0, 0.0)
                tgt["RightArm"] = (-1.28 - s * 0.65 * run_w, -0.28, -0.46)
                tgt["RightForeArm"] = (-0.62, 0.0, 0.0)
        elif special_pose == "eva08_gun_kata":
            # EVA-08 WILLE Acrobatic Dual-Gatling Gun-Kata & 360° Spin Barrage!
            spin = max(0.0, min(1.0, special_param))
            s = math.sin(stride_phase)
            run_w = min(1.0, horiz_speed / 24.0) if on_ground else 0.0
            hips_off[1] = -0.28 + (0.45 if spin > 0.05 else 0.0)
            tgt["Hips"] = (0.10, spin * 6.283 if spin > 0.05 else -s * 0.14 * run_w, 0.0)
            tgt["LeftUpLeg"] = (-s * 0.78 * run_w - 0.18, 0.08, 0.08)
            tgt["LeftLeg"] = (0.42 + run_w * 0.55, 0.0, 0.0)
            tgt["RightUpLeg"] = (s * 0.78 * run_w - 0.14, -0.08, -0.08)
            tgt["RightLeg"] = (0.38 + run_w * 0.55, 0.0, 0.0)
            tgt["Spine"] = (0.12, 0.0, 0.0)
            tgt["Spine1"] = (0.10, 0.0, 0.0)
            tgt["Head"] = (-0.14, 0.0, 0.0)
            # BOTH arms aimed forward/outward firing twin sakura-pink rotary gatlings!
            spread = 0.75 if spin > 0.05 else 0.08
            tgt["RightArm"] = (-1.34 - rifle_recoil * 0.22, -spread, -0.18 - spread * 0.8)
            tgt["RightForeArm"] = (-0.18, 0.0, 0.0)
            tgt["LeftArm"] = (-1.34 - rifle_recoil * 0.22, spread, 0.18 + spread * 0.8)
            tgt["LeftForeArm"] = (-0.18, 0.0, 0.0)
        elif special_pose == "eva00_aegis":
            # EVA-00 Operation Yashima Braced ESV Alloy Shield Wall + Cinematic Right-Hand N2 Bomb Throw!
            # special_param == 0.0: normal shield-wall combat brace; > 0.0: 1.10s Awakening N2 Overhand Hurl!
            p_aw = max(0.0, min(1.0, special_param))
            s = math.sin(stride_phase)
            run_w = min(1.0, horiz_speed / 20.0) if on_ground else 0.0
            hips_off[1] = -0.45
            if p_aw > 0.001:
                if p_aw < 0.48:
                    # Wind-up: left shield braced firmly forward, right arm cocked back holding N2 Depth Charge!
                    u = p_aw / 0.48
                    tgt["Hips"] = (0.12, -0.42 * u - 0.15, 0.0)
                    tgt["LeftUpLeg"] = (-0.58, 0.16, 0.18)
                    tgt["LeftLeg"] = (0.86, 0.0, 0.0)
                    tgt["RightUpLeg"] = (0.34, -0.14, -0.16)
                    tgt["RightLeg"] = (0.56, 0.0, 0.0)
                    tgt["Spine"] = (0.12, -0.35 * u + 0.10, 0.0)
                    tgt["Spine1"] = (0.10, -0.32 * u + 0.08, 0.0)
                    tgt["Head"] = (-0.14, 0.25 * u, 0.0)
                    tgt["LeftArm"] = (-1.38, 0.40, 0.12)
                    tgt["LeftForeArm"] = (-0.42, 0.35, 0.0)
                    tgt["RightArm"] = (-1.75 * u - 0.35, -0.58 * u, -0.42 * u)
                    tgt["RightForeArm"] = (-0.75 * u - 0.20, 0.0, 0.0)
                elif p_aw < 0.76:
                    # Explosive forward overhand hurl launching the N2 Bomb cleanly forward from RightHand!
                    u = (p_aw - 0.48) / 0.28
                    tgt["Hips"] = (0.16, -0.57 + 0.85 * u, 0.0)
                    tgt["LeftUpLeg"] = (-0.64, 0.16, 0.18)
                    tgt["LeftLeg"] = (0.92, 0.0, 0.0)
                    tgt["RightUpLeg"] = (0.42, -0.14, -0.16)
                    tgt["RightLeg"] = (0.62, 0.0, 0.0)
                    tgt["Spine"] = (0.20, -0.25 + 0.65 * u, 0.0)
                    tgt["Spine1"] = (0.18, -0.24 + 0.58 * u, 0.0)
                    tgt["Head"] = (-0.18, 0.25 - 0.42 * u, 0.0)
                    tgt["LeftArm"] = (-1.38, 0.42, 0.14)
                    tgt["LeftForeArm"] = (-0.42, 0.35, 0.0)
                    tgt["RightArm"] = (-2.10 + 1.05 * u, -0.58 + 0.72 * u, -0.42 + 0.32 * u)
                    tgt["RightForeArm"] = (-0.95 + 0.80 * u, 0.0, 0.0)
                else:
                    # Heroic shield-wall follow-through as the N2 bomb rockets straight toward the Angel!
                    tgt["Hips"] = (0.12, 0.28, 0.0)
                    tgt["LeftUpLeg"] = (-0.58, 0.16, 0.18)
                    tgt["LeftLeg"] = (0.86, 0.0, 0.0)
                    tgt["RightUpLeg"] = (0.34, -0.14, -0.16)
                    tgt["RightLeg"] = (0.56, 0.0, 0.0)
                    tgt["Spine"] = (0.16, 0.36, 0.0)
                    tgt["Spine1"] = (0.14, 0.30, 0.0)
                    tgt["Head"] = (-0.16, -0.22, 0.0)
                    tgt["LeftArm"] = (-1.38, 0.42, 0.12)
                    tgt["LeftForeArm"] = (-0.42, 0.35, 0.0)
                    tgt["RightArm"] = (-1.05, 0.14, -0.10)
                    tgt["RightForeArm"] = (-0.15, 0.0, 0.0)
            else:
                tgt["Hips"] = (0.10, -0.35, 0.0)
                tgt["LeftUpLeg"] = (-0.52 - s * 0.55 * run_w, 0.14, 0.16)
                tgt["LeftLeg"] = (0.78, 0.0, 0.0)
                tgt["RightUpLeg"] = (0.28 + s * 0.55 * run_w, -0.14, -0.16)
                tgt["RightLeg"] = (0.52, 0.0, 0.0)
                tgt["Spine"] = (0.14, 0.25, 0.0)
                tgt["Spine1"] = (0.12, 0.20, 0.0)
                tgt["Head"] = (-0.16, -0.18, 0.0)
                # Left arm braced firmly forward holding giant 3D ESV Shield; right arm aiming over top!
                tgt["LeftArm"] = (-1.38, 0.42, 0.12)
                tgt["LeftForeArm"] = (-0.42, 0.35, 0.0)
                tgt["RightArm"] = (-1.22 - rifle_recoil * 0.22, -0.05, -0.10)
                tgt["RightForeArm"] = (-0.25, 0.0, 0.0)
        elif special_pose == "exec_tear_at":
            # AUTHENTIC EVANGELION HORIZONTAL BAREHANDED A.T. FIELD RIP!
            # p=0: both hands wedged together dead-center at chest height -> p=1: violently prying HORIZONTALLY wide apart!
            p = max(0.0, min(1.0, special_param))
            tremble = math.sin(elapsed * 42.0) * 0.045
            hips_off[1] = -0.68 - (1.0 - p) * 0.22
            tgt["Hips"] = (0.14 - p * 0.12, 0.0, tremble)
            # Athletic staggered warrior lunge stance planted firmly for horizontal ripping leverage
            tgt["LeftUpLeg"] = (-0.78, 0.14, 0.18)
            tgt["LeftLeg"] = (1.12, 0.0, 0.0)
            tgt["LeftFoot"] = (-0.32, 0.0, 0.0)
            tgt["RightUpLeg"] = (0.42, -0.14, -0.18)
            tgt["RightLeg"] = (0.68, 0.0, 0.0)
            tgt["RightFoot"] = (0.18, 0.0, 0.0)
            # Lean forward gripping the seam -> arch powerfully back as barrier rips wide open!
            tgt["Spine"] = (0.24 - p * 0.38, 0.0, tremble)
            tgt["Spine1"] = (0.20 - p * 0.36, 0.0, -tremble)
            tgt["Neck"] = (-0.18 + p * 0.12, 0.0, 0.0)
            tgt["Head"] = (-0.16 + p * 0.08, 0.0, 0.0)
            # Chest-height horizontal pry: hands pressed together in front (-0.36/+0.36) -> violently splayed sideways (+1.02/-1.02)!
            arm_ry = -0.36 + p * 1.38
            arm_rz = -0.24 + p * 0.92
            elbow = -0.62 * (1.0 - p * 0.72)
            tgt["LeftArm"] = (-1.42 + p * 0.10, -arm_ry, arm_rz)
            tgt["LeftForeArm"] = (elbow, 0.0, 0.0)
            tgt["RightArm"] = (-1.42 + p * 0.10, arm_ry, -arm_rz)
            tgt["RightForeArm"] = (elbow, 0.0, 0.0)
        elif special_pose == "exec_core_stab":
            # AUTHENTIC 3-BEAT HORIZONTAL CORE IMPALE: Coil Back -> Dead-Straight Horizontal Knife Plunge -> Rip-Out Slash!
            p = max(0.0, min(1.0, special_param))
            if p < 0.28:
                u = p / 0.28
                hips_off[1] = -0.62
                tgt["Hips"] = (0.20, -0.45 * u, 0.0)
                tgt["LeftUpLeg"] = (-0.75, 0.12, 0.14)
                tgt["LeftLeg"] = (1.10, 0.0, 0.0)
                tgt["RightUpLeg"] = (0.45, -0.12, -0.14)
                tgt["RightLeg"] = (0.72, 0.0, 0.0)
                tgt["Spine"] = (0.22, -0.58 * u, 0.0)
                tgt["Spine1"] = (0.18, -0.48 * u, 0.0)
                tgt["Head"] = (-0.22, 0.65 * u, 0.0)
                # Right arm draws blazing knife back horizontally beside hip!
                tgt["RightArm"] = (-0.75, -0.82 * u, -0.45)
                tgt["RightForeArm"] = (-0.85, 0.0, 0.0)
                tgt["LeftArm"] = (-1.18, 0.45, 0.25)
                tgt["LeftForeArm"] = (-0.38, 0.0, 0.0)
            elif p < 0.58:
                u = (p - 0.28) / 0.30
                hips_off[1] = -0.42
                tgt["Hips"] = (0.26, -0.45 + 0.92 * u, 0.0)
                tgt["LeftUpLeg"] = (-0.95, 0.10, 0.12)
                tgt["LeftLeg"] = (1.22, 0.0, 0.0)
                tgt["RightUpLeg"] = (0.62, -0.10, -0.12)
                tgt["RightLeg"] = (0.52, 0.0, 0.0)
                tgt["Spine"] = (0.24, -0.58 + 1.18 * u, 0.0)
                tgt["Spine1"] = (0.20, -0.48 + 1.02 * u, 0.0)
                tgt["Head"] = (-0.24, 0.65 - 1.05 * u, 0.0)
                # DEAD-STRAIGHT HORIZONTAL CHEST-LEVEL THRUST DIRECTLY INTO THE S2 CORE!
                tgt["RightArm"] = (-1.52, -0.82 + 1.06 * u, -0.14)
                tgt["RightForeArm"] = (-0.85 * (1.0 - u) - 0.04, 0.0, 0.0)
                tgt["LeftArm"] = (0.42 * u - 0.40, 0.15, 0.45)
                tgt["LeftForeArm"] = (-0.45, 0.0, 0.0)
            else:
                u = (p - 0.58) / 0.42
                hips_off[1] = -0.32
                tgt["Hips"] = (0.12, 0.47 + 0.28 * u, 0.0)
                tgt["LeftUpLeg"] = (-0.72, 0.12, 0.15)
                tgt["LeftLeg"] = (0.98, 0.0, 0.0)
                tgt["RightUpLeg"] = (0.48, -0.12, -0.15)
                tgt["RightLeg"] = (0.62, 0.0, 0.0)
                tgt["Spine"] = (0.10, 0.60 + 0.35 * u, 0.0)
                tgt["Spine1"] = (0.08, 0.54 + 0.28 * u, 0.0)
                tgt["Head"] = (-0.16, -0.40, 0.0)
                # Explosive horizontal rip-out follow-through tearing across the core!
                tgt["RightArm"] = (-1.42, 0.24 + 0.92 * u, -0.42 - 0.35 * u)
                tgt["RightForeArm"] = (-0.12, 0.0, 0.0)
                tgt["LeftArm"] = (0.55, 0.0, 0.52)
                tgt["LeftForeArm"] = (-0.52, 0.0, 0.0)
        elif special_pose == "exec_beast_maul":
            # BEAST EVA-02 EXECUTION CLIMAX: Panther Coil -> Horizontal Twin-Claw Impale -> Colossal X-Rend!
            p = max(0.0, min(1.0, special_param))
            if p < 0.34:
                u = p / 0.34
                hips_off[1] = -1.35 + u * 0.55
                tgt["Hips"] = (0.52 - u * 0.24, 0.0, 0.0)
                tgt["LeftUpLeg"] = (-1.15 + u * 0.40, 0.18, 0.22)
                tgt["LeftLeg"] = (1.68 - u * 0.55, 0.0, 0.0)
                tgt["RightUpLeg"] = (-0.95 + u * 0.70, -0.18, -0.22)
                tgt["RightLeg"] = (1.55 - u * 0.80, 0.0, 0.0)
                tgt["Spine"] = (0.44 - u * 0.18, 0.0, 0.0)
                tgt["Spine1"] = (0.40 - u * 0.18, 0.0, 0.0)
                tgt["Head"] = (-0.42, 0.0, 0.0)
                # Both razor claws driven straight forward at chest height into S2 Core!
                tgt["LeftArm"] = (-1.48, -0.28, 0.22)
                tgt["LeftForeArm"] = (-0.16, 0.0, 0.0)
                tgt["RightArm"] = (-1.48, 0.28, -0.22)
                tgt["RightForeArm"] = (-0.16, 0.0, 0.0)
            else:
                u = (p - 0.34) / 0.66
                hips_off[1] = -0.75
                tgt["Hips"] = (0.24, 0.0, 0.0)
                tgt["LeftUpLeg"] = (-0.75, 0.20, 0.24)
                tgt["LeftLeg"] = (1.12, 0.0, 0.0)
                tgt["RightUpLeg"] = (0.35, -0.20, -0.24)
                tgt["RightLeg"] = (0.78, 0.0, 0.0)
                tgt["Spine"] = (0.22 - u * 0.36, 0.0, 0.0)
                tgt["Spine1"] = (0.20 - u * 0.34, 0.0, 0.0)
                tgt["Head"] = (-0.38 - u * 0.25, 0.0, 0.0)
                # Violent twin-claw outward X-REND!
                tgt["LeftArm"] = (-1.36 + u * 0.22, -0.28 + u * 1.42, 0.22 + u * 0.88)
                tgt["LeftForeArm"] = (-0.18, 0.0, 0.0)
                tgt["RightArm"] = (-1.36 + u * 0.22, 0.28 - u * 1.42, -0.22 - u * 0.88)
                tgt["RightForeArm"] = (-0.18, 0.0, 0.0)
        elif special_pose == "eva01_awaken":
            # ICONIC EVANGELION 2.0 400% PSEUDO-EVOLUTION AWAKENING CUTSCENE!
            # p=0..0.42: clutching trembling head hunched in agony -> p=0.42..1.0: explosive skyward God Roar as Halo blooms!
            p = max(0.0, min(1.0, special_param))
            tremble = math.sin(elapsed * 48.0) * 0.055 * (1.0 - p * 0.5)
            if p < 0.42:
                u = p / 0.42
                hips_off[1] = -0.82 * u
                tgt["Hips"] = (0.26 * u, 0.0, tremble)
                tgt["LeftUpLeg"] = (-0.72 * u, 0.16, 0.20)
                tgt["LeftLeg"] = (1.18 * u, 0.0, 0.0)
                tgt["RightUpLeg"] = (-0.68 * u, -0.16, -0.20)
                tgt["RightLeg"] = (1.12 * u, 0.0, 0.0)
                tgt["Spine"] = (0.38 * u, 0.0, tremble)
                tgt["Spine1"] = (0.36 * u, 0.0, -tremble)
                tgt["Head"] = (0.32 * u, 0.0, tremble * 1.6)
                # Both hands clutching helmet temples trembling before limiters shatter!
                tgt["LeftArm"] = (-1.92 * u, -0.45 * u, -0.25 * u)
                tgt["LeftForeArm"] = (-1.35 * u, 0.0, 0.0)
                tgt["RightArm"] = (-1.92 * u, 0.45 * u, 0.25 * u)
                tgt["RightForeArm"] = (-1.35 * u, 0.0, 0.0)
            else:
                u = (p - 0.42) / 0.58
                hips_off[1] = -0.82 * (1.0 - u) + 0.18 * u
                tgt["Hips"] = (0.26 - 0.42 * u, 0.0, tremble * 0.5)
                tgt["LeftUpLeg"] = (-0.72 * (1.0 - u) - 0.14, 0.18, 0.22)
                tgt["LeftLeg"] = (1.18 * (1.0 - u) + 0.24, 0.0, 0.0)
                tgt["RightUpLeg"] = (-0.68 * (1.0 - u) - 0.12, -0.18, -0.22)
                tgt["RightLeg"] = (1.12 * (1.0 - u) + 0.22, 0.0, 0.0)
                # Explosive upward God Roar throwing head & arms WIDE OPEN as Golden Halo ignites!
                tgt["Spine"] = (0.38 - 0.68 * u, 0.0, 0.0)
                tgt["Spine1"] = (0.36 - 0.66 * u, 0.0, 0.0)
                tgt["Neck"] = (-0.42 * u, 0.0, 0.0)
                tgt["Head"] = (0.32 - 0.78 * u, 0.0, 0.0)
                tgt["LeftArm"] = (-1.92 + 1.35 * u, -0.45 + 1.25 * u, -0.25 + 1.28 * u)
                tgt["LeftForeArm"] = (-1.35 * (1.0 - u) - 0.18, 0.0, 0.0)
                tgt["RightArm"] = (-1.92 + 1.35 * u, 0.45 - 1.25 * u, 0.25 - 1.28 * u)
                tgt["RightForeArm"] = (-1.35 * (1.0 - u) - 0.18, 0.0, 0.0)
        elif special_pose == "eoe_core_crush":
            # ICONIC EoE EVA-02 HEROIC KNEELING-LUNGE CORE-CRUSH EXECUTION (Athletic, NEVER jackknifed!)
            # p=0..0.30: athletic warrior crouch raising knife/claws high -> p=0.30..0.70: fierce downward-forward stab into S2 Core
            # -> p=0.70..1.00: triumphant upward rip-out standing tall as core shatters!
            p = max(0.0, min(1.0, special_param))
            if p < 0.30:
                u = p / 0.30
                hips_off[1] = -0.68
                tgt["Hips"] = (0.12, -0.35 * u if not berserk else 0.0, 0.0)
                # Athletic staggered lunge stance (left knee forward, right leg braced behind!)
                tgt["LeftUpLeg"] = (-0.82, 0.12, 0.16)
                tgt["LeftLeg"] = (1.18, 0.0, 0.0)
                tgt["LeftFoot"] = (-0.34, 0.0, 0.0)
                tgt["RightUpLeg"] = (0.42, -0.12, -0.16)
                tgt["RightLeg"] = (0.72, 0.0, 0.0)
                tgt["RightFoot"] = (0.20, 0.0, 0.0)
                tgt["Spine"] = (0.14, -0.38 * u if not berserk else 0.0, 0.0)
                tgt["Spine1"] = (0.12, -0.32 * u if not berserk else 0.0, 0.0)
                tgt["Head"] = (0.24, 0.25 * u if not berserk else 0.0, 0.0)
                if berserk:
                    tgt["LeftArm"] = (-2.18 * u - 0.30, 0.38, 0.52)
                    tgt["LeftForeArm"] = (-0.48, 0.0, 0.0)
                    tgt["RightArm"] = (-2.18 * u - 0.30, -0.38, -0.52)
                    tgt["RightForeArm"] = (-0.48, 0.0, 0.0)
                else:
                    # Normal EVA-02 raises blazing Progressive Knife cleanly overhead coiled for downward plunge!
                    tgt["RightArm"] = (-2.42 * u - 0.25, -0.18, -0.26)
                    tgt["RightForeArm"] = (-0.55, 0.0, 0.0)
                    tgt["LeftArm"] = (-0.88, 0.32, 0.34)
                    tgt["LeftForeArm"] = (-0.42, 0.0, 0.0)
            elif p < 0.70:
                u = (p - 0.30) / 0.40
                imp = min(1.0, u * 1.9)
                hips_off[1] = -0.68 - 0.52 * imp
                # Total torso pitch stays clean (~38 deg athletic forward lean — NEVER folded upside-down!)
                tgt["Hips"] = (0.12 + 0.12 * imp, -0.35 + 0.72 * imp if not berserk else 0.0, 0.0)
                tgt["LeftUpLeg"] = (-0.82 - 0.22 * imp, 0.14, 0.18)
                tgt["LeftLeg"] = (1.18 + 0.34 * imp, 0.0, 0.0)
                tgt["LeftFoot"] = (-0.44, 0.0, 0.0)
                tgt["RightUpLeg"] = (0.42 + 0.18 * imp, -0.14, -0.18)
                tgt["RightLeg"] = (0.72 + 0.25 * imp, 0.0, 0.0)
                tgt["RightFoot"] = (0.28, 0.0, 0.0)
                tgt["Spine"] = (0.14 + 0.14 * imp, -0.38 + 0.76 * imp if not berserk else 0.0, 0.0)
                tgt["Spine1"] = (0.12 + 0.12 * imp, -0.32 + 0.68 * imp if not berserk else 0.0, 0.0)
                tgt["Head"] = (0.28, -0.22 * imp if not berserk else 0.0, 0.0)
                if berserk:
                    # Fierce downward-forward twin-claw impale straight into the red S2 Core!
                    tgt["LeftArm"] = (-2.48 + 1.56 * imp, 0.38 - 0.60 * imp, 0.52 - 0.34 * imp)
                    tgt["LeftForeArm"] = (-0.48 + 0.36 * imp, 0.0, 0.0)
                    tgt["RightArm"] = (-2.48 + 1.56 * imp, -0.38 + 0.60 * imp, -0.52 + 0.34 * imp)
                    tgt["RightForeArm"] = (-0.48 + 0.36 * imp, 0.0, 0.0)
                else:
                    # Fierce downward-forward Progressive Knife plunge hilt-deep into the red S2 Core!
                    tgt["RightArm"] = (-2.67 + 1.75 * imp, -0.18 + 0.42 * imp, -0.26 + 0.14 * imp)
                    tgt["RightForeArm"] = (-0.55 + 0.46 * imp, 0.0, 0.0)
                    tgt["LeftArm"] = (0.35 * imp - 0.45, 0.18, 0.42)
                    tgt["LeftForeArm"] = (-0.48, 0.0, 0.0)
            else:
                u = (p - 0.70) / 0.30
                hips_off[1] = -1.20 + 0.92 * u
                tgt["Hips"] = (0.24 - 0.22 * u, 0.37 * (1.0 - u) if not berserk else 0.0, 0.0)
                tgt["LeftUpLeg"] = (-1.04 + 0.65 * u, 0.16, 0.18)
                tgt["LeftLeg"] = (1.52 - 0.92 * u, 0.0, 0.0)
                tgt["RightUpLeg"] = (0.60 - 0.35 * u, -0.16, -0.18)
                tgt["RightLeg"] = (0.97 - 0.58 * u, 0.0, 0.0)
                # Triumphant upward rip-out standing tall as crimson light erupts!
                tgt["Spine"] = (0.28 - 0.42 * u, 0.38 * (1.0 - u) if not berserk else 0.0, 0.0)
                tgt["Spine1"] = (0.24 - 0.38 * u, 0.36 * (1.0 - u) if not berserk else 0.0, 0.0)
                tgt["Head"] = (0.28 - 0.52 * u, 0.0, 0.0)
                if berserk:
                    tgt["LeftArm"] = (-0.92 - 0.62 * u, -0.22 + 1.18 * u, 0.18 + 0.78 * u)
                    tgt["LeftForeArm"] = (-0.14, 0.0, 0.0)
                    tgt["RightArm"] = (-0.92 - 0.62 * u, 0.22 - 1.18 * u, -0.18 - 0.78 * u)
                    tgt["RightForeArm"] = (-0.14, 0.0, 0.0)
                else:
                    tgt["RightArm"] = (-0.92 - 0.75 * u, 0.24 - 0.92 * u, -0.12 - 0.52 * u)
                    tgt["RightForeArm"] = (-0.14, 0.0, 0.0)
                    tgt["LeftArm"] = (-0.10 + 0.55 * u, 0.18, 0.48)
                    tgt["LeftForeArm"] = (-0.42, 0.0, 0.0)

        # 1. LOWER BODY (Hips, Thighs, Knees, Ankles) — real biomechanical EVA-01 stride!
        elif dash_timer > 0.0:
            # High-speed jet dash lunge
            hips_off[1] = -0.35
            tgt["Hips"] = (0.28, 0.0, 0.0)
            tgt["LeftUpLeg"] = (-0.92, 0.0, 0.05)
            tgt["LeftLeg"] = (1.08, 0.0, 0.0)
            tgt["LeftFoot"] = (-0.25, 0.0, 0.0)
            tgt["RightUpLeg"] = (0.58, 0.0, -0.05)
            tgt["RightLeg"] = (0.85, 0.0, 0.0)
            tgt["RightFoot"] = (0.35, 0.0, 0.0)
        elif not on_ground:
            # Athletic airborne mecha leap
            tgt["Hips"] = (0.14, 0.0, 0.0)
            tgt["LeftUpLeg"] = (-0.88, 0.0, 0.06)
            tgt["LeftLeg"] = (1.35, 0.0, 0.0)
            tgt["LeftFoot"] = (0.25, 0.0, 0.0)
            tgt["RightUpLeg"] = (-0.30, 0.0, -0.06)
            tgt["RightLeg"] = (0.68, 0.0, 0.0)
            tgt["RightFoot"] = (0.30, 0.0, 0.0)
        elif horiz_speed > 2.2:
            # REAL BIOMECHANICAL EVA-01 SPRINT CYCLE!
            run_w = min(1.0, horiz_speed / 24.0)
            s = math.sin(stride_phase)
            c = math.cos(stride_phase)
            # Pelvis drops slightly at mid-stance and lifts at push-off + athletic hip twist
            hips_off[1] = -0.24 * run_w + abs(c) * 0.34 * run_w
            tgt["Hips"] = (0.16 * run_w, -s * 0.16 * run_w, -s * 0.04 * run_w)

            # Left leg: negative Rx swings thigh FORWARD (+Z); positive Rx bends knee BACKWARD (-Z)!
            l_hip = (-s * 0.82 - 0.10) * run_w
            l_knee = (max(0.0, -c) * 1.18 + max(0.0, s) * 0.32 + 0.16) * run_w
            l_ankle = (c * 0.28 - 0.10) * run_w

            # Right leg (exact opposite phase!)
            r_hip = (s * 0.82 - 0.10) * run_w
            r_knee = (max(0.0, c) * 1.18 + max(0.0, -s) * 0.32 + 0.16) * run_w
            r_ankle = (-c * 0.28 - 0.10) * run_w

            tgt["LeftUpLeg"] = (l_hip, 0.0, 0.04)
            tgt["LeftLeg"] = (l_knee, 0.0, 0.0)
            tgt["LeftFoot"] = (l_ankle, 0.0, 0.0)
            tgt["RightUpLeg"] = (r_hip, 0.0, -0.04)
            tgt["RightLeg"] = (r_knee, 0.0, 0.0)
            tgt["RightFoot"] = (r_ankle, 0.0, 0.0)
        else:
            # Iconic EVA-01 athletic ready stance with gentle breathing
            br = math.sin(elapsed * 2.4)
            hips_off[1] = -0.14 + br * 0.05
            tgt["Hips"] = (0.04, 0.12, 0.0)
            tgt["LeftUpLeg"] = (-0.14, 0.06, 0.07)
            tgt["LeftLeg"] = (0.24, 0.0, 0.0)
            tgt["LeftFoot"] = (-0.10, 0.0, 0.0)
            tgt["RightUpLeg"] = (0.10, -0.08, -0.07)
            tgt["RightLeg"] = (0.18, 0.0, 0.0)
            tgt["RightFoot"] = (-0.08, 0.0, 0.0)

        # 2. UPPER BODY (Spine, Chest, Head, Shoulders, Arms, Forearms)
        if not special_pose:
            run_w = min(1.0, horiz_speed / 24.0) if (on_ground and horiz_speed > 2.2) else 0.0
            s = math.sin(stride_phase)
            br = math.sin(elapsed * 2.4)

            if spear_throw_timer > 0.0:
                # Iconic Spear of Longinus full-body athletic javelin hurl!
                p = 1.0 - (spear_throw_timer / 0.52)
                if p < 0.42:
                    # Wind-up coil back
                    w_t = p / 0.42
                    tgt["Spine"] = (-0.18 * w_t, -0.58 * w_t, 0.0)
                    tgt["Spine1"] = (-0.18 * w_t, -0.45 * w_t, 0.0)
                    tgt["RightArm"] = (-2.65 * w_t, -0.25, -0.22)
                    tgt["RightForeArm"] = (-0.35 * w_t, 0.0, 0.0)
                    tgt["LeftArm"] = (-1.15 * w_t, 0.35, 0.25)
                else:
                    # Explosive forward follow-through hurl!
                    f_t = (p - 0.42) / 0.58
                    tgt["Spine"] = (0.32 * f_t, 0.65 * f_t, 0.0)
                    tgt["Spine1"] = (0.28 * f_t, 0.52 * f_t, 0.0)
                    tgt["RightArm"] = (-2.65 + 2.15 * f_t, 0.25 * f_t, -0.15)
                    tgt["RightForeArm"] = (-0.15, 0.0, 0.0)
                    tgt["LeftArm"] = (0.45 * f_t, 0.0, 0.30)
            elif sniper_mode:
                # Operation Yashima braced two-handed Positron Sniper stance!
                tgt["Spine"] = (0.18, 0.24, 0.0)
                tgt["Spine1"] = (0.14, 0.20, 0.0)
                tgt["Head"] = (-0.26, -0.35, 0.0)
                tgt["RightArm"] = (-1.38 - rifle_recoil * 0.35, 0.06, -0.05)
                tgt["RightForeArm"] = (-0.25 - rifle_recoil * 0.20, 0.0, 0.0)
                tgt["LeftArm"] = (-1.32, 0.48, 0.12)
                tgt["LeftForeArm"] = (-0.52, 0.25, 0.0)
            elif knife_swing_timer > 0.0:
                # Fierce Progressive Knife full-torso horizontal slash!
                p = 1.0 - (knife_swing_timer / 0.32)
                twist = -0.62 + p * 1.32
                tgt["Spine"] = (0.14, twist * 0.45, 0.0)
                tgt["Spine1"] = (0.14, twist * 0.55, 0.0)
                tgt["Head"] = (-0.18, -twist * 0.55, 0.0)
                tgt["RightArm"] = (-1.28 + p * 0.55, -0.4 + p * 1.35, -0.52)
                tgt["RightForeArm"] = (-0.35, 0.25, 0.0)
                tgt["LeftArm"] = (0.35, 0.0, 0.32)
                tgt["LeftForeArm"] = (-0.75, 0.0, 0.0)
            elif at_active:
                # Iconic Evangelion dual-arm forward A.T. Field neutralization thrust!
                tgt["Spine"] = (0.12, 0.0, 0.0)
                tgt["Spine1"] = (0.10, 0.0, 0.0)
                tgt["Head"] = (-0.16, 0.0, 0.0)
                tgt["LeftArm"] = (-1.42, 0.22, 0.14)
                tgt["LeftForeArm"] = (-0.18, 0.0, 0.0)
                tgt["RightArm"] = (-1.42, -0.22, -0.14)
                tgt["RightForeArm"] = (-0.18, 0.0, 0.0)
            else:
                # Athletic EVA hunch + rifle/knife combat stance + dynamic arm counter-swing during sprint
                hunch = 0.22 if berserk else (0.14 if run_w > 0.1 else 0.06)
                tgt["Spine"] = (hunch, s * 0.14 * run_w, 0.0)
                tgt["Spine1"] = (hunch * 0.8 + br * 0.025, s * 0.12 * run_w, 0.0)
                tgt["Neck"] = (-hunch * 0.9, 0.0, 0.0)
                tgt["Head"] = (-hunch * 0.7, -s * 0.15 * run_w, 0.0)

                # Left arm counter-pumps naturally during running
                l_arm_x = (s * 0.78 - 0.18) * run_w - 0.16
                l_elbow_x = -0.78 * run_w - 0.42
                tgt["LeftArm"] = (l_arm_x, 0.0, 0.14)
                tgt["LeftForeArm"] = (l_elbow_x, 0.0, 0.0)

                # Right arm holds Pallet Rifle aimed forward (with crisp firing recoil) OR knife ready pose
                if weapon_mode == "rifle":
                    tgt["RightArm"] = (-1.18 - rifle_recoil * 0.26, 0.08, -0.06)
                    tgt["RightForeArm"] = (-0.28 - rifle_recoil * 0.18, 0.0, 0.0)
                else:
                    tgt["RightArm"] = (-0.42 - s * 0.65 * run_w, 0.0, -0.18)
                    tgt["RightForeArm"] = (-0.85, 0.0, 0.0)

        # Procedural Finger-Grip Curling: curl fingers snugly around pistol grip / knife handle (open hand during A.T. Field / Beast / Tear!)
        open_hand_poses = ("sky_catch", "tear_at", "exec_tear_at", "eva01_awaken", "eva02_beast", "exec_beast_maul")
        if not at_active and special_pose not in open_hand_poses:
            for f_name, c1, c2, c3 in (
                ("Index", 0.52, 0.65, 0.50),
                ("Middle", 0.78, 0.92, 0.72),
                ("Ring", 0.82, 0.95, 0.75),
                ("Pinky", 0.84, 0.96, 0.75),
            ):
                tgt[f"RightHand{f_name}1"] = (0.0, 0.0, c1)
                tgt[f"RightHand{f_name}2"] = (0.0, 0.0, c2)
                tgt[f"RightHand{f_name}3"] = (0.0, 0.0, c3)
            tgt["RightHandThumb1"] = (-0.28, 0.24, 0.42)
            tgt["RightHandThumb2"] = (-0.18, 0.12, 0.46)
            tgt["RightHandThumb3"] = (0.0, 0.0, 0.36)
            if special_pose == "eva08_gun_kata":
                for f_name, c1, c2, c3 in (
                    ("Index", -0.52, -0.65, -0.50),
                    ("Middle", -0.78, -0.92, -0.72),
                    ("Ring", -0.82, -0.95, -0.75),
                    ("Pinky", -0.84, -0.96, -0.75),
                ):
                    tgt[f"LeftHand{f_name}1"] = (0.0, 0.0, c1)
                    tgt[f"LeftHand{f_name}2"] = (0.0, 0.0, c2)
                    tgt[f"LeftHand{f_name}3"] = (0.0, 0.0, c3)
                tgt["LeftHandThumb1"] = (-0.28, -0.24, -0.42)
                tgt["LeftHandThumb2"] = (-0.18, -0.12, -0.46)
                tgt["LeftHandThumb3"] = (0.0, 0.0, -0.36)

        # Smooth exponential interpolation of every bone angle
        blend = min(1.0, dt * (22.0 if (knife_swing_timer > 0.0 or special_pose) else 13.5))
        self.cur_hips_offset += (hips_off - self.cur_hips_offset) * blend
        for nm in self.rig.bone_names:
            t_ang = np.array(tgt.get(nm, (0.0, 0.0, 0.0)), dtype=np.float32)
            self.cur_angles[nm] += (t_ang - self.cur_angles[nm]) * blend

        self._compute_matrices()

    def _compute_matrices(self) -> None:
        bind = self.rig.bind_pos
        parents = self.rig.parent_idx
        names = self.rig.bone_names
        hips_idx = self.rig.name_to_idx.get("Hips", 0)

        for i in range(self.n_bones):
            rx, ry, rz = self.cur_angles[names[i]]
            rot = (mat4_rotate_y(float(ry)) @ mat4_rotate_x(float(rx)) @ mat4_rotate_z(float(rz))).astype(np.float32)
            p = parents[i]
            if p < 0:
                pos = bind[i] + (self.cur_hips_offset if i == hips_idx else 0.0)
                w = (mat4_translate(pos[0], pos[1], pos[2]) @ rot).astype(np.float32)
            else:
                off = bind[i] - bind[p]
                if i == hips_idx:
                    off = off + self.cur_hips_offset
                w = (self.world_poses[p] @ mat4_translate(off[0], off[1], off[2]) @ rot).astype(np.float32)
            self.world_poses[i] = w
            bp = bind[i]
            self.skin_mats[i] = (w @ mat4_translate(-bp[0], -bp[1], -bp[2])).astype(np.float32)

    def get_bone_world_matrix(self, short_name: str) -> np.ndarray:
        idx = self.rig.name_to_idx.get(short_name)
        if idx is None:
            return np.identity(4, dtype=np.float32)
        return self.world_poses[idx]
