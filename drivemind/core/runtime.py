"""The shared conversation and execution entry point."""

import re
from dataclasses import asdict
from hashlib import sha256
from time import perf_counter
from uuid import UUID, uuid4

from drivemind.config import Settings
from drivemind.contracts import Domain, Fault, Mode, Outcome, Plan, ResultView, Step, TurnRequest, TurnResult, ViewEntry
from drivemind.services.fixtures import mock_current_city
from drivemind.services.model import (
    Attempt, DeepSeekPlanner, MockPlanner, ModelFailure, ModelGateway, Planner, model_messages, run_planner, usage,
)
from .executor import Executor
from .language import (
    CONFIRM_WRITE, NOISE, THIRST, WEATHER_FOLLOWUP, WEATHER_HISTORY, action_clauses, blocked, clean,
    comfort_command, fast_plan, local_plan, needs_write_confirmation,
)
from .ledger import Ledger, Redactor
from .memory import previous_weather, recall, remember, speaker_filter
from .registry import Registry
from .routing import select_domains
from .state import Session
from .scenarios import ScenarioError, ScenarioHub
from .ui import ATTRIBUTE_QUESTION, INSPECT, REFERENCE, planning_view, resolve_reference, visible_entries

MESSAGES = {
    "model_not_configured": "云端模型尚未配置",
    "model_timeout": "模型响应超时",
    "model_error": "模型请求失败",
    "invalid_model_plan": "模型没有返回有效计划",
    "condition_false": "条件未满足",
    "condition_unknown": "天气条件无法核实",
    "dependency_failed": "前置步骤未完成",
    "tool_unavailable": "该工具未启用",
    "invalid_arguments": "参数不在支持范围内",
    "temperature_out_of_bounds": "温度必须在16至30度之间",
    "weather_unavailable": "该城市暂无可用天气",
    "tool_failure": "工具故障",
    "tool_timeout": "工具响应超时",
    "permission_denied": "请明确操作、参数和条件后再试",
    "tool_error": "工具未能完成",
    "no_recoverable_operation": "没有可恢复的匹配操作",
    "recovery_speaker_mismatch": "这次变更由另一位乘员执行，请明确给出要设定的值",
}


EXECUTION_CLAIM = re.compile(
    r"(?:已(?:经)?(?:为你|帮你|成功)?|完成了|成功)(?:将|把|开启|打开|关闭|启动|暂停|播放|设置|调整|调到|"
    r"切换|导航|预订|下单|查询|设定|执行|恢复|撤销|修改|更新|找到|保存)"
    r"|(?:操作|设置|执行|调整|预订|导航|播放|查询)(?:已完成|成功)"
    r"|(?:车控|空调|音量|温度|音乐|导航|路线|订单)已(?:好|完成|调好|生效)"
)
FOLLOWUP = re.compile(r"^(?:请|帮我)?(?:再来一[个首次]|换一[个首]|换个|继续|照刚才的)[。！!？?]?$")
VOLUME_TOOLS = {"volume_set", "volume_adjust"}
LOCATION_DOMAINS = {Domain.DINING, Domain.WEATHER, Domain.NAVIGATION, Domain.ENERGY, Domain.PARKING, Domain.CINEMA}
CURRENT_PLACE = re.compile(r"当前位置|附近|周边|(?:我|现在)?(?:这里|这儿)|外面|车外")
SPEECH_MARKUP = re.compile(r'[`*_#~<>\[\]{}|]')
SOURCES = {
    "simulator": ("（模拟车辆）", ""),
    "mock": ("（模拟）", "模拟结果，"),
    "cache": ("（缓存）", "缓存结果，"),
    "real": ("", ""),
}
DEGRADED = {
    "mock": ("（服务不可用，使用模拟数据）", "服务不可用，模拟结果，"),
    "cache": ("（服务不可用，使用缓存数据）", "服务不可用，缓存结果，"),
    "simulator": ("（服务降级，使用模拟车辆）", "服务降级，"),
    "real": ("（服务部分降级）", "服务部分降级，"),
}


