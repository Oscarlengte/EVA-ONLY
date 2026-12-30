"""Iconic NERV / MAGI 2D HUD, honeycomb Pattern Blue alerts, sync waveform, and EVA Episode Title Cards."""

from __future__ import annotations

import math
import pygame

from src.combat import CombatScene
from src.config import (
    EVA_UNITS,
    HUD_AMBER,
    HUD_AMBER_BRIGHT,
    HUD_BLACK,
    HUD_CYAN,
    HUD_DARK,
    HUD_GREEN,
    HUD_PANEL_BG,
    HUD_RED,
    HUD_RED_DARK,
    HUD_WHITE,
    LONGINUS_SYNC_REQ,
    WINDOW_HEIGHT,
    WINDOW_WIDTH,
    get_app_root,
)
from src.i18n import get_lang, tr
from src.math3d import project_to_screen


class EvaLocalizedFont:
    """Dual-font Pygame wrapper: switches cleanly between Japanese (Yu Gothic) & Chinese (YaHei) + live tr() on every frame!"""

    def __init__(self, font_ja: pygame.font.Font, font_zh: pygame.font.Font) -> None:
        self._ja = font_ja
        self._zh = font_zh

    @property
    def _active(self) -> pygame.font.Font:
        return self._zh if get_lang() == "zh" else self._ja

    def render(self, text: str | bytes | None, antialias: bool, color, background=None) -> pygame.Surface:
        if isinstance(text, str):
            text = tr(text)
        return self._active.render(text, antialias, color, background)

    def size(self, text: str | bytes) -> tuple[int, int]:
        if isinstance(text, str):
            text = tr(text)
        return self._active.size(text)

    def __getattr__(self, name: str):
        return getattr(self._active, name)


def _pick_sys_font(size: int, direct_files: list[str], fallback_names: list[str], bold: bool) -> pygame.font.Font:
    from pathlib import Path
    for fp in direct_files:
        if Path(fp).exists():
            try:
                f = pygame.font.Font(fp, size)
                if bold:
                    f.set_bold(True)
                return f
            except Exception:
                pass
    for name in fallback_names:
        path = pygame.font.match_font(name, bold=bold)
        if path:
            return pygame.font.Font(path, size)
    return pygame.font.SysFont(None, size, bold=bold)


