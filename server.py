import base64
import hmac
import json
import os
import re
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from typing import Any, Dict, List

PORT = int(os.environ.get("TARKOV_PORT", "8080"))
BIND = os.environ.get("TARKOV_BIND", "")
DISABLE_OCR = os.environ.get("TARKOV_DISABLE_OCR", "0") == "1"
SYNC_TOKEN = os.environ.get("TARKOV_SYNC_TOKEN", "").strip()

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PUBLIC_DIR = os.path.join(BASE_DIR, "public")
DATA_DIR = os.path.join(BASE_DIR, "data")
SYNC_FILE = os.environ.get("TARKOV_SYNC_FILE", os.path.join(DATA_DIR, "progress_save.json"))
WATCHER_CONFIG_FILE = os.environ.get("TARKOV_WATCHER_CONFIG", os.path.join(DATA_DIR, "watcher_config.json"))
BOX_AUDITS_FILE = os.path.join(DATA_DIR, "box_audits.json")
AUDIT_IMAGES_DIR = os.path.join(DATA_DIR, "audit_images")
MAX_BOX_AUDITS = 8
MAX_SYNC_BYTES = 2 * 1024 * 1024  # 2 MB safety cap
MAX_IMAGE_BYTES = 50 * 1024 * 1024  # 50 MB safety cap for uncompressed PixPin 2K/4K PNGs

DEFAULT_WATCHER_CONFIG = {
    "desktopBase": r"C:\Users\ASUS\Desktop",
    "autoWatch": True,
    "directories": [
        {
            "id": "steam-3932890",
            "label": "Steam 截图",
            "path": r"C:\Program Files (x86)\Steam\userdata\1121518281\760\remote\3932890\screenshots",
            "enabled": True,
            "fixed": True,
        }
    ],
}

# Lazy-loaded Scanner Engine (only imported when OCR is enabled)
scanner_engine = None
scanner_lock = threading.Lock()
sync_lock = threading.Lock()
watcher_lock = threading.Lock()
audit_lock = threading.Lock()
icon_fetch_lock = threading.Lock()

# Runtime state for DELTA screenshot watcher agent
watcher_runtime = {
    "lastHeartbeat": 0.0,
    "host": None,
    "status": "offline",  # offline | idle | scanning
    "progress": None,     # { current, total, file }
    "dirStats": {},       # path -> { exists, count }
    "pendingScan": None,  # { id, scope: 'all'|'new', fallbackMode: 'pve', requestedAt }
    "recentScans": [],    # last 12 scan summaries
}


def get_scanner():
    global scanner_engine
    if DISABLE_OCR:
        raise RuntimeError("当前服务器已关闭 OCR 识图功能")
    with scanner_lock:
        if scanner_engine is None:
            if BASE_DIR not in sys.path:
                sys.path.append(BASE_DIR)
            from scripts.scanner_engine import TarkovScannerEngine
            scanner_engine = TarkovScannerEngine()
    return scanner_engine


def check_sync_auth(headers) -> bool:
    if not SYNC_TOKEN:
        return True
    provided = headers.get("X-Sync-Token", "").strip()
    if not provided:
        auth = headers.get("Authorization", "").strip()
        if auth.lower().startswith("bearer "):
            provided = auth[7:].strip()
    return bool(provided) and hmac.compare_digest(provided, SYNC_TOKEN)


def atomic_write_json(path: str, data: dict):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    raw_bytes = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
    fd, tmp_path = tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(path)), suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(raw_bytes)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, path)
    except Exception:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)
        raise


def get_sync_meta():
    if not os.path.exists(SYNC_FILE):
        return {"hasSave": False, "updatedAt": None, "bytes": 0}
    stat = os.stat(SYNC_FILE)
    updated_at = datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat()
    return {"hasSave": True, "updatedAt": updated_at, "bytes": stat.st_size}


def load_sync_data() -> dict:
    if not os.path.exists(SYNC_FILE):
        return {}
    with open(SYNC_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_sync_payload(raw_bytes: bytes):
    os.makedirs(os.path.dirname(os.path.abspath(SYNC_FILE)), exist_ok=True)
    with sync_lock:
        fd, tmp_path = tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(SYNC_FILE)), suffix=".tmp")
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(raw_bytes)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_path, SYNC_FILE)
        except Exception:
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)
            raise
    return get_sync_meta()


def normalize_mode(mode: str) -> str:
    m = str(mode or "").lower().replace(" ", "").strip()
    if m in ("pvps", "pvp-season", "season", "seasonal"):
        return "pvps"
    if m in ("pvp", "regular"):
        return "pvp"
    return "pve"


def load_watcher_config() -> dict:
    with watcher_lock:
        if os.path.exists(WATCHER_CONFIG_FILE):
            try:
                with open(WATCHER_CONFIG_FILE, "r", encoding="utf-8") as f:
                    cfg = json.load(f)
                if isinstance(cfg, dict) and isinstance(cfg.get("directories"), list):
                    return cfg
            except Exception:
                pass
        cfg = json.loads(json.dumps(DEFAULT_WATCHER_CONFIG))
        atomic_write_json(WATCHER_CONFIG_FILE, cfg)
        return cfg


def save_watcher_config(cfg: dict) -> dict:
    with watcher_lock:
        atomic_write_json(WATCHER_CONFIG_FILE, cfg)
        return cfg


def build_watcher_status_payload() -> dict:
    cfg = load_watcher_config()
    now = time.time()
    with watcher_lock:
        online = (now - watcher_runtime["lastHeartbeat"]) < 15.0
        state = watcher_runtime["status"] if online else "offline"
        dir_stats = dict(watcher_runtime["dirStats"])
        recent = list(watcher_runtime["recentScans"])
        pending = watcher_runtime["pendingScan"]
        progress = watcher_runtime["progress"] if online else None
        host = watcher_runtime["host"]
        last_seen = (
            datetime.fromtimestamp(watcher_runtime["lastHeartbeat"], tz=timezone.utc).isoformat()
            if watcher_runtime["lastHeartbeat"] > 0
            else None
        )

    enriched_dirs = []
    for d in cfg.get("directories", []):
        st = dir_stats.get(d.get("path", ""), {})
        enriched_dirs.append({
            **d,
            "exists": st.get("exists"),
            "count": st.get("count"),
        })

    return {
        "ok": True,
        "online": online,
        "host": host or "DELTA",
        "status": state,
        "lastSeen": last_seen,
        "progress": progress,
        "desktopBase": cfg.get("desktopBase", DEFAULT_WATCHER_CONFIG["desktopBase"]),
        "autoWatch": bool(cfg.get("autoWatch", True)),
        "directories": enriched_dirs,
        "pendingScan": pending,
        "recentScans": recent,
    }


