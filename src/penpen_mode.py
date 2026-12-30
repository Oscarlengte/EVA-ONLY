"""PEN2 Misato's 3LDK Condo Stealth Minigame + 3D Caught Cutscenes + BV1GPAJzAEUG Tomori Penguin Dance Easter Egg!"""

from __future__ import annotations

from dataclasses import dataclass
import math
import random
import numpy as np
import pygame

from src.audio import SoundEngine
from src.config import (
    HUD_AMBER,
    HUD_AMBER_BRIGHT,
    HUD_CYAN,
    HUD_GREEN,
    HUD_RED,
    HUD_WHITE,
    WINDOW_HEIGHT,
    WINDOW_WIDTH,
)
from src.engine3d import Renderer3D
from src.hud import draw_hex_polygon, load_eva_font
from src.i18n import tr
from src.input_sys import ActionInput, SCAN_E, SCAN_N, SCAN_SPACE, SCAN_T
from src.math3d import mat4_look_at, mat4_perspective, mat4_trs, normalize, project_to_screen, vec3
from src.penpen_models import build_penpen_and_tomori_assets, compute_skin_matrices


@dataclass
class AptItem:
    kind: str  # "beer" | "remote" | "tomori_stone" | "tomori_bandaid" | "tomori_notebook"
    pos: np.ndarray
    label: str
    collected: bool = False
    is_relic: bool = False
    respawn_t: float = 0.0


@dataclass
class PatrolNPC:
    name: str
    rig_key: str  # "misato_rig" | "asuka_rig"
    waypoints: list[tuple[float, float]]
    wp_idx: int
    pos: np.ndarray
    yaw: float
    speed: float
    vision_range: float
    vision_half_angle: float
    alert_msg: str
    color: tuple[float, float, float, float]


@dataclass
class DanmakuItem:
    text: str
    x: float
    y: float
    speed: float
    color: tuple[int, int, int]


def draw_penpen_rig(
    renderer: Renderer3D,
    assets: dict,
    pos: np.ndarray,
    body_rot: tuple[float, float, float] = (0.0, 0.0, 0.0),
    head_rot: tuple[float, float, float] = (0.0, 0.0, 0.0),
    wing_l_rz: float = 0.22,
    wing_r_rz: float = -0.22,
    wing_l_rx: float = 0.0,
    wing_r_rx: float = 0.0,
    foot_l_rx: float = 0.0,
    foot_r_rx: float = 0.0,
    scale: float = 1.0,
) -> None:
    """Render GPU-skinned authentic 3D EVA Pen Pen (6-bone rig: body, head, wing_l/r, foot_l/r)."""
    rig = assets["penpen_rig"]
    root = mat4_trs((float(pos[0]), float(pos[1]), float(pos[2])), body_rot, (scale, scale, scale))
    local_rots = {
        1: head_rot,
        2: (wing_l_rx, 0.0, max(-0.2, wing_l_rz - 0.18)),
        3: (wing_r_rx, 0.0, min(0.2, wing_r_rz + 0.18)),
        4: (foot_l_rx, 0.0, 0.0),
        5: (foot_r_rx, 0.0, 0.0),
    }
    bone_mats = compute_skin_matrices(rig["bone_parents"], rig["bone_heads"], local_rots)
    renderer.draw_cel_mesh(rig["main_mesh"], root, tint=(0.74, 0.74, 0.76), emissive=0.0, outline_width=0.018, bone_mats=bone_mats)
    renderer.draw_cel_mesh(rig["acc_mesh"], root, tint=(0.90, 0.90, 0.90), emissive=0.0, outline_width=0.012, bone_mats=bone_mats)
    renderer.draw_cel_mesh(rig["tag_mesh"], root, tint=(0.82, 0.82, 0.84), emissive=0.0, outline_width=0.0, bone_mats=bone_mats)


def draw_patrol_char_rig(
    renderer: Renderer3D,
    rig: dict,
    pos: np.ndarray,
    yaw: float,
    walk_phase: float = 0.0,
    pose_mode: str = "walk",
    pose_t: float = 0.0,
    scale: float = 1.0,
) -> None:
    """Render 6-bone GPU-skinned anime Misato / Asuka with walk cycle & expressive comic caught poses."""
    pitch = 0.0
    roll = 0.0
    local_rots: dict[int, tuple[float, float, float]] = {}

    if pose_mode == "walk":
        sw = math.sin(walk_phase)
        local_rots = {
            1: (0.04, math.sin(walk_phase * 0.5) * 0.14, 0.0),  # subtle head scan
            2: (sw * 0.24, 0.0, 0.05),
            3: (-sw * 0.24, 0.0, -0.05),
            4: (-sw * 0.28, 0.0, 0.0),
            5: (sw * 0.28, 0.0, 0.0),
        }
    elif pose_mode == "misato_hug":
        # Misato leans forward & scoops Pen Pen up into a big affectionate hug!
        k = min(1.0, pose_t / 0.45)
        pitch = 0.24 * k
        local_rots = {
            1: (-0.18 * k, math.sin(pose_t * 5.0) * 0.12, 0.06 * k),
            2: (-0.52 * k, -0.26 * k, 0.16 * k),
            3: (-0.52 * k, 0.26 * k, -0.16 * k),
            4: (0.10 * k, 0.0, 0.0),
            5: (-0.10 * k, 0.0, 0.0),
        }
    elif pose_mode == "asuka_kick":
        # Dramatic comic kick wind-up -> snappy forward kick!
        if pose_t < 0.35:
            k = pose_t / 0.35
            pitch = 0.08 * k
            local_rots = {
                1: (-0.08 * k, 0.0, -0.10 * k),
                2: (0.18 * k, 0.0, 0.22 * k),
                3: (0.18 * k, 0.0, -0.22 * k),
                5: (0.38 * k, 0.0, 0.0),
            }
        else:
            k = min(1.0, (pose_t - 0.35) / 0.20)
            pitch = -0.14 * k
            local_rots = {
                1: (0.10 * k, 0.0, -0.10 * k),
                2: (0.20 * k, 0.0, 0.26 * k),
                3: (0.20 * k, 0.0, -0.26 * k),
                5: (-0.64 * k, 0.0, 0.0),
            }
    elif pose_mode == "shinji_cook":
        sw = math.sin(pose_t * 5.2)
        local_rots = {
            1: (0.14, sw * 0.08, 0.0),
            2: (-0.20, 0.0, 0.06),
            3: (-0.36 + sw * 0.08, sw * 0.14, -0.06),
        }
    elif pose_mode == "shinji_wave":
        sw = math.sin(pose_t * 8.5)
        local_rots = {
            1: (-0.06, 0.0, sw * 0.08),
            2: (-0.12, 0.0, 0.05),
            3: (-0.42, sw * 0.18, -0.20 + sw * 0.12),
        }
    elif pose_mode == "shinji_cello":
        # Verified directly against shinji.npz close-up:
        # Bone 2 (+X, viewer's RIGHT, bag side) rests steadily on cello fingerboard; Bone 3 (-X, viewer's LEFT) smoothly draws the bow!
        bow = math.sin(pose_t * 3.1)
        vib = math.sin(pose_t * 5.8) * 0.015
        local_rots = {
            1: (0.12, -0.06 + math.sin(pose_t * 1.8) * 0.04, 0.04 + math.sin(pose_t * 2.4) * 0.03),
            2: (-0.18 + vib, 0.0, 0.08),
            3: (-0.22 + bow * 0.04, 0.0, -0.18 - bow * 0.16),
            4: (0.0, 0.0, 0.0),
            5: (0.0, 0.0, 0.0),
        }
    elif pose_mode == "victory":
        # Triumphant bath-time stand beside the steaming tub!
        sw = math.sin(pose_t * 3.2)
        local_rots = {
            1: (0.06, sw * 0.12, 0.04 * sw),
            2: (-0.16, 0.0, 0.18 + sw * 0.06),
            3: (-0.16, 0.0, -0.18 - sw * 0.06),
        }

    root = mat4_trs((float(pos[0]), float(pos[1]), float(pos[2])), (pitch, yaw, roll), (scale, scale, scale))
    bm = compute_skin_matrices(rig["bone_parents"], rig["bone_heads"], local_rots)
    renderer.draw_cel_mesh(rig["main_mesh"], root, tint=(0.78, 0.78, 0.80), emissive=0.0, outline_width=0.018, bone_mats=bm)
    renderer.draw_cel_mesh(rig["acc_mesh"], root, tint=(0.94, 0.94, 0.94), emissive=0.0, outline_width=0.012, bone_mats=bm)


def draw_tomori_penguin_rig(
    renderer: Renderer3D,
    assets: dict,
    pos: np.ndarray,
    body_rot: tuple[float, float, float] = (0.0, 0.0, 0.0),
    head_rot: tuple[float, float, float] = (0.0, 0.0, 0.0),
    wing_l_rot: tuple[float, float, float] = (0.0, 0.0, 0.20),
    wing_r_rot: tuple[float, float, float] = (0.0, 0.0, -0.20),
    foot_l_rot: tuple[float, float, float] = (0.0, 0.0, 0.0),
    foot_r_rot: tuple[float, float, float] = (0.0, 0.0, 0.0),
    expr: str = "normal",
    scale: float = 1.0,
    spine_bend: tuple[float, float, float] | None = None,
) -> None:
    """Render GPU-skinned exact user 企鹅高松灯.blend model (16-bone ARroot rig + 4 shape-key expressions!)."""
    rig = assets["tomori_rig"]
    root_rot = (0.0, body_rot[1], 0.0) if spine_bend is not None else body_rot
    spine_rot = spine_bend if spine_bend is not None else (0.0, 0.0, 0.0)
    root = mat4_trs((float(pos[0]), float(pos[1]), float(pos[2])), root_rot, (scale, scale, scale))
    wl_rx, wl_ry, wl_rz = wing_l_rot
    wr_rx, wr_ry, wr_rz = wing_r_rot
    local_rots = {
        1: spine_rot,
        3: head_rot,
        4: (wl_rx * 0.25, -wl_ry * 0.5, -0.36 + wl_rz * 0.42),
        5: (wl_rx * 0.45, -wl_ry * 0.5, -0.78 + wl_rz * 0.48),
        6: (wl_rx * 0.30, -wl_ry * 0.3, wl_rz * 0.12),
        8: (wr_rx * 0.25, -wr_ry * 0.5, 0.36 + wr_rz * 0.42),
        9: (wr_rx * 0.45, -wr_ry * 0.5, 0.78 + wr_rz * 0.48),
        10: (wr_rx * 0.30, -wr_ry * 0.3, wr_rz * 0.12),
        12: foot_r_rot,
        13: foot_l_rot,
    }
    bone_mats = compute_skin_matrices(rig["bone_parents"], rig["bone_heads"], local_rots)
    renderer.draw_cel_mesh(rig["body_mesh"], root, tint=(0.68, 0.67, 0.70), emissive=0.0, outline_width=0.015, bone_mats=bone_mats)
    head_subs = rig["head_meshes"].get(expr) or rig["head_meshes"]["normal"]
    for mesh, ol_w in head_subs:
        renderer.draw_cel_mesh(mesh, root, tint=(0.72, 0.71, 0.74), emissive=0.0, outline_width=ol_w, bone_mats=bone_mats)


