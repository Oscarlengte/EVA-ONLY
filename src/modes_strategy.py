"""Two Strategic & Progression Evangelion Modes (V6):
4. NervTacticsRTSScene — Top-Down 3D Holographic Tokyo-3 RTS / Tower Defense (Build Towers, Turrets, N2 Mines, Command 3 EVAs!)
5. Tokyo3LifeSimScene  — 7-Day Countdown Daily Life Sim (Character Events & Bonds) + Live 3D Hangar Weapon/Paint Workshop!
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from pathlib import Path
import random
import numpy as np
import pygame

from src.animator import EvaAnimator, SkinnedRig
from src.audio import SoundEngine
from src.combat import BeamFX, CrossExplosion, StoryBuffs
from src.config import (
    EVA_UNITS,
    HUD_AMBER,
    HUD_AMBER_BRIGHT,
    HUD_CYAN,
    HUD_GREEN,
    HUD_PANEL_BG,
    HUD_RED,
    HUD_WHITE,
    WINDOW_HEIGHT,
    WINDOW_WIDTH,
)
from src.engine3d import Renderer3D
from src.hud import draw_hex_polygon, draw_octagon, load_eva_font
from src.maps import CHAPTER_MAP_SPECS
from src.meshes import draw_eva_unit_attachments, get_weapon_grip_matrix
from src.math3d import (
    mat4_look_at,
    mat4_look_direction,
    mat4_perspective,
    mat4_translate,
    mat4_trs,
    normalize,
    project_to_screen,
    vec3,
)


# ===========================================================================
# MODE D: NERV COMMANDER 3D TACTICAL RTS / TOWER DEFENSE
# ===========================================================================

@dataclass(eq=False)
class RtsStructure:
    kind: str  # "wall" | "turret" | "pylon"
    pos: np.ndarray
    hp: float
    max_hp: float
    yaw: float = 0.0
    cd: float = 0.0
    rise: float = 0.0  # animated underground retractable rise (0..1)!


@dataclass(eq=False)
class RtsEvaUnit:
    unit_id: str
    pos: np.ndarray
    rally: np.ndarray
    yaw: float
    anim: EvaAnimator
    cd: float = 0.0
    stride: float = 0.0


@dataclass(eq=False)
class RtsInvader:
    kind: str  # "drone" | "mp_eva" | "boss"
    pos: np.ndarray
    hp: float
    max_hp: float
    speed: float
    yaw: float = 0.0
    atk_cd: float = 0.8
    boss_ep: int = 1


class NervTacticsRTSScene:
    """Top-down 3D Commander RTS: raise retractable Tokyo-3 armor towers, deploy Positron turrets & command 3 EVAs!"""

    TOOL_SPECS = [
        ("wall", "[1] 装甲ビル防壁", 75, "使徒の進軍阻止・火力吸収", HUD_AMBER_BRIGHT),
        ("turret", "[2] 陽電子迎撃砲台", 115, "自動照準による長距離狙撃", HUD_CYAN),
        ("pylon", "[3] アンビリカル塔", 95, "電源塔：電力供給＋砲台強化", HUD_GREEN),
        ("n2", "[4] N2地雷投下", 90, "指定地点へ広範囲N2爆撃", HUD_RED),
        ("rally", "[5] 三機自動迎撃", 0, "左/右クリックでEVA三機集結", (200, 130, 255)),
    ]

    def __init__(
        self,
        eva_rig: SkinnedRig,
        unit_textures: dict[str, int | None],
        angel_meshes: dict,
        env_meshes: dict,
        sound: SoundEngine,
        eva_weapons: dict | None = None,
        archive=None,
    ) -> None:
        self.eva_rig = eva_rig
        self.unit_textures = unit_textures
        self.angel_meshes = angel_meshes
        self.env_meshes = env_meshes
        self.eva_weapons = eva_weapons or {}
        self.sound = sound
        self.archive = archive
        self.map_spec = CHAPTER_MAP_SPECS[4]  # Dramatic GeoFront command atmosphere!

        self.aspect = 1280.0 / 720.0
        self.elapsed = 0.0
        self.finished = False
        self.victory = False
        self.defeat = False
        self.victory_elapsed = 0.0

        # RTS Economy & Wave State
        self.energy = 260.0
        self.hq_hp = 100.0
        self.wave = 1
        self.max_waves = 5
        self.score = 0
        self.kills = 0
        self.selected_tool = 1  # default Positron Turret!
        self.tool_rects: list[pygame.Rect] = []
        self.wave_timer = 1.5
        self.spawn_queue: list[tuple[str, float, int]] = []
        self.spawn_cd = 0.0

        # Tactical Camera (elevated commander view looking over entire Tokyo-3 battlefield!)
        self.cam_center = vec3(0.0, 0.0, 4.0)
        self.cam_height = 108.0
        self.view_mat = np.identity(4, dtype=np.float32)
        self.proj_mat = mat4_perspective(50.0, self.aspect, 1.0, 480.0)
        self.hover_world = vec3(0.0, 0.0, 0.0)

        # HQ Position at South (0, 0, +72), Invaders enter from North (z = -84)
        self.hq_pos = vec3(0.0, 0.0, 72.0)
        self.structures: list[RtsStructure] = [
            RtsStructure("turret", vec3(-26.0, 0.0, 42.0), 120.0, 120.0, rise=1.0),
            RtsStructure("turret", vec3(26.0, 0.0, 42.0), 120.0, 120.0, rise=1.0),
        ]
        self.evas: list[RtsEvaUnit] = [
            RtsEvaUnit("eva01", vec3(0.0, 0.0, 22.0), vec3(0.0, 0.0, 12.0), math.pi, EvaAnimator(eva_rig)),
            RtsEvaUnit("eva00", vec3(-22.0, 0.0, 26.0), vec3(-22.0, 0.0, 16.0), math.pi, EvaAnimator(eva_rig)),
            RtsEvaUnit("eva02", vec3(22.0, 0.0, 26.0), vec3(22.0, 0.0, 16.0), math.pi, EvaAnimator(eva_rig)),
        ]
        self.invaders: list[RtsInvader] = []
        self.beams: list[BeamFX] = []
        self.crosses: list[CrossExplosion] = []
        self.banner = "NERV戦術司令部・第3新東京市防衛戦！[1-4]で防衛施設を配備・右クリックでEVA三機を集結させ本部を死守せよ！"
        self.banner_timer = 5.0

        self.f_xs = load_eva_font(14, serif=False, bold=True)
        self.f_sm = load_eva_font(17, serif=False, bold=True)
        self.f_md = load_eva_font(24, serif=False, bold=True)
        self.f_lg = load_eva_font(42, serif=True, bold=True)

        self._queue_wave(1)
        self.sound.play("nerv_alarm", 0.4)
        self.sound.start_battle_bgm()

    def _queue_wave(self, w: int) -> None:
        self.wave = w
        self.spawn_queue.clear()
        rng = random.Random(w * 71 + 9)
        for _ in range(5 + w * 2):
            self.spawn_queue.append(("drone", rng.uniform(-58.0, 58.0), 1))
        for _ in range(1 + w):
            self.spawn_queue.append(("mp_eva", rng.uniform(-52.0, 52.0), 1))
        if w >= 2:
            self.spawn_queue.append(("boss", rng.uniform(-20.0, 20.0), ((w - 2) % 3) + 1))
        self.banner = f"警報：第{w}/{self.max_waves}波の使徒群が北方より侵入！迎撃砲台と三機自動迎撃で殲滅せよ！"
        self.banner_timer = 3.2

    def _screen_to_ground(self, sx: float, sy: float) -> np.ndarray | None:
        """Unproject UI screen coordinates (1280x720) onto y=0 battlefield ground plane."""
        ndc_x = (sx / WINDOW_WIDTH) * 2.0 - 1.0
        ndc_y = 1.0 - (sy / WINDOW_HEIGHT) * 2.0
        inv_vp = np.linalg.inv(self.proj_mat @ self.view_mat)
        p_near = inv_vp @ np.array([ndc_x, ndc_y, -1.0, 1.0], dtype=np.float32)
        p_far = inv_vp @ np.array([ndc_x, ndc_y, 1.0, 1.0], dtype=np.float32)
        if abs(p_near[3]) < 1e-6 or abs(p_far[3]) < 1e-6:
            return None
        o = p_near[:3] / p_near[3]
        f = p_far[:3] / p_far[3]
        d = f - o
        if abs(d[1]) < 1e-5:
            return None
        t = -o[1] / d[1]
        if t <= 0.0:
            return None
        hit = o + d * t
        return vec3(max(-78.0, min(78.0, float(hit[0]))), 0.0, max(-80.0, min(62.0, float(hit[2]))))

    def handle_event(self, ui_event: pygame.event.Event) -> None:
        if self.victory or self.defeat:
            if ui_event.type in (pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN):
                self.finished = True
            return

        if ui_event.type == pygame.MOUSEMOTION:
            pt = self._screen_to_ground(*ui_event.pos)
            if pt is not None:
                self.hover_world = pt
        elif ui_event.type == pygame.KEYDOWN:
            if pygame.K_1 <= ui_event.key <= pygame.K_5:
                self.selected_tool = ui_event.key - pygame.K_1
                self.sound.play("vn_blip", 0.04)
        elif ui_event.type == pygame.MOUSEWHEEL:
            self.cam_height = max(68.0, min(145.0, self.cam_height - ui_event.y * 8.0))
        elif ui_event.type == pygame.MOUSEBUTTONDOWN:
            mx, my = ui_event.pos
            # Check bottom toolbar click first
            if ui_event.button == 1:
                for i, r in enumerate(self.tool_rects):
                    if r.collidepoint(mx, my):
                        self.selected_tool = i
                        self.sound.play("vn_blip", 0.04)
                        return
            pt = self._screen_to_ground(mx, my)
            if pt is None:
                return
            self.hover_world = pt
            if ui_event.button == 3 or (ui_event.button == 1 and self.selected_tool == 4):
                # Rally ALL 3 EVAs in tight triangle formation to clicked point!
                offs = [vec3(0.0, 0.0, -5.0), vec3(-11.0, 0.0, 4.0), vec3(11.0, 0.0, 4.0)]
                for eva, off in zip(self.evas, offs):
                    eva.rally = pt + off
                self.sound.play("unit_switch", 0.08)
                self.banner = "了解：初号機・零号機・弐号機、指定防衛ラインへ全速移動！"
                self.banner_timer = 1.6
            elif ui_event.button == 1:
                self._apply_tool(pt)

    def _apply_tool(self, pt: np.ndarray) -> None:
        key, name, cost, _, _ = self.TOOL_SPECS[self.selected_tool]
        if self.energy < cost:
            self.banner = f"電力不足！{name} の配備には {cost} EN が必要です"
            self.banner_timer = 1.3
            return
        if key == "n2":
            self.energy -= cost
            self.sound.play("cross_explosion", 0.08)
            self.crosses.append(CrossExplosion(pt.copy(), 42.0, (1.0, 0.36, 0.16, 0.98), 1.1, 1.1))
            for inv in list(self.invaders):
                if float(np.linalg.norm(inv.pos - pt)) < 32.0:
                    self._damage_invader(inv, 145.0)
            self.banner = "N2地雷起爆！！目標エリア内の使徒群に甚大なダメージ！"
            self.banner_timer = 1.8
        else:
            # Avoid stacking directly on top of existing structure
            for st in self.structures:
                if float(np.linalg.norm(st.pos - pt)) < 11.0:
                    self.banner = "指定座標には既に施設が配備されています。位置をずらしてください！"
                    self.banner_timer = 1.2
                    return
            self.energy -= cost
            hp = 220.0 if key == "wall" else 110.0
            self.structures.append(RtsStructure(key, pt.copy(), hp, hp, rise=0.0))
            self.sound.play("vn_choice", 0.05)

    def _damage_invader(self, inv: RtsInvader, dmg: float) -> None:
        if inv not in self.invaders:
            return
        inv.hp -= dmg
        if inv.hp <= 0.0:
            self.invaders.remove(inv)
            self.kills += 1
            rew = 22 if inv.kind == "drone" else (48 if inv.kind == "mp_eva" else 120)
            self.energy = min(999.0, self.energy + rew)
            self.score += rew * 15
            self.crosses.append(CrossExplosion(vec3(inv.pos[0], 0.0, inv.pos[2]), 22.0 if inv.kind != "boss" else 56.0, (1.0, 0.25, 0.18, 0.96), 0.85, 0.85))
            self.sound.play("cross_explosion", 0.15)

    def get_grade(self) -> str:
        if self.hq_hp >= 85.0:
            return "SSS"
        if self.hq_hp >= 60.0:
            return "S"
        return "A"

    def update(self, dt: float, keys) -> None:
        dt = min(dt, 0.05)
        self.elapsed += dt
        if self.banner_timer > 0.0:
            self.banner_timer = max(0.0, self.banner_timer - dt)
        self.beams = [b for b in self.beams if (setattr(b, "life", b.life - dt) or True) and b.life > 0.0]
        self.crosses = [c for c in self.crosses if (setattr(c, "life", c.life - dt) or True) and c.life > 0.0]
        if self.victory or self.defeat:
            if self.victory:
                self.victory_elapsed += dt
            return

        # Camera pan (WASD / Arrow keys)
        pan = 58.0 * dt
        if keys[pygame.K_w] or keys[pygame.K_UP]:
            self.cam_center[2] = max(-45.0, self.cam_center[2] - pan)
        if keys[pygame.K_s] or keys[pygame.K_DOWN]:
            self.cam_center[2] = min(45.0, self.cam_center[2] + pan)
        if keys[pygame.K_a] or keys[pygame.K_LEFT]:
            self.cam_center[0] = max(-45.0, self.cam_center[0] - pan)
        if keys[pygame.K_d] or keys[pygame.K_RIGHT]:
            self.cam_center[0] = min(45.0, self.cam_center[0] + pan)

        cam_pos = self.cam_center + vec3(0.0, self.cam_height, self.cam_height * 0.68)
        self.proj_mat = mat4_perspective(50.0, self.aspect, 1.0, 480.0)
        self.view_mat = mat4_look_at(cam_pos, self.cam_center, vec3(0.0, 1.0, 0.0))

        # Passive MAGI Energy income (+ Pylon generators!)
        n_pylons = sum(1 for st in self.structures if st.kind == "pylon")
        self.energy = min(999.0, self.energy + (12.0 + n_pylons * 9.0) * dt)

        # Spawn queue
        if self.spawn_queue:
            self.spawn_cd -= dt
            if self.spawn_cd <= 0.0:
                self.spawn_cd = max(0.75, 1.65 - self.wave * 0.14)
                kind, sx, bep = self.spawn_queue.pop(0)
                hp = (65.0 if kind == "drone" else (160.0 if kind == "mp_eva" else 480.0)) * (1.0 + (self.wave - 1) * 0.18)
                spd = 13.5 if kind == "drone" else (11.0 if kind == "mp_eva" else 7.5)
                self.invaders.append(RtsInvader(kind, vec3(sx, 0.0, -84.0), hp, hp, spd, boss_ep=bep))

        # Structures animate rise + Positron Turrets fire!
        for st in self.structures:
            st.rise = min(1.0, st.rise + dt * 2.8)
            if st.kind == "turret":
                st.cd -= dt
                if st.cd <= 0.0 and self.invaders:
                    boost = 1.35 if any(p.kind == "pylon" and float(np.linalg.norm(p.pos - st.pos)) < 32.0 for p in self.structures) else 1.0
                    best = min(self.invaders, key=lambda iv: float(np.linalg.norm(iv.pos - st.pos)))
                    if float(np.linalg.norm(best.pos - st.pos)) < 68.0:
                        st.cd = 1.05 / boost
                        to_t = best.pos - st.pos
                        st.yaw = math.atan2(to_t[0], to_t[2])
                        self._damage_invader(best, 38.0 * boost)
                        self.beams.append(BeamFX(st.pos + vec3(0, 5.5, 0), best.pos + vec3(0, 4.0, 0), 0.9, (0.30, 0.88, 1.0, 0.95), 0.20, 0.20))

        # Autonomous 3D EVAs move to Rally & Engage nearest Angel!
        for eva in self.evas:
            eva.cd -= dt
            target_inv = min(self.invaders, key=lambda iv: float(np.linalg.norm(iv.pos - eva.pos)), default=None)
            goal = eva.rally
            if target_inv is not None and float(np.linalg.norm(target_inv.pos - eva.rally)) < 34.0:
                goal = target_inv.pos
            diff = goal - eva.pos
            diff[1] = 0.0
            dl = float(np.linalg.norm(diff))
            if dl > 9.0:
                eva.pos = eva.pos + (diff / dl) * min(dl, 26.0 * dt)
                eva.yaw = math.atan2(diff[0], diff[2])
                eva.stride += dt * 9.0
            if target_inv is not None and float(np.linalg.norm(target_inv.pos - eva.pos)) < 42.0 and eva.cd <= 0.0:
                eva.cd = 0.72 if eva.unit_id == "eva02" else 0.95
                to_i = target_inv.pos - eva.pos
                eva.yaw = math.atan2(to_i[0], to_i[2])
                dmg = 44.0 if eva.unit_id == "eva02" else (36.0 if eva.unit_id == "eva00" else 32.0)
                self._damage_invader(target_inv, dmg)
                col = (1.0, 0.35, 0.25, 0.95) if eva.unit_id == "eva02" else ((0.32, 0.85, 1.0, 0.95) if eva.unit_id == "eva00" else (0.75, 0.35, 1.0, 0.95))
                self.beams.append(BeamFX(eva.pos + vec3(0, 7.6, 0), target_inv.pos + vec3(0, 4.0, 0), 0.85, col, 0.18, 0.18))
            eva.anim.update(dt, self.elapsed, 24.0 if dl > 9.0 else 0.0, eva.stride, True, 0.0, False, 0.0, "rifle", 0.0, False)

        # Invaders march South toward NERV HQ Pyramid (blocked by raised Armor Walls!)
        for inv in list(self.invaders):
            to_hq = self.hq_pos - inv.pos
            to_hq[1] = 0.0
            dhq = float(np.linalg.norm(to_hq))
            if dhq < 12.0:
                self.hq_hp = max(0.0, self.hq_hp - (10.0 if inv.kind == "drone" else (18.0 if inv.kind == "mp_eva" else 32.0)))
                self.crosses.append(CrossExplosion(self.hq_pos.copy(), 32.0, (1.0, 0.20, 0.22, 0.96), 0.8, 0.8))
                self.sound.play("hit", 0.1)
                self.invaders.remove(inv)
                continue
            # Check blocking wall structure nearby
            blocker = next((st for st in self.structures if float(np.linalg.norm(st.pos - inv.pos)) < 11.0), None)
            if blocker is not None:
                inv.atk_cd -= dt
                if inv.atk_cd <= 0.0:
                    inv.atk_cd = 0.95
                    blocker.hp -= 24.0
                    if blocker.hp <= 0.0:
                        self.structures.remove(blocker)
                        self.crosses.append(CrossExplosion(blocker.pos.copy(), 18.0, (1.0, 0.45, 0.16, 0.9), 0.6, 0.6))
                        self.sound.play("building_collapse", 0.15)
            else:
                d_dir = to_hq / dhq
                inv.pos = inv.pos + d_dir * inv.speed * dt
                inv.yaw = math.atan2(d_dir[0], d_dir[2])

        if self.hq_hp <= 0.0:
            self.defeat = True
            if self.archive:
                self.archive.record_mode_score("rts", self.score, "FAIL")
        elif not self.spawn_queue and not self.invaders:
            if self.wave < self.max_waves:
                self.energy += 90.0
                self._queue_wave(self.wave + 1)
            else:
                self.victory = True
                self.victory_elapsed = 0.0
                self.score += int(self.hq_hp * 50)
                if self.archive:
                    self.archive.record_mode_score("rts", self.score, self.get_grade())
                    self.archive.unlock_cg("cg_finisher_geofront")

    def render_3d(self, renderer: Renderer3D) -> None:
        cam_pos = self.cam_center + vec3(0.0, self.cam_height, self.cam_height * 0.68)
        renderer.begin_frame(self.view_mat, self.proj_mat, cam_pos, 0.0, 0.65, self.elapsed, 0.0, self.map_spec["atmosphere"])
        renderer.draw_cel_mesh(self.env_meshes["ground_ep3"], np.identity(4, dtype=np.float32), outline_width=0.0, fog_density=0.0022)
        renderer.draw_cel_mesh(self.env_meshes["mountains_ep3"], np.identity(4, dtype=np.float32), outline_width=0.0, fog_density=0.0028)

        # NERV HQ Pyramid Core at South End (0, 0, +72)!
        renderer.draw_cel_mesh(self.env_meshes["nerv_pyramid"], mat4_trs((0.0, -0.5, 86.0), scale=(0.45, 0.50, 0.45)), emissive=0.14, outline_width=0.08)

        # Deployed Tactical Structures (Retractable Armor Buildings, Positron Turrets, Power Pylons!)
        for st in self.structures:
            if st.kind == "wall":
                h = 22.0 * st.rise
                renderer.draw_cel_mesh(self.env_meshes["geofront_bastion"], mat4_trs((st.pos[0], -0.4, st.pos[2]), scale=(16.0, max(1.0, h), 16.0)), outline_width=0.05)
            elif st.kind == "turret":
                renderer.draw_cel_mesh(self.env_meshes["nerv_turret"], mat4_trs((st.pos[0], 0.0, st.pos[2]), (0, st.yaw, 0), (1.45 * st.rise, 1.45 * st.rise, 1.45 * st.rise)), outline_width=0.05)
            else:
                renderer.draw_cel_mesh(self.env_meshes["pylon"], mat4_trs((st.pos[0], 0.0, st.pos[2]), scale=(1.1 * st.rise, 1.1 * st.rise, 1.1 * st.rise)), tint=(0.75, 1.05, 1.1), outline_width=0.05)

        # 3 Autonomous Live 3D EVAs (Each with its own authentic 3D helmet & shoulder model!)
        for eva in self.evas:
            em = self.eva_rig.get_mesh(eva.unit_id)
            old_tex = em.texture_id
            em.texture_id = self.unit_textures.get(eva.unit_id, old_tex)
            eroot = mat4_trs(eva.pos, (0, eva.yaw, 0), (1.15, 1.15, 1.15))
            renderer.draw_cel_mesh(em, eroot, outline_width=0.05, bone_mats=eva.anim.skin_mats)
            draw_eva_unit_attachments(renderer, eva.unit_id, eroot, eva.anim, self.eva_weapons)
            em.texture_id = old_tex

        # Invading Angel Waves
        for inv in self.invaders:
            if inv.kind == "drone":
                renderer.draw_cel_mesh(self.env_meshes["angel_drone"], mat4_trs(inv.pos + vec3(0, 5.0, 0), (0, self.elapsed * 2.5, 0), (1.5, 1.5, 1.5)), emissive=0.4, outline_width=0.06)
            elif inv.kind == "mp_eva":
                renderer.draw_cel_mesh(self.env_meshes["mp_eva"], mat4_trs(inv.pos + vec3(0, 1.2, 0), (0.1, inv.yaw, 0), (1.3, 1.3, 1.3)), outline_width=0.05)
            else:
                mk = "ramiel" if inv.boss_ep == 2 else ("zeruel_body" if inv.boss_ep == 3 else "sachiel_torso")
                yoff = 12.0 if inv.boss_ep == 2 else (8.0 if inv.boss_ep == 1 else 2.0)
                renderer.draw_cel_mesh(self.angel_meshes[mk], mat4_trs(inv.pos + vec3(0, yoff, 0), (0, inv.yaw, 0), (1.25, 1.25, 1.25)), emissive=0.25, outline_width=0.08)

        # Placement Hover Hologram Ring on ground!
        h_col = (0.30, 0.90, 1.0) if self.selected_tool != 3 else (1.0, 0.25, 0.22)
        renderer.draw_at_field(mat4_trs(self.hover_world + vec3(0, 0.8, 0), (math.pi * 0.5, 0, 0), (8.0 if self.selected_tool != 3 else 18.0, 8.0 if self.selected_tool != 3 else 18.0, 1.0)), self.elapsed * 2.0, 0.72, 0.0, h_col)

        for bm in self.beams:
            seg = bm.end - bm.start
            ln = float(np.linalg.norm(seg))
            if ln > 0.1:
                renderer.draw_fx_mesh(self.env_meshes["beam_box"], mat4_look_direction(bm.start, seg, (bm.radius, bm.radius, ln)), color=bm.color, additive=True)
        for cx in self.crosses:
            rat = cx.life / max(cx.max_life, 1e-4)
            s = cx.scale * (1.0 + (1.0 - rat) * 0.4)
            renderer.draw_fx_mesh(self.env_meshes["cross_pillar"], mat4_trs(cx.pos, (0, self.elapsed * 0.4, 0), (s * 0.55, s, s * 0.55)), color=(cx.color[0], cx.color[1], cx.color[2], cx.color[3] * rat), additive=True)

    def render_hud(self, surf: pygame.Surface, finisher=None) -> None:
        surf.fill((0, 0, 0, 0))
        w, h = WINDOW_WIDTH, WINDOW_HEIGHT
        cx = w // 2
        if self.victory and finisher is not None:
            finisher.render(
                surf,
                "cg_finisher_geofront",
                self.victory_elapsed,
                "NERV本部防衛完遂",
                "NERV戦術司令部 // 第3新東京市防衛シミュレーション・全5波殲滅",
                f"戦術スコア: {self.score:,}    |    殲滅使徒: {self.kills}    |    本部耐久: {int(self.hq_hp)}%",
                rank=self.get_grade(),
            )
            return

        # Top Command Bar
        pygame.draw.rect(surf, HUD_PANEL_BG, (24, 14, w - 48, 56))
        pygame.draw.rect(surf, HUD_AMBER, (24, 14, w - 48, 56), 2)
        surf.blit(self.f_md.render(f"MAGI電力: {int(self.energy):4d} EN", True, HUD_CYAN), (40, 26))
        surf.blit(self.f_md.render(f"WAVE {self.wave}/{self.max_waves}  |  接近使徒: {len(self.invaders) + len(self.spawn_queue)}", True, HUD_AMBER_BRIGHT), (330, 26))
        surf.blit(self.f_md.render(f"NERV本部耐久: {int(self.hq_hp)}%", True, HUD_GREEN if self.hq_hp > 40 else HUD_RED), (720, 26))
        surf.blit(self.f_sm.render(f"スコア: {self.score:,}  [ESC 戻る]", True, HUD_WHITE), (1020, 30))

        # Bottom 5-Tool RTS Build Dock
        self.tool_rects = []
        tw, th, gap = 228, 76, 14
        sx = cx - (tw * 5 + gap * 4) // 2
        for i, (_key, name, cost, desc, col) in enumerate(self.TOOL_SPECS):
            r = pygame.Rect(sx + i * (tw + gap), h - th - 16, tw, th)
            self.tool_rects.append(r)
            sel = (i == self.selected_tool)
            pygame.draw.rect(surf, (28, 22, 42, 238) if sel else (14, 12, 24, 215), r)
            pygame.draw.rect(surf, HUD_WHITE if sel else col, r, 3 if sel else 2)
            surf.blit(self.f_sm.render(name, True, col), (r.x + 12, r.y + 8))
            cost_s = self.f_xs.render(f"{cost} EN" if cost > 0 else "無料", True, HUD_AMBER_BRIGHT)
            surf.blit(cost_s, (r.right - cost_s.get_width() - 10, r.y + 10))
            surf.blit(self.f_xs.render(desc, True, (212, 212, 222)), (r.x + 12, r.y + 42))

        if self.banner_timer > 0.0 and not (self.victory or self.defeat):
            bs = self.f_sm.render(self.banner, True, HUD_WHITE)
            bw2 = bs.get_width() + 36
            pygame.draw.rect(surf, (12, 10, 22, 215), (cx - bw2 // 2, 80, bw2, 34))
            pygame.draw.rect(surf, HUD_AMBER, (cx - bw2 // 2, 80, bw2, 34), 2)
            surf.blit(bs, (cx - bs.get_width() // 2, 86))

        if self.victory or self.defeat:
            ov = pygame.Surface((w, h), pygame.SRCALPHA)
            ov.fill((8, 6, 16, 200))
            surf.blit(ov, (0, 0))
            t1 = self.f_lg.render(f"NERV本部防衛成功！評価：{self.get_grade()}" if self.victory else "NERV本部陥落・防衛失敗", True, HUD_GREEN if self.victory else HUD_RED)
            t2 = self.f_md.render(f"戦術スコア: {self.score:,}   |   殲滅使徒: {self.kills}   |   本部耐久: {int(self.hq_hp)}%", True, HUD_WHITE)
            t3 = self.f_sm.render("画面クリックまたは任意のキーでメインメニューへ戻る", True, HUD_AMBER_BRIGHT)
            surf.blit(t1, (cx - t1.get_width() // 2, 230))
            surf.blit(t2, (cx - t2.get_width() // 2, 312))
            surf.blit(t3, (cx - t3.get_width() // 2, 390))


# ===========================================================================
# MODE E: 7-DAY COUNTDOWN DAILY LIFE SIM & LIVE 3D HANGAR WORKSHOP!
# ===========================================================================

HANGAR_MODULES = [
    ("ap_mag", "徹甲パレット弾倉", 2, "ライフル威力+22%・装弾+12"),
    ("vibro_edge", "高振動プログレッシブ刃", 2, "破盾+30%・近接威力+20%"),
    ("yashima_cap", "ヤシマ超電導コンデンサ", 3, "陽電子砲充填+35%・冷却短縮"),
    ("s2_resonator", "S2同期レゾネーター", 3, "初期シンクロ+18%・暴走+4秒"),
]

HANGAR_PAINTS = [
    ("classic", "オリジナル塗装", (1.00, 1.00, 1.00)),
    ("mark06", "Mark.06 蒼金", (0.72, 0.84, 1.24)),
    ("awakened", "擬神化 紅白金", (1.28, 0.88, 0.94)),
    ("stealth", "夜間強襲 ステルス黒", (0.62, 0.64, 0.78)),
]


class Tokyo3LifeSimScene:
    """7-Day Countdown Daily Life Sim (Character Events + Bonds) & Live 3D Hangar Weapon/Paint Customization!"""

    ACTIVITIES = [
        ("rei", "屋上で読書・綾波レイ", "レイ絆 +1 ・ シンクロ率 +4% ・ 改装P +1", HUD_CYAN),
        ("asuka", "格闘特訓・アスカ", "アスカ絆 +1 ・ プログナイフ強化 ・ 改装P +1", HUD_RED),
        ("misato", "戦術検討・葛城ミサト", "ミサト絆 +1 ・ 内部電源/弾薬強化 ・ 改装P +1", HUD_AMBER_BRIGHT),
        ("lab", "NERV格納庫・シンクロ実験", "シンクロ率 +8% ・ 改装ポイント +2 MP", HUD_GREEN),
    ]

    EVENT_LINES = {
        "rei": [
            ("綾波レイ", "「夕陽の教室……あなたと出撃を待つこの時間、不思議と落ち着くわ。」"),
            ("綾波レイ", "「あなたは死なないわ。私が守るもの。……だから、安心して戦って。」"),
            ("綾波レイ", "「誰かと一緒に戦うって、こういうことなのね。……少し、温かいわ。」"),
        ],
        "asuka": [
            ("アスカ", "「バカシンジ！プログナイフの構えが遅いわよ！ほら、もう一回よ！」"),
            ("アスカ", "「本番で弐号機の足引っ張ったら承知しないからね！気合入れなさい！」"),
            ("アスカ", "「……まあ、今日のシンクロ率なら、私の相棒として合格点あげてもいいわ。」"),
        ],
        "misato": [
            ("葛城ミサト", "「お疲れさまシンジくん！使徒を倒したら、今夜はステーキをご馳走するわよ！」"),
            ("葛城ミサト", "「一人で背負い込まないで。NERVのみんなが、あなたの背中を支えてるわ。」"),
            ("葛城ミサト", "「リツコが新しい武装モジュールを用意したわよ。格納庫で装備してみて！」"),
        ],
        "lab": [
            ("赤木リツコ", "「LCL神経接続は極めて良好。シンクロ率更新ね。武装改装予算+2MPよ。」"),
            ("赤木リツコ", "「MAGIの最新戦闘データを反映済みよ。格納庫で武装換装を試してちょうだい。」"),
        ],
    }

    def __init__(
        self,
        eva_rig: SkinnedRig,
        unit_textures: dict[str, int | None],
        eva_weapons: dict,
        env_meshes: dict,
        assets_dir: Path,
        sound: SoundEngine,
        archive,
        selected_unit: str = "eva01",
    ) -> None:
        self.eva_rig = eva_rig
        self.unit_textures = unit_textures
        self.eva_weapons = eva_weapons
        self.env_meshes = env_meshes
        self.sound = sound
        self.archive = archive
        self.selected_unit = selected_unit
        self.eva_anim = EvaAnimator(eva_rig)

        self.aspect = 1280.0 / 720.0
        self.elapsed = 0.0
        self.day = 1
        self.slot = 0  # 0 = Morning, 1 = Evening (7 days * 2 = 14 actions, or launch sortie anytime!)
        self.tab = "schedule"  # "schedule" | "workshop"
        self.finished = False
        self.launch_sortie = False  # True -> launch into Final Decisive Battle with trained StoryBuffs!

        self.buffs = StoryBuffs(rei_bond=1, asuka_bond=1, misato_bond=1, sync_bonus=4.0, used_units=[selected_unit])
        self.mp_points = 3
        self.event_speaker = "葛城ミサト"
        self.event_text = "「決戦まであと7日！午前と夕方の予定を組み、格納庫でEVAを強化してね！」"
        self.event_char = "misato"

        # Load anime portraits for lively mini-dialogue banner
        self.portraits: dict[str, pygame.Surface] = {}
        for ck, fn in (("rei", "char_rei.png"), ("asuka", "char_asuka.png"), ("misato", "char_misato.png")):
            p = assets_dir / fn
            if p.exists():
                try:
                    img = pygame.image.load(str(p)).convert_alpha()
                    h_t = 220
                    w_t = int(img.get_width() * h_t / max(img.get_height(), 1))
                    self.portraits[ck] = pygame.transform.smoothscale(img, (w_t, h_t))
                except Exception:
                    pass

        self.buttons: list[tuple[str, pygame.Rect]] = []
        self.hovered = ""
        self.f_xs = load_eva_font(15, serif=False, bold=True)
        self.f_sm = load_eva_font(18, serif=False, bold=True)
        self.f_md = load_eva_font(24, serif=False, bold=True)
        self.f_lg = load_eva_font(36, serif=True, bold=True)

    def handle_event(self, ui_event: pygame.event.Event) -> None:
        if ui_event.type == pygame.MOUSEMOTION:
            mx, my = ui_event.pos
            self.hovered = ""
            for bid, r in self.buttons:
                if r.collidepoint(mx, my):
                    self.hovered = bid
                    break
        elif ui_event.type == pygame.MOUSEBUTTONDOWN and ui_event.button == 1:
            mx, my = ui_event.pos
            for bid, r in self.buttons:
                if r.collidepoint(mx, my):
                    self._activate(bid)
                    return
        elif ui_event.type == pygame.KEYDOWN and ui_event.key == pygame.K_ESCAPE:
            self.finished = True

    def _activate(self, bid: str) -> None:
        self.sound.play("vn_choice", 0.05)
        if bid == "back":
            self.finished = True
        elif bid == "tab_sched":
            self.tab = "schedule"
        elif bid == "tab_work":
            self.tab = "workshop"
        elif bid == "launch":
            self.launch_sortie = True
            self.finished = True
        elif bid.startswith("act:"):
            if self.day > 7:
                self.event_speaker = "葛城ミサト"
                self.event_text = "「7日間の準備は完了よ！『最終決戦へ出撃』を押して第10の使徒を迎撃して！」"
                return
            ak = bid.split(":")[1]
            if ak == "rei":
                self.buffs.rei_bond += 1
                self.buffs.sync_bonus += 4.0
                self.mp_points += 1
                self.event_char = "rei"
            elif ak == "asuka":
                self.buffs.asuka_bond += 1
                self.buffs.sync_bonus += 3.0
                self.mp_points += 1
                self.event_char = "asuka"
            elif ak == "misato":
                self.buffs.misato_bond += 1
                self.buffs.sync_bonus += 3.0
                self.mp_points += 1
                self.event_char = "misato"
            else:
                self.buffs.sync_bonus += 8.0
                self.mp_points += 2
                self.event_char = "misato"
            sp, tx = random.choice(self.EVENT_LINES[ak])
            self.event_speaker, self.event_text = sp, tx
            self.slot += 1
            if self.slot >= 2:
                self.slot = 0
                self.day += 1
        elif bid.startswith("mod:"):
            mk = bid.split(":")[1]
            mods = self.archive.get_hangar_modules()
            if mk in mods:
                return
            cost = next((c for k, _n, c, _d in HANGAR_MODULES if k == mk), 2)
            if self.mp_points < cost:
                self.event_speaker = "赤木リツコ"
                self.event_text = f"「改装P不足ね。この換装には {cost} MP 必要よ（現在 {self.mp_points} MP）。」"
                return
            self.mp_points -= cost
            self.archive.unlock_hangar_module(mk)
            self.sound.play("unit_switch", 0.06)
            self.event_speaker = "赤木リツコ"
            self.event_text = "「武装モジュールの常設換装完了よ。全3D戦闘で強化効果が発揮されるわ。」"
        elif bid.startswith("paint:"):
            pk = bid.split(":")[1]
            self.archive.set_hangar_paint(pk)
            self.sound.play("unit_switch", 0.06)

    def update(self, dt: float) -> None:
        self.elapsed += dt
        self.eva_anim.update(dt, self.elapsed, 0.0, 0.0, True, 0.0, False, 0.0, "rifle", 0.0, False)

    def render_3d(self, renderer: Renderer3D) -> None:
        t = self.elapsed
        # Keep Hangar camera steady facing right showcase bay so the EVA NEVER rotates behind the left UI panel!
        cam_pos = vec3(-1.4, 7.6 + math.sin(t * 0.7) * 0.25, 17.6)
        view = mat4_look_at(cam_pos, vec3(-1.4, 6.2, 0.0), vec3(0.0, 1.0, 0.0))
        proj = mat4_perspective(48.0, self.aspect, 0.5, 320.0)
        renderer.begin_frame(view, proj, cam_pos, 0.0, 0.04, t, 0.0, CHAPTER_MAP_SPECS[4]["atmosphere"])
        renderer.draw_cel_mesh(self.env_meshes["ground_ep3"], np.identity(4, dtype=np.float32), outline_width=0.0, fog_density=0.004)
        renderer.draw_cel_mesh(self.env_meshes["nerv_launch_hatch"], mat4_trs((3.8, 0.0, 0.0), scale=(0.55, 0.8, 0.55)), outline_width=0.04)
        renderer.draw_ground_shadow(3.8, 0.0, 4.8, alpha=0.52)

        # Live 360° Turntable 3D Hangar EVA Preview locked cleanly inside right viewport (x = 700..1280)!
        paint_id = self.archive.get_hangar_paint()
        tint = next((c for k, _n, c in HANGAR_PAINTS if k == paint_id), (1.0, 1.0, 1.0))
        eva_mesh = self.eva_rig.get_mesh(self.selected_unit)
        old_tex = eva_mesh.texture_id
        eva_mesh.texture_id = self.unit_textures.get(self.selected_unit, old_tex)
        root = mat4_trs((3.8, 0.0, 0.0), (0.0, t * 0.65, 0.0))
        renderer.draw_cel_mesh(eva_mesh, root, tint=tint, outline_width=0.042, bone_mats=self.eva_anim.skin_mats)
        draw_eva_unit_attachments(renderer, self.selected_unit, root, self.eva_anim, self.eva_weapons, tint=tint)
        hand_m = root @ self.eva_anim.get_bone_world_matrix("RightHand")
        wpn = "eva08_twin_gun" if self.selected_unit == "eva08" else ("positron" if "yashima_cap" in self.archive.get_hangar_modules() else "rifle")
        renderer.draw_cel_mesh(self.eva_weapons[wpn], hand_m @ get_weapon_grip_matrix(wpn), outline_width=0.04)
        eva_mesh.texture_id = old_tex

    def render_hud(self, surf: pygame.Surface) -> None:
        surf.fill((0, 0, 0, 0))
        w, h = WINDOW_WIDTH, WINDOW_HEIGHT
        self.buttons = []

        # Left Sleek NERV Hangar / Calendar Panel
        panel = pygame.Surface((700, h), pygame.SRCALPHA)
        panel.fill((10, 8, 18, 226))
        surf.blit(panel, (0, 0))
        pygame.draw.line(surf, HUD_AMBER, (700, 0), (700, h), 3)

        day_lbl = f"DAY {min(self.day, 7)}/7・{'午前' if self.slot == 0 else '夕方'}" if self.day <= 7 else "出撃準備完了！"
        surf.blit(self.f_lg.render("決戦まであと7日・NERV格納庫", True, HUD_AMBER_BRIGHT), (32, 22))
        surf.blit(self.f_sm.render(f"{day_lbl}   |   改装P: {self.mp_points} MP   |   シンクロ率: {self.buffs.base_sync:.1f}%", True, HUD_CYAN), (34, 72))

        # Tabs: Schedule vs Workshop + Back
        for bid, rx, rw, txt, active in (
            ("tab_sched", 32, 200, "第3新東京市 日常", self.tab == "schedule"),
            ("tab_work", 244, 220, "武装換装 & 光学塗装", self.tab == "workshop"),
            ("back", 554, 118, "戻る [ESC]", False),
        ):
            r = pygame.Rect(rx, 108, rw, 38)
            self.buttons.append((bid, r))
            hov = (self.hovered == bid)
            pygame.draw.rect(surf, (66, 26, 16, 235) if active else ((32, 26, 46, 225) if hov else (18, 15, 28, 215)), r)
            pygame.draw.rect(surf, HUD_AMBER_BRIGHT if (active or hov) else HUD_AMBER, r, 2)
            t_s = self.f_sm.render(txt, True, HUD_WHITE)
            surf.blit(t_s, (r.centerx - t_s.get_width() // 2, r.y + 8))

        if self.tab == "schedule":
            for i, (ak, title, desc, col) in enumerate(self.ACTIVITIES):
                r = pygame.Rect(32, 164 + i * 68, 640, 58)
                self.buttons.append((f"act:{ak}", r))
                hov = (self.hovered == f"act:{ak}")
                pygame.draw.rect(surf, (28, 22, 42, 235) if hov else (18, 14, 28, 215), r)
                pygame.draw.rect(surf, HUD_WHITE if hov else col, r, 3 if hov else 2)
                surf.blit(self.f_md.render(title, True, col), (r.x + 18, r.y + 6))
                surf.blit(self.f_xs.render(desc, True, HUD_WHITE), (r.x + 18, r.y + 34))
        else:
            # Weapon Modules
            owned = self.archive.get_hangar_modules()
            for i, (mk, name, cost, desc) in enumerate(HANGAR_MODULES):
                r = pygame.Rect(32, 162 + i * 54, 640, 46)
                self.buttons.append((f"mod:{mk}", r))
                is_own = mk in owned
                hov = (self.hovered == f"mod:{mk}")
                pygame.draw.rect(surf, (18, 44, 30, 230) if is_own else ((32, 26, 48, 230) if hov else (18, 14, 28, 215)), r)
                pygame.draw.rect(surf, HUD_GREEN if is_own else (HUD_WHITE if hov else HUD_CYAN), r, 2)
                st = "換装済 [OK]" if is_own else f"換装 ({cost} MP)"
                surf.blit(self.f_sm.render(f"{name}  ―  {desc}", True, HUD_WHITE), (r.x + 14, r.y + 11))
                ss = self.f_xs.render(st, True, HUD_GREEN if is_own else HUD_AMBER_BRIGHT)
                surf.blit(ss, (r.right - ss.get_width() - 14, r.y + 13))

            # Paint Presets row!
            surf.blit(self.f_xs.render("光学塗装プリセット（右側の3D機体にリアルタイム反映）：", True, HUD_AMBER_BRIGHT), (34, 384))
            cur_paint = self.archive.get_hangar_paint()
            for j, (pk, pname, _rgb) in enumerate(HANGAR_PAINTS):
                pr = pygame.Rect(32 + j * 162, 408, 152, 38)
                self.buttons.append((f"paint:{pk}", pr))
                sel = (pk == cur_paint)
                pygame.draw.rect(surf, (58, 26, 18, 235) if sel else (18, 16, 30, 215), pr)
                pygame.draw.rect(surf, HUD_AMBER_BRIGHT if sel else HUD_AMBER, pr, 2)
                ps = self.f_xs.render(pname, True, HUD_WHITE)
                surf.blit(ps, (pr.centerx - ps.get_width() // 2, pr.y + 9))

        # Mini Galgame Character Dialogue Box at Bottom Left
        dbox = pygame.Rect(32, 460, 640, 150)
        pygame.draw.rect(surf, (16, 12, 26, 235), dbox)
        pygame.draw.rect(surf, HUD_AMBER, dbox, 2)
        port = self.portraits.get(self.event_char)
        text_x = dbox.x + 18
        if port is not None:
            surf.blit(port, (dbox.x + 8, dbox.bottom - port.get_height() + 40))
            text_x = dbox.x + port.get_width() + 20
        surf.blit(self.f_md.render(self.event_speaker, True, HUD_AMBER_BRIGHT), (text_x, dbox.y + 14))
        # Wrap line cleanly so dialogue stays comfortably inside box
        max_chars = 21
        l1, l2 = self.event_text[:max_chars], self.event_text[max_chars:max_chars * 2]
        surf.blit(self.f_sm.render(l1, True, HUD_WHITE), (text_x, dbox.y + 52))
        if l2:
            surf.blit(self.f_sm.render(l2, True, HUD_WHITE), (text_x, dbox.y + 82))
        bond_line = f"現在の絆レベル   レイ:{self.buffs.rei_bond}   アスカ:{self.buffs.asuka_bond}   ミサト:{self.buffs.misato_bond}"
        surf.blit(self.f_xs.render(bond_line, True, HUD_CYAN), (text_x, dbox.bottom - 28))

        # Primary Launch Sortie Button!
        lrect = pygame.Rect(32, 628, 640, 58)
        self.buttons.append(("launch", lrect))
        lhov = (self.hovered == "launch")
        pygame.draw.rect(surf, (150, 24, 30, 240) if lhov else (96, 16, 24, 230), lrect)
        pygame.draw.rect(surf, HUD_AMBER_BRIGHT if lhov else HUD_RED, lrect, 3)
        lt = self.f_md.render(">>  7日間の絆と格納庫武装で・最終決戦へ出撃！", True, HUD_WHITE)
        surf.blit(lt, (lrect.centerx - lt.get_width() // 2, lrect.y + 14))
