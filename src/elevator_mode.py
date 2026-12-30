"""TV Episode 22 Tribute: 60-Second Static Elevator Silence Battle (4 Cast Pairs, 3D Pen Pen Portrait & Ambient Hum)."""

from __future__ import annotations

from dataclasses import dataclass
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
from src.hud import draw_hex_polygon, load_eva_font
from src.i18n import tr
from src.input_sys import SCAN_R


@dataclass(frozen=True)
class CastPair:
    pair_id: str
    label: str
    left_key: str
    right_key: str
    left_name: str
    right_name: str
    accent: tuple[int, int, int]
    banters: tuple[tuple[str, str, str], ...]
    glares: tuple[tuple[str, str, str], ...]
    thoughts: tuple[tuple[str, str], ...]
    door_annoy: tuple[str, str]


CAST_PAIRS: tuple[CastPair, ...] = (
    CastPair(
        pair_id="rei_asuka",
        label="綾波レイ × アスカ",
        left_key="rei",
        right_key="asuka",
        left_name="綾波レイ",
        right_name="惣流・アスカ",
        accent=(255, 118, 86),
        banters=(
            ("R", "惣流・アスカ", "……あんたさ、よくそんな無表情で立っていられるわね。"),
            ("L", "綾波レイ", "私は命令されたから乗っているだけ。あなたは？"),
            ("R", "惣流・アスカ", "エヴァは私の居場所よ！……別にアンタに説明する必要ないけど。"),
            ("L", "綾波レイ", "……そう。心を開けば、少しは楽になるかもしれない。"),
            ("R", "惣流・アスカ", "生意気言わないで！私は誰にも頼ったりしないの！"),
            ("L", "綾波レイ", "人形じゃないもの。……あなたも、私も。"),
            ("R", "惣流・アスカ", "っ……ほんと、アンタといると調子が狂うわ。"),
        ),
        glares=(
            ("R", "惣流・アスカ", "何ジロジロ見てんのよ！ファーストのくせに不気味ね！"),
            ("L", "綾波レイ", "……あなたの目に、少しだけ焦りが見える。"),
            ("R", "惣流・アスカ", "ちっ……目を逸らすんじゃないわよ、バカ。"),
            ("L", "綾波レイ", "……そのプラグスーツ、少し赤すぎる。"),
            ("R", "惣流・アスカ", "ほっといてよ！赤はエースの証なんだから！"),
        ),
        thoughts=(
            ("L", "（碇くんは、今どうしているんだろう……）"),
            ("R", "（あと何十秒なのよ……早くB-60に着きなさい！）"),
            ("L", "（静かな空間。でも、少しだけ息苦しい。）"),
            ("R", "（絶対に先に口なんか利かないんだから……）"),
            ("L", "（エレベーターの振動が、鼓動みたいに聞こえる。）"),
        ),
        door_annoy=("惣流・アスカ", "ちょっと！何回押しても速くならないわよ！"),
    ),
    CastPair(
        pair_id="misato_ritsuko",
        label="ミサト × リツコ",
        left_key="misato",
        right_key="ritsuko",
        left_name="葛城ミサト",
        right_name="赤木リツコ",
        accent=(196, 138, 255),
        banters=(
            ("L", "葛城ミサト", "ねえリツコ、今日のMAGI機密ログ……少し隠してない？"),
            ("R", "赤木リツコ", "技術部の管轄よ。作戦部長が全部知る必要はないわ。"),
            ("L", "葛城ミサト", "大学時代から変わらないわね。帰りにビール付き合ってよ。"),
            ("R", "赤木リツコ", "……仕方ないわね。缶ビール2本までよ、ミサト。"),
            ("L", "葛城ミサト", "最近のシンジくん、少し無理してる気がして……"),
            ("R", "赤木リツコ", "あの子は思ったより強いわ。でも、私たちが背負いすぎね。"),
            ("L", "葛城ミサト", "……ありがとう、リツコ。あなたがいて助かるわ。"),
        ),
        glares=(
            ("R", "赤木リツコ", "視線が痛いわ。また報告書の期限を忘れてるんでしょう？"),
            ("L", "葛城ミサト", "あっはは……その、ペンペンが書類の上で昼寝しててさぁ。"),
            ("R", "赤木リツコ", "それ、昨日と同じ言い訳よ。"),
            ("L", "葛城ミサト", "ねえ、今日のコーヒーいつもより苦くない？"),
            ("R", "赤木リツコ", "徹夜明けの舌に言われても困るわ。"),
        ),
        thoughts=(
            ("L", "（この子たちを、これ以上戦わせたくないのに……）"),
            ("R", "（母さんの残したMAGIだけは、私が守らないと。）"),
            ("L", "（あー、冷えたエビスが飲みたいなぁ……）"),
            ("R", "（ミサト、本当は誰より優しいのよね。）"),
            ("L", "（この静けさ、なんだか学生時代を思い出す。）"),
        ),
        door_annoy=("赤木リツコ", "エレベーターの電子回路に負荷をかけないでちょうだい。"),
    ),
    CastPair(
        pair_id="kaworu_mari",
        label="カヲル × マリ",
        left_key="kaworu",
        right_key="mari",
        left_name="渚カヲル",
        right_name="真希波・マリ",
        accent=(132, 224, 255),
        banters=(
            ("R", "真希波・マリ", "へぇ～、君が噂のガラスの少年？いい匂いがするね♪"),
            ("L", "渚カヲル", "君も不思議な歌をまとっている。時を超えた香りだね。"),
            ("R", "真希波・マリ", "ワンコ君のこと、泣かせたらコネメガネが許さないよ？"),
            ("L", "渚カヲル", "ふふ……僕はただ、シンジ君に幸せになってほしいだけさ。"),
            ("R", "真希波・マリ", "あ～、そのセリフずるいなー！女子ウケ抜群でしょそれ。"),
            ("L", "渚カヲル", "音楽と同じさ。響き合う心に嘘はいらない。"),
            ("R", "真希波・マリ", "よし！じゃあ今度、ピアノと鼻歌でセッションしよっか♪"),
        ),
        glares=(
            ("L", "渚カヲル", "まっすぐな瞳だね。僕の心まで透けて見えそうだよ。"),
            ("R", "真希波・マリ", "おっと、ミステリアスぶってもお見通しだぞ～♪"),
            ("L", "渚カヲル", "敵わないな。君の前では芝居ができない。"),
            ("R", "真希波・マリ", "眼鏡の奥、ちゃんと見てるからねー？"),
            ("L", "渚カヲル", "君の自由さは、少しだけ羨ましいよ。"),
        ),
        thoughts=(
            ("L", "（また、この螺旋を巡るのか……）"),
            ("R", "（にゃー、このエレベーターBGMくらい掛けてほしいね）"),
            ("L", "（60秒の静寂……まるで連弾の休符のようだ。）"),
            ("R", "（ワンコ君、この二人をどう思うかな～）"),
            ("L", "（そろそろB-60。新しい音が始まる。）"),
        ),
        door_annoy=("真希波・マリ", "おっとせっかちさん？それ連打しても加速しないよー！"),
    ),
    CastPair(
        pair_id="rei_q_asuka_q",
        label="アヤナミ × アスカ(Q)",
        left_key="rei_q",
        right_key="asuka_q",
        left_name="アヤナミ(仮称)",
        right_name="式波・アスカ(WILLE)",
        accent=(255, 96, 112),
        banters=(
            ("L", "アヤナミ(仮称)", "おはよう。……これが、挨拶という言葉？"),
            ("R", "式波・アスカ(WILLE)", "……今は昼よ。ほんと、あんたも変わってるわね。"),
            ("L", "アヤナミ(仮称)", "おにぎり、食べる？田んぼで覚えた味。"),
            ("R", "式波・アスカ(WILLE)", "ふん、帰艦したらもらっといてあげるわよ……ありがとう。"),
            ("L", "アヤナミ(仮称)", "ありがとう……いい響き。心が温かい。"),
            ("R", "式波・アスカ(WILLE)", "っ……そういう純粋なとこ、ちょっとずるいのよ。"),
            ("L", "アヤナミ(仮称)", "あなたも、第3村に来るといい。"),
        ),
        glares=(
            ("R", "式波・アスカ(WILLE)", "眼帯、気になんの？ま、昔の傷みたいなもんよ。"),
            ("L", "アヤナミ(仮称)", "……痛くない？さすってあげようか？"),
            ("R", "式波・アスカ(WILLE)", "ばっ、バカ！距離が近いのよ！"),
            ("L", "アヤナミ(仮称)", "あなたの髪、夕陽の色に似ている。"),
            ("R", "式波・アスカ(WILLE)", "……べ、別に嬉しくなんかないんだからね。"),
        ),
        thoughts=(
            ("L", "（おやすみ、ありがとう……次はどんな言葉を覚えよう。）"),
            ("R", "（14年経っても、この静けさは苦手だわ……）"),
            ("L", "（この人も、ポカポカするといいのに。）"),
            ("R", "（……昔のアイツとは、やっぱり違うのよね。）"),
            ("L", "（名前、私もいつか欲しいな。）"),
        ),
        door_annoy=("式波・アスカ(WILLE)", "壊したらアンタの整備代に回すわよ！"),
    ),
)


