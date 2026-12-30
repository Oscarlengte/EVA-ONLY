"""Episode 13: MAGI Supercomputer Hack & Defense Minigame (11th Angel Iruel — MELCHIOR / BALTHASAR / CASPER)."""

from __future__ import annotations

from dataclasses import dataclass, field
import math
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
from src.hud import draw_hex_polygon, load_eva_font
from src.i18n import tr
from src.input_sys import SCAN_A, SCAN_D, SCAN_E, SCAN_Q, SCAN_R, SCAN_S, SCAN_W


@dataclass
class HexNode:
    idx: int
    q: int
    r: int
    cx: float
    cy: float
    state: str = "clean"  # "clean" | "firewall" | "quarantine" | "infected" | "mutant" | "inject_target"
    timer: float = 0.0
    inject_key: str = ""
    neighbors: list[int] = field(default_factory=list)


@dataclass
class MagiCore:
    code: str
    role: str
    accent: tuple[int, int, int]
    nodes: list[HexNode] = field(default_factory=list)
    spread_cd: float = 2.6
    quarantines_left: int = 3

    @property
    def infection_ratio(self) -> float:
        bad = sum(1 for n in self.nodes if n.state in ("infected", "mutant"))
        return bad / max(1, len(self.nodes))

    @property
    def status_label(self) -> str:
        r = self.infection_ratio
        if r >= 0.72:
            return "乗っ取られ!"
        if r >= 0.35:
            return "侵食中!!"
        if r > 0.05:
            return "警戒域"
        return "正常稼働"


def _hex_points(cx: float, cy: float, radius: float) -> list[tuple[int, int]]:
    return [
        (int(cx + math.cos(math.pi / 3.0 * i + math.pi / 6.0) * radius),
         int(cy + math.sin(math.pi / 3.0 * i + math.pi / 6.0) * radius))
        for i in range(6)
    ]