def _segment_hits_aabb(x0: float, z0: float, x1: float, z1: float, aabb: tuple[float, float, float, float]) -> bool:
    """Fast 2D Liang-Barsky segment-vs-AABB test for NPC vision line-of-sight wall occlusion."""
    xmin, xmax, zmin, zmax = aabb
    dx = x1 - x0
    dz = z1 - z0
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, x0 - xmin), (dx, xmax - x0), (-dz, z0 - zmin), (dz, zmax - z0)):
        if abs(p) < 1e-8:
            if q < 0.0:
                return False
        else:
            r = q / p
            if p < 0.0:
                if r > t1:
                    return False
                if r > t0:
                    t0 = r
            else:
                if r < t0:
                    return False
                if r < t1:
                    t1 = r
    return t0 <= t1


def _draw_anime_anger_mark(surf: pygame.Surface, cx: int, cy: int, size: int = 24) -> None:
    """Crisp hand-drawn anime cross-vein anger mark (no emoji font tofu!)."""
    s = size
    for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
        pts = [
            (cx + sx * int(s * 0.18), cy + sy * int(s * 0.85)),
            (cx + sx * int(s * 0.28), cy + sy * int(s * 0.28)),
            (cx + sx * int(s * 0.85), cy + sy * int(s * 0.18)),
        ]
        pygame.draw.lines(surf, (40, 10, 10), False, pts, 7)
        pygame.draw.lines(surf, (255, 58, 52), False, pts, 4)


def _draw_comic_starburst(surf: pygame.Surface, cx: int, cy: int, r_in: float, r_out: float, spikes: int = 10, col=(255, 224, 52)) -> None:
    pts = []
    for i in range(spikes * 2):
        ang = i * math.pi / spikes
        r = r_out if i % 2 == 0 else r_in
        pts.append((cx + math.cos(ang) * r, cy + math.sin(ang) * r))
    pygame.draw.polygon(surf, (30, 16, 12), pts, 6)
    pygame.draw.polygon(surf, col, pts)


