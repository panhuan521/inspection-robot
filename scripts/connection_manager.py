from __future__ import annotations

import argparse
import html
import json
import secrets
import sys
import threading
import time
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from connection_core import (
    ASKPASS_SOURCE,
    LEGACY_CONFIG,
    PROFILE_FILE,
    ROOT,
    default_profile,
    find_profile,
    load_store,
    normalize_profile,
    open_backend,
    open_monitor,
    open_ssh_terminal,
    public_store,
    run_diagnose,
    run_repair,
    run_start_server,
    save_store,
    start_patrol,
    test_connection,
    write_legacy_config,
)

APP_ID = "inspection-robot-connection-manager"
DEFAULT_PORT = 8790
UI_FILE = ROOT / "scripts" / "connection_ui.html"
ALLOWED_VIEWS = {"mapCard", "camCard", "therCard"}
IMMEDIATE_ACTIONS = {
    "open_monitor",
    "open_map",
    "open_camera",
    "open_thermal",
    "open_backend",
    "open_ssh",
    "start_patrol",
}
LONG_ACTIONS = {"diagnose", "repair", "force_repair", "start_server"}


def _now() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


class Job:
    def __init__(self, job_id: str, action: str, profile_name: str):
        self.id = job_id
        self.action = action
        self.profile_name = profile_name
        self.status = "running"
        self.logs: list[str] = []
        self.result: dict | None = None
        self.started_at = _now()
        self.finished_at = ""
        self.lock = threading.Lock()

    def log(self, line: str) -> None:
        text = str(line).rstrip("\r\n")
        if not text:
            return
        with self.lock:
            self.logs.append(text)

    def finish(self, result: dict) -> None:
        with self.lock:
            self.result = result
            self.status = "success" if result.get("ok") else "error"
            self.finished_at = _now()

    def snapshot(self) -> dict:
        with self.lock:
            return {
                "id": self.id,
                "action": self.action,
                "profile_name": self.profile_name,
                "status": self.status,
                "logs": list(self.logs),
                "result": self.result,
                "started_at": self.started_at,
                "finished_at": self.finished_at,
            }


class JobManager:
    def __init__(self):
        self.lock = threading.Lock()
        self.active: Job | None = None
        self.jobs: dict[str, Job] = {}

    def start(self, action: str, profile: dict) -> Job:
        with self.lock:
            if self.active is not None and self.active.status == "running":
                raise RuntimeError("已有远程任务正在运行，请等待完成。")
            job = Job(secrets.token_hex(8), action, profile["name"])
            self.jobs[job.id] = job
            self.active = job
        thread = threading.Thread(target=self._worker, args=(job, profile), daemon=True)
        thread.start()
        return job

    def get(self, job_id: str) -> Job | None:
        with self.lock:
            return self.jobs.get(job_id)

    def _worker(self, job: Job, profile: dict) -> None:
        try:
            if job.action == "diagnose":
                result = run_diagnose(profile, on_line=job.log, hide_window=True, allow_prompt=False)
            elif job.action in ("repair", "force_repair"):
                result = run_repair(
                    profile,
                    force=job.action == "force_repair",
                    on_line=job.log,
                    hide_window=True,
                    allow_prompt=False,
                    open_after=True,
                )
            else:
                result = run_start_server(profile, on_line=job.log, hide_window=True)
        except Exception as exc:
            result = {"ok": False, "message": f"任务执行异常：{exc}"}
        if result.get("message"):
            job.log(("[完成] " if result.get("ok") else "[错误] ") + result["message"])
        job.finish(result)


class LocalHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False