def get_guide():
    if BASE_DIR not in sys.path:
        sys.path.append(BASE_DIR)
    from scripts.guide_foundation import get_guide_foundation
    return get_guide_foundation()


def get_mode_save_bucket(mode: str = "pve") -> dict:
    m = normalize_mode(mode)
    with sync_lock:
        save = load_sync_data()
    if not isinstance(save, dict):
        return {}
    modes = save.get("modes")
    if isinstance(modes, dict) and isinstance(modes.get(m), dict):
        return modes[m]
    if m == "pve":
        return {
            "tasks": save.get("tasks") or {},
            "hideout": save.get("hideout") or {},
            "stash": save.get("stash") or {},
            "doneItems": save.get("doneItems") or {},
        }
    return {}


def load_box_audits() -> list:
    if not os.path.exists(BOX_AUDITS_FILE):
        return []
    try:
        with open(BOX_AUDITS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except Exception:
        return []


def store_box_audit(container_scan: dict, filename: str, mode: str) -> dict:
    """
    Save a stateless container screenshot audit snapshot (raw slot detections + cropped grid JPEG).
    Never modifies progress_save.json. Dynamically re-evaluated on read against live guide prices
    and latest completed tasks/hideout levels.
    """
    os.makedirs(AUDIT_IMAGES_DIR, exist_ok=True)
    audit_id = uuid.uuid4().hex[:12]
    crop_bytes = container_scan.get("crop_jpeg")
    has_image = False
    if isinstance(crop_bytes, (bytes, bytearray)) and len(crop_bytes) > 0:
        img_path = os.path.join(AUDIT_IMAGES_DIR, f"{audit_id}.jpg")
        with open(img_path, "wb") as f:
            f.write(crop_bytes)
        has_image = True

    raw_entry = {
        "auditId": audit_id,
        "file": filename,
        "mode": normalize_mode(mode),
        "capturedAt": datetime.now(timezone.utc).isoformat(),
        "hasImage": has_image,
        "container_name": container_scan.get("container_name") or "容器",
        "grid_size": container_scan.get("grid_size") or [14, 14],
        "occupied_cells": int(container_scan.get("occupied_cells") or 0),
        "total_items": int(container_scan.get("total_items") or 0),
        "slots": container_scan.get("slots") or [],
    }

    with audit_lock:
        entries = load_box_audits()
        # Replace older entry with identical filename to avoid cluttering history on re-scans
        removed_ids = []
        filtered = []
        for e in entries:
            if isinstance(e, dict) and e.get("file") == filename and filename not in ("clipboard.png", "upload.png"):
                if e.get("auditId"):
                    removed_ids.append(e["auditId"])
                continue
            filtered.append(e)
        filtered.insert(0, raw_entry)
        for overflow in filtered[MAX_BOX_AUDITS:]:
            if isinstance(overflow, dict) and overflow.get("auditId"):
                removed_ids.append(overflow["auditId"])
        filtered = filtered[:MAX_BOX_AUDITS]
        atomic_write_json(BOX_AUDITS_FILE, filtered)

        for rid in removed_ids:
            old_img = os.path.join(AUDIT_IMAGES_DIR, f"{rid}.jpg")
            if os.path.exists(old_img):
                try:
                    os.unlink(old_img)
                except OSError:
                    pass

    return raw_entry


def evaluate_stored_audit(raw_entry: dict, mode_override: str = None) -> dict:
    mode = normalize_mode(mode_override or raw_entry.get("mode") or "pve")
    gf = get_guide()
    mode_save = get_mode_save_bucket(mode)
    evaluated = gf.build_box_audit(raw_entry, mode=mode, mode_save=mode_save)
    evaluated["auditId"] = raw_entry.get("auditId")
    evaluated["file"] = raw_entry.get("file")
    evaluated["capturedAt"] = raw_entry.get("capturedAt")
    evaluated["hasImage"] = bool(raw_entry.get("hasImage"))
    evaluated["imageUrl"] = f"./api/audit/image/{raw_entry['auditId']}.jpg" if raw_entry.get("hasImage") else None
    return evaluated


def _multiset_jaccard(a: dict, b: dict) -> float:
    keys = set(a.keys()) | set(b.keys())
    if not keys:
        return 0.0
    inter = sum(min(int(a.get(k, 0)), int(b.get(k, 0))) for k in keys)
    union = sum(max(int(a.get(k, 0)), int(b.get(k, 0))) for k in keys)
    return float(inter) / float(union) if union > 0 else 0.0


def merge_parsed_screenshot_into_save(parsed: dict, fallback_mode: str = "pve") -> dict:
    """
    Merge parsed screenshot results (active/completed tasks, objective fractions, hideout levels)
    into the server's progress_save.json without losing existing multi-mode progress.
    """
    target_mode = normalize_mode(parsed.get("mode") or fallback_mode or "pve")
    changed = False

    with sync_lock:
        save = load_sync_data()
        if not isinstance(save, dict):
            save = {}

        # Ensure v2.1 multi-mode structure while keeping top-level PvE compatibility
        if "modes" not in save or not isinstance(save.get("modes"), dict):
            legacy_mode = normalize_mode((save.get("tasks") or {}).get("mode") or "pve")
            legacy_tasks = dict(save.get("tasks") or {})
            legacy_tasks.setdefault("completed", {})
            legacy_tasks.setdefault("active", {})
            legacy_tasks.setdefault("objectives", {})
            legacy_tasks.setdefault("objectiveProgress", {})
            legacy_tasks["mode"] = legacy_mode
            legacy_tasks.setdefault("faction", "all")

            # Migrate legacy scanMeta into active/objectiveProgress
            scan_meta = save.get("scanMeta") or {}
            for tid in (scan_meta.get("activeTasks") or {}).keys():
                legacy_tasks["active"][str(tid)] = True
            for tid, prog in (scan_meta.get("objectiveProgress") or {}).items():
                if isinstance(prog, list):
                    legacy_tasks["objectiveProgress"][str(tid)] = prog

            save = {
                "version": "2.1",
                "exportedAt": datetime.now(timezone.utc).isoformat(),
                "activeMode": legacy_mode,
                "modes": {
                    "pve": {"tasks": {"completed": {}, "active": {}, "objectives": {}, "objectiveProgress": {}, "mode": "pve", "faction": "all"}, "hideout": {"stations": {}, "items": {}}, "stash": {}},
                    "pvp": {"tasks": {"completed": {}, "active": {}, "objectives": {}, "objectiveProgress": {}, "mode": "pvp", "faction": "all"}, "hideout": {"stations": {}, "items": {}}, "stash": {}},
                    "pvps": {"tasks": {"completed": {}, "active": {}, "objectives": {}, "objectiveProgress": {}, "mode": "pvps", "faction": "all"}, "hideout": {"stations": {}, "items": {}}, "stash": {}},
                },
            }
            save["modes"][legacy_mode] = {
                "tasks": legacy_tasks,
                "hideout": save.get("hideout") or {"stations": {}, "items": {}},
                "stash": save.get("stash") or {},
            }

        mode_bucket = save["modes"].setdefault(
            target_mode,
            {
                "tasks": {"completed": {}, "active": {}, "objectives": {}, "objectiveProgress": {}, "mode": target_mode, "faction": "all"},
                "hideout": {"stations": {}, "items": {}},
                "stash": {},
            },
        )
        t_prog = mode_bucket.setdefault("tasks", {})
        t_prog.setdefault("completed", {})
        t_prog.setdefault("active", {})
        t_prog.setdefault("objectives", {})
        t_prog.setdefault("objectiveProgress", {})
        t_prog["mode"] = target_mode
        t_prog.setdefault("faction", "all")

        auto_prereq_titles = []
        auto_diff_titles = []
        auto_reverse_titles = []

        for t in parsed.get("completed_tasks") or []:
            tid = str(t["id"])
            if not t_prog["completed"].get(tid):
                t_prog["completed"][tid] = True
                changed = True
            if t_prog["active"].pop(tid, None) is not None:
                changed = True

        for t in parsed.get("active_tasks") or []:
            tid = str(t["id"])
            if t_prog["completed"].get(tid):
                continue
            if not t_prog["active"].get(tid):
                t_prog["active"][tid] = True
                changed = True

        # Rule 1: Strict prerequisite DAG closure (status == ['complete'] ancestors MUST be completed)
        try:
            gf = get_guide()
            seed_ids = (
                [str(t["id"]) for t in (parsed.get("completed_tasks") or [])]
                + [str(t["id"]) for t in (parsed.get("active_tasks") or [])]
            )
            if parsed.get("show_locked_checked") is False:
                seed_ids.extend(str(t["id"]) for t in (parsed.get("available_tasks") or []))
            if seed_ids:
                for anc in gf.infer_completed_prereqs(seed_ids, mode=target_mode):
                    pid = str(anc["id"])
                    if not t_prog["completed"].get(pid):
                        t_prog["completed"][pid] = True
                        auto_prereq_titles.append(anc.get("title") or pid)
                        changed = True
                    if t_prog["active"].pop(pid, None) is not None:
                        changed = True

            # Rule 2: Same-trader full uncompleted-list diff (when '显示已完成' is OFF and left column
            # fits completely on screen with zero scroll clipping and zero OCR misses, any previously
            # active task of the same trader that disappeared from the list has been turned in).
            trader_name = parsed.get("trader")
            if (
                parsed.get("screen_type") == "trader_tasks"
                and parsed.get("show_completed_checked") is False
                and parsed.get("left_list_complete") is True
                and trader_name
            ):
                visible_ids = (
                    {str(t["id"]) for t in (parsed.get("completed_tasks") or [])}
                    | {str(t["id"]) for t in (parsed.get("active_tasks") or [])}
                    | {str(t["id"]) for t in (parsed.get("available_tasks") or [])}
                )
                trader_tids = gf.get_trader_task_ids(trader_name, mode=target_mode)
                tmap = gf.tasks_by_id.get(target_mode) or gf.tasks_by_id.get("pve") or {}
                for active_tid in list(t_prog["active"].keys()):
                    if active_tid in trader_tids and active_tid not in visible_ids:
                        t_prog["active"].pop(active_tid, None)
                        if not t_prog["completed"].get(active_tid):
                            t_prog["completed"][active_tid] = True
                            auto_diff_titles.append((tmap.get(active_tid) or {}).get("name") or active_tid)
                        changed = True

                # Rule 3: Wiki-fused fixed-point reverse inference (when player_level & trader_level are
                # known from the screenshot and the trader's full uncompleted list is visible, any
                # strictly-deterministic task whose ALL unlock preconditions are provably satisfied
                # yet is absent from the visible list MUST already be completed).
                p_lvl = parsed.get("player_level")
                t_ll = parsed.get("trader_level")
                t_rep = parsed.get("trader_rep")
                if p_lvl is not None and t_ll is not None:
                    rev_list = gf.infer_reverse_completed(
                        trader_name=trader_name,
                        visible_task_ids=list(visible_ids),
                        known_completed_ids=list(t_prog["completed"].keys()),
                        player_level=int(p_lvl),
                        trader_level=int(t_ll),
                        trader_rep=t_rep,
                        mode=target_mode,
                        player_faction=t_prog.get("faction") if t_prog.get("faction") not in (None, "all") else None,
                    )
                    for r_item in rev_list:
                        rid = str(r_item["id"])
                        if not t_prog["completed"].get(rid):
                            t_prog["completed"][rid] = True
                            auto_reverse_titles.append(r_item.get("title") or rid)
                            changed = True
                        if t_prog["active"].pop(rid, None) is not None:
                            changed = True
        except Exception:
            pass

        for tid, progs in (parsed.get("objective_progress") or {}).items():
            if progs and t_prog["objectiveProgress"].get(str(tid)) != progs:
                t_prog["objectiveProgress"][str(tid)] = progs
                changed = True
            # Also sync per-objective completion booleans from indexed progress entries
            if isinstance(progs, list):
                obj_map = t_prog["objectives"].setdefault(str(tid), {})
                for item in progs:
                    if isinstance(item, dict) and item.get("index") is not None:
                        idx_k = str(item["index"])
                        val = bool(item.get("done"))
                        if obj_map.get(idx_k) != val:
                            obj_map[idx_k] = val
                            changed = True

        for tid, done_map in (parsed.get("objective_done") or {}).items():
            if isinstance(done_map, dict):
                obj_map = t_prog["objectives"].setdefault(str(tid), {})
                for idx_k, val in done_map.items():
                    bval = bool(val)
                    if obj_map.get(str(idx_k)) != bval:
                        obj_map[str(idx_k)] = bval
                        changed = True

        if parsed.get("hideout_levels"):
            h_prog = mode_bucket.setdefault("hideout", {"stations": {}, "items": {}})
            h_prog.setdefault("stations", {})
            for sid, lv in parsed["hideout_levels"].items():
                if int(h_prog["stations"].get(sid) or 0) < int(lv):
                    h_prog["stations"][sid] = int(lv)
                    changed = True

        # Option A: container screenshots are purely stateless Box Audits and NEVER mutate
        # long-term stash / hideout.items counts, avoiding drift from frequent sorting & box swaps.

        if changed:
            save["version"] = "2.1"
            save["exportedAt"] = datetime.now(timezone.utc).isoformat()
            # Keep top-level PvE mirrors updated
            pve_bucket = save["modes"].get("pve", {})
            save["tasks"] = pve_bucket.get("tasks", {})
            save["hideout"] = pve_bucket.get("hideout", {})
            save["stash"] = pve_bucket.get("stash", {})
            atomic_write_json(SYNC_FILE, save)

    return {
        "mode": target_mode,
        "changed": changed,
        "meta": get_sync_meta(),
        "inferredPrereqCount": len(auto_prereq_titles),
        "inferredDiffCount": len(auto_diff_titles),
        "inferredReverseCount": len(auto_reverse_titles),
        "inferredCompletedTitles": (auto_prereq_titles + auto_diff_titles + auto_reverse_titles)[:16],
    }


class TarkovHandler(SimpleHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=PUBLIC_DIR, **kwargs)

    def send_json(self, status_code: int, payload: dict):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def read_json_body(self, max_bytes: int = MAX_SYNC_BYTES) -> dict:
        content_length = int(self.headers.get("Content-Length", 0))
        if content_length <= 0 or content_length > max_bytes:
            raise ValueError(f"请求体体积超出限制 (最大 {max_bytes // 1024} KB)")
        raw = self.rfile.read(content_length)
        parsed = json.loads(raw.decode("utf-8"))
        if not isinstance(parsed, dict):
            raise ValueError("请求内容必须是有效 JSON 对象")
        return parsed

    def end_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Sync-Token, Authorization")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        clean_path = self.path.split("?", 1)[0]
        if clean_path.startswith("/api/audit/image/") or clean_path.startswith("/api/item-icon/"):
            self.send_header("Cache-Control", "public, max-age=86400")
        elif clean_path.startswith("/api/"):
            self.send_header("Cache-Control", "no-store")
        elif clean_path.startswith("/uploads/"):
            self.send_header("Cache-Control", "public, max-age=86400")
        else:
            self.send_header("Cache-Control", "no-cache")
        if clean_path.endswith("sw.js"):
            self.send_header("Service-Worker-Allowed", "/")
            self.send_header("Content-Type", "application/javascript; charset=utf-8")
        super().end_headers()

    def copyfile(self, source, outputfile):
        try:
            super().copyfile(source, outputfile)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def guess_type(self, path):
        if path.endswith(".svg"):
            return "image/svg+xml"
        if path.endswith("manifest.json"):
            return "application/manifest+json"
        if path.endswith(".json"):
            return "application/json; charset=utf-8"
        if path.endswith(".webp"):
            return "image/webp"
        if path.endswith(".png"):
            return "image/png"
        if path.endswith(".ico"):
            return "image/x-icon"
        return super().guess_type(path)

    def do_OPTIONS(self):
        self.send_response(204)
        self.end_headers()

    def do_GET(self):
        parsed_url = urllib.parse.urlparse(self.path)
        clean_path = parsed_url.path
        qs = urllib.parse.parse_qs(parsed_url.query)

        if clean_path == "/api/health":
            meta = get_sync_meta()
            guide_status = None
            try:
                guide_status = get_guide().status()
            except Exception:
                guide_status = {"connected": False}
            ocr_engine = None
            if not DISABLE_OCR:
                try:
                    ocr_engine = get_scanner().ocr.name
                except Exception:
                    ocr_engine = None
            try:
                catalog_count = len(get_guide().get_mode_items("pve"))
            except Exception:
                catalog_count = 0
            self.send_json(200, {
                "ok": True,
                "ocr": not DISABLE_OCR,
                "ocrEngine": ocr_engine,
                "catalogCount": catalog_count,
                "authRequired": bool(SYNC_TOKEN),
                "hasSave": meta["hasSave"],
                "updatedAt": meta["updatedAt"],
                "bytes": meta["bytes"],
                "guide": guide_status,
            })
            return

        if clean_path == "/api/guide/status":
            try:
                self.send_json(200, {"ok": True, **get_guide().status()})
            except Exception as e:
                self.send_json(500, {"ok": False, "error": str(e)})
            return

        if clean_path == "/api/tasks/unlock-graph":
            try:
                mode = normalize_mode((qs.get("mode") or ["pve"])[0])
                self.send_json(200, {"ok": True, **get_guide().get_unlock_graph_summary(mode=mode)})
            except Exception as e:
                self.send_json(500, {"ok": False, "error": str(e)})
            return

        if clean_path == "/api/guide/enrichment":
            try:
                mode = normalize_mode((qs.get("mode") or ["pve"])[0])
                gf = get_guide()
                raw_ids = (qs.get("ids") or [""])[0].strip()
                if raw_ids:
                    item_ids = [x.strip() for x in raw_ids.split(",") if x.strip()]
                else:
                    col_path = os.path.join(PUBLIC_DIR, "data", "collection.json")
                    with open(col_path, "r", encoding="utf-8") as f:
                        item_ids = [it["id"] for it in json.load(f).get("items", []) if it.get("id")]
                self.send_json(200, {
                    "ok": True,
                    "mode": mode,
                    "guideMeta": gf.status(),
                    "items": gf.build_collection_enrichment(item_ids, mode=mode),
                })
            except Exception as e:
                self.send_json(500, {"ok": False, "error": str(e)})
            return

        if clean_path.startswith("/api/guide/item/"):
            item_id = clean_path[len("/api/guide/item/"):].strip("/")
            if not re.fullmatch(r"[a-zA-Z0-9_-]{6,64}", item_id):
                self.send_json(400, {"ok": False, "error": "无效的物品 ID"})
                return
            try:
                mode = normalize_mode((qs.get("mode") or ["pve"])[0])
                gf = get_guide()
                mode_save = get_mode_save_bucket(mode)
                ev = gf.evaluate_item(item_id, mode=mode, mode_save=mode_save)
                self.send_json(200, {"ok": True, "guideMeta": gf.status(), "item": ev})
            except Exception as e:
                self.send_json(500, {"ok": False, "error": str(e)})
            return

        if clean_path == "/api/audit/list":
            if not check_sync_auth(self.headers):
                self.send_json(401, {"ok": False, "error": "同步令牌无效或未填写"})
                return
            try:
                mode = normalize_mode((qs.get("mode") or ["pve"])[0])
                req_id = (qs.get("id") or [""])[0].strip()
                with audit_lock:
                    entries = load_box_audits()
                summaries = []
                active_audit = None
                for idx, e in enumerate(entries):
                    if not isinstance(e, dict):
                        continue
                    ev = evaluate_stored_audit(e, mode_override=mode)
                    summaries.append({
                        "auditId": ev["auditId"],
                        "file": ev["file"],
                        "containerName": ev["containerName"],
                        "gridSize": ev["gridSize"],
                        "capturedAt": ev["capturedAt"],
                        "hasImage": ev["hasImage"],
                        "totals": ev["totals"],
                    })
                    if (req_id and ev["auditId"] == req_id) or (not req_id and idx == 0):
                        active_audit = ev
                self.send_json(200, {
                    "ok": True,
                    "mode": mode,
                    "guideMeta": get_guide().status(),
                    "audits": summaries,
                    "active": active_audit,
                })
            except Exception as e:
                self.send_json(500, {"ok": False, "error": str(e)})
            return

        if clean_path.startswith("/api/audit/image/"):
            fname = clean_path[len("/api/audit/image/"):].strip("/")
            m_aid = re.fullmatch(r"([a-f0-9_-]{6,40})\.jpg", fname)
            if not m_aid:
                self.send_json(400, {"ok": False, "error": "无效的体检图 ID"})
                return
            img_path = os.path.join(AUDIT_IMAGES_DIR, f"{m_aid.group(1)}.jpg")
            if not os.path.isfile(img_path):
                self.send_json(404, {"ok": False, "error": "体检图已过期或不存在"})
                return
            with open(img_path, "rb") as f:
                data = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return

        if clean_path.startswith("/api/item-icon/"):
            fname = clean_path[len("/api/item-icon/"):].strip("/")
            m_id = re.fullmatch(r"([a-f0-9]{24})\.webp", fname)
            if not m_id:
                self.send_json(400, {"ok": False, "error": "无效的物品图标 ID"})
                return
            iid = m_id.group(1)
            local_icon = os.path.join(PUBLIC_DIR, "uploads", "base", f"{iid}-base-image.webp")
            if not os.path.isfile(local_icon):
                with icon_fetch_lock:
                    if not os.path.isfile(local_icon):
                        try:
                            os.makedirs(os.path.dirname(local_icon), exist_ok=True)
                            req = urllib.request.Request(
                                f"https://assets.tarkov.dev/{iid}-base-image.webp",
                                headers={"User-Agent": "TarkovOffline/1.0"},
                            )
                            with urllib.request.urlopen(req, timeout=8) as r:
                                raw_b = r.read()
                            if raw_b and len(raw_b) < 512 * 1024:
                                with open(local_icon, "wb") as out_f:
                                    out_f.write(raw_b)
                        except Exception:
                            pass
            if not os.path.isfile(local_icon):
                self.send_json(404, {"ok": False, "error": "Icon not found"})
                return
            with open(local_icon, "rb") as f:
                data = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "image/webp")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return

        if clean_path == "/api/watcher/status":
            if not check_sync_auth(self.headers):
                self.send_json(401, {"ok": False, "error": "同步令牌无效或未填写"})
                return
            self.send_json(200, build_watcher_status_payload())
            return

        if clean_path == "/api/sync":
            if not check_sync_auth(self.headers):
                self.send_json(401, {"ok": False, "error": "同步令牌无效或未填写"})
                return
            if not os.path.exists(SYNC_FILE):
                self.send_json(404, {"ok": False, "error": "服务器尚无云端存档"})
                return
            try:
                with sync_lock:
                    save_data = load_sync_data()
                meta = get_sync_meta()
                self.send_json(200, {"ok": True, "meta": meta, "data": save_data})
            except Exception as e:
                self.send_json(500, {"ok": False, "error": str(e)})
            return

        super().do_GET()

    def do_POST(self):
        clean_path = self.path.split("?", 1)[0]

        if clean_path == "/api/sync":
            if not check_sync_auth(self.headers):
                self.send_json(401, {"ok": False, "error": "同步令牌无效或未填写"})
                return
            try:
                parsed = self.read_json_body(MAX_SYNC_BYTES)
                formatted = json.dumps(parsed, ensure_ascii=False, indent=2).encode("utf-8")
                meta = save_sync_payload(formatted)
                self.send_json(200, {"ok": True, "meta": meta})
            except Exception as e:
                self.send_json(400, {"ok": False, "error": str(e)})
            return

        # Watcher configuration update (called by web UI)
        if clean_path == "/api/watcher/config":
            if not check_sync_auth(self.headers):
                self.send_json(401, {"ok": False, "error": "同步令牌无效或未填写"})
                return
            try:
                payload = self.read_json_body()
                cfg = load_watcher_config()
                if "autoWatch" in payload:
                    cfg["autoWatch"] = bool(payload["autoWatch"])
                if isinstance(payload.get("directories"), list):
                    cleaned = []
                    seen_paths = set()
                    for item in payload["directories"]:
                        if not isinstance(item, dict):
                            continue
                        p = str(item.get("path", "")).strip()
                        if not p:
                            continue
                        key = p.lower().rstrip("\\/")
                        if key in seen_paths:
                            continue
                        seen_paths.add(key)
                        cleaned.append({
                            "id": str(item.get("id") or f"dir-{uuid.uuid4().hex[:8]}"),
                            "label": str(item.get("label") or os.path.basename(p.rstrip("\\/")) or "截图目录").strip(),
                            "path": p,
                            "enabled": bool(item.get("enabled", True)),
                            "fixed": bool(item.get("fixed", False)),
                        })
                    cfg["directories"] = cleaned
                save_watcher_config(cfg)
                self.send_json(200, build_watcher_status_payload())
            except Exception as e:
                self.send_json(400, {"ok": False, "error": str(e)})
            return

        # Queue a manual directory scan on DELTA (called by web UI)
        if clean_path == "/api/watcher/scan":
            if not check_sync_auth(self.headers):
                self.send_json(401, {"ok": False, "error": "同步令牌无效或未填写"})
                return
            try:
                payload = self.read_json_body()
                scope = "new" if payload.get("scope") == "new" else "all"
                fallback_mode = normalize_mode(payload.get("mode") or "pve")
                req_obj = {
                    "id": uuid.uuid4().hex[:10],
                    "scope": scope,
                    "fallbackMode": fallback_mode,
                    "requestedAt": datetime.now(timezone.utc).isoformat(),
                }
                with watcher_lock:
                    watcher_runtime["pendingScan"] = req_obj
                self.send_json(200, {"ok": True, "scanRequest": req_obj, "status": build_watcher_status_payload()})
            except Exception as e:
                self.send_json(400, {"ok": False, "error": str(e)})
            return

        # Heartbeat from DELTA local watcher agent
        if clean_path == "/api/watcher/heartbeat":
            if not check_sync_auth(self.headers):
                self.send_json(401, {"ok": False, "error": "同步令牌无效或未填写"})
                return
            try:
                payload = self.read_json_body()
                cfg = load_watcher_config()
                with watcher_lock:
                    watcher_runtime["lastHeartbeat"] = time.time()
                    watcher_runtime["host"] = str(payload.get("host") or "DELTA")
                    watcher_runtime["status"] = str(payload.get("status") or "idle")
                    watcher_runtime["progress"] = payload.get("progress")
                    if isinstance(payload.get("dirStats"), dict):
                        watcher_runtime["dirStats"] = payload["dirStats"]
                    ack_id = payload.get("ackScanId")
                    if ack_id and watcher_runtime["pendingScan"] and watcher_runtime["pendingScan"]["id"] == ack_id:
                        watcher_runtime["pendingScan"] = None
                    pending = watcher_runtime["pendingScan"]
                self.send_json(200, {
                    "ok": True,
                    "config": cfg,
                    "pendingScan": pending,
                })
            except Exception as e:
                self.send_json(400, {"ok": False, "error": str(e)})
            return

        # Smart screenshot ingest from DELTA watcher agent (runs full task + item OCR & merges save)
        if clean_path == "/api/watcher/ingest":
            if not check_sync_auth(self.headers):
                self.send_json(401, {"ok": False, "error": "同步令牌无效或未填写"})
                return
            if DISABLE_OCR:
                self.send_json(503, {"ok": False, "error": "当前服务器未启用 OCR 识图功能"})
                return
            try:
                from PIL import Image
                if BASE_DIR not in sys.path:
                    sys.path.append(BASE_DIR)
                from scripts.scan_steam_screenshots import parse_screenshot

                payload = self.read_json_body(MAX_IMAGE_BYTES)
                filename = str(payload.get("filename") or "screenshot.png")
                dir_label = str(payload.get("dirLabel") or "截图目录")
                fallback_mode = normalize_mode(payload.get("fallbackMode") or "pve")
                base64_image = str(payload.get("image") or "")
                if "," in base64_image:
                    base64_image = base64_image.split(",", 1)[1]

                img = Image.open(BytesIO(base64.b64decode(base64_image))).convert("RGB")
                scanner = get_scanner()

                # Run smart trader-task/hideout/container parser (with cropped grid JPEG for box audits)
                parsed = parse_screenshot(
                    filename, scanner.ocr, scanner.tasks, scanner.hideout_stations,
                    img_input=img, include_crop=True,
                )

                # For container screenshots, store a stateless Box Audit (Option A: never mutates long-term stash)
                matched_items = []
                audit_id = None
                audit_totals = None
                c_scan = parsed.get("container_scan")
                eff_mode = normalize_mode(parsed.get("mode") or fallback_mode or "pve")
                if parsed.get("screen_type") == "container" and isinstance(c_scan, dict):
                    raw_audit = store_box_audit(c_scan, filename=filename, mode=eff_mode)
                    ev_audit = evaluate_stored_audit(raw_audit, mode_override=eff_mode)
                    audit_id = ev_audit["auditId"]
                    audit_totals = ev_audit["totals"]
                    matched_items = c_scan.get("matched_named") or []
                elif parsed.get("screen_type") not in ("trader_tasks", "skills", "story_tasks", "hideout"):
                    lines = scanner.recognize_image(img)
                    generic = scanner.match_content(lines)
                    matched_items = generic.get("matched_items", [])

                merge_info = merge_parsed_screenshot_into_save(parsed, fallback_mode=fallback_mode)

                summary = {
                    "time": datetime.now(timezone.utc).isoformat(),
                    "file": filename,
                    "dirLabel": dir_label,
                    "screenType": parsed.get("screen_type"),
                    "mode": merge_info["mode"],
                    "trader": parsed.get("trader"),
                    "traderLevel": parsed.get("trader_level"),
                    "traderRep": parsed.get("trader_rep"),
                    "playerLevel": parsed.get("player_level"),
                    "showCompletedChecked": parsed.get("show_completed_checked"),
                    "showLockedChecked": parsed.get("show_locked_checked"),
                    "leftListComplete": bool(parsed.get("left_list_complete")),
                    "activeCount": len(parsed.get("active_tasks") or []),
                    "completedCount": len(parsed.get("completed_tasks") or []),
                    "inferredPrereqCount": merge_info.get("inferredPrereqCount", 0),
                    "inferredDiffCount": merge_info.get("inferredDiffCount", 0),
                    "inferredReverseCount": merge_info.get("inferredReverseCount", 0),
                    "inferredCompletedTitles": merge_info.get("inferredCompletedTitles") or [],
                    "activeTitles": [t["title"] for t in (parsed.get("active_tasks") or [])[:8]],
                    "completedTitles": [t["title"] for t in (parsed.get("completed_tasks") or [])[:8]],
                    "objectiveProgress": parsed.get("objective_progress") or {},
                    "hideoutCount": len(parsed.get("hideout_levels") or {}),
                    "hideoutNamed": parsed.get("hideout_named") or {},
                    "auditId": audit_id,
                    "auditTotals": audit_totals,
                    "containerName": (c_scan or {}).get("container_name") if isinstance(c_scan, dict) else None,
                    "containerTypes": len((c_scan or {}).get("matched_counts") or {}) if isinstance(c_scan, dict) else 0,
                    "containerPieces": sum((c_scan or {}).get("matched_counts", {}).values()) if isinstance(c_scan, dict) else 0,
                    "matchedItems": [
                        {
                            "name": it["name"],
                            "count": it.get("count", 1),
                            "requires_fir": it.get("requires_fir", False),
                            "total_need": it.get("total_need", 0),
                        }
                        for it in matched_items[:12]
                    ],
                    "saveUpdated": merge_info["changed"],
                }

                with watcher_lock:
                    watcher_runtime["recentScans"].insert(0, summary)
                    watcher_runtime["recentScans"] = watcher_runtime["recentScans"][:12]

                self.send_json(200, {"ok": True, "summary": summary, "meta": merge_info["meta"]})
            except Exception as e:
                self.send_json(500, {"ok": False, "error": str(e)})
            return

        # Stateless container screenshot Box Audit upload (from Web UI Ctrl+V / file picker)
        if clean_path == "/api/audit/analyze":
            if DISABLE_OCR:
                self.send_json(503, {"ok": False, "error": "当前服务器未启用 OCR 识图功能"})
                return
            try:
                from PIL import Image
                if BASE_DIR not in sys.path:
                    sys.path.append(BASE_DIR)
                from scripts.scan_steam_screenshots import parse_screenshot

                payload = self.read_json_body(MAX_IMAGE_BYTES)
                filename = str(payload.get("filename") or "upload.png")
                mode = normalize_mode(payload.get("mode") or "pve")
                base64_image = str(payload.get("image") or "")
                if "," in base64_image:
                    base64_image = base64_image.split(",", 1)[1]

                img = Image.open(BytesIO(base64.b64decode(base64_image))).convert("RGB")
                scanner = get_scanner()
                parsed = parse_screenshot(
                    filename, scanner.ocr, scanner.tasks, scanner.hideout_stations,
                    img_input=img, include_crop=True,
                )
                c_scan = parsed.get("container_scan")
                if parsed.get("screen_type") != "container" or not isinstance(c_scan, dict):
                    self.send_json(400, {"ok": False, "error": "未在截图中检测到打开的容器窗口（如幸运Scav垃圾箱 / 物品箱 / 医疗箱等）"})
                    return
                eff_mode = normalize_mode(parsed.get("mode") or mode)
                raw_audit = store_box_audit(c_scan, filename=filename, mode=eff_mode)
                ev_audit = evaluate_stored_audit(raw_audit, mode_override=eff_mode)
                self.send_json(200, {"ok": True, "auditId": ev_audit["auditId"], "audit": ev_audit})
            except Exception as e:
                self.send_json(500, {"ok": False, "error": str(e)})
            return

        # Single-image AI Scanner OCR & Content Matcher Endpoint (Ctrl+V / drag-drop)
        if clean_path == "/api/scanner/recognize":
            if DISABLE_OCR:
                self.send_json(503, {"code": 1, "error": "当前服务器未启用 OCR 识图功能"})
                return
            try:
                from PIL import Image
                if BASE_DIR not in sys.path:
                    sys.path.append(BASE_DIR)
                from scripts.scan_steam_screenshots import parse_screenshot

                payload = self.read_json_body(MAX_IMAGE_BYTES)
                mode = normalize_mode(payload.get("mode") or "pve")
                base64_image = payload.get("image", "")
                if "," in base64_image:
                    base64_image = base64_image.split(",", 1)[1]

                image_bytes = base64.b64decode(base64_image)
                img = Image.open(BytesIO(image_bytes)).convert("RGB")
                scanner = get_scanner()

                # Auto-detect container popup screenshots and return a full stateless Box Audit!
                parsed = parse_screenshot(
                    "clipboard.png", scanner.ocr, scanner.tasks, scanner.hideout_stations,
                    img_input=img, include_crop=True,
                )
                c_scan = parsed.get("container_scan")
                if parsed.get("screen_type") == "container" and isinstance(c_scan, dict):
                    eff_mode = normalize_mode(parsed.get("mode") or mode)
                    raw_audit = store_box_audit(c_scan, filename="clipboard.png", mode=eff_mode)
                    ev_audit = evaluate_stored_audit(raw_audit, mode_override=eff_mode)
                    self.send_json(200, {
                        "code": 0,
                        "data": {
                            "screen_type": "container",
                            "auditId": ev_audit["auditId"],
                            "audit": ev_audit,
                            "full_text": f"{ev_audit['containerName']} · 识别 {ev_audit['totals']['recognizedItems']} 件物品",
                            "matched_items": [],
                            "matched_tasks": [],
                        },
                    })
                    return

                lines = scanner.recognize_image(img)
                matched = scanner.match_content(lines)
                # Enrich matched items with live tarkov-guide pricing & barter/craft counts
                try:
                    gf = get_guide()
                    ids = [it["id"] for it in matched.get("matched_items", []) if it.get("id")]
                    enrich = gf.build_collection_enrichment(ids, mode=mode)
                    for it in matched.get("matched_items", []):
                        ex = enrich.get(it.get("id"))
                        if ex:
                            it["guide"] = ex
                except Exception:
                    pass

                self.send_json(200, {"code": 0, "data": matched})
                return
            except Exception as e:
                self.send_json(500, {"code": 1, "error": str(e)})
                return

        # Stateless standard JSON screenshot parser for TRAE / DeepSeek & DAVIS AR HUD
        if clean_path == "/api/parse-screenshot":
            if not check_sync_auth(self.headers):
                self.send_json(401, {"ok": False, "error": "同步令牌无效或未填写"})
                return
            if DISABLE_OCR:
                self.send_json(503, {"ok": False, "error": "当前服务器未启用 OCR 识图功能"})
                return
            t_start = time.perf_counter()
            try:
                from PIL import Image
                if BASE_DIR not in sys.path:
                    sys.path.append(BASE_DIR)
                from scripts.scan_steam_screenshots import parse_screenshot

                payload = self.read_json_body(MAX_IMAGE_BYTES)
                filename = str(payload.get("filename") or "screenshot.jpg")
                mode = normalize_mode(payload.get("mode") or "pve")
                lang = str(payload.get("lang") or "").strip().lower()
                allow_partial = bool(payload.get("allowPartialGrid", False))
                b64 = str(payload.get("image") or "")
                if "," in b64:
                    b64 = b64.split(",", 1)[1]
                img = Image.open(BytesIO(base64.b64decode(b64))).convert("RGB")
                scanner = get_scanner()
                parsed = parse_screenshot(
                    filename, scanner.ocr, scanner.tasks, scanner.hideout_stations,
                    img_input=img, include_crop=False,
                    allow_partial_grid=allow_partial, lang=lang,
                )
                c_scan = parsed.get("container_scan") or {}
                raw_slots = c_scan.get("slots") or []
                grid_size = c_scan.get("grid_size") or []
                eff_mode = normalize_mode(parsed.get("mode") or mode)

                groups: Dict[str, List[List[int]]] = {}
                item_counts: Dict[str, int] = {}
                unknown_slots: List[Dict[str, Any]] = []
                for s in raw_slots:
                    iid = s.get("itemId")
                    if not iid:
                        unknown_slots.append({"c": s.get("c"), "r": s.get("r"), "label": s.get("label") or ""})
                    else:
                        c0, r0 = int(s.get("c") or 0), int(s.get("r") or 0)
                        wc, hc = int(s.get("wc") or 1), int(s.get("hc") or 1)
                        item_counts[iid] = item_counts.get(iid, 0) + 1
                        groups.setdefault(iid, []).extend(
                            [c0 + dx, r0 + dy] for dy in range(hc) for dx in range(wc)
                        )

                items_out: List[Dict[str, Any]] = []
                if groups:
                    gf = get_guide()
                    mode_save = get_mode_save_bucket(eff_mode)
                    for iid, positions in groups.items():
                        ev = gf.evaluate_item(iid, mode=eff_mode, mode_save=mode_save)
                        pr = ev["pricing"]
                        ch = ev["channels"]
                        needs = ev["needs"]
                        verdict = (
                            ("keep_kappa" if needs["remainingCollector"] > 0 else "keep_need")
                            if needs["remainingTotal"] > 0
                            else ("sell_flea" if pr["sellChannel"] == "flea" else "sell_trader")
                        )
                        items_out.append({
                            "id": iid,
                            "name": ev["name"],
                            "short": ev["short"],
                            "shortEn": ev["shortEn"],
                            "kind": ev["kind"],
                            "sub": ev["sub"],
                            "slots": ev["slots"],
                            "count": item_counts.get(iid, 1),
                            "positions": positions,
                            "flea": pr["flea"],
                            "fleaLow": pr["fleaLow"],
                            "fleaLvl": pr["fleaLvl"],
                            "noFlea": pr["noFlea"],
                            "base": pr["base"],
                            "trader": pr["trader"],
                            "buys": ch["buys"],
                            "bartersTotal": ch["bartersTotal"],
                            "craftsTotal": ch["craftsTotal"],
                            "verdict": verdict,
                            "sellChannel": pr["sellChannel"],
                            "reason": pr["sellNote"],
                        })

                stype = parsed.get("screen_type") or "unknown"
                if stype == "container" and grid_size and grid_size[0] < 10:
                    stype = "partial_grid"

                # Preview Wiki-fused fixed-point reverse inference on read-only parse-screenshot
                rev_preview = []
                if (
                    stype == "trader_tasks"
                    and parsed.get("show_completed_checked") is False
                    and parsed.get("left_list_complete") is True
                    and parsed.get("trader")
                    and parsed.get("player_level") is not None
                    and parsed.get("trader_level") is not None
                ):
                    try:
                        gf_rev = get_guide()
                        msave_rev = get_mode_save_bucket(eff_mode)
                        known_done = list(((msave_rev.get("tasks") or {}).get("completed") or {}).keys())
                        known_done += [str(t["id"]) for t in (parsed.get("completed_tasks") or [])]
                        known_done += [str(t["id"]) for t in (parsed.get("inferred_completed_tasks") or [])]
                        vis_ids = (
                            [str(t["id"]) for t in (parsed.get("completed_tasks") or [])]
                            + [str(t["id"]) for t in (parsed.get("active_tasks") or [])]
                            + [str(t["id"]) for t in (parsed.get("available_tasks") or [])]
                        )
                        rev_preview = [
                            x["title"]
                            for x in gf_rev.infer_reverse_completed(
                                trader_name=parsed["trader"],
                                visible_task_ids=vis_ids,
                                known_completed_ids=known_done,
                                player_level=int(parsed["player_level"]),
                                trader_level=int(parsed["trader_level"]),
                                trader_rep=parsed.get("trader_rep"),
                                mode=eff_mode,
                            )
                        ]
                    except Exception:
                        rev_preview = []

                self.send_json(200, {
                    "ok": True,
                    "elapsedMs": int(round((time.perf_counter() - t_start) * 1000)),
                    "engine": scanner.ocr.name,
                    "screenType": stype,
                    "version": parsed.get("version"),
                    "mode": parsed.get("mode"),
                    "containerName": c_scan.get("container_name"),
                    "gridSize": grid_size or None,
                    "totals": {
                        "slots": len(raw_slots),
                        "recognized": len(raw_slots) - len(unknown_slots),
                        "unknown": len(unknown_slots),
                    },
                    "items": items_out,
                    "unknownSlots": unknown_slots,
                    "tasks": {
                        "trader": parsed.get("trader"),
                        "traderLevel": parsed.get("trader_level"),
                        "traderRep": parsed.get("trader_rep"),
                        "playerLevel": parsed.get("player_level"),
                        "active": [t["title"] for t in (parsed.get("active_tasks") or [])],
                        "completed": [t["title"] for t in (parsed.get("completed_tasks") or [])],
                        "available": [t["title"] for t in (parsed.get("available_tasks") or [])],
                        "inferredCompleted": [t["title"] for t in (parsed.get("inferred_completed_tasks") or [])],
                        "inferredReverseCompleted": rev_preview,
                        "objectiveProgress": parsed.get("objective_progress") or {},
                        "showCompletedChecked": parsed.get("show_completed_checked"),
                        "showLockedChecked": parsed.get("show_locked_checked"),
                        "leftListComplete": bool(parsed.get("left_list_complete")),
                    },
                    "hideoutLevels": parsed.get("hideout_levels") or {},
                })
            except Exception as e:
                self.send_json(500, {"ok": False, "error": str(e)})
            return

        self.send_json(404, {"ok": False, "error": "Not found"})


class ReusableThreadingHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True
    request_queue_size = 256


def run_server():
    server_address = (BIND, PORT)
    httpd = ReusableThreadingHTTPServer(server_address, TarkovHandler)
    host_display = BIND or "localhost"
    print("\n========================================================")
    print("[*] 逃离塔科夫 离线战术助手服务器已启动")
    print(f"[*] 访问地址: http://{host_display}:{PORT}")
    print(f"[*] OCR 识图: {'已关闭 (轻量模式)' if DISABLE_OCR else '已启用 (本地 RapidOCR)'}")
    print(f"[*] 同步认证: {'已启用 Token' if SYNC_TOKEN else '未启用 (仅建议内网使用)'}")
    print("========================================================\n")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n[*] 服务器已关闭")


if __name__ == "__main__":
    run_server()
