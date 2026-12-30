"""Interactive 4-tab NERV Archive & Gallery Terminal (Endings, Angels, EVA Arsenal & Lifetime Stats, CG Gallery)."""

from __future__ import annotations

from pathlib import Path
import pygame

from src.config import (
    EVA_UNITS,
    HUD_AMBER,
    HUD_AMBER_BRIGHT,
    HUD_CYAN,
    HUD_GREEN,
    HUD_PANEL_BG,
    HUD_RED,
    HUD_WHITE,
    WINDOW_HEIGHT,
    WINDOW_WIDTH,
)
from src.hud import draw_hex_polygon, load_eva_font
from src.save_sys import ENDING_CATALOG, SaveArchiveManager


CG_CATALOG = [
    ("cg_finisher_eva01", "奥義CG ①：初号機覚醒・十字の閃光（第壱話クリア）", "finisher"),
    ("cg_finisher_yashima", "奥義CG ②：ヤシマ作戦・陽電子砲貫通（ラミエル撃破）", "finisher"),
    ("cg_finisher_trinity", "奥義CG ③：三機連携・奇跡のキャッチ（サハクィエル撃破）", "finisher"),
    ("cg_finisher_sync_kick", "奥義CG ④：瞬間、心、重ねて・62秒決着（イスラフェル撃破）", "finisher"),
    ("cg_finisher_geofront", "奥義CG ⑤：ロンギヌスの槍・ジオフロント決戦（ゼルエル撃破）", "finisher"),
    ("cg_finisher_fourth_impact", "奥義CG ⑥：フォースインパクト・第13号機とガフの扉（第六話）", "finisher"),
    ("cg_finisher_neon_genesis", "奥義CG ⑦：NEON GENESIS・エヴァのない世界（最終話）", "finisher"),
    ("cg_finisher_angel", "奥義CG ⑧：使徒降臨・第3新東京市壊滅（使徒モード）", "finisher"),
    ("cg_finisher_eoe_beast", "奥義CG ⑨：獣化覚醒・弐号機 vs 9体のEVA量産機（EoE死闘）", "finisher"),
    ("cg_finisher_eva01_god", "奥義CG ⑩：初号機 400% 擬神化覚醒・天使光輪と光の手", "finisher"),
    ("cg_finisher_eva08_wunder", "奥義CG ⑪：8号機双門斉射 × AAAヴンダー制空戦", "finisher"),
    ("cg_finisher_bardiel_clash", "奥義CG ⑫：松代の夕闇・初号機 vs 侵食参号機", "finisher"),
    ("cg_village3_rei_smile", "隠し真END CG：第3村の笑顔・アヤナミ全言葉収集", "finisher"),
    ("bg_eva_cage", "背景CG：NERV本部 第7ケージ (EVA CAGE)", "bg"),
    ("bg_classroom_sunset", "背景CG：第3新東京市立第壱中学校・夕暮れの教室", "bg"),
    ("bg_nerv_bridge", "背景CG：NERV本部 中央発令所 (MAGI BRIDGE)", "bg"),
    ("bg_tokyo3_dusk", "背景CG：第3新東京市・夕陽の丘", "bg"),
    ("bg_wunder_bridge", "背景CG：WILLE 空中戦艦 AAAヴンダー艦橋（14年後）", "bg"),
    ("bg_fourth_impact", "背景CG：フォースインパクト・ガフの扉", "bg"),
    ("bg_village3", "背景CG：第3村・穏やかな棚田の風景", "bg"),
    ("char_rei", "立ち絵：ファーストチルドレン・綾波レイ", "char"),
    ("char_rei_q", "立ち絵（14年後）：アヤナミレイ（仮称）", "char"),
    ("char_asuka", "立ち絵：セカンドチルドレン・惣流・アスカ・ラングレー", "char"),
    ("char_asuka_q", "立ち絵（14年後）：式波・アスカ・ラングレー（WILLE）", "char"),
    ("char_misato", "立ち絵：NERV作戦部長・葛城ミサト", "char"),
    ("char_misato_q", "立ち絵（14年後）：WILLE AAAヴンダー艦長・葛城ミサト", "char"),
    ("char_kaworu", "立ち絵：第13の使徒・渚カヲル", "char"),
    ("char_mari", "立ち絵：8号機パイロット・真希波・マリ・イラストリアス", "char"),
    ("char_gendo", "立ち絵：特務機関NERV総司令・碇ゲンドウ", "char"),
    ("char_ritsuko", "立ち絵：NERV技術開発部・赤木リツコ", "char"),
    ("char_kaji", "立ち絵：特殊監査部・加持リョウジ", "char"),
]

