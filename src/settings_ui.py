"""Interactive NERV System Settings Terminal: Volume Sliders (BGM/SFX/Voice), Mouse Sensitivity, Bloom/Shadows/Hitstop & Gamepad Status."""

from __future__ import annotations

import pygame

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
from src.hud import draw_hex_polygon, load_eva_font
from src.i18n import get_lang, set_lang


class SettingsUI:
    """Renders and edits live audio, graphics, sensitivity, and controller settings."""

    def __init__(self, archive, sound, renderer, on_apply_cb=None) -> None:
        self.archive = archive
        self.sound = sound
        self.renderer = renderer
        self.on_apply_cb = on_apply_cb
        self.cfg = dict(archive.get_settings())
        self.cfg["language"] = get_lang()
        self.closed = False
        self.dragging_key: str | None = None

        self.slider_rects: dict[str, tuple[pygame.Rect, float, float]] = {}
        self.toggle_rects: dict[str, pygame.Rect] = {}
        self.back_rect = pygame.Rect(WINDOW_WIDTH - 210, 22, 180, 42)
        self.reset_rect = pygame.Rect(WINDOW_WIDTH - 410, 22, 184, 42)
        self.test_vo_rect = pygame.Rect(820, 266, 220, 38)
        self.lang_rect = pygame.Rect(820, 208, 220, 42)
        self.skin_rect = pygame.Rect(820, 316, 220, 38)

        self.f_title = load_eva_font(30, serif=True, bold=True)
        self.f_md = load_eva_font(20, serif=False, bold=True)
        self.f_sm = load_eva_font(16, serif=False, bold=True)
        self.f_xs = load_eva_font(14, serif=False, bold=True)

    def _apply_live(self) -> None:
        self.archive.update_settings(**self.cfg)
        set_lang(self.cfg.get("language", "ja"))
        self.sound.apply_volumes(
            self.cfg.get("bgm_vol", 0.72),
            self.cfg.get("sfx_vol", 0.85),
            self.cfg.get("voice_vol", 0.90),
        )
        self.renderer.bloom_enabled = bool(self.cfg.get("bloom", True))
        self.renderer.shadows_enabled = bool(self.cfg.get("shadows", True))
        if self.on_apply_cb:
            self.on_apply_cb(self.cfg)

    def _set_slider_from_x(self, key: str, mx: int) -> None:
        rect, vmin, vmax = self.slider_rects[key]
        t = max(0.0, min(1.0, (mx - rect.x) / max(rect.w, 1)))
        self.cfg[key] = round(vmin + t * (vmax - vmin), 2)
        self._apply_live()

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                self.closed = True
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            self.dragging_key = None
        elif event.type == pygame.MOUSEMOTION and self.dragging_key:
            self._set_slider_from_x(self.dragging_key, event.pos[0])
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            mx, my = event.pos
            if self.back_rect.collidepoint(mx, my):
                self.sound.play("vn_choice", 0.05)
                self.closed = True
                return
            if self.reset_rect.collidepoint(mx, my):
                self.cfg = {
                    "bgm_vol": 0.72, "sfx_vol": 0.85, "voice_vol": 0.90,
                    "mouse_sens": 1.0, "bloom": True, "shadows": True, "hitstop": True,
                    "language": "ja",
                }
                self._apply_live()
                self.sound.play("vn_choice", 0.05)
                return
            if self.lang_rect.collidepoint(mx, my):
                self.cfg["language"] = "zh" if self.cfg.get("language", "ja") == "ja" else "ja"
                self._apply_live()
                self.sound.play("vn_choice", 0.05)
                return
            if self.test_vo_rect.collidepoint(mx, my):
                self.sound.play_voice("vo_pattern_blue", 0.1)
                return
            if self.skin_rect.collidepoint(mx, my):
                ul = self.archive.get_unlocked_skins()
                if len(ul) > 1:
                    cur = self.archive.get_menu_skin()
                    nxt = ul[(ul.index(cur) + 1) % len(ul)]
                    self.archive.set_menu_skin(nxt)
                    self.sound.play("unit_switch", 0.05)
                else:
                    self.sound.play("tv_click", 0.05)
                return
            for k, (r, _lo, _hi) in self.slider_rects.items():
                hit = r.inflate(16, 18)
                if hit.collidepoint(mx, my):
                    self.dragging_key = k
                    self._set_slider_from_x(k, mx)
                    return
            for k, r in self.toggle_rects.items():
                if r.collidepoint(mx, my):
                    if k == "ahoge_mode":
                        if self.archive.is_ahoge_unlocked():
                            nv = not self.archive.is_ahoge_enabled()
                            self.archive.set_ahoge_enabled(nv)
                            from src.meshes import set_ahoge_filter
                            set_ahoge_filter(nv)
                            self.sound.play("vn_choice", 0.05)
                        else:
                            self.sound.play("tv_click", 0.05)
                    else:
                        self.cfg[k] = not bool(self.cfg.get(k, True))
                        self._apply_live()
                        self.sound.play("vn_choice", 0.05)
                    return

    def render(self, surf: pygame.Surface, gamepad_name: str = "") -> None:
        w, h = WINDOW_WIDTH, WINDOW_HEIGHT
        surf.fill((10, 8, 18, 255))

        pygame.draw.rect(surf, (18, 12, 26, 242), (0, 0, w, 84))
        pygame.draw.line(surf, HUD_AMBER, (0, 84), (w, 84), 3)
        draw_hex_polygon(surf, 52, 42, 22, HUD_CYAN, 2)
        surf.blit(self.f_title.render("NERV システム設定端末 // SYSTEM SETTINGS", True, HUD_AMBER_BRIGHT), (90, 22))

        for r, txt, col in (
            (self.reset_rect, "初期設定に戻す", HUD_AMBER),
            (self.back_rect, "保存して戻る [ESC]", HUD_RED),
        ):
            pygame.draw.rect(surf, (38, 18, 26, 230), r)
            pygame.draw.rect(surf, col, r, 2)
            t = self.f_sm.render(txt, True, HUD_WHITE)
            surf.blit(t, (r.centerx - t.get_width() // 2, r.y + 10))

        # Section 1: Audio & Sensitivity Sliders (Left/Full upper box)
        box1 = pygame.Rect(46, 108, w - 92, 286)
        pygame.draw.rect(surf, (15, 13, 26, 232), box1)
        pygame.draw.rect(surf, HUD_CYAN, box1, 2)
        surf.blit(self.f_md.render("音響ミキサー ＆ 視点感度（ドラッグで即時反映）", True, HUD_CYAN), (box1.x + 24, box1.y + 14))

        sliders = [
            ("bgm_vol", "BGM（原作サントラ）音量", 0.0, 1.0, lambda v: f"{int(v * 100)}%", HUD_AMBER_BRIGHT),
            ("sfx_vol", "武装・戦闘SE 音量", 0.0, 1.0, lambda v: f"{int(v * 100)}%", HUD_GREEN),
            ("voice_vol", "NERV 作戦無線ボイス音量", 0.0, 1.0, lambda v: f"{int(v * 100)}%", HUD_CYAN),
            ("mouse_sens", "マウス視点感度倍率", 0.4, 2.2, lambda v: f"{v:.2f}x", (255, 134, 198)),
        ]
        self.slider_rects = {}
        for i, (k, lbl, lo, hi, fmt, col) in enumerate(sliders):
            ry = box1.y + 62 + i * 54
            surf.blit(self.f_sm.render(lbl, True, HUD_WHITE), (box1.x + 28, ry + 4))
            sr = pygame.Rect(box1.x + 310, ry + 10, 410, 14)
            self.slider_rects[k] = (sr, lo, hi)
            val = float(self.cfg.get(k, (lo + hi) * 0.5))
            frac = max(0.0, min(1.0, (val - lo) / max(hi - lo, 1e-4)))
            pygame.draw.rect(surf, (34, 28, 48), sr)
            pygame.draw.rect(surf, col, (sr.x, sr.y, int(sr.w * frac), sr.h))
            pygame.draw.rect(surf, HUD_WHITE, sr, 1)
            kx = sr.x + int(sr.w * frac)
            pygame.draw.circle(surf, HUD_WHITE, (kx, sr.centery), 10)
            pygame.draw.circle(surf, col, (kx, sr.centery), 6)
            surf.blit(self.f_md.render(fmt(val), True, col), (sr.right + 22, ry))

        # Live Language Toggle Button + Test Voice Button inside upper panel
        self.lang_rect = pygame.Rect(box1.right - 252, box1.y + 92, 224, 46)
        is_zh = (get_lang() == "zh")
        pygame.draw.rect(surf, (24, 58, 42, 236) if is_zh else (36, 26, 54, 236), self.lang_rect)
        pygame.draw.rect(surf, HUD_GREEN if is_zh else HUD_AMBER_BRIGHT, self.lang_rect, 2)
        lt = self.f_sm.render("[L] 言語：简体中文" if is_zh else "[L] 言語：原作日本語", True, HUD_WHITE)
        surf.blit(lt, (self.lang_rect.centerx - lt.get_width() // 2, self.lang_rect.y + 12))
        surf.blit(self.f_xs.render("クリック / [L] で日・中切替", True, (186, 190, 206)), (self.lang_rect.x + 14, self.lang_rect.y - 22))

        self.test_vo_rect = pygame.Rect(box1.right - 252, box1.y + 150, 224, 40)
        pygame.draw.rect(surf, (22, 42, 60, 232), self.test_vo_rect)
        pygame.draw.rect(surf, HUD_CYAN, self.test_vo_rect, 2)
        vt = self.f_sm.render("NERV 無線ボイス試聴", True, HUD_WHITE)
        surf.blit(vt, (self.test_vo_rect.centerx - vt.get_width() // 2, self.test_vo_rect.y + 9))

        sk_labels = {"tokyo3": "第3新東京市", "eoe_sea": "血海の終焉", "village3_sky": "第3村の青空", "misato_ldk": "ミサト宅LDK"}
        cur_sk = sk_labels.get(self.archive.get_menu_skin(), "第3新東京市")
        self.skin_rect = pygame.Rect(box1.right - 252, box1.y + 204, 224, 40)
        pygame.draw.rect(surf, (42, 28, 18, 232), self.skin_rect)
        pygame.draw.rect(surf, HUD_AMBER_BRIGHT, self.skin_rect, 2)
        skt = self.f_xs.render(f"主界面背景: {cur_sk}", True, HUD_WHITE)
        surf.blit(skt, (self.skin_rect.centerx - skt.get_width() // 2, self.skin_rect.y + 11))

        # Section 2: Graphics & Combat Juice Toggles (Bottom Left)
        box2 = pygame.Rect(46, 414, 580, 272)
        pygame.draw.rect(surf, (15, 13, 26, 232), box2)
        pygame.draw.rect(surf, HUD_AMBER, box2, 2)
        surf.blit(self.f_md.render("映像エフェクト ＆ 隠しフィルタ", True, HUD_AMBER_BRIGHT), (box2.x + 24, box2.y + 14))
        toggles = [
            ("bloom", "OpenGL 3.3 ブルーム発光 (Bloom Glow)", "粒子砲・A.T.フィールド・獣化・天使光輪の発光演出"),
            ("shadows", "3D 接地ソフトシャドウ (Soft Shadows)", "エヴァ・使徒・量産機のリアルタイム接地影"),
            ("hitstop", "斬撃・弾きヒットストップ (Hitstop)", "プログナイフ・獣化・ロンギヌス命中時の重厚な硬直演出"),
            ("ahoge_mode", "全員ペンギン呆毛モード (隠し彩蛋)", "高松灯ペンギンLIVEクリアで解放・全機体に呆毛＆赤リボン"),
        ]
        self.toggle_rects = {}
        for i, (k, title, sub) in enumerate(toggles):
            ty = box2.y + 52 + i * 52
            if k == "ahoge_mode":
                ul = self.archive.is_ahoge_unlocked()
                on = self.archive.is_ahoge_enabled()
                btn_txt = ("ON" if on else "OFF") if ul else "LOCKED"
                btn_col = (HUD_GREEN if on else HUD_RED) if ul else (130, 132, 148)
            else:
                on = bool(self.cfg.get(k, True))
                btn_txt = "ON" if on else "OFF"
                btn_col = HUD_GREEN if on else HUD_RED
            btn = pygame.Rect(box2.right - 134, ty + 4, 110, 34)
            self.toggle_rects[k] = btn
            surf.blit(self.f_sm.render(title, True, HUD_WHITE), (box2.x + 24, ty))
            surf.blit(self.f_xs.render(sub, True, (175, 174, 192)), (box2.x + 24, ty + 23))
            pygame.draw.rect(surf, (24, 68, 42, 235) if (btn_txt == "ON") else (46, 22, 28, 230), btn)
            pygame.draw.rect(surf, btn_col, btn, 2)
            bt = self.f_xs.render(btn_txt, True, HUD_WHITE)
            surf.blit(bt, (btn.centerx - bt.get_width() // 2, btn.y + 8))

        # Section 3: Controller / Gamepad Support Panel (Bottom Right)
        box3 = pygame.Rect(652, 414, w - 698, 272)
        pygame.draw.rect(surf, (15, 13, 26, 232), box3)
        pygame.draw.rect(surf, HUD_GREEN if gamepad_name else (110, 108, 128), box3, 2)
        surf.blit(self.f_md.render("Xbox / PlayStation コントローラー対応", True, HUD_GREEN if gamepad_name else HUD_WHITE), (box3.x + 24, box3.y + 16))
        status_s = f"接続中：{gamepad_name[:34]}" if gamepad_name else "未検出（USB / Bluetooth 接続で自動認識）"
        surf.blit(self.f_sm.render(status_s, True, HUD_GREEN if gamepad_name else HUD_AMBER_BRIGHT), (box3.x + 24, box3.y + 52))
        gp_lines = [
            "左スティック：移動    |    右スティック：3D 視点操作",
            "RT：射撃／陽電子砲充填    |    LT：A.T.フィールド展開",
            "A：ジャンプ    |    B：ダッシュ    |    X：ナイフ／コア破壊",
            "Y：各機専用覚醒（擬神化／獣化／ESV盾／双門ガトリング）",
            "LB / RB：機体切替 (1-4)    |    十字キー下：A.T.引裂き [X]",
            "BACK / ビュー：4段階視点切替（各機専用エントリープラグ視界）",
        ]
        for i, ln in enumerate(gp_lines):
            surf.blit(self.f_xs.render(ln, True, (212, 214, 226)), (box3.x + 24, box3.y + 92 + i * 28))
