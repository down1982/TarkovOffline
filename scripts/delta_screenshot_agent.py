"""
TarkovOffline - Lightweight DELTA Screenshot Watcher Agent (Pure Python Stdlib)
- Watches fixed Steam screenshot folder + user-configured DELTA Desktop folders
- Sends new (or manually requested) screenshots over Tailscale to Mac Studio OCR
- Zero external dependencies, ~10 MB RAM, zero game memory access (100% safe)

Run:
  python.exe -B scripts/delta_screenshot_agent.py
  pythonw.exe -B scripts/delta_screenshot_agent.py   # Silent background mode
"""

import base64
import json
import os
import socket
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

SERVER_URL = os.environ.get("TARKOV_SERVER_URL", "https://mac-studio.tail88d1d7.ts.net/tarkov").rstrip("/")
SYNC_TOKEN = os.environ.get("TARKOV_SYNC_TOKEN", "").strip()
POLL_INTERVAL = float(os.environ.get("TARKOV_POLL_INTERVAL", "3.0"))
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}

APPDATA_DIR = Path(os.environ.get("APPDATA", str(Path.home()))) / "TarkovScreenshotAgent"
STATE_FILE = APPDATA_DIR / "processed_files.json"
LOG_FILE = APPDATA_DIR / "agent.log"


def log(msg: str):
    ts = time.strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {msg}"
    try:
        APPDATA_DIR.mkdir(parents=True, exist_ok=True)
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass
    if sys.stdout:
        try:
            print(line, flush=True)
        except Exception:
            pass


def load_processed() -> dict:
    try:
        if STATE_FILE.is_file():
            data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
    except Exception:
        pass
    return {}


def save_processed(state: dict):
    try:
        APPDATA_DIR.mkdir(parents=True, exist_ok=True)
        tmp = STATE_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, STATE_FILE)
    except Exception as e:
        log(f"save_processed failed: {e}")


