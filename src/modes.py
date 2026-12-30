"""Three Brand-New Playable Evangelion Game Modes:
1. SurvivalWaveScene       — NERV Endless Wave Defense + Roguelike MAGI 3-Choice Upgrades + Supply Drop Pods + MP-EVAs
2. YashimaSniperTrialScene — Operation Yashima Pure Optical Sniper Defense with 3D Shielding EVA-00
3. SyncRhythmScene         — Episode 09 62-Second Twin-EVA Synchronized Choreography Rhythm Battle vs. Israfel Twins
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
from src.input_sys import SCAN_A, SCAN_D, SCAN_F, SCAN_S
from src.maps import CHAPTER_MAP_SPECS, MapProp, generate_chapter_map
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
# MODE 1: NERV ENDLESS WAVE DEFENSE + ROGUELIKE MAGI UPGRADES
# ===========================================================================

@dataclass(eq=False)
class WaveEnemy:
    kind: str  # "drone" | "mp_eva" | "boss"
    pos: np.ndarray
    vel: np.ndarray
    yaw: float
    hp: float
    max_hp: float
    at: float
    max_at: float
    speed: float
    radius: float
    attack_cd: float
    hurt_flash: float = 0.0
    bob_phase: float = 0.0
    boss_ep: int = 1


@dataclass(eq=False)
class SupplyDropPod:
    pos: np.ndarray
    kind: str  # "heal" | "overdrive" | "sync" | "n2"
    label: str
    color: tuple[float, float, float, float]
    life: float = 28.0


MAGI_UPGRADES = [
    ("gatling", "パレットライフル高速化", "射速+35%・威力+22%弾倉+16発増設・即時装填", HUD_AMBER_BRIGHT),
    ("prog_blade", "プログナイフ高周波化", "斬撃範囲+35%・威力+45%近接撃破ごとに機体耐久+6回復", HUD_RED),
    ("yashima_grid", "ヤシマ送電網・過出力", "陽電子砲チャージ×1.5倍冷却-40%・貫通火力強化", HUD_CYAN),
    ("longinus_rack", "ロンギヌスの槍・連装架", "ロンギヌスの槍 冷却-38%広範囲貫通＆爆発半径+60%", (255, 86, 128)),
    ("at_nova", "A.T.フィールド衝撃波", "A.T.フィールド展開時に周囲360°敵弾消去＆迎撃", HUD_GREEN),
    ("hq_fortify", "NERV本部リアクター補強", "本部リアクター即時+35%修復機体+40%回復・被弾-15%", (192, 138, 255)),
]


class SurvivalWaveScene:
    """Endless multi-wave Evangelion arena defense protecting the NERV HQ Energy Core with Roguelike upgrades."""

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
        self.eva_anim = EvaAnimator(eva_rig)

        self.active_unit = active_unit if active_unit in EVA_UNITS else "eva01"
        self.unit_spec = EVA_UNITS[self.active_unit]
        self.eva_rig.mesh.texture_id = self.unit_textures.get(self.active_unit, self.eva_rig.mesh.texture_id)

        self.aspect = 1280.0 / 720.0
        self.elapsed = 0.0
        self.wave = 1
        self.score = 0
        self.kills = 0
        self.finished = False
        self.defeat = False
        self.defeat_reason = ""
        self.defeat_timer = 0.0

        # NERV HQ Core Reactor at center (0, 0, 0)
        self.hq_pos = vec3(0.0, 0.0, 0.0)
        self.hq_hp = 100.0
        self.hq_max_hp = 100.0

        # Player state
        self.player_pos = vec3(0.0, 0.0, 26.0)
        self.player_vel = vec3(0.0, 0.0, 0.0)
        self.player_yaw = math.pi
        self.player_hp = PLAYER_MAX_HP
        self.player_max_hp = PLAYER_MAX_HP
        self.on_ground = True
        self.stride_phase = 0.0
        self.dash_timer = 0.0
        self.dash_cooldown = 0.0
        self.dash_dir = vec3(0.0, 0.0, -1.0)
        self.hurt_flash = 0.0
        self.invuln_timer = 0.0

        # Arsenal & Roguelike Modifiers
        self.weapon_mode = "rifle"
        self.rifle_cd = 0.0
        self.rifle_max_ammo = 42
        self.rifle_ammo = 42
        self.reload_timer = 0.0
        self.knife_cd = 0.0
        self.knife_swing_timer = 0.0
        self.at_active = False
        self.at_was_active = False
        self.at_energy = 100.0 * self.unit_spec["at_cap_mult"]
        self.at_max_energy = self.at_energy
        self.at_impact_flash = 0.0
        self.at_nova_cd = 0.0
        self.sniper_mode = False
        self.sniper_zoom = 0.0
        self.positron_charge = 0.0
        self.positron_charging = False
        self.positron_cd = 0.0
        self.longinus_cd = 0.0
        self.spear_throw_timer = 0.0
        self.sync_ratio = 68.0
        self.berserk_active = False
        self.berserk_timer = 0.0
        self.berserk_blend = 0.0
        self.overdrive_timer = 0.0
        self.unit_switch_cd = 0.0

        # Roguelike upgrade levels
        self.upg_gatling = 0
        self.upg_blade = 0
        self.upg_yashima = 0
        self.upg_longinus = 0
        self.upg_at_nova = 0
        self.upg_armor = 0
        self.choosing_upgrade = False
        self.upgrade_choices: list[tuple] = []
        self.upgrade_rects: list[pygame.Rect] = []
        self.hovered_upg = -1

        # Camera
        self.cam_yaw = 0.0
        self.cam_pitch = 0.22
        self.cam_shake = 0.0
        self.cam_pos = vec3(0.0, 14.0, 48.0)
        self.view_mat = np.identity(4, dtype=np.float32)
        self.proj_mat = mat4_perspective(58.0, self.aspect, 0.6, 440.0)

        # Entities & VFX
        self.enemies: list[WaveEnemy] = []
        self.drops: list[SupplyDropPod] = []
        self.projectiles: list[Projectile] = []
        self.spears: list[SpearProjectile] = []
        self.beams: list[BeamFX] = []
        self.cross_explosions: list[CrossExplosion] = []
        self.particles: list[Particle] = []
        self.banner = ""
        self.banner_timer = 0.0
        self.drop_spawn_timer = 16.0

        # HUD Fonts
        self.f_xs = load_eva_font(14, serif=False, bold=True)
        self.f_sm = load_eva_font(17, serif=False, bold=True)
        self.f_md = load_eva_font(22, serif=False, bold=True)
        self.f_lg = load_eva_font(36, serif=True, bold=True)

        self._load_wave_map(1)
        self._spawn_wave(1)
        self.sound.play("nerv_alarm", 0.4)

    def _load_wave_map(self, wave_num: int) -> None:
        map_cycle = (1, 2, 4, 6, 7)
        map_ep = map_cycle[((wave_num - 1) // 2) % len(map_cycle)]
        self.map_ep = map_ep
        self.map_spec = CHAPTER_MAP_SPECS[map_ep]
        self.buildings, self.map_props, self.power_cables = generate_chapter_map(map_ep, vec3(15.0, 0.0, 48.0))

    def _spawn_wave(self, wave_num: int) -> None:
        self.wave = wave_num
        self._load_wave_map(wave_num)
        self.enemies.clear()
        rng = random.Random(wave_num * 97 + 13)

        n_drones = 4 + wave_num * 2
        n_mp = 1 + (wave_num // 2)
        has_boss = (wave_num % 3 == 0)

        for i in range(n_drones):
            ang = rng.uniform(0, math.tau)
            dist = rng.uniform(62.0, 96.0)
            hp = 42.0 + wave_num * 10.0
            self.enemies.append(
                WaveEnemy(
                    kind="drone",
                    pos=vec3(math.cos(ang) * dist, rng.uniform(5.0, 12.0), math.sin(ang) * dist),
                    vel=vec3(0.0, 0.0, 0.0),
                    yaw=0.0,
                    hp=hp,
                    max_hp=hp,
                    at=0.0,
                    max_at=0.0,
                    speed=15.0 + wave_num * 1.1,
                    radius=4.0,
                    attack_cd=rng.uniform(1.6, 3.4),
                    bob_phase=rng.uniform(0, 6.28),
                )
            )
        for i in range(n_mp):
            ang = rng.uniform(0, math.tau)
            dist = rng.uniform(70.0, 100.0)
            hp = 125.0 + wave_num * 26.0
            self.enemies.append(
                WaveEnemy(
                    kind="mp_eva",
                    pos=vec3(math.cos(ang) * dist, 1.5, math.sin(ang) * dist),
                    vel=vec3(0.0, 0.0, 0.0),
                    yaw=0.0,
                    hp=hp,
                    max_hp=hp,
                    at=35.0 + wave_num * 8.0,
                    max_at=35.0 + wave_num * 8.0,
                    speed=19.0 + wave_num * 0.9,
                    radius=5.2,
                    attack_cd=rng.uniform(1.8, 3.0),
                    bob_phase=rng.uniform(0, 6.28),
                )
            )
        if has_boss:
            bep = ((wave_num // 3) - 1) % 3 + 1
            spec = ANGEL_SPECS[4 if bep == 3 else bep]
            bhp = 320.0 + wave_num * 65.0
            bat = 110.0 + wave_num * 22.0
            self.enemies.append(
                WaveEnemy(
                    kind="boss",
                    pos=vec3(0.0, spec.hover_height, -82.0),
                    vel=vec3(0.0, 0.0, 0.0),
                    yaw=0.0,
                    hp=bhp,
                    max_hp=bhp,
                    at=bat,
                    max_at=bat,
                    speed=13.5 + wave_num * 0.6,
                    radius=9.5,
                    attack_cd=2.4,
                    boss_ep=bep,
                )
            )

        self.set_banner(f"WAVE {wave_num:02d} 使徒襲来！NERV本部リアクターを防衛せよ // {self.map_spec['name_cn']}", 3.2)

    def _open_magi_upgrades(self) -> None:
        self.choosing_upgrade = True
        self.upgrade_choices = random.sample(MAGI_UPGRADES, 3)
        self.hovered_upg = -1
        self.sniper_mode = False
        self.sound.play("vn_choice", 0.08)

    def pick_upgrade(self, idx: int) -> None:
        if not self.choosing_upgrade or not (0 <= idx < len(self.upgrade_choices)):
            return
        uid, title, _, _ = self.upgrade_choices[idx]
        if uid == "gatling":
            self.upg_gatling += 1
            self.rifle_max_ammo += 16
            self.rifle_ammo = self.rifle_max_ammo
        elif uid == "prog_blade":
            self.upg_blade += 1
        elif uid == "yashima_grid":
            self.upg_yashima += 1
        elif uid == "longinus_rack":
            self.upg_longinus += 1
            self.longinus_cd = 0.0
        elif uid == "at_nova":
            self.upg_at_nova += 1
        elif uid == "hq_fortify":
            self.upg_armor += 1
            self.hq_hp = min(self.hq_max_hp, self.hq_hp + 35.0)
            self.player_hp = min(self.player_max_hp, self.player_hp + 40.0)
        self.choosing_upgrade = False
        self.sound.play("unit_switch", 0.06)
        self._spawn_wave(self.wave + 1)
        self.set_banner(f"MAGI戦術強化モジュール適用：{title}  //  WAVE {self.wave:02d} 迎撃開始！", 3.0)

    def set_banner(self, text: str, dur: float = 2.4) -> None:
        self.banner = text
        self.banner_timer = dur

    @property
    def player_chest(self) -> np.ndarray:
        return self.player_pos + vec3(0.0, 7.6, 0.0)

    def _nearest_enemy(self, max_dist: float = 999.0) -> WaveEnemy | None:
        best, bd = None, max_dist
        for e in self.enemies:
            d = float(np.linalg.norm(e.pos - self.player_pos))
            if d < bd:
                bd, best = d, e
        return best

    def handle_mouse_motion(self, dx: float, dy: float) -> None:
        if self.choosing_upgrade or self.defeat:
            return
        sens = 0.0014 if self.sniper_mode else 0.0032
        self.cam_yaw -= dx * sens
        self.cam_pitch = max(-0.22, min(0.75, self.cam_pitch + dy * sens))

    def handle_ui_event(self, ui_event: pygame.event.Event) -> None:
        if not self.choosing_upgrade:
            return
        if ui_event.type == pygame.MOUSEMOTION:
            mx, my = ui_event.pos
            self.hovered_upg = -1
            for i, r in enumerate(self.upgrade_rects):
                if r.collidepoint(mx, my):
                    self.hovered_upg = i
        elif ui_event.type == pygame.MOUSEBUTTONDOWN and ui_event.button == 1:
            mx, my = ui_event.pos
            for i, r in enumerate(self.upgrade_rects):
                if r.collidepoint(mx, my):
                    self.pick_upgrade(i)
                    return
        elif ui_event.type == pygame.KEYDOWN:
            if ui_event.key == pygame.K_1:
                self.pick_upgrade(0)
            elif ui_event.key == pygame.K_2:
                self.pick_upgrade(1)
            elif ui_event.key == pygame.K_3:
                self.pick_upgrade(2)

    def switch_unit(self, uid: str) -> None:
        if self.choosing_upgrade or self.defeat or uid not in EVA_UNITS or uid == self.active_unit or self.unit_switch_cd > 0:
            return
        self.active_unit = uid
        self.unit_spec = EVA_UNITS[uid]
        self.eva_rig.mesh.texture_id = self.unit_textures.get(uid, self.eva_rig.mesh.texture_id)
        self.at_max_energy = 100.0 * self.unit_spec["at_cap_mult"]
        self.at_energy = min(self.at_max_energy, self.at_energy + 30.0)
        self.unit_switch_cd = 1.8
        self.sound.play("unit_switch", 0.08)
        # AoE Tag-In Shockwave!
        self._trigger_aoe_pulse(self.player_chest, 26.0, 58.0, (0.45, 0.85, 1.0, 0.95))
        self.set_banner(f"機体交代：{self.unit_spec['name_cn']} 出撃・衝撃波展開！", 2.0)

    def toggle_sniper_mode(self) -> None:
        if self.choosing_upgrade or self.defeat:
            return
        self.sniper_mode = not self.sniper_mode
        self.positron_charge = 0.0
        self.positron_charging = False
        self.weapon_mode = "positron" if self.sniper_mode else "rifle"
        self.sound.play("unit_switch", 0.08)

    def trigger_knife_slash(self) -> None:
        if self.choosing_upgrade or self.defeat or self.knife_cd > 0.0:
            return
        self.weapon_mode = "knife"
        self.knife_cd = 0.42
        self.knife_swing_timer = 0.30
        self.sound.play("knife", 0.08)
        rng_m = 18.5 * (1.0 + self.upg_blade * 0.35)
        dmg = 52.0 * self.unit_spec["knife_mult"] * (1.0 + self.upg_blade * 0.45) * (1.8 if self.berserk_active else 1.0)
        nearest = self._nearest_enemy(36.0)
        if nearest is not None:
            to_e = normalize(vec3(nearest.pos[0] - self.player_pos[0], 0.0, nearest.pos[2] - self.player_pos[2]))
            self.player_yaw = math.atan2(to_e[0], to_e[2])
            self.player_vel[0] = to_e[0] * 36.0
            self.player_vel[2] = to_e[2] * 36.0
        hits = 0
        for e in list(self.enemies):
            if float(np.linalg.norm(e.pos - self.player_pos)) <= rng_m + e.radius:
                self._damage_enemy(e, dmg, dmg * 1.4, is_melee=True)
                hits += 1
        if hits > 0:
            self.sound.play("knife_hit", 0.06)
            self.cam_shake = max(self.cam_shake, 0.55)

    def trigger_longinus(self) -> None:
        if self.choosing_upgrade or self.defeat or self.longinus_cd > 0.0:
            return
        if not self.berserk_active and self.sync_ratio < 65.0:
            self.set_banner("シンクロ率65%以上でロンギヌスの槍を投擲可能！", 1.5)
            return
        self.spear_throw_timer = 0.50
        self.longinus_cd = max(4.5, 13.0 * (0.62 ** self.upg_longinus))
        self.sound.play("longinus_throw", 0.08)
        origin = self.player_chest + vec3(0.0, 2.0, 0.0)
        target = self._nearest_enemy(160.0)
        if target is not None:
            aim_dir = normalize(target.pos + vec3(0.0, 3.0, 0.0) - origin)
        else:
            aim_dir = normalize(vec3(-math.sin(self.cam_yaw), -math.sin(self.cam_pitch), -math.cos(self.cam_yaw)))
        self.player_yaw = math.atan2(aim_dir[0], aim_dir[2])
        self.spears.append(SpearProjectile(pos=origin, vel=aim_dir * 205.0, direction=aim_dir, spin=0.0))
        self.set_banner("ロンギヌスの槍・全域貫通投擲！！", 2.0)

    def trigger_berserk(self) -> None:
        if self.berserk_active or self.sync_ratio < 100.0:
            return
        self.berserk_active = True
        self.berserk_timer = 13.0
        self.sync_ratio = 400.0
        self.player_hp = min(self.player_max_hp, self.player_hp + 35.0)
        self.sound.play("berserk_roar", 0.4)
        self._trigger_aoe_pulse(self.player_chest, 32.0, 90.0, (1.0, 0.16, 0.24, 0.98))
        self.set_banner("WARNING: 初号機・暴走モード発動 // リミッター解除！", 3.0)

    def _trigger_aoe_pulse(self, center: np.ndarray, radius: float, dmg: float, color) -> None:
        self.cross_explosions.append(CrossExplosion(vec3(center[0], 0.0, center[2]), radius * 1.1, color, 0.72, 0.72))
        self.projectiles = [p for p in self.projectiles if p.from_player or float(np.linalg.norm(p.pos - center)) > radius]
        for e in list(self.enemies):
            if float(np.linalg.norm(e.pos - center)) <= radius + e.radius:
                self._damage_enemy(e, dmg, dmg * 1.6, is_melee=True)

    def _damage_enemy(self, e: WaveEnemy, hp_dmg: float, at_dmg: float, is_melee: bool = False) -> None:
        if e not in self.enemies:
            return
        if e.at > 0.0:
            e.at = max(0.0, e.at - at_dmg)
            e.hp -= hp_dmg * (0.4 if is_melee else 0.15)
        else:
            e.hp -= hp_dmg
        e.hurt_flash = 1.0
        self._spawn_sparks(e.pos + vec3(0, 3.0, 0), 8, (1.0, 0.35, 0.22, 1.0), 22.0)
        if e.hp <= 0.0:
            self.enemies.remove(e)
            self.kills += 1
            pts = 150 if e.kind == "drone" else (380 if e.kind == "mp_eva" else 1400)
            self.score += pts * self.wave
            self.sync_ratio = min(130.0 if not self.berserk_active else 400.0, self.sync_ratio + (6.0 if e.kind != "boss" else 22.0))
            if is_melee and self.upg_blade > 0:
                self.player_hp = min(self.player_max_hp, self.player_hp + 6.0 * self.upg_blade)
            sc = 18.0 if e.kind == "drone" else (32.0 if e.kind == "mp_eva" else 72.0)
            self.cross_explosions.append(CrossExplosion(vec3(e.pos[0], 0.0, e.pos[2]), sc, (1.0, 0.28, 0.18, 0.95), 0.95, 0.95))
            self.sound.play("cross_explosion", 0.14)

    def _spawn_sparks(self, origin: np.ndarray, count: int, color, speed: float = 20.0) -> None:
        for _ in range(count):
            d = normalize(vec3(random.uniform(-1, 1), random.uniform(-0.2, 1.1), random.uniform(-1, 1)))
            life = random.uniform(0.24, 0.58)
            self.particles.append(Particle(origin.copy(), d * speed * random.uniform(0.4, 1.1), random.uniform(0.35, 0.9), color, life, life))

    def _fire_rifle(self) -> None:
        if self.rifle_cd > 0.0 or self.reload_timer > 0.0:
            return
        if self.rifle_ammo <= 0:
            self.reload_timer = 1.25
            self.sound.play("reload", 0.1)
            return
        rate_mult = (0.74 ** self.upg_gatling) * (0.62 if (self.berserk_active or self.overdrive_timer > 0) else 1.0)
        self.rifle_cd = max(0.055, 0.145 * rate_mult)
        if not self.berserk_active and self.overdrive_timer <= 0.0:
            self.rifle_ammo -= 1
        self.sound.play("rifle", 0.05)
        muzzle = self.player_chest + vec3(math.sin(self.player_yaw), 0.1, math.cos(self.player_yaw)) * 3.8
        aim_dir = normalize(vec3(-math.sin(self.cam_yaw) * math.cos(self.cam_pitch), -math.sin(self.cam_pitch), -math.cos(self.cam_yaw) * math.cos(self.cam_pitch)))
        # Soft auto-magnet to enemy nearest the crosshair ray!
        best_e, best_dot = None, 0.92
        for e in self.enemies:
            to_e = normalize(e.pos + vec3(0, 3.5, 0) - muzzle)
            dt_v = float(np.dot(to_e, aim_dir))
            if dt_v > best_dot:
                best_dot, best_e = dt_v, e
        if best_e is not None:
            aim_dir = normalize(best_e.pos + vec3(0, 3.5, 0) - muzzle)
        self.player_yaw = math.atan2(aim_dir[0], aim_dir[2])
        dmg = 14.0 * self.unit_spec["rifle_mult"] * (1.0 + self.upg_gatling * 0.22) * (1.6 if self.berserk_active else 1.0)
        col = (1.0, 0.24, 0.34, 0.98) if self.berserk_active else (1.0, 0.86, 0.32, 0.98)
        self.projectiles.append(Projectile(muzzle, aim_dir * 180.0, True, dmg, 1.2, col, 1.5))
        self.beams.append(BeamFX(muzzle, muzzle + aim_dir * 6.0, 0.42, col, 0.06, 0.06))

    def _fire_positron(self, charge: float) -> None:
        self.positron_cd = max(1.4, 3.6 * (0.62 ** self.upg_yashima))
        self.positron_charge = 0.0
        self.positron_charging = False
        self.sound.play("positron_fire", 0.1)
        self.cam_shake = max(self.cam_shake, 1.2)
        origin = self.player_chest + vec3(math.sin(self.player_yaw), 0.15, math.cos(self.player_yaw)) * 4.0
        aim_dir = normalize(vec3(-math.sin(self.cam_yaw) * math.cos(self.cam_pitch), -math.sin(self.cam_pitch), -math.cos(self.cam_yaw) * math.cos(self.cam_pitch)))
        self.player_yaw = math.atan2(aim_dir[0], aim_dir[2])
        end = origin + aim_dir * 220.0
        dmg = (180.0 + 130.0 * charge) * (1.0 + self.upg_yashima * 0.25)
        # Piercing Positron Rail Beam slices straight through EVERY enemy along the beam!
        for e in list(self.enemies):
            seg = end - origin
            t = float(np.dot(e.pos + vec3(0, 3.0, 0) - origin, seg)) / max(float(np.dot(seg, seg)), 1e-4)
            if 0.0 <= t <= 1.0:
                cl = origin + seg * t
                if float(np.linalg.norm(e.pos + vec3(0, 3.0, 0) - cl)) <= e.radius + 5.0:
                    self._damage_enemy(e, dmg, dmg * 2.0, is_melee=True)
        self.beams.append(BeamFX(origin, end, 2.4, (0.28, 0.84, 1.0, 0.96), 0.58, 0.58))
        self.beams.append(BeamFX(origin, end, 0.95, (1.0, 0.98, 0.96, 1.0), 0.44, 0.44))

    def _spawn_supply_drop(self) -> None:
        ang = random.uniform(0, math.tau)
        dist = random.uniform(22.0, 52.0)
        spec = random.choice([
            ("heal", "緊急装甲＆リアクター修復ポッド", (0.25, 1.0, 0.45, 0.95)),
            ("overdrive", "10秒間アンリミテッド出力ポッド", (1.0, 0.65, 0.15, 0.95)),
            ("sync", "シンクロ率+55%＆槍装填ポッド", (0.85, 0.28, 1.0, 0.95)),
            ("n2", "N2地雷・全域掃討ポッド", (0.30, 0.86, 1.0, 0.95)),
        ])
        self.drops.append(SupplyDropPod(vec3(math.cos(ang) * dist, 52.0, math.sin(ang) * dist), spec[0], spec[1], spec[2]))
        self.set_banner(f"NERV補給ポッド投下：{spec[1]}！（接触で回収）", 2.6)
        self.sound.play("unit_switch", 0.1)

    def update(self, dt: float, keys, mouse_buttons, action_input=None) -> None:
        dt = min(dt, 0.05)
        self.elapsed += dt
        if self.banner_timer > 0.0:
            self.banner_timer = max(0.0, self.banner_timer - dt)
        if self.choosing_upgrade:
            return
        if self.defeat:
            self.defeat_timer -= dt
            self._update_vfx(dt)
            if self.defeat_timer <= 0.0:
                self.finished = True
            return

        # Cooldowns
        self.cam_shake = max(0.0, self.cam_shake - dt * 2.5)
        self.hurt_flash = max(0.0, self.hurt_flash - dt * 2.5)
        self.invuln_timer = max(0.0, self.invuln_timer - dt)
        self.rifle_cd = max(0.0, self.rifle_cd - dt)
        self.knife_cd = max(0.0, self.knife_cd - dt)
        self.knife_swing_timer = max(0.0, self.knife_swing_timer - dt)
        self.dash_cooldown = max(0.0, self.dash_cooldown - dt)
        self.at_nova_cd = max(0.0, self.at_nova_cd - dt)
        self.positron_cd = max(0.0, self.positron_cd - dt)
        self.longinus_cd = max(0.0, self.longinus_cd - dt)
        self.spear_throw_timer = max(0.0, self.spear_throw_timer - dt)
        self.overdrive_timer = max(0.0, self.overdrive_timer - dt)
        self.unit_switch_cd = max(0.0, self.unit_switch_cd - dt)
        self.sniper_zoom += ((1.0 if self.sniper_mode else 0.0) - self.sniper_zoom) * min(1.0, dt * 10.0)
        if self.reload_timer > 0.0:
            self.reload_timer -= dt
            if self.reload_timer <= 0.0:
                self.rifle_ammo = self.rifle_max_ammo
        if self.berserk_active:
            self.berserk_timer -= dt
            if self.berserk_timer <= 0.0:
                self.berserk_active = False
                self.sync_ratio = 70.0
        self.berserk_blend += ((1.0 if self.berserk_active else 0.0) - self.berserk_blend) * min(1.0, dt * 4.0)

        # Player Movement
        fwd = vec3(-math.sin(self.cam_yaw), 0.0, -math.cos(self.cam_yaw))
        right = vec3(math.cos(self.cam_yaw), 0.0, -math.sin(self.cam_yaw))
        def held(act: str, kc: int) -> bool:
            return action_input.is_action_held(act, keys) if action_input is not None else bool(keys[kc])

        move = vec3(0.0, 0.0, 0.0)
        if held("forward", pygame.K_w):
            move += fwd
        if held("backward", pygame.K_s):
            move -= fwd
        if held("right", pygame.K_d):
            move += right
        if held("left", pygame.K_a):
            move -= right
        mlen = float(np.linalg.norm(move))
        if mlen > 0.05:
            move /= mlen

        if held("dash", pygame.K_LSHIFT) and self.dash_cooldown <= 0.0:
            self.dash_timer = 0.22
            self.dash_cooldown = 0.95 * self.unit_spec["dash_cd_mult"]
            self.dash_dir = move.copy() if mlen > 0.05 else fwd.copy()
            self.sound.play("dash", 0.1)

        if self.dash_timer > 0.0:
            self.dash_timer -= dt
            self.player_vel[0] = self.dash_dir[0] * PLAYER_DASH_SPEED
            self.player_vel[2] = self.dash_dir[2] * PLAYER_DASH_SPEED
        else:
            spd = PLAYER_WALK_SPEED * self.unit_spec["speed_mult"] * (1.25 if self.berserk_active else 1.0)
            self.player_vel[0] += (move[0] * spd - self.player_vel[0]) * min(1.0, dt * 11.0)
            self.player_vel[2] += (move[2] * spd - self.player_vel[2]) * min(1.0, dt * 11.0)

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
        if r > ARENA_RADIUS - 6.0:
            sc = (ARENA_RADIUS - 6.0) / r
            self.player_pos[0] *= sc
            self.player_pos[2] *= sc
        if mlen > 0.1:
            target_yaw = math.atan2(move[0], move[2])
            diff = (target_yaw - self.player_yaw + math.pi) % (2 * math.pi) - math.pi
            self.player_yaw += diff * min(1.0, dt * 10.0)
            self.stride_phase += dt * 10.0

        # A.T. Field (+ AT Nova shockwave upgrade!)
        want_at = bool(mouse_buttons[2] or held("at_field", pygame.K_e))
        if want_at and self.at_energy > 4.0 and not self.sniper_mode:
            if not self.at_was_active:
                self.sound.play("at_deploy", 0.15)
                if self.upg_at_nova > 0 and self.at_nova_cd <= 0.0:
                    self.at_nova_cd = 2.6
                    self._trigger_aoe_pulse(self.player_chest, 24.0 + self.upg_at_nova * 5.0, 55.0 * self.upg_at_nova, (1.0, 0.62, 0.16, 0.95))
            self.at_active = True
            self.at_energy = max(0.0, self.at_energy - 26.0 * dt)
        else:
            self.at_active = False
            self.at_energy = min(self.at_max_energy, self.at_energy + 20.0 * dt)
        self.at_was_active = self.at_active

        # Firing
        if self.sniper_mode:
            if mouse_buttons[0] and self.positron_cd <= 0.0:
                self.positron_charging = True
                spd_c = self.unit_spec["positron_speed"] * (1.0 + self.upg_yashima * 0.45) * (1.6 if self.overdrive_timer > 0 else 1.0)
                self.positron_charge = min(1.0, self.positron_charge + dt * 0.72 * spd_c)
            elif self.positron_charging:
                if self.positron_charge >= 0.25:
                    self._fire_positron(self.positron_charge)
                else:
                    self.positron_charge = 0.0
                    self.positron_charging = False
        elif mouse_buttons[0] and not self.at_active:
            self._fire_rifle()

        # Supply Drops
        self.drop_spawn_timer -= dt
        if self.drop_spawn_timer <= 0.0 and len(self.drops) < 2:
            self.drop_spawn_timer = 19.0
            self._spawn_supply_drop()
        kept_drops = []
        for d in self.drops:
            d.life -= dt
            if d.pos[1] > 0.0:
                d.pos[1] = max(0.0, d.pos[1] - 24.0 * dt)
            if float(np.linalg.norm(d.pos - self.player_pos)) < 8.5:
                self.sound.play("vn_choice", 0.05)
                if d.kind == "heal":
                    self.player_hp = min(self.player_max_hp, self.player_hp + 38.0)
                    self.hq_hp = min(self.hq_max_hp, self.hq_hp + 22.0)
                elif d.kind == "overdrive":
                    self.overdrive_timer = 10.0
                elif d.kind == "sync":
                    self.sync_ratio = min(130.0, self.sync_ratio + 55.0)
                    self.longinus_cd = 0.0
                elif d.kind == "n2":
                    self._trigger_aoe_pulse(d.pos, 52.0, 120.0, (0.34, 0.88, 1.0, 0.98))
                self.set_banner(f"補給ポッド回収：{d.label}！", 2.2)
                continue
            if d.life > 0.0:
                kept_drops.append(d)
        self.drops = kept_drops

        # Update Enemies
        dmg_red = max(0.45, 1.0 - self.upg_armor * 0.15)
        for e in list(self.enemies):
            e.hurt_flash = max(0.0, e.hurt_flash - dt * 4.0)
            e.bob_phase += dt * 3.5
            # Drones prioritize HQ Core; MP-EVAs & Bosses hunt Player or HQ
            target_pt = self.hq_pos if (e.kind == "drone" or float(np.linalg.norm(e.pos - self.hq_pos)) < 26.0) else self.player_pos
            to_t = target_pt - e.pos
            to_xz = vec3(to_t[0], 0.0, to_t[2])
            dist = float(np.linalg.norm(to_xz))
            if dist > 0.2:
                d_xz = to_xz / dist
                e.yaw = math.atan2(d_xz[0], d_xz[2])
                if dist > (7.5 if e.kind != "boss" else 22.0):
                    e.pos[0] += d_xz[0] * e.speed * dt
                    e.pos[2] += d_xz[2] * e.speed * dt

            e.attack_cd -= dt
            if e.kind == "drone" and float(np.linalg.norm(e.pos - self.hq_pos)) < 10.5:
                self.hq_hp = max(0.0, self.hq_hp - 12.0 * dmg_red)
                self.cam_shake = max(self.cam_shake, 0.7)
                self.cross_explosions.append(CrossExplosion(vec3(e.pos[0], 0.0, e.pos[2]), 24.0, (1.0, 0.25, 0.18, 0.95), 0.75, 0.75))
                self.sound.play("cross_explosion", 0.2)
                self.enemies.remove(e)
                continue
            if e.attack_cd <= 0.0:
                e.attack_cd = 2.6 if e.kind == "drone" else (2.1 if e.kind == "mp_eva" else 2.2)
                if e.kind == "mp_eva" and float(np.linalg.norm(e.pos - self.player_pos)) < 12.0:
                    self._hit_player(16.0 * dmg_red)
                else:
                    origin = e.pos + vec3(0.0, 5.0, 0.0)
                    t_pt = self.player_chest if random.random() < 0.65 else (self.hq_pos + vec3(0.0, 5.0, 0.0))
                    d = normalize(t_pt - origin)
                    self.projectiles.append(Projectile(origin, d * 68.0, False, (12.0 if e.kind == "drone" else 18.0) * dmg_red, 1.8, (1.0, 0.22, 0.30, 0.95), 3.0))
                    self.sound.play("barrage_fire", 0.25)

        # Update Projectiles & Longinus Spears
        alive_p = []
        for p in self.projectiles:
            p.life -= dt
            if p.life <= 0.0:
                continue
            p.pos = p.pos + p.vel * dt
            if p.from_player:
                hit = False
                for e in list(self.enemies):
                    if float(np.linalg.norm(p.pos - (e.pos + vec3(0, 3.5, 0)))) <= e.radius + 2.0:
                        self._damage_enemy(e, p.damage, p.damage * 0.9)
                        hit = True
                        break
                if hit:
                    continue
            else:
                if float(np.linalg.norm(p.pos - self.player_chest)) < 4.5 + p.radius:
                    self._hit_player(p.damage)
                    continue
                if float(np.linalg.norm(p.pos - (self.hq_pos + vec3(0, 5.0, 0)))) < 7.0:
                    self.hq_hp = max(0.0, self.hq_hp - p.damage * 0.55)
                    self._spawn_sparks(p.pos, 10, (0.35, 0.85, 1.0, 1.0), 20.0)
                    continue
            alive_p.append(p)
        self.projectiles = alive_p

        alive_sp = []
        for sp in self.spears:
            sp.life -= dt
            if sp.life <= 0.0:
                continue
            sp.pos = sp.pos + sp.vel * dt
            sp.spin += dt * 18.0
            hit = False
            for e in list(self.enemies):
                if float(np.linalg.norm(sp.pos - (e.pos + vec3(0, 3.5, 0)))) <= e.radius + 5.0:
                    rad = 26.0 * (1.0 + self.upg_longinus * 0.55)
                    self._trigger_aoe_pulse(sp.pos, rad, 185.0, (1.0, 0.14, 0.22, 0.98))
                    self.sound.play("at_break", 0.06)
                    self.cam_shake = max(self.cam_shake, 1.2)
                    hit = True
                    break
            if not hit:
                alive_sp.append(sp)
        self.spears = alive_sp

        # Check Defeat or Wave Clear!
        if self.hq_hp <= 0.0 or self.player_hp <= 0.0:
            self.defeat = True
            self.defeat_timer = 3.2
            self.defeat_reason = "NERV本部リアクター大破" if self.hq_hp <= 0.0 else "EVA機体大破・沈黙"
            if self.archive:
                self.archive.record_mode_score("survival", self.score, f"WAVE {self.wave:02d}", wave=self.wave)
            return

        if not self.enemies:
            if self.archive:
                self.archive.record_mode_score("survival", self.score, f"WAVE {self.wave:02d}", wave=self.wave)
            self._open_magi_upgrades()

        # Animation & Camera
        hspd = math.hypot(self.player_vel[0], self.player_vel[2])
        self.eva_anim.update(
            dt, self.elapsed, hspd, self.stride_phase, self.on_ground,
            self.dash_timer, self.at_active, self.knife_swing_timer,
            self.weapon_mode, max(0.0, min(1.0, self.rifle_cd / 0.15)), self.berserk_active,
            self.spear_throw_timer, self.sniper_mode,
        )
        self._update_vfx(dt)
        fov = 58.0 - self.sniper_zoom * 30.0
        self.proj_mat = mat4_perspective(fov, self.aspect, 0.6, 440.0)
        dist = 24.0 * (1.0 - self.sniper_zoom * 0.65)
        pivot = self.player_pos + vec3(0.0, 9.2, 0.0)
        offset = vec3(math.sin(self.cam_yaw) * math.cos(self.cam_pitch) * dist, math.sin(self.cam_pitch) * dist + 2.5, math.cos(self.cam_yaw) * math.cos(self.cam_pitch) * dist)
        self.cam_pos = self.cam_pos + (pivot + offset - self.cam_pos) * min(1.0, dt * 11.0)
        self.cam_pos[1] = max(3.0, self.cam_pos[1])
        look_t = pivot - vec3(math.sin(self.cam_yaw), math.sin(self.cam_pitch) * 0.6, math.cos(self.cam_yaw)) * 30.0
        self.view_mat = mat4_look_at(self.cam_pos, look_t, vec3(0.0, 1.0, 0.0))

    def _hit_player(self, dmg: float) -> None:
        if self.invuln_timer > 0.0 or self.dash_timer > 0.0:
            return
        if self.at_active and self.at_energy > 8.0:
            self.at_energy = max(0.0, self.at_energy - dmg)
            self.at_impact_flash = 1.0
            self.sound.play("at_block", 0.12)
            return
        self.player_hp = max(0.0, self.player_hp - dmg * self.unit_spec["dmg_taken_mult"])
        self.hurt_flash = 1.0
        self.invuln_timer = 0.35
        self.sound.play("hit", 0.1)

    def _update_vfx(self, dt: float) -> None:
        self.beams = [b for b in self.beams if (setattr(b, "life", b.life - dt) or True) and b.life > 0.0]
        self.cross_explosions = [c for c in self.cross_explosions if (setattr(c, "life", c.life - dt) or True) and c.life > 0.0]
        alive = []
        for pt in self.particles:
            pt.life -= dt
            if pt.life > 0.0:
                pt.pos = pt.pos + pt.vel * dt
                alive.append(pt)
        self.particles = alive

    def render_3d(self, renderer: Renderer3D) -> None:
        renderer.begin_frame(self.view_mat, self.proj_mat, self.cam_pos, self.cam_yaw, self.cam_pitch, self.elapsed, self.berserk_blend, self.map_spec["atmosphere"])
        renderer.draw_cel_mesh(self.env_meshes[self.map_spec["ground_key"]], np.identity(4, dtype=np.float32), outline_width=0.0, fog_density=0.0036)
        renderer.draw_cel_mesh(self.env_meshes[self.map_spec["backdrop_key"]], np.identity(4, dtype=np.float32), outline_width=0.0, fog_density=0.0042)

        fx_props = []
        for prop in self.map_props:
            if prop.is_fx:
                fx_props.append(prop)
                continue
            pm = self.env_meshes.get(prop.mesh_key)
            if pm:
                renderer.draw_cel_mesh(pm, mat4_trs(prop.pos, prop.rot_xyz, prop.scale), tint=prop.tint, emissive=prop.emissive, outline_width=prop.outline_width, fog_density=prop.fog_density)

        for b in self.buildings:
            cm = self.env_meshes.get(b.mesh_key, self.env_meshes["building"])
            sx = max(b.w * b.width_ratio, b.h * 0.60)
            renderer.draw_cel_mesh(cm, mat4_trs((b.x, -0.5, b.z), (0.0, b.yaw, 0.0), (sx, b.h, sx)), tint=b.tint, outline_width=0.0)

        # Central NERV HQ Energy Core Reactor!
        hq_tint = (1.3, 0.65, 0.65) if self.hq_hp < 35.0 else (0.95, 1.05, 1.15)
        renderer.draw_cel_mesh(self.env_meshes["hq_core"], mat4_trs((0.0, 0.0, 0.0), (0.0, self.elapsed * 0.4, 0.0)), tint=hq_tint, emissive=0.22, outline_width=0.06)

        # Supply Drop Pods + glowing vertical pickup beacon!
        for d in self.drops:
            renderer.draw_cel_mesh(self.env_meshes["supply_pod"], mat4_trs(d.pos, (0.0, self.elapsed * 1.5, 0.0)), emissive=0.35, outline_width=0.05)
            renderer.draw_fx_mesh(self.env_meshes["beam_box"], mat4_trs((d.pos[0], 0.0, d.pos[2]), (-math.pi * 0.5, 0.0, 0.0), (1.4, 1.4, 75.0)), color=(d.color[0], d.color[1], d.color[2], 0.24), additive=True)

        # Player EVA (Each unit renders its own authentic sculpted 3D helmet & shoulder model!)
        root = mat4_trs(self.player_pos, (0.0, self.player_yaw, 0.0))
        eva_mesh = self.eva_rig.get_mesh(self.active_unit)
        eva_mesh.texture_id = self.unit_textures.get(self.active_unit, eva_mesh.texture_id)
        renderer.draw_cel_mesh(eva_mesh, root, outline_width=0.042, bone_mats=self.eva_anim.skin_mats)
        draw_eva_unit_attachments(renderer, self.active_unit, root, self.eva_anim, self.eva_weapons)
        hand_m = root @ self.eva_anim.get_bone_world_matrix("RightHand")
        wk = "positron" if self.sniper_mode else ("knife" if self.knife_swing_timer > 0 else ("eva08_twin_gun" if self.active_unit == "eva08" else "rifle"))
        renderer.draw_cel_mesh(self.eva_weapons[wk], hand_m @ get_weapon_grip_matrix(wk), outline_width=0.04)

        # Enemies (Sub-Core Drones, Winged Mass-Production EVAs, Elite Bosses!)
        for e in self.enemies:
            tint = (1.6, 0.6, 0.6) if e.hurt_flash > 0.2 else (1.0, 1.0, 1.0)
            if e.kind == "drone":
                m = mat4_trs((e.pos[0], e.pos[1] + math.sin(e.bob_phase) * 1.2, e.pos[2]), (0.0, self.elapsed * 2.5, 0.0), (1.25, 1.25, 1.25))
                renderer.draw_cel_mesh(self.env_meshes["angel_drone"], m, tint=tint, emissive=0.35, outline_width=0.06)
            elif e.kind == "mp_eva":
                m = mat4_trs((e.pos[0], e.pos[1] + abs(math.sin(e.bob_phase)) * 1.1, e.pos[2]), (0.14, e.yaw, 0.0), (1.15, 1.15, 1.15))
                renderer.draw_cel_mesh(self.env_meshes["mp_eva"], m, tint=tint, outline_width=0.05)
            else:
                mk = "ramiel" if e.boss_ep == 2 else ("zeruel_body" if e.boss_ep == 3 else "sachiel_torso")
                yoff = 0.0 if e.boss_ep != 1 else 7.2
                m = mat4_trs((e.pos[0], e.pos[1] + yoff, e.pos[2]), (0.0, self.elapsed if e.boss_ep == 2 else e.yaw, 0.0), (1.1, 1.1, 1.1))
                renderer.draw_cel_mesh(self.angel_meshes[mk], m, tint=tint, emissive=0.22, outline_width=0.08)

        # VFX
        for prop in fx_props:
            fm = self.env_meshes.get(prop.mesh_key)
            if fm:
                renderer.draw_fx_mesh(fm, mat4_trs(prop.pos, prop.rot_xyz, prop.scale), color=prop.fx_color, additive=True)
        for p in self.projectiles:
            renderer.draw_fx_mesh(self.env_meshes["sphere"], mat4_trs(p.pos, scale=(p.radius, p.radius, p.radius)), color=p.color, additive=True)
        for bm in self.beams:
            seg = bm.end - bm.start
            ln = float(np.linalg.norm(seg))
            if ln > 0.1:
                renderer.draw_fx_mesh(self.env_meshes["beam_box"], mat4_look_direction(bm.start, seg, (bm.radius, bm.radius, ln)), color=bm.color, additive=True)
        for cx in self.cross_explosions:
            rat = cx.life / max(cx.max_life, 1e-4)
            s = cx.scale * (1.0 + (1.0 - rat) * 0.4)
            renderer.draw_fx_mesh(self.env_meshes["cross_pillar"], mat4_trs(cx.pos, (0.0, self.elapsed * 0.4, 0.0), (s * 0.55, s, s * 0.55)), color=(cx.color[0], cx.color[1], cx.color[2], cx.color[3] * rat), additive=True)
        for pt in self.particles:
            s = pt.size * (pt.life / max(pt.max_life, 1e-4))
            renderer.draw_fx_mesh(self.env_meshes["sphere"], mat4_trs(pt.pos, scale=(s, s, s)), color=pt.color, additive=True)
        for sp in self.spears:
            m_sp = mat4_look_direction(sp.pos, sp.direction) @ mat4_trs((0, 0, 0), (0, 0, sp.spin), (1.15, 1.15, 1.15))
            renderer.draw_cel_mesh(self.eva_weapons["longinus"], m_sp, emissive=0.65, outline_width=0.05)

        if self.at_active:
            fwd = vec3(math.sin(self.player_yaw), 0.0, math.cos(self.player_yaw))
            renderer.draw_at_field(mat4_look_direction(self.player_chest + fwd * 5.0, fwd, (7.4, 7.4, 1.0)), self.elapsed, 0.9, self.at_impact_flash, self.unit_spec["at_color"])

    def render_hud(self, surf: pygame.Surface) -> None:
        surf.fill((0, 0, 0, 0))
        w, h = WINDOW_WIDTH, WINDOW_HEIGHT

        # Top Center: Wave Status + NERV HQ Core Health Bar
        bw = 480
        bx = (w - bw) // 2
        pygame.draw.rect(surf, HUD_PANEL_BG, (bx - 14, 14, bw + 28, 72))
        pygame.draw.rect(surf, HUD_AMBER, (bx - 14, 14, bw + 28, 72), 2)
        surf.blit(self.f_sm.render(f"NERV防衛 WAVE {self.wave:02d}  |  残存使徒: {len(self.enemies)}  |  SCORE: {self.score:,}", True, HUD_AMBER_BRIGHT), (bx, 20))
        frac = max(0.0, self.hq_hp / self.hq_max_hp)
        pygame.draw.rect(surf, (24, 34, 48, 220), (bx, 48, bw, 16))
        pygame.draw.rect(surf, HUD_CYAN if frac > 0.35 else HUD_RED, (bx, 48, int(bw * frac), 16))
        surf.blit(self.f_xs.render(f"NERV本部リアクター耐久: {int(self.hq_hp)}%", True, HUD_WHITE), (bx + 8, 47))

        # Bottom Left: EVA Status
        pygame.draw.rect(surf, HUD_PANEL_BG, (24, h - 136, 360, 114))
        pygame.draw.rect(surf, self.unit_spec["hud_color"], (24, h - 136, 360, 114), 2)
        surf.blit(self.f_sm.render(f"{self.unit_spec['name_cn']}  |  シンクロ {self.sync_ratio:.0f}%", True, HUD_WHITE), (36, h - 128))
        pygame.draw.rect(surf, (30, 16, 20, 220), (36, h - 98, 336, 13))
        pygame.draw.rect(surf, HUD_GREEN, (36, h - 98, int(336 * self.player_hp / self.player_max_hp), 13))
        pygame.draw.rect(surf, (18, 24, 38, 220), (36, h - 80, 336, 10))
        pygame.draw.rect(surf, HUD_CYAN, (36, h - 80, int(336 * self.at_energy / max(self.at_max_energy, 1.0)), 10))
        surf.blit(self.f_xs.render(f"残弾:{self.rifle_ammo}/{self.rifle_max_ammo} | [G]槍:{'可能' if self.longinus_cd<=0 else f'{self.longinus_cd:.1f}s'} | [V]陽電子 | [B]暴走", True, HUD_AMBER_BRIGHT), (36, h - 60))
        surf.blit(self.f_xs.render(f"強化: 銃+{self.upg_gatling} 刀+{self.upg_blade} 陽電子+{self.upg_yashima} 槍+{self.upg_longinus} 衝撃+{self.upg_at_nova}", True, HUD_CYAN), (36, h - 40))

        # Center Crosshair
        cx, cy = w // 2, h // 2
        if self.sniper_mode:
            draw_octagon(surf, cx, cy, 46, HUD_CYAN, 2)
            pygame.draw.rect(surf, (12, 20, 32, 210), (cx - 120, cy + 72, 240, 16))
            pygame.draw.rect(surf, HUD_CYAN, (cx - 120, cy + 72, int(240 * self.positron_charge), 16))
        else:
            draw_octagon(surf, cx, cy, 18, HUD_AMBER_BRIGHT, 2)

        if self.banner_timer > 0.0 and not self.choosing_upgrade:
            bs = self.f_md.render(self.banner, True, HUD_WHITE)
            bw2 = bs.get_width() + 44
            pygame.draw.rect(surf, (14, 10, 22, 215), (cx - bw2 // 2, 102, bw2, 40))
            pygame.draw.rect(surf, HUD_AMBER, (cx - bw2 // 2, 102, bw2, 40), 2)
            surf.blit(bs, (cx - bs.get_width() // 2, 108))

        # MAGI Roguelike 3-Choice Upgrade Overlay!
        if self.choosing_upgrade:
            dim = pygame.Surface((w, h), pygame.SRCALPHA)
            dim.fill((6, 8, 18, 195))
            surf.blit(dim, (0, 0))
            hdr = self.f_lg.render(f"WAVE {self.wave:02d} 迎撃成功・MAGI戦術強化モジュール選択", True, HUD_AMBER_BRIGHT)
            surf.blit(hdr, (cx - hdr.get_width() // 2, 118))
            sub = self.f_sm.render("カードを選択、または [1] / [2] / [3] キーで戦術強化を適用し、次波を迎撃せよ！", True, HUD_CYAN)
            surf.blit(sub, (cx - sub.get_width() // 2, 178))

            self.upgrade_rects = []
            cw, ch, gap = 330, 250, 34
            start_x = cx - (cw * 3 + gap * 2) // 2
            for i, (_uid, title, desc, col) in enumerate(self.upgrade_choices):
                rect = pygame.Rect(start_x + i * (cw + gap), 240, cw, ch)
                self.upgrade_rects.append(rect)
                hov = (self.hovered_upg == i)
                pygame.draw.rect(surf, (24, 20, 38, 240) if hov else (14, 12, 24, 225), rect)
                pygame.draw.rect(surf, HUD_WHITE if hov else col, rect, 3 if hov else 2)
                draw_hex_polygon(surf, rect.centerx, rect.y + 54, 28, col, 3)
                nt = self.f_md.render(f"[{i+1}]", True, col)
                surf.blit(nt, (rect.centerx - nt.get_width() // 2, rect.y + 40))
                tt = self.f_md.render(title, True, HUD_WHITE)
                surf.blit(tt, (rect.centerx - tt.get_width() // 2, rect.y + 102))
                # Wrap description cleanly
                mid = len(desc) // 2
                d1 = self.f_xs.render(desc[:mid], True, (220, 222, 232))
                d2 = self.f_xs.render(desc[mid:], True, (220, 222, 232))
                surf.blit(d1, (rect.centerx - d1.get_width() // 2, rect.y + 150))
                surf.blit(d2, (rect.centerx - d2.get_width() // 2, rect.y + 174))


# ===========================================================================
# MODE 2: OPERATION YASHIMA PURE OPTICAL SNIPER DEFENSE TRIAL
# ===========================================================================

@dataclass(eq=False)
class SniperTarget:
    pos: np.ndarray
    vel: np.ndarray
    radius: float
    kind: str  # "missile" | "drone"
    hp: float = 1.0


class YashimaSniperTrialScene:
    """Pure Operation Yashima Optical Sniper Defense: protect 3D Shielding EVA-00 & snipe Ramiel across 3 phases!"""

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
        self.rei_anim = EvaAnimator(eva_rig)
        self.map_spec = CHAPTER_MAP_SPECS[2]
        self.buildings, self.map_props, self.power_cables = generate_chapter_map(2, vec3(15.0, 0.0, 48.0))

        self.aspect = 1280.0 / 720.0
        self.elapsed = 0.0
        self.finished = False
        self.victory = False
        self.defeat = False
        self.end_timer = 0.0
        self.victory_elapsed = 0.0

        # Scoring & Defense
        self.shield_hp = 100.0
        self.ramiel_hp = 100.0
        self.ramiel_phase = 1
        self.score = 0
        self.combo = 0
        self.max_combo = 0
        self.counter_snipes = 0

        # Sniper Optical Scope State (Aim directly with cursor in UI coords!)
        self.aim_x = WINDOW_WIDTH * 0.5
        self.aim_y = WINDOW_HEIGHT * 0.44
        self.zoomed = False
        self.charge = 0.0
        self.charging = False
        self.shot_cd = 0.0
        self.longinus_gauge = 0.0

        # Ramiel State
        self.ramiel_pos = vec3(0.0, 22.0, -56.0)
        self.ramiel_target_pos = vec3(0.0, 22.0, -56.0)
        self.ramiel_state = "glide"  # "glide" | "charge_beam"
        self.ramiel_timer = 4.2
        self.missile_timer = 1.6
        self.targets: list[SniperTarget] = []
        self.beams: list[BeamFX] = []
        self.crosses: list[CrossExplosion] = []
        self.cam_shake = 0.0
        self.banner = "ヤシマ作戦・全国電力1億8千万キロワット供給！クリック迎撃・長押し充填で第6の使徒を撃て！"
        self.banner_timer = 4.5

        self.cam_pos = vec3(0.0, 12.5, 48.0)
        self.view_mat = mat4_look_at(self.cam_pos, vec3(0.0, 18.0, -50.0), vec3(0.0, 1.0, 0.0))
        self.proj_mat = mat4_perspective(46.0, self.aspect, 0.6, 440.0)

        self.f_xs = load_eva_font(14, serif=False, bold=True)
        self.f_sm = load_eva_font(18, serif=False, bold=True)
        self.f_md = load_eva_font(24, serif=False, bold=True)
        self.f_lg = load_eva_font(42, serif=True, bold=True)
        self.sound.play("nerv_alarm", 0.4)

    def handle_event(self, ui_event: pygame.event.Event) -> None:
        if self.victory or self.defeat:
            if ui_event.type in (pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN):
                self.finished = True
            return
        if ui_event.type == pygame.MOUSEMOTION:
            self.aim_x, self.aim_y = float(ui_event.pos[0]), float(ui_event.pos[1])
        elif ui_event.type == pygame.MOUSEBUTTONDOWN:
            if ui_event.button == 1 and self.shot_cd <= 0.0:
                self.charging = True
            elif ui_event.button == 3:
                self.zoomed = not self.zoomed
                self.sound.play("unit_switch", 0.06)
        elif ui_event.type == pygame.MOUSEBUTTONUP and ui_event.button == 1 and self.charging:
            self._fire_shot(self.charge)
            self.charging = False
            self.charge = 0.0
        elif ui_event.type == pygame.KEYDOWN:
            if ui_event.key in (pygame.K_SPACE, pygame.K_g) and self.longinus_gauge >= 100.0:
                self._fire_emergency_longinus()

    def _fire_emergency_longinus(self) -> None:
        self.longinus_gauge = 0.0
        self.sound.play("longinus_throw", 0.08)
        self.sound.stop("beam_charge", 80)
        # Wipes all missiles + deals massive boss damage!
        for t in self.targets:
            self.crosses.append(CrossExplosion(t.pos.copy(), 18.0, (1.0, 0.16, 0.24, 0.95), 0.7, 0.7))
        self.score += len(self.targets) * 350 + 2200
        self.targets.clear()
        self.ramiel_hp = max(0.0, self.ramiel_hp - 22.0)
        self.ramiel_state = "glide"
        self.ramiel_timer = 3.5
        self.beams.append(BeamFX(self.cam_pos + vec3(0, -2, -3), self.ramiel_pos.copy(), 2.2, (1.0, 0.14, 0.24, 0.98), 0.65, 0.65))
        self.crosses.append(CrossExplosion(self.ramiel_pos.copy(), 48.0, (1.0, 0.14, 0.24, 0.98), 1.1, 1.1))
        self.banner = "ロンギヌスの槍・緊急投擲！！全飛来体を消去しラミエルに大打撃！"
        self.banner_timer = 2.6

    def _fire_shot(self, charge: float) -> None:
        self.shot_cd = 0.22 if charge < 0.35 else 0.45
        is_heavy = charge >= 0.45
        self.sound.play("positron_fire" if is_heavy else "rifle", 0.05)
        self.cam_shake = max(self.cam_shake, 0.9 if is_heavy else 0.25)

        # Project all targets & Ramiel to 1280x720 screen space to check sniper crosshair hit!
        hit_any = False
        hit_r = 46.0 if is_heavy else 34.0
        beam_orig = self.cam_pos + vec3(3.4, -3.2, -10.5)
        for t in list(self.targets):
            pr = project_to_screen(t.pos, self.view_mat, self.proj_mat, WINDOW_WIDTH, WINDOW_HEIGHT)
            if pr is not None and math.hypot(pr[0] - self.aim_x, pr[1] - self.aim_y) <= hit_r:
                self.targets.remove(t)
                self.combo += 1
                self.max_combo = max(self.max_combo, self.combo)
                self.score += int(250 * (1.0 + min(self.combo, 15) * 0.2))
                self.longinus_gauge = min(100.0, self.longinus_gauge + 14.0)
                self.crosses.append(CrossExplosion(t.pos.copy(), 18.0, (0.34, 0.88, 1.0, 0.95), 0.65, 0.65))
                self.beams.append(BeamFX(beam_orig, t.pos.copy(), 1.05 if is_heavy else 0.55, (0.32, 0.86, 1.0, 0.96), 0.36, 0.36))
                hit_any = True
                if not is_heavy:
                    break

        pr_ram = project_to_screen(self.ramiel_pos, self.view_mat, self.proj_mat, WINDOW_WIDTH, WINDOW_HEIGHT)
        if pr_ram is not None and math.hypot(pr_ram[0] - self.aim_x, pr_ram[1] - self.aim_y) <= (74.0 if is_heavy else 54.0):
            hit_any = True
            self.combo += 1
            self.max_combo = max(self.max_combo, self.combo)
            self.longinus_gauge = min(100.0, self.longinus_gauge + (24.0 if is_heavy else 8.0))
            if self.ramiel_state == "charge_beam" and is_heavy:
                # MIRACLE COUNTER-SNIPE!
                self.sound.stop("beam_charge", 80)
                self.sound.play("at_break", 0.08)
                self.ramiel_state = "glide"
                self.ramiel_timer = 3.8
                self.ramiel_hp = max(0.0, self.ramiel_hp - (16.0 + 10.0 * charge))
                self.counter_snipes += 1
                self.score += 3000 + self.combo * 150
                self.banner = "ヤシマ作戦・奇跡のカウンター狙撃！！加粒子砲チャージ中のコアを直撃！！ +3000 PTS"
                self.banner_timer = 2.6
                self.crosses.append(CrossExplosion(self.ramiel_pos.copy(), 52.0, (0.38, 0.92, 1.0, 0.98), 1.0, 1.0))
            else:
                dmg = (9.5 + 8.5 * charge) if is_heavy else 3.2
                self.ramiel_hp = max(0.0, self.ramiel_hp - dmg)
                self.score += int((900 if is_heavy else 320) * (1.0 + min(self.combo, 12) * 0.15))
                self.crosses.append(CrossExplosion(self.ramiel_pos.copy(), 26.0 if is_heavy else 14.0, (0.38, 0.86, 1.0, 0.95), 0.55, 0.55))
            self.beams.append(BeamFX(beam_orig, self.ramiel_pos.copy(), 1.25 if is_heavy else 0.65, (0.30, 0.86, 1.0, 0.96), 0.45, 0.45))

        if not hit_any:
            self.combo = 0
            # Visual missed beam toward aim direction
            nx = (self.aim_x / WINDOW_WIDTH) * 2.0 - 1.0
            ny = 1.0 - (self.aim_y / WINDOW_HEIGHT) * 2.0
            far = self.cam_pos + vec3(nx * 95.0, ny * 55.0 + 6.0, -140.0)
            self.beams.append(BeamFX(beam_orig, far, 0.95 if is_heavy else 0.45, (0.30, 0.82, 1.0, 0.85), 0.25, 0.25))

    def get_grade(self) -> str:
        if self.score >= 24000 and self.shield_hp >= 70.0:
            return "SSS"
        if self.score >= 17000:
            return "S"
        if self.score >= 11000:
            return "A"
        return "B"

    def update(self, dt: float) -> None:
        dt = min(dt, 0.05)
        self.elapsed += dt
        self.shot_cd = max(0.0, self.shot_cd - dt)
        self.cam_shake = max(0.0, self.cam_shake - dt * 2.5)
        if self.banner_timer > 0.0:
            self.banner_timer = max(0.0, self.banner_timer - dt)
        if self.charging:
            self.charge = min(1.0, self.charge + dt * 0.95)

        self.rei_anim.update(dt, self.elapsed, 0.0, 0.0, True, 0.0, True, 0.0, "rifle", 0.0, False)
        self.beams = [b for b in self.beams if (setattr(b, "life", b.life - dt) or True) and b.life > 0.0]
        self.crosses = [c for c in self.crosses if (setattr(c, "life", c.life - dt) or True) and c.life > 0.0]

        if self.victory or self.defeat:
            self.end_timer -= dt
            if self.victory:
                self.victory_elapsed += dt
            return

        # Ramiel phase & AI
        self.ramiel_phase = 3 if self.ramiel_hp <= 34.0 else (2 if self.ramiel_hp <= 68.0 else 1)
        self.ramiel_pos = self.ramiel_pos + (self.ramiel_target_pos - self.ramiel_pos) * min(1.0, dt * (2.2 + self.ramiel_phase * 0.6))
        self.ramiel_timer -= dt
        if self.ramiel_state == "glide":
            if self.ramiel_timer <= 0.0:
                if random.random() < 0.62:
                    self.ramiel_state = "charge_beam"
                    self.ramiel_timer = max(1.45, 2.25 - self.ramiel_phase * 0.25)
                    self.sound.play("beam_charge", 0.3)
                    self.banner = "警告：第6の使徒・加粒子砲チャージ中！左長押しでコアを狙い撃て！"
                    self.banner_timer = 1.9
                else:
                    self.ramiel_target_pos = vec3(random.uniform(-38.0, 38.0), random.uniform(15.0, 34.0), random.uniform(-76.0, -44.0))
                    self.ramiel_timer = 2.2
        elif self.ramiel_state == "charge_beam":
            if self.ramiel_timer <= 0.0:
                # Ramiel fires colossal beam at EVA-00's Shield!
                self.sound.stop("beam_charge", 80)
                self.sound.play("beam_fire", 0.1)
                self.shield_hp = max(0.0, self.shield_hp - 22.0)
                self.cam_shake = 1.4
                self.combo = 0
                rei_shield_pt = vec3(-2.5, 9.5, 28.0)
                self.beams.append(BeamFX(self.ramiel_pos.copy(), rei_shield_pt, 2.8, (0.36, 0.80, 1.0, 0.98), 0.72, 0.72))
                self.crosses.append(CrossExplosion(rei_shield_pt, 32.0, (0.36, 0.80, 1.0, 0.95), 0.85, 0.85))
                self.banner = "綾波レイ「あなたは死なないわ。私が守るもの」― 零号機ESVシールド防衛！"
                self.banner_timer = 2.6
                self.ramiel_state = "glide"
                self.ramiel_target_pos = vec3(random.uniform(-36.0, 36.0), random.uniform(16.0, 32.0), random.uniform(-74.0, -48.0))
                self.ramiel_timer = 3.2

        # Incoming Crystal Missiles aiming for EVA-00's shield!
        self.missile_timer -= dt
        if self.missile_timer <= 0.0:
            self.missile_timer = max(0.85, 1.85 - self.ramiel_phase * 0.32)
            spawn = self.ramiel_pos + vec3(random.uniform(-16.0, 16.0), random.uniform(-6.0, 10.0), 6.0)
            goal = vec3(-2.5, 9.5, 28.0)
            spd = 24.0 + self.ramiel_phase * 6.5
            self.targets.append(SniperTarget(spawn, normalize(goal - spawn) * spd, 3.2, "missile"))

        kept_t = []
        for t in self.targets:
            t.pos = t.pos + t.vel * dt
            if t.pos[2] >= 26.5:
                self.shield_hp = max(0.0, self.shield_hp - 9.0)
                self.cam_shake = max(self.cam_shake, 0.65)
                self.combo = 0
                self.sound.play("at_block", 0.1)
                self.crosses.append(CrossExplosion(t.pos.copy(), 18.0, (0.36, 0.82, 1.0, 0.92), 0.5, 0.5))
                continue
            kept_t.append(t)
        self.targets = kept_t

        # Subtle camera parallax following crosshair
        fov = 28.0 if self.zoomed else 46.0
        self.proj_mat = mat4_perspective(fov, self.aspect, 0.6, 440.0)
        pan_x = ((self.aim_x / WINDOW_WIDTH) - 0.5) * 14.0
        pan_y = (0.5 - (self.aim_y / WINDOW_HEIGHT)) * 8.0
        shake = vec3(random.uniform(-1, 1), random.uniform(-1, 1), 0.0) * self.cam_shake
        self.view_mat = mat4_look_at(self.cam_pos + shake, vec3(pan_x, 18.0 + pan_y, -50.0), vec3(0.0, 1.0, 0.0))

        if self.ramiel_hp <= 0.0:
            self.victory = True
            self.victory_elapsed = 0.0
            self.sound.stop("beam_charge", 80)
            self.sound.play("cross_explosion", 0.1)
            self.crosses.append(CrossExplosion(self.ramiel_pos.copy(), 92.0, (0.38, 0.88, 1.0, 0.98), 3.0, 3.0))
            if self.archive:
                self.archive.record_mode_score("yashima", self.score, self.get_grade())
                self.archive.unlock_cg("cg_finisher_yashima")
        elif self.shield_hp <= 0.0:
            self.defeat = True
            self.sound.stop("beam_charge", 80)
            self.sound.play("at_break", 0.1)
            if self.archive:
                self.archive.record_mode_score("yashima", self.score, "FAIL")

    def render_3d(self, renderer: Renderer3D) -> None:
        renderer.begin_frame(self.view_mat, self.proj_mat, self.cam_pos, 0.0, 0.04, self.elapsed, 0.0, self.map_spec["atmosphere"])
        renderer.draw_cel_mesh(self.env_meshes[self.map_spec["ground_key"]], np.identity(4, dtype=np.float32), outline_width=0.0, fog_density=0.0036)
        renderer.draw_cel_mesh(self.env_meshes[self.map_spec["backdrop_key"]], np.identity(4, dtype=np.float32), outline_width=0.0, fog_density=0.0042)
        for prop in self.map_props:
            pm = self.env_meshes.get(prop.mesh_key)
            if pm and not prop.is_fx:
                renderer.draw_cel_mesh(pm, mat4_trs(prop.pos, prop.rot_xyz, prop.scale), tint=prop.tint, emissive=prop.emissive, outline_width=prop.outline_width, fog_density=prop.fog_density)
        for span in self.power_cables:
            p0, p1 = vec3(*span.start), vec3(*span.end)
            pts = [p0 * (1 - i / 10) + p1 * (i / 10) - vec3(0, math.sin((i / 10) * math.pi) * span.sag, 0) for i in range(11)]
            renderer.draw_line_strip(np.array(pts, dtype=np.float32), color=span.color, width=span.width)

        # 3D Shielding EVA-00 (Rei Ayanami's authentic Cyclops Mono-Eye Prototype Model!)
        m00 = self.eva_rig.get_mesh("eva00")
        old_tex = m00.texture_id
        m00.texture_id = self.unit_textures.get("eva00", old_tex)
        m_rei = mat4_trs((-4.5, 0.0, 30.0), (0.0, math.pi + 0.15, 0.0))
        renderer.draw_cel_mesh(m00, m_rei, outline_width=0.04, bone_mats=self.rei_anim.skin_mats)
        draw_eva_unit_attachments(renderer, "eva00", m_rei, self.rei_anim, self.eva_weapons)
        m00.texture_id = old_tex

        # Ramiel Boss
        if not self.victory:
            m_ram = mat4_trs(self.ramiel_pos, (0.0, self.elapsed * 1.4, 0.0), (1.35, 1.35, 1.35))
            renderer.draw_cel_mesh(self.angel_meshes["ramiel"], m_ram, emissive=0.55 if self.ramiel_state == "charge_beam" else 0.22, outline_width=0.12)
            ps = 1.9 if self.ramiel_state == "charge_beam" else 1.4
            renderer.draw_cel_mesh(self.angel_meshes["ramiel_petals"], mat4_trs(self.ramiel_pos, (0.0, -self.elapsed * 2.0, 0.0), (ps, ps, ps)), tint=(1.1, 1.3, 1.6), emissive=0.45, outline_width=0.08)
            if self.ramiel_state == "charge_beam":
                renderer.draw_cel_mesh(self.angel_meshes["s2_core"], mat4_trs(self.ramiel_pos, scale=(1.8, 1.8, 1.8)), emissive=1.0, outline_width=0.0)

        # Incoming Crystal Missiles
        for t in self.targets:
            renderer.draw_cel_mesh(self.env_meshes["angel_drone"], mat4_trs(t.pos, (self.elapsed * 3.0, self.elapsed * 2.5, 0.0), (1.1, 1.1, 1.1)), tint=(0.55, 0.92, 1.35), emissive=0.55, outline_width=0.06)

        # Beams, Searchlights, Explosions & Rei's Massive Blue A.T. Field Shield!
        for prop in self.map_props:
            if prop.is_fx:
                fm = self.env_meshes.get(prop.mesh_key)
                if fm:
                    renderer.draw_fx_mesh(fm, mat4_trs(prop.pos, prop.rot_xyz, prop.scale), color=prop.fx_color, additive=True)
        for bm in self.beams:
            seg = bm.end - bm.start
            ln = float(np.linalg.norm(seg))
            if ln > 0.1:
                renderer.draw_fx_mesh(self.env_meshes["beam_box"], mat4_look_direction(bm.start, seg, (bm.radius, bm.radius, ln)), color=bm.color, additive=True)
        for cx in self.crosses:
            rat = cx.life / max(cx.max_life, 1e-4)
            s = cx.scale * (1.0 + (1.0 - rat) * 0.4)
            renderer.draw_fx_mesh(self.env_meshes["cross_pillar"], mat4_trs(cx.pos, (0.0, self.elapsed * 0.4, 0.0), (s * 0.55, s, s * 0.55)), color=(cx.color[0], cx.color[1], cx.color[2], cx.color[3] * rat), additive=True)
        if self.shield_hp > 0.0:
            renderer.draw_at_field(mat4_trs((-2.5, 9.2, 24.5), (0.0, 0.0, 0.0), (10.5, 10.5, 1.0)), self.elapsed, 0.65 * (self.shield_hp / 100.0) + 0.2, 0.0, (0.34, 0.82, 1.0))

    def render_hud(self, surf: pygame.Surface, finisher=None) -> None:
        surf.fill((0, 0, 0, 0))
        w, h = WINDOW_WIDTH, WINDOW_HEIGHT

        if self.victory and finisher is not None:
            finisher.render(
                surf,
                "cg_finisher_yashima",
                self.victory_elapsed,
                "ヤシマ作戦・奇跡の狙撃",
                "OPERATION YASHIMA // 全国電力1億8千万kW・第6の使徒ラミエル殲滅",
                f"SCORE: {self.score:,}    |    MAX COMBO: {self.max_combo}    |    カウンター狙撃: {self.counter_snipes}",
                rank=self.get_grade(),
            )
            return

        # Top Bar: Ramiel HP + EVA-00 Shield HP + Score/Combo
        pygame.draw.rect(surf, HUD_PANEL_BG, (24, 16, 360, 74))
        pygame.draw.rect(surf, HUD_CYAN, (24, 16, 360, 74), 2)
        surf.blit(self.f_sm.render(f"零号機ESVシールド(綾波レイ): {int(self.shield_hp)}%", True, HUD_CYAN), (36, 22))
        pygame.draw.rect(surf, (18, 26, 40, 220), (36, 52, 336, 16))
        pygame.draw.rect(surf, HUD_CYAN if self.shield_hp > 30 else HUD_RED, (36, 52, int(336 * self.shield_hp / 100.0), 16))

        bw = 420
        bx = (w - bw) // 2
        pygame.draw.rect(surf, HUD_PANEL_BG, (bx - 12, 16, bw + 24, 74))
        pygame.draw.rect(surf, HUD_AMBER, (bx - 12, 16, bw + 24, 74), 2)
        surf.blit(self.f_sm.render(f"ヤシマ作戦 PHASE {self.ramiel_phase}/3 | 第6の使徒・ラミエル", True, HUD_AMBER_BRIGHT), (bx, 22))
        pygame.draw.rect(surf, (38, 14, 18, 220), (bx, 52, bw, 16))
        pygame.draw.rect(surf, HUD_RED, (bx, 52, int(bw * self.ramiel_hp / 100.0), 16))

        pygame.draw.rect(surf, HUD_PANEL_BG, (w - 340, 16, 316, 74))
        pygame.draw.rect(surf, HUD_AMBER, (w - 340, 16, 316, 74), 2)
        surf.blit(self.f_md.render(f"SCORE: {self.score:,}", True, HUD_WHITE), (w - 328, 20))
        surf.blit(self.f_sm.render(f"COMBO ×{self.combo}   カウンター: {self.counter_snipes}", True, HUD_GREEN), (w - 328, 54))

        # Live Cursor-Tracked MAGI Optical Sniper Reticle!
        ax, ay = int(self.aim_x), int(self.aim_y)
        r = 68 if self.zoomed else 92
        col = HUD_RED if self.ramiel_state == "charge_beam" else HUD_CYAN
        pygame.draw.circle(surf, (*col, 220), (ax, ay), r, 2)
        draw_octagon(surf, ax, ay, 24, HUD_AMBER_BRIGHT, 2)
        pygame.draw.line(surf, (*col, 200), (ax - r - 18, ay), (ax - 26, ay), 2)
        pygame.draw.line(surf, (*col, 200), (ax + 26, ay), (ax + r + 18, ay), 2)
        pygame.draw.line(surf, (*col, 200), (ax, ay - r - 18), (ax, ay - 26), 2)
        pygame.draw.line(surf, (*col, 200), (ax, ay + 26), (ax, ay + r + 18), 2)
        if self.charge > 0.02:
            pygame.draw.rect(surf, (10, 18, 30, 220), (ax - 60, ay + r + 10, 120, 12))
            pygame.draw.rect(surf, HUD_WHITE if self.charge > 0.9 else HUD_CYAN, (ax - 60, ay + r + 10, int(120 * self.charge), 12))

        # Bottom Longinus Gauge + Controls
        pygame.draw.rect(surf, HUD_PANEL_BG, (w // 2 - 260, h - 66, 520, 46))
        pygame.draw.rect(surf, HUD_RED if self.longinus_gauge >= 100 else HUD_CYAN, (w // 2 - 260, h - 66, 520, 46), 2)
        ltxt = "[SPACE / G] ロンギヌスの槍・緊急投擲 準備OK！！" if self.longinus_gauge >= 100 else f"ロンギヌスの槍: {int(self.longinus_gauge)}% | 左:速射/長押し充填 | 右:倍率 | ESC:戻る"
        lt = self.f_xs.render(ltxt, True, HUD_AMBER_BRIGHT if self.longinus_gauge >= 100 else HUD_WHITE)
        surf.blit(lt, (w // 2 - lt.get_width() // 2, h - 52))

        if self.banner_timer > 0.0:
            bs = self.f_sm.render(self.banner, True, HUD_WHITE)
            bw2 = bs.get_width() + 36
            pygame.draw.rect(surf, (12, 16, 28, 215), (w // 2 - bw2 // 2, 102, bw2, 34))
            pygame.draw.rect(surf, HUD_CYAN, (w // 2 - bw2 // 2, 102, bw2, 34), 2)
            surf.blit(bs, (w // 2 - bs.get_width() // 2, 108))

        if self.victory or self.defeat:
            ov = pygame.Surface((w, h), pygame.SRCALPHA)
            ov.fill((6, 10, 20, 195))
            surf.blit(ov, (0, 0))
            t1 = self.f_lg.render(f"ヤシマ作戦完遂！ランク：{self.get_grade()}" if self.victory else "零号機ESVシールド破損・作戦失敗", True, HUD_CYAN if self.victory else HUD_RED)
            t2 = self.f_md.render(f"SCORE: {self.score:,}  |  MAX COMBO: {self.max_combo}  |  カウンター狙撃: {self.counter_snipes}", True, HUD_WHITE)
            t3 = self.f_sm.render("クリックまたは任意のキーでメインメニューへ戻る", True, HUD_AMBER_BRIGHT)
            surf.blit(t1, (w // 2 - t1.get_width() // 2, 230))
            surf.blit(t2, (w // 2 - t2.get_width() // 2, 312))
            surf.blit(t3, (w // 2 - t3.get_width() // 2, 390))


# ===========================================================================
# MODE 3: EPISODE 09 — 62-SECOND TWIN-EVA SYNCHRONIZED CHOREOGRAPHY RHYTHM!
# ===========================================================================

@dataclass
class SyncNote:
    beat_time: float
    lane: int  # 0..3 -> A / S / D / F
    hit: bool = False
    missed: bool = False


class SyncRhythmScene:
    """Episode 09 'Dance Like You Want to Win!': 62s 3D Twin-EVA (EVA-01 + EVA-02) Rhythm Sync Battle vs. Israfel!"""

    LANE_KEYS = ["A / ←", "S / ↓", "D / ↑", "F / →"]
    LANE_COLS = [(190, 118, 255), (72, 224, 255), (255, 196, 68), (255, 84, 92)]

    def __init__(
        self,
        eva_rig: SkinnedRig,
        unit_textures: dict[str, int | None],
        eva_weapons: dict,
        env_meshes: dict,
        sound: SoundEngine,
        archive=None,
    ) -> None:
        self.eva_rig = eva_rig
        self.unit_textures = unit_textures
        self.eva_weapons = eva_weapons
        self.env_meshes = env_meshes
        self.sound = sound
        self.archive = archive
        self.anim_01 = EvaAnimator(eva_rig)
        self.anim_02 = EvaAnimator(eva_rig)
        self.map_spec = CHAPTER_MAP_SPECS[1]
        self.buildings, self.map_props, self.power_cables = generate_chapter_map(1, vec3(15.0, 0.0, 48.0))

        self.aspect = 1280.0 / 720.0
        self.duration = 62.0  # Iconic 62-second Episode 09 choreography timer!
        self.elapsed = 0.0
        self.finished = False
        self.completed = False
        self.victory_elapsed = 0.0

        # Generate beat-locked chart directly aligned to original Ep.09 OST 'Both of you, Dance Like You Want to Win!'
        # Real audio analysis: BPM = 170.43 (beat = 0.35205s, bar/2 = 0.70410s), beat phase = 0.250s, music enters at 1.16s,
        # brass/strings drop at 10.1s, bridge at 34.8s, full climax at 48.2s..60.2s!
        self.notes: list[SyncNote] = []
        bpm = 170.43
        beat = 60.0 / bpm
        phase = 0.250
        beat_idx = 6
        motif = [0, 1, 2, 3, 2, 1, 0, 2, 1, 3, 2, 0, 3, 2, 1, 0]
        step_k = 0
        while True:
            t = phase + beat_idx * beat
            if t > 59.8:
                break
            lane = motif[step_k % len(motif)]
            if t < 10.1:
                self.notes.append(SyncNote(t, lane))
                beat_idx += 2
            elif t < 34.8:
                self.notes.append(SyncNote(t, lane))
                if beat_idx % 8 == 0:
                    self.notes.append(SyncNote(t, (lane + 2) % 4))
                adv = 1 if (step_k % 5 in (1, 2)) else 2
                beat_idx += adv
            elif t < 48.2:
                self.notes.append(SyncNote(t, lane))
                if beat_idx % 8 == 4:
                    self.notes.append(SyncNote(t, 3 - lane))
                adv = 1 if (step_k % 4 in (1, 3)) else 2
                beat_idx += adv
            else:
                self.notes.append(SyncNote(t, lane))
                if beat_idx % 4 == 0:
                    self.notes.append(SyncNote(t, (lane + 2) % 4))
                beat_idx += 1 if (step_k % 3 != 2) else 2
            step_k += 1

        # Rhythm stats & live 3D choreography state
        self.score = 0
        self.combo = 0
        self.max_combo = 0
        self.perfects = 0
        self.greats = 0
        self.misses = 0
        self.sync_rate = 62.0
        self.judge_text = "62秒ユニゾン特訓！リズムに合わせ A / S / D / F！"
        self.judge_col = HUD_CYAN
        self.judge_timer = 2.6
        self.lane_flash = [0.0, 0.0, 0.0, 0.0]
        self.choreo_slash_timer = 0.0
        self.choreo_jump_timer = 0.0
        self.choreo_at_timer = 0.0
        self.crosses: list[CrossExplosion] = []
        self.finisher_triggered = False

        self.f_xs = load_eva_font(15, serif=False, bold=True)
        self.f_sm = load_eva_font(20, serif=False, bold=True)
        self.f_md = load_eva_font(28, serif=False, bold=True)
        self.f_lg = load_eva_font(44, serif=True, bold=True)
        self._music_synced = self.sound.play_rhythm_track("bgm_ost_dance.mp3")

    def handle_event(self, ui_event: pygame.event.Event) -> None:
        if self.completed:
            if ui_event.type in (pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN):
                self.finished = True
            return
        if ui_event.type == pygame.KEYDOWN:
            sc = getattr(ui_event, "scancode", 0)
            lane = -1
            if ui_event.key in (pygame.K_a, pygame.K_LEFT) or sc == SCAN_A:
                lane = 0
            elif ui_event.key in (pygame.K_s, pygame.K_DOWN) or sc == SCAN_S:
                lane = 1
            elif ui_event.key in (pygame.K_d, pygame.K_UP) or sc == SCAN_D:
                lane = 2
            elif ui_event.key in (pygame.K_f, pygame.K_RIGHT) or sc == SCAN_F:
                lane = 3
            if lane >= 0:
                self._hit_lane(lane)

    def _hit_lane(self, lane: int) -> None:
        self.lane_flash[lane] = 1.0
        # Find closest unhit note in this lane within 0.24s window
        best, best_dt = None, 0.24
        for n in self.notes:
            if n.hit or n.missed or n.lane != lane:
                continue
            d = abs(n.beat_time - self.elapsed)
            if d < best_dt:
                best_dt, best = d, n
        if best is None:
            return
        best.hit = True
        if best_dt <= 0.085:
            self.perfects += 1
            self.combo += 1
            self.score += 300 + self.combo * 15
            self.sync_rate = min(100.0, self.sync_rate + 2.2)
            self.judge_text = f"PERFECT!! ユニゾン完全同調  +{300 + self.combo * 15}"
            self.judge_col = HUD_AMBER_BRIGHT
            self.sound.play("knife_hit", 0.04)
        elif best_dt <= 0.16:
            self.greats += 1
            self.combo += 1
            self.score += 180 + self.combo * 8
            self.sync_rate = min(100.0, self.sync_rate + 1.1)
            self.judge_text = "GREAT! シンクロ良好！"
            self.judge_col = HUD_CYAN
            self.sound.play("vn_choice", 0.04)
        else:
            self.combo += 1
            self.score += 90
            self.judge_text = "GOOD"
            self.judge_col = HUD_GREEN
            self.sound.play("vn_blip", 0.04)
        self.max_combo = max(self.max_combo, self.combo)
        self.judge_timer = 0.85

        # Drive live 3D Twin-EVA Choreography animations based on lane!
        if lane in (0, 3):
            self.choreo_slash_timer = 0.34
        elif lane == 1:
            self.choreo_jump_timer = 0.44
        else:
            self.choreo_at_timer = 0.42

    def get_grade(self) -> str:
        if self.sync_rate >= 94.0 and self.misses <= 3:
            return "SSS"
        if self.sync_rate >= 82.0:
            return "S"
        if self.sync_rate >= 65.0:
            return "A"
        return "B"

    def update(self, dt: float) -> None:
        dt = min(dt, 0.05)
        for i in range(4):
            self.lane_flash[i] = max(0.0, self.lane_flash[i] - dt * 5.0)
        self.choreo_slash_timer = max(0.0, self.choreo_slash_timer - dt)
        self.choreo_jump_timer = max(0.0, self.choreo_jump_timer - dt)
        self.choreo_at_timer = max(0.0, self.choreo_at_timer - dt)
        self.judge_timer = max(0.0, self.judge_timer - dt)
        self.crosses = [c for c in self.crosses if (setattr(c, "life", c.life - dt) or True) and c.life > 0.0]

        if self.completed:
            self.victory_elapsed += dt
            return

        # Lock rhythm timeline directly to real audio playback clock (zero audio-visual drift!)
        music_t = -1.0
        if self._music_synced and self.sound.enabled:
            try:
                if pygame.mixer.music.get_busy():
                    pos_ms = pygame.mixer.music.get_pos()
                    if pos_ms >= 0:
                        music_t = pos_ms * 0.001
            except Exception:
                pass
        if music_t > self.elapsed:
            self.elapsed = music_t
        else:
            self.elapsed += dt
        for n in self.notes:
            if not n.hit and not n.missed and (self.elapsed - n.beat_time) > 0.22:
                n.missed = True
                self.misses += 1
                self.combo = 0
                self.sync_rate = max(0.0, self.sync_rate - 4.5)
                self.judge_text = "MISS ― 「あんたバカぁ！？テンポを合わせなさいよ！」"
                self.judge_col = HUD_RED
                self.judge_timer = 0.7

        # Twin-EVA Synchronized Finisher Explosion at t >= 59.5s!
        if self.elapsed >= 59.5 and not self.finisher_triggered:
            self.finisher_triggered = True
            self.sound.play("cross_explosion", 0.08)
            self.crosses.append(CrossExplosion(vec3(-10.0, 0.0, -26.0), 68.0, (0.68, 0.30, 1.0, 0.98), 2.5, 2.5))
            self.crosses.append(CrossExplosion(vec3(10.0, 0.0, -26.0), 68.0, (1.0, 0.22, 0.24, 0.98), 2.5, 2.5))
            self.judge_text = "ユニゾン攻撃炸裂！！第7の使徒・イスラフェル（甲・乙）同時殲滅！！"
            self.judge_col = HUD_AMBER_BRIGHT
            self.judge_timer = 3.0

        # Update synchronized 78-bone animations for BOTH EVA-01 and EVA-02!
        on_g = self.choreo_jump_timer <= 0.05
        for anim in (self.anim_01, self.anim_02):
            anim.update(
                dt, self.elapsed, 26.0, self.elapsed * 7.5, on_g,
                0.0, self.choreo_at_timer > 0.0, self.choreo_slash_timer,
                "knife", 0.0, False,
            )

        if self.elapsed >= self.duration:
            self.completed = True
            self.victory_elapsed = 0.0
            self.sound.stop_bgm()
            self.sound.play("congratulations", 0.2)
            if self.archive:
                self.archive.record_mode_score("rhythm", self.score, self.get_grade())
                self.archive.unlock_cg("cg_finisher_sync_kick")

    def render_3d(self, renderer: Renderer3D) -> None:
        t = self.elapsed
        cam_x = math.sin(t * 0.42) * 14.0
        cam_pos = vec3(cam_x, 12.5 + math.sin(t * 1.4) * 1.0, 32.0)
        view = mat4_look_at(cam_pos, vec3(0.0, 7.5, -10.0), vec3(0.0, 1.0, 0.0))
        proj = mat4_perspective(52.0, self.aspect, 0.6, 420.0)
        renderer.begin_frame(view, proj, cam_pos, cam_x * 0.02, 0.05, t, 0.0, self.map_spec["atmosphere"])
        renderer.draw_cel_mesh(self.env_meshes[self.map_spec["ground_key"]], np.identity(4, dtype=np.float32), outline_width=0.0, fog_density=0.0036)
        renderer.draw_cel_mesh(self.env_meshes[self.map_spec["backdrop_key"]], np.identity(4, dtype=np.float32), outline_width=0.0, fog_density=0.0044)
        for b in self.buildings[:18]:
            cm = self.env_meshes.get(b.mesh_key, self.env_meshes["building"])
            sx = max(b.w * b.width_ratio, b.h * 0.60)
            renderer.draw_cel_mesh(cm, mat4_trs((b.x, -0.5, b.z), (0.0, b.yaw, 0.0), (sx, b.h, sx)), tint=b.tint, outline_width=0.0)

        # LIVE SYNCHRONIZED TWIN EVAs: EVA-01 (Left) + EVA-02 (Right) dancing & leaping in unison!
        jump_y = math.sin((self.choreo_jump_timer / 0.44) * math.pi) * 6.5 if self.choreo_jump_timer > 0 else 0.0
        sway = math.sin(t * 3.2) * 2.4
        advance_z = 8.0 - (14.0 if self.finisher_triggered else 0.0)
        old_tex = self.eva_rig.mesh.texture_id

        for uid, x_pos, anim in (("eva01", -6.5 + sway, self.anim_01), ("eva02", 6.5 + sway, self.anim_02)):
            em = self.eva_rig.get_mesh(uid)
            em_old = em.texture_id
            em.texture_id = self.unit_textures.get(uid, em_old)
            root = mat4_trs((x_pos, jump_y, advance_z), (0.0, math.pi, 0.0))
            renderer.draw_cel_mesh(em, root, outline_width=0.042, bone_mats=anim.skin_mats)
            draw_eva_unit_attachments(renderer, uid, root, anim, self.eva_weapons)
            em.texture_id = em_old
            hand_m = root @ anim.get_bone_world_matrix("RightHand")
            renderer.draw_cel_mesh(self.eva_weapons["knife"], hand_m @ get_weapon_grip_matrix("knife"), emissive=0.55, outline_width=0.04)
            if self.choreo_at_timer > 0.0:
                renderer.draw_at_field(mat4_trs((x_pos, jump_y + 7.2, advance_z - 5.2), (0, 0, 0), (6.0, 6.0, 1.0)), t, 0.85, 0.0, EVA_UNITS[uid]["at_color"])

        # Twin 7th Angels: ISRAFEL Alpha & Beta swaying rhythmically opposite our Twin EVAs!
        if not self.finisher_triggered:
            bob = abs(math.sin(t * 4.2)) * 1.4
            renderer.draw_cel_mesh(self.env_meshes["israfel_alpha"], mat4_trs((-10.5, 1.8 + bob, -24.0), (0.0, 0.25, 0.0), (1.15, 1.15, 1.15)), outline_width=0.07)
            renderer.draw_cel_mesh(self.env_meshes["israfel_beta"], mat4_trs((10.5, 1.8 + bob, -24.0), (0.0, -0.25, 0.0), (1.15, 1.15, 1.15)), outline_width=0.07)

        for cx in self.crosses:
            rat = cx.life / max(cx.max_life, 1e-4)
            s = cx.scale * (1.0 + (1.0 - rat) * 0.4)
            renderer.draw_fx_mesh(self.env_meshes["cross_pillar"], mat4_trs(cx.pos, (0.0, t * 0.4, 0.0), (s * 0.55, s, s * 0.55)), color=(cx.color[0], cx.color[1], cx.color[2], cx.color[3] * rat), additive=True)

    def render_hud(self, surf: pygame.Surface, finisher=None) -> None:
        surf.fill((0, 0, 0, 0))
        w, h = WINDOW_WIDTH, WINDOW_HEIGHT
        cx = w // 2
        if self.completed and finisher is not None:
            finisher.render(
                surf,
                "cg_finisher_sync_kick",
                self.victory_elapsed,
                "第9話「瞬間、心、重ねて」",
                "62秒ユニゾン攻撃完遂 // 第7の使徒・イスラフェル（甲・乙）同時殲滅",
                f"SCORE: {self.score:,}    |    ユニゾン同調率: {self.sync_rate:.1f}%    |    MAX COMBO: {self.max_combo}",
                rank=self.get_grade(),
            )
            return

        # Top Bar: 62-Second Episode 09 Countdown + Twin Sync Rate + Score
        rem = max(0.0, self.duration - self.elapsed)
        pygame.draw.rect(surf, HUD_PANEL_BG, (24, 16, 360, 74))
        pygame.draw.rect(surf, HUD_AMBER, (24, 16, 360, 74), 2)
        surf.blit(self.f_sm.render(f"ユニゾン同調率: {self.sync_rate:05.1f}%", True, HUD_GREEN if self.sync_rate >= 70 else HUD_RED), (38, 22))
        pygame.draw.rect(surf, (24, 20, 34, 220), (38, 54, 330, 14))
        pygame.draw.rect(surf, HUD_CYAN, (38, 54, int(330 * self.sync_rate / 100.0), 14))

        pygame.draw.rect(surf, HUD_PANEL_BG, (cx - 190, 16, 380, 74))
        pygame.draw.rect(surf, HUD_RED if rem < 10 else HUD_AMBER_BRIGHT, (cx - 190, 16, 380, 74), 2)
        t_lbl = self.f_lg.render(f"00:{int(rem):02d}.{int((rem % 1) * 100):02d}", True, HUD_RED if rem < 10 else HUD_AMBER_BRIGHT)
        surf.blit(t_lbl, (cx - t_lbl.get_width() // 2, 22))

        pygame.draw.rect(surf, HUD_PANEL_BG, (w - 336, 16, 312, 74))
        pygame.draw.rect(surf, HUD_CYAN, (w - 336, 16, 312, 74), 2)
        surf.blit(self.f_sm.render(f"SCORE: {self.score:,}", True, HUD_WHITE), (w - 322, 22))
        surf.blit(self.f_sm.render(f"COMBO: {self.combo}   MAX: {self.max_combo}", True, HUD_AMBER_BRIGHT), (w - 322, 52))

        # Bottom-Center Translucent NERV 4-Lane Rhythm Highway!
        lane_w = 104
        track_w = lane_w * 4
        tx = cx - track_w // 2
        ty_top = 374
        hit_y = 622
        track_surf = pygame.Surface((track_w, h - ty_top - 12), pygame.SRCALPHA)
        track_surf.fill((10, 8, 20, 182))
        surf.blit(track_surf, (tx, ty_top))
        pygame.draw.rect(surf, HUD_AMBER, (tx, ty_top, track_w, h - ty_top - 12), 2)

        for i in range(4):
            lx = tx + i * lane_w
            pygame.draw.line(surf, (90, 75, 110, 150), (lx, ty_top), (lx, h - 12), 1)
            col = self.LANE_COLS[i]
            fl = self.lane_flash[i]
            if fl > 0.05:
                fs = pygame.Surface((lane_w - 2, h - ty_top - 14), pygame.SRCALPHA)
                fs.fill((*col, int(95 * fl)))
                surf.blit(fs, (lx + 1, ty_top + 1))
            # Target judgment receptor ring at hit_y
            draw_hex_polygon(surf, lx + lane_w // 2, hit_y, 26, HUD_WHITE if fl > 0.2 else col, 3)
            kl = self.f_xs.render(self.LANE_KEYS[i], True, HUD_WHITE)
            surf.blit(kl, (lx + lane_w // 2 - kl.get_width() // 2, hit_y + 32))

        pygame.draw.line(surf, HUD_AMBER_BRIGHT, (tx, hit_y), (tx + track_w, hit_y), 3)

        # Falling Sync Notes (look-ahead 1.35 seconds)
        look_ahead = 1.35
        for n in self.notes:
            if n.hit or n.missed:
                continue
            dt_n = n.beat_time - self.elapsed
            if -0.18 <= dt_n <= look_ahead:
                frac = 1.0 - (dt_n / look_ahead)
                ny = int(ty_top + frac * (hit_y - ty_top))
                nx = tx + n.lane * lane_w + lane_w // 2
                col = self.LANE_COLS[n.lane]
                pygame.draw.rect(surf, col, (nx - 34, ny - 10, 68, 20), border_radius=5)
                pygame.draw.rect(surf, HUD_WHITE, (nx - 34, ny - 10, 68, 20), 2, border_radius=5)

        if self.judge_timer > 0.0:
            js = self.f_md.render(self.judge_text, True, self.judge_col)
            jw = js.get_width() + 40
            pygame.draw.rect(surf, (10, 8, 20, 210), (cx - jw // 2, 312, jw, 44))
            pygame.draw.rect(surf, self.judge_col, (cx - jw // 2, 312, jw, 44), 2)
            surf.blit(js, (cx - js.get_width() // 2, 318))

        if self.completed:
            ov = pygame.Surface((w, h), pygame.SRCALPHA)
            ov.fill((8, 6, 18, 205))
            surf.blit(ov, (0, 0))
            t1 = self.f_lg.render(f"62秒ユニゾン特訓完遂！ランク：{self.get_grade()}", True, HUD_AMBER_BRIGHT)
            t2 = self.f_md.render(f"SCORE: {self.score:,}  |  同調率: {self.sync_rate:.1f}%  |  MAX COMBO: {self.max_combo}", True, HUD_CYAN)
            t3 = self.f_sm.render(f"PERFECT: {self.perfects}   GREAT: {self.greats}   MISS: {self.misses}  ―  クリックまたは任意のキーで戻る", True, HUD_WHITE)
            surf.blit(t1, (cx - t1.get_width() // 2, 220))
            surf.blit(t2, (cx - t2.get_width() // 2, 304))
            surf.blit(t3, (cx - t3.get_width() // 2, 386))
