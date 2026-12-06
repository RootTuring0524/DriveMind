"""Cinema domain tools (DSH S3). Mock-only with deterministic seat maps.

Everything here is derived from the self-authored ``data/cinema.json`` fixture:
no cinema API is queried, no showtime is real and no ticket is ever issued or
paid for. The AMap adapter is accepted only for the shared registration
signature and is not called.
"""

import hashlib

from pydantic import Field

from drivemind.config import Settings
from drivemind.contracts import Domain, ToolResult, Wire
from drivemind.core.registry import Registry, Tool, ToolFailure
from drivemind.core.state import ToolContext

from .amap import Amap
from .common import (
    ATTRIBUTE_DOMAIN, empty_result, list_item, limited, require_target, result, seat_item, stable_id,
)
from .fixtures import load, normalize_city

DOMAIN = Domain.CINEMA.value
SOURCE = "mock"
PROVIDER = "fixture-cinema"
MAX_SEATS = 100


class CinemaMovies(Wire):
    city: str | None = Field(default=None, min_length=1, max_length=30)
    genre: str | None = Field(default=None, min_length=1, max_length=20)
    limit: int = Field(default=10, ge=1, le=10, strict=True)


class CinemaShowtimes(Wire):
    movie_id: str | None = Field(default=None, min_length=1, max_length=64)
    city: str | None = Field(default=None, min_length=1, max_length=30)
    prefer_time: str | None = Field(default=None, pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")
    limit: int = Field(default=10, ge=1, le=10, strict=True)


class CinemaSeats(Wire):
    show_id: str | None = Field(default=None, min_length=1, max_length=64)
    count: int = Field(default=2, ge=1, le=6, strict=True)


class CinemaBook(Wire):
    show_id: str | None = Field(default=None, min_length=1, max_length=64)
    count: int = Field(default=2, ge=1, le=6, strict=True)


def _catalog() -> dict:
    return load("cinema")


def _movies() -> tuple[dict, ...]:
    return tuple(_catalog().get("movies", ()))


def _showtimes() -> tuple[dict, ...]:
    return tuple(_catalog().get("showtimes", ()))


def _cinemas() -> dict[str, dict]:
    return {str(row["id"]): row for row in _catalog().get("cinemas", ())}


def _movie(movie_id: object) -> dict | None:
    return next((row for row in _movies() if str(row["id"]) == str(movie_id)), None)


def _show(show_id: object) -> dict | None:
    return next((row for row in _showtimes() if str(row["id"]) == str(show_id)), None)


def _movie_title(movie_id: object) -> str:
    movie = _movie(movie_id)
    return str(movie["title"]) if movie else "未知影片"


def _genre_matches(needle: str, genre: str) -> bool:
    wanted, value = needle.strip().casefold(), genre.casefold()
    return wanted in value or value in wanted


def _layout(show: dict) -> dict[tuple[str, int], bool]:
    """Deterministic seat availability, stable across processes and hash seeds.

    Explicitly unavailable seats stay unavailable; every other seat is decided
    by a SHA-256 digest of ``show id + row + number`` (about 80% available).
    """
    rows = [str(row) for row in show.get("rows", ())]
    columns = int(show.get("columns", 0))
    blocked = {str(value) for value in show.get("unavailable", ())}
    layout: dict[tuple[str, int], bool] = {}
    for row in rows:
        for number in range(1, columns + 1):
            key = f"{row}{number}"
            if key in blocked:
                layout[(row, number)] = False
                continue
            digest = hashlib.sha256(f"{show['id']}:{key}".encode("utf-8")).digest()
            layout[(row, number)] = digest[0] % 5 != 0
    return layout


def _resolve_show(context: ToolContext, show_id: str | None) -> dict:
    """Resolve a showtime from the validated UI target first, then an explicit ID."""
    if context.ui_target is not None:
        item = require_target(context, domain=DOMAIN, kinds=("item",))
        value = item.attributes.get("show_id")
        if not isinstance(value, str) or not value:
            raise ToolFailure("ui_target_invalid")
        show = _show(value)
        if show is None:
            raise ToolFailure("show_not_found")
        return show
    if show_id:
        show = _show(show_id)
        if show is None:
            raise ToolFailure("show_not_found")
        return show
    raise ToolFailure("ui_target_missing")


def _best_block(show: dict, count: int) -> tuple[str, int] | None:
    """Find the best block of adjacent available seats, centre rows first."""
    rows = [str(row) for row in show.get("rows", ())]
    columns = int(show.get("columns", 0))
    if not rows or count > columns:
        return None
    layout = _layout(show)
    row_center = (len(rows) - 1) / 2
    row_order = sorted(range(len(rows)), key=lambda index: (abs(index - row_center), index))
    column_center = (columns + 1) / 2
    start_order = sorted(
        range(1, columns - count + 2),
        key=lambda start: (abs(start + (count - 1) / 2 - column_center), start),
    )
    for index in row_order:
        row = rows[index]
        for start in start_order:
            if all(layout[(row, number)] for number in range(start, start + count)):
                return row, start
    return None


def _show_line(show: dict) -> str:
    return f"《{_movie_title(show['movie_id'])}》{show['date']} {show['start']}，{show['cinema']}{show['hall']}"


async def cinema_movies(context: ToolContext, args: CinemaMovies) -> ToolResult:
    """List the mock movie catalogue ordered by rating."""
    del context
    rows = [
        row for row in _movies()
        if (not args.city or normalize_city(str(row.get("city") or "")) == normalize_city(args.city))
        and (not args.genre or _genre_matches(args.genre, str(row.get("genre") or "")))
    ]
    if not rows:
        return empty_result(source=SOURCE, title="模拟影片",
                            text="没有找到符合条件的模拟影片，请调整城市或类型。")
    rows.sort(key=lambda row: (-float(row["rating"]), str(row["title"]), str(row["id"])))
    selected = rows[: args.limit]
    items = tuple(
        list_item(
            item_id=str(row["id"]), label=str(row["title"]), source=SOURCE, provider=PROVIDER,
            domain=DOMAIN,
            attributes={
                "movie_id": str(row["id"]),
                "genre": str(row["genre"]),
                "duration_min": int(row["duration_min"]),
                "rating": float(row["rating"]),
            },
        )
        for row in selected
    )
    text = f"共{len(selected)}部模拟影片：" + "；".join(
        f"《{row['title']}》（{row['genre']}，{int(row['duration_min'])}分钟，评分{float(row['rating']):.1f}）"
        for row in selected
    ) + "。以上为自造模拟数据，不代表真实排片。"
    return result(source=SOURCE, title="模拟影片", text=text, items=limited(items, args.limit))


def _movie_id_from_target(context: ToolContext) -> str | None:
    """Best-effort movie reference from a previously displayed movie/showtime card."""
    target = context.ui_target
    if target is None or target.item is None:
        return None
    item = target.item
    if item.attributes.get(ATTRIBUTE_DOMAIN) != DOMAIN:
        return None
    value = item.attributes.get("movie_id")
    if isinstance(value, str) and value:
        return value
    return item.id if _movie(item.id) is not None else None


async def cinema_showtimes(context: ToolContext, args: CinemaShowtimes) -> ToolResult:
    """List mock showtimes with movie, city and preferred-time filtering."""
    movie_id = args.movie_id or _movie_id_from_target(context)
    cinemas = _cinemas()
    rows = list(_showtimes())
    if movie_id:
        rows = [row for row in rows if str(row["movie_id"]) == movie_id]
    if args.city:
        wanted = normalize_city(args.city)
        rows = [
            row for row in rows
            if normalize_city(str(cinemas.get(str(row["cinema_id"]), {}).get("city") or "")) == wanted
        ]
    fallback = False
    if args.prefer_time:
        later = [row for row in rows if str(row["start"]) >= args.prefer_time]
        if later:
            rows = later
        else:
            fallback = bool(rows)
    if not rows:
        return empty_result(source=SOURCE, title="模拟场次",
                            text="没有找到符合条件的模拟场次，请调整影片、城市或时间。")
    rows.sort(key=lambda row: (str(row["start"]), str(row["cinema"]), str(row["id"])))
    selected = rows[: args.limit]
    items = tuple(
        list_item(
            item_id=str(row["id"]),
            label=f"{_movie_title(row['movie_id'])} {row['start']}",
            source=SOURCE, provider=PROVIDER, domain=DOMAIN,
            attributes={
                "movie_id": str(row["movie_id"]),
                "cinema": str(row["cinema"]),
                "start_time": str(row["start"]),
                "date": str(row["date"]),
                "price_cny": int(row["price_cny"]),
                "hall": str(row["hall"]),
                "show_id": str(row["id"]),
            },
        )
        for row in selected
    )
    prefix = ""
    if fallback:
        prefix = f"没有{args.prefer_time}之后的模拟场次，以下为全部模拟场次。"
    text = prefix + f"共{len(selected)}个模拟场次：" + "；".join(
        f"{_show_line(row)}，票价{int(row['price_cny'])}元" for row in selected
    ) + "。以上为自造模拟数据。"
    return result(source=SOURCE, title="模拟场次", text=text, items=limited(items, args.limit))


async def cinema_seats(context: ToolContext, args: CinemaSeats) -> ToolResult:
    """Return the deterministic simulated seat map for one showtime."""
    show = _resolve_show(context, args.show_id)
    layout = _layout(show)
    ordered = [
        (str(row), number)
        for row in show.get("rows", ())
        for number in range(1, int(show.get("columns", 0)) + 1)
    ]
    shown = ordered[:MAX_SEATS]
    items = tuple(
        seat_item(
            item_id=stable_id(show["id"], f"{row}{number}"),
            label=f"{row}排{number}座",
            source=SOURCE, provider=PROVIDER, domain=DOMAIN,
            row=row, number_=number, available=layout[(row, number)],
            attributes={"show_id": str(show["id"])},
        )
        for row, number in shown
    )
    available = sum(1 for value in layout.values() if value)
    text = f"{_show_line(show)} 模拟座位图：共{len(ordered)}个座位，可选{available}个。"
    if len(ordered) > MAX_SEATS:
        text += f"座位较多，仅展示前{MAX_SEATS}个。"
    text += "座位状态由确定性模拟算法生成，不是真实影院数据。"
    return result(source=SOURCE, title="模拟座位", text=text, items=items)


async def cinema_book(context: ToolContext, args: CinemaBook) -> ToolResult:
    """Simulate locking adjacent seats; never performs a real transaction."""
    show = _resolve_show(context, args.show_id)
    block = _best_block(show, args.count)
    if block is None:
        raise ToolFailure("no_adjacent_seats")
    row, start = block
    seats = [f"{row}{number}" for number in range(start, start + args.count)]
    seats_text = ",".join(seats)
    booking_id = stable_id(show["id"], seats_text)
    total = int(show["price_cny"]) * args.count
    if args.count == 1:
        seat_text = f"{row}排{start}座"
    else:
        seat_text = f"{row}排{start}至{start + args.count - 1}座"
    item = list_item(
        item_id=booking_id,
        label=f"模拟锁座 {_movie_title(show['movie_id'])} {seats_text}",
        source=SOURCE, provider=PROVIDER, domain=DOMAIN,
        attributes={
            "simulated": True,
            "show_id": str(show["id"]),
            "seats": seats_text,
            "total_price_cny": total,
            "booking_id": booking_id,
        },
    )
    text = (
        f"已为你完成模拟锁座：{_show_line(show)}，{seat_text}共{args.count}座，合计{total}元。"
        "本次为模拟锁座，不产生真实支付或出票。"
    )
    return result(source=SOURCE, title="模拟锁座", text=text, items=[item])


def register(registry: Registry, settings: Settings, amap: Amap) -> None:
    """Register cinema tools. Mock-only: ``amap`` is accepted but never used."""
    del settings, amap
    for tool in (
        Tool("cinema_movies", Domain.CINEMA,
             "List the self-authored mock movie catalogue (titles, genres, ratings, duration). "
             "Use for which movies exist; not for cinema showtimes.",
             CinemaMovies, cinema_movies),
        Tool("cinema_showtimes", Domain.CINEMA,
             "List deterministic mock cinema showtimes/排片 (what time a movie plays at a cinema) "
             "by movie and city; can prefer a start time.",
             CinemaShowtimes, cinema_showtimes),
        Tool("cinema_seats", Domain.CINEMA,
             "Show the deterministic simulated seat map of one mock showtime.",
             CinemaSeats, cinema_seats),
        Tool("cinema_book", Domain.CINEMA,
             "Simulate locking adjacent seats on a mock showtime; never a real transaction.",
             CinemaBook, cinema_book),
    ):
        registry.register(tool)
