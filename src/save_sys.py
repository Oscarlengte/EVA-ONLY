"""Persistent campaign auto-save + permanent NERV Archive / Gallery database (JSON)."""

from __future__ import annotations

from dataclasses import asdict
from datetime import datetime
import json
from pathlib import Path
from typing import Any

from src.config import get_app_root

ROOT = get_app_root()
SAVE_DIR = ROOT / "saves"
CAMPAIGN_SAVE_PATH = SAVE_DIR / "campaign_save.json"
ARCHIVE_PATH = SAVE_DIR / "nerv_archive.json"


ENDING_CATALOG = [
    ("ENDING_NEON_GENESIS", "真エンディング《エヴァのない世界・NEON GENESIS》", "マイナス宇宙で輪廻を断ち切り、総絆13以上で最終話をクリア", "cg_finisher_neon_genesis", "mari"),
    ("ENDING_KAWORU", "渚カヲルルート《ピアノの連弾・再会の約束》", "Q編・フォースインパクトでカヲルの絆を最高(>=4)にしてクリア", "cg_finisher_neon_genesis", "kaworu"),
    ("ENDING_MARI", "真希波・マリルート《駅の向こうへ・迎えに来たよ》", "松代・ヴンダー・終章でマリの絆を最高(>=4)にしてクリア", "cg_finisher_neon_genesis", "mari"),
    ("ENDING_REI", "綾波レイルート《笑えばいいと思うよ》", "綾波レイの絆を最高(>=4)にして最終話をクリア", "bg_classroom_sunset", "rei"),
    ("ENDING_ASUKA", "アスカ・ラングレールート《二人並んだ夕暮れ》", "アスカの絆を最高(>=4)にして最終話をクリア", "bg_tokyo3_dusk", "asuka"),
    ("ENDING_MISATO", "葛城ミサトルート《帰還と祝杯の夜》", "葛城ミサトの絆を最高(>=4)にして最終話をクリア", "bg_wunder_bridge", "misato"),
    ("ENDING_AWAKENING", "隠し暴走ルート《覚醒・境界の向こう側》", "初号機400%擬神化覚醒を発動し、均衡絆で最終話をクリア", "bg_fourth_impact", "misato"),
    ("ENDING_MIRACLE", "全員共鳴ルート《さようなら、全てのエヴァンゲリオン》", "四機全てのエヴァと均衡な絆で全7話をクリア", "cg_finisher_neon_genesis", "rei"),
]


def _default_archive() -> dict[str, Any]:
    return {
        "unlocked_endings": {},     # ending_id -> {"title": ..., "unlocked_at": ..., "difficulty": ...}
        "angels_defeated": {
            "1": {"name": "第4の使徒・サキエル (SACHIEL)", "kills": 0, "best_time": None, "highest_diff": ""},
            "2": {"name": "第6の使徒・ラミエル (RAMIEL)", "kills": 0, "best_time": None, "highest_diff": ""},
            "3": {"name": "第9の使徒・バルディエル（侵食参号機）", "kills": 0, "best_time": None, "highest_diff": ""},
            "4": {"name": "第10の使徒・ゼルエル (ZERUEL)", "kills": 0, "best_time": None, "highest_diff": ""},
            "5": {"name": "第12の使徒 (12TH ANGEL)", "kills": 0, "best_time": None, "highest_diff": ""},
            "6": {"name": "第13の使徒・エヴァンゲリオン第13号機", "kills": 0, "best_time": None, "highest_diff": ""},
            "7": {"name": "エヴァンゲリオン・イマジナリー（碇ゲンドウ）", "kills": 0, "best_time": None, "highest_diff": ""},
            "19": {"name": "第19の使徒・巨大高松灯ペンギン (TOMORI-EL)", "kills": 0, "best_time": None, "highest_diff": ""},
        },
        "unlocked_cgs": ["bg_eva_cage"],
        "stats": {
            "perfect_guards": 0,
            "positron_hits": 0,
            "longinus_throws": 0,
            "unit_switches": 0,
            "berserk_activations": 0,
            "total_victories": 0,
        },
        "mode_records": {
            "survival": {"best_wave": 0, "best_score": 0, "best_rank": "--"},
            "yashima": {"best_score": 0, "best_rank": "--"},
            "rhythm": {"best_score": 0, "best_rank": "--"},
            "sahaquiel": {"best_score": 0, "best_rank": "--"},
            "boss_rush": {"best_score": 0, "best_rank": "--"},
            "angel_mode": {"best_score": 0, "best_rank": "--"},
            "rts": {"best_score": 0, "best_rank": "--"},
            "eoe_mp": {"best_score": 0, "best_rank": "--"},
            "wunder": {"best_score": 0, "best_rank": "--"},
            "penpen": {"best_score": 0, "best_rank": "--"},
            "magi": {"best_score": 0, "best_rank": "--"},
            "elevator": {"best_score": 0, "best_rank": "--"},
            "instrumentality": {"best_score": 0, "best_rank": "--"},
            "tomori_live": {"best_score": 0, "best_rank": "--"},
        },
        "hangar": {
            "modules": [],
            "paint": "classic",
        },
        "extras": {
            "menu_skin": "tokyo3",
            "unlocked_skins": ["tokyo3"],
            "ahoge_unlocked": False,
            "ahoge_enabled": False,
            "instrumentality_choice": "",
            "elevator_pairs_cleared": [],
        },
        "village3_words": [],
        "mascot": "rei_q",
        "settings": {
            "bgm_vol": 0.72,
            "sfx_vol": 0.85,
            "voice_vol": 0.90,
            "mouse_sens": 1.0,
            "bloom": True,
            "shadows": True,
            "hitstop": True,
            "language": "ja",
        },
    }


