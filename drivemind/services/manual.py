"""Vehicle manual domain tools (DSH S3). Self-authored mock knowledge base.

Articles come from ``data/manual.json``; search scoring is a deterministic
keyword-hit count over title, keywords and body. Reading never touches vehicle
state and never calls an external service.
"""

import re

from pydantic import Field

from drivemind.config import Settings
from drivemind.contracts import Domain, ToolResult, Wire
from drivemind.core.registry import Registry, Tool, ToolFailure
from drivemind.core.state import ToolContext

from .amap import Amap
from .common import empty_result, list_item, limited, require_target, result, stable_id
from .fixtures import fixture_items

DOMAIN = Domain.MANUAL.value
SOURCE = "mock"
PROVIDER = "fixture-manual"
_SEPARATORS = re.compile(r"[\s,，、;；/|]+")
MAX_SEARCH_TERMS = 12


class ManualSearch(Wire):
    query: str = Field(min_length=1, max_length=60)
    section: str | None = Field(default=None, min_length=1, max_length=30)
    limit: int = Field(default=5, ge=1, le=10, strict=True)


class ManualRead(Wire):
    article_id: str | None = Field(default=None, min_length=1, max_length=64)
    section: str | None = Field(default=None, min_length=1, max_length=30)


def _articles() -> tuple[dict, ...]:
    return fixture_items("manual")


def _keywords_text(row: dict) -> str:
    values = row.get("keywords")
    return ",".join(str(value) for value in values) if isinstance(values, list) else ""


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
    return list_item(
        item_id=str(row["id"]),
        label=str(row["title"]),
        source=SOURCE,
        provider=PROVIDER,
        domain=DOMAIN,
        attributes={
            "section": str(row["section"]),
            "page": int(row["page"]),
            "keywords": _keywords_text(row),
        },
    )


def _read_result(row: dict) -> ToolResult:
    text = (
        f"【{row['title']}｜{row['section']}｜第{int(row['page'])}页】{row['body']}"
        "（以上为自造模拟车辆手册资料，非厂商官方手册，仅供开发与赛事演示。）"
    )
    return result(source=SOURCE, title="车辆手册", text=text, items=[_to_item(row)])


def _find(article_id: str) -> dict | None:
    return next(
        (row for row in _articles()
         if str(row["id"]) == article_id or stable_id(str(row["id"])) == article_id),
        None,
    )


def _first_in_section(section: str) -> dict | None:
    return next((row for row in _articles() if _sections_match(section, str(row["section"]))), None)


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
        return empty_result(source=SOURCE, title="模拟车辆手册",
                            text="没有找到匹配的模拟手册条目，请更换关键词或章节。")
    scored.sort(key=lambda pair: (-pair[0], str(pair[1]["title"]), str(pair[1]["id"])))
    selected = [row for _, row in scored[: args.limit]]
    items = tuple(_to_item(row) for row in selected)
    text = f"找到{len(selected)}篇模拟手册条目：" + "；".join(
        f"{index}. {row['title']}（{row['section']}，第{int(row['page'])}页）"
        for index, row in enumerate(selected, start=1)
    ) + "。以上为自造模拟数据。"
    return result(source=SOURCE, title="模拟车辆手册", text=text, items=limited(items, args.limit))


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
             "Search self-authored mock vehicle-manual articles by keyword and section.",
             ManualSearch, manual_search),
        Tool("manual_read", Domain.MANUAL,
             "Read one mock vehicle-manual article from a UI target, ID or section.",
             ManualRead, manual_read),
    ):
        registry.register(tool)