class ElevatorSilenceScene:
    """Interactive 60-second static elevator silence survival battle with crisp 3D Pen Pen cameo & ambient hum."""

    def __init__(self, assets_dir: Path, sound: SoundEngine, archive=None, pair_index: int = 0) -> None:
        self.assets_dir = assets_dir
        self.sound = sound
        self.archive = archive
        self.pair_idx = pair_index % len(CAST_PAIRS)
        self.finished = False

        self.f_big = load_eva_font(44, serif=True, bold=True)
        self.f_lg = load_eva_font(28, serif=True, bold=True)
        self.f_md = load_eva_font(21, serif=False, bold=True)
        self.f_sm = load_eva_font(16, serif=False, bold=True)
        self.f_xs = load_eva_font(14, serif=False, bold=True)

        self.portraits: dict[str, pygame.Surface] = {}
        gal_dir = assets_dir if (assets_dir / "char_rei.png").exists() else (assets_dir / "galgame")
        needed = {cp.left_key for cp in CAST_PAIRS} | {cp.right_key for cp in CAST_PAIRS}
        for key in needed:
            p = gal_dir / f"char_{key}.png"
            if p.exists():
                try:
                    raw = pygame.image.load(str(p)).convert_alpha()
                    target_h = 468
                    tw = max(1, int(raw.get_width() * (target_h / max(raw.get_height(), 1))))
                    self.portraits[key] = pygame.transform.smoothscale(raw, (tw, target_h))
                except Exception:
                    pass

        # Load real 3D rendered transparent Pen Pen portrait (replaces flat 2D oval!)
        self.penpen_img: pygame.Surface | None = None
        pp_path = gal_dir / "char_penpen.png"
        if pp_path.exists():
            try:
                raw_pp = pygame.image.load(str(pp_path)).convert_alpha()
                th = 196
                tw = max(1, int(raw_pp.get_width() * (th / max(raw_pp.get_height(), 1))))
                self.penpen_img = pygame.transform.smoothscale(raw_pp, (tw, th))
            except Exception:
                pass

        self.action_rects: list[pygame.Rect] = []
        self.pair_rects: list[pygame.Rect] = []
        self._reset_run()

    def _reset_run(self) -> None:
        self.time_left = 60.0
        self.elapsed = 0.0
        self.pressure = 16.0
        self.score = 0
        self.streak = 0
        self.banter_idx = 0
        self.glare_idx = 0
        self.thought_idx = 0
        self.cooldown = 0.0
        self.hum_cd = 0.3
        self.victory = False
        self.defeat = False
        self.outage_done = False
        self.outage_timer = 0.0
        self.penpen_saved = False
        self.penpen_pop = 0.0
        self.glance_side = ""
        self.glance_t = 0.0
        self.shake_t = 0.0
        self.door_jolt = 0.0
        self.active_speaker = ""
        self.active_line = ""
        self.active_side = ""
        self.line_timer = 0.0
        self.thought_text = ""
        self.thought_side = ""
        self.thought_t = 0.0
        self.sound.stop_bgm()

    @property
    def pair(self) -> CastPair:
        return CAST_PAIRS[self.pair_idx]

    def get_rank(self) -> str:
        if self.score >= 3400:
            return "S"
        if self.score >= 2400:
            return "A"
        if self.score >= 1500:
            return "B"
        return "C"

    def _save_record(self) -> None:
        if self.archive and self.score > 0:
            self.archive.record_mode_score("elevator", int(self.score), self.get_rank())
            if self.victory:
                self.archive.record_elevator_pair(self.pair.pair_id)

    def _do_action(self, idx: int) -> None:
        if self.victory or self.defeat or self.cooldown > 0.0:
            return
        p = self.pair
        if idx == 0:
            self.streak += 1
            gain = 180 + min(220, self.streak * 40)
            self.score += gain
            if self.pressure < 68.0:
                self.pressure = max(0.0, self.pressure - 9.0)
            else:
                self.pressure = min(100.0, self.pressure + 4.5)
            side, th = p.thoughts[self.thought_idx % len(p.thoughts)]
            self.thought_idx += 1
            self.thought_side = side
            self.thought_text = th
            self.thought_t = 3.2
            self.cooldown = 1.9
            self.sound.play("tv_click", 0.04)
        elif idx == 1:
            self.streak = 0
            side, spk, line = p.glares[self.glare_idx % len(p.glares)]
            self.glare_idx += 1
            self.glance_side = side
            self.glance_t = 1.6
            if random.random() < 0.56:
                self.pressure = max(0.0, self.pressure - 12.0)
                self.score += 240
            else:
                self.pressure = min(100.0, self.pressure + 9.0)
                self.score += 110
            self.active_side, self.active_speaker, self.active_line = side, spk, line
            self.line_timer = 3.4
            self.cooldown = 2.0
            self.sound.play("vn_blip", 0.05)
        elif idx == 2:
            self.streak = 0
            side, spk, line = p.banters[self.banter_idx % len(p.banters)]
            self.banter_idx += 1
            self.pressure = max(0.0, self.pressure - 18.0)
            self.score += 320
            self.active_side, self.active_speaker, self.active_line = side, spk, line
            self.line_timer = 3.8
            self.cooldown = 2.4
            self.sound.play("vn_choice", 0.05)
        elif idx == 3:
            self.time_left = max(0.1, self.time_left - 2.2)
            self.pressure = min(100.0, self.pressure + 8.5)
            self.score += 130
            self.door_jolt = 0.35
            spk, line = p.door_annoy
            self.active_side, self.active_speaker, self.active_line = "R", spk, line
            self.line_timer = 2.5
            self.cooldown = 0.9
            self.sound.play("tv_click", 0.06)

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.KEYDOWN:
            sc = getattr(event, "scancode", 0)
            if event.key == pygame.K_ESCAPE:
                self._save_record()
                self.finished = True
                return
            if event.key == pygame.K_TAB:
                self.pair_idx = (self.pair_idx + 1) % len(CAST_PAIRS)
                self.sound.play("unit_switch", 0.05)
                self._reset_run()
                return
            if self.victory or self.defeat:
                if event.key == pygame.K_r or sc == SCAN_R:
                    self._reset_run()
                elif event.key in (pygame.K_SPACE, pygame.K_RETURN):
                    self.finished = True
                return
            if event.key == pygame.K_SPACE and self.outage_timer > 0.0 and not self.penpen_saved:
                self.penpen_saved = True
                self.pressure = max(0.0, self.pressure - 26.0)
                self.score += 600
                self.sound.play("penpen_squawk", 0.14)
                self.active_side = "C"
                self.active_speaker = "ペンペン"
                self.active_line = "クェッ！（冷えたエビス缶を差し出した！）"
                self.line_timer = 3.0
                return
            for i, kc in enumerate((pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4)):
                if event.key == kc:
                    self._do_action(i)
                    return

        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            mx, my = event.pos
            for idx, r in enumerate(self.pair_rects):
                if r.collidepoint(mx, my):
                    self.pair_idx = idx
                    self.sound.play("unit_switch", 0.05)
                    self._reset_run()
                    return
            if self.victory or self.defeat:
                return
            for i, r in enumerate(self.action_rects):
                if r.collidepoint(mx, my):
                    self._do_action(i)
                    return

    def update(self, dt: float) -> None:
        dt = min(dt, 0.05)
        self.elapsed += dt
        self.cooldown = max(0.0, self.cooldown - dt)
        self.glance_t = max(0.0, self.glance_t - dt)
        self.shake_t = max(0.0, self.shake_t - dt)
        self.door_jolt = max(0.0, self.door_jolt - dt)
        self.line_timer = max(0.0, self.line_timer - dt)
        self.thought_t = max(0.0, self.thought_t - dt)
        if self.victory or self.defeat:
            return

        # Atmospheric low-frequency elevator cabin hum during normal descent!
        if self.outage_timer <= 0.0:
            self.hum_cd -= dt
            if self.hum_cd <= 0.0:
                self.sound.play("elevator_hum", 0.08)
                self.hum_cd = 1.55

        self.time_left = max(0.0, self.time_left - dt)
        if not self.outage_done and self.time_left <= 29.0:
            self.outage_done = True
            self.outage_timer = 7.5
            self.shake_t = 0.65
            self.sound.play("nerv_alarm", 0.22)
            self.active_side = "C"
            self.active_speaker = "非常放送"
            self.active_line = "一時停電発生！下からペンペンが現れた！[SPACE] で撫でよう！"
            self.line_timer = 4.2

        if self.outage_timer > 0.0:
            self.outage_timer = max(0.0, self.outage_timer - dt)
            self.penpen_pop = min(1.0, self.penpen_pop + dt * 3.8)
            self.pressure = min(100.0, self.pressure + dt * 3.0)
        else:
            self.penpen_pop = max(0.0, self.penpen_pop - dt * 3.2)
            self.pressure = min(100.0, self.pressure + dt * 2.2)

        if self.pressure >= 100.0:
            self.defeat = True
            self._save_record()
            self.sound.play("hit", 0.14)
        elif self.time_left <= 0.0:
            self.victory = True
            self.score += int((100.0 - self.pressure) * 18) + 800
            self._save_record()
            self.sound.play("congratulations", 0.22)

    def render(self, surf: pygame.Surface) -> None:
        w, h = WINDOW_WIDTH, WINDOW_HEIGHT
        p = self.pair
        in_outage = (self.outage_timer > 0.0)
        sx = int(math.sin(self.elapsed * 42.0) * 6.0) if self.shake_t > 0.0 else 0
        sy = int(math.cos(self.elapsed * 37.0) * 4.0) if self.shake_t > 0.0 else 0

        surf.fill((24, 10, 14) if in_outage else (52, 56, 62))
        for rx in range(0, w, 92):
            c_rib = (36, 16, 20) if in_outage else (66, 70, 78)
            pygame.draw.line(surf, c_rib, (rx + sx, 0), (rx + sx, h), 3)
            pygame.draw.line(surf, (18, 10, 14) if in_outage else (34, 38, 44), (rx + 4 + sx, 0), (rx + 4 + sx, h), 2)
        scroll_y = int((self.elapsed * 48.0) % 140)
        for gy in range(-140 + scroll_y, h, 140):
            gc = (110, 24, 30) if in_outage else (88, 96, 108)
            pygame.draw.rect(surf, gc, (24 + sx, gy, 10, 44))
            pygame.draw.rect(surf, gc, (w - 34 + sx, gy, 10, 44))

        seam_x = w // 2 + sx + (int(math.sin(self.elapsed * 60.0) * 4) if self.door_jolt > 0 else 0)
        pygame.draw.rect(surf, (38, 14, 18) if in_outage else (76, 82, 90), (220 + sx, 94, w - 440, h - 180))
        pygame.draw.rect(surf, (16, 12, 16) if in_outage else (28, 30, 36), (220 + sx, 94, w - 440, h - 180), 4)
        pygame.draw.line(surf, (14, 8, 10) if in_outage else (22, 24, 28), (seam_x, 96), (seam_x, h - 88), 5)

        if in_outage:
            pulse = 0.5 + 0.5 * math.sin(self.elapsed * 6.5)
            em_surf = pygame.Surface((w, h), pygame.SRCALPHA)
            em_surf.fill((160, 18, 22, int(68 * pulse)))
            surf.blit(em_surf, (0, 0))
            pygame.draw.rect(surf, (255, 68, 68), (w // 2 - 140, 8, 280, 12))
        else:
            flk = 240 if math.sin(self.elapsed * 19.0) > -0.92 else 185
            pygame.draw.rect(surf, (flk, flk + 4, 255), (300, 8, w - 600, 14))

        l_img = self.portraits.get(p.left_key)
        r_img = self.portraits.get(p.right_key)
        bob_l = math.sin(self.elapsed * 1.4) * 2.5
        bob_r = math.sin(self.elapsed * 1.3 + 1.1) * 2.5
        shift_l = 22 if (self.glance_t > 0 and self.glance_side == "L") else 0
        shift_r = -22 if (self.glance_t > 0 and self.glance_side == "R") else 0
        if l_img is not None:
            surf.blit(l_img, (415 - l_img.get_width() // 2 + shift_l + sx, h - 134 - l_img.get_height() + int(bob_l) + sy))
        if r_img is not None:
            surf.blit(r_img, (865 - r_img.get_width() // 2 + shift_r + sx, h - 134 - r_img.get_height() + int(bob_r) + sy))

        if self.pressure > 52.0:
            drop_y = 200 + int((self.elapsed * 22.0) % 18)
            for dx in (352, 928):
                pygame.draw.polygon(surf, (130, 224, 255), [(dx, drop_y - 10), (dx - 8, drop_y + 10), (dx + 8, drop_y + 10)])
                pygame.draw.circle(surf, (130, 224, 255), (dx, drop_y + 10), 8)

        if self.thought_t > 0.0 and self.thought_text:
            tx = 120 if self.thought_side == "L" else 690
            ty = 176
            ts = self.f_xs.render(tr(self.thought_text), True, (226, 236, 255))
            tb = pygame.Rect(tx, ty, ts.get_width() + 28, 36)
            pygame.draw.rect(surf, (16, 22, 34, 226), tb, border_radius=8)
            pygame.draw.rect(surf, (138, 198, 255), tb, 2, border_radius=8)
            surf.blit(ts, (tb.x + 14, tb.y + 9))

        # High-res 3D Pen Pen portrait popping up cleanly above dialogue box!
        if self.penpen_pop > 0.02:
            px = w // 2
            py = int(h - 246 - self.penpen_pop * 196)
            if self.penpen_img is not None:
                surf.blit(self.penpen_img, (px - self.penpen_img.get_width() // 2, py))
            else:
                pygame.draw.ellipse(surf, (24, 28, 38), (px - 42, py + 40, 84, 98))
            if not self.penpen_saved:
                ptip = self.f_xs.render("[SPACE] ペンペンを撫でる (-26% 気まずさ)", True, HUD_AMBER_BRIGHT)
                pygame.draw.rect(surf, (14, 10, 22, 232), (px - ptip.get_width() // 2 - 12, py - 28, ptip.get_width() + 24, 26))
                pygame.draw.rect(surf, HUD_AMBER_BRIGHT, (px - ptip.get_width() // 2 - 12, py - 28, ptip.get_width() + 24, 26), 1)
                surf.blit(ptip, (px - ptip.get_width() // 2, py - 24))

        pygame.draw.rect(surf, (12, 10, 20, 236), (0, 0, w, 86))
        pygame.draw.line(surf, HUD_AMBER, (0, 86), (w, 86), 2)
        draw_hex_polygon(surf, 38, 43, 18, p.accent, 2)
        surf.blit(self.f_sm.render("TV第22話・静止エレベーター", True, HUD_WHITE), (66, 14))
        self.pair_rects = []
        for idx, cp in enumerate(CAST_PAIRS):
            pr = pygame.Rect(66 + idx * 144, 44, 138, 30)
            self.pair_rects.append(pr)
            act = (idx == self.pair_idx)
            pygame.draw.rect(surf, (58, 30, 44) if act else (22, 20, 32), pr)
            pygame.draw.rect(surf, cp.accent if act else (90, 92, 108), pr, 2 if act else 1)
            pl = self.f_xs.render(cp.label[:9], True, HUD_WHITE if act else (182, 184, 198))
            surf.blit(pl, (pr.centerx - pl.get_width() // 2, pr.y + 7))

        floor_num = max(1, min(60, int(1 + (60.0 - self.time_left) * (59.0 / 60.0))))
        led_r = pygame.Rect(674, 14, 196, 58)
        pygame.draw.rect(surf, (8, 8, 12), led_r)
        pygame.draw.rect(surf, HUD_RED if in_outage else HUD_AMBER_BRIGHT, led_r, 2)
        ft = self.f_lg.render(f"B-{floor_num:02d}  {self.time_left:04.1f}s", True, HUD_RED if in_outage else HUD_AMBER_BRIGHT)
        surf.blit(ft, (led_r.centerx - ft.get_width() // 2, led_r.y + 12))

        gr = pygame.Rect(900, 18, 344, 24)
        pcol = HUD_RED if self.pressure >= 72 else (HUD_AMBER_BRIGHT if self.pressure >= 42 else HUD_CYAN)
        surf.blit(self.f_xs.render(f"気まずさ圧力：{int(self.pressure)}%   |   SCORE: {self.score:,}   |   連撃: {self.streak}", True, pcol), (900, 48))
        pygame.draw.rect(surf, (28, 22, 34), gr)
        pygame.draw.rect(surf, pcol, (gr.x, gr.y, int(gr.w * min(1.0, self.pressure / 100.0)), gr.h))
        pygame.draw.rect(surf, HUD_WHITE, gr, 2)

        if self.line_timer > 0.0 and self.active_line:
            db = pygame.Rect(140, h - 246, w - 280, 92)
            pygame.draw.rect(surf, (10, 8, 18, 232), db)
            pygame.draw.rect(surf, p.accent if self.active_side != "C" else HUD_AMBER_BRIGHT, db, 2)
            surf.blit(self.f_sm.render(tr(self.active_speaker), True, p.accent if self.active_side != "C" else HUD_AMBER_BRIGHT), (db.x + 22, db.y + 12))
            surf.blit(self.f_md.render(tr(self.active_line), True, HUD_WHITE), (db.x + 22, db.y + 44))

        pygame.draw.rect(surf, (12, 10, 20, 242), (0, h - 134, w, 134))
        pygame.draw.line(surf, HUD_AMBER, (0, h - 134), (w, h - 134), 2)
        actions = [
            ("[1] 沈黙を貫く", "耐寂連撃で高得点 / 圧力抑制", HUD_CYAN),
            ("[2] そっと横目で見る", "反応次第で圧力増減・名台詞", (200, 148, 255)),
            ("[3] 強引に話題を振る", "圧力 -18%・原作風掛け合い", HUD_GREEN),
            ("[4] 閉ボタン連打", "時間 -2.2s / 圧力 +8.5%", HUD_RED),
        ]
        self.action_rects = []
        cd_on = self.cooldown > 0.0
        for i, (atitle, asub, acol) in enumerate(actions):
            ar = pygame.Rect(42 + i * 304, h - 114, 286, 76)
            self.action_rects.append(ar)
            pygame.draw.rect(surf, (20, 18, 28) if cd_on else (26, 22, 38), ar)
            pygame.draw.rect(surf, (88, 90, 104) if cd_on else acol, ar, 2)
            surf.blit(self.f_md.render(atitle, True, (130, 132, 146) if cd_on else HUD_WHITE), (ar.x + 16, ar.y + 12))
            surf.blit(self.f_xs.render(asub, True, (120, 122, 136) if cd_on else acol), (ar.x + 16, ar.y + 44))
        foot = self.f_xs.render("[TAB] 搭乗コンビ切替   |   [1-4] 行動選択   |   [SPACE] 停電ペンペン   |   [ESC] 戻る", True, (190, 194, 210))
        surf.blit(foot, (w // 2 - foot.get_width() // 2, h - 26))

        if self.victory or self.defeat:
            dim = pygame.Surface((w, h), pygame.SRCALPHA)
            dim.fill((8, 18, 14, 218) if self.victory else (30, 8, 10, 224))
            surf.blit(dim, (0, 0))
            if self.victory:
                t1 = self.f_big.render("GEOFRONT B-60 到着！生還！！", True, HUD_GREEN)
                t2 = self.f_md.render(f"気まずさ {int(self.pressure)}%   |   評価: {self.get_rank()}   |   SCORE: {self.score:,}", True, HUD_CYAN)
            else:
                t1 = self.f_big.render("気まずさ限界突破！", True, HUD_RED)
                t2 = self.f_md.render(f"非常停止ボタンを押してしまった……   SCORE: {self.score:,}", True, HUD_WHITE)
            t3 = self.f_sm.render("[R] リトライ   |   [TAB] 別コンビ   |   [SPACE / ESC] ロビーへ戻る", True, HUD_AMBER_BRIGHT)
            surf.blit(t1, (w // 2 - t1.get_width() // 2, h // 2 - 72))
            surf.blit(t2, (w // 2 - t2.get_width() // 2, h // 2 + 4))
            surf.blit(t3, (w // 2 - t3.get_width() // 2, h // 2 + 56))
