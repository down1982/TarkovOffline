"""
TarkovOffline - Open-Source Data Sync & Algorithmic DAG Layout Generator
Uses the official tarkov.dev JSON API: https://json.tarkov.dev/

Usage:
  py scripts/sync_tarkov_dev.py                         # Fetch fresh PvE & PvP Chinese data from json.tarkov.dev
  py scripts/sync_tarkov_dev.py --from-cache <dir>      # Build public/data/*.json from previously downloaded JSONs
  py scripts/sync_tarkov_dev.py --relayout-local        # Recompute DAG layout & sanitize existing public/data/*.json
"""

import argparse
import collections
import json
import os
import re
import urllib.parse
import urllib.request

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "public", "data")
UPLOADS_DIR = os.path.join(BASE_DIR, "public", "uploads")
JSON_API_BASE = "https://json.tarkov.dev"

TRADER_ORDER = [
    ("54cb50c76803fa8b248b4571", "Prapor", "Prapor (俄商)"),
    ("54cb57776803fa99248b456e", "Therapist", "Therapist (医商)"),
    ("579dc571d53a0658a154fbec", "Fence", "Fence (黑商)"),
    ("58330581ace78e27b8b10cee", "Skier", "Skier (配件商)"),
    ("5935c25fb3acc3127c3d8cd9", "Peacekeeper", "Peacekeeper (美商)"),
    ("5a7c2eca46aef81a7ca2145d", "Mechanic", "Mechanic (机械师)"),
    ("5ac3b934156ae10c4430e83c", "Ragman", "Ragman (服装商)"),
    ("5c0647fdd443bc2504c2d371", "Jaeger", "Jaeger (猎人)"),
    ("638f541a29ffd1183d187f57", "Lightkeeper", "Lightkeeper (灯塔守夜人)"),
    ("656f0f98d80a697f855d34b1", "BTR司机", "BTR司机"),
    ("6617beeaa9cfa777ca915b7c", "竞技场裁判", "竞技场裁判 (Ref)"),
]

CURRENCY_CODES = {
    "5449016a4bdc2d6f028b456f": "RUB",
    "5696686a4bdc2da3298b456a": "USD",
    "569668774bdc2da2298b4568": "EUR",
}

