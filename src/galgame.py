"""EVA Galgame / Visual Novel engine: 7-Chapter Fourth Impact Saga, 8 Characters, 2nd-Person Immersion & 8 Endings."""

from __future__ import annotations

from dataclasses import dataclass, field
import math
from pathlib import Path
import pygame

from src.audio import SoundEngine
from src.combat import StoryBuffs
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
from src.i18n import get_lang, tr


@dataclass
class ChoiceOption:
    label: str
    sub_hint: str
    next_id: str | None = None
    rei_delta: int = 0
    asuka_delta: int = 0
    misato_delta: int = 0
    kaworu_delta: int = 0
    mari_delta: int = 0
    sync_delta: float = 0.0
    decision_tag: str = ""
    toast: str = ""


@dataclass
class VNLine:
    speaker: str
    text: str
    bg: str | None = None
    left_char: str | None = None      # "rei","asuka","misato","kaworu","mari","gendo","ritsuko","kaji", or "" to clear
    right_char: str | None = None
    center_char: str | None = None
    focus: str = "center"             # "left", "right", "center", "none"
    sfx: str | None = None
    choices: list[ChoiceOption] = field(default_factory=list)
    jump_to: str | None = None
    node_id: str | None = None
    end_scene: bool = False


SPEAKER_COLORS: dict[str, tuple[int, int, int]] = {
    "葛城ミサト": (225, 130, 255),
    "葛城ミサト（WILLE艦長）": (166, 206, 255),
    "綾波レイ": (132, 224, 255),
    "アヤナミレイ（仮称）": (156, 184, 224),
    "式波・アスカ・ラングレー": (255, 102, 92),
    "式波・アスカ・ラングレー（14年後）": (255, 92, 114),
    "渚カヲル": (178, 198, 255),
    "真希波・マリ・イラストリアス": (255, 138, 206),
    "碇ゲンドウ": (255, 178, 76),
    "赤木リツコ": (244, 218, 128),
    "加持リョウジ": (166, 214, 152),
    "あなた（第3の少年）": (122, 255, 152),
    "NERV館内放送": (255, 68, 52),
    "WILLE艦内放送": (88, 220, 255),
    "ナレーション": (225, 215, 200),
}


# ---------------------------------------------------------------------------
# Full 7-Chapter EVA Galgame Saga (Ep 1 -> Bardiel -> Zeruel -> 14 Years Later Q -> Fourth Impact -> Anti-Universe!)
# Written in deeply immersive Second-Person ("あなた") with live [P] toggle to Original Shinji POV!
# ---------------------------------------------------------------------------

