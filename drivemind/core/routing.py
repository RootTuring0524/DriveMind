"""Select schemas using registered domains. Unrecognized requests keep the full catalog."""

import re

from drivemind.contracts import Domain
from .ui import REFERENCE

CUES = {
    Domain.VEHICLE: r"空调|温度|音量|声音|除湿|通风|换风|车(?:里|内).*(?:冷|热|闷)|冷|有点热|闷|撤销|重做|车辆状态",
    Domain.WEATHER: r"天气|气温|雨|下雪|晴天|多云|带伞",
    Domain.MUSIC: r"音乐|歌曲|歌手|歌单|播放|暂停|首歌|爱听",
    Domain.NAVIGATION: r"导航|路线|怎么走|怎么去|怎么开|地图|目的地|到达|途经",
    Domain.DINING: r"餐|吃|饿|渴|嗓子干|喝|咖啡|小食|饮料|饭店|饭馆|面馆|美食|早饭|午饭|晚饭|甜品|茶饮",
    Domain.ENERGY: r"充电|补能|电量|电桩|加油|续航|油站|油量|补油|汽油|柴油",
    Domain.CINEMA: r"电影|影片|票务|影厅|座位|排片|影院|场次",
    Domain.PARKING: r"停车|车位|泊车",
    Domain.TRIP: r"行程|旅行|日程|出行安排",
    Domain.MANUAL: r"手册|说明书|指示灯|故障灯|仪表",
}
CUES = {domain: re.compile(pattern) for domain, pattern in CUES.items()}

# Unknown independent clauses keep access to extension domains. Fragments used
# purely to connect clauses do not force a full catalog.
CONNECTOR = re.compile(r"^(?:(?:先|再|就|然后|否则|如果|若|要是|的话|无论如何|麻烦|请|帮我)\s*)+$")


def select_domains(query: str, *, clauses: list[str], ui_domain: Domain | None = None) -> set[Domain] | None:
    selected = {domain for domain, cue in CUES.items() if cue.search(query)}
    if ui_domain is not None:
        selected.add(ui_domain)
    if any(not CONNECTOR.fullmatch(clause)
           and not (ui_domain is not None and REFERENCE.search(clause))
           and not any(cue.search(clause) for cue in CUES.values())
           for clause in clauses):
        return None
    return selected or None
