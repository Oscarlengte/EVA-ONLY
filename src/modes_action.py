"""Three Action-Packed New Evangelion Modes (V6):
1. SahaquielRunScene  — Supersonic Tokyo-3 Highway Sprint + Iconic 3-EVA Barehanded Sahaquiel Catch QTE!
2. SquadBossRushScene — True 3-EVA Simultaneous AI Co-Op 4-Stage Boss Rush (EVA-01 + EVA-00 + EVA-02 on field!)
3. PlayAsAngelScene   — Play AS Ramiel (6th Angel) or Zeruel (10th Angel) to Demolish Tokyo-3 & Defeat NERV EVAs!
"""

from __future__ import annotations

from dataclasses import dataclass
import math
import random
import numpy as np
import pygame

from src.animator import EvaAnimator, SkinnedRig
from src.audio import SoundEngine
from src.combat import ANGEL_SPECS, BeamFX, CrossExplosion, Particle, Projectile, SpearProjectile
from src.meshes import draw_eva_unit_attachments, get_weapon_grip_matrix
from src.config import (
    ARENA_RADIUS,
    EVA_UNITS,
    GRAVITY,
    HUD_AMBER,
    HUD_AMBER_BRIGHT,
    HUD_CYAN,
    HUD_GREEN,
    HUD_PANEL_BG,
    HUD_RED,
    HUD_WHITE,
    PLAYER_DASH_SPEED,
    PLAYER_JUMP_VELOCITY,
    PLAYER_MAX_HP,
    PLAYER_WALK_SPEED,
    WINDOW_HEIGHT,
    WINDOW_WIDTH,
)
from src.engine3d import Renderer3D
from src.hud import draw_hex_polygon, draw_octagon, load_eva_font
from src.input_sys import SCAN_A, SCAN_D, SCAN_F, SCAN_G, SCAN_Q, SCAN_S, SCAN_W
from src.maps import CHAPTER_MAP_SPECS, generate_chapter_map
from src.math3d import (
    mat4_look_at,
    mat4_look_direction,
    mat4_perspective,
    mat4_translate,
    mat4_trs,
    normalize,
    vec3,
)


# ===========================================================================
# MODE A: 8TH ANGEL SAHAQUIEL — SUPERSONIC HIGHWAY SPRINT + 3-EVA CATCH QTE!
# ===========================================================================

@dataclass(eq=False)
class HighwayHazard:
    lane: int        # -1, 0, +1
    z_dist: float    # distance ahead of EVA (>0 ahead, <=0 passed)
    kind: str        # "barrier" | "shard" | "boost"
    alive: bool = True


