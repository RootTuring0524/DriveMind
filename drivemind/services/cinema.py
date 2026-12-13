"""Cinema domain tools (DSH S3 / F2 W05). Mock-only with deterministic seat maps.

Everything here derives from the self-authored ``data/cinema.json`` fixture: no
cinema API is queried, no showtime is real and no ticket is ever issued or paid
for. The fixture now carries explicit self-authored cinema coordinates and the
service exposes cross-domain **candidate items** for trip/navigation planning:
each showtime item carries cinema id/name/city/GCJ-02 coordinates, a computed
end time and an arrival-by deadline, and is explicitly labelled as a simulated
candidate (never a real booking).

Provenance policy: every result/item is ``source="mock"`` with
``Provenance(kind="simulated")`` over the static catalog observation window and
explicit unknowns for the facts a mock cinema cannot provide (real occupancy,
real ticket price, real transaction). No state is persisted; the simulated seat
lock is a deterministic response only.
"""

import hashlib
from datetime import datetime

from pydantic import Field

from drivemind.config import Settings
from drivemind.contracts import Domain, Provenance, SeatItem, ToolResult, Wire
from drivemind.core.registry import Registry, Tool, ToolFailure
from drivemind.core.state import ToolContext

from .amap import Amap
from .common import (
    ATTRIBUTE_DOMAIN, empty_result, gcj_location, haversine_m, limited, list_item, require_target, result, stable_id,
)
from .fixtures import city_location, load, normalize_city

DOMAIN = Domain.CINEMA.value
SOURCE = "mock"
PROVIDER = "fixture-cinema"
MAX_SEATS = 100
ARRIVAL_BUFFER_MIN = 15
CATALOG = load("cinema").get("catalog", {})
CATALOG_VERSION = str(CATALOG.get("version") or "w05-mock-1")
CATALOG_LICENSE = str(CATALOG.get("license") or "self-authored-mock-no-third-party")
OBSERVED_AT = datetime.fromisoformat(str(CATALOG.get("observed_at") or "2026-12-13T00:00:00+08:00"))
VALID_UNTIL = datetime.fromisoformat(str(CATALOG.get("valid_until") or "2027-01-12T00:00:00+08:00"))
PRICE_SCOPE = "simulated_ticket_price_cny"
CANDIDATE_KIND = "cinema_showtime"
MOVIE_UNKNOWNS = ("real_release_schedule",)
SHOWTIME_UNKNOWNS = ("real_occupancy", "real_ticket_price")
SEAT_UNKNOWNS = ("real_occupancy",)
BOOKING_UNKNOWNS = ("real_transaction", "real_ticket")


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


def _provenance(*, unknowns: tuple[str, ...] = SHOWTIME_UNKNOWNS,
                degraded: bool = False) -> Provenance:
    return Provenance(kind="simulated", provider=PROVIDER, observed_at=OBSERVED_AT,
                      valid_until=VALID_UNTIL, degraded=degraded, unknowns=unknowns)


def _tag_result(value: ToolResult, provenance: Provenance) -> ToolResult:
    return ToolResult.model_validate({**value.model_dump(), "provenance": provenance})


def _tag_item(item, provenance: Provenance):
    return type(item).model_validate({**item.model_dump(), "provenance": provenance})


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


def _cinema(cinema_id: object) -> dict | None:
    return _cinemas().get(str(cinema_id))


def _genre_matches(needle: str, genre: str) -> bool:
    wanted, value = needle.strip().casefold(), genre.casefold()
    return wanted in value or value in wanted


def _clock_to_minutes(text: str) -> int:
    hours, minutes = text.split(":")
    return int(hours) * 60 + int(minutes)


def _format_clock(minutes: int) -> str:
    total = max(0, min(minutes, 24 * 60 - 1))
    return f"{total // 60:02d}:{total % 60:02d}"


