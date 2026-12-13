"""Vehicle manual domain tools (DSH S3 / F2 W05). Self-authored mock knowledge base.

Articles come from ``data/manual.json``. The catalog metadata declares the
article set's source, version, applicable simulated model, effective date and
review status; every answer includes a citation (title/section/page + quoted
original sentence) so it is never mistaken for a manufacturer-official manual.

Search scoring is a deterministic keyword-hit count over title, keywords and
body. Reading never touches vehicle state and never calls an external service.
When nothing matches, the tool returns an explicit unsupported-answer result
instead of inventing manual content.
"""

import re
from datetime import datetime

from pydantic import Field

from drivemind.config import Settings
from drivemind.contracts import Domain, Provenance, ToolResult, Wire
from drivemind.core.registry import Registry, Tool, ToolFailure
from drivemind.core.state import ToolContext

from .amap import Amap
from .common import empty_result, list_item, limited, require_target, result, stable_id
from .fixtures import fixture_items, load

DOMAIN = Domain.MANUAL.value
SOURCE = "mock"
PROVIDER = "fixture-manual"
CATALOG = load("manual").get("catalog", {})
CATALOG_VERSION = str(CATALOG.get("version") or "w05-mock-1")
CATALOG_SOURCE = str(CATALOG.get("source") or "self-authored-mock")
APPLICABLE_MODELS = "、".join(str(model) for model in CATALOG.get("applicable_models") or ("DriveMind 模拟车 M1",))
EFFECTIVE_FROM = str(CATALOG.get("effective_from") or "2026-12-01")
REVIEW_STATUS = str(CATALOG.get("review_status") or "not_officially_reviewed")
OBSERVED_AT = datetime.fromisoformat(str(CATALOG.get("observed_at") or "2026-12-13T00:00:00+08:00"))
VALID_UNTIL = datetime.fromisoformat(str(CATALOG.get("valid_until") or "2027-01-12T00:00:00+08:00"))
ITEM_UNKNOWNS = ("official_manual_verification",)
RESULT_UNKNOWNS = ("official_manual_verification", "manufacturer_service_bulletin")
_SEPARATORS = re.compile(r"[\s,，、;；/|]+")
MAX_SEARCH_TERMS = 12


class ManualSearch(Wire):
    query: str = Field(min_length=1, max_length=60)
    section: str | None = Field(default=None, min_length=1, max_length=30)
    limit: int = Field(default=5, ge=1, le=10, strict=True)


class ManualRead(Wire):
    article_id: str | None = Field(default=None, min_length=1, max_length=64)
    section: str | None = Field(default=None, min_length=1, max_length=30)


def _provenance(*, unknowns: tuple[str, ...] = ITEM_UNKNOWNS,
                degraded: bool = False) -> Provenance:
    return Provenance(kind="simulated", provider=PROVIDER, observed_at=OBSERVED_AT,
                      valid_until=VALID_UNTIL, degraded=degraded, unknowns=unknowns)


def _tag_result(value: ToolResult, provenance: Provenance) -> ToolResult:
    return ToolResult.model_validate({**value.model_dump(), "provenance": provenance})


def _tag_item(item, provenance: Provenance):
    return type(item).model_validate({**item.model_dump(), "provenance": provenance})


def _articles() -> tuple[dict, ...]:
    return fixture_items("manual")


def _keywords_text(row: dict) -> str:
    values = row.get("keywords")
    return ",".join(str(value) for value in values) if isinstance(values, list) else ""


def _quote(row: dict) -> str:
    """Quoted original sentence from the article body (citation evidence)."""
    body = str(row.get("body") or "").strip()
    first = body.split("。", 1)[0].strip()
    return f"{first}。" if first else body


def _citation(row: dict) -> str:
    return f"{row['title']}｜{row['section']}｜第{int(row['page'])}页：{_quote(row)}"


def _article_version(row: dict) -> str:
    return str(row.get("version") or CATALOG_VERSION)


def _article_review_status(row: dict) -> str:
    return str(row.get("review_status") or REVIEW_STATUS)


def _sections_match(query: str, section: str) -> bool:
    wanted, value = query.strip().casefold(), section.casefold()
    return wanted in value or value in wanted


def _hit_terms(query: str) -> list[str]:
    """Deterministic search terms: the phrase, its parts and (if needed) bigrams."""
    phrase = query.strip()
    terms = [phrase]
    parts = [part for part in _SEPARATORS.split(phrase) if part]
    terms.extend(part for part in parts if part != phrase)
    if len(parts) <= 1 and len(phrase) >= 3:
        terms.extend(phrase[index:index + 2] for index in range(len(phrase) - 1))
    unique: list[str] = []
    for term in terms:
        if term and term not in unique:
            unique.append(term)
    return unique[:MAX_SEARCH_TERMS]


def _score(row: dict, terms: list[str]) -> int:
    haystack = f"{row.get('title') or ''} {_keywords_text(row)} {row.get('body') or ''}"
    return sum(haystack.count(term) for term in terms)