def get_story_script(chapter_key: str, buffs: StoryBuffs) -> list[VNLine]:
    if chapter_key == "prologue":
        return [
            VNLine(
                speaker="ナレーション",
                text="西暦2015年、第3新東京市。橙色の非常灯が回る地下都市ジオフロントのエヴァケイジに立つあなたの鼻腔を、鉄錆とL.C.L.の匂いが突く。",
                bg="bg_eva_cage",
                center_char="",
                focus="none",
            ),
            VNLine(
                speaker="NERV館内放送",
                text="【総員、第一種戦闘配置】目標確認――パターン青、使徒です！ 第4の使徒「サキエル」、相模湾より第3新東京市へ高速接近中！",
                sfx="nerv_alarm",
                focus="none",
            ),
            VNLine(
                speaker="碇ゲンドウ",
                text="……来たか。見ろ、あれが汎用ヒト型決戦兵器、人造人間エヴァンゲリオン初号機だ。今、あれを動かせるのはお前だけだ。",
                center_char="gendo",
                focus="center",
            ),
            VNLine(
                speaker="碇ゲンドウ",
                text="言い訳は不要だ。覚悟の有無も問わん。選択肢は一つ――乗るなら早くしろ。でなければ帰れ。",
                focus="center",
            ),
            VNLine(
                speaker="赤木リツコ",
                text="司令、神経接続の予備同調は完了しています。MAGIの予測通りです――この子の適性なら0.0001秒で初号機とシンクロします。",
                left_char="gendo",
                right_char="ritsuko",
                center_char="",
                focus="right",
            ),
            VNLine(
                speaker="葛城ミサト",
                text="司令の仏頂面にビビらないで、深呼吸！ 使徒には強力な「A.T.フィールド」がある――近づいて【右クリック / E】長押しで中和し、【F】のプログレッシブナイフで切り裂くのよ！",
                left_char="misato",
                right_char="rei",
                focus="left",
            ),
            VNLine(
                speaker="綾波レイ",
                text="……あなたの手、震えているわ。嫌なら私が初号機に乗る。この怪我のままでも構わない。",
                focus="right",
            ),
            VNLine(
                speaker="ナレーション",
                text="ストレッチャーの傍ら、包帯を巻いた青い髪の少女が静かにあなたを見つめる。頭上から使徒の足音が瓦礫を震わせる――あなたの選択は：",
                focus="none",
                choices=[
                    ChoiceOption(
                        label="「逃げちゃダメだ……僕が初号機に乗ります！ 綾波は守る！」",
                        sub_hint="初号機シンクロ率 +10%  |  レイ絆 +2・A.T.フィールド強化",
                        next_id="pro_rei",
                        rei_delta=2,
                        sync_delta=10.0,
                        decision_tag="protect_rei_ep1",
                        toast="綾波レイ絆 +2 ・ シンクロ率 +10%!",
                    ),
                    ChoiceOption(
                        label="ゲンドウを見据え「命令じゃない。この街の人を守るためだ！」",
                        sub_hint="ミサト絆 +2  |  活動限界延長 & ライフル火力強化",
                        next_id="pro_misato",
                        misato_delta=2,
                        sync_delta=8.0,
                        decision_tag="defy_gendo_ep1",
                        toast="葛城ミサト絆 +2 ・ 内部電源 & 火力強化!",
                    ),
                    ChoiceOption(
                        label="リツコへ頷き「初号機のリミッターを5%緩めてください！」",
                        sub_hint="シンクロ率 +12%  |  ミサト絆 +1・レイ絆 +1",
                        next_id="pro_ritsuko",
                        rei_delta=1,
                        misato_delta=1,
                        sync_delta=12.0,
                        decision_tag="overclock_ep1",
                        toast="シンクロ率 +12% ・ 初号機高出力モード解禁!",
                    ),
                ],
            ),
            VNLine(
                node_id="pro_rei",
                speaker="綾波レイ",
                text="……変な人。でも、あなたの目は覚えたわ。零号機の位相補正回路を同期させた。あなたは死なないわ。私が守るもの。",
                focus="right",
                jump_to="pro_end",
            ),
            VNLine(
                node_id="pro_misato",
                speaker="葛城ミサト",
                text="ははっ、いい度胸ね！ 司令まで眼鏡を押し上げてたわよ！ 整備班に予備電源と高出力マガジンを詰め込ませたから、派手にやってきなさい！",
                focus="left",
                jump_to="pro_end",
            ),
            VNLine(
                node_id="pro_ritsuko",
                speaker="赤木リツコ",
                text="大したものね。初号機の同調ゲインを最大許容値まで引き上げたわ――戦闘中に【C】を押せば、二人称視点とエントリープラグ視点を切り替えられるわよ。",
                left_char="ritsuko",
                right_char="misato",
                focus="left",
                jump_to="pro_end",
            ),
            VNLine(
                node_id="pro_end",
                speaker="葛城ミサト",
                text="総員、発進準備！ 初号機、第一から第三拘束具解除――エヴァンゲリオン初号機、発進！！",
                center_char="misato",
                left_char="",
                right_char="",
                focus="center",
                sfx="title_impact",
                end_scene=True,
            ),
        ]

    if chapter_key == "intermission_1":
        return [
            VNLine(
                speaker="ナレーション",
                text="サキエルが赤く巨大な十字の光柱となって夕空へ消えた。蝉時雨が響く黄昏の第3新東京市、あなたは長い影の伸びる校舎の廊下を一人歩く。",
                bg="bg_classroom_sunset",
                left_char="",
                right_char="",
                center_char="",
                focus="none",
            ),
            VNLine(
                speaker="ナレーション",
                text="次の定期シンクロテストまであと一時間。夕風がカーテンを揺らすこの束の間の静寂を、あなたは誰と過ごしたい？",
                focus="none",
                choices=[
                    ChoiceOption(
                        label="夕暮れの教室に残り、窓辺で夕陽を見つめる綾波レイの傍へ",
                        sub_hint="【レイルート】レイ絆 +3・A.T.フィールド容量 & 中和速度強化",
                        next_id="int1_rei",
                        rei_delta=3,
                        sync_delta=6.0,
                        decision_tag="route_rei_1",
                        toast="綾波レイ絆 +3 ・ A.T.フィールド大幅強化!",
                    ),
                    ChoiceOption(
                        label="第3新東京市を見下ろす丘の屋上で、ドイツ帰りのアスカと会う",
                        sub_hint="【アスカルート】アスカ絆 +3・プログナイフ & 高速突進強化",
                        next_id="int1_asuka",
                        asuka_delta=3,
                        sync_delta=6.0,
                        decision_tag="route_asuka_1",
                        toast="アスカ絆 +3 ・ プログレッシブナイフ強化!",
                    ),
                    ChoiceOption(
                        label="NERV作戦室へ戻り、ミサトやリツコと戦闘データを振り返る",
                        sub_hint="【ミサトルート】ミサト絆 +3・活動限界 & 射撃威力強化",
                        next_id="int1_misato",
                        misato_delta=3,
                        sync_delta=6.0,
                        decision_tag="route_misato_1",
                        toast="葛城ミサト絆 +3 ・ 内部電源 & 火力強化!",
                    ),
                ],
            ),
            VNLine(
                node_id="int1_rei",
                speaker="綾波レイ",
                text="……寮には帰らないの？ 今日の夕陽はとても赤いわ。あなたがA.T.フィールドを広げた時の光に、よく似ている。",
                bg="bg_classroom_sunset",
                center_char="rei",
                focus="center",
            ),
            VNLine(
                speaker="綾波レイ",
                text="A.T.フィールドは誰もが持つ「心の壁」。なのにあなたは知らない誰かのために、それをこじ開けた……ねえ、私、こういう時どんな顔をすればいいのかわからないの。",
                focus="center",
            ),
            VNLine(
                speaker="あなた（第3の少年）",
                text="……笑えばいいと思うよ。",
                focus="none",
            ),
            VNLine(
                speaker="綾波レイ",
                text="……ありがとう。次の戦い、零号機は必ずあなたの盾になるわ。",
                focus="center",
                jump_to="int1_alert",
            ),
            VNLine(
                node_id="int1_asuka",
                speaker="式波・アスカ・ラングレー",
                text="あんたがサキエルを力押しで倒した第3の少年？ ドイツから来たエリートパイロット、式波・アスカ・ラングレーよ！ 覚えておきなさい！",
                bg="bg_tokyo3_dusk",
                center_char="asuka",
                focus="center",
            ),
            VNLine(
                speaker="式波・アスカ・ラングレー",
                text="バッカじゃないの！ さっきの突進、タイミングがトロすぎるわよ！ 戦場で【3】を押せば弐号機が出るんだから、プログレッシブナイフで3秒で斬り伏せてあげる。足手まといにならないでよね！",
                focus="center",
                jump_to="int1_alert",
            ),
            VNLine(
                node_id="int1_misato",
                speaker="葛城ミサト",
                text="さあ、温かいコーヒーのおかわりあるわよ！ リツコったら口は厳しいけど、さっきまであなたのシンクロ曲線を10分もベタ褒めしてたのよ？",
                bg="bg_nerv_bridge",
                left_char="misato",
                right_char="ritsuko",
                center_char="",
                focus="left",
            ),
            VNLine(
                speaker="赤木リツコ",
                text="コホン……異常な高シンクロ波形を事実として記録しただけよ。でも、あなたは誰もが思っていた以上に芯が強い。次の使徒は、接近戦すら許してくれないわ。",
                focus="right",
                jump_to="int1_alert",
            ),
            VNLine(
                node_id="int1_alert",
                speaker="NERV館内放送",
                text="【緊急警報！ MAGI全系統レッド】第6の使徒「ラミエル」二子山へ飛来！ 超高出力荷電粒子砲により稜線が蒸発しています！！",
                bg="bg_nerv_bridge",
                left_char="misato",
                right_char="rei",
                center_char="",
                focus="left",
                sfx="nerv_alarm",
            ),
            VNLine(
                speaker="葛城ミサト",
                text="通常兵器では近づけもしないわ！ これより「ヤシマ作戦」を発動――日本中の電力1億8千万キロワットを陽電子砲に集束する！ 【V】で光学照準、【2】で零号機と連携して充填を加速するのよ！",
                focus="left",
            ),
            VNLine(
                speaker="綾波レイ",
                text="今度の盾は私の零号機が務めるわ。世界が闇に沈んでも、あなたが引き金を引くその一瞬は私が守り抜く。",
                focus="right",
                choices=[
                    ChoiceOption(
                        label="「綾波、死ぬな！ 二人とも生きてヤシマの夜を越えるんだ！」",
                        sub_hint="レイ絆 +2・シンクロ率 +8%",
                        next_id="yashima_go",
                        rei_delta=2,
                        sync_delta=8.0,
                        toast="ヤシマの誓い成立 ・ 綾波レイ絆 +2!",
                    ),
                    ChoiceOption(
                        label="「ミサトさん、日本中の電力を100%僕に！ 一撃で貫く！」",
                        sub_hint="ミサト絆 +2・シンクロ率 +8%",
                        next_id="yashima_go",
                        misato_delta=2,
                        sync_delta=8.0,
                        toast="日本全土電力フルチャージ ・ ミサト絆 +2!",
                    ),
                ],
            ),
            VNLine(
                node_id="yashima_go",
                speaker="葛城ミサト",
                text="日本全国、全系統ブラックアウト完了！ 二子山特設陣地へ全電力導通――ヤシマ作戦、開始！！",
                center_char="misato",
                left_char="",
                right_char="",
                focus="center",
                sfx="title_impact",
                end_scene=True,
            ),
        ]

    if chapter_key == "intermission_2_bardiel":
        return [
            VNLine(
                speaker="ナレーション",
                text="ヤシマ作戦の蒼い閃光が漆黒の日本列島を照らしてから一週間。穏やかな朝のミサトの部屋にはカレーの香りが漂い、ペンペンがあなたの足元でよちよちと鳴いている。",
                bg="bg_classroom_sunset",
                left_char="misato",
                right_char="asuka",
                center_char="",
                focus="left",
            ),
            VNLine(
                speaker="葛城ミサト",
                text="おはよう！ 今日は特別にテスト免除の半ドンよ――でも、冷蔵庫のカレーラーメンはやっぱりあなたの手料理が一番なのよね。今夜の夕飯も頼んだわよ、サービス、サービスぅ！",
                focus="left",
            ),
            VNLine(
                speaker="式波・アスカ・ラングレー",
                text="あんた、調子に乗らないでよね！ ミサトのインスタントより味噌汁がマシってだけなんだから！ ……ねえ綾波、放課後に新しいお弁当箱でも見に行かない？",
                focus="right",
            ),
            VNLine(
                speaker="綾波レイ",
                text="……うん。みんなと食卓を囲むと、ここがぽかぽかする。私も、みんなのために料理を作ってみたいの。",
                left_char="rei",
                right_char="asuka",
                focus="left",
            ),
            VNLine(
                speaker="ナレーション",
                text="午後の柔らかな風が第3新東京市の坂道を吹き抜ける。野菜を抱えて駅を出たあなたは、陽射しあふれるスイカ畑で微笑みながら水を撒く男に出会った。",
                bg="bg_tokyo3_dusk",
                left_char="",
                right_char="",
                center_char="kaji",
                focus="center",
            ),
            VNLine(
                speaker="加持リョウジ",
                text="よぉ、英雄さん。そう堅苦しくしないで、スイカに水をやってくれ。俺は加持リョウジ――ミサトの古い知り合いで、ネルフの裏の顔をちょっと探ってる男さ。",
                focus="center",
            ),
            VNLine(
                speaker="加持リョウジ",
                text="すべての戦いの裏で、大人たちは世界を「人類補完計画」という深淵へ押しやっている。男にはね、逃げちゃいけない時があるんだよ――今守りたい日常と笑顔くらい、自分の手で守らなきゃな。",
                focus="center",
            ),
            VNLine(
                speaker="真希波・マリ・イラストリアス",
                text="おっとー、空からピンポイント着地っと！ キミが噂のL.C.L.のいい匂いがするワンコくん♪ はじめまして、真希波・マリ・イラストリアス。よろしくにゃん！",
                left_char="kaji",
                right_char="mari",
                center_char="",
                focus="right",
            ),
            VNLine(
                speaker="加持リョウジ",
                text="ははっ、こいつは俺でも手を焼く秘密の切り札でね。気をつけろよ、エヴァに乗せたらアスカより無茶をやるからな。",
                focus="left",
            ),
            VNLine(
                speaker="NERV館内放送",
                text="【緊急事態！ 松代・第2実験場】北米より移送されたエヴァンゲリオン参号機、起動実験中に第9の使徒「バルディエル」に侵食！ 暴走し実験場を突破しました！！",
                bg="bg_nerv_bridge",
                left_char="gendo",
                right_char="ritsuko",
                focus="none",
                sfx="nerv_alarm",
            ),
            VNLine(
                speaker="赤木リツコ",
                text="第9の使徒と参号機の神経が完全融合しています……最悪なことに、テストパイロットがエントリープラグ内に閉じ込められたままです。",
                focus="right",
            ),
            VNLine(
                speaker="碇ゲンドウ",
                text="参号機は廃棄、第9の使徒と認定する。直ちに初号機の操縦権を遮断し、「ダミーシステム」へ切り替えろ。目標を完全に沈黙させる。",
                focus="left",
            ),
            VNLine(
                speaker="式波・アスカ・ラングレー",
                text="ふざけないで！！ 中には仲間が乗ってるのよ！ あんた、本当に初号機をあの冷たいダミーシステムに渡す気！？ あんたバカぁ！？",
                left_char="asuka",
                right_char="mari",
                focus="left",
            ),
            VNLine(
                speaker="真希波・マリ・イラストリアス",
                text="いやぁ、残酷な二択だねぇ。でもワンコくん、強い心があればダミーに頼らなくても自分の手で参号機を取り戻せるでしょ？ 私のピンクの8号機も【4】でいつでも援護するよー♪",
                focus="right",
                choices=[
                    ChoiceOption(
                        label="ダミー拒否！「僕が参号機を止めて、中の仲間を救い出す！」",
                        sub_hint="アスカ絆 +2・マリ絆 +2・[4] 8号機援護解禁!",
                        next_id="bard_refuse",
                        asuka_delta=2,
                        mari_delta=2,
                        sync_delta=10.0,
                        decision_tag="refuse_dummy_plug",
                        toast="ダミーシステム拒否 ・ アスカ/マリ絆 +2 ・ 8号機解禁!",
                    ),
                    ChoiceOption(
                        label="マリを見据え「真希波、8号機の援護射撃は任せたよ！」",
                        sub_hint="マリ絆 +3・ライフル & 陽電子砲火力強化!",
                        next_id="bard_mari",
                        mari_delta=3,
                        sync_delta=8.0,
                        decision_tag="trust_mari_ep3",
                        toast="真希波マリ絆 +3 ・ 8号機連射火力大幅強化!",
                    ),
                    ChoiceOption(
                        label="加持へ頷き「相手がエヴァでも、もう目を開けて向き合う！」",
                        sub_hint="ミサト絆 +2・レイ絆 +1・シンクロ率 +10%",
                        next_id="bard_kaji",
                        misato_delta=2,
                        rei_delta=1,
                        sync_delta=10.0,
                        decision_tag="kaji_resolve",
                        toast="覚悟確立 ・ シンクロ率 +10%!",
                    ),
                ],
            ),
            VNLine(
                node_id="bard_refuse",
                speaker="式波・アスカ・ラングレー",
                text="ふん……それでこそよ！ ダミーなんかに参号機を引き裂かせたら、一生あんたを許さないんだから！ 行くわよ、松代で迎え撃つ！",
                focus="left",
                jump_to="bard_go",
            ),
            VNLine(
                node_id="bard_mari",
                speaker="真希波・マリ・イラストリアス",
                text="よぉし！ 眼鏡よし、戦闘準備オッケー！ コネメガネ、行っきまーす！ 戦場で【4】を押して8号機を呼んでね、本気の制圧射撃を見せてあげる♪",
                focus="right",
                jump_to="bard_go",
            ),
            VNLine(
                node_id="bard_kaji",
                speaker="加持リョウジ",
                text="いい目をするようになったじゃないか。行ってこい、闇に呑まれた仲間の魂を、光の下へ引き戻してやるんだ。",
                center_char="kaji",
                left_char="",
                right_char="",
                focus="center",
                jump_to="bard_go",
            ),
            VNLine(
                node_id="bard_go",
                speaker="葛城ミサト",
                text="松代・第2実験場に夕闇の警報！ 第9の使徒・侵食参号機が高速接近――全機迎撃！！（ヒント：戦闘中に【C】で二人称視点切替）",
                center_char="misato",
                left_char="",
                right_char="",
                focus="center",
                sfx="title_impact",
                end_scene=True,
            ),
        ]

    if chapter_key == "intermission_3_zeruel":
        return [
            VNLine(
                speaker="ナレーション",
                text="参号機の慟哭が止んだ直後、息をつく間もなくジオフロントの天井が轟音と共に崩落した。灼熱の紅い煙柱がNERV本部ピラミッドを貫く！",
                bg="bg_nerv_bridge",
                center_char="",
                focus="none",
            ),
            VNLine(
                speaker="NERV館内放送",
                text="【最高警戒・最終防衛線】第10の使徒「ゼルエル」、全18層の特殊装甲板を一撃で貫通！ ジオフロントへ直接侵入！！",
                sfx="nerv_alarm",
                focus="none",
            ),
            VNLine(
                speaker="赤木リツコ",
                text="ダメ、防衛線が完全突破された！ ゼルエルの帯状攻撃で外部電源回路が寸断――しかもA.T.フィールドの強度は過去すべての使徒の3倍以上よ！",
                left_char="ritsuko",
                right_char="misato",
                focus="left",
            ),
            VNLine(
                speaker="綾波レイ",
                text="セントラルドグマより「ロンギヌスの槍」の緊急投擲許可が下りたわ。シンクロ率75%で【G】を押せば、あの絶対領域を一瞬で貫ける。",
                left_char="asuka",
                right_char="rei",
                focus="right",
            ),
            VNLine(
                speaker="式波・アスカ・ラングレー",
                text="私の弐号機【3】とコネメガネの8号機【4】もいるわ！ エヴァは私の居場所なのよ！ 電源ビルごと吹き飛ばす化け物相手に一人で無茶しないでよね！",
                focus="left",
            ),
            VNLine(
                speaker="碇ゲンドウ",
                text="……初号機が倒れれば、人類に明日はない。初号機の奥底に眠る真の力を目覚めさせろ。",
                center_char="gendo",
                left_char="",
                right_char="",
                focus="center",
            ),
            VNLine(
                speaker="ナレーション",
                text="ジオフロントの赤い警戒灯がエントリープラグを照らす。ニアサードインパクトの予兆が空気を震わせる中、あなたの心が呼ぶ名は――",
                center_char="",
                focus="none",
                choices=[
                    ChoiceOption(
                        label="「綾波を……返せ！！ 世界がどうなっても、綾波を助ける！」",
                        sub_hint="レイ絆 +3・シンクロ率 +12%・覚醒暴走共鳴!",
                        next_id="zer_rei",
                        rei_delta=3,
                        sync_delta=12.0,
                        decision_tag="save_rei_zeruel",
                        toast="綾波レイ絆 MAX ・ シンクロ率臨界突破!",
                    ),
                    ChoiceOption(
                        label="「アスカ、マリ！ 四機連携で第10の使徒を叩き斬ろう！」",
                        sub_hint="アスカ絆 +2・マリ絆 +2・全武装強化!",
                        next_id="zer_squad",
                        asuka_delta=2,
                        mari_delta=2,
                        sync_delta=10.0,
                        decision_tag="quad_squad_zeruel",
                        toast="アスカ & マリ絆 +2 ・ 四機連携強化!",
                    ),
                    ChoiceOption(
                        label="「ミサトさん、NERV本部には一歩も近づけさせません！」",
                        sub_hint="ミサト絆 +3・活動限界 & 射撃極限強化!",
                        next_id="zer_misato",
                        misato_delta=3,
                        sync_delta=10.0,
                        decision_tag="defend_hq_misato",
                        toast="葛城ミサト絆 +3 ・ NERV本部死守決意!",
                    ),
                ],
            ),
            VNLine(
                node_id="zer_rei",
                speaker="綾波レイ",
                text="……あなたの温かい声が闇を裂いて届いた。たとえ心が溶けても、この瞬間に差し出されたあなたの手を忘れない。",
                center_char="rei",
                focus="center",
                jump_to="zer_go",
            ),
            VNLine(
                node_id="zer_squad",
                speaker="真希波・マリ・イラストリアス",
                text="いいねぇ！ 裏コード、ザ・ビースト級のノリで行っちゃうよ！ 姫とコネメガネが両翼を固めるから、ワンコくんは突っ込んで♪",
                left_char="asuka",
                right_char="mari",
                focus="right",
                jump_to="zer_go",
            ),
            VNLine(
                node_id="zer_misato",
                speaker="葛城ミサト",
                text="行きなさい、シンジくん！ 誰かのためじゃない、あなた自身の願いのために――エヴァンゲリオン初号機、第10の使徒を迎撃せよ！！",
                center_char="misato",
                focus="center",
                jump_to="zer_go",
            ),
            VNLine(
                node_id="zer_go",
                speaker="あなた（第3の少年）",
                text="ジオフロントを死守する！ 初号機、零号機、弐号機、8号機――全機、第10の使徒へ突撃！！",
                center_char="",
                left_char="",
                right_char="",
                focus="none",
                sfx="title_impact",
                end_scene=True,
            ),
        ]

    if chapter_key == "intermission_4_q_wunder":
        return [
            VNLine(
                speaker="ナレーション",
                text="【ニアサードインパクトの残響】ゼルエル撃破の瞬間、初号機の背に眩い光の翼が広がり、ジオフロントは紅と金の渦へと呑まれ、世界は崩壊の淵に立った！",
                bg="bg_fourth_impact",
                center_char="",
                focus="none",
                sfx="nerv_alarm",
            ),
            VNLine(
                speaker="渚カヲル",
                text="……約束の時が来たね。今度こそ、君だけは幸せにしてみせるよ。Mark.06――カシウスの槍、投擲！",
                center_char="kaworu",
                focus="center",
            ),
            VNLine(
                speaker="ナレーション",
                text="月軌道より降り注いだ紅の槍が初号機の胸を貫き、ニアサードインパクトを強制停止させた。あなたは初号機ごと衛星軌道の十字棺に封印され、永い眠りにつく……",
                center_char="",
                focus="none",
            ),
            VNLine(
                speaker="ナレーション",
                text="――それから14年後。US作戦にて左目に黒い眼帯を着けたアスカとマリが封印衛星を撃破し、眠れる初号機を空中戦艦「AAAヴンダー」へと奪還した。",
                bg="bg_wunder_bridge",
                left_char="asuka_q",
                right_char="mari",
                focus="left",
            ),
            VNLine(
                speaker="式波・アスカ・ラングレー（14年後）",
                text="ふん、14年経ってもあんた、ちっとも背が伸びてないじゃない――参号機のせいでこっちは左目にずっとこの眼帯よ。外がどうなったか、その目でよく見なさい！",
                focus="left",
            ),
            VNLine(
                speaker="真希波・マリ・イラストリアス",
                text="まぁまぁ姫、目覚めたばかりのワンコくんを脅かさないの♪ 14年後の世界へおかえり。ここは反ネルフ組織「ヴィレ（WILLE）」の艦内だよ。",
                focus="right",
            ),
            VNLine(
                speaker="WILLE艦内放送",
                text="【AAAヴンダー主艦橋】元第3の少年、バイタル安定。頸部DSSチョーカーの神経ロック完了。艦長、観察室へ到着。",
                sfx="nerv_alarm",
                focus="none",
            ),
            VNLine(
                speaker="葛城ミサト（WILLE艦長）",
                text="……久しぶりね。首のDSSチョーカーは気にしなくていい。14年前のニアサードインパクトで地球の半分は赤い海になった――もう何もしなくていい。二度とエヴァに乗らないで。",
                left_char="misato_q",
                right_char="ritsuko",
                focus="left",
            ),
            VNLine(
                speaker="赤木リツコ",
                text="ミサトは今、ヴィレの総司令よ。あなたが再びエヴァに乗って覚醒を起こせば、首のチョーカーを起爆する義務がある……生き残った人類を守るため、私たちが背負う冷徹な現実なの。",
                focus="right",
            ),
            VNLine(
                speaker="あなた（第3の少年）",
                text="ミサトさん……どうしてそんな冷たい目をするんですか？ 綾波は？ 僕はちゃんと綾波を助けたのに……！",
                focus="none",
            ),
            VNLine(
                speaker="ナレーション",
                text="絶望と混乱の中、聞き覚えのある静かな声が艦体装甲を貫いた。漆黒のMark.09のプラグスーツを纏った「綾波レイ」が手を差し伸べ、あなたを廃墟と化した旧NERV本部へと連れ去る。",
                bg="bg_eva_cage",
                left_char="",
                right_char="",
                center_char="rei_q",
                focus="center",
            ),
            VNLine(
                speaker="アヤナミレイ（仮称）",
                text="……なぜ、私をそんな目で見るの？ 一緒にご飯を食べたとか、夕陽を見たとか……私の記憶にはない。私はアヤナミレイ（仮称）。命令に従うだけ。",
                focus="center",
            ),
            VNLine(
                speaker="ナレーション",
                text="冷酷な真実が最後の拠り所を砕いた夜。崩れた回廊の奥から澄んだピアノの旋律が響き、月光の下、14年前に軌道からあなたを救った銀髪の少年が微笑んでいた。",
                center_char="kaworu",
                focus="center",
            ),
            VNLine(
                speaker="渚カヲル",
                text="会いたかったよ、シンジくん。僕は渚カヲル。壊れていたS-DATは直しておいたよ――歌はいいね。もう一人で悲しまないで、隣に座ってごらん。",
                focus="center",
            ),
            VNLine(
                speaker="ナレーション",
                text="【旧NERV廃墟・静かな日々】星空の下、あなたはカヲルと古いカセットを聴き、ぎこちない単音から美しい連弾へと指を重ねた。死んだ街の中で、彼だけがあなたの呼吸に耳を傾けてくれた。",
                focus="center",
            ),
            VNLine(
                speaker="渚カヲル",
                text="セントラルドグマの最深部で二本の槍を抜けば、赤い海をかつての青い空とスイカ畑に戻せる。ただ……Mark.06の中で第12の使徒が目覚めかけている。僕を信じてくれるかい？",
                focus="center",
                choices=[
                    ChoiceOption(
                        label="「カヲルくん、ありがとう……連弾の日々が僕の希望だった」",
                        sub_hint="【カヲルルート】カヲル絆 +4・シンクロ率 +12%・A.T.共鳴強化!",
                        next_id="q_kaworu",
                        kaworu_delta=4,
                        sync_delta=12.0,
                        decision_tag="piano_kaworu",
                        toast="渚カヲル絆 +4 ・ 連弾の約束成立!",
                    ),
                    ChoiceOption(
                        label="「アスカとマリと一緒に、ゲンドウの隠す真実を突き止める！」",
                        sub_hint="アスカ絆 +2・マリ絆 +2・シンクロ率 +10%",
                        next_id="q_wille",
                        mari_delta=2,
                        asuka_delta=2,
                        sync_delta=10.0,
                        decision_tag="trust_wille_q",
                        toast="アスカ & マリ絆 +2 ・ WILLE戦術支援!",
                    ),
                    ChoiceOption(
                        label="「ミサトさんは起爆を止めた…厳しさの奥の優しさを信じる！」",
                        sub_hint="ミサト絆 +3・カヲル絆 +1・内部電源 & 火力強化!",
                        next_id="q_misato",
                        misato_delta=3,
                        kaworu_delta=1,
                        sync_delta=10.0,
                        decision_tag="trust_misato_wunder",
                        toast="葛城ミサト艦長絆 +3 ・ カヲル絆 +1!",
                    ),
                ],
            ),
            VNLine(
                node_id="q_kaworu",
                speaker="渚カヲル",
                text="ふふっ……君の心の壁は、今いちばん澄み切っている。行こう、セントラルドグマの深淵だろうと、僕が最後まで隣にいるよ。",
                center_char="kaworu",
                focus="center",
                jump_to="q_go",
            ),
            VNLine(
                node_id="q_wille",
                speaker="式波・アスカ・ラングレー（14年後）",
                text="チッ、少しは頭が冷えたみたいね！ AAAヴンダーがメインシャフトを突破したわ。弐号機とコネメガネの8号機で、第12の使徒ごと叩き潰してあげる！",
                left_char="asuka_q",
                right_char="mari",
                center_char="",
                focus="left",
                jump_to="q_go",
            ),
            VNLine(
                node_id="q_misato",
                speaker="葛城ミサト（WILLE艦長）",
                text="……バカね。誰が本心を見抜けって言ったのよ。セントラルドグマへ降りるなら、絶対に生きて帰りなさい！ ヴンダーはいつでも頭上で守ってるわ！",
                center_char="misato_q",
                left_char="",
                right_char="",
                focus="center",
                jump_to="q_go",
            ),
            VNLine(
                node_id="q_go",
                speaker="NERV館内放送",
                text="【セントラルドグマ最深部・パターン青】Mark.06残骸内部より第12の使徒、覚醒解放！ 全エヴァ、緊急迎撃！！",
                center_char="",
                focus="none",
                sfx="title_impact",
                end_scene=True,
            ),
        ]

    if chapter_key == "intermission_5_fourth_impact":
        return [
            VNLine(
                speaker="ナレーション",
                text="第12の使徒の黒い繭核が弾けた瞬間、セントラルドグマの天井が引き裂かれた！ 血紅の巨大な螺旋「ガフの扉」が空を覆い、赤い十字の光柱が大地を穿つ！",
                bg="bg_fourth_impact",
                center_char="",
                focus="none",
                sfx="nerv_alarm",
            ),
            VNLine(
                speaker="碇ゲンドウ",
                text="……神の門「ガフの扉」の開門を見届けよ。二本の槍はすべてロンギヌスの槍へと差し替えた――目覚めよ、エヴァンゲリオン第13号機。人類補完計画は最終段階に入る。",
                center_char="gendo",
                focus="center",
            ),
            VNLine(
                speaker="赤木リツコ",
                text="ミサト！ 第13号機が二重の光輪と4機のRSホッパーを展開――暴走……いえ、覚醒です！ フォースインパクトが始まります！！",
                bg="bg_wunder_bridge",
                left_char="misato_q",
                right_char="ritsuko",
                center_char="",
                focus="right",
            ),
            VNLine(
                speaker="葛城ミサト（WILLE艦長）",
                text="AAAヴンダー、最大戦速で赤い渦へ突入！ アスカ、マリ、全力で援護しなさい！ 碇ゲンドウに人類の明日を奪わせてたまるもんですか！！",
                focus="left",
            ),
            VNLine(
                speaker="渚カヲル",
                text="……ごめん、ゲンドウの罠に嵌まったのは僕だ。そんな顔をしないで――DSSチョーカーは僕が引き受けた。僕の命を楔にして、ガフの扉を少しでも食い止めるよ！",
                bg="bg_fourth_impact",
                left_char="",
                right_char="",
                center_char="kaworu",
                focus="center",
            ),
            VNLine(
                speaker="渚カヲル",
                text="泣かないで。縁が君を導くだろう、また会えるよシンジくん。さあ、君の手で第13号機の二本の槍とRSホッパーを砕き、フォースインパクトを止めるんだ！",
                focus="center",
                choices=[
                    ChoiceOption(
                        label="「カヲルくん！ 一人で背負うな――君も世界も僕が救う！」",
                        sub_hint="カヲル絆 +3・シンクロ率 +14%・A.T.フィールド限界突破!",
                        next_id="fi_kaworu",
                        kaworu_delta=3,
                        sync_delta=14.0,
                        decision_tag="vow_kaworu_fi",
                        toast="渚カヲル絆 MAX ・ 魂の共鳴発動!",
                    ),
                    ChoiceOption(
                        label="「アスカ、マリ――全機でガフの扉の直下へ突撃しよう！」",
                        sub_hint="アスカ絆 +2・マリ絆 +2・全武装強化!",
                        next_id="fi_all",
                        mari_delta=2,
                        asuka_delta=2,
                        sync_delta=12.0,
                        decision_tag="quad_charge_fi",
                        toast="WILLE全機共鳴突撃 ・ シンクロ率 +12%!",
                    ),
                ],
            ),
            VNLine(
                node_id="fi_kaworu",
                speaker="渚カヲル",
                text="……温かいね。もし運命を君が書き換えられるなら、次に会う時はあの連弾の続きを弾こう。",
                focus="center",
                jump_to="fi_go",
            ),
            VNLine(
                node_id="fi_all",
                speaker="式波・アスカ・ラングレー（14年後）",
                text="了解！ 弐号機と8号機が両翼からRSホッパーを叩き落とす――チャーンス！ あんたは覚醒第13号機の懐へ真っ直ぐ飛び込みなさい！！",
                left_char="asuka_q",
                right_char="mari",
                center_char="",
                focus="left",
                jump_to="fi_go",
            ),
            VNLine(
                node_id="fi_go",
                speaker="WILLE艦内放送",
                text="【フォースインパクト阻止作戦】覚醒第13号機（四腕二槍・RSホッパー展開）捕捉！ 全エヴァ、決死突撃！！",
                center_char="",
                left_char="",
                right_char="",
                focus="none",
                sfx="title_impact",
                end_scene=True,
            ),
        ]

    if chapter_key == "intermission_6_anti_universe":
        return [
            VNLine(
                speaker="ナレーション",
                text="【フォースインパクト後・第3村の日々】第13号機の光輪を砕いたものの、カヲルの喪失にあなたの心は閉ざされた。アスカとアヤナミレイ（仮称）は赤い荒野を越え、人類の緑地「第3村」へあなたを導いた。",
                bg="bg_village3",
                center_char="",
                focus="none",
            ),
            VNLine(
                speaker="ナレーション",
                text="水を張った棚田と木造の家並みに陽光が降り注ぎ、封印柱が最後の緑を静かに守る。土の匂い、稲穂、子どもたちの笑い声――止まっていた時間が再び動き出した。",
                focus="none",
            ),
            VNLine(
                speaker="アヤナミレイ（仮称）",
                text="……おはよう。ここが第3村……今日、田植えを覚えて、村の子猫も撫でたの。みんなが「おはよう」「ありがとう」「おやすみ」を教えてくれた。命令がなくても生きられる温かさ、初めて知ったわ。",
                center_char="rei_q",
                focus="center",
            ),
            VNLine(
                speaker="アヤナミレイ（仮称）",
                text="ずっとS-DATを貸してくれて、ありがとう……私の身体はもう限界みたい。でも約束して。もう俯いて泣かないで。私の分まで、生きて。",
                focus="center",
            ),
            VNLine(
                speaker="式波・アスカ・ラングレー（14年後）",
                text="ほら、ぼさっとしてないでこれ食べなさい！ ……14年前、あんたが私を助けも殺しもしなかったこと、ずっと腹が立ってた。でもそっくりさんが笑うのを見て、やっと吹っ切れたの。",
                left_char="asuka_q",
                right_char="rei_q",
                center_char="",
                focus="left",
            ),
            VNLine(
                speaker="式波・アスカ・ラングレー（14年後）",
                text="あんたはもう誰かに未来を決めてもらわなくていい。昔あんたが好きだった私も、大人になった今の私も――あんたが自分の足で立って、全部にケリをつけるのを見たいだけよ！",
                focus="left",
            ),
            VNLine(
                speaker="ナレーション",
                text="第3村の穏やかな風があなたの涙を乾かす。最終決戦前、最後の優しい午後――棚田の夕陽の下で、あなたは誰へ想いを告げる？",
                focus="none",
                choices=[
                    ChoiceOption(
                        label="光になるレイの手を握り「立ち上がる勇気をありがとう」",
                        sub_hint="レイ絆 +3・シンクロ率 +12%・心の壁完全澄明!",
                        next_id="v3_rei",
                        rei_delta=3,
                        sync_delta=12.0,
                        decision_tag="village3_rei_q",
                        toast="第3村の絆を胸に ・ 綾波レイ絆 +3!",
                    ),
                    ChoiceOption(
                        label="アスカへ「待っててくれてありがとう……僕も好きだったよ」",
                        sub_hint="アスカ絆 +3・シンクロ率 +12%・プログナイフ極限覚醒!",
                        next_id="v3_asuka",
                        asuka_delta=3,
                        sync_delta=12.0,
                        decision_tag="village3_asuka_q",
                        toast="14年越しの告白 ・ アスカ絆 +3!",
                    ),
                    ChoiceOption(
                        label="空のヴンダーを見上げ「艦橋へ戻ろう。父さんと向き合う！」",
                        sub_hint="ミサト絆 +2・マリ絆 +2・シンクロ率 +12%",
                        next_id="v3_wunder",
                        misato_delta=2,
                        mari_delta=2,
                        sync_delta=12.0,
                        decision_tag="village3_wunder",
                        toast="帰艦決意 ・ ミサト & マリ絆 +2!",
                    ),
                ],
            ),
            VNLine(
                node_id="v3_rei",
                speaker="アヤナミレイ（仮称）",
                text="……うん。第3村のみんなと、もう一度笑ってくれたあなたに出会えて、私、本当に幸せだった。さようなら。",
                center_char="rei_q",
                left_char="",
                right_char="",
                focus="center",
                jump_to="v3_wunder_reunion",
            ),
            VNLine(
                node_id="v3_asuka",
                speaker="式波・アスカ・ラングレー（14年後）",
                text="バ、バカぁ！？ いきなり直球で何言ってんのよ……！ ふんっ、ならゲンドウを倒して無事に帰ってきなさいよ、わかったわね！？",
                center_char="asuka_q",
                left_char="",
                right_char="",
                focus="center",
                jump_to="v3_wunder_reunion",
            ),
            VNLine(
                node_id="v3_wunder",
                speaker="真希波・マリ・イラストリアス",
                text="ははっ、やっと澄んだ目に戻ったねワンコくん♪ 8号機の手にしっかり掴まって、ヴンダーのミサトさんの所へ帰るよー！",
                center_char="mari",
                left_char="",
                right_char="",
                focus="center",
                jump_to="v3_wunder_reunion",
            ),
            VNLine(
                node_id="v3_wunder_reunion",
                speaker="葛城ミサト（WILLE艦長）",
                text="おかえりなさい。14年間、すべての罪をあなた一人に背負わせてしまってごめんなさい……ここからは私たちが、大人が落とし前をつけるわ。S-DATを戻した初号機と希望の槍を、あなたに託す！",
                bg="bg_wunder_bridge",
                left_char="misato_q",
                right_char="ritsuko",
                center_char="",
                focus="left",
            ),
            VNLine(
                speaker="赤木リツコ",
                text="AAAヴンダー、南極の赤い裂け目を突破――マイナス宇宙「ゴルゴダオブジェクト」の入口をこじ開けました！ あなたのお父さん、碇ゲンドウがすぐそこに待っています。",
                focus="right",
            ),
            VNLine(
                speaker="碇ゲンドウ",
                text="……第3村を越え、14年の悲しみを越えてマイナス宇宙の果てまで追ってきたか。ユイのいない世界は私にとって永遠の孤独だ――私の補完計画を否定するなら、槍を構えて私と向き合え！",
                bg="bg_fourth_impact",
                left_char="",
                right_char="",
                center_char="gendo",
                focus="center",
            ),
            VNLine(
                speaker="真希波・マリ・イラストリアス",
                text="ワンコくん、究極の親子対決が終わったら、駅の向こうで待っててね♪ 世界のどこにいても、コネメガネが必ず迎えに行くから！",
                left_char="kaworu",
                right_char="mari",
                center_char="",
                focus="right",
            ),
            VNLine(
                speaker="渚カヲル",
                text="お行き、シンジくん。運命の最終章を君の手で書き換えるんだ――エヴァのない、誰もが前を向いて歩ける世界「ネオンジェネシス」を。",
                focus="left",
                choices=[
                    ChoiceOption(
                        label="「父さん、もう逃げない！ エヴァのない世界を創るんだ！」",
                        sub_hint="真エンディング共鳴・全員絆 +1・シンクロ率 +15%!",
                        next_id="anti_go",
                        rei_delta=1,
                        asuka_delta=1,
                        misato_delta=1,
                        kaworu_delta=1,
                        mari_delta=1,
                        sync_delta=15.0,
                        decision_tag="neon_genesis_vow",
                        toast="全員の心の壁が共鳴 ・ ネオンジェネシス覚醒!",
                    ),
                    ChoiceOption(
                        label="「マリ、約束だ――勝って駅の向こうの青い空へ走り出そう！」",
                        sub_hint="マリ最終決戦絆 +3・シンクロ率 +14%",
                        next_id="anti_go",
                        mari_delta=3,
                        sync_delta=14.0,
                        decision_tag="final_mari",
                        toast="真希波マリ最終絆 MAX ・ 桜色の光彩全開!",
                    ),
                    ChoiceOption(
                        label="「カヲルくん、新しい未来を奏でるよ――きっとまた会おう！」",
                        sub_hint="カヲル最終決戦絆 +3・シンクロ率 +14%",
                        next_id="anti_go",
                        kaworu_delta=3,
                        sync_delta=14.0,
                        decision_tag="final_kaworu",
                        toast="渚カヲル最終絆 MAX ・ 希望の光覚醒!",
                    ),
                ],
            ),
            VNLine(
                node_id="anti_go",
                speaker="あなた（第3の少年）",
                text="さようなら、全てのエヴァンゲリオン……この一撃を、本当の明日のために！ マイナス宇宙・終焉の親子決戦、開始！！",
                center_char="",
                left_char="",
                right_char="",
                focus="none",
                sfx="title_impact",
                end_scene=True,
            ),
        ]

    # --- 8 MULTI-ENDING EPILOGUES ---
    _, _, ending_lines = resolve_ending(buffs)
    return ending_lines