def load_eva_font(size: int, serif: bool = False, bold: bool = True) -> EvaLocalizedFont:
    """Pick authentic Japanese & Chinese Windows fonts with instant live [L] language switching."""
    ja_files = (
        [r"C:\Windows\Fonts\yumin.ttf", r"C:\Windows\Fonts\msmincho.ttc", r"C:\Windows\Fonts\STSONG.TTF", r"C:\Windows\Fonts\simsun.ttc"]
        if serif
        else [r"C:\Windows\Fonts\YuGothB.ttc", r"C:\Windows\Fonts\YuGothM.ttc", r"C:\Windows\Fonts\msgothic.ttc", r"C:\Windows\Fonts\msyhbd.ttc"]
    )
    zh_files = (
        [r"C:\Windows\Fonts\STSONG.TTF", r"C:\Windows\Fonts\simsun.ttc", r"C:\Windows\Fonts\msyhbd.ttc"]
        if serif
        else [r"C:\Windows\Fonts\msyhbd.ttc", r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf", r"C:\Windows\Fonts\YuGothB.ttc"]
    )
    ja_fb = ["yumincho", "msmincho", "stsong", "simsun"] if serif else ["yugothic", "meiryo", "msgothic", "microsoftyaheiui"]
    zh_fb = ["stsong", "simsun", "microsoftyaheiui"] if serif else ["microsoftyaheiui", "microsoftyahei", "simhei", "yugothic"]
    return EvaLocalizedFont(
        _pick_sys_font(size, ja_files, ja_fb, bold),
        _pick_sys_font(size, zh_files, zh_fb, bold),
    )


def draw_hex_polygon(surface: pygame.Surface, cx: float, cy: float, radius: float, color, width: int = 2) -> None:
    pts = []
    for i in range(6):
        ang = math.radians(60 * i + 30)
        pts.append((cx + math.cos(ang) * radius, cy + math.sin(ang) * radius))
    pygame.draw.polygon(surface, color, pts, width)


def draw_octagon(surface: pygame.Surface, cx: float, cy: float, radius: float, color, width: int = 2) -> None:
    pts = []
    for i in range(8):
        ang = math.radians(45 * i + 22.5)
        pts.append((cx + math.cos(ang) * radius, cy + math.sin(ang) * radius))
    pygame.draw.polygon(surface, color, pts, width)


class NervHUD:
    """Renders crisp EVA / NERV tactical HUD onto a transparent 1280x720 Pygame surface."""

    def __init__(self, width: int = WINDOW_WIDTH, height: int = WINDOW_HEIGHT) -> None:
        self.width = width
        self.height = height
        self.f_xs = load_eva_font(14, serif=False, bold=True)
        self.f_sm = load_eva_font(17, serif=False, bold=True)
        self.f_md = load_eva_font(22, serif=False, bold=True)
        self.f_lg = load_eva_font(34, serif=False, bold=True)
        self.f_timer = load_eva_font(44, serif=False, bold=True)
        self.f_eva_title = load_eva_font(56, serif=True, bold=True)
        self.f_eva_sub = load_eva_font(28, serif=True, bold=True)
        self.f_alert = load_eva_font(42, serif=True, bold=True)
        self._avatar_cache: dict[str, pygame.Surface | None] = {}

    def _get_avatar(self, char_key: str) -> pygame.Surface | None:
        if char_key in self._avatar_cache:
            return self._avatar_cache[char_key]
        p = get_app_root() / "assets" / "galgame" / f"char_{char_key}.png"
        if p.exists():
            try:
                raw = pygame.image.load(str(p)).convert_alpha()
                iw, ih = raw.get_size()
                # Focus cleanly on head/bust portrait crop
                crop_h = min(ih, int(iw * 1.15))
                sub = raw.subsurface(pygame.Rect(0, 0, iw, crop_h))
                thumb = pygame.transform.smoothscale(sub, (74, 74))
                self._avatar_cache[char_key] = thumb
                return thumb
            except Exception:
                pass
        self._avatar_cache[char_key] = None
        return None

    def render_combat_hud(self, surf: pygame.Surface, scene: CombatScene, finisher=None) -> None:
        surf.fill((0, 0, 0, 0))
        w, h = self.width, self.height

        # After 1.15s of watching the 3D Cross Explosion, SLAM into Full-Screen Anime Finisher Cut-In CG ('奥义结算图')!
        if scene.victory and finisher is not None and scene.victory_elapsed >= 1.15:
            cg_map = {
                1: "cg_finisher_eva01",
                2: "cg_finisher_yashima",
                3: "cg_finisher_bardiel_clash",
                4: "cg_finisher_geofront",
                5: "cg_finisher_geofront",
                6: "cg_finisher_fourth_impact",
                7: "cg_finisher_neon_genesis",
            }
            title_map = {
                1: "使 徒 殲 滅",
                2: "ヤ シ マ 作 戦 完 遂",
                3: "侵 蝕 参 号 機 撃 破",
                4: "ロ ン ギ ヌ ス 決 戦",
                5: "中 央 教 条 突 破",
                6: "第 四 の 衝 撃 阻 止",
                7: "NEON GENESIS",
            }
            cg_key = cg_map.get(scene.episode_num, "cg_finisher_eva01")
            fin_title = title_map.get(scene.episode_num, "使 徒 殲 滅")
            if scene.episode_num in (1, 4, 5) and scene.berserk_used and scene.active_unit == "eva01":
                cg_key = "cg_finisher_eva01_god"
                fin_title = "擬 神 化 覚 醒"
            elif scene.episode_num not in (6, 7) and scene.active_unit == "eva08":
                cg_key = "cg_finisher_eva08_wunder"
                fin_title = "八 号 機 殲 滅 完 了"
            rk = scene.style_rank[0] if scene.style_rank[0] in ("SSS", "S", "A") else ("S" if scene.clear_time < 75 else "A")
            finisher.render(
                surf,
                cg_key,
                scene.victory_elapsed - 1.15,
                fin_title,
                f"{scene.spec.name_cn} ({scene.spec.name_en}) 目標沈黙確認  //  [{scene.diff['tag']}]",
                f"撃破タイム: {scene.clear_time:.1f}s    |    最大シンクロ率: {scene.sync_ratio:.0f}%    |    評価: {scene.style_rank[0]}",
                rank=rk,
                hint="画面クリック または [SPACE] で次の話へ",
            )
            return

        # PURE WIDESCREEN ANIME CINEMA FRAME during Execution Close-Up QTE & Slow-Mo Core-Pierce Finisher!
        if scene.qte_active or scene.qte_finisher_timer > 0.0:
            self._draw_qte_overlay(surf, scene)
            return

        # UNIFIED 4-UNIT WIDESCREEN AWAKENING TRANSFORMATION CUTSCENE LETTERBOX!
        if getattr(scene, "awaken_anim_timer", 0.0) > 0.0 and not scene.victory:
            au = getattr(scene, "awaken_anim_unit", scene.active_unit)
            prog = 1.0 - (scene.awaken_anim_timer / max(getattr(scene, "awaken_anim_dur", 1.2), 0.01))
            if au == "eva01":
                bar_c = HUD_RED if prog >= 0.42 else HUD_AMBER_BRIGHT
                t1_s = "EVA-01 擬神化覚醒 // SYNC RATIO 400%!!" if prog >= 0.42 else "WARNING // 神経同調臨界突破..."
                t2_s = "天使光輪展開・光の手具現 ── 拘束具完全解除！！" if prog >= 0.42 else "初号機内部リミッター強制破壊中... A.T.フィールド逆流！！"
            elif au == "eva02":
                bar_c = HUD_GREEN
                t1_s = "裏コード：THE BEAST // 獣化第二形態"
                t2_s = "リミッター全解除 ── 弐号機ビーストモード起動！！"
            elif au == "eva00":
                bar_c = HUD_CYAN
                t1_s = "AEGIS N² PROTOCOL // 零号機 ESVシールド展開"
                t2_s = "ESV重装電磁盾展開・N²爆雷投下シークエンス起動！！"
            else:
                bar_c = (255, 134, 198)
                t1_s = "WILLE OVERLAP // 8号機 双門ガトリング全開"
                t2_s = "オーバーラップ弾幕モード ── 360度全方位掃射解禁！！"
            pygame.draw.rect(surf, (6, 4, 10, 244), (0, 0, w, 66))
            pygame.draw.rect(surf, (6, 4, 10, 244), (0, h - 88, w, 88))
            pygame.draw.line(surf, bar_c, (0, 66), (w, 66), 3)
            pygame.draw.line(surf, bar_c, (0, h - 88), (w, h - 88), 3)
            if au == "eva01" and 0.44 <= prog <= 0.54:
                fa = int(95 * (1.0 - (prog - 0.44) / 0.10))
                fl = pygame.Surface((w, h - 154), pygame.SRCALPHA)
                fl.fill((255, 224, 150, max(0, fa)))
                surf.blit(fl, (0, 66))
            bt1 = self.f_lg.render(t1_s, True, bar_c)
            bt2 = self.f_md.render(t2_s, True, HUD_WHITE)
            surf.blit(bt1, (w // 2 - bt1.get_width() // 2, 11))
            surf.blit(bt2, (w // 2 - bt2.get_width() // 2, h - 60))
            return

        # 0. Camera Perspective Immersion Overlays (4 Piloting Modes + Unit-Specific 1st-Person Entry Plug Visors!)
        if scene.camera_mode == 1 and not scene.victory:
            self._draw_first_person_visor(surf, scene)
        elif scene.camera_mode == 2 and not scene.victory:
            # CAM-02A: 2ND PERSON PILOTING — Front-3/4 Face-to-Face EVA View + Live LCL Entry Plug Pilot Monitor!
            u_col = scene.unit_spec["hud_color"]
            pygame.draw.rect(surf, (10, 8, 18, 130), (0, 0, w, 12))
            pygame.draw.rect(surf, (10, 8, 18, 130), (0, h - 12, w, 12))
            pygame.draw.rect(surf, (*u_col, 120), (8, 8, w - 16, h - 16), width=2)
            cam_tag = self.f_xs.render("CAM-02A // 第二人称・機体正面シンクロ視点  [C]切替", True, u_col)
            cw = cam_tag.get_width() + 24
            pygame.draw.rect(surf, (14, 12, 24, 215), (w // 2 - cw // 2, h - 46, cw, 26))
            pygame.draw.rect(surf, u_col, (w // 2 - cw // 2, h - 46, cw, 26), 1)
            surf.blit(cam_tag, (w // 2 - cam_tag.get_width() // 2, h - 43))
            # Live Entry Plug Pilot Monitor inset (right below Battery panel on top-right!)
            self._draw_pilot_cockpit_monitor(surf, scene)
        elif scene.camera_mode == 3 and not scene.victory:
            # CAM-02B: 2ND PERSON ANGEL'S EYE — Cinema Scope Frame watching YOUR EVA from the Boss Angel's shoulder!
            pygame.draw.rect(surf, (10, 4, 14, 155), (0, 0, w, 14))
            pygame.draw.rect(surf, (10, 4, 14, 155), (0, h - 14, w, 14))
            pygame.draw.rect(surf, (255, 58, 92, 135), (8, 8, w - 16, h - 16), width=3)
            cam_tag = self.f_xs.render("CAM-02B // 第二人称・使徒視線カメラ  [C]切替", True, (255, 118, 148))
            cw = cam_tag.get_width() + 24
            pygame.draw.rect(surf, (22, 6, 16, 215), (w // 2 - cw // 2, h - 46, cw, 26))
            pygame.draw.rect(surf, (255, 72, 108), (w // 2 - cw // 2, h - 46, cw, 26), 1)
            surf.blit(cam_tag, (w // 2 - cam_tag.get_width() // 2, h - 43))

        # 1. Hurt / Berserk / Low-Battery Screen Vignette
        if scene.hurt_flash > 0.05:
            a = int(min(130, scene.hurt_flash * 140))
            border = pygame.Surface((w, h), pygame.SRCALPHA)
            pygame.draw.rect(border, (255, 24, 32, a), (0, 0, w, h), width=26)
            surf.blit(border, (0, 0))

        if scene.berserk_active or scene.beast_mode:
            pulse = 0.5 + 0.5 * math.sin(scene.elapsed * 14.0)
            col_b = (42, 255, 118, int(90 + 80 * pulse)) if scene.beast_mode else (255, 28, 42, int(85 + 75 * pulse))
            pygame.draw.rect(surf, col_b, (0, 0, w, h), width=14)

        # 1b. Bullet-Time Slow-Motion Vignette & Radial Anime Speedlines + Golden Parry Shockwave + Attack Flash Telegraph!
        if getattr(scene, "slowmo_timer", 0.0) > 0.0 and not scene.victory:
            self._draw_slowmo_overlay(surf, scene)
        if getattr(scene, "parry_flash_timer", 0.0) > 0.0 and not scene.victory:
            self._draw_parry_shockwave(surf, scene)
        if getattr(scene, "attack_flash_timer", 0.0) > 0.0 and not scene.victory:
            self._draw_attack_flash(surf, scene)
        tf = getattr(scene, "tomori_flash_alpha", 0.0)
        if tf > 0.01 and not scene.victory:
            fl_t = pygame.Surface((w, h), pygame.SRCALPHA)
            fl_t.fill((255, 255, 245, int(min(0.65, tf) * 255)))
            surf.blit(fl_t, (0, 0))

        # Hand-Tear A.T. Field Execution QTE Ready Prompt (active QTE modal renders last for 100% visibility!)
        if scene.qte_ready and not scene.qte_active and not scene.victory:
            qp = self.f_md.render("[X] A.T.フィールド直接引裂きフィニッシュ発動!!", True, HUD_AMBER_BRIGHT if int(scene.elapsed * 8) % 2 == 0 else HUD_RED)
            qw = qp.get_width() + 36
            pygame.draw.rect(surf, (38, 10, 14, 232), (w // 2 - qw // 2, h // 2 + 125, qw, 42))
            pygame.draw.rect(surf, HUD_AMBER_BRIGHT, (w // 2 - qw // 2, h // 2 + 125, qw, 42), 2)
            surf.blit(qp, (w // 2 - qp.get_width() // 2, h // 2 + 132))

        # 2. Corner NERV Tactical Frame Brackets
        bracket_col = HUD_RED if (scene.berserk_active or (not scene.umbilical_attached and scene.battery < 20)) else HUD_AMBER
        for x0, y0, dx, dy in ((18, 18, 1, 1), (w - 18, 18, -1, 1), (18, h - 18, 1, -1), (w - 18, h - 18, -1, -1)):
            pygame.draw.line(surf, (*bracket_col, 210), (x0, y0), (x0 + dx * 48, y0), 3)
            pygame.draw.line(surf, (*bracket_col, 210), (x0, y0), (x0, y0 + dy * 36), 3)

        # 3. TOP CENTER: Angel Boss Bar + A.T. Field Bar
        self._draw_angel_bar(surf, scene)

        # 4. TOP RIGHT: Iconic EVA Internal Battery / Umbilical Power Clock
        self._draw_battery_panel(surf, scene)

        # 5. TOP LEFT: MAGI System Status + Sync Ratio ECG Waveform
        self._draw_sync_and_magi_panel(surf, scene)

        # 6. BOTTOM LEFT: EVA-01 HP, A.T. Field Energy & Weapons Panel
        self._draw_player_status(surf, scene)

        # 7. BOTTOM RIGHT: Controls Quick Guide & Buff Badges + Right-Side Style Combo Rank Gauge!
        self._draw_controls_panel(surf, scene)
        if scene.combo_count > 0 or scene.style_score > 60.0:
            self._draw_style_rank(surf, scene)

        # 8. 3D Projected Angel Lock-On Diamond Reticle + Interactive Battlefield Gimmick Markers + Sniper Scope!
        if scene.sniper_zoom > 0.15:
            self._draw_positron_sniper_scope(surf, scene)
        if not scene.victory:
            self._draw_target_reticle(surf, scene)
            for tr in getattr(scene, "n2_traps", ()):
                if tr.armed:
                    pr = project_to_screen(tr.pos + (0.0, 4.2, 0.0), scene.view_mat, scene.proj_mat, w, h)
                    if pr and 12 < pr[0] < w - 12 and 24 < pr[1] < h - 24:
                        t_n2 = self.f_xs.render("[射撃/誘導] N2地雷", True, HUD_AMBER_BRIGHT)
                        tx = max(14, min(w - t_n2.get_width() - 14, int(pr[0]) - t_n2.get_width() // 2))
                        surf.blit(t_n2, (tx, int(pr[1]) - 10))
            if not getattr(scene, "power_well_used", True) and hasattr(scene, "power_well_pos"):
                pr = project_to_screen(scene.power_well_pos + (0.0, 4.0, 0.0), scene.view_mat, scene.proj_mat, w, h)
                if pr and 12 < pr[0] < w - 12 and 24 < pr[1] < h - 24:
                    t_pw = self.f_xs.render("[予備電源ソケット +45s]", True, HUD_GREEN)
                    tx = max(14, min(w - t_pw.get_width() - 14, int(pr[0]) - t_pw.get_width() // 2))
                    surf.blit(t_pw, (tx, int(pr[1]) - 10))
            if getattr(scene, "on_high_ground", False):
                hg = self.f_xs.render("高台狙撃陣地 // 射撃威力 +25%", True, HUD_CYAN)
                pygame.draw.rect(surf, (10, 22, 34, 215), (26, h - 252, hg.get_width() + 20, 24))
                pygame.draw.rect(surf, HUD_CYAN, (26, h - 252, hg.get_width() + 20, 24), 1)
                surf.blit(hg, (36, h - 249))
            if scene.player_hp <= scene.player_max_hp * 0.38:
                dm = self.f_xs.render("WARNING: 装甲大破（電気スパーク発生）", True, HUD_RED if int(scene.elapsed * 6) % 2 == 0 else HUD_AMBER_BRIGHT)
                pygame.draw.rect(surf, (32, 8, 12, 210), (26, h - 224, dm.get_width() + 18, 22))
                surf.blit(dm, (35, h - 222))

        # 9. Dramatic "PATTERN BLUE" Honeycomb Emergency Banner (start of battle)
        if scene.alert_timer > 0.0:
            self._draw_pattern_blue_alert(surf, scene)

        # 10. Dynamic Tactical Status Banner & Live Second-Person In-Cockpit Radio Comms!
        if scene.radio_timer > 0.0 and scene.alert_timer <= 0.2:
            self._draw_radio_comm(surf, scene)
        if scene.status_banner_timer > 0.0 and scene.alert_timer <= 0.2:
            self._draw_status_banner(surf, scene.status_banner, scene.berserk_active)

        # 11. Victory / Defeat Overlay Stamp
        if scene.victory:
            self._draw_end_stamp(surf, "使 徒 殲 滅", "PATTERN BLUE TERMINATED // TARGET SILENCED", HUD_GREEN)
        elif scene.defeat:
            self._draw_end_stamp(surf, "作 戦 失 敗", scene.defeat_reason, HUD_RED)

    def _draw_angel_bar(self, surf: pygame.Surface, scene: CombatScene) -> None:
        bw = 548
        bx = (self.width - bw) // 2
        by = 18
        panel = pygame.Rect(bx - 14, by - 4, bw + 28, 72)
        pygame.draw.rect(surf, HUD_PANEL_BG, panel)
        pygame.draw.rect(surf, (*HUD_AMBER, 200), panel, 2)

        title_str = (
            f"[{scene.diff['tag']}] {scene.spec.name_cn}"
            if len(scene.spec.name_cn) >= 12
            else f"[{scene.diff['tag']}] {scene.spec.name_cn} ({scene.spec.name_en})"
        )
        lbl = self.f_sm.render(
            title_str,
            True,
            HUD_RED if scene.difficulty == "nightmare" else HUD_AMBER_BRIGHT,
        )
        surf.blit(lbl, (bx, by))

        # Core HP bar (uses difficulty-scaled angel_max_hp!)
        hp_frac = max(0.0, scene.angel_hp / max(scene.angel_max_hp, 1.0))
        pygame.draw.rect(surf, (45, 14, 18, 220), (bx, by + 28, bw, 15))
        pygame.draw.rect(surf, HUD_RED, (bx, by + 28, int(bw * hp_frac), 15))
        pygame.draw.rect(surf, HUD_AMBER, (bx, by + 28, bw, 15), 1)

        # A.T. Field integrity bar (uses difficulty-scaled angel_max_at!)
        at_frac = max(0.0, scene.angel_at / max(scene.angel_max_at, 1.0))
        pygame.draw.rect(surf, (38, 24, 10, 220), (bx, by + 49, bw, 11))
        at_col = HUD_CYAN if scene.episode_num == 2 else HUD_AMBER_BRIGHT
        pygame.draw.rect(surf, at_col, (bx, by + 49, int(bw * at_frac), 11))
        at_txt = self.f_xs.render(
            "A.T.F: NEUTRALIZED" if at_frac <= 0.01 else f"A.T.F: {int(at_frac * 100)}%",
            True,
            HUD_GREEN if at_frac <= 0.01 else HUD_AMBER_BRIGHT,
        )
        surf.blit(at_txt, (bx + bw - at_txt.get_width(), by + 3))

        # Current Battlefield Sector Location Strip (or Sandbox Sub-Boss Bar!) right under Angel Boss Bar
        if scene.sub_boss and scene.sub_boss["alive"]:
            sb = scene.sub_boss
            sb_frac = max(0.0, sb["hp"] / max(sb["max_hp"], 1.0))
            sy = by + 74
            pygame.draw.rect(surf, (22, 10, 18, 215), (bx, sy, bw, 28))
            pygame.draw.rect(surf, (255, 118, 68), (bx, sy, bw, 28), 1)
            pygame.draw.rect(surf, (255, 92, 48), (bx + 2, sy + 16, int((bw - 4) * sb_frac), 10))
            surf.blit(self.f_xs.render(f"第二使徒：{sb['spec'].name_cn}  ({int(sb_frac * 100)}%)", True, HUD_AMBER_BRIGHT), (bx + 6, sy + 1))
        else:
            sec_str = f"作戦領域：{scene.map_spec['name_cn']}"
            sec_col = HUD_CYAN if scene.episode_num == 2 else ((255, 138, 118) if scene.episode_num >= 4 else HUD_AMBER_BRIGHT)
            sec_s = self.f_xs.render(sec_str, True, sec_col)
            sw = sec_s.get_width() + 26
            sx = (self.width - sw) // 2
            sy = by + 74
            pygame.draw.rect(surf, (10, 8, 16, 195), (sx, sy, sw, 23))
            pygame.draw.rect(surf, (*sec_col, 175), (sx, sy, sw, 23), 1)
            surf.blit(sec_s, (sx + 13, sy + 2))

    def _draw_battery_panel(self, surf: pygame.Surface, scene: CombatScene) -> None:
        pw, ph = 278, 104
        px, py = self.width - pw - 26, 22
        is_internal = not scene.umbilical_attached
        critical = is_internal and scene.battery < 20.0
        border_col = HUD_RED if (critical or scene.berserk_active) else (HUD_AMBER if is_internal else HUD_GREEN)

        pygame.draw.rect(surf, HUD_PANEL_BG, (px, py, pw, ph))
        pygame.draw.rect(surf, border_col, (px, py, pw, ph), 2)

        if scene.berserk_active:
            hdr = "POWER: S2 / 活動限界解除"
            t_str = "LIMIT: OFF"
            t_col = HUD_RED
        elif scene.umbilical_attached:
            hdr = "EXTERNAL POWER // 外部電源供給中"
            t_str = self._fmt_eva_clock(scene.battery)
            t_col = HUD_GREEN
        else:
            hdr = "INTERNAL BATTERY // 内部電源切替!"
            t_str = self._fmt_eva_clock(scene.battery)
            t_col = HUD_RED if (critical and int(scene.elapsed * 8) % 2 == 0) else HUD_AMBER_BRIGHT

        surf.blit(self.f_xs.render(hdr, True, border_col), (px + 12, py + 8))
        surf.blit(self.f_timer.render(t_str, True, t_col), (px + 16, py + 28))

        # Power mode badge
        sub = "緑の電源塔へ接近で再接続可能" if (is_internal and not scene.pylon_destroyed) else (
            "電源塔大破！活動限界カウントダウン！" if scene.pylon_destroyed else "ACTIVE LIMIT: NORMAL"
        )
        surf.blit(self.f_xs.render(sub, True, HUD_WHITE), (px + 12, py + 82))

    def _fmt_eva_clock(self, secs: float) -> str:
        s = max(0.0, secs)
        mins = int(s // 60)
        rem = int(s % 60)
        cs = int((s - int(s)) * 100)
        return f"{mins:02d}:{rem:02d}:{cs:02d}"

    def _draw_sync_and_magi_panel(self, surf: pygame.Surface, scene: CombatScene) -> None:
        px, py, pw, ph = 26, 22, 275, 118
        pygame.draw.rect(surf, HUD_PANEL_BG, (px, py, pw, ph))
        col = HUD_RED if scene.berserk_active else HUD_AMBER
        pygame.draw.rect(surf, col, (px, py, pw, ph), 2)

        sync_txt = f"SYNC RATIO: {scene.sync_ratio:5.1f}%"
        surf.blit(self.f_sm.render(sync_txt, True, HUD_RED if scene.berserk_active else HUD_GREEN), (px + 12, py + 8))

        # Live NERV dual-channel sine/harmonics ECG waveform
        wave_rect = pygame.Rect(px + 12, py + 34, pw - 24, 44)
        pygame.draw.rect(surf, (8, 16, 12, 220), wave_rect)
        pygame.draw.rect(surf, (40, 90, 60, 180), wave_rect, 1)

        pts1, pts2 = [], []
        amp = 17.0 if scene.berserk_active else 12.0
        freq = 0.24 if scene.berserk_active else 0.12
        for x in range(0, wave_rect.w, 4):
            phase = x * freq - scene.elapsed * (16.0 if scene.berserk_active else 7.5)
            y1 = wave_rect.centery + math.sin(phase) * amp * math.sin(x * 0.03 + scene.elapsed * 2.0)
            y2 = wave_rect.centery + math.cos(phase * 1.15) * (amp * 0.72)
            pts1.append((wave_rect.x + x, y1))
            pts2.append((wave_rect.x + x, y2))
        if len(pts1) > 1:
            pygame.draw.lines(surf, HUD_RED if scene.berserk_active else HUD_GREEN, False, pts1, 2)
            pygame.draw.lines(surf, HUD_AMBER, False, pts2, 1)

        # MAGI 3-node vote indicator
        magi_y = py + 88
        for i, name in enumerate(("MELCHIOR", "BALTHASAR", "CASPER")):
            rx = px + 12 + i * 86
            c = HUD_RED if scene.berserk_active else HUD_AMBER
            pygame.draw.rect(surf, (*c, 48), (rx, magi_y, 78, 20))
            pygame.draw.rect(surf, c, (rx, magi_y, 78, 20), 1)
            t = self.f_xs.render(name[:6], True, HUD_AMBER_BRIGHT)
            surf.blit(t, (rx + 6, magi_y + 1))

    def _draw_player_status(self, surf: pygame.Surface, scene: CombatScene) -> None:
        # Live 4-Unit Switcher Pills ([1] 初号机 [2] 零号机 [3] 二号机 [4] 八号机) right above status box!
        px = 26
        pill_y = self.height - 208
        for i, uid in enumerate(("eva01", "eva00", "eva02", "eva08")):
            u = EVA_UNITS[uid]
            active = (scene.active_unit == uid)
            rx = px + i * 94
            r = pygame.Rect(rx, pill_y, 90, 30)
            col = u["hud_color"]
            pygame.draw.rect(surf, (24, 18, 32, 232) if active else (12, 10, 18, 175), r)
            pygame.draw.rect(surf, col if active else (95, 90, 105), r, 2 if active else 1)
            lbl = self.f_xs.render(f"[{i + 1}] {u['code'][-2:]}", True, col if active else (165, 160, 172))
            surf.blit(lbl, (rx + 10, pill_y + 5))

        py, pw, ph = self.height - 172, 366, 146
        u_col = scene.unit_spec["hud_color"]
        pygame.draw.rect(surf, HUD_PANEL_BG, (px, py, pw, ph))
        pygame.draw.rect(surf, u_col, (px, py, pw, ph), 2)

        surf.blit(self.f_sm.render(f"{scene.unit_spec['name_cn']} ({scene.unit_spec['pilot']})", True, u_col), (px + 12, py + 7))

        # Armor HP bar
        hp_frac = max(0.0, scene.player_hp / scene.player_max_hp)
        surf.blit(self.f_xs.render(f"ARMOR {int(scene.player_hp):03d}%", True, HUD_WHITE), (px + 12, py + 34))
        pygame.draw.rect(surf, (30, 18, 36, 220), (px + 122, py + 36, 230, 13))
        hp_col = HUD_RED if hp_frac < 0.3 else HUD_GREEN
        pygame.draw.rect(surf, hp_col, (px + 122, py + 36, int(230 * hp_frac), 13))

        # A.T. Field Energy bar
        at_frac = max(0.0, scene.at_energy / max(scene.at_max_energy, 1.0))
        surf.blit(self.f_xs.render(f"A.T.F {int(scene.at_energy):03d}", True, HUD_AMBER_BRIGHT), (px + 12, py + 56))
        pygame.draw.rect(surf, (36, 22, 10, 220), (px + 122, py + 58, 230, 13))
        pygame.draw.rect(surf, u_col if scene.active_unit == "eva00" else HUD_AMBER, (px + 122, py + 58, int(230 * at_frac), 13))

        # Ammo + Berserk
        ammo_txt = (
            "装填中..." if scene.reload_timer > 0.0
            else f"残弾: {scene.rifle_ammo:02d}/{scene.rifle_max_ammo:02d}"
        )
        surf.blit(self.f_xs.render(ammo_txt, True, HUD_WHITE), (px + 12, py + 82))

        if scene.beast_mode:
            b_txt, b_col = f"THE BEAST: {scene.beast_timer:04.1f}s!", HUD_GREEN
        elif scene.berserk_active:
            b_txt, b_col = f"擬神化 400%: {scene.berserk_timer:04.1f}s!", HUD_RED
        elif getattr(scene, "aegis_mode", False):
            b_txt, b_col = f"ESV盾展開: {scene.aegis_timer:04.1f}s!", HUD_CYAN
        elif getattr(scene, "eva08_barrage_mode", False):
            b_txt, b_col = f"双門連射: {scene.eva08_barrage_timer:04.1f}s!", (255, 134, 198)
        elif not scene.berserk_used and (
            (scene.active_unit == "eva01" and scene.sync_ratio >= 100.0)
            or (scene.active_unit != "eva01" and scene.sync_ratio >= 75.0)
        ):
            u_ult = {
                "eva01": "[B] 400% 擬神化覚醒!",
                "eva00": "[B] ESV盾+N2爆雷!",
                "eva02": "[B] 裏コード・獣化!",
                "eva08": "[B] 8号機全弾発射!",
            }
            b_txt = u_ult.get(scene.active_unit, "[B] リミッター解除!")
            b_col = HUD_GREEN if scene.active_unit == "eva02" else (HUD_CYAN if scene.active_unit == "eva00" else ((255, 134, 198) if scene.active_unit == "eva08" else HUD_RED))
        else:
            b_txt, b_col = "専用覚醒ゲージ蓄積中" if not scene.berserk_used else "リミッター作動済", (155, 148, 165)
        surf.blit(self.f_xs.render(b_txt, True, b_col), (px + 145, py + 82))

        # Special Arsenal Status Row: [G] Spear of Longinus + [V] Positron Sniper Rifle!
        if scene.longinus_cd > 0.0:
            l_txt, l_col = f"[G] ロンギヌス再充填 {scene.longinus_cd:04.1f}s", (160, 140, 145)
        elif scene.sync_ratio >= LONGINUS_SYNC_REQ or scene.berserk_active:
            l_txt = "[G] ロンギヌスの槍 準備完了!"
            l_col = HUD_RED if int(scene.elapsed * 5) % 2 == 0 else HUD_AMBER_BRIGHT
        else:
            l_txt, l_col = f"[G] 槍投擲(同調{int(LONGINUS_SYNC_REQ)}%)", (155, 145, 155)

        if scene.sniper_mode:
            v_txt, v_col = "[V] 陽電子狙撃スコープ展開中", HUD_CYAN
        elif scene.positron_cd > 0.0:
            v_txt, v_col = f"[V] 陽電子冷却 {scene.positron_cd:03.1f}s", (130, 155, 170)
        else:
            v_txt, v_col = "[V] 陽電子砲 準備完了", HUD_CYAN

        surf.blit(self.f_xs.render(l_txt, True, l_col), (px + 12, py + 112))
        surf.blit(self.f_xs.render(v_txt, True, v_col), (px + 195, py + 112))

    def _draw_controls_panel(self, surf: pygame.Surface, scene: CombatScene) -> None:
        pw, ph = 374, 150
        px, py = self.width - pw - 26, self.height - ph - 26
        pygame.draw.rect(surf, HUD_PANEL_BG, (px, py, pw, ph))
        pygame.draw.rect(surf, (*HUD_AMBER, 165), (px, py, pw, ph), 1)

        cam_names = ("第三人称", "各機第一人称", "正面第二人称", "使徒視点")
        lines = [
            "WASD 移動 | SPACE 跳躍 | SHIFT 回避時緩 | X A.T.引裂",
            "左クリック 射撃/陽電子 | F プログナイフ | 右/E A.T.弾き",
            "1/2/3/4 初号/零号/弐号/8号機切替 | V 陽電子砲",
            f"G ロンギヌス | B 覚醒/獣化 | C 視点({cam_names[scene.camera_mode]})",
            "R 装填 | TAB 固定 | N 曲切替 | L 言語 | F11 全画面 | M 消音",
        ]
        for i, ln in enumerate(lines):
            surf.blit(self.f_xs.render(ln, True, (226, 214, 198)), (px + 10, py + 8 + i * 22))

        buff_str = f"絆 レイ:{scene.buffs.rei_bond} アスカ:{scene.buffs.asuka_bond} ミサト:{scene.buffs.misato_bond} カヲル:{scene.buffs.kaworu_bond} マリ:{scene.buffs.mari_bond}"
        surf.blit(self.f_xs.render(buff_str, True, HUD_CYAN), (px + 10, py + 122))

    def _draw_style_rank(self, surf: pygame.Surface, scene: CombatScene) -> None:
        rank, tag, col = scene.style_rank
        rx, ry = self.width - 198, 225
        panel = pygame.Rect(rx, ry, 172, 114)
        pygame.draw.rect(surf, (12, 10, 20, 195), panel)
        pygame.draw.rect(surf, (*col, 210), panel, 2)
        rk_s = self.f_timer.render(rank, True, col)
        surf.blit(rk_s, (rx + 14, ry + 4))
        surf.blit(self.f_xs.render(tag, True, HUD_WHITE), (rx + 14, ry + 58))
        hits_s = self.f_sm.render(f"{scene.combo_count} HITS", True, HUD_AMBER_BRIGHT)
        surf.blit(hits_s, (rx + 160 - hits_s.get_width(), ry + 14))
        mult_s = self.f_xs.render(f"DMG ×{scene.style_dmg_mult:.2f}", True, HUD_GREEN)
        surf.blit(mult_s, (rx + 160 - mult_s.get_width(), ry + 38))
        # Decaying combo bar
        frac = max(0.0, min(1.0, scene.combo_timer / 4.6))
        pygame.draw.rect(surf, (28, 24, 38, 220), (rx + 12, ry + 84, 148, 8))
        pygame.draw.rect(surf, col, (rx + 12, ry + 84, int(148 * frac), 8))
        surf.blit(self.f_xs.render("機体切替で連携技発動!", True, HUD_CYAN), (rx + 14, ry + 95))

    def _draw_positron_sniper_scope(self, surf: pygame.Surface, scene: CombatScene) -> None:
        """Authentic NERV MAGI Operation Yashima Optical Sniper Scope & 180,000,000 kW National Power Gauge."""
        w, h = self.width, self.height
        cx, cy = w // 2, h // 2
        z = scene.sniper_zoom

        # Dark tactical optical border framing the sniper aperture
        scope_r = int(285 - (1.0 - z) * 40)
        ov = pygame.Surface((w, h), pygame.SRCALPHA)
        ov.fill((8, 12, 22, int(130 * z)))
        pygame.draw.circle(ov, (0, 0, 0, 0), (cx, cy), scope_r)
        surf.blit(ov, (0, 0))

        # Concentric MAGI optical rings & hexagonal precision reticle
        col = HUD_CYAN if scene.positron_charge > 0.1 else HUD_AMBER
        pygame.draw.circle(surf, (*col, int(210 * z)), (cx, cy), scope_r, 2)
        draw_hex_polygon(surf, cx, cy, scope_r * 0.72, (*col, int(135 * z)), 2)
        draw_octagon(surf, cx, cy, 42, (*HUD_AMBER_BRIGHT, int(220 * z)), 2)
        pygame.draw.line(surf, (*col, 190), (cx - scope_r, cy), (cx - 48, cy), 2)
        pygame.draw.line(surf, (*col, 190), (cx + 48, cy), (cx + scope_r, cy), 2)
        pygame.draw.line(surf, (*col, 190), (cx, cy - scope_r), (cx, cy - 48), 2)
        pygame.draw.line(surf, (*col, 190), (cx, cy + 48), (cx, cy + scope_r), 2)

        # Operation Yashima National Power Grid 180,000,000 kW Charge Gauge!
        kw = int(scene.positron_charge * 180000000)
        hdr = f"ヤシマ作戦 // 全国送電出力: {kw:,} kW"
        hdr_surf = self.f_xs.render(hdr, True, HUD_CYAN if scene.positron_charge > 0.01 else HUD_AMBER_BRIGHT)
        gw = max(400, hdr_surf.get_width() + 24)
        gh = 22
        gx, gy = cx - gw // 2, cy + scope_r - 58
        pygame.draw.rect(surf, (10, 16, 28, 225), (gx - 8, gy - 26, gw + 16, gh + 34))
        pygame.draw.rect(surf, HUD_CYAN, (gx - 8, gy - 26, gw + 16, gh + 34), 2)
        surf.blit(hdr_surf, (cx - hdr_surf.get_width() // 2, gy - 22))
        pygame.draw.rect(surf, (18, 28, 42, 220), (gx, gy, gw, gh))
        fill_col = HUD_WHITE if scene.positron_charge > 0.92 else HUD_CYAN
        pygame.draw.rect(surf, fill_col, (gx, gy, int(gw * scene.positron_charge), gh))
        if scene.positron_charge < 0.05 and scene.positron_cd <= 0.0:
            tip = self.f_xs.render("左クリック長押しで電力充填・離して陽電子砲発射！", True, HUD_AMBER_BRIGHT)
            surf.blit(tip, (cx - tip.get_width() // 2, gy + 26))

    def _draw_target_reticle(self, surf: pygame.Surface, scene: CombatScene) -> None:
        proj = project_to_screen(scene.angel_core_pos, scene.view_mat, scene.proj_mat, self.width, self.height)
        if proj is None:
            return
        sx, sy, depth = proj
        if not (-40 <= sx <= self.width + 40 and -40 <= sy <= self.height + 40):
            return
        r = max(20, min(48, int(920.0 / max(depth, 10.0))))
        col = HUD_GREEN if scene.angel_at <= 0.5 else (HUD_RED if scene.angel_ai_state == "charge_beam" else HUD_AMBER)
        draw_octagon(surf, sx, sy, r, col, 2)
        draw_octagon(surf, sx, sy, r * 0.55, (*col, 175), 1)
        # Crosshair ticks
        pygame.draw.line(surf, col, (sx - r - 10, sy), (sx - r + 4, sy), 2)
        pygame.draw.line(surf, col, (sx + r - 4, sy), (sx + r + 10, sy), 2)
        pygame.draw.line(surf, col, (sx, sy - r - 10), (sx, sy - r + 4), 2)
        pygame.draw.line(surf, col, (sx, sy + r - 4), (sx, sy + r + 10), 2)

        tag = f"LOCK {int(depth)}M" if scene.lock_on else f"{int(depth)}M"
        if scene.neutralizing:
            tag = "A.T.フィールド中和展開中!"
        surf.blit(self.f_xs.render(tag, True, col), (sx + r + 8, sy - 10))

    def _draw_pattern_blue_alert(self, surf: pygame.Surface, scene: CombatScene) -> None:
        # Flashing NERV crimson emergency honeycomb overlay
        w, h = self.width, self.height
        pulse = 0.5 + 0.5 * math.sin(scene.elapsed * 16.0)
        band_h = 152
        cy = h // 2 - band_h // 2

        pygame.draw.rect(surf, (130, 8, 12, int(195 + 45 * pulse)), (0, cy, w, band_h))
        pygame.draw.line(surf, HUD_AMBER_BRIGHT, (0, cy), (w, cy), 4)
        pygame.draw.line(surf, HUD_AMBER_BRIGHT, (0, cy + band_h), (w, cy + band_h), 4)

        # Repeating honeycomb hexagons across the alert band
        for hx in range(40, w, 74):
            draw_hex_polygon(surf, hx, cy + band_h // 2, 34, (255, 110, 30, 95), 2)

        t1 = self.f_alert.render("EMERGENCY // パターン青、使徒です！", True, HUD_AMBER_BRIGHT)
        t2 = self.f_md.render(scene.alert_banner_text, True, HUD_WHITE)
        surf.blit(t1, (w // 2 - t1.get_width() // 2, cy + 28))
        surf.blit(t2, (w // 2 - t2.get_width() // 2, cy + 94))

    def _draw_first_person_visor(self, surf: pygame.Surface, scene: CombatScene) -> None:
        """4 Distinct Unit-Specific First-Person Entry Plug Visors (EVA-01 / EVA-00 / EVA-02+BEAST / EVA-08)!"""
        w, h = self.width, self.height
        cx, cy = w // 2, h // 2
        uid = scene.active_unit
        t = scene.elapsed

        # Shared subtle curved Entry Plug panoramic metallic brow & chin frame
        canopy = pygame.Surface((w, h), pygame.SRCALPHA)
        pygame.draw.polygon(canopy, (8, 6, 14, 150), [(0, 0), (w, 0), (w, 72), (w - 180, 14), (180, 14), (0, 72)])
        pygame.draw.polygon(canopy, (8, 6, 14, 165), [(0, h), (w, h), (w, h - 82), (w - 220, h - 18), (220, h - 18), (0, h - 82)])
        surf.blit(canopy, (0, 0))

        if uid == "eva01":
            # === EVA-01 初号机: NERV 紫绿全息神经同步座舱 + 400% 暴走碎裂红光视野! ===
            col = HUD_RED if scene.berserk_active else (164, 108, 255)
            acc = HUD_RED if scene.berserk_active else HUD_GREEN
            # Curved LCL panoramic structural side ribs & hexagonal entry-plug tiles
            for side in (-1, 1):
                bx = cx + side * 525
                pygame.draw.arc(surf, (*col, 145), (cx - 580, cy - 330, 1160, 660), -0.42 if side > 0 else math.pi - 0.42, 0.42 if side > 0 else math.pi + 0.42, 3)
                for hy in (210, 315, 420):
                    draw_hex_polygon(surf, bx + side * 38, hy, 36, (*acc, 78), 2)
            # Central Synchro-Graph Horizon Wave right across lower-center visor
            pts = [(cx - 210 + i * 12, cy + 165 + int(math.sin(i * 0.45 - t * 9.0) * (16 if scene.berserk_active else 8))) for i in range(36)]
            pygame.draw.lines(surf, (*acc, 160), False, pts, 2)
            # Pitch/horizon attitude brackets
            for dx in (-150, 150):
                pygame.draw.line(surf, (*col, 155), (cx + dx, cy - 64), (cx + dx, cy + 64), 2)
                pygame.draw.line(surf, (*col, 155), (cx + dx, cy), (cx + dx - (18 if dx > 0 else -18), cy), 2)
            if scene.berserk_active:
                # Shattered LCL glass cracks + flashing REJECTED / 400% stamp!
                for x0, y0, x1, y1 in ((0, 140, 210, 280), (210, 280, 150, 390), (w, 170, w - 220, 310), (w - 220, 310, w - 160, 440)):
                    pygame.draw.line(surf, (255, 58, 72, 210), (x0, y0), (x1, y1), 3)
                rej = self.f_lg.render("SYNC 400% // SIGNAL REJECTED", True, HUD_RED)
                surf.blit(rej, (cx - rej.get_width() // 2, 118))
            tag_txt, tag_col = "EVA-01 視界 // 神経同調エントリープラグ  [C]切替", acc

        elif uid == "eva00":
            # === EVA-00 零号机: 蓝白高敏 A.T. 盾相位雷达 & 屋岛精密光学测距仪! ===
            col = HUD_CYAN
            # Concentric polar A.T. Field phase analyzer rings around crosshair
            for rad, w_l in ((265, 2), (185, 1), (112, 2)):
                pygame.draw.circle(surf, (*col, 110), (cx, cy), rad, w_l)
            # Rotating polar radar sweep needle!
            sa = t * 1.9
            pygame.draw.line(surf, (130, 240, 255, 180), (cx, cy), (cx + math.cos(sa) * 265, cy + math.sin(sa) * 265), 2)
            # Tick marks around outer polar ring (every 15 deg)
            for deg in range(0, 360, 15):
                a = math.radians(deg)
                r0 = 250 if deg % 45 == 0 else 258
                pygame.draw.line(surf, (*col, 150), (cx + math.cos(a) * r0, cy + math.sin(a) * r0), (cx + math.cos(a) * 265, cy + math.sin(a) * 265), 2 if deg % 45 == 0 else 1)
            # Side cryogenic & A.T. shield phase readouts
            at_pct = int(scene.angel_at / max(scene.angel_max_at, 1.0) * 100)
            surf.blit(self.f_xs.render(f"A.T. PHASE ANALYZER: {at_pct:03d}%", True, HUD_CYAN), (cx - 255, cy - 220))
            surf.blit(self.f_xs.render(f"COOLANT: -269C // LOCK", True, HUD_WHITE), (cx + 100, cy - 220))
            tag_txt, tag_col = "EVA-00 視界 // A.T.位相レーダー＆ヤシマ光学鏡  [C]切替", HUD_CYAN

        elif uid == "eva02":
            # === EVA-02 二号机: 德制四目红金近战战术目镜 + THE BEAST 兽化断裂拘束器视野! ===
            beast = scene.beast_mode
            col = HUD_GREEN if beast else (255, 76, 68)
            acc = HUD_RED if beast else HUD_AMBER_BRIGHT
            # 4 Iconic Angled Corner Optic Pods mirroring EVA-02's 4 Eyes!
            for idx_e, (ox, oy) in enumerate(((125, 195), (125, 485), (w - 125, 195), (w - 125, 485))):
                draw_octagon(surf, ox, oy, 34, (*col, 150), 2)
                lbl = self.f_xs.render(f"OPT-0{idx_e + 1}", True, acc)
                surf.blit(lbl, (ox - lbl.get_width() // 2, oy - 8))
            # Melee Knife Rangefinder Arc right around center!
            dist_a = float(math.hypot(scene.angel_pos[0] - scene.player_pos[0], scene.angel_pos[2] - scene.player_pos[2]))
            in_knife = dist_a <= 24.0
            pygame.draw.arc(surf, (*(HUD_GREEN if in_knife else acc), 185), (cx - 175, cy - 175, 350, 350), -0.55, 0.55, 4 if in_knife else 2)
            pygame.draw.arc(surf, (*(HUD_GREEN if in_knife else acc), 185), (cx - 175, cy - 175, 350, 350), math.pi - 0.55, math.pi + 0.55, 4 if in_knife else 2)
            k_lbl = self.f_xs.render("KNIFE STRIKE RANGE!!" if in_knife else f"RANGE {dist_a:04.1f}M", True, HUD_GREEN if in_knife else acc)
            surf.blit(k_lbl, (cx - k_lbl.get_width() // 2, cy + 125))
            if beast:
                # Snapped glowing green dorsal limiter rods + feral jagged tunnel fangs!
                for lx in range(cx - 160, cx + 161, 80):
                    pygame.draw.line(surf, HUD_GREEN, (lx, 96), (lx + 14, 136), 4)
                    pygame.draw.circle(surf, HUD_RED, (lx + 14, 136), 7, 2)
                for fx in range(0, w, 120):
                    pygame.draw.polygon(surf, (180, 12, 24, 120), [(fx, 0), (fx + 60, 0), (fx + 30, 44)])
                    pygame.draw.polygon(surf, (180, 12, 24, 120), [(fx, h), (fx + 60, h), (fx + 30, h - 44)])
                bst = self.f_lg.render("CODE: 777 // THE BEAST", True, HUD_GREEN)
                surf.blit(bst, (cx - bst.get_width() // 2, 138))
            tag_txt = "EVA-02 視界 // 裏コード：THE BEAST 獣化視界  [C]切替" if beast else "EVA-02 視界 // ユーロ製四眼近接照準システム  [C]切替"
            tag_col = HUD_GREEN if beast else (255, 102, 92)

        else:
            # === EVA-08 八号机: WILLE 樱粉八目多目标弹道预瞄全息镜! ===
            pink = (255, 134, 198)
            # 8 Iconic miniature octagonal WILLE Optic Eye Pods across upper visor bar!
            for i in range(8):
                ex = cx - 224 + i * 64
                ey = 112 + (8 if i in (0, 7) else (4 if i in (1, 6) else 0))
                draw_octagon(surf, ex, ey, 16, (*pink, 185), 2)
                pygame.draw.circle(surf, HUD_CYAN if int(t * 6 + i) % 3 == 0 else pink, (ex, ey), 4)
            # Twin outer pink holographic ballistic brackets + lead-prediction reticle!
            pygame.draw.circle(surf, (*pink, 125), (cx, cy), 225, 2)
            draw_hex_polygon(surf, cx, cy, 138, (*HUD_CYAN, 110), 2)
            # Live Ballistic Lead-Prediction Circle projected ahead of Angel movement!
            lead_pos = scene.angel_core_pos + (scene.angel_lunge_dir * 7.5 if scene.angel_ai_state == "lunge_dash" else (0.0, 0.0, 0.0))
            pr = project_to_screen(lead_pos, scene.view_mat, scene.proj_mat, w, h)
            if pr is not None:
                lx, ly, _ = pr
                pygame.draw.circle(surf, pink, (int(lx), int(ly)), 18, 2)
                surf.blit(self.f_xs.render("BALLISTIC LEAD", True, pink), (int(lx) + 22, int(ly) - 8))
            tag_txt, tag_col = "EVA-08 視界 // WILLE 八眼弾道予測スコープ  [C]切替", pink

        cam_tag = self.f_xs.render(tag_txt, True, tag_col)
        cw = cam_tag.get_width() + 26
        pygame.draw.rect(surf, (12, 10, 20, 220), (cx - cw // 2, h - 46, cw, 26))
        pygame.draw.rect(surf, tag_col, (cx - cw // 2, h - 46, cw, 26), 1)
        surf.blit(cam_tag, (cx - cam_tag.get_width() // 2, h - 43))

    def _draw_qte_overlay(self, surf: pygame.Surface, scene: CombatScene) -> None:
        """Pure Widescreen Anime Cinema Letterbox Overlay for Stage-1 A.T. Tear Close-Up & Stage-2 Core-Pierce Impact!"""
        w, h = self.width, self.height
        cx = w // 2
        # True cinema 2.35:1 black letterbox bars (leaves 100% of center 3D close-up completely clean!)
        pygame.draw.rect(surf, (6, 4, 10, 248), (0, 0, w, 68))
        pygame.draw.rect(surf, (6, 4, 10, 248), (0, h - 108, w, 108))
        is_beast_q = scene.beast_mode and scene.active_unit == "eva02"
        bar_col = HUD_GREEN if is_beast_q else (HUD_RED if scene.qte_finisher_timer > 0.0 else HUD_AMBER_BRIGHT)
        pygame.draw.line(surf, bar_col, (0, 68), (w, 68), 3)
        pygame.draw.line(surf, bar_col, (0, h - 108), (w, h - 108), 3)

        if scene.qte_finisher_timer > 0.0:
            prog = 1.0 - (scene.qte_finisher_timer / max(scene.qte_finisher_duration, 0.01))
            # Crisp brief anime impact flash strictly inside cinema viewport (keeps black bars razor-sharp!)
            if 0.34 <= prog <= 0.42:
                a = int(92 * (1.0 - (prog - 0.34) / 0.08))
                fl = pygame.Surface((w, h - 176), pygame.SRCALPHA)
                fl.fill((195, 255, 210, max(0, a)) if is_beast_q else (255, 220, 195, max(0, a)))
                surf.blit(fl, (0, 68))
            if is_beast_q:
                hdr = "THE BEAST CLIMAX // 獣化利爪貫通" if prog >= 0.34 else "裏コード：777 // 狂暴突撃！"
                sub = "THE BEAST 利爪完全引裂き ── 使徒S2機関貫通！！" if prog >= 0.34 else "A.T.フィールド食い破り突破！使徒コアへ突貫！"
            else:
                hdr = "EXECUTION CLIMAX // コア貫通" if prog >= 0.34 else "A.T. FIELD SHATTERED // 突撃！"
                sub = "A.T.フィールド完全粉砕 ── 使徒S2機関直撃終結！！" if prog >= 0.34 else "絶対領域引裂き完了！そのまま使徒コアを貫け！"
            t_top = self.f_lg.render(hdr, True, HUD_GREEN if is_beast_q else (HUD_RED if prog >= 0.34 else HUD_AMBER_BRIGHT))
            surf.blit(t_top, (cx - t_top.get_width() // 2, 12))
            t_bot = self.f_md.render(sub, True, HUD_WHITE)
            surf.blit(t_bot, (cx - t_bot.get_width() // 2, h - 68))
            return

        # Stage-1: Hand-Tear A.T. Field Close-Up Title + Mash Bar cleanly housed inside the letterbox bars!
        t1_str = "裏コード：777 // 獣化利爪 A.T.フィールド引裂き！！" if is_beast_q else "A.T.フィールド直接引裂きフィニッシュ！！"
        t1 = self.f_lg.render(t1_str, True, HUD_GREEN if is_beast_q else HUD_AMBER_BRIGHT)
        surf.blit(t1, (cx - t1.get_width() // 2, 12))

        gw, gh = 620, 28
        gx, gy = cx - gw // 2, h - 90
        pygame.draw.rect(surf, (36, 14, 18, 240), (gx, gy, gw, gh))
        fill_col = HUD_GREEN if scene.qte_progress > 0.72 else (HUD_AMBER_BRIGHT if scene.qte_progress > 0.4 else HUD_RED)
        pygame.draw.rect(surf, fill_col, (gx, gy, int(gw * scene.qte_progress), gh))
        pygame.draw.rect(surf, HUD_WHITE, (gx, gy, gw, gh), 2)
        prompt = self.f_md.render(f"[SPACE] / [左クリック] 連打でA.T.フィールドを引き裂け！  残り {scene.qte_timer:.1f}s", True, HUD_WHITE)
        surf.blit(prompt, (cx - prompt.get_width() // 2, h - 52))

    def _draw_pilot_cockpit_monitor(self, surf: pygame.Surface, scene: CombatScene) -> None:
        """Live LCL Entry Plug Pilot Monitor inset shown in 2nd-person piloting camera (CAM-02A)."""
        pw, ph = 278, 92
        px, py = self.width - pw - 26, 134
        u_col = scene.unit_spec["hud_color"]
        pygame.draw.rect(surf, (14, 10, 22, 222), (px, py, pw, ph))
        pygame.draw.rect(surf, u_col, (px, py, pw, ph), 2)
        # Pick active unit's pilot portrait (switches to Q versions after Ep 4!)
        post_q = scene.episode_num >= 5
        pilot_map = {
            "eva01": "kaworu" if post_q else "misato",
            "eva00": "rei_q" if post_q else "rei",
            "eva02": "asuka_q" if post_q else "asuka",
            "eva08": "mari",
        }
        av = self._get_avatar(pilot_map.get(scene.active_unit, "rei"))
        box = pygame.Rect(px + 8, py + 8, 76, 76)
        pygame.draw.rect(surf, (24, 16, 12, 240), box)
        if av is not None:
            surf.blit(av, (box.x + 1, box.y + 1))
        # Subtle glowing orange LCL scanlines across monitor
        for ly in range(box.y + 4, box.bottom, 6):
            pygame.draw.line(surf, (255, 148, 36, 52), (box.x, ly), (box.right, ly), 1)
        pygame.draw.rect(surf, HUD_AMBER, box, 2)
        surf.blit(self.f_xs.render(f"PLUG // {scene.unit_spec['code']}", True, u_col), (px + 94, py + 10))
        surf.blit(self.f_sm.render(f"あなた × {scene.unit_spec['pilot']}", True, HUD_WHITE), (px + 94, py + 32))
        state_lbl = "神経暴走同調 400%!!" if scene.berserk_active else ("A.T.フィールド展開中!" if scene.at_active else f"シンクロ率 {scene.sync_ratio:.0f}%")
        surf.blit(self.f_xs.render(state_lbl, True, HUD_RED if scene.berserk_active else HUD_GREEN), (px + 94, py + 62))

    def _draw_radio_comm(self, surf: pygame.Surface, scene: CombatScene) -> None:
        """Compact NERV/WILLE In-Cockpit Second-Person Radio Transmission card on left flank."""
        px, py, pw, ph = 26, 148, 366, 94
        pygame.draw.rect(surf, (12, 10, 22, 224), (px, py, pw, ph))
        pygame.draw.rect(surf, HUD_CYAN, (px, py, pw, ph), 2)
        av = self._get_avatar(scene.radio_portrait)
        box = pygame.Rect(px + 8, py + 9, 76, 76)
        pygame.draw.rect(surf, (18, 16, 28, 240), box)
        if av is not None:
            surf.blit(av, (box.x + 1, box.y + 1))
        pygame.draw.rect(surf, HUD_AMBER, box, 1)
        surf.blit(self.f_xs.render(f"COMMS // {scene.radio_speaker}", True, HUD_CYAN), (px + 94, py + 8))
        # Wrap radio message cleanly into up to 3 lines
        txt = tr(scene.radio_text)
        lines: list[str] = []
        cur = ""
        for ch in txt:
            if self.f_xs.size(cur + ch)[0] > pw - 106 and cur:
                lines.append(cur)
                cur = ch
            else:
                cur += ch
        if cur:
            lines.append(cur)
        for i, ln in enumerate(lines[:3]):
            surf.blit(self.f_xs.render(ln, True, HUD_WHITE), (px + 94, py + 30 + i * 20))

    def _draw_slowmo_overlay(self, surf: pygame.Surface, scene: CombatScene) -> None:
        """Sleek Witch-Time / Bullet-Time cyan-gold edge vignette & radial anime speedlines during Perfect Dodge/Parry!"""
        w, h = self.width, self.height
        cx, cy = w // 2, h // 2
        is_parry = (getattr(scene, "slowmo_kind", "") == "parry")
        a_scale = min(1.0, scene.slowmo_timer / 0.35)
        edge_col = (255, 208, 68) if is_parry else (72, 224, 255)
        ov = pygame.Surface((w, h), pygame.SRCALPHA)
        pygame.draw.rect(ov, (*edge_col, int(68 * a_scale)), (0, 0, w, h), width=28)
        pygame.draw.rect(ov, (*edge_col, int(145 * a_scale)), (0, 0, w, h), width=6)
        # 16 Crisp radial anime speedlines around screen corners (never obstructing center combat!)
        for i in range(16):
            ang = i * (math.tau / 16.0) + scene.elapsed * 0.45
            ca, sa = math.cos(ang), math.sin(ang)
            p0 = (cx + ca * 440, cy + sa * 285)
            p1 = (cx + ca * 760, cy + sa * 480)
            pygame.draw.line(ov, (*edge_col, int(135 * a_scale)), p0, p1, 3 if i % 2 == 0 else 2)
        surf.blit(ov, (0, 0))
        tag = "PERFECT PARRY // 完全弾き・反撃の好機！" if is_parry else "BULLET TIME // 限界回避スロー展開！"
        ts = self.f_sm.render(tag, True, edge_col)
        tw = ts.get_width() + 28
        pygame.draw.rect(surf, (10, 14, 24, int(210 * a_scale)), (cx - tw // 2, 152, tw, 30))
        pygame.draw.rect(surf, edge_col, (cx - tw // 2, 152, tw, 30), 2)
        surf.blit(ts, (cx - ts.get_width() // 2, 156))

    def _draw_parry_shockwave(self, surf: pygame.Surface, scene: CombatScene) -> None:
        """Blazing expanding golden octagonal A.T. Parry impact ripple centered on the deflected strike!"""
        w, h = self.width, self.height
        prog = 1.0 - (scene.parry_flash_timer / 0.55)
        pr = project_to_screen(scene.parry_flash_pos, scene.view_mat, scene.proj_mat, w, h)
        cx, cy = (int(pr[0]), int(pr[1])) if pr is not None else (w // 2, h // 2)
        r_out = 36 + prog * 210
        a = max(0, int(235 * (1.0 - prog)))
        ov = pygame.Surface((w, h), pygame.SRCALPHA)
        draw_octagon(ov, cx, cy, r_out, (255, 224, 92, a), 5)
        draw_octagon(ov, cx, cy, r_out * 0.72, (255, 255, 230, a), 3)
        surf.blit(ov, (0, 0))

    def _draw_attack_flash(self, surf: pygame.Surface, scene: CombatScene) -> None:
        """Unmistakable Anime 4-Point Crimson-Gold Attack Glint Star Telegraph + Parry/Dodge Prompt!"""
        w, h = self.width, self.height
        prog = 1.0 - (scene.attack_flash_timer / 0.48)
        pr = project_to_screen(scene.attack_flash_pos, scene.view_mat, scene.proj_mat, w, h)
        if pr is not None:
            sx = max(80, min(w - 80, int(pr[0])))
            sy = max(120, min(h - 140, int(pr[1])))
        else:
            sx, sy = w // 2, h // 2 - 40
        ov = pygame.Surface((w, h), pygame.SRCALPHA)
        pulse = math.sin(prog * math.pi)
        arm_l = int(34 + 62 * pulse)
        arm_w = int(9 + 8 * pulse)
        # Outer crimson-gold 4-point diamond star glint + bright white core star!
        outer_pts = [
            (sx, sy - arm_l), (sx + arm_w, sy - arm_w),
            (sx + arm_l, sy), (sx + arm_w, sy + arm_w),
            (sx, sy + arm_l), (sx - arm_w, sy + arm_w),
            (sx - arm_l, sy), (sx - arm_w, sy - arm_w),
        ]
        inner_l = int(arm_l * 0.58)
        inner_w = max(4, arm_w // 2)
        inner_pts = [
            (sx, sy - inner_l), (sx + inner_w, sy - inner_w),
            (sx + inner_l, sy), (sx + inner_w, sy + inner_w),
            (sx, sy + inner_l), (sx - inner_w, sy + inner_w),
            (sx - inner_l, sy), (sx - inner_w, sy - inner_w),
        ]
        pygame.draw.circle(ov, (255, 62, 48, int(190 * pulse)), (sx, sy), int(26 + 44 * prog), 3)
        pygame.draw.polygon(ov, (255, 192, 44, int(235 * pulse)), outer_pts)
        pygame.draw.polygon(ov, (255, 255, 240, int(250 * pulse)), inner_pts)
        surf.blit(ov, (0, 0))
        tip = self.f_sm.render("[!] 閃光予兆：右クリック 完全弾き  /  SHIFT 限界回避スロー!", True, HUD_AMBER_BRIGHT)
        tw = tip.get_width() + 28
        tx = w // 2 - tw // 2
        ty = h // 2 + 174
        pygame.draw.rect(surf, (46, 12, 14, 224), (tx, ty, tw, 32))
        pygame.draw.rect(surf, HUD_RED, (tx, ty, tw, 32), 2)
        surf.blit(tip, (tx + 14, ty + 5))

    def _draw_status_banner(self, surf: pygame.Surface, text: str, berserk: bool) -> None:
        t = self.f_md.render(text, True, HUD_WHITE)
        bw = t.get_width() + 48
        bx = self.width // 2 - bw // 2
        by = 104
        bg = (155, 12, 22, 215) if berserk else (20, 14, 24, 215)
        border = HUD_RED if berserk else HUD_AMBER
        pygame.draw.rect(surf, bg, (bx, by, bw, 42))
        pygame.draw.rect(surf, border, (bx, by, bw, 42), 2)
        surf.blit(t, (bx + 24, by + 7))

    def _draw_end_stamp(self, surf: pygame.Surface, title: str, sub: str, color) -> None:
        w, h = self.width, self.height
        pygame.draw.rect(surf, (0, 0, 0, 170), (0, h // 2 - 92, w, 184))
        pygame.draw.line(surf, color, (0, h // 2 - 92), (w, h // 2 - 92), 4)
        pygame.draw.line(surf, color, (0, h // 2 + 92), (w, h // 2 + 92), 4)
        t1 = self.f_eva_title.render(title, True, color)
        t2 = self.f_md.render(sub, True, HUD_WHITE)
        surf.blit(t1, (w // 2 - t1.get_width() // 2, h // 2 - 64))
        surf.blit(t2, (w // 2 - t2.get_width() // 2, h // 2 + 28))

    def render_episode_title_card(
        self,
        surf: pygame.Surface,
        ep_label: str,
        cn_title: str,
        en_title: str,
        progress: float,
    ) -> None:
        """Classic Gainax Evangelion stark black-and-white heavy Mincho/Songti episode title card!"""
        surf.fill((0, 0, 0, 255))
        alpha = int(255 * min(1.0, progress * 3.0))

        # Classic EVA asymmetric high-impact typography layout
        t_ep = self.f_eva_sub.render(ep_label, True, (240, 240, 236))
        t_cn = self.f_eva_title.render(cn_title, True, (255, 255, 255))
        t_en = self.f_md.render(en_title, True, (215, 210, 200))

        # Thin horizontal white hairline rule
        card = pygame.Surface((self.width, self.height), pygame.SRCALPHA)
        card.blit(t_ep, (130, 195))
        card.blit(t_cn, (130, 260))
        pygame.draw.line(card, (255, 255, 255, 190), (130, 355), (self.width - 130, 355), 2)
        card.blit(t_en, (self.width - 130 - t_en.get_width(), 382))

        hint = self.f_xs.render("PRESS SPACE OR CLICK TO CONTINUE", True, (130, 130, 135))
        card.blit(hint, (self.width - 130 - hint.get_width(), self.height - 62))
        card.set_alpha(alpha)
        surf.blit(card, (0, 0))