def _to_item(row: dict):
    item = list_item(
        item_id=str(row["id"]),
        label=str(row["title"]),
        source=SOURCE,
        provider=PROVIDER,
        domain=DOMAIN,
        attributes={
            "section": str(row["section"]),
            "page": int(row["page"]),
            "keywords": _keywords_text(row),
            "source": CATALOG_SOURCE,
            "version": _article_version(row),
            "applicable_models": APPLICABLE_MODELS,
            "effective_from": EFFECTIVE_FROM,
            "review_status": _article_review_status(row),
            "citation": _citation(row),
            "quote": _quote(row),
            "article_id": str(row["id"]),
        },
    )
    return _tag_item(item, _provenance())


def _read_result(row: dict) -> ToolResult:
    text = (
        f"【{row['title']}｜{row['section']}｜第{int(row['page'])}页】{row['body']}"
        f"（引用原文：{_quote(row)} 资料版本：{_article_version(row)}；"
        f"来源：{CATALOG_SOURCE}；适用车型：{APPLICABLE_MODELS}；"
        f"审核状态：{_article_review_status(row)}，非厂商官方审核。）"
        "以上为自造模拟车辆手册资料，非厂商官方手册，仅供开发与赛事演示，不构成维修建议。"
    )
    value = result(source=SOURCE, title="车辆手册", text=text, items=[_to_item(row)])
    return _tag_result(value, _provenance(unknowns=RESULT_UNKNOWNS))


def _find(article_id: str) -> dict | None:
    return next(
        (row for row in _articles()
         if str(row["id"]) == article_id or stable_id(str(row["id"])) == article_id),
        None,
    )


def _first_in_section(section: str) -> dict | None:
    return next((row for row in _articles() if _sections_match(section, str(row["section"]))), None)


def _unsupported(query: str, *, section: str | None = None) -> ToolResult:
    topic = f"“{query}”" if query else "该问题"
    hint = f"章节“{section}”内" if section else "自造模拟手册中"
    text = (
        f"无法从{hint}回答{topic}：没有匹配的手册条目。"
        "本知识库为自造模拟资料且未经厂商官方审核，不构成维修或安全建议；"
        "请查阅车辆厂商官方手册或联系授权服务点。"
    )
    return _tag_result(
        empty_result(source=SOURCE, title="模拟车辆手册", text=text, detail="manual_unsupported"),
        _provenance(unknowns=("manual_answer", "official_manual_verification")),
    )


async def manual_search(context: ToolContext, args: ManualSearch) -> ToolResult:
    """Search the mock manual by keyword hits and list matching articles."""
    del context
    terms = _hit_terms(args.query)
    scored = []
    for row in _articles():
        if args.section and not _sections_match(args.section, str(row["section"])):
            continue
        score = _score(row, terms)
        if score > 0:
            scored.append((score, row))
    if not scored:
        return _unsupported(args.query, section=args.section)
    scored.sort(key=lambda pair: (-pair[0], str(pair[1]["title"]), str(pair[1]["id"])))
    selected = [row for _, row in scored[: args.limit]]
    items = tuple(_to_item(row) for row in selected)
    text = f"找到{len(selected)}篇模拟手册条目（自造模拟知识库，版本 {CATALOG_VERSION}，非厂商官方手册）：" + "；".join(
        f"{index}. {row['title']}（{row['section']}，第{int(row['page'])}页）"
        for index, row in enumerate(selected, start=1)
    ) + "。每条结果均附引用原文与资料版本；模拟手册不构成官方维修建议。"
    value = result(source=SOURCE, title="模拟车辆手册", text=text, items=limited(items, args.limit))
    return _tag_result(value, _provenance(unknowns=RESULT_UNKNOWNS))


async def manual_read(context: ToolContext, args: ManualRead) -> ToolResult:
    """Read a manual article from a validated UI target, ID or section."""
    if context.ui_target is not None:
        item = require_target(context, domain=DOMAIN, kinds=("item",))
        row = _find(item.id)
        if row is None:
            raise ToolFailure("article_not_found")
        return _read_result(row)
    if args.article_id:
        row = _find(args.article_id)
        if row is None:
            raise ToolFailure("article_not_found")
        return _read_result(row)
    if args.section:
        row = _first_in_section(args.section)
        if row is None:
            raise ToolFailure("article_not_found")
        return _read_result(row)
    raise ToolFailure("ui_target_missing")


def register(registry: Registry, settings: Settings, amap: Amap) -> None:
    """Register manual tools. Mock-only: ``amap`` is accepted but never used."""
    del settings, amap
    for tool in (
        Tool("manual_search", Domain.MANUAL,
             "Search self-authored mock vehicle-manual articles by keyword and section. "
             "Metadata only; not a manufacturer-official manual.",
             ManualSearch, manual_search),
        Tool("manual_read", Domain.MANUAL,
             "Read one mock vehicle-manual article with its citation, version and unsupported answer. "
             "Never invents manual content.",
             ManualRead, manual_read),
    ):
        registry.register(tool)