def resolve_ending(buffs: StoryBuffs) -> tuple[str, str, list[VNLine]]:
    """Determine which of the 8 Evangelion Fourth Impact Saga endings the player unlocked."""
    r, a, m = buffs.rei_bond, buffs.asuka_bond, buffs.misato_bond
    k, ma = buffs.kaworu_bond, buffs.mari_bond
    bonds = {"rei": r, "asuka": a, "misato": m, "kaworu": k, "mari": ma}
    top_char, top_val = max(bonds.items(), key=lambda kv: kv[1])
    total_bond = sum(bonds.values())

    # 1. TRUE GRAND FINALE: NEON GENESIS (High total bonds + Neon Genesis vow OR 3+ units used!)
    if "neon_genesis_vow" in buffs.decisions and total_bond >= 13:
        return (
            "ENDING_NEON_GENESIS",
            "真エンディング《エヴァのない新世界・NEON GENESIS》",
            [
                VNLine(
                    speaker="ナレーション",
                    text="第13号機が金色の光へ溶け去ると、碇ゲンドウはついに執念を下ろし、穏やかな朝陽の中であなたへ向けて14年越しの「すまなかったな、シンジ」と静かに呟いた。",
                    bg="cg_finisher_neon_genesis",
                    center_char="",
                    focus="none",
                ),
                VNLine(
                    speaker="ナレーション",
                    text="赤い海が退き、澄んだ蒼い波が岸辺を打つ。すべてのエヴァンゲリオンと槍は虹色の光片となって、昇りゆく朝の光へと穏やかに還っていった。",
                    focus="none",
                ),
                VNLine(
                    speaker="綾波レイ",
                    text="……これがあなたの創った、もう戦わなくていい朝。とても温かいわ。",
                    left_char="rei",
                    right_char="kaworu",
                    focus="left",
                ),
                VNLine(
                    speaker="渚カヲル",
                    text="おめでとう、シンジくん。君は本当にやり遂げたね。どこへ行こうと、僕たちは同じ青い空の下で巡り会える。",
                    focus="right",
                ),
                VNLine(
                    speaker="式波・アスカ・ラングレー（14年後）",
                    text="ふん！ やっと大人らしくなったじゃない。ミサトとリツコが改札の外で待ってるわよ、さっさとついてきなさい！",
                    left_char="asuka_q",
                    right_char="mari",
                    focus="left",
                ),
                VNLine(
                    speaker="真希波・マリ・イラストリアス",
                    text="ららら♪ チョーカーももう外したよ！ 行こう、ワンコくん――私の手を握って、新しい現実の世界へ駆け出そう！",
                    focus="right",
                ),
                VNLine(
                    speaker="ナレーション",
                    text="海風が静かな駅を吹き抜け、列車が汽笛を残して走り去る。さようなら、全てのエヴァンゲリオン――あなたの「ネオンジェネシス」が、今始まる。\n【真エンディング解放：エヴァのない新世界・NEON GENESIS】",
                    left_char="",
                    right_char="",
                    focus="none",
                    end_scene=True,
                ),
            ],
        )

    # 2. KAWORU ROUTE
    if top_char == "kaworu" and k >= 4:
        return (
            "ENDING_KAWORU",
            "カヲルEND《ピアノと約束・再会の時》",
            [
                VNLine(
                    speaker="ナレーション",
                    text="フォースインパクトの赤い空が晴れ渡り、澄んだ青空と潮風が海辺の駅へ戻った。振り返るあなたの先で、銀髪に赤い瞳の少年が微笑んで手を振っている。",
                    bg="cg_finisher_neon_genesis",
                    center_char="kaworu",
                    focus="center",
                ),
                VNLine(
                    speaker="渚カヲル",
                    text="ほら、言っただろう――僕たちは必ずまた会える。使徒でもパイロットでもない、自由な二つの魂としてね。",
                    focus="center",
                ),
                VNLine(
                    speaker="渚カヲル",
                    text="駅前の小さなお店に、ちょうど綺麗なピアノがあるんだ。今度こそ、あの連弾を夕暮れまでずっと奏でよう。",
                    focus="center",
                ),
                VNLine(
                    speaker="ナレーション",
                    text="澄んだピアノの音色が海風に乗って青い水平線へ響く。輪廻を越えた約束が、ようやくこの瞬間に実を結んだ。\n【エンディング解放：カヲルEND・ピアノと約束・再会の時】",
                    focus="center",
                    end_scene=True,
                ),
            ],
        )

    # 3. MARI ROUTE
    if top_char == "mari" and ma >= 4:
        return (
            "ENDING_MARI",
            "マリEND《駅の彼方へ・真希波マリ》",
            [
                VNLine(
                    speaker="ナレーション",
                    text="すべてのエヴァが金色の朝焼けに消えた。海辺の駅のベンチで水平線を眺めるあなたの背後から、温かい両手がそっと目元を覆う。",
                    bg="cg_finisher_neon_genesis",
                    center_char="mari",
                    focus="center",
                ),
                VNLine(
                    speaker="真希波・マリ・イラストリアス",
                    text="だーれだ？ ははっ、やっぱり匂いですぐわかったよ、ワンコくん♪ ほら、邪魔なチョーカーも綺麗に外してあげたよ！",
                    focus="center",
                ),
                VNLine(
                    speaker="真希波・マリ・イラストリアス",
                    text="今日からはもう世界を救わなくていいし、デカブツに乗る必要もないよ。ほら手を掴んで、駅を飛び出して本当の人生を始めよう！",
                    focus="center",
                ),
                VNLine(
                    speaker="ナレーション",
                    text="赤い眼鏡に眩しい青空と海が映る。あなたは微笑んで彼女の手を握り返し、陽光あふれる階段を軽やかに駆け上がった。\n【エンディング解放：マリEND・駅の彼方へ】",
                    focus="center",
                    end_scene=True,
                ),
            ],
        )

    # 4. REI ROUTE
    if top_char == "rei" and r >= 4:
        return (
            "ENDING_REI",
            "レイEND《微笑みの理由》",
            [
                VNLine(
                    speaker="ナレーション",
                    text="すべての戦火が静寂へと還った。見慣れた教室に差し込む夕陽の金色の中、青い髪の少女が静かにあなたの帰りを待っている。",
                    bg="bg_classroom_sunset",
                    center_char="rei",
                    focus="center",
                ),
                VNLine(
                    speaker="綾波レイ",
                    text="……約束を守ってくれたのね。逃げずに、私を闇の中に一人にせず、戻ってきてくれた。",
                    focus="center",
                ),
                VNLine(
                    speaker="綾波レイ",
                    text="心の壁は、互いを遠ざけるためだけにあるんじゃないのね……二つの心が寄り添おうとする時、世界はこんなにも温かくなる。",
                    focus="center",
                ),
                VNLine(
                    speaker="ナレーション",
                    text="逆光の中、少女はそっと口元をほころばせ、夕陽よりも眩しく柔らかな微笑みを浮かべた。\n【エンディング解放：レイEND・微笑みの理由】",
                    focus="center",
                    end_scene=True,
                ),
            ],
        )

    # 5. ASUKA ROUTE
    if top_char == "asuka" and a >= 4:
        return (
            "ENDING_ASUKA",
            "アスカEND《寄り添う黄昏》",
            [
                VNLine(
                    speaker="ナレーション",
                    text="フォースインパクトが完全に終焉を迎え、蒼さを取り戻した海岸を見下ろす丘を夕風が吹き抜ける。眼帯を着けた赤髪の少女が腰に手を当て、目元をわずかに赤らめて立つ。",
                    bg="bg_tokyo3_dusk",
                    center_char="asuka_q",
                    focus="center",
                ),
                VNLine(
                    speaker="式波・アスカ・ラングレー（14年後）",
                    text="ふん！ フォースインパクトもマイナス宇宙も本当にぶち抜くなんて……まぁ、特別に99点くらいあげてもいいわよ、バカシンジ！",
                    focus="center",
                ),
                VNLine(
                    speaker="式波・アスカ・ラングレー（14年後）",
                    text="……いいこと、これからはどこへ行くにも黙っていなくなるんじゃないわよ。今日の夕焼けは半分わけてあげる、明日も私の隣にいなさい！",
                    focus="center",
                ),
                VNLine(
                    speaker="ナレーション",
                    text="茜色の夕陽が彼女の誇り高く優しい横顔を染める。あなたたちは肩を並べ、平和を取り戻した街の地平線を見つめた。\n【エンディング解放：アスカEND・寄り添う黄昏】",
                    focus="center",
                    end_scene=True,
                ),
            ],
        )

    # 6. MISATO ROUTE
    if top_char == "misato" and m >= 4:
        return (
            "ENDING_MISATO",
            "ミサトEND《帰還の祝勝会》",
            [
                VNLine(
                    speaker="ナレーション",
                    text="AAAヴンダーが蒼い港湾へ静かに着艦する。艦長の重責を下ろした葛城ミサトと赤木リツコが潮風吹く甲板で、無事に帰還したあなたへ微笑みかけた。",
                    bg="bg_wunder_bridge",
                    left_char="misato_q",
                    right_char="ritsuko",
                    focus="left",
                ),
                VNLine(
                    speaker="葛城ミサト（WILLE艦長）",
                    text="本当によくやったわね……ありがとう。私と加持くんが果たせなかった約束まで、あなたが叶えてくれた。",
                    focus="left",
                ),
                VNLine(
                    speaker="赤木リツコ",
                    text="MAGI、全使徒反応の完全消失を確認。今夜は報告書の話はおしまいよ――ミサト、約束していた豪華な焼肉ディナーをご馳走してあげなさい。",
                    focus="right",
                ),
                VNLine(
                    speaker="ナレーション",
                    text="ミサトの晴れやかな笑い声と心地よい海風に包まれ、永き戦いの果てに最も温かな帰路が訪れた。\n【エンディング解放：ミサトEND・帰還の祝勝会】",
                    focus="left",
                    end_scene=True,
                ),
            ],
        )

    # 7. SECRET BERSERK AWAKENING
    if buffs.berserk_triggered_ever and top_val < 5:
        return (
            "ENDING_AWAKENING",
            "隠し暴走END《覚醒・境界の彼方》",
            [
                VNLine(
                    speaker="ナレーション",
                    text="シンクロ率400%の咆哮とともにフォースインパクトの宿命を打ち砕き、マイナス宇宙へ溶けゆく瀬戸際で、あなたは自らの意志だけで現実へ帰還した。",
                    bg="bg_fourth_impact",
                    center_char="misato_q",
                    focus="center",
                ),
                VNLine(
                    speaker="葛城ミサト（WILLE艦長）",
                    text="拘束具も補完計画も超えて戻ってくるなんて……MAGIの記録にすら存在しない、あなただけの奇跡よ。",
                    focus="center",
                ),
                VNLine(
                    speaker="ナレーション",
                    text="神域の境界を越えて還ってきたあなたは、すべての人類に無限の可能性を秘めた未来を取り戻した。\n【エンディング解放：隠し暴走END・覚醒・境界の彼方】",
                    center_char="",
                    focus="none",
                    end_scene=True,
                ),
            ],
        )

    # 8. BALANCED QUAD-UNIT MIRACLE ENDING
    return (
        "ENDING_MIRACLE",
        "全員奇跡END《四機共鳴・さようなら全てのエヴァ》",
        [
            VNLine(
                speaker="ナレーション",
                text="初号機、零号機、弐号機、8号機の四機が共鳴し、第4の使徒からフォースインパクトへと続く永い因果に終止符を打った。",
                bg="cg_finisher_neon_genesis",
                center_char="",
                focus="none",
            ),
            VNLine(
                speaker="葛城ミサト",
                text="おめでとう！ あなたの勇気と絆が、みんなを守り抜いたわ！",
                left_char="asuka",
                right_char="rei",
                center_char="misato",
                focus="center",
            ),
            VNLine(
                speaker="渚カヲル",
                text="おめでとう、シンジくん。君の未来が、いつでも光と音楽に満ちていますように。",
                left_char="kaworu",
                right_char="mari",
                center_char="",
                focus="left",
            ),
            VNLine(
                speaker="真希波・マリ・イラストリアス",
                text="おめでとう、ワンコくん♪ 次に会う時は、エヴァのない平和な世界だよー！",
                focus="right",
            ),
            VNLine(
                speaker="ナレーション",
                text="「おめでとう！」――仲間たちの微笑みと拍手に包まれ、新世紀の幕が静かに開かれる。\n【エンディング解放：全員奇跡END・さようなら全てのエヴァ】",
                left_char="",
                right_char="",
                focus="none",
                end_scene=True,
            ),
        ],
    )