class SahaquielRunScene:
    """Rebuild 2.0 Iconic Setpiece: Break the sound barrier across Tokyo-3 & catch descending 8th Angel Sahaquiel!"""

    LANE_X = (-9.0, 0.0, 9.0)

    def __init__(
        self,
        eva_rig: SkinnedRig,
        unit_textures: dict[str, int | None],
        eva_weapons: dict,
        env_meshes: dict,
        sound: SoundEngine,
        active_unit: str = "eva01",
        archive=None,
    ) -> None:
        self.eva_rig = eva_rig
        self.unit_textures = unit_textures
        self.eva_weapons = eva_weapons
        self.env_meshes = env_meshes
        self.sound = sound
        self.archive = archive
        self.active_unit = active_unit if active_unit in EVA_UNITS else "eva01"

        self.anim_01 = EvaAnimator(eva_rig)
        self.anim_00 = EvaAnimator(eva_rig)
        self.anim_02 = EvaAnimator(eva_rig)
        self.map_spec = CHAPTER_MAP_SPECS[1]

        self.aspect = 1280.0 / 720.0
        self.elapsed = 0.0
        # Smooth 5-stage sequence: sprint -> approach_transition -> catch_qte -> core_pierce -> pierce_climax -> victory | defeat
        self.phase = "sprint"
        self.finished = False
        self.victory_elapsed = 0.0

        # Supersonic Sprint Stats
        self.distance_left = 1850.0  # meters to drop point!
        self.time_left = 28.0        # seconds before Sahaquiel impact!
        self.speed = 68.0            # m/s (boosts up to 135 m/s = Mach 1.8!)
        self.lane = 1                # 0, 1, 2
        self.player_x = 0.0
        self.player_y = 0.0
        self.player_vy = 0.0
        self.turbo_energy = 100.0
        self.turbo_active = False
        self.slash_timer = 0.0
        self.scroll_z = 0.0
        self.score = 0
        self.hits_taken = 0
        self.cam_shake = 0.0

        # Smooth Transition & 3-EVA Animated Catch / Climax Pierce State!
        self.trans_timer = 0.0
        self.trans_dur = 1.95
        self.eva01_pos = vec3(0.0, 0.0, 0.0)
        self.eva00_pos = vec3(-56.0, 0.0, 24.0)
        self.eva02_pos = vec3(56.0, 0.0, 24.0)
        self.eva00_stride = 0.0
        self.eva02_stride = 0.0
        self.catch_progress = 42.0   # push to 100% by mashing SPACE / Left-Click!
        self.catch_surge = 0.0       # surges 0..1 on every mash so all 3 EVAs visibly heave upward!
        self.catch_timer = 11.0
        self.pierce_timer = 0.0      # 1.15s cinematic rocket plunge before Finisher CG!
        self.particles: list[Particle] = []
        self.crosses: list[CrossExplosion] = []
        self.banner = "第8の使徒・サハクィエル超音速迎撃戦！A/D:移動・SPACE:跳躍・SHIFT:加速 ― 着弾予定地へ急げ！"
        self.banner_timer = 4.5

        # Generate dense procedural highway course
        self.hazards: list[HighwayHazard] = []
        rng = random.Random(808)
        z = 75.0
        while z < 1780.0:
            kind = rng.choices(["barrier", "shard", "boost"], weights=[0.42, 0.36, 0.22])[0]
            lane = rng.randint(0, 2)
            self.hazards.append(HighwayHazard(lane=lane, z_dist=z, kind=kind))
            if kind == "barrier" and rng.random() < 0.42:
                # Dual barrier forcing clean jump or open 3rd lane!
                lane2 = (lane + rng.choice([1, 2])) % 3
                self.hazards.append(HighwayHazard(lane=lane2, z_dist=z, kind="barrier"))
            z += rng.uniform(34.0, 56.0)

        self.f_xs = load_eva_font(15, serif=False, bold=True)
        self.f_sm = load_eva_font(19, serif=False, bold=True)
        self.f_md = load_eva_font(26, serif=False, bold=True)
        self.f_lg = load_eva_font(44, serif=True, bold=True)
        self.sound.play("nerv_alarm", 0.4)
        self.sound.start_battle_bgm()

    def handle_event(self, ui_event: pygame.event.Event) -> None:
        if self.phase in ("victory", "defeat"):
            if ui_event.type in (pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN):
                self.finished = True
            return

        if self.phase == "sprint":
            if ui_event.type == pygame.KEYDOWN:
                sc = getattr(ui_event, "scancode", 0)
                if ui_event.key in (pygame.K_a, pygame.K_LEFT) or sc == SCAN_A:
                    self.lane = max(0, self.lane - 1)
                    self.sound.play("dash", 0.08)
                elif ui_event.key in (pygame.K_d, pygame.K_RIGHT) or sc == SCAN_D:
                    self.lane = min(2, self.lane + 1)
                    self.sound.play("dash", 0.08)
                elif ui_event.key == pygame.K_SPACE and self.player_y <= 0.05:
                    self.player_vy = 34.0
                    self.sound.play("jump", 0.08)
                elif ui_event.key in (pygame.K_f, pygame.K_q) or sc in (SCAN_F, SCAN_Q):
                    self._trigger_slash()
            elif ui_event.type == pygame.MOUSEBUTTONDOWN and ui_event.button == 1:
                self._trigger_slash()

        elif self.phase == "catch_qte":
            if (ui_event.type == pygame.KEYDOWN and ui_event.key in (pygame.K_SPACE, pygame.K_e, pygame.K_f)) or (
                ui_event.type == pygame.MOUSEBUTTONDOWN and ui_event.button == 1
            ):
                self.catch_progress = min(100.0, self.catch_progress + 7.5)
                self.catch_surge = 1.0  # Visibly heaves all 3 EVAs' legs & overhead arms upward!
                self.score += 180
                self.cam_shake = max(self.cam_shake, 0.58)
                self.sound.play("at_block", 0.08)
                for ex in (-11.5, 0.0, 11.5):
                    self._spawn_dust(vec3(ex, 0.6, -4.0), 6, (1.0, 0.72, 0.24, 0.95), 24.0)
                if self.catch_progress >= 100.0:
                    self.phase = "core_pierce"
                    self.banner = "零号機・弐号機がA.T.フィールドをこじ開けた！「コアを貫け！」[F / 左クリック / G]！！"
                    self.banner_timer = 5.0
                    self.sound.play("at_break", 0.1)

        elif self.phase == "core_pierce":
            if (ui_event.type == pygame.KEYDOWN and ui_event.key in (pygame.K_f, pygame.K_g, pygame.K_SPACE)) or (
                ui_event.type == pygame.MOUSEBUTTONDOWN and ui_event.button == 1
            ):
                self.phase = "pierce_climax"
                self.pierce_timer = 0.0
                self.sound.play("jump", 0.05)
                self.sound.play("knife", 0.05)
                self.banner = "初号機、跳躍――プログレッシブ・ナイフで第8の使徒のコアを貫く！！"
                self.banner_timer = 2.0

    def _spawn_dust(self, origin: np.ndarray, count: int, color, speed: float = 18.0) -> None:
        for _ in range(count):
            d = normalize(vec3(random.uniform(-1, 1), random.uniform(0.15, 1.0), random.uniform(-1, 1)))
            life = random.uniform(0.24, 0.52)
            self.particles.append(Particle(origin.copy(), d * speed * random.uniform(0.4, 1.1), random.uniform(0.35, 0.85), color, life, life))

    def _trigger_slash(self) -> None:
        self.slash_timer = 0.28
        self.sound.play("knife", 0.08)
        for h in self.hazards:
            if h.alive and h.kind == "shard" and h.lane == self.lane and -4.0 <= h.z_dist <= 26.0:
                h.alive = False
                self.score += 420
                self.turbo_energy = min(100.0, self.turbo_energy + 22.0)
                self.crosses.append(CrossExplosion(vec3(self.LANE_X[h.lane], 1.5, -h.z_dist), 14.0, (1.0, 0.55, 0.15, 0.95), 0.5, 0.5))
                self.sound.play("knife_hit", 0.05)

    def _complete_victory(self) -> None:
        self.phase = "victory"
        self.victory_elapsed = 0.0
        self.score += int(self.time_left * 300) + 4500 - self.hits_taken * 250
        self.score = max(1200, self.score)
        self.sound.play("cross_explosion", 0.08)
        self.crosses.append(CrossExplosion(vec3(0.0, 2.0, -14.0), 95.0, (1.0, 0.28, 0.16, 0.98), 3.0, 3.0))
        self.crosses.append(CrossExplosion(vec3(0.0, 4.0, -14.0), 62.0, (1.0, 0.92, 0.72, 0.98), 2.2, 2.2))
        if self.archive:
            self.archive.record_mode_score("sahaquiel", self.score, self.get_grade())
            self.archive.unlock_cg("cg_finisher_trinity")

    def get_grade(self) -> str:
        if self.score >= 11000 and self.hits_taken <= 1:
            return "SSS"
        if self.score >= 8200:
            return "S"
        if self.score >= 5500:
            return "A"
        return "B"

    def update(self, dt: float, keys, action_input=None) -> None:
        dt = min(dt, 0.05)
        self.elapsed += dt
        self.cam_shake = max(0.0, self.cam_shake - dt * 2.5)
        self.slash_timer = max(0.0, self.slash_timer - dt)
        if self.banner_timer > 0.0:
            self.banner_timer = max(0.0, self.banner_timer - dt)
        self.crosses = [c for c in self.crosses if (setattr(c, "life", c.life - dt) or True) and c.life > 0.0]
        kept_p = []
        for pt in self.particles:
            pt.life -= dt
            if pt.life > 0.0:
                pt.pos = pt.pos + pt.vel * dt
                pt.vel[1] -= 22.0 * dt
                kept_p.append(pt)
        self.particles = kept_p

        if self.phase == "victory":
            self.victory_elapsed += dt
            return
        if self.phase == "defeat":
            return

        if self.phase == "sprint":
            self.time_left = max(0.0, self.time_left - dt)
            want_turbo = (action_input.is_action_held("dash", keys) if action_input else bool(keys[pygame.K_LSHIFT]))
            if want_turbo and self.turbo_energy > 4.0:
                self.turbo_active = True
                self.turbo_energy = max(0.0, self.turbo_energy - 34.0 * dt)
                target_spd = 132.0
            else:
                self.turbo_active = False
                self.turbo_energy = min(100.0, self.turbo_energy + 14.0 * dt)
                target_spd = 78.0
            self.speed += (target_spd - self.speed) * min(1.0, dt * 4.5)
            dz = self.speed * dt
            self.distance_left = max(0.0, self.distance_left - dz)
            self.scroll_z = (self.scroll_z + dz) % 44.0
            self.score += int(dz * 1.4)

            # Smooth lane glide + jump physics
            tx = self.LANE_X[self.lane]
            self.player_x += (tx - self.player_x) * min(1.0, dt * 15.0)
            self.player_vy -= GRAVITY * 1.15 * dt
            self.player_y += self.player_vy * dt
            if self.player_y <= 0.0:
                self.player_y = 0.0
                self.player_vy = 0.0

            # Hazard checks
            for h in self.hazards:
                if not h.alive:
                    continue
                h.z_dist -= dz
                if -2.5 <= h.z_dist <= 3.5 and abs(self.player_x - self.LANE_X[h.lane]) < 3.6:
                    h.alive = False
                    if h.kind == "boost":
                        self.speed = min(145.0, self.speed + 32.0)
                        self.turbo_energy = min(100.0, self.turbo_energy + 35.0)
                        self.score += 500
                        self.sound.play("unit_switch", 0.08)
                        self.banner = "「逃げちゃダメだ！」音速突破！！MACH 1.8 到達！"
                        self.banner_timer = 1.4
                    elif h.kind == "barrier":
                        if self.player_y > 3.2 or self.turbo_active:
                            self.score += 260
                            if self.turbo_active:
                                self.crosses.append(CrossExplosion(vec3(self.player_x, 1.0, 0.0), 12.0, (1.0, 0.55, 0.15, 0.9), 0.4, 0.4))
                                self.sound.play("building_collapse", 0.15)
                        else:
                            self.speed = max(44.0, self.speed * 0.52)
                            self.hits_taken += 1
                            self.cam_shake = 0.9
                            self.sound.play("hit", 0.1)
                            self.banner = "障害物に接触・大幅減速！SPACEで跳躍、またはSHIFTで突破せよ！"
                            self.banner_timer = 1.4
                    elif h.kind == "shard":
                        if self.slash_timer > 0.0 or self.turbo_active:
                            self.score += 380
                            self.sound.play("knife_hit", 0.08)
                        else:
                            self.speed = max(46.0, self.speed * 0.62)
                            self.hits_taken += 1
                            self.cam_shake = 0.8
                            self.sound.play("hit", 0.1)

            self.anim_01.update(dt, self.elapsed, self.speed * 0.5, self.elapsed * (15.0 if self.turbo_active else 11.0), self.player_y <= 0.1, 0.15 if self.turbo_active else 0.0, False, self.slash_timer, "knife", 0.0, self.turbo_active)

            if self.distance_left <= 0.0:
                self.phase = "approach_transition"
                self.trans_timer = 0.0
                self.eva01_pos = vec3(self.player_x, self.player_y, 6.0)
                self.eva00_pos = vec3(-58.0, 0.0, 22.0)
                self.eva02_pos = vec3(58.0, 0.0, 22.0)
                self.sound.play("dash", 0.08)
                self.banner = "初号機、着弾予定地へ緊急制動！零号機・弐号機が左右から合流・三機連携キャッチ態勢！！"
                self.banner_timer = 2.4
            elif self.time_left <= 0.0:
                self.phase = "defeat"
                self.sound.play("cross_explosion", 0.1)
                if self.archive:
                    self.archive.record_mode_score("sahaquiel", self.score, "FAIL")

        elif self.phase == "approach_transition":
            self.trans_timer += dt
            p = min(1.0, self.trans_timer / self.trans_dur)
            ease = 1.0 - (1.0 - p) ** 3
            decel = max(0.0, 1.0 - p * 1.4)
            self.scroll_z = (self.scroll_z + self.speed * decel * dt) % 44.0

            self.eva01_pos = vec3(self.player_x * (1.0 - ease), max(0.0, self.player_y * (1.0 - ease)), 6.0 - 10.0 * ease)
            self.eva00_pos = vec3(-58.0 + 46.5 * ease, math.sin(min(1.0, p * 1.15) * math.pi) * 6.0 if p < 0.85 else 0.0, 22.0 - 26.0 * ease)
            self.eva02_pos = vec3(58.0 - 46.5 * ease, math.sin(min(1.0, p * 1.15) * math.pi) * 7.5 if p < 0.85 else 0.0, 22.0 - 26.0 * ease)
            self.eva00_stride += dt * 13.0
            self.eva02_stride += dt * 14.0

            if p < 0.72:
                self._spawn_dust(self.eva01_pos + vec3(0, 0.5, 1.0), 3, (1.0, 0.65, 0.22, 0.92), 20.0)
                self.anim_01.update(dt, self.elapsed, 0.0, 0.0, True, 0.0, False, 0.0, "knife", 0.0, False, special_pose="skid_brake")
                self.anim_00.update(dt, self.elapsed, 34.0, self.eva00_stride, self.eva00_pos[1] < 0.2, 0.1, False, 0.0, "rifle", 0.0, False)
                self.anim_02.update(dt, self.elapsed, 36.0, self.eva02_stride, self.eva02_pos[1] < 0.2, 0.1, False, 0.0, "knife", 0.0, False)
            else:
                self.cam_shake = max(self.cam_shake, 0.45)
                for anim in (self.anim_01, self.anim_00, self.anim_02):
                    anim.update(dt, self.elapsed, 0.0, 0.0, True, 0.0, False, 0.0, "knife", 0.0, False, special_pose="sky_catch", special_param=0.35)

            if self.trans_timer >= self.trans_dur:
                self.phase = "catch_qte"
                self.eva01_pos = vec3(0.0, 0.0, -4.0)
                self.eva00_pos = vec3(-11.5, 0.0, -4.0)
                self.eva02_pos = vec3(11.5, 0.0, -4.0)
                self.catch_progress = 42.0
                self.catch_surge = 0.5
                self.catch_timer = 11.0
                self.sound.play("at_deploy", 0.1)
                self.banner = "「A.T.フィールド全開！」[SPACE / 左クリック] 連打でサハクィエルを受け止めろ！！"
                self.banner_timer = 5.0

        elif self.phase == "catch_qte":
            self.catch_timer -= dt
            self.catch_surge = max(0.0, self.catch_surge - dt * 3.4)
            self.catch_progress = max(0.0, self.catch_progress - 17.5 * dt)
            strain = min(1.0, self.catch_surge * 0.7 + (self.catch_progress / 100.0) * 0.45)
            for anim in (self.anim_01, self.anim_00, self.anim_02):
                anim.update(dt, self.elapsed, 0.0, 0.0, True, 0.0, False, 0.0, "knife", 0.0, True, special_pose="sky_catch", special_param=strain)
            if random.random() < 0.45:
                ex = random.choice((-11.5, 0.0, 11.5))
                self._spawn_dust(vec3(ex, 0.4, -4.0), 2, (1.0, 0.62, 0.22, 0.85), 16.0)
            if self.catch_timer <= 0.0 or self.catch_progress <= 0.0:
                self.phase = "defeat"
                self.sound.play("cross_explosion", 0.1)
                if self.archive:
                    self.archive.record_mode_score("sahaquiel", self.score, "FAIL")

        elif self.phase == "core_pierce":
            self.catch_timer -= dt
            self.anim_00.update(dt, self.elapsed, 0.0, 0.0, True, 0.0, False, 0.0, "rifle", 0.0, True, special_pose="tear_at", special_param=0.65)
            self.anim_02.update(dt, self.elapsed, 0.0, 0.0, True, 0.0, False, 0.0, "knife", 0.0, True, special_pose="tear_at", special_param=0.65)
            self.anim_01.update(dt, self.elapsed, 0.0, 0.0, True, 0.0, False, 0.0, "knife", 0.0, True, special_pose="skid_brake")

        elif self.phase == "pierce_climax":
            self.pierce_timer += dt
            p = min(1.0, self.pierce_timer / 1.15)
            ease = 1.0 - (1.0 - p) ** 2
            self.eva01_pos = vec3(0.0, ease * 24.5, -4.0 - ease * 5.0)
            self.anim_00.update(dt, self.elapsed, 0.0, 0.0, True, 0.0, False, 0.0, "rifle", 0.0, True, special_pose="tear_at", special_param=1.0)
            self.anim_02.update(dt, self.elapsed, 0.0, 0.0, True, 0.0, False, 0.0, "knife", 0.0, True, special_pose="tear_at", special_param=1.0)
            self.anim_01.update(dt, self.elapsed, 0.0, 0.0, False, 0.0, False, 0.0, "knife", 0.0, True, special_pose="sky_pierce")
            self._spawn_dust(self.eva01_pos + vec3(0, 6.0, 0), 3, (1.0, 0.35, 0.16, 0.96), 28.0)
            if p >= 1.0:
                self._complete_victory()

    def render_3d(self, renderer: Renderer3D) -> None:
        t = self.elapsed
        shake = vec3(random.uniform(-1, 1), random.uniform(-1, 1), 0.0) * self.cam_shake
        if self.phase == "sprint":
            cam_pos = vec3(self.player_x * 0.55, 11.5 + self.player_y * 0.35, 22.0) + shake
            look = vec3(self.player_x * 0.25, 10.5, -65.0)
            fov = 68.0 if self.turbo_active else 58.0
        elif self.phase == "approach_transition":
            p = min(1.0, self.trans_timer / self.trans_dur)
            e = p * p * (3.0 - 2.0 * p)
            cam_pos = vec3(self.player_x * 0.55 * (1.0 - e) + math.sin(t * 0.6) * 5.0 * e, 11.5 * (1.0 - e) + 6.8 * e, 22.0 + 11.0 * e) + shake
            look = vec3(0.0, 10.5 * (1.0 - e) + 18.5 * e, -65.0 * (1.0 - e) - 8.0 * e)
            fov = 60.0 - 4.0 * e
        elif self.phase == "pierce_climax":
            cam_pos = vec3(math.sin(t * 1.4) * 10.0, 12.0 + self.eva01_pos[1] * 0.35, 28.0) + shake
            look = vec3(0.0, 14.0 + self.eva01_pos[1] * 0.55, -8.0)
            fov = 54.0
        else:
            cam_pos = vec3(math.sin(t * 0.7) * 9.0, 6.8, 33.0) + shake
            look = vec3(0.0, 18.5, -6.0)
            fov = 56.0
        view = mat4_look_at(cam_pos, look, vec3(0.0, 1.0, 0.0))
        proj = mat4_perspective(fov, self.aspect, 0.6, 520.0)
        renderer.begin_frame(view, proj, cam_pos, 0.0, 0.12 if self.phase != "sprint" else 0.04, t, 0.35 if self.turbo_active else 0.0, self.map_spec["atmosphere"])

        # Endless scrolling Tokyo-3 ground + mountains + streaking flanking skyscrapers!
        renderer.draw_cel_mesh(self.env_meshes["ground_ep1"], mat4_translate(0.0, 0.0, self.scroll_z - 22.0), outline_width=0.0, fog_density=0.0034)
        renderer.draw_cel_mesh(self.env_meshes["mountains_ep1"], np.identity(4, dtype=np.float32), outline_width=0.0, fog_density=0.0042)
        for i in range(-1, 8):
            bz = -i * 44.0 + self.scroll_z
            for sx, mk in ((-26.0, "tokyo3_fortress_tower"), (26.0, "building"), (-48.0, "tokyo3_twin_spire"), (48.0, "tokyo3_fortress_tower")):
                renderer.draw_cel_mesh(self.env_meshes[mk], mat4_trs((sx, -0.5, bz), scale=(20.0, 36.0 + (abs(i) % 3) * 8.0, 20.0)), tint=(0.86, 0.86, 0.96), outline_width=0.0)

        # Colossal Descending 8th Angel SAHAQUIEL looming overhead in the sunset sky!
        if self.phase != "victory":
            if self.phase == "sprint":
                prog = 1.0 - (self.distance_left / 1850.0)
                sah_y = 115.0 - prog * 68.0
                sah_z = -185.0 + prog * 130.0
                sah_sc = 2.6 + prog * 1.4
            elif self.phase == "approach_transition":
                p = min(1.0, self.trans_timer / self.trans_dur)
                sah_y = 47.0 - p * 23.0
                sah_z = -55.0 + p * 45.0
                sah_sc = 3.2 - p * 0.8
            else:
                push_y = (self.catch_progress / 100.0) * 10.0 + self.catch_surge * 2.2
                sah_y = 20.0 + push_y
                sah_z = -10.0
                sah_sc = 2.4
            renderer.draw_cel_mesh(
                self.env_meshes["sahaquiel"],
                mat4_trs((0.0, sah_y, sah_z), (0.18 if self.phase == "sprint" else 0.0, math.sin(t * 0.6) * 0.15, 0.0), (sah_sc, sah_sc, sah_sc)),
                emissive=0.28,
                outline_width=0.08,
            )

        old_tex = self.eva_rig.mesh.texture_id
        if self.phase == "sprint":
            # Highway Hazards & Speed Boost Gates
            for h in self.hazards:
                if not h.alive or not (-15.0 <= h.z_dist <= 190.0):
                    continue
                hx, hz = self.LANE_X[h.lane], -h.z_dist
                if h.kind == "barrier":
                    renderer.draw_cel_mesh(self.env_meshes["road_barrier"], mat4_trs((hx, 0.0, hz)), outline_width=0.05)
                elif h.kind == "shard":
                    renderer.draw_cel_mesh(self.env_meshes["angel_drone"], mat4_trs((hx, 4.2, hz), (t * 2.5, t * 3.0, 0.0), (1.35, 1.35, 1.35)), emissive=0.45, outline_width=0.06)
                else:
                    renderer.draw_at_field(mat4_trs((hx, 5.0, hz), scale=(4.5, 4.5, 1.0)), t * 2.0, 0.85, 0.0, (0.25, 0.95, 0.55))

            # Sprinting EVA + Mach Sonic Boom Ring!
            em = self.eva_rig.get_mesh(self.active_unit)
            em_old = em.texture_id
            em.texture_id = self.unit_textures.get(self.active_unit, em_old)
            root = mat4_trs((self.player_x, self.player_y, 0.0), (0.18 if self.turbo_active else 0.08, math.pi, 0.0))
            renderer.draw_cel_mesh(em, root, outline_width=0.042, bone_mats=self.anim_01.skin_mats)
            draw_eva_unit_attachments(renderer, self.active_unit, root, self.anim_01, self.eva_weapons)
            em.texture_id = em_old
            if self.turbo_active:
                renderer.draw_at_field(mat4_trs((self.player_x, self.player_y + 6.5, -2.5), scale=(6.8, 6.8, 1.0)), t * 3.0, 0.72, 0.4, (1.0, 0.58, 0.16))
        else:
            # ICONIC ANIMATED 3-EVA CATCH / TEAR A.T. FIELD / SKYWARD CORE PIERCE FORMATION!
            squad = [
                ("eva01", self.eva01_pos, self.anim_01),
                ("eva00", self.eva00_pos, self.anim_00),
                ("eva02", self.eva02_pos, self.anim_02),
            ]
            for uid, epos, anim in squad:
                em = self.eva_rig.get_mesh(uid)
                em_old = em.texture_id
                em.texture_id = self.unit_textures.get(uid, em_old)
                yaw_e = math.pi
                if self.phase == "approach_transition":
                    if uid == "eva00":
                        yaw_e = math.pi - 0.55 * (1.0 - min(1.0, self.trans_timer / self.trans_dur))
                    elif uid == "eva02":
                        yaw_e = math.pi + 0.55 * (1.0 - min(1.0, self.trans_timer / self.trans_dur))
                root = mat4_trs(epos, (0.0, yaw_e, 0.0))
                renderer.draw_cel_mesh(em, root, outline_width=0.042, bone_mats=anim.skin_mats)
                draw_eva_unit_attachments(renderer, uid, root, anim, self.eva_weapons)
                em.texture_id = em_old
                if uid == "eva01" and self.phase in ("core_pierce", "pierce_climax"):
                    hand_m = root @ anim.get_bone_world_matrix("RightHand")
                    renderer.draw_cel_mesh(self.eva_weapons["knife"], hand_m @ mat4_trs((0, -0.2, 0.1), (0.0, 0.0, 0.0), (1.35, 1.35, 1.35)), emissive=0.9, outline_width=0.04)
                if self.phase in ("catch_qte", "core_pierce", "pierce_climax") or (self.phase == "approach_transition" and self.trans_timer > self.trans_dur * 0.72):
                    spread = 5.5 if self.phase in ("core_pierce", "pierce_climax") else 0.0
                    at_x = epos[0] + (-spread if uid == "eva00" else (spread if uid == "eva02" else 0.0))
                    at_y = 14.5 + self.catch_surge * 1.6
                    if uid == "eva01" and self.phase == "pierce_climax":
                        continue
                    renderer.draw_at_field(mat4_trs((at_x, at_y, -7.0), (math.pi * 0.44, 0.0, 0.0), (9.5, 9.5, 1.0)), t * 2.2, 0.92, 0.45 + self.catch_surge * 0.4, EVA_UNITS[uid]["at_color"])
        self.eva_rig.mesh.texture_id = old_tex

        for pt in self.particles:
            s = pt.size * (pt.life / max(pt.max_life, 1e-4))
            renderer.draw_fx_mesh(self.env_meshes["sphere"], mat4_trs(pt.pos, scale=(s, s, s)), color=pt.color, additive=True)

        for cx in self.crosses:
            rat = cx.life / max(cx.max_life, 1e-4)
            s = cx.scale * (1.0 + (1.0 - rat) * 0.4)
            renderer.draw_fx_mesh(self.env_meshes["cross_pillar"], mat4_trs(cx.pos, (0.0, t * 0.4, 0.0), (s * 0.55, s, s * 0.55)), color=(cx.color[0], cx.color[1], cx.color[2], cx.color[3] * rat), additive=True)

    def render_hud(self, surf: pygame.Surface, finisher=None) -> None:
        surf.fill((0, 0, 0, 0))
        w, h = WINDOW_WIDTH, WINDOW_HEIGHT
        cx = w // 2
        if self.phase == "victory" and finisher is not None:
            finisher.render(
                surf,
                "cg_finisher_trinity",
                self.victory_elapsed,
                "三機連携キャッチ・使徒撃破",
                "第8の使徒・サハクィエル超音速迎撃戦 完遂",
                f"SCORE: {self.score:,}    |    残り時間: {self.time_left:.1f}s    |    被接触回数: {self.hits_taken}",
                rank=self.get_grade(),
            )
            return

        # Top telemetry strip
        pygame.draw.rect(surf, HUD_PANEL_BG, (24, 16, 340, 74))
        pygame.draw.rect(surf, HUD_AMBER, (24, 16, 340, 74), 2)
        mach = self.speed / 72.0
        surf.blit(self.f_md.render(f"MACH {mach:.2f}", True, HUD_RED if mach >= 1.5 else HUD_CYAN), (38, 18))
        pygame.draw.rect(surf, (24, 20, 34, 220), (38, 56, 310, 14))
        pygame.draw.rect(surf, HUD_AMBER_BRIGHT, (38, 56, int(310 * self.turbo_energy / 100.0), 14))
        surf.blit(self.f_xs.render("加速 [SHIFT]", True, HUD_WHITE), (225, 24))

        pygame.draw.rect(surf, HUD_PANEL_BG, (cx - 210, 16, 420, 74))
        pygame.draw.rect(surf, HUD_RED if self.time_left < 8 else HUD_AMBER_BRIGHT, (cx - 210, 16, 420, 74), 2)
        if self.phase == "sprint":
            surf.blit(self.f_md.render(f"目標まで: {int(self.distance_left):4d}m  残り: {self.time_left:04.1f}s", True, HUD_WHITE), (cx - 196, 22))
            prog = 1.0 - self.distance_left / 1850.0
            pygame.draw.rect(surf, (30, 18, 24, 220), (cx - 196, 58, 392, 14))
            pygame.draw.rect(surf, HUD_GREEN, (cx - 196, 58, int(392 * prog), 14))
        else:
            surf.blit(self.f_md.render("三機連携キャッチ迎撃！", True, HUD_AMBER_BRIGHT), (cx - 144, 26))

        pygame.draw.rect(surf, HUD_PANEL_BG, (w - 356, 16, 332, 74))
        pygame.draw.rect(surf, HUD_CYAN, (w - 356, 16, 332, 74), 2)
        surf.blit(self.f_md.render(f"SCORE: {self.score:,}", True, HUD_WHITE), (w - 342, 20))
        surf.blit(self.f_xs.render("A/D:移動 | SPACE:跳躍 | F:斬撃 | ESC", True, HUD_AMBER_BRIGHT), (w - 342, 56))

        if self.phase == "catch_qte":
            bw = 620
            pygame.draw.rect(surf, (14, 10, 24, 222), (cx - bw // 2, 594, bw, 92))
            pygame.draw.rect(surf, HUD_RED, (cx - bw // 2, 594, bw, 92), 3)
            q1 = self.f_md.render(f"[SPACE/左クリック] 連打で押し返せ！ ({self.catch_timer:.1f}s)", True, HUD_AMBER_BRIGHT)
            surf.blit(q1, (cx - q1.get_width() // 2, 604))
            pygame.draw.rect(surf, (36, 14, 18, 220), (cx - bw // 2 + 24, 648, bw - 48, 24))
            pygame.draw.rect(surf, HUD_CYAN if self.catch_progress > 70 else HUD_AMBER, (cx - bw // 2 + 24, 648, int((bw - 48) * self.catch_progress / 100.0), 24))
        elif self.phase == "core_pierce":
            q2 = self.f_lg.render("[F / 左クリック] コアを貫け！！", True, HUD_RED if int(self.elapsed * 8) % 2 == 0 else HUD_AMBER_BRIGHT)
            surf.blit(q2, (cx - q2.get_width() // 2, 530))

        if self.banner_timer > 0.0 and self.phase not in ("victory", "defeat"):
            bs = self.f_sm.render(self.banner, True, HUD_WHITE)
            bw2 = bs.get_width() + 36
            pygame.draw.rect(surf, (12, 10, 22, 215), (cx - bw2 // 2, 104, bw2, 36))
            pygame.draw.rect(surf, HUD_AMBER, (cx - bw2 // 2, 104, bw2, 36), 2)
            surf.blit(bs, (cx - bs.get_width() // 2, 110))

        if self.phase in ("victory", "defeat"):
            ov = pygame.Surface((w, h), pygame.SRCALPHA)
            ov.fill((8, 6, 16, 200))
            surf.blit(ov, (0, 0))
            t1 = self.f_lg.render(f"第8の使徒迎撃成功！ランク：{self.get_grade()}" if self.phase == "victory" else "迎撃失敗・第3新東京市壊滅", True, HUD_GREEN if self.phase == "victory" else HUD_RED)
            t2 = self.f_md.render(f"SCORE: {self.score:,}   |   残り時間: {self.time_left:.1f}s   |   被接触回数: {self.hits_taken}", True, HUD_WHITE)
            t3 = self.f_sm.render("クリックまたは任意のキーでメインメニューへ戻る", True, HUD_AMBER_BRIGHT)
            surf.blit(t1, (cx - t1.get_width() // 2, 226))
            surf.blit(t2, (cx - t2.get_width() // 2, 310))
            surf.blit(t3, (cx - t3.get_width() // 2, 388))


# ===========================================================================
# MODE B: 3-EVA SIMULTANEOUS AI CO-OP 4-STAGE BOSS RUSH!
# ===========================================================================

@dataclass(eq=False)
class AllyEvaAI:
    unit_id: str
    pos: np.ndarray
    yaw: float
    anim: EvaAnimator
    atk_cd: float = 1.2
    shield_timer: float = 0.0
    slash_timer: float = 0.0
    stride: float = 0.0


class SquadBossRushScene:
    """True 3-EVA Simultaneous Co-Op Boss Rush: EVA-01, EVA-00 (AI Shield/Positron), EVA-02 (AI Melee) vs 4 Bosses!"""

    STAGES = [
        (1, 1, "STAGE 1/4・第4の使徒 サキエル", 540.0, 180.0),
        (2, 2, "STAGE 2/4・第6の使徒 ラミエル", 650.0, 230.0),
        (1, 4, "STAGE 3/4・第7の使徒 イスラフェル", 680.0, 210.0),
        (4, 3, "FINAL 4/4・第10の使徒 ゼルエル", 880.0, 290.0),
    ]

    def __init__(
        self,
        eva_rig: SkinnedRig,
        unit_textures: dict[str, int | None],
        eva_weapons: dict,
        angel_meshes: dict,
        env_meshes: dict,
        sound: SoundEngine,
        active_unit: str = "eva01",
        archive=None,
    ) -> None:
        self.eva_rig = eva_rig
        self.unit_textures = unit_textures
        self.eva_weapons = eva_weapons
        self.angel_meshes = angel_meshes
        self.env_meshes = env_meshes
        self.sound = sound
        self.archive = archive
        self.active_unit = active_unit if active_unit in EVA_UNITS else "eva01"
        self.unit_spec = EVA_UNITS[self.active_unit]

        self.player_anim = EvaAnimator(eva_rig)
        self.allies: list[AllyEvaAI] = []
        self._rebuild_allies()

        self.aspect = 1280.0 / 720.0
        self.elapsed = 0.0
        self.stage_idx = 0
        self.score = 0
        self.finished = False
        self.victory = False
        self.defeat = False
        self.victory_elapsed = 0.0

        # Player State
        self.player_pos = vec3(0.0, 0.0, 42.0)
        self.player_vel = vec3(0.0, 0.0, 0.0)
        self.player_yaw = math.pi
        self.player_hp = PLAYER_MAX_HP
        self.on_ground = True
        self.stride_phase = 0.0
        self.dash_timer = 0.0
        self.dash_cd = 0.0
        self.dash_dir = vec3(0.0, 0.0, -1.0)
        self.rifle_cd = 0.0
        self.knife_cd = 0.0
        self.knife_swing = 0.0
        self.at_active = False
        self.at_energy = 100.0
        self.trinity_gauge = 45.0  # Press [G] at 100% -> 3-EVA TRINITY UNISON STRIKE!
        self.hurt_flash = 0.0
        self.invuln = 0.0

        # Camera
        self.cam_yaw = 0.0
        self.cam_pitch = 0.18
        self.cam_pos = vec3(0.0, 12.0, 62.0)
        self.cam_shake = 0.0
        self.view_mat = np.identity(4, dtype=np.float32)
        self.proj_mat = mat4_perspective(58.0, self.aspect, 0.6, 440.0)

        self.projectiles: list[Projectile] = []
        self.beams: list[BeamFX] = []
        self.crosses: list[CrossExplosion] = []
        self.banner = ""
        self.banner_timer = 0.0

        self.f_xs = load_eva_font(14, serif=False, bold=True)
        self.f_sm = load_eva_font(18, serif=False, bold=True)
        self.f_md = load_eva_font(24, serif=False, bold=True)
        self.f_lg = load_eva_font(42, serif=True, bold=True)

        self._load_stage(0)
        self.sound.start_battle_bgm()

    def _rebuild_allies(self) -> None:
        other_ids = [u for u in ("eva01", "eva00", "eva02") if u != self.active_unit]
        offsets = [vec3(-18.0, 0.0, 32.0), vec3(18.0, 0.0, 32.0)]
        self.allies = [
            AllyEvaAI(uid, off.copy(), math.pi, EvaAnimator(self.eva_rig))
            for uid, off in zip(other_ids, offsets)
        ]

    def _load_stage(self, idx: int) -> None:
        self.stage_idx = idx
        map_ep, boss_kind, title, bhp, bat = self.STAGES[idx]
        self.boss_kind = boss_kind
        self.stage_title = title
        self.map_spec = CHAPTER_MAP_SPECS[map_ep]
        self.buildings, self.map_props, self.power_cables = generate_chapter_map(map_ep, vec3(15.0, 0.0, 48.0))
        self.boss_pos = vec3(0.0, 18.0 if boss_kind == 2 else 0.0, -44.0)
        self.boss_hp = bhp
        self.boss_max_hp = bhp
        self.boss_at = bat
        self.boss_max_at = bat
        self.boss_ai_timer = 2.0
        self.boss_charging = False
        self.boss_hurt = 0.0
        self.projectiles.clear()
        self.player_hp = min(PLAYER_MAX_HP, self.player_hp + 35.0)
        self.banner = f"三機連携使徒連戦 ― {title} 襲来！ゲージ100%で [G] 三機ユニゾン必殺発動！"
        self.banner_timer = 3.4
        self.sound.play("nerv_alarm", 0.4)

    @property
    def boss_core(self) -> np.ndarray:
        return self.boss_pos + vec3(0.0, 0.0 if self.boss_kind == 2 else 8.5, 0.0)

    def handle_mouse_motion(self, dx: float, dy: float) -> None:
        if self.victory or self.defeat:
            return
        self.cam_yaw -= dx * 0.0032
        self.cam_pitch = max(-0.22, min(0.75, self.cam_pitch + dy * 0.0032))

    def switch_unit(self, uid: str) -> None:
        if uid not in EVA_UNITS or uid == self.active_unit:
            return
        self.active_unit = uid
        self.unit_spec = EVA_UNITS[uid]
        self._rebuild_allies()
        self.sound.play("unit_switch", 0.08)
        self.banner = f"操作機体切替：{self.unit_spec['name_cn']}（他2機はAI援護態勢へ移行！）"
        self.banner_timer = 2.0

    def trigger_knife(self) -> None:
        if self.knife_cd > 0.0 or self.victory or self.defeat:
            return
        self.knife_cd = 0.44
        self.knife_swing = 0.30
        self.sound.play("knife", 0.08)
        if float(np.linalg.norm(self.boss_core - (self.player_pos + vec3(0, 7.6, 0)))) < 24.0:
            self._dmg_boss(52.0 * self.unit_spec["knife_mult"], 74.0)
            self.trinity_gauge = min(100.0, self.trinity_gauge + 10.0)
            self.sound.play("knife_hit", 0.06)

    def trigger_trinity_unison(self) -> None:
        if self.trinity_gauge < 100.0 or self.victory or self.defeat:
            return
        self.trinity_gauge = 0.0
        self.sound.play("longinus_throw", 0.08)
        self.sound.play("positron_fire", 0.08)
        self.sound.stop("beam_charge", 80)
        self.boss_charging = False
        self.boss_at = 0.0
        self._dmg_boss(230.0, 9999.0)
        self.cam_shake = 1.6
        # Triple glowing beams from ALL 3 EVAs converging on the Boss core!
        for pos, col in [
            (self.player_pos + vec3(0, 8, 0), (0.72, 0.36, 1.0, 0.98)),
            (self.allies[0].pos + vec3(0, 8, 0), (0.30, 0.86, 1.0, 0.98)),
            (self.allies[1].pos + vec3(0, 8, 0), (1.0, 0.24, 0.24, 0.98)),
        ]:
            self.beams.append(BeamFX(pos, self.boss_core.copy(), 2.2, col, 0.72, 0.72))
        self.crosses.append(CrossExplosion(vec3(self.boss_pos[0], 0.0, self.boss_pos[2]), 62.0, (1.0, 0.35, 0.22, 0.98), 1.3, 1.3))
        self.banner = "三機連携必殺・TRINITY UNISON STRIKE！！初号機・零号機・弐号機 同時斉射！！"
        self.banner_timer = 2.8

    def _dmg_boss(self, hp_d: float, at_d: float) -> None:
        if self.boss_at > 0.0:
            self.boss_at = max(0.0, self.boss_at - at_d)
            self.boss_hp = max(0.0, self.boss_hp - hp_d * 0.25)
        else:
            self.boss_hp = max(0.0, self.boss_hp - hp_d)
            self.boss_hurt = 1.0
        self.score += int(hp_d * 4)

    def get_grade(self) -> str:
        if self.elapsed <= 135.0:
            return "SSS"
        if self.elapsed <= 185.0:
            return "S"
        return "A"

    def update(self, dt: float, keys, mouse_buttons, action_input=None) -> None:
        dt = min(dt, 0.05)
        self.elapsed += dt
        self.cam_shake = max(0.0, self.cam_shake - dt * 2.5)
        self.hurt_flash = max(0.0, self.hurt_flash - dt * 2.5)
        self.invuln = max(0.0, self.invuln - dt)
        self.rifle_cd = max(0.0, self.rifle_cd - dt)
        self.knife_cd = max(0.0, self.knife_cd - dt)
        self.knife_swing = max(0.0, self.knife_swing - dt)
        self.dash_cd = max(0.0, self.dash_cd - dt)
        self.boss_hurt = max(0.0, self.boss_hurt - dt * 4.0)
        if self.banner_timer > 0.0:
            self.banner_timer = max(0.0, self.banner_timer - dt)

        self.beams = [b for b in self.beams if (setattr(b, "life", b.life - dt) or True) and b.life > 0.0]
        self.crosses = [c for c in self.crosses if (setattr(c, "life", c.life - dt) or True) and c.life > 0.0]

        if self.victory or self.defeat:
            if self.victory:
                self.victory_elapsed += dt
            return

        # Player Movement
        fwd = vec3(-math.sin(self.cam_yaw), 0.0, -math.cos(self.cam_yaw))
        right = vec3(math.cos(self.cam_yaw), 0.0, -math.sin(self.cam_yaw))
        def held(act: str, kc: int) -> bool:
            return action_input.is_action_held(act, keys) if action_input else bool(keys[kc])

        mv = vec3(0.0, 0.0, 0.0)
        if held("forward", pygame.K_w):
            mv += fwd
        if held("backward", pygame.K_s):
            mv -= fwd
        if held("right", pygame.K_d):
            mv += right
        if held("left", pygame.K_a):
            mv -= right
        ml = float(np.linalg.norm(mv))
        if ml > 0.05:
            mv /= ml
        if held("dash", pygame.K_LSHIFT) and self.dash_cd <= 0.0:
            self.dash_timer = 0.22
            self.dash_cd = 0.9
            self.dash_dir = mv.copy() if ml > 0.05 else fwd.copy()
            self.sound.play("dash", 0.1)
        if self.dash_timer > 0.0:
            self.dash_timer -= dt
            self.player_vel[0] = self.dash_dir[0] * PLAYER_DASH_SPEED
            self.player_vel[2] = self.dash_dir[2] * PLAYER_DASH_SPEED
        else:
            spd = PLAYER_WALK_SPEED * self.unit_spec["speed_mult"]
            self.player_vel[0] += (mv[0] * spd - self.player_vel[0]) * min(1.0, dt * 11.0)
            self.player_vel[2] += (mv[2] * spd - self.player_vel[2]) * min(1.0, dt * 11.0)
        if held("jump", pygame.K_SPACE) and self.on_ground:
            self.player_vel[1] = PLAYER_JUMP_VELOCITY
            self.on_ground = False
            self.sound.play("jump", 0.1)
        self.player_vel[1] -= GRAVITY * dt
        self.player_pos = self.player_pos + self.player_vel * dt
        if self.player_pos[1] <= 0.0:
            self.player_pos[1] = 0.0
            self.player_vel[1] = 0.0
            self.on_ground = True
        r = math.hypot(self.player_pos[0], self.player_pos[2])
        if r > ARENA_RADIUS - 8.0:
            self.player_pos[0] *= (ARENA_RADIUS - 8.0) / r
            self.player_pos[2] *= (ARENA_RADIUS - 8.0) / r
        if ml > 0.1:
            self.player_yaw = math.atan2(mv[0], mv[2])
            self.stride_phase += dt * 10.0

        self.at_active = bool((mouse_buttons[2] or held("at_field", pygame.K_e)) and self.at_energy > 4.0)
        self.at_energy = max(0.0, self.at_energy - 24.0 * dt) if self.at_active else min(100.0, self.at_energy + 20.0 * dt)

        if mouse_buttons[0] and not self.at_active and self.rifle_cd <= 0.0:
            self.rifle_cd = 0.14
            self.sound.play("rifle", 0.05)
            orig = self.player_pos + vec3(0, 7.6, 0)
            d = normalize(self.boss_core - orig)
            self.player_yaw = math.atan2(d[0], d[2])
            self.projectiles.append(Projectile(orig + d * 3.5, d * 175.0, True, 15.0 * self.unit_spec["rifle_mult"], 1.1, (1.0, 0.86, 0.30, 0.98), 1.5))

        # SMART AI WINGMEN (2 OTHER LIVE 3D EVAs FIGHTING BESIDE YOU!)
        rei_shielding = False
        for ally in self.allies:
            ally.atk_cd -= dt
            ally.shield_timer = max(0.0, ally.shield_timer - dt)
            ally.slash_timer = max(0.0, ally.slash_timer - dt)
            if ally.unit_id == "eva00":
                # AI Rei stays near player and raises protective Blue A.T. Field when Boss charges + fires Positron assist!
                goal = self.player_pos + vec3(-11.0, 0.0, -8.0)
                if self.boss_charging:
                    ally.shield_timer = 1.6
                    rei_shielding = True
            elif ally.unit_id == "eva02":
                # AI Asuka aggressively flanks & slashes right at the Boss!
                ang = self.elapsed * 1.4
                goal = vec3(self.boss_pos[0] + math.cos(ang) * 14.0, 0.0, self.boss_pos[2] + math.sin(ang) * 14.0)
            else:
                # AI Shinji (EVA-01) orbits mid-range firing heavy Pallet bursts!
                ang = -self.elapsed * 0.9 + 1.2
                goal = vec3(self.boss_pos[0] + math.cos(ang) * 32.0, 0.0, self.boss_pos[2] + math.sin(ang) * 32.0)

            diff = goal - ally.pos
            diff[1] = 0.0
            dl = float(np.linalg.norm(diff))
            spd_a = 34.0 if ally.unit_id == "eva02" else 28.0
            if dl > 2.5:
                ally.pos = ally.pos + (diff / dl) * min(dl, spd_a * dt)
                ally.stride += dt * 9.5
            to_b = self.boss_core - (ally.pos + vec3(0, 7.6, 0))
            ally.yaw = math.atan2(to_b[0], to_b[2])

            if ally.atk_cd <= 0.0:
                if ally.unit_id == "eva02" and dl < 18.0:
                    ally.atk_cd = 1.15
                    ally.slash_timer = 0.30
                    self._dmg_boss(26.0, 48.0)
                    self.trinity_gauge = min(100.0, self.trinity_gauge + 5.0)
                    self.sound.play("knife_whoosh", 0.12)
                elif ally.unit_id == "eva00":
                    ally.atk_cd = 2.6
                    self._dmg_boss(34.0, 42.0)
                    self.trinity_gauge = min(100.0, self.trinity_gauge + 6.0)
                    self.beams.append(BeamFX(ally.pos + vec3(0, 8.0, 0), self.boss_core.copy(), 1.1, (0.30, 0.86, 1.0, 0.95), 0.34, 0.34))
                else:
                    ally.atk_cd = 0.95
                    self._dmg_boss(18.0, 22.0)
                    self.trinity_gauge = min(100.0, self.trinity_gauge + 4.0)
                    self.beams.append(BeamFX(ally.pos + vec3(0, 8.0, 0), self.boss_core.copy(), 0.55, (1.0, 0.85, 0.28, 0.95), 0.14, 0.14))

            ally.anim.update(dt, self.elapsed, spd_a if dl > 2.5 else 0.0, ally.stride, True, 0.0, ally.shield_timer > 0.0, ally.slash_timer, "knife" if ally.unit_id == "eva02" else "rifle", 0.0, False)

        # Boss AI
        self.boss_ai_timer -= dt
        to_p = self.player_pos - self.boss_pos
        to_pxz = vec3(to_p[0], 0.0, to_p[2])
        dp = float(np.linalg.norm(to_pxz))
        if dp > 28.0:
            self.boss_pos = self.boss_pos + (to_pxz / dp) * 14.0 * dt
        if self.boss_ai_timer <= 0.0:
            if not self.boss_charging:
                self.boss_charging = True
                self.boss_ai_timer = 1.25
                self.sound.play("beam_charge", 0.3)
            else:
                self.boss_charging = False
                self.boss_ai_timer = 2.4
                self.sound.stop("beam_charge", 80)
                self.sound.play("beam_fire", 0.1)
                self.beams.append(BeamFX(self.boss_core.copy(), self.player_pos + vec3(0, 7.6, 0), 2.1, (1.0, 0.22, 0.30, 0.95), 0.45, 0.45))
                if not self.at_active and self.dash_timer <= 0.0 and self.invuln <= 0.0:
                    dmg = 12.0 if rei_shielding else 24.0
                    self.player_hp = max(0.0, self.player_hp - dmg)
                    self.hurt_flash = 1.0
                    self.invuln = 0.45
                    if rei_shielding:
                        self.banner = "零号機（綾波レイ）がA.T.フィールドを展開・被ダメージ50%軽減！"
                        self.banner_timer = 1.6

        # Projectiles
        kept = []
        for p in self.projectiles:
            p.life -= dt
            if p.life <= 0.0:
                continue
            p.pos = p.pos + p.vel * dt
            if p.from_player and float(np.linalg.norm(p.pos - self.boss_core)) < 10.5:
                self._dmg_boss(p.damage, p.damage * 0.85)
                self.trinity_gauge = min(100.0, self.trinity_gauge + 1.2)
                continue
            kept.append(p)
        self.projectiles = kept

        if self.boss_hp <= 0.0:
            self.sound.stop("beam_charge", 80)
            self.sound.play("cross_explosion", 0.08)
            self.crosses.append(CrossExplosion(vec3(self.boss_pos[0], 0.0, self.boss_pos[2]), 85.0, (1.0, 0.24, 0.18, 0.98), 2.2, 2.2))
            if self.stage_idx + 1 < len(self.STAGES):
                self._load_stage(self.stage_idx + 1)
            else:
                self.victory = True
                self.victory_elapsed = 0.0
                if self.archive:
                    self.archive.record_mode_score("boss_rush", self.score, self.get_grade())
                    self.archive.unlock_cg("cg_finisher_trinity")
        elif self.player_hp <= 0.0:
            self.defeat = True
            self.sound.stop("beam_charge", 80)

        hspd = math.hypot(self.player_vel[0], self.player_vel[2])
        self.player_anim.update(dt, self.elapsed, hspd, self.stride_phase, self.on_ground, self.dash_timer, self.at_active, self.knife_swing, "knife" if self.knife_swing > 0 else "rifle", 0.0, False)

        # Camera
        self.proj_mat = mat4_perspective(58.0, self.aspect, 0.6, 440.0)
        pivot = self.player_pos + vec3(0.0, 9.2, 0.0)
        off = vec3(math.sin(self.cam_yaw) * math.cos(self.cam_pitch) * 26.0, math.sin(self.cam_pitch) * 26.0 + 3.0, math.cos(self.cam_yaw) * math.cos(self.cam_pitch) * 26.0)
        self.cam_pos = self.cam_pos + (pivot + off - self.cam_pos) * min(1.0, dt * 10.0)
        self.cam_pos[1] = max(3.0, self.cam_pos[1])
        self.view_mat = mat4_look_at(self.cam_pos, pivot * 0.55 + self.boss_core * 0.45, vec3(0.0, 1.0, 0.0))

    def render_3d(self, renderer: Renderer3D) -> None:
        renderer.begin_frame(self.view_mat, self.proj_mat, self.cam_pos, self.cam_yaw, self.cam_pitch, self.elapsed, 0.0, self.map_spec["atmosphere"])
        renderer.draw_cel_mesh(self.env_meshes[self.map_spec["ground_key"]], np.identity(4, dtype=np.float32), outline_width=0.0, fog_density=0.0036)
        renderer.draw_cel_mesh(self.env_meshes[self.map_spec["backdrop_key"]], np.identity(4, dtype=np.float32), outline_width=0.0, fog_density=0.0042)
        for prop in self.map_props:
            pm = self.env_meshes.get(prop.mesh_key)
            if pm and not prop.is_fx:
                renderer.draw_cel_mesh(pm, mat4_trs(prop.pos, prop.rot_xyz, prop.scale), tint=prop.tint, emissive=prop.emissive, outline_width=prop.outline_width, fog_density=prop.fog_density)
        for b in self.buildings[:20]:
            cm = self.env_meshes.get(b.mesh_key, self.env_meshes["building"])
            sx = max(b.w * b.width_ratio, b.h * 0.60)
            renderer.draw_cel_mesh(cm, mat4_trs((b.x, -0.5, b.z), (0, b.yaw, 0), (sx, b.h, sx)), tint=b.tint, outline_width=0.0)

        # Render ALL THREE LIVE 78-BONE EVAs ON FIELD (Each with its own authentic 3D helmet & shoulder model!)
        pm = self.eva_rig.get_mesh(self.active_unit)
        pm_old = pm.texture_id
        pm.texture_id = self.unit_textures.get(self.active_unit, pm_old)
        p_root = mat4_trs(self.player_pos, (0.0, self.player_yaw, 0.0))
        renderer.draw_cel_mesh(pm, p_root, outline_width=0.042, bone_mats=self.player_anim.skin_mats)
        draw_eva_unit_attachments(renderer, self.active_unit, p_root, self.player_anim, self.eva_weapons)
        pm.texture_id = pm_old
        p_hand = p_root @ self.player_anim.get_bone_world_matrix("RightHand")
        pwk = "knife" if self.knife_swing > 0 else ("eva08_twin_gun" if self.active_unit == "eva08" else "rifle")
        renderer.draw_cel_mesh(self.eva_weapons[pwk], p_hand @ get_weapon_grip_matrix(pwk), outline_width=0.04)

        for ally in self.allies:
            am = self.eva_rig.get_mesh(ally.unit_id)
            am_old = am.texture_id
            am.texture_id = self.unit_textures.get(ally.unit_id, am_old)
            a_root = mat4_trs(ally.pos, (0.0, ally.yaw, 0.0))
            renderer.draw_cel_mesh(am, a_root, outline_width=0.042, bone_mats=ally.anim.skin_mats)
            draw_eva_unit_attachments(renderer, ally.unit_id, a_root, ally.anim, self.eva_weapons)
            am.texture_id = am_old
            a_hand = a_root @ ally.anim.get_bone_world_matrix("RightHand")
            wk = "knife" if ally.unit_id == "eva02" else ("positron" if ally.unit_id == "eva00" else "rifle")
            renderer.draw_cel_mesh(self.eva_weapons[wk], a_hand @ get_weapon_grip_matrix(wk), outline_width=0.04)
            if ally.shield_timer > 0.0:
                fwd = vec3(math.sin(ally.yaw), 0.0, math.cos(ally.yaw))
                renderer.draw_at_field(mat4_look_direction(ally.pos + vec3(0, 7.6, 0) + fwd * 5.0, fwd, (8.8, 8.8, 1.0)), self.elapsed, 0.9, 0.0, (0.34, 0.84, 1.0))

        # Current Boss Angel
        if not self.victory:
            tint = (1.6, 0.6, 0.6) if self.boss_hurt > 0.2 else (1.0, 1.0, 1.0)
            if self.boss_kind == 2:
                renderer.draw_cel_mesh(self.angel_meshes["ramiel"], mat4_trs(self.boss_pos, (0, self.elapsed * 1.4, 0), (1.3, 1.3, 1.3)), tint=tint, emissive=0.35, outline_width=0.12)
            elif self.boss_kind == 3:
                renderer.draw_cel_mesh(self.angel_meshes["zeruel_body"], mat4_trs(self.boss_pos, (0, 0, 0), (1.25, 1.25, 1.25)), tint=tint, outline_width=0.08)
            elif self.boss_kind == 4:
                renderer.draw_cel_mesh(self.env_meshes["israfel_alpha"], mat4_trs(self.boss_pos + vec3(-6, 1.8, 0), scale=(1.2, 1.2, 1.2)), tint=tint, outline_width=0.07)
                renderer.draw_cel_mesh(self.env_meshes["israfel_beta"], mat4_trs(self.boss_pos + vec3(6, 1.8, 0), scale=(1.2, 1.2, 1.2)), tint=tint, outline_width=0.07)
            else:
                renderer.draw_cel_mesh(self.angel_meshes["sachiel_torso"], mat4_trs(self.boss_pos + vec3(0, 7.6, 0), scale=(1.2, 1.2, 1.2)), tint=tint, outline_width=0.08)

        for p in self.projectiles:
            renderer.draw_fx_mesh(self.env_meshes["sphere"], mat4_trs(p.pos, scale=(p.radius, p.radius, p.radius)), color=p.color, additive=True)
        for bm in self.beams:
            seg = bm.end - bm.start
            ln = float(np.linalg.norm(seg))
            if ln > 0.1:
                renderer.draw_fx_mesh(self.env_meshes["beam_box"], mat4_look_direction(bm.start, seg, (bm.radius, bm.radius, ln)), color=bm.color, additive=True)
        for cx in self.crosses:
            rat = cx.life / max(cx.max_life, 1e-4)
            s = cx.scale * (1.0 + (1.0 - rat) * 0.4)
            renderer.draw_fx_mesh(self.env_meshes["cross_pillar"], mat4_trs(cx.pos, (0, self.elapsed * 0.4, 0), (s * 0.55, s, s * 0.55)), color=(cx.color[0], cx.color[1], cx.color[2], cx.color[3] * rat), additive=True)
        if self.at_active:
            fwd = vec3(math.sin(self.player_yaw), 0.0, math.cos(self.player_yaw))
            renderer.draw_at_field(mat4_look_direction(self.player_pos + vec3(0, 7.6, 0) + fwd * 5.0, fwd, (7.0, 7.0, 1.0)), self.elapsed, 0.9, 0.0, self.unit_spec["at_color"])

    def render_hud(self, surf: pygame.Surface, finisher=None) -> None:
        surf.fill((0, 0, 0, 0))
        w, h = WINDOW_WIDTH, WINDOW_HEIGHT
        cx = w // 2
        if self.victory and finisher is not None:
            finisher.render(
                surf,
                "cg_finisher_trinity",
                self.victory_elapsed,
                "三機連携・全使徒殲滅",
                "三機連携ボスラッシュ（初号機・零号機・弐号機）使徒連戦完遂",
                f"SCORE: {self.score:,}    |    クリアタイム: {self.elapsed:.1f}秒",
                rank=self.get_grade(),
            )
            return
        # Top Boss Rush Bar
        bw = 520
        pygame.draw.rect(surf, HUD_PANEL_BG, (cx - bw // 2 - 14, 14, bw + 28, 72))
        pygame.draw.rect(surf, HUD_AMBER, (cx - bw // 2 - 14, 14, bw + 28, 72), 2)
        surf.blit(self.f_sm.render(f"使徒連戦 // {self.stage_title}", True, HUD_AMBER_BRIGHT), (cx - bw // 2, 18))
        pygame.draw.rect(surf, (40, 14, 18, 220), (cx - bw // 2, 46, bw, 15))
        pygame.draw.rect(surf, HUD_RED, (cx - bw // 2, 46, int(bw * max(0.0, self.boss_hp / self.boss_max_hp)), 15))
        pygame.draw.rect(surf, (32, 22, 12, 220), (cx - bw // 2, 66, bw, 10))
        pygame.draw.rect(surf, HUD_CYAN, (cx - bw // 2, 66, int(bw * max(0.0, self.boss_at / self.boss_max_at)), 10))

        # Bottom Left Squad Status + Trinity Unison Gauge!
        pygame.draw.rect(surf, HUD_PANEL_BG, (24, h - 134, 456, 112))
        pygame.draw.rect(surf, self.unit_spec["hud_color"], (24, h - 134, 456, 112), 2)
        surf.blit(self.f_sm.render(f"操作機: {self.unit_spec['name_cn']} | AI僚機×2", True, HUD_WHITE), (36, h - 126))
        pygame.draw.rect(surf, (24, 16, 20, 220), (36, h - 94, 430, 14))
        pygame.draw.rect(surf, HUD_GREEN, (36, h - 94, int(430 * self.player_hp / PLAYER_MAX_HP), 14))
        tg_col = HUD_RED if self.trinity_gauge >= 100 else HUD_AMBER_BRIGHT
        pygame.draw.rect(surf, (22, 18, 34, 220), (36, h - 72, 430, 14))
        pygame.draw.rect(surf, tg_col, (36, h - 72, int(430 * self.trinity_gauge / 100.0), 14))
        tstr = "[G] 三機ユニゾン必殺 TRINITY UNISON 発動可能！！" if self.trinity_gauge >= 100 else f"三機ユニゾンゲージ: {int(self.trinity_gauge)}% | [1/2/3]機体切替 | [F]プログナイフ"
        surf.blit(self.f_xs.render(tstr, True, tg_col), (36, h - 48))

        if self.banner_timer > 0.0 and not (self.victory or self.defeat):
            bs = self.f_sm.render(self.banner, True, HUD_WHITE)
            bw2 = bs.get_width() + 36
            pygame.draw.rect(surf, (12, 10, 22, 215), (cx - bw2 // 2, 96, bw2, 34))
            pygame.draw.rect(surf, HUD_AMBER, (cx - bw2 // 2, 96, bw2, 34), 2)
            surf.blit(bs, (cx - bs.get_width() // 2, 102))

        if self.victory or self.defeat:
            ov = pygame.Surface((w, h), pygame.SRCALPHA)
            ov.fill((8, 6, 16, 200))
            surf.blit(ov, (0, 0))
            t1 = self.f_lg.render(f"三機連携ボスラッシュ完全制覇！ランク：{self.get_grade()}" if self.victory else "EVA三機大破・作戦失敗", True, HUD_GREEN if self.victory else HUD_RED)
            t2 = self.f_md.render(f"SCORE: {self.score:,}   |   クリアタイム: {self.elapsed:.1f}秒", True, HUD_WHITE)
            t3 = self.f_sm.render("[ESC] またはクリックでメインメニューへ戻る", True, HUD_AMBER_BRIGHT)
            surf.blit(t1, (cx - t1.get_width() // 2, 230))
            surf.blit(t2, (cx - t2.get_width() // 2, 312))
            surf.blit(t3, (cx - t3.get_width() // 2, 390))


# ===========================================================================
# MODE C: PLAY AS THE ANGEL — DEMOLISH TOKYO-3 & DEFEAT NERV EVAs!
# ===========================================================================

@dataclass(eq=False)
class NervDefender:
    kind: str  # "tank" | "turret" | "eva"
    pos: np.ndarray
    yaw: float
    hp: float
    max_hp: float
    atk_cd: float
    unit_id: str = "eva01"
    anim: EvaAnimator | None = None


class PlayAsAngelScene:
    """Reverse Perspective Power Fantasy: Pilot 6th Angel RAMIEL or 10th Angel ZERUEL & crush Tokyo-3 + NERV EVAs!"""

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

        self.map_spec = CHAPTER_MAP_SPECS[1]
        self.buildings, self.map_props, self.power_cables = generate_chapter_map(1, vec3(15.0, 0.0, 48.0))

        self.aspect = 1280.0 / 720.0
        self.elapsed = 0.0
        self.angel_form = "ramiel"  # "ramiel" | "zeruel" (switch anytime with 1 / 2!)
        self.pos = vec3(0.0, 14.0, 48.0)
        self.yaw = math.pi
        self.hp = 260.0
        self.max_hp = 260.0
        self.at_active = False
        self.at_energy = 100.0
        self.beam_cd = 0.0
        self.alt_cd = 0.0
        self.blink_cd = 0.0
        self.score = 0
        self.buildings_destroyed = 0
        self.victory = False
        self.defeat = False
        self.finished = False
        self.victory_elapsed = 0.0

        self.cam_yaw = 0.0
        self.cam_pitch = 0.24
        self.cam_pos = vec3(0.0, 26.0, 78.0)
        self.cam_shake = 0.0
        self.view_mat = np.identity(4, dtype=np.float32)
        self.proj_mat = mat4_perspective(60.0, self.aspect, 0.6, 440.0)

        # Spawn NERV Defense Force (Tanks, Positron Turrets & AI EVA-00 / EVA-02 / EVA-01!)
        self.defenders: list[NervDefender] = []
        rng = random.Random(666)
        for i in range(6):
            ang = rng.uniform(0, math.tau)
            dist = rng.uniform(22.0, 66.0)
            self.defenders.append(NervDefender("tank", vec3(math.cos(ang) * dist, 0.0, math.sin(ang) * dist), 0.0, 45.0, 45.0, rng.uniform(1.0, 2.5)))
        for tx, tz in ((-30, -24), (30, -24), (-44, 18), (44, 18)):
            self.defenders.append(NervDefender("turret", vec3(tx, 0.0, tz), 0.0, 75.0, 75.0, rng.uniform(1.2, 2.6)))
        for uid, ex, ez in (("eva00", -22.0, -42.0), ("eva02", 22.0, -42.0), ("eva01", 0.0, -64.0)):
            self.defenders.append(NervDefender("eva", vec3(ex, 0.0, ez), 0.0, 170.0, 170.0, rng.uniform(1.5, 2.5), uid, EvaAnimator(eva_rig)))

        self.beams: list[BeamFX] = []
        self.crosses: list[CrossExplosion] = []
        self.banner = "使徒降臨モード！[1] ラミエル加粒子砲 / [2] ゼルエル帯状斬撃 ― 第3新東京市とEVA三機を殲滅せよ！"
        self.banner_timer = 4.5

        self.f_xs = load_eva_font(14, serif=False, bold=True)
        self.f_sm = load_eva_font(18, serif=False, bold=True)
        self.f_md = load_eva_font(24, serif=False, bold=True)
        self.f_lg = load_eva_font(42, serif=True, bold=True)
        self.sound.start_battle_bgm()

    def handle_mouse_motion(self, dx: float, dy: float) -> None:
        if self.victory or self.defeat:
            return
        self.cam_yaw -= dx * 0.0032
        self.cam_pitch = max(-0.18, min(0.75, self.cam_pitch + dy * 0.0032))

    def switch_angel_form(self, form: str) -> None:
        if form in ("ramiel", "zeruel") and form != self.angel_form:
            self.angel_form = form
            self.sound.play("unit_switch", 0.08)
            self.banner = "使徒形態切替：第6の使徒・ラミエル（高出力加粒子砲）" if form == "ramiel" else "使徒形態切替：第10の使徒・ゼルエル（帯状腕部＆高出力光線）"
            self.banner_timer = 2.2

    def _fire_primary_angel_beam(self) -> None:
        self.beam_cd = 0.72 if self.angel_form == "ramiel" else 0.55
        self.sound.play("beam_fire", 0.08)
        self.cam_shake = max(self.cam_shake, 0.95)
        aim_dir = normalize(vec3(-math.sin(self.cam_yaw) * math.cos(self.cam_pitch), -math.sin(self.cam_pitch) - 0.14, -math.cos(self.cam_yaw) * math.cos(self.cam_pitch)))
        origin = self.pos + vec3(0.0, 2.0 if self.angel_form == "ramiel" else 6.0, 0.0)
        end = origin + aim_dir * 185.0
        col = (0.32, 0.84, 1.0, 0.98) if self.angel_form == "ramiel" else (1.0, 0.18, 0.28, 0.98)
        self.beams.append(BeamFX(origin, end, 2.8, col, 0.52, 0.52))
        self.beams.append(BeamFX(origin, end, 1.1, (1.0, 0.98, 0.94, 1.0), 0.38, 0.38))

        # VAPORIZE EVERY TOKYO-3 SKYSCRAPER & NERV DEFENDER ALONG THE BEAM!!
        seg = end - origin
        slen2 = max(float(np.dot(seg, seg)), 1e-4)
        for b in self.buildings:
            if b.destroyed:
                continue
            bp = vec3(b.x, b.h * 0.45, b.z)
            t = float(np.dot(bp - origin, seg)) / slen2
            if 0.0 <= t <= 1.0 and float(np.linalg.norm(bp - (origin + seg * t))) < b.w + 9.0:
                b.destroyed = True
                b.h = max(9.0, b.max_h * 0.44)
                self.buildings_destroyed += 1
                self.score += 320
                self.crosses.append(CrossExplosion(vec3(b.x, 0.0, b.z), 28.0, col, 0.95, 0.95))
                self.sound.play("building_collapse", 0.14)

        for d in list(self.defenders):
            dp = d.pos + vec3(0.0, 4.5, 0.0)
            t = float(np.dot(dp - origin, seg)) / slen2
            if 0.0 <= t <= 1.0 and float(np.linalg.norm(dp - (origin + seg * t))) < 11.5:
                d.hp -= 68.0 if self.angel_form == "ramiel" else 82.0
                if d.hp <= 0.0:
                    self.defenders.remove(d)
                    self.score += 1800 if d.kind == "eva" else 450
                    self.crosses.append(CrossExplosion(d.pos.copy(), 48.0 if d.kind == "eva" else 22.0, col, 1.1, 1.1))
                    self.sound.play("cross_explosion", 0.12)

    def _fire_angel_aoe_nova(self) -> None:
        self.alt_cd = 2.6
        col = (0.34, 0.86, 1.0, 0.98) if self.angel_form == "ramiel" else (1.0, 0.18, 0.28, 0.98)
        self.sound.play("cross_explosion", 0.1)
        self.cam_shake = 1.25
        self.crosses.append(CrossExplosion(vec3(self.pos[0], 0.0, self.pos[2]), 52.0, col, 1.0, 1.0))
        for b in self.buildings:
            if not b.destroyed and math.hypot(b.x - self.pos[0], b.z - self.pos[2]) < 42.0:
                b.destroyed = True
                b.h = max(9.0, b.max_h * 0.44)
                self.buildings_destroyed += 1
                self.score += 280
        for d in list(self.defenders):
            if float(np.linalg.norm(d.pos - self.pos)) < 46.0:
                d.hp -= 92.0
                if d.hp <= 0.0:
                    self.defenders.remove(d)
                    self.score += 1800 if d.kind == "eva" else 450
                    self.crosses.append(CrossExplosion(d.pos.copy(), 42.0, col, 1.0, 1.0))

    def update(self, dt: float, keys, mouse_buttons, action_input=None) -> None:
        dt = min(dt, 0.05)
        self.elapsed += dt
        self.beam_cd = max(0.0, self.beam_cd - dt)
        self.alt_cd = max(0.0, self.alt_cd - dt)
        self.blink_cd = max(0.0, self.blink_cd - dt)
        self.cam_shake = max(0.0, self.cam_shake - dt * 2.5)
        if self.banner_timer > 0.0:
            self.banner_timer = max(0.0, self.banner_timer - dt)
        self.beams = [b for b in self.beams if (setattr(b, "life", b.life - dt) or True) and b.life > 0.0]
        self.crosses = [c for c in self.crosses if (setattr(c, "life", c.life - dt) or True) and c.life > 0.0]
        if self.victory or self.defeat:
            if self.victory:
                self.victory_elapsed += dt
            return

        fwd = vec3(-math.sin(self.cam_yaw), 0.0, -math.cos(self.cam_yaw))
        right = vec3(math.cos(self.cam_yaw), 0.0, -math.sin(self.cam_yaw))
        def held(act: str, kc: int) -> bool:
            return action_input.is_action_held(act, keys) if action_input else bool(keys[kc])

        mv = vec3(0.0, 0.0, 0.0)
        if held("forward", pygame.K_w):
            mv += fwd
        if held("backward", pygame.K_s):
            mv -= fwd
        if held("right", pygame.K_d):
            mv += right
        if held("left", pygame.K_a):
            mv -= right
        ml = float(np.linalg.norm(mv))
        if ml > 0.05:
            mv /= ml
            self.pos[0] += mv[0] * 38.0 * dt
            self.pos[2] += mv[2] * 38.0 * dt
            self.yaw = math.atan2(mv[0], mv[2])
        if held("jump", pygame.K_SPACE) and self.blink_cd <= 0.0:
            self.blink_cd = 1.6
            d_blink = mv if ml > 0.05 else fwd
            self.pos[0] += d_blink[0] * 28.0
            self.pos[2] += d_blink[2] * 28.0
            self.sound.play("dash", 0.08)
        r = math.hypot(self.pos[0], self.pos[2])
        if r > ARENA_RADIUS - 10.0:
            self.pos[0] *= (ARENA_RADIUS - 10.0) / r
            self.pos[2] *= (ARENA_RADIUS - 10.0) / r
        self.pos[1] = (16.0 if self.angel_form == "ramiel" else 5.0) + math.sin(self.elapsed * 2.2) * 1.4

        self.at_active = bool(held("at_field", pygame.K_e) and self.at_energy > 4.0)
        self.at_energy = max(0.0, self.at_energy - 22.0 * dt) if self.at_active else min(100.0, self.at_energy + 22.0 * dt)

        if mouse_buttons[0] and self.beam_cd <= 0.0:
            self._fire_primary_angel_beam()
        if mouse_buttons[2] and self.alt_cd <= 0.0:
            self._fire_angel_aoe_nova()

        # Update NERV Defenders firing back at YOU!
        for d in self.defenders:
            to_a = self.pos - d.pos
            d.yaw = math.atan2(to_a[0], to_a[2])
            if d.kind == "eva" and d.anim is not None:
                dist = math.hypot(to_a[0], to_a[2])
                if dist > 26.0:
                    d.pos[0] += (to_a[0] / dist) * 22.0 * dt
                    d.pos[2] += (to_a[2] / dist) * 22.0 * dt
                d.anim.update(dt, self.elapsed, 22.0 if dist > 26 else 0.0, self.elapsed * 8.0, True, 0.0, False, 0.0, "rifle", 0.0, False)
            d.atk_cd -= dt
            if d.atk_cd <= 0.0:
                d.atk_cd = 1.9 if d.kind == "eva" else 2.8
                self.beams.append(BeamFX(d.pos + vec3(0, 6.0 if d.kind == "eva" else 3.5, 0), self.pos.copy(), 0.65, (1.0, 0.78, 0.25, 0.92), 0.16, 0.16))
                if not self.at_active:
                    self.hp = max(0.0, self.hp - (9.0 if d.kind == "eva" else 3.5))

        if not self.defenders:
            self.victory = True
            self.victory_elapsed = 0.0
            self.score += self.buildings_destroyed * 200 + 3000
            if self.archive:
                self.archive.record_mode_score("angel_mode", self.score, "SSS" if self.hp > 140 else "S")
                self.archive.unlock_cg("cg_finisher_angel")
        elif self.hp <= 0.0:
            self.defeat = True

        self.proj_mat = mat4_perspective(60.0, self.aspect, 0.6, 460.0)
        off = vec3(math.sin(self.cam_yaw) * math.cos(self.cam_pitch) * 34.0, math.sin(self.cam_pitch) * 34.0 + 8.0, math.cos(self.cam_yaw) * math.cos(self.cam_pitch) * 34.0)
        self.cam_pos = self.cam_pos + (self.pos + off - self.cam_pos) * min(1.0, dt * 10.0)
        self.cam_pos[1] = max(6.0, self.cam_pos[1])
        look = self.pos - vec3(math.sin(self.cam_yaw), math.sin(self.cam_pitch) * 0.55, math.cos(self.cam_yaw)) * 45.0
        self.view_mat = mat4_look_at(self.cam_pos, look, vec3(0.0, 1.0, 0.0))

    def render_3d(self, renderer: Renderer3D) -> None:
        renderer.begin_frame(self.view_mat, self.proj_mat, self.cam_pos, self.cam_yaw, self.cam_pitch, self.elapsed, 0.25, self.map_spec["atmosphere"])
        renderer.draw_cel_mesh(self.env_meshes["ground_ep1"], np.identity(4, dtype=np.float32), outline_width=0.0, fog_density=0.0036)
        renderer.draw_cel_mesh(self.env_meshes["mountains_ep1"], np.identity(4, dtype=np.float32), outline_width=0.0, fog_density=0.0042)
        for b in self.buildings:
            mk = b.ruined_key if b.destroyed else b.mesh_key
            cm = self.env_meshes.get(mk, self.env_meshes["building"])
            sx = max(b.w * 1.4, b.h * 1.05) if b.destroyed else max(b.w * b.width_ratio, b.h * 0.60)
            renderer.draw_cel_mesh(cm, mat4_trs((b.x, -0.5, b.z), (0, b.yaw, 0), (sx, b.h, sx)), tint=b.ruined_tint if b.destroyed else b.tint, outline_width=0.0)

        # Render YOU AS THE ANGEL!
        if self.angel_form == "ramiel":
            renderer.draw_cel_mesh(self.angel_meshes["ramiel"], mat4_trs(self.pos, (0, self.elapsed * 1.2, 0), (1.35, 1.35, 1.35)), emissive=0.35, outline_width=0.12)
            renderer.draw_cel_mesh(self.angel_meshes["ramiel_petals"], mat4_trs(self.pos, (0, -self.elapsed * 1.8, 0), (1.45, 1.45, 1.45)), tint=(1.1, 1.3, 1.6), emissive=0.4, outline_width=0.08)
        else:
            renderer.draw_cel_mesh(self.angel_meshes["zeruel_body"], mat4_trs(self.pos, (0, self.yaw, 0), (1.3, 1.3, 1.3)), outline_width=0.08)

        # Render NERV Defenders (Tanks, Turrets, AI EVAs!)
        old_tex = self.eva_rig.mesh.texture_id
        for d in self.defenders:
            if d.kind == "tank":
                renderer.draw_cel_mesh(self.env_meshes["nerv_tank"], mat4_trs(d.pos, (0, d.yaw, 0), (1.4, 1.4, 1.4)), outline_width=0.05)
            elif d.kind == "turret":
                renderer.draw_cel_mesh(self.env_meshes["nerv_turret"], mat4_trs(d.pos, (0, d.yaw, 0), (1.3, 1.3, 1.3)), outline_width=0.05)
            elif d.anim is not None:
                dm = self.eva_rig.get_mesh(d.unit_id)
                dm_old = dm.texture_id
                dm.texture_id = self.unit_textures.get(d.unit_id, dm_old)
                d_root = mat4_trs(d.pos, (0, d.yaw, 0))
                renderer.draw_cel_mesh(dm, d_root, outline_width=0.042, bone_mats=d.anim.skin_mats)
                draw_eva_unit_attachments(renderer, d.unit_id, d_root, d.anim, self.eva_weapons)
                dm.texture_id = dm_old
        self.eva_rig.mesh.texture_id = old_tex

        for bm in self.beams:
            seg = bm.end - bm.start
            ln = float(np.linalg.norm(seg))
            if ln > 0.1:
                renderer.draw_fx_mesh(self.env_meshes["beam_box"], mat4_look_direction(bm.start, seg, (bm.radius, bm.radius, ln)), color=bm.color, additive=True)
        for cx in self.crosses:
            rat = cx.life / max(cx.max_life, 1e-4)
            s = cx.scale * (1.0 + (1.0 - rat) * 0.4)
            renderer.draw_fx_mesh(self.env_meshes["cross_pillar"], mat4_trs(cx.pos, (0, self.elapsed * 0.4, 0), (s * 0.55, s, s * 0.55)), color=(cx.color[0], cx.color[1], cx.color[2], cx.color[3] * rat), additive=True)
        if self.at_active:
            fwd = vec3(-math.sin(self.cam_yaw), 0.0, -math.cos(self.cam_yaw))
            y_off = 0.0 if self.angel_form == "ramiel" else 10.0
            standoff = 15.5 if self.angel_form == "ramiel" else 10.5
            at_pos = self.pos + vec3(0.0, y_off, 0.0) + fwd * standoff
            renderer.draw_at_field(mat4_look_direction(at_pos, fwd, (14.5, 14.5, 1.0)), self.elapsed, 0.9, 0.0, (0.34, 0.84, 1.0) if self.angel_form == "ramiel" else (1.0, 0.45, 0.12))

    def render_hud(self, surf: pygame.Surface, finisher=None) -> None:
        surf.fill((0, 0, 0, 0))
        w, h = WINDOW_WIDTH, WINDOW_HEIGHT
        cx = w // 2
        if self.victory and finisher is not None:
            finisher.render(
                surf,
                "cg_finisher_angel",
                self.victory_elapsed,
                "使徒降臨・第3新東京市殲滅",
                "パターン青・第3新東京市殲滅 // NERV防衛網完全崩壊",
                f"破壊スコア: {self.score:,}    |    破壊ビル数: {self.buildings_destroyed}棟",
                rank="SSS" if self.hp > 140 else "S",
            )
            return
        evas_left = sum(1 for d in self.defenders if d.kind == "eva")
        pygame.draw.rect(surf, HUD_PANEL_BG, (cx - 270, 14, 540, 68))
        pygame.draw.rect(surf, HUD_RED, (cx - 270, 14, 540, 68), 2)
        surf.blit(self.f_sm.render(f"パターン青・殲滅戦 | 残存守備隊: {len(self.defenders)} (EVA:{evas_left}) | 破壊: {self.buildings_destroyed}棟", True, HUD_AMBER_BRIGHT), (cx - 256, 20))
        surf.blit(self.f_sm.render(f"破壊スコア: {self.score:,}    形態: {'第6の使徒・ラミエル' if self.angel_form == 'ramiel' else '第10の使徒・ゼルエル'}", True, HUD_CYAN), (cx - 256, 48))

        pygame.draw.rect(surf, HUD_PANEL_BG, (24, h - 116, 512, 94))
        pygame.draw.rect(surf, HUD_RED, (24, h - 116, 512, 94), 2)
        surf.blit(self.f_sm.render(f"使徒S2機関・コア耐久: {int(self.hp)}/{int(self.max_hp)}", True, HUD_WHITE), (36, h - 108))
        pygame.draw.rect(surf, (40, 14, 18, 220), (36, h - 78, 486, 16))
        pygame.draw.rect(surf, HUD_RED, (36, h - 78, int(486 * self.hp / self.max_hp), 16))
        surf.blit(self.f_xs.render("[左]光線 | [右]十字爆破 | [SPACE]移動 | [E]A.T.フィールド | [1/2]切替", True, HUD_AMBER_BRIGHT), (36, h - 48))

        draw_octagon(surf, cx, h // 2, 22, HUD_RED if self.angel_form == "zeruel" else HUD_CYAN, 2)

        if self.banner_timer > 0.0 and not (self.victory or self.defeat):
            bs = self.f_sm.render(self.banner, True, HUD_WHITE)
            bw2 = bs.get_width() + 36
            pygame.draw.rect(surf, (14, 10, 22, 215), (cx - bw2 // 2, 92, bw2, 34))
            pygame.draw.rect(surf, HUD_RED, (cx - bw2 // 2, 92, bw2, 34), 2)
            surf.blit(bs, (cx - bs.get_width() // 2, 98))

        if self.victory or self.defeat:
            ov = pygame.Surface((w, h), pygame.SRCALPHA)
            ov.fill((12, 4, 10, 200))
            surf.blit(ov, (0, 0))
            t1 = self.f_lg.render("パターン青・第3新東京市殲滅！" if self.victory else "使徒コア沈黙・NERV迎撃成功", True, HUD_AMBER_BRIGHT if self.victory else HUD_RED)
            t2 = self.f_md.render(f"破壊スコア: {self.score:,}   |   破壊ビル数: {self.buildings_destroyed}棟", True, HUD_WHITE)
            t3 = self.f_sm.render("[ESC] またはクリックでメインメニューへ戻る", True, HUD_CYAN)
            surf.blit(t1, (cx - t1.get_width() // 2, 230))
            surf.blit(t2, (cx - t2.get_width() // 2, 312))
            surf.blit(t3, (cx - t3.get_width() // 2, 390))