class Runtime:
    def __init__(self, settings: Settings, registry: Registry, *, planner: Planner | None = None):
        self.settings = settings
        extra = planner.redactions() if isinstance(planner, ModelGateway) else ()
        self.redactor = Redactor(settings.redactions() + extra)
        self.ledger = Ledger(settings.ledger_path, self.redactor)
        self.registry = registry
        self.executor = Executor(self.registry, settings.timeout_s)
        self.planner = planner if planner is not None else (
            MockPlanner() if settings.mode == Mode.DEV else DeepSeekPlanner(settings)
        )
        self.sessions: dict[UUID, Session] = {}
        self.scenarios = ScenarioHub(self)

    async def turn(self, request: TurnRequest, *, fault: Fault | None = None,
                   request_id: UUID | None = None) -> TurnResult:
        session_id = request.session_id or uuid4()
        if session_id not in self.sessions:
            if request_id is not None:
                raise ScenarioError("session_required")
            if len(self.sessions) >= 512:
                raise ScenarioError("session_limit", 429)
            self.sessions[session_id] = Session(managed=True)
        session = self.sessions[session_id]
        async with session.lock:
            if request_id is not None:
                payload = request.model_dump_json() + (fault.model_dump_json() if fault else "")
                digest = sha256(payload.encode()).digest()
                if request_id in session.receipts:
                    previous, result = session.receipts[request_id]
                    if previous != digest:
                        raise ScenarioError("id_conflict")
                    return result.model_copy(deep=True)
                if len(session.receipts) >= 128:
                    raise ScenarioError("history_limit", 429)
            draft = session.draft()
            result = await self._turn(session_id, draft, request, fault, request_id)
            session.commit(draft)
            if request_id is not None:
                session.receipts[request_id] = digest, result.model_copy(deep=True)
            return result

    async def _turn(self, session_id: UUID, session: Session, request: TurnRequest,
                    fault: Fault | None, request_id: UUID | None) -> TurnResult:
        started = perf_counter()
        turn_id = uuid4()
        query = self.redactor.text(request.query)
        session.revision += 1
        attempts: list[Attempt] = []
        error = None
        path = "fast"
        plan = Plan()
        ui = None
        target = None
        fast = fast_plan(query)
        model_fault = fault and fault.kind.startswith("model_")
        context = self.context_plan(session, request, query) if not fast and not model_fault else None
        if fast and (not fast.steps or not model_fault):
            plan = fast
        elif context is not None:
            path, plan = "slow", context
        else:
            memory_reference = (request.ui is None or request.ui.selected_id is None) and WEATHER_FOLLOWUP.fullmatch(clean(query))
            if not fast and not memory_reference and REFERENCE.search(query):
                path = "ui"
                ref = request.ui
                entries = visible_entries(ref, session.view) if ref else None
                if entries is None:
                    error = "ui_context_invalid"
                else:
                    target = resolve_reference(query, entries, ref.selected_id)
                    if target is None:
                        error = "ui_reference_ambiguous"
                    elif not (INSPECT.fullmatch(query.strip()) or ATTRIBUTE_QUESTION.fullmatch(query.strip())):
                        ui = self.redactor.data(planning_view(target))
            if path != "ui" or ui is not None:
                path = "slow"
                try:
                    plan = await self.plan(session, query, request.speaker, target, ui, fault, attempts)
                except ModelFailure as exc:
                    error = str(exc)
                    if self.settings.mode == Mode.LIVE and ui is None and not memory_reference:
                        supported = local_plan(query) if len(action_clauses(query)) == 1 else Plan()
                        if len(supported.steps) == 1:
                            path, plan = "fallback", supported

        # Only deterministic parsing of this turn may authorize planner writes.
        grant = plan
        if attempts and path == "slow":
            grant = local_plan(query)
        outcomes = await self.executor.execute(plan, session, turn_id, request.speaker, fault,
                                               grant=grant, ui_target=target)
        status, reply, speech = describe(outcomes, error, self.redactor.text(plan.message) if plan.message else None,
                                         answered=plan.message_kind == "answer")
        if context is not None and context.steps and context.message:
            reply = context.message + reply
            speech = speech_text(context.message + speech)
        elif (self.settings.mode == Mode.CONTEST and mock_current_city() not in query and CURRENT_PLACE.search(query)
              and any(item.invoked and item.arguments.get("city") == mock_current_city() for item in outcomes)):
            note = f"模拟当前位置为{mock_current_city()}。"
            reply, speech = note + reply, speech_text(note + speech)
        if path == "ui" and target is not None:
            reply = f"已定位到{target.label}。"
            status, speech = "success", speech_text(reply)
        cards = {item.step_id: item.result for item in outcomes if item.result is not None}
        if cards:
            session.view = ResultView(view_id=turn_id, revision=session.revision, cards=cards)
            session.view_domains = {item.step_id: tool.domain for item in outcomes
                                    if item.step_id in cards and (tool := self.registry.get(item.tool))}
        operations = tuple(item for item in session.operations if item.turn_id == turn_id)
        result = TurnResult(
            turn_id=turn_id, session_id=session_id, mode=self.settings.mode, path=path, status=status,
            reply=reply, speech=speech, vehicle=session.vehicle, outcomes=outcomes,
            actual_calls=tuple(item for item in outcomes if item.invoked), operations=operations,
            view=session.view, ui_target=target, error=error, usage=usage(attempts),
            latency_ms=round((perf_counter() - started) * 1000, 3),
        )
        session.recent.append(remember(session.revision, request, query, self.redactor.text(reply),
                                       outcomes, operations, self.redactor.data))
        self.ledger.append({
            **({"request_id": str(request_id)} if request_id else {}),
            "query": query, "speaker": request.speaker, "input_source": request.input_source,
            "ui": request.ui.model_dump(mode="json") if request.ui else None,
            "fault": fault.model_dump(mode="json") if fault else None,
            "plan": plan.model_dump(mode="json"), "model_attempts": [asdict(item) for item in attempts],
            **result.model_dump(mode="json"),
        })
        return result

    def context_plan(self, session: Session, request: TurnRequest, query: str) -> Plan | None:
        text = clean(query)
        if (comfort := comfort_command(text)) and not blocked(text):
            tool, arguments = comfort
            if needs_write_confirmation(query, tool):
                return Plan(message=CONFIRM_WRITE)
            if tool == "temperature_set":
                temperature = session.vehicle.temperature_c
                target = temperature + arguments["delta"]
                if not 16 <= target <= 30:
                    limit = "上限" if arguments["delta"] > 0 else "下限"
                    return Plan(message=f"当前主驾温度已到{temperature}度{limit}。", message_kind="answer")
            return Plan(steps=(Step(id="s1", tool=tool, arguments=arguments),))
        recheck = WEATHER_FOLLOWUP.fullmatch(text) and (request.ui is None or request.ui.selected_id is None)
        history_question = WEATHER_HISTORY.fullmatch(text) and len(action_clauses(query)) == 1
        # The dev planner still records the full bounded prompt for its existing recheck path.
        if history_question or (recheck and self.settings.mode != Mode.DEV):
            fact = previous_weather(session.recent, speaker_filter(text) or request.speaker)
            if fact is None:
                return Plan(message="请告诉我你指的是哪个城市。")
            if history_question:
                return Plan(message=f"上次查的是{fact['city']}的天气，当时结果是{fact['text']}。",
                            message_kind="answer")
            return Plan(steps=(Step(id="s1", tool="weather_lookup", arguments={"city": fact["city"]}),))
        if self.settings.mode != Mode.DEV and THIRST.fullmatch(text):
            if self.registry.get("dining_search") is None:
                return Plan(message="当前工具目录未启用餐饮查询。")
            if self.settings.mode == Mode.CONTEST:
                return Plan(steps=(Step(id="s1", tool="dining_search",
                                        arguments={"city": mock_current_city(), "sort_by": "distance"}),),
                            message=f"按模拟当前位置（{mock_current_city()}）查找。")
            return Plan(message="你在哪个城市或地标附近？我可以帮你找餐饮。")
        if noise := NOISE.fullmatch(text):
            if needs_write_confirmation(query, "volume_adjust"):
                return Plan(message=CONFIRM_WRITE)
            volume_context = any(turn.speaker == request.speaker and fact["tool"] in VOLUME_TOOLS
                                 for turn in list(session.recent)[-3:] for fact in turn.evidence)
            if noise["explicit"] or session.vehicle.playing or volume_context:
                delta = min(5, session.vehicle.volume)
                if not delta:
                    return Plan(message="当前座舱音量已经是零。", message_kind="answer")
                return Plan(steps=(Step(id="s1", tool="volume_adjust", arguments={"delta": -delta}),))
            return Plan(message="是车内播放的声音太吵，还是车外的噪声？")
        return None

    async def plan(self, session: Session, query: str, speaker: str, target: ViewEntry | None,
                   ui: dict | None, fault: Fault | None, attempts: list[Attempt]) -> Plan:
        recent, older = recall(session.recent, query, speaker)
        ui_domain = session.view_domains.get(target.id.split(".", 1)[0]) if target else None
        domains = select_domains(query, clauses=action_clauses(query), ui_domain=ui_domain)
        if domains is None and FOLLOWUP.fullmatch(query.strip()):
            for turn in reversed(recent):
                if turn["speaker"] != speaker:
                    continue
                domains = {tool.domain for result in turn["verified_results"]
                           if (tool := self.registry.get(result["tool"]))}
                if domains:
                    break
        all_tools = self.registry.names()
        names = self.registry.names(domains)
        if not names:
            names, domains = all_tools, None
        payload = {
            "query": query, "speaker": speaker, "recent_turns": recent, "recalled_turns": older,
            "vehicle": session.vehicle.model_dump(mode="json"), "ui": ui,
        }
        if self.settings.mode == Mode.CONTEST and (domains is None or domains & LOCATION_DOMAINS):
            payload["current_location"] = {"city": mock_current_city(), "source": "mock", "label": "模拟当前位置"}
        if self.settings.mode == Mode.DEV and target is None and WEATHER_FOLLOWUP.fullmatch(clean(query)):
            fact = previous_weather(session.recent, speaker)
            payload["weather_history_city"] = fact["city"] if fact is not None else None

        async def request(tool_domains: set[Domain] | None) -> Plan:
            messages = model_messages(self.redactor.data(payload | {"tools": self.registry.schemas(tool_domains)}))
            attempt = Attempt(self.planner.provider, self.planner.model, messages)
            attempts.append(attempt)
            return await run_planner(self.planner, attempt, fault, self.settings.timeout_s)

        plan = await request(domains)
        if names != all_tools and any(step.tool in all_tools and step.tool not in names for step in plan.steps):
            # No tools have been invoked yet. Replan once with the entire
            # enabled catalog so the model can see every requested schema.
            attempts[-1].status = "catalog_expansion"
            plan = await request(None)
        return plan


