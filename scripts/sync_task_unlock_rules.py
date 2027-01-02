"""
TarkovOffline - Authoritative EFT 1.4 Task Unlock Rules Generator
Fuses live json.tarkov.dev/pve/tasks (taskRequirements, traderRequirements, questPools,
dialogue, delays, failConditions) with Tarkov Wiki MediaWiki Infobox data (missing Trader
LL requirements, LL quest counts, PMC level, and story/special gates) into a clean,
auditable public/data/task_unlock_rules.json for zero-false-positive reverse inference.
"""
import argparse
import json
import os
import re
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_PATH = os.path.join(BASE_DIR, "public", "data", "task_unlock_rules.json")
DEFAULT_GUIDE_TASKS = "/Users/chenxiangyang/_Workspace/AntigravityProjects/tarkov-guide-e039/data/generated/tasks.json"

UNMODELED_GATE_KEYWORDS = (
    "see requirements",
    "icebreaker",
    "story",
    "dialogue",
    "talk to",
    "hideout",
    "intelligence center",
    "radio transmitter",
    "decoded",
    "prestige",
    "event",
    "season",
    "accept ",
    "fail",
    "edition",
    "unheard",
    "scav karma",
    "fence karma",
    "arena",
    "labyrinth",
)


def fetch_json(url: str, timeout: int = 25) -> Any:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (TarkovOffline/2.0)"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def fetch_wiki_infoboxes(pages: List[str]) -> Dict[str, Dict[str, str]]:
    out: Dict[str, Dict[str, str]] = {}
    unique_pages = sorted(set(p for p in pages if p))
    for i in range(0, len(unique_pages), 50):
        batch = unique_pages[i:i + 50]
        params = urllib.parse.urlencode({
            "action": "query",
            "prop": "revisions",
            "rvprop": "content",
            "rvslots": "main",
            "redirects": "1",
            "format": "json",
            "formatversion": "2",
            "titles": "|".join(batch),
        })
        data = fetch_json(f"https://escapefromtarkov.fandom.com/api.php?{params}", timeout=30)
        q = data.get("query") or {}
        remap: Dict[str, str] = {}
        for n in (q.get("normalized") or []):
            remap[n["from"]] = n["to"]
        for rd in (q.get("redirects") or []):
            remap[rd["from"]] = rd["to"]

        by_title: Dict[str, str] = {}
        for pg in (q.get("pages") or []):
            title = pg.get("title") or ""
            revs = pg.get("revisions") or []
            wt = ((revs[0].get("slots") or {}).get("main") or {}).get("content") or "" if revs else ""
            by_title[title] = wt

        for orig in batch:
            cur = orig.replace("_", " ")
            for _ in range(4):
                if cur in remap:
                    cur = remap[cur]
                else:
                    break
            wt = by_title.get(cur) or by_title.get(orig) or ""
            fields: Dict[str, str] = {}
            m = re.search(r"\{\{Infobox quest(.*?)\n\}\}", wt, re.DOTALL | re.IGNORECASE)
            if m:
                for line in m.group(1).splitlines():
                    fm = re.match(r"^\s*\|\s*([^=]+?)\s*=\s*(.*)$", line)
                    if fm:
                        k = fm.group(1).strip().lower()
                        v = fm.group(2).strip()
                        if v:
                            fields[k] = v
            rm = re.search(r"==\s*Requirements\s*==(.*?)(?:\n==|\Z)", wt, re.DOTALL | re.IGNORECASE)
            if rm:
                fields["_req_section"] = rm.group(1).strip()[:500]
            out[orig] = fields
    return out


