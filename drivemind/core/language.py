"""Conservative local command grammar shared by fast and developer paths."""

import re

from drivemind.contracts import Condition, Plan, Step
from drivemind.language.clause_split import split_clauses
from drivemind.language.cntime import cn_int
from drivemind.language.deferred_condition import defers_to_later
from drivemind.language.polarity import is_negated_directive, is_withdrawn_directive
from drivemind.language.question_shape import is_non_directive_question
from drivemind.language.reported_speech import is_reported_speech

NUM = r"[0-9]{1,3}|[零〇一二两三四五六七八九十]{1,4}"
SET_TEMP = re.compile(rf"(?:将|把)?(?:主驾(?:驶)?(?:的)?)?(?:空调(?:温度)?|温度)(?:设为|设置为|调到|调至|设到)\s*(?P<n>{NUM})(?:度|℃|°C)?")
DELTA = re.compile(rf"(?:(?:主驾(?:驶)?(?:的)?)?(?:空调(?:温度)?|温度))?(?:再|调|再调)?(?P<d>升高|降低|高|低|升|降)\s*(?P<n>{NUM})(?:摄氏)?度")
SET_VOLUME = re.compile(rf"(?:将|把)?音量(?:调到|调至|设为|设置为)\s*(?P<n>{NUM})\s*(?:%|％)?")
WEATHER = re.compile(r"(?:先)?(?:查(?:看|询|一下)?|看看)?\s*(?P<city>[\u4e00-\u9fff]{2,12}?)(?:市)?(?:的)?(?:当前)?天气(?:怎么样|如何)?")
CONDITION = re.compile(r"(?:如果|若|要是)(?P<neg>不)?(?P<kind>下雨|下雪|晴天|多云)(?:的话)?(?:就|则)?(?P<action>.+)")
WEATHER_WORDS = {"下雨": "rain", "下雪": "snow", "晴天": "clear", "多云": "cloudy"}


def clean(text: str) -> str:
    text = text.strip().rstrip("。！!？?").strip()
    return re.sub(r"^(?:请|帮我|麻烦你)\s*", "", text).strip()


def blocked(text: str) -> bool:
    return (is_negated_directive(text) or is_withdrawn_directive(text) or is_reported_speech(text)
            or defers_to_later(text) or is_non_directive_question(text))


def number(text: str) -> int:
    value = int(text) if text.isascii() else cn_int(text)
    if value is None:
        raise ValueError("Unsupported number.")
    return value


def vehicle_command(text: str) -> tuple[str, dict] | None:
    if match := SET_TEMP.fullmatch(text):
        return "temperature_set", {"value": number(match["n"])}
    if match := DELTA.fullmatch(text):
        sign = -1 if match["d"] in {"低", "降", "降低"} else 1
        return "temperature_set", {"delta": sign * number(match["n"])}
    if match := SET_VOLUME.fullmatch(text):
        return "volume_set", {"value": number(match["n"])}
    if re.fullmatch(r"(?:打开|开启|切换到|启用)(?:空调)?除湿(?:模式)?", text):
        return "climate_mode", {"mode": "dry"}
    if re.fullmatch(r"(?:打开|开启|切换到|启用)(?:空调)?(?:通风|换风)(?:模式)?", text):
        return "climate_mode", {"mode": "fan"}
    if re.fullmatch(r"(?:查看|查询)?(?:车辆状态|当前温度|当前音量|空调温度)", text):
        return "vehicle_status", {}
    return None


def command(text: str) -> tuple[str, dict] | None:
    if direct := vehicle_command(text):
        return direct
    if match := WEATHER.fullmatch(text):
        return "weather_lookup", {"city": match["city"]}
    if re.fullmatch(r"(?:播放|放|来点|继续播放)(?:一首|点)?(?:音乐|歌曲)", text):
        return "music_playback", {"action": "play"}
    if re.fullmatch(r"(?:暂停|停止)(?:播放)?(?:音乐|歌曲)", text):
        return "music_playback", {"action": "pause"}
    if re.fullmatch(r"(?:我)?(?:觉得|感觉)?(?:有点|太)?冷(?:了)?", text):
        return "temperature_set", {"delta": 1}
    if re.fullmatch(r"(?:车里|车内|我)?(?:觉得|感觉)?(?:有点|太)?闷(?:了)?", text):
        return "climate_mode", {"mode": "fan"}
    return None


def fast_plan(query: str) -> Plan | None:
    text = clean(query)
    try:
        if blocked(text) or not (proposal := vehicle_command(text)):
            return None
    except ValueError:
        return None
    tool, arguments = proposal
    return Plan(steps=(Step(id="s1", tool=tool, arguments=arguments),))


def local_plan(query: str) -> Plan:
    """Parse bounded developer commands and typed weather branches."""
    if is_reported_speech(query) or is_withdrawn_directive(query):
        return Plan()
    query = re.sub(r"([^，,；;])\s*再(?=(?:查询|查看|把|播放|暂停|开启|打开))", r"\1，然后", query)
    clauses = split_clauses(query.replace("；", "，").replace(";", "，"))
    if len(clauses) > 8:
        return Plan()
    latest_weather = None
    last_condition = None
    steps = []
    for raw in clauses:
        text = re.sub(r"^先\s*", "", clean(raw))
        condition = None
        if match := CONDITION.fullmatch(text):
            if latest_weather is None:
                return Plan()
            condition = Condition(step_id=latest_weather, is_weather=WEATHER_WORDS[match["kind"]],
                                  negate=bool(match["neg"]))
            text = clean(match["action"])
            last_condition = condition
        elif text.startswith("否则"):
            if last_condition is None:
                return Plan()
            condition = last_condition.model_copy(update={"negate": not last_condition.negate})
            text = clean(text.removeprefix("否则"))
        elif last_condition is not None:
            if not text.startswith("无论如何"):
                return Plan()
            text = clean(text.removeprefix("无论如何"))
            last_condition = None
        if blocked(text):
            return Plan()
        try:
            proposal = command(text)
        except ValueError:
            return Plan()
        if proposal is None:
            return Plan()
        tool, arguments = proposal
        step_id = f"s{len(steps) + 1}"
        if tool == "weather_lookup":
            latest_weather = step_id
        steps.append(Step(id=step_id, tool=tool, arguments=arguments, condition=condition))
    return Plan(steps=tuple(steps))
