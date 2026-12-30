"""V6 Upgraded Crossover Live Rhythm Stage:
4 Selectable Theme Songs (Hitoshizuku / Cruel Angel's Thesis / Fly Me to the Moon / Decisive Battle),
NORMAL / HARD Charts, Sweeping Neon Spotlight Beams, [P] Pause, Mouse Lane Clicks, Drum SFX & Full IME Scancode Safety!
"""

from __future__ import annotations

from dataclasses import dataclass
import json
import math
from pathlib import Path
import random
import numpy as np
import pygame

from src.angel_models import SculptBuilder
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
    get_app_root,
)
from src.engine3d import Renderer3D
from src.hud import load_eva_font
from src.i18n import tr
from src.input_sys import (
    SCAN_A,
    SCAN_D,
    SCAN_DOWN,
    SCAN_F,
    SCAN_J,
    SCAN_K,
    SCAN_LEFT,
    SCAN_P,
    SCAN_R,
    SCAN_RIGHT,
    SCAN_S,
    SCAN_UP,
)
from src.math3d import mat4_look_at, mat4_perspective, mat4_trs, vec3
from src.meshes import MeshBuilder, set_ahoge_filter
from src.penpen_mode import draw_patrol_char_rig, draw_penpen_rig, draw_tomori_penguin_rig
from src.penpen_models import _euler_to_mat3, build_penpen_and_tomori_assets


def _make_unit_box():
    mb = MeshBuilder()
    mb.add_box((0.0, 0.0, 0.0), (1.0, 1.0, 1.0), (1.0, 1.0, 1.0))
    return mb.build()


def _build_cello_and_bow_meshes():
    """Sculpt a genuine cel-shaded hourglass wooden cello (grounded endpin at y=0) + pernambuco bow (frog at origin)."""
    sb = SculptBuilder()
    wood_main = (0.64, 0.28, 0.10)
    wood_top = (0.76, 0.42, 0.16)
    ebony = (0.11, 0.09, 0.10)
    steel = (0.78, 0.80, 0.86)
    bridge_c = (0.86, 0.72, 0.48)

    sb.add_swept_tube([(0.0, 0.0, 0.0), (0.0, 0.68, 0.0)], [(0.028, 0.028), (0.036, 0.036)], steel, sides=8, cap_ends=True)
    sb.add_loft_y([
        (0.62, 0.0, 0.0, 0.14, 0.10, wood_main),
        (0.76, 0.0, 0.0, 0.56, 0.22, wood_main),
        (1.12, 0.0, 0.0, 0.68, 0.25, wood_top),
        (1.48, 0.0, 0.0, 0.58, 0.24, wood_top),
        (1.78, 0.0, 0.0, 0.36, 0.22, wood_main),
        (2.08, 0.0, 0.0, 0.52, 0.23, wood_top),
        (2.38, 0.0, 0.0, 0.42, 0.20, wood_main),
        (2.54, 0.0, 0.0, 0.12, 0.12, wood_main),
    ], sectors=18, cap_bottom=True, cap_top=True)
    sb.add_swept_tube([(0.0, 0.68, 0.25), (0.0, 1.38, 0.26)], [(0.11, 0.03), (0.14, 0.03)], ebony, sides=6, cap_ends=True)
    sb.add_swept_tube([(-0.18, 1.72, 0.29), (0.18, 1.72, 0.29)], [(0.03, 0.08), (0.03, 0.08)], bridge_c, sides=6, cap_ends=True)
    for sx in (-0.28, 0.28):
        sb.add_swept_tube([(sx, 1.48, 0.24), (sx * 0.85, 1.76, 0.24), (sx * 0.96, 1.98, 0.23)], [(0.025, 0.02), (0.032, 0.02), (0.025, 0.02)], ebony, sides=6, cap_ends=True)
    sb.add_swept_tube([(0.0, 2.50, 0.02), (0.0, 3.68, 0.08)], [(0.075, 0.085), (0.065, 0.075)], wood_top, sides=8, cap_ends=True)
    sb.add_swept_tube([(0.0, 1.92, 0.26), (0.0, 3.66, 0.16)], [(0.095, 0.035), (0.062, 0.03)], ebony, sides=6, cap_ends=True)
    sb.add_swept_tube([(0.0, 3.66, 0.08), (0.0, 3.98, 0.05), (0.0, 4.10, 0.16), (0.0, 3.98, 0.22)], [(0.07, 0.09), (0.06, 0.08), (0.05, 0.06), (0.04, 0.04)], wood_main, sides=8, cap_ends=True)
    for st_x in (-0.06, -0.02, 0.02, 0.06):
        sb.add_swept_tube([(st_x, 1.38, 0.29), (st_x, 1.72, 0.34), (st_x * 0.65, 3.66, 0.19)], [(0.010, 0.010)] * 3, steel, sides=5, cap_ends=True)
    cello_mesh = sb.build(pre_smooth=True)

    bsb = SculptBuilder()
    bsb.add_swept_tube([(0.0, 0.0, 0.0), (0.20, 0.0, 0.0)], [(0.045, 0.055), (0.045, 0.055)], ebony, sides=6, cap_ends=True)
    bsb.add_swept_tube([(0.0, 0.05, 0.0), (0.98, 0.02, 0.0), (1.92, 0.05, 0.0)], [(0.026, 0.026), (0.022, 0.022), (0.018, 0.018)], (0.58, 0.22, 0.10), sides=6, cap_ends=True)
    bsb.add_swept_tube([(0.08, -0.02, 0.0), (1.88, -0.01, 0.0)], [(0.018, 0.010), (0.018, 0.010)], (0.94, 0.92, 0.86), sides=5, cap_ends=True)
    bow_mesh = bsb.build(pre_smooth=True)
    return cello_mesh, bow_mesh


