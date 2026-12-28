"""Run the single-page comparison on loopback, without storing prompts or keys."""
import argparse
import json
import os
import secrets
import subprocess
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import modeio
from cys2.runtime import Engine
from cys2.weights import DEFAULT, UserError

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web"
FILES = {"/": ("index.html", "text/html; charset=utf-8"),
         "/app.js": ("app.js", "text/javascript; charset=utf-8"),
         "/style.css": ("style.css", "text/css; charset=utf-8"),
         "/mark.svg": ("mark.svg", "image/svg+xml")}
TOKEN = secrets.token_urlsafe(32)


def pick_file():
    try:
        result = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", str(ROOT / "picker.py")],
                                capture_output=True, timeout=300, check=True)
    except (OSError, subprocess.SubprocessError):
        raise UserError("无法打开系统文件选择器，请直接粘贴权重的本机路径。") from None
    return {"path": result.stdout.decode("utf-8").strip()}


class State:
    def __init__(self):
        self.lock = threading.RLock()
        self.key = ""
        self.engine = None
        self.loading = False
        self.progress = ""
        self.problem = ""
        self.busy = set()

    def status(self):
        with self.lock:
            return {"hasKey": bool(self.key), "ready": bool(self.engine),
                    "device": self.engine.label if self.engine else "",
                    "path": self.engine.path if self.engine else (str(DEFAULT) if DEFAULT.is_file() else ""),
                    "loading": self.loading, "progress": self.progress, "problem": self.problem}

    def _progress(self, message):
        with self.lock:
            self.progress = message

    def _load(self, path):
        issue = ""
        engine = None
        try:
            engine = Engine(path, self._progress)
        except UserError as exc:
            issue = str(exc)
        except (ImportError, ModuleNotFoundError):
            issue = "本地推理依赖不完整，请用启动脚本安装依赖。"
        except (MemoryError, RuntimeError) as exc:
            issue = ("加载时内存或显存不足，请关闭占用内存的程序后重试。"
                     if isinstance(exc, MemoryError) or "memory" in str(exc).lower()
                     else "模型初始化失败，请确认使用了项目指定的依赖版本。")
        except OSError:
            issue = "无法读写模型文件，请检查路径、可用空间和权限。"
        except Exception:
            issue = "无法初始化 cys2，请检查依赖和模型配置。"
        with self.lock:
            self.engine, self.problem, self.progress, self.loading = engine, issue, "", False

    def configure(self, data):
        if data.get("site", "cn") != "cn":
            raise UserError("此版本仅支持 ModeIO 中国大陆站，请刷新页面后使用大陆站密钥。")
        key = data.get("key")
        path = data.get("path", "")
        if not isinstance(path, str):
            raise UserError("请检查模型路径。")
        if key is not None and (not isinstance(key, str) or len(key) > 512
                                or any(not 33 <= ord(c) <= 126 for c in key)):
            raise UserError("API Key 中含有空格或无效字符。")
        with self.lock:
            if self.busy:
                raise UserError("请在评估结束后修改设置。")
            if key is not None:
                self.key = key
            if path and not self.engine and not self.loading:
                self.loading, self.progress, self.problem = True, "正在检查模型文件", ""
                threading.Thread(target=self._load, args=(path,), daemon=True).start()
            return self.status()

    def evaluate(self, side, query):
        if not isinstance(query, str) or not query.strip() or len(query) > 8000:
            raise UserError("请输入 1 到 8,000 个字符。")
        with self.lock:
            if side in self.busy:
                raise UserError("已有评估正在进行。")
            key, engine = self.key, self.engine
            self.busy.add(side)
        try:
            start = time.monotonic()
            if side == "modeio":
                answer = modeio.assess(query, key)
            else:
                if not engine:
                    raise UserError("请先在设置中加载 cys2 权重。")
                answer = engine.assess(query)
            return {**answer, "seconds": round(time.monotonic() - start, 2)}
        finally:
            with self.lock:
                self.busy.discard(side)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # No request logs, keys, prompts or model outputs.

    def send_body(self, code, payload, mime="application/json; charset=utf-8"):
        if not isinstance(payload, bytes):
            payload = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; base-uri 'none'; "
                         "object-src 'none'; frame-ancestors 'none'; form-action 'none'")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def _allowed(self):
        return (self.headers.get("Host") == self.server.address
                and self.headers.get("Sec-Fetch-Site", "none") in ("none", "same-origin"))

    def do_GET(self):
        if not self._allowed():
            return self.send_body(403, {})
        if self.path == "/api/status" and self.headers.get("X-Session") == TOKEN:
            return self.send_body(200, self.server.state.status())
        if self.path not in FILES:
            return self.send_body(404, {})
        name, mime = FILES[self.path]
        data = (WEB / name).read_bytes()
        if self.path == "/":
            data = data.replace(b"{{SESSION}}", TOKEN.encode())
        self.send_body(200, data, mime)

    def do_POST(self):
        if not (self._allowed() and self.headers.get("Origin") == "http://" + self.server.address
                and self.headers.get("X-Session") == TOKEN
                and self.headers.get_content_type() == "application/json"):
            return self.send_body(403, {"error": "页面已过期，请刷新。"})
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 131072:
                raise UserError("请求大小超出限制。")
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise UserError("请求格式有误。")
            if self.path == "/api/settings":
                result = self.server.state.configure(data)
            elif self.path == "/api/pick":
                result = pick_file()
            elif self.path in ("/api/modeio", "/api/cys2"):
                result = self.server.state.evaluate(self.path[5:], data.get("query"))
            else:
                return self.send_body(404, {})
        except UserError as exc:
            return self.send_body(400, {"error": str(exc)})
        except Exception:
            return self.send_body(500, {"error": "这次评估没有完成，请检查运行环境。"})
        self.send_body(200, result)


def serve(port, open_page):
    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        server.state = State()
        server.address = f"127.0.0.1:{server.server_port}"
        url = f"http://{server.address}"
        print("指令安全评估  " + url, flush=True)
        print("按 Ctrl+C 结束本地服务并清除内存中的密钥。", flush=True)
        if open_page:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    if os.environ.get("CYS2_DEVICE") == "auto":
        # Fail before opening the page if the CUDA build cannot import its native libraries.
        import torch
    serve(args.port, not args.no_browser)
