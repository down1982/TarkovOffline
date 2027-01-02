"""
TarkovOffline - Live tarkov-guide-e039 Data Foundation Bridge
Reads authoritative three-mode (pve / pvp / pvps) pricing, task/hideout/collector uses,
barters, and crafts directly from tarkov-guide-e039's data/generated/*.json with
automatic manifest mtime hot-reload.
"""

import json
import os
import re
import threading
from typing import Any, Dict, List, Optional, Tuple

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_MAC_GUIDE_DIR = "/Users/chenxiangyang/_Workspace/AntigravityProjects/tarkov-guide-e039/data/generated"
LOCAL_FALLBACK_DIR = os.path.join(BASE_DIR, "public", "data", "guide_cache")

VALID_MODES = ("pve", "pvp", "pvps")


def _resolve_guide_dir() -> Optional[str]:
    env_dir = (os.environ.get("TARKOV_GUIDE_DATA_DIR") or "").strip()
    candidates = [
        env_dir,
        DEFAULT_MAC_GUIDE_DIR,
        LOCAL_FALLBACK_DIR,
    ]
    for p in candidates:
        if p and os.path.isfile(os.path.join(p, "items.json")):
            return p
    return None


def _norm_key(s: str) -> str:
    return re.sub(r"[\s\.。·,，:：\-_—–\"'“”‘’()（）\[\]【】]+", "", (s or "").lower())


def _format_rub(val: Optional[int]) -> str:
    if val is None or val <= 0:
        return "—"
    if val >= 1000000:
        return f"{val / 1000000:.2f}M ₽"
    if val >= 10000:
        return f"{val / 1000:.1f}k ₽"
    return f"{val:,} ₽"


