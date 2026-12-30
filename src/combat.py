"""3D EVA-01 combat simulation: Tokyo-3 destructible city, EVA-01 controls, 3 Boss Angels, A.T. Field, VFX."""

from __future__ import annotations

from dataclasses import dataclass, field
import math
import random
import numpy as np

from src.animator import EvaAnimator, SkinnedRig
from src.audio import SoundEngine
from src.config import (
    ARENA_RADIUS,
    AT_FIELD_DRAIN_PER_SEC,
    AT_FIELD_NEUTRALIZE_DPS,
    AT_FIELD_NEUTRALIZE_RANGE,
    AT_FIELD_REGEN_PER_SEC,
    BASE_BATTERY_SECONDS,
    DIFFICULTY_PROFILES,
    EVA_BERSERK_RED,
    EVA_GREEN,
    EVA_ORANGE,
    EVA_UNITS,
    GRAVITY,
    KNIFE_AT_SHRED,
    KNIFE_COOLDOWN,
    KNIFE_DAMAGE,
    KNIFE_RANGE,
    LONGINUS_COOLDOWN,
    LONGINUS_SYNC_REQ,
    PLAYER_DASH_SPEED,
    PLAYER_JUMP_VELOCITY,
    PLAYER_MAX_HP,
    PLAYER_WALK_SPEED,
    POSITRON_CHARGE_TIME,
    POSITRON_COOLDOWN,
    RIFLE_AMMO_MAX,
    RIFLE_COOLDOWN,
    RIFLE_DAMAGE,
    RIFLE_RELOAD_TIME,
    UMBILICAL_MAX_RANGE,
    UMBILICAL_PYLON_POS,
)
from src.engine3d import Renderer3D
from src.maps import BuildingCover, CHAPTER_MAP_SPECS, MapProp, PowerCableSpan, generate_chapter_map
from src.meshes import draw_eva_unit_attachments, draw_tomori_ahoge_accessory, get_weapon_grip_matrix, is_ahoge_filter_active
from src.math3d import (
    mat4_look_at,
    mat4_look_direction,
    mat4_perspective,
    mat4_rotate_y,
    mat4_scale,
    mat4_translate,
    mat4_trs,
    normalize,
    vec3,
)


@dataclass
class StoryBuffs:
    """Persistent stats & character bonds carrying over from the 7-Chapter Galgame story scenes."""
    rei_bond: int = 0
    asuka_bond: int = 0
    misato_bond: int = 0
    kaworu_bond: int = 0
    mari_bond: int = 0
    sync_bonus: float = 0.0
    berserk_triggered_ever: bool = False
    used_units: list[str] = field(default_factory=lambda: ["eva01"])
    positron_hits: int = 0
    longinus_uses: int = 0
    decisions: list[str] = field(default_factory=list)
    second_person_mode: bool = True

    @property
    def max_battery(self) -> float:
        return BASE_BATTERY_SECONDS + self.misato_bond * 8.0

    @property
    def knife_multiplier(self) -> float:
        return 1.0 + self.asuka_bond * 0.10

    @property
    def rifle_multiplier(self) -> float:
        return 1.0 + self.misato_bond * 0.07 + self.mari_bond * 0.08

    @property
    def at_field_multiplier(self) -> float:
        return 1.0 + self.rei_bond * 0.11 + self.kaworu_bond * 0.08

    @property
    def base_sync(self) -> float:
        return min(96.0, 58.0 + self.sync_bonus + (self.rei_bond + self.asuka_bond + self.misato_bond + self.kaworu_bond + self.mari_bond) * 1.4)


Building = BuildingCover  # Alias preserved for compatibility


@dataclass(eq=False)
class Projectile:
    pos: np.ndarray
    vel: np.ndarray
    from_player: bool
    damage: float
    radius: float
    color: tuple[float, float, float, float]
    life: float
    is_cross_bomb: bool = False


@dataclass(eq=False)
class BeamFX:
    start: np.ndarray
    end: np.ndarray
    radius: float
    color: tuple[float, float, float, float]
    life: float
    max_life: float


@dataclass(eq=False)
class CrossExplosion:
    pos: np.ndarray
    scale: float
    color: tuple[float, float, float, float]
    life: float
    max_life: float


@dataclass(eq=False)
class Particle:
    pos: np.ndarray
    vel: np.ndarray
    size: float
    color: tuple[float, float, float, float]
    life: float
    max_life: float


@dataclass(eq=False)
class SpearProjectile:
    pos: np.ndarray
    vel: np.ndarray
    direction: np.ndarray
    spin: float
    life: float = 2.6


@dataclass(eq=False)
class ShockRing:
    """Expanding ground shockwave ring (Jump with SPACE or Dash to clear!)."""
    center: np.ndarray
    radius: float
    max_radius: float
    speed: float
    height: float
    damage: float
    color: tuple[float, float, float, float]
    hit_done: bool = False


@dataclass(eq=False)
class GroundTelegraph:
    """Telegraphed ground danger zone that erupts into cocoon spikes, mycelium mines, or Door of Guf sky crosses!"""
    pos: np.ndarray
    radius: float
    timer: float
    max_timer: float
    damage: float
    color: tuple[float, float, float, float]
    kind: str = "guf_cross"  # "mine" | "spike" | "guf_cross"


@dataclass(eq=False)
class BossSpearProjectile:
    """EVA-13 / Anti-Universe Twin Boomerang Spears (Spear of Longinus + Spear of Cassius)."""
    pos: np.ndarray
    origin: np.ndarray
    vel: np.ndarray
    direction: np.ndarray
    spin: float
    life: float
    max_life: float
    is_cassius: bool = False
    hit_done: bool = False


@dataclass(eq=False)
class AfterimageGhost:
    """3D GPU-skinned translucent neon afterimage left behind during Dash / Beast / God / Gun-Kata."""
    pos: np.ndarray
    yaw: float
    skin_mats: np.ndarray
    color: tuple[float, float, float]
    life: float
    max_life: float


@dataclass(eq=False)
class N2Trap:
    """Interactive battlefield N2 Tactical Mine — shoot or lure Angel nearby to detonate!"""
    pos: np.ndarray
    armed: bool = True


@dataclass(eq=False)
class N2BombProjectile:
    """EVA-00 Aegis N2 Protocol thrown depth-charge bomb."""
    pos: np.ndarray
    vel: np.ndarray
    life: float = 2.6


@dataclass(eq=False)
class TacticalPlatform:
    """Elevated armored Tokyo-3 sniper platform (jump on top for +25% High-Ground Damage & shockwave safety!)."""
    x: float
    z: float
    half_w: float = 8.0
    top_y: float = 6.5


@dataclass
class AngelSpec:
    code: str
    name_cn: str
    name_en: str
    mesh_key: str
    max_hp: float
    max_at: float
    at_regen: float
    speed: float
    hover_height: float
    core_offset_y: float
    at_radius: float
    beam_damage: float
    scale: float


ANGEL_SPECS: dict[int, AngelSpec] = {
    1: AngelSpec(
        code="4TH ANGEL",
        name_cn="第4の使徒・サキエル",
        name_en="SACHIEL",
        mesh_key="sachiel",
        max_hp=420.0,
        max_at=130.0,
        at_regen=7.5,
        speed=15.0,
        hover_height=0.0,
        core_offset_y=10.8,
        at_radius=8.5,
        beam_damage=20.0,
        scale=1.15,
    ),
    2: AngelSpec(
        code="6TH ANGEL",
        name_cn="第6の使徒・ラミエル",
        name_en="RAMIEL",
        mesh_key="ramiel",
        max_hp=520.0,
        max_at=185.0,
        at_regen=10.5,
        speed=10.5,
        hover_height=19.0,
        core_offset_y=0.0,
        at_radius=12.5,
        beam_damage=30.0,
        scale=1.22,
    ),
    3: AngelSpec(
        code="9TH ANGEL",
        name_cn="第9の使徒・バルディエル／侵食3号機",
        name_en="BARDIEL",
        mesh_key="bardiel",
        max_hp=590.0,
        max_at=175.0,
        at_regen=11.0,
        speed=19.2,
        hover_height=0.0,
        core_offset_y=8.6,
        at_radius=9.5,
        beam_damage=25.0,
        scale=1.26,
    ),
    4: AngelSpec(
        code="10TH ANGEL",
        name_cn="第10の使徒・ゼルエル",
        name_en="ZERUEL",
        mesh_key="zeruel",
        max_hp=680.0,
        max_at=230.0,
        at_regen=13.5,
        speed=17.5,
        hover_height=3.5,
        core_offset_y=7.7,
        at_radius=11.0,
        beam_damage=28.0,
        scale=1.28,
    ),
    5: AngelSpec(
        code="12TH ANGEL",
        name_cn="第12の使徒・黒き繭",
        name_en="12TH ANGEL",
        mesh_key="twelfth",
        max_hp=740.0,
        max_at=255.0,
        at_regen=14.5,
        speed=14.5,
        hover_height=15.0,
        core_offset_y=0.0,
        at_radius=12.0,
        beam_damage=30.0,
        scale=1.24,
    ),
    6: AngelSpec(
        code="13TH ANGEL",
        name_cn="第13の使徒・エヴァ第13号機（フォースインパクト）",
        name_en="EVA-13 // FOURTH IMPACT",
        mesh_key="eva13",
        max_hp=840.0,
        max_at=280.0,
        at_regen=15.5,
        speed=16.5,
        hover_height=6.2,
        core_offset_y=8.6,
        at_radius=12.2,
        beam_damage=33.0,
        scale=1.45,
    ),
    7: AngelSpec(
        code="IMAGINARY EVA",
        name_cn="エヴァ・イマジナリー／第13号機（碇ゲンドウ）",
        name_en="ANTI-UNIVERSE // GENDO",
        mesh_key="anti",
        max_hp=940.0,
        max_at=310.0,
        at_regen=16.5,
        speed=18.8,
        hover_height=0.0,
        core_offset_y=8.6,
        at_radius=12.0,
        beam_damage=36.0,
        scale=1.40,
    ),
    19: AngelSpec(
        code="19TH ANGEL // SECRET",
        name_cn="第19の使徒・巨大高松灯ペンギン (TOMORI-EL)",
        name_en="GIANT TOMORI PENGUIN",
        mesh_key="tomori_giant",
        max_hp=780.0,
        max_at=240.0,
        at_regen=12.0,
        speed=18.5,
        hover_height=0.0,
        core_offset_y=14.2,
        at_radius=12.5,
        beam_damage=26.0,
        scale=1.0,
    ),
}