# Season 2: UNTAR Control (1.4.0 PvP Seasonal exclusive storyline — not yet in json.tarkov.dev/pvp-season/tasks)
SEASON2_UNTAR_TASKS = [
    {
        "id": "untar-peace-begins-with-me",
        "title": "[UNTAR 管控] 和平从我而始",
        "trader": "Peacekeeper",
        "trader_id": "5935c25fb3acc3127c3d8cd9",
        "level": "Lv.1",
        "objectives": [
            "在中心区、立交桥、塔科夫街区、海关、森林、海岸线或灯塔消灭 Scav ×5",
            "（可选）从 Peacekeeper 处购买并装备 UNTAR 电台",
            "不要攻击 UNTAR 官兵",
        ],
        "objective_types": ["shoot", "useItem", "taskStatus"],
        "wiki_url": "https://escapefromtarkov.fandom.com/wiki/Peace_Begins_with_Me",
    },
    {
        "id": "untar-reshaping-the-market",
        "title": "[UNTAR 管控] 重塑市场",
        "trader": "Peacekeeper",
        "trader_id": "5935c25fb3acc3127c3d8cd9",
        "level": "Lv.1",
        "objectives": [
            "全服合作任务：向 Peacekeeper 上交满容量远征燃料罐或金属燃料罐（共同解锁欧元跳蚤市场）",
        ],
        "objective_types": ["giveItem"],
        "wiki_url": "https://escapefromtarkov.fandom.com/wiki/Reshaping_the_Market",
    },
    {
        "id": "untar-lay-the-cable",
        "title": "[UNTAR 管控] 铺设电缆",
        "trader": "Peacekeeper",
        "trader_id": "5935c25fb3acc3127c3d8cd9",
        "level": "Lv.1",
        "objectives": [
            "在海关新加油站上方 UNTAR 哨所小屋藏匿电子/能量元件",
            "在海关 UN 检查站撤离点小屋藏匿电子/能量元件",
            "在立交桥商场南侧 UNTAR 营地储物区藏匿电子/能量元件",
            "在立交桥海关转移点附近乌拉尔卡车旁藏匿电子/能量元件",
            "不要攻击 UNTAR 官兵（攻击会导致任务失败重置）",
        ],
        "objective_types": ["plantItem", "plantItem", "plantItem", "plantItem", "taskStatus"],
        "wiki_url": "https://escapefromtarkov.fandom.com/wiki/Lay_the_Cable",
    },
    {
        "id": "untar-rerouting",
        "title": "[UNTAR 管控] 路线重定向…",
        "trader": "Peacekeeper",
        "trader_id": "5935c25fb3acc3127c3d8cd9",
        "level": "Lv.1",
        "objectives": [
            "在森林 UNTAR 移动部队车辆附近找到并取得情报报告",
            "将情报报告上交给 Peacekeeper",
            "在森林消灭任意目标 ×10",
            "不要攻击 UNTAR 官兵",
        ],
        "objective_types": ["findQuestItem", "giveQuestItem", "shoot", "taskStatus"],
        "wiki_url": "https://escapefromtarkov.fandom.com/wiki/Rerouting...",
    },
    {
        "id": "untar-decapitate-the-hydra",
        "title": "[UNTAR 管控] 斩首九头蛇",
        "trader": "Peacekeeper",
        "trader_id": "5935c25fb3acc3127c3d8cd9",
        "level": "Lv.1",
        "objectives": [
            "在任意地图消灭任意首领（Boss）×3（完成后解锁美商 LL1 购买 AFAK / Surv12）",
        ],
        "objective_types": ["shoot"],
        "wiki_url": "https://escapefromtarkov.fandom.com/wiki/Decapitate_the_Hydra",
    },
    {
        "id": "untar-in-and-out",
        "title": "[UNTAR 管控] 快进快出",
        "trader": "Skier",
        "trader_id": "58330581ace78e27b8b10cee",
        "level": "Lv.1",
        "objectives": [
            "在储备站指定地点藏匿钥匙并获取 UNTAR 移动部队情报",
            "经储备站至森林转移撤离并上交情报",
        ],
        "objective_types": ["plantItem", "extract"],
        "wiki_url": "https://escapefromtarkov.fandom.com/wiki/In_and_Out",
    },
    {
        "id": "untar-full-disclosure",
        "title": "[UNTAR 管控] 全面披露",
        "trader": "Peacekeeper",
        "trader_id": "5935c25fb3acc3127c3d8cd9",
        "level": "Lv.1",
        "objectives": [
            "收集并上交在战局中找到的非 UN 制式武器与装备",
        ],
        "objective_types": ["giveItem"],
        "wiki_url": "https://escapefromtarkov.fandom.com/wiki/Full_Disclosure",
    },
    {
        "id": "untar-vanguard",
        "title": "[UNTAR 管控] 先锋",
        "trader": "Peacekeeper",
        "trader_id": "5935c25fb3acc3127c3d8cd9",
        "level": "Lv.1",
        "objectives": [
            "在指定地图消灭 Scav 目标，推进 UNTAR 管控行动",
        ],
        "objective_types": ["shoot"],
        "wiki_url": "https://escapefromtarkov.fandom.com/wiki/Vanguard",
    },
    {
        "id": "untar-radio-silence",
        "title": "[UNTAR 管控] 无线电静默",
        "trader": "Peacekeeper",
        "trader_id": "5935c25fb3acc3127c3d8cd9",
        "level": "Lv.20",
        "objectives": [
            "携带便携 GPS 导航仪，在塔科夫街区、海关与立交桥共 5 处点位安放信号干扰器（解锁 UNTAR 医疗箱与 FAMAS G2）",
        ],
        "objective_types": ["mark"],
        "wiki_url": "https://escapefromtarkov.fandom.com/wiki/Radio_Silence",
    },
    {
        "id": "untar-roll-call",
        "title": "[UNTAR 管控] 点名",
        "trader": "Peacekeeper",
        "trader_id": "5935c25fb3acc3127c3d8cd9",
        "level": "Lv.20",
        "objectives": [
            "推进 UNTAR 管控中期任务线（完成「无线电静默」后解锁）",
        ],
        "objective_types": ["taskStatus"],
        "wiki_url": "https://escapefromtarkov.fandom.com/wiki/Roll_Call",
    },
    {
        "id": "untar-battlefield-grapevine-1",
        "title": "[UNTAR 管控] 战地小道消息 - 1",
        "trader": "Peacekeeper",
        "trader_id": "5935c25fb3acc3127c3d8cd9",
        "level": "Lv.20",
        "objectives": [
            "完成 UNTAR 管控中期情报任务（第 1 部分）",
        ],
        "objective_types": ["findQuestItem"],
        "wiki_url": "https://escapefromtarkov.fandom.com/wiki/Battlefield_Grapevine_-_Part_1",
    },
    {
        "id": "untar-battlefield-grapevine-2",
        "title": "[UNTAR 管控] 战地小道消息 - 2",
        "trader": "Peacekeeper",
        "trader_id": "5935c25fb3acc3127c3d8cd9",
        "level": "Lv.20",
        "objectives": [
            "完成 UNTAR 管控中期情报任务（第 2 部分）",
        ],
        "objective_types": ["findQuestItem"],
        "wiki_url": "https://escapefromtarkov.fandom.com/wiki/Battlefield_Grapevine_-_Part_2",
    },
    {
        "id": "untar-crisis-of-confidence",
        "title": "[UNTAR 管控] 信心危机",
        "trader": "Peacekeeper",
        "trader_id": "5935c25fb3acc3127c3d8cd9",
        "level": "Lv.25",
        "objectives": [
            "推进 UNTAR 管控中后期任务（完成后解锁 UNTAR 防弹插板箱）",
        ],
        "objective_types": ["taskStatus"],
        "wiki_url": "https://escapefromtarkov.fandom.com/wiki/Crisis_of_Confidence",
    },
    {
        "id": "untar-counterattack",
        "title": "[UNTAR 管控] 反击",
        "trader": "Peacekeeper",
        "trader_id": "5935c25fb3acc3127c3d8cd9",
        "level": "Lv.25",
        "objectives": [
            "推进 UNTAR 管控后期作战任务",
        ],
        "objective_types": ["shoot"],
        "wiki_url": "https://escapefromtarkov.fandom.com/wiki/Counterattack",
    },
    {
        "id": "untar-winter-fishing",
        "title": "[UNTAR 管控] 冬季捕鱼",
        "trader": "Peacekeeper",
        "trader_id": "5935c25fb3acc3127c3d8cd9",
        "level": "Lv.25",
        "objectives": [
            "推进 UNTAR 管控后期任务（完成后解锁终局分支）",
        ],
        "objective_types": ["findQuestItem"],
        "wiki_url": "https://escapefromtarkov.fandom.com/wiki/Winter_Fishing",
    },
    {
        "id": "untar-field-tribunal",
        "title": "[UNTAR 管控] 战地法庭",
        "trader": "Peacekeeper",
        "trader_id": "5935c25fb3acc3127c3d8cd9",
        "level": "Lv.30",
        "objectives": [
            "UNTAR 管控终局分支任务之一（完成后解锁 UNTAR 弹匣箱）",
        ],
        "objective_types": ["taskStatus"],
        "wiki_url": "https://escapefromtarkov.fandom.com/wiki/Field_Tribunal",
    },
    {
        "id": "untar-damage-control",
        "title": "[UNTAR 管控] 损害管制",
        "trader": "Peacekeeper",
        "trader_id": "5935c25fb3acc3127c3d8cd9",
        "level": "Lv.30",
        "objectives": [
            "UNTAR 管控终局分支任务之一（完成后解锁 UNTAR 弹匣箱）",
        ],
        "objective_types": ["taskStatus"],
        "wiki_url": "https://escapefromtarkov.fandom.com/wiki/Damage_Control",
    },
]

