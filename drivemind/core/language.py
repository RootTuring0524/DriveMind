"""Conservative local command grammar shared by fast and developer paths."""

import re

from drivemind.contracts import Condition, Plan, Step
from drivemind.language.clause_split import split_clauses
from drivemind.language.cntime import cn_int
from drivemind.language.deferred_condition import defers_to_later
from drivemind.language.polarity import is_negated_directive, is_withdrawn_directive
from drivemind.language.question_shape import is_non_directive_question
from drivemind.language.reported_speech import is_reported_speech
from .memory import EARLIEST, RECALL, speaker_filter, topic_set
from .routing import PREFERENCE_NOTE

NUM = r"[0-9]{1,3}|[零〇一二两三四五六七八九十]{1,4}"
SET_TEMP = re.compile(rf"(?:将|把)?(?:主驾(?:驶)?(?:的)?)?(?:空调(?:温度)?|温度)(?:设为|设置为|调到|调至|调成|设到|设置到|定在)\s*(?P<n>{NUM})(?:度|℃|°C)?")
DELTA = re.compile(rf"(?:(?:主驾(?:驶)?(?:的)?)?(?:空调(?:温度)?|温度))?(?:再)?(?:往)?(?:调)?(?P<d>升高|降低|调高|调低|上调|下调|高|低|升|降|上|下)\s*(?P<n>{NUM})(?:摄氏)?度")
SET_VOLUME = re.compile(rf"(?:将|把)?音量(?:调到|调至|调成|设为|设置为|定在)\s*(?P<n>{NUM})\s*(?:%|％)?")
VEHICLE_READ = re.compile(
    r"(?:查看|查询|问一下|问)?\s*(?:车辆状态|"
    r"(?:当前|现在|此刻)?(?:(?:主驾(?:驶)?的?)?(?:空调)?温度|(?:座舱)?音量)"
    r"(?:当前|现在|此刻)?(?:是?(?:多少|几度|多大))?)(?:吗|呢)?"
)
WEATHER = re.compile(r"(?:先)?(?:查(?:看|询|一下)?|看看)?\s*(?P<city>[\u4e00-\u9fff]{2,12}?)(?:市)?(?:的)?(?:当前)?天气(?:怎么样|如何)?")
CONDITION = re.compile(r"(?:如果|若|要是)(?P<neg>不)?(?P<kind>下雨|下雪|晴天|多云)(?:的话)?(?:就|则)?(?P<action>.+)")
CONDITIONAL_LEAD = re.compile(r"^(?:如果|要是|假如|假设|倘若|只要|除非|一旦|若(?=.*(?:下雨|下雪|晴天|多云)$))")
WEATHER_QUESTION = re.compile(r"(?P<city>[\u4e00-\u9fff]{2,12}?)(?:市)?(?:现在|今天|当前)?(?:会|在)?(?:不会|有没|有没有)?(?:下雨|下雪|多云|是晴天)(?:吗|么|不)?")
RECOVERY = re.compile(r"(?:帮我)?(?:(?P<redo>重做|恢复(?:刚才|上次)?撤销的)|(?:撤销|取消刚才的|恢复到?之前的|恢复到?上一次的))(?:刚才(?:的)?|上次(?:的)?|上一步(?:的)?)?(?P<field>温度|空调温度|音量|空调模式|通风|音乐|播放)?(?:调整|变更|操作|设置)?")
RECOVERY_FIELDS = {"温度": "temperature_c", "空调温度": "temperature_c", "音量": "volume",
                   "空调模式": "climate", "通风": "climate", "音乐": "playing", "播放": "playing"}