ANGEL_LORE = {
    "1": "光のパイル二連突進・十字光線・コア衝撃波を放つ近接型使徒。",
    "2": "変形加粒子砲の連続薙ぎ払い＆地中掘削三連衝撃波。ヤシマ狙撃の好敵手。",
    "3": "侵食参号機：3倍に伸びる黒い腕の鞭撃・高空強襲・侵食胞子地雷。",
    "4": "五連十字爆撃・二対の紙状ブレード斬撃・電源塔破壊を仕掛ける最強級使徒。",
    "5": "黒い糸の重力渦による吸引・全周二重螺旋弾幕・地中追尾スパイク。",
    "6": "四本腕の覚醒第13号機：RSホッパー4機包囲射撃・二本の槍投擲・ガフの扉光柱。",
    "7": "白金の虚構13号機：空間転移による二連槍刺突・ゴルゴダ回転レーザー陣。",
    "19": "隠し乱入使徒（サンドボックス）：巨大高松灯ペンギン！重低音砲・閃光弾・涙弾幕。",
}


class NervArchiveUI:
    """Renders and handles interaction for the NERV Archive & CG Gallery screen."""

    def __init__(self, archive: SaveArchiveManager, assets_dir: Path, sound) -> None:
        self.archive = archive
        self.assets_dir = assets_dir
        self.sound = sound
        self.tab = 0  # 0=Endings, 1=Angels, 2=EVA & Stats, 3=CG Gallery, 4=Story Flowchart!
        self.cg_index = 0
        self.cg_fullscreen = False
        self.tab_rects: list[pygame.Rect] = []
        self.back_rect = pygame.Rect(WINDOW_WIDTH - 210, 22, 180, 42)
        self.cg_nav_rects: list[tuple[str, pygame.Rect]] = []
        self.flow_node_rects: list[tuple[str, pygame.Rect]] = []
        self.jump_chapter: str | None = None
        self.closed = False

        self.f_title = load_eva_font(30, serif=True, bold=True)
        self.f_md = load_eva_font(20, serif=False, bold=True)
        self.f_sm = load_eva_font(16, serif=False, bold=True)
        self.f_xs = load_eva_font(14, serif=False, bold=True)

        self._img_cache: dict[str, pygame.Surface] = {}

    def _get_img(self, key: str) -> pygame.Surface | None:
        if key in self._img_cache:
            return self._img_cache[key]
        for ext in (".png", ".jpg"):
            p = self.assets_dir / f"{key}{ext}"
            if p.exists():
                try:
                    img = pygame.image.load(str(p))
                    self._img_cache[key] = img
                    return img
                except Exception:
                    return None
        return None

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                if self.cg_fullscreen:
                    self.cg_fullscreen = False
                else:
                    self.closed = True
            elif event.key in (pygame.K_LEFT, pygame.K_a) and self.tab == 3:
                self.cg_index = (self.cg_index - 1) % len(CG_CATALOG)
                self.sound.play("vn_blip", 0.05)
            elif event.key in (pygame.K_RIGHT, pygame.K_d) and self.tab == 3:
                self.cg_index = (self.cg_index + 1) % len(CG_CATALOG)
                self.sound.play("vn_blip", 0.05)
            elif event.key in (pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4, pygame.K_5):
                self.tab = event.key - pygame.K_1
                self.cg_fullscreen = False
                self.sound.play("vn_choice", 0.05)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            mx, my = event.pos
            if self.cg_fullscreen:
                self.cg_fullscreen = False
                return
            if self.back_rect.collidepoint(mx, my):
                self.sound.play("vn_choice", 0.05)
                self.closed = True
                return
            for i, r in enumerate(self.tab_rects):
                if r.collidepoint(mx, my):
                    self.tab = i
                    self.sound.play("vn_choice", 0.05)
                    return
            if self.tab == 3:
                for act, r in self.cg_nav_rects:
                    if r.collidepoint(mx, my):
                        if act == "prev":
                            self.cg_index = (self.cg_index - 1) % len(CG_CATALOG)
                        elif act == "next":
                            self.cg_index = (self.cg_index + 1) % len(CG_CATALOG)
                        elif act == "full":
                            self.cg_fullscreen = True
                        self.sound.play("vn_blip", 0.05)
                        return
            elif self.tab == 4:
                for ck, r in self.flow_node_rects:
                    if r.collidepoint(mx, my):
                        self.sound.play("vn_choice", 0.05)
                        self.jump_chapter = ck
                        self.closed = True
                        return

    def render(self, surf: pygame.Surface) -> None:
        w, h = WINDOW_WIDTH, WINDOW_HEIGHT
        surf.fill((10, 8, 16, 255))

        # Fullscreen CG Preview mode
        if self.cg_fullscreen and self.tab == 3:
            key, label, kind = CG_CATALOG[self.cg_index]
            img = self._get_img(key)
            if img is not None:
                if kind in ("bg", "finisher"):
                    surf.blit(pygame.transform.smoothscale(img, (w, h)), (0, 0))
                else:
                    # Show portrait over EVA Cage backdrop
                    bg = self._get_img("bg_eva_cage")
                    if bg:
                        surf.blit(pygame.transform.smoothscale(bg, (w, h)), (0, 0))
                    dim = pygame.Surface((w, h), pygame.SRCALPHA)
                    dim.fill((8, 6, 14, 120))
                    surf.blit(dim, (0, 0))
                    surf.blit(img, (w // 2 - img.get_width() // 2, h - img.get_height() + 20))
            tip = self.f_sm.render(f"{label}  ──  クリック または ESC で戻る", True, HUD_AMBER_BRIGHT)
            pygame.draw.rect(surf, (10, 8, 16, 210), (24, h - 54, tip.get_width() + 32, 36))
            surf.blit(tip, (40, h - 46))
            return

        # Top NERV Terminal Header
        pygame.draw.rect(surf, (18, 12, 24, 240), (0, 0, w, 86))
        pygame.draw.line(surf, HUD_AMBER, (0, 86), (w, 86), 3)
        draw_hex_polygon(surf, 50, 44, 22, HUD_RED, 3)
        surf.blit(self.f_title.render("NERV 極秘資料アーカイブ // MAGI ARCHIVE", True, HUD_AMBER_BRIGHT), (88, 24))

        # Back button
        pygame.draw.rect(surf, (62, 18, 22, 230), self.back_rect)
        pygame.draw.rect(surf, HUD_RED, self.back_rect, 2)
        bt = self.f_sm.render("タイトルへ戻る [ESC]", True, HUD_WHITE)
        surf.blit(bt, (self.back_rect.centerx - bt.get_width() // 2, self.back_rect.y + 10))

        # 5 Navigation Tabs (including Interactive Story Branch Flowchart!)
        tab_names = [
            f"[1] エンディング ({len(self.archive.archive['unlocked_endings'])}/{len(ENDING_CATALOG)})",
            "[2] 使徒データ",
            "[3] 機体諸元・戦績",
            "[4] CG・ギャラリー",
            "[5] 物語分岐チャート",
        ]
        self.tab_rects = []
        tw = 232
        for i, tn in enumerate(tab_names):
            r = pygame.Rect(42 + i * (tw + 10), 104, tw, 44)
            self.tab_rects.append(r)
            active = (i == self.tab)
            pygame.draw.rect(surf, (68, 28, 14, 235) if active else (18, 14, 28, 215), r)
            pygame.draw.rect(surf, HUD_AMBER_BRIGHT if active else HUD_AMBER, r, 3 if active else 1)
            ts = self.f_sm.render(tn, True, HUD_WHITE if active else (185, 175, 165))
            surf.blit(ts, (r.centerx - ts.get_width() // 2, r.y + 11))

        # Body panel
        body = pygame.Rect(42, 164, w - 84, h - 196)
        pygame.draw.rect(surf, (14, 11, 22, 230), body)
        pygame.draw.rect(surf, HUD_AMBER, body, 2)

        if self.tab == 0:
            self._render_endings(surf, body)
        elif self.tab == 1:
            self._render_angels(surf, body)
        elif self.tab == 2:
            self._render_units_and_stats(surf, body)
        elif self.tab == 3:
            self._render_cg_gallery(surf, body)
        else:
            self._render_flowchart(surf, body)

    def _render_endings(self, surf: pygame.Surface, body: pygame.Rect) -> None:
        unlocked = self.archive.archive["unlocked_endings"]
        cw, ch = 564, 114
        for i, (eid, title, hint, _bg, _ch) in enumerate(ENDING_CATALOG):
            col_i, row_i = i % 2, i // 2
            rx = body.x + 24 + col_i * (cw + 20)
            ry = body.y + 18 + row_i * (ch + 12)
            rect = pygame.Rect(rx, ry, cw, ch)
            is_open = eid in unlocked
            pygame.draw.rect(surf, (26, 18, 36, 235) if is_open else (16, 14, 22, 210), rect)
            pygame.draw.rect(surf, HUD_GREEN if is_open else (90, 82, 96), rect, 2)

            badge = "UNLOCKED // 解放済" if is_open else "LOCKED // 未解放"
            surf.blit(self.f_xs.render(badge, True, HUD_GREEN if is_open else (140, 130, 145)), (rx + 14, ry + 8))
            surf.blit(self.f_sm.render(title if is_open else f"エンディング 0{i + 1}：？？？", True, HUD_WHITE if is_open else (150, 142, 155)), (rx + 14, ry + 32))
            surf.blit(self.f_xs.render(f"解放条件：{hint}", True, HUD_AMBER_BRIGHT if is_open else (130, 125, 138)), (rx + 14, ry + 60))
            if is_open:
                info = unlocked[eid]
                meta = f"難易度：{str(info.get('difficulty', 'normal')).upper()}  |  {info.get('unlocked_at', '')}"
                surf.blit(self.f_xs.render(meta, True, HUD_CYAN), (rx + 14, ry + 86))

    def _render_angels(self, surf: pygame.Surface, body: pygame.Rect) -> None:
        angels = self.archive.archive["angels_defeated"]
        cw, ch = 564, 114
        for i, key in enumerate(("1", "2", "3", "4", "5", "6", "7", "19")):
            rec = angels.get(key, {})
            col_i, row_i = i % 2, i // 2
            rx = body.x + 24 + col_i * (cw + 20)
            ry = body.y + 18 + row_i * (ch + 12)
            rect = pygame.Rect(rx, ry, cw, ch)
            kills = int(rec.get("kills", 0))
            pygame.draw.rect(surf, (24, 14, 22, 230) if kills > 0 else (16, 14, 22, 210), rect)
            pygame.draw.rect(surf, HUD_RED if kills > 0 else (95, 85, 95), rect, 2)

            surf.blit(self.f_sm.render(rec.get("name", f"使徒 {key}"), True, HUD_AMBER_BRIGHT), (rect.x + 14, rect.y + 8))
            bt = rec.get("best_time")
            bt_str = f"{bt:.1f}s" if bt is not None else "--"
            hd = str(rec.get("highest_diff") or "未撃破").upper()
            stat_line = f"撃破：{kills}回  |  最速：{bt_str}  |  最高難易度：{hd}"
            surf.blit(self.f_xs.render(stat_line, True, HUD_GREEN if kills > 0 else (155, 150, 160)), (rect.x + 14, rect.y + 38))
            surf.blit(self.f_xs.render(ANGEL_LORE.get(key, ""), True, HUD_WHITE), (rect.x + 14, rect.y + 68))

    def _render_units_and_stats(self, surf: pygame.Surface, body: pygame.Rect) -> None:
        # Top row: All 4 Playable EVA Units (EVA-01 / 00 / 02 / 08!)
        uw = (body.w - 84) // 4
        for i, uid in enumerate(("eva01", "eva00", "eva02", "eva08")):
            u = EVA_UNITS[uid]
            rx = body.x + 24 + i * (uw + 12)
            rect = pygame.Rect(rx, body.y + 20, uw, 214)
            pygame.draw.rect(surf, (20, 15, 30, 235), rect)
            pygame.draw.rect(surf, u["hud_color"], rect, 2)
            surf.blit(self.f_sm.render(f"[{i + 1}] {u['code']}・{u['pilot']}", True, u["hud_color"]), (rx + 12, rect.y + 14))
            surf.blit(self.f_xs.render(u["trait"], True, HUD_AMBER_BRIGHT), (rx + 12, rect.y + 46))
            specs = [
                f"機動：×{u['speed_mult']:.2f}  回避：×{u['dash_cd_mult']:.2f}",
                f"射撃：×{u['rifle_mult']:.2f}  ナイフ：×{u['knife_mult']:.2f}",
                f"陽電子充填：×{u['positron_speed']:.2f}",
                f"A.T.容量：×{u['at_cap_mult']:.2f}  被弾：×{u['dmg_taken_mult']:.2f}",
            ]
            for j, sp in enumerate(specs):
                surf.blit(self.f_xs.render(sp, True, (212, 206, 220)), (rx + 12, rect.y + 82 + j * 28))

        # Bottom panel: Special Arsenal & Lifetime Career Records
        srect = pygame.Rect(body.x + 24, body.y + 252, body.w - 48, 248)
        pygame.draw.rect(surf, (18, 14, 26, 235), srect)
        pygame.draw.rect(surf, HUD_CYAN, srect, 2)
        surf.blit(self.f_md.render("決戦兵器データ ＆ 通算作戦戦績", True, HUD_CYAN), (srect.x + 22, srect.y + 14))
        surf.blit(self.f_sm.render("● ロンギヌスの槍 [G]：シンクロ率75%以上で投擲可能。使徒のA.T.フィールドを100%貫通粉砕！", True, HUD_RED), (srect.x + 22, srect.y + 54))
        surf.blit(self.f_sm.render("● 陽電子砲（ポジトロンライフル） [V]：全国1億8千万kWを集束射撃。使徒の充填を撃ち抜くと1.4倍！", True, HUD_CYAN), (srect.x + 22, srect.y + 86))

        st = self.archive.archive["stats"]
        mr = self.archive.archive.get("mode_records", {})
        sv, ys, rh = mr.get("survival", {}), mr.get("yashima", {}), mr.get("rhythm", {})
        sq, br, an, rt = mr.get("sahaquiel", {}), mr.get("boss_rush", {}), mr.get("angel_mode", {}), mr.get("rts", {})
        eoe, wun = mr.get("eoe_mp", {}), mr.get("wunder", {})
        pp, mg, el, ins, tl = mr.get("penpen", {}), mr.get("magi", {}), mr.get("elevator", {}), mr.get("instrumentality", {}), mr.get("tomori_live", {})
        v3_cnt = len(self.archive.get_village3_words())
        sk_cnt = len(self.archive.get_unlocked_skins())
        ah_str = "解放済(ON)" if self.archive.is_ahoge_enabled() else ("解放済(OFF)" if self.archive.is_ahoge_unlocked() else "未解放")
        rows = [
            f"作戦勝利:{st.get('total_victories', 0)}  弾き:{st.get('perfect_guards', 0)}  陽電子命中:{st.get('positron_hits', 0)}  槍投擲:{st.get('longinus_throws', 0)}  格納庫:{len(self.archive.get_hangar_modules())}/4  第3村言葉:{v3_cnt}/8",
            f"EoE量産機戦:{eoe.get('best_score', 0):,}[{eoe.get('best_rank', '--')}]  |  ヴンダー防空:{wun.get('best_score', 0):,}[{wun.get('best_rank', '--')}]  |  防衛戦:W{sv.get('best_wave', 0):02d}({sv.get('best_score', 0):,})",
            f"ヤシマ狙撃:{ys.get('best_score', 0):,}[{ys.get('best_rank', '--')}]  |  62秒ユニゾン:{rh.get('best_score', 0):,}[{rh.get('best_rank', '--')}]  |  サハクィエル:{sq.get('best_score', 0):,}[{sq.get('best_rank', '--')}]",
            f"三機連戦:{br.get('best_score', 0):,}[{br.get('best_rank', '--')}]  |  使徒降臨:{an.get('best_score', 0):,}  |  NERV戦術:{rt.get('best_score', 0):,}",
            f"MAGI攻防:{mg.get('best_score', 0):,}[{mg.get('best_rank', '--')}]  |  PEN²冷蔵庫:{pp.get('best_score', 0):,}[{pp.get('best_rank', '--')}]  |  60秒エレベーター:{el.get('best_score', 0):,}[{el.get('best_rank', '--')}]",
            f"人類補完審判:{ins.get('best_score', 0):,}[{ins.get('best_rank', '--')}]  |  MyGO LIVE:{tl.get('best_score', 0):,}[{tl.get('best_rank', '--')}]  |  スキン:{sk_cnt}/4  |  呆毛:{ah_str}",
        ]
        for i, row in enumerate(rows):
            col_r = HUD_AMBER_BRIGHT if i in (1, 4) else (HUD_CYAN if i == 5 else HUD_WHITE)
            surf.blit(self.f_xs.render(row, True, col_r), (srect.x + 22, srect.y + 114 + i * 22))

    def _render_cg_gallery(self, surf: pygame.Surface, body: pygame.Rect) -> None:
        key, label, kind = CG_CATALOG[self.cg_index]
        unlocked_cgs = set(self.archive.archive.get("unlocked_cgs", []))
        # All character portraits + seen story backgrounds are browseable; allow viewing all 4 BGs once unlocked or previewed
        is_avail = (kind == "char") or (key in unlocked_cgs) or (kind == "bg" and self.archive.archive["stats"].get("total_victories", 0) > 0)

        prev_rect = pygame.Rect(body.x + 26, body.centery - 28, 120, 56)
        next_rect = pygame.Rect(body.right - 146, body.centery - 28, 120, 56)
        frame = pygame.Rect(body.x + 170, body.y + 24, body.w - 340, body.h - 94)
        self.cg_nav_rects = [("prev", prev_rect), ("next", next_rect), ("full", frame)]

        pygame.draw.rect(surf, (10, 8, 16, 240), frame)
        pygame.draw.rect(surf, HUD_AMBER, frame, 2)

        img = self._get_img(key)
        if img is not None and is_avail:
            iw, ih = img.get_size()
            sc = min((frame.w - 16) / max(iw, 1), (frame.h - 16) / max(ih, 1))
            nw, nh = max(1, int(iw * sc)), max(1, int(ih * sc))
            surf.blit(pygame.transform.smoothscale(img, (nw, nh)), (frame.centerx - nw // 2, frame.centery - nh // 2))
        else:
            lock_msg = "該当の作戦・モードをクリアすると奥義CGが解放されます" if kind == "finisher" else "ストーリー進行で解放されます"
            lock_t = self.f_md.render(lock_msg, True, (150, 142, 158))
            surf.blit(lock_t, (frame.centerx - lock_t.get_width() // 2, frame.centery - 14))

        for btn_r, txt in ((prev_rect, "< 前へ"), (next_rect, "次へ >")):
            pygame.draw.rect(surf, (38, 22, 18, 230), btn_r)
            pygame.draw.rect(surf, HUD_AMBER_BRIGHT, btn_r, 2)
            t = self.f_sm.render(txt, True, HUD_WHITE)
            surf.blit(t, (btn_r.centerx - t.get_width() // 2, btn_r.y + 16))

        cap = f"[{self.cg_index + 1}/{len(CG_CATALOG)}]  {label}   (クリックで拡大表示)"
        cs = self.f_md.render(cap, True, HUD_AMBER_BRIGHT)
        surf.blit(cs, (body.centerx - cs.get_width() // 2, frame.bottom + 18))

    def _render_flowchart(self, surf: pygame.Surface, body: pygame.Rect) -> None:
        """Interactive Visual Story Branch Flowchart — inspect all 8 Ending routes & click any Chapter to jump right in!"""
        surf.blit(self.f_md.render("全7話・物語分岐チャート  //  各幕間ノードをクリックで直接ジャンプ可能！", True, HUD_CYAN), (body.x + 24, body.y + 14))
        self.flow_node_rects = []
        chapters = [
            ("prologue", "序章", "第7ケージ発進前夜", "レイ/アスカ/ミサト"),
            ("intermission_1", "幕間Ⅰ", "夕暮れの教室・屋島", "零号機/弐号機分岐"),
            ("intermission_2_bardiel", "幕間Ⅱ", "スイカ畑・参号機", "加持・マリとの出会い"),
            ("intermission_3_zeruel", "幕間Ⅲ", "ジオフロント決戦", "初号機覚醒の選択"),
            ("intermission_4_q_wunder", "幕間Ⅳ", "14年後 ヴンダー", "Q編 ミサト/カヲル"),
            ("intermission_5_fourth_impact", "幕間Ⅴ", "ガフの扉・第3村", "アヤナミ・二本の槍"),
            ("intermission_6_anti_universe", "幕間Ⅵ", "マイナス宇宙・父", "最終8エンディング分岐"),
        ]
        # Top Spine: 7 Clickable Story Intermission Nodes connected by glowing arrows!
        nw, nh = 152, 92
        sy = body.y + 60
        for i, (ck, ep_t, title, hint) in enumerate(chapters):
            nx = body.x + 20 + i * (nw + 14)
            r = pygame.Rect(nx, sy, nw, nh)
            self.flow_node_rects.append((ck, r))
            col = HUD_RED if i >= 4 else HUD_AMBER_BRIGHT
            if i > 0:
                pygame.draw.line(surf, HUD_CYAN, (nx - 14, sy + nh // 2), (nx, sy + nh // 2), 3)
            pygame.draw.rect(surf, (26, 18, 38, 236), r)
            pygame.draw.rect(surf, col, r, 2)
            surf.blit(self.f_xs.render(f"{ep_t}  [ジャンプ]", True, HUD_CYAN), (nx + 8, sy + 6))
            surf.blit(self.f_sm.render(title, True, HUD_WHITE), (nx + 8, sy + 30))
            surf.blit(self.f_xs.render(hint[:10], True, col), (nx + 8, sy + 60))

        # Vertical Trunk connecting Chapter 6 (Anti-Universe Decision) down to ALL 8 Endings!
        trunk_x = body.x + 20 + 6 * (nw + 14) + nw // 2
        mid_y = sy + nh + 26
        pygame.draw.line(surf, HUD_CYAN, (trunk_x, sy + nh), (trunk_x, mid_y), 3)
        pygame.draw.line(surf, HUD_CYAN, (body.x + 90, mid_y), (body.right - 90, mid_y), 2)

        # Bottom 2x4 Grid: All 8 Endings with Live Unlock Status & Exact Route Hints!
        unlocked = self.archive.archive.get("unlocked_endings", {})
        ew, eh = 274, 134
        ey0 = mid_y + 24
        short_conds = [
            "輪廻断絶の誓い + 総絆>=13",
            "渚カヲルの絆が最高 (>=4)",
            "真希波・マリの絆が最高 (>=4)",
            "綾波レイの絆が最高 (>=4)",
            "アスカの絆が最高 (>=4)",
            "葛城ミサトの絆が最高 (>=4)",
            "400%覚醒発動 + 均衡絆",
            "四機均衡連携で最終話クリア",
        ]
        for i, (eid, etitle, _hint, _bg, _ch) in enumerate(ENDING_CATALOG):
            ci, ri = i % 4, i // 4
            ex = body.x + 22 + ci * (ew + 18)
            ey = ey0 + ri * (eh + 20)
            er = pygame.Rect(ex, ey, ew, eh)
            is_open = eid in unlocked
            if ri == 0:
                pygame.draw.line(surf, HUD_GREEN if is_open else (90, 88, 108), (er.centerx, mid_y), (er.centerx, ey), 2)
            pygame.draw.rect(surf, (20, 42, 30, 235) if is_open else (18, 15, 26, 215), er)
            pygame.draw.rect(surf, HUD_GREEN if is_open else (96, 92, 110), er, 2)
            badge = f"END 0{i + 1} // 達成済" if is_open else f"END 0{i + 1} // 未解放"
            surf.blit(self.f_xs.render(badge, True, HUD_GREEN if is_open else (150, 146, 162)), (ex + 12, ey + 10))
            short_t = etitle.split("《")[-1].rstrip("》") if "《" in etitle else etitle
            surf.blit(self.f_sm.render(short_t[:14], True, HUD_WHITE if is_open else (165, 160, 175)), (ex + 12, ey + 38))
            surf.blit(self.f_xs.render("到達条件：", True, HUD_AMBER_BRIGHT), (ex + 12, ey + 72))
            surf.blit(self.f_xs.render(short_conds[i], True, HUD_CYAN if is_open else (142, 140, 158)), (ex + 12, ey + 96))