class MagiHackScene:
    """Authentic Gainax CRT MAGI Supercomputer Defense vs 11th Angel Iruel (TV Ep. 13)."""

    INJECT_KEYS = [
        (pygame.K_q, "Q"),
        (pygame.K_w, "W"),
        (pygame.K_e, "E"),
        (pygame.K_a, "A"),
        (pygame.K_s, "S"),
        (pygame.K_d, "D"),
    ]

    def __init__(self, sound: SoundEngine, archive=None) -> None:
        self.sound = sound
        self.archive = archive
        self.elapsed = 0.0
        self.finished = False
        self.victory = False
        self.defeat = False
        self.score = 0
        self.combo = 0
        self.cleansed = 0

        # Self-destruct vote (0..100%) and Reverse Evolution Code (0..100%)
        self.self_destruct = 6.0
        self.evo_code = 0.0
        self.phase = 1  # 1=Containment | 2=Mutation | 3=CASPER Reverse Evolution Injection!
        self.inject_done = 0
        self.inject_total = 8
        self.rollback_cd = 0.0
        self.rollback_max = 12.0
        self.flash_t = 0.0
        self.flash_col = HUD_CYAN
        self.danger_sfx_cd = 0.0
        self.ripples: list[list] = []  # [cx, cy, radius, life, max_life, color]

        # 3 Iconic MAGI Supercomputer Cores
        self.cores: list[MagiCore] = [
            MagiCore("MELCHIOR-1", "科学者 (赤木ナオコ)", HUD_GREEN),
            MagiCore("BALTHASAR-2", "母 (赤木ナオコ)", HUD_AMBER_BRIGHT),
            MagiCore("CASPER-3", "女 (赤木ナオコ)", HUD_CYAN),
        ]
        self.active_core = 0
        self.grid_cx = 640.0
        self.grid_cy = 374.0
        self.hex_r = 44.0
        self._init_hex_grids()

        # Live tactical comms feed (Ritsuko & Misato)
        self.comms: list[tuple[str, str, tuple[int, int, int]]] = [
            ("赤木リツコ", "第11の使徒イロウル確認！ナノマシンがMAGIを侵食中！", HUD_CYAN),
            ("葛城ミサト", "[1/2/3]で各核へ切替、左クリックで浄化・防御しなさい！", HUD_AMBER_BRIGHT),
            ("赤木リツコ", "右クリックで隔離壁、[SPACE]で緊急ロールバック発動よ！", HUD_GREEN),
        ]
        self.core_btns: list[pygame.Rect] = []
        self.hovered_node = -1

        # Fonts
        self.f_xs = load_eva_font(14, serif=False, bold=True)
        self.f_sm = load_eva_font(17, serif=False, bold=True)
        self.f_md = load_eva_font(22, serif=False, bold=True)
        self.f_lg = load_eva_font(34, serif=True, bold=True)
        self.f_big = load_eva_font(44, serif=True, bold=True)

        self.sound.switch_bgm("alert", force=True)
        self.sound.play("nerv_alarm", 0.3)

    def _init_hex_grids(self) -> None:
        coords: list[tuple[int, int]] = []
        for q in range(-2, 3):
            for r in range(-2, 3):
                if abs(q + r) <= 2:
                    coords.append((q, r))
        dirs = ((1, 0), (-1, 0), (0, 1), (0, -1), (1, -1), (-1, 1))
        idx_map = {c: i for i, c in enumerate(coords)}
        spacing = self.hex_r * 1.96
        for c_i, core in enumerate(self.cores):
            core.nodes.clear()
            for i, (q, r) in enumerate(coords):
                x = self.grid_cx + spacing * (math.sqrt(3.0) * 0.5 * q + math.sqrt(3.0) * 0.5 * r)
                # Standard axial pointy-top hex coordinates
                x = self.grid_cx + self.hex_r * math.sqrt(3.0) * (q + r * 0.5)
                y = self.grid_cy + self.hex_r * 1.5 * r
                nb = [idx_map[(q + dq, r + dr)] for dq, dr in dirs if (q + dq, r + dr) in idx_map]
                core.nodes.append(HexNode(idx=i, q=q, r=r, cx=x, cy=y, state="clean", neighbors=nb))
            # Seed initial virus infections (MELCHIOR starts hardest hit, matching Episode 13!)
            seeds = (0, 1, 18) if c_i == 0 else ((10,) if c_i == 1 else (4,))
            for s in seeds:
                if s < len(core.nodes):
                    core.nodes[s].state = "infected"
            core.spread_cd = 2.4 + c_i * 0.8

    def _push_comm(self, speaker: str, text: str, col: tuple[int, int, int]) -> None:
        self.comms.append((speaker, text, col))
        if len(self.comms) > 6:
            self.comms.pop(0)

    def _save_record(self) -> None:
        if self.archive:
            rk = "SSS" if (self.victory and self.self_destruct < 72.0) else ("S" if (self.victory and self.self_destruct < 88.0) else ("A" if self.victory else "B"))
            self.archive.record_mode_score("magi", self.score, rk)

    def get_rank(self) -> str:
        if self.victory and self.self_destruct < 72.0:
            return "SSS"
        if self.victory and self.self_destruct < 88.0:
            return "S"
        return "A" if self.victory else "B"

    def _spawn_inject_target(self) -> None:
        casper = self.cores[2]
        for n in casper.nodes:
            if n.state == "inject_target":
                n.state = "clean"
                n.inject_key = ""
        clean_nodes = [n for n in casper.nodes if n.state != "quarantine"]
        chosen = random.choice(clean_nodes) if clean_nodes else casper.nodes[0]
        _, klabel = random.choice(self.INJECT_KEYS)
        chosen.state = "inject_target"
        chosen.inject_key = klabel
        chosen.timer = 0.0

    def _enter_phase3(self) -> None:
        if self.phase >= 3:
            return
        self.phase = 3
        self.active_core = 2  # Lock onto CASPER-3!
        self.inject_done = 0
        self._spawn_inject_target()
        self.sound.switch_bgm("climax", force=True)
        self.sound.play("nerv_alarm", 0.2)
        self._push_comm("赤木リツコ", "解析完了！CASPER-3 へ逆向進化コードを注入せよ！！", HUD_CYAN)
        self._push_comm("葛城ミサト", "表示された [Q/W/E/A/S/D] か青六角をクリック！急げ！！", HUD_AMBER_BRIGHT)

    def _hit_inject_packet(self, node: HexNode) -> None:
        node.state = "clean"
        node.inject_key = ""
        self.inject_done += 1
        self.score += 650 + self.combo * 40
        self.combo += 1
        self.self_destruct = max(0.0, self.self_destruct - 1.8)
        self.flash_t = 0.25
        self.flash_col = HUD_CYAN
        self.sound.play("vn_choice", 0.06)
        if self.inject_done >= self.inject_total:
            self.victory = True
            self.score += int((100.0 - self.self_destruct) * 120)
            self._save_record()
            self.sound.play("congratulations", 0.2)
            self._push_comm("赤木リツコ", "進化促進完了……第11の使徒、自滅確認。間に合ったわ！", HUD_GREEN)
        else:
            self._spawn_inject_target()

    def _spawn_ripple(self, cx: float, cy: float, color: tuple[int, int, int]) -> None:
        self.ripples.append([cx, cy, 24.0, 0.45, 0.45, color])

    def _trigger_rollback(self) -> None:
        if self.rollback_cd > 0.0 or self.victory or self.defeat:
            return
        core = self.cores[self.active_core]
        bad = [n for n in core.nodes if n.state in ("mutant", "infected")]
        bad.sort(key=lambda n: 0 if n.state == "mutant" else 1)
        purged = 0
        for n in bad[:3]:
            n.state = "firewall"
            n.timer = 7.0
            self._spawn_ripple(n.cx, n.cy, HUD_GREEN)
            purged += 1
        self.rollback_cd = self.rollback_max
        self.self_destruct = max(0.0, self.self_destruct - 8.0)
        self.score += purged * 220
        self.flash_t = 0.32
        self.flash_col = HUD_GREEN
        self.sound.play("unit_switch", 0.06)
        self._push_comm("赤木リツコ", f"緊急ロールバック実行！{core.code} の{purged}ノードを浄化！", HUD_GREEN)

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.KEYDOWN:
            sc = getattr(event, "scancode", 0)
            if event.key == pygame.K_ESCAPE:
                self._save_record()
                self.sound.stop_bgm()
                self.finished = True
                return
            if self.victory or self.defeat:
                if event.key == pygame.K_r or sc == SCAN_R:
                    self.__init__(self.sound, archive=self.archive)
                elif event.key in (pygame.K_SPACE, pygame.K_RETURN):
                    self.finished = True
                return
            if event.key == pygame.K_1:
                self.active_core = 0
                self.sound.play("tv_click", 0.05)
            elif event.key == pygame.K_2:
                self.active_core = 1
                self.sound.play("tv_click", 0.05)
            elif event.key == pygame.K_3:
                self.active_core = 2
                self.sound.play("tv_click", 0.05)
            elif event.key == pygame.K_SPACE:
                self._trigger_rollback()
            elif self.phase == 3:
                casper = self.cores[2]
                sc_map = {"Q": SCAN_Q, "W": SCAN_W, "E": SCAN_E, "A": SCAN_A, "S": SCAN_S, "D": SCAN_D}
                for kc, kl in self.INJECT_KEYS:
                    if event.key == kc or sc == sc_map.get(kl, -1):
                        tgt = next((n for n in casper.nodes if n.state == "inject_target"), None)
                        if tgt and tgt.inject_key == kl:
                            self._spawn_ripple(tgt.cx, tgt.cy, HUD_CYAN)
                            self._hit_inject_packet(tgt)
                        else:
                            self.combo = 0
                            self.self_destruct = min(99.9, self.self_destruct + 1.4)
                            self.sound.play("hit", 0.08)
                        break

        elif event.type == pygame.MOUSEMOTION:
            mx, my = event.pos
            self.hovered_node = -1
            core = self.cores[self.active_core]
            for n in core.nodes:
                if math.hypot(mx - n.cx, my - n.cy) <= self.hex_r * 0.90:
                    self.hovered_node = n.idx
                    break

        elif event.type == pygame.MOUSEBUTTONDOWN and not self.victory and not self.defeat:
            mx, my = event.pos
            # Core button clicks
            for ci, r in enumerate(self.core_btns):
                if r.collidepoint(mx, my):
                    self.active_core = ci
                    self.sound.play("tv_click", 0.05)
                    return
            core = self.cores[self.active_core]
            for n in core.nodes:
                if math.hypot(mx - n.cx, my - n.cy) <= self.hex_r * 0.92:
                    if event.button == 1:
                        if n.state == "inject_target":
                            self._spawn_ripple(n.cx, n.cy, HUD_CYAN)
                            self._hit_inject_packet(n)
                        elif n.state in ("infected", "mutant"):
                            was_mutant = (n.state == "mutant")
                            n.state = "clean"
                            n.timer = 0.0
                            self._spawn_ripple(n.cx, n.cy, HUD_GREEN if not was_mutant else (255, 110, 220))
                            self.cleansed += 1
                            self.combo += 1
                            pts = 260 if was_mutant else 180
                            self.score += pts + min(200, self.combo * 15)
                            self.evo_code = min(100.0, self.evo_code + (10.5 if self.phase == 2 else 8.5))
                            self.sound.play("vn_blip", 0.05)
                            if self.evo_code >= 45.0 and self.phase == 1:
                                self.phase = 2
                                self.sound.switch_bgm("battle", force=True)
                                self._push_comm("赤木リツコ", "警告！使徒が急速進化・変異ノード出現！！", HUD_RED)
                            if self.evo_code >= 100.0:
                                self._enter_phase3()
                        elif n.state == "clean":
                            n.state = "firewall"
                            n.timer = 9.5
                            self._spawn_ripple(n.cx, n.cy, HUD_AMBER_BRIGHT)
                            self.score += 60
                            self.sound.play("tv_click", 0.05)
                    elif event.button == 3:
                        if n.state == "quarantine":
                            n.state = "clean"
                            core.quarantines_left = min(3, core.quarantines_left + 1)
                        elif n.state in ("clean", "firewall") and core.quarantines_left > 0:
                            n.state = "quarantine"
                            n.timer = 12.0
                            self._spawn_ripple(n.cx, n.cy, HUD_CYAN)
                            core.quarantines_left -= 1
                            self.sound.play("at_deploy", 0.08)
                    return

    def update(self, dt: float) -> None:
        dt = min(dt, 0.05)
        self.elapsed += dt
        self.flash_t = max(0.0, self.flash_t - dt)
        self.danger_sfx_cd = max(0.0, self.danger_sfx_cd - dt)
        for rp in self.ripples:
            rp[2] += 110.0 * dt
            rp[3] -= dt
        self.ripples = [rp for rp in self.ripples if rp[3] > 0.0]
        if self.victory or self.defeat:
            return
        self.rollback_cd = max(0.0, self.rollback_cd - dt)

        # Warn player with gentle alert cue if an INACTIVE core hits >=35% infection!
        if self.danger_sfx_cd <= 0.0:
            for ci, core in enumerate(self.cores):
                if ci != self.active_core and core.infection_ratio >= 0.35:
                    self.sound.play("parry_cue", 0.04)
                    self.danger_sfx_cd = 3.5
                    break

        # Update node shields & viral spread per core
        total_inf = 0.0
        for ci, core in enumerate(self.cores):
            for n in core.nodes:
                if n.state in ("firewall", "quarantine"):
                    n.timer -= dt
                    if n.timer <= 0.0:
                        if n.state == "quarantine":
                            core.quarantines_left = min(3, core.quarantines_left + 1)
                        n.state = "clean"
            core.spread_cd -= dt
            if core.spread_cd <= 0.0:
                base_cd = 2.65 if self.phase == 1 else (1.95 if self.phase == 2 else 2.25)
                core.spread_cd = base_cd * (1.12 if ci != self.active_core else 1.0)
                sources = [n for n in core.nodes if n.state in ("infected", "mutant")]
                if sources:
                    src = random.choice(sources)
                    cands = [core.nodes[nb] for nb in src.neighbors if core.nodes[nb].state == "clean"]
                    if cands:
                        tgt = random.choice(cands)
                        tgt.state = "mutant" if (self.phase >= 2 and random.random() < 0.34) else "infected"
                elif random.random() < 0.35:
                    cleans = [n for n in core.nodes if n.state == "clean"]
                    if cleans:
                        random.choice(cleans).state = "infected"
            total_inf += core.infection_ratio

        # Passive evolution analysis + Self-Destruct vote advance!
        if self.phase < 3:
            self.evo_code = min(100.0, self.evo_code + dt * 1.45)
            if self.evo_code >= 45.0 and self.phase == 1:
                self.phase = 2
                self.sound.switch_bgm("battle", force=True)
                self._push_comm("赤木リツコ", "警告！第11の使徒が変異開始！紫色のノードを優先浄化せよ！", HUD_RED)
            if self.evo_code >= 100.0:
                self._enter_phase3()

        avg_inf = total_inf / 3.0
        sd_rate = 0.55 + avg_inf * 4.4 + (0.65 if self.phase == 3 else 0.0)
        self.self_destruct = min(100.0, self.self_destruct + sd_rate * dt)
        if self.self_destruct >= 100.0:
            self.defeat = True
            self._save_record()
            self.sound.play("cross_explosion", 0.25)
            self._push_comm("葛城ミサト", "NERV本部・自爆シークエンス到達……！", HUD_RED)

    def render(self, surf: pygame.Surface) -> None:
        w, h = WINDOW_WIDTH, WINDOW_HEIGHT
        surf.fill((6, 10, 14, 255))

        # Subtle Gainax CRT scanlines
        for sy in range(0, h, 4):
            pygame.draw.line(surf, (10, 18, 22), (0, sy), (w, sy), 1)

        if self.flash_t > 0.01:
            ov = pygame.Surface((w, h), pygame.SRCALPHA)
            ov.fill((*self.flash_col, int(min(1.0, self.flash_t * 2.5) * 90)))
            surf.blit(ov, (0, 0))

        # Top NERV MAGI Header
        pygame.draw.rect(surf, (12, 18, 24), (0, 0, w, 68))
        pygame.draw.line(surf, HUD_AMBER, (0, 68), (w, 68), 3)
        draw_hex_polygon(surf, 46, 34, 18, HUD_RED, 2)
        surf.blit(self.f_lg.render("MAGI SUPERCOMPUTER // 第11の使徒・イロウル迎撃戦", True, HUD_AMBER_BRIGHT), (78, 12))
        ph_lbl = f"PHASE {self.phase}/3"
        surf.blit(self.f_md.render(ph_lbl, True, HUD_CYAN if self.phase == 3 else HUD_GREEN), (w - 170, 20))

        # --- LEFT COLUMN: MAGI Triangle Status + Self-Destruct Gauge + Rollback ---
        self.core_btns = []
        tri_pts = [(182, 142), (96, 286), (268, 286)]
        pygame.draw.lines(surf, (44, 88, 92), True, tri_pts, 3)
        for ci, (core, (tx, ty)) in enumerate(zip(self.cores, tri_pts)):
            is_act = (ci == self.active_core)
            inf = core.infection_ratio
            danger = (not is_act and inf >= 0.35)
            d_pulse = (0.5 + 0.5 * math.sin(self.elapsed * 10.0)) if danger else 0.0
            col = HUD_RED if inf >= 0.45 else (HUD_AMBER_BRIGHT if inf >= 0.2 else core.accent)
            box = pygame.Rect(tx - 78, ty - 42, 156, 84)
            self.core_btns.append(box)
            bg_c = (int(34 + 62 * d_pulse), 14, 18) if danger else ((24, 34, 42) if is_act else (12, 18, 22))
            pygame.draw.rect(surf, bg_c, box)
            pygame.draw.rect(surf, HUD_WHITE if is_act else (HUD_RED if danger else col), box, 4 if danger else (3 if is_act else 2))
            surf.blit(self.f_xs.render(f"[{ci+1}] {core.code}", True, HUD_WHITE if is_act else col), (box.x + 10, box.y + 8))
            surf.blit(self.f_xs.render(tr(core.role)[:12], True, (170, 188, 196)), (box.x + 10, box.y + 28))
            surf.blit(self.f_sm.render(f"{int(inf * 100)}% {tr(core.status_label)}", True, col), (box.x + 10, box.y + 52))
            if danger and d_pulse > 0.35:
                db = self.f_xs.render("! DANGER !", True, HUD_WHITE)
                pygame.draw.rect(surf, HUD_RED, (box.centerx - db.get_width() // 2 - 6, box.y - 18, db.get_width() + 12, 18))
                surf.blit(db, (box.centerx - db.get_width() // 2, box.y - 18))

        # Self-Destruct Vote Meter
        sd_box = pygame.Rect(24, 356, 316, 118)
        pygame.draw.rect(surf, (20, 10, 12), sd_box)
        pygame.draw.rect(surf, HUD_RED if self.self_destruct > 65 else HUD_AMBER, sd_box, 2)
        surf.blit(self.f_sm.render("NERV本部 自爆決議進行度", True, HUD_RED), (sd_box.x + 16, sd_box.y + 12))
        surf.blit(self.f_big.render(f"{self.self_destruct:04.1f}%", True, HUD_RED if self.self_destruct > 65 else HUD_AMBER_BRIGHT), (sd_box.x + 16, sd_box.y + 38))
        pygame.draw.rect(surf, (44, 16, 18), (sd_box.x + 16, sd_box.y + 92, 284, 14))
        pygame.draw.rect(surf, HUD_RED, (sd_box.x + 16, sd_box.y + 92, int(284 * min(1.0, self.self_destruct / 100.0)), 14))

        # Emergency Rollback Panel
        rb_box = pygame.Rect(24, 492, 316, 86)
        rb_ready = self.rollback_cd <= 0.0
        pygame.draw.rect(surf, (14, 30, 26) if rb_ready else (18, 20, 24), rb_box)
        pygame.draw.rect(surf, HUD_GREEN if rb_ready else (110, 120, 130), rb_box, 2)
        surf.blit(self.f_sm.render("[SPACE] 律子・緊急ロールバック", True, HUD_GREEN if rb_ready else (160, 166, 174)), (rb_box.x + 14, rb_box.y + 14))
        rb_txt = "準備完了！3ノード即時浄化＆-8%" if rb_ready else f"再展開まで：{self.rollback_cd:.1f}s"
        surf.blit(self.f_xs.render(rb_txt, True, HUD_WHITE), (rb_box.x + 14, rb_box.y + 48))

        # --- CENTER STAGE: 19-Node Interactive Hexagonal Circuit Grid ---
        core = self.cores[self.active_core]
        hdr = f"ACTIVE CORE // {core.code}  (隔離壁残: {core.quarantines_left})"
        ht = self.f_md.render(hdr, True, core.accent)
        surf.blit(ht, (int(self.grid_cx) - ht.get_width() // 2, 92))
        pygame.draw.circle(surf, (22, 46, 48), (int(self.grid_cx), int(self.grid_cy)), 244, 2)

        # Glowing circuit trace links between hex neighbors
        for n in core.nodes:
            for nb_i in n.neighbors:
                if nb_i > n.idx:
                    nb = core.nodes[nb_i]
                    lcol = (180, 36, 44) if ("infected" in (n.state, nb.state) or "mutant" in (n.state, nb.state)) else (26, 74, 72)
                    pygame.draw.line(surf, lcol, (int(n.cx), int(n.cy)), (int(nb.cx), int(nb.cy)), 3)

        # Draw 19 interactive Hex Nodes
        for n in core.nodes:
            pts = _hex_points(n.cx, n.cy, self.hex_r * 0.88)
            pulse = 0.5 + 0.5 * math.sin(self.elapsed * 9.0 + n.idx)
            if n.state == "clean":
                bg, bd = (16, 42, 34), (48, 168, 118)
            elif n.state == "firewall":
                bg, bd = (72, 50, 12), HUD_AMBER_BRIGHT
            elif n.state == "quarantine":
                bg, bd = (16, 56, 74), HUD_CYAN
            elif n.state == "infected":
                bg, bd = (int(110 + 70 * pulse), 18, 26), HUD_RED
            elif n.state == "mutant":
                bg, bd = (int(120 + 60 * pulse), 22, 110), (255, 86, 220)
            else:  # inject_target
                bg, bd = (24, 108, 152), HUD_WHITE
            if n.idx == self.hovered_node:
                bd = HUD_WHITE
            pygame.draw.polygon(surf, bg, pts)
            pygame.draw.polygon(surf, bd, pts, 3 if n.idx == self.hovered_node or n.state == "inject_target" else 2)
            if n.state == "inject_target":
                kt = self.f_lg.render(n.inject_key, True, HUD_WHITE)
                surf.blit(kt, (int(n.cx) - kt.get_width() // 2, int(n.cy) - kt.get_height() // 2))
            elif n.state in ("firewall", "quarantine"):
                tt = self.f_xs.render(f"{n.timer:.0f}s", True, HUD_WHITE)
                surf.blit(tt, (int(n.cx) - tt.get_width() // 2, int(n.cy) - 8))
            elif n.state in ("infected", "mutant"):
                lbl = "VIR" if n.state == "infected" else "MUT"
                tt = self.f_xs.render(lbl, True, HUD_WHITE)
                surf.blit(tt, (int(n.cx) - tt.get_width() // 2, int(n.cy) - 8))

        # Expanding hexagonal ring ripples on node actions!
        for rcx, rcy, rr, rlife, rmax, rcol in self.ripples:
            alpha = max(0, min(255, int(230 * (rlife / max(rmax, 1e-4)))))
            rs = pygame.Surface((int(rr * 2 + 12), int(rr * 2 + 12)), pygame.SRCALPHA)
            pts_r = _hex_points(rr + 6, rr + 6, rr)
            pygame.draw.polygon(rs, (*rcol, alpha), pts_r, 3)
            surf.blit(rs, (int(rcx - rr - 6), int(rcy - rr - 6)))

        # --- RIGHT COLUMN: Evolution Code Progress + Score + Ritsuko/Misato Comms ---
        ev_box = pygame.Rect(940, 96, 316, 128)
        pygame.draw.rect(surf, (12, 22, 28), ev_box)
        pygame.draw.rect(surf, HUD_CYAN, ev_box, 2)
        if self.phase < 3:
            surf.blit(self.f_sm.render("逆向進化コード解析度", True, HUD_CYAN), (ev_box.x + 16, ev_box.y + 12))
            surf.blit(self.f_lg.render(f"{int(self.evo_code)}%", True, HUD_WHITE), (ev_box.x + 16, ev_box.y + 38))
            pygame.draw.rect(surf, (18, 36, 46), (ev_box.x + 16, ev_box.y + 92, 284, 16))
            pygame.draw.rect(surf, HUD_CYAN, (ev_box.x + 16, ev_box.y + 92, int(284 * self.evo_code / 100.0), 16))
        else:
            surf.blit(self.f_sm.render("CASPER-3 逆向コード注入", True, HUD_AMBER_BRIGHT), (ev_box.x + 16, ev_box.y + 12))
            surf.blit(self.f_lg.render(f"{self.inject_done} / {self.inject_total}", True, HUD_CYAN), (ev_box.x + 16, ev_box.y + 38))
            pygame.draw.rect(surf, (18, 36, 46), (ev_box.x + 16, ev_box.y + 92, 284, 16))
            pygame.draw.rect(surf, HUD_GREEN, (ev_box.x + 16, ev_box.y + 92, int(284 * self.inject_done / self.inject_total), 16))

        sc_box = pygame.Rect(940, 240, 316, 74)
        pygame.draw.rect(surf, (12, 18, 24), sc_box)
        pygame.draw.rect(surf, HUD_AMBER, sc_box, 2)
        surf.blit(self.f_sm.render(f"SCORE: {self.score:,}   |   COMBO: {self.combo}", True, HUD_AMBER_BRIGHT), (sc_box.x + 16, sc_box.y + 14))
        surf.blit(self.f_xs.render(f"浄化ノード数：{self.cleansed}", True, HUD_WHITE), (sc_box.x + 16, sc_box.y + 44))

        cm_box = pygame.Rect(940, 330, 316, 310)
        pygame.draw.rect(surf, (10, 14, 20), cm_box)
        pygame.draw.rect(surf, (68, 126, 134), cm_box, 2)
        surf.blit(self.f_xs.render("NERV 発令所・戦術無線ログ", True, HUD_CYAN), (cm_box.x + 14, cm_box.y + 10))
        cy = cm_box.y + 36
        for spk, txt, col in self.comms[-5:]:
            surf.blit(self.f_xs.render(f"[{tr(spk)}]", True, col), (cm_box.x + 14, cy))
            surf.blit(self.f_xs.render(tr(txt)[:18], True, HUD_WHITE), (cm_box.x + 14, cy + 18))
            if len(tr(txt)) > 18:
                surf.blit(self.f_xs.render(tr(txt)[18:36], True, HUD_WHITE), (cm_box.x + 14, cy + 34))
            cy += 52

        # Bottom Controls Bar
        ctrl = self.f_xs.render("左クリック: 浄化 / 防火壁  |  右クリック: 隔離壁  |  [1/2/3] 核切替  |  [SPACE] ロールバック  |  [ESC] 戻る", True, HUD_WHITE)
        pygame.draw.rect(surf, (12, 16, 22, 232), (w // 2 - ctrl.get_width() // 2 - 18, h - 40, ctrl.get_width() + 36, 30))
        pygame.draw.rect(surf, HUD_AMBER, (w // 2 - ctrl.get_width() // 2 - 18, h - 40, ctrl.get_width() + 36, 30), 1)
        surf.blit(ctrl, (w // 2 - ctrl.get_width() // 2, h - 34))

        # Victory / Defeat Overlay
        if self.victory or self.defeat:
            dim = pygame.Surface((w, h), pygame.SRCALPHA)
            dim.fill((6, 18, 12, 210) if self.victory else (28, 6, 8, 215))
            surf.blit(dim, (0, 0))
            if self.victory:
                t1 = self.f_big.render(f"自爆阻止成功 // {self.self_destruct:04.1f}% 停止!!", True, HUD_GREEN)
                t2 = self.f_md.render(f"第11の使徒・イロウル 進化促進→自滅完了   評価: {self.get_rank()}   SCORE: {self.score:,}", True, HUD_CYAN)
            else:
                t1 = self.f_big.render("NERV本部・自爆シークエンス完了", True, HUD_RED)
                t2 = self.f_md.render(f"MAGIシステム完全侵食   SCORE: {self.score:,}", True, HUD_WHITE)
            t3 = self.f_sm.render("[R] リトライ   |   [SPACE / ESC] ロビーへ戻る", True, HUD_AMBER_BRIGHT)
            surf.blit(t1, (w // 2 - t1.get_width() // 2, h // 2 - 74))
            surf.blit(t2, (w // 2 - t2.get_width() // 2, h // 2 + 2))
            surf.blit(t3, (w // 2 - t3.get_width() // 2, h // 2 + 56))