@dataclass
class LiveNote:
    time: float
    lane: int        # 0..3 -> A, S, D, F
    hit: bool = False
    missed: bool = False


LIVE_SETLIST: tuple[dict, ...] = (
    {
        "id": "hitoshizuku",
        "title": "壱雫空 (MyGO!!!!! OP)",
        "file": "bgm_mygo_hitoshizuku.mp3",
        "bpm": 102.0,
        "dur": 90.87,
        "accent": (96, 214, 255),
        "danmaku": ("壱雫空神曲!", "迷子でもいい!", "一辈子组乐队!", "高松灯企鹅!", "PEN² 鼓手太强了!", "88888888!"),
        "subs": (
            (0.0, 10.0, "【OP】《壱雫空》(Hitoshizuku) — BanG Dream! It's MyGO!!!!!"),
            (10.0, 29.5, "【LIVE】高松灯企鹅主唱 × Pen² 啤酒罐鼓 × 真嗣大提琴！"),
            (29.5, 59.5, "【歌词】迷子でもいい、迷子でも進め！（迷茫也要前行！）"),
            (59.5, 79.5, "【副歌】一辈子组乐队吧！！"),
            (79.5, 92.5, "【尾奏】全员企鹅呆毛模式 解放倒计时！"),
        ),
    },
    {
        "id": "cruel_angel",
        "title": "残酷な天使のテーゼ (EVA OP)",
        "file": "bgm_eva_cruel_angel.mp3",
        "bpm": 128.0,
        "dur": 90.0,
        "accent": (255, 118, 92),
        "danmaku": ("残酷天使!", "神级OP!", "少年よ神話になれ!", "鸟肌起来了!", "NERV全场大合唱!", "88888888!"),
        "subs": (
            (0.0, 15.0, "【EVA OP】《残酷な天使のテーゼ》— 高桥洋子"),
            (15.0, 38.0, "【LIVE】神曲响起！Pen² 惠比寿架子鼓全速爆发！"),
            (38.0, 62.0, "【副歌】少年よ 神話になれ！（少年啊，成为神话吧！）"),
            (62.0, 92.0, "【高潮】高松灯企鹅 × NERV 跨界梦幻合唱！"),
        ),
    },
    {
        "id": "fly_me",
        "title": "Fly Me to the Moon (EVA ED)",
        "file": "bgm_ost_fly_me.mp3",
        "bpm": 108.0,
        "dur": 68.0,
        "accent": (210, 148, 255),
        "danmaku": ("治愈ED!", "月球漫步!", "绫波丽的声音!", "真嗣大提琴太搭了!", "88888888!"),
        "subs": (
            (0.0, 22.0, "【EVA ED】《Fly Me to the Moon》— 经典片尾曲"),
            (22.0, 46.0, "【LIVE】月光下的温柔旋律，跟着节奏轻点吧"),
            (46.0, 70.0, "【尾奏】愿每一位迷茫的孩子都能找到归宿"),
        ),
    },
    {
        "id": "decisive",
        "title": "DECISIVE BATTLE (EVA OST)",
        "file": "bgm_ost_decisive_battle.mp3",
        "bpm": 134.0,
        "dur": 72.0,
        "accent": (255, 214, 92),
        "danmaku": ("决战进行曲!", "使徒来袭!", "全员第一战备!", "drum超燃!", "S2机关全开!", "88888888!"),
        "subs": (
            (0.0, 18.0, "【OST】《DECISIVE BATTLE》— 鹭巢诗郎"),
            (18.0, 48.0, "【LIVE】全军出击节拍！连击越高霓虹灯柱越耀眼！"),
            (48.0, 74.0, "【高潮】守住节拍！解锁全员企鹅呆毛模式！"),
        ),
    },
)


