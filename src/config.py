"""Global constants, EVA color palettes, and tuning parameters for EVA-01: Tokyo-3."""

from pathlib import Path
import sys


def get_app_root() -> Path:
    """Return project root in dev mode, or executable directory when frozen as standalone portable .exe."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


WINDOW_WIDTH = 1280
WINDOW_HEIGHT = 720
FPS = 60
TITLE = "EVA ONLY"

# EVA-01 Color Palette (RGB 0..1 for OpenGL)
EVA_PURPLE = (0.37, 0.16, 0.62)
EVA_PURPLE_DARK = (0.20, 0.08, 0.36)
EVA_GREEN = (0.24, 0.96, 0.36)
EVA_ORANGE = (1.00, 0.45, 0.08)
EVA_BLACK = (0.10, 0.10, 0.14)
EVA_STEEL = (0.28, 0.30, 0.36)
EVA_EYE_GLOW = (0.98, 0.96, 0.55)
EVA_BERSERK_RED = (1.00, 0.14, 0.18)

# Tokyo-3 Sunset / Atmospheric Colors (RGB 0..1)
SKY_ZENITH = (0.14, 0.09, 0.24)
SKY_MID = (0.52, 0.18, 0.28)
SKY_HORIZON = (0.98, 0.46, 0.18)
FOG_COLOR = (0.58, 0.25, 0.26, 1.0)
SUN_DIR = (0.55, 0.48, -0.68)  # warm late-afternoon directional light

# NERV HUD Palette (RGBA 0..255 for Pygame)
HUD_AMBER = (255, 136, 20)
HUD_AMBER_BRIGHT = (255, 196, 70)
HUD_RED = (255, 42, 42)
HUD_RED_DARK = (140, 14, 18)
HUD_GREEN = (56, 255, 128)
HUD_CYAN = (72, 224, 255)
HUD_WHITE = (242, 240, 234)
HUD_DARK = (12, 10, 16)
HUD_PANEL_BG = (14, 10, 18, 195)
HUD_BLACK = (0, 0, 0)

# Gameplay Constants
ARENA_RADIUS = 115.0
BASE_BATTERY_SECONDS = 90.0  # Dramatic scaled 90s internal battery when umbilical severed
UMBILICAL_PYLON_POS = (15.0, 0.0, 48.0)
UMBILICAL_MAX_RANGE = 46.0   # Within range and unsevered -> external power (no drain)

PLAYER_MAX_HP = 100.0
PLAYER_WALK_SPEED = 36.0
PLAYER_DASH_SPEED = 78.0
PLAYER_JUMP_VELOCITY = 32.0
GRAVITY = 68.0

RIFLE_COOLDOWN = 0.16
RIFLE_DAMAGE = 9.0
RIFLE_AMMO_MAX = 36
RIFLE_RELOAD_TIME = 1.6

KNIFE_COOLDOWN = 0.48
KNIFE_RANGE = 16.5
KNIFE_DAMAGE = 32.0
KNIFE_AT_SHRED = 42.0  # Progressive Knife shreds Angel A.T. Field!

AT_FIELD_DRAIN_PER_SEC = 32.0
AT_FIELD_REGEN_PER_SEC = 16.0
AT_FIELD_NEUTRALIZE_RANGE = 25.0
AT_FIELD_NEUTRALIZE_DPS = 44.0

# Selectable Difficulty Tiers (Default: "normal" for smooth thrilling EVA action; Easy/Hard/Nightmare available!)
DIFFICULTY_ORDER = ["easy", "normal", "hard", "nightmare"]
DIFFICULTY_PROFILES = {
    "easy": {
        "label_cn": "物語重視・EASY",
        "tag": "EASY",
        "hp_mult": 0.65,
        "at_mult": 0.60,
        "at_regen_mult": 0.55,
        "dmg_mult": 0.45,
        "speed_mult": 0.80,
        "pace": 1.42,
        "battery_sec": 120.0,
        "phase2_at_refill": 0.20,
        "chain_beams": 1,
        "berserk_dur": 18.0,
    },
    "normal": {
        "label_cn": "標準迎撃・NORMAL",
        "tag": "NORMAL",
        "hp_mult": 0.90,
        "at_mult": 0.85,
        "at_regen_mult": 0.80,
        "dmg_mult": 0.72,
        "speed_mult": 0.95,
        "pace": 1.18,
        "battery_sec": 95.0,
        "phase2_at_refill": 0.32,
        "chain_beams": 1,
        "berserk_dur": 16.0,
    },
    "hard": {
        "label_cn": "激戦配備・HARD",
        "tag": "HARD",
        "hp_mult": 1.35,
        "at_mult": 1.25,
        "at_regen_mult": 1.20,
        "dmg_mult": 1.08,
        "speed_mult": 1.12,
        "pace": 0.90,
        "battery_sec": 75.0,
        "phase2_at_refill": 0.50,
        "chain_beams": 2,
        "berserk_dur": 14.0,
    },
    "nightmare": {
        "label_cn": "サードインパクト・NIGHTMARE",
        "tag": "NIGHTMARE",
        "hp_mult": 1.85,
        "at_mult": 1.70,
        "at_regen_mult": 1.65,
        "dmg_mult": 1.45,
        "speed_mult": 1.30,
        "pace": 0.72,
        "battery_sec": 55.0,
        "phase2_at_refill": 0.70,
        "chain_beams": 3,
        "berserk_dur": 12.0,
    },
}

# Playable Evangelion Units (Live Switchable in Combat via 1 / 2 / 3 / 4!)
EVA_UNITS = {
    "eva01": {
        "code": "EVA-01",
        "name_cn": "エヴァンゲリオン初号機・テストタイプ",
        "pilot": "碇シンジ",
        "trait": "万能均衡・シンクロ率400%擬神化覚醒",
        "hud_color": (186, 128, 255),
        "at_color": (1.0, 0.56, 0.10),
        "speed_mult": 1.00,
        "dash_cd_mult": 1.00,
        "knife_mult": 1.05,
        "rifle_mult": 1.05,
        "at_cap_mult": 1.00,
        "at_neutralize_mult": 1.05,
        "positron_speed": 1.00,
        "dmg_taken_mult": 1.00,
        "tex_file": "T_EVA_v2_DIFF.png",
    },
    "eva00": {
        "code": "EVA-00",
        "name_cn": "エヴァンゲリオン零号機（改）",
        "pilot": "綾波レイ",
        "trait": "絶対防御・A.T.フィールド強化・陽電子高速充填",
        "hud_color": (92, 210, 255),
        "at_color": (0.34, 0.78, 1.00),
        "speed_mult": 0.94,
        "dash_cd_mult": 1.05,
        "knife_mult": 0.90,
        "rifle_mult": 1.00,
        "at_cap_mult": 1.48,
        "at_neutralize_mult": 1.45,
        "positron_speed": 1.42,
        "dmg_taken_mult": 0.78,
        "tex_file": "T_EVA00_DIFF.png",
    },
    "eva02": {
        "code": "EVA-02",
        "name_cn": "エヴァンゲリオン弐号機・先行量産型",
        "pilot": "アスカ",
        "trait": "高速機動・プログナイフ強化+45%・獣化",
        "hud_color": (255, 86, 78),
        "at_color": (1.00, 0.34, 0.16),
        "speed_mult": 1.24,
        "dash_cd_mult": 0.65,
        "knife_mult": 1.45,
        "rifle_mult": 1.12,
        "at_cap_mult": 0.92,
        "at_neutralize_mult": 1.10,
        "positron_speed": 0.95,
        "dmg_taken_mult": 1.05,
        "tex_file": "T_EVA02_DIFF.png",
    },
    "eva08": {
        "code": "EVA-08",
        "name_cn": "エヴァンゲリオン8号機β・WILLE仕様",
        "pilot": "真希波・マリ",
        "trait": "高速連射・長距離狙撃・高機動",
        "hud_color": (255, 134, 198),
        "at_color": (1.00, 0.42, 0.78),
        "speed_mult": 1.16,
        "dash_cd_mult": 0.72,
        "knife_mult": 1.08,
        "rifle_mult": 1.38,
        "at_cap_mult": 1.12,
        "at_neutralize_mult": 1.15,
        "positron_speed": 1.32,
        "dmg_taken_mult": 0.94,
        "tex_file": "T_EVA08_DIFF.png",
    },
}

LONGINUS_COOLDOWN = 16.0
LONGINUS_SYNC_REQ = 75.0
POSITRON_CHARGE_TIME = 1.95
POSITRON_COOLDOWN = 4.5
