"""Instant live language switcher (Canonical Japanese 'ja' <-> Simplified Chinese 'zh') with O(1) LRU cache."""

from __future__ import annotations

from functools import lru_cache
import re

from src.i18n_data import EXACT_JA_TO_ZH, TEMPLATE_JA_TO_ZH

_CURRENT_LANG: str = "ja"  # Default: canonical Evangelion Japanese ('ja'); toggleable live to 'zh' via [L]!


def _compile_templates() -> list[tuple[re.Pattern[str], str]]:
    compiled: list[tuple[re.Pattern[str], str]] = []
    for ja_t, zh_t in TEMPLATE_JA_TO_ZH:
        parts = ja_t.split("{}")
        if len(parts) < 2:
            continue
        pat_str = "^" + "(.+?)".join(re.escape(p) for p in parts) + "$"
        compiled.append((re.compile(pat_str, re.DOTALL), zh_t))
    return compiled


_COMPILED_TEMPLATES: list[tuple[re.Pattern[str], str]] = _compile_templates()

# Safe phrase fallback table for any dynamically composed fragments
_FALLBACK_TERMS: list[tuple[str, str]] = [
    ("エヴァンゲリオン初号機・テストタイプ", "初号机 · 试验型"),
    ("エヴァンゲリオン零号機（改）", "零号机（改）"),
    ("エヴァンゲリオン弐号機・先行量産型", "二号机 · 先行量产型"),
    ("エヴァンゲリオン8号機β・WILLE仕様", "八号机β · WILLE 规格"),
    ("エヴァンゲリオン初号機", "福音战士初号机"),
    ("エヴァンゲリオン零号機", "福音战士零号机"),
    ("エヴァンゲリオン弐号機", "福音战士二号机"),
    ("エヴァンゲリオン2号機", "福音战士二号机"),
    ("エヴァンゲリオン8号機β", "福音战士八号机β"),
    ("エヴァンゲリオン8号機", "福音战士八号机"),
    ("エヴァンゲリオン第13号機", "福音战士第13号机"),
    ("エヴァンゲリオン", "福音战士"),
    ("・テストタイプ", " · 试验型"),
    ("・先行量産型", " · 先行量产型"),
    ("・WILLE仕様", " · WILLE 规格"),
    ("第4の使徒", "第4使徒"),
    ("第6の使徒", "第6使徒"),
    ("第8の使徒", "第8使徒"),
    ("第9の使徒", "第9使徒"),
    ("第10の使徒", "第10使徒"),
    ("第12の使徒", "第12使徒"),
    ("第13の使徒", "第13使徒"),
    ("A.T.フィールド", "A.T.力场"),
    ("アンビリカルケーブル", "脐带电缆"),
    ("プログレッシブナイフ", "高震动粒子刀"),
    ("プログナイフ", "粒子刀"),
    ("ロンギヌスの槍", "朗基努斯之枪"),
    ("カシウスの槍", "卡西乌斯之枪"),
    ("陽電子スナイパー", "阳电子狙击"),
    ("陽電子砲", "阳电子炮"),
    ("シンクロ率", "同步率"),
    ("第3新東京市", "第3新东京市"),
    ("ジオフロント", "GeoFront"),
    ("AAAヴンダー", "AAA 温达"),
    ("ヴンダー", "温达"),
    ("フォースインパクト", "第四次冲击"),
    ("マイナス宇宙", "负宇宙"),
    ("第3村", "第3村"),
    ("アヤナミレイ（仮称）", "绫波丽（暂称）"),
    ("綾波レイ", "绫波丽"),
    ("式波・アスカ・ラングレー", "式波·明日香·兰格雷"),
    ("式波・アスカ", "明日香"),
    ("アスカ", "明日香"),
    ("葛城ミサト", "葛城美里"),
    ("ミサト", "美里"),
    ("赤木リツコ", "赤木律子"),
    ("リツコ", "律子"),
    ("渚カヲル", "渚薰"),
    ("カヲル", "渚薰"),
    ("真希波・マリ・イラストリアス", "真希波·玛丽"),
    ("真希波・マリ", "真希波"),
    ("マリ", "真希波"),
    ("碇シンジ", "碇真嗣"),
    ("シンジ", "真嗣"),
    ("碇ゲンドウ", "碇源堂"),
    ("ゲンドウ", "碇源堂"),
    ("初号機", "初号机"),
    ("零号機", "零号机"),
    ("弐号機", "二号机"),
    ("2号機", "二号机"),
    ("参号機", "三号机"),
    ("3号機", "三号机"),
    ("8号機", "八号机"),
    ("第13号機", "第13号机"),
    ("13号機", "13号机"),
    ("量産機", "量产机"),
    ("サキエル", "水天使"),
    ("ラミエル", "雷天使"),
    ("バルディエル", "霰天使"),
    ("ゼルエル", "力天使"),
    ("イスラフェル", "音乐天使"),
    ("サハクィエル", "空天使"),
    ("エンディング", "结局"),
    ("クリック", "点击"),
    ("スペース", "空格"),
    ("チャージ", "蓄力"),
    ("シールド", "护盾"),
    ("モード", "模式"),
    ("アーカイブ", "图鉴"),
    ("ギャラリー", "画廊"),
    ("システム", "系统"),
    ("メニュー", "菜单"),
    ("タイトル", "标题"),
    ("ゲーム", "游戏"),
    ("リトライ", "重试"),
    ("クリア", "通关"),
    ("ボーナス", "加成"),
    ("ダメージ", "伤害"),
    ("スコア", "分数"),
    ("ランク", "评级"),
    ("コンボ", "连击"),
    ("タイマー", "计时"),
    ("バッテリー", "电源"),
    ("残弾", "弹药"),
    ("準備完了", "准备就绪"),
    ("切替", "切换"),
    ("戻る", "返回"),
    ("終了", "退出"),
    ("決定", "确认"),
    ("開始", "开始"),
    ("撃破", "击破"),
    ("殲滅", "歼灭"),
    ("覚醒", "觉醒"),
    ("獣化", "兽化"),
    ("装甲", "装甲"),
    ("機動", "机动"),
    ("回避", "闪避"),
    ("弾き", "弹反"),
    ("跳躍", "跳跃"),
    ("移動", "移动"),
    ("射撃", "射击"),
    ("斬撃", "斩击"),
    ("装填", "装填"),
    ("曲送り", "切歌"),
    ("曲切替", "切歌"),
    ("全画面", "全屏"),
    ("消音", "静音"),
    ("設定", "设置"),
    ("未解放", "未解锁"),
    ("解放済", "已解锁"),
    ("達成済", "已达成"),
    ("残り", "剩余"),
    ("出力", "出力"),
    ("防衛", "防卫"),
    ("作戦", "作战"),
    ("格納庫", "机库"),
    ("記録", "记录"),
    ("最高", "最高"),
    ("難易度", "难度"),
    ("絆", "羁绊"),
    ("言葉", "词汇"),
    ("記憶", "记忆"),
    ("視点", "视角"),
    ("第壱話", "第一话"),
    ("第弐話", "第二话"),
    ("第参話", "第三话"),
    ("第四話", "第四话"),
    ("第五話", "第五话"),
    ("第六話", "第六话"),
    ("最終話", "最终话"),
    ("話", "话"),
]