class SaveArchiveManager:
    """Manages campaign auto-saves and permanent NERV Archive / Gallery records."""

    def __init__(self) -> None:
        SAVE_DIR.mkdir(parents=True, exist_ok=True)
        self.archive: dict[str, Any] = self._load_json(ARCHIVE_PATH, _default_archive())
        # Ensure all default keys exist on upgrades
        defaults = _default_archive()
        for k, v in defaults.items():
            if k not in self.archive:
                self.archive[k] = v
        for sk, sv in defaults["stats"].items():
            self.archive["stats"].setdefault(sk, sv)
        for ak, av in defaults["angels_defeated"].items():
            rec = self.archive["angels_defeated"].setdefault(ak, av)
            rec["name"] = av["name"]
        for mk, mv in defaults["mode_records"].items():
            self.archive["mode_records"].setdefault(mk, mv)
        self.archive.setdefault("hangar", {"modules": [], "paint": "classic"})
        self.archive["hangar"].setdefault("modules", [])
        self.archive["hangar"].setdefault("paint", "classic")
        ex_def = defaults["extras"]
        ex_cur = self.archive.setdefault("extras", dict(ex_def))
        for k, v in ex_def.items():
            ex_cur.setdefault(k, list(v) if isinstance(v, list) else v)
        self.archive.setdefault("village3_words", [])
        self.archive.setdefault("mascot", "rei_q")
        st_def = defaults["settings"]
        st_cur = self.archive.setdefault("settings", dict(st_def))
        for k, v in st_def.items():
            st_cur.setdefault(k, v)

    def _load_json(self, path: Path, fallback: dict[str, Any]) -> dict[str, Any]:
        if not path.exists():
            return fallback
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return fallback

    def _write_json(self, path: Path, payload: dict[str, Any]) -> None:
        SAVE_DIR.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    # --- Campaign Save / Load ---

    def save_campaign(self, stage: str, episode_num: int, difficulty: str, active_unit: str, buffs) -> None:
        """Persist current story checkpoint (`stage`: galgame:<key> or combat:<ep>)."""
        payload = {
            "stage": stage,
            "episode_num": episode_num,
            "difficulty": difficulty,
            "active_unit": active_unit,
            "saved_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "buffs": asdict(buffs),
        }
        self._write_json(CAMPAIGN_SAVE_PATH, payload)

    def load_campaign(self) -> dict[str, Any] | None:
        if not CAMPAIGN_SAVE_PATH.exists():
            return None
        try:
            return json.loads(CAMPAIGN_SAVE_PATH.read_text(encoding="utf-8"))
        except Exception:
            return None

    def clear_campaign(self) -> None:
        if CAMPAIGN_SAVE_PATH.exists():
            try:
                CAMPAIGN_SAVE_PATH.unlink()
            except Exception:
                pass

    def get_save_summary(self) -> str | None:
        data = self.load_campaign()
        if not data:
            return None
        stage_names = {
            "galgame:prologue": "序章・第7ケージ発進前夜",
            "combat:1": "第壱話・使徒、襲来（サキエル）",
            "galgame:intermission_1": "幕間Ⅰ・夕暮れの教室とヤシマ作戦前夜",
            "combat:2": "第弐話・決戦、第3新東京市（ラミエル）",
            "galgame:intermission_2_bardiel": "幕間Ⅱ・スイカ畑と参号機起動実験",
            "combat:3": "第参話・命の選択を（バルディエル）",
            "galgame:intermission_3_zeruel": "幕間Ⅲ・ジオフロント緊急防衛",
            "combat:4": "第四話・男の戰い（ゼルエル）",
            "galgame:intermission_4_q_wunder": "幕間Ⅳ・14年後のヴンダーと渚カヲル",
            "combat:5": "第五話・セントラルドグマ（第12の使徒）",
            "galgame:intermission_5_fourth_impact": "幕間Ⅴ・ガフの扉と第3村",
            "combat:6": "第六話・フォースインパクト（第13号機）",
            "galgame:intermission_6_anti_universe": "終幕前夜・マイナス宇宙、父との対話",
            "combat:7": "最終話・マイナス宇宙決戦（碇ゲンドウ）",
            "galgame:ending": "終章・NEON GENESIS",
        }
        st = stage_names.get(data.get("stage", ""), data.get("stage", ""))
        diff = str(data.get("difficulty", "hard")).upper()
        return f"{st} [{diff}] ({data.get('saved_at', '')})"

    # --- Permanent Archive Updates ---

    def unlock_cg(self, bg_name: str) -> None:
        if bg_name and bg_name not in self.archive["unlocked_cgs"]:
            self.archive["unlocked_cgs"].append(bg_name)
            self.save_archive()

    def record_stat(self, key: str, delta: int = 1) -> None:
        self.archive["stats"][key] = int(self.archive["stats"].get(key, 0)) + delta
        self.save_archive()

    def record_angel_victory(self, episode_num: int, clear_seconds: float, difficulty: str) -> None:
        k = str(episode_num)
        rec = self.archive["angels_defeated"].get(k)
        if not rec:
            return
        rec["kills"] = int(rec.get("kills", 0)) + 1
        bt = rec.get("best_time")
        if bt is None or clear_seconds < bt:
            rec["best_time"] = round(float(clear_seconds), 1)
        rank = {"": 0, "normal": 1, "hard": 2, "nightmare": 3}
        if rank.get(difficulty, 0) >= rank.get(rec.get("highest_diff", ""), 0):
            rec["highest_diff"] = difficulty
        self.archive["stats"]["total_victories"] = int(self.archive["stats"].get("total_victories", 0)) + 1
        self.save_archive()

    def unlock_ending(self, ending_id: str, title: str, difficulty: str) -> None:
        self.archive["unlocked_endings"][ending_id] = {
            "title": title,
            "difficulty": difficulty,
            "unlocked_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        }
        self.save_archive()

    def record_mode_score(self, mode: str, score: int, rank: str, wave: int = 0) -> None:
        rec = self.archive.setdefault("mode_records", {}).setdefault(mode, {"best_score": 0, "best_rank": "--"})
        if score >= int(rec.get("best_score", 0)):
            rec["best_score"] = int(score)
            rec["best_rank"] = rank
        if wave > int(rec.get("best_wave", 0)):
            rec["best_wave"] = int(wave)
        self.save_archive()

    def get_hangar_modules(self) -> list[str]:
        return list(self.archive.get("hangar", {}).get("modules", []))

    def unlock_hangar_module(self, mod_id: str) -> None:
        mods = self.archive.setdefault("hangar", {}).setdefault("modules", [])
        if mod_id not in mods:
            mods.append(mod_id)
            self.save_archive()

    def get_hangar_paint(self) -> str:
        return str(self.archive.get("hangar", {}).get("paint", "classic"))

    def set_hangar_paint(self, paint_id: str) -> None:
        self.archive.setdefault("hangar", {})["paint"] = paint_id
        self.save_archive()

    def get_village3_words(self) -> list[str]:
        return list(self.archive.get("village3_words", []))

    def unlock_village3_word(self, word_id: str) -> bool:
        words = self.archive.setdefault("village3_words", [])
        if word_id and word_id not in words:
            words.append(word_id)
            self.save_archive()
            return True
        return False

    def get_mascot(self) -> str:
        return str(self.archive.get("mascot", "rei_q"))

    def set_mascot(self, mascot_id: str) -> None:
        self.archive["mascot"] = mascot_id
        self.save_archive()

    def get_settings(self) -> dict[str, Any]:
        return dict(self.archive.get("settings", {}))

    def update_settings(self, **kwargs: Any) -> None:
        st = self.archive.setdefault("settings", {})
        st.update(kwargs)
        self.save_archive()

    # --- V5 Extras: 3D Main Menu Skins, Ahoge Filter, Elevator & Instrumentality ---

    def get_extras(self) -> dict[str, Any]:
        return dict(self.archive.setdefault("extras", {}))

    def get_menu_skin(self) -> str:
        sk = str(self.archive.setdefault("extras", {}).get("menu_skin", "tokyo3"))
        unlocked = self.get_unlocked_skins()
        return sk if sk in unlocked else "tokyo3"

    def get_unlocked_skins(self) -> list[str]:
        ul = list(self.archive.setdefault("extras", {}).get("unlocked_skins", ["tokyo3"]))
        if "tokyo3" not in ul:
            ul.insert(0, "tokyo3")
        return ul

    def set_menu_skin(self, skin_id: str) -> None:
        ex = self.archive.setdefault("extras", {})
        if skin_id in self.get_unlocked_skins():
            ex["menu_skin"] = skin_id
            self.save_archive()

    def unlock_menu_skins(self, skin_ids: list[str], activate: str | None = None) -> None:
        ex = self.archive.setdefault("extras", {})
        ul = list(ex.get("unlocked_skins", ["tokyo3"]))
        for sid in skin_ids:
            if sid not in ul:
                ul.append(sid)
        ex["unlocked_skins"] = ul
        if activate and activate in ul:
            ex["menu_skin"] = activate
        self.save_archive()

    def is_ahoge_unlocked(self) -> bool:
        return bool(self.archive.setdefault("extras", {}).get("ahoge_unlocked", False))

    def is_ahoge_enabled(self) -> bool:
        ex = self.archive.setdefault("extras", {})
        return bool(ex.get("ahoge_unlocked", False) and ex.get("ahoge_enabled", False))

    def unlock_ahoge(self, auto_enable: bool = True) -> None:
        ex = self.archive.setdefault("extras", {})
        ex["ahoge_unlocked"] = True
        if auto_enable:
            ex["ahoge_enabled"] = True
        self.save_archive()

    def set_ahoge_enabled(self, enabled: bool) -> None:
        ex = self.archive.setdefault("extras", {})
        if ex.get("ahoge_unlocked", False):
            ex["ahoge_enabled"] = bool(enabled)
            self.save_archive()

    def set_instrumentality_choice(self, choice: str) -> None:
        self.archive.setdefault("extras", {})["instrumentality_choice"] = choice
        self.save_archive()

    def record_elevator_pair(self, pair_id: str) -> None:
        ex = self.archive.setdefault("extras", {})
        pairs = list(ex.get("elevator_pairs_cleared", []))
        if pair_id and pair_id not in pairs:
            pairs.append(pair_id)
            ex["elevator_pairs_cleared"] = pairs
            self.save_archive()

    def save_archive(self) -> None:
        self._write_json(ARCHIVE_PATH, self.archive)