class PenPenFridgeScene:
    """Enlarged Canonical Misato 3LDK Condo Stealth Minigame + 3D Caught Cutscenes + Tomori Penguin Dance!"""

    FRIDGE_POS = vec3(-22.5, 0.0, -25.8)     # Pen Pen's blue mini-fridge in Kitchen NW
    MAIN_FRIDGE_POS = vec3(-16.6, 0.0, -26.4)  # Misato's giant double-door fridge
    ONSEN_POS = vec3(29.5, 0.0, -23.0)       # Japanese tiled furo bathtub in NE Bath Room
    TABLE_POS = vec3(0.0, 0.0, 0.0)          # Central LDK dining table
    SDAT_POS = vec3(-26.5, 0.0, 19.5)        # Shinji's SDAT Walkman in SW Tatami Room
    TV_POS = vec3(0.0, 0.0, -24.6)           # 1995 CRT TV in North LDK
    CURRY_POS = vec3(-33.5, 0.0, -22.5)      # Microwave Instant Curry in NW Kitchen

    TV_CHANNELS = [
        (0, "OFF", (0.10, 0.12, 0.18), "テレビ電源OFF"),
        (1, "CH-01 NERV", (0.85, 0.18, 0.22), "緊急速報：第3新東京市、本日も快晴！"),
        (2, "CH-02 YEBISU", (0.98, 0.78, 0.16), "CM：疲れた大人の夜は冷えたエビスビール！"),
        (3, "CH-03 温泉特番", (0.28, 0.78, 0.94), "密着：温泉ペンギンは本当にビールが好きなのか！？"),
        (4, "CH-04 深夜番組", (0.58, 0.44, 0.92), "我知道你们想听什么……[T] で変身！？"),
    ]

    SDAT_TRACKS = [
        ("25", "bgm_ost_misato.mp3", "MISATO (鷺巣詩郎)"),
        ("26", "bgm_ost_asuka.mp3", "ASUKA STRIKES! (鷺巣詩郎)"),
        ("27", "bgm_ost_barefoot.mp3", "BAREFOOT IN THE PARK"),
        ("28", "bgm_ost_fly_me.mp3", "FLY ME TO THE MOON"),
    ]

    SHINJI_LINES = [
        "シンジ：「ペンペン、ごはんの残り少しだけだよ？」",
        "シンジ：「ミサトさんのビール、また減ってる……僕が片付けなきゃ。」",
        "シンジ：「SDAT、25番と26番ばっかり聴いちゃうんだ。」",
        "シンジ：「カレー温めておいたから、火傷しないでね。」",
    ]

    DANMAKU_POOL = [
        "我知道你们想听什么！",
        "咕咕嘎嘎！",
        "凑企鹅参上！！",
        "一生……也要待在冰箱里吗？",
        "低音炮来了！",
        "白菜对我笑ww",
        "投出闪光弹！",
        "饿啊~",
        "Pen Pen 进化失败（大成功）！",
        "美里：我的啤酒和企鹅都怎么了！？",
        "MyGO!!!!! 联动神回！",
        "迷子でも進め！！",
    ]

    APT_ATM = {
        "sky_zenith": (0.24, 0.18, 0.30),
        "sky_mid": (0.44, 0.28, 0.36),
        "sky_horizon": (0.76, 0.46, 0.32),
        "cloud_color": (0.98, 0.78, 0.56),
        "sun_color": (1.0, 0.90, 0.72),
        "fog_color": (0.38, 0.30, 0.34),
        "rim_color": (1.0, 0.80, 0.54),
        "shadow_tint": (0.54, 0.46, 0.54),
        "sun_dir": (0.38, 0.74, 0.55),
    }

    WINTER_ATM = {
        "sky_zenith": (0.28, 0.36, 0.62),
        "sky_mid": (0.56, 0.52, 0.74),
        "sky_horizon": (0.86, 0.72, 0.78),
        "cloud_color": (0.96, 0.88, 0.96),
        "sun_color": (1.0, 0.94, 0.90),
        "fog_color": (0.64, 0.60, 0.76),
        "rim_color": (0.76, 0.88, 1.0),
        "shadow_tint": (0.56, 0.54, 0.68),
        "sun_dir": (0.32, 0.74, 0.58),
    }

    def __init__(self, env_meshes: dict, sound: SoundEngine, archive=None) -> None:
        self.assets = build_penpen_and_tomori_assets()
        self.wall_aabbs: list[tuple[float, float, float, float]] = self.assets["wall_aabbs"]
        self.env_meshes = env_meshes
        self.sound = sound
        self.archive = archive
        self.aspect = 1280.0 / 720.0
        self.elapsed = 0.0
        self.finished = False

        # Stealth gameplay state (spawn cleanly in Central Hallway facing LDK & Kitchen!)
        self.pos = vec3(-2.5, 0.0, 18.0)
        self.vel = vec3(0.0, 0.0, 0.0)
        self.yaw = math.pi  # facing North (-Z) into LDK!
        self.vy = 0.0
        self.on_ground = True
        self.waddle_phase = 0.0
        self.slide_timer = 0.0
        self.slide_cd = 0.0
        self.stamina = 100.0
        self.hearts = 3
        self.invuln_timer = 0.0
        self.score = 0
        self.beers = 0
        self.fridge_flaps = 0
        self.relics_found: set[str] = set()
        self.toast = "ミサト宅3LDK潜入！ビールを集め、壁に隠れろ！遺物3個か [T] で変身！"
        self.toast_timer = 5.2
        self.game_over = False

        # 3D Caught Cutscene State!
        self.catch_active = False
        self.catch_npc: PatrolNPC | None = None
        self.catch_timer = 0.0
        self.catch_dur = 1.85
        self.catch_origin_pos = vec3(0.0, 0.0, 0.0)

        # Collectibles distributed across all 6 rooms of Misato's 3LDK condo!
        self.items: list[AptItem] = []
        beer_pts = [
            (-26.0, -18.0), (-20.0, -21.0),  # Kitchen
            (-8.0, -16.0), (8.5, -16.0), (10.0, -2.0), (-9.0, 5.0),  # LDK
            (22.0, -14.0),  # Bathroom wash area
            (-22.0, 12.0),  # Shinji's Room
            (23.0, 12.0),   # Asuka's Room
            (6.0, 20.0),    # Hallway
        ]
        for bx, bz in beer_pts:
            self.items.append(AptItem("beer", vec3(bx, 0.0, bz), "エビスビール +150"))
        for rx, rz in ((0.0, -17.5), (-26.5, 19.5), (27.5, 9.0)):
            self.items.append(AptItem("remote", vec3(rx, 0.0, rz), "リモコン +250"))
        self.items.append(AptItem("tomori_stone", vec3(-28.0, 0.0, -14.0), "光る小石", is_relic=True))
        self.items.append(AptItem("tomori_bandaid", vec3(-24.0, 0.0, 24.0), "ペンギン絆創膏", is_relic=True))
        self.items.append(AptItem("tomori_notebook", vec3(28.5, 0.0, 23.0), "詩のノート", is_relic=True))

        # 2 Canonical Anime Patrol NPCs roaming all 6 rooms!
        self.patrols: list[PatrolNPC] = [
            PatrolNPC(
                name="ミサト",
                rig_key="misato_rig",
                waypoints=[(-10.0, -16.0), (9.5, -16.0), (9.5, 11.0), (-10.0, 11.0), (-24.5, -1.0), (-24.5, -15.5)],
                wp_idx=1,
                pos=vec3(-10.0, 0.0, -16.0),
                yaw=math.pi * 0.5,
                speed=6.8,
                vision_range=11.5,
                vision_half_angle=0.48,
                alert_msg="ミサト：「ペンペン！お風呂の時間よぉ！」",
                color=(1.0, 0.28, 0.36, 0.90),
            ),
            PatrolNPC(
                name="アスカ",
                rig_key="asuka_rig",
                waypoints=[(24.5, 12.0), (24.5, -1.0), (8.5, -1.0), (8.5, 14.0), (-8.5, 14.0), (24.5, 14.0)],
                wp_idx=1,
                pos=vec3(24.5, 0.0, 12.0),
                yaw=math.pi,
                speed=7.8,
                vision_range=10.5,
                vision_half_angle=0.44,
                alert_msg="アスカ：「あんたバカペン！邪魔よぉ！」",
                color=(1.0, 0.58, 0.14, 0.90),
            ),
        ]

        # Interactive 3LDK Daily Stations + Friendly Cooking Ally Shinji Ikari!
        self.shinji_waypoints = [vec3(-27.8, 0.0, -22.5), vec3(-7.0, 0.0, -4.5)]
        self.shinji_wp = 0
        self.shinji_pos = vec3(-27.8, 0.0, -22.5)
        self.shinji_yaw = math.pi
        self.shinji_pause = 5.0
        self.shinji_wave_t = 0.0
        self.shinji_cd = 0.0
        self.shinji_quote_idx = 0

        self.sdat_idx = 0
        self.sdat_popup_t = 0.0
        self.tv_ch = 0
        self.tv_popup_t = 0.0
        self.curry_cd = 0.0
        self.curry_boost_t = 0.0

        # Tomori Penguin Easter Egg Dance State
        self.dance_active = False
        self.dance_t = 0.0
        self.dance_dur = 40.0
        self.dance_subtitle = ""
        self.dance_expr = "normal"
        self.flashbang_alpha = 0.0
        self._music_ok = False
        self.danmaku: list[DanmakuItem] = []
        self._dm_accum = 0.0
        rng = random.Random(2025)
        self.snow_flakes = [
            [rng.uniform(-22.0, 22.0), rng.uniform(0.0, 18.0), rng.uniform(-22.0, 12.0), rng.uniform(2.0, 4.8)]
            for _ in range(95)
        ]
        # Steaming bath soap bubbles for Bathroom Game Over finale!
        self.bath_bubbles = [
            [self.ONSEN_POS[0] + rng.uniform(-1.6, 1.6), 1.2 + rng.uniform(0.0, 2.8), self.ONSEN_POS[2] + rng.uniform(-0.8, 0.8), rng.uniform(0.7, 1.5)]
            for _ in range(28)
        ]

        # Camera matrices
        self.view_mat = np.identity(4, dtype=np.float32)
        self.proj_mat = mat4_perspective(50.0, self.aspect, 0.4, 260.0)
        self.cam_pos = vec3(-2.0, 24.0, 42.0)

        # Fonts
        self.f_xs = load_eva_font(15, serif=False, bold=True)
        self.f_sm = load_eva_font(18, serif=False, bold=True)
        self.f_md = load_eva_font(26, serif=False, bold=True)
        self.f_lg = load_eva_font(38, serif=True, bold=True)
        zh_font_path = r"C:\Windows\Fonts\msyhbd.ttc"
        try:
            self.f_zh_lg = pygame.font.Font(zh_font_path, 38)
            self.f_sub_vid = pygame.font.Font(zh_font_path, 36)
            self.f_dm = pygame.font.Font(zh_font_path, 22)
        except Exception:
            self.f_zh_lg = self.f_lg
            self.f_sub_vid = load_eva_font(36, serif=False, bold=True)
            self.f_dm = load_eva_font(22, serif=False, bold=True)

        # Start lively original Shiro Sagisu Misato daily theme immediately!
        self.bgm_label = self.sound.switch_bgm("daily", force=True) or "MISATO (鷺巣詩郎)"

    def _current_room_name(self) -> str:
        x, z = float(self.pos[0]), float(self.pos[2])
        if x < -15.0 and z < -4.0:
            return "キッチン・冷蔵庫コーナー"
        if x > 15.0 and z < -4.0:
            return "お風呂場・洗面所"
        if x < -15.0 and z > 3.5:
            return "シンジの部屋（和室）"
        if x > 15.0 and z > 3.5:
            return "アスカの部屋"
        if z > 12.0:
            return "玄関・廊下"
        return "リビング・ダイニング (LDK)"

    def trigger_tomori_easter_egg(self) -> None:
        self.dance_active = True
        self.catch_active = False
        self.game_over = False
        self.dance_t = 0.0
        self.flashbang_alpha = 0.0
        self.danmaku.clear()
        self._dm_accum = 0.0
        self.score += 1000
        self._save_record()
        self._music_ok = self.sound.play_rhythm_track("bgm_tomori_dance.mp3")
        self._spawn_danmaku("我知道你们想听什么！", (255, 232, 68))
        self._spawn_danmaku("咕咕嘎嘎！！", (120, 225, 255))
        self.sound.play("cross_explosion", 0.1)

    def return_to_apartment(self) -> None:
        self.dance_active = False
        self.dance_t = 0.0
        self.flashbang_alpha = 0.0
        self.danmaku.clear()
        self.bgm_label = self.sound.switch_bgm("daily", force=True) or self.bgm_label
        self.toast = "ペンペン姿に戻った！冷蔵庫前 [SPACE]×5 または [T] で再変身！"
        self.toast_timer = 3.6

    def _save_record(self) -> None:
        if self.archive:
            rank = "SSS" if self.dance_active else ("S" if self.score >= 1500 else ("A" if self.score >= 700 else "B"))
            self.archive.record_mode_score("penpen", self.score, rank)

    def _spawn_danmaku(self, text: str | None = None, color=None) -> None:
        txt = text or random.choice(self.DANMAKU_POOL)
        col = color or random.choice([(255, 255, 255), (120, 232, 255), (255, 214, 72), (255, 168, 214)])
        self.danmaku.append(
            DanmakuItem(
                text=txt,
                x=float(WINDOW_WIDTH + 30),
                y=float(random.randint(92, WINDOW_HEIGHT - 165)),
                speed=random.uniform(165.0, 285.0),
                color=col,
            )
        )

    def _resolve_wall_collisions(self, p: np.ndarray, radius: float = 0.95) -> None:
        p[0] = max(-35.2, min(35.2, p[0]))
        p[2] = max(-27.2, min(27.2, p[2]))
        for xmin, xmax, zmin, zmax in self.wall_aabbs:
            cx = max(xmin, min(xmax, p[0]))
            cz = max(zmin, min(zmax, p[2]))
            dx = p[0] - cx
            dz = p[2] - cz
            d2 = dx * dx + dz * dz
            if d2 < radius * radius:
                if d2 > 1e-6:
                    d = math.sqrt(d2)
                    push = radius - d
                    p[0] += (dx / d) * push
                    p[2] += (dz / d) * push
                else:
                    # Inside box: push out along shortest axis
                    dl, dr = abs(p[0] - xmin), abs(xmax - p[0])
                    dt_, db = abs(p[2] - zmin), abs(zmax - p[2])
                    m = min(dl, dr, dt_, db)
                    if m == dl:
                        p[0] = xmin - radius
                    elif m == dr:
                        p[0] = xmax + radius
                    elif m == dt_:
                        p[2] = zmin - radius
                    else:
                        p[2] = zmax + radius

    def _has_line_of_sight(self, a: np.ndarray, b: np.ndarray) -> bool:
        for aabb in self.wall_aabbs:
            if _segment_hits_aabb(float(a[0]), float(a[2]), float(b[0]), float(b[2]), aabb):
                return False
        return True

    def trigger_catch_cutscene(self, npc: PatrolNPC) -> None:
        """Launch expressive 3D comic catch cutscene (Misato hug OR Asuka kick!)."""
        self.catch_active = True
        self.catch_npc = npc
        self.catch_timer = 0.0
        self.catch_origin_pos = self.pos.copy()
        self.hearts -= 1
        self.toast = npc.alert_msg
        self.toast_timer = 2.6
        self.sound.play("catch_alert", 0.05)
        self.sound.play("penpen_squawk", 0.08)

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type != pygame.KEYDOWN:
            return
        sc = getattr(event, "scancode", 0)
        if event.key == pygame.K_ESCAPE:
            self._save_record()
            self.sound.stop_bgm()
            self.finished = True
            return
        if event.key == pygame.K_t or sc == SCAN_T:
            self.trigger_tomori_easter_egg()
            return
        if (event.key == pygame.K_n or sc == SCAN_N) and not self.dance_active:
            tracks = self.sound._get_tier_tracks("daily")
            if tracks:
                self.sound.bgm_track_index["daily"] = (self.sound.bgm_track_index.get("daily", 0) + 1) % len(tracks)
                self.bgm_label = self.sound.switch_bgm("daily", force=True) or self.bgm_label
                self.toast = f"BGM: {self.bgm_label}"
                self.toast_timer = 2.2
            return
        if (event.key == pygame.K_e or sc == SCAN_E) and not self.dance_active and not self.catch_active and not self.game_over:
            self._try_interact()
            return
        if self.dance_active:
            if event.key == pygame.K_r:
                self.return_to_apartment()
            elif event.key == pygame.K_SPACE or sc == SCAN_SPACE:
                self._spawn_danmaku()
                self.sound.play("vn_blip", 0.05)
            return
        if self.catch_active:
            return
        if self.game_over:
            if event.key == pygame.K_r:
                self.__init__(self.env_meshes, self.sound, archive=self.archive)
            return
        if event.key == pygame.K_SPACE or sc == SCAN_SPACE:
            if self.on_ground:
                self.vy = 11.4
                self.on_ground = False
                self.sound.play("jump", 0.08)
                dist_f = math.hypot(self.pos[0] - self.FRIDGE_POS[0], self.pos[2] - self.FRIDGE_POS[2])
                if dist_f < 6.8:
                    self.fridge_flaps += 1
                    self.toast = f"冷蔵庫の前でパタパタ！ ({self.fridge_flaps}/5)"
                    self.toast_timer = 1.6
                    if self.fridge_flaps >= 5:
                        self.fridge_flaps = 0
                        self.trigger_tomori_easter_egg()

    def _nearest_interactable(self) -> tuple[str, str, np.ndarray] | None:
        cands: list[tuple[float, str, str, np.ndarray]] = []
        d_sdat = math.hypot(self.pos[0] - self.SDAT_POS[0], self.pos[2] - self.SDAT_POS[2])
        if d_sdat < 5.5:
            cands.append((d_sdat, "sdat", "[E] SDAT (25/26曲切替)", self.SDAT_POS + vec3(0, 2.2, 0)))
        d_tv = math.hypot(self.pos[0] - self.TV_POS[0], self.pos[2] - self.TV_POS[2])
        if d_tv < 8.5:
            cands.append((d_tv, "tv", "[E] テレビチャンネル切替", self.TV_POS + vec3(0, 3.6, 0)))
        d_sofa = math.hypot(self.pos[0] - 0.0, self.pos[2] - (-12.3))
        if d_sofa < 5.5:
            cands.append((d_sofa, "tv", "[E] テレビを見る / チャンネル", self.TV_POS + vec3(0, 3.6, 0)))
        d_cur = math.hypot(self.pos[0] - self.CURRY_POS[0], self.pos[2] - self.CURRY_POS[2])
        if d_cur < 6.5 and self.curry_cd <= 0.0:
            cands.append((d_cur, "curry", "[E] レンジカレーを盗み食い！", self.CURRY_POS + vec3(0, 3.0, 0)))
        d_sh = math.hypot(self.pos[0] - self.shinji_pos[0], self.pos[2] - self.shinji_pos[2])
        if d_sh < 5.6:
            cands.append((d_sh, "shinji", "[E] シンジに話しかける", self.shinji_pos + vec3(0, 6.2, 0)))
        if not cands:
            return None
        cands.sort(key=lambda x: x[0])
        return cands[0][1], cands[0][2], cands[0][3]

    def _try_interact(self) -> None:
        hit = self._nearest_interactable()
        if not hit:
            return
        kind = hit[0]
        if kind == "sdat":
            self.sdat_idx = (self.sdat_idx + 1) % len(self.SDAT_TRACKS)
            num, fn, lbl = self.SDAT_TRACKS[self.sdat_idx]
            self.sdat_popup_t = 3.6
            self.score += 120
            self.bgm_label = lbl
            self.sound.play_rhythm_track(fn)
            self.sound.play("tv_click", 0.05)
            self.toast = f"SDAT 再生：TRACK {num} — {lbl}"
            self.toast_timer = 2.6
        elif kind == "tv":
            self.tv_ch = (self.tv_ch + 1) % len(self.TV_CHANNELS)
            self.tv_popup_t = 5.0
            self.sound.play("tv_click", 0.05)
            _, cname, _, cdesc = self.TV_CHANNELS[self.tv_ch]
            if self.tv_ch == 3:
                self.score += 200
            self.toast = f"{cname}: {cdesc}"
            self.toast_timer = 3.2
        elif kind == "curry":
            self.curry_cd = 18.0
            self.curry_boost_t = 8.0
            self.stamina = 100.0
            self.score += 350
            self.sound.play("microwave_ding", 0.05)
            self.sound.play("penpen_squawk", 0.1)
            self.toast = "ミサト：「こらペンペン！それ私のレンジカレーよぉ！」"
            self.toast_timer = 3.2
        elif kind == "shinji":
            self.shinji_wave_t = 2.2
            q = self.SHINJI_LINES[self.shinji_quote_idx % len(self.SHINJI_LINES)]
            self.shinji_quote_idx += 1
            if self.shinji_cd <= 0.0:
                self.shinji_cd = 10.0
                self.score += 250
                if self.hearts < 3:
                    self.hearts += 1
                self.sound.play("vn_choice", 0.05)
            self.toast = q
            self.toast_timer = 3.4

    def _compute_dance_pose(self, t: float) -> dict:
        """Exact 11-phase choreography timeline recreated directly from D:\\我知道你们想听什么.mp4 (0.0s -> 40.0s)!"""
        pos = vec3(0.0, 0.0, 0.0)
        body_rot = [0.0, 0.0, 0.0]
        head_rot = [0.0, 0.0, 0.0]
        wl = [0.0, 0.0, 0.20]
        wr = [0.0, 0.0, -0.20]
        fl = [0.0, 0.14, 0.0]
        fr = [0.0, -0.14, 0.0]
        expr = "normal"
        sub = ""
        cam_pos = vec3(0.0, 2.55, 8.2)
        cam_tgt = vec3(0.0, 1.95, 0.0)
        cam_roll = 0.0
        flash = 0.0
        beat = 139.53 / 60.0 * math.tau

        if t < 2.0:
            sub, expr = "咕咕嘎嘎", "normal"
            u = t / 2.0
            pos[2] = -4.5 + u * 0.6
            pos[1] = abs(math.sin(t * 9.0)) * 0.25
            body_rot[0] = -0.18 + math.sin(t * 10.0) * 0.12
            head_rot[0] = -0.52 if t > 0.8 else -0.15
            head_rot[2] = math.sin(t * 22.0) * 0.26
            wl[2] = 0.52 + math.sin(t * 16.0) * 0.28
            wr[2] = -0.52 - math.sin(t * 16.0) * 0.28
            cam_pos = vec3(0.0, 2.7, 9.2)
        elif t < 3.5:
            sub, expr = "饿~", "normal"
            u = (t - 2.0) / 1.5
            pos[2] = -3.9 + u * 4.5
            pos[1] = abs(math.sin(u * math.pi * 3.0)) * 0.90
            body_rot[2] = math.sin(t * 12.0) * 0.24
            head_rot[2] = -math.sin(t * 12.0) * 0.18
            wl, wr = [-0.45, 0.0, 0.95], [-0.45, 0.0, -0.95]
            cam_pos = vec3(0.0, 2.5, 8.6)
        elif t < 6.0:
            sub, expr = "我知道你们想听什么", "normal"
            sw = math.sin((t - 3.5) * 3.8)
            pos[2] = 0.4
            body_rot[2], body_rot[1], head_rot[2] = sw * 0.14, sw * 0.18, -sw * 0.20
            wl, wr = [0.0, 0.0, 0.22 + abs(sw) * 0.12], [0.0, 0.0, -0.22 - abs(sw) * 0.12]
            cam_pos = vec3(0.0, 2.4, 8.4)
        elif t < 8.0:
            sub, expr = "……", "normal"
            alt = math.sin((t - 6.0) * 3.14)
            pos[2], pos[1], body_rot[2] = 0.4, -0.24 + abs(alt) * 0.14, alt * 0.16
            if alt >= 0.0:
                wl, wr = [-0.95, -0.75, 0.35], [0.0, 0.0, -1.18]
            else:
                wl, wr = [0.0, 0.0, 1.18], [-0.95, 0.75, -0.35]
            cam_pos = vec3(0.0, 2.3, 8.4)
        elif t < 9.0:
            sub, expr = "hey?", "normal"
            pos[2], pos[1], head_rot[2] = 0.4, 0.06 * math.sin((t - 8.0) * math.pi), 0.18
            cam_pos = vec3(0.0, 2.4, 8.4)
        elif t < 11.2:
            sub = "……"
            u = t - 9.0
            pos[2] = 0.2
            if u < 0.8:
                k = math.sin((u / 0.8) * math.pi * 0.5)
                body_rot[0], head_rot[0] = -1.15 * k, -0.35 * k
                wl, wr = [-0.3, 0.0, 0.65 * k], [-0.3, 0.0, -0.65 * k]
            elif u < 1.65:
                k = (u - 0.8) / 0.85
                body_rot[0] = -1.15 + k * 2.75
                pos[1], pos[2] = -0.38 * math.sin(k * math.pi), 0.2 + 1.2 * math.sin(k * math.pi)
            else:
                expr = "happy"
                k = (u - 1.65) / 0.55
                body_rot[0], head_rot[0] = 1.60 * (1.0 - k) - 0.14 * k, -0.32 * k
                wl[2], wr[2] = 0.48, -0.48
            cam_pos = vec3(0.0, 2.4, 8.6)
        elif t < 14.0:
            sub, expr = "秘密……", "happy"
            sw = math.sin((t - 11.2) * 3.4)
            pos[2], pos[1], body_rot[2] = 0.4, -0.28 + abs(sw) * 0.10, sw * 0.14
            head_rot[0], head_rot[2] = 0.16, -sw * 0.14
            wl, wr = [-0.72, -0.55, 0.25], [-0.72, 0.55, -0.25]
            cam_pos = vec3(0.0, 2.3, 8.2)
        elif t < 17.0:
            sub, expr = "低音炮", "happy"
            p_b = math.sin(t * beat)
            pos[2], pos[1] = 0.4, abs(p_b) * 0.30 - 0.08
            body_rot[0], body_rot[2], head_rot[0] = 0.18 * math.cos(t * beat), 0.14 * math.sin(t * beat * 0.5), 0.24 * p_b
            wl, wr = [-0.95 + p_b * 0.45, 0.0, 0.65], [-0.95 - p_b * 0.45, 0.0, -0.65]
            cam_pos = vec3(0.0, 2.4 + abs(p_b) * 0.10, 8.4 - abs(p_b) * 0.25)
        elif t < 19.0:
            sub, expr = "做事要讲良心", "normal"
            w = math.sin((t - 17.0) * 6.2)
            pos[2], body_rot[0], body_rot[2] = 0.4, 0.22, w * 0.12
            wl, wr = [-0.55, 0.0, 0.52 + w * 0.42], [-0.55, 0.0, -0.52 + w * 0.42]
            cam_pos = vec3(0.0, 2.4, 8.4)
        elif t < 26.5:
            sub, expr = "(T_T) 呜呜呜……", "cry"
            sw = math.sin((t - 19.0) * 2.4)
            trem = math.sin(t * 14.0) * 0.03
            pos[2], pos[1] = 0.2, -0.22
            body_rot[0], body_rot[1], body_rot[2] = 1.02 + sw * 0.10 + trem, -0.28 + sw * 0.08, sw * 0.08
            head_rot[0] = 0.28 + trem
            wl, wr = [-0.35, 0.0, 0.18], [-0.35, 0.0, -0.18]
            cam_pos = vec3(0.7, 2.3, 8.2)
        elif t < 30.8:
            sub, expr = "智斗中", "happy"
            sw = math.sin((t - 26.5) * 4.2)
            pos[2], pos[1] = 0.2, -0.10 + abs(sw) * 0.18
            body_rot[0], body_rot[1], body_rot[2] = -0.34, 0.55 * math.sin((t - 26.5) * 1.4), sw * 0.16
            head_rot[0] = 0.22
            wl, wr = [0.65, 0.0, 0.85 + sw * 0.22], [0.65, 0.0, -0.85 + sw * 0.22]
            cam_pos = vec3(0.0, 2.4, 8.4)
        elif t < 34.8:
            sub, expr = "白菜对我笑", "happy"
            u = t - 30.8
            pos[2] = 0.4
            if u < 1.8:
                sw = math.sin(u * 4.5)
                wl, wr = [-1.45, -0.85, 0.35], [-1.45, 0.85, -0.35]
                head_rot[2] = sw * 0.16
            else:
                sw = math.sin((u - 1.8) * 5.2)
                wl, wr = [-2.55, 0.0, 0.45 + sw * 0.35], [-0.25, 0.0, -0.58 - sw * 0.25]
                pos[1], body_rot[2] = abs(sw) * 0.22, sw * 0.12
            cam_pos = vec3(0.0, 2.4, 8.4)
        elif t < 36.2:
            sub, expr = "投出闪光弹", "normal"
            u = t - 34.8
            if u < 0.72:
                k = u / 0.72
                body_rot[0], pos[1] = 1.25 * math.sin(k * math.pi), -0.25 * math.sin(k * math.pi)
                if u > 0.38:
                    flash = min(1.0, (u - 0.38) / 0.16)
            else:
                u2 = u - 0.72
                flash = max(0.0, 1.0 - u2 / 0.52)
                pos[1], pos[2], body_rot[0] = abs(math.sin(u2 * 5.5)) * 0.65, -0.5 + u2 * 0.6, -0.22
                fl, fr = [-0.35, 0.45, 0.0], [-0.35, -0.45, 0.0]
                wl[2], wr[2] = 0.72, -0.72
            cam_pos = vec3(0.0, 2.4, 8.4)
        else:
            sub, expr = "饿啊~", "happy"
            u = t - 36.2
            if u < 0.9:
                pos[2], pos[1], body_rot[0] = -1.2, -0.18, 0.25
                cam_pos = vec3(0.0, 2.2, 8.0)
            elif u < 2.4:
                k = (u - 0.9) / 1.5
                pos[2], pos[1] = -1.2 + k * 4.4, math.sin(k * math.pi) * 0.75 + 0.15
                body_rot[0], body_rot[2] = -1.18 * min(1.0, k * 1.4), 0.22
                fl, fr = [-0.35, 0.20, 0.0], [-0.35, -0.20, 0.0]
                wl[2], wr[2] = 1.05, -1.05
                cam_pos = vec3(0.0, 1.85, 7.6 - k * 1.0)
                cam_tgt = vec3(0.0, 1.45, pos[2] * 0.5)
            else:
                k = min(1.0, (u - 2.4) / 1.4)
                pos[2], pos[1], body_rot[0], cam_roll = 3.2, 0.15, -1.25, k * 1.48
                cam_pos = vec3(k * 1.2, 2.0 - k * 0.4, 6.8)
                cam_tgt = vec3(0.0, 1.45, 1.6)

        return {
            "pos": pos, "body_rot": tuple(body_rot), "head_rot": tuple(head_rot),
            "wl": tuple(wl), "wr": tuple(wr), "fl": tuple(fl), "fr": tuple(fr),
            "expr": expr, "sub": sub, "cam_pos": cam_pos, "cam_tgt": cam_tgt,
            "cam_roll": cam_roll, "flash": flash,
        }

    def update(self, dt: float, keys, action_input: ActionInput | None = None) -> None:
        dt = min(dt, 0.05)
        self.elapsed += dt
        if self.toast_timer > 0.0:
            self.toast_timer = max(0.0, self.toast_timer - dt)

        for sf in self.snow_flakes:
            sf[1] -= sf[3] * dt
            sf[0] += math.sin(self.elapsed + sf[2]) * 0.5 * dt
            if sf[1] < 0.0:
                sf[1] = 17.5

        for bb in self.bath_bubbles:
            bb[1] += bb[3] * dt
            if bb[1] > 4.6:
                bb[1] = 1.2

        # --- Tomori Penguin Dance Timeline ---
        if self.dance_active:
            mt = -1.0
            if self._music_ok and self.sound.enabled:
                try:
                    if pygame.mixer.music.get_busy():
                        pm = pygame.mixer.music.get_pos()
                        if pm >= 0:
                            mt = pm * 0.001
                except Exception:
                    pass
            if mt > self.dance_t:
                self.dance_t = mt
            else:
                self.dance_t += dt
            if self.dance_t >= self.dance_dur:
                self.dance_t = 0.0
                self._music_ok = self.sound.play_rhythm_track("bgm_tomori_dance.mp3")

            self._dm_accum += dt
            if self._dm_accum >= 1.35:
                self._dm_accum = 0.0
                self._spawn_danmaku()
            self.danmaku = [dm for dm in self.danmaku if (setattr(dm, "x", dm.x - dm.speed * dt) or dm.x > -420)]
            pose = self._compute_dance_pose(self.dance_t)
            self.dance_subtitle = pose["sub"]
            self.dance_expr = pose["expr"]
            self.flashbang_alpha = pose["flash"]
            up_v = vec3(math.sin(pose["cam_roll"]), math.cos(pose["cam_roll"]), 0.0)
            self.cam_pos = pose["cam_pos"]
            self.view_mat = mat4_look_at(self.cam_pos, pose["cam_tgt"], up_v)
            self.proj_mat = mat4_perspective(50.0, self.aspect, 0.25, 220.0)
            return

        # --- 3D Caught Cutscene Animation! ---
        if self.catch_active and self.catch_npc is not None:
            self.catch_timer += dt
            npc = self.catch_npc
            # Position dynamic close-up camera orbiting cleanly around the comic encounter!
            fwd = vec3(math.sin(npc.yaw), 0.0, math.cos(npc.yaw))
            right = vec3(math.cos(npc.yaw), 0.0, -math.sin(npc.yaw))
            mid = npc.pos + fwd * 1.4
            ang = 0.48 + math.sin(self.catch_timer * 2.1) * 0.22
            self.cam_pos = mid + fwd * (11.8 * math.cos(ang)) + right * (7.8 * math.sin(ang)) + vec3(0.0, 4.9, 0.0)
            self.view_mat = mat4_look_at(self.cam_pos, mid + vec3(0.0, 3.05, 0.0), vec3(0.0, 1.0, 0.0))
            self.proj_mat = mat4_perspective(48.0, self.aspect, 0.4, 240.0)
            if self.catch_timer >= self.catch_dur:
                self.catch_active = False
                if self.hearts <= 0:
                    self.game_over = True
                    self._save_record()
                else:
                    # Knock Pen Pen safely away from patrol with brief invulnerability
                    self.invuln_timer = 2.6
                    push = normalize(vec3(self.catch_origin_pos[0] - npc.pos[0], 0.0, self.catch_origin_pos[2] - npc.pos[2]))
                    self.pos = npc.pos + push * 9.5
                    self.pos[1] = 0.0
                    self._resolve_wall_collisions(self.pos)
            return

        # --- 3D Steaming Bathroom Tub Game Over Finale! ---
        if self.game_over:
            ang = 0.45 + math.sin(self.elapsed * 0.55) * 0.32
            tgt = self.ONSEN_POS + vec3(-0.6, 1.9, 0.8)
            self.cam_pos = tgt + vec3(math.sin(ang) * -8.5 - 1.5, 5.2, math.cos(ang) * 9.8)
            self.view_mat = mat4_look_at(self.cam_pos, tgt, vec3(0.0, 1.0, 0.0))
            self.proj_mat = mat4_perspective(46.0, self.aspect, 0.4, 240.0)
            return

        # --- Stealth Apartment Movement ---
        self.invuln_timer = max(0.0, self.invuln_timer - dt)
        self.slide_cd = max(0.0, self.slide_cd - dt)
        self.slide_timer = max(0.0, self.slide_timer - dt)
        self.sdat_popup_t = max(0.0, self.sdat_popup_t - dt)
        self.tv_popup_t = max(0.0, self.tv_popup_t - dt)
        self.curry_cd = max(0.0, self.curry_cd - dt)
        self.curry_boost_t = max(0.0, self.curry_boost_t - dt)
        self.shinji_cd = max(0.0, self.shinji_cd - dt)
        self.shinji_wave_t = max(0.0, self.shinji_wave_t - dt)

        # Friendly Shinji cooking / tidying loop
        if self.shinji_wave_t > 0.0:
            to_p = vec3(self.pos[0] - self.shinji_pos[0], 0.0, self.pos[2] - self.shinji_pos[2])
            if np.linalg.norm(to_p) > 0.1:
                self.shinji_yaw = math.atan2(to_p[0], to_p[2])
        elif self.shinji_pause > 0.0:
            self.shinji_pause -= dt
            self.shinji_yaw = math.pi if self.shinji_wp == 0 else 0.0
        else:
            tgt_s = self.shinji_waypoints[self.shinji_wp]
            to_s = tgt_s - self.shinji_pos
            ds = float(np.linalg.norm(to_s))
            if ds < 0.8:
                self.shinji_pause = 5.5
                self.shinji_wp = 1 - self.shinji_wp
            else:
                dir_s = to_s / ds
                self.shinji_pos = self.shinji_pos + dir_s * (4.6 * dt)
                self.shinji_yaw = math.atan2(dir_s[0], dir_s[2])

        def held(act: str, kc: int) -> bool:
            return action_input.is_action_held(act, keys) if action_input is not None else bool(keys[kc])

        mx = float(held("right", pygame.K_d) or keys[pygame.K_RIGHT]) - float(held("left", pygame.K_a) or keys[pygame.K_LEFT])
        mz = float(held("backward", pygame.K_s) or keys[pygame.K_DOWN]) - float(held("forward", pygame.K_w) or keys[pygame.K_UP])
        if held("dash", pygame.K_LSHIFT) and self.slide_cd <= 0.0 and self.stamina >= 25.0 and (abs(mx) > 0.1 or abs(mz) > 0.1):
            self.slide_timer = 0.48
            self.slide_cd = 0.65
            self.stamina -= 25.0
            self.sound.play("dash", 0.08)
        else:
            self.stamina = min(100.0, self.stamina + 22.0 * dt)

        spd = (20.5 if self.slide_timer > 0.0 else 11.8) * (1.45 if self.curry_boost_t > 0.0 else 1.0)
        if self.curry_boost_t > 0.0:
            self.stamina = 100.0
        if abs(mx) > 0.01 or abs(mz) > 0.01:
            d = normalize(vec3(mx, 0.0, mz))
            self.vel = d * spd
            self.yaw = math.atan2(d[0], d[2])
            self.waddle_phase += dt * (21.0 if self.slide_timer > 0.0 else 12.0)
        else:
            self.vel *= max(0.0, 1.0 - dt * 10.0)

        self.pos[0] += self.vel[0] * dt
        self.pos[2] += self.vel[2] * dt
        self._resolve_wall_collisions(self.pos, radius=0.92)

        if not self.on_ground:
            self.vy -= 28.0 * dt
            self.pos[1] += self.vy * dt
            if self.pos[1] <= 0.0:
                self.pos[1] = 0.0
                self.vy = 0.0
                self.on_ground = True

        # Bathtub heals hearts + refills stamina!
        if math.hypot(self.pos[0] - self.ONSEN_POS[0], self.pos[2] - self.ONSEN_POS[2]) < 4.4:
            self.stamina = 100.0
            if self.hearts < 3:
                self.hearts = 3
                self.toast = "お風呂で全回復！！ ペンペンご機嫌！"
                self.toast_timer = 2.6
                self.sound.play("unit_switch", 0.1)

        # Item collection & respawn
        for it in self.items:
            if it.collected:
                if not it.is_relic:
                    it.respawn_t -= dt
                    if it.respawn_t <= 0.0:
                        it.collected = False
                continue
            if math.hypot(self.pos[0] - it.pos[0], self.pos[2] - it.pos[2]) < 2.2:
                it.collected = True
                if it.is_relic:
                    self.relics_found.add(it.kind)
                    self.score += 350
                    self.sound.play("unit_switch", 0.05)
                    self.toast = f"謎の遺物発見：{it.label} ({len(self.relics_found)}/3)"
                    self.toast_timer = 3.0
                    if len(self.relics_found) >= 3:
                        self.trigger_tomori_easter_egg()
                        return
                else:
                    it.respawn_t = 14.0
                    if it.kind == "beer":
                        self.beers += 1
                        self.score += 150
                    else:
                        self.score += 250
                    self.sound.play("vn_choice", 0.05)
                    self.toast = it.label
                    self.toast_timer = 1.6

        # Patrol NPC AI + Wall-Occluded Vision Cone Detection!
        for npc in self.patrols:
            wx, wz = npc.waypoints[npc.wp_idx]
            to_wp = vec3(wx - npc.pos[0], 0.0, wz - npc.pos[2])
            d_wp = float(np.linalg.norm(to_wp))
            if d_wp < 1.0:
                npc.wp_idx = (npc.wp_idx + 1) % len(npc.waypoints)
            else:
                dir_wp = to_wp / d_wp
                npc.pos = npc.pos + dir_wp * (npc.speed * dt)
                npc.yaw = math.atan2(dir_wp[0], dir_wp[2])

            if self.invuln_timer <= 0.0:
                to_p = vec3(self.pos[0] - npc.pos[0], 0.0, self.pos[2] - npc.pos[2])
                dp = float(np.linalg.norm(to_p))
                if dp < npc.vision_range and dp > 0.01:
                    fwd = vec3(math.sin(npc.yaw), 0.0, math.cos(npc.yaw))
                    dot = float(np.dot(fwd, to_p / dp))
                    if dot >= math.cos(npc.vision_half_angle) and self._has_line_of_sight(npc.pos, self.pos):
                        self.trigger_catch_cutscene(npc)
                        return

        # Smooth elevated follow camera framing Pen Pen cleanly inside the enlarged 3LDK condo!
        desired = vec3(self.pos[0] * 0.65, 22.0, self.pos[2] * 0.62 + 23.0)
        self.cam_pos = self.cam_pos + (desired - self.cam_pos) * min(1.0, dt * 6.5)
        tgt = vec3(self.pos[0] * 0.72, 1.2, self.pos[2] * 0.72 - 2.0)
        self.view_mat = mat4_look_at(self.cam_pos, tgt, vec3(0.0, 1.0, 0.0))
        self.proj_mat = mat4_perspective(50.0, self.aspect, 0.5, 260.0)

    def _render_apartment_props(self, renderer: Renderer3D) -> None:
        props = self.assets["props"]
        # Kitchen NW appliances
        renderer.draw_cel_mesh(props["fridge_main"], mat4_trs(tuple(self.MAIN_FRIDGE_POS), (0.0, 0.0, 0.0)), tint=(0.86, 0.88, 0.90), outline_width=0.025)
        renderer.draw_cel_mesh(props["fridge_penpen"], mat4_trs(tuple(self.FRIDGE_POS), (0.0, 0.16, 0.0)), tint=(0.84, 0.90, 0.96), outline_width=0.025)
        renderer.draw_cel_mesh(props["gas_stove"], mat4_trs((-29.0, 0.0, -26.5), (0.0, 0.0, 0.0)), tint=(0.86, 0.86, 0.88), outline_width=0.02)
        renderer.draw_cel_mesh(props["kitchen_sink"], mat4_trs((-34.4, 1.45, -18.5), (0.0, math.pi * 0.5, 0.0)), tint=(0.86, 0.88, 0.90), outline_width=0.02)
        renderer.draw_cel_mesh(props["microwave"], mat4_trs((-34.5, 2.02, -22.5), (0.0, math.pi * 0.5, 0.0)), tint=(0.86, 0.86, 0.88), outline_width=0.015)
        renderer.draw_cel_mesh(props["rice_cooker"], mat4_trs((-34.5, 2.02, -14.2), (0.0, math.pi * 0.5, 0.0)), tint=(0.86, 0.86, 0.88), outline_width=0.015)
        # Central LDK Living & Dining furniture
        renderer.draw_cel_mesh(props["dining_table"], mat4_trs((0.0, 0.0, 0.0)), tint=(0.90, 0.88, 0.86), outline_width=0.025)
        # Messy decorative Yebisu beer cans on dining table (authentic Misato condo touch!)
        for cx, cz in ((-1.0, -0.5), (1.1, 0.4), (0.3, -1.1)):
            renderer.draw_cel_mesh(self.assets["beer_can"], mat4_trs((cx, 1.85, cz), scale=(0.55, 0.55, 0.55)), outline_width=0.015)
        renderer.draw_cel_mesh(props["sofa"], mat4_trs((0.0, 0.0, -12.3), (0.0, math.pi, 0.0)), tint=(0.86, 0.84, 0.86), outline_width=0.025)
        renderer.draw_cel_mesh(props["tv_stand"], mat4_trs((0.0, 0.0, -24.6), (0.0, 0.0, 0.0)), tint=(0.88, 0.86, 0.84), outline_width=0.025)
        renderer.draw_cel_mesh(props["crt_tv"], mat4_trs((0.0, 1.35, -24.6), (0.0, 0.0, 0.0)), tint=(0.68, 0.70, 0.74), outline_width=0.025)
        # Live glowing 3D CRT screen face when TV is ON!
        if self.tv_ch > 0:
            tv_col = self.TV_CHANNELS[self.tv_ch][2]
            pulse = 0.78 + 0.22 * math.sin(self.elapsed * 9.0)
            renderer.draw_fx_mesh(
                self.env_meshes["beam_box"],
                mat4_trs((0.0, 2.15, -23.88), scale=(1.12, 0.82, 0.08)),
                color=(tv_col[0], tv_col[1], tv_col[2], 0.85 * pulse),
                additive=True,
            )
        # SDAT Cassette Player on tatami bedside table in Shinji's Room
        renderer.draw_cel_mesh(props["sdat_player"], mat4_trs((self.SDAT_POS[0], 0.22, self.SDAT_POS[2]), (0.0, self.elapsed * 0.6, 0.0), (1.4, 1.4, 1.4)), tint=(0.84, 0.90, 0.96), outline_width=0.02)
        renderer.draw_fx_mesh(
            self.env_meshes["cross_pillar"],
            mat4_trs((self.SDAT_POS[0], 0.0, self.SDAT_POS[2]), (0.0, self.elapsed * 1.4, 0.0), (0.55, 2.6, 0.55)),
            color=(0.35, 0.88, 1.0, 0.20),
            additive=True,
        )
        # Microwave Instant Curry Bowl on Kitchen counter (hides while reheating!)
        if self.curry_cd <= 0.0:
            renderer.draw_cel_mesh(props["curry_bowl"], mat4_trs((self.CURRY_POS[0], 2.02, self.CURRY_POS[2]), (0.0, self.elapsed * 0.5, 0.0), (1.5, 1.5, 1.5)), tint=(0.94, 0.92, 0.88), outline_width=0.018)
            if int(self.elapsed * 4) % 2 == 0:
                renderer.draw_fx_mesh(
                    self.env_meshes["sphere"],
                    mat4_trs((self.CURRY_POS[0], 2.75 + (self.elapsed * 1.2) % 0.9, self.CURRY_POS[2]), scale=(0.24, 0.24, 0.24)),
                    color=(0.96, 0.96, 1.0, 0.36),
                    additive=True,
                )
        # NE Japanese Bath / Onsen Room
        renderer.draw_cel_mesh(props["bathtub"], mat4_trs(tuple(self.ONSEN_POS), (0.0, 0.0, 0.0)), tint=(0.86, 0.88, 0.90), outline_width=0.025)
        renderer.draw_cel_mesh(props["bath_stool"], mat4_trs((25.0, 0.0, -20.0)), tint=(0.88, 0.86, 0.82), outline_width=0.02)
        renderer.draw_cel_mesh(props["bath_towel"], mat4_trs((25.0, 0.72, -20.0)), tint=(0.88, 0.88, 0.90), outline_width=0.015)
        # SW Shinji's Room (navy-tinted futon) & SE Asuka's Room (crimson-tinted futon)
        renderer.draw_cel_mesh(props["futon_bed"], mat4_trs((-32.5, 0.0, 21.4), (0.0, math.pi * 0.5, 0.0), (1.35, 1.0, 1.25)), tint=(0.66, 0.74, 0.92), outline_width=0.022)
        renderer.draw_cel_mesh(props["futon_bed"], mat4_trs((32.5, 0.0, 21.4), (0.0, -math.pi * 0.5, 0.0), (1.35, 1.0, 1.25)), tint=(0.94, 0.62, 0.62), outline_width=0.022)

    def render_3d(self, renderer: Renderer3D) -> None:
        if self.dance_active:
            old_bloom = renderer.bloom_strength
            renderer.bloom_strength = 0.14
            renderer.begin_frame(self.view_mat, self.proj_mat, self.cam_pos, 0.0, 0.0, self.elapsed, berserk=0.0, atmosphere=self.WINTER_ATM)
            renderer.draw_cel_mesh(self.assets["snow_stage"], mat4_trs((0.0, 0.0, 0.0)), outline_width=0.0)
            pose = self._compute_dance_pose(self.dance_t)
            renderer.draw_ground_shadow(float(pose["pos"][0]), float(pose["pos"][2]), 1.35, alpha=0.45)
            is_flying = self.dance_t >= 36.8
            br = pose["body_rot"]
            draw_tomori_penguin_rig(
                renderer,
                self.assets,
                pose["pos"],
                body_rot=br,
                head_rot=pose["head_rot"],
                wing_l_rot=pose["wl"],
                wing_r_rot=pose["wr"],
                foot_l_rot=pose["fl"],
                foot_r_rot=pose["fr"],
                expr=pose["expr"],
                scale=1.18,
                spine_bend=None if is_flying else (br[0] * 0.85, 0.0, br[2] * 0.85),
            )
            sph = self.env_meshes["sphere"]
            for sx, sy, sz, _sp in self.snow_flakes:
                renderer.draw_fx_mesh(sph, mat4_trs((sx, sy, sz), scale=(0.08, 0.08, 0.08)), color=(0.90, 0.94, 1.0, 0.72), additive=True)
            renderer._resolve_bloom_to_screen()
            renderer.bloom_strength = old_bloom
            return

        old_bloom = renderer.bloom_strength
        renderer.bloom_strength = 0.16
        renderer.begin_frame(self.view_mat, self.proj_mat, self.cam_pos, 0.0, 0.25, self.elapsed, berserk=0.0, atmosphere=self.APT_ATM)
        renderer.draw_cel_mesh(self.assets["apartment"], mat4_trs((0.0, 0.0, 0.0)), outline_width=0.025)
        self._render_apartment_props(renderer)

        # Render glowing collectibles
        props = self.assets["props"]
        for it in self.items:
            if it.collected:
                continue
            bob = math.sin(self.elapsed * 3.8 + it.pos[0]) * 0.22
            if it.is_relic:
                m_it = mat4_trs((it.pos[0], 0.5 + bob, it.pos[2]), (0.0, self.elapsed * 1.8, 0.0), (1.25, 1.25, 1.25))
                renderer.draw_cel_mesh(self.assets[it.kind], m_it, emissive=0.45, outline_width=0.035)
                renderer.draw_fx_mesh(
                    self.env_meshes["cross_pillar"],
                    mat4_trs((it.pos[0], 0.0, it.pos[2]), (0.0, self.elapsed * 1.2, 0.0), (0.85, 5.8, 0.85)),
                    color=(0.45, 0.88, 1.0, 0.24),
                    additive=True,
                )
            elif it.kind == "beer":
                renderer.draw_cel_mesh(self.assets["beer_can"], mat4_trs((it.pos[0], 0.25 + bob * 0.5, it.pos[2]), (0.0, self.elapsed, 0.0), (1.35, 1.35, 1.35)), emissive=0.35, outline_width=0.028)
            else:
                renderer.draw_cel_mesh(props["tv_remote"], mat4_trs((it.pos[0], 0.6 + bob * 0.4, it.pos[2]), (1.15, self.elapsed * 0.9, 0.0), (1.8, 1.8, 1.8)), tint=(0.90, 0.90, 0.94), outline_width=0.025)

        # Render Friendly Cooking/Tidying Ally Shinji Ikari!
        if not self.dance_active:
            renderer.draw_ground_shadow(float(self.shinji_pos[0]), float(self.shinji_pos[2]), 1.35, alpha=0.38)
            s_mode = "shinji_wave" if self.shinji_wave_t > 0.0 else ("shinji_cook" if self.shinji_pause > 0.0 else "walk")
            draw_patrol_char_rig(renderer, self.assets["shinji_rig"], self.shinji_pos, self.shinji_yaw, self.elapsed * 6.0, s_mode, self.elapsed)

        # --- Special Scene Overrides: 3D Caught Cutscene vs 3D Bathroom Tub Game Over vs Normal Patrol ---
        if self.catch_active and self.catch_npc is not None:
            npc = self.catch_npc
            fwd = vec3(math.sin(npc.yaw), 0.0, math.cos(npc.yaw))
            # Draw non-catching NPC normally
            for other in self.patrols:
                if other is not npc:
                    renderer.draw_ground_shadow(float(other.pos[0]), float(other.pos[2]), 1.4, alpha=0.42)
                    draw_patrol_char_rig(renderer, self.assets[other.rig_key], other.pos, other.yaw, self.elapsed * 6.0, "walk")
            renderer.draw_ground_shadow(float(npc.pos[0]), float(npc.pos[2]), 1.6, alpha=0.48)
            if npc.rig_key == "misato_rig":
                draw_patrol_char_rig(renderer, self.assets["misato_rig"], npc.pos, npc.yaw, pose_mode="misato_hug", pose_t=self.catch_timer)
                # Pen Pen scooped up into Misato's arms, flapping frantically!
                lift = min(1.0, self.catch_timer / 0.42)
                pp_pos = npc.pos + fwd * 1.15 + vec3(0.0, 1.55 * lift + math.sin(self.catch_timer * 18.0) * 0.12, 0.0)
                flap = 0.65 + math.sin(self.catch_timer * 32.0) * 0.55
                draw_penpen_rig(
                    renderer, self.assets, pp_pos,
                    body_rot=(0.15, npc.yaw + math.pi, math.sin(self.catch_timer * 24.0) * 0.25),
                    wing_l_rz=flap, wing_r_rz=-flap,
                    foot_l_rx=math.sin(self.catch_timer * 28.0) * 0.75,
                    foot_r_rx=-math.sin(self.catch_timer * 28.0) * 0.75,
                    scale=0.98,
                )
            else:
                draw_patrol_char_rig(renderer, self.assets["asuka_rig"], npc.pos, npc.yaw, pose_mode="asuka_kick", pose_t=self.catch_timer)
                # Pen Pen flies & tumbles backward in comic arc after kick impact (t=0.42s)!
                if self.catch_timer < 0.42:
                    pp_pos = npc.pos + fwd * 1.8
                    draw_penpen_rig(renderer, self.assets, pp_pos, body_rot=(0.0, npc.yaw + math.pi, 0.0), wing_l_rz=0.75, wing_r_rz=-0.75, scale=0.98)
                else:
                    u = (self.catch_timer - 0.42) / max(0.01, self.catch_dur - 0.42)
                    pp_pos = npc.pos + fwd * (1.8 + u * 8.2) + vec3(0.0, max(0.0, math.sin(min(1.0, u * 1.25) * math.pi) * 3.1), 0.0)
                    draw_penpen_rig(
                        renderer, self.assets, pp_pos,
                        body_rot=(u * 7.2, npc.yaw + math.pi, u * 2.5),
                        wing_l_rz=0.95, wing_r_rz=-0.95,
                        scale=0.98,
                    )
        elif self.game_over:
            # 3D Steaming Japanese Furo Tub Finale: Pen Pen soaking w/ white towel on head + triumphant Misato & Asuka!
            tub_bob = math.sin(self.elapsed * 2.6) * 0.14
            pp_tub = vec3(self.ONSEN_POS[0], 0.45 + tub_bob, self.ONSEN_POS[2])
            draw_penpen_rig(
                renderer, self.assets, pp_tub,
                body_rot=(0.08, -0.35 + math.sin(self.elapsed * 1.2) * 0.18, 0.0),
                wing_l_rz=0.35 + math.sin(self.elapsed * 4.0) * 0.12,
                wing_r_rz=-0.35 - math.sin(self.elapsed * 4.0) * 0.12,
                scale=0.96,
            )
            # Folded white bath towel perched neatly on top of Pen Pen's head!
            renderer.draw_cel_mesh(
                props["bath_towel"],
                mat4_trs((pp_tub[0], pp_tub[1] + 2.62, pp_tub[2] + 0.10), (0.08, -0.25, 0.0), (0.72, 0.72, 0.72)),
                tint=(0.90, 0.90, 0.92), outline_width=0.015,
            )
            # Rising soap bubbles!
            sph = self.env_meshes["sphere"]
            for bx, by, bz, _bs in self.bath_bubbles:
                renderer.draw_fx_mesh(sph, mat4_trs((bx, by, bz), scale=(0.24, 0.24, 0.24)), color=(0.86, 0.96, 1.0, 0.60), additive=True)
            # Misato & Asuka standing triumphantly beside the tub!
            draw_patrol_char_rig(renderer, self.assets["misato_rig"], self.ONSEN_POS + vec3(-3.8, 0.0, 2.2), 0.72, pose_mode="victory", pose_t=self.elapsed)
            draw_patrol_char_rig(renderer, self.assets["asuka_rig"], self.ONSEN_POS + vec3(3.4, 0.0, 2.6), -0.68, pose_mode="victory", pose_t=self.elapsed + 1.0)
        else:
            # Normal patrol rendering with 3D ground vision cones!
            for npc in self.patrols:
                renderer.draw_ground_shadow(float(npc.pos[0]), float(npc.pos[2]), 1.45, alpha=0.42)
                draw_patrol_char_rig(renderer, self.assets[npc.rig_key], npc.pos, npc.yaw, self.elapsed * 7.8, "walk")
                pts = [vec3(npc.pos[0], 0.18, npc.pos[2])]
                for k in range(13):
                    ang = npc.yaw - npc.vision_half_angle + (2.0 * npc.vision_half_angle) * (k / 12.0)
                    pts.append(vec3(npc.pos[0] + math.sin(ang) * npc.vision_range, 0.18, npc.pos[2] + math.cos(ang) * npc.vision_range))
                pts.append(vec3(npc.pos[0], 0.18, npc.pos[2]))
                renderer.draw_line_strip(np.array(pts, dtype=np.float32), color=npc.color, width=3.2)

            if self.invuln_timer <= 0.0 or int(self.elapsed * 16) % 2 == 0:
                renderer.draw_ground_shadow(float(self.pos[0]), float(self.pos[2]), 1.15, alpha=0.48)
                moving = float(np.linalg.norm(self.vel)) > 1.0
                if self.slide_timer > 0.0:
                    draw_penpen_rig(
                        renderer, self.assets, self.pos + vec3(0.0, 0.72, 0.0),
                        body_rot=(1.32, self.yaw, math.sin(self.waddle_phase) * 0.08),
                        head_rot=(-0.85, 0.0, 0.0),
                        wing_l_rz=0.72, wing_r_rz=-0.72,
                        scale=1.02,
                    )
                else:
                    roll = math.sin(self.waddle_phase) * 0.20 if moving else 0.0
                    flap = abs(math.sin(self.elapsed * 14.0)) * 0.65 if not self.on_ground else (0.28 + abs(math.sin(self.waddle_phase)) * 0.22 if moving else 0.20)
                    draw_penpen_rig(
                        renderer, self.assets, self.pos,
                        body_rot=(0.06 if moving else 0.0, self.yaw, roll),
                        head_rot=(0.0, math.sin(self.elapsed * 2.2) * 0.12, -roll * 0.5),
                        wing_l_rz=flap, wing_r_rz=-flap,
                        foot_l_rx=math.sin(self.waddle_phase) * 0.45 if moving else 0.0,
                        foot_r_rx=-math.sin(self.waddle_phase) * 0.45 if moving else 0.0,
                        scale=1.02,
                    )

        renderer._resolve_bloom_to_screen()
        renderer.bloom_strength = old_bloom

    def render_hud(self, surf: pygame.Surface) -> None:
        surf.fill((0, 0, 0, 0))
        w, h = WINDOW_WIDTH, WINDOW_HEIGHT

        if self.dance_active:
            if self.flashbang_alpha > 0.01:
                ov = pygame.Surface((w, h), pygame.SRCALPHA)
                ov.fill((255, 255, 255, int(min(1.0, self.flashbang_alpha) * 255)))
                surf.blit(ov, (0, 0))
            for dm in self.danmaku:
                sh = self.f_dm.render(dm.text, True, (0, 0, 0))
                tx = self.f_dm.render(dm.text, True, dm.color)
                surf.blit(sh, (int(dm.x) + 2, int(dm.y) + 2))
                surf.blit(tx, (int(dm.x), int(dm.y)))
            top_txt = "我知道你们想听什么"
            t_sh = self.f_zh_lg.render(top_txt, True, (18, 12, 6))
            t_fg = self.f_zh_lg.render(top_txt, True, (255, 224, 38))
            surf.blit(t_sh, (w // 2 - t_fg.get_width() // 2 + 3, 24))
            surf.blit(t_fg, (w // 2 - t_fg.get_width() // 2, 21))
            if self.dance_subtitle:
                s_fg = self.f_sub_vid.render(self.dance_subtitle, True, HUD_WHITE)
                s_sh = self.f_sub_vid.render(self.dance_subtitle, True, (0, 0, 0))
                sx, sy = w // 2 - s_fg.get_width() // 2, h - 98
                for ox, oy in ((-2, -2), (2, -2), (-2, 2), (2, 2), (0, 3)):
                    surf.blit(s_sh, (sx + ox, sy + oy))
                surf.blit(s_fg, (sx, sy))
            bar = self.f_xs.render(f"高松灯ペンギン彩蛋 // {self.dance_t:04.1f}s / {self.dance_dur:04.1f}s   |   [SPACE] 弾幕発射   |   [R] 冷蔵庫へ戻る   |   [ESC] タイトル", True, HUD_CYAN)
            pygame.draw.rect(surf, (10, 10, 18, 185), (w // 2 - bar.get_width() // 2 - 14, h - 38, bar.get_width() + 28, 28))
            surf.blit(bar, (w // 2 - bar.get_width() // 2, h - 33))
            return

        # --- Comic Caught Cutscene Overlay! ---
        if self.catch_active and self.catch_npc is not None:
            npc = self.catch_npc
            # Crisp comic alert flash during first 0.25s
            if self.catch_timer < 0.24:
                fv = pygame.Surface((w, h), pygame.SRCALPHA)
                fv.fill((255, 224, 180, int((1.0 - self.catch_timer / 0.24) * 145)))
                surf.blit(fv, (0, 0))
            # Dramatic cinema black letterbox bars
            pygame.draw.rect(surf, (8, 6, 14), (0, 0, w, 66))
            pygame.draw.rect(surf, (8, 6, 14), (0, h - 86, w, 86))
            # Speech banner & anime comic marks
            msg_col = HUD_RED if npc.rig_key == "misato_rig" else HUD_AMBER_BRIGHT
            if npc.rig_key == "asuka_rig":
                _draw_anime_anger_mark(surf, w // 2 + 240, 150, 32)
                if self.catch_timer >= 0.36 and self.catch_timer < 0.72:
                    _draw_comic_starburst(surf, w // 2, h // 2 - 20, 42, 92, 10, (255, 230, 62))
            else:
                # Cute dizzy orbiting stars for Misato bear hug!
                for k in range(3):
                    ang = self.catch_timer * 6.0 + k * math.tau / 3.0
                    _draw_comic_starburst(surf, int(w // 2 + math.cos(ang) * 90), int(185 + math.sin(ang) * 24), 7, 16, 5, (255, 236, 78))
            exc = self.f_lg.render("！！ 発見 ！！", True, msg_col)
            surf.blit(exc, (w // 2 - exc.get_width() // 2, 12))
            line = self.f_md.render(npc.alert_msg, True, HUD_WHITE)
            surf.blit(line, (w // 2 - line.get_width() // 2, h - 62))
            return

        # --- Stealth Apartment HUD ---
        pygame.draw.rect(surf, (14, 12, 26, 224), (20, 16, 368, 106))
        pygame.draw.rect(surf, HUD_CYAN, (20, 16, 368, 106), 2)
        draw_hex_polygon(surf, 50, 46, 17, HUD_AMBER_BRIGHT, 2)
        surf.blit(self.f_sm.render("PEN² ミサト宅 3LDK潜入作戦", True, HUD_AMBER_BRIGHT), (76, 26))
        surf.blit(self.f_xs.render(f"ライフ：{self.hearts}/3   |   スコア：{self.score:,}   |   ビール：{self.beers}", True, HUD_WHITE), (32, 54))
        surf.blit(self.f_xs.render(f"現在地：{tr(self._current_room_name())}", True, HUD_AMBER), (32, 76))
        surf.blit(self.f_xs.render(f"謎の遺物：{len(self.relics_found)}/3   |   [N] {self.bgm_label}", True, HUD_GREEN if len(self.relics_found) >= 2 else HUD_CYAN), (32, 98))

        # Floating 3D-projected landmark tags (hidden during Bath Tub Game Over finale!)
        if not self.game_over:
            for it in self.items:
                if not it.collected and it.is_relic:
                    pr = project_to_screen(it.pos + vec3(0.0, 2.5, 0.0), self.view_mat, self.proj_mat, w, h)
                    if pr:
                        lb = self.f_xs.render(f"★ {tr(it.label)}", True, HUD_CYAN)
                        surf.blit(lb, (int(pr[0]) - lb.get_width() // 2, int(pr[1]) - 10))
            pr_fr = project_to_screen(self.FRIDGE_POS + vec3(0.0, 3.8, 0.0), self.view_mat, self.proj_mat, w, h)
            if pr_fr:
                lb = self.f_xs.render("PEN² 冷蔵庫 [SPACE]×5", True, HUD_AMBER_BRIGHT)
                surf.blit(lb, (int(pr_fr[0]) - lb.get_width() // 2, int(pr_fr[1]) - 10))
            pr_on = project_to_screen(self.ONSEN_POS + vec3(0.0, 2.8, 0.0), self.view_mat, self.proj_mat, w, h)
            if pr_on:
                lb = self.f_xs.render("お風呂 (全回復)", True, HUD_GREEN)
                surf.blit(lb, (int(pr_on[0]) - lb.get_width() // 2, int(pr_on[1]) - 10))

            # Contextual [E] interaction prompt!
            near_it = self._nearest_interactable()
            if near_it and not self.catch_active:
                _, prompt_txt, wpos = near_it
                pr_e = project_to_screen(wpos, self.view_mat, self.proj_mat, w, h)
                if pr_e:
                    pl = self.f_sm.render(prompt_txt, True, HUD_AMBER_BRIGHT)
                    px_e = max(12, min(w - pl.get_width() - 28, int(pr_e[0]) - pl.get_width() // 2 - 10))
                    py_e = max(84, min(h - 90, int(pr_e[1]) - 16))
                    pygame.draw.rect(surf, (14, 12, 26, 228), (px_e, py_e, pl.get_width() + 20, 30))
                    pygame.draw.rect(surf, HUD_AMBER_BRIGHT, (px_e, py_e, pl.get_width() + 20, 30), 2)
                    surf.blit(pl, (px_e + 10, py_e + 4))

        # Retro Orange-Amber SDAT Cassette Overlay Widget!
        if self.sdat_popup_t > 0.0 and not self.game_over:
            num, _, lbl = self.SDAT_TRACKS[self.sdat_idx]
            sw, sh = 290, 122
            sx, sy = w - sw - 22, h - sh - 56
            pygame.draw.rect(surf, (18, 12, 8, 232), (sx, sy, sw, sh))
            pygame.draw.rect(surf, HUD_AMBER_BRIGHT, (sx, sy, sw, sh), 2)
            surf.blit(self.f_xs.render(f"SONY SDAT // TRACK {num}", True, HUD_AMBER_BRIGHT), (sx + 14, sy + 10))
            # Twin spinning cassette reels
            for rcx in (sx + 82, sx + 208):
                pygame.draw.circle(surf, (44, 34, 24), (rcx, sy + 64), 24)
                pygame.draw.circle(surf, HUD_AMBER, (rcx, sy + 64), 24, 2)
                for k in range(3):
                    a = self.elapsed * 5.0 + k * math.tau / 3.0
                    pygame.draw.line(surf, HUD_AMBER_BRIGHT, (rcx, sy + 64), (rcx + int(math.cos(a) * 18), sy + 64 + int(math.sin(a) * 18)), 3)
            surf.blit(self.f_xs.render(lbl, True, HUD_WHITE), (sx + 14, sy + 96))

        # Retro 1995 CRT TV Picture-in-Picture (PIP) Box!
        if self.tv_popup_t > 0.0 and self.tv_ch > 0 and not self.game_over:
            _, cname, tv_c, cdesc = self.TV_CHANNELS[self.tv_ch]
            tw, th = 310, 152
            tx, ty = w - tw - 22, 66
            pygame.draw.rect(surf, (20, 22, 28, 240), (tx, ty, tw, th))
            pygame.draw.rect(surf, HUD_CYAN, (tx, ty, tw, th), 3)
            scr = pygame.Rect(tx + 10, ty + 10, tw - 20, th - 48)
            rgb_c = (int(tv_c[0] * 175), int(tv_c[1] * 175), int(tv_c[2] * 175))
            pygame.draw.rect(surf, rgb_c, scr)
            for sy_ln in range(scr.top + 3, scr.bottom, 5):
                pygame.draw.line(surf, (10, 12, 18), (scr.left, sy_ln), (scr.right, sy_ln), 1)
            ch_t = self.f_md.render(cname, True, HUD_WHITE)
            surf.blit(ch_t, (scr.centerx - ch_t.get_width() // 2, scr.centery - ch_t.get_height() // 2))
            font_sub = self.f_dm if self.tv_ch == 4 else self.f_xs
            desc_t = font_sub.render(cdesc[:24], True, HUD_AMBER_BRIGHT)
            surf.blit(desc_t, (tx + 12, ty + th - 30))

        # Curry Speed Boost Badge!
        if self.curry_boost_t > 0.0 and not self.game_over:
            cb = self.f_sm.render(f"カレー激辛ブースト {self.curry_boost_t:.1f}s (速度1.45x)", True, HUD_AMBER_BRIGHT)
            pygame.draw.rect(surf, (46, 20, 10, 225), (20, 130, cb.get_width() + 26, 30))
            pygame.draw.rect(surf, HUD_AMBER_BRIGHT, (20, 130, cb.get_width() + 26, 30), 2)
            surf.blit(cb, (33, 134))

        # Toast banner (placed clear of top-left card!)
        if self.toast_timer > 0.0 and self.toast and not self.game_over:
            tt = self.f_sm.render(self.toast, True, HUD_WHITE)
            bx = max(408, w // 2 - tt.get_width() // 2 - 18)
            pygame.draw.rect(surf, (16, 14, 30, 224), (bx, 20, tt.get_width() + 36, 36))
            pygame.draw.rect(surf, HUD_AMBER, (bx, 20, tt.get_width() + 36, 36), 2)
            surf.blit(tt, (bx + 18, 27))

        # Bottom Controls Bar
        ctrl = self.f_xs.render("WASD 移動 | SHIFT スライド | SPACE 跳躍 | E 調べる/会話 | N BGM切替 | T 高松灯 | ESC 戻る", True, HUD_WHITE)
        pygame.draw.rect(surf, (12, 12, 22, 210), (w // 2 - ctrl.get_width() // 2 - 18, h - 42, ctrl.get_width() + 36, 30))
        pygame.draw.rect(surf, HUD_AMBER, (w // 2 - ctrl.get_width() // 2 - 18, h - 42, ctrl.get_width() + 36, 30), 1)
        surf.blit(ctrl, (w // 2 - ctrl.get_width() // 2, h - 36))

        if self.game_over:
            # Semi-transparent banner at bottom so player clearly enjoys the 3D steaming bathtub finale!
            pygame.draw.rect(surf, (16, 10, 22, 212), (w // 2 - 390, h - 168, 780, 114))
            pygame.draw.rect(surf, HUD_RED, (w // 2 - 390, h - 168, 780, 114), 3)
            go = self.f_lg.render("捕獲完了！強制お風呂タイム！", True, HUD_AMBER_BRIGHT)
            rt = self.f_sm.render("[R] リトライ   |   [T] 高松灯ペンギンダンスを見る   |   [ESC] タイトルへ", True, HUD_WHITE)
            surf.blit(go, (w // 2 - go.get_width() // 2, h - 154))
            surf.blit(rt, (w // 2 - rt.get_width() // 2, h - 98))