WEATHER_FOLLOWUP = re.compile(r"(?:再查(?:一下)?|看看|查询)?(?:那里|那边|上次那个城市|刚才那个城市)(?:的)?天气(?:如何|怎么样)?")
WEATHER_HISTORY = re.compile(r"(?=.*(?:刚才|之前|上次|先前))(?=.*(?:查|看|问))(?=.*天气).*?(?:哪个城市|哪里|哪儿)(?:的?天气)?")
THIRST = re.compile(
    r"(?:我)?(?:觉得|感觉)?(?:(?:嗓子|喉咙|嘴巴)(?:有点儿?|有些|很|太|挺)?干"
    r"|(?:有点儿?|有些|很|太|挺)?(?:口干(?:舌燥)?|渴))(?:了|啊)?"
)
NOISE = re.compile(r"(?:还是|仍然|依然)?(?:车(?:里|内)(?:的)?\s*)?(?:(?P<explicit>音乐|音量|喇叭)\s*)?(?:有点儿?|太|好|很|挺)(?:吵|响|大声)(?:了|啊)?")
COMFORT_PREFIX = (
    r"(?:(?:车里|车内|座舱(?:里|内)?|空调(?:吹得)?)\s*)?(?:我\s*)?"
    r"(?:(?:觉得|感觉)\s*)?(?:(?:还是|仍然|依然)\s*)?"
)
COMFORT_DEGREE = r"(?:有点儿?|有些|稍微|太|好|挺|很)?"
COLD = re.compile(rf"{COMFORT_PREFIX}{COMFORT_DEGREE}(?:冷|凉|冻得?慌)(?:了|啊)?")
HOT = re.compile(rf"{COMFORT_PREFIX}{COMFORT_DEGREE}(?:热|热得慌)(?:了|啊)?")
STUFFY = re.compile(rf"{COMFORT_PREFIX}{COMFORT_DEGREE}(?:闷|不透气)(?:了|啊)?")
RECALL_ACTION = re.compile(r"(?:调到|设置|改成|重新|再次|再查|播放|暂停|开启|关闭|重做|撤销)")
WEATHER_WORDS = {"下雨": "rain", "下雪": "snow", "晴天": "clear", "多云": "cloudy"}
REQUEST_PREFIX = re.compile(r"^(?:(?:请|帮我|给我|麻烦你|能不能帮我|可以帮我)\s*)+")
VEHICLE_WRITES = {"temperature_set", "volume_set", "volume_adjust", "climate_mode", "vehicle_recovery"}
CONFIRM_WRITE = "你是想执行这项车控操作吗？请明确告诉我。"


def clean(text: str) -> str:
    text = text.strip().rstrip("。！!？?").strip()
    return REQUEST_PREFIX.sub("", text).strip()


def needs_write_confirmation(query: str, tool: str) -> bool:
    return (tool in VEHICLE_WRITES and query.rstrip("。！! \t\r\n").endswith(("？", "?"))
            and not REQUEST_PREFIX.match(query.lstrip()))


def blocked(text: str) -> bool:
    return (is_negated_directive(text) or is_withdrawn_directive(text) or is_reported_speech(text)
            or defers_to_later(text) or is_non_directive_question(text))


def number(text: str) -> int:
    value = int(text) if text.isascii() else cn_int(text)
    if value is None:
        raise ValueError("Unsupported number.")
    return value


def vehicle_command(text: str) -> tuple[str, dict] | None:
    if match := RECOVERY.fullmatch(text):
        arguments = {"action": "redo" if match["redo"] else "undo"}
        if match["field"]:
            arguments["field"] = RECOVERY_FIELDS[match["field"]]
        return "vehicle_recovery", arguments
    if match := SET_TEMP.fullmatch(text):
        return "temperature_set", {"value": number(match["n"])}
    if match := DELTA.fullmatch(text):
        if match["d"] in {"高", "低", "上", "下"} and match.start("d") == 0:
            return None
        sign = -1 if match["d"] in {"低", "降", "降低", "调低", "下", "下调"} else 1
        return "temperature_set", {"delta": sign * number(match["n"])}
    if match := SET_VOLUME.fullmatch(text):
        return "volume_set", {"value": number(match["n"])}
    if re.fullmatch(r"(?:打开|开启|切换到|启用)(?:空调)?除湿(?:模式)?", text):
        return "climate_mode", {"mode": "dry"}
    if re.fullmatch(r"(?:打开|开启|切换到|启用)(?:空调)?(?:通风|换风)(?:模式)?", text):
        return "climate_mode", {"mode": "fan"}
    if VEHICLE_READ.fullmatch(text):
        return "vehicle_status", {}
    return None