class GalgameScene:
    """Interactive EVA Visual Novel scene with 8 anime portraits, 7 chapters, typewriter text & 2nd-Person toggle [P]."""

    def __init__(
        self,
        chapter_key: str,
        buffs: StoryBuffs,
        assets_dir: Path,
        sound: SoundEngine,
        archive=None,
    ) -> None:
        self.chapter_key = chapter_key
        self.buffs = buffs
        self.sound = sound
        self.archive = archive
        self.lines = get_story_script(chapter_key, buffs)
        self.id_to_idx = {ln.node_id: i for i, ln in enumerate(self.lines) if ln.node_id}

        self.index = 0
        self.elapsed = 0.0
        self.char_reveal = 0.0
        self.reveal_speed = 38.0
        self.auto_mode = False
        self.auto_wait = 0.0
        self.finished = False

        # Active visual state
        self.cur_bg = "bg_eva_cage"
        self.prev_bg: str | None = None
        self.bg_fade = 1.0
        self.left_char = ""
        self.right_char = ""
        self.center_char = ""
        self.char_anim_t = 0.0

        # Choice & Perspective UI state
        self.hovered_choice = -1
        self.choice_rects: list[pygame.Rect] = []
        self.pov_rect = pygame.Rect(WINDOW_WIDTH - 710, 8, 168, 30)
        self.toast_text = ""
        self.toast_timer = 0.0

        # Load all backgrounds (.png or .jpg) & all 8 character portraits!
        self.bgs: dict[str, pygame.Surface] = {}
        self.chars: dict[str, pygame.Surface] = {}
        bg_names = (
            "bg_eva_cage",
            "bg_classroom_sunset",
            "bg_nerv_bridge",
            "bg_tokyo3_dusk",
            "bg_wunder_bridge",
            "bg_fourth_impact",
            "bg_village3",
            "cg_finisher_neon_genesis",
            "cg_finisher_fourth_impact",
        )
        for bg_name in bg_names:
            for ext in (".png", ".jpg"):
                p = assets_dir / f"{bg_name}{ext}"
                if p.exists():
                    self.bgs[bg_name] = pygame.transform.smoothscale(
                        pygame.image.load(str(p)), (WINDOW_WIDTH, WINDOW_HEIGHT)
                    )
                    break

        for ch_name in ("rei", "asuka", "misato", "kaworu", "mari", "gendo", "ritsuko", "kaji", "misato_q", "asuka_q", "rei_q"):
            p = assets_dir / f"char_{ch_name}.png"
            if p.exists():
                self.chars[ch_name] = pygame.image.load(str(p))

        # Fonts
        self.f_xs = load_eva_font(14, serif=False, bold=True)
        self.f_sm = load_eva_font(17, serif=False, bold=True)
        self.f_name = load_eva_font(24, serif=True, bold=True)
        self.f_body = load_eva_font(22, serif=False, bold=False)
        self.f_choice = load_eva_font(19, serif=False, bold=True)

        self._apply_line_state(self.lines[0])

    @property
    def current(self) -> VNLine:
        return self.lines[min(self.index, len(self.lines) - 1)]

    def _format_speaker(self, speaker: str) -> str:
        if speaker == "あなた（第3の少年）":
            return "あなた（第3の少年）" if self.buffs.second_person_mode else "碇シンジ"
        return speaker

    def _format_text(self, text: str, speaker: str) -> str:
        """Apply live JA/ZH translation + dynamic 2nd-person ('あなた'/'你') vs Shinji 3rd-person voicing!"""
        txt = tr(text)
        if self.buffs.second_person_mode or speaker != "ナレーション":
            return txt
        if get_lang() == "zh":
            return txt.replace("你", "真嗣")
        return txt.replace("あなた", "シンジ")

    def _apply_line_state(self, ln: VNLine) -> None:
        self.char_reveal = 0.0
        self.auto_wait = 0.0
        if ln.bg is not None and ln.bg != self.cur_bg:
            self.prev_bg = self.cur_bg
            self.cur_bg = ln.bg
            self.bg_fade = 0.0
            if self.archive:
                self.archive.unlock_cg(ln.bg)
        elif ln.bg and self.archive:
            self.archive.unlock_cg(ln.bg)
        changed_char = False
        if ln.left_char is not None and ln.left_char != self.left_char:
            self.left_char = ln.left_char
            changed_char = True
        if ln.right_char is not None and ln.right_char != self.right_char:
            self.right_char = ln.right_char
            changed_char = True
        if ln.center_char is not None and ln.center_char != self.center_char:
            self.center_char = ln.center_char
            changed_char = True
        if changed_char:
            self.char_anim_t = 0.0
        if ln.sfx:
            self.sound.play(ln.sfx, 0.2)

    def _cur_display_text(self) -> str:
        return self._format_text(self.current.text, self.current.speaker)

    def _is_text_complete(self) -> bool:
        return self.char_reveal >= len(self._cur_display_text())

    def _advance(self) -> None:
        ln = self.current
        full_len = len(self._cur_display_text())
        if not self._is_text_complete():
            self.char_reveal = float(full_len)
            return
        if ln.choices:
            return
        if ln.end_scene:
            self.finished = True
            return
        if ln.jump_to and ln.jump_to in self.id_to_idx:
            self.index = self.id_to_idx[ln.jump_to]
        else:
            self.index += 1
            if self.index >= len(self.lines):
                self.finished = True
                return
        self._apply_line_state(self.current)

    def select_choice(self, idx: int) -> None:
        ln = self.current
        if not ln.choices or idx < 0 or idx >= len(ln.choices):
            return
        opt = ln.choices[idx]
        self.buffs.rei_bond += opt.rei_delta
        self.buffs.asuka_bond += opt.asuka_delta
        self.buffs.misato_bond += opt.misato_delta
        self.buffs.kaworu_bond += opt.kaworu_delta
        self.buffs.mari_bond += opt.mari_delta
        self.buffs.sync_bonus += opt.sync_delta
        if opt.decision_tag:
            self.buffs.decisions.append(opt.decision_tag)
        if opt.toast:
            self.toast_text = opt.toast
            self.toast_timer = 3.0
        self.sound.play("vn_choice", 0.05)

        if opt.next_id and opt.next_id in self.id_to_idx:
            self.index = self.id_to_idx[opt.next_id]
        else:
            self.index += 1
        if self.index >= len(self.lines):
            self.finished = True
        else:
            self._apply_line_state(self.current)

    def toggle_perspective(self) -> None:
        self.buffs.second_person_mode = not self.buffs.second_person_mode
        self.sound.play("vn_choice", 0.05)
        self.toast_text = (
            "視点切替：二人称没入モード「あなた」"
            if self.buffs.second_person_mode
            else "視点切替：原作キャラクター視点「碇シンジ」"
        )
        self.toast_timer = 2.4

    def handle_event(self, event: pygame.event.Event) -> None:
        if self.finished:
            return
        if event.type == pygame.MOUSEMOTION:
            mx, my = event.pos
            self.hovered_choice = -1
            for i, rect in enumerate(self.choice_rects):
                if rect.collidepoint(mx, my):
                    self.hovered_choice = i
                    break
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            mx, my = event.pos
            if self.pov_rect.collidepoint(mx, my):
                self.toggle_perspective()
                return
            if self.current.choices and self._is_text_complete():
                for i, rect in enumerate(self.choice_rects):
                    if rect.collidepoint(mx, my):
                        self.select_choice(i)
                        return
            else:
                self._advance()
        elif event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_SPACE, pygame.K_RETURN):
                if not self.current.choices or not self._is_text_complete():
                    self._advance()
            elif event.key == pygame.K_p:
                self.toggle_perspective()
            elif event.key == pygame.K_1 and self.current.choices:
                self.select_choice(0)
            elif event.key == pygame.K_2 and self.current.choices:
                self.select_choice(1)
            elif event.key == pygame.K_3 and self.current.choices:
                self.select_choice(2)
            elif event.key == pygame.K_a:
                self.auto_mode = not self.auto_mode
            elif event.key == pygame.K_s:
                if not self.current.choices:
                    self.char_reveal = float(len(self._cur_display_text()))
                    self._advance()

    def update(self, dt: float) -> None:
        dt = min(dt, 0.05)
        self.elapsed += dt
        self.bg_fade = min(1.0, self.bg_fade + dt * 2.4)
        self.char_anim_t = min(1.0, self.char_anim_t + dt * 3.5)
        if self.toast_timer > 0.0:
            self.toast_timer = max(0.0, self.toast_timer - dt)

        prev_n = int(self.char_reveal)
        full_len = len(self._cur_display_text())
        if not self._is_text_complete():
            self.char_reveal = min(float(full_len), self.char_reveal + self.reveal_speed * dt)
            if int(self.char_reveal) > prev_n and int(self.char_reveal) % 3 == 0:
                self.sound.play("vn_blip", 0.05)
        elif self.auto_mode and not self.current.choices:
            self.auto_wait += dt
            if self.auto_wait >= 2.2:
                self._advance()

    def _draw_portrait(self, surf: pygame.Surface, key: str, x_center: int, active: bool) -> None:
        if not key or key not in self.chars:
            return
        sprite = self.chars[key]
        ease = 1.0 - (1.0 - self.char_anim_t) ** 3
        bob = math.sin(self.elapsed * 2.2 + x_center * 0.01) * 3.5
        y_top = WINDOW_HEIGHT - sprite.get_height() + 26 + int((1.0 - ease) * 38 + bob)
        x_left = x_center - sprite.get_width() // 2

        if active:
            surf.blit(sprite, (x_left, y_top))
        else:
            dimmed = sprite.copy()
            dimmed.fill((145, 140, 155, 255), special_flags=pygame.BLEND_RGBA_MULT)
            surf.blit(dimmed, (x_left, y_top))

    def _wrap_text(self, text: str, font: pygame.font.Font, max_w: int) -> list[str]:
        lines: list[str] = []
        for para in text.split("\n"):
            cur = ""
            for ch in para:
                test = cur + ch
                if font.size(test)[0] > max_w and cur:
                    lines.append(cur)
                    cur = ch
                else:
                    cur = test
            if cur:
                lines.append(cur)
        return lines

    def render(self, surf: pygame.Surface) -> None:
        w, h = WINDOW_WIDTH, WINDOW_HEIGHT
        surf.fill((10, 8, 16, 255))

        # 1. Background CG with smooth cross-fade
        if self.prev_bg and self.prev_bg in self.bgs and self.bg_fade < 1.0:
            surf.blit(self.bgs[self.prev_bg], (0, 0))
        if self.cur_bg in self.bgs:
            bg_img = self.bgs[self.cur_bg]
            if self.bg_fade < 1.0:
                tmp = bg_img.copy()
                tmp.set_alpha(int(self.bg_fade * 255))
                surf.blit(tmp, (0, 0))
            else:
                surf.blit(bg_img, (0, 0))

        vignette = pygame.Surface((w, h), pygame.SRCALPHA)
        pygame.draw.rect(vignette, (10, 6, 16, 72), (0, 0, w, 58))
        pygame.draw.rect(vignette, (10, 6, 16, 118), (0, h - 220, w, 220))
        surf.blit(vignette, (0, 0))

        # 2. Character Portraits
        ln = self.current
        self._draw_portrait(surf, self.left_char, 215, active=(ln.focus == "left"))
        self._draw_portrait(surf, self.right_char, w - 215, active=(ln.focus == "right"))
        self._draw_portrait(surf, self.center_char, w // 2, active=(ln.focus in ("center", "none")))

        # 3. Top EVA Chapter, 2nd-Person Perspective Pill & 5-Character Bond Telemetry Strip
        pygame.draw.rect(surf, (12, 8, 18, 205), (0, 0, w, 46))
        pygame.draw.line(surf, HUD_AMBER, (0, 46), (w, 46), 2)
        chap_labels = {
            "prologue": "PROLOGUE // 第壱話・使徒、襲来",
            "intermission_1": "ACT I // 第3新東京市の黄昏 & ヤシマ作戦",
            "intermission_2_bardiel": "ACT II // スイカ畑の約束 & 侵食参号機",
            "intermission_3_zeruel": "ACT III // ジオフロント強襲 & ロンギヌスの槍",
            "intermission_4_q_wunder": "ACT IV (Q) // 14年後のヴンダーと連弾の記憶",
            "intermission_5_fourth_impact": "ACT V // フォースインパクト・ガフの扉",
            "intermission_6_anti_universe": "FINAL ACT // 第3村の日々 & マイナス宇宙決戦",
            "ending": "EPILOGUE // NEON GENESIS 終劇",
        }
        surf.blit(self.f_sm.render(chap_labels.get(self.chapter_key, "EVA STORY"), True, HUD_AMBER_BRIGHT), (20, 11))

        # Clickable [P] Second-Person Perspective Toggle Pill!
        pov_col = HUD_GREEN if self.buffs.second_person_mode else HUD_CYAN
        pov_txt = "[P] 二人称(あなた)" if self.buffs.second_person_mode else "[P] 原作(シンジ)"
        bond_txt = (
            f"レイ:{self.buffs.rei_bond} アスカ:{self.buffs.asuka_bond} ミサト:{self.buffs.misato_bond} "
            f"カヲル:{self.buffs.kaworu_bond} マリ:{self.buffs.mari_bond} | [A]自動:{'ON' if self.auto_mode else 'OFF'} [S]早送"
        )
        bt = self.f_xs.render(bond_txt, True, HUD_WHITE)
        bt_x = w - bt.get_width() - 18
        self.pov_rect = pygame.Rect(bt_x - 182, 8, 168, 30)
        pygame.draw.rect(surf, (18, 34, 24, 225) if self.buffs.second_person_mode else (16, 26, 44, 225), self.pov_rect)
        pygame.draw.rect(surf, pov_col, self.pov_rect, 2)
        ps = self.f_xs.render(pov_txt, True, pov_col)
        surf.blit(ps, (self.pov_rect.centerx - ps.get_width() // 2, self.pov_rect.y + 6))
        surf.blit(bt, (bt_x, 14))

        # 4. Floating Bond / Buff Toast Notification
        if self.toast_timer > 0.0 and self.toast_text:
            t_surf = self.f_sm.render(f"[+] {self.toast_text}", True, HUD_GREEN)
            tw = t_surf.get_width() + 44
            tx = w // 2 - tw // 2
            ty = 64
            pygame.draw.rect(surf, (14, 24, 18, 225), (tx, ty, tw, 40))
            pygame.draw.rect(surf, HUD_GREEN, (tx, ty, tw, 40), 2)
            surf.blit(t_surf, (tx + 22, ty + 8))

        # 5. Interactive Galgame Branching Choices
        self.choice_rects = []
        if ln.choices and self._is_text_complete():
            cw, ch = 710, 62
            cx = w // 2 - cw // 2
            start_y = 262 if len(ln.choices) == 3 else 305
            for i, opt in enumerate(ln.choices):
                rect = pygame.Rect(cx, start_y + i * (ch + 12), cw, ch)
                self.choice_rects.append(rect)
                hovered = (i == self.hovered_choice)
                bg_col = (56, 22, 16, 236) if hovered else (16, 12, 24, 218)
                bd_col = HUD_AMBER_BRIGHT if hovered else HUD_AMBER
                pygame.draw.rect(surf, bg_col, rect)
                pygame.draw.rect(surf, bd_col, rect, 3 if hovered else 2)
                draw_hex_polygon(surf, rect.x + 32, rect.centery, 17, bd_col, 2)
                num_s = self.f_sm.render(str(i + 1), True, HUD_AMBER_BRIGHT)
                surf.blit(num_s, (rect.x + 32 - num_s.get_width() // 2, rect.centery - num_s.get_height() // 2))

                lbl_s = self.f_choice.render(opt.label, True, HUD_WHITE)
                hint_s = self.f_xs.render(opt.sub_hint, True, HUD_CYAN if hovered else HUD_AMBER_BRIGHT)
                surf.blit(lbl_s, (rect.x + 62, rect.y + 8))
                surf.blit(hint_s, (rect.x + 62, rect.y + 36))

        # 6. Iconic NERV Glass Dialogue Box at Bottom
        box_rect = pygame.Rect(56, h - 196, w - 112, 168)
        pygame.draw.rect(surf, (12, 10, 20, 226), box_rect)
        sp_col = SPEAKER_COLORS.get(ln.speaker, HUD_AMBER_BRIGHT)
        pygame.draw.rect(surf, sp_col, box_rect, 2)
        pygame.draw.rect(surf, sp_col, (box_rect.x, box_rect.y, 10, box_rect.h))

        # Speaker Nameplate tab
        disp_speaker = self._format_speaker(ln.speaker)
        name_surf = self.f_name.render(disp_speaker, True, sp_col)
        tab_w = max(180, name_surf.get_width() + 44)
        tab_rect = pygame.Rect(box_rect.x, box_rect.y - 42, tab_w, 42)
        pygame.draw.rect(surf, (16, 12, 24, 242), tab_rect)
        pygame.draw.rect(surf, sp_col, tab_rect, 2)
        surf.blit(name_surf, (tab_rect.x + 20, tab_rect.y + 7))

        # Typewriter dialogue text
        full_txt = self._cur_display_text()
        visible_text = full_txt[: int(self.char_reveal)]
        wrapped = self._wrap_text(visible_text, self.f_body, box_rect.w - 64)
        for i, line_str in enumerate(wrapped[:4]):
            surf.blit(self.f_body.render(line_str, True, HUD_WHITE), (box_rect.x + 34, box_rect.y + 22 + i * 33))

        if self._is_text_complete() and not ln.choices:
            if int(self.elapsed * 3.5) % 2 == 0:
                nxt = self.f_xs.render(">> CLICK / SPACE 次へ", True, HUD_AMBER_BRIGHT)
                surf.blit(nxt, (box_rect.right - nxt.get_width() - 22, box_rect.bottom - 28))
        elif ln.choices and self._is_text_complete():
            prm = self.f_xs.render("選択肢を選んでください（クリック または 1 / 2 / 3）", True, HUD_AMBER_BRIGHT)
            surf.blit(prm, (box_rect.right - prm.get_width() - 22, box_rect.bottom - 28))
