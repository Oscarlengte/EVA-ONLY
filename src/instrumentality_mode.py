"""TV Episodes 25–26 Tribute: Interactive 3-Choice Instrumentality Trial + NERV Psychological Analysis Card + 3D Menu Skins."""

from __future__ import annotations

import math
from pathlib import Path
import random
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
from src.hud import load_eva_font
from src.i18n import tr
from src.input_sys import SCAN_R
from src.math3d import mat4_look_at, mat4_perspective, mat4_trs, vec3
from src.meshes import MeshBuilder


def _make_unit_box():
    mb = MeshBuilder()
    mb.add_box((0.0, 0.0, 0.0), (1.0, 1.0, 1.0), (1.0, 1.0, 1.0))
    return mb.build()


class InstrumentalityScene:
    """Interactive Psychological Trial mixing Mincho flash cards, 3-choice sketch cuts, 3D folding chair & NERV Profile Analysis."""

    def __init__(self, env_meshes: dict, assets_dir: Path, sound: SoundEngine, archive=None, eva_rig=None, unit_textures=None) -> None:
        self.env_meshes = env_meshes
        self.assets_dir = assets_dir
        self.sound = sound
        self.archive = archive
        self.eva_rig = eva_rig
        self.unit_textures = unit_textures or {}
        self.finished = False
        self.aspect = WINDOW_WIDTH / WINDOW_HEIGHT
        self.elapsed = 0.0
        self._box_mesh = self.env_meshes.get("box") or _make_unit_box()

        self.f_huge = load_eva_font(60, serif=True, bold=True)
        self.f_big = load_eva_font(42, serif=True, bold=True)
        self.f_lg = load_eva_font(26, serif=True, bold=True)
        self.f_md = load_eva_font(20, serif=False, bold=True)
        self.f_sm = load_eva_font(16, serif=False, bold=True)
        self.f_xs = load_eva_font(14, serif=False, bold=True)

        self.sketches: dict[str, pygame.Surface] = {}
        self.portraits: dict[str, pygame.Surface] = {}
        gal_dir = assets_dir if (assets_dir / "char_rei.png").exists() else (assets_dir / "galgame")
        for k in ("rei", "asuka", "misato", "kaworu", "gendo"):
            p = gal_dir / f"char_{k}.png"
            if p.exists():
                try:
                    raw = pygame.image.load(str(p)).convert_alpha()
                    th = 368
                    tw = max(1, int(raw.get_width() * (th / max(raw.get_height(), 1))))
                    scaled = pygame.transform.smoothscale(raw, (tw, th))
                    self.portraits[k] = scaled
                    sk = scaled.copy()
                    arr = pygame.surfarray.pixels3d(sk)
                    lum = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
                    ink = (lum > 118).astype("uint8") * 212 + 24
                    arr[:, :, 0] = ink
                    arr[:, :, 1] = (ink * 0.98).astype("uint8")
                    arr[:, :, 2] = (ink * 0.92).astype("uint8")
                    del arr
                    self.sketches[k] = sk
                except Exception:
                    pass

        self.steps = self._build_personalized_steps()
        self.step_idx = 0
        self.ego_score = 50
        self.lcl_score = 50
        self.react_txt = ""
        self.react_t = 0.0
        self.flash_t = 0.0
        self.verdict_choice = ""
        self.choice_rects: list[pygame.Rect] = []
        self.score = 0
        self.sound.switch_bgm("calm")

    def _build_personalized_steps(self) -> list[dict]:
        stats = self.archive.archive.get("stats", {}) if self.archive else {}
        vics = int(stats.get("total_victories", 0))
        parries = int(stats.get("perfect_guards", 0))
        swaps = int(stats.get("unit_switches", 0))
        berserks = int(stats.get("berserk_activations", 0))
        words = len(self.archive.get_village3_words()) if self.archive else 0
        ends = len(self.archive.archive.get("unlocked_endings", {})) if self.archive else 0

        self._stats_summary = (vics, parries, swaps, berserks, words, ends)
        if parries >= 5:
            q_rei = f"お前は {parries} 回も完璧に攻撃を弾いた。傷つくのが怖いのか？"
        elif swaps >= 4:
            q_rei = f"お前は {swaps} 回も機体を乗り換えた。本当の自分はどれ？"
        else:
            q_rei = f"これまで {vics} 回の勝利。それでも、戦う理由は見つかった？"

        return [
            {
                "mode": "flash_card",
                "big": "なぜ、エヴァに乗るのか？",
                "sub": "人類補完計画 // TV第25・26話 意識流審判",
            },
            {
                "mode": "sketch_cut",
                "speaker": "綾波レイ",
                "line": q_rei,
                "portrait": "rei",
                "motifs": ("私は誰？", "AT FIELD", "痛み", "つながり"),
                "choices": (
                    ("誰かを守りたいから乗る", +16, -10, "そう……それがあなたの答えね。"),
                    ("褒められたいだけかもしれない", -6, +12, "正直な心ね。少し似ている。"),
                    ("もう何も考えたくない", -16, +18, "境界が薄れているわ……"),
                ),
            },
            {
                "mode": "sketch_cut",
                "speaker": "惣流・アスカ",
                "line": f"第3村の言葉は {words} 個……あんた、他人に嫌われるの怖いんでしょ？",
                "portrait": "asuka",
                "motifs": ("プライド", "孤独", "承認", "現実"),
                "choices": (
                    ("ぶつかっても、自分で向き合う", +18, -12, "ふん……ちょっとは見直したわよ。"),
                    ("強がって距離を置いてしまう", +4, +6, "あんたも不器用なのね。"),
                    ("全員と一つになれば楽なのに", -18, +18, "逃げるんじゃないわよ、バカ！"),
                ),
            },
            {
                "mode": "sketch_cut",
                "speaker": "渚カヲル",
                "line": f"{ends} つの結末と {berserks} 回の暴走。君の心は今、何を望んでいる？",
                "portrait": "kaworu",
                "motifs": ("自由", "旋律", "輪廻", "明日"),
                "choices": (
                    ("痛みも喜びもある明日を選ぶ", +18, -14, "いい音だ。君らしい選択だね。"),
                    ("もう一度やり直せる世界を", -4, +10, "時は戻らない。だからこそ尊い。"),
                    ("静寂だけのLCLの海を", -18, +20, "それも一つの安らぎかもしれない。"),
                ),
            },
            {
                "mode": "chair_3d",
                "sub": "すべての心が溶ける海か、傷つきながら歩む現実か。",
            },
        ]

    @property
    def current(self) -> dict:
        return self.steps[min(self.step_idx, len(self.steps) - 1)]

    def _pick_interrogation(self, idx: int) -> None:
        st = self.current
        choices = st.get("choices")
        if not choices or idx < 0 or idx >= len(choices):
            return
        _lbl, d_ego, d_lcl, react = choices[idx]
        self.ego_score = max(0, min(100, self.ego_score + d_ego))
        self.lcl_score = max(0, min(100, self.lcl_score + d_lcl))
        self.react_txt = f"{st['speaker']}：「{react}」"
        self.react_t = 2.4
        self.step_idx = min(len(self.steps) - 1, self.step_idx + 1)
        self.flash_t = 0.25
        self.sound.play("vn_choice", 0.06)

    def _profile_title(self) -> str:
        if self.verdict_choice == "reject" and self.ego_score >= 72:
            return "判定：自立の開拓者（ネオン・ジェネシス）"
        if self.verdict_choice == "reject":
            return "判定：揺らぐ境界の旅人"
        if self.lcl_score >= 75:
            return "判定：完全同調の海（LCL共鳴体）"
        return "判定：静寂の観測者"

    def _choose_verdict(self, choice: str) -> None:
        if self.verdict_choice:
            return
        self.verdict_choice = choice
        self.flash_t = 0.65
        self.score = 2600 + self.ego_score * 10 if choice == "reject" else 2200 + self.lcl_score * 10
        if self.archive:
            self.archive.unlock_menu_skins(
                ["tokyo3", "eoe_sea", "village3_sky", "misato_ldk"],
                activate=("village3_sky" if choice == "reject" else "eoe_sea"),
            )
            self.archive.set_instrumentality_choice(choice)
            self.archive.record_mode_score("instrumentality", self.score, "S" if self.score >= 3000 else "A")
        if choice == "reject":
            self.sound.play("congratulations", 0.28)
        else:
            self.sound.play("vn_choice", 0.08)

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.KEYDOWN:
            sc = getattr(event, "scancode", 0)
            if event.key == pygame.K_ESCAPE:
                self.finished = True
                return
            if self.verdict_choice:
                if event.key in (pygame.K_SPACE, pygame.K_RETURN):
                    self.finished = True
                elif event.key == pygame.K_r or sc == SCAN_R:
                    self.step_idx = 0
                    self.ego_score = 50
                    self.lcl_score = 50
                    self.verdict_choice = ""
                return
            mode = self.current["mode"]
            if mode == "chair_3d":
                if event.key == pygame.K_1:
                    self._choose_verdict("lcl")
                elif event.key == pygame.K_2:
                    self._choose_verdict("reject")
                return
            if mode == "sketch_cut":
                for i, kc in enumerate((pygame.K_1, pygame.K_2, pygame.K_3)):
                    if event.key == kc:
                        self._pick_interrogation(i)
                        return
                return
            if event.key in (pygame.K_SPACE, pygame.K_RETURN):
                self.step_idx = min(len(self.steps) - 1, self.step_idx + 1)
                self.flash_t = 0.28
                self.sound.play("tv_click", 0.05)

        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            mx, my = event.pos
            if self.verdict_choice:
                self.finished = True
                return
            mode = self.current["mode"]
            if mode == "chair_3d":
                for cid, r in zip(("lcl", "reject"), self.choice_rects):
                    if r.collidepoint(mx, my):
                        self._choose_verdict(cid)
                        return
            elif mode == "sketch_cut":
                for i, r in enumerate(self.choice_rects):
                    if r.collidepoint(mx, my):
                        self._pick_interrogation(i)
                        return
            else:
                self.step_idx = min(len(self.steps) - 1, self.step_idx + 1)
                self.flash_t = 0.28
                self.sound.play("tv_click", 0.05)

    def update(self, dt: float) -> None:
        dt = min(dt, 0.05)
        self.elapsed += dt
        self.flash_t = max(0.0, self.flash_t - dt)
        self.react_t = max(0.0, self.react_t - dt)

    def render_3d(self, renderer: Renderer3D) -> None:
        if self.current["mode"] != "chair_3d":
            renderer.clear_2d_only()
            return
        t = self.elapsed
        ang = math.sin(t * 0.28) * 0.42
        cam_pos = vec3(math.sin(ang) * 10.5, 4.6 + math.sin(t * 0.35) * 0.3, math.cos(ang) * 10.5)
        view = mat4_look_at(cam_pos, vec3(0.0, 2.2, 0.0), vec3(0.0, 1.0, 0.0))
        proj = mat4_perspective(46.0, self.aspect, 0.4, 180.0)
        atm = {
            "sky_zenith": (0.01, 0.01, 0.02),
            "sky_mid": (0.02, 0.02, 0.03),
            "sky_horizon": (0.04, 0.03, 0.05),
            "cloud_color": (0.02, 0.02, 0.02),
            "sun_color": (0.05, 0.05, 0.06),
            "fog_color": (0.02, 0.02, 0.03),
            "rim_color": (0.95, 0.90, 0.80),
            "shadow_tint": (0.08, 0.08, 0.12),
            "sun_dir": (0.0, 1.0, 0.15),
        }
        renderer.begin_frame(view, proj, cam_pos, ang, 0.15, t, berserk=0.0, atmosphere=atm)
        box = self._box_mesh
        renderer.draw_cel_mesh(box, mat4_trs((0.0, -0.25, 0.0), scale=(18.0, 0.5, 18.0)), tint=(0.08, 0.08, 0.11), outline_width=0.0)
        renderer.draw_cel_mesh(box, mat4_trs((0.0, 0.02, 0.0), scale=(5.2, 0.05, 5.2)), tint=(0.95, 0.88, 0.72), emissive=0.58, outline_width=0.0)
        chair_wood = (0.76, 0.58, 0.38)
        chair_steel = (0.58, 0.62, 0.68)
        renderer.draw_cel_mesh(box, mat4_trs((0.0, 1.85, 0.0), scale=(2.1, 0.16, 1.95)), tint=chair_wood, emissive=0.18, outline_width=0.03)
        renderer.draw_cel_mesh(box, mat4_trs((0.0, 3.05, -0.92), rot_xyz=(-0.18, 0.0, 0.0), scale=(2.1, 1.25, 0.14)), tint=chair_wood, emissive=0.18, outline_width=0.03)
        for sx_leg in (-0.92, 0.92):
            renderer.draw_cel_mesh(box, mat4_trs((sx_leg, 0.95, 0.76), rot_xyz=(0.14, 0.0, 0.0), scale=(0.12, 1.98, 0.12)), tint=chair_steel, emissive=0.22, outline_width=0.02)
            renderer.draw_cel_mesh(box, mat4_trs((sx_leg, 1.72, -0.82), rot_xyz=(-0.12, 0.0, 0.0), scale=(0.12, 3.55, 0.12)), tint=chair_steel, emissive=0.22, outline_width=0.02)

    def _render_analysis_card(self, surf: pygame.Surface, w: int, h: int, is_reject: bool) -> None:
        vics, parries, swaps, berserks, words, ends = self._stats_summary
        card = pygame.Rect(w // 2 - 360, h // 2 - 42, 720, 214)
        pygame.draw.rect(surf, (12, 16, 26, 232), card)
        pygame.draw.rect(surf, HUD_CYAN if is_reject else HUD_AMBER_BRIGHT, card, 2)
        surf.blit(self.f_sm.render("NERV 心理分析判定証 // PSYCH PROFILE", True, HUD_AMBER_BRIGHT), (card.x + 24, card.y + 14))
        surf.blit(self.f_md.render(tr(self._profile_title()), True, HUD_WHITE), (card.x + 24, card.y + 44))
        # Ego vs LCL bar
        tot = max(1, self.ego_score + self.lcl_score)
        ef = self.ego_score / tot
        br = pygame.Rect(card.x + 24, card.y + 88, card.w - 48, 22)
        pygame.draw.rect(surf, (232, 126, 46), br)
        pygame.draw.rect(surf, (76, 198, 255), (br.x, br.y, int(br.w * ef), br.h))
        pygame.draw.rect(surf, HUD_WHITE, br, 1)
        surf.blit(self.f_xs.render(f"自我境界: {int(ef * 100)}%   |   LCL同調: {100 - int(ef * 100)}%", True, HUD_WHITE), (card.x + 24, card.y + 118))
        st_ln = f"勝利:{vics}  弾き:{parries}  換機:{swaps}  暴走:{berserks}  第3村言葉:{words}/8  結末:{ends}/8"
        surf.blit(self.f_xs.render(st_ln, True, HUD_CYAN), (card.x + 24, card.y + 148))
        surf.blit(self.f_sm.render("[SPACE / クリック] ロビーへ戻る   |   [R] もう一度選ぶ", True, HUD_AMBER_BRIGHT), (card.x + 24, card.y + 178))

    def render_hud(self, surf: pygame.Surface) -> None:
        w, h = WINDOW_WIDTH, WINDOW_HEIGHT
        st = self.current
        mode = st["mode"]

        if self.verdict_choice == "lcl":
            surf.fill((224, 112, 38, 255))
            for k in range(5):
                rr = int((self.elapsed * 95 + k * 140) % 720)
                pygame.draw.circle(surf, (255, 206, 128), (w // 2, h // 2), rr, 3)
            t1 = self.f_big.render("LCL の海 ── 境界なき安らぎ", True, (42, 18, 8))
            t2 = self.f_sm.render("すべての主界面3Dスキンが解放されました！（血海終焉を適用）", True, HUD_WHITE)
            surf.blit(t1, (w // 2 - t1.get_width() // 2, 178))
            surf.blit(t2, (w // 2 - t2.get_width() // 2, 242))
            self._render_analysis_card(surf, w, h, False)
            return

        if self.verdict_choice == "reject":
            surf.fill((214, 236, 255, 255))
            cast = ("rei", "asuka", "misato", "kaworu")
            for i, ck in enumerate(cast):
                im = self.portraits.get(ck)
                if im is not None:
                    sc = pygame.transform.smoothscale(im, (int(im.get_width() * 0.72), int(im.get_height() * 0.72)))
                    bob = int(math.sin(self.elapsed * 5.0 + i) * 6)
                    surf.blit(sc, (120 + i * 270, h - sc.get_height() + bob))
            banner = pygame.Surface((w, 150), pygame.SRCALPHA)
            banner.fill((14, 24, 42, 212))
            surf.blit(banner, (0, 62))
            t1 = self.f_huge.render("おめでとう！", True, HUD_AMBER_BRIGHT)
            t2 = self.f_sm.render("心の壁を越えたあなたへ ── 主界面3Dスキン全4種解放！（第3村の青空を適用）", True, HUD_WHITE)
            surf.blit(t1, (w // 2 - t1.get_width() // 2, 74))
            surf.blit(t2, (w // 2 - t2.get_width() // 2, 158))
            self._render_analysis_card(surf, w, h, True)
            return

        if mode == "flash_card":
            invert = (self.flash_t > 0.14)
            surf.fill((242, 240, 236, 255) if invert else (8, 8, 10, 255))
            fg = (12, 12, 14) if invert else (244, 242, 236)
            bt = self.f_huge.render(tr(st["big"]), True, fg)
            sub = self.f_md.render(tr(st["sub"]), True, HUD_RED if not invert else (80, 20, 20))
            surf.blit(bt, (w // 2 - bt.get_width() // 2, h // 2 - 58))
            surf.blit(sub, (w // 2 - sub.get_width() // 2, h // 2 + 44))
            nxt = self.f_xs.render("[SPACE / クリック] 次へ   |   [ESC] 戻る", True, (150, 150, 160))
            surf.blit(nxt, (w // 2 - nxt.get_width() // 2, h - 42))

        elif mode == "sketch_cut":
            surf.fill((236, 234, 226, 255))
            rng = random.Random(int(self.elapsed * 6.0))
            for _ in range(3):
                jx, jy = rng.randint(-3, 3), rng.randint(-3, 3)
                pygame.draw.rect(surf, (38, 36, 34), (48 + jx, 36 + jy, w - 96, h - 72), 2)
            for mi, mtxt in enumerate(st.get("motifs", ())):
                mx = 96 + (mi % 2) * 840
                my = 96 + (mi // 2) * 165
                surf.blit(self.f_lg.render(tr(mtxt), True, (132, 128, 120)), (mx, my))
            sk = self.sketches.get(st["portrait"])
            if sk is not None:
                surf.blit(sk, (w // 2 - sk.get_width() // 2, 54))

            if self.react_t > 0.0 and self.react_txt:
                rt = self.f_xs.render(tr(self.react_txt), True, HUD_WHITE)
                pygame.draw.rect(surf, (24, 22, 20, 232), (w // 2 - rt.get_width() // 2 - 16, 16, rt.get_width() + 32, 30))
                surf.blit(rt, (w // 2 - rt.get_width() // 2, 22))

            # Question Box + 3 Interactive Answer Choices
            qbox = pygame.Rect(92, h - 256, w - 184, 78)
            pygame.draw.rect(surf, (22, 20, 20, 240), qbox)
            pygame.draw.rect(surf, (242, 238, 228), qbox, 2)
            surf.blit(self.f_sm.render(f"[{self.step_idx}/3] {tr(st['speaker'])}", True, HUD_AMBER_BRIGHT), (qbox.x + 22, qbox.y + 10))
            surf.blit(self.f_md.render(tr(st["line"]), True, HUD_WHITE), (qbox.x + 22, qbox.y + 38))

            self.choice_rects = []
            for i, (clbl, _de, _dl, _rx) in enumerate(st["choices"]):
                cr = pygame.Rect(92 + i * 372, h - 164, 352, 74)
                self.choice_rects.append(cr)
                pygame.draw.rect(surf, (30, 28, 36, 240), cr)
                col_c = HUD_CYAN if i == 0 else (HUD_AMBER_BRIGHT if i == 1 else (255, 130, 108))
                pygame.draw.rect(surf, col_c, cr, 2)
                surf.blit(self.f_sm.render(f"[{i+1}] {tr(clbl)}", True, HUD_WHITE), (cr.x + 16, cr.y + 24))

            # Mini live Ego/LCL meter
            tot = max(1, self.ego_score + self.lcl_score)
            ef = self.ego_score / tot
            surf.blit(self.f_xs.render(f"自我境界 {int(ef*100)}% / LCL同調 {100-int(ef*100)}%", True, (52, 48, 44)), (w // 2 - 110, h - 72))

        else:
            surf.fill((0, 0, 0, 0))
            cone = pygame.Surface((w, h), pygame.SRCALPHA)
            pygame.draw.polygon(cone, (255, 246, 220, 30), [(w // 2 - 48, 0), (w // 2 + 48, 0), (w // 2 + 270, h), (w // 2 - 270, h)])
            surf.blit(cone, (0, 0))
            hdr = self.f_lg.render(tr(st["sub"]), True, HUD_WHITE)
            surf.blit(hdr, (w // 2 - hdr.get_width() // 2, 42))

            self.choice_rects = []
            opts = (
                ("[1] LCL の海へ融け合う（人類補完を受け入れる）", "全4種スキン解放・『血海の終焉』を適用", HUD_AMBER_BRIGHT),
                ("[2] 心の壁を砕き、他者と向き合う（補完を拒絶）", "全4種スキン解放・『第3村の青空』を適用", HUD_CYAN),
            )
            for i, (ot, osb, ocol) in enumerate(opts):
                cr = pygame.Rect(148 + i * 512, h - 134, 472, 92)
                self.choice_rects.append(cr)
                pygame.draw.rect(surf, (14, 12, 22, 232), cr)
                pygame.draw.rect(surf, ocol, cr, 3)
                surf.blit(self.f_sm.render(ot, True, HUD_WHITE), (cr.x + 20, cr.y + 18))
                surf.blit(self.f_xs.render(osb, True, ocol), (cr.x + 20, cr.y + 54))