class TomoriLiveRhythmScene:
    """Upgraded multi-song 4-lane rhythm stage with NORMAL/HARD difficulty, neon spotlights, pause & full IME scancodes."""

    LANE_KEYS = (pygame.K_a, pygame.K_s, pygame.K_d, pygame.K_f)
    LANE_SCANS = (SCAN_A, SCAN_S, SCAN_D, SCAN_F)
    LANE_LABELS = ("A", "S", "D", "F")
    LANE_COLORS = ((96, 214, 255), (255, 132, 206), (255, 214, 96), (112, 255, 178))

    def __init__(self, env_meshes: dict, sound: SoundEngine, archive=None, song_index: int = 0, difficulty: str = "normal") -> None:
        self.env_meshes = env_meshes
        self._box_mesh = env_meshes.get("box") or _make_unit_box()
        self._cello_mesh, self._bow_mesh = _build_cello_and_bow_meshes()
        self.sound = sound
        self.archive = archive
        self.assets = build_penpen_and_tomori_assets()
        self.finished = False
        self.aspect = WINDOW_WIDTH / WINDOW_HEIGHT

        self.song_idx = song_index % len(LIVE_SETLIST)
        self.difficulty = difficulty if difficulty in ("normal", "hard") else "normal"
        self.paused = False

        self.charts_db: dict = {}
        cp = get_app_root() / "assets" / "sfx" / "live_charts.json"
        if cp.exists():
            try:
                self.charts_db = json.loads(cp.read_text(encoding="utf-8"))
            except Exception:
                self.charts_db = {}

        self.f_big = load_eva_font(42, serif=True, bold=True)
        self.f_lg = load_eva_font(28, serif=False, bold=True)
        self.f_md = load_eva_font(20, serif=False, bold=True)
        self.f_sm = load_eva_font(16, serif=False, bold=True)
        self.f_xs = load_eva_font(14, serif=False, bold=True)
        zh_p = Path(r"C:\Windows\Fonts\msyhbd.ttc")
        self.f_zh = pygame.font.Font(str(zh_p), 19) if zh_p.exists() else load_eva_font(19, serif=False, bold=True)

        self.prev_song_r = pygame.Rect(0, 0, 1, 1)
        self.next_song_r = pygame.Rect(0, 0, 1, 1)
        self.diff_r = pygame.Rect(0, 0, 1, 1)
        self.pause_r = pygame.Rect(0, 0, 1, 1)
        self.lane_rects: list[pygame.Rect] = []
        self._reset_run()

    @property
    def song(self) -> dict:
        return LIVE_SETLIST[self.song_idx]

    def _build_chart(self) -> list[LiveNote]:
        tid = self.song["id"]
        entry = self.charts_db.get(tid, {})
        raw = entry.get(self.difficulty) or entry.get("normal") or []
        if entry.get("duration"):
            self.song_dur = float(entry["duration"])
        else:
            self.song_dur = float(self.song["dur"])

        notes: list[LiveNote] = []
        if raw:
            pat = (0, 1, 2, 3, 2, 1, 0, 2, 1, 3, 2, 0, 3, 2, 1, 0)
            hard_pat = (0, 2, 1, 3, 0, 1, 3, 2, 1, 0, 2, 3, 1, 2, 0, 3)
            use_pat = hard_pat if self.difficulty == "hard" else pat
            for i, (t, loud) in enumerate(raw):
                ln = use_pat[i % len(use_pat)]
                notes.append(LiveNote(time=float(t), lane=ln))
                if self.difficulty == "hard":
                    if loud and i % 3 == 0:
                        notes.append(LiveNote(time=float(t), lane=(ln + 2) % 4))
                else:
                    if loud and float(t) >= self.song_dur * 0.58 and i % 5 == 0:
                        notes.append(LiveNote(time=float(t), lane=(ln + 2) % 4))
            return notes

        # Fallback algorithmic beat grid
        beat = 60.0 / float(self.song["bpm"])
        step = beat * (0.5 if self.difficulty == "hard" else 1.0)
        t = 1.8
        idx = 0
        while t < self.song_dur - 1.5:
            notes.append(LiveNote(time=t, lane=idx % 4))
            t += step
            idx += 1
        return notes

    def _reset_run(self) -> None:
        self.song_dur = float(self.song["dur"])
        self.notes = self._build_chart()
        self.song_t = 0.0
        self.elapsed = 0.0
        self.score = 0
        self.combo = 0
        self.max_combo = 0
        self.perfect = 0
        self.great = 0
        self.miss = 0
        self.judge_txt = ""
        self.judge_col = HUD_CYAN
        self.judge_t = 0.0
        self.lane_flash = [0.0, 0.0, 0.0, 0.0]
        self.drum_hit = 0.0
        self.tomori_expr = "happy"
        self.expr_t = 0.0
        self.victory = False
        self.paused = False
        self.ahoge_just_unlocked = False
        self.danmaku: list[list] = []
        self._music_ok = self.sound.play_rhythm_track(self.song["file"])

    def _toggle_pause(self) -> None:
        if self.victory:
            return
        self.paused = not self.paused
        try:
            if self.paused:
                pygame.mixer.music.pause()
            else:
                pygame.mixer.music.unpause()
        except Exception:
            pass
        self.sound.play("tv_click", 0.05)

    def _cycle_song(self, delta: int) -> None:
        self.song_idx = (self.song_idx + delta) % len(LIVE_SETLIST)
        self.sound.play("unit_switch", 0.05)
        self._reset_run()

    def _toggle_difficulty(self) -> None:
        self.difficulty = "hard" if self.difficulty == "normal" else "normal"
        self.sound.play("vn_choice", 0.05)
        self._reset_run()

    def _spawn_danmaku(self, txt: str) -> None:
        y = random.randint(114, 240)
        col = random.choice([HUD_CYAN, HUD_AMBER_BRIGHT, (255, 134, 214), HUD_GREEN, HUD_WHITE])
        self.danmaku.append([float(WINDOW_WIDTH + 20), float(y), txt, col, random.uniform(170.0, 245.0)])

    def get_accuracy(self) -> float:
        tot = max(1, self.perfect + self.great + self.miss)
        return (self.perfect * 1.0 + self.great * 0.65) / tot * 100.0

    def get_rank(self) -> str:
        acc = self.get_accuracy()
        if acc >= 88.0:
            return "S"
        if acc >= 72.0:
            return "A"
        if acc >= 55.0:
            return "B"
        return "C"

    def _hit_lane(self, lane: int) -> None:
        if self.victory or self.paused:
            return
        self.lane_flash[lane] = 0.24
        self.drum_hit = 0.26
        perf_win = 0.075 if self.difficulty == "hard" else 0.090
        great_win = 0.150 if self.difficulty == "hard" else 0.175
        mult = 1.35 if self.difficulty == "hard" else 1.0

        best: LiveNote | None = None
        best_dt = great_win
        for n in self.notes:
            if n.hit or n.missed or n.lane != lane:
                continue
            d = abs(n.time - self.song_t)
            if d < best_dt:
                best_dt = d
                best = n
        if best is None:
            return
        best.hit = True
        if best_dt <= perf_win:
            self.perfect += 1
            self.combo += 1
            self.score += int((320 + min(260, self.combo * 12)) * mult)
            self.judge_txt = "PERFECT!"
            self.judge_col = HUD_AMBER_BRIGHT
            self.tomori_expr = "happy_open"
            self.expr_t = 0.55
            if self.combo % 7 == 0:
                self._spawn_danmaku(random.choice(self.song["danmaku"]))
        else:
            self.great += 1
            self.combo += 1
            self.score += int((200 + min(150, self.combo * 8)) * mult)
            self.judge_txt = "GREAT!"
            self.judge_col = HUD_CYAN
            self.tomori_expr = "happy"
            self.expr_t = 0.40
        self.max_combo = max(self.max_combo, self.combo)
        self.judge_t = 0.55
        self.sound.play("live_drum", 0.06)

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.KEYDOWN:
            sc = getattr(event, "scancode", 0)
            if event.key == pygame.K_ESCAPE:
                self.sound.stop_bgm()
                self.finished = True
                return
            if event.key == pygame.K_p or sc == SCAN_P:
                self._toggle_pause()
                return
            if event.key == pygame.K_TAB:
                self._cycle_song(1)
                return
            if event.key == pygame.K_h:
                self._toggle_difficulty()
                return
            if event.key == pygame.K_r or sc == SCAN_R:
                if self.victory or self.paused:
                    self._reset_run()
                return
            if self.victory:
                if event.key in (pygame.K_SPACE, pygame.K_RETURN):
                    self.sound.stop_bgm()
                    self.finished = True
                return
            if self.paused:
                return

            # Full hardware scancode safety (immune to Chinese IME!)
            scan_map = {
                SCAN_A: 0, SCAN_LEFT: 0,
                SCAN_S: 1, SCAN_DOWN: 1,
                SCAN_D: 2, SCAN_UP: 2, SCAN_J: 2,
                SCAN_F: 3, SCAN_RIGHT: 3, SCAN_K: 3,
            }
            key_map = {
                pygame.K_a: 0, pygame.K_LEFT: 0,
                pygame.K_s: 1, pygame.K_DOWN: 1,
                pygame.K_d: 2, pygame.K_UP: 2, pygame.K_j: 2,
                pygame.K_f: 3, pygame.K_RIGHT: 3, pygame.K_k: 3,
            }
            if sc in scan_map:
                self._hit_lane(scan_map[sc])
            elif event.key in key_map:
                self._hit_lane(key_map[event.key])

        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            mx, my = event.pos
            if self.prev_song_r.collidepoint(mx, my):
                self._cycle_song(-1); return
            if self.next_song_r.collidepoint(mx, my):
                self._cycle_song(1); return
            if self.diff_r.collidepoint(mx, my):
                self._toggle_difficulty(); return
            if self.pause_r.collidepoint(mx, my):
                self._toggle_pause(); return
            for li, lr in enumerate(self.lane_rects):
                if lr.collidepoint(mx, my):
                    self._hit_lane(li); return

    def update(self, dt: float) -> None:
        dt = min(dt, 0.05)
        if self.paused:
            return
        self.elapsed += dt
        self.judge_t = max(0.0, self.judge_t - dt)
        self.drum_hit = max(0.0, self.drum_hit - dt)
        self.expr_t = max(0.0, self.expr_t - dt)
        for i in range(4):
            self.lane_flash[i] = max(0.0, self.lane_flash[i] - dt)
        for dm in self.danmaku:
            dm[0] -= dm[4] * dt
        self.danmaku = [d for d in self.danmaku if d[0] > -280]

        if self.victory:
            return

        mt = -1.0
        if self._music_ok and self.sound.enabled:
            try:
                if pygame.mixer.music.get_busy():
                    pm = pygame.mixer.music.get_pos()
                    if pm >= 0:
                        mt = pm * 0.001
            except Exception:
                pass
        if mt > self.song_t:
            self.song_t = mt
        else:
            self.song_t += dt

        miss_win = 0.165 if self.difficulty == "hard" else 0.190
        for n in self.notes:
            if not n.hit and not n.missed and self.song_t - n.time > miss_win:
                n.missed = True
                self.miss += 1
                self.combo = 0
                self.judge_txt = "MISS"
                self.judge_col = HUD_RED
                self.judge_t = 0.45
                self.tomori_expr = "cry"
                self.expr_t = 0.65

        if self.expr_t <= 0.0:
            self.tomori_expr = "happy"

        if self.song_t >= self.song_dur:
            self.victory = True
            self.sound.stop_bgm()
            rk = self.get_rank()
            if self.archive:
                self.archive.record_mode_score("tomori_live", int(self.score), rk)
                if self.get_accuracy() >= 50.0:
                    was_unlocked = self.archive.is_ahoge_unlocked()
                    self.archive.unlock_ahoge(auto_enable=True)
                    set_ahoge_filter(True)
                    self.ahoge_just_unlocked = not was_unlocked
            self.sound.play("congratulations", 0.22)

    def render_3d(self, renderer: Renderer3D) -> None:
        t = self.elapsed
        bpm = float(self.song["bpm"])
        beat_pulse = abs(math.sin(self.song_t * (bpm / 60.0) * math.pi))
        cam_pos = vec3(math.sin(t * 0.45) * 2.4, 5.4 + math.sin(t * 0.7) * 0.25, 16.5)
        view = mat4_look_at(cam_pos, vec3(0.0, 2.8, 0.0), vec3(0.0, 1.0, 0.0))
        proj = mat4_perspective(48.0, self.aspect, 0.4, 160.0)
        atm = {
            "sky_zenith": (0.04, 0.03, 0.12),
            "sky_mid": (0.12, 0.05, 0.20),
            "sky_horizon": (0.24, 0.10, 0.30),
            "cloud_color": (0.24, 0.12, 0.34),
            "sun_color": (0.06, 0.05, 0.14),
            "fog_color": (0.08, 0.04, 0.14),
            "rim_color": (0.45, 0.90, 1.0),
            "shadow_tint": (0.22, 0.16, 0.32),
            "sun_dir": (0.0, 0.96, 0.25),
        }
        renderer.begin_frame(view, proj, cam_pos, math.sin(t * 0.45) * 0.12, 0.10, t, berserk=0.0, atmosphere=atm)

        box = self._box_mesh
        if box is not None:
            renderer.draw_cel_mesh(box, mat4_trs((0.0, -0.35, 0.0), scale=(22.0, 0.7, 14.0)), tint=(0.18, 0.16, 0.26), outline_width=0.04)
            ac = self.song["accent"]
            neon_c = (ac[0] / 255.0, ac[1] / 255.0, ac[2] / 255.0) if int(self.song_t * 2) % 2 == 0 else (1.0, 0.46, 0.82)
            renderer.draw_cel_mesh(box, mat4_trs((0.0, 0.04, 6.95), scale=(22.0, 0.14, 0.24)), tint=neon_c, emissive=0.95, outline_width=0.0)
            for sx_spk in (-8.4, 8.4):
                renderer.draw_cel_mesh(box, mat4_trs((sx_spk, 3.0, -3.8), scale=(2.8, 6.0, 2.6)), tint=(0.14, 0.14, 0.18), outline_width=0.04)
                renderer.draw_cel_mesh(box, mat4_trs((sx_spk, 4.2, -2.42), scale=(1.4 + beat_pulse * 0.18, 1.4 + beat_pulse * 0.18, 0.2)), tint=neon_c, emissive=0.72, outline_width=0.0)
                renderer.draw_cel_mesh(box, mat4_trs((sx_spk, 1.9, -2.42), scale=(1.6 + beat_pulse * 0.22, 1.6 + beat_pulse * 0.22, 0.2)), tint=(1.0, 0.78, 0.24), emissive=0.62, outline_width=0.0)

        # Center Vocalist: Tomori Penguin
        sw = math.sin(self.song_t * (bpm / 60.0) * math.pi)
        draw_tomori_penguin_rig(
            renderer, self.assets,
            vec3(0.0, 0.0 + abs(sw) * 0.42, 0.8),
            body_rot=(0.06 * sw, 0.0, sw * 0.09),
            head_rot=(0.08 * abs(sw), 0.0, -sw * 0.10),
            wing_l_rot=(-0.25, 0.0, 0.35 + abs(sw) * 0.32),
            wing_r_rot=(-0.82, 0.0, -0.25),
            expr=self.tomori_expr,
            scale=1.62,
        )
        if box is not None:
            renderer.draw_cel_mesh(box, mat4_trs((0.4, 1.9, 2.2), scale=(0.12, 3.8, 0.12)), tint=(0.76, 0.78, 0.84), outline_width=0.02)
            renderer.draw_cel_mesh(box, mat4_trs((0.4, 3.85, 2.2), scale=(0.36, 0.42, 0.36)), tint=(0.45, 0.92, 1.0), emissive=0.72, outline_width=0.03)

        # Left Drummer: Pen Pen + 3-Can Yebisu Beer Drum Kit!
        hit_bounce = self.drum_hit * 1.4
        draw_penpen_rig(
            renderer, self.assets,
            vec3(-5.0, 0.0 + beat_pulse * 0.15, -0.2),
            body_rot=(0.12, 0.42, math.sin(t * 9.0) * 0.08),
            head_rot=(-0.10 + hit_bounce * 0.3, 0.0, 0.0),
            wing_l_rx=-0.6 - hit_bounce,
            wing_l_rz=0.55,
            wing_r_rx=-0.6 + hit_bounce * 0.6,
            wing_r_rz=-0.55,
            scale=1.08,
        )
        beer_mesh = self.assets.get("props", {}).get("beer_can") or self.assets.get("beer_can")
        if beer_mesh is not None:
            drum_em = 0.85 if self.drum_hit > 0.04 else 0.15
            for bx, by, bz, sc in ((-3.8, 1.1, 1.4, 0.95), (-4.6, 1.35, 1.85, 1.15), (-5.5, 1.05, 1.5, 0.90)):
                renderer.draw_cel_mesh(beer_mesh, mat4_trs((bx, by, bz), scale=(sc, sc, sc)), emissive=drum_em, outline_width=0.03)

        # Right Cellist: Verified Grounded Shinji Cello Stance + Hand-Locked Bow!
        sh_rig = self.assets.get("shinji_rig")
        sh_pos = vec3(5.0, 0.0, -0.2)
        sh_yaw = -0.45
        sh_scale = 1.05
        if sh_rig is not None:
            draw_patrol_char_rig(renderer, sh_rig, sh_pos, yaw=sh_yaw, pose_mode="shinji_cello", pose_t=self.song_t, scale=sh_scale)
        sh_root = mat4_trs((float(sh_pos[0]), float(sh_pos[1]), float(sh_pos[2])), (0.0, sh_yaw, 0.0), (sh_scale, sh_scale, sh_scale))
        cello_m = sh_root @ mat4_trs((-0.02, 0.0, 0.72), rot_xyz=(-0.16, -0.06, -0.12))
        renderer.draw_cel_mesh(self._cello_mesh, cello_m, outline_width=0.028)

        bow = math.sin(self.song_t * 3.1)
        r_arm_rot = (-0.22 + bow * 0.04, 0.0, -0.18 - bow * 0.16)
        r_sh = sh_rig["bone_heads"][3] if sh_rig is not None else (-0.44, 4.10, 0.0)
        hand_off = _euler_to_mat3(*r_arm_rot) @ (-0.24, -1.58, 0.0)
        hand_local = (float(r_sh[0]) + float(hand_off[0]), float(r_sh[1]) + float(hand_off[1]), float(r_sh[2]) + float(hand_off[2]))
        bow_world_origin = (sh_root @ np.array([hand_local[0], hand_local[1], hand_local[2], 1.0], dtype=np.float32))[:3]
        bridge_world = (cello_m @ np.array([0.0, 1.72, 0.34, 1.0], dtype=np.float32))[:3]
        bdir = bridge_world - bow_world_origin
        yaw_bow = math.atan2(-float(bdir[2]), float(bdir[0]))
        pitch_bow = math.atan2(float(bdir[1]), max(0.01, math.hypot(float(bdir[0]), float(bdir[2]))))
        renderer.draw_cel_mesh(self._bow_mesh, mat4_trs(tuple(bow_world_origin), rot_xyz=(0.0, yaw_bow, pitch_bow)), outline_width=0.016)

    def render_hud(self, surf: pygame.Surface) -> None:
        w, h = WINDOW_WIDTH, WINDOW_HEIGHT
        surf.fill((0, 0, 0, 0))
        ac = self.song["accent"]

        # Dynamic Sweeping Neon Spotlight Beams (intensify during combo / FEVER >= 15!)
        fever = self.combo >= 15
        spd = 2.4 if fever else 1.25
        alpha_b = 46 if fever else 28
        beam_cols = (ac, (255, 112, 208), (255, 214, 96), (96, 255, 178))
        bsurf = pygame.Surface((w, h), pygame.SRCALPHA)
        for bi, bc in enumerate(beam_cols):
            ox = 180 + bi * 306
            sweep = math.sin(self.elapsed * spd + bi * 1.45) * (250 if fever else 175)
            pygame.draw.polygon(bsurf, (*bc, alpha_b), [(ox - 18, 68), (ox + 18, 68), (ox + sweep + 112, h - 180), (ox + sweep - 112, h - 180)])
        surf.blit(bsurf, (0, 0))

        # Top Bar: Song Switcher + NORMAL/HARD Toggle + Pause + Score
        pygame.draw.rect(surf, (10, 8, 22, 226), (0, 0, w, 72))
        pygame.draw.line(surf, ac, (0, 72), (w, 72), 2)

        self.prev_song_r = pygame.Rect(16, 16, 36, 40)
        self.next_song_r = pygame.Rect(374, 16, 36, 40)
        for br, lbl in ((self.prev_song_r, "<"), (self.next_song_r, ">")):
            pygame.draw.rect(surf, (28, 24, 44), br)
            pygame.draw.rect(surf, ac, br, 2)
            ls = self.f_md.render(lbl, True, HUD_WHITE)
            surf.blit(ls, (br.centerx - ls.get_width() // 2, br.y + 8))

        st_lbl = self.f_zh.render(self.song["title"], True, HUD_AMBER_BRIGHT)
        surf.blit(st_lbl, (62, 14))
        surf.blit(self.f_xs.render(f"{self.song_t:04.1f}s / {self.song_dur:04.1f}s   [TAB] 切歌", True, HUD_CYAN), (62, 42))

        # Difficulty Pill (NORMAL / HARD)
        self.diff_r = pygame.Rect(422, 16, 128, 40)
        is_hard = (self.difficulty == "hard")
        pygame.draw.rect(surf, (86, 20, 34) if is_hard else (18, 44, 52), self.diff_r)
        pygame.draw.rect(surf, HUD_RED if is_hard else HUD_CYAN, self.diff_r, 2)
        dt_s = self.f_sm.render("[H] HARD" if is_hard else "[H] NORMAL", True, HUD_WHITE)
        surf.blit(dt_s, (self.diff_r.centerx - dt_s.get_width() // 2, self.diff_r.y + 10))

        # Pause Pill
        self.pause_r = pygame.Rect(560, 16, 94, 40)
        pygame.draw.rect(surf, (44, 34, 22), self.pause_r)
        pygame.draw.rect(surf, HUD_AMBER_BRIGHT, self.pause_r, 2)
        pt_s = self.f_sm.render("[P] 停止" if not self.paused else "[P] 再開", True, HUD_WHITE)
        surf.blit(pt_s, (self.pause_r.centerx - pt_s.get_width() // 2, self.pause_r.y + 10))

        prog = min(1.0, self.song_t / max(self.song_dur, 1.0))
        pygame.draw.rect(surf, (24, 28, 44), (668, 29, 178, 14))
        pygame.draw.rect(surf, ac, (668, 29, int(178 * prog), 14))
        sc_col = HUD_AMBER_BRIGHT if fever else HUD_WHITE
        sc_s = f"SCORE: {self.score:,}  CB:{self.combo}  {self.get_accuracy():.0f}%"
        surf.blit(self.f_sm.render(sc_s, True, sc_col), (862, 26))

        # Synced Subtitle Banner
        sub_txt = ""
        for t0, t1, txt in self.song["subs"]:
            if t0 <= self.song_t <= t1:
                sub_txt = txt
                break
        if sub_txt:
            sb = self.f_zh.render(sub_txt, True, HUD_AMBER_BRIGHT)
            bx = w // 2 - sb.get_width() // 2 - 18
            pygame.draw.rect(surf, (14, 10, 28, 212), (bx, 82, sb.get_width() + 36, 34))
            pygame.draw.rect(surf, ac, (bx, 82, sb.get_width() + 36, 34), 1)
            surf.blit(sb, (bx + 18, 86))

        if fever and not self.victory:
            fv = self.f_sm.render("FEVER!! x1.35" if is_hard else "FEVER!!", True, HUD_AMBER_BRIGHT)
            surf.blit(fv, (w - fv.get_width() - 24, 86))

        for dx, dy, txt, col, _spd in self.danmaku:
            surf.blit(self.f_zh.render(txt, True, col), (int(dx), int(dy)))

        # Compact Translucent 4-Lane Rhythm Highway (supports mouse click!)
        hw_w = 420
        hw_x = w // 2 - hw_w // 2
        hw_top = h - 252
        hit_y = h - 66
        lane_w = hw_w // 4
        bg = pygame.Surface((hw_w, 224), pygame.SRCALPHA)
        bg.fill((8, 10, 20, 178))
        surf.blit(bg, (hw_x, hw_top))
        pygame.draw.rect(surf, ac, (hw_x, hw_top, hw_w, 224), 2)

        self.lane_rects = []
        for i in range(4):
            lx = hw_x + i * lane_w
            self.lane_rects.append(pygame.Rect(lx, hw_top, lane_w, 224))
            col = self.LANE_COLORS[i]
            if self.lane_flash[i] > 0.0:
                fs = pygame.Surface((lane_w, 220), pygame.SRCALPHA)
                fs.fill((*col, int(115 * (self.lane_flash[i] / 0.24))))
                surf.blit(fs, (lx, hw_top + 2))
            pygame.draw.line(surf, (58, 66, 88), (lx, hw_top), (lx, hw_top + 224), 1)
            pygame.draw.rect(surf, col, (lx + 10, hit_y - 10, lane_w - 20, 22), 2)
            kl = self.f_md.render(self.LANE_LABELS[i], True, col)
            surf.blit(kl, (lx + lane_w // 2 - kl.get_width() // 2, hit_y - 10))

        lead = 0.78 if is_hard else 0.96
        for n in self.notes:
            if n.hit or n.missed:
                continue
            dt_n = n.time - self.song_t
            if -0.15 <= dt_n <= lead:
                ny = int(hit_y - (dt_n / lead) * (hit_y - hw_top - 14))
                lx = hw_x + n.lane * lane_w
                col = self.LANE_COLORS[n.lane]
                pygame.draw.rect(surf, col, (lx + 8, ny - 9, lane_w - 16, 18), border_radius=4)
                pygame.draw.rect(surf, HUD_WHITE, (lx + 12, ny - 5, lane_w - 24, 6), border_radius=2)

        if self.judge_t > 0.0 and self.judge_txt:
            jt = self.f_lg.render(self.judge_txt, True, self.judge_col)
            surf.blit(jt, (w // 2 - jt.get_width() // 2, hw_top - 42))

        foot = self.f_xs.render("[A/S/D/F] 矢印・クリック | [TAB] 切歌 | [H] 難易度 | [P] 一時停止 | [ESC] 戻る", True, HUD_WHITE)
        surf.blit(foot, (w // 2 - foot.get_width() // 2, h - 22))

        if self.paused:
            dim = pygame.Surface((w, h), pygame.SRCALPHA)
            dim.fill((6, 8, 18, 188))
            surf.blit(dim, (0, 0))
            p1 = self.f_big.render("PAUSED // 一時停止", True, HUD_AMBER_BRIGHT)
            p2 = self.f_md.render("[P] 再開   |   [R] リトライ   |   [TAB] 曲変更   |   [ESC] 戻る", True, HUD_WHITE)
            surf.blit(p1, (w // 2 - p1.get_width() // 2, h // 2 - 42))
            surf.blit(p2, (w // 2 - p2.get_width() // 2, h // 2 + 24))

        if self.victory:
            dim = pygame.Surface((w, h), pygame.SRCALPHA)
            dim.fill((12, 10, 28, 220))
            surf.blit(dim, (0, 0))
            t1 = self.f_big.render(f"LIVE COMPLETE!!  RANK: {self.get_rank()}", True, HUD_AMBER_BRIGHT)
            t2 = self.f_md.render(f"SCORE: {self.score:,}  |  PERFECT: {self.perfect}  GREAT: {self.great}  MISS: {self.miss}", True, HUD_CYAN)
            msg = "【隠しフィルタ解放】全員ペンギン呆毛モード ON！！" if self.ahoge_just_unlocked else ("全員ペンギン呆毛モード 解放済！" if self.get_accuracy() >= 50.0 else "精度 50% 以上で隠し『全員ペンギン呆毛モード』解放！")
            t3 = self.f_md.render(msg, True, HUD_GREEN if self.get_accuracy() >= 50.0 else HUD_RED)
            t4 = self.f_sm.render("[R] もう一度ライブ   |   [TAB] 次の曲   |   [SPACE / ESC] ロビーへ戻る", True, HUD_WHITE)
            surf.blit(t1, (w // 2 - t1.get_width() // 2, h // 2 - 92))
            surf.blit(t2, (w // 2 - t2.get_width() // 2, h // 2 - 22))
            surf.blit(t3, (w // 2 - t3.get_width() // 2, h // 2 + 26))
            surf.blit(t4, (w // 2 - t4.get_width() // 2, h // 2 + 80))