def post_json(path: str, payload: dict, timeout: int = 30) -> dict:
    headers = {"Content-Type": "application/json; charset=utf-8"}
    if SYNC_TOKEN:
        headers["X-Sync-Token"] = SYNC_TOKEN
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(f"{SERVER_URL}{path}", data=data, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def list_images(dir_path: str):
    p = Path(dir_path)
    if not p.is_dir():
        return False, []
    files = []
    try:
        for entry in sorted(p.iterdir(), key=lambda x: x.name):
            if entry.is_file() and entry.suffix.lower() in IMAGE_EXTS:
                files.append(entry)
    except Exception:
        return False, []
    return True, files


def file_signature(p: Path) -> str:
    st = p.stat()
    return f"{int(st.st_mtime)}:{st.st_size}"


def collect_dir_stats(directories: list) -> dict:
    stats = {}
    for d in directories:
        p = str(d.get("path", "")).strip()
        if not p:
            continue
        exists, imgs = list_images(p)
        stats[p] = {"exists": exists, "count": len(imgs)}
    return stats


def read_compressed_image_bytes(img_path: Path) -> bytes:
    """Compress large uncompressed PNGs (e.g. PixPin 2K/4K screenshots) to crisp JPEG if Pillow is available."""
    raw = img_path.read_bytes()
    if not raw or len(raw) <= 1_500_000:
        return raw
    try:
        from io import BytesIO
        from PIL import Image

        with Image.open(BytesIO(raw)) as im:
            im = im.convert("RGB")
            max_side = 2560
            if max(im.size) > max_side:
                im.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
            buf = BytesIO()
            im.save(buf, format="JPEG", quality=88, optimize=True)
            compressed = buf.getvalue()
            if len(compressed) < len(raw):
                return compressed
    except Exception:
        pass
    return raw


def scan_files(directories: list, processed: dict, scope: str, fallback_mode: str, host: str):
    queue = []
    for d in directories:
        if not d.get("enabled", True):
            continue
        p = str(d.get("path", "")).strip()
        label = str(d.get("label") or Path(p).name or "截图目录")
        exists, imgs = list_images(p)
        if not exists:
            continue
        for img in imgs:
            key = str(img.resolve()).lower()
            try:
                sig = file_signature(img)
            except OSError:
                continue
            if scope == "new" and processed.get(key) == sig:
                continue
            queue.append((img, key, sig, label))

    if not queue:
        return 0

    total = len(queue)
    done = 0
    dir_stats = collect_dir_stats(directories)

    for idx, (img_path, key, sig, label) in enumerate(queue, 1):
        try:
            # Wait briefly if file is still being written by Steam/PixPin screenshot tool
            time.sleep(0.25)
            raw = read_compressed_image_bytes(img_path)
            if not raw:
                continue

            post_json("/api/watcher/heartbeat", {
                "host": host,
                "status": "scanning",
                "dirStats": dir_stats,
                "progress": {"current": idx, "total": total, "file": img_path.name},
            }, timeout=8)

            b64 = base64.b64encode(raw).decode("ascii")
            res = post_json("/api/watcher/ingest", {
                "filename": img_path.name,
                "dirLabel": label,
                "fallbackMode": fallback_mode,
                "image": b64,
            }, timeout=60)

            if res.get("ok"):
                processed[key] = sig
                save_processed(processed)
                done += 1
                s = res.get("summary") or {}
                log(f"Ingested {img_path.name} ({label}) -> type={s.get('screenType')} mode={s.get('mode')} active={s.get('activeCount')} done={s.get('completedCount')} updated={s.get('saveUpdated')}")
        except Exception as e:
            log(f"Ingest error for {img_path.name}: {e}")

    return done


def main():
    host = socket.gethostname()
    processed = load_processed()
    initialized_dirs = set()
    directories = []
    auto_watch = True

    log(f"DELTA Screenshot Agent started on {host} -> {SERVER_URL}")

    while True:
        try:
            dir_stats = collect_dir_stats(directories)
            hb = post_json("/api/watcher/heartbeat", {
                "host": host,
                "status": "idle",
                "dirStats": dir_stats,
                "progress": None,
            }, timeout=8)

            cfg = hb.get("config") or {}
            directories = cfg.get("directories") or []
            auto_watch = bool(cfg.get("autoWatch", True))
            pending = hb.get("pendingScan")

            # On first sight of existing directories (if no prior processed state), baseline existing files
            # so startup doesn't re-upload old screenshots automatically (manual scan button scans all anytime).
            if not processed:
                for d in directories:
                    p = str(d.get("path", "")).strip()
                    exists, imgs = list_images(p)
                    if exists:
                        for img in imgs:
                            try:
                                processed[str(img.resolve()).lower()] = file_signature(img)
                            except OSError:
                                pass
                if processed:
                    save_processed(processed)
                    log(f"Baselined {len(processed)} existing screenshots (auto-watch will pick up new files).")

            # Refresh stats immediately if directory list changed
            new_paths = {str(d.get("path", "")).strip().lower() for d in directories}
            if new_paths != initialized_dirs:
                initialized_dirs = new_paths
                post_json("/api/watcher/heartbeat", {
                    "host": host,
                    "status": "idle",
                    "dirStats": collect_dir_stats(directories),
                    "progress": None,
                }, timeout=8)

            # 1. Handle on-demand scan requested from the Web UI
            if pending and isinstance(pending, dict):
                scan_id = pending.get("id")
                scope = pending.get("scope", "all")
                fallback_mode = pending.get("fallbackMode", "pve")
                log(f"Executing requested scan id={scan_id} scope={scope} mode={fallback_mode}")
                post_json("/api/watcher/heartbeat", {
                    "host": host,
                    "status": "scanning",
                    "dirStats": collect_dir_stats(directories),
                    "ackScanId": scan_id,
                    "progress": {"current": 0, "total": 0, "file": "准备扫描..."},
                }, timeout=8)
                scan_files(directories, processed, scope=scope, fallback_mode=fallback_mode, host=host)
                post_json("/api/watcher/heartbeat", {
                    "host": host,
                    "status": "idle",
                    "dirStats": collect_dir_stats(directories),
                    "progress": None,
                }, timeout=8)
            # 2. Auto-watch for newly created screenshots in enabled directories
            elif auto_watch and directories:
                count = scan_files(directories, processed, scope="new", fallback_mode="pve", host=host)
                if count > 0:
                    post_json("/api/watcher/heartbeat", {
                        "host": host,
                        "status": "idle",
                        "dirStats": collect_dir_stats(directories),
                        "progress": None,
                    }, timeout=8)

        except urllib.error.URLError as e:
            log(f"Server unreachable: {e}")
        except Exception as e:
            log(f"Loop error: {e}")

        time.sleep(POLL_INTERVAL)


if __name__ == "__main__":
    main()
