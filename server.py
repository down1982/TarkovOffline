import hmac
import json
import os
import sys
import tempfile
import threading
import base64
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO

PORT = int(os.environ.get("TARKOV_PORT", "8080"))
BIND = os.environ.get("TARKOV_BIND", "")
DISABLE_OCR = os.environ.get("TARKOV_DISABLE_OCR", "0") == "1"
SYNC_TOKEN = os.environ.get("TARKOV_SYNC_TOKEN", "").strip()

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PUBLIC_DIR = os.path.join(BASE_DIR, "public")
SYNC_FILE = os.environ.get("TARKOV_SYNC_FILE", os.path.join(BASE_DIR, "data", "progress_save.json"))
MAX_SYNC_BYTES = 2 * 1024 * 1024  # 2 MB safety cap

# Lazy-loaded Scanner Engine (only imported when OCR is enabled)
scanner_engine = None
sync_lock = threading.Lock()


def get_scanner():
    global scanner_engine
    if DISABLE_OCR:
        raise RuntimeError("当前服务器已关闭 OCR 识图功能（请在本机运行使用）")
    if scanner_engine is None:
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


def get_sync_meta():
    if not os.path.exists(SYNC_FILE):
        return {"hasSave": False, "updatedAt": None, "bytes": 0}
    stat = os.stat(SYNC_FILE)
    updated_at = datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat()
    return {"hasSave": True, "updatedAt": updated_at, "bytes": stat.st_size}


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


class TarkovHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=PUBLIC_DIR, **kwargs)

    def send_json(self, status_code: int, payload: dict):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def end_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Sync-Token, Authorization")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        if not self.path.startswith("/api/"):
            self.send_header("Cache-Control", "no-cache")
        else:
            self.send_header("Cache-Control", "no-store")
        if self.path.endswith("sw.js"):
            self.send_header("Service-Worker-Allowed", "/")
            self.send_header("Content-Type", "application/javascript; charset=utf-8")
        super().end_headers()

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
        clean_path = self.path.split("?", 1)[0]

        if clean_path == "/api/health":
            meta = get_sync_meta()
            self.send_json(200, {
                "ok": True,
                "ocr": not DISABLE_OCR,
                "authRequired": bool(SYNC_TOKEN),
                "hasSave": meta["hasSave"],
                "updatedAt": meta["updatedAt"],
                "bytes": meta["bytes"],
            })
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
                    with open(SYNC_FILE, "r", encoding="utf-8") as f:
                        save_data = json.load(f)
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
                content_length = int(self.headers.get("Content-Length", 0))
                if content_length <= 0 or content_length > MAX_SYNC_BYTES:
                    self.send_json(400, {"ok": False, "error": f"存档体积超出限制 (最大 {MAX_SYNC_BYTES // 1024} KB)"})
                    return
                post_data = self.rfile.read(content_length)
                parsed = json.loads(post_data.decode("utf-8"))
                if not isinstance(parsed, dict):
                    self.send_json(400, {"ok": False, "error": "存档内容必须是有效 JSON 对象"})
                    return
                formatted = json.dumps(parsed, ensure_ascii=False, indent=2).encode("utf-8")
                meta = save_sync_payload(formatted)
                self.send_json(200, {"ok": True, "meta": meta})
            except Exception as e:
                self.send_json(400, {"ok": False, "error": str(e)})
            return

        # AI Scanner OCR & Content Matcher Endpoint
        if clean_path == "/api/scanner/recognize":
            if DISABLE_OCR:
                self.send_json(503, {"code": 1, "error": "当前服务器未启用 OCR 识图功能"})
                return
            try:
                from PIL import Image

                content_length = int(self.headers.get("Content-Length", 0))
                post_data = self.rfile.read(content_length)
                payload = json.loads(post_data.decode("utf-8"))
                base64_image = payload.get("image", "")

                if "," in base64_image:
                    base64_image = base64_image.split(",")[1]

                image_bytes = base64.b64decode(base64_image)
                img = Image.open(BytesIO(image_bytes))

                scanner = get_scanner()
                lines = scanner.recognize_image(img)
                matched = scanner.match_content(lines)

                self.send_json(200, {"code": 0, "data": matched})
                return
            except Exception as e:
                self.send_json(500, {"code": 1, "error": str(e)})
                return

        self.send_json(404, {"ok": False, "error": "Not found"})


class ReusableThreadingHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    request_queue_size = 64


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