def comfort_command(text: str) -> tuple[str, dict] | None:
    if COLD.fullmatch(text):
        return "temperature_set", {"delta": 1}
    if HOT.fullmatch(text):
        return "temperature_set", {"delta": -1}
    if STUFFY.fullmatch(text):
        return "climate_mode", {"mode": "fan"}
    return None


def command(text: str) -> tuple[str, dict] | None:
    if direct := vehicle_command(text):
        return direct
    if match := WEATHER.fullmatch(text) or WEATHER_QUESTION.fullmatch(text):
        return "weather_lookup", {"city": match["city"]}
    if re.fullmatch(r"(?:播放|放|来点|继续播放)(?:一首|几首|点)?(?:音乐|歌曲|歌)", text):
        return "music_playback", {"action": "play"}
    if re.fullmatch(r"(?:暂停|停止)(?:播放)?(?:音乐|歌曲)", text):
        return "music_playback", {"action": "pause"}
    return comfort_command(text)


def fast_plan(query: str) -> Plan | None:
    text = clean(query)
    try:
        proposal = vehicle_command(text)
        if not proposal:
            return None
    except ValueError:
        return None
    tool, arguments = proposal
    if tool not in {"vehicle_status", "vehicle_recovery"} and blocked(text):
        return None
    if needs_write_confirmation(query, tool):
        return Plan(message=CONFIRM_WRITE)
    return Plan(steps=(Step(id="s1", tool=tool, arguments=arguments),))


def action_clauses(query: str) -> list[str]:
    query = re.sub(r"([^，,；;后\s])\s*再(?=(?:查询|查看|把|播放|暂停|开启|打开))", r"\1，然后", query)
    return split_clauses(query.replace("；", "，").replace(";", "，"))


def local_plan(query: str) -> Plan:
    """Parse bounded developer commands and typed weather branches."""
    if is_reported_speech(query) or (is_withdrawn_directive(query) and not RECOVERY.fullmatch(clean(query))):
        return Plan()
    clauses = action_clauses(query)
    if len(clauses) > 8:
        return Plan()
    latest_weather = None
    last_condition = None
    steps = []
    for raw in clauses:
        if PREFERENCE_NOTE.fullmatch(clean(raw)):
            continue
        text = re.sub(r"^先\s*", "", clean(raw))
        condition = None
        requires = ()
        if match := re.fullmatch(r"(?:等)?(?:查询|查找|执行|完成)?成功(?:之)?后(?:再|就)?(.+)", text):
            if not steps:
                return Plan()
            requires = (steps[-1].id,)
            text = clean(match[1])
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
        elif CONDITIONAL_LEAD.match(text):
            # An unsupported antecedent is not a city or an unconditional action.
            return Plan(message="请明确天气条件以及满足条件时要执行的操作。")
        elif last_condition is not None:
            if not text.startswith("无论如何"):
                return Plan()
            text = clean(text.removeprefix("无论如何"))
            last_condition = None
        if condition is not None and is_negated_directive(text):
            continue
        if blocked(text) and not (WEATHER_QUESTION.fullmatch(text) or RECOVERY.fullmatch(text)
                                  or VEHICLE_READ.fullmatch(text)):
            return Plan()
        try:
            proposal = command(text)
        except ValueError:
            return Plan()
        if proposal is None:
            return Plan()
        tool, arguments = proposal
        if needs_write_confirmation(raw, tool):
            return Plan(message=CONFIRM_WRITE)
        step_id = f"s{len(steps) + 1}"
        if tool == "weather_lookup":
            latest_weather = step_id
        steps.append(Step(id=step_id, tool=tool, arguments=arguments, condition=condition, requires=requires))
    return Plan(steps=tuple(steps))