def _cinema_attributes(show: dict) -> dict[str, object]:
    """Cross-domain candidate fields: coordinates, time window, simulated price."""
    cinema = _cinema(show["cinema_id"]) or {}
    movie = _movie(show["movie_id"]) or {}
    start_min = _clock_to_minutes(str(show["start"]))
    duration_min = int(movie.get("duration_min") or 0)
    city = normalize_city(str(cinema.get("city") or ""))
    longitude = float(cinema.get("longitude") or 0.0)
    latitude = float(cinema.get("latitude") or 0.0)
    distance_m = haversine_m(city_location(city), gcj_location(longitude, latitude))
    return {
        "candidate_kind": CANDIDATE_KIND,
        "show_id": str(show["id"]),
        "movie_id": str(show["movie_id"]),
        "movie_title": str(movie.get("title") or ""),
        "cinema_id": str(show["cinema_id"]),
        "place_id": str(show["cinema_id"]),
        "cinema": str(show["cinema"]),
        "city": city,
        "latitude": latitude,
        "longitude": longitude,
        "address": str(cinema.get("address") or ""),
        "distance_m": distance_m,
        "distance_kind": "simulated_straight_line",
        "date": str(show["date"]),
        "start_time": str(show["start"]),
        "end_time": _format_clock(start_min + duration_min),
        "duration_min": duration_min,
        "arrival_by": _format_clock(start_min - ARRIVAL_BUFFER_MIN),
        "price_cny": int(show["price_cny"]),
        "price_scope": PRICE_SCOPE,
        "hall": str(show["hall"]),
    }


def _show_line(show: dict) -> str:
    attributes = _cinema_attributes(show)
    return (f"《{_movie_title(show['movie_id'])}》{show['date']} "
            f"{attributes['start_time']}-{attributes['end_time']}，{show['cinema']}{show['hall']}")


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