class CombatScene:
    """Manages one full 3D Tokyo-3 Angel sortie."""

    def __init__(
        self,
        episode_num: int,
        buffs: StoryBuffs,
        eva_rig: SkinnedRig,
        unit_textures: dict[str, int | None],
        eva_weapons: dict,
        angel_meshes: dict,
        env_meshes: dict,
        sound: SoundEngine,
        difficulty: str = "hard",
        active_unit: str = "eva01",
        archive=None,
        sandbox_cfg: dict | None = None,
    ) -> None:
        self.episode_num = episode_num
        self.sandbox_cfg = sandbox_cfg or {}
        self.buffs = buffs
        self.archive = archive
        self.difficulty = difficulty if difficulty in DIFFICULTY_PROFILES else "hard"
        self.diff = DIFFICULTY_PROFILES[self.difficulty]
        self.eva_rig = eva_rig
        self.unit_textures = unit_textures
        self.active_unit = active_unit if active_unit in EVA_UNITS else "eva01"
        self.unit_spec = EVA_UNITS[self.active_unit]
        self.eva_rig.mesh.texture_id = self.unit_textures.get(self.active_unit, self.eva_rig.mesh.texture_id)
        if self.active_unit not in self.buffs.used_units:
            self.buffs.used_units.append(self.active_unit)
        self.eva_weapons = eva_weapons
        self.eva_anim = EvaAnimator(eva_rig)
        self.boss_eva_anim = EvaAnimator(eva_rig)  # Dedicated 78-bone FBX animator for Bardiel / EVA-13 / Anti-Universe!
        self.angel_meshes = angel_meshes
        self.env_meshes = env_meshes
        self.sound = sound
        self.spec = ANGEL_SPECS[episode_num]

        # Difficulty-scaled Angel & survival parameters
        self.angel_max_hp = self.spec.max_hp * self.diff["hp_mult"]
        self.angel_max_at = self.spec.max_at * self.diff["at_mult"]
        self.angel_at_regen = self.spec.at_regen * self.diff["at_regen_mult"]
        self.angel_move_speed = self.spec.speed * self.diff["speed_mult"]
        self.angel_beam_damage = self.spec.beam_damage * self.diff["dmg_mult"]

        self.elapsed = 0.0
        self.alert_timer = 3.2  # "PATTERN BLUE" intro alert
        self.alert_banner_text = f"PATTERN BLUE // {self.spec.name_cn} ({self.spec.name_en})"
        self.status_banner = ""
        self.status_banner_timer = 0.0

        # Player (EVA-01) state
        self.player_pos = vec3(0.0, 0.0, 42.0)
        self.player_vel = vec3(0.0, 0.0, 0.0)
        self.player_yaw = math.pi  # Facing -Z toward Angel
        self.player_hp = PLAYER_MAX_HP
        self.player_max_hp = PLAYER_MAX_HP
        self.on_ground = True
        self.stride_phase = 0.0
        self.dash_timer = 0.0
        self.dash_cooldown = 0.0
        self.dash_dir = vec3(0.0, 0.0, -1.0)
        self.hurt_flash = 0.0
        self.invuln_timer = 0.0

        # Hangar Permanent Weapon Modules & Custom Paint (unlocked in 7-Day Life Sim Workshop!)
        self.hangar_mods: set[str] = set(archive.get_hangar_modules()) if archive else set()
        paint_map = {
            "classic": (1.00, 1.00, 1.00),
            "mark06": (0.76, 0.86, 1.22),
            "awakened": (1.24, 0.88, 0.94),
            "stealth": (0.64, 0.66, 0.80),
        }
        self.hangar_paint_tint = paint_map.get(archive.get_hangar_paint() if archive else "classic", (1.0, 1.0, 1.0))

        # Weapons, A.T. Field, Spear of Longinus & Operation Yashima Positron Sniper!
        self.weapon_mode = "rifle"  # "rifle" | "knife" | "positron"
        self.rifle_cd = 0.0
        self.rifle_ammo = RIFLE_AMMO_MAX + buffs.misato_bond * 4 + (12 if "ap_mag" in self.hangar_mods else 0)
        self.rifle_max_ammo = self.rifle_ammo
        self.reload_timer = 0.0
        self.knife_cd = 0.0
        self.knife_swing_timer = 0.0
        self.at_active = False
        self.at_hold_time = 0.0
        self.at_energy = 100.0 * self.unit_spec["at_cap_mult"]
        self.at_max_energy = self.at_energy
        self.at_impact_flash = 0.0
        self.neutralizing = False

        # Spear of Longinus (朗基努斯之枪 — [G] instant A.T. Field shatter!)
        self.longinus_cd = 0.0
        self.spear_throw_timer = 0.0
        self.spears: list[SpearProjectile] = []

        # Operation Yashima Positron Sniper Rifle ([V] optical scope & 180,000,000 kW charge!)
        self.sniper_mode = False
        self.sniper_zoom = 0.0
        self.positron_charge = 0.0
        self.positron_charging = False
        self.positron_cd = 0.0
        self.unit_switch_cd = 0.0
        self.tag_shield_timer = 0.0
        self.clear_time = 0.0

        # Style Combo Rank System (D -> C -> B -> A -> S -> SSS SYNCHRONIZED!)
        self.combo_count = 0
        self.combo_timer = 0.0
        self.style_score = 0.0
        self.last_attack_type = ""

        # Umbilical Cable & Internal Battery (respects Sandbox battery_mult & unlimited_battery!)
        self.pylon_pos = vec3(*UMBILICAL_PYLON_POS)
        self.umbilical_attached = True
        self.pylon_destroyed = False
        self.unlimited_battery = bool(self.sandbox_cfg.get("unlimited_battery", False))
        bat_mult = float(self.sandbox_cfg.get("battery_mult", 1.0))
        self.max_battery = (self.diff["battery_sec"] + buffs.misato_bond * 5.0) * bat_mult
        self.battery = self.max_battery
        self._battery_beep_accum = 0.0

        # Sync Ratio, Berserk Mode, EVA-02 THE BEAST (CODE: 777) & Melee Hand-Tear Execution QTE!
        start_sync = self.sandbox_cfg.get("start_sync")
        self.sync_ratio = float(start_sync) if start_sync is not None else min(100.0, buffs.base_sync + (18.0 if "s2_resonator" in self.hangar_mods else 0.0))
        self.berserk_active = False
        self.berserk_timer = 0.0
        self.berserk_used = False
        self.berserk_blend = 0.0
        self.beast_mode = False
        self.beast_timer = 0.0
        self.awaken_anim_timer = 0.0
        self.awaken_anim_dur = 1.25
        self.awaken_anim_unit = ""
        self._awaken_climax_done = False
        # Attack Flash Telegraph + Perfect Dodge Bullet-Time Slow-Mo + Supercharged Parry Feedback!
        self.attack_flash_timer = 0.0
        self.attack_flash_pos = vec3(0.0, 8.0, 0.0)
        self.slowmo_timer = 0.0
        self.slowmo_kind = ""
        self.parry_flash_timer = 0.0
        self.parry_flash_pos = vec3(0.0, 8.0, 0.0)
        self._beam_flash_sent = False
        # Per-Unit Dedicated Ultimate Awakening Forms (EVA-00 Aegis N2 + EVA-08 Twin-Gatling Barrage!)
        self.aegis_mode = False
        self.aegis_timer = 0.0
        self.eva08_barrage_mode = False
        self.eva08_barrage_timer = 0.0
        self.eva08_spin_timer = 0.0

        # Combat Feel & Juice: Hitstop, 3D Skinned Afterimage Trails, Armor Battle Damage & Mouse Sensitivity!
        self.hitstop_timer = 0.0
        self.hitstop_enabled = True
        self.mouse_sens = 1.0
        self.afterimages: list[AfterimageGhost] = []
        self._afterimage_accum = 0.0
        self._damage_spark_accum = 0.0
        self._low_bat_voiced = False

        # Interactive 3D Battlefield Tactical Gimmicks (2 N2 Traps, 2 Elevated Sniper Decks, 1 Subterranean Power Well!)
        self.n2_bombs: list[N2BombProjectile] = []
        self.n2_traps: list[N2Trap] = [
            N2Trap(pos=vec3(-24.0, 0.0, -14.0)),
            N2Trap(pos=vec3(24.0, 0.0, -14.0)),
        ]
        self.platforms: list[TacticalPlatform] = [
            TacticalPlatform(x=-34.0, z=22.0, half_w=8.0, top_y=6.5),
            TacticalPlatform(x=34.0, z=22.0, half_w=8.0, top_y=6.5),
        ]
        self.on_high_ground = False
        self.power_well_pos = vec3(-28.0, 0.0, 38.0)
        self.power_well_used = False

        # Hand-Tear A.T. Field Execution QTE ([X] key when Angel < 28% HP or A.T. shattered up close!)
        self.qte_active = False
        self.qte_progress = 0.0
        self.qte_timer = 0.0
        self.qte_used = False
        self.qte_finisher_timer = 0.0
        self.qte_finisher_duration = 1.45
        self.qte_finisher_hit_done = False
        self.qte_pending_dmg = 0.0
        self.qte_start_pos = vec3(0.0, 0.0, 0.0)

        # Optional Sandbox Second Partner Boss Angel (TRUE DUAL-ANGEL SIMULTANEOUS COMBAT!)
        sub_ep = int(self.sandbox_cfg.get("second_boss_ep", 0))
        self.sub_boss: dict | None = None
        if sub_ep in ANGEL_SPECS:
            sspec = ANGEL_SPECS[sub_ep]
            self.sub_boss = {
                "ep": sub_ep,
                "spec": sspec,
                "pos": vec3(34.0, sspec.hover_height, -38.0),
                "yaw": 0.0,
                "hp": sspec.max_hp * self.diff["hp_mult"] * 0.72,
                "max_hp": sspec.max_hp * self.diff["hp_mult"] * 0.72,
                "at": sspec.max_at * self.diff["at_mult"] * 0.65,
                "max_at": sspec.max_at * self.diff["at_mult"] * 0.65,
                "atk_cd": 2.4,
                "hurt": 0.0,
                "alive": True,
            }

        # Lazy-load real 16-bone 企鹅高松灯.blend rig ONLY when Giant Tomori (19th Angel) is spawned!
        self.tomori_boss_rig: dict | None = None
        self.tomori_expr = "normal"
        self.tomori_flash_alpha = 0.0
        self.tomori_music_active = (episode_num == 19 or sub_ep == 19)
        if self.tomori_music_active:
            from src.penpen_models import _load_tomori_rig
            self.tomori_boss_rig = _load_tomori_rig()

        # Camera (0=3rd Person | 1=1st Person Entry Plug | 2=2nd Person Pilot Face-to-Face | 3=2nd Person Angel's Eye!)
        self.camera_mode = 0
        self.cam_yaw = 0.0
        self.cam_pitch = 0.16
        self.lock_on = True
        self.cam_shake = 0.0
        self.aspect = 1280.0 / 720.0
        self.cam_pos = vec3(0.0, 12.0, 62.0)
        self.view_mat = np.identity(4, dtype=np.float32)
        self.proj_mat = mat4_perspective(58.0, self.aspect, 0.6, 420.0)

        # Live In-Cockpit Second-Person Tactical Radio Comms (addresses 「你」 directly while piloting!)
        self.radio_speaker = ""
        self.radio_portrait = ""
        self.radio_text = ""
        self.radio_timer = 0.0

        # Angel Boss state + Distinct Per-Boss Signature Mechanic Variables!
        self.angel_pos = vec3(0.0, self.spec.hover_height, -46.0)
        self.angel_yaw = 0.0
        self.angel_hp = self.angel_max_hp
        self.angel_at = self.angel_max_at
        self.angel_at_impact = 0.0
        self.angel_at_regen_delay = 0.0
        self.angel_ai_state = "stalk"
        self.angel_ai_timer = 1.65 * self.diff["pace"]
        self.angel_beam_target = vec3(0.0, 4.0, 42.0)
        self.angel_lunge_dir = vec3(0.0, 0.0, 1.0)
        self.angel_lunge_hit = False
        self.lunge_combo_left = 0
        self.beam_chain_left = 0
        self.angel_spin = 0.0
        self.angel_stride = 0.0
        self.angel_hurt_flash = 0.0
        self.angel_petal_spread = 0.0
        self.angel_phase2 = False

        # Unique Boss Mechanic Trackers:
        self.sweep_beam_timer = 0.0         # Ep 2 Ramiel continuous sweeping particle beam!
        self.sweep_beam_yaw = 0.0
        self.sweep_beam_rate = 0.85
        self.sweep_beam_hit_cd = 0.0
        self.bardiel_vy = 0.0               # Ep 3 Bardiel skyward leap slam!
        self.bardiel_leaping = False
        self.whip_stretch = 0.0             # Ep 3 Bardiel 3x elastic black tendril whip!
        self.whip_hit_done = False
        self.gravity_pull_timer = 0.0       # Ep 5 12th Angel black-cocoon gravity vortex!
        self.spiral_shot_accum = 0.0        # Ep 5 12th Angel 360° spiral bullet-hell!
        self.hopper_attack_timer = 0.0      # Ep 6 EVA-13 RS Hopper 4-way surround crossfire!
        self.hopper_fired = False
        self.hopper_targets: list[np.ndarray] = []
        self.golgotha_grid_timer = 0.0      # Ep 7 Anti-Universe rotating conceptual laser grid!
        self.golgotha_grid_angle = 0.0
        self.blink_clashes_left = 0         # Ep 7 Anti-Universe teleport spear clash combo!

        # Outcome flags
        self.victory = False
        self.victory_timer = 0.0
        self.victory_elapsed = 0.0
        self.defeat = False
        self.defeat_reason = ""
        self.defeat_timer = 0.0
        self.finished = False

        # World objects, Chapter-Specific Battlefield Map & VFX (respects Sandbox map_ep override!)
        map_ep = int(self.sandbox_cfg.get("map_ep", 1 if episode_num == 19 else episode_num))
        self.map_spec = CHAPTER_MAP_SPECS.get(map_ep, CHAPTER_MAP_SPECS[1])
        self.buildings, self.map_props, self.power_cables = generate_chapter_map(map_ep, self.pylon_pos)
        self.projectiles: list[Projectile] = []
        self.beams: list[BeamFX] = []
        self.cross_explosions: list[CrossExplosion] = []
        self.particles: list[Particle] = []
        self.shock_rings: list[ShockRing] = []
        self.telegraphs: list[GroundTelegraph] = []
        self.boss_spears: list[BossSpearProjectile] = []

        self.sound.play("nerv_alarm", 0.5)
        if self.tomori_music_active:
            self.sound.play_rhythm_track("bgm_tomori_dance.mp3")
        self.sound.play_voice("vo_pattern_blue", 2.0)
        intro_comms = {
            1: ("葛城ミサト", "misato", "初号機、リフトオフ完了！第4の使徒の光の槍二連突刺に注意！[C] で一人称・二人称視点にも切替可能よ！"),
            2: ("葛城ミサト", "misato", "ヤシマ作戦開始！第6の使徒の掃射レーザーと地中衝撃波（ジャンプ回避）に注意して、[V] 陽電子砲で撃ち抜け！"),
            3: ("真希波・マリ", "mari", "侵食3号機は黒い触手と高空強襲を使ってくるよ！ワンコ君、[4] でいつでもアタシの8号機と交代してね！"),
            4: ("赤木リツコ", "ritsuko", "第10の使徒の十字光爆と帯状腕の斬撃は極めて危険よ！[G] ロンギヌスの槍で多重A.T.フィールドを貫いて！"),
            5: ("葛城ミサト", "misato_q", "セントラルドグマに第12の使徒確認！重力渦からダッシュで離脱し、地面の赤い侵食突刺を回避せよ！"),
            6: ("式波・アスカ", "asuka_q", "第13号機がRSホッパー4基を展開したわ！双槍の旋回斬りとガフの扉の十字光柱に気をつけなさい、バカシンジ！"),
            7: ("渚カヲル", "kaworu", "マイナス宇宙の第13号機は瞬時に間合いを詰めてくる──その刹那、右クリック／[E] で完全パリィし、因果を断ち切るんだ。"),
            19: ("赤木リツコ", "ritsuko", "パターン青……いや、巨大ペンギン！？『みんなが聴きたい曲』と音声波を解析確認……全員警戒して！"),
        }
        if episode_num in intro_comms:
            self.trigger_radio(*intro_comms[episode_num], duration=5.2)

    def trigger_radio(self, speaker: str, portrait: str, text: str, duration: float = 3.8) -> None:
        self.radio_speaker = speaker
        self.radio_portrait = portrait
        self.radio_text = text
        self.radio_timer = duration

    def cycle_camera_mode(self) -> None:
        """Cycle all 4 piloting camera modes via [C]: 3rd -> 1st Entry Plug -> 2nd Pilot Face-to-Face -> 2nd Angel's Eye!"""
        self.camera_mode = (self.camera_mode + 1) % 4
        if self.camera_mode != 0:
            self.sniper_mode = False
            self.positron_charge = 0.0
        msgs = {
            0: "視点 [CAM-03]：三人称・タクティカル視点",
            1: "視点 [CAM-01]：一人称・エントリープラグ主観視点",
            2: "視点 [CAM-02A]：二人称・コックピット正面モニター視点",
            3: "視点 [CAM-02B]：二人称・使徒視線ターゲット視点",
        }
        self.set_status_banner(msgs[self.camera_mode], 2.8)
        self.sound.play("unit_switch", 0.08)

    def set_status_banner(self, msg: str, duration: float = 2.6) -> None:
        self.status_banner = msg
        self.status_banner_timer = duration

    def _angel_visual_bob(self) -> float:
        if self.episode_num == 1:
            return abs(math.cos(self.angel_stride)) * 0.45
        if self.episode_num == 4:
            return math.sin(self.elapsed * 2.2) * 0.75
        if self.episode_num == 6:
            return math.sin(self.elapsed * 1.9) * 0.9
        if self.episode_num == 19:
            return 5.5 if self.angel_ai_state == "lunge_dash" else abs(math.sin(self.elapsed * 4.6)) * 1.4
        return 0.0

    @property
    def angel_core_pos(self) -> np.ndarray:
        return self.angel_pos + vec3(0.0, self.spec.core_offset_y * self.spec.scale, 0.0)

    @property
    def player_chest_pos(self) -> np.ndarray:
        return self.player_pos + vec3(0.0, 7.6, 0.0)

    def trigger_hitstop(self, dur: float) -> None:
        if self.hitstop_enabled:
            self.hitstop_timer = max(self.hitstop_timer, dur)

    def trigger_attack_flash(self, pos: np.ndarray) -> None:
        """Flash crisp anime 4-point crimson-gold warning glint + chime right before an Angel strike!"""
        self.attack_flash_timer = 0.48
        self.attack_flash_pos = pos.copy()
        self.sound.play("parry_cue", 0.20)

    def handle_mouse_motion(self, dx: float, dy: float) -> None:
        if self.victory or self.defeat:
            return
        sens = (0.0014 if self.sniper_mode else 0.0032) * self.mouse_sens
        self.cam_yaw -= dx * sens
        self.cam_pitch = max(-0.22, min(0.75, self.cam_pitch + dy * sens))

    @property
    def style_rank(self) -> tuple[str, str, tuple[int, int, int]]:
        s = self.style_score
        if s >= 1200:
            return ("SSS", "SYNCHRONIZED!!", (255, 76, 118))
        if s >= 820:
            return ("S", "SAVAGE EVA!", (255, 196, 68))
        if s >= 500:
            return ("A", "ABSOLUTE!", (72, 234, 255))
        if s >= 260:
            return ("B", "BRUTAL", (88, 255, 148))
        if s >= 110:
            return ("C", "COMBAT", (215, 210, 230))
        return ("D", "DEPLOY", (150, 148, 168))

    @property
    def style_dmg_mult(self) -> float:
        r = self.style_rank[0]
        return {"D": 1.0, "C": 1.04, "B": 1.08, "A": 1.14, "S": 1.22, "SSS": 1.32}[r]

    def _add_style_hit(self, pts: float, atk_type: str, hits: int = 1) -> None:
        variety = 1.45 if (atk_type != self.last_attack_type and self.combo_count > 0) else 1.0
        self.last_attack_type = atk_type
        self.combo_count += hits
        self.combo_timer = 4.6
        self.style_score = min(1550.0, self.style_score + pts * variety)

    def switch_unit(self, unit_id: str) -> None:
        """Live mid-battle Evangelion unit switching (1/2/3) + Unique Tag-In Strike Burst!"""
        if self.victory or self.defeat or unit_id not in EVA_UNITS or unit_id == self.active_unit:
            return
        if self.unit_switch_cd > 0.0:
            return
        if self.berserk_active:
            self.set_status_banner("初号機暴走中につき、出撃機体の強制切替不可！", 1.5)
            return
        old_frac = self.at_energy / max(self.at_max_energy, 1.0)
        self.active_unit = unit_id
        self.unit_spec = EVA_UNITS[unit_id]
        self.eva_rig.mesh.texture_id = self.unit_textures.get(unit_id, self.eva_rig.mesh.texture_id)
        self.at_max_energy = 100.0 * self.unit_spec["at_cap_mult"]
        self.at_energy = min(self.at_max_energy, max(old_frac * self.at_max_energy, self.at_max_energy * 0.45))
        self.unit_switch_cd = 2.0
        self.sound.play("unit_switch", 0.1)
        hc = self.unit_spec["hud_color"]
        col4 = (hc[0] / 255.0, hc[1] / 255.0, hc[2] / 255.0, 1.0)
        self._spawn_sparks(self.player_chest_pos, 34, col4, speed=32.0)

        # Unique Tag-In Entry Strike (连携登场技!)
        dist_a = float(np.linalg.norm(self.angel_core_pos - self.player_chest_pos))
        if unit_id == "eva01":
            # EVA-01 Tag-In: Sync Shockwave clears nearby enemy projectiles + restores +12% Sync!
            cleared = 0
            kept = []
            for p in self.projectiles:
                if not p.from_player and float(np.linalg.norm(p.pos - self.player_chest_pos)) < 26.0:
                    cleared += 1
                    self._spawn_sparks(p.pos, 6, (0.72, 0.36, 1.0, 1.0), speed=22.0)
                else:
                    kept.append(p)
            self.projectiles = kept
            self.sync_ratio = min(130.0, self.sync_ratio + 12.0)
            if dist_a < 30.0 and not self.victory:
                self._damage_angel(38.0, 52.0, self.angel_core_pos, is_melee=True)
            self.cross_explosions.append(CrossExplosion(self.player_pos.copy(), 18.0, (0.68, 0.32, 1.0, 0.90), 0.55, 0.55))
            self._add_style_hit(95.0 + cleared * 25.0, "tag_eva01", hits=max(1, cleared))
            self.set_status_banner("連係交代 [初号機]：シンクロ衝撃波で敵弾消去・シンクロ率 +12%！", 2.4)
        elif unit_id == "eva00":
            # EVA-00 Tag-In: 2.5s Invulnerable Blue A.T. Barrier + 50% A.T. refill + Positron CD reset!
            self.tag_shield_timer = 2.5
            self.at_energy = min(self.at_max_energy, self.at_energy + self.at_max_energy * 0.50)
            self.positron_cd = max(0.0, self.positron_cd - 2.8)
            self._add_style_hit(85.0, "tag_eva00", hits=1)
            self.set_status_banner("連係交代 [零号機]：2.5秒絶対防御バリア展開・陽電子砲チャージ加速！", 2.4)
        elif unit_id == "eva02":
            # EVA-02 Tag-In: Crimson Cyclone Progressive Knife Lunge Slash!
            self.knife_cd = 0.0
            self.trigger_knife_slash()
            self._add_style_hit(115.0, "tag_eva02", hits=2)
            self.set_status_banner("連係交代 [2号機]：真紅のプログナイフ突襲連斬！！", 2.4)
        else:
            # EVA-08 (Mari) Tag-In: Pink Mirage 5-Round Rapid Positron Burst + Instant Full Reload!
            self.rifle_ammo = self.rifle_max_ammo
            self.reload_timer = 0.0
            origin = self.player_chest_pos + vec3(0.0, 0.8, 0.0)
            base_dir = normalize(self.angel_core_pos - origin)
            self.player_yaw = math.atan2(base_dir[0], base_dir[2])
            for k in range(5):
                ang = (k - 2) * 0.065
                ca, sa = math.cos(ang), math.sin(ang)
                d = normalize(vec3(base_dir[0] * ca - base_dir[2] * sa, base_dir[1], base_dir[0] * sa + base_dir[2] * ca))
                self.projectiles.append(
                    Projectile(pos=origin.copy(), vel=d * 185.0, from_player=True, damage=26.0 * self.buffs.rifle_multiplier, radius=1.35, color=(1.0, 0.44, 0.82, 0.98), life=1.5)
                )
            self.beams.append(BeamFX(start=origin, end=origin + base_dir * 26.0, radius=0.95, color=(1.0, 0.44, 0.82, 0.92), life=0.24, max_life=0.24))
            self._add_style_hit(130.0, "tag_eva08", hits=3)
            self.set_status_banner("連係交代 [8号機・マリ]：桜色の5連速射斉射＋弾倉即時装填！！", 2.4)

        if unit_id not in self.buffs.used_units:
            self.buffs.used_units.append(unit_id)
        if self.archive:
            self.archive.record_stat("unit_switches", 1)

    def toggle_sniper_mode(self) -> None:
        """Toggle Operation Yashima Positron Sniper Scope ([V] key)."""
        if self.victory or self.defeat:
            return
        self.sniper_mode = not self.sniper_mode
        self.positron_charge = 0.0
        self.positron_charging = False
        if self.sniper_mode:
            self.weapon_mode = "positron"
            self.at_active = False
            self.sound.play("unit_switch", 0.1)
            self.set_status_banner("陽電子スナイパー照準展開：左クリック長押しで電力充填、離してヤシマの一撃！", 2.4)
        else:
            self.weapon_mode = "rifle"

    def trigger_longinus(self) -> None:
        """Hurl the crimson Spear of Longinus ([G] key): pierces & shatters 100% of Angel A.T. Field!"""
        if self.victory or self.defeat:
            return
        if self.longinus_cd > 0.0:
            self.set_status_banner(f"ロンギヌスの槍 回収再充填中 ({self.longinus_cd:.1f}s)", 1.2)
            return
        if not self.berserk_active and self.sync_ratio < LONGINUS_SYNC_REQ:
            self.set_status_banner(f"シンクロ率 {int(LONGINUS_SYNC_REQ)}% 以上でロンギヌスの槍を投擲可能！", 1.6)
            return
        self.sniper_mode = False
        self.positron_charge = 0.0
        self.positron_charging = False
        self.spear_throw_timer = 0.52
        self.longinus_cd = LONGINUS_COOLDOWN * (0.65 if self.berserk_active else 1.0)
        self.sound.play("longinus_throw", 0.1)

        origin = self.player_chest_pos + vec3(0.0, 2.2, 0.0)
        aim_dir = normalize(self.angel_core_pos - origin)
        self.player_yaw = math.atan2(aim_dir[0], aim_dir[2])
        self.spears.append(SpearProjectile(pos=origin, vel=aim_dir * 195.0, direction=aim_dir, spin=0.0))
        self.cam_shake = max(self.cam_shake, 0.85)
        self.set_status_banner("ロンギヌスの槍・投擲！！あらゆるA.T.フィールドを貫通！！", 2.6)
        self.buffs.longinus_uses += 1
        if self.archive:
            self.archive.record_stat("longinus_throws", 1)

    def _fire_positron_cannon(self, charge: float) -> None:
        """Unleash the Operation Yashima 180,000,000 kW Superconducting Positron Beam!"""
        cap_mult = 0.75 if "yashima_cap" in self.hangar_mods else 1.0
        self.positron_cd = POSITRON_COOLDOWN * cap_mult * (0.78 if self.active_unit == "eva00" else 1.0)
        self.positron_charge = 0.0
        self.positron_charging = False
        self.rifle_cd = 0.45
        self.sound.play("positron_fire", 0.1)
        self.cam_shake = max(self.cam_shake, 1.35)

        origin = self.player_chest_pos + vec3(math.sin(self.player_yaw), 0.2, math.cos(self.player_yaw)) * 4.5
        if self.lock_on:
            aim_dir = normalize(self.angel_core_pos - origin)
        else:
            aim_dir = normalize(vec3(
                -math.sin(self.cam_yaw) * math.cos(self.cam_pitch),
                -math.sin(self.cam_pitch),
                -math.cos(self.cam_yaw) * math.cos(self.cam_pitch),
            ))
        self.player_yaw = math.atan2(aim_dir[0], aim_dir[2])
        far_end = origin + aim_dir * 220.0

        # Positron beam punches straight through buildings & hits Angel along ray!
        seg = far_end - origin
        seg_len = float(np.linalg.norm(seg))
        t = float(np.dot(self.angel_core_pos - origin, seg)) / max(seg_len * seg_len, 1e-4)
        hit_end = far_end
        if 0.0 <= t <= 1.0:
            closest = origin + seg * t
            if float(np.linalg.norm(self.angel_core_pos - closest)) <= self.spec.at_radius * 1.15:
                hit_end = closest
                counter_bonus = 1.40 if self.angel_ai_state == "charge_beam" else 1.0
                base_dmg = (185.0 + 95.0 * charge) * self.buffs.rifle_multiplier * counter_bonus * self.style_dmg_mult
                at_shred = self.angel_max_at * (0.45 + 0.45 * charge)
                self._damage_angel(base_dmg * (1.25 if self.on_high_ground else 1.0), at_shred, hit_pos=closest, is_melee=True)
                self.trigger_hitstop(0.075 if counter_bonus > 1.0 else 0.045)
                self._add_style_hit(260.0 if counter_bonus > 1.0 else 170.0, "positron", hits=3)
                self.sync_ratio = min(130.0 if not self.berserk_active else 400.0, self.sync_ratio + 10.0)
                self.buffs.positron_hits += 1
                if self.archive:
                    self.archive.record_stat("positron_hits", 1)
                if counter_bonus > 1.0:
                    # Interrupt Angel's beam on Yashima counter-snipe!
                    self.sound.stop("beam_charge", 100)
                    self.angel_ai_state = "stalk"
                    self.angel_ai_timer = 2.0 * self.diff["pace"]
                    self.set_status_banner("ヤシマ作戦・陽電子砲カウンター貫通！！クリティカル ×1.4！", 2.8)
                else:
                    self.set_status_banner(f"陽電子狙撃命中！出力 {int(charge * 180000):,} kW！", 2.2)
                self.cross_explosions.append(
                    CrossExplosion(vec3(closest[0], max(0.0, closest[1] - 4.0), closest[2]), 42.0, (0.34, 0.85, 1.0, 0.96), 1.15, 1.15)
                )

        # Colossal blinding cobalt-white Positron Beam FX!
        self.beams.append(BeamFX(start=origin, end=hit_end, radius=2.6 * (0.5 + 0.5 * charge), color=(0.24, 0.78, 1.0, 0.96), life=0.68, max_life=0.68))
        self.beams.append(BeamFX(start=origin, end=hit_end, radius=1.05, color=(1.0, 0.98, 0.96, 1.0), life=0.52, max_life=0.52))

    def trigger_knife_slash(self) -> None:
        if self.victory or self.defeat or self.knife_cd > 0.0:
            return
        # EVA-08 Twin-Gatling Awakening: [F] unleashes Acrobatic 360° Sakura Spin Bullet-Storm!
        if self.eva08_barrage_mode and self.active_unit == "eva08":
            self.knife_cd = 0.72
            self.eva08_spin_timer = 0.55
            self.sound.play("rifle", 0.04)
            self.sound.play("dash", 0.08)
            orig = self.player_chest_pos + vec3(0.0, 0.6, 0.0)
            for k in range(12):
                ang = k * (math.tau / 12.0)
                dv = normalize(vec3(math.cos(ang), 0.08, math.sin(ang)))
                self.projectiles.append(Projectile(orig.copy(), dv * 165.0, True, 26.0, 1.35, (1.0, 0.44, 0.84, 0.98), 1.35))
            # Also fire 3 homing pink blasts directly at Angel core!
            to_a = normalize(self.angel_core_pos - orig)
            for off in (-0.07, 0.0, 0.07):
                ca, sa = math.cos(off), math.sin(off)
                dv = normalize(vec3(to_a[0] * ca - to_a[2] * sa, to_a[1], to_a[0] * sa + to_a[2] * ca))
                self.projectiles.append(Projectile(orig.copy(), dv * 195.0, True, 32.0, 1.5, (1.0, 0.50, 0.88, 0.98), 1.4))
            self._add_style_hit(140.0, "eva08_spin", hits=4)
            return

        self.weapon_mode = "knife"
        self.knife_cd = KNIFE_COOLDOWN * (0.50 if self.beast_mode else (0.72 if self.berserk_active else 1.0))
        self.knife_swing_timer = 0.28 if self.beast_mode else 0.32
        self.sound.play("knife", 0.1)

        # EVA-01 400% Pseudo-Evolution God Mode: Slash also fires twin blazing scarlet Angel-Eye Laser Beams!
        if self.berserk_active and self.active_unit == "eva01":
            eye_o = self.player_pos + vec3(0.0, 10.6, 0.0)
            self.beams.append(BeamFX(eye_o, self.angel_core_pos.copy(), 1.25, (1.0, 0.18, 0.24, 0.96), 0.32, 0.32))
            self.beams.append(BeamFX(eye_o, self.angel_core_pos.copy(), 0.55, (1.0, 0.96, 0.78, 1.0), 0.24, 0.24))
            self._damage_angel(56.0, 48.0, self.angel_core_pos, is_melee=True)
            self.sound.play("beam_laser", 0.12)

        # Forward lunge toward Angel if reasonably close or along facing direction
        to_angel = self.angel_core_pos - self.player_chest_pos
        dist = float(np.linalg.norm(to_angel))
        if dist < 34.0:
            horiz = vec3(to_angel[0], 0.0, to_angel[2])
            if float(np.linalg.norm(horiz)) > 0.5:
                fwd = normalize(horiz)
                self.player_yaw = math.atan2(fwd[0], fwd[2])
                lunge_spd = 48.0 if self.beast_mode else 36.0
                self.player_vel[0] = fwd[0] * lunge_spd
                self.player_vel[2] = fwd[2] * lunge_spd
        else:
            fwd = vec3(math.sin(self.player_yaw), 0.0, math.cos(self.player_yaw))
            self.player_vel[0] += fwd[0] * (32.0 if self.beast_mode else 22.0)
            self.player_vel[2] += fwd[2] * (32.0 if self.beast_mode else 22.0)

        # Slash spark arc
        slash_pos = self.player_chest_pos + vec3(math.sin(self.player_yaw), 0.0, math.cos(self.player_yaw)) * 5.0
        self._spawn_sparks(slash_pos, 22 if self.beast_mode else 16, (0.28, 1.0, 0.42, 0.98) if self.beast_mode else (1.0, 0.65, 0.18, 0.95), speed=26.0)

        # Check melee hit on Primary Angel (and Sandbox Sub-Boss!)
        if dist <= KNIFE_RANGE + self.spec.at_radius * (0.85 if self.beast_mode else 0.65):
            mod_k = 1.20 if "vibro_edge" in self.hangar_mods else 1.0
            mod_at = 1.30 if "vibro_edge" in self.hangar_mods else 1.0
            state_m = 2.25 if self.beast_mode else (2.1 if self.berserk_active else 1.0)
            mult = self.buffs.knife_multiplier * self.unit_spec["knife_mult"] * self.style_dmg_mult * state_m
            at_shred = KNIFE_AT_SHRED * mult * mod_at
            hp_dmg = KNIFE_DAMAGE * mult * mod_k
            self.sound.play("knife_hit", 0.08)
            self._damage_angel(hp_dmg, at_shred, hit_pos=self.angel_core_pos, is_melee=True)
            self.trigger_hitstop(0.055 if (self.beast_mode or self.berserk_active) else 0.042)
            if self.beast_mode:
                # High-risk high-reward: Beast melee tearing leeches +9 HP to sustain aggressive carnage!
                self.player_hp = min(self.player_max_hp, self.player_hp + 9.0)
            self._add_style_hit(120.0 if self.beast_mode else 95.0, "knife", hits=2 if self.beast_mode else 1)
            self.cam_shake = max(self.cam_shake, 0.65 if self.beast_mode else 0.55)
            self.sync_ratio = min(130.0 if not (self.berserk_active or self.beast_mode) else 400.0, self.sync_ratio + 4.5)

        if self.sub_boss and self.sub_boss["alive"]:
            sb_core = self.sub_boss["pos"] + vec3(0.0, self.sub_boss["spec"].core_offset_y * self.sub_boss["spec"].scale, 0.0)
            if float(np.linalg.norm(sb_core - self.player_chest_pos)) <= KNIFE_RANGE + 8.0:
                self._damage_sub_boss(KNIFE_DAMAGE * 1.4, KNIFE_AT_SHRED * 1.4, sb_core)

    def _damage_sub_boss(self, hp_dmg: float, at_shred: float, hit_pos: np.ndarray) -> None:
        if not self.sub_boss or not self.sub_boss["alive"]:
            return
        if self.sub_boss["at"] > 0.0:
            self.sub_boss["at"] = max(0.0, self.sub_boss["at"] - at_shred)
            self.sub_boss["hp"] = max(0.0, self.sub_boss["hp"] - hp_dmg * 0.25)
            self.sound.play("at_block", 0.14)
        else:
            self.sub_boss["hp"] = max(0.0, self.sub_boss["hp"] - hp_dmg)
            self.sub_boss["hurt"] = 1.0
            self._spawn_sparks(hit_pos, 14, (1.0, 0.24, 0.28, 1.0), speed=26.0)
        if self.sub_boss["hp"] <= 0.0:
            self.sub_boss["alive"] = False
            self.sound.play("cross_explosion", 0.1)
            self.cross_explosions.append(CrossExplosion(vec3(self.sub_boss["pos"][0], 0.0, self.sub_boss["pos"][2]), 62.0, (1.0, 0.24, 0.18, 0.96), 2.2, 2.2))
            self.set_status_banner(f"副使徒 {self.sub_boss['spec'].name_cn} 殲滅確認！！", 2.8)
            if self.angel_hp <= 0.0 and not self.victory:
                self._trigger_victory()

    @property
    def qte_ready(self) -> bool:
        """True when player can press [X] to launch cinematic Hand-Tear A.T. Field Execution QTE!"""
        if self.victory or self.defeat or self.qte_active or self.qte_finisher_timer > 0.0 or self.qte_used or self.angel_hp <= 0.0:
            return False
        dist = float(np.linalg.norm(self.angel_core_pos - self.player_chest_pos))
        low_hp = self.angel_hp <= self.angel_max_hp * 0.28
        exposed = self.angel_at <= 0.5 and self.angel_hp <= self.angel_max_hp * 0.52
        return (low_hp and dist < 44.0) or (exposed and dist < 26.0)

    def trigger_execution_qte(self) -> None:
        """Start dramatic 2-stage Cinema Close-Up Hand-Tear A.T. Field Execution QTE ([X] key)!"""
        if not self.qte_ready:
            return
        self.qte_active = True
        self.qte_used = True
        self.qte_progress = 0.14
        self.qte_timer = 3.8
        self.sniper_mode = False
        self.sound.switch_bgm("climax")
        self.sound.play("at_deploy", 0.1)
        # Snap EVA right OUTSIDE the Boss's physical radius (prevents clipping inside huge Ramiel / Zeruel!)
        to_p = normalize(vec3(self.player_pos[0] - self.angel_pos[0], 0.0, self.player_pos[2] - self.angel_pos[2]) + vec3(0.001, 0.0, 0.001))
        qte_y = max(0.0, float(self.angel_core_pos[1]) - 7.4)
        standoff = max(12.2, self.spec.at_radius + 5.2)
        self.player_pos = vec3(self.angel_pos[0] + to_p[0] * standoff, qte_y, self.angel_pos[2] + to_p[2] * standoff)
        self.player_yaw = math.atan2(-to_p[0], -to_p[2])
        self.player_vel[:] = 0.0
        # INSTANT ANIME HARD-CUT to crisp side-front heroic 3/4 two-shot framing BOTH EVA + Splitting A.T. Field + Angel!
        fwd = vec3(math.sin(self.player_yaw), 0.0, math.cos(self.player_yaw))
        side = vec3(-fwd[2], 0.0, fwd[0])
        side_d = max(13.2, self.spec.at_radius + 5.6)
        self.cam_pos = self.player_pos + fwd * (standoff * 0.38) + side * side_d + vec3(0.0, 6.4, 0.0)
        self.set_status_banner("【A.T.フィールドこじ開け処刑 QTE】[SPACE] または [左クリック] 連打で引き裂け！！", 3.6)

    def tap_execution_qte(self) -> None:
        """Register one frantic mash input during Hand-Tear A.T. Field QTE -> launches Stage-2 Core-Pierce Close-Up!"""
        if not self.qte_active:
            return
        self.qte_progress = min(1.0, self.qte_progress + 0.155)
        self.cam_shake = max(self.cam_shake, 0.72)
        self.angel_at_impact = 1.0
        self.sound.play("at_block", 0.06)
        fwd = vec3(math.sin(self.player_yaw), 0.0, math.cos(self.player_yaw))
        tear_pt = self.player_chest_pos + fwd * 3.8
        self._spawn_sparks(tear_pt, 8, (1.0, 0.72, 0.16, 0.95), speed=34.0, size_scale=0.25)
        if self.qte_progress >= 1.0:
            # Transition smoothly into Stage-2 1.45s Slow-Mo Core-Pierce Finisher Close-Up!
            self.qte_active = False
            self.qte_finisher_timer = self.qte_finisher_duration
            self.qte_finisher_hit_done = False
            self.qte_start_pos = self.player_pos.copy()
            self.qte_pending_dmg = max(self.angel_hp + 80.0, self.angel_max_hp * 0.40) if self.angel_hp <= self.angel_max_hp * 0.34 else self.angel_max_hp * 0.38
            self.angel_at = 0.0
            self.sound.play("at_break", 0.05)
            self.sound.play("berserk_roar", 0.1)
            self._spawn_sparks(tear_pt, 14, (1.0, 0.76, 0.20, 0.95), speed=40.0, size_scale=0.26)
            # Instant hard-cut to crisp 36° side-profile close-up framing EVA's lunge straight onto the Angel's outer core!
            side = vec3(-fwd[2], 0.0, fwd[0])
            side_d2 = max(15.6, self.spec.at_radius + 7.2)
            mid_c = self.player_chest_pos * 0.48 + self.angel_core_pos * 0.52
            self.cam_pos = mid_c + side * side_d2 - fwd * 2.4 + vec3(0.0, 0.8, 0.0)
            self.cam_shake = 0.85

    def trigger_reload(self) -> None:
        if self.reload_timer <= 0.0 and self.rifle_ammo < self.rifle_max_ammo:
            self.reload_timer = RIFLE_RELOAD_TIME
            self.sound.play("reload", 0.1)
            self.set_status_banner("PALLET RIFLE RELOADING // 弾倉再装填中", 1.4)

    def trigger_berserk(self, forced: bool = False) -> None:
        if self.berserk_active or self.beast_mode or self.aegis_mode or self.eva08_barrage_mode or (self.berserk_used and not forced):
            return
        # EVA-00 / EVA-02 / EVA-08 unlock unique Unit Ultimates at >= 75% Sync; EVA-01 400% God Awakening at 100%!
        req = 100.0 if self.active_unit == "eva01" else 75.0
        if not forced and self.sync_ratio < req:
            self.set_status_banner(f"シンクロ率 {int(req)}% 未満のため、機体固有覚醒を発動不可！", 1.6)
            return

        if self.active_unit == "eva02" and not forced:
            self.beast_mode = True
            self.berserk_used = True
            self.beast_timer = 16.0
            self.awaken_anim_unit = "eva02"
            self.awaken_anim_dur = 1.15
            self.awaken_anim_timer = 1.15
            self._awaken_climax_done = False
            self.sync_ratio = 320.0
            self.at_energy = self.at_max_energy
            self.buffs.berserk_triggered_ever = True
            self.sound.switch_bgm("climax")
            self.sound.play("berserk_roar", 0.3)
            self.sound.play_voice("vo_the_beast", 1.5)
            self.cam_shake = 1.35
            fwd_b = vec3(math.sin(self.player_yaw), 0.0, math.cos(self.player_yaw))
            side_b = vec3(-fwd_b[2], 0.0, fwd_b[0])
            self.cam_pos = self.player_pos + fwd_b * 10.6 + side_b * 5.8 + vec3(0.0, 5.8, 0.0)
            self.trigger_radio("真希波・マリ", "mari", "裏コード：ザ・ビースト！2号機リミッター全解除──高リスク獣化モード起動！近接命中で装甲回復！", 4.2)
            self.set_status_banner("CODE: 777 // 2号機 獣化第2形態【ザ・ビースト】起動！！", 3.6)
            self.cross_explosions.append(CrossExplosion(self.player_pos - fwd_b * 4.5, 16.0, (0.24, 0.96, 0.38, 0.62), 0.85, 0.85))
            return

        if self.active_unit == "eva00" and not forced:
            # EVA-00 AEGIS N2 PROTOCOL: Deploys Giant 3D Yashima ESV Alloy Shield + Overhand-Hurls N2 Depth Charge at cutscene climax!
            self.aegis_mode = True
            self.berserk_used = True
            self.aegis_timer = 14.0
            self.awaken_anim_unit = "eva00"
            self.awaken_anim_dur = 1.10
            self.awaken_anim_timer = 1.10
            self._awaken_climax_done = False
            self.sync_ratio = 220.0
            self.at_energy = self.at_max_energy
            self.sound.switch_bgm("climax")
            self.sound.play("at_deploy", 0.1)
            self.sound.play_voice("vo_aegis_n2", 1.5)
            self.cam_shake = 1.0
            aim = normalize(self.angel_core_pos - self.player_chest_pos)
            self.player_yaw = math.atan2(aim[0], aim[2])
            fwd_b = vec3(math.sin(self.player_yaw), 0.0, math.cos(self.player_yaw))
            side_b = vec3(-fwd_b[2], 0.0, fwd_b[0])
            self.cam_pos = self.player_pos + fwd_b * 14.2 + side_b * 6.8 + vec3(0.0, 6.2, 0.0)
            self.at_active = False
            self.trigger_radio("綾波レイ", "rei", "零号機、ESV盾を展開。N²爆雷を投擲する──私が守るから。", 4.0)
            self.set_status_banner("AEGIS N² PROTOCOL // 零号機 ヤシマ大盾＋N²爆雷投擲！！", 3.4)
            return

        if self.active_unit == "eva08" and not forced:
            # EVA-08 OVERLAP SPIN BARRAGE: Twin Sakura-Pink Rotary Gatlings on BOTH hands + [F] 360° Spin Storm!
            self.eva08_barrage_mode = True
            self.berserk_used = True
            self.eva08_barrage_timer = 13.0
            self.awaken_anim_unit = "eva08"
            self.awaken_anim_dur = 1.10
            self.awaken_anim_timer = 1.10
            self._awaken_climax_done = False
            self.sync_ratio = 260.0
            self.rifle_ammo = self.rifle_max_ammo
            self.sound.switch_bgm("climax")
            self.sound.play("unit_switch", 0.1)
            self.sound.play_voice("vo_eva08_barrage", 1.5)
            self.cam_shake = 0.9
            fwd_b = vec3(math.sin(self.player_yaw), 0.0, math.cos(self.player_yaw))
            side_b = vec3(-fwd_b[2], 0.0, fwd_b[0])
            self.cam_pos = self.player_pos + fwd_b * 11.0 + side_b * 5.4 + vec3(0.0, 6.2, 0.0)
            self.trigger_radio("真希波・マリ", "mari", "8号機・両腕ガトリング全開にゃ〜！左クリックで暴風連射、[F] で360度旋回弾幕をぶっ放すよ！", 4.2)
            self.set_status_banner("WILLE OVERLAP // 8号機 両腕ガトリング全弾発射モード！！", 3.4)
            return

        # EVA-01 400% PSEUDO-EVOLUTION (拟神化觉醒: Full 1.55s Cinema Transformation Cutscene + Golden Halo + Light Arm!)
        self.berserk_active = True
        self.berserk_used = True
        self.berserk_timer = self.diff["berserk_dur"] + (4.0 if "s2_resonator" in self.hangar_mods else 0.0)
        self.awaken_anim_unit = "eva01"
        self.awaken_anim_dur = 1.55
        self.awaken_anim_timer = 1.55
        self._awaken_climax_done = False
        self.afterimages.clear()
        self.sync_ratio = 400.0
        self.player_hp = min(self.player_max_hp, self.player_hp + 38.0)
        self.at_energy = 100.0
        self.buffs.berserk_triggered_ever = True
        if self.archive:
            self.archive.record_stat("berserk_activations", 1)
        self.cam_shake = 1.4
        self.sound.switch_bgm("climax")
        self.sound.play("berserk_roar", 0.5)
        self.sound.play_voice("vo_berserk_400", 1.5)
        fwd_g = vec3(math.sin(self.player_yaw), 0.0, math.cos(self.player_yaw))
        side_g = vec3(-fwd_g[2], 0.0, fwd_g[0])
        self.cam_pos = self.player_pos + fwd_g * 11.2 + side_g * 5.0 + vec3(0.0, 5.4, 0.0)
        self.set_status_banner("WARNING: 初号機 擬似シン化覚醒 // シンクロ率 400%（光輪＋光の左腕＋眼光線）!!", 3.8)
        self.cross_explosions.append(
            CrossExplosion(
                pos=self.player_pos - fwd_g * 9.5,
                scale=18.0,
                color=(1.0, 0.14, 0.22, 0.36),
                life=0.75,
                max_life=0.75,
            )
        )

    def _fire_rifle(self) -> None:
        if self.rifle_cd > 0.0 or self.reload_timer > 0.0:
            return
        if self.rifle_ammo <= 0:
            self.trigger_reload()
            return
        self.weapon_mode = "rifle"
        is_08_barrage = self.eva08_barrage_mode and self.active_unit == "eva08"
        cd_u = 0.36 if is_08_barrage else (0.72 if self.active_unit == "eva08" else 1.0)
        self.rifle_cd = RIFLE_COOLDOWN * cd_u * (0.65 if self.berserk_active else 1.0)
        if not (self.berserk_active or is_08_barrage):
            self.rifle_ammo -= 1
        self.sound.play("rifle", 0.05)

        muzzle = self.player_chest_pos + vec3(math.sin(self.player_yaw), 0.1, math.cos(self.player_yaw)) * 4.0
        if self.lock_on:
            aim_dir = normalize(self.angel_core_pos - muzzle)
            aim_dir = normalize(aim_dir + vec3(random.uniform(-0.025, 0.025), random.uniform(-0.025, 0.025), random.uniform(-0.025, 0.025)))
        else:
            aim_dir = normalize(vec3(
                -math.sin(self.cam_yaw) * math.cos(self.cam_pitch),
                -math.sin(self.cam_pitch),
                -math.cos(self.cam_yaw) * math.cos(self.cam_pitch),
            ))
        self.player_yaw = math.atan2(aim_dir[0], aim_dir[2])

        hg_mult = 1.25 if self.on_high_ground else 1.0
        dmg = RIFLE_DAMAGE * hg_mult * self.buffs.rifle_multiplier * self.unit_spec["rifle_mult"] * (1.22 if "ap_mag" in self.hangar_mods else 1.0) * (1.7 if self.berserk_active else 1.0)
        col = (1.0, 0.25, 0.35, 0.98) if self.berserk_active else ((1.0, 0.45, 0.84, 0.98) if self.active_unit == "eva08" else (1.0, 0.85, 0.30, 0.98))
        if is_08_barrage:
            # Dual synchronized sakura-pink Gatling streams from BOTH arms!
            side_v = vec3(-math.cos(self.player_yaw), 0.0, math.sin(self.player_yaw))
            for sgn in (-1.0, 1.0):
                m_side = muzzle + side_v * (sgn * 1.9)
                self.projectiles.append(Projectile(pos=m_side, vel=aim_dir * 180.0, from_player=True, damage=dmg * 0.72, radius=1.15, color=col, life=1.5))
                self.beams.append(BeamFX(start=m_side, end=m_side + aim_dir * 7.5, radius=0.44, color=col, life=0.06, max_life=0.06))
        else:
            self.projectiles.append(Projectile(pos=muzzle, vel=aim_dir * 165.0, from_player=True, damage=dmg, radius=1.1, color=col, life=1.6))
            self.beams.append(BeamFX(start=muzzle, end=muzzle + aim_dir * 6.0, radius=0.42, color=col, life=0.06, max_life=0.06))
            if self.berserk_active and self.active_unit == "eva01":
                # God-Mode EVA-01 firing pulses twin crimson Angel-Eye streaks!
                eye_o = self.player_pos + vec3(0.0, 10.6, 0.0)
                self.beams.append(BeamFX(start=eye_o, end=eye_o + aim_dir * 28.0, radius=0.55, color=(1.0, 0.16, 0.22, 0.92), life=0.09, max_life=0.09))

    def _damage_angel(self, hp_dmg: float, at_shred: float, hit_pos: np.ndarray, is_melee: bool = False) -> None:
        if self.angel_hp <= 0.0:
            return
        self.angel_at_regen_delay = 2.0 if self.difficulty != "normal" else 2.8
        if self.angel_at > 0.0:
            self.angel_at = max(0.0, self.angel_at - at_shred)
            self.angel_at_impact = 1.0
            leak = hp_dmg * (0.35 if (is_melee or self.berserk_active) else 0.08)
            self.angel_hp = max(0.0, self.angel_hp - leak)
            if self.angel_at <= 0.0:
                self.sound.play("at_break", 0.2)
                self.set_status_banner("使徒の A.T. FIELD 中和完了！今だ、コアに集中攻撃を！！", 2.4)
                self._spawn_sparks(hit_pos, 32, (1.0, 0.62, 0.12, 1.0), speed=34.0)
            else:
                self.sound.play("at_block", 0.14)
        else:
            self.angel_hp = max(0.0, self.angel_hp - hp_dmg)
            self.angel_hurt_flash = 1.0
            self._spawn_sparks(hit_pos, 18 if is_melee else 8, (1.0, 0.18, 0.24, 1.0), speed=24.0)

        if self.episode_num == 4 and not self.pylon_destroyed and self.angel_hp <= self.angel_max_hp * 0.68:
            self._sever_umbilical("第10の使徒がジオフロント電源塔を破壊！内部電源へ切替！")
            self.pylon_destroyed = True
            self.cross_explosions.append(
                CrossExplosion(self.pylon_pos.copy(), 38.0, (1.0, 0.35, 0.15, 0.95), 1.4, 1.4)
            )

        if self.angel_hp <= self.angel_max_hp * 0.55 and not self.angel_phase2:
            self.angel_phase2 = True
            refill = self.angel_max_at * self.diff["phase2_at_refill"]
            self.angel_at = max(self.angel_at, refill)
            self.angel_at_impact = 1.0
            self.set_status_banner(f"警告：{self.spec.name_cn} S²機関過負荷！A.T.フィールド再生＆攻撃激化！", 3.0)
            self.sound.play("nerv_alarm", 0.5)
            self.cross_explosions.append(
                CrossExplosion(vec3(self.angel_pos[0], 0.0, self.angel_pos[2]), 34.0, (1.0, 0.16, 0.26, 0.90), 1.1, 1.1)
            )
            if float(np.linalg.norm(self.player_pos - self.angel_pos)) < 22.0:
                push = normalize(self.player_pos - self.angel_pos + vec3(0.01, 0.0, 0.01))
                self.player_vel[0] += push[0] * 48.0
                self.player_vel[2] += push[2] * 48.0
                self._damage_player(16.0 * self.diff["dmg_mult"], self.player_chest_pos, can_sever=False)

        if self.angel_hp <= 0.0 and not self.victory:
            if self.sub_boss and self.sub_boss["alive"]:
                self.set_status_banner("主使徒の沈黙を確認！残存する副使徒を殲滅せよ！", 2.8)
            else:
                self._trigger_victory()

    def _trigger_victory(self) -> None:
        self.victory = True
        self.victory_timer = 6.2
        self.victory_elapsed = 0.0
        self.clear_time = self.elapsed
        self.sniper_mode = False
        self.sound.stop("beam_charge", 100)
        self.sound.stop("lunge_charge", 100)
        if self.archive:
            if str(self.episode_num) in self.archive.archive.get("angels_defeated", {}):
                self.archive.record_angel_victory(self.episode_num, self.clear_time, self.difficulty)
            cg_map = {
                1: "cg_finisher_eva01",
                2: "cg_finisher_yashima",
                3: "cg_finisher_bardiel_clash",
                4: "cg_finisher_geofront",
                5: "cg_finisher_geofront",
                6: "cg_finisher_fourth_impact",
                7: "cg_finisher_neon_genesis",
                19: "cg_finisher_eva01",
            }
            self.archive.unlock_cg(cg_map.get(self.episode_num, "cg_finisher_eva01"))
            if self.berserk_used and self.active_unit == "eva01":
                self.archive.unlock_cg("cg_finisher_eva01_god")
            if self.active_unit == "eva08":
                self.archive.unlock_cg("cg_finisher_eva08_wunder")
        self.angel_ai_state = "dead"
        self.cam_shake = 2.0
        self.sound.play("cross_explosion", 0.1)
        # Signature massive Evangelion Cross-Shaped Light Pillar Explosion!
        base = vec3(self.angel_pos[0], 0.0, self.angel_pos[2])
        self.cross_explosions.append(
            CrossExplosion(pos=base, scale=95.0, color=(1.0, 0.24, 0.18, 0.98), life=3.6, max_life=3.6)
        )
        self.cross_explosions.append(
            CrossExplosion(pos=base + vec3(0.0, 1.0, 0.0), scale=58.0, color=(1.0, 0.85, 0.65, 0.98), life=2.6, max_life=2.6)
        )
        self._spawn_sparks(self.angel_core_pos, 65, (1.0, 0.28, 0.18, 1.0), speed=55.0)
        self.set_status_banner(f"TARGET SILENCED // {self.spec.name_cn} 殲滅確認！", 3.6)

    def _sever_umbilical(self, msg: str) -> None:
        if not self.umbilical_attached:
            return
        self.umbilical_attached = False
        self.sound.play("umbilical_sever", 0.3)
        self._spawn_sparks(self.player_chest_pos, 26, (1.0, 0.55, 0.10, 1.0), speed=26.0)
        self.set_status_banner(msg, 2.8)

    def _damage_player(self, dmg: float, hit_pos: np.ndarray, can_sever: bool = False) -> str:
        if self.victory or self.defeat or self.invuln_timer > 0.0 or self.dash_timer > 0.0:
            return "immune"
        if self.tag_shield_timer > 0.0:
            self.at_impact_flash = 1.0
            self.sound.play("at_block", 0.12)
            self._spawn_sparks(hit_pos, 20, (0.35, 0.85, 1.0, 1.0), speed=26.0)
            self._add_style_hit(60.0, "tag_guard", hits=1)
            return "blocked"
        if self.at_active and self.at_energy > 6.0:
            self.at_impact_flash = 1.0
            is_perfect = self.at_hold_time <= 0.44
            if is_perfect:
                # SUPERCHARGED PERFECT A.T. PARRY: Generous 0.44s window + Heavy Hitstop + 1.15s Slow-Mo + Parry Shockwave!
                self.at_energy = min(self.at_max_energy, self.at_energy + 25.0)
                self.sound.play("parry_boom", 0.08)
                self.sound.play("slowmo_in", 0.18)
                self._spawn_sparks(hit_pos, 38, (1.0, 0.90, 0.34, 1.0), speed=38.0)
                self.shock_rings.append(ShockRing(vec3(self.player_pos[0], 0.4, self.player_pos[2]), 2.5, 34.0, 62.0, 1.5, 0.0, (1.0, 0.86, 0.28, 0.95), hit_done=True))
                self.cam_shake = max(self.cam_shake, 0.52)
                self.trigger_hitstop(0.085)
                self.slowmo_timer = 1.15
                self.slowmo_kind = "parry"
                self.parry_flash_timer = 0.55
                self.parry_flash_pos = hit_pos.copy()
                self.sync_ratio = min(130.0 if not self.berserk_active else 400.0, self.sync_ratio + 15.0)
                self._add_style_hit(230.0, "perfect_guard", hits=2)
                self.set_status_banner("PERFECT A.T. PARRY!! 完全パリィ・スロー反撃展開！(A.T. +25 / シンクロ +15%)", 1.8)
                if self.archive:
                    self.archive.record_stat("perfect_guards", 1)
                return "parried"
            drain = dmg * 0.90 / self.buffs.at_field_multiplier
            if self.at_energy >= drain:
                self.at_energy = max(0.0, self.at_energy - drain)
                self.sound.play("at_block", 0.10)
                self._spawn_sparks(hit_pos, 20, (1.0, 0.72, 0.18, 1.0), speed=26.0)
                self.cam_shake = max(self.cam_shake, 0.38)
                self.sync_ratio = min(130.0 if not self.berserk_active else 400.0, self.sync_ratio + 4.0)
                self.set_status_banner("A.T.フィールド防御成功！", 0.9)
                return "blocked"
            bleed = (drain - self.at_energy) * 0.65
            self.at_energy = 0.0
            self.at_active = False
            self.sound.play("at_break", 0.2)
            self.set_status_banner("警告：エヴァの A.T. FIELD が突破された！！", 1.8)
            dmg = bleed

        actual = dmg * self.unit_spec["dmg_taken_mult"] * (0.14 if (self.aegis_mode and self.active_unit == "eva00") else (0.55 if self.berserk_active else 1.0))
        self.player_hp = max(0.0, self.player_hp - actual)
        self.style_score = max(0.0, self.style_score * 0.62)
        self.hurt_flash = 1.0
        self.invuln_timer = 0.45 if self.difficulty in ("easy", "normal") else 0.38
        self.cam_shake = max(self.cam_shake, 0.90)
        self.sound.play("hit", 0.1)
        self._spawn_sparks(self.player_chest_pos, 20, (0.35, 0.95, 0.45, 1.0), speed=25.0)
        self.sync_ratio = min(130.0 if not self.berserk_active else 400.0, self.sync_ratio + 5.5)

        if can_sever and self.umbilical_attached:
            self._sever_umbilical("警告：アンビリカルケーブル断線！内部電源カウントダウン開始！")

        if self.player_hp <= 0.0:
            if not self.berserk_used and self.sync_ratio >= 85.0:
                self.player_hp = 28.0
                self.trigger_berserk(forced=True)
            else:
                self.defeat = True
                self.defeat_reason = "エヴァ大破、パイロットの生命反応途絶"
                self.defeat_timer = 3.2
                self.sound.play("cross_explosion", 0.1)
        return "hit"

    def _spawn_sparks(self, origin: np.ndarray, count: int, color, speed: float = 20.0, size_scale: float = 1.0) -> None:
        for _ in range(count):
            d = normalize(vec3(random.uniform(-1, 1), random.uniform(-0.3, 1.2), random.uniform(-1, 1)))
            spd = speed * random.uniform(0.35, 1.15)
            life = random.uniform(0.28, 0.72)
            self.particles.append(
                Particle(
                    pos=origin.copy(),
                    vel=d * spd,
                    size=random.uniform(0.35, 1.05) * size_scale,
                    color=color,
                    life=life,
                    max_life=life,
                )
            )

    def _ray_hits_building(self, p0: np.ndarray, p1: np.ndarray) -> tuple[bool, np.ndarray, Building | None]:
        """Check segment intersection with Tokyo-3 skyscrapers so buildings act as real 3D cover."""
        seg = p1 - p0
        length = float(np.linalg.norm(seg))
        if length < 1e-4:
            return False, p1, None
        steps = max(4, int(length / 2.2))
        for i in range(1, steps + 1):
            t = i / steps
            pt = p0 + seg * t
            for b in self.buildings:
                if b.destroyed or pt[1] > b.h:
                    continue
                if abs(pt[0] - b.x) <= b.w * 0.55 and abs(pt[2] - b.z) <= b.d * 0.55:
                    return True, pt, b
        return False, p1, None

    def _damage_building(self, b: Building, dmg: float, hit_pos: np.ndarray) -> None:
        b.hp -= dmg
        self._spawn_sparks(hit_pos, 18, (1.0, 0.55, 0.20, 1.0), speed=26.0)
        if b.hp <= 0.0 and not b.destroyed:
            b.destroyed = True
            b.h = max(12.0, b.max_h * 0.52)
            self.sound.play("building_collapse", 0.35)
            self.cross_explosions.append(
                CrossExplosion(vec3(b.x, 0.0, b.z), 22.0, (1.0, 0.45, 0.18, 0.88), 0.75, 0.75)
            )

    def update(self, dt: float, keys, mouse_buttons, action_input=None) -> None:
        dt = min(dt, 0.05)
        # Crisp Fighting-Game Impact Hitstop (pauses 3-5 frames on heavy hits / parries / Longinus for weight!)
        if self.hitstop_timer > 0.0:
            self.hitstop_timer = max(0.0, self.hitstop_timer - dt)
            self._update_camera(dt)
            return
        self.elapsed += dt
        if self.alert_timer > 0.0:
            self.alert_timer = max(0.0, self.alert_timer - dt)
        if self.status_banner_timer > 0.0:
            self.status_banner_timer = max(0.0, self.status_banner_timer - dt)
        if self.radio_timer > 0.0:
            self.radio_timer = max(0.0, self.radio_timer - dt)

        self.cam_shake = max(0.0, self.cam_shake - dt * 2.4)
        self.hurt_flash = max(0.0, self.hurt_flash - dt * 2.6)
        self.invuln_timer = max(0.0, self.invuln_timer - dt)
        self.at_impact_flash = max(0.0, self.at_impact_flash - dt * 3.0)
        self.angel_at_impact = max(0.0, self.angel_at_impact - dt * 3.0)
        self.angel_hurt_flash = max(0.0, self.angel_hurt_flash - dt * 4.5)
        self.rifle_cd = max(0.0, self.rifle_cd - dt)
        self.knife_cd = max(0.0, self.knife_cd - dt)
        self.knife_swing_timer = max(0.0, self.knife_swing_timer - dt)
        self.dash_cooldown = max(0.0, self.dash_cooldown - dt)
        self.longinus_cd = max(0.0, self.longinus_cd - dt)
        self.spear_throw_timer = max(0.0, self.spear_throw_timer - dt)
        self.positron_cd = max(0.0, self.positron_cd - dt)
        self.unit_switch_cd = max(0.0, self.unit_switch_cd - dt)
        self.tag_shield_timer = max(0.0, self.tag_shield_timer - dt)
        self.attack_flash_timer = max(0.0, self.attack_flash_timer - dt)
        self.parry_flash_timer = max(0.0, self.parry_flash_timer - dt)
        self.tomori_flash_alpha = max(0.0, self.tomori_flash_alpha - dt * 1.15)
        if self.tomori_music_active and not self.victory and not self.defeat and self.sound.enabled:
            try:
                if not pygame.mixer.music.get_busy():
                    self.sound.play_rhythm_track("bgm_tomori_dance.mp3")
            except Exception:
                pass
        if self.slowmo_timer > 0.0:
            self.slowmo_timer = max(0.0, self.slowmo_timer - dt)
            if self.slowmo_timer <= 0.0:
                self.slowmo_kind = ""
        if self.combo_timer > 0.0:
            self.combo_timer = max(0.0, self.combo_timer - dt)
            if self.combo_timer <= 0.0:
                self.combo_count = 0
        self.style_score = max(0.0, self.style_score - dt * (42.0 if self.combo_timer <= 0.0 else 12.0))
        target_zoom = 1.0 if self.sniper_mode else 0.0
        self.sniper_zoom += (target_zoom - self.sniper_zoom) * min(1.0, dt * 10.0)

        if self.reload_timer > 0.0:
            self.reload_timer -= dt
            if self.reload_timer <= 0.0:
                self.rifle_ammo = self.rifle_max_ammo

        # Smooth Berserk / Beast sky/rim tint blend
        target_berserk = 1.0 if (self.berserk_active or self.beast_mode) else 0.0
        self.berserk_blend += (target_berserk - self.berserk_blend) * min(1.0, dt * 4.0)

        if self.awaken_anim_timer > 0.0:
            # UNIFIED 4-UNIT CINEMA AWAKENING TRANSFORMATION CUTSCENE (EVA-01 400% God / EVA-02 Beast / EVA-00 Aegis / EVA-08 Twin-Gatling!)
            self.awaken_anim_timer = max(0.0, self.awaken_anim_timer - dt)
            prog = 1.0 - (self.awaken_anim_timer / max(self.awaken_anim_dur, 0.01))
            au = self.awaken_anim_unit
            if au == "eva01":
                a_pose, a_param = "eva01_awaken", prog
                if prog >= 0.48 and not self._awaken_climax_done:
                    self._awaken_climax_done = True
                    self.cam_shake = 1.15
                    self.sound.play("cross_explosion", 0.08)
                    eye_o = self.player_pos + vec3(0.0, 10.6, 0.0)
                    fwd_e = normalize(vec3(math.sin(self.player_yaw), 0.42, math.cos(self.player_yaw)))
                    self.beams.append(BeamFX(eye_o, eye_o + fwd_e * 38.0, 0.68, (1.0, 0.16, 0.24, 0.86), 0.55, 0.55))
                    self.beams.append(BeamFX(eye_o, eye_o + fwd_e * 38.0, 0.28, (1.0, 0.94, 0.72, 0.95), 0.45, 0.45))
                    self._spawn_sparks(self.player_chest_pos, 18, (1.0, 0.84, 0.28, 0.92), speed=36.0, size_scale=0.18)
                    self.cross_explosions.append(CrossExplosion(self.player_pos - vec3(math.sin(self.player_yaw), 0.0, math.cos(self.player_yaw)) * 11.5, 22.0, (1.0, 0.18, 0.24, 0.34), 0.95, 0.95))
            elif au == "eva02":
                a_pose, a_param = "eva02_beast", min(0.65, prog * 0.85) if prog > 0.45 else 0.0
            elif au == "eva00":
                a_pose, a_param = "eva00_aegis", max(0.02, prog)
            else:
                a_pose, a_param = "eva08_gun_kata", prog
            self.eva_anim.update(
                dt=dt, elapsed=self.elapsed, horiz_speed=0.0, stride_phase=0.0, on_ground=True,
                dash_timer=0.0, at_active=False, knife_swing_timer=0.0, weapon_mode="knife",
                rifle_recoil=0.0, berserk=True, special_pose=a_pose, special_param=a_param,
            )
            if au == "eva00" and prog >= 0.62 and not self._awaken_climax_done:
                self._awaken_climax_done = True
                root_0 = mat4_trs((self.player_pos[0], self.player_pos[1], self.player_pos[2]), (0.0, self.player_yaw, 0.0))
                rh_w = (root_0 @ self.eva_anim.get_bone_world_matrix("RightHand"))[:3, 3]
                fwd_0 = vec3(math.sin(self.player_yaw), 0.0, math.cos(self.player_yaw))
                orig_n2 = vec3(float(rh_w[0]), float(rh_w[1]), float(rh_w[2])) + fwd_0 * 2.2
                aim_n2 = normalize(self.angel_core_pos - orig_n2)
                self.n2_bombs.append(N2BombProjectile(pos=orig_n2, vel=aim_n2 * 96.0 + vec3(0.0, 10.0, 0.0)))
                self.sound.play("dash", 0.05)
                self._spawn_sparks(orig_n2, 12, (1.0, 0.62, 0.16, 0.94), speed=26.0, size_scale=0.35)
            # Keep thrown N2 Depth Charge rocketing forward during remaining cutscene frames (never frozen in air!)
            if self.n2_bombs:
                alive_n2_c: list[N2BombProjectile] = []
                for nb in self.n2_bombs:
                    nb.life -= dt
                    if nb.life <= 0.0:
                        continue
                    nb.vel[1] -= 24.0 * dt
                    nb.pos = nb.pos + nb.vel * dt
                    if nb.pos[1] <= 0.8 or float(np.linalg.norm(nb.pos - self.angel_core_pos)) <= self.spec.at_radius + 4.0:
                        self._detonate_n2_blast(nb.pos, "零号機 N²爆雷直撃！！使徒のA.T.フィールドを大幅粉砕！")
                        continue
                    alive_n2_c.append(nb)
                self.n2_bombs = alive_n2_c
            self._update_vfx(dt * 0.30)
            self._update_camera(dt)
            return

        if self.qte_active:
            # Stage-1 Dramatic Close-Up: Authentic Horizontal Barehanded A.T. Field Rip (`exec_tear_at`)!
            self.qte_timer -= dt
            self.qte_progress = max(0.0, self.qte_progress - dt * 0.12)
            self.eva_anim.update(
                dt=dt, elapsed=self.elapsed, horiz_speed=0.0, stride_phase=0.0, on_ground=(self.player_pos[1] <= 0.1),
                dash_timer=0.0, at_active=False, knife_swing_timer=0.0, weapon_mode="knife",
                rifle_recoil=0.0, berserk=True,
                special_pose="exec_tear_at",
                special_param=self.qte_progress,
            )
            self._update_vfx(dt * 0.45)
            self._update_camera(dt)
            if self.qte_timer <= 0.0:
                self.qte_active = False
                self.player_pos[1] = 0.0
                self.set_status_banner("A.T.フィールドの反発！処刑中断、体勢を立て直せ！", 1.8)
            return

        if self.qte_finisher_timer > 0.0:
            # Stage-2 Slow-Motion Cinema Close-Up: Authentic Horizontal Core Impale (`exec_core_stab`) / Beast X-Rend (`exec_beast_maul`)!
            self.qte_finisher_timer = max(0.0, self.qte_finisher_timer - dt)
            prog = 1.0 - (self.qte_finisher_timer / max(self.qte_finisher_duration, 0.01))
            fwd = vec3(math.sin(self.player_yaw), 0.0, math.cos(self.player_yaw))
            rush = min(1.0, prog / 0.34)
            is_beast_q = self.beast_mode and self.active_unit == "eva02"
            # Lunge in full 3D right onto the Angel's outer surface (never clips inside huge Ramiel / Zeruel!)
            surface_d = max(5.4, self.spec.at_radius * 0.90)
            target_p = self.angel_core_pos - fwd * surface_d - vec3(0.0, 5.4 if is_beast_q else 6.6, 0.0)
            target_p[1] = max(0.0, target_p[1])
            self.player_pos = self.qte_start_pos * (1.0 - rush) + target_p * rush
            self.weapon_mode = "knife"
            # Keep glowing Prog-Knife / Beast X-Claw slash arcs blazing cleanly across the core during impact!
            self.knife_swing_timer = 0.24 if (0.28 <= prog <= 0.74) else 0.0
            pose = "exec_beast_maul" if is_beast_q else "exec_core_stab"
            self.eva_anim.update(
                dt=dt, elapsed=self.elapsed, horiz_speed=24.0, stride_phase=self.elapsed * 10.0, on_ground=False,
                dash_timer=0.0, at_active=False, knife_swing_timer=self.knife_swing_timer, weapon_mode="knife",
                rifle_recoil=0.0, berserk=True, special_pose=pose, special_param=prog,
            )
            if prog >= 0.34 and not self.qte_finisher_hit_done:
                self.qte_finisher_hit_done = True
                self.angel_hurt_flash = 1.0
                self.cam_shake = 1.35
                self.sound.play("knife_hit", 0.05)
                self.sound.play("cross_explosion", 0.05)
                self.sound.play_voice("vo_qte_finish", 1.5)
                self._add_style_hit(480.0, "qte_finisher", hits=5)
                if is_beast_q:
                    self.player_hp = min(self.player_max_hp, self.player_hp + 25.0)
                self._spawn_sparks(self.angel_core_pos, 16, (0.24, 1.0, 0.44, 0.94) if is_beast_q else (1.0, 0.22, 0.26, 0.92), speed=44.0, size_scale=0.28)
                self._spawn_sparks(self.angel_core_pos, 10, (1.0, 0.82, 0.24, 0.90), speed=34.0, size_scale=0.26)
                self.cross_explosions.append(
                    CrossExplosion(vec3(self.angel_pos[0], max(0.0, self.angel_pos[1] - 4.0), self.angel_pos[2]) + fwd * 3.0, 32.0, (0.24, 1.0, 0.42, 0.72) if is_beast_q else (1.0, 0.16, 0.22, 0.72), 1.5, 1.5)
                )
            self._update_vfx(dt * 0.28)
            self._update_camera(dt)
            if self.qte_finisher_timer <= 0.0:
                self.player_pos[1] = 0.0
                self.knife_swing_timer = 0.0
                self.set_status_banner("CODE: 777 獣化引き裂き貫通！！HP +25 吸収！" if is_beast_q else "A.T. FIELD 完全粉砕！！コア貫通フィニッシュ！！", 2.8)
                self._damage_angel(self.qte_pending_dmg, 9999.0, self.angel_core_pos, is_melee=True)
            return

        if self.victory:
            self.victory_timer -= dt
            self.victory_elapsed += dt
            self._update_vfx(dt)
            self._update_camera(dt)
            if self.victory_timer <= 0.0:
                self.finished = True
            return

        if self.defeat:
            self.defeat_timer -= dt
            self._update_vfx(dt)
            self._update_camera(dt)
            if self.defeat_timer <= 0.0:
                self.finished = True
            return

        # --- Update Player Input & Movement ---
        self._update_player(dt, keys, mouse_buttons, action_input)

        # --- Update 78-Bone EVA GPU Skeletal Animation (Beast / EVA-08 Dual-Gatling Gun-Kata / EVA-00 ESV Shield!) ---
        horiz_spd = math.hypot(self.player_vel[0], self.player_vel[2])
        recoil = max(0.0, min(1.0, self.rifle_cd / max(RIFLE_COOLDOWN, 1e-4)))
        is_beast_rig = self.beast_mode and self.active_unit == "eva02"
        is_08_rig = self.eva08_barrage_mode and self.active_unit == "eva08"
        is_00_rig = (self.aegis_mode or self.at_active) and self.active_unit == "eva00"
        self.eva08_spin_timer = max(0.0, self.eva08_spin_timer - dt)
        sp_pose = "eva02_beast" if is_beast_rig else ("eva08_gun_kata" if is_08_rig else ("eva00_aegis" if is_00_rig else ""))
        sp_param = (
            (1.0 - self.knife_swing_timer / 0.28) if (is_beast_rig and self.knife_swing_timer > 0.0)
            else ((1.0 - self.eva08_spin_timer / 0.55) if (is_08_rig and self.eva08_spin_timer > 0.0) else 0.0)
        )
        self.eva_anim.update(
            dt=dt,
            elapsed=self.elapsed,
            horiz_speed=horiz_spd,
            stride_phase=self.stride_phase,
            on_ground=self.on_ground,
            dash_timer=self.dash_timer,
            at_active=self.at_active,
            knife_swing_timer=self.knife_swing_timer,
            weapon_mode=self.weapon_mode,
            rifle_recoil=recoil,
            berserk=self.berserk_active or is_beast_rig,
            spear_throw_timer=self.spear_throw_timer,
            sniper_mode=self.sniper_mode,
            special_pose=sp_pose,
            special_param=sp_param,
        )

        # --- Spawn 3D Skinned Afterimage Trails ONLY while Dashing or high-speed sprinting (NEVER stacked on a standing EVA!) ---
        want_trail = (self.dash_timer > 0.0) or ((is_beast_rig or self.berserk_active or is_08_rig) and horiz_spd > 15.0)
        if want_trail:
            self._afterimage_accum += dt
            if self._afterimage_accum >= (0.040 if self.dash_timer > 0.0 else 0.075):
                last_dist = float(np.linalg.norm(self.player_pos - self.afterimages[-1].pos)) if self.afterimages else 999.0
                if last_dist >= 2.2:
                    self._afterimage_accum = 0.0
                    g_col = (0.24, 1.0, 0.44) if is_beast_rig else ((1.0, 0.42, 0.82) if is_08_rig else ((1.0, 0.22, 0.28) if self.berserk_active else (0.58, 0.36, 1.0)))
                    self.afterimages.append(AfterimageGhost(self.player_pos.copy(), self.player_yaw, self.eva_anim.skin_mats.copy(), g_col, 0.26, 0.26))
                    if len(self.afterimages) > 4:
                        self.afterimages.pop(0)
        self.afterimages = [g for g in self.afterimages if (setattr(g, "life", g.life - dt) or True) and g.life > 0.0]

        # --- 3D Armor Battle Damage Electrical Sparks & Smoke when HP <= 38%! ---
        if self.player_hp <= self.player_max_hp * 0.38:
            self._damage_spark_accum += dt
            if self._damage_spark_accum >= 0.22:
                self._damage_spark_accum = 0.0
                sp_o = self.player_chest_pos + vec3(random.uniform(-1.8, 1.8), random.uniform(-1.0, 1.8), random.uniform(-1.0, 1.0))
                self._spawn_sparks(sp_o, 4, (0.35, 0.85, 1.0, 0.92), speed=16.0, size_scale=0.45)

        # --- Update Per-Unit Awakening Timers (Beast / Aegis N2 / EVA-08 Barrage / EVA-01 400% God!) ---
        if self.aegis_mode:
            self.aegis_timer -= dt
            if self.aegis_timer <= 0.0 or self.active_unit != "eva00":
                self.aegis_mode = False
                self.sync_ratio = 82.0
                self.set_status_banner("零号機 ESV電磁盾オーバーロード終了", 1.8)
        if self.eva08_barrage_mode:
            self.eva08_barrage_timer -= dt
            if self.eva08_barrage_timer <= 0.0 or self.active_unit != "eva08":
                self.eva08_barrage_mode = False
                self.sync_ratio = 82.0
                self.set_status_banner("8号機 双銃オーバーラップ終了", 1.8)

        # --- Update Battery, Berserk & EVA-02 THE BEAST Timer ---
        if self.beast_mode:
            self.beast_timer -= dt
            # High-risk continuous bleed (clamped at 2 HP so pure bleed leaves you hanging on a thread!)
            self.player_hp = max(2.0, self.player_hp - 4.2 * dt)
            if self.beast_timer <= 0.0 or self.active_unit != "eva02":
                self.beast_mode = False
                self.sync_ratio = 82.0
                self.set_status_banner("2号機 獣化モード終了、拘束具緊急再構築", 2.0)
        elif self.berserk_active:
            self.berserk_timer -= dt
            if self.berserk_timer <= 0.0:
                self.berserk_active = False
                self.sync_ratio = 82.0
                self.set_status_banner("暴走状態鎮静化、パイロット制御へ復帰", 2.2)
        else:
            dist_pylon = float(np.linalg.norm(self.player_pos - self.pylon_pos))
            if self.unlimited_battery:
                self.battery = self.max_battery
            elif self.umbilical_attached:
                if dist_pylon > UMBILICAL_MAX_RANGE + 6.0:
                    self._sever_umbilical("アンビリカルケーブル限界距離超過！内部電源へ切替！")
                else:
                    self.battery = min(self.max_battery, self.battery + dt * 12.0)
            else:
                # Reconnect automatically if walking right next to intact pylon
                if not self.pylon_destroyed and dist_pylon < 10.5:
                    self.umbilical_attached = True
                    self.sound.play("vn_choice", 0.4)
                    self.set_status_banner("アンビリカルケーブル再接続完了！外部電源供給復帰！", 2.2)
                else:
                    self.battery = max(0.0, self.battery - dt)
                    if self.battery < 20.0:
                        if not self._low_bat_voiced:
                            self._low_bat_voiced = True
                            self.sound.play_voice("vo_low_battery", 4.0)
                        self._battery_beep_accum += dt
                        if self._battery_beep_accum >= (0.45 if self.battery < 10.0 else 0.9):
                            self._battery_beep_accum = 0.0
                            self.sound.play("battery_beep", 0.2)
                    if self.battery <= 0.0:
                        if not self.berserk_used:
                            self.trigger_berserk(forced=True)
                        else:
                            self.defeat = True
                            self.defeat_reason = "内部電源完全枯渇、エヴァ活動停止"
                            self.defeat_timer = 3.2

        # --- Bullet-Time World Scaling (enemies/projectiles slow to 22% during Perfect Dodge/Parry while EVA stays 100%!) ---
        dt_world = dt * 0.22 if self.slowmo_timer > 0.0 else dt

        # --- Update Angel AI & Attacks (plus optional Sandbox Sub-Boss!) ---
        if self.angel_hp > 0.0:
            self._update_angel(dt_world)
        if self.sub_boss and self.sub_boss["alive"]:
            self._update_sub_boss(dt_world)

        # --- Update Interactive 3D Battlefield Gimmicks (N2 Traps, Thrown N2 Bombs, Subterranean Power Well!) ---
        # 1) Subterranean Backup Power Well (step onto glowing emerald pad for +45s Battery & +28 HP!)
        if not self.power_well_used:
            dpw = math.hypot(self.player_pos[0] - self.power_well_pos[0], self.player_pos[2] - self.power_well_pos[2])
            if dpw < 5.6 and self.player_pos[1] < 2.0 and (self.battery < self.max_battery * 0.85 or self.player_hp < self.player_max_hp * 0.85):
                self.power_well_used = True
                self.battery = min(self.max_battery, self.battery + 45.0)
                self.player_hp = min(self.player_max_hp, self.player_hp + 28.0)
                self.sound.play("unit_switch", 0.1)
                self.cross_explosions.append(CrossExplosion(self.power_well_pos.copy(), 26.0, (0.20, 0.96, 0.72, 0.88), 0.9, 0.9))
                self.set_status_banner("地下予備電源シャフト起動！内部電源 +45s・応急修復 +28 HP！", 2.8)

        # 2) Proximity trigger on armed N2 Tactical Mines when Boss Angel walks within 13.5m!
        for tr in self.n2_traps:
            if tr.armed and self.angel_hp > 0.0:
                if math.hypot(self.angel_pos[0] - tr.pos[0], self.angel_pos[2] - tr.pos[2]) < 13.5:
                    self._detonate_n2_blast(tr.pos, "誘引成功！N²地雷起爆！！使徒が大硬直！")
                    tr.armed = False

        # 3) Thrown EVA-00 N2 Depth-Charge Bombs
        alive_n2: list[N2BombProjectile] = []
        for nb in self.n2_bombs:
            nb.life -= dt
            if nb.life <= 0.0:
                continue
            nb.vel[1] -= 24.0 * dt
            nb.pos = nb.pos + nb.vel * dt
            if nb.pos[1] <= 0.8 or float(np.linalg.norm(nb.pos - self.angel_core_pos)) <= self.spec.at_radius + 4.0:
                self._detonate_n2_blast(nb.pos, "零号機 N²爆雷直撃！！使徒のA.T.フィールドを大幅粉砕！")
                continue
            alive_n2.append(nb)
        self.n2_bombs = alive_n2

        # --- Update Projectiles & VFX ---
        self._update_projectiles(dt, dt_world)
        self._update_vfx(dt_world)

        # --- Update Camera ---
        self._update_camera(dt)

    def _update_player(self, dt: float, keys, mouse_buttons, action_input=None) -> None:
        import pygame

        # Camera-relative horizontal axes (in BOTH 2nd-person modes, W advances directly toward the Boss so piloting never flips!)
        if self.camera_mode in (2, 3) and not self.victory:
            to_a_xz = vec3(self.angel_pos[0] - self.player_pos[0], 0.0, self.angel_pos[2] - self.player_pos[2])
            if float(np.linalg.norm(to_a_xz)) > 0.5:
                fwd = normalize(to_a_xz)
                right = vec3(-fwd[2], 0.0, fwd[0])
            else:
                fwd = vec3(-math.sin(self.cam_yaw), 0.0, -math.cos(self.cam_yaw))
                right = vec3(math.cos(self.cam_yaw), 0.0, -math.sin(self.cam_yaw))
        else:
            fwd = vec3(-math.sin(self.cam_yaw), 0.0, -math.cos(self.cam_yaw))
            right = vec3(math.cos(self.cam_yaw), 0.0, -math.sin(self.cam_yaw))

        def held(action: str, keycode: int) -> bool:
            if action_input is not None:
                return action_input.is_action_held(action, keys)
            return bool(keys[keycode])

        move = vec3(0.0, 0.0, 0.0)
        if held("forward", pygame.K_w):
            move += fwd
        if held("backward", pygame.K_s):
            move -= fwd
        if held("right", pygame.K_d):
            move += right
        if held("left", pygame.K_a):
            move -= right

        moving = float(np.linalg.norm(move)) > 0.01
        if moving:
            move = normalize(move)

        # Dash (Shift) — EVA-02 has 35% faster dash cooldown + PERFECT DODGE BULLET-TIME SLOW-MO!
        if held("dash", pygame.K_LSHIFT) and self.dash_cooldown <= 0.0:
            self.sniper_mode = False
            self.positron_charge = 0.0
            self.dash_dir = move if moving else vec3(math.sin(self.player_yaw), 0.0, math.cos(self.player_yaw))
            self.dash_timer = 0.26
            self.dash_cooldown = max(0.36, (0.88 - self.buffs.asuka_bond * 0.05) * self.unit_spec["dash_cd_mult"]) * (0.65 if self.berserk_active else 1.0)
            self.sound.play("dash", 0.15)
            self._spawn_sparks(self.player_pos + vec3(0.0, 3.0, 0.0), 14, (0.28, 0.98, 0.42, 0.9), speed=20.0)
            # Detect imminent Angel attack / projectile / spear / shockwave -> trigger PERFECT DODGE BULLET-TIME!
            in_danger = self.attack_flash_timer > 0.0
            if not in_danger and self.angel_ai_state in ("lunge_dash", "sweep_beam", "bardiel_whip", "bardiel_leap"):
                if float(np.linalg.norm(self.angel_pos - self.player_pos)) < 46.0:
                    in_danger = True
            if not in_danger:
                for p in self.projectiles:
                    if not p.from_player and float(np.linalg.norm(p.pos - self.player_chest_pos)) < 21.0:
                        in_danger = True
                        break
            if not in_danger:
                for bs in self.boss_spears:
                    if float(np.linalg.norm(bs.pos - self.player_chest_pos)) < 22.0:
                        in_danger = True
                        break
            if not in_danger:
                for sr in self.shock_rings:
                    if not sr.hit_done and abs(math.hypot(self.player_pos[0] - sr.center[0], self.player_pos[2] - sr.center[2]) - sr.radius) < 9.5:
                        in_danger = True
                        break
            if not in_danger:
                for tg in self.telegraphs:
                    if tg.timer < 0.65 and math.hypot(self.player_pos[0] - tg.pos[0], self.player_pos[2] - tg.pos[2]) < tg.radius + 5.5:
                        in_danger = True
                        break
            if in_danger and self.slowmo_timer <= 0.25:
                self.slowmo_timer = 1.65
                self.slowmo_kind = "dodge"
                self.sound.play("slowmo_in", 0.15)
                self.sync_ratio = min(130.0 if not self.berserk_active else 400.0, self.sync_ratio + 15.0)
                self._add_style_hit(200.0, "perfect_dodge", hits=2)
                for k_g in range(3):
                    g_off = self.dash_dir * (-k_g * 1.4)
                    self.afterimages.append(AfterimageGhost(self.player_pos + g_off, self.player_yaw, self.eva_anim.skin_mats.copy(), (0.28, 0.90, 1.0), 0.55 - k_g * 0.08, 0.55))
                self.set_status_banner("PERFECT DODGE!! 極限回避・バレットタイム発動！(シンクロ +15%)", 1.8)

        # Jump (Space)
        if held("jump", pygame.K_SPACE) and self.on_ground:
            self.sniper_mode = False
            self.positron_charge = 0.0
            self.player_vel[1] = PLAYER_JUMP_VELOCITY * (1.16 if self.berserk_active else 1.0)
            self.on_ground = False
            self.sound.play("jump", 0.18)

        # A.T. Field Guard / Neutralize (Right Mouse or E) — EVA-00 excels at A.T. capacity & neutralization!
        want_at = bool(mouse_buttons[2] or held("at_field", pygame.K_e))
        self.neutralizing = False
        if want_at and self.at_energy > 4.0:
            self.sniper_mode = False
            self.positron_charge = 0.0
            if not self.at_active:
                self.sound.play("at_deploy", 0.35)
                self.at_hold_time = 0.0
            else:
                self.at_hold_time += dt
            self.at_active = True
            drain = AT_FIELD_DRAIN_PER_SEC / (self.buffs.at_field_multiplier * self.unit_spec["at_cap_mult"]) * (0.4 if self.berserk_active else 1.0)
            self.at_energy = max(0.0, self.at_energy - drain * dt)
            dist_angel = float(np.linalg.norm(self.angel_core_pos - self.player_chest_pos))
            if dist_angel <= AT_FIELD_NEUTRALIZE_RANGE + self.spec.at_radius and self.angel_at > 0.0:
                self.neutralizing = True
                shred = AT_FIELD_NEUTRALIZE_DPS * self.buffs.at_field_multiplier * self.unit_spec["at_neutralize_mult"] * (1.8 if self.berserk_active else 1.0)
                self.angel_at = max(0.0, self.angel_at - shred * dt)
                self.angel_at_impact = max(self.angel_at_impact, 0.55)
                self.angel_at_regen_delay = 2.0
                self.sync_ratio = min(130.0 if not self.berserk_active else 400.0, self.sync_ratio + 7.0 * dt)
                if self.angel_at <= 0.0:
                    self.sound.play("at_break", 0.2)
                    self.set_status_banner("A.T. FIELD 中和突破！今だ、コアへ攻撃を集中せよ！！", 2.4)
        else:
            self.at_active = False
            self.at_hold_time = 0.0
            self.at_energy = min(self.at_max_energy, self.at_energy + AT_FIELD_REGEN_PER_SEC * self.buffs.at_field_multiplier * self.unit_spec["at_cap_mult"] * dt)

        # Firing: Operation Yashima Positron Sniper Charge/Release OR Pallet Rifle!
        if self.sniper_mode:
            if mouse_buttons[0] and self.positron_cd <= 0.0:
                if not self.positron_charging:
                    self.positron_charging = True
                    self.sound.play("beam_charge", 0.35)
                rate = (1.0 / POSITRON_CHARGE_TIME) * self.unit_spec["positron_speed"] * (1.35 if "yashima_cap" in self.hangar_mods else 1.0) * (1.35 if self.berserk_active else 1.0)
                self.positron_charge = min(1.0, self.positron_charge + rate * dt)
                if self.positron_charge >= 1.0:
                    self._fire_positron_cannon(1.0)
            else:
                if self.positron_charging and self.positron_charge >= 0.32:
                    self._fire_positron_cannon(self.positron_charge)
                else:
                    self.positron_charging = False
                    self.positron_charge = max(0.0, self.positron_charge - dt * 2.5)
        elif mouse_buttons[0] and not self.at_active:
            self._fire_rifle()

        # Velocity integration (EVA-02 THE BEAST sprints 65% faster!)
        speed = PLAYER_WALK_SPEED * self.unit_spec["speed_mult"] * (1.65 if self.beast_mode else (1.35 if self.berserk_active else 1.0)) * (0.35 if self.sniper_mode else (0.62 if self.at_active else 1.0))
        if self.dash_timer > 0.0:
            self.dash_timer -= dt
            self.player_vel[0] = self.dash_dir[0] * PLAYER_DASH_SPEED
            self.player_vel[2] = self.dash_dir[2] * PLAYER_DASH_SPEED
        else:
            target_vx = move[0] * speed if moving else 0.0
            target_vz = move[2] * speed if moving else 0.0
            accel = 12.0 if self.on_ground else 4.5
            self.player_vel[0] += (target_vx - self.player_vel[0]) * min(1.0, accel * dt)
            self.player_vel[2] += (target_vz - self.player_vel[2]) * min(1.0, accel * dt)

        self.player_vel[1] -= GRAVITY * dt

        # Move & resolve Elevated Sniper Platform landings + Ground + Building collisions
        next_pos = self.player_pos + self.player_vel * dt
        self.on_high_ground = False
        landed_plat = False
        for pl in self.platforms:
            if abs(next_pos[0] - pl.x) <= pl.half_w and abs(next_pos[2] - pl.z) <= pl.half_w:
                if self.player_pos[1] >= pl.top_y - 1.2 and next_pos[1] <= pl.top_y and self.player_vel[1] <= 0.0:
                    next_pos[1] = pl.top_y
                    self.player_vel[1] = 0.0
                    self.on_ground = True
                    self.on_high_ground = True
                    landed_plat = True
                    break
        if not landed_plat and next_pos[1] <= 0.0:
            next_pos[1] = 0.0
            self.player_vel[1] = 0.0
            self.on_ground = True

        # Arena boundary clamp
        r_xz = math.hypot(next_pos[0], next_pos[2])
        if r_xz > ARENA_RADIUS:
            scale = ARENA_RADIUS / r_xz
            next_pos[0] *= scale
            next_pos[2] *= scale

        # Building AABB push-out
        pr = 2.4
        for b in self.buildings:
            if b.destroyed or next_pos[1] > b.h - 0.5:
                continue
            hx, hz = b.w * 0.5 + pr, b.d * 0.5 + pr
            dx, dz = next_pos[0] - b.x, next_pos[2] - b.z
            if abs(dx) < hx and abs(dz) < hz:
                ox, oz = hx - abs(dx), hz - abs(dz)
                if ox < oz:
                    next_pos[0] += ox if dx >= 0 else -ox
                else:
                    next_pos[2] += oz if dz >= 0 else -oz

        self.player_pos = next_pos

        # Update facing yaw & walk animation
        horiz_speed = math.hypot(self.player_vel[0], self.player_vel[2])
        if horiz_speed > 1.2 and self.on_ground:
            self.stride_phase += dt * horiz_speed * 0.30
        if self.lock_on and (mouse_buttons[0] or self.at_active):
            to_a = self.angel_pos - self.player_pos
            self.player_yaw = math.atan2(to_a[0], to_a[2])
        elif moving:
            target_yaw = math.atan2(move[0], move[2])
            diff = (target_yaw - self.player_yaw + math.pi) % (2 * math.pi) - math.pi
            self.player_yaw += diff * min(1.0, dt * 12.0)

    def _update_angel(self, dt: float) -> None:
        self.angel_spin += dt * (1.6 if self.episode_num in (2, 5, 7) else 0.75)

        if self.angel_at_regen_delay > 0.0:
            self.angel_at_regen_delay -= dt
        elif self.angel_at < self.angel_max_at:
            self.angel_at = min(self.angel_max_at, self.angel_at + self.angel_at_regen * dt)

        to_player = self.player_pos - self.angel_pos
        to_player_xz = vec3(to_player[0], 0.0, to_player[2])
        dist_xz = float(np.linalg.norm(to_player_xz))
        dir_xz = normalize(to_player_xz) if dist_xz > 0.1 else vec3(0.0, 0.0, 1.0)
        if self.angel_ai_state not in ("lunge_dash", "sweep_beam", "bardiel_leap"):
            self.angel_yaw = math.atan2(dir_xz[0], dir_xz[2])

        # Vertical hover vs Bardiel high-altitude feral leap!
        if self.bardiel_leaping:
            self.bardiel_vy -= 62.0 * dt
            self.angel_pos[1] += self.bardiel_vy * dt
            # Home smoothly toward player while airborne
            self.angel_pos[0] += dir_xz[0] * 34.0 * dt
            self.angel_pos[2] += dir_xz[2] * 34.0 * dt
            if self.angel_pos[1] <= 0.0:
                self.angel_pos[1] = 0.0
                self.bardiel_leaping = False
                self.bardiel_vy = 0.0
                self.cam_shake = max(self.cam_shake, 1.35)
                self.sound.play("cross_explosion", 0.15)
                self.cross_explosions.append(CrossExplosion(self.angel_pos.copy(), 32.0, (1.0, 0.42, 0.12, 0.95), 0.95, 0.95))
                self.shock_rings.append(ShockRing(self.angel_pos.copy(), 3.0, 56.0, 48.0, 4.2, 24.0 * self.diff["dmg_mult"], (1.0, 0.48, 0.12, 0.96)))
                if float(np.linalg.norm(self.player_pos - self.angel_pos)) < 14.0 and self.player_pos[1] < 5.0:
                    self._damage_player(28.0 * self.diff["dmg_mult"], self.player_chest_pos, can_sever=True)
                self.angel_ai_state = "stalk"
                self.angel_ai_timer = 1.45 * self.diff["pace"]
        elif self.spec.hover_height > 0.1:
            self.angel_pos[1] = self.spec.hover_height + math.sin(self.elapsed * 2.1) * 1.4

        # Smooth elastic whip retraction when not actively whipping
        if self.angel_ai_state != "bardiel_whip":
            self.whip_stretch = max(0.0, self.whip_stretch - dt * 5.0)

        # Update 78-Bone GPU Skeletal Animation for EVA-Type Bosses (Ep 3 Bardiel, Ep 6 EVA-13, Ep 7 Anti-Universe!)
        if self.episode_num in (3, 6, 7):
            atk_p = 1.0 if self.angel_ai_state not in ("stalk",) else 0.0
            pose = "bardiel_feral" if self.episode_num == 3 else ("eva13_levitate" if self.episode_num == 6 else "anti_duel")
            self.boss_eva_anim.update(
                dt=dt, elapsed=self.elapsed,
                horiz_speed=self.angel_move_speed if self.angel_ai_state in ("stalk", "lunge_dash") else 0.0,
                stride_phase=self.angel_stride,
                on_ground=(not self.bardiel_leaping and self.episode_num != 6),
                dash_timer=0.2 if self.angel_ai_state == "lunge_dash" else 0.0,
                at_active=False, knife_swing_timer=0.0, weapon_mode="knife", rifle_recoil=0.0,
                berserk=(self.episode_num == 3), special_pose=pose, special_param=atk_p,
            )

        # Tick active continuous boss specials!
        if self.sweep_beam_timer > 0.0:
            self.sweep_beam_timer -= dt
            self.sweep_beam_hit_cd = max(0.0, self.sweep_beam_hit_cd - dt)
            self.sweep_beam_yaw += self.sweep_beam_rate * dt
            origin = self.angel_core_pos
            sdir = normalize(vec3(math.sin(self.sweep_beam_yaw), -0.18, math.cos(self.sweep_beam_yaw)))
            far_end = origin + sdir * 165.0
            hit_b, hit_pt, bld = self._ray_hits_building(origin, far_end)
            end_pt = hit_pt if hit_b else far_end
            if hit_b and bld is not None:
                self._damage_building(bld, 120.0 * dt, hit_pt)
            seg = end_pt - origin
            sl = float(np.linalg.norm(seg))
            if sl > 0.5 and self.sweep_beam_hit_cd <= 0.0:
                t = float(np.dot(self.player_chest_pos - origin, seg)) / (sl * sl)
                if 0.0 <= t <= 1.0 and float(np.linalg.norm(self.player_chest_pos - (origin + seg * t))) < 5.6:
                    self._damage_player(self.angel_beam_damage * 0.85, self.player_chest_pos, can_sever=True)
                    self.sweep_beam_hit_cd = 0.45
            self.beams.append(BeamFX(origin.copy(), end_pt.copy(), 2.3, (0.34, 0.82, 1.0, 0.95), 0.09, 0.09))
            self.beams.append(BeamFX(origin.copy(), end_pt.copy(), 0.9, (1.0, 0.98, 1.0, 1.0), 0.07, 0.07))
            if self.sweep_beam_timer <= 0.0:
                self.angel_ai_state = "stalk"
                self.angel_ai_timer = 1.9 * self.diff["pace"]
            return

        if self.gravity_pull_timer > 0.0:
            self.gravity_pull_timer -= dt
            # Pull player EVA physically toward 12th Angel's dark-crimson core!
            pull = normalize(vec3(self.angel_pos[0] - self.player_pos[0], 0.0, self.angel_pos[2] - self.player_pos[2]))
            if self.dash_timer <= 0.0:
                self.player_pos[0] += pull[0] * 18.5 * dt
                self.player_pos[2] += pull[2] * 18.5 * dt
            # Spray twin counter-rotating 360° crimson-gold bullet-hell spirals!
            self.spiral_shot_accum += dt
            if self.spiral_shot_accum >= 0.16:
                self.spiral_shot_accum = 0.0
                for k in range(4):
                    ang = self.elapsed * 3.4 + k * math.pi * 0.5
                    d = normalize(vec3(math.cos(ang), -0.14, math.sin(ang)))
                    self.projectiles.append(
                        Projectile(self.angel_core_pos.copy(), d * 56.0, False, 15.0 * self.diff["dmg_mult"], 1.9, (1.0, 0.14, 0.34, 0.96), 3.0)
                    )
            if self.gravity_pull_timer <= 0.0:
                self.angel_ai_state = "stalk"
                self.angel_ai_timer = 1.6 * self.diff["pace"]
            return

        if self.hopper_attack_timer > 0.0:
            self.hopper_attack_timer -= dt
            if not self.hopper_fired and self.hopper_attack_timer <= 0.55:
                self.hopper_fired = True
                self.sound.play("beam_fire", 0.12)
                for hp_pos in self.hopper_targets:
                    tgt = self.player_chest_pos.copy()
                    self.beams.append(BeamFX(hp_pos.copy(), tgt, 1.45, (1.0, 0.18, 0.34, 0.96), 0.45, 0.45))
                    if float(np.linalg.norm(self.player_chest_pos - tgt)) < 5.5:
                        self._damage_player(16.0 * self.diff["dmg_mult"], tgt, can_sever=False)
                self.cam_shake = max(self.cam_shake, 0.85)
            if self.hopper_attack_timer <= 0.0:
                self.hopper_targets.clear()
                self.angel_ai_state = "stalk"
                self.angel_ai_timer = 1.5 * self.diff["pace"]
            return

        if self.golgotha_grid_timer > 0.0:
            self.golgotha_grid_timer -= dt
            self.golgotha_grid_angle += dt * (1.25 if self.angel_phase2 else 0.92)
            origin = vec3(self.angel_pos[0], 4.5, self.angel_pos[2])
            for k in range(4):
                ang = self.golgotha_grid_angle + k * math.pi * 0.5
                gdir = vec3(math.cos(ang), 0.0, math.sin(ang))
                end_pt = origin + gdir * 135.0
                self.beams.append(BeamFX(origin.copy(), end_pt, 1.35, (1.0, 0.80, 0.26, 0.92), 0.08, 0.08))
                # Jump over the rotating golden laser grid!
                if self.player_pos[1] < 4.8:
                    seg = end_pt - origin
                    t = float(np.dot(self.player_chest_pos - origin, seg)) / max(float(np.dot(seg, seg)), 1.0)
                    if 0.05 <= t <= 1.0 and float(np.linalg.norm(self.player_pos + vec3(0, 4.5, 0) - (origin + seg * t))) < 4.2:
                        self._damage_player(18.0 * self.diff["dmg_mult"], self.player_chest_pos, can_sever=False)
            if self.golgotha_grid_timer <= 0.0:
                self.angel_ai_state = "stalk"
                self.angel_ai_timer = 1.5 * self.diff["pace"]
            return

        self.angel_ai_timer -= dt
        pace = self.diff["pace"] * (0.76 if self.angel_phase2 else 1.0)

        if self.angel_ai_state == "stalk":
            self.angel_petal_spread = max(0.0, self.angel_petal_spread - dt * 2.5)
            preferred_dist = 44.0 if self.episode_num in (2, 5) else (28.0 if self.episode_num == 6 else 21.0)
            if dist_xz > preferred_dist:
                self.angel_pos[0] += dir_xz[0] * self.angel_move_speed * dt
                self.angel_pos[2] += dir_xz[2] * self.angel_move_speed * dt
                self.angel_stride += dt * 5.2
            else:
                strafe = vec3(-dir_xz[2], 0.0, dir_xz[0]) * (1.0 if math.sin(self.elapsed * 0.75) >= 0 else -1.0)
                self.angel_pos[0] += strafe[0] * self.angel_move_speed * 0.85 * dt
                self.angel_pos[2] += strafe[2] * self.angel_move_speed * 0.85 * dt
                self.angel_stride += dt * 3.6

            r = math.hypot(self.angel_pos[0], self.angel_pos[2])
            if r > ARENA_RADIUS - 14.0:
                s = (ARENA_RADIUS - 14.0) / r
                self.angel_pos[0] *= s
                self.angel_pos[2] *= s

            if self.angel_ai_timer <= 0.0:
                roll = random.random()

                # === EPISODE 1: SACHIEL (双光矛二段突刺 + 十字眼爆裂射线 + 核心震荡环) ===
                if self.episode_num == 1:
                    if roll < 0.45 and dist_xz < 68.0:
                        self.angel_ai_state = "lunge_windup"
                        self.lunge_combo_left = 2 if self.angel_phase2 else 1
                        self.angel_ai_timer = 0.56
                        self.angel_lunge_dir = dir_xz.copy()
                        self.angel_lunge_hit = False
                        self.sound.play("lunge_charge", 0.25)
                        self.trigger_attack_flash(self.angel_core_pos)
                        self.set_status_banner("第4の使徒・光の槍二連突刺！閃光合図：右クリックでパリィまたは SHIFT 極限回避！", 1.5)
                    elif roll < 0.78:
                        self.angel_ai_state = "charge_beam"
                        self._beam_flash_sent = False
                        self.beam_chain_left = 2 if self.angel_phase2 else 1
                        self.angel_ai_timer = 1.10 * pace
                        self.angel_beam_target = self.player_chest_pos.copy()
                        self.sound.play("beam_charge", 0.3)
                    else:
                        self.shock_rings.append(ShockRing(vec3(self.angel_pos[0], 0.0, self.angel_pos[2]), 4.0, 52.0, 40.0, 4.0, 19.0 * self.diff["dmg_mult"], (1.0, 0.20, 0.28, 0.96)))
                        self.sound.play("cross_explosion", 0.2)
                        self._fire_angel_barrage()
                        self.angel_ai_timer = 1.65 * pace

                # === EPISODE 2: RAMIEL (连续横扫激光 + 地底钻头3连跳环 + 晶弹齐射) ===
                elif self.episode_num == 2:
                    if roll < 0.42:
                        # Iconic Rebuild 1.0 Continuous Sweeping Blue Particle Beam!
                        self.angel_ai_state = "sweep_beam"
                        self.angel_petal_spread = 1.0
                        base_yaw = math.atan2(dir_xz[0], dir_xz[2])
                        sign = 1.0 if random.random() < 0.5 else -1.0
                        self.sweep_beam_yaw = base_yaw - sign * 0.78
                        self.sweep_beam_rate = sign * (1.05 if self.angel_phase2 else 0.85)
                        self.sweep_beam_timer = 1.75
                        self.sound.play("beam_fire", 0.15)
                        self.trigger_attack_flash(self.angel_core_pos)
                        self.set_status_banner("第6の使徒・幾何変形掃射レーザー！！遮蔽物かダッシュで回避せよ！", 1.8)
                    elif roll < 0.74:
                        # Iconic GeoFront Drill Quake — 3 expanding blue ground shockwave rings (JUMP!)
                        self.sound.play("cross_explosion", 0.15)
                        base_g = vec3(self.angel_pos[0], 0.0, self.angel_pos[2])
                        self.beams.append(BeamFX(self.angel_core_pos.copy(), base_g, 2.2, (0.34, 0.85, 1.0, 0.96), 0.75, 0.75))
                        for ri, spd in enumerate((36.0, 52.0, 68.0)):
                            self.shock_rings.append(ShockRing(base_g.copy(), 4.0 + ri * 4.0, 115.0, spd, 4.2, 20.0 * self.diff["dmg_mult"], (0.34, 0.82, 1.0, 0.96)))
                        self.set_status_banner("第6の使徒・地中掘削3連衝撃波！！[SPACE] ジャンプで青い衝撃環を跳び越えろ！", 1.9)
                        self.angel_ai_timer = 2.1 * pace
                    else:
                        self.angel_ai_state = "charge_beam"
                        self._beam_flash_sent = False
                        self.beam_chain_left = self.diff["chain_beams"]
                        self.angel_ai_timer = 1.30 * pace
                        self.angel_beam_target = self.player_chest_pos.copy()
                        self.sound.play("beam_charge", 0.3)
                        self.trigger_radio("葛城ミサト", "misato", "第6の使徒がチャージ中よ！今すぐ [V] 陽電子砲で撃ち抜けば1.4倍カウンターになるわ！", 2.6)

                # === EPISODE 3: BARDIEL / CORRUPTED EVA-03 (3倍黑触手鞭击 + 高空野兽扑杀 + 孢子地雷) ===
                elif self.episode_num == 3:
                    if roll < 0.38:
                        self.angel_ai_state = "bardiel_whip"
                        self.angel_ai_timer = 0.75
                        self.whip_stretch = 0.1
                        self.whip_hit_done = False
                        self.sound.play("lunge_charge", 0.2)
                        self.trigger_attack_flash(self.angel_core_pos)
                        self.set_status_banner("侵食3号機・伸長黒触手ウィップ！！側面回避または完全パリィ！", 1.4)
                    elif roll < 0.74:
                        # High-altitude predatory leap slam right onto your position!
                        self.angel_ai_state = "bardiel_leap"
                        self.bardiel_leaping = True
                        self.bardiel_vy = 42.0
                        self.sound.play("jump", 0.1)
                        self.trigger_attack_flash(self.angel_core_pos)
                        self.set_status_banner("侵食3号機・高空野獣強襲！！着地衝撃波をジャンプで回避せよ！", 1.6)
                    else:
                        # Scatter 6 pulsing violet-crimson Angelic mycelium ground mines around you!
                        self.sound.play("barrage_fire", 0.2)
                        for k in range(6):
                            ang = k * (math.tau / 6.0) + random.uniform(-0.2, 0.2)
                            dist_m = random.uniform(10.0, 26.0)
                            mp = vec3(self.player_pos[0] + math.cos(ang) * dist_m, 0.0, self.player_pos[2] + math.sin(ang) * dist_m)
                            self.telegraphs.append(GroundTelegraph(mp, 7.5, 1.35 + k * 0.12, 1.35 + k * 0.12, 22.0 * self.diff["dmg_mult"], (0.78, 0.16, 0.88, 0.96), "mine"))
                        self.set_status_banner("侵食3号機が侵食胞子地雷6基を散布！地面の紫紅警戒圏から離脱せよ！", 1.8)
                        self.angel_ai_timer = 1.65 * pace

                # === EPISODE 4: ZERUEL (三连十字光爆地毯轰炸 + 双缎带交叉斩 + 绝对领域再生) ===
                elif self.episode_num == 4:
                    if roll < 0.40:
                        # Iconic Zeruel Eye-Beam Carpet Cross-Explosion Line marching straight toward EVA!
                        self.sound.play("beam_fire", 0.15)
                        for step_i in range(1, 6):
                            cp = self.angel_pos + dir_xz * (step_i * 15.0)
                            cp[1] = 0.0
                            self.telegraphs.append(GroundTelegraph(cp, 8.5, 0.45 + step_i * 0.20, 0.45 + step_i * 0.20, 26.0 * self.diff["dmg_mult"], (1.0, 0.18, 0.22, 0.98), "guf_cross"))
                        self.set_status_banner("第10の使徒・十字光爆5連絨毯爆撃！！横ダッシュで爆破ラインを離脱せよ！", 1.8)
                        self.angel_ai_timer = 1.85 * pace
                    elif roll < 0.74:
                        self.angel_ai_state = "barrage"
                        self.angel_ai_timer = 1.05 * pace
                        self.trigger_attack_flash(self.angel_core_pos)
                        self._fire_zeruel_ribbon_sweep()
                        self.set_status_banner("第10の使徒・帯状腕クロス斬撃！！ジャンプまたはA.T.防御！", 1.3)
                    else:
                        self.angel_ai_state = "charge_beam"
                        self._beam_flash_sent = False
                        self.beam_chain_left = self.diff["chain_beams"] + 1
                        self.angel_ai_timer = 1.08 * pace
                        self.angel_beam_target = self.player_chest_pos.copy()
                        self.sound.play("beam_charge", 0.3)

                # === EPISODE 5: 12TH ANGEL (黑丝引力吞噬漩涡 + 全向双螺旋弹幕 + 地面黑丝突刺) ===
                elif self.episode_num == 5:
                    if roll < 0.42:
                        self.angel_ai_state = "gravity_pull"
                        self.gravity_pull_timer = 2.25
                        self.spiral_shot_accum = 0.0
                        self.sound.play("nerv_alarm", 0.3)
                        self.set_status_banner("第12の使徒・黒き重力渦発生！！外へダッシュ離脱しつつ螺旋弾幕を回避せよ！", 2.1)
                    elif roll < 0.78:
                        # 5 glowing red ground cocoon spike eruptions right under your trajectory!
                        self.sound.play("barrage_fire", 0.2)
                        for k in range(5):
                            lead = self.player_pos + self.player_vel * (0.28 * k) + vec3(random.uniform(-6, 6), 0.0, random.uniform(-6, 6))
                            lead[1] = 0.0
                            self.telegraphs.append(GroundTelegraph(lead, 7.8, 0.95 + k * 0.15, 0.95 + k * 0.15, 23.0 * self.diff["dmg_mult"], (0.95, 0.08, 0.26, 0.98), "spike"))
                        self.set_status_banner("第12の使徒・地中黒糸突刺追尾！！高速移動を維持せよ！", 1.7)
                        self.angel_ai_timer = 1.75 * pace
                    else:
                        self.angel_ai_state = "charge_beam"
                        self._beam_flash_sent = False
                        self.beam_chain_left = 2
                        self.angel_ai_timer = 1.12 * pace
                        self.angel_beam_target = self.player_chest_pos.copy()
                        self.sound.play("beam_charge", 0.3)

                # === EPISODE 6: EVA-13 FOURTH IMPACT (RS浮游盾4向齐射 + 双枪回旋投掷 + 加夫之门天降十字光柱!) ===
                elif self.episode_num == 6:
                    if roll < 0.36:
                        # 4 RS Hopper drones fan out around YOUR EVA and lock on for 4-way crossfire!
                        self.angel_ai_state = "hopper_funnel"
                        self.hopper_attack_timer = 1.45
                        self.hopper_fired = False
                        self.hopper_targets = []
                        for k in range(4):
                            ang = k * math.pi * 0.5 + self.elapsed
                            self.hopper_targets.append(self.player_chest_pos + vec3(math.cos(ang) * 20.0, 9.0, math.sin(ang) * 20.0))
                        self.sound.play("beam_charge", 0.25)
                        self.trigger_attack_flash(self.angel_core_pos)
                        self.set_status_banner("第13号機・RSホッパー4基包囲ロック！！ダッシュかA.T.フィールド展開に備えよ！", 1.7)
                    elif roll < 0.70:
                        # Hurl BOTH Spear of Longinus & Spear of Cassius in twin scissor boomerang arcs!
                        self.sound.play("longinus_throw", 0.15)
                        self.trigger_attack_flash(self.angel_core_pos)
                        for side, is_cas in ((-1.0, False), (1.0, True)):
                            side_v = vec3(-dir_xz[2], 0.0, dir_xz[0]) * side
                            s_orig = self.angel_core_pos + side_v * 5.0
                            s_dir = normalize(self.player_chest_pos - s_orig + side_v * 14.0)
                            self.boss_spears.append(
                                BossSpearProjectile(s_orig.copy(), s_orig.copy(), s_dir * 96.0, s_dir, 0.0, 2.3, 2.3, is_cassius=is_cas)
                            )
                        self.set_status_banner("第13号機が【ロンギヌス＆カシウスの双槍旋回斬り】を投擲！！", 1.8)
                        self.angel_ai_timer = 1.75 * pace
                    else:
                        # Door of Guf Heaven-Splitting Sky Cross Pillars!
                        self.sound.play("nerv_alarm", 0.3)
                        for k in range(6):
                            ang = k * (math.tau / 6.0)
                            rad = 4.0 if k == 0 else random.uniform(12.0, 28.0)
                            gp = vec3(self.player_pos[0] + math.cos(ang) * rad, 0.0, self.player_pos[2] + math.sin(ang) * rad)
                            self.telegraphs.append(GroundTelegraph(gp, 9.2, 1.15 + (k % 3) * 0.18, 1.15 + (k % 3) * 0.18, 27.0 * self.diff["dmg_mult"], (1.0, 0.32, 0.22, 0.98), "guf_cross"))
                        self.set_status_banner("【フォースインパクト】ガフの扉より天罰の十字光柱6条降下！！赤い紋様を避けろ！", 1.9)
                        self.angel_ai_timer = 1.95 * pace

                # === SECRET 19TH ANGEL: GIANT TOMORI PENGUIN (低音炮 / 投出闪光弹 / 饿啊~飞踢 / 呜呜呜泪滴弹幕!) ===
                elif self.episode_num == 19:
                    if roll < 0.28:
                        self.tomori_expr = "happy"
                        self.shock_rings.append(ShockRing(vec3(self.angel_pos[0], 0.0, self.angel_pos[2]), 4.0, 96.0, 52.0, 4.2, 22.0 * self.diff["dmg_mult"], (0.34, 0.88, 1.0, 0.96)))
                        self.shock_rings.append(ShockRing(vec3(self.angel_pos[0], 0.0, self.angel_pos[2]), 14.0, 108.0, 62.0, 4.2, 20.0 * self.diff["dmg_mult"], (0.78, 0.42, 1.0, 0.94)))
                        self.sound.play("barrage_fire", 0.1)
                        self.set_status_banner("第19使徒・高松灯ペンギン【重低音砲】衝撃波！！ [SPACE] ジャンプで跳び越えろ！", 1.9)
                        self.angel_ai_timer = 1.95 * pace
                    elif roll < 0.54:
                        self.tomori_expr = "normal"
                        self.tomori_flash_alpha = 0.55
                        self.trigger_attack_flash(self.angel_core_pos)
                        self.sound.play("cross_explosion", 0.15)
                        for k in range(8):
                            ang = k * (math.tau / 8.0) + self.elapsed
                            dv = normalize(vec3(math.cos(ang), -0.06, math.sin(ang)))
                            self.projectiles.append(Projectile(self.angel_core_pos.copy(), dv * 62.0, False, 15.0 * self.diff["dmg_mult"], 2.2, (1.0, 0.96, 0.72, 0.98), 3.0))
                        self.set_status_banner("第19使徒：【閃光弾投下！】放射光弾に注意！！", 1.8)
                        self.angel_ai_timer = 1.85 * pace
                    elif roll < 0.78:
                        self.tomori_expr = "happy_open"
                        self.angel_ai_state = "lunge_windup"
                        self.angel_ai_timer = 0.68
                        self.trigger_attack_flash(self.angel_core_pos)
                        self.sound.play("penpen_squawk", 0.12)
                        self.set_status_banner("第19使徒：【お腹すいた～】40m 巨大ドロップキック強襲！！[SHIFT] 回避せよ！", 1.6)
                    else:
                        self.tomori_expr = "cry"
                        self.sound.play("nerv_alarm", 0.35)
                        for k in range(6):
                            ang = k * (math.tau / 6.0)
                            rad = 4.5 if k == 0 else random.uniform(11.0, 26.0)
                            gp = vec3(self.player_pos[0] + math.cos(ang) * rad, 0.0, self.player_pos[2] + math.sin(ang) * rad)
                            self.telegraphs.append(GroundTelegraph(gp, 7.6, 1.15 + (k % 2) * 0.25, 1.15 + (k % 2) * 0.25, 22.0 * self.diff["dmg_mult"], (0.34, 0.86, 1.0, 0.96), "guf_cross"))
                        self.set_status_banner("第19使徒：【(T_T) うぅぅ……】涙の十字光弾が降り注ぐ！", 1.9)
                        self.angel_ai_timer = 1.95 * pace

                # === EPISODE 7: ANTI-UNIVERSE GENDO FINAL (空间瞬移拼枪二连刺 + 各各他旋转激光网格 + 概念冲击环!) ===
                else:
                    if roll < 0.42:
                        # Iconic 3.0+1.0 Teleport-Blink Martial Spear Clash right beside your EVA!
                        self.blink_clashes_left = 2 if self.angel_phase2 else 1
                        self._anti_universe_blink()
                        self.set_status_banner("マイナス宇宙・空間転移双槍突刺！！刹那を捉え右クリック／[E] で完全パリィせよ！！", 1.6)
                    elif roll < 0.74:
                        # Rotating 4-way Golden Golgotha Conceptual Laser Grid (JUMP over beams!)
                        self.angel_ai_state = "golgotha_grid"
                        self.golgotha_grid_timer = 2.4
                        self.golgotha_grid_angle = self.elapsed
                        self.sound.play("beam_fire", 0.15)
                        self.set_status_banner("マイナス宇宙・ゴルゴダ回転レーザー陣！！[SPACE] ジャンプで黄金の光線を越えろ！", 2.0)
                    else:
                        # Alternating Reality Shock Ring + Dual Homing Conceptual Spears!
                        self.shock_rings.append(ShockRing(vec3(self.angel_pos[0], 0.0, self.angel_pos[2]), 4.0, 110.0, 56.0, 4.4, 24.0 * self.diff["dmg_mult"], (1.0, 0.82, 0.26, 0.98)))
                        self._fire_impact_nova()
                        self.sound.play("cross_explosion", 0.15)
                        self.angel_ai_timer = 1.70 * pace

        elif self.angel_ai_state == "bardiel_whip":
            # Elastic black EVA-03 tendrils shoot 3.4x straight forward toward your EVA!
            self.whip_stretch = min(3.4, self.whip_stretch + dt * 11.5)
            if not self.whip_hit_done and self.whip_stretch >= 2.2:
                self.whip_hit_done = True
                self.sound.play("knife_whoosh", 0.1)
                if dist_xz < 40.0 and float(np.dot(dir_xz, vec3(math.sin(self.angel_yaw), 0.0, math.cos(self.angel_yaw)))) > 0.72:
                    self._damage_player(24.0 * self.diff["dmg_mult"], self.player_chest_pos, can_sever=True)
                    self.player_vel[0] += dir_xz[0] * 36.0
                    self.player_vel[2] += dir_xz[2] * 36.0
            if self.angel_ai_timer <= 0.0:
                self.angel_ai_state = "stalk"
                self.angel_ai_timer = 1.35 * pace

        elif self.angel_ai_state == "lunge_windup":
            self.angel_lunge_dir = dir_xz.copy()
            self._spawn_sparks(self.angel_core_pos, 2, (1.0, 0.82, 0.28, 0.95) if self.episode_num == 7 else (1.0, 0.16, 0.24, 0.95), speed=16.0)
            if self.angel_ai_timer <= 0.0:
                self.angel_ai_state = "lunge_dash"
                self.angel_ai_timer = 0.42
                self.sound.play("dash", 0.1)
                self.sound.play("knife_whoosh", 0.1)

        elif self.angel_ai_state == "lunge_dash":
            lunge_spd = (86.0 if self.episode_num == 7 else 74.0) * self.diff["speed_mult"] * 0.88
            self.angel_pos[0] += self.angel_lunge_dir[0] * lunge_spd * dt
            self.angel_pos[2] += self.angel_lunge_dir[2] * lunge_spd * dt
            self.angel_stride += dt * 14.0
            r = math.hypot(self.angel_pos[0], self.angel_pos[2])
            if r > ARENA_RADIUS - 10.0:
                s = (ARENA_RADIUS - 10.0) / r
                self.angel_pos[0] *= s
                self.angel_pos[2] *= s
            if not self.angel_lunge_hit and float(np.linalg.norm(self.player_pos - self.angel_pos)) < 11.2:
                self.angel_lunge_hit = True
                lunge_dmg = (28.0 if self.episode_num == 7 else 24.0) * self.diff["dmg_mult"]
                self._damage_player(lunge_dmg, self.player_chest_pos, can_sever=True)
                self.player_vel[0] += self.angel_lunge_dir[0] * 44.0
                self.player_vel[2] += self.angel_lunge_dir[2] * 44.0
            if self.angel_ai_timer <= 0.0:
                if self.episode_num == 7 and self.blink_clashes_left > 0:
                    self.blink_clashes_left -= 1
                    self._anti_universe_blink()
                elif self.episode_num == 1 and self.lunge_combo_left > 0:
                    self.lunge_combo_left -= 1
                    self.angel_ai_state = "lunge_windup"
                    self.angel_ai_timer = 0.36
                    self.angel_lunge_hit = False
                    self.sound.play("lunge_charge", 0.18)
                else:
                    self.angel_ai_state = "stalk"
                    self.angel_ai_timer = 1.55 * pace

        elif self.angel_ai_state == "charge_beam":
            self.angel_petal_spread = min(1.0, self.angel_petal_spread + dt * 2.8)
            if self.angel_ai_timer <= 0.46 and not self._beam_flash_sent:
                self._beam_flash_sent = True
                self.trigger_attack_flash(self.angel_core_pos)
            if self.angel_ai_timer > 0.34:
                lead_pos = self.player_chest_pos + self.player_vel * 0.18
                self.angel_beam_target = self.angel_beam_target + (lead_pos - self.angel_beam_target) * min(1.0, dt * 6.5)
            if self.angel_ai_timer <= 0.0:
                self._fire_angel_beam()
                self.beam_chain_left -= 1
                if self.beam_chain_left > 0:
                    self._beam_flash_sent = False
                    self.angel_ai_timer = 0.70 * (0.88 if self.difficulty == "nightmare" else 1.0)
                    self.angel_beam_target = self.player_chest_pos.copy()
                    self.sound.play("beam_charge", 0.2)
                else:
                    self.angel_ai_state = "stalk"
                    self.angel_ai_timer = (2.0 if self.episode_num == 2 else 1.75) * pace

        elif self.angel_ai_state == "barrage":
            if self.angel_ai_timer <= 0.0:
                if self.angel_phase2 and self.episode_num == 4:
                    self._fire_zeruel_ribbon_sweep()
                self.angel_ai_state = "stalk"
                self.angel_ai_timer = 1.65 * pace

    def _anti_universe_blink(self) -> None:
        """Episode 7 Signature: Instant Anti-Universe golden spatial blink right beside your EVA for spear clash!"""
        self._spawn_sparks(self.angel_core_pos, 24, (1.0, 0.84, 0.30, 1.0), speed=32.0)
        ang = random.uniform(0.0, math.tau)
        nx = self.player_pos[0] + math.cos(ang) * 24.0
        nz = self.player_pos[2] + math.sin(ang) * 24.0
        r = math.hypot(nx, nz)
        if r > ARENA_RADIUS - 12.0:
            nx *= (ARENA_RADIUS - 12.0) / r
            nz *= (ARENA_RADIUS - 12.0) / r
        self.angel_pos[0], self.angel_pos[2] = nx, nz
        self._spawn_sparks(self.angel_core_pos, 26, (1.0, 0.88, 0.42, 1.0), speed=36.0)
        self.sound.play("dash", 0.1)
        self.trigger_attack_flash(self.angel_core_pos)
        self.angel_ai_state = "lunge_windup"
        self.angel_ai_timer = 0.50
        self.angel_lunge_hit = False

    def _fire_impact_nova(self) -> None:
        """Fourth Impact / Anti-Universe signature fan + elevated crimson-gold cross barrage."""
        origin = self.angel_core_pos + vec3(0.0, 2.0, 0.0)
        base_dir = normalize(self.player_chest_pos + self.player_vel * 0.24 - origin)
        count = 9 if not self.angel_phase2 else 13
        col = (1.0, 0.80, 0.24, 0.98) if self.episode_num == 7 else (1.0, 0.16, 0.32, 0.98)
        self.sound.play("barrage_fire", 0.15)
        for i in range(count):
            ang = (i - (count - 1) * 0.5) * 0.14
            ca, sa = math.cos(ang), math.sin(ang)
            d = vec3(base_dir[0] * ca - base_dir[2] * sa, base_dir[1] + 0.03 * math.sin(i), base_dir[0] * sa + base_dir[2] * ca)
            self.projectiles.append(
                Projectile(
                    pos=origin.copy(),
                    vel=normalize(d) * (82.0 if self.angel_phase2 else 72.0),
                    from_player=False,
                    damage=21.0 * self.diff["dmg_mult"],
                    radius=2.2,
                    color=col,
                    life=3.2,
                    is_cross_bomb=(i % 3 == 0),
                )
            )

    def _fire_angel_barrage(self) -> None:
        origin = self.angel_core_pos + vec3(0.0, 1.5, 0.0)
        base_dir = normalize(self.player_chest_pos + self.player_vel * 0.22 - origin)
        count = 5 if not self.angel_phase2 else 7
        self.sound.play("barrage_fire", 0.15)
        for i in range(count):
            offset_ang = (i - (count - 1) * 0.5) * 0.13
            ca, sa = math.cos(offset_ang), math.sin(offset_ang)
            d = vec3(base_dir[0] * ca - base_dir[2] * sa, base_dir[1], base_dir[0] * sa + base_dir[2] * ca)
            col = (1.0, 0.18, 0.24, 0.96) if self.episode_num != 2 else (0.35, 0.78, 1.0, 0.96)
            spd = (78.0 if self.angel_phase2 else 64.0) * (1.12 if self.difficulty == "nightmare" else 1.0)
            self.projectiles.append(
                Projectile(
                    pos=origin.copy(),
                    vel=normalize(d) * spd,
                    from_player=False,
                    damage=(15.0 if self.episode_num == 1 else 19.0) * self.diff["dmg_mult"],
                    radius=2.0,
                    color=col,
                    life=3.2,
                    is_cross_bomb=(i % 2 == 0),
                )
            )

    def _fire_ramiel_crystal_ring(self) -> None:
        origin = self.angel_core_pos
        base_dir = normalize(self.player_chest_pos + self.player_vel * 0.20 - origin)
        count = 8 if not self.angel_phase2 else 11
        self.sound.play("barrage_fire", 0.15)
        for i in range(count):
            ang = (i - (count - 1) * 0.5) * 0.17
            ca, sa = math.cos(ang), math.sin(ang)
            d = vec3(base_dir[0] * ca - base_dir[2] * sa, base_dir[1], base_dir[0] * sa + base_dir[2] * ca)
            self.projectiles.append(
                Projectile(
                    pos=origin.copy(),
                    vel=normalize(d) * (76.0 if self.angel_phase2 else 66.0),
                    from_player=False,
                    damage=17.0 * self.diff["dmg_mult"],
                    radius=2.1,
                    color=(0.32, 0.80, 1.0, 0.98),
                    life=3.2,
                    is_cross_bomb=(i == count // 2),
                )
            )

    def _fire_zeruel_ribbon_sweep(self) -> None:
        origin = self.angel_pos + vec3(0.0, 5.2, 0.0)
        to_p = self.player_pos - self.angel_pos
        base_dir = normalize(vec3(to_p[0], 0.0, to_p[2]))
        count = 7 if not self.angel_phase2 else 9
        self.sound.play("knife_whoosh", 0.12)
        self.sound.play("barrage_fire", 0.25)
        for i in range(count):
            ang = (i - (count - 1) * 0.5) * 0.16
            ca, sa = math.cos(ang), math.sin(ang)
            d = vec3(base_dir[0] * ca - base_dir[2] * sa, -0.02, base_dir[0] * sa + base_dir[2] * ca)
            self.projectiles.append(
                Projectile(
                    pos=origin.copy(),
                    vel=normalize(d) * (82.0 if self.angel_phase2 else 70.0),
                    from_player=False,
                    damage=21.0 * self.diff["dmg_mult"],
                    radius=2.3,
                    color=(1.0, 0.16, 0.28, 0.98),
                    life=2.8,
                    is_cross_bomb=(i in (0, count // 2, count - 1)),
                )
            )

    def _fire_angel_beam(self) -> None:
        origin = self.angel_core_pos
        direction = normalize(self.angel_beam_target - origin)
        far_end = origin + direction * 175.0
        self.sound.stop("beam_charge", 100)
        self.sound.play("beam_fire", 0.1)
        self.cam_shake = max(self.cam_shake, 1.10)

        hit_b, hit_pt, building = self._ray_hits_building(origin, far_end)
        beam_end = hit_pt if hit_b else far_end

        if hit_b and building is not None:
            b_dmg = 110.0 if self.episode_num == 2 else 75.0
            self._damage_building(building, b_dmg, hit_pt)

        direct_hit = False
        seg = beam_end - origin
        seg_len = float(np.linalg.norm(seg))
        if seg_len > 0.1:
            t = float(np.dot(self.player_chest_pos - origin, seg)) / (seg_len * seg_len)
            if 0.0 <= t <= 1.0:
                closest = origin + seg * t
                if float(np.linalg.norm(self.player_chest_pos - closest)) < 5.0:
                    self._damage_player(self.angel_beam_damage, closest, can_sever=True)
                    direct_hit = True

        if not direct_hit and float(np.linalg.norm(self.player_chest_pos - beam_end)) < 11.5:
            self._damage_player(self.angel_beam_damage * 0.55, beam_end, can_sever=False)

        beam_col = (
            (0.38, 0.78, 1.0, 0.96) if self.episode_num == 2
            else ((1.0, 0.82, 0.28, 0.96) if self.episode_num == 7 else (1.0, 0.20, 0.32, 0.96))
        )
        self.beams.append(BeamFX(start=origin.copy(), end=beam_end.copy(), radius=2.15, color=beam_col, life=0.58, max_life=0.58))
        self.beams.append(BeamFX(start=origin.copy(), end=beam_end.copy(), radius=0.85, color=(1.0, 0.98, 0.92, 1.0), life=0.46, max_life=0.46))

        cross_pos = vec3(beam_end[0], max(0.0, beam_end[1] - 4.0), beam_end[2])
        self.cross_explosions.append(
            CrossExplosion(pos=cross_pos, scale=36.0, color=beam_col, life=1.15, max_life=1.15)
        )
        self.sound.play("cross_explosion", 0.25)

    def _update_projectiles(self, dt: float, dt_world: float | None = None) -> None:
        if dt_world is None:
            dt_world = dt
        alive: list[Projectile] = []
        for p in self.projectiles:
            pdt = dt if p.from_player else dt_world
            p.life -= pdt
            if p.life <= 0.0:
                continue
            prev = p.pos.copy()
            p.pos = p.pos + p.vel * pdt

            # Ground impact
            if p.pos[1] <= 0.3:
                if not p.from_player and p.is_cross_bomb:
                    self.cross_explosions.append(
                        CrossExplosion(vec3(p.pos[0], 0.0, p.pos[2]), 20.0, p.color, 0.75, 0.75)
                    )
                    self.sound.play("cross_explosion", 0.35)
                self._spawn_sparks(p.pos, 8, p.color, speed=16.0)
                continue

            # Building hit
            hit_b, hit_pt, building = self._ray_hits_building(prev, p.pos)
            if hit_b and building is not None:
                if not p.from_player:
                    self._damage_building(building, p.damage * 1.4, hit_pt)
                else:
                    self._spawn_sparks(hit_pt, 5, p.color, speed=14.0)
                continue

            if p.from_player:
                # Shooting an armed N2 Tactical Mine Trap detonates it immediately!
                det = False
                for tr in self.n2_traps:
                    if tr.armed and float(np.linalg.norm(p.pos - (tr.pos + vec3(0.0, 1.6, 0.0)))) < 4.5:
                        tr.armed = False
                        self._detonate_n2_blast(tr.pos, "精密射撃で N²地雷を起爆！！広範囲衝撃波が発生！")
                        det = True
                        break
                if det:
                    continue
                dist = float(np.linalg.norm(p.pos - self.angel_core_pos))
                if self.angel_hp > 0.0 and dist <= self.spec.at_radius * 0.92:
                    self._damage_angel(p.damage * self.style_dmg_mult, p.damage * 0.72, p.pos, is_melee=False)
                    self._add_style_hit(18.0, "rifle", hits=1)
                    self.sync_ratio = min(130.0 if not (self.berserk_active or self.beast_mode) else 400.0, self.sync_ratio + 0.5)
                    continue
                if self.sub_boss and self.sub_boss["alive"]:
                    sb_core = self.sub_boss["pos"] + vec3(0.0, self.sub_boss["spec"].core_offset_y * self.sub_boss["spec"].scale, 0.0)
                    if float(np.linalg.norm(p.pos - sb_core)) <= self.sub_boss["spec"].at_radius * 0.92:
                        self._damage_sub_boss(p.damage * self.style_dmg_mult, p.damage * 0.72, p.pos)
                        self._add_style_hit(18.0, "rifle", hits=1)
                        continue
            else:
                dist = float(np.linalg.norm(p.pos - self.player_chest_pos))
                if dist <= 4.5 + p.radius:
                    res = self._damage_player(p.damage, p.pos, can_sever=p.is_cross_bomb)
                    if res == "parried":
                        # PERFECT PARRY REFLECTS ENEMY PROJECTILE STRAIGHT BACK INTO THE ANGEL AT 2.4x SPEED & 2.5x DAMAGE!!
                        ref_dir = normalize(self.angel_core_pos - p.pos)
                        p.from_player = True
                        p.vel = ref_dir * 175.0
                        p.damage = max(48.0, p.damage * 2.5)
                        p.color = (1.0, 0.90, 0.34, 1.0)
                        p.life = 2.2
                        self.beams.append(BeamFX(p.pos.copy(), p.pos + ref_dir * 22.0, 0.95, (1.0, 0.88, 0.30, 0.96), 0.24, 0.24))
                        alive.append(p)
                        continue
                    if p.is_cross_bomb and res == "hit":
                        self.cross_explosions.append(
                            CrossExplosion(vec3(p.pos[0], 0.0, p.pos[2]), 22.0, p.color, 0.72, 0.72)
                        )
                    continue

            alive.append(p)
        self.projectiles = alive

        # Update Flying Spear of Longinus Projectiles (instantly shatters 100% of Angel A.T. Field!)
        alive_spears: list[SpearProjectile] = []
        for sp in self.spears:
            sp.life -= dt
            if sp.life <= 0.0:
                continue
            sp.pos = sp.pos + sp.vel * dt
            sp.spin += dt * 18.0
            self._spawn_sparks(sp.pos, 2, (1.0, 0.14, 0.22, 0.95), speed=12.0)
            dist = float(np.linalg.norm(sp.pos - self.angel_core_pos))
            if not self.victory and dist <= self.spec.at_radius * 1.15:
                # Spear of Longinus completely bypasses & shatters 100% of A.T. Field + interrupts charge!
                self.sound.stop("beam_charge", 80)
                self.angel_at = 0.0
                self.trigger_hitstop(0.075)
                self.angel_at_regen_delay = 5.5
                self.angel_ai_state = "stalk"
                self.angel_ai_timer = 2.2 * self.diff["pace"]
                dmg = 165.0 * self.style_dmg_mult * (1.25 if self.berserk_active else 1.0)
                self._damage_angel(dmg, 9999.0, hit_pos=self.angel_core_pos, is_melee=True)
                self._add_style_hit(240.0, "longinus", hits=3)
                self.sound.play("at_break", 0.05)
                self.sound.play("cross_explosion", 0.05)
                self.cam_shake = max(self.cam_shake, 1.55)
                self.set_status_banner("ロンギヌスの槍 貫通！！使徒の A.T. FIELD 完全粉砕！！", 3.0)
                self.cross_explosions.append(
                    CrossExplosion(vec3(self.angel_pos[0], 0.0, self.angel_pos[2]), 54.0, (1.0, 0.10, 0.18, 0.98), 1.4, 1.4)
                )
                self._spawn_sparks(self.angel_core_pos, 48, (1.0, 0.16, 0.24, 1.0), speed=45.0)
                continue
            alive_spears.append(sp)
        self.spears = alive_spears

    def _detonate_n2_blast(self, pos: np.ndarray, banner_msg: str) -> None:
        """Colossal N2 Depth-Charge tactical blast shattering Angel A.T. Field & triggering Hitstop!"""
        self.sound.play("cross_explosion", 0.05)
        self.cam_shake = max(self.cam_shake, 1.55)
        self.trigger_hitstop(0.068)
        self.cross_explosions.append(CrossExplosion(vec3(pos[0], 0.0, pos[2]), 54.0, (0.34, 0.90, 1.0, 0.94), 1.45, 1.45))
        self.shock_rings.append(ShockRing(vec3(pos[0], 0.0, pos[2]), 2.0, 42.0, 56.0, 2.0, 0.0, (0.34, 0.90, 1.0, 0.85), hit_done=True))
        self._spawn_sparks(pos + vec3(0.0, 4.0, 0.0), 34, (1.0, 0.82, 0.28, 0.98), speed=42.0)
        self.set_status_banner(banner_msg, 2.6)
        if self.angel_hp > 0.0 and math.hypot(self.angel_pos[0] - pos[0], self.angel_pos[2] - pos[2]) < 34.0:
            self._damage_angel(175.0, max(95.0, self.angel_max_at * 0.58), self.angel_core_pos, is_melee=True)
            self.angel_ai_state = "stalk"
            self.angel_ai_timer = 1.8
            self._add_style_hit(240.0, "n2_blast", hits=3)
        if self.sub_boss and self.sub_boss["alive"] and math.hypot(self.sub_boss["pos"][0] - pos[0], self.sub_boss["pos"][2] - pos[2]) < 34.0:
            self._damage_sub_boss(155.0, 95.0, self.sub_boss["pos"])

    def _update_vfx(self, dt: float) -> None:
        self.beams = [b for b in self.beams if (setattr(b, "life", b.life - dt) or True) and b.life > 0.0]
        self.cross_explosions = [
            c for c in self.cross_explosions if (setattr(c, "life", c.life - dt) or True) and c.life > 0.0
        ]
        # Update Expanding Ground Shockwave Rings (Jump with SPACE to clear!)
        alive_rings: list[ShockRing] = []
        for sr in self.shock_rings:
            sr.radius += sr.speed * dt
            if sr.radius >= sr.max_radius:
                continue
            if not sr.hit_done and not self.victory and self.player_pos[1] < sr.height:
                d_xz = math.hypot(self.player_pos[0] - sr.center[0], self.player_pos[2] - sr.center[2])
                if abs(d_xz - sr.radius) < 3.4:
                    sr.hit_done = True
                    self._damage_player(sr.damage, self.player_chest_pos, can_sever=False)
            alive_rings.append(sr)
        self.shock_rings = alive_rings

        # Update Ground Telegraphs (Mines / Cocoon Spikes / Door of Guf Sky Crosses!)
        alive_tg: list[GroundTelegraph] = []
        for tg in self.telegraphs:
            tg.timer -= dt
            if tg.timer <= 0.0:
                if not self.victory:
                    self.sound.play("cross_explosion", 0.25)
                    self.cross_explosions.append(CrossExplosion(tg.pos.copy(), 38.0 if tg.kind == "guf_cross" else 24.0, tg.color, 0.95, 0.95))
                    if math.hypot(self.player_pos[0] - tg.pos[0], self.player_pos[2] - tg.pos[2]) <= tg.radius + 2.5:
                        self._damage_player(tg.damage, self.player_chest_pos, can_sever=(tg.kind == "guf_cross"))
                continue
            alive_tg.append(tg)
        self.telegraphs = alive_tg

        # Update EVA-13 Twin Boomerang Spears (Longinus + Cassius!)
        alive_bs: list[BossSpearProjectile] = []
        for bs in self.boss_spears:
            bs.life -= dt
            if bs.life <= 0.0:
                continue
            bs.spin += dt * 16.0
            # Curve smoothly back toward EVA-13 during second half of flight!
            if bs.life < bs.max_life * 0.48:
                to_boss = normalize(self.angel_core_pos - bs.pos)
                bs.vel = bs.vel + (to_boss * 115.0 - bs.vel) * min(1.0, dt * 4.5)
                bs.direction = normalize(bs.vel)
            bs.pos = bs.pos + bs.vel * dt
            if not bs.hit_done and not self.victory and float(np.linalg.norm(bs.pos - self.player_chest_pos)) < 6.2:
                bs.hit_done = True
                self._damage_player(26.0 * self.diff["dmg_mult"], bs.pos, can_sever=True)
            alive_bs.append(bs)
        self.boss_spears = alive_bs

        alive_p: list[Particle] = []
        for pt in self.particles:
            pt.life -= dt
            if pt.life <= 0.0:
                continue
            pt.vel[1] -= 28.0 * dt
            pt.pos = pt.pos + pt.vel * dt
            if pt.pos[1] < 0.2:
                pt.pos[1] = 0.2
                pt.vel[1] *= -0.35
            alive_p.append(pt)
        self.particles = alive_p

    def _update_camera(self, dt: float) -> None:
        # Soft auto-follow toward Angel when lock-on is active
        if self.lock_on and not self.victory:
            to_a = self.angel_core_pos - self.player_chest_pos
            desired_yaw = math.atan2(-to_a[0], -to_a[2])
            diff = (desired_yaw - self.cam_yaw + math.pi) % (2 * math.pi) - math.pi
            self.cam_yaw += diff * min(1.0, dt * 4.2)

        shake_vec = vec3(0.0, 0.0, 0.0)
        if self.cam_shake > 0.01:
            shake_vec = vec3(
                random.uniform(-1, 1) * self.cam_shake,
                random.uniform(-1, 1) * self.cam_shake,
                random.uniform(-1, 1) * self.cam_shake,
            )

        if self.awaken_anim_timer > 0.0:
            # UNIFIED 4-UNIT HEROIC AWAKENING CUTSCENE CAMERA: Frames FULL EVA + ENTIRE Blazing Golden Halo cleanly!
            prog = 1.0 - (self.awaken_anim_timer / max(self.awaken_anim_dur, 0.01))
            fov = 42.0 + prog * 6.0 if self.awaken_anim_unit == "eva01" else 44.0
            self.proj_mat = mat4_perspective(fov, self.aspect, 0.4, 420.0)
            fwd_b = vec3(math.sin(self.player_yaw), 0.0, math.cos(self.player_yaw))
            side_b = vec3(-fwd_b[2], 0.0, fwd_b[0])
            dist_f = (13.6 + prog * 2.2) if self.awaken_anim_unit in ("eva01", "eva00") else (11.4 + prog * 1.6)
            side_off = (6.8 - prog * 1.2) if self.awaken_anim_unit == "eva00" else (4.6 - prog * 1.4)
            desired = self.player_pos + fwd_b * dist_f + side_b * side_off + vec3(0.0, 5.4 + prog * 1.6, 0.0)
            self.cam_pos = self.cam_pos + (desired - self.cam_pos) * min(1.0, dt * 16.0)
            look_target = self.player_pos + vec3(0.0, 8.2 if self.awaken_anim_unit == "eva01" else 6.4, 0.0)
            self.view_mat = mat4_look_at(self.cam_pos + shake_vec * 0.25, look_target, vec3(0.0, 1.0, 0.0))
            return

        if self.qte_active:
            # STAGE-1 CINEMA CLOSE-UP: Dynamic Boss-Scaled Side-Front Two-Shot framing full EVA + Splitting A.T. Field + Angel!
            p = self.qte_progress
            fov = 42.0 - p * 6.0
            self.proj_mat = mat4_perspective(fov, self.aspect, 0.4, 420.0)
            fwd = vec3(math.sin(self.player_yaw), 0.0, math.cos(self.player_yaw))
            side = vec3(-fwd[2], 0.0, fwd[0])
            is_beast_q = self.beast_mode and self.active_unit == "eva02"
            side_d = max(13.8, self.spec.at_radius + 6.2) - p * 1.2
            eye_h = 6.2 if is_beast_q else 6.8
            desired = self.player_pos + fwd * (4.2 + p * 1.0) + side * side_d + vec3(0.0, eye_h, 0.0)
            self.cam_pos = self.cam_pos + (desired - self.cam_pos) * min(1.0, dt * 16.0)
            look_target = self.player_pos + fwd * max(4.6, self.spec.at_radius * 0.55) + vec3(0.0, 6.2 if is_beast_q else 7.6, 0.0)
            self.view_mat = mat4_look_at(self.cam_pos + shake_vec * 0.45, look_target, vec3(0.0, 1.0, 0.0))
            return

        if self.qte_finisher_timer > 0.0:
            # STAGE-2 CINEMA CLOSE-UP: Boss-Scaled Side-Impact Core-Pierce Rush -> Heroic Slow-Mo Explosion Pullback!
            prog = 1.0 - (self.qte_finisher_timer / max(self.qte_finisher_duration, 0.01))
            fwd = vec3(math.sin(self.player_yaw), 0.0, math.cos(self.player_yaw))
            side = vec3(-fwd[2], 0.0, fwd[0])
            side_d2 = max(15.6, self.spec.at_radius + 7.2)
            mid = self.player_chest_pos * 0.52 + self.angel_core_pos * 0.48
            if prog < 0.36:
                fov = 38.0
                desired = mid + side * side_d2 - fwd * 2.4 + vec3(0.0, 1.0, 0.0)
            else:
                k = (prog - 0.36) / 0.64
                fov = 38.0 + k * 12.0
                desired = mid + side * (side_d2 + 1.5 + k * 6.5) - fwd * (3.2 + k * 3.5) + vec3(0.0, 1.4 + k * 2.0, 0.0)
            self.proj_mat = mat4_perspective(fov, self.aspect, 0.4, 420.0)
            self.cam_pos = self.cam_pos + (desired - self.cam_pos) * min(1.0, dt * 14.0)
            self.view_mat = mat4_look_at(self.cam_pos + shake_vec * 0.45, mid, vec3(0.0, 1.0, 0.0))
            return

        if self.camera_mode == 1 and not self.victory:
            # CAM-01: FIRST-PERSON PERSPECTIVE ("LCL 插入栓主观驾驶舱" — looking straight out through EVA's eyes!)
            fov = 66.0 - self.sniper_zoom * 38.0
            self.proj_mat = mat4_perspective(fov, self.aspect, 0.4, 460.0)
            fwd_eye = normalize(vec3(
                -math.sin(self.cam_yaw) * math.cos(self.cam_pitch),
                -math.sin(self.cam_pitch),
                -math.cos(self.cam_yaw) * math.cos(self.cam_pitch),
            ))
            eye_pos = self.player_pos + vec3(0.0, 10.6, 0.0) + fwd_eye * 1.4
            self.cam_pos = eye_pos
            look_target = self.angel_core_pos if self.lock_on else (eye_pos + fwd_eye * 45.0)
            self.view_mat = mat4_look_at(self.cam_pos + shake_vec * 0.45, look_target, vec3(0.0, 1.0, 0.0))
            return

        if self.camera_mode == 2 and not self.victory:
            # CAM-02A: SECOND-PERSON PILOTING ("驾驶舱迎面凝视视角" — camera faces YOUR EVA front-3/4 as YOU pilot it!)
            self.proj_mat = mat4_perspective(56.0, self.aspect, 0.5, 460.0)
            to_a = self.angel_core_pos - self.player_chest_pos
            to_a_xz = vec3(to_a[0], 0.0, to_a[2])
            fwd_p = normalize(to_a_xz) if float(np.linalg.norm(to_a_xz)) > 0.5 else vec3(0.0, 0.0, -1.0)
            side_p = vec3(-fwd_p[2], 0.0, fwd_p[0])
            desired_cam = self.player_pos + fwd_p * 14.5 + side_p * 7.8 + vec3(0.0, 9.2, 0.0)
            desired_cam[1] = max(3.5, desired_cam[1])
            self.cam_pos = self.cam_pos + (desired_cam - self.cam_pos) * min(1.0, dt * 9.5)
            look_target = self.player_pos + vec3(0.0, 7.8, 0.0)
            self.view_mat = mat4_look_at(self.cam_pos + shake_vec * 0.65, look_target, vec3(0.0, 1.0, 0.0))
            return

        if self.camera_mode == 3 and not self.victory:
            # CAM-02B: SECOND-PERSON ANGEL'S EYE ("使徒凝视视角" — over-the-Angel-shoulder camera watching YOUR EVA!)
            self.proj_mat = mat4_perspective(62.0, self.aspect, 0.6, 460.0)
            to_p = self.player_chest_pos - self.angel_core_pos
            to_p_xz = vec3(to_p[0], 0.0, to_p[2])
            fwd_a = normalize(to_p_xz) if float(np.linalg.norm(to_p_xz)) > 0.5 else vec3(0.0, 0.0, 1.0)
            side_a = vec3(-fwd_a[2], 0.0, fwd_a[0])
            desired_cam = self.angel_core_pos - fwd_a * 17.5 + side_a * 11.5 + vec3(0.0, 7.5, 0.0)
            desired_cam[1] = max(6.5, min(34.0, desired_cam[1]))
            self.cam_pos = self.cam_pos + (desired_cam - self.cam_pos) * min(1.0, dt * 8.5)
            look_target = self.player_chest_pos * 0.78 + self.angel_core_pos * 0.22
            self.view_mat = mat4_look_at(self.cam_pos + shake_vec, look_target, vec3(0.0, 1.0, 0.0))
            return

        # CAM-03: THIRD-PERSON CLASSIC OVER-SHOULDER + Operation Yashima Optical Scope zoom
        fov = 58.0 - self.sniper_zoom * 32.0
        self.proj_mat = mat4_perspective(fov, self.aspect, 0.6, 440.0)

        dist = 24.0 * (1.0 - self.sniper_zoom * 0.68) if not self.victory else 34.0
        pivot = self.player_pos + vec3(0.0, 9.2 + self.sniper_zoom * 1.2, 0.0)
        side_off = vec3(math.cos(self.cam_yaw), 0.0, -math.sin(self.cam_yaw)) * (self.sniper_zoom * 2.8)
        offset = vec3(
            math.sin(self.cam_yaw) * math.cos(self.cam_pitch) * dist,
            math.sin(self.cam_pitch) * dist + 2.5 * (1.0 - self.sniper_zoom * 0.6),
            math.cos(self.cam_yaw) * math.cos(self.cam_pitch) * dist,
        )
        desired_cam = pivot + offset + side_off
        desired_cam[1] = max(2.8, desired_cam[1])
        self.cam_pos = self.cam_pos + (desired_cam - self.cam_pos) * min(1.0, dt * 11.0)

        look_target = self.angel_core_pos if self.victory else (
            pivot * 0.62 + self.angel_core_pos * 0.38 if self.lock_on else pivot - vec3(math.sin(self.cam_yaw), math.sin(self.cam_pitch) * 0.6, math.cos(self.cam_yaw)) * 30.0
        )
        self.view_mat = mat4_look_at(self.cam_pos + shake_vec, look_target, vec3(0.0, 1.0, 0.0))

    # -----------------------------------------------------------------------
    # 3D Rendering
    # -----------------------------------------------------------------------

    def render_3d(self, renderer: Renderer3D) -> None:
        renderer.begin_frame(
            view=self.view_mat,
            proj=self.proj_mat,
            cam_pos=self.cam_pos,
            cam_yaw=self.cam_yaw,
            cam_pitch=self.cam_pitch,
            elapsed=self.elapsed,
            berserk=self.berserk_blend,
            atmosphere=self.map_spec["atmosphere"],
        )

        # 1. Chapter-Specific 1536x1536 UV-Textured Battlefield Ground & Layered Mountain / GeoFront Cavern Backdrop
        ground_mesh = self.env_meshes.get(self.map_spec["ground_key"], self.env_meshes["ground"])
        backdrop_mesh = self.env_meshes.get(self.map_spec["backdrop_key"], self.env_meshes["mountains"])
        renderer.draw_cel_mesh(ground_mesh, np.identity(4, dtype=np.float32), outline_width=0.0, fog_density=0.0036)
        renderer.draw_cel_mesh(backdrop_mesh, np.identity(4, dtype=np.float32), outline_width=0.0, fog_density=0.0042)

        # 2. Iconic Non-Destructible Chapter Landmarks (NERV Pyramid HQ, Viaducts, 20K Power Towers, Inverted Hanging City!)
        fx_props: list[MapProp] = []
        for prop in self.map_props:
            if prop.is_fx:
                fx_props.append(prop)
                continue
            pmesh = self.env_meshes.get(prop.mesh_key)
            if pmesh is None:
                continue
            m_prop = mat4_trs(prop.pos, rot_xyz=prop.rot_xyz, scale=prop.scale)
            renderer.draw_cel_mesh(
                pmesh,
                m_prop,
                tint=prop.tint,
                emissive=prop.emissive,
                outline_width=prop.outline_width,
                fog_density=prop.fog_density,
            )

        # 3. Chapter-Specific Destructible Tactical Cover (Dual Skyscrapers / Yashima Capacitors & Crags / GeoFront Bastions)
        b_fallback = self.env_meshes["building"]
        for b in self.buildings:
            if b.destroyed:
                rmesh = self.env_meshes.get(b.ruined_key, self.env_meshes.get("building_ruined", b_fallback))
                sx = max(b.w * 1.35, b.h * 1.12)
                m = mat4_trs((b.x, -0.35, b.z), rot_xyz=(0.0, b.yaw, 0.0), scale=(sx, b.h, sx))
                renderer.draw_cel_mesh(rmesh, m, tint=b.ruined_tint, outline_width=0.0)
            else:
                cmesh = self.env_meshes.get(b.mesh_key, b_fallback)
                sx = max(b.w * b.width_ratio, b.h * 0.60)
                m = mat4_trs((b.x, -0.5, b.z), rot_xyz=(0.0, b.yaw, 0.0), scale=(sx, b.h, sx))
                out_w = 0.045 if b.mesh_key in ("tokyo3_fortress_tower", "tokyo3_twin_spire", "yashima_capacitor", "basalt_crag", "geofront_bastion") else 0.0
                renderer.draw_cel_mesh(cmesh, m, tint=b.tint, outline_width=out_w)

        # 4. High-Detail Upgraded NERV Umbilical Power Station + Interactive 3D Tactical Gimmicks + Soft Contact Shadows!
        if not self.pylon_destroyed:
            m_pylon = mat4_translate(self.pylon_pos[0], self.pylon_pos[1], self.pylon_pos[2])
            renderer.draw_cel_mesh(self.env_meshes["pylon"], m_pylon, tint=self.map_spec["pylon_tint"], outline_width=0.06)

        # Interactive Elevated Sniper Platforms, N2 Tactical Mines & Subterranean Backup Power Well!
        for pl in self.platforms:
            renderer.draw_cel_mesh(self.env_meshes["tactical_platform"], mat4_trs((pl.x, 0.0, pl.z)), outline_width=0.04)
        for tr in self.n2_traps:
            if tr.armed:
                pulse = 0.5 + 0.5 * math.sin(self.elapsed * 8.0)
                renderer.draw_cel_mesh(self.eva_weapons["n2_bomb"], mat4_trs((tr.pos[0], 1.6, tr.pos[2])), emissive=0.25 + 0.35 * pulse, outline_width=0.05)
                renderer.draw_fx_mesh(self.env_meshes["sphere"], mat4_trs((tr.pos[0], 3.3, tr.pos[2]), scale=(0.9 + 0.3 * pulse,) * 3), color=(1.0, 0.22, 0.16, 0.72), additive=True)
        for nb in self.n2_bombs:
            renderer.draw_cel_mesh(self.eva_weapons["n2_bomb"], mat4_trs(tuple(nb.pos), (self.elapsed * 6.0, self.elapsed * 4.0, 0.0), (0.68, 0.68, 0.68)), emissive=0.55, outline_width=0.04)
        if not self.power_well_used:
            renderer.draw_cel_mesh(self.env_meshes["power_well"], mat4_trs(tuple(self.power_well_pos)), emissive=0.42, outline_width=0.04)
            renderer.draw_fx_mesh(self.env_meshes["cross_pillar"], mat4_trs(tuple(self.power_well_pos), (0, self.elapsed * 1.5, 0), (3.2, 16.0, 3.2)), color=(0.20, 0.96, 0.72, 0.32), additive=True)
        else:
            renderer.draw_cel_mesh(self.env_meshes["power_well"], mat4_trs(tuple(self.power_well_pos)), tint=(0.45, 0.45, 0.50), outline_width=0.03)

        # Soft Contact Ground Shadows beneath EVA, Boss Angel, and Sandbox Sub-Boss!
        eva_sh_a = max(0.12, 0.56 - self.player_pos[1] * 0.025)
        renderer.draw_ground_shadow(self.player_pos[0], self.player_pos[2], 4.8 + self.player_pos[1] * 0.12, alpha=eva_sh_a)
        if not self.victory and self.angel_hp > 0.0:
            ang_sh_a = max(0.14, 0.58 - self.angel_pos[1] * 0.014)
            renderer.draw_ground_shadow(self.angel_pos[0], self.angel_pos[2], self.spec.at_radius * 0.92, alpha=ang_sh_a)
        if self.sub_boss and self.sub_boss["alive"]:
            renderer.draw_ground_shadow(self.sub_boss["pos"][0], self.sub_boss["pos"][2], self.sub_boss["spec"].at_radius * 0.85, alpha=0.45)

        # 3D Skinned Translucent Neon Afterimage Ghost Trails (skip any ghost overlapping EVA's live solid body!)
        g_mesh = self.eva_rig.get_mesh(self.active_unit)
        for g in self.afterimages:
            if float(np.linalg.norm(g.pos - self.player_pos)) < 1.8:
                continue
            gr = g.life / max(g.max_life, 0.01)
            m_g = mat4_trs(tuple(g.pos), (0.0, g.yaw, 0.0))
            renderer.draw_cel_mesh(g_mesh, m_g, tint=g.color, emissive=0.82, outline_width=0.0, alpha=0.32 * gr, bone_mats=g.skin_mats)

        # 5. Overhead 3D High-Voltage Catenary Power Cables (Operation Yashima Grid / Tokyo-3 Dusk / GeoFront Conduits)
        for span in self.power_cables:
            p0 = vec3(*span.start)
            p1 = vec3(*span.end)
            pts = []
            for i in range(11):
                t = i / 10.0
                pt = p0 * (1.0 - t) + p1 * t
                pt[1] -= math.sin(t * math.pi) * span.sag
                pts.append(pt)
            renderer.draw_line_strip(np.array(pts, dtype=np.float32), color=span.color, width=span.width)

        # 4. EVA Articulated Mecha (always visible during Awakening/QTE/Finisher close-ups; hidden only in 1st-person normal play!)
        if self.camera_mode != 1 or self.victory or self.qte_active or self.qte_finisher_timer > 0.0 or self.awaken_anim_timer > 0.0:
            self._render_eva01(renderer)

        # 5. Umbilical Cable (3D glowing catenary tether)
        if self.umbilical_attached and not self.pylon_destroyed:
            back_socket = self.player_pos + vec3(
                -math.sin(self.player_yaw) * 1.4,
                7.0,
                -math.cos(self.player_yaw) * 1.4,
            )
            pylon_top = self.pylon_pos + vec3(0.0, 10.6, 0.0)
            pts = []
            for i in range(18):
                t = i / 17.0
                p = back_socket * (1.0 - t) + pylon_top * t
                sag = math.sin(t * math.pi) * 6.5
                p[1] = max(0.35, p[1] - sag)
                pts.append(p)
            renderer.draw_line_strip(np.array(pts, dtype=np.float32), color=(0.08, 0.08, 0.12, 1.0), width=5.5)
            renderer.draw_line_strip(np.array(pts, dtype=np.float32), color=(1.0, 0.54, 0.10, 0.95), width=2.2)

        # 6. Boss Angel (& optional Sandbox Partner Sub-Boss!)
        if not self.victory and self.angel_hp > 0.0:
            self._render_angel(renderer)
        if self.sub_boss and self.sub_boss["alive"]:
            self._render_sub_boss(renderer)

        # 7. Ramiel / Angel Laser Sightline Warning during charge
        if not self.victory and self.angel_ai_state == "charge_beam":
            pulse = 0.5 + 0.5 * math.sin(self.elapsed * 32.0)
            warn_col = (1.0, 0.15, 0.18, 0.55 + 0.4 * pulse)
            renderer.draw_lines(
                np.array([self.angel_core_pos, self.angel_beam_target], dtype=np.float32),
                color=warn_col,
                width=3.2,
            )

        # 8. A.T. Field Neutralization resonance lightning arcs
        if self.neutralizing and not self.victory:
            for k in range(3):
                pts = []
                for i in range(8):
                    t = i / 7.0
                    p = self.player_chest_pos * (1.0 - t) + self.angel_core_pos * t
                    if 0 < i < 7:
                        jitter = math.sin(self.elapsed * 24.0 + i * 2.1 + k * 3.0) * 1.6
                        p = p + vec3(jitter, math.cos(self.elapsed * 19.0 + i) * 1.2, -jitter)
                    pts.append(p)
                renderer.draw_line_strip(np.array(pts, dtype=np.float32), color=(1.0, 0.72, 0.18, 0.95), width=2.8)

        # 9. Additive VFX: Volumetric Searchlights / Breach Light Shafts, Projectiles, Beams, Cross Explosions, Particles
        for prop in fx_props:
            fmesh = self.env_meshes.get(prop.mesh_key)
            if fmesh is None:
                continue
            # Gentle animated sweep for Midnight Operation Yashima searchlights!
            ry_anim = math.sin(self.elapsed * 0.45 + prop.pos[0] * 0.05) * 0.16 if self.episode_num == 2 else 0.0
            rx, ry, rz = prop.rot_xyz
            m_fx = mat4_trs(prop.pos, rot_xyz=(rx, ry + ry_anim, rz), scale=prop.scale)
            renderer.draw_fx_mesh(fmesh, m_fx, color=prop.fx_color, additive=True)

        sphere = self.env_meshes["sphere"]
        beam_box = self.env_meshes["beam_box"]
        cross_mesh = self.env_meshes["cross_pillar"]

        for p in self.projectiles:
            m = mat4_trs(p.pos, scale=(p.radius, p.radius, p.radius))
            renderer.draw_fx_mesh(sphere, m, color=p.color, additive=True)

        for bm in self.beams:
            seg = bm.end - bm.start
            length = float(np.linalg.norm(seg))
            if length > 0.1:
                ratio = bm.life / max(bm.max_life, 1e-4)
                r = bm.radius * (0.4 + 0.6 * ratio)
                m = mat4_look_direction(bm.start, seg, scale=(r, r, length))
                col = (bm.color[0], bm.color[1], bm.color[2], bm.color[3] * ratio)
                renderer.draw_fx_mesh(beam_box, m, color=col, additive=True)

        for cx in self.cross_explosions:
            ratio = cx.life / max(cx.max_life, 1e-4)
            grow = 1.0 + (1.0 - ratio) * 0.45
            s = cx.scale * grow
            m = mat4_trs(cx.pos, rot_xyz=(0.0, self.elapsed * 0.4, 0.0), scale=(s * 0.55, s, s * 0.55))
            col = (cx.color[0], cx.color[1], cx.color[2], cx.color[3] * min(1.0, ratio * 1.35))
            renderer.draw_fx_mesh(cross_mesh, m, color=col, additive=True)

        for pt in self.particles:
            ratio = pt.life / max(pt.max_life, 1e-4)
            s = pt.size * ratio
            m = mat4_trs(pt.pos, scale=(s, s, s))
            col = (pt.color[0], pt.color[1], pt.color[2], pt.color[3] * ratio)
            renderer.draw_fx_mesh(sphere, m, color=col, additive=True)

        # Render spinning 3D Spear of Longinus (Player) & Boss Boomerang Spears (Longinus / Cassius)!
        for sp in self.spears:
            m_sp = mat4_look_direction(sp.pos, sp.direction) @ mat4_trs((0.0, 0.0, 0.0), rot_xyz=(0.0, 0.0, sp.spin), scale=(1.15, 1.15, 1.15))
            renderer.draw_cel_mesh(self.eva_weapons["longinus"], m_sp, emissive=0.65, outline_width=0.06, outline_color=(0.35, 0.02, 0.05))
        for bs in self.boss_spears:
            m_bs = mat4_look_direction(bs.pos, bs.direction) @ mat4_trs((0.0, 0.0, 0.0), rot_xyz=(0.0, 0.0, bs.spin), scale=(1.25, 1.25, 1.25))
            wkey = "cassius" if bs.is_cassius else "longinus"
            renderer.draw_cel_mesh(self.eva_weapons[wkey], m_bs, emissive=0.78, outline_width=0.05)

        # Render Expanding Ground Shockwave Rings (Jump over!) & Ground Danger Telegraphs!
        for sr in self.shock_rings:
            pts = []
            for k in range(33):
                ang = 2.0 * math.pi * k / 32.0
                pts.append(vec3(sr.center[0] + math.cos(ang) * sr.radius, 0.85, sr.center[2] + math.sin(ang) * sr.radius))
            renderer.draw_line_strip(np.array(pts, dtype=np.float32), color=sr.color, width=5.0)
        for tg in self.telegraphs:
            ratio = 1.0 - (tg.timer / max(tg.max_timer, 0.01))
            pts_out, pts_in = [], []
            for k in range(25):
                ang = 2.0 * math.pi * k / 24.0
                pts_out.append(vec3(tg.pos[0] + math.cos(ang) * tg.radius, 0.55, tg.pos[2] + math.sin(ang) * tg.radius))
                pts_in.append(vec3(tg.pos[0] + math.cos(ang) * tg.radius * ratio, 0.70, tg.pos[2] + math.sin(ang) * tg.radius * ratio))
            renderer.draw_line_strip(np.array(pts_out, dtype=np.float32), color=tg.color, width=3.2)
            renderer.draw_line_strip(np.array(pts_in, dtype=np.float32), color=(1.0, 0.95, 0.75, 0.95), width=2.4)

        # Render 12th Angel Gravity Pull Vortex Streams & EVA-13 RS Hopper Lock Sightlines!
        if self.gravity_pull_timer > 0.0 and not self.victory:
            for k in range(6):
                ang = self.elapsed * 3.0 + k * (math.tau / 6.0)
                p0 = self.angel_core_pos + vec3(math.cos(ang) * 42.0, -4.0, math.sin(ang) * 42.0)
                renderer.draw_lines(np.array([p0, self.angel_core_pos], dtype=np.float32), color=(0.95, 0.14, 0.34, 0.75), width=2.4)
        if self.hopper_attack_timer > 0.0 and not self.victory:
            for hp_pos in self.hopper_targets:
                m_hop = mat4_look_direction(hp_pos, self.player_chest_pos - hp_pos, scale=(1.4, 1.4, 1.4))
                renderer.draw_cel_mesh(self.angel_meshes["eva13_hopper"], m_hop, emissive=0.75, outline_width=0.05)
                if not self.hopper_fired:
                    renderer.draw_lines(np.array([hp_pos, self.player_chest_pos], dtype=np.float32), color=(1.0, 0.18, 0.28, 0.85), width=2.4)

        # 10. Translucent Glowing Octagonal A.T. Fields (plus SPLITTING A.T. FIELD HALVES during Execution QTE!)
        if self.qte_active:
            fwd = vec3(math.sin(self.player_yaw), 0.0, math.cos(self.player_yaw))
            side = vec3(-fwd[2], 0.0, fwd[0])
            is_beast_q = self.beast_mode and self.active_unit == "eva02"
            split = 0.70 + self.qte_progress * 2.85
            base_pt = self.player_chest_pos + fwd * 4.0 + vec3(0.0, -0.4 if is_beast_q else 0.8, 0.0)
            at_c = (0.28, 1.0, 0.44) if is_beast_q else (1.0, 0.54, 0.10)
            arc_c = (0.35, 1.0, 0.52, 0.96) if is_beast_q else (1.0, 0.84, 0.24, 0.95)
            for sgn in (-1.0, 1.0):
                hp = base_pt + side * (sgn * split)
                m_half = mat4_look_direction(hp, fwd, scale=(3.4, 5.2, 1.0))
                renderer.draw_at_field(m_half, self.elapsed * 2.2, intensity=0.68, impact=0.38, color=at_c)
                # Crackling tear lightning directly between EVA's ripping hands/claws & splitting barrier!
                pts = []
                for k in range(7):
                    u = k / 6.0
                    pt = (self.player_chest_pos + side * (sgn * 1.5)) * (1.0 - u) + hp * u
                    if 0 < k < 6:
                        pt = pt + vec3(math.sin(self.elapsed * 42 + k * 2) * 0.45, math.cos(self.elapsed * 38 + k) * 0.45, 0.0)
                    pts.append(pt)
                renderer.draw_line_strip(np.array(pts, dtype=np.float32), color=arc_c, width=3.0)

        if (self.at_active or self.tag_shield_timer > 0.0) and self.awaken_anim_timer <= 0.0 and not self.qte_active and self.qte_finisher_timer <= 0.0:
            fwd = vec3(math.sin(self.player_yaw), 0.0, math.cos(self.player_yaw))
            at_pos = self.player_chest_pos + fwd * 5.2
            at_sz = 8.4 if (self.active_unit == "eva00" or self.tag_shield_timer > 0.0) else 6.8
            m_at = mat4_look_direction(at_pos, fwd, scale=(at_sz, at_sz, 1.0))
            col = (0.34, 0.84, 1.0) if self.tag_shield_timer > 0.0 else ((1.0, 0.22, 0.28) if self.berserk_active else self.unit_spec["at_color"])
            renderer.draw_at_field(m_at, self.elapsed, intensity=0.92, impact=self.at_impact_flash, color=col)

        if not self.victory and self.angel_at > 0.5:
            # Upright non-clipping A.T. Field aligned to exact live S2 Core + bob, clamped near-horizontal so hovering Angels never tilt flat!
            core_vis = self.angel_core_pos + vec3(0.0, self._angel_visual_bob(), 0.0)
            target_pt = self.player_chest_pos if self.camera_mode == 3 else self.cam_pos
            raw_d = target_pt - core_vis
            horiz_len = max(0.01, math.hypot(float(raw_d[0]), float(raw_d[2])))
            clamped_y = max(-0.18, min(0.18, float(raw_d[1]) / horiz_len))
            at_dir = normalize(vec3(float(raw_d[0]) / horiz_len, clamped_y, float(raw_d[2]) / horiz_len))
            s = self.spec.scale
            standoff_map = {1: 6.4 * s, 2: 11.4 * s, 3: 5.8 * s, 4: 7.4 * s, 5: 11.6 * s, 6: 6.8 * s, 7: 6.8 * s, 19: 13.8}
            standoff = standoff_map.get(self.episode_num, self.spec.at_radius * 0.72)
            at_pos = core_vis + at_dir * standoff
            at_scale = self.spec.at_radius * (0.95 + 0.06 * math.sin(self.elapsed * 4.0))
            m_at = mat4_look_direction(at_pos, at_dir, scale=(at_scale, at_scale, 1.0))
            strength = 0.35 + 0.65 * (self.angel_at / max(self.angel_max_at, 1.0))
            at_col = (
                (0.38, 0.72, 1.0) if self.episode_num == 2
                else ((1.0, 0.80, 0.28) if self.episode_num == 7 else (1.0, 0.48, 0.08))
            )
            renderer.draw_at_field(m_at, self.elapsed * 1.2, intensity=strength, impact=self.angel_at_impact, color=at_col)

    def _render_eva01(self, renderer: Renderer3D) -> None:
        """Render authentic 25.5K-tri 78-bone GPU-skinned EVA + Full 3D EVA-02 THE BEAST Anatomical Transformation!"""
        is_beast = self.beast_mode and self.active_unit == "eva02"
        root = mat4_trs(
            (self.player_pos[0], self.player_pos[1], self.player_pos[2]),
            rot_xyz=(0.0, self.player_yaw, 0.0),
            scale=(1.06, 1.02, 1.10) if is_beast else (1.0, 1.0, 1.0),
        )
        tint = (
            (1.42, 0.72, 0.80) if self.hurt_flash > 0.2
            else ((1.14, 1.08, 1.02) if is_beast else ((1.22, 0.86, 1.08) if self.berserk_active else self.hangar_paint_tint))
        )
        out_col = (0.14, 0.96, 0.36) if is_beast else ((0.68, 0.04, 0.10) if self.berserk_active else (0.04, 0.02, 0.07))

        # 1) Authentic 25.5K-tri GPU-Skinned Evangelion (Custom EVA-08 8-Eyed Model + Battle-Damage Scorch + Beast Texture!)
        damaged = self.player_hp <= self.player_max_hp * 0.38
        if damaged and not is_beast and self.hurt_flash <= 0.2:
            tint = (tint[0] * 0.82, tint[1] * 0.76, tint[2] * 0.80)
        eva_mesh = self.eva_rig.get_mesh(self.active_unit)
        old_tex = eva_mesh.texture_id
        eva_mesh.texture_id = self.unit_textures.get("eva02_beast" if is_beast else self.active_unit, old_tex)
        renderer.draw_cel_mesh(
            eva_mesh,
            root,
            tint=tint,
            emissive=0.14 if is_beast else (0.16 if self.berserk_active else 0.0),
            outline_width=0.052 if is_beast else 0.042,
            outline_color=out_col,
            bone_mats=self.eva_anim.skin_mats,
        )
        eva_mesh.texture_id = old_tex
        draw_eva_unit_attachments(
            renderer,
            self.active_unit,
            root,
            self.eva_anim,
            self.eva_weapons,
            tint=tint,
            emissive=0.16 if (self.eva08_barrage_mode or self.aegis_mode) else 0.0,
            beast_mode=is_beast,
        )
        if is_beast:
            head_m = root @ self.eva_anim.get_bone_world_matrix("Head")
            spine_m = root @ self.eva_anim.get_bone_world_matrix("Spine2")
            rh_m = root @ self.eva_anim.get_bone_world_matrix("RightHand")
            lh_m = root @ self.eva_anim.get_bone_world_matrix("LeftHand")
            renderer.draw_cel_mesh(self.eva_weapons["beast_head"], head_m, emissive=0.38, outline_width=0.032, outline_color=(0.08, 0.02, 0.04))
            renderer.draw_cel_mesh(self.eva_weapons["beast_dorsal"], spine_m, emissive=0.58, outline_width=0.035, outline_color=(0.06, 0.35, 0.12))
            renderer.draw_cel_mesh(self.eva_weapons["beast_claw"], rh_m, emissive=0.42, outline_width=0.03)
            renderer.draw_cel_mesh(self.eva_weapons["beast_claw"], lh_m, emissive=0.42, outline_width=0.03)
            if self.knife_swing_timer > 0.0:
                ratio = self.knife_swing_timer / 0.28
                m_arc1 = root @ mat4_trs((0.0, 5.4, 1.4), rot_xyz=(0.24, (1.0 - ratio) * 1.2 - 0.4, 0.38), scale=(1.45, 1.0, 1.45))
                m_arc2 = root @ mat4_trs((0.0, 5.4, 1.4), rot_xyz=(-0.24, -(1.0 - ratio) * 1.2 + 0.4, -0.38), scale=(1.45, 1.0, 1.45))
                renderer.draw_fx_mesh(self.eva_weapons["slash_arc"], m_arc1, color=(0.24, 1.0, 0.44, 0.95 * ratio), additive=True)
                renderer.draw_fx_mesh(self.eva_weapons["slash_arc"], m_arc2, color=(1.0, 0.16, 0.26, 0.90 * ratio), additive=True)
            return

        # 1b) EVA-01 400% PSEUDO-EVOLUTION GOD AWAKENING: Golden Angel Halo + Radiant Light Left Arm + Glowing S2 Chest Core!
        if self.berserk_active and self.active_unit == "eva01":
            # Smoothly bloom Halo, Core & Light Arm during the Awakening cutscene roar (prog >= 0.42)!
            bloom_s = 1.0
            if self.awaken_anim_timer > 0.0 and self.awaken_anim_unit == "eva01":
                a_prog = 1.0 - (self.awaken_anim_timer / max(self.awaken_anim_dur, 0.01))
                bloom_s = max(0.0, min(1.0, (a_prog - 0.40) / 0.32))
            if bloom_s > 0.02:
                head_m = root @ self.eva_anim.get_bone_world_matrix("Head")
                spine_m = root @ self.eva_anim.get_bone_world_matrix("Spine2")
                lfa_m = root @ self.eva_anim.get_bone_world_matrix("LeftForeArm")
                renderer.draw_cel_mesh(self.eva_weapons["god_halo"], head_m @ mat4_trs((0, 0, 0), (0, self.elapsed * 2.4, 0), (bloom_s, bloom_s, bloom_s)), emissive=0.95, outline_width=0.0)
                renderer.draw_cel_mesh(self.eva_weapons["god_core"], spine_m @ mat4_trs((0, 0, 0), scale=(bloom_s, bloom_s, bloom_s)), emissive=0.90, outline_width=0.0)
                renderer.draw_cel_mesh(self.eva_weapons["god_arm"], lfa_m @ mat4_trs((0, 0, 0), scale=(bloom_s, bloom_s, bloom_s)), emissive=0.90, outline_width=0.0, alpha=0.90 * bloom_s)

        # 1c) EVA-00 OPERATION YASHIMA GIANT 3D UPRIGHT ESV ELECTROMAGNETIC SHIELD (locked cleanly to LeftHand; hidden during QTE!)
        if self.active_unit == "eva00" and (self.aegis_mode or self.at_active) and not self.qte_active and self.qte_finisher_timer <= 0.0:
            lh_local = self.eva_anim.get_bone_world_matrix("LeftHand")[:3, 3]
            sh_m = root @ mat4_trs(
                (float(lh_local[0]) + 0.28, max(3.6, float(lh_local[1]) - 1.10), float(lh_local[2]) + 0.16),
                (0.04, 0.16, 0.0),
                (0.78, 0.78, 0.78),
            )
            renderer.draw_cel_mesh(self.eva_weapons["eva00_shield"], sh_m, emissive=0.09 if self.aegis_mode else 0.05, outline_width=0.045)

        # 1d) EVA-08 WILLE TWIN SAKURA-PINK ROTARY GATLING AUTOCANNONS ON BOTH HANDS!
        if self.eva08_barrage_mode and self.active_unit == "eva08":
            rh_m = root @ self.eva_anim.get_bone_world_matrix("RightHand")
            lh_m = root @ self.eva_anim.get_bone_world_matrix("LeftHand")
            renderer.draw_cel_mesh(self.eva_weapons["eva08_twin_gun"], rh_m @ get_weapon_grip_matrix("eva08_twin_gun", left_hand=False), emissive=0.35, outline_width=0.04)
            renderer.draw_cel_mesh(self.eva_weapons["eva08_twin_gun"], lh_m @ get_weapon_grip_matrix("eva08_twin_gun", left_hand=True), emissive=0.35, outline_width=0.04)
            return

        # 2) Live RightHand-locked weapon (N2 Bomb during EVA-00 Awakening throw; hidden during barehanded QTE & EVA-01/02 Roar!)
        if self.qte_active or (self.awaken_anim_timer > 0.0 and self.awaken_anim_unit in ("eva01", "eva02")):
            return
        hand_m = root @ self.eva_anim.get_bone_world_matrix("RightHand")
        if self.awaken_anim_timer > 0.0 and self.awaken_anim_unit == "eva00":
            if not self._awaken_climax_done:
                m_n2 = hand_m @ mat4_trs((0.20, -0.52, 0.20), rot_xyz=(math.pi * 0.42, 0.0, 0.0), scale=(0.44, 0.44, 0.44))
                renderer.draw_cel_mesh(self.eva_weapons["n2_bomb"], m_n2, emissive=0.22, outline_width=0.04)
            return
        if self.spear_throw_timer > 0.28:
            m_wpn = hand_m @ get_weapon_grip_matrix("longinus", scale=0.85)
            renderer.draw_cel_mesh(self.eva_weapons["longinus"], m_wpn, emissive=0.55, outline_width=0.05)
        elif self.sniper_mode:
            m_wpn = hand_m @ get_weapon_grip_matrix("positron")
            renderer.draw_cel_mesh(self.eva_weapons["positron"], m_wpn, emissive=0.15 + self.positron_charge * 0.65, outline_width=0.045)
        elif self.weapon_mode == "knife" or self.knife_swing_timer > 0.0:
            m_wpn = hand_m @ get_weapon_grip_matrix("knife")
            renderer.draw_cel_mesh(
                self.eva_weapons["knife"],
                m_wpn,
                emissive=0.68 if self.knife_swing_timer > 0.0 else 0.34,
                outline_width=0.04,
            )
            if self.knife_swing_timer > 0.0:
                ratio = self.knife_swing_timer / 0.32
                m_arc = root @ mat4_trs((0.0, 6.8, 0.8), rot_xyz=(0.12, (1.0 - ratio) * 1.1 - 0.35, 0.20), scale=(1.25, 1.25, 1.25))
                arc_col = (1.0, 0.20, 0.28, 0.92 * ratio) if (self.berserk_active or self.active_unit == "eva02") else (1.0, 0.68, 0.18, 0.92 * ratio)
                renderer.draw_fx_mesh(self.eva_weapons["slash_arc"], m_arc, color=arc_col, additive=True)
        elif not self.at_active:
            wpn_key = "eva08_twin_gun" if self.active_unit == "eva08" else "rifle"
            m_wpn = hand_m @ get_weapon_grip_matrix(wpn_key)
            renderer.draw_cel_mesh(self.eva_weapons[wpn_key], m_wpn, outline_width=0.045)

    def _update_sub_boss(self, dt: float) -> None:
        sb = self.sub_boss
        if not sb or not sb["alive"]:
            return
        sb["hurt"] = max(0.0, sb["hurt"] - dt * 4.0)
        to_p = vec3(self.player_pos[0] - sb["pos"][0], 0.0, self.player_pos[2] - sb["pos"][2])
        d = float(np.linalg.norm(to_p))
        if d > 0.2:
            dir_p = to_p / d
            sb["yaw"] = math.atan2(dir_p[0], dir_p[2])
            if d > 34.0:
                sb["pos"][0] += dir_p[0] * 14.0 * dt
                sb["pos"][2] += dir_p[2] * 14.0 * dt
        sb["atk_cd"] -= dt
        if sb["atk_cd"] <= 0.0:
            sb["atk_cd"] = 3.2 * self.diff["pace"]
            orig = sb["pos"] + vec3(0.0, sb["spec"].core_offset_y * sb["spec"].scale, 0.0)
            aim = normalize(self.player_chest_pos - orig)
            self.sound.play("barrage_fire", 0.2)
            for k in (-1, 0, 1):
                ang = k * 0.14
                ca, sa = math.cos(ang), math.sin(ang)
                dv = normalize(vec3(aim[0] * ca - aim[2] * sa, aim[1], aim[0] * sa + aim[2] * ca))
                self.projectiles.append(Projectile(orig.copy(), dv * 66.0, False, 16.0 * self.diff["dmg_mult"], 2.0, (1.0, 0.34, 0.18, 0.96), 3.0))

    def _render_sub_boss(self, renderer: Renderer3D) -> None:
        sb = self.sub_boss
        if not sb or not sb["alive"]:
            return
        ep = sb["ep"]
        s = sb["spec"].scale * 0.92
        tint = (1.6, 0.65, 0.65) if sb["hurt"] > 0.2 else (1.0, 0.95, 1.05)
        pos = sb["pos"]
        if ep == 19 and self.tomori_boss_rig is not None:
            from src.penpen_mode import draw_tomori_penguin_rig
            draw_tomori_penguin_rig(
                renderer, {"tomori_rig": self.tomori_boss_rig}, pos,
                body_rot=(0.0, sb["yaw"], math.sin(self.elapsed * 3.0) * 0.08),
                wing_l_rot=(0.0, 0.0, 0.35 + math.sin(self.elapsed * 4.0) * 0.25),
                wing_r_rot=(0.0, 0.0, -0.35 - math.sin(self.elapsed * 4.0) * 0.25),
                expr="happy", scale=9.8,
            )
        elif ep == 2:
            m_sb = mat4_trs(pos, (0.0, self.elapsed * 1.4, 0.0), (s, s, s))
            renderer.draw_cel_mesh(self.angel_meshes["ramiel"], m_sb, tint=tint, emissive=0.25, outline_width=0.10)
            if is_ahoge_filter_active():
                draw_tomori_ahoge_accessory(renderer, mat4_trs(pos, (0.0, sb["yaw"], 0.0), (s, s, s)), self.eva_weapons, scale=2.6, y_offset=10.22, ribbon_offset=(0.0, -3.4, 5.95), elapsed=self.elapsed)
        elif ep == 4:
            m_sb = mat4_trs(pos, (0.0, sb["yaw"], 0.0), (s, s, s))
            renderer.draw_cel_mesh(self.angel_meshes["zeruel_body"], m_sb, tint=tint, outline_width=0.07)
            if is_ahoge_filter_active():
                draw_tomori_ahoge_accessory(renderer, m_sb, self.eva_weapons, scale=2.2, y_offset=13.15, ribbon_offset=(0.0, 9.75, 2.85), elapsed=self.elapsed)
        elif ep == 5:
            m_sb = mat4_trs(pos, (0.0, self.elapsed * 1.2, 0.0), (s, s, s))
            renderer.draw_cel_mesh(self.angel_meshes["twelfth_body"], m_sb, tint=tint, emissive=0.30, outline_width=0.06)
            if is_ahoge_filter_active():
                draw_tomori_ahoge_accessory(renderer, mat4_trs(pos, (0.0, sb["yaw"], 0.0), (s, s, s)), self.eva_weapons, scale=2.5, y_offset=5.0, ribbon_offset=(0.0, -1.8, 7.1), elapsed=self.elapsed)
        elif ep in (3, 6, 7):
            tex_k = "boss_eva03" if ep == 3 else ("boss_eva13" if ep == 6 else "boss_anti")
            old_t = self.eva_rig.mesh.texture_id
            self.eva_rig.mesh.texture_id = self.unit_textures.get(tex_k, old_t)
            m_sb = mat4_trs(pos, (0.0, sb["yaw"], 0.0), (s, s, s))
            renderer.draw_cel_mesh(self.eva_rig.mesh, m_sb, tint=tint, outline_width=0.044, bone_mats=self.boss_eva_anim.skin_mats)
            self.eva_rig.mesh.texture_id = old_t
            if is_ahoge_filter_active():
                hm = m_sb @ self.boss_eva_anim.get_bone_world_matrix("Head")
                draw_tomori_ahoge_accessory(renderer, hm, self.eva_weapons, scale=1.18, y_offset=1.12, ribbon_offset=(0.0, -0.46, 0.65), elapsed=self.elapsed)
        else:
            m_sb = mat4_trs((pos[0], pos[1] + 7.0 * s, pos[2]), (0.0, sb["yaw"], 0.0), (s, s, s))
            renderer.draw_cel_mesh(self.angel_meshes["sachiel_torso"], m_sb, tint=tint, outline_width=0.07)
            if is_ahoge_filter_active():
                draw_tomori_ahoge_accessory(renderer, m_sb, self.eva_weapons, scale=2.1, y_offset=7.85, ribbon_offset=(0.0, 4.75, 2.25), elapsed=self.elapsed)

    def _render_angel(self, renderer: Renderer3D) -> None:
        s = self.spec.scale
        tint = (1.65, 0.62, 0.62) if self.angel_hurt_flash > 0.2 else (1.0, 1.0, 1.0)
        emissive = 0.42 if self.angel_ai_state == "charge_beam" else (0.18 if self.episode_num == 2 else 0.05)

        if self.episode_num == 1:
            # AUTHENTIC 4TH ANGEL: SACHIEL (Articulated stalking hips + bending knees + swinging arms + Light Spears!)
            st = self.angel_stride
            sin_s, cos_s = math.sin(st), math.cos(st)
            bob = abs(cos_s) * 0.45
            hip_y = 6.95 * s
            root = mat4_trs(
                (self.angel_pos[0], self.angel_pos[1] + hip_y + bob, self.angel_pos[2]),
                rot_xyz=(0.08, self.angel_yaw, sin_s * 0.04),
                scale=(s, s, s),
            )
            renderer.draw_cel_mesh(self.angel_meshes["sachiel_torso"], root, tint=tint, emissive=emissive, outline_width=0.08)

            # Articulated Stalking Legs (Left & Right thighs + bending knees!)
            for side, ph in ((1.0, st), (-1.0, st + math.pi)):
                ps, pc = math.sin(ph), math.cos(ph)
                hip_rx = -ps * 0.52 - 0.08
                knee_rx = max(0.0, -pc) * 0.78 + 0.16
                m_thigh = root @ mat4_trs((side * 1.15, -0.1, 0.0), rot_xyz=(hip_rx, 0.0, 0.0))
                renderer.draw_cel_mesh(self.angel_meshes["sachiel_thigh"], m_thigh, tint=tint, outline_width=0.07)
                m_shin = m_thigh @ mat4_trs((0.0, -3.15, 0.15), rot_xyz=(knee_rx, 0.0, 0.0))
                renderer.draw_cel_mesh(self.angel_meshes["sachiel_shin"], m_shin, tint=tint, outline_width=0.07)

            # Articulated Sachiel Arms (raised forward with glowing crimson Light Spears during attacks!)
            attacking = self.angel_ai_state in ("charge_beam", "barrage", "lunge_windup", "lunge_dash")
            for side, ph in ((1.0, st + math.pi), (-1.0, st)):
                arm_rx = -1.25 if attacking else (-math.sin(ph) * 0.42 - 0.18)
                arm_rz = side * (0.28 if attacking else 0.16)
                m_arm = root @ mat4_trs((side * 3.25, 5.25, 0.05), rot_xyz=(arm_rx, 0.0, arm_rz))
                renderer.draw_cel_mesh(self.angel_meshes["sachiel_arm"], m_arm, tint=tint, outline_width=0.07)
                if attacking or self.angel_phase2:
                    m_spear = m_arm @ mat4_trs((0.0, -5.8, 0.65), rot_xyz=(math.pi, 0.0, 0.0))
                    renderer.draw_fx_mesh(self.angel_meshes["sachiel_spear"], m_spear, color=(1.0, 0.14, 0.24, 0.90), additive=True)

        elif self.episode_num == 2:
            # AUTHENTIC 6TH ANGEL: RAMIEL (Mirror-beveled sapphire octahedron + 8 morphing petals + inner S2 core!)
            m = mat4_trs(self.angel_pos, rot_xyz=(0.0, self.angel_spin, 0.0), scale=(s, s, s))
            renderer.draw_cel_mesh(
                self.angel_meshes["ramiel"],
                m,
                tint=tint,
                emissive=emissive,
                outline_width=0.14,
                outline_color=(0.04, 0.12, 0.28),
            )
            ps = s * (1.0 + self.angel_petal_spread * 0.50)
            m_petals = mat4_trs(self.angel_pos, rot_xyz=(0.0, -self.angel_spin * 1.4, 0.0), scale=(ps, ps, ps))
            renderer.draw_cel_mesh(
                self.angel_meshes["ramiel_petals"],
                m_petals,
                tint=(1.1, 1.25, 1.55),
                emissive=0.38 + self.angel_petal_spread * 0.45,
                outline_width=0.09,
            )
            if self.angel_petal_spread > 0.12 or self.angel_at <= 0.5:
                m_core = mat4_trs(self.angel_pos, scale=(s * 1.35, s * 1.35, s * 1.35))
                renderer.draw_cel_mesh(self.angel_meshes["s2_core"], m_core, emissive=0.95, outline_width=0.0)

        elif self.episode_num == 3:
            # AUTHENTIC 9TH ANGEL: BARDIEL / CORRUPTED EVA-03 — REAL 25.5K-tri 78-Bone GPU-Skinned EVA-03 + Elastic Tendrils!
            root = mat4_trs(
                (self.angel_pos[0], self.angel_pos[1], self.angel_pos[2]),
                rot_xyz=(0.0, self.angel_yaw, 0.0),
                scale=(s, s, s),
            )
            old_tex = self.eva_rig.mesh.texture_id
            self.eva_rig.mesh.texture_id = self.unit_textures.get("boss_eva03", old_tex)
            renderer.draw_cel_mesh(
                self.eva_rig.mesh, root, tint=tint, emissive=0.06 + emissive * 0.4,
                outline_width=0.045, outline_color=(0.32, 0.04, 0.14), bone_mats=self.boss_eva_anim.skin_mats,
            )
            self.eva_rig.mesh.texture_id = old_tex
            # Bone-locked corrupted black-violet Angelic mycelium tendrils erupting from Spine2 (stretch 3.4x during Whip!)
            chest_m = root @ self.boss_eva_anim.get_bone_world_matrix("Spine2")
            z_sc = 1.0 + self.whip_stretch
            m_tend = chest_m @ mat4_trs((0.0, 0.0, 0.0), scale=(1.0, 1.0, z_sc))
            renderer.draw_cel_mesh(self.angel_meshes["bardiel_tendrils"], m_tend, tint=tint, emissive=0.32 if self.whip_stretch > 0.2 else 0.12, outline_width=0.04)

        elif self.episode_num == 4:
            # AUTHENTIC 10TH ANGEL: ZERUEL (Monolithic armored skull titan + undulating Razor Paper-Ribbon Arms!)
            hover_bob = math.sin(self.elapsed * 2.2) * 0.75
            m = mat4_trs(
                (self.angel_pos[0], self.angel_pos[1] + hover_bob, self.angel_pos[2]),
                rot_xyz=(0.0, self.angel_yaw, 0.0),
                scale=(s, s, s),
            )
            renderer.draw_cel_mesh(self.angel_meshes["zeruel_body"], m, tint=tint, emissive=emissive, outline_width=0.08)

            lashing = self.angel_ai_state in ("charge_beam", "barrage", "lunge_windup", "lunge_dash")
            for side in (-1.0, 1.0):
                wave_y = math.sin(self.elapsed * (7.5 if lashing else 3.2) + side) * (0.45 if lashing else 0.22)
                wave_x = math.cos(self.elapsed * (6.2 if lashing else 2.6) + side) * 0.28
                stretch_z = 1.65 if lashing else 1.0
                m_rib = m @ mat4_trs(
                    (side * 4.8, 8.2, 0.5),
                    rot_xyz=(wave_x, side * 0.35 + wave_y, 0.0),
                    scale=(1.0, 1.0, stretch_z),
                )
                renderer.draw_cel_mesh(self.angel_meshes["zeruel_ribbon"], m_rib, tint=tint, emissive=0.25 if lashing else 0.08, outline_width=0.05)

        elif self.episode_num == 5:
            # AUTHENTIC 12TH ANGEL: Coiled Obsidian-Crimson Ribbon Cocoon + Counter-Rotating Mark.06 Halo Ring!
            m_body = mat4_trs(self.angel_pos, rot_xyz=(math.sin(self.elapsed) * 0.25, self.angel_spin, 0.0), scale=(s, s, s))
            renderer.draw_cel_mesh(self.angel_meshes["twelfth_body"], m_body, tint=tint, emissive=0.28 + emissive, outline_width=0.07)
            m_ring = mat4_trs(self.angel_pos, rot_xyz=(0.0, -self.angel_spin * 1.45, math.cos(self.elapsed) * 0.18), scale=(s * 1.12, s * 1.12, s * 1.12))
            renderer.draw_cel_mesh(self.angel_meshes["twelfth_ring"], m_ring, tint=(1.1, 0.95, 1.05), emissive=0.55, outline_width=0.05)

        elif self.episode_num == 6:
            # AUTHENTIC 13TH ANGEL: AWAKENED EVA-13 — REAL 25.5K-tri 78-Bone FBX + 4-Eyed Horn Crown + 2nd Lower Arms + Double Halo + Longinus & Cassius + 4 RS Hoppers!
            hover_bob = math.sin(self.elapsed * 1.9) * 0.9
            root = mat4_trs(
                (self.angel_pos[0], self.angel_pos[1] + hover_bob, self.angel_pos[2]),
                rot_xyz=(0.0, self.angel_yaw, 0.0),
                scale=(s, s, s),
            )
            old_tex = self.eva_rig.mesh.texture_id
            self.eva_rig.mesh.texture_id = self.unit_textures.get("boss_eva13", old_tex)
            renderer.draw_cel_mesh(
                self.eva_rig.mesh, root, tint=tint, emissive=0.14 + emissive * 0.45,
                outline_width=0.044, outline_color=(0.14, 0.04, 0.28), bone_mats=self.boss_eva_anim.skin_mats,
            )
            self.eva_rig.mesh.texture_id = old_tex

            # Bone-locked EVA-13 Twin Horns + 4 Glowing Eyes on Head!
            head_m = root @ self.boss_eva_anim.get_bone_world_matrix("Head")
            renderer.draw_cel_mesh(self.angel_meshes["eva13_head_crest"], head_m, emissive=0.72, outline_width=0.03)
            # Bone-locked Split Sternum Core + SECOND PAIR OF LOWER ARMS on Spine2!
            chest_m = root @ self.boss_eva_anim.get_bone_world_matrix("Spine2")
            renderer.draw_cel_mesh(self.angel_meshes["eva13_lower_arms"], chest_m, tint=tint, emissive=0.28, outline_width=0.04)
            # Twin Majestic Spears locked directly into EVA-13's RightHand (Longinus) & LeftHand (Cassius)!
            rh_m = root @ self.boss_eva_anim.get_bone_world_matrix("RightHand")
            lh_m = root @ self.boss_eva_anim.get_bone_world_matrix("LeftHand")
            renderer.draw_cel_mesh(self.eva_weapons["longinus"], rh_m @ mat4_trs((0.0, -0.3, 0.2), rot_xyz=(math.pi * 0.5, 0.12, 0.0), scale=(0.82, 0.82, 0.82)), emissive=0.65, outline_width=0.035)
            renderer.draw_cel_mesh(self.eva_weapons["cassius"], lh_m @ mat4_trs((0.0, -0.3, 0.2), rot_xyz=(math.pi * 0.5, -0.12, 0.0), scale=(0.82, 0.82, 0.82)), emissive=0.70, outline_width=0.035)
            # Double Spinning Golden-Red Door of Guf Halo above EVA-13's Crown!
            m_halo = root @ mat4_trs((0.0, 0.8, -0.4), rot_xyz=(0.16, self.elapsed * 1.6, 0.0), scale=(0.88, 0.88, 0.88))
            renderer.draw_cel_mesh(self.angel_meshes["eva13_halo"], m_halo, emissive=0.92, outline_width=0.0)
            # 4 Orbiting RS Hopper Shields (unless currently deployed around player in funnel attack!)
            if self.hopper_attack_timer <= 0.0:
                for k in range(4):
                    ang = self.elapsed * 2.1 + k * math.pi * 0.5
                    hx, hz = math.cos(ang) * 7.8, math.sin(ang) * 7.8
                    hy = 7.4 + math.sin(self.elapsed * 3.0 + k) * 1.4
                    m_hop = root @ mat4_trs((hx, hy, hz), rot_xyz=(0.0, -ang + math.pi * 0.5, 0.0), scale=(0.78, 0.78, 0.78))
                    renderer.draw_cel_mesh(self.angel_meshes["eva13_hopper"], m_hop, emissive=0.52, outline_width=0.04)

        elif self.episode_num == 19 and self.tomori_boss_rig is not None:
            # SECRET 19TH ANGEL: 40-METER GIANT TAKAMATSU TOMORI PENGUIN (exact user 企鹅高松灯.blend!)
            from src.penpen_mode import draw_tomori_penguin_rig
            is_kick = (self.angel_ai_state == "lunge_dash")
            bob = abs(math.sin(self.elapsed * 4.6)) * 1.4 if not is_kick else 5.5
            sw = math.sin(self.elapsed * 4.6)
            body_rx = -1.12 if is_kick else (0.12 * math.sin(self.elapsed * 2.3))
            body_rz = 0.16 if is_kick else (sw * 0.11)
            wing_l = (-0.5, 0.0, 0.95) if is_kick else (-0.25, 0.0, 0.32 + abs(sw) * 0.28)
            wing_r = (-0.5, 0.0, -0.95) if is_kick else (-0.25, 0.0, -0.32 - abs(sw) * 0.28)
            draw_tomori_penguin_rig(
                renderer,
                {"tomori_rig": self.tomori_boss_rig},
                vec3(self.angel_pos[0], self.angel_pos[1] + bob, self.angel_pos[2]),
                body_rot=(body_rx, self.angel_yaw, body_rz),
                head_rot=(0.08 * sw, 0.0, -sw * 0.12),
                wing_l_rot=wing_l,
                wing_r_rot=wing_r,
                expr=self.tomori_expr,
                scale=11.5,
            )

        else:
            # AUTHENTIC FINAL BOSS (EP 7): ANTI-UNIVERSE IMAGINARY EVA-13 / GENDO — REAL 25.5K-tri 78-Bone White-Gold FBX + Gendo Visor + Cathedral Wings + Golgotha Rings + Twin Spears!
            root = mat4_trs(
                (self.angel_pos[0], self.angel_pos[1], self.angel_pos[2]),
                rot_xyz=(0.0, self.angel_yaw, 0.0),
                scale=(s, s, s),
            )
            old_tex = self.eva_rig.mesh.texture_id
            self.eva_rig.mesh.texture_id = self.unit_textures.get("boss_anti", old_tex)
            renderer.draw_cel_mesh(
                self.eva_rig.mesh, root, tint=tint, emissive=0.22 + emissive * 0.45,
                outline_width=0.044, outline_color=(0.42, 0.24, 0.06), bone_mats=self.boss_eva_anim.skin_mats,
            )
            self.eva_rig.mesh.texture_id = old_tex

            head_m = root @ self.boss_eva_anim.get_bone_world_matrix("Head")
            renderer.draw_cel_mesh(self.angel_meshes["anti_head_visor"], head_m, emissive=0.88, outline_width=0.03)
            chest_m = root @ self.boss_eva_anim.get_bone_world_matrix("Spine2")
            renderer.draw_cel_mesh(self.angel_meshes["anti_wings"], chest_m, emissive=0.72, outline_width=0.03)
            rh_m = root @ self.boss_eva_anim.get_bone_world_matrix("RightHand")
            lh_m = root @ self.boss_eva_anim.get_bone_world_matrix("LeftHand")
            renderer.draw_cel_mesh(self.eva_weapons["longinus"], rh_m @ mat4_trs((0.0, -0.3, 0.2), rot_xyz=(math.pi * 0.5, 0.0, 0.0), scale=(0.86, 0.86, 0.86)), emissive=0.72, outline_width=0.035)
            renderer.draw_cel_mesh(self.eva_weapons["cassius"], lh_m @ mat4_trs((0.0, -0.3, 0.2), rot_xyz=(math.pi * 0.5, 0.0, 0.0), scale=(0.86, 0.86, 0.86)), emissive=0.80, outline_width=0.035)
            m_rings = root @ mat4_trs((0.0, 7.2, 0.0), rot_xyz=(self.elapsed * 0.65, self.elapsed * 1.15, self.elapsed * 0.45), scale=(0.85, 0.85, 0.85))
            renderer.draw_cel_mesh(self.angel_meshes["anti_rings"], m_rings, emissive=0.92, outline_width=0.0)

        # Global V5 Easter Egg Filter: mount Tomori Penguin ahoge + Haneoka bow flush onto EVERY Angel's exact live head/bob/crown!
        if is_ahoge_filter_active() and self.episode_num != 19:
            ahoge_m = self.eva_weapons.get("tomori_ahoge")
            rib_m = self.eva_weapons.get("tomori_ribbon")
            wob_z = math.sin(self.elapsed * 5.2) * 0.14
            wob_x = math.cos(self.elapsed * 3.8) * 0.08
            rb_rz = math.sin(self.elapsed * 2.6) * 0.05
            if self.episode_num == 1:
                # Attached directly in Sachiel's tilted/bobbing torso space (`root`)!
                if ahoge_m is not None:
                    renderer.draw_cel_mesh(ahoge_m, root @ mat4_trs((0.0, 7.85, 0.96), (wob_x, 0.0, wob_z), (2.2, 2.2, 2.2)), emissive=0.18, outline_width=0.04, outline_color=(0.14, 0.18, 0.26))
                if rib_m is not None:
                    renderer.draw_cel_mesh(rib_m, root @ mat4_trs((0.0, 4.75, 2.25), (0.0, 0.0, rb_rz), (1.9, 1.9, 1.9)), emissive=0.22, outline_width=0.035, outline_color=(0.24, 0.04, 0.08))
            elif self.episode_num == 2:
                # Ramiel: apex ahoge + ribbon flush on lower-front sapphire facet facing player
                base_r = mat4_trs(self.angel_pos, (0.0, self.angel_yaw, 0.0), (s, s, s))
                if ahoge_m is not None:
                    renderer.draw_cel_mesh(ahoge_m, base_r @ mat4_trs((0.0, 10.22, 0.0), (wob_x, 0.0, wob_z), (2.8, 2.8, 2.8)), emissive=0.18, outline_width=0.04, outline_color=(0.14, 0.18, 0.26))
                if rib_m is not None:
                    renderer.draw_cel_mesh(rib_m, base_r @ mat4_trs((0.0, -3.4, 5.95), (0.38, 0.0, rb_rz), (2.6, 2.6, 2.6)), emissive=0.22, outline_width=0.035, outline_color=(0.24, 0.04, 0.08))
            elif self.episode_num == 3:
                hm = root @ self.boss_eva_anim.get_bone_world_matrix("Head")
                draw_tomori_ahoge_accessory(renderer, hm, self.eva_weapons, scale=1.18, y_offset=1.05, ribbon_offset=(0.0, -0.46, 0.62), elapsed=self.elapsed)
            elif self.episode_num == 4:
                # Attached directly in Zeruel's bobbing torso space (`m`)!
                if ahoge_m is not None:
                    renderer.draw_cel_mesh(ahoge_m, m @ mat4_trs((0.0, 13.15, 1.85), (wob_x, 0.0, wob_z), (2.3, 2.3, 2.3)), emissive=0.18, outline_width=0.04, outline_color=(0.14, 0.18, 0.26))
                if rib_m is not None:
                    renderer.draw_cel_mesh(rib_m, m @ mat4_trs((0.0, 9.75, 2.85), (0.0, 0.0, rb_rz), (2.2, 2.2, 2.2)), emissive=0.22, outline_width=0.035, outline_color=(0.24, 0.04, 0.08))
            elif self.episode_num == 5:
                # 12th Angel: ahoge flush on top of cocoon (`+5.0 * s`, not sky-floating!), ribbon on front
                base_12 = mat4_trs(self.angel_pos, (0.0, self.angel_yaw, 0.0), (s, s, s))
                if ahoge_m is not None:
                    renderer.draw_cel_mesh(ahoge_m, base_12 @ mat4_trs((0.0, 5.0, 0.0), (wob_x, 0.0, wob_z), (2.7, 2.7, 2.7)), emissive=0.18, outline_width=0.04, outline_color=(0.14, 0.18, 0.26))
                if rib_m is not None:
                    renderer.draw_cel_mesh(rib_m, base_12 @ mat4_trs((0.0, -1.8, 7.1), (0.0, 0.0, rb_rz), (2.4, 2.4, 2.4)), emissive=0.22, outline_width=0.035, outline_color=(0.24, 0.04, 0.08))
            elif self.episode_num == 6:
                # Uses `head_m` which ALREADY includes `hover_bob` from `root`!
                draw_tomori_ahoge_accessory(renderer, head_m, self.eva_weapons, scale=1.18, y_offset=1.20, ribbon_offset=(0.0, -0.46, 0.65), elapsed=self.elapsed)
            else:
                # Episode 7 Anti-Universe EVA-13: uses live `head_m`!
                draw_tomori_ahoge_accessory(renderer, head_m, self.eva_weapons, scale=1.18, y_offset=1.12, ribbon_offset=(0.0, -0.46, 0.65), elapsed=self.elapsed)