def get_lang() -> str:
    return _CURRENT_LANG


def set_lang(lang: str) -> str:
    global _CURRENT_LANG
    _CURRENT_LANG = "zh" if str(lang).lower().startswith("zh") else "ja"
    return _CURRENT_LANG


def toggle_lang() -> str:
    return set_lang("zh" if _CURRENT_LANG == "ja" else "ja")


@lru_cache(maxsize=8192)
def _translate_to_zh(text: str) -> str:
    if not text:
        return text
    # Fast ASCII short-circuit
    if text.isascii():
        return text
    # 1. Exact O(1) match
    hit = EXACT_JA_TO_ZH.get(text)
    if hit is not None:
        return hit
    # Strip outer whitespace match (preserving outer spacing)
    stripped = text.strip()
    if stripped != text:
        hit_s = EXACT_JA_TO_ZH.get(stripped)
        if hit_s is not None:
            l_pad = text[: len(text) - len(text.lstrip())]
            r_pad = text[len(text.rstrip()) :]
            return f"{l_pad}{hit_s}{r_pad}"
    # 2. Parameterized template match (with recursive capture translation!)
    for pat, zh_tmpl in _COMPILED_TEMPLATES:
        m = pat.match(text)
        if m:
            groups = [_translate_to_zh(g) if g and not g.isascii() else g for g in m.groups()]
            try:
                return zh_tmpl.format(*groups)
            except Exception:
                pass
    # 3. Term-by-term fallback for any dynamically stitched string
    out = text
    for ja_k, zh_v in _FALLBACK_TERMS:
        if ja_k in out:
            out = out.replace(ja_k, zh_v)
    return out


def tr(text: str) -> str:
    """Return text in the active display language ('ja' canonical Japanese or 'zh' Simplified Chinese)."""
    if _CURRENT_LANG != "zh" or not text:
        return text
    return _translate_to_zh(text)