class Handler(BaseHTTPRequestHandler):
    server: LocalHTTPServer

    def log_message(self, format, *args):
        return

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8")

    def _send_html(self) -> None:
        if not UI_FILE.is_file():
            self._send_json(500, {"ok": False, "message": "缺少配置页面文件 connection_ui.html"})
            return
        text = UI_FILE.read_text(encoding="utf-8")
        text = text.replace("__LOCAL_TOKEN__", html.escape(self.server.local_token, quote=True))
        self._send(200, text.encode("utf-8"), "text/html; charset=utf-8")

    def _authorized(self) -> bool:
        token = self.headers.get("X-Local-Token", "")
        return bool(token) and secrets.compare_digest(token, self.server.local_token)

    def _read_json(self) -> dict:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            raise ValueError("请求内容长度无效")
        if length <= 0:
            return {}
        if length > 1024 * 1024:
            raise ValueError("请求内容过大")
        raw = self.rfile.read(length)
        try:
            payload = json.loads(raw.decode("utf-8"))
        except Exception:
            raise ValueError("请求内容不是有效的 JSON")
        if not isinstance(payload, dict):
            raise ValueError("请求内容格式不正确")
        return payload

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        if path in ("/", "/index.html"):
            self._send_html()
            return
        if path == "/api/ping":
            self._send_json(200, {"ok": True, "app": APP_ID, "version": 1})
            return
        if not self._authorized():
            self._send_json(403, {"ok": False, "message": "本机令牌无效，请刷新配置页面。"})
            return
        try:
            if path == "/api/bootstrap":
                with self.server.store_lock:
                    store = load_store()
                self._send_json(200, {
                    "ok": True,
                    "store": public_store(store),
                    "askpass_source": ASKPASS_SOURCE.is_file(),
                    "legacy_config": LEGACY_CONFIG.is_file(),
                    "profile_file": str(PROFILE_FILE),
                })
                return
            if path == "/api/job":
                query = parse_qs(parsed.query)
                job_id = (query.get("id") or [""])[0]
                job = self.server.job_manager.get(job_id)
                if job is None:
                    self._send_json(404, {"ok": False, "message": "任务不存在或已过期。"})
                    return
                self._send_json(200, {"ok": True, "job": job.snapshot()})
                return
            self._send_json(404, {"ok": False, "message": "接口不存在。"})
        except ValueError as exc:
            self._send_json(400, {"ok": False, "message": str(exc)})
        except Exception as exc:
            self._send_json(500, {"ok": False, "message": f"服务内部错误：{exc}"})

    def do_POST(self):
        path = urlparse(self.path).path
        if not self._authorized():
            self._send_json(403, {"ok": False, "message": "本机令牌无效，请刷新配置页面。"})
            return
        try:
            payload = self._read_json()
            if path == "/api/profile/save":
                self._save_profile(payload)
                return
            if path == "/api/profile/activate":
                self._activate_profile(payload)
                return
            if path == "/api/profile/delete":
                self._delete_profile(payload)
                return
            if path == "/api/test":
                self._test_profile(payload)
                return
            if path == "/api/action":
                self._action(payload)
                return
            if path == "/api/shutdown":
                self._send_json(200, {"ok": True, "message": "配置服务已关闭。"})
                threading.Thread(target=self.server.shutdown, daemon=True).start()
                return
            self._send_json(404, {"ok": False, "message": "接口不存在。"})
        except ValueError as exc:
            self._send_json(400, {"ok": False, "message": str(exc)})
        except RuntimeError as exc:
            self._send_json(409, {"ok": False, "message": str(exc)})
        except Exception as exc:
            self._send_json(500, {"ok": False, "message": f"服务内部错误：{exc}"})

    def _save_profile(self, payload: dict) -> None:
        original_name = str(payload.get("original_name") or "").strip()
        incoming = {key: payload.get(key) for key in default_profile().keys() if key != "ssh_password"}
        with self.server.store_lock:
            store = load_store()
            profile_list = store["profiles"]
            index = None
            existing = None
            if original_name:
                for idx, item in enumerate(profile_list):
                    if item["name"] == original_name:
                        index = idx
                        existing = item
                        break
            merged = normalize_profile(incoming, base=existing or default_profile(), strict=True)
            if payload.get("clear_password"):
                merged["ssh_password"] = ""
            else:
                supplied = payload.get("ssh_password")
                if supplied not in (None, ""):
                    merged["ssh_password"] = normalize_profile(
                        {"ssh_password": supplied},
                        base=merged,
                        strict=True,
                    )["ssh_password"]
            for idx, item in enumerate(profile_list):
                if item["name"] == merged["name"] and idx != index:
                    raise ValueError("已存在同名配置方案，请换个名称。")
            if index is None:
                profile_list.append(merged)
            else:
                profile_list[index] = merged
            if payload.get("make_active", True) or store["active"] == original_name:
                store["active"] = merged["name"]
            active = find_profile(store, store["active"])
            save_store(store)
            write_legacy_config(active)
            public = public_store(store)
        self._send_json(200, {"ok": True, "message": "配置已保存到本机。", "store": public})

    def _activate_profile(self, payload: dict) -> None:
        name = str(payload.get("name") or "").strip()
        with self.server.store_lock:
            store = load_store()
            profile = find_profile(store, name)
            store["active"] = profile["name"]
            save_store(store)
            write_legacy_config(profile)
            public = public_store(store)
        self._send_json(200, {"ok": True, "message": f"已切换到配置：{profile['name']}", "store": public})

    def _delete_profile(self, payload: dict) -> None:
        name = str(payload.get("name") or "").strip()
        with self.server.store_lock:
            store = load_store()
            if len(store["profiles"]) <= 1:
                raise ValueError("至少需要保留一个配置方案。")
            before = len(store["profiles"])
            store["profiles"] = [item for item in store["profiles"] if item["name"] != name]
            if len(store["profiles"]) == before:
                raise ValueError("未找到要删除的配置方案。")
            if store["active"] == name:
                store["active"] = store["profiles"][0]["name"]
            active = find_profile(store, store["active"])
            save_store(store)
            write_legacy_config(active)
            public = public_store(store)
        self._send_json(200, {"ok": True, "message": "配置方案已删除。", "store": public})

    def _test_profile(self, payload: dict) -> None:
        name = str(payload.get("name") or "").strip()
        with self.server.store_lock:
            store = load_store()
            profile = find_profile(store, name)
        if not profile.get("host"):
            raise ValueError("请先保存服务器地址，再测试连接。")
        result = test_connection(profile)
        self._send_json(200, {
            "ok": True,
            "connected": result["ok"],
            "result": result,
            "message": "连接检测完成。" if result["ok"] else "未检测到可用连接，请检查配置。",
        })

    def _action(self, payload: dict) -> None:
        action = str(payload.get("action") or "").strip()
        if action not in IMMEDIATE_ACTIONS and action not in LONG_ACTIONS:
            raise ValueError("不支持的快捷操作。")
        name = str(payload.get("name") or "").strip()
        with self.server.store_lock:
            store = load_store()
            profile = find_profile(store, name)
        if not profile.get("host"):
            raise ValueError("请先配置并保存服务器地址。")
        if action in LONG_ACTIONS:
            job = self.server.job_manager.start(action, profile)
            self._send_json(200, {"ok": True, "job_id": job.id, "message": "任务已开始。"})
            return
        view = payload.get("view")
        if view is not None and view not in ALLOWED_VIEWS:
            raise ValueError("不支持的全屏视图。")
        if action == "open_monitor":
            result = open_monitor(profile)
        elif action == "open_map":
            result = open_monitor(profile, "mapCard")
        elif action == "open_camera":
            result = open_monitor(profile, "camCard")
        elif action == "open_thermal":
            result = open_monitor(profile, "therCard")
        elif action == "open_backend":
            result = open_backend(profile)
        elif action == "open_ssh":
            result = open_ssh_terminal(profile)
        else:
            result = start_patrol(profile)
        self._send_json(200, {"ok": True, "result": result, "message": result.get("message", "")})