async def cinema_movies(context: ToolContext, args: CinemaMovies) -> ToolResult:
    """List the mock movie catalogue ordered by rating."""
    del context
    rows = [
        row for row in _movies()
        if (not args.city or normalize_city(str(row.get("city") or "")) == normalize_city(args.city))
        and (not args.genre or _genre_matches(args.genre, str(row.get("genre") or "")))
    ]
    if not rows:
        return _tag_result(
            empty_result(source=SOURCE, title="模拟影片",
                         text="没有找到符合条件的模拟影片，请调整城市或类型。"
                              "影片资料为自造模拟目录，不含真实排片或票房数据。"),
            _provenance(unknowns=("real_release_schedule", "real_box_office")),
        )
    rows.sort(key=lambda row: (-float(row["rating"]), str(row["title"]), str(row["id"])))
    selected = rows[: args.limit]
    items = tuple(
        _tag_item(
            list_item(
                item_id=str(row["id"]),
                label=str(row["title"]),
                source=SOURCE,
                provider=PROVIDER,
                domain=DOMAIN,
                attributes={
                    "movie_id": str(row["id"]),
                    "genre": str(row["genre"]),
                    "duration_min": int(row["duration_min"]),
                    "rating": float(row["rating"]),
                    "city": normalize_city(str(row.get("city") or "")),
                    "catalog_version": CATALOG_VERSION,
                },
            ),
            _provenance(unknowns=MOVIE_UNKNOWNS),
        )
        for row in selected
    )
    text = (
        f"共{len(selected)}部模拟影片（目录版本 {CATALOG_VERSION}）：" + "；".join(
            f"《{row['title']}》（{row['genre']}，{int(row['duration_min'])}分钟，评分{float(row['rating']):.1f}）"
            for row in selected
        ) + "。以上为自造模拟数据，不含真实影院排片、票房或购票信息。"
    )
    value = result(source=SOURCE, title="模拟影片", text=text, items=limited(items, args.limit))
    return _tag_result(value, _provenance(unknowns=("real_release_schedule", "real_box_office")))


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
    """List mock showtime candidates with movie, city and preferred-time filtering."""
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
        return _tag_result(
            empty_result(source=SOURCE, title="模拟场次",
                         text="没有找到符合条件的模拟场次，请调整影片、城市或时间。"
                              "排片为自造模拟候选，不含真实影院数据。"),
            _provenance(),
        )
    rows.sort(key=lambda row: (str(row["start"]), str(row["cinema"]), str(row["id"])))
    selected = rows[: args.limit]
    items = []
    for row in selected:
        attributes = _cinema_attributes(row)
        item = list_item(
            item_id=str(row["id"]),
            label=f"{_movie_title(row['movie_id'])} {row['start']}",
            source=SOURCE,
            provider=PROVIDER,
            domain=DOMAIN,
            attributes=attributes,
        )
        items.append(_tag_item(item, _provenance()))
    prefix = ""
    if fallback:
        prefix = f"没有{args.prefer_time}之后的模拟场次，以下为全部模拟场次。"
    text = prefix + f"共{len(selected)}个模拟场次候选（目录版本 {CATALOG_VERSION}）：" + "；".join(
        f"{_show_line(row)}，模拟票价{int(row['price_cny'])}元，建议{_cinema_attributes(row)['arrival_by']}前到达"
        for row in selected
    ) + "。场次与影院为自造模拟候选，真实排片、票价与座位占用未知，不支持真实购票。"
    value = result(source=SOURCE, title="模拟场次", text=text, items=limited(tuple(items), args.limit))
    return _tag_result(value, _provenance())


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
    extra = {
        "show_id": str(show["id"]),
        "cinema_id": str(show["cinema_id"]),
        "date": str(show["date"]),
        "start_time": str(show["start"]),
        "price_scope": PRICE_SCOPE,
    }
    items = []
    for row, number in shown:
        item = SeatItem(
            kind="seat",
            id=stable_id(show["id"], f"{row}{number}"),
            label=f"{row}排{number}座",
            source=SOURCE,
            provider=PROVIDER,
            provenance=_provenance(unknowns=SEAT_UNKNOWNS),
            row=row,
            number=number,
            available=layout[(row, number)],
            attributes={ATTRIBUTE_DOMAIN: DOMAIN, **extra},
        )
        items.append(item)
    available = sum(1 for value in layout.values() if value)
    text = f"{_show_line(show)} 模拟座位图：共{len(ordered)}个座位，可选{available}个。"
    if len(ordered) > MAX_SEATS:
        text += f"座位较多，仅展示前{MAX_SEATS}个。"
    text += "座位状态由确定性模拟算法生成，不反映真实影院占座，也不是真实影院数据。"
    value = result(source=SOURCE, title="模拟座位", text=text, items=items)
    return _tag_result(value, _provenance(unknowns=SEAT_UNKNOWNS))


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
    show_attributes = _cinema_attributes(show)
    booking_attributes = {
        key: show_attributes[key]
        for key in ("show_id", "movie_id", "cinema_id", "place_id", "cinema", "city",
                    "latitude", "longitude", "date", "start_time", "hall", "price_scope")
    }
    item = list_item(
        item_id=booking_id,
        label=f"模拟锁座 {_movie_title(show['movie_id'])} {seats_text}",
        source=SOURCE,
        provider=PROVIDER,
        domain=DOMAIN,
        attributes={
            **booking_attributes,
            "simulated": True,
            "booking_id": booking_id,
            "booking_state": "simulated_hold_candidate",
            "seats": seats_text,
            "seat_count": args.count,
            "total_price_cny": total,
            "payment_required": False,
            "transaction_performed": False,
        },
    )
    item = _tag_item(item, _provenance(unknowns=BOOKING_UNKNOWNS))
    text = (
        f"已为你完成模拟锁座：{_show_line(show)}，{seat_text}共{args.count}座，合计{total}元。"
        "本次为模拟锁座，不产生真实支付或出票，也不保留真实影院座位；"
        "同一场次与座位重复请求会返回相同的模拟锁座编号，但不存在真实订单，无法用于影院进场。"
    )
    value = result(source=SOURCE, title="模拟锁座", text=text, items=[item])
    return _tag_result(value, _provenance(unknowns=BOOKING_UNKNOWNS))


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