def build_rules(guide_tasks_path: str = DEFAULT_GUIDE_TASKS, wiki_cache_path: Optional[str] = None) -> Dict[str, Any]:
    raw = fetch_json("https://json.tarkov.dev/pve/tasks")
    raw_tasks: Dict[str, Dict[str, Any]] = raw["data"]["tasks"]

    # Map trader IDs and ZH names from tarkov-guide-e039 when present
    zh_by_id: Dict[str, Dict[str, Any]] = {}
    trader_id_to_name: Dict[str, str] = {}
    if os.path.isfile(guide_tasks_path):
        gt = json.load(open(guide_tasks_path, encoding="utf-8")).get("pve") or []
        for item in gt:
            zh_by_id[str(item["id"])] = item
            rt = raw_tasks.get(str(item["id"]))
            if rt and rt.get("trader") and item.get("trader"):
                trader_id_to_name[str(rt["trader"])] = str(item["trader"])

    # Map normalized wiki page title -> task_id (for resolving Wiki [[Previous Quest]] links)
    id_to_page: Dict[str, str] = {}
    page_title_to_id: Dict[str, str] = {}
    for tid, t in raw_tasks.items():
        wl = t.get("wikiLink") or ""
        if "/wiki/" in wl:
            pg = urllib.parse.unquote(wl.split("/wiki/", 1)[1]).replace(" ", "_")
            id_to_page[tid] = pg
            page_title_to_id[pg.replace("_", " ").lower()] = tid

    wiki_infoboxes: Dict[str, Dict[str, str]] = {}
    if wiki_cache_path and os.path.isfile(wiki_cache_path):
        cached = json.load(open(wiki_cache_path, encoding="utf-8"))
        for tid, rec in cached.items():
            pg = rec.get("page") or id_to_page.get(tid)
            if pg and rec.get("wiki"):
                wiki_infoboxes[pg] = rec["wiki"]
    else:
        wiki_infoboxes = fetch_wiki_infoboxes(list(id_to_page.values()))

    rules: Dict[str, Dict[str, Any]] = {}
    stats = {
        "total": 0,
        "deterministic": 0,
        "wikiLLUpgraded": 0,
        "wikiPrevAdded": 0,
        "withQuestPool": 0,
        "excludedUnmodeled": 0,
    }

    for tid, t in raw_tasks.items():
        stats["total"] += 1
        zt = zh_by_id.get(tid) or {}
        trader_id = str(t.get("trader") or "")
        trader_name = zt.get("trader") or trader_id_to_name.get(trader_id) or trader_id
        name = zt.get("name") or t.get("normalizedName") or tid
        pg = id_to_page.get(tid)
        w = wiki_infoboxes.get(pg, {}) if pg else {}

        # 1. Min player level: max of tarkov.dev + Wiki 'pmc level' + Wiki Requirements section
        td_lv = int(t.get("minPlayerLevel") or 0)
        wiki_lv = 0
        m_plv = re.search(r"(\d+)", w.get("pmc level") or "")
        if m_plv:
            wiki_lv = max(wiki_lv, int(m_plv.group(1)))
        m_rlv = re.search(r"(?:Must be level|level)\s*(\d+)", w.get("_req_section") or "", re.IGNORECASE)
        if m_rlv:
            wiki_lv = max(wiki_lv, int(m_rlv.group(1)))
        min_level = max(td_lv, wiki_lv)

        # 2. Trader requirements & Wiki LL requirement
        trader_reqs = []
        td_giver_ll = 0
        cross_trader_req = False
        for r in (t.get("traderRequirements") or []):
            r_tid = str(r.get("trader") or "")
            r_tname = trader_id_to_name.get(r_tid, r_tid)
            rtype = str(r.get("requirementType") or "")
            op = str(r.get("compareMethod") or ">=")
            val = float(r.get("value") or 0)
            trader_reqs.append({"trader": r_tname, "type": rtype, "op": op, "value": val})
            if r_tname == trader_name and rtype == "level" and op in (">=", "=="):
                td_giver_ll = max(td_giver_ll, int(val))
            elif r_tname != trader_name:
                cross_trader_req = True

        m_wll = re.search(r"(\d+)", w.get("ll requirement") or "")
        wiki_ll = int(m_wll.group(1)) if m_wll else 0
        if wiki_ll > td_giver_ll:
            stats["wikiLLUpgraded"] += 1
        min_trader_ll = max(td_giver_ll, wiki_ll)

        # 3. Task requirements (strict complete vs active vs failed)
        strict_prereqs: List[str] = []
        active_prereqs: List[str] = []
        has_failed_prereq = False
        for r in (t.get("taskRequirements") or []):
            pid = str(r.get("task") or "").strip()
            st = [str(x).lower() for x in (r.get("status") or [])]
            if not pid:
                continue
            if st == ["complete"]:
                if pid not in strict_prereqs:
                    strict_prereqs.append(pid)
            elif "active" in st and "complete" not in st:
                if pid not in active_prereqs:
                    active_prereqs.append(pid)
            else:
                has_failed_prereq = True

        # Parse Wiki [[Previous Quest]] links; resolve cleanly or flag unresolved
        prev_raw = w.get("previous") or ""
        req_sec = w.get("_req_section") or ""
        prev_low = (prev_raw + " " + req_sec).lower()
        wiki_prev_unresolved = False
        if prev_raw and not any(k in prev_low for k in ("see requirements", "bear:", "usec:", "accept ", "or ")):
            links = re.findall(r"\[\[([^|\]]+)(?:\|[^\]]+)?\]\]", prev_raw)
            for lk in links:
                if "#" in lk or lk.lower().startswith(("file:", "category:")):
                    continue
                pid = page_title_to_id.get(lk.strip().lower())
                if pid and pid != tid:
                    if pid not in strict_prereqs and pid not in active_prereqs:
                        strict_prereqs.append(pid)
                        stats["wikiPrevAdded"] += 1
                else:
                    wiki_prev_unresolved = True
        elif prev_raw and any(k in prev_low for k in ("bear:", "usec:", "or ")):
            wiki_prev_unresolved = True

        # 4. Other requirements (questPools & dialogue)
        quest_pools: List[Dict[str, Any]] = []
        has_dialogue = False
        for o in (t.get("otherRequirements") or []):
            otype = o.get("type")
            if otype == "questPool":
                qids = [str(x) for x in (o.get("quests") or []) if x]
                quest_pools.append({
                    "minCount": int(o.get("value") or 1),
                    "op": str(o.get("compareMethod") or ">="),
                    "quests": qids,
                })
            elif otype == "dialogue":
                has_dialogue = True
            else:
                has_dialogue = True
        if quest_pools:
            stats["withQuestPool"] += 1

        # Check Wiki 'll quests' when tarkov.dev didn't emit a questPool (safety guard!)
        llq_raw = (w.get("ll quests") or "").strip()
        wiki_llq_unmodeled = False
        if llq_raw and llq_raw != "0" and not quest_pools:
            wiki_llq_unmodeled = True

        # 5. Determine strict safety flag `deterministic` (ZERO false-positive guarantee!)
        faction = str(t.get("factionName") or "Any")
        delay_sec = int(t.get("availableDelaySecondsMax") or 0)
        has_fail = bool(t.get("failConditions"))
        has_unmodeled_kw = any(k in prev_low for k in UNMODELED_GATE_KEYWORDS)

        # Must have confirmed Wiki page + (confirmed LL tier >= 1 OR strictPrereqs >= 1)
        # + no hidden/story/delay/branch/cross-trader gates
        deterministic = bool(
            w
            and (min_trader_ll >= 1 or len(strict_prereqs) >= 1)
            and faction == "Any"
            and delay_sec == 0
            and not has_fail
            and not has_failed_prereq
            and not has_dialogue
            and not has_unmodeled_kw
            and not wiki_prev_unresolved
            and not wiki_llq_unmodeled
            and not cross_trader_req
            and not active_prereqs
        )
        if deterministic:
            stats["deterministic"] += 1
        else:
            stats["excludedUnmodeled"] += 1

        rules[tid] = {
            "name": name,
            "trader": trader_name,
            "minLevel": min_level,
            "minTraderLL": min_trader_ll,
            "traderReqs": trader_reqs,
            "strictPrereqs": strict_prereqs,
            "activePrereqs": active_prereqs,
            "questPools": quest_pools,
            "faction": faction,
            "deterministic": deterministic,
        }

    # Propagate minTraderLL & minLevel monotonically down strictPrereqs edges (fixed-point)
    for _ in range(15):
        progressed = False
        for tid, r in rules.items():
            for pid in r["strictPrereqs"]:
                pr = rules.get(pid)
                if not pr:
                    continue
                if pr["minTraderLL"] > r["minTraderLL"] and pr["trader"] == r["trader"]:
                    r["minTraderLL"] = pr["minTraderLL"]
                    progressed = True
                if pr["minLevel"] > r["minLevel"]:
                    r["minLevel"] = pr["minLevel"]
                    progressed = True
        if not progressed:
            break

    return {
        "version": "1.4-wiki-fused",
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "sources": [
            "https://json.tarkov.dev/pve/tasks",
            "https://escapefromtarkov.fandom.com/api.php",
        ],
        "stats": stats,
        "tasks": rules,
    }


def main():
    parser = argparse.ArgumentParser(description="Build fused EFT 1.4 task unlock rules JSON")
    parser.add_argument("--out", default=OUT_PATH)
    parser.add_argument("--wiki-cache", default=None)
    args = parser.parse_args()
    data = build_rules(wiki_cache_path=args.wiki_cache)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print("Wrote:", args.out, "stats:", data["stats"])


if __name__ == "__main__":
    main()