class GuideFoundation:
    """Thread-safe, hot-reloading reader for tarkov-guide-e039 generated datasets."""

    def __init__(self, guide_dir: Optional[str] = None):
        self._explicit_dir = guide_dir
        self._lock = threading.RLock()
        self._loaded_dir: Optional[str] = None
        self._manifest_mtime: float = -1.0

        self.manifest: Dict[str, Any] = {}
        self.items_by_id: Dict[str, Dict[str, Dict[str, Any]]] = {}
        self.items_list: Dict[str, List[Dict[str, Any]]] = {}
        self.tasks_by_id: Dict[str, Dict[str, Dict[str, Any]]] = {}
        self.strict_prereqs: Dict[str, Dict[str, List[str]]] = {}
        self.trader_task_ids: Dict[str, Dict[str, set]] = {}
        self.unlock_rules: Dict[str, Dict[str, Any]] = {}
        self.unlock_rules_stats: Dict[str, Any] = {}
        self._unlock_rules_mtime: float = -1.0
        self.hideout_by_id: Dict[str, Dict[str, Dict[str, Any]]] = {}
        self.barters_by_input: Dict[str, Dict[str, List[Dict[str, Any]]]] = {}
        self.barters_by_output: Dict[str, Dict[str, List[Dict[str, Any]]]] = {}
        self.crafts_by_input: Dict[str, Dict[str, List[Dict[str, Any]]]] = {}
        self.crafts_by_output: Dict[str, Dict[str, List[Dict[str, Any]]]] = {}

        self.ensure_loaded()

    def _current_dir(self) -> Optional[str]:
        if self._explicit_dir and os.path.isfile(os.path.join(self._explicit_dir, "items.json")):
            return self._explicit_dir
        return _resolve_guide_dir()

    def ensure_loaded(self) -> bool:
        gdir = self._current_dir()
        if not gdir:
            return False

        mpath = os.path.join(gdir, "manifest.json")
        ipath = os.path.join(gdir, "items.json")
        try:
            mtime = os.path.getmtime(mpath if os.path.exists(mpath) else ipath)
        except OSError:
            return False

        with self._lock:
            self._ensure_unlock_rules_locked()
            if self._loaded_dir == gdir and self._manifest_mtime == mtime and self.items_by_id:
                return True
            self._load_all_locked(gdir, mtime)
            return True

    def _ensure_unlock_rules_locked(self) -> None:
        rpath = os.path.join(BASE_DIR, "public", "data", "task_unlock_rules.json")
        if not os.path.isfile(rpath):
            return
        try:
            rmtime = os.path.getmtime(rpath)
        except OSError:
            return
        if rmtime == self._unlock_rules_mtime and self.unlock_rules:
            return
        try:
            with open(rpath, "r", encoding="utf-8") as f:
                raw = json.load(f)
            self.unlock_rules = raw.get("tasks") or {}
            self.unlock_rules_stats = raw.get("stats") or {}
            self._unlock_rules_mtime = rmtime
        except Exception:
            pass

    def _load_json(self, gdir: str, filename: str, default: Any) -> Any:
        p = os.path.join(gdir, filename)
        if not os.path.isfile(p):
            return default
        with open(p, "r", encoding="utf-8") as f:
            return json.load(f)

    def _load_all_locked(self, gdir: str, mtime: float) -> None:
        manifest = self._load_json(gdir, "manifest.json", {})
        items_raw = self._load_json(gdir, "items.json", {})
        mods_raw = self._load_json(gdir, "mods.json", {})
        ammo_raw = self._load_json(gdir, "ammo.json", {})
        barters_raw = self._load_json(gdir, "barters.json", {})
        crafts_raw = self._load_json(gdir, "crafts.json", {})
        tasks_raw = self._load_json(gdir, "tasks.json", {})
        hideout_raw = self._load_json(gdir, "hideout.json", {})

        items_by_id: Dict[str, Dict[str, Dict[str, Any]]] = {}
        items_list: Dict[str, List[Dict[str, Any]]] = {}
        tasks_by_id: Dict[str, Dict[str, Dict[str, Any]]] = {}
        strict_prereqs: Dict[str, Dict[str, List[str]]] = {}
        trader_task_ids: Dict[str, Dict[str, set]] = {}
        hideout_by_id: Dict[str, Dict[str, Dict[str, Any]]] = {}
        barters_by_input: Dict[str, Dict[str, List[Dict[str, Any]]]] = {}
        barters_by_output: Dict[str, Dict[str, List[Dict[str, Any]]]] = {}
        crafts_by_input: Dict[str, Dict[str, List[Dict[str, Any]]]] = {}
        crafts_by_output: Dict[str, Dict[str, List[Dict[str, Any]]]] = {}

        for mode in VALID_MODES:
            mlist = []
            imap: Dict[str, Dict[str, Any]] = {}
            for kind, raw in (("item", items_raw), ("mod", mods_raw), ("ammo", ammo_raw)):
                for it in (raw.get(mode) or []):
                    if not isinstance(it, dict) or not it.get("id"):
                        continue
                    iid = str(it["id"])
                    if iid in imap:
                        continue  # items.json takes priority on ID collision
                    merged = dict(it)
                    merged["id"] = iid
                    merged["_kind"] = kind
                    mlist.append(merged)
                    imap[iid] = merged
            items_list[mode] = mlist
            items_by_id[mode] = imap

            tmap = {
                str(t["id"]): t
                for t in (tasks_raw.get(mode) or [])
                if isinstance(t, dict) and t.get("id")
            }
            tasks_by_id[mode] = tmap

            sp_map: Dict[str, List[str]] = {}
            tr_map: Dict[str, set] = {}
            for tid, t in tmap.items():
                tr_name = str(t.get("trader") or "").strip()
                if tr_name:
                    tr_map.setdefault(tr_name, set()).add(tid)
                # Strict prerequisite edges ONLY: status must be strictly ["complete"].
                # Excludes ["active"] (e.g. Postman Pat 2 / Out of Curiosity / Big Customer),
                # ["failed"], and mixed choice branches to prevent false completions.
                reqs = t.get("requires") or []
                strict_parents = []
                for r in reqs:
                    if not isinstance(r, dict):
                        continue
                    pid = str(r.get("task") or "").strip()
                    st = [str(x).lower() for x in (r.get("status") or [])]
                    if pid and st == ["complete"]:
                        strict_parents.append(pid)
                if strict_parents:
                    sp_map[tid] = strict_parents
            # Merge Wiki-patched strictPrereqs from task_unlock_rules.json when present
            for tid, urec in (self.unlock_rules or {}).items():
                if tid not in tmap:
                    continue
                extra = [str(p) for p in (urec.get("strictPrereqs") or []) if p]
                if extra:
                    cur = sp_map.setdefault(tid, [])
                    for pid in extra:
                        if pid not in cur:
                            cur.append(pid)
            strict_prereqs[mode] = sp_map
            trader_task_ids[mode] = tr_map

            hmap = {
                str(h["id"]): h
                for h in (hideout_raw.get(mode) or [])
                if isinstance(h, dict) and h.get("id")
            }
            hideout_by_id[mode] = hmap

            b_in: Dict[str, List[Dict[str, Any]]] = {}
            b_out: Dict[str, List[Dict[str, Any]]] = {}
            for b in (barters_raw.get(mode) or []):
                if not isinstance(b, dict):
                    continue
                out_obj = b.get("out") or {}
                out_id = str(out_obj.get("id") or "")
                out_item = imap.get(out_id, {})
                out_val = out_item.get("flea") or (out_item.get("trader") or {}).get("price") or 0
                inputs = b.get("in") or []
                rec = {
                    "id": b.get("id"),
                    "trader": b.get("trader") or "",
                    "level": int(b.get("level") or 1),
                    "outId": out_id,
                    "outName": out_obj.get("name") or out_item.get("name") or "",
                    "outCount": int(out_obj.get("count") or 1),
                    "outValue": int(out_val) * int(out_obj.get("count") or 1),
                    "inputs": [
                        {
                            "id": str(inp.get("id") or ""),
                            "name": inp.get("name") or "",
                            "count": int(inp.get("count") or 1),
                        }
                        for inp in inputs
                        if isinstance(inp, dict)
                    ],
                }
                if out_id:
                    b_out.setdefault(out_id, []).append(rec)
                for inp in rec["inputs"]:
                    iid = inp["id"]
                    if iid:
                        entry = dict(rec)
                        entry["needCount"] = inp["count"]
                        b_in.setdefault(iid, []).append(entry)

            for lst in b_in.values():
                lst.sort(key=lambda x: (-x["outValue"], x["level"], x["trader"]))
            barters_by_input[mode] = b_in
            barters_by_output[mode] = b_out

            c_in: Dict[str, List[Dict[str, Any]]] = {}
            c_out: Dict[str, List[Dict[str, Any]]] = {}
            for c in (crafts_raw.get(mode) or []):
                if not isinstance(c, dict):
                    continue
                out_obj = c.get("out") or {}
                out_id = str(out_obj.get("id") or "")
                out_item = imap.get(out_id, {})
                out_val = out_item.get("flea") or (out_item.get("trader") or {}).get("price") or 0
                inputs = c.get("in") or []
                rec = {
                    "id": c.get("id"),
                    "station": c.get("station") or "",
                    "level": int(c.get("level") or 1),
                    "sec": int(c.get("sec") or 0),
                    "outId": out_id,
                    "outName": out_obj.get("name") or out_item.get("name") or "",
                    "outCount": int(out_obj.get("count") or 1),
                    "outValue": int(out_val) * int(out_obj.get("count") or 1),
                    "inputs": [
                        {
                            "id": str(inp.get("id") or ""),
                            "name": inp.get("name") or "",
                            "count": int(inp.get("count") or 1),
                        }
                        for inp in inputs
                        if isinstance(inp, dict)
                    ],
                }
                if out_id:
                    c_out.setdefault(out_id, []).append(rec)
                for inp in rec["inputs"]:
                    iid = inp["id"]
                    if iid:
                        entry = dict(rec)
                        entry["needCount"] = inp["count"]
                        c_in.setdefault(iid, []).append(entry)

            for lst in c_in.values():
                lst.sort(key=lambda x: (-x["outValue"], x["level"], x["station"]))
            crafts_by_input[mode] = c_in
            crafts_by_output[mode] = c_out

        self.manifest = manifest
        self.items_by_id = items_by_id
        self.items_list = items_list
        self.tasks_by_id = tasks_by_id
        self.strict_prereqs = strict_prereqs
        self.trader_task_ids = trader_task_ids
        self.hideout_by_id = hideout_by_id
        self.barters_by_input = barters_by_input
        self.barters_by_output = barters_by_output
        self.crafts_by_input = crafts_by_input
        self.crafts_by_output = crafts_by_output
        self._loaded_dir = gdir
        self._manifest_mtime = mtime

    def status(self) -> Dict[str, Any]:
        ok = self.ensure_loaded()
        return {
            "connected": ok,
            "project": self.manifest.get("project") or "tarkov-guide-e039",
            "gameVersion": self.manifest.get("gameVersion") or "1.4",
            "version": self.manifest.get("version"),
            "syncedAt": self.manifest.get("syncedAt"),
            "source": self.manifest.get("source") or "https://json.tarkov.dev/",
            "modes": self.manifest.get("modes") or {},
        }

    def get_mode_items(self, mode: str = "pve") -> Dict[str, Dict[str, Any]]:
        self.ensure_loaded()
        m = mode if mode in VALID_MODES else "pve"
        return self.items_by_id.get(m) or self.items_by_id.get("pve") or {}

    def infer_completed_prereqs(
        self,
        seed_task_ids: List[str],
        mode: str = "pve",
    ) -> List[Dict[str, str]]:
        """
        Walk backward from unlocked/active/completed seed tasks along strictly-required
        status==['complete'] prerequisite edges only. Returns deduplicated ancestor tasks
        that MUST already be completed (excluding the seed tasks themselves).
        """
        self.ensure_loaded()
        m = self._normalize_mode(mode)
        sp_map = self.strict_prereqs.get(m) or self.strict_prereqs.get("pve") or {}
        tmap = self.tasks_by_id.get(m) or self.tasks_by_id.get("pve") or {}

        seed_set = {str(x) for x in seed_task_ids if x}
        visited = set(seed_set)
        queue = list(seed_set)
        ancestors: List[Dict[str, str]] = []

        while queue:
            cur = queue.pop(0)
            for pid in sp_map.get(cur, ()):
                if pid in visited:
                    continue
                visited.add(pid)
                queue.append(pid)
                tinfo = tmap.get(pid) or {}
                ancestors.append({
                    "id": pid,
                    "title": str(tinfo.get("name") or pid),
                    "trader": str(tinfo.get("trader") or ""),
                })
        return ancestors

    def get_trader_task_ids(self, trader_name: str, mode: str = "pve") -> set:
        """Return all static catalog task IDs belonging to a specific trader."""
        self.ensure_loaded()
        m = self._normalize_mode(mode)
        tr_map = self.trader_task_ids.get(m) or self.trader_task_ids.get("pve") or {}
        return set(tr_map.get((trader_name or "").strip()) or set())

    def infer_reverse_completed(
        self,
        trader_name: str,
        visible_task_ids: List[str],
        known_completed_ids: List[str],
        player_level: Optional[int],
        trader_level: Optional[int],
        trader_rep: Optional[float] = None,
        mode: str = "pve",
        player_faction: Optional[str] = None,
    ) -> List[Dict[str, str]]:
        """
        Fixed-point reverse inference over Wiki-fused EFT 1.4 task_unlock_rules.json:
        Given a COMPLETE uncompleted task list for `trader_name` (`show_completed_checked=False`,
        `left_list_complete=True`), any strictly-deterministic task of `trader_name` whose ALL
        unlock preconditions (player level, trader LL, trader rep, strictPrereqs, questPools)
        are provably satisfied yet is ABSENT from `visible_task_ids` MUST already be completed.
        """
        self.ensure_loaded()
        if not trader_name or player_level is None or trader_level is None or not self.unlock_rules:
            return []
        m = self._normalize_mode(mode)
        tmap = self.tasks_by_id.get(m) or self.tasks_by_id.get("pve") or {}
        visible = {str(x) for x in visible_task_ids if x}
        known = {str(x) for x in known_completed_ids if x}
        fac_norm = (player_faction or "").strip().upper()
        inferred: List[Dict[str, str]] = []

        # Candidate deterministic rules belonging to this trader and existing in this mode
        cands = []
        for tid, rule in self.unlock_rules.items():
            if tid not in tmap:
                continue
            if rule.get("trader") != trader_name:
                continue
            if not rule.get("deterministic"):
                continue
            rfac = str(rule.get("faction") or "Any").upper()
            if rfac != "ANY" and (not fac_norm or rfac != fac_norm):
                continue
            cands.append((tid, rule))

        # Fixed-point iteration (unlocking one quest can satisfy downstream strictPrereqs or questPools)
        for _ in range(16):
            added_this_pass = False
            for tid, rule in cands:
                if tid in known or tid in visible:
                    continue
                if int(player_level) < int(rule.get("minLevel") or 0):
                    continue
                if int(trader_level) < int(rule.get("minTraderLL") or 0):
                    continue

                # Check all traderRequirements (same-trader level & rep)
                tr_ok = True
                for req in (rule.get("traderReqs") or []):
                    if req.get("trader") != trader_name:
                        tr_ok = False
                        break
                    rtype = req.get("type")
                    op = req.get("op") or ">="
                    val = float(req.get("value") or 0)
                    if rtype == "level":
                        cur_v = float(trader_level)
                    elif rtype == "reputation":
                        if trader_rep is None:
                            tr_ok = False
                            break
                        cur_v = float(trader_rep)
                    else:
                        tr_ok = False
                        break
                    if op == ">=" and not (cur_v >= val - 1e-6):
                        tr_ok = False
                        break
                    if op == "<=" and not (cur_v <= val + 1e-6):
                        tr_ok = False
                        break
                    if op == "<" and not (cur_v < val - 1e-6):
                        tr_ok = False
                        break
                    if op == ">" and not (cur_v > val + 1e-6):
                        tr_ok = False
                        break
                if not tr_ok:
                    continue

                # Check all strictPrereqs are already in known completed set
                sp = rule.get("strictPrereqs") or []
                if any(str(pid) not in known for pid in sp):
                    continue

                # Check all questPools (N-of-M) are provably satisfied by known completed set
                pools_ok = True
                for pool in (rule.get("questPools") or []):
                    need = int(pool.get("minCount") or 1)
                    qset = pool.get("quests") or []
                    have = sum(1 for qid in qset if str(qid) in known)
                    if have < need:
                        pools_ok = False
                        break
                if not pools_ok:
                    continue

                known.add(tid)
                added_this_pass = True
                inferred.append({
                    "id": tid,
                    "title": str((tmap.get(tid) or {}).get("name") or rule.get("name") or tid),
                    "trader": trader_name,
                })
            if not added_this_pass:
                break

        return inferred

    def get_unlock_graph_summary(self, mode: str = "pve") -> Dict[str, Any]:
        """Return strict-complete prerequisite adjacency map for UI / diagnostic inspection."""
        self.ensure_loaded()
        m = self._normalize_mode(mode)
        sp_map = self.strict_prereqs.get(m) or {}
        tmap = self.tasks_by_id.get(m) or {}
        prereq_nodes = {pid for ps in sp_map.values() for pid in ps}
        return {
            "mode": m,
            "totalTasks": len(tmap),
            "tasksWithStrictPrereq": len(sp_map),
            "uniqueStrictPrereqNodes": len(prereq_nodes),
            "unlockRulesLoaded": len(self.unlock_rules),
            "deterministicRules": sum(1 for r in self.unlock_rules.values() if r.get("deterministic")),
            "unlockRulesStats": self.unlock_rules_stats,
            "strictPrereqs": sp_map,
        }

    @staticmethod
    def _normalize_mode(mode: str) -> str:
        m = (mode or "pve").strip().lower()
        return m if m in VALID_MODES else "pve"

    def evaluate_item(
        self,
        item_id: str,
        mode: str = "pve",
        mode_save: Optional[Dict[str, Any]] = None,
        fallback_name: str = "",
        fallback_slots: int = 1,
    ) -> Dict[str, Any]:
        """
        Compute complete live pricing, dynamic remaining needs (deducted by completed tasks,
        built hideout levels, and optional manual doneItems), and global usage channels
        (tasks, hideout, collector, keys, barters, crafts) for a single item.
        """
        self.ensure_loaded()
        m = self._normalize_mode(mode)
        item = (self.items_by_id.get(m) or {}).get(item_id) or (self.items_by_id.get("pve") or {}).get(item_id)
        tmap = self.tasks_by_id.get(m) or {}

        mode_save = mode_save or {}
        tasks_completed = (mode_save.get("tasks") or {}).get("completed") or {}
        hideout_stations = (mode_save.get("hideout") or {}).get("stations") or {}
        done_items = mode_save.get("doneItems") or {}
        user_marked_done = bool(done_items.get(item_id))

        slots = max(1, int((item or {}).get("slots") or fallback_slots or 1))
        name = (item or {}).get("name") or fallback_name or item_id
        short = (item or {}).get("short") or ""
        short_en = (item or {}).get("shortEn") or ""
        sub = (item or {}).get("sub") or ""
        kind = (item or {}).get("_kind") or "item"
        cat = (item or {}).get("cat") or ""
        no_flea = bool((item or {}).get("noFlea"))
        flea_raw = (item or {}).get("flea")
        flea = int(flea_raw) if (not no_flea and isinstance(flea_raw, (int, float)) and flea_raw > 0) else None
        trader_obj = (item or {}).get("trader")
        trader_name = trader_obj.get("name") if isinstance(trader_obj, dict) else None
        trader_price = int(trader_obj.get("price")) if isinstance(trader_obj, dict) and (trader_obj.get("price") or 0) > 0 else None

        flea_per_slot = int(round(flea / slots)) if flea else None
        trader_per_slot = int(round(trader_price / slots)) if trader_price else None
        flea_ratio = round(flea / trader_price, 2) if (flea and trader_price and trader_price > 0) else None

        # Flea fee-aware sell channel judgment:
        # Listing on Flea incurs ~8-15% fee; prefer Flea when either:
        #   - Flea >= 12,000 RUB and >= 1.25x Trader with >= 5,000 RUB spread, OR
        #   - Flea >= 8,000 RUB and >= 2.5x Trader with >= 6,000 RUB spread (e.g. AA battery 9.5k vs 286).
        diff_ft = (flea - trader_price) if (flea is not None and trader_price is not None) else (flea or 0)
        is_flea_premium = bool(
            flea is not None
            and (
                (flea >= 12000 and (trader_price is None or (flea >= trader_price * 1.25 and diff_ft >= 5000)))
                or (flea >= 8000 and trader_price is not None and flea >= trader_price * 2.5 and diff_ft >= 6000)
            )
        )
        if is_flea_premium:
            sell_channel = "flea"
            best_sell_price = flea
            sell_note = f"跳蚤 {_format_rub(flea)}（{_format_rub(flea_per_slot)}/格）"
            if trader_price and trader_name:
                sell_note += f" · 远高于 {trader_name} {_format_rub(trader_price)}"
        elif trader_price and trader_name:
            sell_channel = "trader"
            best_sell_price = trader_price
            if no_flea:
                sell_note = f"禁跳蚤 · 卖 {trader_name} {_format_rub(trader_price)}"
            elif flea:
                sell_note = f"卖 {trader_name} {_format_rub(trader_price)}（跳蚤仅 {_format_rub(flea)}，扣税不如直卖）"
            else:
                sell_note = f"卖 {trader_name} {_format_rub(trader_price)}"
        elif flea:
            sell_channel = "flea"
            best_sell_price = flea
            sell_note = f"跳蚤 {_format_rub(flea)}"
        else:
            sell_channel = "unknown"
            best_sell_price = 0
            sell_note = "暂无参考价"

        # Aggregate task, collector, hideout, and key uses with findItem/giveItem dedup per task
        uses = (item or {}).get("uses") or []
        collector_uses: List[Dict[str, Any]] = []
        hideout_uses: List[Dict[str, Any]] = []
        key_uses: List[Dict[str, Any]] = []
        # Group task uses by (task_id, choices) so findItem + giveItem for the SAME quest isn't double-counted
        task_groups: Dict[Tuple[str, int], Dict[str, Any]] = {}

        for u in uses:
            usage = u.get("usage")
            uid = str(u.get("id") or "")
            cnt = int(u.get("count") or 1)
            fir = bool(u.get("fir"))
            choices = int(u.get("choices") or 0)
            if usage == "collector":
                done = bool(tasks_completed.get(uid)) or user_marked_done
                collector_uses.append({
                    "id": uid,
                    "name": u.get("name") or "收藏家",
                    "count": cnt,
                    "fir": True,
                    "done": done,
                })
            elif usage == "hideout":
                req_lv = int(u.get("level") or 1)
                cur_lv = int(hideout_stations.get(uid) or 0)
                done = cur_lv >= req_lv
                hideout_uses.append({
                    "id": uid,
                    "name": u.get("name") or "",
                    "level": req_lv,
                    "currentLevel": cur_lv,
                    "count": cnt,
                    "fir": fir,
                    "done": done,
                })
            elif usage == "key":
                t_info = tmap.get(uid, {})
                done = bool(tasks_completed.get(uid))
                key_uses.append({
                    "id": uid,
                    "name": u.get("name") or t_info.get("name") or "",
                    "trader": t_info.get("trader") or "",
                    "done": done,
                })
            elif usage == "task":
                t_info = tmap.get(uid, {})
                done = bool(tasks_completed.get(uid))
                utype = u.get("type") or "giveItem"
                gk = (uid, choices)
                grp = task_groups.get(gk)
                if not grp:
                    grp = {
                        "id": uid,
                        "name": u.get("name") or t_info.get("name") or "",
                        "trader": t_info.get("trader") or "",
                        "level": t_info.get("level"),
                        "giveMax": 0,
                        "plantSum": 0,
                        "fir": fir,
                        "choices": choices,
                        "done": done,
                    }
                    task_groups[gk] = grp
                if utype == "plantItem":
                    grp["plantSum"] += cnt
                else:
                    grp["giveMax"] = max(grp["giveMax"], cnt)
                if fir:
                    grp["fir"] = True

        task_uses: List[Dict[str, Any]] = []
        for grp in task_groups.values():
            eff_cnt = max(1, grp["giveMax"] + grp["plantSum"])
            task_uses.append({
                "id": grp["id"],
                "name": grp["name"],
                "trader": grp["trader"],
                "level": grp["level"],
                "count": eff_cnt,
                "fir": grp["fir"],
                "choices": grp["choices"],
                "optionalChoice": grp["choices"] >= 5,
                "done": grp["done"],
            })

        rem_collector = sum(u["count"] for u in collector_uses if not u["done"])
        rem_task_mandatory = sum(u["count"] for u in task_uses if not u["done"] and not u["optionalChoice"])
        rem_task_fir = sum(u["count"] for u in task_uses if not u["done"] and not u["optionalChoice"] and u["fir"])
        rem_task_optional = sum(u["count"] for u in task_uses if not u["done"] and u["optionalChoice"])
        rem_hideout = sum(u["count"] for u in hideout_uses if not u["done"])
        rem_hideout_fir = sum(u["count"] for u in hideout_uses if not u["done"] and u["fir"])
        rem_keys = sum(1 for u in key_uses if not u["done"])

        rem_mandatory = 0 if user_marked_done else (rem_collector + rem_task_mandatory + rem_hideout + rem_keys)
        rem_fir = 0 if user_marked_done else (rem_collector + rem_task_fir + rem_hideout_fir)
        had_any_done_need = any(
            u["done"]
            for u in (
                collector_uses
                + [u for u in task_uses if not u["optionalChoice"]]
                + hideout_uses
                + key_uses
            )
        )

        barters = (self.barters_by_input.get(m) or {}).get(item_id) or []
        crafts = (self.crafts_by_input.get(m) or {}).get(item_id) or []
        barter_outputs = (self.barters_by_output.get(m) or {}).get(item_id) or []
        craft_outputs = (self.crafts_by_output.get(m) or {}).get(item_id) or []

        result = {
            "id": item_id,
            "name": name,
            "short": short,
            "shortEn": short_en,
            "sub": sub,
            "kind": kind,
            "cat": cat,
            "icon": f"./api/item-icon/{item_id}.webp",
            "mode": m,
            "slots": slots,
            "userMarkedDone": user_marked_done,
            "pricing": {
                "flea": flea,
                "fleaLow": (item or {}).get("fleaLow"),
                "fleaLvl": (item or {}).get("fleaLvl"),
                "base": (item or {}).get("base"),
                "fleaPerSlot": flea_per_slot,
                "noFlea": no_flea,
                "trader": {"name": trader_name, "price": trader_price} if (trader_name and trader_price) else None,
                "traderPerSlot": trader_per_slot,
                "fleaRatio": flea_ratio,
                "isFleaPremium": is_flea_premium,
                "sellChannel": sell_channel,
                "bestSellPrice": best_sell_price,
                "sellNote": sell_note,
            },
            "needs": {
                "remainingTotal": rem_mandatory,
                "remainingFir": rem_fir,
                "remainingCollector": 0 if user_marked_done else rem_collector,
                "remainingTask": 0 if user_marked_done else rem_task_mandatory,
                "remainingTaskOptional": rem_task_optional,
                "remainingHideout": 0 if user_marked_done else rem_hideout,
                "remainingKeys": 0 if user_marked_done else rem_keys,
                "allNeedsDone": rem_mandatory == 0 and had_any_done_need,
            },
            "channels": {
                "collector": collector_uses,
                "tasks": task_uses,
                "hideout": hideout_uses,
                "keys": key_uses,
                "buys": (item or {}).get("buys") or [],
                "barters": barters[:12],
                "bartersTotal": len(barters),
                "crafts": crafts[:12],
                "craftsTotal": len(crafts),
                "barterOutputs": barter_outputs[:6],
                "craftOutputs": craft_outputs[:6],
            },
        }
        if kind == "mod":
            result["modStats"] = {
                "recoil": (item or {}).get("recoil"),
                "ergo": (item or {}).get("ergo"),
                "weight": (item or {}).get("w"),
            }
        return result

    def build_box_audit(
        self,
        container_scan: Dict[str, Any],
        mode: str = "pve",
        mode_save: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Evaluate every segmented slot in a container screenshot against tarkov-guide-e039
        pricing, global channels (task/hideout/collector/barter/craft), and the user's
        live completed tasks & built hideout levels. Purely stateless (never mutates save).
        """
        self.ensure_loaded()
        m = self._normalize_mode(mode)
        slots_raw = container_scan.get("slots") or []

        # Group detected slots by item_id (preserving order top-left to bottom-right)
        eval_cache: Dict[str, Dict[str, Any]] = {}
        item_groups: Dict[str, List[Dict[str, Any]]] = {}
        unknown_slots: List[Dict[str, Any]] = []

        for s in slots_raw:
            iid = s.get("itemId")
            if not iid:
                unknown_slots.append(s)
                continue
            item_groups.setdefault(iid, []).append(s)
            if iid not in eval_cache:
                eval_cache[iid] = self.evaluate_item(
                    iid,
                    mode=m,
                    mode_save=mode_save,
                    fallback_name=s.get("name") or s.get("label") or iid,
                    fallback_slots=int(s.get("wc", 1)) * int(s.get("hc", 1)),
                )

        # Assign per-slot verdicts so excess items highlight the first N as keep and remaining as excess!
        enriched_slots: List[Dict[str, Any]] = []
        summary_items: List[Dict[str, Any]] = []

        totals = {
            "totalSlots": int(container_scan.get("occupied_cells") or 0),
            "totalItems": len(slots_raw),
            "recognizedItems": 0,
            "unknownItems": len(unknown_slots),
            "keepCount": 0,
            "excessCount": 0,
            "sellFleaCount": 0,
            "sellTraderCount": 0,
            "freeableCells": 0,
            "estTraderRub": 0,
            "estFleaRub": 0,
        }

        for iid, slist in item_groups.items():
            ev = eval_cache[iid]
            needs = ev["needs"]
            pricing = ev["pricing"]
            channels = ev["channels"]
            box_cnt = len(slist)
            rem_total = int(needs["remainingTotal"])
            rem_kappa = int(needs["remainingCollector"])
            is_flea = bool(pricing["isFleaPremium"])
            flea_p = int(pricing["flea"] or 0)
            trader_p = int((pricing["trader"] or {}).get("price") or 0)
            trader_n = (pricing["trader"] or {}).get("name") or "商人"

            keep_quota = min(box_cnt, rem_total)
            excess_cnt = max(0, box_cnt - rem_total)

            # Determine item-level primary verdict & concise reason
            if rem_kappa > 0 and keep_quota > 0:
                base_keep_verdict = "keep_kappa"
                keep_reason = "Kappa 收藏家必留 (FIR)"
            elif keep_quota > 0:
                base_keep_verdict = "keep_need"
                parts = []
                if needs["remainingTask"] > 0:
                    parts.append(f"任务×{needs['remainingTask']}")
                if needs["remainingHideout"] > 0:
                    parts.append(f"藏身处×{needs['remainingHideout']}")
                if needs["remainingKeys"] > 0:
                    parts.append("任务钥匙")
                keep_reason = "仍需 " + " / ".join(parts) if parts else f"仍需 {rem_total} 件"
            else:
                base_keep_verdict = "sell_flea" if is_flea else "sell_trader"
                keep_reason = ""

            if is_flea:
                sell_reason = f"留跳蚤 {_format_rub(flea_p)}（{trader_n} 仅 {_format_rub(trader_p)}）"
            elif trader_p > 0:
                if flea_p > 0:
                    sell_reason = f"直卖 {trader_n} {_format_rub(trader_p)}（跳蚤 {_format_rub(flea_p)}）"
                else:
                    sell_reason = f"直卖 {trader_n} {_format_rub(trader_p)}"
            else:
                sell_reason = "当前无任务/藏身处需求"

            if needs["allNeedsDone"]:
                sell_reason = "需求已清 · " + sell_reason

            # Annotate individual slots
            for idx_in_grp, s in enumerate(slist):
                cell_area = int(s["wc"]) * int(s["hc"])
                totals["recognizedItems"] += 1
                if idx_in_grp < keep_quota:
                    v = base_keep_verdict
                    r_txt = keep_reason
                    totals["keepCount"] += 1
                elif keep_quota > 0:
                    v = "excess"
                    r_txt = f"超额可清（多 {excess_cnt} 件）· {sell_reason}"
                    totals["excessCount"] += 1
                    totals["freeableCells"] += cell_area
                    if is_flea:
                        totals["estFleaRub"] += flea_p
                    else:
                        totals["estTraderRub"] += trader_p
                elif is_flea:
                    v = "sell_flea"
                    r_txt = sell_reason
                    totals["sellFleaCount"] += 1
                    totals["freeableCells"] += cell_area
                    totals["estFleaRub"] += flea_p
                else:
                    v = "sell_trader"
                    r_txt = sell_reason
                    totals["sellTraderCount"] += 1
                    totals["freeableCells"] += cell_area
                    totals["estTraderRub"] += trader_p

                enriched_slots.append({
                    "c": int(s["c"]),
                    "r": int(s["r"]),
                    "wc": int(s["wc"]),
                    "hc": int(s["hc"]),
                    "itemId": iid,
                    "name": ev["name"],
                    "short": ev["short"] or s.get("label") or "",
                    "verdict": v,
                    "reason": r_txt,
                    "flea": pricing["flea"],
                    "trader": pricing["trader"],
                })

            # Group-level verdict for the right-side actionable list
            if keep_quota > 0 and excess_cnt > 0:
                grp_verdict = "excess"
                grp_reason = f"留 {keep_quota} · 可清 {excess_cnt} 件 · {sell_reason}"
            elif keep_quota > 0:
                grp_verdict = base_keep_verdict
                grp_reason = keep_reason
            else:
                grp_verdict = "sell_flea" if is_flea else "sell_trader"
                grp_reason = sell_reason

            sellable_qty = excess_cnt if keep_quota > 0 else box_cnt
            summary_items.append({
                "id": iid,
                "name": ev["name"],
                "short": ev["short"],
                "cat": ev["cat"],
                "icon": ev["icon"],
                "slots": ev["slots"],
                "countInBox": box_cnt,
                "keepQty": keep_quota,
                "sellableQty": sellable_qty,
                "verdict": grp_verdict,
                "reason": grp_reason,
                "pricing": pricing,
                "needs": needs,
                "bartersTotal": channels["bartersTotal"],
                "craftsTotal": channels["craftsTotal"],
                "hasCraftOutput": len(channels["craftOutputs"]) > 0,
                "hasBarterOutput": len(channels["barterOutputs"]) > 0,
            })

        for s in unknown_slots:
            enriched_slots.append({
                "c": int(s["c"]),
                "r": int(s["r"]),
                "wc": int(s["wc"]),
                "hc": int(s["hc"]),
                "itemId": None,
                "name": s.get("label") or "未识别物品",
                "short": s.get("label") or "",
                "verdict": "unknown",
                "reason": "特殊/赛季/未收录物品",
                "flea": None,
                "trader": None,
            })

        # Sort summary list: sell_trader -> sell_flea -> excess -> keep_kappa -> keep_need, highest value first
        order_rank = {
            "sell_trader": 0,
            "sell_flea": 1,
            "excess": 2,
            "keep_kappa": 3,
            "keep_need": 4,
        }
        summary_items.sort(
            key=lambda x: (
                order_rank.get(x["verdict"], 9),
                -(int(x["pricing"].get("bestSellPrice") or 0) * max(1, x["sellableQty"] or x["countInBox"])),
                x["name"],
            )
        )

        return {
            "mode": m,
            "containerName": container_scan.get("container_name") or "容器",
            "gridSize": container_scan.get("grid_size") or [14, 14],
            "guideMeta": self.status(),
            "totals": totals,
            "slots": enriched_slots,
            "items": summary_items,
        }

    def build_collection_enrichment(
        self,
        item_ids: List[str],
        mode: str = "pve",
    ) -> Dict[str, Dict[str, Any]]:
        """Compact per-item pricing + barter/craft count map for enriching the Collection tab."""
        self.ensure_loaded()
        m = self._normalize_mode(mode)
        imap = self.items_by_id.get(m) or {}
        b_in = self.barters_by_input.get(m) or {}
        c_in = self.crafts_by_input.get(m) or {}
        c_out = self.crafts_by_output.get(m) or {}

        out: Dict[str, Dict[str, Any]] = {}
        for iid in item_ids:
            it = imap.get(iid)
            if not it:
                continue
            slots = max(1, int(it.get("slots") or 1))
            no_flea = bool(it.get("noFlea"))
            flea = None if no_flea else (int(it["flea"]) if (it.get("flea") or 0) > 0 else None)
            tr = it.get("trader") if isinstance(it.get("trader"), dict) else None
            out[iid] = {
                "flea": flea,
                "fleaPerSlot": int(round(flea / slots)) if flea else None,
                "noFlea": no_flea,
                "trader": tr,
                "slots": slots,
                "barters": len(b_in.get(iid) or []),
                "crafts": len(c_in.get(iid) or []),
                "craftable": len(c_out.get(iid) or []) > 0,
            }
        return out


_GUIDE_SINGLETON: Optional[GuideFoundation] = None


def get_guide_foundation() -> GuideFoundation:
    global _GUIDE_SINGLETON
    if _GUIDE_SINGLETON is None:
        _GUIDE_SINGLETON = GuideFoundation()
    return _GUIDE_SINGLETON
