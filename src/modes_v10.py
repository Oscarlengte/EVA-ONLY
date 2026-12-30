"""V10 Expansion Modes: Village-3 Rei Q Slow-Life + Memory Book, EoE 9 MP-EVAs (210s + THE BEAST), AAA Wunder Deck Air-Defense, and Custom Dual-Boss Sandbox."""

from __future__ import annotations

from dataclasses import dataclass
import math
from pathlib import Path
import random
import numpy as np
import pygame

from src.animator import EvaAnimator, SkinnedRig
from src.audio import SoundEngine
from src.combat import ANGEL_SPECS, BeamFX, CrossExplosion, Particle, Projectile, StoryBuffs
from src.config import (
    DIFFICULTY_ORDER,
    DIFFICULTY_PROFILES,
    EVA_UNITS,
    GRAVITY,
    HUD_AMBER,
    HUD_AMBER_BRIGHT,
    HUD_CYAN,
    HUD_GREEN,
    HUD_PANEL_BG,
    HUD_RED,
    HUD_WHITE,
    KNIFE_COOLDOWN,
    PLAYER_DASH_SPEED,
    PLAYER_JUMP_VELOCITY,
    PLAYER_MAX_HP,
    PLAYER_WALK_SPEED,
    RIFLE_COOLDOWN,
    WINDOW_HEIGHT,
    WINDOW_WIDTH,
)
from src.engine3d import Renderer3D
from src.hud import draw_hex_polygon, draw_octagon, load_eva_font
from src.i18n import tr
from src.maps import CHAPTER_MAP_SPECS, generate_chapter_map
from src.math3d import mat4_look_at, mat4_look_direction, mat4_perspective, mat4_trs, normalize, project_to_screen, vec3
from src.meshes import draw_eva_unit_attachments, get_weapon_grip_matrix


# ===========================================================================
# MODE 1: 第3村「アヤナミレイ（仮称）」日常外伝 + 8種のことば記憶手帳
# ===========================================================================

VILLAGE3_WORDS: list[tuple[str, str, str, str]] = [
    ("ohayou", "おはよう", "朝の挨拶", "朝霧の田んぼで、初めて近所の人に自分からお辞儀をして挨拶した。"),
    ("arigatou", "ありがとう", "おまじない", "温かいおにぎりを両手で受け取り、誰かの優しさに応える言葉を知った。"),
    ("hohoemi", "笑顔", "ほほえみ", "畦道で子猫が足元にすり寄ってきたとき、自然とこぼれた表情。"),
    ("namae", "名前", "わたしだけの名", "「仮称じゃなくていい。あなたの名前は、自分で決めていいのよ。」"),
    ("nukumori", "ぬくもり", "命の温度", "村で生まれたばかりのツバメをそっと抱き、命の温かさを知った。"),
    ("sdat", "SDAT（お気に入りの曲）", "TRACK 26", "古いカセットが静かに繰り返し奏でる旋律。十四年を越えて届く想い。"),
    ("oyasumi", "おやすみ", "夜の挨拶", "夕陽が棚田の水面に沈む頃、今日という一日にそっと告げる言葉。"),
    ("sayonara", "さようなら", "また会うためのおまじない", "「また会うためのおまじない──……さようなら、碇くん。」"),
]

VILLAGE3_ACTIVITIES: list[dict] = [
    {
        "id": "farm",
        "title": "朝霧の田んぼ・田植えの手伝い",
        "sub": "第3村のおばさんたちと田植えをして、朝の挨拶を覚える",
        "words": ["ohayou", "hohoemi"],
        "char": "rei_q",
        "partner": "",
        "dialogue": [
            ("アヤナミレイ（仮称）", "冷たい泥に足をとられる……でも、田植え、楽しい。みんなも笑って、いい風だって言ってる。"),
            ("アヤナミレイ（仮称）", "「おはよう……これは、朝の挨拶」。命令じゃなくて、会えて嬉しいときに自然と出る言葉なのね。"),
        ],
    },
    {
        "id": "bookstore",
        "title": "古本屋めぐり・文字と自分の名前",
        "sub": "村の古い絵本を開き、「仮称」ではない自分の名前を探す",
        "words": ["namae"],
        "char": "rei_q",
        "partner": "asuka_q",
        "dialogue": [
            ("式波・アスカ・ラングレー", "あんた、さっきから絵本ばっかり眺めて何してんのよ。……いつまでも『そっくりさん』じゃ変だし、自分で好きな名前くらい決めなさいよ。"),
            ("アヤナミレイ（仮称）", "そっくりさん……わたしは、綾波レイじゃないから。でも、碇くんがわたしに名前をつけてくれたら、それが一番嬉しい。"),
        ],
    },
    {
        "id": "kitchen",
        "title": "村の台所・温かいおにぎり作り",
        "sub": "炊きたてのご飯を握り、みんなへ感謝のおまじないを伝える",
        "words": ["arigatou"],
        "char": "rei_q",
        "partner": "mari",
        "dialogue": [
            ("真希波・マリ・イラストリアス", "おっ、黒波ちゃんのおにぎり、すっかり上手になったにゃ〜！ワンコくんもほら、第3村特製おにぎり召し上がれ！"),
            ("アヤナミレイ（仮称）", "「ありがとう……おまじないの言葉」。これを口にすると、胸の奥が空っぽじゃなくなる気がするの。"),
        ],
    },
    {
        "id": "kitten",
        "title": "並木道・ツバメを抱いて子猫と遊ぶ",
        "sub": "穏やかな陽だまりの中で、小さくて確かな命の温もりに触れる",
        "words": ["nukumori", "hohoemi"],
        "char": "rei_q",
        "partner": "",
        "dialogue": [
            ("アヤナミレイ（仮称）", "この小さな命……命令もプラグスーツもないのに、わたしの腕の中で安心して眠っている。"),
            ("アヤナミレイ（仮称）", "これが「ぬくもり」……LCLの中じゃなくて、生きている人同士が触れ合う温度なのね。"),
        ],
    },
    {
        "id": "sunset_sdat",
        "title": "夕暮れの棚田・SDATを聴きながら",
        "sub": "畦道に並んで座り、お気に入りの曲を聴いて一日の終わりを告げる",
        "words": ["sdat", "oyasumi"],
        "char": "rei_q",
        "partner": "asuka_q",
        "dialogue": [
            ("アヤナミレイ（仮称）", "ずっと同じ曲が流れてる……。碇くんは、これが『お気に入りの曲』だから大切にしてたのね。"),
            ("アヤナミレイ（仮称）", "日が沈んだわ。「おやすみ」──明日もまた、この第3村の田んぼで会えるわよね。"),
        ],
    },
    {
        "id": "finale_memory",
        "title": "記憶の開花・真エンディング《第3村の笑顔》",
        "sub": "7つのことばを集めると解放される、癒しの最終話＆限定CG！",
        "words": ["sayonara"],
        "char": "rei_q",
        "partner": "",
        "requires_7": True,
        "dialogue": [
            ("アヤナミレイ（仮称）", "おはよう、ありがとう、笑顔、名前、ぬくもり、お気に入りの曲、おやすみ……第3村で教わったことば、全部ここにしまっておくわ。"),
            ("アヤナミレイ（仮称）", "もう泣かないで。ここでみんなと出会えて、笑えるようになったあなたを見られて、わたしは十分幸せだったから。……さようなら、碇くん。"),
        ],
    },
]


