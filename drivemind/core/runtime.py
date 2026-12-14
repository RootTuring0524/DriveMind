"""The shared conversation and execution entry point."""

import asyncio
import re
from contextlib import asynccontextmanager
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from time import monotonic, perf_counter
from uuid import UUID, uuid4

from pydantic import ValidationError

from drivemind.config import Settings
from drivemind.contracts import Domain, Fault, Mode, Outcome, Plan, ResultView, Step, TurnRequest, TurnResult, Usage, ViewEntry
from drivemind.contracts_v4 import (
    ExecutionTrace, JourneyEdit, ReminderAction, ServiceHealth, ServiceStatus, TurnCancelReceipt, TurnDecision,
    TurnDecisionReceipt,
)
from drivemind.services.fixtures import mock_current_city
from drivemind.services.model import (
    Attempt, DeepSeekPlanner, MockPlanner, ModelFailure, ModelGateway, Planner, model_messages, run_planner, usage,
)
from .confirmations import Proposal, WAITING, discard_inactive, next_proposal, target_value
from .executor import Executor
from .language import (
    CONFIRM_WRITE, NOISE, THIRST, WEATHER_FOLLOWUP, WEATHER_HISTORY, action_clauses, blocked, clean,
    comfort_command, fast_plan, local_plan, may_offer_confirmation, needs_write_confirmation,
)
from .journey_change import spoken_edit
from .ledger import Ledger, Redactor
from .memory import previous_weather, recall, remember, speaker_filter
from .registry import Registry
from .routing import PREFERENCE_NOTE, select_domains
from .state import Session
from .turn_control import TurnCancelled, until_cancelled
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
    "result_reference_unavailable": "未能确定唯一且有效的前置地点，请选择地点",
    "tool_unavailable": "该工具未启用",
    "invalid_arguments": "参数不在支持范围内",
    "unknown_state": "当前车辆状态未知，无法计算相对调整；请明确给出绝对目标或先获取最新车辆状态",
    "temperature_out_of_bounds": "温度必须在16至30度之间",
    "weather_unavailable": "该城市暂无可用天气",
    "tool_failure": "工具故障",
    "tool_timeout": "工具响应超时",
    "turn_timeout": "本轮处理时间已到",
    "turn_cancelled": "已停止剩余步骤，已完成的操作保留",
    "parked_state_required": "需要已核验的驻车状态",
    "permission_denied": "请明确操作、参数和条件后再试",
    "confirmation_required": "此操作需要明确确认",
    "awaiting_confirmation": "后续步骤正在等待确认",
    "confirmation_expired": "确认已过期，请重新提出请求",
    "confirmation_limit": "待确认操作过多",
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
# A deterministic navigation follow-up may only be a short route-selection /
# comparison turn.  Anything that introduces a new endpoint, a re-plan, or
# another domain must stay available to the normal planner.
NAV_FOLLOWUP_GUARD = re.compile(
    r"导航|从|由|出发|起点|终点|目的地|重新规划|"
    r"去|往|前往|(?<![回切换找])到|"
    r"天气|气温|下雨|晴天|下雪|音乐|歌曲|播放|暂停|空调|温度|音量|车窗|座椅|"
    r"加热|通风|除湿|餐厅|餐饮|吃饭|咖啡|电影|影厅|座位|排片|停车|充电|加油|"
    r"电量|续航|手册|行程|旅行|日程|然后|同时|顺便|另外|还要"
)
# Conservative whitelist for route follow-ups.  Any extra content (a new place
# name, a cross-domain task, a new condition, ...) is left to the model.
NAV_FOLLOWUP_ALLOWED = re.compile(
    r"^[请帮我选改走回换到还是刚才现在那条这个几个有没别其他备选哪一最快速短少收费"
    r"用过低便宜更不走高速拥堵避不堵路线线路导航第一二两三四五六七八九十\d"
    r"吧吗呢啊呀的了吧点能可以再又择切换问麻烦看下躲开]{1,80}$"
)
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


@asynccontextmanager
async def admit_turn(lock: asyncio.Lock, deadline: float, cancel: asyncio.Event | None):
    acquired = False

    async def acquire():
        nonlocal acquired
        await lock.acquire()
        acquired = True

    try:
        try:
            async with asyncio.timeout_at(deadline):
                await until_cancelled(acquire(), cancel)
        except TimeoutError:
            raise ScenarioError("turn_timeout", 504) from None
        yield
    finally:
        if acquired:
            lock.release()