SEASON2_UNTAR_EDGES = [
    ("untar-peace-begins-with-me", "untar-lay-the-cable"),
    ("untar-lay-the-cable", "untar-rerouting"),
    ("untar-rerouting", "untar-decapitate-the-hydra"),
    ("untar-decapitate-the-hydra", "untar-in-and-out"),
    ("untar-decapitate-the-hydra", "untar-full-disclosure"),
    ("untar-full-disclosure", "untar-vanguard"),
    ("untar-vanguard", "untar-radio-silence"),
    ("untar-radio-silence", "untar-roll-call"),
    ("untar-roll-call", "untar-battlefield-grapevine-1"),
    ("untar-battlefield-grapevine-1", "untar-battlefield-grapevine-2"),
    ("untar-battlefield-grapevine-2", "untar-crisis-of-confidence"),
    ("untar-crisis-of-confidence", "untar-counterattack"),
    ("untar-counterattack", "untar-winter-fishing"),
    ("untar-winter-fishing", "untar-field-tribunal"),
    ("untar-winter-fishing", "untar-damage-control"),
]

# Holiday seasonal event quest confirmed in EFT 1.4.0.1.49629 (not listed in static API pool)
SEASONAL_EVENTS = [
    {
        "id": "event-christmas-dinner",
        "title": "圣诞晚餐",
        "trader": "Prapor",
        "trader_id": "54cb50c76803fa8b248b4571",
        "trader_avatar": "./uploads/trader/54cb50c76803fa8b248b4571.webp",
        "level": "Lv.1",
        "modes": ["pvp", "pve"],
        "faction": "all",
        "is_kappa": False,
        "is_event": True,
        "objectives": [
            "上交在战局中找到的咸狗牛肉肠 ×5",
            "上交在战局中找到的豌豆罐头 ×5",
            "上交在战局中找到的DevilDog蛋黄酱 ×5",
            "上交在战局中找到的Tarkovskaya瓶装伏特加 ×1",
            "上交在战局中找到的Dan Jackiel瓶装威士忌 ×1",
            "上交在战局中找到的一罐酸黄瓜 ×3",
        ],
        "wiki_url": "https://escapefromtarkov.fandom.com/wiki/Christmas_Dinner",
        "item_requirements": [
            ("635a758bfefc88a93f021b8a", "咸狗牛肉肠", 5, True),
            ("57347d692459774491567cf1", "豌豆罐头", 5, True),
            ("5bc9b156d4351e00367fbce9", "DevilDog蛋黄酱", 5, True),
            ("5d40407c86f774318526545a", "Tarkovskaya瓶装伏特加", 1, True),
            ("5d403f9186f7743cac3f229b", "Dan Jackiel瓶装威士忌", 1, True),
            ("67586af7036d7f3da60c3612", "一罐酸黄瓜", 3, True),
        ],
    }
]

