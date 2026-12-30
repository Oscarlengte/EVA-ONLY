"""Dramatic Anime Finisher Cut-In CG Overlay ('奥义结算图') for All Evangelion Boss Clears & Special Modes."""

from __future__ import annotations

import math
from pathlib import Path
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


# Catalog of Evangelion Anime Finisher Cut-In Artworks (also unlockable in NERV CG Gallery!)
FINISHER_CG_SPECS: dict[str, tuple[str, str, tuple[int, int, int]]] = {
    "cg_finisher_eva01": ("初号機覚醒・十字の閃光", "EVA-01 // TARGET SILENCED", HUD_AMBER_BRIGHT),
    "cg_finisher_yashima": ("ヤシマ作戦・陽電子砲貫通", "OPERATION YASHIMA // COMPLETE", HUD_CYAN),
    "cg_finisher_trinity": ("三機連携・奇跡のキャッチ", "TRINITY INTERCEPT // MIRACLE", HUD_AMBER_BRIGHT),
    "cg_finisher_sync_kick": ("瞬間、心、重ねて・62秒決着", "DANCE LIKE YOU WANT TO WIN!!", (222, 134, 255)),
    "cg_finisher_geofront": ("ロンギヌスの槍・ジオフロント決戦", "GEOFRONT DEFENDED // NERV HQ", HUD_RED),
    "cg_finisher_angel": ("使徒降臨・第3新東京市壊滅", "PATTERN BLUE // DOMINATION", (110, 210, 255)),
    "cg_finisher_fourth_impact": ("フォースインパクト阻止・ガフの扉", "FOURTH IMPACT // DOOR OF GUF", HUD_RED),
    "cg_finisher_neon_genesis": ("エヴァのない世界・NEON GENESIS", "NEON GENESIS // FAREWELL TO ALL EVANGELIONS", HUD_AMBER_BRIGHT),
    "cg_finisher_eoe_beast": ("獣化第二形態・EVA量産機殲滅", "THE BEAST // CODE: 777 — EoE CLIMAX", HUD_RED),
    "cg_finisher_eva01_god": ("擬神化覚醒・シンクロ率400%", "EVA-01 // PSEUDO-EVOLUTION AWAKENING", HUD_RED),
    "cg_finisher_eva08_wunder": ("8号機＆AAAヴンダー・制空殲滅", "EVA-08 & AAA WUNDER // SKY DOMINION", (255, 134, 198)),
    "cg_finisher_bardiel_clash": ("松代の夕闇・侵食参号機撃破", "EPISODE:03 // EVA-01 VS BARDIEL", HUD_AMBER_BRIGHT),
    "cg_village3_rei_smile": ("第3村の笑顔・さようなら、アヤナミ", "VILLAGE-3 // MEMORY COMPLETED", HUD_CYAN),
}


