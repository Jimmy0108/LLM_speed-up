"""Ornith-1.5-9B v6 導航地點抽取的 prompt 建構與解析。

與 for_jetson/eval_jetson.py 的訓練格式保持一致；差別只在這裡把
「規則 + few-shot」放進 ChatML 的 system message，讓 llama.cpp 能在
最後一則 user 前建立 checkpoint、重用固定前綴。
"""

from __future__ import annotations

RAW_RULES_ZH = (
    "任務：從路線描述中抽取所有地點，依實際通行順序輸出。\n"
    "格式：以逗號分隔的單行清單。\n"
    "規則：\n"
    "1. 順序以實際通行為準，不是文字出現順序。\n"
    "2. 被否定或需避開的地點不輸出。\n"
    "3. 移動方式（走路、開車、上樓）不算地點。\n"
    "4. 保留原文用詞，不翻譯、不改寫。\n"
    "5. 沒有地點時只輸出（無）。\n"
)
RAW_RULES_EN = (
    "Task: extract all places from the route description in actual travel order.\n"
    "Format: a single comma-separated line.\n"
    "Rules:\n"
    "1. Order follows actual travel, not text appearance.\n"
    "2. Skip negated or avoided places.\n"
    "3. Movement methods (walking, driving, going up) are not places.\n"
    "4. Keep original wording, do not translate.\n"
    "5. If there is no place, output only (none).\n"
)
RAW_RULES_LITE_ZH = (
    "抽取路線中的所有地點，依實際通行順序以逗號分隔輸出。"
    "被否定或避開的地點不輸出；沒有地點時輸出（無）。\n"
)
RAW_RULES_LITE_EN = (
    "Extract all places in actual travel order, comma separated. "
    "Skip negated or avoided places; output (none) if there is no place.\n"
)

RAW_SHOTS_ZH = [
    ("從值班室到機車棚，途中經過茶水吧", "值班室,茶水吧,機車棚"),
    ("從會議室D到閱覽室，不要經過儲藏櫃", "會議室D,閱覽室"),
    ("從3樓機房通道到8樓觀景台，中間經過5樓茶水吧", "3樓機房通道,5樓茶水吧,8樓觀景台"),
    ("先到收發室，再去樓梯間，最後到頂樓陽台", "收發室,樓梯間,頂樓陽台"),
    ("從攝影棚到器材庫", "攝影棚,器材庫"),
    ("現在幾點？", "（無）"),
]
RAW_SHOTS_MIX = [
    ("從 parking 區到會議室D，途中經過 茶水吧", "parking 區,茶水吧,會議室D"),
    ("先到 mailroom，再去樓梯間", "mailroom,樓梯間"),
]
RAW_SHOTS_EN = [
    ("From the mailroom to the rooftop, passing the tea bar", "mailroom,tea bar,rooftop"),
    ("From the file room to meeting room D, avoid the storage cabinet", "file room,meeting room D"),
    ("First the guard post, then the loading dock, finally the warehouse", "guard post,loading dock,warehouse"),
    ("What time is it?", "(none)"),
]

SHOT_PRIORITY_ZH = [1, 5, 0, 3, 2, 4]
SHOT_PRIORITY_EN = [1, 3, 0, 2]
SHOT_PRIORITY_MIX = [0, 1]

EMPTY_TOKENS = frozenset({"（無）", "(none)", "無", ""})


def is_english(text: str) -> bool:
    letters = sum(c.isascii() and c.isalpha() for c in text)
    cjk = sum("\u4e00" <= c <= "\u9fff" for c in text)
    return letters > cjk


def is_mixed(text: str) -> bool:
    letters = sum(c.isascii() and c.isalpha() for c in text)
    cjk = sum("\u4e00" <= c <= "\u9fff" for c in text)
    return letters >= 2 and cjk > 0 and letters <= cjk * 2


def detect_lang(text: str) -> str:
    if is_english(text):
        return "en"
    if is_mixed(text):
        return "mixed"
    return "zh"


def _pick(shots: list, priority: list[int], n: int | None) -> list:
    if n is None:
        return list(shots)
    n = max(0, int(n))
    return [shots[i] for i in priority[:n] if i < len(shots)]


def build_system_prompt(user: str, shots: int | None = None,
                        rules_mode: str = "auto") -> tuple[str, str]:
    """回傳 (system_prompt, lang)。system_prompt 不含最後的 user 文字。"""
    lang = detect_lang(user)
    if rules_mode == "auto":
        if lang == "en":
            mode = "lite"
        elif lang == "mixed":
            mode = "full"
        else:
            mode = "none"
    else:
        mode = rules_mode

    if lang == "en":
        group, prio = RAW_SHOTS_EN, SHOT_PRIORITY_EN
        rules = RAW_RULES_EN if mode == "full" else (RAW_RULES_LITE_EN if mode == "lite" else "")
    elif lang == "mixed":
        group, prio = RAW_SHOTS_ZH[:4] + RAW_SHOTS_MIX, SHOT_PRIORITY_MIX
        rules = RAW_RULES_ZH if mode == "full" else (RAW_RULES_LITE_ZH if mode == "lite" else "")
    else:
        group, prio = RAW_SHOTS_ZH, SHOT_PRIORITY_ZH
        rules = RAW_RULES_ZH if mode == "full" else (RAW_RULES_LITE_ZH if mode == "lite" else "")

    picked = _pick(group, prio, shots)
    body = "\n".join(f"{q}\n{a}" for q, a in picked)
    if rules:
        system = f"{rules}\n{body}" if body else rules
    else:
        system = body
    return system.rstrip("\n"), lang


def build_messages(user: str, shots: int | None = None,
                   rules_mode: str = "auto") -> tuple[list[dict], str]:
    """回傳 (OpenAI messages, lang)。system 固定、user 才是變動尾段。"""
    system, lang = build_system_prompt(user, shots=shots, rules_mode=rules_mode)
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ], lang


def parse_places(raw: str) -> list[str]:
    """把模型輸出切成地名清單（去空白、轉小寫、丟掉「無」）。"""
    out: list[str] = []
    for part in (raw or "").replace("，", ",").split(","):
        tok = part.strip().lower()
        if tok and tok not in EMPTY_TOKENS:
            out.append(tok)
    return out