def local_dialogue(query: str, speaker: str, history: list[dict]) -> Plan | None:
    text = clean(query)
    subject = speaker_filter(text)
    if subject is None and "我" in text:
        subject = speaker
    candidates = sorted(
        (turn for turn in history if subject is None or turn["speaker"] == subject),
        key=lambda turn: turn["turn"], reverse=not EARLIEST.search(text),
    )
    if WEATHER_FOLLOWUP.fullmatch(text):
        for turn in candidates:
            for result in reversed(turn["verified_results"]):
                if result["tool"] == "weather_lookup" and result.get("city"):
                    return Plan(steps=(Step(id="s1", tool="weather_lookup", arguments={"city": result["city"]}),))
        return Plan(message="还没有可引用的城市。请告诉我想查哪里的天气。")
    topics = topic_set(text)
    # Read-only recollection can quote what was said. A follow-up command still
    # goes through planning and the executor.
    if RECALL.search(text) and not RECOVERY.fullmatch(text) and (
        not RECALL_ACTION.search(text) or re.search(r"吗$|么$|是谁|多少|几度|什么", text)
    ):
        field = "temperature_c" if "temperature" in topics else "volume" if "volume" in topics else None
        asks_value = field is not None and re.search(r"多少|几度", text)
        for turn in candidates:
            if RECALL.search(turn["query"]) and not turn["verified_results"]:
                continue
            speaker_label = "主驾" if turn["speaker"] == "driver" else "副驾"
            if asks_value:
                for result in reversed(turn["verified_results"]):
                    if change := result.get("changes", {}).get(field):
                        before = bool(re.search(r"调整前|变更前|升温前|降温前|调[整高低]?之前", text))
                        value = change["before" if before else "after"]
                        label = "主驾温度" if field == "temperature_c" else "音量"
                        unit = "度" if field == "temperature_c" else "%"
                        phase = "操作前" if before else "那次操作后"
                        return Plan(message=f"{speaker_label}{phase}，{label}是{value}{unit}。", message_kind="answer")
                continue
            if not topics or topics & topic_set(turn["query"]):
                return Plan(message=f"{speaker_label}之前说过：“{turn['query']}”", message_kind="answer")
        return Plan(message="我没找到相关的历史记录，可以再告诉我一次吗？")
    if re.fullmatch(r"你好|嗨|早上好|晚上好|谢谢(?:你)?|多谢", text):
        return Plan(message="你好，有什么可以帮你？" if "谢" not in text else "不客气。")
    if len(action_clauses(text)) == 1 and re.match(r"^(?:记住|我喜欢|我偏好|我习惯|我爱听)", text):
        return Plan(message="这条信息会保留在本次会话里。")
    return None


# These cues only allow an interactive proposal. They cannot authorize a write.
PROPOSAL_CUES = {
    "temperature_set": r"(?:温度|空调|车厢|车内|座舱).*(?:度|℃|°C|暖|凉)|(?:冷|热|凉|暖)(?:一点|一些|得|了|点)",
    "volume_set": r"(?:音量|声音).*(?:调|保持|控制|设|大一点|小一点|[%％])",
    "volume_adjust": r"(?:音量|声音).*(?:调|降|升|大一点|小一点)|(?:太|有点|有些|很)吵",
    "climate_mode": r"通风|换风|除湿|空调模式|(?:车厢|车内|座舱).*(?:太闷|有点闷)",
    "music_playback": r"(?:音乐|歌曲|歌单|播放).*(?:播|停|继续)|(?:播放|暂停|停掉|继续).*(?:音乐|歌曲|歌单)",
    "cabin_climate_set": r"(?:副驾|副驾驶|乘客).*(?:温度|空调)|(?:空调|风量|循环)|空调(?:打开|开启|关闭|关掉)",
    "seat_comfort_set": r"(?:主驾|副驾|主驾驶|副驾驶).*(?:座椅|加热|通风)",
    "window_control_set": r"(?:主驾|副驾|左后|右后).*车窗|车窗.*(?:打开|关闭|开度)",
    "ambient_light_set": r"氛围灯",
}
UNSUPPORTED_GUARD = re.compile(r"如果|假如|假设|倘若|若|要是|只要|除非|一旦|否则|等到|等.*[后再]|成功后|完成后|之后|以后|当.*时|再说|达到|前提|才能")
NON_DRIVER_TARGET = re.compile(r"副驾|后排|后座|乘客区|右座")
REPORTED_PROPOSAL = re.compile(r"(?:[他她它]们?|用户|司机|乘客|朋友|有人|对方|之前|刚才)(?:刚才|之前|曾经)?(?:说|讲|提过|提到|要求)")
NEGATED_PROPOSAL = re.compile(r"(?:^|[，,。；;\s])(?:请)?(?:不要|别|不必|无需|不用|不想|禁止|先别|先不|切勿|莫要)")
REQUEST_FOR_CHANGE = re.compile(r"请|帮|弄成|调|设|保持|降低|提高|想要|让|换|开|播放|停止|暂停|继续|冷|热|闷|吵")