class FinisherOverlay:
    """Renders dramatic full-screen anime Finisher Cut-In Artwork ('奥义图') with flash, speed-lines, Ken Burns zoom & Rank Seal."""

    def __init__(self, assets_dir: Path) -> None:
        self.assets_dir = assets_dir
        self._cache: dict[str, pygame.Surface | None] = {}
        self.f_stamp = load_eva_font(54, serif=True, bold=True)
        self.f_rank = load_eva_font(68, serif=True, bold=True)
        self.f_rank_sm = load_eva_font(42, serif=True, bold=True)
        self.f_md = load_eva_font(24, serif=False, bold=True)
        self.f_sm = load_eva_font(18, serif=False, bold=True)
        self.f_xs = load_eva_font(15, serif=False, bold=True)

    def _get_cg(self, cg_key: str) -> pygame.Surface | None:
        if cg_key in self._cache:
            return self._cache[cg_key]
        for ext in (".png", ".jpg"):
            p = self.assets_dir / f"{cg_key}{ext}"
            if p.exists():
                try:
                    raw = pygame.image.load(str(p)).convert()
                    # Cover-fit slightly larger than 1280x720 so smooth Ken Burns zoom never reveals borders!
                    tw, th = int(WINDOW_WIDTH * 1.10), int(WINDOW_HEIGHT * 1.10)
                    iw, ih = raw.get_size()
                    scale = max(tw / max(iw, 1), th / max(ih, 1))
                    nw, nh = int(iw * scale), int(ih * scale)
                    scaled = pygame.transform.smoothscale(raw, (nw, nh))
                    self._cache[cg_key] = scaled
                    return scaled
                except Exception:
                    pass
        self._cache[cg_key] = None
        return None

    def render(
        self,
        surf: pygame.Surface,
        cg_key: str,
        elapsed: float,
        title_cn: str,
        subtitle: str,
        stats_line: str,
        rank: str = "S",
        hint: str = "画面クリック または [SPACE] / [ESC] で次へ",
    ) -> None:
        """Draw full-screen animated Evangelion Finisher Cut-In CG onto `surf` (1280x720)."""
        w, h = WINDOW_WIDTH, WINDOW_HEIGHT
        t = max(0.0, elapsed)
        spec_title, spec_en, accent = FINISHER_CG_SPECS.get(cg_key, (title_cn, "MISSION COMPLETE", HUD_AMBER_BRIGHT))

        # 1. Full-Screen Anime Finisher Artwork with Dramatic Ken Burns Zoom & Diagonal Cut-In Reveal!
        img = self._get_cg(cg_key)
        if img is None:
            # Graceful fallback to existing bg_eva_cage if asset not yet on disk
            img = self._get_cg("bg_eva_cage")

        if img is not None:
            # Smooth zoom from 1.09x -> 1.00x over first 1.6s, then gentle drift
            zoom_p = max(0.0, 1.0 - min(1.0, t / 1.6))
            extra_s = 1.0 + 0.08 * (zoom_p ** 2) + 0.025 * math.sin(min(t, 6.0) * 0.45)
            iw, ih = img.get_size()
            sw = max(w, int(w * extra_s))
            sh = max(h, int(h * extra_s))
            if sw != iw or sh != ih:
                view = pygame.transform.smoothscale(img, (sw, sh))
            else:
                view = img
            ox = (w - sw) // 2
            oy = (h - sh) // 2
            # Fade artwork smoothly in over 0.22s behind the initial white-gold impact flash
            alpha = int(min(255, (t / 0.22) * 255))
            if alpha < 255:
                v2 = view.copy()
                v2.set_alpha(alpha)
                surf.blit(v2, (ox, oy))
            else:
                surf.blit(view, (ox, oy))
        else:
            ov = pygame.Surface((w, h), pygame.SRCALPHA)
            ov.fill((10, 6, 18, 225))
            surf.blit(ov, (0, 0))

        # 2. Diagonal Anime Speed-Line Framing + Top/Bottom Cinema Letterbox Bars (keeps center artwork 100% clear!)
        bar_top = pygame.Surface((w, 92), pygame.SRCALPHA)
        bar_top.fill((8, 5, 14, 198))
        surf.blit(bar_top, (0, 0))
        pygame.draw.line(surf, accent, (0, 92), (w, 92), 3)

        bar_bot = pygame.Surface((w, 128), pygame.SRCALPHA)
        bar_bot.fill((8, 5, 14, 212))
        surf.blit(bar_bot, (0, h - 128))
        pygame.draw.line(surf, accent, (0, h - 128), (w, h - 128), 3)

        # Dynamic anime speed-line streaks slashing across outer corners
        for i in range(10):
            ang = math.radians(-18 + i * 4.0)
            y0 = 100 + i * 48
            lx = int(140 + 40 * math.sin(t * 6.0 + i))
            pygame.draw.line(surf, (*accent, 75), (0, y0), (lx, int(y0 + math.tan(ang) * lx)), 2)
            pygame.draw.line(surf, (*accent, 75), (w, y0), (w - lx, int(y0 - math.tan(ang) * lx)), 2)

        # 3. Top-Left Iconic EVA Heavy Mincho Finisher Title Stamp!
        slide = int(max(0.0, 1.0 - min(1.0, max(0.0, t - 0.12) / 0.28)) ** 2 * 180)
        draw_hex_polygon(surf, 52 - slide, 46, 22, HUD_RED, 3)
        t_main = self.f_stamp.render(title_cn or spec_title, True, HUD_WHITE)
        surf.blit(t_main, (92 - slide, 8))
        t_sub = self.f_xs.render(f"{spec_en}   //   {subtitle}", True, accent)
        surf.blit(t_sub, (96 - slide, 68))

        # 4. Top-Right Glowing Rank Seal Stamp (SSS / S / A / B) with slam-in scale pulse!
        if rank and t > 0.28:
            slam = max(0.0, 1.0 - min(1.0, (t - 0.28) / 0.22))
            rc = (255, 76, 122) if rank == "SSS" else (HUD_AMBER_BRIGHT if rank == "S" else (HUD_CYAN if rank == "A" else HUD_GREEN))
            rx, ry = w - 128, 152
            seal_r = int(56 + slam * 34)
            seal_bg = pygame.Surface((seal_r * 2 + 12, seal_r * 2 + 12), pygame.SRCALPHA)
            pygame.draw.circle(seal_bg, (10, 6, 18, 215), (seal_r + 6, seal_r + 6), seal_r)
            surf.blit(seal_bg, (rx - seal_r - 6, ry - seal_r - 6))
            draw_hex_polygon(surf, rx, ry, seal_r, rc, 4)
            draw_hex_polygon(surf, rx, ry, int(seal_r * 0.82), HUD_WHITE, 2)
            rs = (self.f_rank_sm if len(rank) >= 2 else self.f_rank).render(rank, True, rc)
            surf.blit(rs, (rx - rs.get_width() // 2, ry - rs.get_height() // 2 - 2))
            rl = self.f_xs.render("EVALUATION", True, HUD_WHITE)
            surf.blit(rl, (rx - rl.get_width() // 2, ry + seal_r + 6))

        # 5. Bottom NERV Battle Summary Telemetry Strip
        st_s = self.f_md.render(stats_line, True, HUD_WHITE)
        surf.blit(st_s, (w // 2 - st_s.get_width() // 2, h - 104))
        ht_s = self.f_sm.render(hint, True, HUD_AMBER_BRIGHT if int(t * 3.0) % 2 == 0 else HUD_CYAN)
        surf.blit(ht_s, (w // 2 - ht_s.get_width() // 2, h - 52))

        # 6. Initial Blinding Impact Flash (t = 0.0 .. 0.35s)
        if t < 0.35:
            fa = int((1.0 - t / 0.35) ** 1.6 * 235)
            fl = pygame.Surface((w, h), pygame.SRCALPHA)
            fl.fill((255, 248, 232, fa))
            surf.blit(fl, (0, 0))
