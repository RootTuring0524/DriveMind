"""Resolve supported visual references against server-issued, ordered entries."""

import re
from collections.abc import Sequence

from drivemind.contracts import ResultView, ViewEntry, ViewReference
from drivemind.language.cntime import cn_int

ORDINAL = r"第(?P<number>[0-9]{1,3}|[零〇一二两三四五六七八九十百]{1,5})(?:个|条|家|项|座|位)"
DEICTIC = r"(?:这|那)(?:个|条|家|项|里|座|位)|(?:刚才|当前)?(?:选中|选好)(?:的那[个条项])?|就它"
ATTRIBUTE_ITEM = r"(?:那[个条家项]|一[个家处])"
WHICH_ITEM = r"哪[个条家项座位]"
ATTRIBUTE = (rf"(?P<attribute>最便宜|价格最低|最近(?=的?(?:{ATTRIBUTE_ITEM}|是?{WHICH_ITEM}|"
             rf"(?:呢|呀)?[。！!？?\s]*$))|评分最高)的?{ATTRIBUTE_ITEM}?")
REFERENCE = re.compile(rf"{ORDINAL}|{ATTRIBUTE}|{DEICTIC}")
INSPECT = re.compile(rf"(?:请)?(?:查看|选择|选中|就选|就|选)?\s*(?:{ORDINAL}|{ATTRIBUTE}|{DEICTIC})(?:的)?[。！!？?]?")
ATTRIBUTE_QUESTION = re.compile(
    rf"(?:请问)?(?:{WHICH_ITEM}\s*(?:最便宜|价格最低|最近|评分最高)|"
    rf"(?:最便宜|价格最低|最近|评分最高)的?是?{WHICH_ITEM})(?:呢|呀)?[。！!？?]?"
)
METRICS = {"最便宜": ("price_cny", min), "价格最低": ("price_cny", min),
           "最近": ("distance_m", min), "评分最高": ("rating", max)}


def visible_entries(reference: ViewReference, view: ResultView | None) -> list[ViewEntry] | None:
    if view is None or (reference.view_id, reference.revision) != (view.view_id, view.revision):
        return None
    entries = view.entries()
    ids = reference.visible_ids
    if len(set(ids)) != len(ids) or any(entry_id not in entries for entry_id in ids):
        return None
    if reference.selected_id is not None and reference.selected_id not in ids:
        return None
    return [entries[entry_id] for entry_id in ids]


def resolve_reference(query: str, entries: Sequence[ViewEntry], selected_id: str | None) -> ViewEntry | None:
    matches = list(REFERENCE.finditer(query))
    if len(matches) != 1:
        return None
    match = matches[0]
    if match["number"]:
        position = cn_int(match["number"])
        return entries[position - 1] if position is not None and 1 <= position <= len(entries) else None
    if match["attribute"] is None:
        return next((entry for entry in entries if entry.id == selected_id), None)
    metric, rank = METRICS[match["attribute"]]
    values = []
    for entry in entries:
        if entry.item is None:
            continue
        value = entry.item.attributes.get(metric, getattr(entry.item, metric, None))
        if type(value) not in (int, float):
            return None
        values.append((value, entry))
    if not values:
        return None
    best = rank(value for value, _ in values)
    candidates = [entry for value, entry in values if value == best]
    return candidates[0] if len(candidates) == 1 else None


def planning_view(target: ViewEntry) -> dict:
    item = target.model_dump(mode="json", exclude={"item": {"geometry"}})
    if item["item"] is not None:
        attributes = item["item"]["attributes"]
        item["item"]["attributes"] = {
            key: value[:100] if isinstance(value, str) else value for key, value in attributes.items()
        }
    return {"target": item}