def _cabin_proposal_matches(query: str, step: Step) -> bool:
    """Validate a model-proposed cabin step against this turn's exact clauses."""
    if is_reported_speech(query) or is_withdrawn_directive(query) or REPORTED_PROPOSAL.search(query):
        return False
    try:
        from drivemind.services.vehicle_controls import fast_arguments
    except ImportError:
        return False
    expected = {name: value for name, value in step.arguments.items() if value is not None}
    parsed: dict[str, object] = {}
    for raw in action_clauses(query):
        text = re.sub(r"^(?:先|另|另外|同时|再)\s*", "", clean(raw))
        if not text:
            continue
        if WEATHER.fullmatch(text) or WEATHER_QUESTION.fullmatch(text):
            continue
        if "天气" in text and fast_arguments(step.tool, text) is None:
            # A read-only weather clause may precede the cabin action; it
            # cannot authorize or alter the write.
            continue
        if UNSUPPORTED_GUARD.search(text) or CONDITIONAL_LEAD.match(text) or CONDITION.fullmatch(text):
            return False
        if blocked(text) or NEGATED_PROPOSAL.search(text):
            return False
        candidate = fast_arguments(step.tool, text)
        if candidate is None:
            return False
        parsed.update(candidate)
    return bool(parsed) and parsed == expected


def may_offer_confirmation(query: str, step: Step, plan: Plan) -> bool:
    """Require present-turn intent and proof of the supported guard, if any."""
    if step.tool in {"cabin_climate_set", "seat_comfort_set",
                     "window_control_set", "ambient_light_set"}:
        return _cabin_proposal_matches(query, step)
    cue = PROPOSAL_CUES.get(step.tool)
    if not cue or is_reported_speech(query) or is_withdrawn_directive(query) or REPORTED_PROPOSAL.search(query):
        return False
    weather_queries = []
    matches = []
    predecessor = None
    for raw in action_clauses(query):
        text = re.sub(r"^(?:先|另|另外|同时|再)\s*", "", clean(raw))
        if weather := WEATHER.fullmatch(text) or WEATHER_QUESTION.fullmatch(text):
            weather_queries.append(weather["city"])
            predecessor = ("weather_lookup", {"city": weather["city"]})
            continue
        condition = CONDITION.fullmatch(text)
        action = clean(condition["action"]) if condition else text
        prerequisite = re.fullmatch(r"(?:等)?(?:查询|查找|执行|完成)?成功(?:之)?后(?:再|就)?(.+)", action)
        if prerequisite:
            required = [(item.tool, item.arguments) for item in plan.steps if item.id in step.requires]
            if required != [predecessor]:
                return False
            action = clean(prerequisite[1])
        predecessor = None
        if UNSUPPORTED_GUARD.search(action) or (condition is None and CONDITIONAL_LEAD.match(text)):
            # A dropped or unsupported condition cannot result in a write proposal.
            return False
        if not re.search(cue, action):
            continue
        if (blocked(action) or NEGATED_PROPOSAL.search(action) or needs_write_confirmation(raw, step.tool)
                or NON_DRIVER_TARGET.search(action)):
            return False
        if not REQUEST_FOR_CHANGE.search(action):
            continue
        try:
            parsed = command(action)
        except ValueError:
            return False
        if parsed and parsed != (step.tool, step.arguments):
            return False
        if condition:
            if not step.condition or not weather_queries:
                return False
            weather_step = next(item for item in plan.steps if item.id == step.condition.step_id)
            if (weather_step.arguments.get("city") != weather_queries[-1]
                    or step.condition.is_weather != WEATHER_WORDS[condition["kind"]]
                    or step.condition.negate != bool(condition["neg"])):
                return False
        elif step.condition:
            return False
        matches.append(action)
    return len(matches) == 1
