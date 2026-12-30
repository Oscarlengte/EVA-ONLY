"""Main EVA-01 game state machine orchestrating Live 3D Title Screen, Galgame Story, Title Cards & 3D Combat."""

from __future__ import annotations

import ctypes
from datetime import datetime
import math
from pathlib import Path
import random
import sys
import pygame
from pygame.locals import DOUBLEBUF, OPENGL, RESIZABLE
try:
    from pygame._sdl2.video import Window as _SdlWindow
except Exception:
    _SdlWindow = None

from src.animator import EvaAnimator
from src.archive_ui import NervArchiveUI
from src.audio import SoundEngine
from src.combat import ANGEL_SPECS, CombatScene, StoryBuffs
from src.config import (
    DIFFICULTY_ORDER,
    DIFFICULTY_PROFILES,
    EVA_UNITS,
    HUD_AMBER,
    HUD_AMBER_BRIGHT,
    HUD_CYAN,
    HUD_GREEN,
    HUD_RED,
    HUD_WHITE,
    TITLE,
    WINDOW_HEIGHT,
    WINDOW_WIDTH,
    get_app_root,
)
from src.engine3d import Renderer3D
from src.finisher_ui import FinisherOverlay
from src.galgame import GalgameScene, resolve_ending
from src.hud import NervHUD, draw_hex_polygon, load_eva_font
from src.i18n import get_lang, set_lang, toggle_lang, tr
from src.input_sys import (
    SCAN_1,
    SCAN_2,
    SCAN_3,
    SCAN_4,
    SCAN_B,
    SCAN_C,
    SCAN_F,
    SCAN_G,
    SCAN_K,
    SCAN_L,
    SCAN_N,
    SCAN_P,
    SCAN_Q,
    SCAN_R,
    SCAN_V,
    SCAN_X,
    ActionInput,
    disable_windows_ime,
)
from src.math3d import mat4_look_at, mat4_perspective, mat4_trs, vec3
from src.meshes import (
    build_angel_meshes,
    build_environment_and_vfx_meshes,
    build_eva01_assets,
    draw_eva_unit_attachments,
    get_weapon_grip_matrix,
    is_ahoge_filter_active,
    set_ahoge_filter,
)
from src.elevator_mode import ElevatorSilenceScene
from src.instrumentality_mode import InstrumentalityScene
from src.modes import SurvivalWaveScene, SyncRhythmScene, YashimaSniperTrialScene
from src.modes_action import PlayAsAngelScene, SahaquielRunScene, SquadBossRushScene
from src.modes_strategy import HANGAR_PAINTS, NervTacticsRTSScene, Tokyo3LifeSimScene
from src.modes_v10 import EoEMassProdScene, SandboxSetupScene, Village3ReiSimScene, WunderDeckScene
from src.magi_mode import MagiHackScene
from src.penpen_mode import PenPenFridgeScene
from src.tomori_live_mode import TomoriLiveRhythmScene


MENU_SKIN_ORDER = ("tokyo3", "eoe_sea", "village3_sky", "misato_ldk")
MENU_SKIN_LABELS = {
    "tokyo3": "第3新東京市",
    "eoe_sea": "血海の終焉",
    "village3_sky": "第3村の青空",
    "misato_ldk": "ミサト宅LDK",
}
from src.save_sys import SaveArchiveManager
from src.settings_ui import SettingsUI


MASCOT_ROSTER: list[tuple[str, str, str, tuple[int, int, int]]] = [
    ("rei_q", "アヤナミ(第3村)", "char_rei_q", (110, 218, 255)),
    ("rei", "綾波レイ", "char_rei", (86, 206, 255)),
    ("asuka_q", "式波・アスカ(WILLE)", "char_asuka_q", (255, 96, 86)),
    ("asuka", "惣流・アスカ", "char_asuka", (255, 118, 72)),
    ("misato_q", "葛城ミサト艦長", "char_misato_q", (175, 132, 255)),
    ("misato", "葛城ミサト", "char_misato", (202, 138, 255)),
    ("kaworu", "渚カヲル", "char_kaworu", (152, 224, 255)),
    ("mari", "真希波・マリ", "char_mari", (255, 134, 198)),
    ("none", "非表示(3D専念)", "", (160, 158, 175)),
]

# (morning 5-10, noon 11-13, afternoon 14-17, evening 18-22, late_night 23-4)
MASCOT_TIME_GREETINGS: dict[str, tuple[str, str, str, str, str]] = {
    "rei_q": (
        "おはよう。第3村の田んぼ、朝の風が気持ちいい。",
        "お昼ね。おにぎり、握ってみたの……一緒に食べる？",
        "午後の日差しは暖かい。今日覚えた言葉、忘れたくない。",
        "おやすみの前に、もう一度あの曲……聴いてもいい？",
        "もう遅い時間。おやすみ。明日もここで待っているから。",
    ),
    "rei": (
        "おはよう、碇くん。シンクロ率テストの時間よ。",
        "お昼休みね。栄養補給は大事よ、いつでも出撃できるように。",
        "夕陽が教室に差し込んでいる……あなたと戦うのは、嫌じゃない。",
        "夜ね。不安なら、零号機の盾で私があなたを守るもの。",
        "まだ起きているの？……あなたは死なないわ。私が守るもの。",
    ),
    "asuka_q": (
        "起きなさいよバカシンジ！WILLEの警戒網は待ってくれないんだから！",
        "昼メシくらいちゃんと食べなさい。このあとヴンダー甲板の哨戒よ。",
        "ふん、改2号機の獣化【THE BEAST】が見たいの？ついてこれるならね！",
        "今夜もなんとか守り切ったわね……ま、少しは認めてあげてもいいけど。",
        "こんな時間まで起きてて、明日シンクロ率落ちても知らないわよ！",
    ),
    "asuka": (
        "おはようシンジ！今日も弐号機の圧倒的実力を見せてやるわよ！",
        "お昼よ、ぼーっとしないで！どっちのシンクロ率が高いか勝負よ！",
        "第3新東京市の夕暮れ、悪くないでしょ？さあ、特訓に行くわよ！",
        "こんばんは。……べ、別にアンタを待ってたわけじゃないんだからね！",
        "あんたバカぁ！？夜更かししたら明日の出撃に響くでしょ、さっさと寝なさい！",
    ),
    "misato_q": (
        "おはよう。AAAヴンダー全艦戦闘準備完了、今日も頼むわよ。",
        "ブリーフィング終了。今のうちに一息入れておきなさい。",
        "お疲れ様。危ない時はいつでもヴンダーの主砲援護を要請して。",
        "赤い大地の上でも、私たちは一歩ずつ未来を取り戻してみせるわ。",
        "深夜の当直？全部ひとりで抱え込まないで、少し目を閉じなさい。",
    ),
    "misato": (
        "おはよう！冷たいコーヒー飲んで、今日も気合入れて出撃よ！",
        "お昼ね！作戦会議が終わったら、ミサトさんがカレーラーメンおごってあげる♪",
        "いい夕暮れね……さあ、次の使徒迎撃作戦に備えましょう！",
        "こんばんは！無事に使徒を殲滅できたら、今夜は盛大に祝杯よ！サービス、サービスぅ！",
        "夜更かしは厳禁よ。MAGIは私が監視してるから、ゆっくり休みなさい。",
    ),
    "kaworu": (
        "おはよう。朝の光が鍵盤に差し込んでいるよ。また連弾しようか。",
        "こんにちは。君が望むなら、何度でも僕は君のもとへ駆けつけるよ。",
        "夕暮れだね。今度こそ、君だけは幸せにしてみせるよ。",
        "こんばんは。星空の下の君は、以前よりもずっと強い目をしている。",
        "もう深い夜だ。安心して目を閉じていいよ、僕が傍にいるから。",
    ),
    "mari": (
        "おはよーワンコくん♪ 今日のL.C.L.もいい香り、派手に暴れようか！",
        "お昼にゃ！8号機の弾薬満タン、ヴンダー甲板へお散歩行こーよ！",
        "やっほー！8号機の八眼スコープ視界、戦闘中に [C] で試してみてね♪",
        "こんばんはにゃ〜 今日も最高の相棒といい汗かいたね！",
        "おや、深夜の強襲作戦？頼もしいけど、たまには肩の力も抜きなよ〜",
    ),
}

MASCOT_CLICK_LINES: dict[str, list[tuple[str, str]]] = {
    "rei_q": [
        ("ほほえみ", "「ありがとう」……おまじないの言葉。呼ばれると、心がポカポカする。"),
        ("首をかしげる", "第3村には知らない言葉がたくさんある。作戦ロビーから一緒に探してくれる？"),
        ("SDATを握る", "この音楽を聴いていると、ひとりじゃないって思えるの。"),
        ("静かに頷く", "どんなことが起きても、あなたが教えてくれた名前、忘れない。"),
    ],
    "rei": [
        ("かすかに頬を染める", "……ずっと私を見つめて、何か作戦指示があるの？"),
        ("穏やかな微笑", "笑えばいいと思うよ……今の私なら、自然に笑える気がする。"),
        ("シンクロ共鳴", "零号機のA.T.位相レーダー準備完了。戦闘中 [2] でいつでも交代できるわ。"),
        ("揺るがない瞳", "私は人形じゃない。今ここに立っているのは、あなたを守るため。"),
    ],
    "asuka_q": [
        ("腕を組む", "な、何よ急につついて！……ま、反応速度だけは少しマシになったわね。"),
        ("闘志全開", "EoEの量産機9体？ [B] で裏コード・ザ・ビースト発動よ、全部引き裂いてやる！"),
        ("小さく笑う", "14年経って、あんたも少しは頼れる顔になったじゃない。"),
        ("戦術アドバイス", "戦闘中 [C] で弐号機の四眼近接スコープに切替できるわよ、カッコいいでしょ！"),
    ],
    "asuka": [
        ("得意げに腰に手", "あんたバカぁ！？先発は当然、世界最強の弐号機に決まってるでしょ！"),
        ("照れ隠し", "ちょ、ちょっと変なとこ触らないでよ！……仕方ないから付き合ってあげるわ。"),
        ("気合十分", "使徒が弱ったら近づいて [X] よ！A.T.フィールド直接引裂きで決めてやりなさい！"),
        ("自信満々", "覚えときなさい、シンクロ率トップはいつだってこのアスカ様なんだから！"),
    ],
    "misato_q": [
        ("力強く頷く", "思い切り戦いなさい。全ての責任は、艦長である私が取るわ。"),
        ("艦橋指令", "ヴンダー甲板戦でゲージ満タン時に [G] を押せば、主砲一斉射撃で援護するわ！"),
        ("優しい微笑み", "……帰ってきてくれてありがとう。あとは、あなたの望む未来を掴みなさい。"),
        ("艦内巡回", "[N] キーで原作サントラをいつでも曲送りできるわよ。"),
    ],
    "misato": [
        ("ウィンク", "んー？作戦部長の特別激励が欲しいの？いってらっしゃい、シンジくん！"),
        ("気合注入", "[V] でヤシマ陽電子砲、[G] でロンギヌスの槍よ！奇跡を待つより捨て身の努力！"),
        ("温かな笑顔", "どんな絶望的な作戦でも、NERV全員があなたの後ろについてるわ。"),
        ("ハイタッチ", "目指せ全8エンディング＆全31枚の極秘資料コンプリートよ！"),
    ],
    "kaworu": [
        ("穏やかな微笑み", "奇遇だね、僕もちょうど君のことを想っていたよ。またピアノを弾こうか。"),
        ("運命の響き", "使徒二体同時の模擬演習でも、君と一緒ならきっと奇跡を起こせるよ。"),
        ("静かな眼差し", "君の瞳の光は、ガフの扉の向こうに広がる星々よりもずっと綺麗だ。"),
        ("シンクロ上昇", "輪廻を恐れることはないよ。今回の結末は、君自身の手で紡ぐんだ。"),
    ],
    "mari": [
        ("ピースサイン", "にゃはは♪ ワンコくんウズウズしてるね！大空へドライブ行っちゃう？"),
        ("眼鏡が光る", "8号機の八眼弾道スコープ、超便利なんだよ！戦闘中 [4]→[C] で覗いてみて！"),
        ("軽やかな笑顔", "たまには第3村でのんびり田植えするのも、戦場より悪くないよね〜"),
        ("頼もしい相棒", "世界のどこにいたって、僕が必ず迎えに行くから。安心して行っといで！"),
    ],
}


EPISODE_CARDS = {
    1: ("第壱話", "使徒、襲来", "EPISODE:01  —  ANGEL ATTACK  //  第4の使徒・サキエル"),
    2: ("第弐話", "決戦、第3新東京市", "EPISODE:02  —  OPERATION YASHIMA  //  第6の使徒・ラミエル"),
    3: ("第参話", "命の選択を", "EPISODE:03  —  AMBIVALENCE  //  第9の使徒・バルディエル（侵食参号機）"),
    4: ("第四話", "男の戰い", "EPISODE:04  —  INTROJECTION  //  第10の使徒・ゼルエル"),
    5: ("第五話", "十四年後の約束", "EPISODE:05 (Q)  —  CENTRAL DOGMA  //  第12の使徒"),
    6: ("第六話", "第四の衝撃・ガフの扉", "EPISODE:06  —  FOURTH IMPACT  //  第13の使徒・第13号機"),
    7: ("最終話", "さようなら、全てのエヴァンゲリオン", "FINAL EPISODE  —  NEON GENESIS  //  エヴァンゲリオン・イマジナリー"),
}