def speech_text(message: str) -> str:
    text = re.sub(r"(\d+)\s*%", r"百分之\1", message.replace("°C", "度"))
    return SPEECH_MARKUP.sub("", text).strip()[:300]


def describe(outcomes: tuple[Outcome, ...], error: str | None,
             dialogue: str | None = None, *, answered: bool = False) -> tuple[str, str, str]:
    successes = [item for item in outcomes if item.status == "succeeded"]
    issues = [item for item in outcomes if item.status == "failed" or (
        item.status == "skipped" and item.code != "condition_false"
    )]
    if error == "ui_context_invalid":
        message = "页面结果已失效，请重新选择。"
        return "clarify", message, message
    if error == "ui_reference_ambiguous":
        message = "无法确定指的是哪个条目，请重新选择。"
        return "clarify", message, message
    if successes:
        status = "partial" if issues or error else "success"
    elif error or issues:
        status = "failed"
    else:
        status = "clarify"
    details = []
    spoken = []
    if error:
        message = MESSAGES.get(error, "规划失败")
        details.append(message + ("，已使用本地指令。" if successes else "。"))
        spoken.append(details[-1])
    for item in outcomes:
        value = item.result
        if value is not None:
            display_source, spoken_source = (DEGRADED if value.degraded else SOURCES)[value.source]
            details.append(f"{value.title}{display_source}：{value.text}。")
            text = value.text
            if value.data is not None and len(value.data.items) > 2 and len(text) > 100:
                labels = "、".join(entry.label[:30] for entry in value.data.items[:2])
                text = f"共{len(value.data.items)}项，前两项是{labels}，其余请看屏幕"
            spoken.append(speech_text(f"{value.title}，{spoken_source}{text}。"))
        elif item.code:
            details.append(MESSAGES.get(item.code, "步骤未完成") + "。")
    if not details:
        if dialogue and dialogue.strip() and not EXECUTION_CLAIM.search(dialogue):
            if answered and not dialogue.rstrip().endswith(("?", "？")):
                status = "success"
            return status, dialogue.strip(), speech_text(dialogue.strip())
        return status, "请明确要操作的功能、城市或参数。", "请再说清楚一点。"
    summary = "".join(spoken[:3])[:300]
    if issues:
        note = "有些操作未完成。" if successes else "操作未完成。"
        summary = "".join(spoken[:2])[:300 - len(note)] + note
    return status, "".join(details), summary or "操作未完成。"
