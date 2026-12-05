"""Mock music catalogue tools shared by the base three domains.

The catalogue is a small self-authored fixture. No streaming service is queried
and the vehicle state is never touched, so ``music_search`` is safe in every
catalog (base3 and all10) and in every runtime mode.
"""

from pydantic import Field

from drivemind.contracts import Domain, ToolResult, Wire
from drivemind.core.registry import Registry, Tool
from drivemind.core.state import ToolContext

from .common import empty_result, list_item, limited, result
from .fixtures import fixture_items

DOMAIN = Domain.MUSIC.value
SOURCE = "mock"
PROVIDER = "fixture-music"


class MusicQuery(Wire):
    keywords: str | None = Field(default=None, min_length=1, max_length=40)
    artist: str | None = Field(default=None, min_length=1, max_length=40)
    genre: str | None = Field(default=None, min_length=1, max_length=20)
    limit: int = Field(default=5, ge=1, le=10, strict=True)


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
    return list_item(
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
        },
    )


def _summary_text(rows: list[dict]) -> str:
    parts = [
        f"《{row['title']}》- {row['artist']}（{row['genre']}，{int(row['duration_s']) // 60}分"
        f"{int(row['duration_s']) % 60}秒）"
        for row in rows
    ]
    return f"为你找到{len(rows)}首模拟歌曲：" + "；".join(parts) + "。以上为自造模拟音乐数据。"


async def music_search(context: ToolContext, args: MusicQuery) -> ToolResult:
    """Search the mock catalogue; the ordering is fixed and never random."""
    del context  # read-only tool: no vehicle change is staged
    rows = [row for row in fixture_items("music") if _matches(row, args)]
    rows.sort(key=lambda row: (str(row.get("artist") or ""), str(row.get("title") or ""), str(row["id"])))
    if not rows:
        return empty_result(source=SOURCE, title="模拟音乐库",
                            text="没有找到符合条件的模拟歌曲，请更换关键词、歌手或流派。")
    selected = rows[: args.limit]
    items = tuple(_to_item(row) for row in selected)
    return result(source=SOURCE, title="模拟音乐库", text=_summary_text(selected), items=limited(items, args.limit))


def register_music_tools(registry: Registry) -> None:
    """Register the mock music catalogue search tool."""
    registry.register(Tool(
        "music_search", Domain.MUSIC,
        "Search the self-authored mock music catalogue by keywords, artist or genre.",
        MusicQuery, music_search,
    ))