class EvaGameApp:
    """Top-level Pygame + OpenGL application unifying 3D EVA combat and Galgame visual novel."""

    def __init__(self) -> None:
        # Enable native crisp pixels on Windows HiDPI displays (e.g. 2560x1600)
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass

        pygame.init()
        pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MAJOR_VERSION, 3)
        pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MINOR_VERSION, 3)
        pygame.display.gl_set_attribute(pygame.GL_CONTEXT_PROFILE_MASK, pygame.GL_CONTEXT_PROFILE_CORE)
        pygame.display.gl_set_attribute(pygame.GL_DEPTH_SIZE, 24)
        pygame.display.gl_set_attribute(pygame.GL_DOUBLEBUFFER, 1)

        desk = pygame.display.get_desktop_sizes()
        dw, dh = desk[0] if desk else (1280, 720)
        init_w, init_h = (1600, 900) if (dw >= 2100 and dh >= 1200) else (WINDOW_WIDTH, WINDOW_HEIGHT)
        self._win32_icon_handles: list[int] = []
        self._win_icon_surf = self._load_window_icon_surface()
        if self._win_icon_surf is not None:
            try:
                pygame.display.set_icon(self._win_icon_surf)
            except Exception:
                pass
        pygame.display.set_mode((init_w, init_h), DOUBLEBUF | OPENGL | RESIZABLE)
        pygame.display.set_caption(TITLE)
        self._apply_window_icon()
        self._sdl_win = _SdlWindow.from_display_module() if _SdlWindow is not None else None
        self.is_fullscreen = False
        self.win_w, self.win_h = pygame.display.get_window_size()
        disable_windows_ime()
        self.action_input = ActionInput()

        self.clock = pygame.time.Clock()
        self.running = True
        self.assets_dir = get_app_root() / "assets" / "galgame"

        self.renderer = Renderer3D(WINDOW_WIDTH, WINDOW_HEIGHT)
        self.renderer.set_viewport(self.win_w, self.win_h)
        self.eva_rig, self.unit_textures, self.eva_weapons = build_eva01_assets()
        self.menu_eva_anim = EvaAnimator(self.eva_rig)
        self.angel_meshes = build_angel_meshes()
        self.env_meshes = build_environment_and_vfx_meshes()
        self.sound = SoundEngine(enabled=True)
        self.archive = SaveArchiveManager()
        self.archive_ui: NervArchiveUI | None = None
        self.hud = NervHUD(WINDOW_WIDTH, WINDOW_HEIGHT)
        self.finisher = FinisherOverlay(self.assets_dir)
        self.ui_surface = pygame.Surface((WINDOW_WIDTH, WINDOW_HEIGHT), pygame.SRCALPHA)

        # Menu / Summary Fonts
        self.f_title = load_eva_font(52, serif=True, bold=True)
        self.f_sub = load_eva_font(17, serif=False, bold=True)
        self.f_btn = load_eva_font(21, serif=False, bold=True)
        self.f_sm = load_eva_font(16, serif=False, bold=True)
        self.f_xs = load_eva_font(14, serif=False, bold=True)
        self._menu_eva_badge = self._build_eva_hex_badge(20, HUD_RED)
        self._hub_eva_badge = self._build_eva_hex_badge(19, HUD_CYAN)

        # State machine: "menu" | "mode_hub" | "galgame" | "title_card" | "combat" | "survival" | "yashima" | "rhythm"
        #                | "sahaquiel" | "boss_rush" | "angel_mode" | "rts" | "life_sim" | "retry" | "credits" | "archive"
        self.state = "menu"
        self.menu_elapsed = 0.0
        self.quick_mode = False
        self.current_episode = 1
        self.difficulty = "normal"  # Balanced & enjoyable default (Easy / Normal / Hard / Nightmare!)
        self.selected_unit = "eva01"  # Live previewed on Main Menu (eva01 / eva00 / eva02)
        self.buffs = StoryBuffs()

        self.galgame: GalgameScene | None = None
        self.combat: CombatScene | None = None
        self.survival: SurvivalWaveScene | None = None
        self.yashima: YashimaSniperTrialScene | None = None
        self.rhythm: SyncRhythmScene | None = None
        self.sahaquiel: SahaquielRunScene | None = None
        self.boss_rush: SquadBossRushScene | None = None
        self.angel_mode: PlayAsAngelScene | None = None
        self.rts: NervTacticsRTSScene | None = None
        self.life_sim: Tokyo3LifeSimScene | None = None
        self.village3: Village3ReiSimScene | None = None
        self.eoe_mp: EoEMassProdScene | None = None
        self.wunder: WunderDeckScene | None = None
        self.magi: MagiHackScene | None = None
        self.penpen: PenPenFridgeScene | None = None
        self.elevator: ElevatorSilenceScene | None = None
        self.instrumentality: InstrumentalityScene | None = None
        self.tomori_live: TomoriLiveRhythmScene | None = None
        self._menu_ldk_assets: dict | None = None
        self.sandbox_setup: SandboxSetupScene | None = None
        self.settings_ui: SettingsUI | None = None
        self.hub_page = 0  # 0=Action, 1=Tactics+Bosses, 2=Story/Psych, 3=Rhythm/Extras
        self.title_card_timer = 0.0
        self.title_card_duration = 2.6
        self.menu_buttons: list[tuple[str, pygame.Rect, str]] = []
        self.hovered_btn: str | None = None
        self.mouse_captured = False

        # Plug-and-Play Xbox / PlayStation Controller Support (Pygame Joystick API)!
        self.gamepad: pygame.joystick.JoystickType | None = None
        self._init_gamepad()

        # Apply persisted System Settings (Audio Volumes, Bloom, Soft Shadows, Mouse Sensitivity, Hitstop)!
        self.sys_settings = self.archive.get_settings()
        self._apply_system_settings(self.sys_settings)
        set_ahoge_filter(self.archive.is_ahoge_enabled())

        # Interactive Main Menu Mascot (看板娘) + Real-Clock Greetings + BGM Toast!
        self.mascot_id = self.archive.get_mascot()
        if self.mascot_id not in {m[0] for m in MASCOT_ROSTER}:
            self.mascot_id = "rei_q"
        self.mascot_imgs: dict[str, pygame.Surface | None] = {}
        self.mascot_rect = pygame.Rect(0, 0, 0, 0)
        self.mascot_bounce = 0.0
        self.mascot_mood = ""
        self.mascot_line = ""
        self.mascot_custom_timer = 0.0
        self._refresh_mascot_greeting()

        self.bgm_toast = ""
        self.bgm_toast_timer = 0.0
        self.sound.switch_bgm("calm")

    def _get_mascot_img(self, key: str) -> pygame.Surface | None:
        if not key:
            return None
        if key in self.mascot_imgs:
            return self.mascot_imgs[key]
        p = self.assets_dir / f"{key}.png"
        if p.exists():
            try:
                raw = pygame.image.load(str(p))
                # Trim neatly to upper ~78% half-body standing portrait scaled to ~430px height
                rw, rh = raw.get_size()
                target_h = 445
                scale = target_h / max(rh, 1)
                img = pygame.transform.smoothscale(raw, (max(1, int(rw * scale)), target_h))
                self.mascot_imgs[key] = img
                return img
            except Exception:
                pass
        self.mascot_imgs[key] = None
        return None

    def _refresh_mascot_greeting(self) -> None:
        if self.mascot_id == "none":
            self.mascot_line = ""
            self.mascot_mood = ""
            return
        hr = datetime.now().hour
        if 5 <= hr < 11:
            slot, tag = 0, "朝の挨拶"
        elif 11 <= hr < 14:
            slot, tag = 1, "昼の挨拶"
        elif 14 <= hr < 18:
            slot, tag = 2, "午後の挨拶"
        elif 18 <= hr < 23:
            slot, tag = 3, "夜の挨拶"
        else:
            slot, tag = 4, "深夜待機"
        lines = MASCOT_TIME_GREETINGS.get(self.mascot_id, MASCOT_TIME_GREETINGS["rei_q"])
        self.mascot_line = lines[slot]
        self.mascot_mood = f"{tag} {datetime.now().strftime('%H:%M')}"

    def _poke_mascot(self) -> None:
        if self.mascot_id == "none":
            return
        pool = MASCOT_CLICK_LINES.get(self.mascot_id, MASCOT_CLICK_LINES["rei_q"])
        mood, line = random.choice(pool)
        self.mascot_mood = mood
        self.mascot_line = line
        self.mascot_bounce = 1.0
        self.mascot_custom_timer = 7.5
        self.sound.play("vn_choice", 0.06)

    def _cycle_mascot(self) -> None:
        ids = [m[0] for m in MASCOT_ROSTER]
        idx = (ids.index(self.mascot_id) + 1) % len(ids) if self.mascot_id in ids else 0
        self.mascot_id = ids[idx]
        self.archive.set_mascot(self.mascot_id)
        self.mascot_bounce = 0.85
        self.mascot_custom_timer = 0.0
        self._refresh_mascot_greeting()
        self.sound.play("unit_switch", 0.05)

    def _next_bgm_track(self) -> None:
        track = self.sound.next_bgm_track()
        tier_cn = {"calm": "日常・静謐", "alert": "NERV警報", "battle": "使徒迎撃", "climax": "暴走・終焉"}.get(self.sound.bgm_tier, "BGM")
        msg = f"BGM [{tier_cn}]: {track or '原作サントラ'}  (music_custom/ で追加可能)"
        self.bgm_toast = msg
        self.bgm_toast_timer = 2.8
        if self.state == "combat" and self.combat:
            self.combat.set_status_banner(msg, 2.2)

    def _enter_menu(self) -> None:
        self._set_mouse_capture(False)
        self.sound.stop("beam_charge", 80)
        self.state = "menu"
        self.hovered_btn = None
        self.sound.switch_bgm("calm")
        if self.mascot_custom_timer <= 0.0:
            self._refresh_mascot_greeting()

    def _init_gamepad(self) -> None:
        try:
            if not pygame.joystick.get_init():
                pygame.joystick.init()
            if pygame.joystick.get_count() > 0:
                self.gamepad = pygame.joystick.Joystick(0)
                self.gamepad.init()
            else:
                self.gamepad = None
        except Exception:
            self.gamepad = None

    def _apply_system_settings(self, cfg: dict) -> None:
        self.sys_settings = dict(cfg)
        set_lang(cfg.get("language", "ja"))
        self.sound.apply_volumes(cfg.get("bgm_vol", 0.72), cfg.get("sfx_vol", 0.85), cfg.get("voice_vol", 0.90))
        self.renderer.bloom_enabled = bool(cfg.get("bloom", True))
        self.renderer.shadows_enabled = bool(cfg.get("shadows", True))
        if self.combat is not None:
            self.combat.mouse_sens = float(cfg.get("mouse_sens", 1.0))
            self.combat.hitstop_enabled = bool(cfg.get("hitstop", True))
        if self.eoe_mp is not None:
            self.eoe_mp.mouse_sens = float(cfg.get("mouse_sens", 1.0))

    def toggle_language(self) -> None:
        """Live one-key toggle between Canonical Evangelion Japanese ('ja') and Simplified Chinese ('zh')!"""
        new_lang = toggle_lang()
        self.sys_settings["language"] = new_lang
        self.archive.update_settings(language=new_lang)
        if self.settings_ui is not None:
            self.settings_ui.cfg["language"] = new_lang
        if self.galgame is not None:
            self.galgame.char_reveal = float(len(self.galgame._cur_display_text()))
        self.sound.play("vn_choice", 0.05)
        msg = "语言切换：简体中文 (ZH) [按 L 切回原作日语]" if new_lang == "zh" else "言語切替：原作日本語 (JA) [L で中文へ切替]"
        self.bgm_toast = msg
        self.bgm_toast_timer = 2.6
        if self.state == "combat" and self.combat:
            self.combat.set_status_banner(msg, 2.2)

    def open_settings(self) -> None:
        self._set_mouse_capture(False)
        self.settings_ui = SettingsUI(self.archive, self.sound, self.renderer, on_apply_cb=self._apply_system_settings)
        self.state = "settings"

    def _poll_gamepad(self, dt: float) -> tuple[bool, bool, bool]:
        """Poll connected Xbox/PS controller sticks & triggers and feed ActionInput seamlessly."""
        if self.gamepad is None:
            self.action_input.set_gamepad_state(set(), False)
            return (False, False, False)
        try:
            gp = self.gamepad
            lx = gp.get_axis(0) if gp.get_numaxes() > 0 else 0.0
            ly = gp.get_axis(1) if gp.get_numaxes() > 1 else 0.0
            rx = gp.get_axis(2) if gp.get_numaxes() > 2 else 0.0
            ry = gp.get_axis(3) if gp.get_numaxes() > 3 else 0.0
            lt = gp.get_axis(4) if gp.get_numaxes() > 4 else -1.0
            rt = gp.get_axis(5) if gp.get_numaxes() > 5 else -1.0
            acts: set[str] = set()
            if ly < -0.32: acts.add("forward")
            if ly > 0.32: acts.add("backward")
            if lx < -0.32: acts.add("left")
            if lx > 0.32: acts.add("right")
            if gp.get_numbuttons() > 0 and gp.get_button(0): acts.add("jump")
            if gp.get_numbuttons() > 1 and gp.get_button(1): acts.add("dash")
            at_h = (lt > 0.2)
            if at_h: acts.add("at_field")
            fire = (rt > 0.2)
            self.action_input.set_gamepad_state(acts, fire)
            # Right stick camera rotation
            if abs(rx) > 0.18 or abs(ry) > 0.18:
                dx = rx * 520.0 * dt
                dy = ry * 420.0 * dt
                if self.state == "combat" and self.combat:
                    self.combat.handle_mouse_motion(dx, dy)
                elif self.state == "eoe_mp" and self.eoe_mp:
                    self.eoe_mp.handle_mouse_motion(dx, dy)
            return (fire, False, at_h)
        except Exception:
            self.action_input.set_gamepad_state(set(), False)
            return (False, False, False)

    def _sync_window_size(self) -> None:
        w, h = pygame.display.get_window_size()
        if w > 0 and h > 0:
            self.win_w, self.win_h = w, h
            self.renderer.set_viewport(w, h)
            asp = w / max(h, 1)
            for sc in (self.combat, self.survival, self.yashima, self.rhythm, self.sahaquiel, self.boss_rush, self.angel_mode, self.rts, self.life_sim, self.eoe_mp, self.wunder, self.penpen, self.instrumentality, self.tomori_live):
                if sc is not None:
                    sc.aspect = asp

    def _load_window_icon_surface(self) -> pygame.Surface | None:
        """Load standalone 64x64 RGBA window/taskbar icon surface (never a 24-bit subsurface)."""
        try:
            ico_png = get_app_root() / "assets" / "eva_icon.png"
            if ico_png.exists():
                raw = pygame.image.load(str(ico_png))
                out = pygame.Surface((64, 64), pygame.SRCALPHA)
                out.blit(pygame.transform.smoothscale(raw, (64, 64)), (0, 0))
                return out
            fallback = get_app_root() / "assets" / "galgame" / "cg_finisher_eva01.jpg"
            if fallback.exists():
                raw = pygame.image.load(str(fallback))
                iw, ih = raw.get_size()
                side = int(ih * 0.85)
                crop_r = pygame.Rect(max(0, int(iw * 0.44) - side // 2), max(0, int(ih * 0.46) - side // 2), side, side)
                crop_r.clamp_ip(raw.get_rect())
                out = pygame.Surface((64, 64), pygame.SRCALPHA)
                out.blit(pygame.transform.smoothscale(raw.subsurface(crop_r).copy(), (64, 64)), (0, 0))
                return out
        except Exception:
            pass
        return None

    def _apply_win32_window_icon(self) -> None:
        """Set crisp Win32 titlebar (ICON_SMALL 16x16) and taskbar (ICON_BIG 32x32) icons from eva01.ico."""
        if sys.platform != "win32":
            return
        try:
            ico_p = get_app_root() / "assets" / "eva01.ico"
            if not ico_p.exists():
                return
            hwnd = pygame.display.get_wm_info().get("window")
            if not hwnd:
                return
            u32 = ctypes.windll.user32
            u32.GetSystemMetrics.argtypes = [ctypes.c_int]
            u32.GetSystemMetrics.restype = ctypes.c_int
            u32.LoadImageW.argtypes = [
                ctypes.c_void_p,
                ctypes.c_wchar_p,
                ctypes.c_uint,
                ctypes.c_int,
                ctypes.c_int,
                ctypes.c_uint,
            ]
            u32.LoadImageW.restype = ctypes.c_void_p
            u32.SendMessageW.argtypes = [
                ctypes.c_void_p,
                ctypes.c_uint,
                ctypes.c_size_t,
                ctypes.c_void_p,
            ]
            u32.SendMessageW.restype = ctypes.c_size_t

            IMAGE_ICON = 1
            LR_LOADFROMFILE = 0x0010
            WM_SETICON = 0x0080
            ICON_SMALL = 0
            ICON_BIG = 1
            sm_w = u32.GetSystemMetrics(49) or 16  # SM_CXSMICON
            sm_h = u32.GetSystemMetrics(50) or 16  # SM_CYSMICON
            lg_w = u32.GetSystemMetrics(11) or 32  # SM_CXICON
            lg_h = u32.GetSystemMetrics(12) or 32  # SM_CYICON

            h_small = u32.LoadImageW(None, str(ico_p), IMAGE_ICON, sm_w, sm_h, LR_LOADFROMFILE)
            h_big = u32.LoadImageW(None, str(ico_p), IMAGE_ICON, lg_w, lg_h, LR_LOADFROMFILE)
            if h_small:
                u32.SendMessageW(hwnd, WM_SETICON, ICON_SMALL, h_small)
            if h_big:
                u32.SendMessageW(hwnd, WM_SETICON, ICON_BIG, h_big)
            self._win32_icon_handles = [h for h in (h_small, h_big) if h]
        except Exception:
            pass

    def _apply_window_icon(self) -> None:
        if self._win_icon_surf is not None:
            try:
                pygame.display.set_icon(self._win_icon_surf)
            except Exception:
                pass
        self._apply_win32_window_icon()

    def _build_eva_hex_badge(self, radius: int, border_col: tuple[int, int, int]) -> pygame.Surface:
        """Build a crisp hexagonal EVA-01 emblem badge for the top-left header."""
        size = radius * 2 + 8
        cx = cy = size // 2
        badge = pygame.Surface((size, size), pygame.SRCALPHA)
        try:
            ico_png = get_app_root() / "assets" / "eva_icon.png"
            raw = None
            if ico_png.exists():
                raw = pygame.image.load(str(ico_png))
                iw, ih = raw.get_size()
                side = int(min(iw, ih) * 0.86)
                crop_r = pygame.Rect((iw - side) // 2, (ih - side) // 2, side, side)
                cropped = raw.subsurface(crop_r).copy()
            else:
                fb = get_app_root() / "assets" / "galgame" / "cg_finisher_eva01.jpg"
                if fb.exists():
                    raw = pygame.image.load(str(fb))
                    iw, ih = raw.get_size()
                    side = int(ih * 0.82)
                    crop_r = pygame.Rect(max(0, int(iw * 0.44) - side // 2), max(0, int(ih * 0.42) - side // 2), side, side)
                    crop_r.clamp_ip(raw.get_rect())
                    cropped = raw.subsurface(crop_r).copy()
                else:
                    cropped = None
            if cropped is not None:
                badge.blit(pygame.transform.smoothscale(cropped, (size, size)), (0, 0))
                mask_surf = pygame.Surface((size, size), pygame.SRCALPHA)
                pts = [
                    (cx + math.cos(math.radians(60 * i - 30)) * (radius - 1), cy + math.sin(math.radians(60 * i - 30)) * (radius - 1))
                    for i in range(6)
                ]
                pygame.draw.polygon(mask_surf, (255, 255, 255, 255), pts)
                badge.blit(mask_surf, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        except Exception:
            pass
        draw_hex_polygon(badge, cx, cy, radius, border_col, 2)
        draw_hex_polygon(badge, cx, cy, radius - 2, HUD_AMBER_BRIGHT, 1)
        return badge

    def toggle_fullscreen(self) -> None:
        """Instant flicker-free native borderless desktop fullscreen toggle (preserves OpenGL 3.3 context!)."""
        self.is_fullscreen = not self.is_fullscreen
        try:
            if self._sdl_win is not None:
                if self.is_fullscreen:
                    self._sdl_win.set_fullscreen(True)
                else:
                    self._sdl_win.set_windowed()
            else:
                pygame.display.toggle_fullscreen()
        except Exception:
            pass
        pygame.event.pump()
        self._sync_window_size()
        self._apply_window_icon()
        disable_windows_ime(self.action_input.hwnd)
        if self.state == "combat" and self.combat:
            self.combat.set_status_banner("フルスクリーン表示に切替 [F11]" if self.is_fullscreen else "ウィンドウ表示に切替 [F11]", 1.4)

    def _map_event_to_ui(self, event: pygame.event.Event) -> pygame.event.Event:
        """Map real window mouse coords (e.g. 2560x1600) to logical 1280x720 UI surface coords."""
        if event.type in (pygame.MOUSEMOTION, pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP) and hasattr(event, "pos"):
            mx, my = event.pos
            ux = int(mx * WINDOW_WIDTH / max(self.win_w, 1))
            uy = int(my * WINDOW_HEIGHT / max(self.win_h, 1))
            attrs = dict(event.dict)
            attrs["pos"] = (ux, uy)
            return pygame.event.Event(event.type, attrs)
        return event

    def _set_mouse_capture(self, captured: bool) -> None:
        self.mouse_captured = captured
        pygame.event.set_grab(captured)
        pygame.mouse.set_visible(not captured)
        pygame.mouse.get_rel()

    def start_story_campaign(self) -> None:
        self.quick_mode = False
        self.current_episode = 1
        self.buffs = StoryBuffs(used_units=[self.selected_unit])
        self._enter_galgame("prologue")

    def continue_saved_campaign(self) -> None:
        data = self.archive.load_campaign()
        if not data:
            self.start_story_campaign()
            return
        self.quick_mode = False
        self.difficulty = data.get("difficulty", "hard")
        self.selected_unit = data.get("active_unit", "eva01")
        self.current_episode = int(data.get("episode_num", 1))
        b_raw = data.get("buffs", {})
        self.buffs = StoryBuffs(
            rei_bond=int(b_raw.get("rei_bond", 0)),
            asuka_bond=int(b_raw.get("asuka_bond", 0)),
            misato_bond=int(b_raw.get("misato_bond", 0)),
            kaworu_bond=int(b_raw.get("kaworu_bond", 0)),
            mari_bond=int(b_raw.get("mari_bond", 0)),
            sync_bonus=float(b_raw.get("sync_bonus", 0.0)),
            berserk_triggered_ever=bool(b_raw.get("berserk_triggered_ever", False)),
            used_units=list(b_raw.get("used_units", [self.selected_unit])),
            positron_hits=int(b_raw.get("positron_hits", 0)),
            longinus_uses=int(b_raw.get("longinus_uses", 0)),
            decisions=list(b_raw.get("decisions", [])),
            second_person_mode=bool(b_raw.get("second_person_mode", True)),
        )
        stage = str(data.get("stage", "galgame:prologue"))
        if stage.startswith("combat:"):
            ep = int(stage.split(":")[1])
            self._enter_title_card(ep)
        else:
            ck = stage.split(":", 1)[1] if ":" in stage else "prologue"
            self._enter_galgame(ck)

    def open_archive(self) -> None:
        self._set_mouse_capture(False)
        self.sound.switch_bgm("calm")
        self.archive_ui = NervArchiveUI(self.archive, self.assets_dir, self.sound)
        self.state = "archive"

    def start_quick_battle(self, episode_num: int) -> None:
        self.quick_mode = True
        self.current_episode = episode_num
        self.buffs = StoryBuffs(rei_bond=2, asuka_bond=2, misato_bond=2, sync_bonus=10.0, used_units=[self.selected_unit])
        self._enter_title_card(episode_num)

    def start_survival_mode(self) -> None:
        self.survival = SurvivalWaveScene(
            self.eva_rig, self.unit_textures, self.eva_weapons, self.angel_meshes,
            self.env_meshes, self.sound, active_unit=self.selected_unit, archive=self.archive,
        )
        self.survival.aspect = self.win_w / max(self.win_h, 1)
        self.state = "survival"
        disable_windows_ime(self.action_input.hwnd)
        self.action_input.clear()
        self._set_mouse_capture(True)
        self.sound.switch_bgm("battle")

    def start_yashima_trial(self) -> None:
        self.yashima = YashimaSniperTrialScene(
            self.eva_rig, self.unit_textures, self.angel_meshes,
            self.env_meshes, self.sound, eva_weapons=self.eva_weapons, archive=self.archive,
        )
        self.yashima.aspect = self.win_w / max(self.win_h, 1)
        self.state = "yashima"
        self._set_mouse_capture(False)
        self.sound.start_battle_bgm()

    def start_sync_rhythm(self) -> None:
        self.rhythm = SyncRhythmScene(
            self.eva_rig, self.unit_textures, self.eva_weapons,
            self.env_meshes, self.sound, archive=self.archive,
        )
        self.rhythm.aspect = self.win_w / max(self.win_h, 1)
        self.state = "rhythm"
        disable_windows_ime(self.action_input.hwnd)
        self._set_mouse_capture(False)

    def start_sahaquiel_run(self) -> None:
        self.sahaquiel = SahaquielRunScene(
            self.eva_rig, self.unit_textures, self.eva_weapons,
            self.env_meshes, self.sound, active_unit=self.selected_unit, archive=self.archive,
        )
        self.sahaquiel.aspect = self.win_w / max(self.win_h, 1)
        self.state = "sahaquiel"
        disable_windows_ime(self.action_input.hwnd)
        self._set_mouse_capture(False)
        self.sound.switch_bgm("battle")

    def start_boss_rush(self) -> None:
        self.boss_rush = SquadBossRushScene(
            self.eva_rig, self.unit_textures, self.eva_weapons, self.angel_meshes,
            self.env_meshes, self.sound, active_unit=self.selected_unit, archive=self.archive,
        )
        self.boss_rush.aspect = self.win_w / max(self.win_h, 1)
        self.state = "boss_rush"
        disable_windows_ime(self.action_input.hwnd)
        self.action_input.clear()
        self._set_mouse_capture(True)
        self.sound.switch_bgm("climax")

    def start_play_as_angel(self) -> None:
        self.angel_mode = PlayAsAngelScene(
            self.eva_rig, self.unit_textures, self.angel_meshes,
            self.env_meshes, self.sound, eva_weapons=self.eva_weapons, archive=self.archive,
        )
        self.angel_mode.aspect = self.win_w / max(self.win_h, 1)
        self.state = "angel_mode"
        disable_windows_ime(self.action_input.hwnd)
        self.action_input.clear()
        self._set_mouse_capture(True)
        self.sound.switch_bgm("battle")

    def start_rts_mode(self) -> None:
        self.rts = NervTacticsRTSScene(
            self.eva_rig, self.unit_textures, self.angel_meshes,
            self.env_meshes, self.sound, eva_weapons=self.eva_weapons, archive=self.archive,
        )
        self.rts.aspect = self.win_w / max(self.win_h, 1)
        self.state = "rts"
        disable_windows_ime(self.action_input.hwnd)
        self._set_mouse_capture(False)
        self.sound.switch_bgm("alert")

    def start_life_sim(self) -> None:
        self.life_sim = Tokyo3LifeSimScene(
            self.eva_rig, self.unit_textures, self.eva_weapons,
            self.env_meshes, self.assets_dir, self.sound, self.archive, selected_unit=self.selected_unit,
        )
        self.life_sim.aspect = self.win_w / max(self.win_h, 1)
        self.state = "life_sim"
        self.sound.switch_bgm("calm")
        self._set_mouse_capture(False)

    def start_village3_sim(self) -> None:
        self.village3 = Village3ReiSimScene(self.assets_dir, self.sound, self.archive)
        self.state = "village3"
        self._set_mouse_capture(False)

    def start_eoe_mp(self) -> None:
        self.eoe_mp = EoEMassProdScene(
            self.eva_rig, self.unit_textures, self.eva_weapons,
            self.env_meshes, self.sound, archive=self.archive,
        )
        self.eoe_mp.aspect = self.win_w / max(self.win_h, 1)
        self.eoe_mp.mouse_sens = float(self.sys_settings.get("mouse_sens", 1.0))
        self.state = "eoe_mp"
        disable_windows_ime(self.action_input.hwnd)
        self.action_input.clear()
        self._set_mouse_capture(True)

    def start_wunder_deck(self) -> None:
        self.wunder = WunderDeckScene(
            self.eva_rig, self.unit_textures, self.eva_weapons,
            self.env_meshes, self.assets_dir, self.sound, archive=self.archive,
        )
        self.wunder.aspect = self.win_w / max(self.win_h, 1)
        self.state = "wunder"
        disable_windows_ime(self.action_input.hwnd)
        self._set_mouse_capture(False)

    def start_magi_hack(self) -> None:
        self.magi = MagiHackScene(self.sound, archive=self.archive)
        self.state = "magi"
        disable_windows_ime(self.action_input.hwnd)
        self.action_input.clear()
        self._set_mouse_capture(False)

    def start_elevator_mode(self) -> None:
        self.elevator = ElevatorSilenceScene(self.assets_dir, self.sound, archive=self.archive)
        self.state = "elevator"
        disable_windows_ime(self.action_input.hwnd)
        self.action_input.clear()
        self._set_mouse_capture(False)

    def start_instrumentality_mode(self) -> None:
        self.instrumentality = InstrumentalityScene(
            self.env_meshes, self.assets_dir, self.sound, archive=self.archive,
            eva_rig=self.eva_rig, unit_textures=self.unit_textures,
        )
        self.instrumentality.aspect = self.win_w / max(self.win_h, 1)
        self.state = "instrumentality"
        disable_windows_ime(self.action_input.hwnd)
        self.action_input.clear()
        self._set_mouse_capture(False)

    def start_tomori_live(self) -> None:
        self.tomori_live = TomoriLiveRhythmScene(self.env_meshes, self.sound, archive=self.archive)
        self.tomori_live.aspect = self.win_w / max(self.win_h, 1)
        self.state = "tomori_live"
        disable_windows_ime(self.action_input.hwnd)
        self.action_input.clear()
        self._set_mouse_capture(False)

    def _cycle_menu_skin(self) -> None:
        unlocked = self.archive.get_unlocked_skins()
        cur = self.archive.get_menu_skin()
        if len(unlocked) <= 1:
            self.bgm_toast = "主界面スキン：『人類補完審判』クリアで全4種解放！"
            self.bgm_toast_timer = 2.6
            self.sound.play("tv_click", 0.05)
            return
        nxt = unlocked[(unlocked.index(cur) + 1) % len(unlocked)]
        self.archive.set_menu_skin(nxt)
        self.bgm_toast = f"主界面3Dスキン：{MENU_SKIN_LABELS.get(nxt, nxt)}"
        self.bgm_toast_timer = 2.2
        self.sound.play("unit_switch", 0.05)

    def _toggle_ahoge_filter(self) -> None:
        if not self.archive.is_ahoge_unlocked():
            self.bgm_toast = "『高松灯ペンギンLIVE』クリアで呆毛モード解放！"
            self.bgm_toast_timer = 2.6
            self.sound.play("tv_click", 0.05)
            return
        new_val = not self.archive.is_ahoge_enabled()
        self.archive.set_ahoge_enabled(new_val)
        set_ahoge_filter(new_val)
        self.bgm_toast = "全員ペンギン呆毛モード：ON" if new_val else "全員ペンギン呆毛モード：OFF"
        self.bgm_toast_timer = 2.2
        self.sound.play("vn_choice", 0.06)

    def start_penpen_mode(self) -> None:
        self.penpen = PenPenFridgeScene(self.env_meshes, self.sound, archive=self.archive)
        self.penpen.aspect = self.win_w / max(self.win_h, 1)
        self.state = "penpen"
        disable_windows_ime(self.action_input.hwnd)
        self.action_input.clear()
        self._set_mouse_capture(False)

    def open_sandbox_setup(self) -> None:
        self._set_mouse_capture(False)
        self.sandbox_setup = SandboxSetupScene(self.sound)
        self.state = "sandbox_setup"

    def start_sandbox_battle(self, cfg: dict) -> None:
        self.quick_mode = True
        ep = int(cfg.get("episode_num", 6))
        self.current_episode = ep
        self.difficulty = str(cfg.get("difficulty", "hard"))
        self.selected_unit = str(cfg.get("active_unit", "eva01"))
        self.buffs = StoryBuffs(rei_bond=3, asuka_bond=3, misato_bond=3, sync_bonus=15.0, used_units=[self.selected_unit])
        self.combat = CombatScene(
            episode_num=ep,
            buffs=self.buffs,
            eva_rig=self.eva_rig,
            unit_textures=self.unit_textures,
            eva_weapons=self.eva_weapons,
            angel_meshes=self.angel_meshes,
            env_meshes=self.env_meshes,
            sound=self.sound,
            difficulty=self.difficulty,
            active_unit=self.selected_unit,
            archive=self.archive,
            sandbox_cfg=cfg,
        )
        self.combat.aspect = self.win_w / max(self.win_h, 1)
        self.combat.mouse_sens = float(self.sys_settings.get("mouse_sens", 1.0))
        self.combat.hitstop_enabled = bool(self.sys_settings.get("hitstop", True))
        self.state = "combat"
        disable_windows_ime(self.action_input.hwnd)
        self.action_input.clear()
        self._set_mouse_capture(True)
        tier = "climax" if (int(cfg.get("second_boss_ep", 0)) > 0 or ep >= 6) else "battle"
        self.sound.switch_bgm(tier)

    def _enter_galgame(self, chapter_key: str) -> None:
        self._set_mouse_capture(False)
        self.sound.switch_bgm("alert" if chapter_key in ("intermission_3_zeruel", "intermission_5_fourth_impact") else "calm")
        if not self.quick_mode:
            self.archive.save_campaign(f"galgame:{chapter_key}", self.current_episode, self.difficulty, self.selected_unit, self.buffs)
        self.state = "galgame"
        self.galgame = GalgameScene(chapter_key, self.buffs, self.assets_dir, self.sound, archive=self.archive)

    def _enter_title_card(self, episode_num: int) -> None:
        self._set_mouse_capture(False)
        self.sound.stop_bgm()
        self.current_episode = episode_num
        if not self.quick_mode:
            self.archive.save_campaign(f"combat:{episode_num}", episode_num, self.difficulty, self.selected_unit, self.buffs)
        self.state = "title_card"
        self.title_card_timer = 0.0
        self.sound.play("title_impact", 0.2)

    def _enter_combat(self, episode_num: int) -> None:
        self.current_episode = episode_num
        self.combat = CombatScene(
            episode_num=episode_num,
            buffs=self.buffs,
            eva_rig=self.eva_rig,
            unit_textures=self.unit_textures,
            eva_weapons=self.eva_weapons,
            angel_meshes=self.angel_meshes,
            env_meshes=self.env_meshes,
            sound=self.sound,
            difficulty=self.difficulty,
            active_unit=self.selected_unit,
            archive=self.archive,
        )
        self.combat.aspect = self.win_w / max(self.win_h, 1)
        self.combat.mouse_sens = float(self.sys_settings.get("mouse_sens", 1.0))
        self.combat.hitstop_enabled = bool(self.sys_settings.get("hitstop", True))
        self.state = "combat"
        disable_windows_ime(self.action_input.hwnd)
        self.action_input.clear()
        self._set_mouse_capture(True)
        self.sound.switch_bgm("climax" if episode_num >= 6 else "battle")

    def _on_galgame_finished(self) -> None:
        assert self.galgame is not None
        ck = self.galgame.chapter_key
        chapter_to_ep = {
            "prologue": 1,
            "intermission_1": 2,
            "intermission_2_bardiel": 3,
            "intermission_2": 4,
            "intermission_3_zeruel": 4,
            "intermission_4_q_wunder": 5,
            "intermission_5_fourth_impact": 6,
            "intermission_6_anti_universe": 7,
        }
        if ck in chapter_to_ep:
            self._enter_title_card(chapter_to_ep[ck])
        elif ck == "ending":
            eid, etitle, _ = resolve_ending(self.buffs)
            self.archive.unlock_ending(eid, etitle, self.difficulty)
            self.archive.clear_campaign()
            self.state = "credits"
            self._set_mouse_capture(False)
            self.sound.play("congratulations", 0.5)

    def _on_combat_finished(self) -> None:
        assert self.combat is not None
        self.selected_unit = self.combat.active_unit
        self._set_mouse_capture(False)
        self.sound.stop_bgm()
        if self.combat.defeat:
            self.state = "retry"
            return

        if self.quick_mode:
            self._enter_menu()
            return

        ep_to_next_gal = {
            1: "intermission_1",
            2: "intermission_2_bardiel",
            3: "intermission_3_zeruel",
            4: "intermission_4_q_wunder",
            5: "intermission_5_fourth_impact",
            6: "intermission_6_anti_universe",
            7: "ending",
        }
        self._enter_galgame(ep_to_next_gal.get(self.current_episode, "ending"))

    def run(self) -> None:
        while self.running:
            dt = self.clock.tick(60) * 0.001
            self._handle_events()
            self._update(dt)
            self._render()
            pygame.display.flip()
        self._set_mouse_capture(False)
        pygame.quit()

    def _handle_events(self) -> None:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
                return
            if event.type in (pygame.VIDEORESIZE, pygame.WINDOWSIZECHANGED, pygame.WINDOWRESIZED, pygame.WINDOWMAXIMIZED, pygame.WINDOWRESTORED):
                self._sync_window_size()
                continue
            if event.type in (pygame.JOYDEVICEADDED, pygame.JOYDEVICEREMOVED):
                self._init_gamepad()
                continue
            if event.type == pygame.JOYBUTTONDOWN and self.state == "combat" and self.combat:
                b = event.button
                if self.combat.qte_active and b in (0, 2):
                    self.combat.tap_execution_qte()
                elif self.combat.qte_finisher_timer <= 0.0 and getattr(self.combat, "beast_intro_timer", 0.0) <= 0.0:
                    if b == 2: self.combat.trigger_knife_slash()
                    elif b == 3: self.combat.trigger_berserk(forced=False)
                    elif b in (4, 5):
                        uord = ["eva01", "eva00", "eva02", "eva08"]
                        idx = (uord.index(self.combat.active_unit) + (1 if b == 5 else -1)) % 4
                        self.combat.switch_unit(uord[idx])
                    elif b == 6: self.combat.cycle_camera_mode()
                    elif b == 7: self._set_mouse_capture(False)
                continue
            if event.type == pygame.JOYHATMOTION and self.state == "combat" and self.combat:
                hx, hy = event.value
                if hy == -1: self.combat.trigger_execution_qte()
                elif hy == 1: self.combat.trigger_longinus()
                elif hx == 1: self.combat.toggle_sniper_mode()
                continue
            if event.type == pygame.JOYBUTTONDOWN and self.state == "eoe_mp" and self.eoe_mp:
                if event.button == 2: self.eoe_mp.trigger_knife_or_crush()
                elif event.button == 3: self.eoe_mp.trigger_beast()
                elif event.button == 6: self.eoe_mp.camera_mode = 1 - self.eoe_mp.camera_mode
                continue
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_F11 or (event.key == pygame.K_RETURN and (event.mod & pygame.KMOD_ALT)):
                    self.toggle_fullscreen()
                    continue
                if event.key == pygame.K_n or getattr(event, "scancode", 0) == SCAN_N:
                    self._next_bgm_track()
                    continue
                if event.key == pygame.K_l or getattr(event, "scancode", 0) == SCAN_L:
                    self.toggle_language()
                    continue
            self.action_input.process_event(event)
            ui_event = self._map_event_to_ui(event)

            if self.state in ("menu", "mode_hub"):
                self._handle_menu_event(ui_event)
            elif self.state == "settings" and self.settings_ui:
                self.settings_ui.handle_event(ui_event)
                if self.settings_ui.closed:
                    self._enter_menu()
            elif self.state == "archive" and self.archive_ui:
                self.archive_ui.handle_event(ui_event)
                if self.archive_ui.closed:
                    if self.archive_ui.jump_chapter:
                        ck = self.archive_ui.jump_chapter
                        ep_map = {
                            "prologue": 1, "intermission_1": 2, "intermission_2_bardiel": 3,
                            "intermission_3_zeruel": 4, "intermission_4_q_wunder": 5,
                            "intermission_5_fourth_impact": 6, "intermission_6_anti_universe": 7,
                        }
                        self.quick_mode = False
                        self.current_episode = ep_map.get(ck, 1)
                        self.buffs = StoryBuffs(rei_bond=2, asuka_bond=2, misato_bond=2, kaworu_bond=2, mari_bond=2, used_units=[self.selected_unit])
                        self._enter_galgame(ck)
                    else:
                        self._enter_menu()
            elif self.state == "village3" and self.village3:
                self.village3.handle_event(ui_event)
                if self.village3.finished:
                    self._enter_menu()
            elif self.state == "sandbox_setup" and self.sandbox_setup:
                self.sandbox_setup.handle_event(ui_event)
                if self.sandbox_setup.launch_cfg is not None:
                    self.start_sandbox_battle(self.sandbox_setup.launch_cfg)
                elif self.sandbox_setup.closed:
                    self.state = "mode_hub"
                    self.sound.switch_bgm("alert")
            elif self.state == "eoe_mp" and self.eoe_mp:
                self._handle_eoe_mp_event(event)
            elif self.state == "wunder" and self.wunder:
                if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                    self._enter_menu()
                else:
                    self.wunder.handle_event(ui_event)
                    if self.wunder.finished:
                        self._enter_menu()
            elif self.state == "magi" and self.magi:
                self.magi.handle_event(ui_event)
                if self.magi.finished:
                    self._enter_menu()
            elif self.state == "elevator" and self.elevator:
                self.elevator.handle_event(ui_event)
                if self.elevator.finished:
                    self._enter_menu()
            elif self.state == "instrumentality" and self.instrumentality:
                self.instrumentality.handle_event(ui_event)
                if self.instrumentality.finished:
                    self._enter_menu()
            elif self.state == "tomori_live" and self.tomori_live:
                self.tomori_live.handle_event(ui_event)
                if self.tomori_live.finished:
                    self._enter_menu()
            elif self.state == "penpen" and self.penpen:
                self.penpen.handle_event(ui_event)
                if self.penpen.finished:
                    self._enter_menu()
            elif self.state == "life_sim" and self.life_sim:
                self.life_sim.handle_event(ui_event)
                if self.life_sim.finished:
                    if self.life_sim.launch_sortie:
                        self.quick_mode = True
                        self.buffs = self.life_sim.buffs
                        self._enter_title_card(4)
                    else:
                        self._enter_menu()
            elif self.state == "galgame" and self.galgame:
                if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                    self._enter_menu()
                else:
                    self.galgame.handle_event(ui_event)
            elif self.state == "title_card":
                if (event.type == pygame.KEYDOWN and event.key in (pygame.K_SPACE, pygame.K_RETURN)) or (
                    event.type == pygame.MOUSEBUTTONDOWN and event.button == 1
                ):
                    self._enter_combat(self.current_episode)
            elif self.state == "combat" and self.combat:
                self._handle_combat_event(event)
            elif self.state == "survival" and self.survival:
                self._handle_survival_event(event, ui_event)
            elif self.state == "yashima" and self.yashima:
                if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                    self._enter_menu()
                else:
                    self.yashima.handle_event(ui_event)
            elif self.state == "rhythm" and self.rhythm:
                if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                    self._enter_menu()
                else:
                    self.rhythm.handle_event(ui_event)
            elif self.state == "sahaquiel" and self.sahaquiel:
                if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                    self._enter_menu()
                else:
                    self.sahaquiel.handle_event(ui_event)
            elif self.state == "boss_rush" and self.boss_rush:
                self._handle_boss_rush_event(event)
            elif self.state == "angel_mode" and self.angel_mode:
                self._handle_angel_mode_event(event)
            elif self.state == "rts" and self.rts:
                if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                    self._enter_menu()
                else:
                    self.rts.handle_event(ui_event)
            elif self.state == "retry":
                if event.type == pygame.KEYDOWN:
                    if event.key in (pygame.K_r, pygame.K_SPACE, pygame.K_RETURN):
                        self._enter_combat(self.current_episode)
                    elif event.key == pygame.K_ESCAPE:
                        self._enter_menu()
                elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    self._enter_combat(self.current_episode)
            elif self.state == "credits":
                if (event.type == pygame.KEYDOWN and event.key in (pygame.K_SPACE, pygame.K_RETURN, pygame.K_ESCAPE)) or (
                    event.type == pygame.MOUSEBUTTONDOWN and event.button == 1
                ):
                    self._enter_menu()

    def _handle_menu_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.MOUSEMOTION:
            mx, my = event.pos
            self.hovered_btn = None
            for bid, rect, _ in self.menu_buttons:
                if rect.collidepoint(mx, my):
                    self.hovered_btn = bid
                    break
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            mx, my = event.pos
            for bid, rect, _ in self.menu_buttons:
                if rect.collidepoint(mx, my):
                    self.sound.play("vn_choice", 0.05)
                    self._activate_menu_button(bid)
                    return
            if self.state == "menu" and self.mascot_id != "none" and self.mascot_rect.collidepoint(mx, my):
                self._poke_mascot()
                return
        elif event.type == pygame.KEYDOWN:
            sc = getattr(event, "scancode", 0)
            if event.key in (pygame.K_RETURN, pygame.K_SPACE) and self.state == "menu":
                self.sound.play("vn_choice", 0.05)
                self.start_story_campaign()
            elif event.key == pygame.K_1:
                if self.state == "mode_hub":
                    self.hub_page = 0
                    self.sound.play("vn_blip", 0.05)
                else:
                    self._select_menu_unit("eva01")
            elif event.key == pygame.K_2:
                if self.state == "mode_hub":
                    self.hub_page = 1
                    self.sound.play("vn_blip", 0.05)
                else:
                    self._select_menu_unit("eva00")
            elif event.key == pygame.K_3:
                if self.state == "mode_hub":
                    self.hub_page = 2
                    self.sound.play("vn_blip", 0.05)
                else:
                    self._select_menu_unit("eva02")
            elif event.key == pygame.K_4:
                if self.state == "mode_hub":
                    self.hub_page = 3
                    self.sound.play("vn_blip", 0.05)
                else:
                    self._select_menu_unit("eva08")
            elif event.key == pygame.K_d:
                self._cycle_difficulty()
                self.sound.play("vn_choice", 0.05)
            elif event.key == pygame.K_t:
                self._cycle_menu_skin()
            elif event.key == pygame.K_k or sc == SCAN_K:
                self._cycle_mascot()
            elif event.key == pygame.K_h:
                self.sound.play("vn_choice", 0.05)
                self.start_magi_hack()
            elif event.key == pygame.K_p or sc == SCAN_P:
                self.sound.play("vn_choice", 0.05)
                self.start_penpen_mode()
            elif event.key == pygame.K_s and self.state == "menu":
                self.sound.play("vn_choice", 0.05)
                self.open_settings()
            elif event.key == pygame.K_g:
                self.sound.play("vn_choice", 0.05)
                self.open_archive()
            elif self.state == "mode_hub" and event.key in (pygame.K_LEFT, pygame.K_RIGHT, pygame.K_TAB):
                step = -1 if event.key == pygame.K_LEFT else 1
                self.hub_page = (self.hub_page + step) % 4
                self.sound.play("vn_blip", 0.05)
            elif event.key == pygame.K_ESCAPE:
                if self.state == "mode_hub":
                    self._enter_menu()
                else:
                    self.running = False

    def _select_menu_unit(self, uid: str) -> None:
        self.selected_unit = uid
        self.eva_rig.mesh.texture_id = self.unit_textures.get(uid, self.eva_rig.mesh.texture_id)
        self.sound.play("unit_switch", 0.05)

    def _cycle_difficulty(self) -> None:
        idx = DIFFICULTY_ORDER.index(self.difficulty)
        self.difficulty = DIFFICULTY_ORDER[(idx + 1) % len(DIFFICULTY_ORDER)]

    def _activate_menu_button(self, bid: str) -> None:
        if bid == "fullscreen":
            self.toggle_fullscreen()
        elif bid == "lang":
            self.toggle_language()
        elif bid == "settings":
            self.open_settings()
        elif bid == "diff":
            self._cycle_difficulty()
        elif bid == "unit":
            order = ["eva01", "eva00", "eva02", "eva08"]
            self._select_menu_unit(order[(order.index(self.selected_unit) + 1) % len(order)])
        elif bid == "continue":
            self.continue_saved_campaign()
        elif bid == "mode_hub":
            self.state = "mode_hub"
            self.hovered_btn = None
            self.sound.switch_bgm("alert")
        elif bid == "hub_p0":
            self.hub_page = 0
        elif bid == "hub_p1":
            self.hub_page = 1
        elif bid == "hub_p2":
            self.hub_page = 2
        elif bid == "hub_p3":
            self.hub_page = 3
        elif bid == "menu_skin_next":
            self._cycle_menu_skin()
        elif bid == "toggle_ahoge":
            self._toggle_ahoge_filter()
        elif bid == "back_menu":
            self._enter_menu()
        elif bid == "mascot_next":
            self._cycle_mascot()
        elif bid == "bgm_next":
            self._next_bgm_track()
        elif bid == "village3":
            self.start_village3_sim()
        elif bid == "elevator":
            self.start_elevator_mode()
        elif bid == "instrumentality":
            self.start_instrumentality_mode()
        elif bid == "tomori_live":
            self.start_tomori_live()
        elif bid == "eoe_mp":
            self.start_eoe_mp()
        elif bid == "wunder":
            self.start_wunder_deck()
        elif bid == "magi":
            self.start_magi_hack()
        elif bid == "penpen":
            self.start_penpen_mode()
        elif bid == "sandbox":
            self.open_sandbox_setup()
        elif bid == "life_sim":
            self.start_life_sim()
        elif bid == "story":
            self.start_story_campaign()
        elif bid == "survival":
            self.start_survival_mode()
        elif bid == "yashima":
            self.start_yashima_trial()
        elif bid == "rhythm":
            self.start_sync_rhythm()
        elif bid == "sahaquiel":
            self.start_sahaquiel_run()
        elif bid == "boss_rush":
            self.start_boss_rush()
        elif bid == "angel_mode":
            self.start_play_as_angel()
        elif bid == "rts":
            self.start_rts_mode()
        elif bid == "archive":
            self.open_archive()
        elif bid.startswith("ep") and bid[2:].isdigit():
            self.start_quick_battle(int(bid[2:]))
        elif bid == "quit":
            self.running = False

    def _handle_combat_event(self, event: pygame.event.Event) -> None:
        assert self.combat is not None
        if self.combat.victory and self.combat.victory_elapsed >= 1.65:
            if (event.type == pygame.KEYDOWN and event.key in (pygame.K_SPACE, pygame.K_RETURN, pygame.K_ESCAPE)) or (
                event.type == pygame.MOUSEBUTTONDOWN and event.button == 1
            ):
                self.combat.finished = True
                return
        if self.combat.qte_active:
            if (event.type == pygame.KEYDOWN and (event.key in (pygame.K_SPACE, pygame.K_RETURN, pygame.K_x) or getattr(event, "scancode", 0) == SCAN_X)) or (
                event.type == pygame.MOUSEBUTTONDOWN and event.button == 1
            ):
                self.combat.tap_execution_qte()
                return
        if self.combat.qte_finisher_timer > 0.0 or getattr(self.combat, "awaken_anim_timer", 0.0) > 0.0:
            # Lock combat hotkeys during brief cinema close-up so stray inputs cannot interrupt the cutscene!
            return
        if event.type == pygame.MOUSEMOTION and self.mouse_captured:
            dx, dy = event.rel
            self.combat.handle_mouse_motion(dx, dy)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if not self.mouse_captured:
                self._set_mouse_capture(True)
        elif event.type == pygame.KEYDOWN:
            sc = getattr(event, "scancode", 0)
            if event.key == pygame.K_ESCAPE:
                if self.mouse_captured:
                    self._set_mouse_capture(False)
                else:
                    self._enter_menu()
            elif event.key == pygame.K_x or sc == SCAN_X:
                self.combat.trigger_execution_qte()
            elif event.key in (pygame.K_f, pygame.K_q) or sc in (SCAN_F, SCAN_Q):
                self.combat.trigger_knife_slash()
            elif event.key == pygame.K_r or sc == SCAN_R:
                self.combat.trigger_reload()
            elif event.key == pygame.K_TAB:
                self.combat.lock_on = not self.combat.lock_on
                self.combat.set_status_banner(
                    "TARGET LOCK-ON: ENGAGED" if self.combat.lock_on else "TARGET LOCK-ON: FREE AIM", 1.3
                )
            elif event.key == pygame.K_b or sc == SCAN_B:
                self.combat.trigger_berserk(forced=False)
            elif event.key == pygame.K_g or sc == SCAN_G:
                self.combat.trigger_longinus()
            elif event.key == pygame.K_v or sc == SCAN_V:
                self.combat.toggle_sniper_mode()
            elif event.key == pygame.K_1 or sc == SCAN_1:
                self.combat.switch_unit("eva01")
            elif event.key == pygame.K_2 or sc == SCAN_2:
                self.combat.switch_unit("eva00")
            elif event.key == pygame.K_3 or sc == SCAN_3:
                self.combat.switch_unit("eva02")
            elif event.key == pygame.K_4 or sc == SCAN_4:
                self.combat.switch_unit("eva08")
            elif event.key == pygame.K_c or sc == SCAN_C:
                self.combat.cycle_camera_mode()
            elif event.key == pygame.K_m:
                muted = self.sound.toggle_mute()
                self.combat.set_status_banner("AUDIO: MUTED // 消音中" if muted else "AUDIO: ACTIVE // 音声復帰", 1.2)

    def _handle_survival_event(self, event: pygame.event.Event, ui_event: pygame.event.Event) -> None:
        assert self.survival is not None
        if self.survival.choosing_upgrade:
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                self.sound.stop_bgm()
                self._set_mouse_capture(False)
                self.state = "menu"
                return
            was_choosing = self.survival.choosing_upgrade
            self.survival.handle_ui_event(ui_event)
            if was_choosing and not self.survival.choosing_upgrade:
                self._set_mouse_capture(True)
            return
        if event.type == pygame.MOUSEMOTION and self.mouse_captured:
            self.survival.handle_mouse_motion(*event.rel)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and not self.mouse_captured:
            self._set_mouse_capture(True)
        elif event.type == pygame.KEYDOWN:
            sc = getattr(event, "scancode", 0)
            if event.key == pygame.K_ESCAPE:
                if self.mouse_captured:
                    self._set_mouse_capture(False)
                else:
                    self.sound.stop_bgm()
                    self.state = "menu"
            elif event.key in (pygame.K_f, pygame.K_q) or sc in (SCAN_F, SCAN_Q):
                self.survival.trigger_knife_slash()
            elif event.key == pygame.K_g or sc == SCAN_G:
                self.survival.trigger_longinus()
            elif event.key == pygame.K_v or sc == SCAN_V:
                self.survival.toggle_sniper_mode()
            elif event.key == pygame.K_b or sc == SCAN_B:
                self.survival.trigger_berserk()
            elif event.key == pygame.K_1 or sc == SCAN_1:
                self.survival.switch_unit("eva01")
            elif event.key == pygame.K_2 or sc == SCAN_2:
                self.survival.switch_unit("eva00")
            elif event.key == pygame.K_3 or sc == SCAN_3:
                self.survival.switch_unit("eva02")
            elif event.key == pygame.K_m:
                self.sound.toggle_mute()

    def _handle_boss_rush_event(self, event: pygame.event.Event) -> None:
        assert self.boss_rush is not None
        if self.boss_rush.victory or self.boss_rush.defeat:
            if event.type in (pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN):
                self._set_mouse_capture(False)
                self.sound.stop_bgm()
                self.state = "menu"
            return
        if event.type == pygame.MOUSEMOTION and self.mouse_captured:
            self.boss_rush.handle_mouse_motion(*event.rel)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and not self.mouse_captured:
            self._set_mouse_capture(True)
        elif event.type == pygame.KEYDOWN:
            sc = getattr(event, "scancode", 0)
            if event.key == pygame.K_ESCAPE:
                if self.mouse_captured:
                    self._set_mouse_capture(False)
                else:
                    self.sound.stop_bgm()
                    self.sound.stop("beam_charge", 80)
                    self.state = "menu"
            elif event.key in (pygame.K_f, pygame.K_q) or sc in (SCAN_F, SCAN_Q):
                self.boss_rush.trigger_knife()
            elif event.key == pygame.K_g or sc == SCAN_G:
                self.boss_rush.trigger_trinity_unison()
            elif event.key == pygame.K_1 or sc == SCAN_1:
                self.boss_rush.switch_unit("eva01")
            elif event.key == pygame.K_2 or sc == SCAN_2:
                self.boss_rush.switch_unit("eva00")
            elif event.key == pygame.K_3 or sc == SCAN_3:
                self.boss_rush.switch_unit("eva02")
            elif event.key == pygame.K_m:
                self.sound.toggle_mute()

    def _handle_angel_mode_event(self, event: pygame.event.Event) -> None:
        assert self.angel_mode is not None
        if self.angel_mode.victory or self.angel_mode.defeat:
            if event.type in (pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN):
                self._set_mouse_capture(False)
                self.sound.stop_bgm()
                self.state = "menu"
            return
        if event.type == pygame.MOUSEMOTION and self.mouse_captured:
            self.angel_mode.handle_mouse_motion(*event.rel)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and not self.mouse_captured:
            self._set_mouse_capture(True)
        elif event.type == pygame.KEYDOWN:
            sc = getattr(event, "scancode", 0)
            if event.key == pygame.K_ESCAPE:
                if self.mouse_captured:
                    self._set_mouse_capture(False)
                else:
                    self.sound.stop_bgm()
                    self.state = "menu"
            elif event.key == pygame.K_1 or sc == SCAN_1:
                self.angel_mode.switch_angel_form("ramiel")
            elif event.key == pygame.K_2 or sc == SCAN_2:
                self.angel_mode.switch_angel_form("zeruel")
            elif event.key == pygame.K_m:
                self.sound.toggle_mute()

    def _handle_eoe_mp_event(self, event: pygame.event.Event) -> None:
        assert self.eoe_mp is not None
        if self.eoe_mp.victory or self.eoe_mp.defeat:
            if (event.type == pygame.KEYDOWN and event.key in (pygame.K_SPACE, pygame.K_RETURN, pygame.K_ESCAPE)) or (
                event.type == pygame.MOUSEBUTTONDOWN and event.button == 1
            ):
                self._enter_menu()
            return
        if event.type == pygame.MOUSEMOTION and self.mouse_captured:
            self.eoe_mp.handle_mouse_motion(*event.rel)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and not self.mouse_captured:
            self._set_mouse_capture(True)
        elif event.type == pygame.KEYDOWN:
            sc = getattr(event, "scancode", 0)
            if event.key == pygame.K_ESCAPE:
                if self.mouse_captured:
                    self._set_mouse_capture(False)
                else:
                    self._enter_menu()
            elif event.key in (pygame.K_f, pygame.K_q) or sc in (SCAN_F, SCAN_Q):
                self.eoe_mp.trigger_knife_or_crush()
            elif event.key == pygame.K_b or sc == SCAN_B:
                self.eoe_mp.trigger_beast()
            elif event.key == pygame.K_c or sc == SCAN_C:
                self.eoe_mp.camera_mode = 1 - self.eoe_mp.camera_mode
                self.sound.play("unit_switch", 0.05)
            elif event.key == pygame.K_m:
                self.sound.toggle_mute()

    def _update(self, dt: float) -> None:
        if self.bgm_toast_timer > 0.0:
            self.bgm_toast_timer = max(0.0, self.bgm_toast_timer - dt)
        if self.mascot_bounce > 0.0:
            self.mascot_bounce = max(0.0, self.mascot_bounce - dt * 3.8)
        if self.mascot_custom_timer > 0.0:
            self.mascot_custom_timer = max(0.0, self.mascot_custom_timer - dt)
            if self.mascot_custom_timer <= 0.0:
                self._refresh_mascot_greeting()

        if self.state in ("menu", "mode_hub"):
            self.menu_elapsed += dt
            self.menu_eva_anim.update(
                dt=dt, elapsed=self.menu_elapsed, horiz_speed=0.0, stride_phase=0.0,
                on_ground=True, dash_timer=0.0, at_active=False, knife_swing_timer=0.0,
                weapon_mode="rifle", rifle_recoil=0.0, berserk=False,
            )
        elif self.state == "village3" and self.village3:
            self.village3.update(dt)
        elif self.state == "eoe_mp" and self.eoe_mp:
            gp_b = self._poll_gamepad(dt)
            mb = pygame.mouse.get_pressed(3)
            self.eoe_mp.update(dt, pygame.key.get_pressed(), (mb[0] or gp_b[0], mb[1], mb[2] or gp_b[2]), self.action_input)
            if (self.eoe_mp.victory or self.eoe_mp.defeat) and self.mouse_captured:
                self._set_mouse_capture(False)
        elif self.state == "wunder" and self.wunder:
            self.wunder.update(dt, pygame.key.get_pressed(), pygame.mouse.get_pressed(3), self.action_input)
            if self.wunder.finished:
                self._enter_menu()
        elif self.state == "magi" and self.magi:
            self.magi.update(dt)
            if self.magi.finished:
                self._enter_menu()
        elif self.state == "elevator" and self.elevator:
            self.elevator.update(dt)
            if self.elevator.finished:
                self._enter_menu()
        elif self.state == "instrumentality" and self.instrumentality:
            self.instrumentality.update(dt)
            if self.instrumentality.finished:
                self._enter_menu()
        elif self.state == "tomori_live" and self.tomori_live:
            self.tomori_live.update(dt)
            if self.tomori_live.finished:
                self._enter_menu()
        elif self.state == "penpen" and self.penpen:
            self.penpen.update(dt, pygame.key.get_pressed(), self.action_input)
            if self.penpen.finished:
                self._enter_menu()
        elif self.state == "life_sim" and self.life_sim:
            self.life_sim.update(dt)
        elif self.state == "galgame" and self.galgame:
            self.galgame.update(dt)
            if self.galgame.finished:
                self._on_galgame_finished()
        elif self.state == "title_card":
            self.title_card_timer += dt
            if self.title_card_timer >= self.title_card_duration:
                self._enter_combat(self.current_episode)
        elif self.state == "combat" and self.combat:
            gp_b = self._poll_gamepad(dt)
            keys = pygame.key.get_pressed()
            mb = pygame.mouse.get_pressed(3)
            self.combat.update(dt, keys, (mb[0] or gp_b[0], mb[1], mb[2] or gp_b[2]), self.action_input)
            if self.combat.finished:
                self._on_combat_finished()
        elif self.state == "survival" and self.survival:
            was_choosing = self.survival.choosing_upgrade
            keys = pygame.key.get_pressed()
            mouse_btns = pygame.mouse.get_pressed(3)
            self.survival.update(dt, keys, mouse_btns, self.action_input)
            if not was_choosing and self.survival.choosing_upgrade:
                self._set_mouse_capture(False)
            if self.survival.finished:
                self._set_mouse_capture(False)
                self.sound.stop_bgm()
                self.state = "menu"
        elif self.state == "yashima" and self.yashima:
            self.yashima.update(dt)
            if self.yashima.finished:
                self.sound.stop_bgm()
                self.state = "menu"
        elif self.state == "rhythm" and self.rhythm:
            self.rhythm.update(dt)
            if self.rhythm.finished:
                self.sound.stop_bgm()
                self.state = "menu"
        elif self.state == "sahaquiel" and self.sahaquiel:
            self.sahaquiel.update(dt, pygame.key.get_pressed(), self.action_input)
            if self.sahaquiel.finished:
                self.sound.stop_bgm()
                self.state = "menu"
        elif self.state == "boss_rush" and self.boss_rush:
            self.boss_rush.update(dt, pygame.key.get_pressed(), pygame.mouse.get_pressed(3), self.action_input)
            if (self.boss_rush.victory or self.boss_rush.defeat) and self.mouse_captured:
                self._set_mouse_capture(False)
        elif self.state == "angel_mode" and self.angel_mode:
            self.angel_mode.update(dt, pygame.key.get_pressed(), pygame.mouse.get_pressed(3), self.action_input)
            if (self.angel_mode.victory or self.angel_mode.defeat) and self.mouse_captured:
                self._set_mouse_capture(False)
        elif self.state == "rts" and self.rts:
            self.rts.update(dt, pygame.key.get_pressed())
            if self.rts.finished:
                self._enter_menu()

    def _draw_bgm_toast(self) -> None:
        if self.bgm_toast_timer <= 0.0 or not self.bgm_toast:
            return
        t = self.f_xs.render(self.bgm_toast, True, HUD_CYAN)
        tw = t.get_width() + 28
        rx = WINDOW_WIDTH - tw - 24
        ry = WINDOW_HEIGHT - 52 if self.state != "menu" else 20
        pygame.draw.rect(self.ui_surface, (10, 14, 24, 228), (rx, ry, tw, 32))
        pygame.draw.rect(self.ui_surface, HUD_CYAN, (rx, ry, tw, 32), 2)
        self.ui_surface.blit(t, (rx + 14, ry + 7))

    def _render(self) -> None:
        if self.state == "menu":
            self._render_live_3d_menu_backdrop()
            self._render_menu_overlay()
            self._draw_bgm_toast()
            self.renderer.draw_overlay_surface(self.ui_surface)
        elif self.state == "mode_hub":
            self._render_live_3d_menu_backdrop()
            self._render_mode_hub_overlay()
            self._draw_bgm_toast()
            self.renderer.draw_overlay_surface(self.ui_surface)
        elif self.state == "village3" and self.village3:
            self.renderer.clear_2d_only()
            self.village3.render(self.ui_surface)
            self._draw_bgm_toast()
            self.renderer.draw_overlay_surface(self.ui_surface)
        elif self.state == "sandbox_setup" and self.sandbox_setup:
            self.renderer.clear_2d_only()
            self.sandbox_setup.render(self.ui_surface)
            self._draw_bgm_toast()
            self.renderer.draw_overlay_surface(self.ui_surface)
        elif self.state == "eoe_mp" and self.eoe_mp:
            self.eoe_mp.render_3d(self.renderer)
            self.eoe_mp.render_hud(self.ui_surface, finisher=self.finisher, hud=self.hud)
            if not self.mouse_captured and not self.eoe_mp.victory and not self.eoe_mp.defeat:
                self._draw_pause_hint()
            self._draw_bgm_toast()
            self.renderer.draw_overlay_surface(self.ui_surface)
        elif self.state == "wunder" and self.wunder:
            self.wunder.render_3d(self.renderer)
            self.wunder.render_hud(self.ui_surface, finisher=self.finisher)
            self._draw_bgm_toast()
            self.renderer.draw_overlay_surface(self.ui_surface)
        elif self.state == "magi" and self.magi:
            self.renderer.clear_2d_only()
            self.magi.render(self.ui_surface)
            self._draw_bgm_toast()
            self.renderer.draw_overlay_surface(self.ui_surface)
        elif self.state == "elevator" and self.elevator:
            self.renderer.clear_2d_only()
            self.elevator.render(self.ui_surface)
            self._draw_bgm_toast()
            self.renderer.draw_overlay_surface(self.ui_surface)
        elif self.state == "instrumentality" and self.instrumentality:
            self.instrumentality.render_3d(self.renderer)
            self.instrumentality.render_hud(self.ui_surface)
            self._draw_bgm_toast()
            self.renderer.draw_overlay_surface(self.ui_surface)
        elif self.state == "tomori_live" and self.tomori_live:
            self.tomori_live.render_3d(self.renderer)
            self.tomori_live.render_hud(self.ui_surface)
            self._draw_bgm_toast()
            self.renderer.draw_overlay_surface(self.ui_surface)
        elif self.state == "penpen" and self.penpen:
            self.penpen.render_3d(self.renderer)
            self.penpen.render_hud(self.ui_surface)
            self._draw_bgm_toast()
            self.renderer.draw_overlay_surface(self.ui_surface)
        elif self.state == "life_sim" and self.life_sim:
            self.life_sim.render_3d(self.renderer)
            self.life_sim.render_hud(self.ui_surface)
            self.renderer.draw_overlay_surface(self.ui_surface)
        elif self.state == "archive" and self.archive_ui:
            self.renderer.clear_2d_only()
            self.archive_ui.render(self.ui_surface)
            self._draw_bgm_toast()
            self.renderer.draw_overlay_surface(self.ui_surface)
        elif self.state == "settings" and self.settings_ui:
            self.renderer.clear_2d_only()
            gp_name = self.gamepad.get_name() if self.gamepad is not None else ""
            self.settings_ui.render(self.ui_surface, gamepad_name=gp_name)
            self._draw_bgm_toast()
            self.renderer.draw_overlay_surface(self.ui_surface)
        elif self.state == "galgame" and self.galgame:
            self.renderer.clear_2d_only()
            self.galgame.render(self.ui_surface)
            self.renderer.draw_overlay_surface(self.ui_surface)
        elif self.state == "title_card":
            self.renderer.clear_2d_only()
            ep_lbl, cn_t, en_t = EPISODE_CARDS[self.current_episode]
            self.hud.render_episode_title_card(
                self.ui_surface, ep_lbl, cn_t, en_t, self.title_card_timer / self.title_card_duration
            )
            self.renderer.draw_overlay_surface(self.ui_surface)
        elif self.state == "combat" and self.combat:
            self.combat.render_3d(self.renderer)
            self.hud.render_combat_hud(self.ui_surface, self.combat, finisher=self.finisher)
            if not self.mouse_captured and not self.combat.victory and not self.combat.defeat:
                self._draw_pause_hint()
            self.renderer.draw_overlay_surface(self.ui_surface)
        elif self.state == "survival" and self.survival:
            self.survival.render_3d(self.renderer)
            self.survival.render_hud(self.ui_surface)
            if not self.mouse_captured and not self.survival.choosing_upgrade and not self.survival.defeat:
                self._draw_pause_hint()
            self.renderer.draw_overlay_surface(self.ui_surface)
        elif self.state == "yashima" and self.yashima:
            self.yashima.render_3d(self.renderer)
            self.yashima.render_hud(self.ui_surface, finisher=self.finisher)
            self.renderer.draw_overlay_surface(self.ui_surface)
        elif self.state == "rhythm" and self.rhythm:
            self.rhythm.render_3d(self.renderer)
            self.rhythm.render_hud(self.ui_surface, finisher=self.finisher)
            self.renderer.draw_overlay_surface(self.ui_surface)
        elif self.state == "sahaquiel" and self.sahaquiel:
            self.sahaquiel.render_3d(self.renderer)
            self.sahaquiel.render_hud(self.ui_surface, finisher=self.finisher)
            self.renderer.draw_overlay_surface(self.ui_surface)
        elif self.state == "boss_rush" and self.boss_rush:
            self.boss_rush.render_3d(self.renderer)
            self.boss_rush.render_hud(self.ui_surface, finisher=self.finisher)
            if not self.mouse_captured and not self.boss_rush.victory and not self.boss_rush.defeat:
                self._draw_pause_hint()
            self.renderer.draw_overlay_surface(self.ui_surface)
        elif self.state == "angel_mode" and self.angel_mode:
            self.angel_mode.render_3d(self.renderer)
            self.angel_mode.render_hud(self.ui_surface, finisher=self.finisher)
            if not self.mouse_captured and not self.angel_mode.victory and not self.angel_mode.defeat:
                self._draw_pause_hint()
            self.renderer.draw_overlay_surface(self.ui_surface)
        elif self.state == "rts" and self.rts:
            self.rts.render_3d(self.renderer)
            self.rts.render_hud(self.ui_surface, finisher=self.finisher)
            self.renderer.draw_overlay_surface(self.ui_surface)
        elif self.state == "retry":
            if self.combat:
                self.combat.render_3d(self.renderer)
            self._render_retry_overlay()
            self.renderer.draw_overlay_surface(self.ui_surface)
        elif self.state == "credits":
            self._render_live_3d_menu_backdrop()
            self._render_credits_overlay()
            self.renderer.draw_overlay_surface(self.ui_surface)

    def _render_live_3d_menu_backdrop(self) -> None:
        """Render dramatic slow-orbiting 3D EVA-01 standing heroically on the right side of the main menu."""
        t = self.menu_elapsed
        ang = math.sin(t * 0.25) * 0.35 + 0.18
        cam_pos = vec3(math.sin(ang) * 19.0 - 2.0, 9.2 + math.sin(t * 0.45) * 0.8, math.cos(ang) * 19.0)
        target = vec3(-1.8, 7.2, 0.0)
        view = mat4_look_at(cam_pos, target, vec3(0.0, 1.0, 0.0))
        proj = mat4_perspective(50.0, self.win_w / max(self.win_h, 1), 0.5, 360.0)

        skin = self.archive.get_menu_skin()
        atm_map = {
            "eoe_sea": {
                "sky_zenith": (0.14, 0.01, 0.02),
                "sky_mid": (0.42, 0.04, 0.04),
                "sky_horizon": (0.86, 0.14, 0.08),
                "cloud_color": (0.68, 0.12, 0.10),
                "sun_color": (1.0, 0.36, 0.22),
                "fog_color": (0.42, 0.05, 0.05),
                "rim_color": (1.0, 0.28, 0.18),
                "shadow_tint": (0.34, 0.08, 0.10),
                "sun_dir": (0.15, 0.35, -0.85),
            },
            "village3_sky": {
                "sky_zenith": (0.18, 0.52, 0.90),
                "sky_mid": (0.48, 0.76, 0.98),
                "sky_horizon": (0.84, 0.93, 0.98),
                "cloud_color": (1.0, 1.0, 1.0),
                "sun_color": (1.0, 0.96, 0.80),
                "fog_color": (0.72, 0.86, 0.94),
                "rim_color": (1.0, 0.96, 0.82),
                "shadow_tint": (0.44, 0.54, 0.68),
                "sun_dir": (0.45, 0.75, 0.45),
            },
            "misato_ldk": {
                "sky_zenith": (0.18, 0.14, 0.26),
                "sky_mid": (0.34, 0.22, 0.28),
                "sky_horizon": (0.58, 0.38, 0.24),
                "cloud_color": (0.76, 0.48, 0.32),
                "sun_color": (1.0, 0.82, 0.55),
                "fog_color": (0.28, 0.20, 0.22),
                "rim_color": (1.0, 0.72, 0.42),
                "shadow_tint": (0.36, 0.28, 0.34),
                "sun_dir": (0.35, 0.65, 0.65),
            },
        }
        self.renderer.begin_frame(view, proj, cam_pos, ang, 0.07, t, berserk=0.0, atmosphere=atm_map.get(skin))
        if skin == "eoe_sea":
            self.renderer.draw_cel_mesh(self.env_meshes["ground"], mat4_trs((0, 0, 0)), tint=(1.35, 0.20, 0.18), outline_width=0.0)
            self.renderer.draw_cel_mesh(self.env_meshes["mountains"], mat4_trs((0, 0, 0)), tint=(0.62, 0.12, 0.12), outline_width=0.0)
            box = self.env_meshes.get("box")
            if box is None:
                from src.meshes import MeshBuilder
                mb = MeshBuilder(); mb.add_box((0.0, 0.0, 0.0), (1.0, 1.0, 1.0), (1.0, 1.0, 1.0))
                box = mb.build()
                self.env_meshes["box"] = box
            for mx, mz, mh in ((-18, -32, 22), (24, -40, 28), (2, -52, 34)):
                self.renderer.draw_cel_mesh(box, mat4_trs((mx, mh * 0.5, mz), scale=(2.2, mh, 2.2)), tint=(1.0, 0.28, 0.22), emissive=0.72, outline_width=0.0)
                self.renderer.draw_cel_mesh(box, mat4_trs((mx, mh * 0.72, mz), scale=(12.0, 2.0, 2.0)), tint=(1.0, 0.42, 0.28), emissive=0.82, outline_width=0.0)
        elif skin == "village3_sky":
            self.renderer.draw_cel_mesh(self.env_meshes["ground"], mat4_trs((0, 0, 0)), tint=(0.46, 0.92, 0.44), outline_width=0.0)
            self.renderer.draw_cel_mesh(self.env_meshes["mountains"], mat4_trs((0, 0, 0)), tint=(0.38, 0.76, 0.42), outline_width=0.0)
            self.renderer.draw_cel_mesh(self.env_meshes["eva_power_tower"], mat4_trs((22.0, 0.0, -18.0), scale=(28.0, 28.0, 28.0)), tint=(0.86, 0.90, 0.96), outline_width=0.04)
        elif skin == "misato_ldk":
            if self._menu_ldk_assets is None:
                from src.penpen_models import build_penpen_and_tomori_assets
                self._menu_ldk_assets = build_penpen_and_tomori_assets()
            apt_mesh = self._menu_ldk_assets.get("apt_mesh")
            if apt_mesh is not None:
                self.renderer.draw_cel_mesh(apt_mesh, mat4_trs((2.0, 0.0, -2.0), scale=(1.1, 1.1, 1.1)), tint=(0.82, 0.78, 0.74), outline_width=0.0)
            else:
                self.renderer.draw_cel_mesh(self.env_meshes["ground"], mat4_trs((0, 0, 0)), tint=(0.76, 0.56, 0.38), outline_width=0.0)
            from src.penpen_mode import draw_penpen_rig
            draw_penpen_rig(
                self.renderer, self._menu_ldk_assets,
                vec3(7.2, 0.0, 3.2),
                body_rot=(0.0, -0.55 + math.sin(t * 2.2) * 0.25, math.sin(t * 4.4) * 0.08),
                scale=1.15,
            )
        else:
            self.renderer.draw_cel_mesh(self.env_meshes["ground"], mat4_trs((0, 0, 0)), outline_width=0.0)
            self.renderer.draw_cel_mesh(self.env_meshes["mountains"], mat4_trs((0, 0, 0)), outline_width=0.0)
            # Framing Authentic Tokyo-3 Armored Skyscrapers, Elevated Viaduct & Steel Lattice High-Voltage Power Tower!
            self.renderer.draw_cel_mesh(self.env_meshes["nerv_launch_hatch"], mat4_trs((4.4, 0.0, 0.0), scale=(0.55, 0.8, 0.55)), outline_width=0.04)
            for bx, bz, bw, bh, mk in (
                (-26, -28, 22, 36, "building"),
                (25, -30, 26, 42, "tokyo3_fortress_tower"),
                (-42, 6, 22, 32, "tokyo3_twin_spire"),
                (36, 12, 22, 34, "building"),
                (4, -58, 30, 50, "tokyo3_fortress_tower"),
            ):
                self.renderer.draw_cel_mesh(self.env_meshes[mk], mat4_trs((bx, -0.5, bz), scale=(bw, bh, bw)), tint=(0.86, 0.88, 0.98), outline_width=0.0)
            self.renderer.draw_cel_mesh(self.env_meshes["eva_power_tower"], mat4_trs((22.0, 0.0, -14.0), scale=(32.0, 32.0, 32.0)), tint=(0.90, 0.84, 0.88), outline_width=0.04)
            self.renderer.draw_cel_mesh(self.env_meshes["tokyo3_viaduct"], mat4_trs((4.0, 0.0, -42.0)), tint=(0.92, 0.86, 0.90), outline_width=0.04)

        # Heroic 3/4 front TRUE 25.5K-tri 78-bone EVA on center-right (leaves far-right clean for Mascot!)
        eva_x = 2.6 if (self.state == "menu" and self.mascot_id != "none") else 4.4
        paint_id = self.archive.get_hangar_paint()
        paint_tint = next((c for k, _n, c in HANGAR_PAINTS if k == paint_id), (1.0, 1.0, 1.0))
        eva_mesh = self.eva_rig.get_mesh(self.selected_unit)
        eva_mesh.texture_id = self.unit_textures.get(self.selected_unit, eva_mesh.texture_id)
        root = mat4_trs((eva_x, 0.0, 0.0), rot_xyz=(0.0, -0.35, 0.0))
        # Soft contact shadow beneath live 3D Menu EVA!
        self.renderer.draw_ground_shadow(eva_x, 0.0, 5.2, alpha=0.52)
        self.renderer.draw_cel_mesh(
            eva_mesh, root, tint=paint_tint, outline_width=0.042, bone_mats=self.menu_eva_anim.skin_mats
        )
        draw_eva_unit_attachments(self.renderer, self.selected_unit, root, self.menu_eva_anim, self.eva_weapons, tint=paint_tint)
        hand_m = root @ self.menu_eva_anim.get_bone_world_matrix("RightHand")
        wpn_key = "positron" if self.selected_unit == "eva00" else ("eva08_twin_gun" if self.selected_unit == "eva08" else "rifle")
        self.renderer.draw_cel_mesh(
            self.eva_weapons[wpn_key],
            hand_m @ get_weapon_grip_matrix(wpn_key),
            outline_width=0.045,
        )

        # Distant hovering Ramiel crystal + glowing octagonal A.T. Field in active unit color
        m_ram = mat4_trs((12.0, 23.0 + math.sin(t) * 1.4, -56.0), rot_xyz=(0.0, t * 0.7, 0.0), scale=(1.0, 1.0, 1.0))
        self.renderer.draw_cel_mesh(self.angel_meshes["ramiel"], m_ram, emissive=0.25, outline_width=0.14)
        self.renderer.draw_at_field(
            mat4_trs((eva_x, 6.2, 4.4), rot_xyz=(0.0, -0.35, 0.0), scale=(5.8, 5.8, 1.0)),
            t,
            intensity=0.50,
            color=EVA_UNITS[self.selected_unit]["at_color"],
        )

    def _render_menu_overlay(self) -> None:
        """Sleek, airy AAA minimalist NERV Title Screen (5 clean hero actions + compact bottom dock)."""
        surf = self.ui_surface
        surf.fill((0, 0, 0, 0))
        w, h = WINDOW_WIDTH, WINDOW_HEIGHT

        # Trimmed sleek translucent left navigation panel (gives live 3D EVA-01 huge breathing room!)
        panel_w = 516
        panel = pygame.Surface((panel_w, h), pygame.SRCALPHA)
        panel.fill((9, 6, 15, 192))
        surf.blit(panel, (0, 0))
        pygame.draw.line(surf, HUD_AMBER, (panel_w, 0), (panel_w, h), 3)

        # Header: EVA-01 hex emblem + [L] Lang + [S] Settings + [F11] Fullscreen pills
        surf.blit(
            self._menu_eva_badge,
            (56 - self._menu_eva_badge.get_width() // 2, 56 - self._menu_eva_badge.get_height() // 2),
        )
        surf.blit(self.f_xs.render("NERV // TOKYO-3", True, HUD_AMBER_BRIGHT), (84, 48))

        lang_rect = pygame.Rect(216, 40, 84, 32)
        is_zh = (get_lang() == "zh")
        lang_lbl = "[L] 中/日" if is_zh else "[L] 日/中"
        lang_hov = (self.hovered_btn == "lang")
        pygame.draw.rect(surf, (24, 62, 42, 232) if (lang_hov or is_zh) else (24, 18, 36, 214), lang_rect)
        pygame.draw.rect(surf, HUD_WHITE if lang_hov else (HUD_GREEN if is_zh else (196, 146, 255)), lang_rect, 2)
        lang_t = self.f_xs.render(lang_lbl, True, HUD_WHITE if lang_hov else (HUD_GREEN if is_zh else (216, 186, 255)))
        surf.blit(lang_t, (lang_rect.centerx - lang_t.get_width() // 2, lang_rect.y + 7))

        set_rect = pygame.Rect(308, 40, 82, 32)
        set_hov = (self.hovered_btn == "settings")
        pygame.draw.rect(surf, (44, 32, 22, 230) if set_hov else (22, 18, 30, 210), set_rect)
        pygame.draw.rect(surf, HUD_WHITE if set_hov else HUD_AMBER_BRIGHT, set_rect, 2)
        set_t = self.f_xs.render("[S] 設定", True, HUD_WHITE if set_hov else HUD_AMBER_BRIGHT)
        surf.blit(set_t, (set_rect.centerx - set_t.get_width() // 2, set_rect.y + 7))

        fs_rect = pygame.Rect(398, 40, 96, 32)
        fs_lbl = "[F11] 窓表示" if self.is_fullscreen else "[F11] 全画面"
        fs_hov = (self.hovered_btn == "fullscreen")
        pygame.draw.rect(surf, (24, 48, 64, 230) if fs_hov else (16, 26, 40, 210), fs_rect)
        pygame.draw.rect(surf, HUD_WHITE if fs_hov else HUD_CYAN, fs_rect, 2)
        fs_t = self.f_xs.render(fs_lbl, True, HUD_WHITE if fs_hov else HUD_CYAN)
        surf.blit(fs_t, (fs_rect.centerx - fs_t.get_width() // 2, fs_rect.y + 7))

        # Iconic EVA Heavy Mincho Title Block
        surf.blit(self.f_title.render("EVA ONLY", True, HUD_WHITE), (42, 96))
        surf.blit(self.f_sub.render("NEON GENESIS  //  ULTIMATE EDITION", True, HUD_AMBER_BRIGHT), (44, 168))
        pygame.draw.line(surf, HUD_RED, (42, 204), (474, 204), 2)

        # Clean Spacious Primary Actions (4-5 Hero Cards!)
        save_sum = self.archive.get_save_summary()
        self.menu_buttons = [("lang", lang_rect, lang_lbl), ("settings", set_rect, "[S] 設定"), ("fullscreen", fs_rect, fs_lbl)]

        hero_items: list[tuple[str, str, str, tuple[int, int, int]]] = []
        if save_sum:
            short_sum = save_sum.split(" (")[0]
            hero_items.append(("continue", "前回の作戦を再開", f"記録データ：{short_sum}", HUD_GREEN))
        hero_items.extend([
            ("story", "第壱話より出撃（全7話）", "7体の使徒迎撃 × 原作主要人物 × 第二人称物語 × 8結末", HUD_RED),
            ("mode_hub", "作戦司令室・全モード一覧  >>", "戦闘 / 戦術 / 物語・心理 / 音ゲー・彩蛋（全16モード＋7使徒）", HUD_CYAN),
            ("life_sim", "決戦まで7日間・格納庫整備", "日常イベント＆絆育成・永久武装換装・光学塗装", HUD_AMBER_BRIGHT),
            ("archive", f"NERV 極秘資料 ({len(self.archive.archive['unlocked_endings'])}/8)", "8エンディング・7使徒データ・分岐チャート・31枚CG", (196, 146, 255)),
        ])

        top_y = 224 if save_sum else 242
        card_h = 68 if save_sum else 78
        gap = 14 if save_sum else 18

        for i, (bid, title, sub, col) in enumerate(hero_items):
            r = pygame.Rect(42, top_y + i * (card_h + gap), 444, card_h)
            self.menu_buttons.append((bid, r, title))
            hov = (self.hovered_btn == bid)
            is_hero = bid in ("story", "continue")
            bg = (128, 22, 28, 232) if (hov and bid == "story") else (
                (22, 68, 42, 232) if (hov and bid == "continue") else (
                    (30, 26, 46, 235) if hov else ((46, 14, 22, 215) if is_hero else (16, 14, 26, 205))
                )
            )
            pygame.draw.rect(surf, bg, r)
            pygame.draw.rect(surf, HUD_WHITE if hov else col, r, 3 if hov else 2)
            # Clean left vertical accent bar
            pygame.draw.rect(surf, col, (r.x, r.y, 6, r.h))
            surf.blit(self.f_btn.render(title, True, HUD_WHITE), (r.x + 22, r.y + (10 if save_sum else 14)))
            surf.blit(self.f_xs.render(sub, True, (206, 206, 218)), (r.x + 22, r.y + (40 if save_sum else 46)))

        # Compact Sleek Bottom Quick-Config Dock (Difficulty · Starter Unit · Quit)
        dock_y = h - 62
        diff_tag = DIFFICULTY_PROFILES[self.difficulty]["tag"]
        diff_col = HUD_RED if self.difficulty == "nightmare" else (HUD_AMBER_BRIGHT if self.difficulty == "hard" else HUD_GREEN)
        u_spec = EVA_UNITS[self.selected_unit]
        dock_specs = [
            ("diff", pygame.Rect(42, dock_y, 142, 38), f"[D] {diff_tag}", diff_col),
            ("unit", pygame.Rect(192, dock_y, 184, 38), f"[1-4] {u_spec['code']} {u_spec['pilot']}", u_spec["hud_color"]),
            ("quit", pygame.Rect(384, dock_y, 102, 38), "終了", HUD_AMBER),
        ]
        for bid, dr, dlbl, dcol in dock_specs:
            self.menu_buttons.append((bid, dr, dlbl))
            dhov = (self.hovered_btn == bid)
            pygame.draw.rect(surf, (32, 26, 44, 230) if dhov else (15, 13, 24, 215), dr)
            pygame.draw.rect(surf, HUD_WHITE if dhov else dcol, dr, 2)
            ds = self.f_xs.render(dlbl, True, HUD_WHITE if dhov else dcol)
            surf.blit(ds, (dr.centerx - ds.get_width() // 2, dr.y + 10))

        # Far-Right Interactive Mascot (看板娘) + Real-Clock Greeting Bubble + Bottom-Right [K]/[N] Bar!
        self._render_menu_mascot(surf)

    def _render_menu_mascot(self, surf: pygame.Surface) -> None:
        w, h = WINDOW_WIDTH, WINDOW_HEIGHT
        m_info = next((m for m in MASCOT_ROSTER if m[0] == self.mascot_id), MASCOT_ROSTER[0])
        mid, mname, img_key, mcol = m_info

        # Bottom-right clean 3-pill dock: [T] 背景スキン + [K] キャラクター + [N] BGM 曲送り
        # ([H] MAGI & [P] PEN2 remain live keyboard shortcuts + cleanly organized in Mode Hub!)
        cur_sk = MENU_SKIN_LABELS.get(self.archive.get_menu_skin(), "第3新東京市")
        sk_btn = pygame.Rect(w - 576, h - 54, 174, 34)
        m_btn = pygame.Rect(w - 394, h - 54, 174, 34)
        b_btn = pygame.Rect(w - 212, h - 54, 190, 34)
        self.menu_buttons.append(("menu_skin_next", sk_btn, f"[T] {cur_sk}"))
        self.menu_buttons.append(("mascot_next", m_btn, f"[K] {mname}"))
        raw_bgm = (self.sound.bgm_track_name or "Rei I").split(" (")[0]
        bgm_short = raw_bgm[:14]
        self.menu_buttons.append(("bgm_next", b_btn, f"[N] {bgm_short}"))
        shov = (self.hovered_btn == "menu_skin_next")
        pygame.draw.rect(surf, (44, 32, 22, 234) if shov else (18, 16, 28, 218), sk_btn)
        pygame.draw.rect(surf, HUD_WHITE if shov else HUD_AMBER_BRIGHT, sk_btn, 2)
        st = self.f_xs.render(f"[T] {cur_sk}", True, HUD_WHITE if shov else HUD_AMBER_BRIGHT)
        surf.blit(st, (sk_btn.centerx - st.get_width() // 2, sk_btn.y + 8))

        if is_ahoge_filter_active():
            ab = pygame.Rect(532, 18, 108, 30)
            self.menu_buttons.append(("toggle_ahoge", ab, "呆毛 ON"))
            pygame.draw.rect(surf, (24, 48, 62, 230), ab)
            pygame.draw.rect(surf, (148, 224, 255), ab, 2)
            at = self.f_xs.render("呆毛 ON", True, (220, 246, 255))
            surf.blit(at, (ab.centerx - at.get_width() // 2, ab.y + 6))

        if mid != "none":
            img = self._get_mascot_img(img_key)
            if img is not None:
                bob = math.sin(self.menu_elapsed * 2.2) * 4.0 - math.sin(self.mascot_bounce * math.pi) * 16.0
                iw, ih = img.get_size()
                px = w - iw + 18
                py = h - 58 - ih + 38 + int(bob)
                # Subtle glowing backplate halo on click reaction
                if self.mascot_bounce > 0.05:
                    draw_hex_polygon(surf, px + iw // 2, py + 150, int(74 + 30 * self.mascot_bounce), (*mcol, int(190 * self.mascot_bounce)), 3)
                surf.blit(img, (px, py))
                self.mascot_rect = pygame.Rect(max(w - 300, px + 30), max(120, py), min(280, iw - 40), min(430, ih - 20))

            # Crisp Translucent Speech Bubble above Mascot with Real-Clock Time Greeting / Click Reaction!
            bw = 396
            bx = w - bw - 20
            by = 62 if self.bgm_toast_timer > 0.0 else 22
            # Wrap mascot_line neatly into 2-3 lines
            lines: list[str] = []
            cur = ""
            for ch in tr(self.mascot_line):
                if self.f_xs.size(cur + ch)[0] > bw - 26 and cur:
                    lines.append(cur)
                    cur = ch
                else:
                    cur += ch
            if cur:
                lines.append(cur)
            bh = 44 + len(lines[:3]) * 20
            bubble = pygame.Rect(bx, by, bw, bh)
            pygame.draw.rect(surf, (12, 10, 22, 218), bubble)
            pygame.draw.rect(surf, mcol, bubble, 2)
            pygame.draw.rect(surf, mcol, (bx, by, 5, bh))
            hdr = f"{mname} // {self.mascot_mood}"
            surf.blit(self.f_xs.render(hdr, True, mcol), (bx + 14, by + 7))
            for idx_l, ln in enumerate(lines[:3]):
                surf.blit(self.f_xs.render(ln, True, HUD_WHITE), (bx + 14, by + 30 + idx_l * 20))
            tip = self.f_xs.render("クリック会話", True, (150, 152, 168))
            surf.blit(tip, (bx + bw - tip.get_width() - 10, by + 7))
        else:
            self.mascot_rect = pygame.Rect(0, 0, 0, 0)

        for bid, r, lbl, col in (
            ("mascot_next", m_btn, f"[K] {mname}", mcol),
            ("bgm_next", b_btn, f"[N] {bgm_short}", HUD_CYAN),
        ):
            hov = (self.hovered_btn == bid)
            pygame.draw.rect(surf, (30, 24, 46, 232) if hov else (12, 11, 22, 214), r)
            pygame.draw.rect(surf, HUD_WHITE if hov else col, r, 2)
            ts = self.f_xs.render(lbl, True, HUD_WHITE if hov else col)
            surf.blit(ts, (r.centerx - ts.get_width() // 2, r.y + 8))

    def _render_mode_hub_overlay(self) -> None:
        """Clean 4-Tab Categorized NERV Operation Hub hosting ALL 16 Modes + 7-Boss Practice (zero duplication!)."""
        surf = self.ui_surface
        surf.fill((0, 0, 0, 0))
        w, h = WINDOW_WIDTH, WINDOW_HEIGHT

        dim = pygame.Surface((w, h), pygame.SRCALPHA)
        dim.fill((8, 6, 16, 220))
        surf.blit(dim, (0, 0))

        # Top Bar + 4 Crisp Category Tabs
        surf.blit(
            self._hub_eva_badge,
            (48 - self._hub_eva_badge.get_width() // 2, 46 - self._hub_eva_badge.get_height() // 2),
        )
        surf.blit(self.f_btn.render("NERV 作戦司令室", True, HUD_WHITE), (76, 30))

        tabs = (
            ("hub_p0", "[1] 決戦・アクション", 0, HUD_RED),
            ("hub_p1", "[2] 戦術・演習", 1, HUD_CYAN),
            ("hub_p2", "[3] 物語・心理劇", 2, HUD_AMBER_BRIGHT),
            ("hub_p3", "[4] 音ゲー・彩蛋", 3, (214, 146, 255)),
        )
        back_r = pygame.Rect(w - 196, 26, 152, 40)
        self.menu_buttons = [("back_menu", back_r, "タイトルへ戻る")]
        for ti, (bid, lbl, pg, col) in enumerate(tabs):
            tr_r = pygame.Rect(310 + ti * 188, 26, 180, 40)
            self.menu_buttons.append((bid, tr_r, lbl))
            active = (self.hub_page == pg)
            hov = (self.hovered_btn == bid)
            pygame.draw.rect(surf, (46, 28, 62, 240) if active else ((28, 22, 42, 226) if hov else (16, 14, 28, 216)), tr_r)
            pygame.draw.rect(surf, col if active else (HUD_WHITE if hov else (96, 102, 126)), tr_r, 3 if active else 2)
            ts = self.f_xs.render(lbl, True, HUD_WHITE if active else (188, 194, 212))
            surf.blit(ts, (tr_r.centerx - ts.get_width() // 2, tr_r.y + 11))

        bhov = (self.hovered_btn == "back_menu")
        pygame.draw.rect(surf, (76, 20, 26, 235) if bhov else (42, 14, 20, 220), back_r)
        pygame.draw.rect(surf, HUD_WHITE if bhov else HUD_RED, back_r, 2)
        bt = self.f_xs.render("タイトルへ [ESC]", True, HUD_WHITE)
        surf.blit(bt, (back_r.centerx - bt.get_width() // 2, back_r.y + 11))

        mr = self.archive.archive.get("mode_records", {})
        gx, gy, cw = 44, 104, 582

        if self.hub_page == 0:
            cards = [
                ("eoe_mp", "旧劇場版 EoE「弐号機 vs 9体の量産機」", "内部電源210秒死闘・倒した量産機を[F]でコア破壊・[B]裏コード獣化", f"最高記録：{mr.get('eoe_mp', {}).get('best_score', 0):,} [{mr.get('eoe_mp', {}).get('best_rank', '--')}]   |   クリアでEoE奥義CG解放", HUD_RED),
                ("wunder", "AAAヴンダー甲板 防空迎撃戦", "空中戦艦甲板防衛・[1/2]8号機/改2号機切替・[G]ミサト艦長主砲斉射", f"最高記録：{mr.get('wunder', {}).get('best_score', 0):,} [{mr.get('wunder', {}).get('best_rank', '--')}]   |   弱点ロック一斉掃射", HUD_CYAN),
                ("sahaquiel", "第8の使徒・サハクィエル超音速迎撃", "高速レーン移動・ソニックブーム疾走・三機連携キャッチQTE", f"最高記録: {mr.get('sahaquiel', {}).get('best_score', 0):,} [{mr.get('sahaquiel', {}).get('best_rank', '--')}]", HUD_AMBER_BRIGHT),
                ("boss_rush", "三機連携 AI共闘 ボッシュラッシュ", "初号・零号・弐号機が同時出撃・4連戦・三機合体必殺技", f"最高記録: {mr.get('boss_rush', {}).get('best_score', 0):,} [{mr.get('boss_rush', {}).get('best_rank', '--')}]", (255, 118, 86)),
                ("survival", "NERV本部 エンドレス防衛戦", "本部リアクター死守・量産機＆使徒ウェーブ・MAGI三択強化", f"最高記録: W{mr.get('survival', {}).get('best_wave', 0):02d} ({mr.get('survival', {}).get('best_score', 0):,})", HUD_GREEN),
                ("angel_mode", "使徒降臨：第3新東京市殲滅", "ラミエル／ゼルエルを自ら操作・高層ビル破壊・NERV防衛線突破", f"最大破壊: {mr.get('angel_mode', {}).get('best_score', 0):,} [{mr.get('angel_mode', {}).get('best_rank', '--')}]", (255, 102, 138)),
            ]
            ch, gap = 166, 20
        elif self.hub_page == 1:
            cards = [
                ("magi", "MAGI スーパーコンピュータ攻防戦（第11使徒）", "MELCHIOR-1 / BALTHASAR-2 / CASPER-3 切替・隔離壁・逆向進化コード注入", f"最高記録：{mr.get('magi', {}).get('best_score', 0):,} [{mr.get('magi', {}).get('best_rank', '--')}]   |   [H] クイック起動", HUD_GREEN),
                ("yashima", "ヤシマ作戦・陽電子狙撃トライアル", "3D零号機ESV盾護衛・光学スコープ迎撃・全国電力狙撃対決", f"最高記録: {mr.get('yashima', {}).get('best_score', 0):,} [{mr.get('yashima', {}).get('best_rank', '--')}]", (88, 210, 255)),
                ("rts", "NERV司令部 3D戦術防衛コマンド", "俯瞰指揮・装甲ビル隆起／陽電子砲台／N²空爆／三機自動迎撃", f"指揮記録: {mr.get('rts', {}).get('best_score', 0):,} [{mr.get('rts', {}).get('best_rank', '--')}]", HUD_CYAN),
                ("sandbox", "NERV カスタム模擬演習場 (SANDBOX)", "戦場マップ(1~7)・単体/二体同時使徒・無限電源＆シンクロ200%自由設定", "対応：A.T.引裂き[X]・四機専用第一人称視界[C]・隠し第19使徒", HUD_AMBER_BRIGHT),
            ]
            ch, gap = 152, 20
        elif self.hub_page == 2:
            v3_cnt = len(self.archive.get_village3_words())
            el_cnt = len(self.archive.get_extras().get("elevator_pairs_cleared", []))
            ul_skins = self.archive.get_unlocked_skins()
            cur_sk = MENU_SKIN_LABELS.get(self.archive.get_menu_skin(), "第3新東京市")
            cards = [
                ("village3", "第3村「アヤナミレイ（仮称）」外伝", "田植え・古本屋・名付け・SDAT試聴 ── 隠しCG《第3村の笑顔》解放", f"言葉と記憶の収集：{v3_cnt} / 8   {'[隠し真END CG解放済!]' if v3_cnt >= 8 else '[8語収集で隠しCG解放]'}", HUD_GREEN),
                ("elevator", "TV第22話・60秒静止エレベーター", "麗×香 / 美里×律子 / 薫×マリ / Q組 ── 気まずさ圧力＆停電ペンペン！", f"最高記録：{mr.get('elevator', {}).get('best_score', 0):,} [{mr.get('elevator', {}).get('best_rank', '--')}]   |   クリア組数：{el_cnt}/4", HUD_RED),
                ("instrumentality", "TV第25・26話 人類補完・意識流審判", "実戦データ連動の質問・線画カット・3D折りたたみ椅子・主界面スキン解放！", f"最高記録：{mr.get('instrumentality', {}).get('best_score', 0):,} [{mr.get('instrumentality', {}).get('best_rank', '--')}]   |   解放スキン：{len(ul_skins)}/4", HUD_CYAN),
                ("menu_skin_next", "主界面3D背景スキン切替（クリックで変更）", "第3新東京市 / 血海の終焉 / 第3村の青空 / ミサト宅LDK（ペンペン常駐）", f"現在適用：{cur_sk}   |   [T] キーでも即時切替可能", HUD_AMBER_BRIGHT),
            ]
            ch, gap = 236, 28
        else:
            pp_r = mr.get("penpen", {})
            tl_r = mr.get("tomori_live", {})
            ah_ul = self.archive.is_ahoge_unlocked()
            ah_on = self.archive.is_ahoge_enabled()
            ah_stat = ("現在：ON（全エヴァ＆使徒に呆毛・小領結表示中！）" if ah_on else "現在：OFF（クリックでON）") if ah_ul else "未解放（『高松灯ペンギンLIVE』精度50%以上クリアで解放）"
            cards = [
                ("rhythm", "瞬間、心、重ねて（62秒ユニゾン音ゲー）", "初号・弐号機シンクロ演舞・4レーン A/S/D/F・合体フィニッシュ", f"最高同期: {mr.get('rhythm', {}).get('best_score', 0):,} [{mr.get('rhythm', {}).get('best_rank', '--')}]", (210, 132, 255)),
                ("penpen", "PEN² ミサト宅・冷蔵庫大作戦（隠し彩蛋）", "ミサト＆アスカの視線を避けろ！遺物3種または[T]で高松灯ペンギン熱舞", f"最高記録: {pp_r.get('best_score', 0):,} [{pp_r.get('best_rank', '--')}]   |   [E] SDAT/TV/カレー/シンジ", (255, 168, 108)),
                ("tomori_live", "NERV × MyGO!!!!! LIVE《4曲・音ゲー》", "壱雫空 / 残酷な天使 / Fly Me / 決戦！NORMAL/HARD・[P]一時停止", f"最高記録: {tl_r.get('best_score', 0):,} [{tl_r.get('best_rank', '--')}]   |   クリアで呆毛モード解放！", HUD_CYAN),
                ("toggle_ahoge", "全員ペンギン呆毛モード（隠し3Dフィルタ）", "初号機・零号機・弐号機・8号機・使徒の頭頂に高松灯の呆毛＆赤リボン！", ah_stat, HUD_GREEN if ah_on else (148, 152, 168)),
            ]
            ch, gap = 236, 28

        for i, (bid, title, desc, rec, col) in enumerate(cards):
            ci, ri = i % 2, i // 2
            r = pygame.Rect(gx + ci * (cw + 28), gy + ri * (ch + gap), cw, ch)
            self.menu_buttons.append((bid, r, title))
            hov = (self.hovered_btn == bid)
            pygame.draw.rect(surf, (30, 26, 48, 242) if hov else (16, 14, 28, 224), r)
            pygame.draw.rect(surf, HUD_WHITE if hov else col, r, 3 if hov else 2)
            pygame.draw.rect(surf, col, (r.x, r.y, 7, r.h))
            surf.blit(self.f_btn.render(title, True, HUD_WHITE), (r.x + 22, r.y + 18))
            surf.blit(self.f_xs.render(desc, True, (214, 214, 228)), (r.x + 22, r.y + 60))
            surf.blit(self.f_xs.render(rec, True, col), (r.x + 22, r.y + ch - 42))

        if self.hub_page == 1:
            pr = pygame.Rect(44, 456, w - 88, 220)
            pygame.draw.rect(surf, (16, 13, 28, 228), pr)
            pygame.draw.rect(surf, HUD_AMBER, pr, 2)
            pygame.draw.rect(surf, HUD_AMBER, (pr.x, pr.y, 7, pr.h))
            surf.blit(self.f_btn.render("全7使徒 単体迎撃演習（全使徒固有AI・[C]各機専用第一人称・[X]A.T.フィールド直接引裂き）", True, HUD_AMBER_BRIGHT), (pr.x + 22, pr.y + 16))
            ep_row1 = (("ep1", "第壱話・サキエル SACHIEL"), ("ep2", "第弐話・ラミエル RAMIEL"), ("ep3", "第参話・侵食参号機"), ("ep4", "第四話・ゼルエル ZERUEL"))
            ep_row2 = (("ep5", "第五話・第12の使徒"), ("ep6", "第六話・第13号機（第四の衝撃）"), ("ep7", "最終話・マイナス宇宙（碇ゲンドウ）"))
            for j, (bid, lbl) in enumerate(ep_row1):
                br = pygame.Rect(pr.x + 22 + j * 288, pr.y + 66, 276, 56)
                self.menu_buttons.append((bid, br, lbl))
                bh = (self.hovered_btn == bid)
                pygame.draw.rect(surf, (74, 30, 18, 238) if bh else (28, 22, 40, 228), br)
                pygame.draw.rect(surf, HUD_WHITE if bh else HUD_AMBER_BRIGHT, br, 2)
                ls = self.f_sm.render(lbl, True, HUD_WHITE)
                surf.blit(ls, (br.centerx - ls.get_width() // 2, br.y + 17))
            for j, (bid, lbl) in enumerate(ep_row2):
                br = pygame.Rect(pr.x + 22 + j * 384, pr.y + 138, 372, 58)
                self.menu_buttons.append((bid, br, lbl))
                bh = (self.hovered_btn == bid)
                pygame.draw.rect(surf, (104, 20, 34, 238) if bh else (38, 14, 30, 228), br)
                pygame.draw.rect(surf, HUD_WHITE if bh else HUD_RED, br, 2)
                ls = self.f_sm.render(lbl, True, HUD_WHITE)
                surf.blit(ls, (br.centerx - ls.get_width() // 2, br.y + 18))

    def _draw_pause_hint(self) -> None:
        t = self.f_sub.render("カーソル解放中 ── 画面クリックで作戦再開  |  もう一度 ESC でタイトルへ", True, HUD_AMBER_BRIGHT)
        bw = t.get_width() + 48
        bx = WINDOW_WIDTH // 2 - bw // 2
        by = WINDOW_HEIGHT // 2 - 30
        pygame.draw.rect(self.ui_surface, (10, 8, 16, 220), (bx, by, bw, 58))
        pygame.draw.rect(self.ui_surface, HUD_AMBER, (bx, by, bw, 58), 2)
        self.ui_surface.blit(t, (bx + 24, by + 14))

    def _render_retry_overlay(self) -> None:
        surf = self.ui_surface
        surf.fill((12, 4, 8, 185))
        t1 = self.f_title.render("作 戦 失 敗", True, HUD_RED)
        reason = self.combat.defeat_reason if self.combat else "初号機、沈黙。活動停止"
        t2 = self.f_sub.render(reason, True, HUD_WHITE)
        t3 = self.f_btn.render("[R] / [SPACE] / クリックで再出撃   |   [ESC] でタイトルへ", True, HUD_AMBER_BRIGHT)
        cx = WINDOW_WIDTH // 2
        surf.blit(t1, (cx - t1.get_width() // 2, 230))
        surf.blit(t2, (cx - t2.get_width() // 2, 324))
        surf.blit(t3, (cx - t3.get_width() // 2, 420))

    def _render_credits_overlay(self) -> None:
        surf = self.ui_surface
        surf.fill((8, 6, 14, 210))
        _, ending_title, _ = resolve_ending(self.buffs)
        cx = WINDOW_WIDTH // 2

        t1 = self.f_title.render("全 話 完 結", True, HUD_AMBER_BRIGHT)
        t2 = self.f_btn.render(ending_title, True, HUD_CYAN)
        surf.blit(t1, (cx - t1.get_width() // 2, 128))
        surf.blit(t2, (cx - t2.get_width() // 2, 218))

        card = pygame.Rect(cx - 340, 286, 680, 240)
        pygame.draw.rect(surf, (16, 12, 26, 230), card)
        pygame.draw.rect(surf, HUD_AMBER, card, 2)

        stats = [
            f"最終シンクロ率：{self.buffs.base_sync:.1f}%   |   暴走記録：{'400%覚醒発動' if self.buffs.berserk_triggered_ever else '完全制御'}",
            f"レイ:{self.buffs.rei_bond}  |  アスカ:{self.buffs.asuka_bond}  |  ミサト:{self.buffs.misato_bond}  |  カヲル:{self.buffs.kaworu_bond}  |  マリ:{self.buffs.mari_bond}",
            "おめでとう！ ── さようなら、全てのエヴァンゲリオン。",
            "※ 物語分岐チャートから各幕間を再選択し、全8エンディング＆全31枚CGを収集できます。",
        ]
        for i, st in enumerate(stats):
            s_surf = self.f_sm.render(st, True, HUD_WHITE if i < 3 else HUD_GREEN)
            surf.blit(s_surf, (card.x + 36, card.y + 34 + i * 48))

        hint = self.f_sub.render("画面クリック または [SPACE] でタイトルへ戻る", True, HUD_AMBER_BRIGHT)
        surf.blit(hint, (cx - hint.get_width() // 2, 578))