def preference_only_search(query: str, target: ViewEntry | None) -> bool:
    if target is not None:
        return False
    clauses = [clean(clause) for clause in action_clauses(query)]
    if not any(PREFERENCE_NOTE.fullmatch(clause) for clause in clauses):
        return False
    # Only suppress clear note/play combinations. An unfamiliar independent
    # clause may be a real search request and must remain available to planning.
    return all(PREFERENCE_NOTE.fullmatch(clause) or (
        (plan := local_plan(clause)).steps and
        all(step.tool in {"music_playback", "temperature_set", "volume_set", "climate_mode",
                          "vehicle_status", "weather_lookup"} for step in plan.steps)
    ) for clause in clauses)


class Runtime:
    def __init__(self, settings: Settings, registry: Registry, *, planner: Planner | None = None):
        self.settings = settings
        extra = planner.redactions() if isinstance(planner, ModelGateway) else ()
        self.redactor = Redactor(settings.redactions() + extra)
        self.ledger = Ledger(settings.ledger_path, self.redactor)
        self.registry = registry
        self.executor = Executor(self.registry, settings.timeout_s, parked=self.parked)
        self.planner = planner if planner is not None else (
            MockPlanner() if settings.mode == Mode.DEV else DeepSeekPlanner(settings)
        )
        self.sessions: dict[UUID, Session] = {}
        self.active_turns: dict[tuple[UUID, UUID], tuple[bytes, asyncio.Event]] = {}
        self.scenarios = ScenarioHub(self)
        path = settings.ledger_path
        self.confirmation_ledger = Ledger(path.with_name(path.name + ".confirmations.jsonl"), self.redactor)
        unavailable = ServiceHealth(state="unavailable", reason="not_configured")
        self.services = ServiceStatus(speech_input=unavailable, speech_output=unavailable)

    def parked(self, session: Session) -> bool:
        return self.scenarios.parked(session)

    def speech_state(self, channel, state, reason=None):
        self.services = self.services.model_copy(update={
            channel: ServiceHealth(state=state, observed_at=datetime.now(UTC), reason=reason),
        })

    async def turn(self, request: TurnRequest, *, fault: Fault | None = None,
                   request_id: UUID | None = None) -> TurnResult:
        session_id = request.session_id or uuid4()
        if session_id not in self.sessions:
            if request_id is not None:
                raise ScenarioError("session_required")
            if len(self.sessions) >= 512:
                raise ScenarioError("session_limit", 429)
            self.sessions[session_id] = Session(managed=True, session_id=session_id)
        session = self.sessions[session_id]
        self.scenarios.authorize_actor(session_id, request.speaker)
        session.last_activity = monotonic()
        deadline = asyncio.get_running_loop().time() + self.settings.turn_timeout_s
        key = (session_id, request_id)
        cancel = None
        digest = None
        owns_slot = False
        if request_id is not None:
            payload = request.model_dump_json() + (fault.model_dump_json() if fault else "")
            digest = sha256(payload.encode()).digest()
            if request_id not in session.receipts:
                active = self.active_turns.get(key)
                if active is None:
                    if len(self.active_turns) >= 512:
                        raise ScenarioError("queue_limit", 429)
                    cancel = asyncio.Event()
                    self.active_turns[key] = (digest, cancel)
                    owns_slot = True
                elif active[0] != digest:
                    raise ScenarioError("id_conflict")
        try:
            async with admit_turn(session.lock, deadline, cancel):
                if self.sessions.get(session_id) is not session:
                    raise ScenarioError("session_required")
                if request_id is not None:
                    if request_id in session.receipts:
                        previous, result = session.receipts[request_id]
                        if previous != digest:
                            raise ScenarioError("id_conflict")
                        return result.model_copy(deep=True)
                    if len(session.receipts) >= 128:
                        raise ScenarioError("history_limit", 429)
                draft = session.draft()
                result = await self._turn(session_id, draft, request, fault, request_id, deadline, cancel)
                if session_id in self.scenarios.profiles:
                    trace = ExecutionTrace(trace_id=result.turn_id, session_id=session_id, source="user",
                                           code=result.error or result.status, latency_ms=result.latency_ms,
                                           outcomes=result.outcomes, operations=result.operations, usage=result.usage)
                    self.scenarios.persist_draft(session_id, draft, summary=draft.recent[-1], trace=trace)
                session.commit(draft)
                session.changed("turn")
                if request_id is not None:
                    session.receipts[request_id] = digest, result.model_copy(deep=True)
                return result
        except TurnCancelled:
            result = TurnResult(turn_id=uuid4(), session_id=session_id, mode=self.settings.mode,
                                path="fast", status="failed", reply=MESSAGES["turn_cancelled"],
                                speech=MESSAGES["turn_cancelled"], vehicle=session.vehicle, outcomes=(),
                                actual_calls=(), operations=(), error="turn_cancelled", usage=Usage(
                                    input_tokens=0, output_tokens=0), latency_ms=0)
            self.ledger.append({"request_id": str(request_id), **result.model_dump(mode="json")})
            if len(session.receipts) < 128:
                session.receipts[request_id] = digest, result
            return result.model_copy(deep=True)
        finally:
            if owns_slot:
                del self.active_turns[key]

    async def cancel_turn(self, session_id: UUID, request_id: UUID) -> TurnCancelReceipt:
        if active := self.active_turns.get((session_id, request_id)):
            active[1].set()
            return TurnCancelReceipt(request_id=request_id, state="cancelling")
        session = self.sessions[session_id]
        async with session.lock:
            if not (row := session.receipts.get(request_id)):
                raise ScenarioError("request_missing", 404)
            result = row[1]
            confirmation = result.confirmation
            cancelled = result.error == "turn_cancelled" or any(
                item.code == "turn_cancelled" for item in result.outcomes)
            operations = result.operations
            outcomes = result.outcomes
            if confirmation:
                for _, receipt in session.decisions.values():
                    if receipt.confirmation_id == confirmation.confirmation_id:
                        operations += receipt.operations
                        outcomes += receipt.outcomes
                        cancelled |= receipt.status == "cancelled"
                        if receipt.confirmation:
                            confirmation = receipt.confirmation
                review = session.pending.get(confirmation.confirmation_id)
                if review:
                    self.confirmation_ledger.append({"kind": "turn_cancelled", "request_id": str(request_id),
                                                     "session_id": str(session_id)}, durable=True)
                    del session.pending[confirmation.confirmation_id]
                    session.changed("confirmation")
                    cancelled = True
                    session.receipts[request_id] = (row[0], result.model_copy(update={
                        "confirmation": None, "error": "turn_cancelled", "operations": operations,
                        "outcomes": tuple({item.step_id: item for item in outcomes}.values()),
                        "actual_calls": tuple(x for x in outcomes if x.invoked),
                        "vehicle": session.vehicle, "view": session.view,
                        "snapshot_cursor": session.cursor, "status": "partial" if operations or any(
                            x.status == "succeeded" for x in outcomes) else "failed",
                        "reply": result.reply.split("待确认：", 1)[0] + MESSAGES["turn_cancelled"],
                        "speech": MESSAGES["turn_cancelled"],
                    }))
            steps = tuple(dict.fromkeys(item.step_id for item in outcomes if item.status == "succeeded"))
            state = ("partially_completed" if operations or steps else "cancelled") if cancelled else "finished"
            return TurnCancelReceipt(request_id=request_id, state=state, operations=operations,
                                     completed_steps=steps, snapshot_cursor=session.cursor)

    async def decide(self, command: TurnDecision) -> TurnDecisionReceipt:
        started = perf_counter()
        session = self.sessions.get(command.session_id)
        if session is None:
            raise ScenarioError("confirmation_missing", 404)
        digest = sha256(command.model_dump_json().encode()).digest()
        async with session.lock:
            if self.sessions.get(command.session_id) is not session:
                raise ScenarioError("confirmation_missing", 404)
            if previous := session.decisions.get(command.request_id):
                if previous[0] != digest:
                    raise ScenarioError("id_conflict")
                return previous[1].model_copy(deep=True)
            review = session.pending.get(command.confirmation_id)
            if review is None:
                raise ScenarioError("confirmation_missing", 404)
            draft = session.draft()
            del draft.pending[command.confirmation_id]
            execution_id = uuid4()
            status = {"reject": "rejected", "cancel": "cancelled"}.get(command.decision)
            outcomes, confirmation = (), None
            remaining = (review.prompt.expires_at - datetime.now(UTC)).total_seconds()
            if remaining <= 0:
                status = "expired"
            elif draft.vehicle.revision != review.prompt.vehicle_revision:
                status = "stale"
            elif command.decision == "confirm":
                original = next(((request_id, digest) for request_id, (digest, result) in session.receipts.items()
                                 if result.turn_id == review.prompt.turn_id), None)
                cancel = asyncio.Event() if original else None
                if original:
                    key = (command.session_id, original[0])
                    self.active_turns[key] = (original[1], cancel)
                try:
                    async with asyncio.timeout(remaining):
                        outcomes, confirmation, status = await self._resume(draft, review, execution_id, cancel)
                    if datetime.now(UTC) >= review.prompt.expires_at:
                        raise TimeoutError
                except TimeoutError:
                    draft = session.draft()
                    del draft.pending[command.confirmation_id]
                    outcomes, confirmation, status = (), None, "expired"
                finally:
                    if original:
                        del self.active_turns[key]
            receipt = TurnDecisionReceipt(
                session_id=command.session_id, confirmation_id=command.confirmation_id,
                execution_id=execution_id, status=status, vehicle=draft.vehicle, outcomes=outcomes,
                operations=tuple(op for op in draft.operations if op.turn_id == execution_id),
                confirmation=confirmation, snapshot_cursor=session.cursor + 1,
            )
            profile = command.session_id in self.scenarios.profiles
            self.confirmation_ledger.append({
                "kind": "turn_decision", "decision": command.model_dump(mode="json"),
                "receipt": receipt.model_dump(mode="json"),
                **({"commit_state": "prepared"} if profile else {}),
            }, durable=True)
            if profile:
                trace = ExecutionTrace(trace_id=execution_id, session_id=command.session_id, source="user",
                                       code=receipt.status, latency_ms=(perf_counter() - started) * 1000, outcomes=outcomes,
                                       operations=receipt.operations, usage=Usage(input_tokens=0, output_tokens=0))
                self.scenarios.persist_draft(command.session_id, draft, trace=trace)
            session.commit(draft)
            session.changed("confirmation")
            session.decisions[command.request_id] = digest, receipt.model_copy(deep=True)
            if len(session.decisions) > 128:
                # IDs of already consumed confirmations cannot execute again.
                del session.decisions[next(iter(session.decisions))]
            return receipt

    async def _resume(self, session: Session, review, execution_id: UUID, cancel: asyncio.Event | None):
        prompt = review.prompt
        step = next(item for item in review.plan.steps if item.id == prompt.step_id)
        tool = self.registry.get(step.tool)
        effect = target_value(step, session)
        if (not tool or not tool.policy.fields or not effect
                or effect[:2] != (prompt.target, prompt.final_value)
                or step.arguments != prompt.arguments
                or not may_offer_confirmation(review.request.query, step, review.plan)):
            return (), None, "failed"
        saved = {outcome.step_id: outcome for outcome in review.outcomes if outcome.code not in WAITING}
        proposal = next_proposal(review, session)
        resumed = await self.executor.execute(
            review.plan, session, execution_id, prompt.speaker, review.fault, grant=Plan(),
            ui_target=review.ui_target, saved=saved, confirmed=prompt.step_id, propose=proposal, cancel=cancel,
        )
        cancelled = cancel is not None and cancel.is_set()
        confirmation = None if cancelled else proposal.remember(resumed)
        new = tuple(item for item in resumed if item.step_id not in saved)
        self.record_weather(session, new)
        operations = tuple(op for op in session.operations if op.turn_id == execution_id)
        cards = {item.step_id: item.result for item in new if item.result is not None}
        if operations or cards:
            session.revision += 1
        if cards and (session.view is None or session.view.view_id == prompt.turn_id):
            previous = session.view.cards if session.view else {}
            session.view = ResultView(view_id=execution_id, revision=session.revision, cards=previous | cards)
            session.view_domains = session.view_domains | {
                item.step_id: self.registry.get(item.tool).domain for item in new if item.step_id in cards
            }
        if operations:
            session.recent.append(remember(session.revision, review.request, review.request.query,
                                           prompt.impact, new, operations, self.redactor.data))
        confirmed = next(item for item in new if item.step_id == prompt.step_id)
        if cancelled:
            return new, None, "cancelled"
        return new, confirmation, "completed" if confirmed.status == "succeeded" else "failed"

    async def _turn(self, session_id: UUID, session: Session, request: TurnRequest,
                    fault: Fault | None, request_id: UUID | None, deadline: float,
                    cancel: asyncio.Event | None) -> TurnResult:
        started = perf_counter()
        turn_id = uuid4()
        query = self.redactor.text(request.query)
        now = datetime.now(UTC)
        discard_inactive(session, now)
        session.revision += 1
        attempts: list[Attempt] = []
        error = None
        path = "fast"
        plan = Plan()
        ui = None
        target = None
        fast = (self.scenario_context(session_id, session, request.speaker, query)
                or self.navigation_plan(session, query)
                or fast_plan(query) or self.extension_plan(query))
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
                    plan = await until_cancelled(
                        self.plan(session, query, request.speaker, target, ui, fault, attempts, deadline), cancel)
                except TurnCancelled:
                    error = "turn_cancelled"
                except ModelFailure as exc:
                    error = str(exc)
                    if self.settings.mode == Mode.LIVE and ui is None and not memory_reference:
                        supported = local_plan(query) if fault is None or len(action_clauses(query)) == 1 else Plan()
                        if supported.steps:
                            path, plan = "fallback", supported

        # Only deterministic parsing of this turn may authorize planner writes.
        grant = plan
        proposal = None
        if attempts and path == "slow":
            grant = local_plan(query)
            if self.settings.mode != Mode.CONTEST:
                proposal = Proposal(request.model_copy(update={"query": query, "session_id": session_id}),
                                    plan, session, turn_id, datetime.now(UTC) + timedelta(seconds=30), fault, target)
        original_proposal = None
        if preference_only_search(query, target) and any(step.tool == "music_search" for step in plan.steps):
            deterministic = local_plan(query)
            if deterministic.steps:
                original_proposal = plan
                plan = deterministic
                grant = deterministic
                proposal = None
        outcomes = await self.executor.execute(
            plan, session, turn_id, request.speaker, fault, grant=grant, ui_target=target,
            propose=proposal, deadline=deadline, cancel=cancel,
        )
        self.remember_navigation(session, outcomes)
        self.record_weather(session, outcomes)
        if cancel and cancel.is_set():
            error = "turn_cancelled"
        confirmation = proposal.remember(outcomes) if proposal and not error else None
        status, reply, speech = describe(outcomes, error, self.redactor.text(plan.message) if plan.message else None,
                                         answered=plan.message_kind == "answer")
        if context is not None and context.steps and context.message:
            reply = context.message + reply
            speech = speech_text(context.message + speech)
        elif (self.settings.mode == Mode.CONTEST and mock_current_city() not in query and CURRENT_PLACE.search(query)
              and any(item.invoked and item.arguments.get("city") == mock_current_city() for item in outcomes)):
            note = f"模拟当前位置为{mock_current_city()}。"
            reply, speech = note + reply, speech_text(note + speech)
        if path == "ui" and target is not None and error != "turn_cancelled":
            reply = f"已定位到{target.label}。"
            status, speech = "success", speech_text(reply)
        if confirmation:
            message = f"待确认：{confirmation.impact}。"
            reply += message
            speech = speech_text(speech + "请确认此操作。")
            if not any(item.status == "succeeded" for item in outcomes):
                status = "clarify"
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
            view=session.view, ui_target=target, error=error, usage=usage(attempts), confirmation=confirmation,
            snapshot_cursor=session.cursor + 1 if session_id in self.scenarios.books else None,
            latency_ms=round((perf_counter() - started) * 1000, 3),
        )
        session.recent.append(remember(session.revision, request, query, self.redactor.text(reply),
                                       outcomes, operations, self.redactor.data))
        self.ledger.append({
            **({"commit_state": "prepared"} if session_id in self.scenarios.profiles else {}),
            **({"request_id": str(request_id)} if request_id else {}),
            "query": query, "speaker": request.speaker, "input_source": request.input_source,
            "ui": request.ui.model_dump(mode="json") if request.ui else None,
            "fault": fault.model_dump(mode="json") if fault else None,
            **({"planner_proposal": original_proposal.model_dump(mode="json")} if original_proposal else {}),
            "plan": plan.model_dump(mode="json"), "model_attempts": [asdict(item) for item in attempts],
            **result.model_dump(mode="json", exclude={"confirmation": {"confirmation_id"}}),
        })
        return result

    def extension_plan(self, query: str) -> Plan | None:
        if blocked(query) or len(action_clauses(query)) != 1 or query.rstrip().endswith(("？", "?")):
            return None
        try:
            matches = tuple(self.registry.fast_matches(clean(query)))
        except (ValueError, TypeError):
            return Plan(message="参数超出支持范围。", message_kind="clarification")
        if len(matches) > 1:
            return Plan(message="该操作有多种解释，请明确座位和目标。", message_kind="clarification")
        if matches:
            tool, arguments = matches[0]
            return Plan(steps=(Step(id="s1", tool=tool, arguments=arguments),))
        return None

    def navigation_plan(self, session: Session, query: str) -> Plan | None:
        """Deterministic navigation follow-ups over the last real candidate set.

        These turns do not call the model or AMap: they compare/switch the
        already returned route items.  Only an explicit route follow-up is
        matched here, so ordinary navigation still goes through the planner.
        """
        text = clean(query)
        compact = re.sub(r"[\s，,。.！!？?、；;：:]+", "", text)
        # Scope guard: a new endpoint, a re-plan, another domain, or any extra
        # content beyond a short route follow-up must never be swallowed by
        # the deterministic selector.  It falls through to the normal planner.
        if (not compact or NAV_FOLLOWUP_GUARD.search(compact)
                or not NAV_FOLLOWUP_ALLOWED.fullmatch(compact)):
            return None
        selection: str | None = None
        route_index: int | None = None
        number = re.search(r"第\s*([一二三四五六七八九十\d]+)\s*条", text)
        numeral = {"一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5,
                   "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}
        parsed_index = None
        if number:
            token = number[1]
            parsed_index = int(token) if token.isdigit() else numeral.get(token)
        if re.search(r"(?:还是|回到|换回|走刚才).{0,4}第[一二三四五六七八九十\d]+条", text):
            # "还是走刚才第二条路线" selects the ordinal the user actually said;
            # only fall back to "first" when no ordinal can be resolved.
            if parsed_index is None or not 1 <= parsed_index <= 5:
                return None
            selection, route_index = "index", parsed_index
        elif re.search(r"(?:选择|选|切换到|走|改走).{0,6}第[一二三四五六七八九十\d]+条", text):
            if parsed_index is None or not 1 <= parsed_index <= 5:
                return None
            selection, route_index = "index", parsed_index
        elif re.search(r"不走高速", text):
            selection = "no_highway"
        elif re.search(r"(?:收费|费用|过路费).{0,6}(?:少|低|便宜)|少收费|不走收费", text):
            selection = "fewest_tolls"
        elif re.search(r"躲避拥堵|避开拥堵|不堵|拥堵|最快", text) and re.search(r"哪条|哪一条|路线|有没有", text):
            selection = "fastest" if re.search(r"最快", text) else "avoid_congestion"
        elif re.search(r"最短|距离最短", text) and re.search(r"哪条|哪一条|路线", text):
            selection = "shortest"
        elif re.search(r"有(?:没有|别的|其他|其他.*)?(?:别的|其他)?路线|还有(?:别的|其他)?路线|备选路线|几个.*路线", text):
            selection = "list"
        if selection is None:
            return None
        if session.navigation is None or not session.navigation.candidates:
            return Plan(message="当前还没有可比较的候选路线，请先告诉我要去哪里，例如“从合肥大学导航到大众汽车（安徽）有限公司”。",
                        message_kind="clarification")
        arguments: dict[str, object] = {"selection": selection}
        if route_index is not None:
            arguments["route_index"] = route_index
        return Plan(steps=(Step(id="s1", tool="navigation_route", arguments=arguments),))

    def remember_navigation(self, session: Session, outcomes) -> None:
        """Persist the latest route candidate set for deterministic follow-ups."""
        from drivemind.services.navigation import navigation_state_from_result
        for outcome in outcomes:
            if (outcome.status != "succeeded" or outcome.result is None
                    or outcome.tool != "navigation_route"):
                continue
            state = navigation_state_from_result(outcome.result)
            if state is not None:
                session.navigation = state

    def scenario_context(self, sid, session, speaker, query):
        book = self.scenarios.books.get(sid)
        if not book or speaker != "driver" or blocked(query):
            return None
        text = clean(query)
        if change := spoken_edit(text):
            if session.journey is None:
                return Plan(message="当前会话没有可修改的行程。", message_kind="clarification")
            try:
                amendment = JourneyEdit(session_id=sid, plan_id=session.journey.plan_id,
                                        request_id=uuid4(), expected_cursor=session.cursor,
                                        **{change[0]: change[1]})
                self.scenarios.stage_journey_edit(session, amendment)
            except (ValidationError, ScenarioError):
                return Plan(message="行程修改条件无效，请重新核对。", message_kind="clarification")
            return Plan(message="已记录行程修改要求，待路线和能源条件重新核验。", message_kind="answer")
        reference = re.fullmatch(r"(?:查看|查询|告诉我)?(?:任务|场景)\s+(.+?)(?:的状态)?[？?]?", text)
        latest = re.fullmatch(r"(?:查看|查询)?(?:刚才|最近)(?:的|那个)?(?:任务|场景)(?:状态|怎么样)?[？?]?", text)
        if not reference and not latest:
            return None
        if latest:
            ordered = sorted(book.tasks.values(), key=lambda task: task.updated_at, reverse=True)
            matches = [task for task in ordered if ordered[0].updated_at == task.updated_at]
        else:
            target = reference[1]
            matches = [task for task in book.tasks.values() if str(task.task_id) == target or (
                isinstance(task.rule.action, ReminderAction) and task.rule.action.text == target)]
        if len(matches) != 1:
            return Plan(message="请使用任务 ID 确认要查看的任务。", message_kind="clarification")
        task = matches[0]
        labels = {"draft": "草稿", "pending": "待确认", "active": "已启用", "triggered": "已触发",
                  "running": "执行中", "completed": "已完成", "failed": "失败", "paused": "已暂停",
                  "cancelled": "已取消", "expired": "已过期"}
        return Plan(message=f"任务状态为{labels[task.state]}，任务 ID {task.task_id}。", message_kind="answer")

    def record_weather(self, session: Session, outcomes: tuple[Outcome, ...]):
        for item in outcomes:
            city = item.arguments.get("city")
            if item.tool != "weather_lookup" or not isinstance(city, str) or item.status == "skipped":
                continue
            city = city.strip().removesuffix("市")
            session.weather.pop(city, None)
            if item.status == "succeeded" and item.result:
                session.weather[city] = self.scenarios.clock(), item.result
            if len(session.weather) > 16:
                del session.weather[next(iter(session.weather))]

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
                   ui: dict | None, fault: Fault | None, attempts: list[Attempt], deadline: float) -> Plan:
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
        if preferences := session.preferences.get(speaker):
            payload["occupant_preferences"] = preferences.model_dump(exclude_none=True)
        if self.settings.mode == Mode.CONTEST and (domains is None or domains & LOCATION_DOMAINS):
            payload["current_location"] = {"city": mock_current_city(), "source": "mock", "label": "模拟当前位置"}
        if self.settings.mode == Mode.DEV and target is None and WEATHER_FOLLOWUP.fullmatch(clean(query)):
            fact = previous_weather(session.recent, speaker)
            payload["weather_history_city"] = fact["city"] if fact is not None else None

        async def request(tool_domains: set[Domain] | None) -> Plan:
            remaining = deadline - asyncio.get_running_loop().time()
            if remaining <= 0:
                raise ModelFailure("turn_timeout")
            messages = model_messages(self.redactor.data(payload | {"tools": self.registry.schemas(tool_domains)}))
            attempt = Attempt(self.planner.provider, self.planner.model, messages)
            attempts.append(attempt)
            return await run_planner(self.planner, attempt, fault, min(self.settings.timeout_s, remaining))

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
        details.append(message + ("，已使用本地指令。" if successes and error != "turn_cancelled" else "。"))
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