def _ping_existing(port: int) -> bool:
    url = f"http://127.0.0.1:{port}/api/ping"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(url, timeout=1.5) as response:
            data = json.loads(response.read().decode("utf-8", "replace"))
            return data.get("app") == APP_ID
    except Exception:
        return False


def _create_server(requested_port: int) -> LocalHTTPServer:
    if requested_port:
        try:
            return LocalHTTPServer(("127.0.0.1", requested_port), Handler)
        except OSError:
            if requested_port == DEFAULT_PORT:
                for candidate in range(DEFAULT_PORT + 1, DEFAULT_PORT + 10):
                    try:
                        return LocalHTTPServer(("127.0.0.1", candidate), Handler)
                    except OSError:
                        continue
            return LocalHTTPServer(("127.0.0.1", 0), Handler)
    return LocalHTTPServer(("127.0.0.1", 0), Handler)


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="巡检机器人本机服务器连接配置中心")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="本地页面端口，默认 8790")
    parser.add_argument("--open", action="store_true", help="启动后自动打开浏览器")
    args = parser.parse_args()

    if args.port and _ping_existing(args.port):
        url = f"http://127.0.0.1:{args.port}/"
        print(f"配置中心已在运行：{url}")
        if args.open:
            webbrowser.open(url)
        return 0

    try:
        server = _create_server(args.port)
    except Exception as exc:
        print(f"[错误] 启动配置中心失败：{exc}")
        return 1
    server.local_token = secrets.token_urlsafe(24)
    server.store_lock = threading.Lock()
    server.job_manager = JobManager()
    port = server.server_address[1]
    url = f"http://127.0.0.1:{port}/"
    print("巡检机器人 - 服务器连接配置中心")
    print(f"页面地址：{url}")
    print(f"本机配置：{PROFILE_FILE}")
    print("关闭此窗口或按 Ctrl+C 可停止配置中心。")
    if args.open:
        threading.Timer(0.3, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        print("\n配置中心已停止。")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
