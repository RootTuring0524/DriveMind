"""Mock music catalogue tools shared by the base three domains.

The catalogue is a small self-authored fixture with declared catalog metadata
(version, license, observation window). No streaming service is queried, no
third-party audio is bundled and the vehicle state is never touched, so
``music_search`` is safe in every catalog (base3 and all10) and every mode.

Provenance policy: every result/item is labelled ``source="mock"`` and carries
``Provenance(kind="simulated")`` with the static catalog observation window.
The unknown fields state explicitly what this mock catalog cannot provide
(an audio stream / commercial licensing); it never pretends to be a music
provider response.
"""

from datetime import datetime

from pydantic import Field

from drivemind.contracts import Domain, Provenance, ToolResult, Wire
from drivemind.core.registry import Registry, Tool
from drivemind.core.state import ToolContext

from .common import empty_result, list_item, limited, result
from .fixtures import fixture_items, load

DOMAIN = Domain.MUSIC.value
SOURCE = "mock"
PROVIDER = "fixture-music"
CATALOG = load("music").get("catalog", {})
CATALOG_VERSION = str(CATALOG.get("version") or "w05-mock-1")
CATALOG_LICENSE = str(CATALOG.get("license") or "self-authored-mock-no-third-party")
OBSERVED_AT = datetime.fromisoformat(str(CATALOG.get("observed_at") or "2026-12-13T00:00:00+08:00"))
VALID_UNTIL = datetime.fromisoformat(str(CATALOG.get("valid_until") or "2027-01-12T00:00:00+08:00"))
ITEM_UNKNOWNS = ("audio_stream",)
RESULT_UNKNOWNS = ("audio_stream", "streaming_service")


class MusicQuery(Wire):
    keywords: str | None = Field(default=None, min_length=1, max_length=40)
    artist: str | None = Field(default=None, min_length=1, max_length=40)
    genre: str | None = Field(default=None, min_length=1, max_length=20)
    limit: int = Field(default=5, ge=1, le=10, strict=True)


def _provenance(*, unknowns: tuple[str, ...] = ITEM_UNKNOWNS,
                degraded: bool = False) -> Provenance:
    return Provenance(kind="simulated", provider=PROVIDER, observed_at=OBSERVED_AT,
                      valid_until=VALID_UNTIL, degraded=degraded, unknowns=unknowns)


def _tag_result(value: ToolResult, provenance: Provenance) -> ToolResult:
    return ToolResult.model_validate({**value.model_dump(), "provenance": provenance})


def _tag_item(item, provenance: Provenance):
    return type(item).model_validate({**item.model_dump(), "provenance": provenance})


def _text(row: dict) -> str:
    return " ".join(str(row.get(key) or "") for key in ("title", "artist", "album"))


def _contains(value: str | None, target: str) -> bool:
    """Selective, case-insensitive containment that keeps filtering deterministic."""
    if not value:
        return True
    needle = value.strip().casefold()
    candidate = target.casefold()
    return not needle or needle in candidate


def _matches(row: dict, args: MusicQuery) -> bool:
    if args.keywords and not _contains(args.keywords, _text(row)):
        return False
    if args.artist:
        artist = str(row.get("artist") or "")
        needle, candidate = args.artist.strip().casefold(), artist.casefold()
        if needle != candidate and needle not in candidate:
            return False
    if args.genre and not _contains(args.genre, str(row.get("genre") or "")):
        return False
    return True


def _to_item(row: dict):
    item = list_item(
        item_id=str(row["id"]),
        label=str(row["title"]),
        source=SOURCE,
        provider=PROVIDER,
        domain=DOMAIN,
        attributes={
            "artist": str(row["artist"]),
            "genre": str(row["genre"]),
            "duration_s": int(row["duration_s"]),
            "album": str(row["album"]) if row.get("album") else None,
            "license": CATALOG_LICENSE,
            "catalog_version": CATALOG_VERSION,
            "audio_available": False,
            "media_id": str(row["id"]),
        },
    )
    return _tag_item(item, _provenance())


def _summary_text(rows: list[dict]) -> str:
    parts = [
        f"《{row['title']}》- {row['artist']}（{row['genre']}，{int(row['duration_s']) // 60}分"
        f"{int(row['duration_s']) % 60}秒）"
        for row in rows
    ]
    return (
        f"为你找到{len(rows)}首模拟歌曲：" + "；".join(parts)
        + f"。以上为自造模拟音乐数据（目录版本 {CATALOG_VERSION}）：无第三方版权音频，"
          "不提供真实流媒体播放或商业授权，仅用于界面与点歌演示。"
    )


async def music_search(context: ToolContext, args: MusicQuery) -> ToolResult:
    """Search the mock catalogue; the ordering is fixed and never random."""
    del context  # read-only tool: no vehicle change is staged
    rows = [row for row in fixture_items("music") if _matches(row, args)]
    rows.sort(key=lambda row: (str(row.get("artist") or ""), str(row.get("title") or ""), str(row["id"])))
    if not rows:
        return _tag_result(
            empty_result(source=SOURCE, title="模拟音乐库",
                         text="没有找到符合条件的模拟歌曲，请更换关键词、歌手或流派。"
                              "本曲库为自造模拟目录，不联网检索第三方平台。"),
            _provenance(unknowns=RESULT_UNKNOWNS),
        )
    selected = rows[: args.limit]
    items = tuple(_to_item(row) for row in selected)
    value = result(source=SOURCE, title="模拟音乐库", text=_summary_text(selected),
                   items=limited(items, args.limit))
    return _tag_result(value, _provenance(unknowns=RESULT_UNKNOWNS))


def register_music_tools(registry: Registry) -> None:
    """Register the mock music catalogue search tool."""
    registry.register(Tool(
        "music_search", Domain.MUSIC,
        "Search the self-authored mock music catalogue by keywords, artist or genre. "
        "Metadata only: no audio stream or third-party rights.",
        MusicQuery, music_search,
    ))