CARD_WIDTH = 260
COL_GAP = 50
COL_STEP = CARD_WIDTH + COL_GAP  # 310px
ROW_STEP = 270
MAX_COLS_PER_TRADER = 5
TRADER_BLOCK_GAP = 220


def parse_level_num(level_str):
    m = re.search(r"(\d+)", str(level_str or "1"))
    return int(m.group(1)) if m else 1


def to_relative_asset(path_str):
    if not path_str:
        return ""
    if path_str.startswith("/uploads/"):
        return "." + path_str
    return path_str


def local_item_icon(item_id, fallback_url=""):
    rel = f"uploads/base/{item_id}-base-image.webp"
    if os.path.exists(os.path.join(BASE_DIR, "public", rel)):
        return "./" + rel
    return fallback_url or f"./{rel}"


def local_hideout_icon(station_id, fallback_url=""):
    for ext in ("webp", "png"):
        rel = f"uploads/hideout/{station_id}.{ext}"
        if os.path.exists(os.path.join(BASE_DIR, "public", rel)):
            return "./" + rel
    return fallback_url or "./uploads/hideout/hideout.webp"


def fetch_json(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": "TarkovOffline/2.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def compute_topological_layout(tasks, edges, traders_list, sections_list):
    """
    Original Sugiyama-style topological layering per trader block.
    Produces clean, collision-free (x, y) coordinates for traders, sections, and tasks.
    """
    tasks_by_id = {str(t["id"]): t for t in tasks}

    parents_map = collections.defaultdict(list)
    for e in edges:
        f_id = str(e.get("from_task_id", ""))
        t_id = str(e.get("to_task_id", ""))
        if f_id in tasks_by_id and t_id in tasks_by_id:
            if tasks_by_id[f_id]["trader"] == tasks_by_id[t_id]["trader"]:
                parents_map[t_id].append(f_id)

    tasks_by_trader = collections.defaultdict(list)
    for t in tasks:
        tasks_by_trader[t["trader"]].append(t)

    trader_meta_by_short = {short: (tid, full) for tid, short, full in TRADER_ORDER}
    ordered_shorts = [short for _, short, _ in TRADER_ORDER]
    for tr_short in sorted(tasks_by_trader.keys()):
        if tr_short not in ordered_shorts:
            ordered_shorts.append(tr_short)

    sections_by_trader_key = collections.defaultdict(list)
    for s in sections_list:
        parts = str(s.get("key", "")).split(":")
        if len(parts) >= 2:
            sections_by_trader_key[f"trader:{parts[1]}"].append(s)

    traders_by_key = {t["key"]: t for t in traders_list}

    cursor_x = 80.0
    for tr_short in ordered_shorts:
        t_group = tasks_by_trader.get(tr_short, [])
        if not t_group:
            continue

        depth = {}
        visiting = set()

        def get_depth(tid):
            if tid in depth:
                return depth[tid]
            if tid in visiting:
                return 0
            visiting.add(tid)
            ps = parents_map.get(tid, [])
            d = 0 if not ps else max(get_depth(p) for p in ps) + 1
            visiting.remove(tid)
            depth[tid] = d
            return d

        for t in t_group:
            get_depth(str(t["id"]))

        layers = collections.defaultdict(list)
        for t in t_group:
            layers[depth[str(t["id"])]].append(t)

        max_cols_used = 1
        y_cursor = 220.0
        for layer_idx in sorted(layers.keys()):
            layer_tasks = sorted(
                layers[layer_idx],
                key=lambda x: (
                    0 if x.get("is_event") else 1,
                    parse_level_num(x.get("level")),
                    0 if x.get("is_kappa") else 1,
                    x.get("title", ""),
                ),
            )
            cols_this_row = min(len(layer_tasks), MAX_COLS_PER_TRADER)
            max_cols_used = max(max_cols_used, cols_this_row)

            for idx, task in enumerate(layer_tasks):
                col = idx % MAX_COLS_PER_TRADER
                sub_row = idx // MAX_COLS_PER_TRADER
                task["base_x"] = round(cursor_x + col * COL_STEP, 1)
                task["base_y"] = round(y_cursor + sub_row * ROW_STEP, 1)

            num_sub_rows = (len(layer_tasks) + MAX_COLS_PER_TRADER - 1) // MAX_COLS_PER_TRADER
            y_cursor += num_sub_rows * ROW_STEP

        block_width = max_cols_used * COL_STEP - COL_GAP
        center_x = cursor_x + block_width / 2.0

        tr_id, _ = trader_meta_by_short.get(tr_short, ("", tr_short))
        tr_key = f"trader:{tr_id}"
        if tr_key in traders_by_key:
            traders_by_key[tr_key]["x"] = round(center_x - 90.0, 1)
            traders_by_key[tr_key]["y"] = 20.0
            traders_by_key[tr_key]["avatar"] = to_relative_asset(traders_by_key[tr_key].get("avatar", ""))

        secs = sections_by_trader_key.get(tr_key, [])
        if secs:
            sec_span = min(block_width, max(1, len(secs) - 1) * 190.0)
            sec_start_x = center_x - sec_span / 2.0 - 65.0
            step = sec_span / max(1, len(secs) - 1) if len(secs) > 1 else 0.0
            for s_idx, sec in enumerate(secs):
                sec["x"] = round(sec_start_x + s_idx * step, 1)
                sec["y"] = 135.0

        cursor_x += block_width + TRADER_BLOCK_GAP


def format_objective_text(obj, tk_zh):
    desc = tk_zh.get(obj.get("description", ""), obj.get("description", "")).strip()
    count = obj.get("count")
    if isinstance(count, (int, float)) and count > 1 and str(int(count)) not in desc:
        desc = f"{desc} ×{int(count)}"
    return desc


def sync_from_json_api(cache_dir=None):
    def load_ep(local_name, remote_path):
        if cache_dir:
            p = os.path.join(cache_dir, local_name)
            with open(p, "r", encoding="utf-8") as f:
                return json.load(f)
        return fetch_json(f"{JSON_API_BASE}{remote_path}")

    print("[*] Loading tarkov.dev JSON datasets (PvE + PvP + PvPS + zh)...")
    traders_raw = load_ep("traders.json", "/pve/traders")["data"]
    traders_zh = load_ep("traders_zh_dict.json", "/pve/traders_zh")["data"]
    tasks_pve_raw = load_ep("tasks.json", "/pve/tasks")["data"]["tasks"]
    tasks_pve_zh = load_ep("tasks_zh_dict.json", "/pve/tasks_zh")["data"]
    tasks_pvp_raw = load_ep("tasks_pvp.json", "/regular/tasks")["data"]["tasks"]
    tasks_pvp_zh = load_ep("tasks_pvp_zh.json", "/regular/tasks_zh")["data"]
    tasks_pvps_raw = load_ep("tasks_pvps.json", "/pvp-season/tasks")["data"]["tasks"]
    tasks_pvps_zh = load_ep("tasks_pvps_zh.json", "/pvp-season/tasks_zh")["data"]
    hideout_raw = load_ep("hideout.json", "/pve/hideout")["data"]
    hideout_zh = load_ep("hideout_zh_dict.json", "/pve/hideout_zh")["data"]
    items_raw = load_ep("items.json", "/pve/items")["data"]["items"]
    items_zh = load_ep("items_zh_dict.json", "/pve/items_zh")["data"]

    trader_id_to_short = {tid: short for tid, short, _ in TRADER_ORDER}
    trader_id_to_full = {tid: full for tid, _, full in TRADER_ORDER}

    # 1. Build traders.json (with exact 1.4.0 loyalty thresholds)
    traders_list = []
    sections_list = []
    for tid, short, full in TRADER_ORDER:
        t_info = traders_raw.get(tid, {})
        lvls = [
            {
                "level": lv.get("level"),
                "requiredPlayerLevel": lv.get("requiredPlayerLevel", 0),
                "requiredReputation": lv.get("requiredReputation", 0),
                "requiredCommerce": lv.get("requiredCommerce", 0),
            }
            for lv in t_info.get("levels", [])
        ]
        traders_list.append({
            "key": f"trader:{tid}",
            "name": full,
            "avatar": f"./uploads/trader/{tid}.webp",
            "x": 0.0,
            "y": 0.0,
            "levels": lvls,
        })
        if len(lvls) >= 2:
            for lv in lvls:
                sections_list.append({
                    "key": f"section:{tid}:ll{lv['level']}",
                    "label": f"信任度等级 {lv['level']}",
                    "x": 0.0,
                    "y": 135.0,
                })
        else:
            sections_list.append({
                "key": f"section:{tid}:core",
                "label": "核心任务",
                "x": 0.0,
                "y": 135.0,
            })

    # 2. Merge PvE + PvP + PvPS (pvp-season) tasks
    pve_ids = set(tasks_pve_raw.keys())
    pvp_ids = set(tasks_pvp_raw.keys())
    pvps_ids = set(tasks_pvps_raw.keys())
    all_ids = list(pve_ids | pvp_ids | pvps_ids)

    tasks_list = []
    edges_list = []
    edge_idx = 1

    # Preserve existing collection storylines before rebuilding
    old_coll_path = os.path.join(DATA_DIR, "collection.json")
    old_storyline_sources = {}
    if os.path.exists(old_coll_path):
        with open(old_coll_path, "r", encoding="utf-8") as f:
            old_coll = json.load(f)
        for it in old_coll.get("items", []):
            story_srcs = [s for s in it.get("sources", []) if s.get("type") == "storyline"]
            if story_srcs:
                old_storyline_sources[it["id"]] = (it, story_srcs)

    for tid in all_ids:
        in_pve = tid in tasks_pve_raw
        in_pvp = tid in tasks_pvp_raw
        in_pvps = tid in tasks_pvps_raw
        if in_pve:
            raw = tasks_pve_raw[tid]
            zh = tasks_pve_zh
        elif in_pvp:
            raw = tasks_pvp_raw[tid]
            zh = tasks_pvp_zh
        else:
            raw = tasks_pvps_raw[tid]
            zh = tasks_pvps_zh

        trader_id = raw.get("trader", "")
        trader_short = trader_id_to_short.get(trader_id) or traders_zh.get(f"{trader_id} Nickname", trader_id)
        if trader_id not in trader_id_to_short:
            # Skip non-standard radio/NPC traders unless mapped
            continue

        title = zh.get(raw.get("name", ""), raw.get("name", tid)).strip()
        min_lvl = int(raw.get("minPlayerLevel") or 1)
        if min_lvl < 1:
            min_lvl = 1

        modes = []
        if in_pve:
            modes.append("pve")
        if in_pvp:
            modes.append("pvp")
        if in_pvps:
            modes.append("pvps")

        faction = (raw.get("factionName") or "Any").lower()
        if faction in ("any", "all", ""):
            faction = "all"

        objectives = []
        objective_types = []
        for obj in raw.get("objectives", []):
            txt = format_objective_text(obj, zh)
            if txt and txt not in objectives:
                objectives.append(txt)
                objective_types.append(str(obj.get("type") or ""))

        wiki_url = raw.get("wikiLink") or f"https://escapefromtarkov.fandom.com/wiki/Special:Search?query={urllib.parse.quote(title)}"

        tasks_list.append({
            "id": tid,
            "title": title,
            "trader": trader_short,
            "trader_avatar": f"./uploads/trader/{trader_id}.webp",
            "level": f"Lv.{min_lvl}",
            "modes": modes,
            "faction": faction,
            "base_x": 0.0,
            "base_y": 0.0,
            "objectives": objectives,
            "objective_types": objective_types,
            "is_kappa": bool(raw.get("kappaRequired", False)),
            "is_season": (in_pvps and not in_pve and not in_pvp),
            "wiki_url": wiki_url,
        })

        for req in raw.get("taskRequirements", []):
            from_id = req.get("task")
            if from_id:
                edges_list.append({
                    "id": edge_idx,
                    "from_task_id": str(from_id),
                    "to_task_id": str(tid),
                    "relation_type": "prerequisite",
                    "sort_order": 1,
                })
                edge_idx += 1

    # Inject Season 2: UNTAR Control exclusive storyline tasks (PvPS only)
    existing_task_ids = {t["id"] for t in tasks_list}
    existing_titles_norm = {re.sub(r"\s+", "", t["title"]).lower() for t in tasks_list}
    for st in SEASON2_UNTAR_TASKS:
        if st["id"] not in existing_task_ids and re.sub(r"\s+", "", st["title"]).lower() not in existing_titles_norm:
            tasks_list.append({
                "id": st["id"],
                "title": st["title"],
                "trader": st["trader"],
                "trader_avatar": f"./uploads/trader/{st['trader_id']}.webp",
                "level": st["level"],
                "modes": ["pvps"],
                "faction": "all",
                "base_x": 0.0,
                "base_y": 0.0,
                "objectives": st["objectives"],
                "objective_types": st["objective_types"],
                "is_kappa": False,
                "is_season": True,
                "wiki_url": st["wiki_url"],
            })
            existing_task_ids.add(st["id"])

    for from_id, to_id in SEASON2_UNTAR_EDGES:
        edges_list.append({
            "id": edge_idx,
            "from_task_id": from_id,
            "to_task_id": to_id,
            "relation_type": "prerequisite",
            "sort_order": 1,
        })
        edge_idx += 1

    # Inject seasonal event tasks (e.g., 圣诞晚餐)
    for ev in SEASONAL_EVENTS:
        if ev["id"] not in existing_task_ids:
            tasks_list.append({
                "id": ev["id"],
                "title": ev["title"],
                "trader": ev["trader"],
                "trader_avatar": ev["trader_avatar"],
                "level": ev["level"],
                "modes": ev["modes"],
                "faction": ev["faction"],
                "base_x": 0.0,
                "base_y": 0.0,
                "objectives": ev["objectives"],
                "objective_types": ["giveItem"] * len(ev["objectives"]),
                "is_kappa": ev["is_kappa"],
                "is_event": True,
                "wiki_url": ev["wiki_url"],
            })

    # Keep edges whose endpoints both exist
    valid_task_ids = {str(t["id"]) for t in tasks_list}
    edges_list = [e for e in edges_list if e["from_task_id"] in valid_task_ids and e["to_task_id"] in valid_task_ids]

    # Sort tasks deterministically
    tasks_list.sort(key=lambda t: (t["trader"], 0 if t.get("is_event") else 1, parse_level_num(t["level"]), t["title"]))

    # Compute collision-free layout
    compute_topological_layout(tasks_list, edges_list, traders_list, sections_list)

    # 3. Build hideout.json (all 27 stations, including 圣诞树)
    stations_list = []
    for hid, st in hideout_raw.items():
        st_name = hideout_zh.get(st.get("name", ""), st.get("name", hid))
        raw_levels = sorted(st.get("levels", []), key=lambda x: x.get("level", 0))
        max_level = max((lv.get("level", 0) for lv in raw_levels), default=0)

        # Level 1 of stash/core stations with empty requirements acts as base_level=1
        base_level = 1 if (
            hid == "5d484fc0654e76006657e0ab"
            or (raw_levels and raw_levels[0].get("level") == 1 and not raw_levels[0].get("itemRequirements") and not raw_levels[0].get("stationLevelRequirements"))
        ) else 0

        levels_out = []
        for lv in raw_levels:
            lv_num = lv.get("level", 1)
            if lv_num <= base_level:
                continue

            money = {}
            lv_items = []
            for req in lv.get("itemRequirements", []):
                iid = req.get("item", "")
                cnt = int(req.get("count") or 0)
                if iid in CURRENCY_CODES:
                    code = CURRENCY_CODES[iid]
                    money[code] = money.get(code, 0) + cnt
                else:
                    it_name = items_zh.get(f"{iid} Name", iid)
                    it_icon = local_item_icon(iid, (items_raw.get(iid) or {}).get("iconLink", ""))
                    lv_items.append({
                        "id": iid,
                        "name": it_name,
                        "count": cnt,
                        "icon": it_icon,
                        "fir": bool((req.get("attributes") or {}).get("foundInRaid", False)),
                    })

            req_stations = []
            for sreq in lv.get("stationLevelRequirements", []):
                sid = sreq.get("station", "")
                s_info = hideout_raw.get(sid, {})
                req_stations.append({
                    "id": sid,
                    "name": hideout_zh.get(s_info.get("name", ""), sid),
                    "level": int(sreq.get("level") or 1),
                })

            levels_out.append({
                "level": lv_num,
                "key": f"{hid}_{lv_num}",
                "money": money,
                "stations": req_stations,
                "items": lv_items,
            })

        stations_list.append({
            "id": hid,
            "name": st_name,
            "icon": local_hideout_icon(hid, st.get("imageLink", "")),
            "base_level": base_level,
            "max_level": max_level,
            "is_event": hid == "5df8a81f8f77747fcf5f5702",
            "levels": levels_out,
        })

    # Keep Stash first and Christmas Tree last
    def station_sort_key(s):
        if s["id"] == "5d484fc0654e76006657e0ab":
            return (0, s["name"])
        if s.get("is_event"):
            return (2, s["name"])
        return (1, s["name"])

    stations_list.sort(key=station_sort_key)

    # 4. Rebuild collection.json from live tasks + hideout + preserved storyline entries
    coll_map = {}

    def ensure_coll(iid, name="", icon=""):
        if iid not in coll_map:
            it_name = name or items_zh.get(f"{iid} Name", iid)
            it_icon = icon or local_item_icon(iid, (items_raw.get(iid) or {}).get("iconLink", ""))
            coll_map[iid] = {
                "id": iid,
                "name": it_name,
                "icon": it_icon,
                "requires_fir": False,
                "filters": set(),
                "total_need": 0,
                "task_fir_need": 0,
                "task_normal_need": 0,
                "hideout_need": 0,
                "collector_need": 0,
                "sources": [],
            }
        return coll_map[iid]

    # 4a. Restore storyline entries
    for iid, (old_it, story_srcs) in old_storyline_sources.items():
        entry = ensure_coll(iid, old_it.get("name", ""), to_relative_asset(old_it.get("icon", "")))
        entry["filters"].add("storyline")
        for s in story_srcs:
            entry["sources"].append(s)
            entry["total_need"] += int(s.get("needed") or 0)

    # 4b. Task item requirements (giveItem objectives to avoid double-counting findItem+giveItem pairs)
    for t in tasks_list:
        tid = t["id"]
        if tid in tasks_pve_raw:
            raw = tasks_pve_raw[tid]
        elif tid in tasks_pvp_raw:
            raw = tasks_pvp_raw[tid]
        elif tid in tasks_pvps_raw:
            raw = tasks_pvps_raw[tid]
        else:
            continue

        is_collector = (raw.get("normalizedName") == "collector") or (t["title"] == "收藏家")
        give_objs = [o for o in raw.get("objectives", []) if o.get("type") == "giveItem"]
        target_objs = give_objs if give_objs else [o for o in raw.get("objectives", []) if o.get("type") == "findItem"]

        for obj in target_objs:
            cnt = int(obj.get("count") or 1)
            fir = bool(obj.get("foundInRaid", False))
            item_ids = obj.get("items") or []
            # Skip huge generic category objectives (e.g. "any dogtag/weapon/armor") to keep list focused
            if not item_ids or len(item_ids) > 4:
                continue
            # Use first canonical item when alternatives are tiny (e.g. cigarette choice)
            for iid in item_ids[:1]:
                if iid in CURRENCY_CODES:
                    continue
                entry = ensure_coll(iid)
                entry["filters"].add("collector" if is_collector else "task")
                if fir:
                    entry["requires_fir"] = True
                if is_collector:
                    entry["collector_need"] += cnt
                elif fir:
                    entry["task_fir_need"] += cnt
                else:
                    entry["task_normal_need"] += cnt
                entry["total_need"] += cnt
                entry["sources"].append({
                    "type": "collector" if is_collector else "task",
                    "taskId": tid,
                    "moduleId": "",
                    "title": t["title"],
                    "sub": t["trader"],
                    "needed": cnt,
                    "fir": fir,
                    "collector": is_collector,
                })

    # 4c. Seasonal event quest item requirements (圣诞晚餐)
    for ev in SEASONAL_EVENTS:
        for iid, name, cnt, fir in ev.get("item_requirements", []):
            entry = ensure_coll(iid, name)
            entry["filters"].add("task")
            if fir:
                entry["requires_fir"] = True
                entry["task_fir_need"] += cnt
            else:
                entry["task_normal_need"] += cnt
            entry["total_need"] += cnt
            entry["sources"].append({
                "type": "task",
                "taskId": ev["id"],
                "moduleId": "",
                "title": ev["title"],
                "sub": ev["trader"],
                "needed": cnt,
                "fir": fir,
                "collector": False,
            })

    # 4d. Hideout station item requirements
    for st in stations_list:
        for lv in st["levels"]:
            for it in lv["items"]:
                iid = it["id"]
                cnt = int(it["count"] or 0)
                fir = bool(it.get("fir", False))
                entry = ensure_coll(iid, it["name"], it["icon"])
                entry["filters"].add("hideout")
                if fir:
                    entry["requires_fir"] = True
                entry["hideout_need"] += cnt
                entry["total_need"] += cnt
                entry["sources"].append({
                    "type": "hideout",
                    "taskId": "",
                    "moduleId": st["id"],
                    "title": st["name"],
                    "sub": f"Lv.{lv['level']}",
                    "needed": cnt,
                    "fir": fir,
                    "collector": False,
                })

    coll_items = []
    for entry in coll_map.values():
        entry["filters"] = " ".join(sorted(entry["filters"])) or "item"
        coll_items.append(entry)
    coll_items.sort(key=lambda x: (-int(x["requires_fir"]), -x["total_need"], x["name"]))

    # Save all JSON outputs
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(os.path.join(DATA_DIR, "traders.json"), "w", encoding="utf-8") as f:
        json.dump(traders_list, f, ensure_ascii=False, indent=2)
    with open(os.path.join(DATA_DIR, "sections.json"), "w", encoding="utf-8") as f:
        json.dump(sections_list, f, ensure_ascii=False, indent=2)
    with open(os.path.join(DATA_DIR, "tasks.json"), "w", encoding="utf-8") as f:
        json.dump({"total": len(tasks_list), "tasks": tasks_list, "edges": edges_list}, f, ensure_ascii=False, indent=2)
    with open(os.path.join(DATA_DIR, "hideout.json"), "w", encoding="utf-8") as f:
        json.dump({"stations": stations_list}, f, ensure_ascii=False, indent=2)
    with open(os.path.join(DATA_DIR, "collection.json"), "w", encoding="utf-8") as f:
        json.dump({"items": coll_items}, f, ensure_ascii=False, indent=2)

    print(f"[OK] Synced 1.4.0+ data from tarkov.dev JSON API:")
    print(f"     - traders:    {len(traders_list)}")
    print(f"     - tasks:      {len(tasks_list)} (edges: {len(edges_list)})")
    print(f"     - hideout:    {len(stations_list)} stations")
    print(f"     - collection: {len(coll_items)} items")


def relayout_local():
    tasks_path = os.path.join(DATA_DIR, "tasks.json")
    traders_path = os.path.join(DATA_DIR, "traders.json")
    sections_path = os.path.join(DATA_DIR, "sections.json")

    with open(tasks_path, "r", encoding="utf-8") as f:
        tasks_data = json.load(f)
    with open(traders_path, "r", encoding="utf-8") as f:
        traders_data = json.load(f)
    with open(sections_path, "r", encoding="utf-8") as f:
        sections_data = json.load(f)

    compute_topological_layout(tasks_data.get("tasks", []), tasks_data.get("edges", []), traders_data, sections_data)

    with open(tasks_path, "w", encoding="utf-8") as f:
        json.dump(tasks_data, f, ensure_ascii=False, indent=2)
    with open(traders_path, "w", encoding="utf-8") as f:
        json.dump(traders_data, f, ensure_ascii=False, indent=2)
    with open(sections_path, "w", encoding="utf-8") as f:
        json.dump(sections_data, f, ensure_ascii=False, indent=2)

    print(f"[OK] Local relayout completed: {len(tasks_data.get('tasks', []))} tasks.")


def main():
    parser = argparse.ArgumentParser(description="TarkovOffline data sync via json.tarkov.dev")
    parser.add_argument("--from-cache", type=str, default=None, help="Directory with pre-downloaded tarkov.dev JSON files")
    parser.add_argument("--relayout-local", action="store_true", help="Recompute DAG layout on existing local JSONs")
    args = parser.parse_args()

    if args.relayout_local:
        relayout_local()
    else:
        sync_from_json_api(cache_dir=args.from_cache)


if __name__ == "__main__":
    main()
