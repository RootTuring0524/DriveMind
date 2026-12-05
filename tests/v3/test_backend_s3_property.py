"""A5 UI order/attribute reference properties and structured view invariants.

These are property-style checks over generated permutations rather than a few
hard-coded sentences: whatever order the page reports, ordinal and numeric
attribute references must resolve deterministically, and stale/malformed view
snapshots must be rejected instead of guessed.
"""

import itertools
import random

import pytest

from drivemind.contracts import (
    BusinessData, Location, PlaceItem, ResultView, ToolResult, ViewEntry, ViewReference,
)
from drivemind.core.ui import METRICS, resolve_reference, visible_entries
from uuid import uuid4

COORDINATE = {"longitude": 121.400000, "latitude": 31.200000, "crs": "gcj02"}


def place(item_id: str, *, price: int, distance: int, rating: float, domain: str = "dining") -> PlaceItem:
    return PlaceItem(
        kind="dining", id=item_id, label=f"餐厅{item_id}", source="mock", provider="fixture-dining",
        location=Location.model_validate(COORDINATE), address="示例路",
        attributes={"domain": domain, "price_cny": price, "distance_m": distance, "rating": rating},
    )


def entries(items) -> list[ViewEntry]:
    return [ViewEntry(id=f"s1.{item.id}", label=item.label, source="mock", item=item) for item in items]


ITEMS = [
    place("alpha", price=59, distance=900, rating=4.4),
    place("beta", price=39, distance=1500, rating=4.8),
    place("gamma", price=79, distance=300, rating=4.1),
]
NUMERALS = ["一", "二", "三"]


def test_ordinal_resolution_follows_reported_order_for_every_permutation():
    for order in itertools.permutations(ITEMS):
        listed = entries(order)
        for index, item in enumerate(order):
            target = resolve_reference(f"第{NUMERALS[index]}个", listed, None)
            assert target is not None and target.item.id == item.id


@pytest.mark.parametrize("query,attribute,rank", [
    ("最便宜", "price_cny", min),
    ("价格最低", "price_cny", min),
    ("最近", "distance_m", min),
    ("评分最高", "rating", max),
])
def test_attribute_resolution_is_order_independent(query, attribute, rank):
    for order in itertools.permutations(ITEMS):
        listed = entries(order)
        target = resolve_reference(query, listed, None)
        values = [entry.item.attributes[attribute] for entry in listed]
        best = rank(values)
        assert target is not None
        assert target.item.attributes[attribute] == best


def test_metric_metadata_matches_runtime_reference_attributes():
    assert METRICS == {"最便宜": ("price_cny", min), "价格最低": ("price_cny", min),
                       "最近": ("distance_m", min), "评分最高": ("rating", max)}


def test_ties_and_missing_numbers_are_ambiguous_not_guessed():
    tied = [place("a", price=10, distance=100, rating=4.0),
            place("b", price=10, distance=200, rating=4.5)]
    assert resolve_reference("最便宜", entries(tied), None) is None
    missing = [place("a", price=10, distance=100, rating=4.0),
               place("b", price=10, distance=100, rating=4.5)]
    no_price = ViewEntry(id="s1.x", label="文本卡片", source="mock", item=None)
    assert resolve_reference("评分最高", entries(missing) + [no_price], None).item.id == "b"


def test_deictic_resolution_uses_reported_selection():
    listed = entries(ITEMS)
    assert resolve_reference("这个", listed, "s1.beta").item.id == "beta"
    assert resolve_reference("那个", listed, "s1.alpha").item.id == "alpha"
    assert resolve_reference("这个", listed, None) is None
    assert resolve_reference("这个", listed, "s1.unknown") is None


def test_ordinal_out_of_range_and_multi_reference_are_ambiguous():
    listed = entries(ITEMS)
    assert resolve_reference("第四个", listed, None) is None
    assert resolve_reference("第一个最便宜", listed, None) is None
    assert resolve_reference("没有指代的话", listed, None) is None


def test_random_permutations_cheapest_matches_minimum():
    generator = random.Random(20261205)
    for _ in range(20):
        items = [place(f"p{index}", price=generator.randrange(10, 100),
                       distance=generator.randrange(100, 5000),
                       rating=round(generator.uniform(3.0, 5.0), 1)) for index in range(5)]
        prices = [item.attributes["price_cny"] for item in items]
        if len(set(prices)) != len(prices):
            continue
        best = min(items, key=lambda item: item.attributes["price_cny"])
        for _ in range(5):
            shuffled = items[:]
            generator.shuffle(shuffled)
            target = resolve_reference("最便宜", entries(shuffled), None)
            assert target is not None and target.item.id == best.id


def make_view(visible_items) -> tuple[ResultView, list[ViewEntry]]:
    data = BusinessData(items=tuple(visible_items))
    cards = {"s1": ToolResult(source="mock", title="餐厅", text="结果", data=data)}
    view = ResultView(view_id=uuid4(), revision=3, cards=cards)
    return view, list(view.entries().values())


def reference_for(view: ResultView, ids, selected=None) -> ViewReference:
    return ViewReference(view_id=view.view_id, revision=view.revision,
                         visible_ids=tuple(ids), selected_id=selected)


def test_visible_entries_validates_snapshot_and_order():
    view, listed = make_view(ITEMS)
    ids = [entry.id for entry in listed]
    reordered = list(reversed(ids))
    resolved = visible_entries(reference_for(view, reordered), view)
    assert resolved is not None
    assert [entry.item.id for entry in resolved] == ["gamma", "beta", "alpha"]

    assert visible_entries(reference_for(view, ids, ids[0]), view)[0].item.id == "alpha"
    assert visible_entries(reference_for(view, ids, "s1.unknown"), view) is None
    assert visible_entries(reference_for(view, ["s1.alpha", "s1.alpha"]), view) is None
    assert visible_entries(reference_for(view, ["s1.missing"]), view) is None
    stale = ViewReference(view_id=view.view_id, revision=view.revision + 1, visible_ids=tuple(ids))
    assert visible_entries(stale, view) is None
    other = ViewReference(view_id=uuid4(), revision=view.revision, visible_ids=tuple(ids))
    assert visible_entries(other, view) is None


def test_result_view_entry_ids_are_contract_safe_and_stable():
    from drivemind.contracts import ViewEntryId

    view, listed = make_view(ITEMS)
    ids = [entry.id for entry in listed]
    assert ids == ["s1.alpha", "s1.beta", "s1.gamma"]
    for identifier in ids:
        assert ViewEntryId.__metadata__[0].pattern == r"^[a-zA-Z0-9_-]{1,64}(\.[a-zA-Z0-9_-]{1,64})?$"
        assert len(identifier) <= 129
    text_cards = {"s2": ToolResult(source="mock", title="提示", text="只有文本")}
    text_view = ResultView(view_id=uuid4(), revision=1, cards=text_cards)
    assert list(text_view.entries()) == ["s2"]


def test_permuted_order_round_trip_through_visible_entries():
    view, listed = make_view(ITEMS)
    ids = [entry.id for entry in listed]
    for order in itertools.permutations(ids):
        resolved = visible_entries(reference_for(view, order), view)
        assert resolved is not None
        for position, entry in enumerate(resolved, start=1):
            target = resolve_reference(f"第{NUMERALS[position - 1]}个", resolved, None)
            assert target is not None and target.id == entry.id