class Village3ReiSimScene:
    """Peaceful Evangelion 3.0+1.0 Village-3 Rei Q Slow-Life Side Story + 8-Word Memory Book & Hidden Smile CG!"""

    def __init__(self, assets_dir: Path, sound: SoundEngine, archive) -> None:
        self.assets_dir = assets_dir
        self.sound = sound
        self.archive = archive
        self.elapsed = 0.0
        self.finished = False
        self.day = 1
        self.warmth = 0
        self.showing_dialogue: list[tuple[str, str]] = []
        self.dlg_idx = 0
        self.cur_char = "rei_q"
        self.cur_partner = ""
        self.showing_true_cg = False
        self.true_cg_elapsed = 0.0
        self.selected_word_quote = "右側の日常スケジュールを選び、アヤナミレイ（仮称）と第3村のことば8種を集めよう！"
        self.toast = ""
        self.toast_timer = 0.0

        self.act_rects: list[tuple[dict, pygame.Rect]] = []
        self.word_rects: list[tuple[tuple, pygame.Rect]] = []
        self.back_rect = pygame.Rect(WINDOW_WIDTH - 196, 16, 168, 38)
        self.hovered_id = ""

        self.bg_v3 = self._load_img("bg_village3", (WINDOW_WIDTH, WINDOW_HEIGHT))
        self.cg_smile = self._load_img("cg_village3_rei_smile", (WINDOW_WIDTH, WINDOW_HEIGHT))
        self.portraits = {
            k: self._load_img(f"char_{k}") for k in ("rei_q", "asuka_q", "mari", "kaji")
        }

        self.f_title = load_eva_font(28, serif=True, bold=True)
        self.f_md = load_eva_font(20, serif=False, bold=True)
        self.f_sm = load_eva_font(16, serif=False, bold=True)
        self.f_xs = load_eva_font(14, serif=False, bold=True)
        self.f_body = load_eva_font(21, serif=False, bold=False)
        self.sound.switch_bgm("calm")

    def _load_img(self, key: str, scale: tuple[int, int] | None = None) -> pygame.Surface | None:
        for ext in (".png", ".jpg"):
            p = self.assets_dir / f"{key}{ext}"
            if p.exists():
                try:
                    img = pygame.image.load(str(p))
                    return pygame.transform.smoothscale(img, scale) if scale else img
                except Exception:
                    return None
        return None

    @property
    def collected_words(self) -> list[str]:
        if self.archive:
            return list(self.archive.get_village3_words())
        return []

    def _unlock_word(self, wid: str) -> bool:
        if self.archive:
            return self.archive.unlock_village3_word(wid)
        return False

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                if self.showing_true_cg:
                    self.showing_true_cg = False
                elif self.showing_dialogue:
                    self.showing_dialogue.clear()
                else:
                    self.finished = True
            elif event.key in (pygame.K_SPACE, pygame.K_RETURN):
                if self.showing_true_cg:
                    self.showing_true_cg = False
                elif self.showing_dialogue:
                    self._advance_dialogue()
        elif event.type == pygame.MOUSEMOTION:
            mx, my = event.pos
            self.hovered_id = ""
            for act, r in self.act_rects:
                if r.collidepoint(mx, my):
                    self.hovered_id = act["id"]
                    break
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            mx, my = event.pos
            if self.showing_true_cg:
                self.showing_true_cg = False
                return
            if self.showing_dialogue:
                self._advance_dialogue()
                return
            if self.back_rect.collidepoint(mx, my):
                self.sound.play("vn_choice", 0.05)
                self.finished = True
                return
            for wd, r in self.word_rects:
                if r.collidepoint(mx, my) and wd[0] in self.collected_words:
                    self.selected_word_quote = f"【{wd[1]} ― {wd[2]}】{wd[3]}"
                    self.sound.play("vn_blip", 0.05)
                    return
            for act, r in self.act_rects:
                if r.collidepoint(mx, my):
                    self._trigger_activity(act)
                    return

    def _trigger_activity(self, act: dict) -> None:
        cw = set(self.collected_words)
        if act.get("requires_7") and len(cw - {"sayonara"}) < 7:
            self.toast = "先に上の5つの日常で、7つのことばを集めてください！"
            self.toast_timer = 2.6
            self.sound.play("vn_blip", 0.05)
            return
        self.sound.play("vn_choice", 0.05)
        self.cur_char = act["char"]
        self.cur_partner = act["partner"]
        self.showing_dialogue = list(act["dialogue"])
        self.dlg_idx = 0
        self.day += 1
        self.warmth = min(100, self.warmth + 18)
        newly = []
        for wid in act["words"]:
            if self._unlock_word(wid):
                wname = next((w[1] for w in VILLAGE3_WORDS if w[0] == wid), wid)
                newly.append(wname)
        if newly:
            self.toast = f"新しいことばを記録：【{' / '.join(newly)}】"
            self.toast_timer = 3.2
        if act["id"] == "finale_memory":
            if self.archive:
                self.archive.unlock_cg("cg_village3_rei_smile")

    def _advance_dialogue(self) -> None:
        self.dlg_idx += 1
        self.sound.play("vn_blip", 0.05)
        if self.dlg_idx >= len(self.showing_dialogue):
            was_finale = len(self.collected_words) >= 8 and self.showing_dialogue[-1][1].find("さようなら") >= 0
            self.showing_dialogue.clear()
            self.cur_partner = ""
            if was_finale:
                self.showing_true_cg = True
                self.true_cg_elapsed = 0.0
                self.sound.play("congratulations", 0.4)

    def update(self, dt: float) -> None:
        self.elapsed += dt
        if self.toast_timer > 0.0:
            self.toast_timer = max(0.0, self.toast_timer - dt)
        if self.showing_true_cg:
            self.true_cg_elapsed += dt

    def render(self, surf: pygame.Surface, finisher=None) -> None:
        w, h = WINDOW_WIDTH, WINDOW_HEIGHT
        if self.showing_true_cg and finisher is not None:
            finisher.render(
                surf,
                "cg_village3_rei_smile",
                self.true_cg_elapsed,
                "第 3 村 の 笑 顔",
                "VILLAGE-3 TRUE MEMORY // アヤナミレイ（仮称）全8種のことば収集完了！",
                "隠し真エンディングCG《第3村の笑顔》をNERVギャラリーに永久解放しました",
                rank="SSS",
                hint="画面クリックまたは [SPACE] / [ESC] で第3村へ戻る",
            )
            return

        if self.bg_v3 is not None:
            surf.blit(self.bg_v3, (0, 0))
        else:
            surf.fill((22, 34, 24, 255))

        dim = pygame.Surface((w, h), pygame.SRCALPHA)
        dim.fill((12, 16, 12, 75))
        surf.blit(dim, (0, 0))

        # Top warm Village-3 header
        pygame.draw.rect(surf, (18, 22, 18, 220), (0, 0, w, 68))
        pygame.draw.line(surf, HUD_AMBER_BRIGHT, (0, 68), (w, 68), 2)
        surf.blit(self.f_title.render(f"第3村の日常・アヤナミレイ（仮称）外伝   DAY {self.day:02d}", True, HUD_AMBER_BRIGHT), (26, 16))
        pygame.draw.rect(surf, (70, 24, 24, 230), self.back_rect)
        pygame.draw.rect(surf, HUD_RED, self.back_rect, 2)
        bt = self.f_sm.render("ロビーへ戻る [ESC]", True, HUD_WHITE)
        surf.blit(bt, (self.back_rect.centerx - bt.get_width() // 2, self.back_rect.y + 9))

        # Character portrait(s) standing amidst Village-3 rice paddies!
        bob = int(math.sin(self.elapsed * 2.1) * 4)
        rei_sp = self.portraits.get(self.cur_char)
        if self.cur_partner and self.portraits.get(self.cur_partner):
            psp = self.portraits[self.cur_partner]
            surf.blit(psp, (220 - psp.get_width() // 2, h - psp.get_height() + 25 + bob))
            if rei_sp:
                surf.blit(rei_sp, (560 - rei_sp.get_width() // 2, h - rei_sp.get_height() + 25 - bob))
        elif rei_sp:
            surf.blit(rei_sp, (410 - rei_sp.get_width() // 2, h - rei_sp.get_height() + 25 + bob))

        if self.showing_dialogue:
            sp, txt = self.showing_dialogue[self.dlg_idx]
            box = pygame.Rect(68, h - 190, w - 136, 158)
            pygame.draw.rect(surf, (14, 16, 22, 232), box)
            pygame.draw.rect(surf, HUD_CYAN, box, 2)
            pygame.draw.rect(surf, HUD_CYAN, (box.x, box.y, 8, box.h))
            ns = self.f_md.render(sp, True, HUD_CYAN)
            pygame.draw.rect(surf, (18, 22, 32, 240), (box.x, box.y - 38, ns.get_width() + 36, 38))
            pygame.draw.rect(surf, HUD_CYAN, (box.x, box.y - 38, ns.get_width() + 36, 38), 2)
            surf.blit(ns, (box.x + 18, box.y - 31))
            # Wrap text cleanly
            txt = tr(txt)
            lines, cur = [], ""
            for ch in txt:
                if self.f_body.size(cur + ch)[0] > box.w - 60 and cur:
                    lines.append(cur); cur = ch
                else:
                    cur += ch
            if cur:
                lines.append(cur)
            for i, ln in enumerate(lines[:3]):
                surf.blit(self.f_body.render(ln, True, HUD_WHITE), (box.x + 28, box.y + 24 + i * 36))
            nxt = self.f_xs.render(">> CLICK / SPACE 次へ", True, HUD_AMBER_BRIGHT)
            surf.blit(nxt, (box.right - nxt.get_width() - 20, box.bottom - 26))
            return

        # Left Panel: 8-Word Memory Book
        cw_set = set(self.collected_words)
        book = pygame.Rect(24, 86, 256, 514)
        pygame.draw.rect(surf, (16, 20, 22, 215), book)
        pygame.draw.rect(surf, HUD_AMBER, book, 2)
        surf.blit(self.f_sm.render(f"ことばと記憶の手帳 ({len(cw_set)}/8)", True, HUD_AMBER_BRIGHT), (book.x + 14, book.y + 12))
        self.word_rects = []
        for i, wd in enumerate(VILLAGE3_WORDS):
            wid, cn, jp, _q = wd
            has = wid in cw_set
            wr = pygame.Rect(book.x + 12, book.y + 48 + i * 56, book.w - 24, 48)
            self.word_rects.append((wd, wr))
            pygame.draw.rect(surf, (28, 44, 34, 225) if has else (20, 22, 28, 195), wr)
            pygame.draw.rect(surf, HUD_GREEN if has else (86, 92, 102), wr, 2 if has else 1)
            lbl = cn if has else f"ことば 0{i + 1}：？？？"
            surf.blit(self.f_sm.render(lbl, True, HUD_WHITE if has else (130, 136, 145)), (wr.x + 12, wr.y + 12))

        # Right Panel: 6 Village-3 Slow-Life Activities
        self.act_rects = []
        rx = 716
        for i, act in enumerate(VILLAGE3_ACTIVITIES):
            r = pygame.Rect(rx, 86 + i * 86, 538, 76)
            self.act_rects.append((act, r))
            hov = (self.hovered_id == act["id"])
            locked = bool(act.get("requires_7") and len(cw_set - {"sayonara"}) < 7)
            col = HUD_CYAN if act.get("requires_7") else HUD_AMBER_BRIGHT
            bg = (42, 34, 22, 232) if hov else ((24, 24, 30, 205) if locked else (18, 22, 24, 218))
            pygame.draw.rect(surf, bg, r)
            pygame.draw.rect(surf, HUD_WHITE if hov else (col if not locked else (96, 96, 104)), r, 2)
            pygame.draw.rect(surf, col if not locked else (90, 90, 96), (r.x, r.y, 6, r.h))
            surf.blit(self.f_md.render(act["title"], True, HUD_WHITE if not locked else (150, 150, 158)), (r.x + 18, r.y + 10))
            surf.blit(self.f_xs.render(act["sub"], True, HUD_AMBER_BRIGHT if not locked else (120, 124, 132)), (r.x + 18, r.y + 44))

        # Bottom Memory Quote Ribbon
        qbox = pygame.Rect(24, h - 98, w - 48, 76)
        pygame.draw.rect(surf, (14, 18, 20, 220), qbox)
        pygame.draw.rect(surf, HUD_GREEN, qbox, 2)
        surf.blit(self.f_sm.render(self.selected_word_quote, True, HUD_WHITE), (qbox.x + 20, qbox.y + 24))

        if self.toast_timer > 0.0 and self.toast:
            ts = self.f_md.render(f"[+] {self.toast}", True, HUD_GREEN)
            tw = ts.get_width() + 40
            pygame.draw.rect(surf, (14, 30, 18, 235), (w // 2 - tw // 2, 82, tw, 40))
            pygame.draw.rect(surf, HUD_GREEN, (w // 2 - tw // 2, 82, tw, 40), 2)
            surf.blit(ts, (w // 2 - ts.get_width() // 2, 88))


# ===========================================================================
# MODE 2: 旧劇場版 EoE「弐号機 vs 9体のEVA量産機」210秒死闘 + 獣化 THE BEAST
# ===========================================================================

@dataclass(eq=False)
class MassProdUnit:
    idx: int
    pos: np.ndarray
    yaw: float
    hp: float
    max_hp: float
    state: str = "active"  # "active" | "downed" | "crushed"
    revive_timer: float = 0.0
    atk_cd: float = 2.0
    bob: float = 0.0


@dataclass(eq=False)
class ReplicaSpear:
    pos: np.ndarray
    vel: np.ndarray
    direction: np.ndarray
    spin: float
    life: float = 3.2


class EoEMassProdScene:
    """End of Evangelion Climax: EVA-02 (with THE BEAST!) vs 9 Winged White MP-EVAs in 210s — Crush Cores Before Revive!"""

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
        self.eva_anim = EvaAnimator(eva_rig)

        self.aspect = 1280.0 / 720.0
        self.elapsed = 0.0
        self.battery = 210.0  # Iconic EoE 3 minutes 30 seconds internal battery!
        self.player_pos = vec3(0.0, 0.0, 26.0)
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
        self.at_hold_time = 0.0
        self.at_energy = 100.0
        self.slowmo_timer = 0.0
        self.sync_ratio = 82.0
        self.beast_mode = False
        self.beast_timer = 0.0
        self.beast_cd = 0.0
        self.beast_intro_timer = 0.0
        self.camera_mode = 0  # 0=3rd, 1=1st EVA-02 Quad-Eye/Beast Visor!
        self.cam_yaw = 0.0
        self.cam_pitch = 0.18
        self.mouse_sens = 1.0
        self.cam_shake = 0.0
        self.cam_pos = vec3(0.0, 12.0, 48.0)
        self.view_mat = np.identity(4, dtype=np.float32)
        self.proj_mat = mat4_perspective(60.0, self.aspect, 0.5, 440.0)

        self.map_spec = CHAPTER_MAP_SPECS[3]  # Blazing EoE crimson sunset sky!
        self.buildings, self.map_props, _ = generate_chapter_map(3, vec3(15.0, 0.0, 48.0))
        self.projectiles: list[Projectile] = []
        self.spears: list[ReplicaSpear] = []
        self.crosses: list[CrossExplosion] = []
        self.particles: list[Particle] = []

        # Spawn ALL 9 Iconic Winged White Mass-Production EVAs encircling EVA-02!
        self.mp_units: list[MassProdUnit] = []
        for i in range(9):
            ang = i * (math.tau / 9.0)
            r = 56.0 + (i % 2) * 14.0
            self.mp_units.append(
                MassProdUnit(
                    idx=i + 1,
                    pos=vec3(math.cos(ang) * r, 3.0 + (i % 3) * 3.5, math.sin(ang) * r - 12.0),
                    yaw=0.0,
                    hp=102.0,
                    max_hp=102.0,
                    atk_cd=2.4 + i * 0.65,
                    bob=i * 0.7,
                )
            )

        self.active_unit = "eva02"
        self.crushed = 0
        self.crush_cam_timer = 0.0
        self.crush_target_pos = vec3(0.0, 0.0, 0.0)
        self.crushing_mp: MassProdUnit | None = None
        self.crush_hit_done = False
        self.score = 0
        self.victory = False
        self.defeat = False
        self.victory_elapsed = 0.0
        self.finished = False
        self.banner = "あと3分半……内部電源で9体全部片付けてやる！撃破後 [F] でS2機関コアを破壊せよ！[B] で獣化起動！"
        self.banner_timer = 4.6

        self.f_lg = load_eva_font(38, serif=True, bold=True)
        self.f_md = load_eva_font(22, serif=False, bold=True)
        self.f_sm = load_eva_font(16, serif=False, bold=True)
        self.f_xs = load_eva_font(14, serif=False, bold=True)
        self.sound.switch_bgm("climax")
        self.sound.play("nerv_alarm", 0.4)

    def handle_mouse_motion(self, dx: float, dy: float) -> None:
        s = 0.0032 * self.mouse_sens
        self.cam_yaw -= dx * s
        self.cam_pitch = max(-0.22, min(0.70, self.cam_pitch + dy * s))

    def trigger_beast(self) -> None:
        if self.beast_mode or self.beast_cd > 0.0:
            return
        if self.sync_ratio < 60.0:
            self.banner = "シンクロ率60%以上で裏コード・ザ・ビースト（獣化第二形態）が発動可能！"
            self.banner_timer = 1.6
            return
        self.beast_mode = True
        self.beast_timer = 16.0
        self.beast_cd = 24.0
        self.beast_intro_timer = 0.85  # Instant front-3/4 Beast Roar transformation close-up!
        self.sync_ratio = 320.0
        self.cam_shake = 1.25
        fwd_b = vec3(math.sin(self.player_yaw), 0.0, math.cos(self.player_yaw))
        side_b = vec3(-fwd_b[2], 0.0, fwd_b[0])
        self.cam_pos = self.player_pos + fwd_b * 10.6 + side_b * 5.8 + vec3(0.0, 5.8, 0.0)
        self.sound.play("berserk_roar", 0.2)
        self.sound.play_voice("vo_the_beast", 1.5)
        self.crosses.append(CrossExplosion(self.player_pos - fwd_b * 4.5, 16.0, (0.24, 0.96, 0.38, 0.62), 0.85, 0.85))
        self.banner = "裏コード・ザ・ビースト！獣化第二形態起動！！近接コア破壊で機体修復！"
        self.banner_timer = 3.0

    def trigger_knife_or_crush(self) -> None:
        if self.victory or self.defeat or self.knife_cd > 0.0:
            return
        self.knife_cd = KNIFE_COOLDOWN * (0.45 if self.beast_mode else 0.78)
        self.knife_swing = 0.28
        self.sound.play("knife", 0.08)

        # Priority 1: Permanently CRUSH any nearby Downed MP-EVA's S2 Core before it regenerates!
        crush_range = 20.0 if self.beast_mode else 15.5
        for mp in self.mp_units:
            if mp.state == "downed" and float(np.linalg.norm(mp.pos - self.player_pos)) <= crush_range:
                # Keep MP-EVA visible in "crushing" state during the 0.95s close-up (only removed when crush ends!)
                mp.state = "crushing"
                self.crushing_mp = mp
                self.crush_hit_done = False
                self.crushed += 1
                self.score += 1800
                self.player_hp = min(PLAYER_MAX_HP, self.player_hp + (24.0 if self.beast_mode else 14.0))
                self.sync_ratio = min(320.0 if self.beast_mode else 120.0, self.sync_ratio + 16.0)
                self.cam_shake = 1.15
                # Snap EVA-02 cleanly beside the downed MP-EVA's red S2 core (3.6m standoff, MP-EVA angled sideways so wings never clip!)
                to_mp = mp.pos - self.player_pos
                to_mp_xz = vec3(to_mp[0], 0.0, to_mp[2])
                fwd_c = normalize(to_mp_xz) if float(np.linalg.norm(to_mp_xz)) > 0.2 else vec3(math.sin(self.player_yaw), 0.0, math.cos(self.player_yaw))
                self.player_yaw = math.atan2(fwd_c[0], fwd_c[2])
                mp.yaw = self.player_yaw + math.pi * 0.5
                self.player_pos = vec3(mp.pos[0] - fwd_c[0] * 3.8, 0.0, mp.pos[2] - fwd_c[2] * 3.8)
                self.player_vel[:] = 0.0
                side_c = vec3(-fwd_c[2], 0.0, fwd_c[0])
                self.crush_target_pos = mp.pos.copy()
                self.crush_cam_timer = 1.05
                # Crisp heroic 44° side-front two-shot framing FULL EVA-02 plunging downward + fallen MP-EVA's glowing red S2 Core!
                mid_c = (self.player_pos + mp.pos) * 0.5
                self.cam_pos = mid_c + side_c * 13.8 + fwd_c * 3.2 + vec3(0.0, 5.8, 0.0)
                self.sound.play("berserk_roar" if self.beast_mode else "knife_hit", 0.1)
                self.banner = f"量産機 #{mp.idx} S2機関コア破壊確認！！ ({self.crushed} / 9)"
                self.banner_timer = 2.2
                return

        # Priority 2: Cleave active MP-EVAs in range!
        fwd = vec3(math.sin(self.player_yaw), 0.0, math.cos(self.player_yaw))
        self.player_vel[0] += fwd[0] * (38.0 if self.beast_mode else 24.0)
        self.player_vel[2] += fwd[2] * (38.0 if self.beast_mode else 24.0)
        cleave_r = 21.0 if self.beast_mode else 16.0
        dmg = 98.0 if self.beast_mode else 52.0
        for mp in self.mp_units:
            if mp.state == "active" and float(np.linalg.norm(mp.pos - self.player_pos)) <= cleave_r:
                mp.hp -= dmg
                self.sound.play("knife_hit", 0.06)
                self.sync_ratio = min(320.0 if self.beast_mode else 120.0, self.sync_ratio + 6.0)
                if mp.hp <= 0.0:
                    mp.hp = 0.0
                    mp.state = "downed"
                    mp.pos[1] = 0.0
                    mp.revive_timer = 12.5
                    self.score += 650
                    self.banner = f"あんたなんかに負けるもんですか！量産機 #{mp.idx} 撃破！12.5秒以内に [F] でS2機関コアを破壊せよ！"
                    self.banner_timer = 2.6

    def _trigger_victory(self) -> None:
        self.victory = True
        self.victory_elapsed = 0.0
        self.score += int(self.battery * 45)
        if self.archive:
            rk = "SSS" if self.battery >= 95 else ("S" if self.battery >= 50 else "A")
            self.archive.record_mode_score("eoe_mp", self.score, rk)
            self.archive.unlock_cg("cg_finisher_eoe_beast")
        self.sound.play("congratulations", 0.4)

    def update(self, dt: float, keys, mouse_btns, action_input=None) -> None:
        dt = min(dt, 0.05)
        self.elapsed += dt
        self.cam_shake = max(0.0, self.cam_shake - dt * 2.5)
        self.banner_timer = max(0.0, self.banner_timer - dt)
        self.rifle_cd = max(0.0, self.rifle_cd - dt)
        self.knife_cd = max(0.0, self.knife_cd - dt)
        self.knife_swing = max(0.0, self.knife_swing - dt)
        self.dash_cd = max(0.0, self.dash_cd - dt)
        self.beast_cd = max(0.0, self.beast_cd - dt)

        if self.victory:
            self.victory_elapsed += dt
            self._update_camera(dt)
            return
        if self.defeat:
            return

        if self.crush_cam_timer > 0.0:
            # Invincible 1.05s Slow-Motion Ground Core-Crush Execution Close-Up (pauses enemy spears & battery!)
            self.crush_cam_timer = max(0.0, self.crush_cam_timer - dt)
            prog = 1.0 - (self.crush_cam_timer / 1.05)
            # Smooth monotonic 3-beat downward plunge into the downed MP-EVA's red S2 Core!
            self.knife_swing = 0.24 if (0.30 <= prog <= 0.72) else 0.0
            self.eva_anim.update(
                dt, self.elapsed, 0.0, 0.0, True, 0.0, False, self.knife_swing, "knife", 0.0,
                self.beast_mode, special_pose="eoe_core_crush", special_param=prog,
            )
            if prog >= 0.70 and not self.crush_hit_done:
                self.crush_hit_done = True
                self.cam_shake = 1.15
                self.sound.play("knife_hit", 0.06)
                self.sound.play("cross_explosion", 0.08)
                self.crosses.append(CrossExplosion(vec3(self.crush_target_pos[0], 0.0, self.crush_target_pos[2]), 18.0, (0.24, 1.0, 0.44, 0.48) if self.beast_mode else (1.0, 0.18, 0.24, 0.48), 0.9, 0.9))
            self.crosses = [c for c in self.crosses if (setattr(c, "life", c.life - dt * 0.45) or True) and c.life > 0.0]
            self._update_camera(dt)
            if self.crush_cam_timer <= 0.0:
                self.knife_swing = 0.0
                if self.crushing_mp is not None:
                    self.crushing_mp.state = "crushed"
                    self.crushing_mp = None
                if self.crushed >= 9:
                    self._trigger_victory()
            return

        if self.beast_intro_timer > 0.0:
            self.beast_intro_timer = max(0.0, self.beast_intro_timer - dt)
            self.eva_anim.update(dt, self.elapsed, 0.0, 0.0, True, 0.0, False, 0.0, "knife", 0.0, True, special_pose="eva02_beast", special_param=0.0)
            self.crosses = [c for c in self.crosses if (setattr(c, "life", c.life - dt * 0.35) or True) and c.life > 0.0]
            self._update_camera(dt)
            return

        # 210s Internal Battery Countdown!
        self.battery = max(0.0, self.battery - dt)
        if self.battery <= 0.0:
            self.defeat = True
            return

        if self.beast_mode:
            self.beast_timer -= dt
            self.player_hp = max(2.0, self.player_hp - 4.0 * dt)
            if self.beast_timer <= 0.0:
                self.beast_mode = False
                self.sync_ratio = 78.0

        # Movement
        fwd = vec3(-math.sin(self.cam_yaw), 0.0, -math.cos(self.cam_yaw))
        right = vec3(math.cos(self.cam_yaw), 0.0, -math.sin(self.cam_yaw))
        def held(act, kc): return action_input.is_action_held(act, keys) if action_input else bool(keys[kc])
        move = vec3(0.0, 0.0, 0.0)
        if held("forward", pygame.K_w): move += fwd
        if held("backward", pygame.K_s): move -= fwd
        if held("right", pygame.K_d): move += right
        if held("left", pygame.K_a): move -= right
        moving = float(np.linalg.norm(move)) > 0.01
        if moving: move = normalize(move)

        if held("dash", pygame.K_LSHIFT) and self.dash_cd <= 0.0:
            self.dash_dir = move if moving else fwd
            self.dash_timer = 0.24
            self.dash_cd = 0.40 if self.beast_mode else 0.68
            self.sound.play("dash", 0.12)
            # Perfect Dodge Bullet-Time in EoE if dodging right as a Replica Spear approaches!
            for sp in self.spears:
                if float(np.linalg.norm(sp.pos - (self.player_pos + vec3(0.0, 6.8, 0.0)))) < 19.0:
                    self.slowmo_timer = 1.45
                    self.sync_ratio = min(320.0 if self.beast_mode else 120.0, self.sync_ratio + 12.0)
                    self.sound.play("slowmo_in", 0.2)
                    self.banner = "極限回避・バレットタイム発動！！"
                    self.banner_timer = 1.6
                    break
        if held("jump", pygame.K_SPACE) and self.on_ground:
            self.player_vel[1] = PLAYER_JUMP_VELOCITY * (1.18 if self.beast_mode else 1.0)
            self.on_ground = False
            self.sound.play("jump", 0.14)

        want_at = bool(mouse_btns[2] or held("at_field", pygame.K_e)) and self.at_energy > 4.0
        if want_at:
            self.at_hold_time = (self.at_hold_time + dt) if self.at_active else 0.0
            self.at_active = True
            self.at_energy = max(0.0, self.at_energy - 24.0 * dt)
        else:
            self.at_active = False
            self.at_hold_time = 0.0
            self.at_energy = min(100.0, self.at_energy + 22.0 * dt)

        if mouse_btns[0] and not self.at_active and self.rifle_cd <= 0.0:
            self.rifle_cd = RIFLE_COOLDOWN * (0.68 if self.beast_mode else 0.92)
            self.sound.play("rifle", 0.06)
            aim = normalize(vec3(-math.sin(self.cam_yaw) * math.cos(self.cam_pitch), -math.sin(self.cam_pitch), -math.cos(self.cam_yaw) * math.cos(self.cam_pitch)))
            # Soft aim-assist to closest active MP-EVA in front
            best_t, best_d = None, 85.0
            for mp in self.mp_units:
                if mp.state != "active": continue
                d = float(np.linalg.norm(mp.pos - self.player_pos))
                if d < best_d:
                    best_d = d; best_t = mp
            if best_t is not None:
                aim = normalize(best_t.pos + vec3(0.0, 5.2, 0.0) - (self.player_pos + vec3(0.0, 7.5, 0.0)))
            self.player_yaw = math.atan2(aim[0], aim[2])
            self.projectiles.append(Projectile(self.player_pos + vec3(0.0, 7.6, 0.0), aim * 175.0, True, 24.0 if self.beast_mode else 16.0, 1.1, (0.32, 1.0, 0.45, 0.98) if self.beast_mode else (1.0, 0.42, 0.24, 0.98), 1.4))

        spd = PLAYER_WALK_SPEED * 1.24 * (1.68 if self.beast_mode else 1.0)
        if self.dash_timer > 0.0:
            self.dash_timer -= dt
            self.player_vel[0] = self.dash_dir[0] * PLAYER_DASH_SPEED * 1.15
            self.player_vel[2] = self.dash_dir[2] * PLAYER_DASH_SPEED * 1.15
        else:
            self.player_vel[0] += ((move[0] * spd if moving else 0.0) - self.player_vel[0]) * min(1.0, 12.0 * dt)
            self.player_vel[2] += ((move[2] * spd if moving else 0.0) - self.player_vel[2]) * min(1.0, 12.0 * dt)
        self.player_vel[1] -= GRAVITY * dt
        self.player_pos = self.player_pos + self.player_vel * dt
        if self.player_pos[1] <= 0.0:
            self.player_pos[1] = 0.0; self.player_vel[1] = 0.0; self.on_ground = True
        r = math.hypot(self.player_pos[0], self.player_pos[2])
        if r > 102.0:
            self.player_pos[0] *= 102.0 / r; self.player_pos[2] *= 102.0 / r
        hspd = math.hypot(self.player_vel[0], self.player_vel[2])
        if hspd > 1.0 and self.on_ground: self.stride_phase += dt * hspd * 0.30
        if moving and not mouse_btns[0]:
            self.player_yaw = math.atan2(move[0], move[2])

        beast_atk = (1.0 - self.knife_swing / 0.28) if (self.beast_mode and self.knife_swing > 0.0) else 0.0
        self.eva_anim.update(
            dt, self.elapsed, hspd, self.stride_phase, self.on_ground, self.dash_timer,
            self.at_active, self.knife_swing, "knife" if self.knife_swing > 0 else "rifle", 0.0,
            self.beast_mode, special_pose="eva02_beast" if self.beast_mode else "", special_param=beast_atk,
        )

        # Slow-motion bullet-time slows enemies & incoming spears to 24% while EVA-02 stays full speed!
        if self.slowmo_timer > 0.0:
            self.slowmo_timer = max(0.0, self.slowmo_timer - dt)
        dt_w = dt * 0.24 if self.slowmo_timer > 0.0 else dt

        # Update All 9 Mass-Production EVAs!
        for mp in self.mp_units:
            if mp.state == "crushed":
                continue
            if mp.state == "downed":
                mp.revive_timer -= dt_w
                if mp.revive_timer <= 0.0:
                    mp.state = "active"
                    mp.hp = mp.max_hp * 0.58
                    mp.pos[1] = 4.0
                    self.sound.play("berserk_roar", 0.4)
                    self.banner = f"警報：量産機 #{mp.idx} S2機関により再生！！撃破後は直ちに [F] でコアを粉砕せよ！"
                    self.banner_timer = 2.6
                continue
            to_p = self.player_pos - mp.pos
            d = float(np.linalg.norm(vec3(to_p[0], 0.0, to_p[2])))
            dir_p = normalize(vec3(to_p[0], 0.0, to_p[2])) if d > 0.5 else vec3(0.0, 0.0, 1.0)
            mp.yaw = math.atan2(dir_p[0], dir_p[2])
            strafe = vec3(-dir_p[2], 0.0, dir_p[0]) * (1.0 if mp.idx % 2 == 0 else -1.0)
            vel_xz = (dir_p * 17.5 + strafe * 11.0) if d > 22.0 else (strafe * 20.0 - dir_p * 5.0)
            mp.pos[0] += vel_xz[0] * dt_w; mp.pos[2] += vel_xz[2] * dt_w
            mp.pos[1] = 2.8 + math.sin(self.elapsed * 2.4 + mp.bob) * 2.2
            mp.atk_cd -= dt_w
            if mp.atk_cd <= 0.0:
                mp.atk_cd = random.uniform(4.2, 6.8)
                orig = mp.pos + vec3(0.0, 6.2, 0.0)
                sdir = normalize(self.player_pos + vec3(0.0, 6.8, 0.0) - orig)
                self.spears.append(ReplicaSpear(orig, sdir * 86.0, sdir, 0.0))
                self.sound.play("parry_cue", 0.22)
                self.sound.play("longinus_throw", 0.25)

        # Update Projectiles & Replica Spears
        alive_p = []
        for p in self.projectiles:
            p.life -= dt
            if p.life <= 0.0: continue
            p.pos = p.pos + p.vel * dt
            hit = False
            for mp in self.mp_units:
                if mp.state == "active" and float(np.linalg.norm(p.pos - (mp.pos + vec3(0.0, 5.0, 0.0)))) < 6.0:
                    mp.hp -= p.damage
                    hit = True
                    self.sync_ratio = min(320.0 if self.beast_mode else 120.0, self.sync_ratio + 1.5)
                    if mp.hp <= 0.0:
                        mp.hp = 0.0; mp.state = "downed"; mp.pos[1] = 0.0; mp.revive_timer = 12.5
                        self.score += 650
                        self.banner = f"量産機 #{mp.idx} 沈黙！急いで接近し [F] でS2機関コアを破壊せよ！"
                        self.banner_timer = 2.4
                    break
            if not hit: alive_p.append(p)
        self.projectiles = alive_p

        alive_sp = []
        for sp in self.spears:
            sp.life -= dt_w
            if sp.life <= 0.0: continue
            sp.pos = sp.pos + sp.vel * dt_w
            sp.spin += dt_w * 16.0
            if float(np.linalg.norm(sp.pos - (self.player_pos + vec3(0.0, 7.2, 0.0)))) < 5.2:
                if self.dash_timer <= 0.0:
                    if self.at_active:
                        if self.at_hold_time <= 0.45:
                            self.sound.play("parry_boom", 0.08)
                            self.slowmo_timer = 1.15
                            self.sync_ratio = min(320.0 if self.beast_mode else 130.0, self.sync_ratio + 16.0)
                            self.banner = "PERFECT A.T. PARRY!! ロンギヌスの槍（コピー）を完全弾き・時緩展開！"
                            self.banner_timer = 1.8
                        else:
                            self.sound.play("at_block", 0.1)
                            self.sync_ratio = min(130.0, self.sync_ratio + 8.0)
                    else:
                        self.player_hp = max(0.0, self.player_hp - 10.5)
                        self.cam_shake = 0.75
                        self.sound.play("hit", 0.1)
                        if self.player_hp <= 0.0:
                            self.defeat = True
                continue
            alive_sp.append(sp)
        self.spears = alive_sp
        self.crosses = [c for c in self.crosses if (setattr(c, "life", c.life - dt) or True) and c.life > 0.0]
        self._update_camera(dt)

    def _update_camera(self, dt: float) -> None:
        if self.beast_intro_timer > 0.0:
            self.proj_mat = mat4_perspective(42.0, self.aspect, 0.4, 440.0)
            fwd_b = vec3(math.sin(self.player_yaw), 0.0, math.cos(self.player_yaw))
            side_b = vec3(-fwd_b[2], 0.0, fwd_b[0])
            desired = self.player_pos + fwd_b * 10.6 + side_b * 5.8 + vec3(0.0, 5.8, 0.0)
            self.cam_pos = self.cam_pos + (desired - self.cam_pos) * min(1.0, dt * 16.0)
            self.view_mat = mat4_look_at(self.cam_pos, self.player_pos + vec3(0.0, 5.6, 0.0), vec3(0.0, 1.0, 0.0))
            return
        if self.crush_cam_timer > 0.0:
            # Heroic 44° Two-Shot Close-Up framing FULL EVA-02 plunging downward cleanly into the fallen MP-EVA's red S2 Core!
            self.proj_mat = mat4_perspective(44.0, self.aspect, 0.4, 440.0)
            fwd_c = vec3(math.sin(self.player_yaw), 0.0, math.cos(self.player_yaw))
            side_c = vec3(-fwd_c[2], 0.0, fwd_c[0])
            mid_c = (self.player_pos + self.crush_target_pos) * 0.5
            desired = mid_c + side_c * 13.8 + fwd_c * 3.2 + vec3(0.0, 5.8, 0.0)
            self.cam_pos = self.cam_pos + (desired - self.cam_pos) * min(1.0, dt * 14.0)
            look_t = mid_c + vec3(0.0, 4.2, 0.0)
            self.view_mat = mat4_look_at(self.cam_pos, look_t, vec3(0.0, 1.0, 0.0))
            return
        if self.camera_mode == 1 and not self.victory:
            self.proj_mat = mat4_perspective(66.0, self.aspect, 0.4, 440.0)
            fwd = normalize(vec3(-math.sin(self.cam_yaw) * math.cos(self.cam_pitch), -math.sin(self.cam_pitch), -math.cos(self.cam_yaw) * math.cos(self.cam_pitch)))
            self.cam_pos = self.player_pos + vec3(0.0, 10.6, 0.0) + fwd * 1.4
            self.view_mat = mat4_look_at(self.cam_pos, self.cam_pos + fwd * 45.0, vec3(0.0, 1.0, 0.0))
            return
        self.proj_mat = mat4_perspective(60.0, self.aspect, 0.5, 440.0)
        pivot = self.player_pos + vec3(0.0, 9.0, 0.0)
        desired = pivot + vec3(math.sin(self.cam_yaw) * 24.0, math.sin(self.cam_pitch) * 22.0 + 4.0, math.cos(self.cam_yaw) * 24.0)
        desired[1] = max(3.0, desired[1])
        self.cam_pos = self.cam_pos + (desired - self.cam_pos) * min(1.0, dt * 10.0)
        self.view_mat = mat4_look_at(self.cam_pos, pivot, vec3(0.0, 1.0, 0.0))

    def render_3d(self, renderer: Renderer3D) -> None:
        renderer.begin_frame(self.view_mat, self.proj_mat, self.cam_pos, self.cam_yaw, self.cam_pitch, self.elapsed, 0.85 if self.beast_mode else 0.25, self.map_spec["atmosphere"])
        renderer.draw_cel_mesh(self.env_meshes["ground_ep3"], np.identity(4, dtype=np.float32), outline_width=0.0, fog_density=0.0038)
        renderer.draw_cel_mesh(self.env_meshes["mountains_ep1"], np.identity(4, dtype=np.float32), outline_width=0.0, fog_density=0.0044)
        for prop in self.map_props:
            pm = self.env_meshes.get(prop.mesh_key)
            if pm and not prop.is_fx:
                renderer.draw_cel_mesh(pm, mat4_trs(prop.pos, prop.rot_xyz, prop.scale), tint=prop.tint, outline_width=0.04)

        # Soft Contact Ground Shadows beneath EVA-02 and all 9 Winged MP-EVAs!
        renderer.draw_ground_shadow(self.player_pos[0], self.player_pos[2], 4.8, alpha=max(0.14, 0.54 - self.player_pos[1] * 0.02))
        for mp in self.mp_units:
            if mp.state != "crushed":
                renderer.draw_ground_shadow(mp.pos[0], mp.pos[2], 4.6, alpha=max(0.12, 0.44 - mp.pos[1] * 0.02))

        # Render EVA-02 (Own 4-Eyed Crimson Production Model -> Swaps to Full 3D THE BEAST Fanged Jaw + Dorsal Rods + Claws!)
        if self.camera_mode != 1 or self.victory or self.crush_cam_timer > 0.0 or self.beast_intro_timer > 0.0:
            eva_mesh = self.eva_rig.get_mesh("eva02")
            old_t = eva_mesh.texture_id
            eva_mesh.texture_id = self.unit_textures.get("eva02_beast" if self.beast_mode else "eva02", old_t)
            root = mat4_trs(tuple(self.player_pos), (0.0, self.player_yaw, 0.0), (1.06, 1.02, 1.10) if self.beast_mode else (1.0, 1.0, 1.0))
            tint = (1.14, 1.08, 1.02) if self.beast_mode else (1.0, 1.0, 1.0)
            renderer.draw_cel_mesh(
                eva_mesh, root, tint=tint, emissive=0.14 if self.beast_mode else 0.0,
                outline_width=0.052 if self.beast_mode else 0.045,
                outline_color=(0.14, 0.96, 0.36) if self.beast_mode else (0.06, 0.02, 0.04),
                bone_mats=self.eva_anim.skin_mats,
            )
            eva_mesh.texture_id = old_t
            draw_eva_unit_attachments(renderer, "eva02", root, self.eva_anim, self.eva_weapons, tint=tint, beast_mode=self.beast_mode)
            if self.beast_mode:
                head_m = root @ self.eva_anim.get_bone_world_matrix("Head")
                spine_m = root @ self.eva_anim.get_bone_world_matrix("Spine2")
                rh_m = root @ self.eva_anim.get_bone_world_matrix("RightHand")
                lh_m = root @ self.eva_anim.get_bone_world_matrix("LeftHand")
                renderer.draw_cel_mesh(self.eva_weapons["beast_head"], head_m, emissive=0.38, outline_width=0.032)
                renderer.draw_cel_mesh(self.eva_weapons["beast_dorsal"], spine_m, emissive=0.58, outline_width=0.035)
                renderer.draw_cel_mesh(self.eva_weapons["beast_claw"], rh_m, emissive=0.42, outline_width=0.03)
                renderer.draw_cel_mesh(self.eva_weapons["beast_claw"], lh_m, emissive=0.42, outline_width=0.03)
                if self.knife_swing > 0.0:
                    ratio = self.knife_swing / 0.28
                    if self.crush_cam_timer > 0.0:
                        # Place glowing twin-claw X-rend right on the ground-level red S2 Core!
                        m_a1 = mat4_trs((self.crush_target_pos[0], 2.2, self.crush_target_pos[2]), (0.65, self.player_yaw + 0.3, 0.42), (1.35, 1.0, 1.35))
                        m_a2 = mat4_trs((self.crush_target_pos[0], 2.2, self.crush_target_pos[2]), (-0.65, self.player_yaw - 0.3, -0.42), (1.35, 1.0, 1.35))
                    else:
                        m_a1 = root @ mat4_trs((0.0, 5.4, 1.4), (0.24, (1.0 - ratio) * 1.2 - 0.4, 0.38), (1.45, 1.0, 1.45))
                        m_a2 = root @ mat4_trs((0.0, 5.4, 1.4), (-0.24, -(1.0 - ratio) * 1.2 + 0.4, -0.38), (1.45, 1.0, 1.45))
                    renderer.draw_fx_mesh(self.eva_weapons["slash_arc"], m_a1, color=(0.24, 1.0, 0.44, 0.95 * ratio), additive=True)
                    renderer.draw_fx_mesh(self.eva_weapons["slash_arc"], m_a2, color=(1.0, 0.16, 0.26, 0.90 * ratio), additive=True)
            else:
                # Normal EVA-02: render RightHand Progressive Knife (during slash / core-crush!) or Pallet Rifle!
                rh_m = root @ self.eva_anim.get_bone_world_matrix("RightHand")
                if self.crush_cam_timer > 0.0 or self.knife_swing > 0.0:
                    m_kn = rh_m @ get_weapon_grip_matrix("knife")
                    renderer.draw_cel_mesh(self.eva_weapons["knife"], m_kn, emissive=0.72, outline_width=0.04)
                    if self.knife_swing > 0.0:
                        ratio = self.knife_swing / 0.28
                        if self.crush_cam_timer > 0.0:
                            m_arc = mat4_trs((self.crush_target_pos[0], 2.2, self.crush_target_pos[2]), (0.68, self.player_yaw, 0.22), (1.28, 1.0, 1.28))
                        else:
                            m_arc = root @ mat4_trs((0.0, 6.4, 1.0), (0.14, (1.0 - ratio) * 1.1 - 0.35, 0.22), (1.25, 1.0, 1.25))
                        renderer.draw_fx_mesh(self.eva_weapons["slash_arc"], m_arc, color=(1.0, 0.26, 0.28, 0.92 * ratio), additive=True)
                elif not self.at_active:
                    m_rf = rh_m @ get_weapon_grip_matrix("rifle")
                    renderer.draw_cel_mesh(self.eva_weapons["rifle"], m_rf, outline_width=0.045)

        # Render All 9 Winged White Mass-Production EVAs!
        mp_mesh = self.env_meshes["mp_eva"]
        for mp in self.mp_units:
            if mp.state == "crushed": continue
            if mp.state in ("downed", "crushing"):
                # Fallen on ground with flashing red S2 core crush beacon (vibrates intensely while being torn open!)
                jit = math.sin(self.elapsed * 55.0) * 0.35 if mp.state == "crushing" else 0.0
                m = mat4_trs((mp.pos[0] + jit, 1.2, mp.pos[2]), (math.pi * 0.45, mp.yaw, 0.0), (1.05, 1.05, 1.05))
                renderer.draw_cel_mesh(mp_mesh, m, tint=(1.65, 0.42, 0.42) if mp.state == "crushing" else (1.35, 0.55, 0.55), emissive=0.55 if mp.state == "crushing" else 0.35, outline_width=0.06)
                core_r = 1.45 if mp.state == "crushing" else 1.85
                renderer.draw_fx_mesh(self.env_meshes["sphere"], mat4_trs((mp.pos[0], 2.4, mp.pos[2]), scale=(core_r, core_r, core_r)), color=(1.0, 0.14, 0.22, 0.78), additive=True)
            else:
                m = mat4_trs(tuple(mp.pos), (0.12, mp.yaw, 0.0), (1.12, 1.12, 1.12))
                renderer.draw_cel_mesh(mp_mesh, m, outline_width=0.06)

        for sp in self.spears:
            m_sp = mat4_look_direction(sp.pos, sp.direction) @ mat4_trs((0, 0, 0), (0, 0, sp.spin), (1.1, 1.1, 1.1))
            renderer.draw_cel_mesh(self.eva_weapons["longinus"], m_sp, emissive=0.72, outline_width=0.04)
            renderer.draw_lines(np.array([sp.pos, sp.pos + sp.direction * 32.0], dtype=np.float32), color=(1.0, 0.18, 0.22, 0.72), width=2.2)
        for p in self.projectiles:
            renderer.draw_fx_mesh(self.env_meshes["sphere"], mat4_trs(p.pos, scale=(p.radius, p.radius, p.radius)), color=p.color, additive=True)
        for cx in self.crosses:
            r = cx.life / max(cx.max_life, 0.01)
            s = cx.scale * (1.4 - 0.4 * r)
            renderer.draw_fx_mesh(self.env_meshes["cross_pillar"], mat4_trs(cx.pos, (0, self.elapsed, 0), (s * 0.5, s, s * 0.5)), color=(cx.color[0], cx.color[1], cx.color[2], r), additive=True)

    @property
    def angel_pos(self) -> np.ndarray:
        best_p, best_d = self.player_pos + vec3(0.0, 0.0, -30.0), 9999.0
        for mp in self.mp_units:
            if mp.state != "crushed":
                d = float(np.linalg.norm(mp.pos - self.player_pos))
                if d < best_d:
                    best_d = d
                    best_p = mp.pos
        return best_p

    def render_hud(self, surf: pygame.Surface, finisher=None, hud=None) -> None:
        surf.fill((0, 0, 0, 0))
        w, h = WINDOW_WIDTH, WINDOW_HEIGHT
        if self.victory and finisher is not None and self.victory_elapsed >= 0.85:
            rk = "SSS" if self.battery >= 95 else ("S" if self.battery >= 50 else "A")
            finisher.render(surf, "cg_finisher_eoe_beast", self.victory_elapsed - 0.85, "EVA量産機・全9体殲滅", "THE END OF EVANGELION // 弐号機生還・完全勝利", f"内部電源残り時間: {self.battery:.1f}秒   |   最終スコア: {self.score:,}", rank=rk, hint="画面クリックまたは [SPACE] でメインメニューへ戻る")
            return
        if self.beast_intro_timer > 0.0 and not self.victory:
            pygame.draw.rect(surf, (6, 4, 10, 242), (0, 0, w, 64))
            pygame.draw.rect(surf, (6, 4, 10, 242), (0, h - 88, w, 88))
            pygame.draw.line(surf, HUD_GREEN, (0, 64), (w, 64), 3)
            pygame.draw.line(surf, HUD_GREEN, (0, h - 88), (w, h - 88), 3)
            bt1 = self.f_lg.render("CODE: 777 // 裏コード・ザ・ビースト", True, HUD_GREEN)
            bt2 = self.f_md.render("リミッター全解除 ── 獣化第二形態起動！！", True, HUD_WHITE)
            surf.blit(bt1, (w // 2 - bt1.get_width() // 2, 10))
            surf.blit(bt2, (w // 2 - bt2.get_width() // 2, h - 60))
            return
        if self.crush_cam_timer > 0.0 and not self.victory:
            # Widescreen Cinema Letterbox Frame during EoE S2 Core-Crush Close-Up!
            pygame.draw.rect(surf, (6, 4, 10, 245), (0, 0, w, 62))
            pygame.draw.rect(surf, (6, 4, 10, 245), (0, h - 86, w, 86))
            pygame.draw.line(surf, HUD_GREEN if self.beast_mode else HUD_RED, (0, 62), (w, 62), 3)
            pygame.draw.line(surf, HUD_GREEN if self.beast_mode else HUD_RED, (0, h - 86), (w, h - 86), 3)
            ct = self.f_lg.render(f"S2機関コア破壊確認！！ ({self.crushed} / 9)", True, HUD_GREEN if self.beast_mode else HUD_AMBER_BRIGHT)
            surf.blit(ct, (w // 2 - ct.get_width() // 2, h - 66))
            return
        if self.camera_mode == 1 and hud is not None and not self.victory:
            hud._draw_first_person_visor(surf, self)

        if self.slowmo_timer > 0.0 and not self.victory:
            sl_a = min(1.0, self.slowmo_timer / 0.35)
            pygame.draw.rect(surf, (72, 224, 255, int(130 * sl_a)), (0, 0, w, h), width=14)
            sl_lbl = self.f_sm.render("BULLET TIME // 極限回避・A.T.パリィ時緩展開中！", True, HUD_CYAN)
            surf.blit(sl_lbl, (w // 2 - sl_lbl.get_width() // 2, 98))

        # Top Center: 9-Unit MP-EVA Core Status Dots + 210s Countdown!
        bx = w // 2 - 284
        pygame.draw.rect(surf, HUD_PANEL_BG, (bx, 16, 568, 74))
        pygame.draw.rect(surf, HUD_GREEN if self.beast_mode else HUD_RED, (bx, 16, 568, 74), 2)
        mins, rem = int(self.battery // 60), int(self.battery % 60)
        hdr = f"EVA量産機戦・コア破壊 {self.crushed}/9  |  内部電源残り {mins:02d}:{rem:02d}"
        hs = self.f_md.render(hdr, True, HUD_AMBER_BRIGHT)
        surf.blit(hs, (w // 2 - hs.get_width() // 2, 22))
        for i, mp in enumerate(self.mp_units):
            cx = bx + 56 + i * 57
            col = (80, 80, 92) if mp.state == "crushed" else (HUD_AMBER_BRIGHT if mp.state == "downed" else HUD_WHITE)
            pygame.draw.circle(surf, col, (cx, 66), 12, 0 if mp.state != "downed" else 3)
            if mp.state == "downed":
                surf.blit(self.f_xs.render(f"{int(mp.revive_timer)}", True, HUD_RED), (cx - 4, 57))

        # Project 3D "[F] コア破壊！" beacons over every Downed MP-EVA!
        for mp in self.mp_units:
            if mp.state == "downed":
                pr = project_to_screen(mp.pos + vec3(0.0, 5.5, 0.0), self.view_mat, self.proj_mat, w, h)
                if pr:
                    t_s = self.f_sm.render(f"[F] コア破壊！ ({mp.revive_timer:.1f}s)", True, HUD_AMBER_BRIGHT)
                    surf.blit(t_s, (int(pr[0]) - t_s.get_width() // 2, int(pr[1]) - 16))

        # Bottom Left EVA-02 Status + THE BEAST gauge
        pygame.draw.rect(surf, HUD_PANEL_BG, (26, h - 144, 360, 118))
        pygame.draw.rect(surf, HUD_GREEN if self.beast_mode else HUD_RED, (26, h - 144, 360, 118), 2)
        surf.blit(self.f_sm.render("EVA弐号機・アスカ" + (" [THE BEAST]" if self.beast_mode else ""), True, HUD_GREEN if self.beast_mode else (255, 102, 92)), (38, h - 134))
        pygame.draw.rect(surf, (40, 16, 20), (38, h - 104, 336, 16))
        pygame.draw.rect(surf, HUD_GREEN if self.player_hp > 35 else HUD_RED, (38, h - 104, int(336 * self.player_hp / 100.0), 16))
        bst = f"獣化第二形態 {self.beast_timer:.1f}s (コア破壊で回復)" if self.beast_mode else (f"[B] 裏コード・ザ・ビースト起動！" if self.sync_ratio >= 60 and self.beast_cd <= 0 else f"シンクロ率 {self.sync_ratio:.0f}% (60%で獣化解放)")
        surf.blit(self.f_xs.render(bst, True, HUD_GREEN if self.beast_mode else HUD_AMBER_BRIGHT), (38, h - 76))
        surf.blit(self.f_xs.render("左:射撃 | F:斬撃/コア破壊 | B:獣化 | C:視点切替", True, HUD_WHITE), (38, h - 50))

        if self.banner_timer > 0.0:
            bs = self.f_sm.render(self.banner, True, HUD_WHITE)
            bw = bs.get_width() + 36
            pygame.draw.rect(surf, (38, 12, 16, 224), (w // 2 - bw // 2, 102, bw, 36))
            pygame.draw.rect(surf, HUD_AMBER, (w // 2 - bw // 2, 102, bw, 36), 2)
            surf.blit(bs, (w // 2 - bs.get_width() // 2, 109))

        if self.defeat:
            pygame.draw.rect(surf, (14, 4, 8, 205), (0, h // 2 - 80, w, 160))
            d1 = self.f_lg.render("弐 号 機 ・ 活 動 限 界", True, HUD_RED)
            d2 = self.f_md.render(f"S2機関コア破壊数：{self.crushed} / 9   |   任意のキーでメインメニューへ", True, HUD_WHITE)
            surf.blit(d1, (w // 2 - d1.get_width() // 2, h // 2 - 52))
            surf.blit(d2, (w // 2 - d2.get_width() // 2, h // 2 + 18))


# ===========================================================================
# MODE 3: AAAヴンダー (WUNDER) 甲板防空戦 + 葛城ミサト艦長主砲斉射演出
# ===========================================================================

@dataclass(eq=False)
class NemesisEnemy:
    pos: np.ndarray
    vel: np.ndarray
    hp: float
    max_hp: float
    atk_cd: float
    is_boss: bool = False
    locked: bool = False


class WunderDeckScene:
    """AAA Wunder Flight Deck Air Defense: Pilot EVA-08 / EVA-02' vs Nemesis Swarm + Captain Misato Main Battery Cut-In!"""

    def __init__(
        self,
        eva_rig: SkinnedRig,
        unit_textures: dict[str, int | None],
        eva_weapons: dict,
        env_meshes: dict,
        assets_dir: Path,
        sound: SoundEngine,
        archive=None,
    ) -> None:
        self.eva_rig = eva_rig
        self.unit_textures = unit_textures
        self.eva_weapons = eva_weapons
        self.env_meshes = env_meshes
        self.sound = sound
        self.archive = archive
        self.eva_anim = EvaAnimator(eva_rig)

        self.aspect = 1280.0 / 720.0
        self.elapsed = 0.0
        self.active_unit = "eva08"  # Mari's pink EVA-08 default on Wunder deck! ([1] EVA-08 / [2] EVA-02')
        self.player_pos = vec3(0.0, 0.0, 26.0)
        self.player_vel = vec3(0.0, 0.0, 0.0)
        self.player_yaw = math.pi
        self.stride = 0.0
        self.rifle_cd = 0.0
        self.cam_yaw = 0.0
        self.cam_pitch = 0.05
        self.cam_shake = 0.0
        self.cam_pos = vec3(0.0, 12.0, 48.0)
        self.view_mat = np.identity(4, dtype=np.float32)
        self.proj_mat = mat4_perspective(60.0, self.aspect, 0.5, 480.0)

        self.bridge_hp = 100.0
        self.cannon_charge = 45.0  # 0..100 -> Press [G] for Captain Misato Bridge Cut-In + Manual Weakpoint Barrage!
        self.wave = 1
        self.max_waves = 3
        self.score = 0
        self.kills = 0
        self.victory = False
        self.defeat = False
        self.victory_elapsed = 0.0
        self.finished = False

        # Captain Misato Bridge Cut-In & Slow-Mo Manual Target Lock State!
        self.cutin_timer = 0.0
        self.salvo_lock_timer = 0.0
        self.mouse_ui_pos = (WINDOW_WIDTH // 2, WINDOW_HEIGHT // 2)
        self.enemies: list[NemesisEnemy] = []
        self.projectiles: list[Projectile] = []
        self.beams: list[BeamFX] = []
        self.crosses: list[CrossExplosion] = []

        self.bg_wunder = self._load_img(assets_dir, "bg_wunder_bridge", (WINDOW_WIDTH, WINDOW_HEIGHT))
        self.char_misato_q = self._load_img(assets_dir, "char_misato_q")
        self.f_lg = load_eva_font(38, serif=True, bold=True)
        self.f_md = load_eva_font(22, serif=False, bold=True)
        self.f_sm = load_eva_font(16, serif=False, bold=True)
        self.f_xs = load_eva_font(14, serif=False, bold=True)

        self._spawn_wave(1)
        self.sound.switch_bgm("battle")
        self.sound.play("nerv_alarm", 0.4)

    def _load_img(self, assets_dir: Path, key: str, scale=None) -> pygame.Surface | None:
        for ext in (".png", ".jpg"):
            p = assets_dir / f"{key}{ext}"
            if p.exists():
                try:
                    img = pygame.image.load(str(p))
                    return pygame.transform.smoothscale(img, scale) if scale else img
                except Exception:
                    return None
        return None

    def _spawn_wave(self, wnum: int) -> None:
        self.wave = wnum
        self.enemies.clear()
        count = 6 + wnum * 3
        for i in range(count):
            x = random.uniform(-48.0, 48.0)
            y = random.uniform(16.0, 42.0)
            z = random.uniform(-118.0, -68.0)
            is_b = (wnum == self.max_waves and i == 0)
            self.enemies.append(
                NemesisEnemy(
                    pos=vec3(x, y, z),
                    vel=vec3(random.uniform(-6, 6), 0.0, random.uniform(7.5, 13.0)),
                    hp=220.0 if is_b else 38.0 + wnum * 10.0,
                    max_hp=220.0 if is_b else 38.0 + wnum * 10.0,
                    atk_cd=random.uniform(2.0, 4.5),
                    is_boss=is_b,
                )
            )

    def trigger_wunder_cannon(self) -> None:
        if self.cannon_charge < 100.0 or self.cutin_timer > 0.0 or self.salvo_lock_timer > 0.0:
            return
        self.cannon_charge = 0.0
        self.cutin_timer = 1.65  # Dramatic Captain Misato Bridge Cut-In!
        for e in self.enemies:
            e.locked = False
        self.sound.switch_bgm("climax")
        self.sound.play("nerv_alarm", 0.1)
        self.sound.play_voice("vo_wunder_fire", 1.5)

    def _fire_locked_salvo(self) -> None:
        """Fire blinding cyan-gold AAA Wunder Main Battery broadside at all manually locked Nemesis targets!"""
        targets = [e for e in self.enemies if e.locked]
        if not targets:
            targets = self.enemies[:6]
        self.sound.play("positron_fire", 0.05)
        self.sound.play("cross_explosion", 0.1)
        self.cam_shake = 1.6
        for idx, e in enumerate(targets):
            turret_orig = vec3(-38.0 if idx % 2 == 0 else 38.0, 6.5, -36.0 if idx < 4 else 26.0)
            self.beams.append(BeamFX(turret_orig, e.pos.copy(), 2.6, (0.32, 0.88, 1.0, 0.98), 0.72, 0.72))
            self.beams.append(BeamFX(turret_orig, e.pos.copy(), 1.1, (1.0, 0.96, 0.84, 1.0), 0.56, 0.56))
            e.hp -= 195.0
            e.locked = False
            self.crosses.append(CrossExplosion(e.pos.copy(), 26.0, (0.34, 0.88, 1.0, 0.96), 0.95, 0.95))

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.MOUSEMOTION:
            self.mouse_ui_pos = event.pos
        elif event.type == pygame.KEYDOWN:
            sc = getattr(event, "scancode", 0)
            from src.input_sys import SCAN_G
            if event.key == pygame.K_1:
                self.active_unit = "eva08"; self.sound.play("unit_switch", 0.05)
            elif event.key == pygame.K_2:
                self.active_unit = "eva02"; self.sound.play("unit_switch", 0.05)
            elif event.key == pygame.K_g or sc == SCAN_G:
                self.trigger_wunder_cannon()
            elif event.key in (pygame.K_SPACE, pygame.K_RETURN) and (self.victory or self.defeat):
                self.finished = True
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.victory or self.defeat:
                self.finished = True
                return
            if self.salvo_lock_timer > 0.0:
                self._lock_under_cursor(event.pos)

    def _lock_under_cursor(self, pos: tuple[int, int]) -> None:
        mx, my = pos
        for e in self.enemies:
            if e.locked: continue
            pr = project_to_screen(e.pos, self.view_mat, self.proj_mat, WINDOW_WIDTH, WINDOW_HEIGHT)
            if pr and math.hypot(pr[0] - mx, pr[1] - my) < 88.0:
                e.locked = True
                self.sound.play("vn_choice", 0.05)

    def update(self, dt: float, keys, mouse_btns, action_input=None) -> None:
        dt = min(dt, 0.05)
        self.elapsed += dt
        self.cam_shake = max(0.0, self.cam_shake - dt * 2.5)
        self.rifle_cd = max(0.0, self.rifle_cd - dt)

        if self.victory:
            self.victory_elapsed += dt
            return
        if self.defeat:
            return

        if self.cutin_timer > 0.0:
            self.cutin_timer -= dt
            if self.cutin_timer <= 0.0:
                self.salvo_lock_timer = 4.0  # Enter Slow-Motion Weakpoint Manual Lock-On!
            return

        if self.salvo_lock_timer > 0.0:
            self.salvo_lock_timer -= dt
            self._lock_under_cursor(self.mouse_ui_pos)
            dt_sim = dt * 0.22  # Dramatic slow-motion tactical lock!
            if self.salvo_lock_timer <= 0.0:
                self._fire_locked_salvo()
        else:
            dt_sim = dt

        # Passive Wunder reactor charge
        self.cannon_charge = min(100.0, self.cannon_charge + 4.8 * dt)

        # Move EVA-08 / EVA-02' across the expansive 3D Wunder Flight Deck!
        def held(act, kc): return action_input.is_action_held(act, keys) if action_input else bool(keys[kc])
        mx_in = (1.0 if held("right", pygame.K_d) else 0.0) - (1.0 if held("left", pygame.K_a) else 0.0)
        mz_in = (1.0 if held("backward", pygame.K_s) else 0.0) - (1.0 if held("forward", pygame.K_w) else 0.0)
        spd = 42.0 if self.active_unit == "eva02" else 38.0
        self.player_pos[0] = max(-36.0, min(36.0, self.player_pos[0] + mx_in * spd * dt))
        self.player_pos[2] = max(-52.0, min(48.0, self.player_pos[2] + mz_in * spd * dt))
        hspd = math.hypot(mx_in * spd, mz_in * spd)
        if hspd > 1.0: self.stride += dt * hspd * 0.30
        self.eva_anim.update(dt, self.elapsed, hspd, self.stride, True, 0.0, False, 0.0, "rifle", 0.0, False)

        # Auto-aim / click-fire rapid anti-air plasma bolts at Nemesis drone closest to crosshair!
        if mouse_btns[0] and self.salvo_lock_timer <= 0.0 and self.rifle_cd <= 0.0:
            self.rifle_cd = 0.11 if self.active_unit == "eva08" else 0.15
            self.sound.play("rifle", 0.05)
            mx, my = self.mouse_ui_pos
            best_e, best_d = None, 9999.0
            for e in self.enemies:
                pr = project_to_screen(e.pos, self.view_mat, self.proj_mat, WINDOW_WIDTH, WINDOW_HEIGHT)
                if pr:
                    d = math.hypot(pr[0] - mx, pr[1] - my)
                    if d < best_d: best_d = d; best_e = e
            orig = self.player_pos + vec3(0.0, 8.2, 0.0)
            aim = normalize(best_e.pos - orig) if best_e is not None else vec3(0.0, 0.25, -1.0)
            self.player_yaw = math.atan2(aim[0], aim[2])
            col = (1.0, 0.44, 0.82, 0.98) if self.active_unit == "eva08" else (1.0, 0.38, 0.22, 0.98)
            self.projectiles.append(Projectile(orig, aim * 195.0, True, 22.0 if self.active_unit == "eva08" else 26.0, 1.25, col, 1.6))

        # Update Nemesis Drones
        alive_e = []
        for e in self.enemies:
            if e.hp <= 0.0:
                self.kills += 1
                self.score += 1200 if e.is_boss else 420
                self.cannon_charge = min(100.0, self.cannon_charge + (28.0 if e.is_boss else 14.0))
                self.sound.play("cross_explosion", 0.2)
                self.crosses.append(CrossExplosion(e.pos.copy(), 24.0 if e.is_boss else 14.0, (1.0, 0.20, 0.28, 0.95), 0.85, 0.85))
                continue
            e.pos = e.pos + e.vel * dt_sim
            if abs(e.pos[0]) > 56.0: e.vel[0] *= -1.0
            if e.pos[2] > 38.0:
                # Dive strike hits Wunder Bridge!
                self.bridge_hp = max(0.0, self.bridge_hp - (18.0 if e.is_boss else 9.0))
                self.cam_shake = 0.85
                self.sound.play("hit", 0.1)
                e.pos[2] = -95.0
                if self.bridge_hp <= 0.0:
                    self.defeat = True
            e.atk_cd -= dt_sim
            if e.atk_cd <= 0.0:
                e.atk_cd = 3.2
                b_tgt = vec3(0.0, 22.0, 62.0)
                self.beams.append(BeamFX(e.pos.copy(), b_tgt, 0.9, (1.0, 0.16, 0.24, 0.9), 0.32, 0.32))
                self.bridge_hp = max(0.0, self.bridge_hp - 3.5)
                if self.bridge_hp <= 0.0:
                    self.defeat = True
            alive_e.append(e)
        self.enemies = alive_e

        # Projectiles vs Nemesis
        alive_p = []
        for p in self.projectiles:
            p.life -= dt
            if p.life <= 0.0: continue
            p.pos = p.pos + p.vel * dt
            hit = False
            for e in self.enemies:
                rad = 9.5 if e.is_boss else 6.2
                if float(np.linalg.norm(p.pos - e.pos)) < rad:
                    e.hp -= p.damage; hit = True; break
            if not hit: alive_p.append(p)
        self.projectiles = alive_p
        self.beams = [b for b in self.beams if (setattr(b, "life", b.life - dt) or True) and b.life > 0.0]
        self.crosses = [c for c in self.crosses if (setattr(c, "life", c.life - dt) or True) and c.life > 0.0]

        if not self.enemies and not self.defeat:
            if self.wave < self.max_waves:
                self._spawn_wave(self.wave + 1)
                self.sound.play("nerv_alarm", 0.3)
            else:
                self.victory = True
                self.victory_elapsed = 0.0
                self.score += int(self.bridge_hp * 50)
                if self.archive:
                    rk = "SSS" if self.bridge_hp >= 85 else ("S" if self.bridge_hp >= 55 else "A")
                    self.archive.record_mode_score("wunder", self.score, rk)
                    self.archive.unlock_cg("cg_finisher_eva08_wunder")
                self.sound.play("congratulations", 0.4)

        # Camera sweeping dramatically behind EVA looking forward down AAA Wunder flight deck!
        self.proj_mat = mat4_perspective(60.0, self.aspect, 0.5, 520.0)
        self.cam_pos = vec3(self.player_pos[0] * 0.72, 16.5, self.player_pos[2] + 28.0)
        self.view_mat = mat4_look_at(self.cam_pos, vec3(self.player_pos[0] * 0.45, 16.0, -45.0), vec3(0.0, 1.0, 0.0))

    def render_3d(self, renderer: Renderer3D) -> None:
        renderer.begin_frame(self.view_mat, self.proj_mat, self.cam_pos, 0.0, 0.14, self.elapsed, 0.15, CHAPTER_MAP_SPECS[6]["atmosphere"])
        # Sculpted 3D AAA Wunder Flying Battleship Flight Deck!
        renderer.draw_cel_mesh(self.env_meshes["wunder_deck"], np.identity(4, dtype=np.float32), outline_width=0.05, fog_density=0.0022)
        # Playable EVA-08 (Full Custom 8-Eyed WILLE Model!) / EVA-02' on the Wunder Flight Deck!
        eva_mesh = self.eva_rig.get_mesh(self.active_unit)
        old_t = eva_mesh.texture_id
        eva_mesh.texture_id = self.unit_textures.get(self.active_unit, old_t)
        root = mat4_trs(tuple(self.player_pos), (0.0, self.player_yaw, 0.0))
        renderer.draw_cel_mesh(eva_mesh, root, outline_width=0.044, bone_mats=self.eva_anim.skin_mats)
        draw_eva_unit_attachments(renderer, self.active_unit, root, self.eva_anim, self.eva_weapons)
        hand_m = root @ self.eva_anim.get_bone_world_matrix("RightHand")
        wpn_k = "eva08_twin_gun" if self.active_unit == "eva08" else "rifle"
        renderer.draw_cel_mesh(self.eva_weapons[wpn_k], hand_m @ get_weapon_grip_matrix(wpn_k), outline_width=0.04)
        eva_mesh.texture_id = old_t
        # Nemesis Autonomous Strikers!
        nm = self.env_meshes["nemesis_drone"]
        for e in self.enemies:
            sc = 2.0 if e.is_boss else 1.05
            renderer.draw_cel_mesh(nm, mat4_trs(tuple(e.pos), (0.0, self.elapsed * 2.2, 0.0), (sc, sc, sc)), tint=(1.4, 1.6, 1.8) if e.locked else (1.0, 1.0, 1.0), emissive=0.45, outline_width=0.06)
        for p in self.projectiles:
            renderer.draw_fx_mesh(self.env_meshes["sphere"], mat4_trs(p.pos, scale=(p.radius, p.radius, p.radius)), color=p.color, additive=True)
        for bm in self.beams:
            seg = bm.end - bm.start
            l = float(np.linalg.norm(seg))
            if l > 0.2:
                renderer.draw_fx_mesh(self.env_meshes["beam_box"], mat4_look_direction(bm.start, seg, scale=(bm.radius, bm.radius, l)), color=bm.color, additive=True)
        for cx in self.crosses:
            r = cx.life / max(cx.max_life, 0.01)
            s = cx.scale * (1.4 - 0.4 * r)
            renderer.draw_fx_mesh(self.env_meshes["cross_pillar"], mat4_trs(cx.pos, (0, self.elapsed, 0), (s * 0.5, s, s * 0.5)), color=(cx.color[0], cx.color[1], cx.color[2], r), additive=True)

    def render_hud(self, surf: pygame.Surface, finisher=None) -> None:
        surf.fill((0, 0, 0, 0))
        w, h = WINDOW_WIDTH, WINDOW_HEIGHT
        if self.victory and finisher is not None and self.victory_elapsed >= 0.85:
            rk = "SSS" if self.bridge_hp >= 85 else ("S" if self.bridge_hp >= 55 else "A")
            finisher.render(surf, "cg_finisher_eva08_wunder", self.victory_elapsed - 0.85, "AAAヴンダー防衛完遂", "EVA-08β & AAA WUNDER // 甲板防空戦・制空権確保", f"艦橋耐久度: {self.bridge_hp:.0f}%   |   ネメシス撃墜: {self.kills}   |   スコア: {self.score:,}", rank=rk, hint="画面クリックまたは [SPACE] でロビーへ戻る")
            return

        # CAPTAIN MISATO BRIDGE COMMAND CUT-IN!
        if self.cutin_timer > 0.0:
            if self.bg_wunder: surf.blit(self.bg_wunder, (0, 0))
            dim = pygame.Surface((w, h), pygame.SRCALPHA); dim.fill((8, 16, 32, 130)); surf.blit(dim, (0, 0))
            if self.char_misato_q:
                surf.blit(self.char_misato_q, (w // 2 - self.char_misato_q.get_width() // 2, h - self.char_misato_q.get_height() + 30))
            pygame.draw.rect(surf, (10, 18, 36, 232), (0, h - 148, w, 148))
            pygame.draw.line(surf, HUD_CYAN, (0, h - 148), (w, h - 148), 3)
            t1 = self.f_lg.render("葛城ミサト艦長：『全砲門展開！目標ロック、てーっ！！』", True, HUD_CYAN)
            surf.blit(t1, (w // 2 - t1.get_width() // 2, h - 102))
            return

        # Top Tactical Bar: Wunder Bridge Integrity + Main Battery Charge!
        pygame.draw.rect(surf, HUD_PANEL_BG, (w // 2 - 290, 16, 580, 74))
        pygame.draw.rect(surf, HUD_CYAN, (w // 2 - 290, 16, 580, 74), 2)
        surf.blit(self.f_sm.render(f"AAAヴンダー甲板防衛戦・WAVE {self.wave}/{self.max_waves}  |  艦橋耐久 {self.bridge_hp:.0f}%", True, HUD_CYAN), (w // 2 - 274, 22))
        pygame.draw.rect(surf, (16, 28, 44), (w // 2 - 274, 48, 548, 14))
        pygame.draw.rect(surf, HUD_GREEN if self.bridge_hp > 40 else HUD_RED, (w // 2 - 274, 48, int(548 * self.bridge_hp / 100.0), 14))
        c_txt = "[G] 葛城ミサト艦長・主砲斉射 準備完了！！" if self.cannon_charge >= 100.0 else f"AAAヴンダー主砲充填：{int(self.cannon_charge)}%（ネメシスシリーズ接近！）"
        surf.blit(self.f_xs.render(c_txt, True, HUD_AMBER_BRIGHT if self.cannon_charge >= 100.0 else HUD_WHITE), (w // 2 - 274, 67))

        # Draw Reticles & Manual Weakpoint Lock-On Hexagons!
        for e in self.enemies:
            pr = project_to_screen(e.pos, self.view_mat, self.proj_mat, w, h)
            if pr:
                col = HUD_CYAN if e.locked else (HUD_RED if e.is_boss else HUD_AMBER)
                draw_hex_polygon(surf, int(pr[0]), int(pr[1]), 34 if e.is_boss else 22, col, 3 if e.locked else 2)
                if e.locked:
                    surf.blit(self.f_xs.render("LOCKED!", True, HUD_CYAN), (int(pr[0]) - 28, int(pr[1]) - 38))
        mx, my = self.mouse_ui_pos
        draw_octagon(surf, mx, my, 24 if self.salvo_lock_timer > 0 else 16, HUD_CYAN if self.salvo_lock_timer > 0 else (255, 134, 198), 2)

        if self.salvo_lock_timer > 0.0:
            st = self.f_md.render(f"【主砲目標ロック中 {self.salvo_lock_timer:.1f}s】カーソルをネメシスシリーズに重ねてロックオン！！", True, HUD_CYAN)
            pygame.draw.rect(surf, (10, 26, 44, 225), (w // 2 - st.get_width() // 2 - 18, 102, st.get_width() + 36, 38))
            surf.blit(st, (w // 2 - st.get_width() // 2, 108))

        # Controls footer
        u_lbl = "エヴァンゲリオン8号機β（真希波・マリ）" if self.active_unit == "eva08" else "エヴァンゲリオン改2号機（式波・アスカ）"
        surf.blit(self.f_xs.render(f"出撃中：{u_lbl}  |  WASD:甲板機動  |  左クリック:防空射撃  |  1/2:機体切替  |  G:艦長主砲斉射", True, HUD_WHITE), (28, h - 36))

        if self.defeat:
            pygame.draw.rect(surf, (14, 4, 8, 205), (0, h // 2 - 78, w, 156))
            d1 = self.f_lg.render("AAAヴンダー艦橋・沈黙", True, HUD_RED)
            d2 = self.f_md.render("画面クリックまたは [SPACE] でロビーへ戻る", True, HUD_WHITE)
            surf.blit(d1, (w // 2 - d1.get_width() // 2, h // 2 - 48))
            surf.blit(d2, (w // 2 - d2.get_width() // 2, h // 2 + 18))


# ===========================================================================
# MODE 4: NERV戦術模擬演習場（カスタムサンドボックス設定画面）
# ===========================================================================

class SandboxSetupScene:
    """Interactive NERV Custom Tactical Sandbox Configurator (Any Map + Single/Dual Boss Angels + Custom Power/Sync)."""

    def __init__(self, sound: SoundEngine) -> None:
        self.sound = sound
        self.map_ep = 7         # Default Anti-Universe!
        self.boss1_ep = 6       # Default Awakened EVA-13!
        self.boss2_ep = 4       # Default Dual Boss with Zeruel (0 = None)!
        self.unit_id = "eva01"
        self.diff_idx = 1       # hard
        self.bat_mode = 2       # 0=0.5x, 1=1.0x, 2=Unlimited
        self.sync_mode = 1      # 0=60%, 1=100%, 2=200%

        self.launch_cfg: dict | None = None
        self.closed = False
        self.btn_rects: list[tuple[str, pygame.Rect]] = []
        self.hovered = ""

        self.f_title = load_eva_font(34, serif=True, bold=True)
        self.f_md = load_eva_font(20, serif=False, bold=True)
        self.f_sm = load_eva_font(16, serif=False, bold=True)
        self.f_xs = load_eva_font(14, serif=False, bold=True)
        self.sound.switch_bgm("alert")

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                self.closed = True
            elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
                self._commit_launch()
        elif event.type == pygame.MOUSEMOTION:
            mx, my = event.pos
            self.hovered = ""
            for bid, r in self.btn_rects:
                if r.collidepoint(mx, my):
                    self.hovered = bid; break
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            mx, my = event.pos
            for bid, r in self.btn_rects:
                if r.collidepoint(mx, my):
                    self.sound.play("vn_choice", 0.05)
                    self._on_click(bid)
                    return

    def _on_click(self, bid: str) -> None:
        units = ["eva01", "eva00", "eva02", "eva08"]
        boss1_opts = [1, 2, 3, 4, 5, 6, 7, 19]
        boss2_opts = [0, 1, 2, 3, 4, 5, 6, 7, 19]
        if bid == "back": self.closed = True
        elif bid == "launch": self._commit_launch()
        elif bid == "map_prev": self.map_ep = ((self.map_ep - 2) % 7) + 1
        elif bid == "map_next": self.map_ep = (self.map_ep % 7) + 1
        elif bid == "b1_prev":
            idx = boss1_opts.index(self.boss1_ep) if self.boss1_ep in boss1_opts else 0
            self.boss1_ep = boss1_opts[(idx - 1) % len(boss1_opts)]
        elif bid == "b1_next":
            idx = boss1_opts.index(self.boss1_ep) if self.boss1_ep in boss1_opts else 0
            self.boss1_ep = boss1_opts[(idx + 1) % len(boss1_opts)]
        elif bid == "b2_prev":
            idx = boss2_opts.index(self.boss2_ep) if self.boss2_ep in boss2_opts else 0
            self.boss2_ep = boss2_opts[(idx - 1) % len(boss2_opts)]
        elif bid == "b2_next":
            idx = boss2_opts.index(self.boss2_ep) if self.boss2_ep in boss2_opts else 0
            self.boss2_ep = boss2_opts[(idx + 1) % len(boss2_opts)]
        elif bid == "unit_next": self.unit_id = units[(units.index(self.unit_id) + 1) % 4]
        elif bid == "diff_next": self.diff_idx = (self.diff_idx + 1) % len(DIFFICULTY_ORDER)
        elif bid == "bat_next": self.bat_mode = (self.bat_mode + 1) % 3
        elif bid == "sync_next": self.sync_mode = (self.sync_mode + 1) % 3

    def _commit_launch(self) -> None:
        bat_mults = (0.5, 1.0, 1.0)
        sync_vals = (60.0, 100.0, 200.0)
        self.launch_cfg = {
            "map_ep": self.map_ep,
            "episode_num": self.boss1_ep,
            "second_boss_ep": self.boss2_ep,
            "active_unit": self.unit_id,
            "difficulty": DIFFICULTY_ORDER[self.diff_idx],
            "battery_mult": bat_mults[self.bat_mode],
            "unlimited_battery": (self.bat_mode == 2),
            "start_sync": sync_vals[self.sync_mode],
        }

    def render(self, surf: pygame.Surface) -> None:
        w, h = WINDOW_WIDTH, WINDOW_HEIGHT
        surf.fill((10, 8, 18, 255))
        pygame.draw.rect(surf, (18, 12, 26, 240), (0, 0, w, 84))
        pygame.draw.line(surf, HUD_AMBER, (0, 84), (w, 84), 3)
        draw_hex_polygon(surf, 52, 42, 22, HUD_CYAN, 2)
        surf.blit(self.f_title.render("NERV戦術模擬演習場（カスタムサンドボックス）", True, HUD_AMBER_BRIGHT), (92, 20))

        self.btn_rects = []
        back_r = pygame.Rect(w - 204, 22, 174, 40)
        self.btn_rects.append(("back", back_r))
        pygame.draw.rect(surf, (66, 18, 22, 230), back_r)
        pygame.draw.rect(surf, HUD_RED, back_r, 2)
        bt = self.f_sm.render("ロビーへ戻る [ESC]", True, HUD_WHITE)
        surf.blit(bt, (back_r.centerx - bt.get_width() // 2, back_r.y + 9))

        b2_str = "なし（単体使徒戦）" if self.boss2_ep == 0 else f"二体同時出撃：{ANGEL_SPECS[self.boss2_ep].name_cn}"
        bat_labels = ("極限 0.5倍 活動限界", "標準 1.0倍 内部電源", "アンビリカル常時給電（無制限）")
        sync_labels = ("60% 標準シンクロ", "100% 開幕暴走・獣化可能", "200% 極限オーバードライブ")
        rows = [
            ("戦場マップ (1〜7)", CHAPTER_MAP_SPECS[self.map_ep]["name_cn"], "map_prev", "map_next", HUD_CYAN),
            ("メイン使徒 (1〜7 + 隠し第19使徒)", ANGEL_SPECS[self.boss1_ep].name_cn, "b1_prev", "b1_next", HUD_RED),
            ("第二使徒（二体同時出撃）", b2_str, "b2_prev", "b2_next", HUD_AMBER_BRIGHT),
            ("初期出撃機体（戦闘中1-4切替可）", f"{EVA_UNITS[self.unit_id]['name_cn']} ({EVA_UNITS[self.unit_id]['pilot']})", None, "unit_next", EVA_UNITS[self.unit_id]["hud_color"]),
            ("難易度", DIFFICULTY_PROFILES[DIFFICULTY_ORDER[self.diff_idx]]["label_cn"], None, "diff_next", HUD_AMBER_BRIGHT),
            ("内部電源設定", bat_labels[self.bat_mode], None, "bat_next", HUD_GREEN),
            ("初期シンクロ率", sync_labels[self.sync_mode], None, "sync_next", (215, 140, 255)),
        ]
        for i, (lbl, val, p_id, n_id, col) in enumerate(rows):
            ry = 108 + i * 68
            box = pygame.Rect(84, ry, w - 168, 56)
            pygame.draw.rect(surf, (18, 15, 30, 230), box)
            pygame.draw.rect(surf, col, box, 2)
            surf.blit(self.f_sm.render(lbl, True, (195, 192, 210)), (box.x + 20, box.y + 16))
            surf.blit(self.f_md.render(val, True, HUD_WHITE), (box.x + 340, box.y + 13))
            if p_id:
                pr = pygame.Rect(box.right - 208, box.y + 9, 92, 38)
                self.btn_rects.append((p_id, pr))
                pygame.draw.rect(surf, (46, 30, 52) if self.hovered == p_id else (26, 20, 38), pr)
                pygame.draw.rect(surf, col, pr, 2)
                t = self.f_xs.render("< 前へ", True, HUD_WHITE)
                surf.blit(t, (pr.centerx - t.get_width() // 2, pr.y + 9))
            nr = pygame.Rect(box.right - 106, box.y + 9, 92, 38)
            self.btn_rects.append((n_id, nr))
            pygame.draw.rect(surf, (46, 30, 52) if self.hovered == n_id else (26, 20, 38), nr)
            pygame.draw.rect(surf, col, nr, 2)
            t = self.f_xs.render("切替 >" if not p_id else "次へ >", True, HUD_WHITE)
            surf.blit(t, (nr.centerx - t.get_width() // 2, nr.y + 9))

        # Big Launch Sandbox Button!
        lr = pygame.Rect(w // 2 - 220, h - 104, 440, 64)
        self.btn_rects.append(("launch", lr))
        hov = (self.hovered == "launch")
        pygame.draw.rect(surf, (150, 26, 36, 240) if hov else (96, 18, 26, 232), lr)
        pygame.draw.rect(surf, HUD_WHITE if hov else HUD_AMBER_BRIGHT, lr, 3)
        lt = self.f_title.render(">> 戦術模擬演習を開始", True, HUD_WHITE)
        surf.blit(lt, (lr.centerx - lt.get_width() // 2, lr.y + 10))
