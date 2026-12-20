from __future__ import annotations

import ipaddress
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parent.parent
PRIVATE_DIR = ROOT / "local_private"
PROFILE_FILE = PRIVATE_DIR / "server_profiles.json"
LEGACY_CONFIG = ROOT / "本地私有配置.bat"
ASKPASS_SOURCE = ROOT / "scripts" / "ssh_askpass_helper.cs"
ASKPASS_DIR_ENV = "INSPECTION_ROBOT_ASKPASS_DIR"

DEFAULT_REMOTE_DIR = "~/patrol_robot"
DEFAULT_SSH_PORT = 22
DEFAULT_CONSOLE_PORT = 8080
DEFAULT_BACKEND_PORT = 8000

PROFILE_KEYS = (
    "name",
    "host",
    "backup_host",
    "ssh_port",
    "ssh_user",
    "ssh_password",
    "remote_dir",
    "console_port",
    "backend_port",
    "console_url",
    "backend_url",
    "vmrun",
    "vmx",
    "vmx_name",
)

USER_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
REMOTE_RE = re.compile(r"^(?:~/|/)[A-Za-z0-9._/-]{0,198}$")
PATH_RE = re.compile(r"^[^\r\n\"]{0,500}$")


def default_profile() -> dict:
    return {
        "name": "默认服务器",
        "host": "",
        "backup_host": "",
        "ssh_port": DEFAULT_SSH_PORT,
        "ssh_user": "ubuntu",
        "ssh_password": "",
        "remote_dir": DEFAULT_REMOTE_DIR,
        "console_port": DEFAULT_CONSOLE_PORT,
        "backend_port": DEFAULT_BACKEND_PORT,
        "console_url": "",
        "backend_url": "",
        "vmrun": "",
        "vmx": "",
        "vmx_name": "",
    }


def _clean_text(value, default: str = "", limit: int = 500) -> str:
    if value is None:
        return default
    text = str(value).strip()
    if not text:
        return default
    return text[:limit]


def _clean_password(value) -> str:
    if value is None:
        return ""
    text = str(value)
    if "\r" in text or "\n" in text:
        raise ValueError("密码不能包含换行符")
    if len(text) > 300:
        raise ValueError("密码长度不能超过 300 个字符")
    return text


def _valid_host(host: str) -> bool:
    if not host or len(host) > 253 or host.startswith("-") or any(ch.isspace() for ch in host):
        return False
    if ":" in host:
        try:
            ipaddress.IPv6Address(host)
            return True
        except ValueError:
            return False
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", host):
        return False
    return True


def _parse_port(value, default: int, label: str, strict: bool) -> int:
    if value in (None, ""):
        return default
    try:
        port = int(value)
    except (TypeError, ValueError):
        if strict:
            raise ValueError(f"{label}必须是数字")
        return default
    if not 1 <= port <= 65535:
        if strict:
            raise ValueError(f"{label}必须在 1-65535 之间")
        return default
    return port


def _valid_url(value: str) -> str:
    if not value:
        return ""
    parsed = urllib.parse.urlparse(value)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("入口地址需以 http:// 或 https:// 开头")
    return value.rstrip("/")


def normalize_remote_dir(value) -> str:
    text = _clean_text(value, DEFAULT_REMOTE_DIR, 200)
    if text.startswith("$HOME/"):
        text = "~/" + text[len("$HOME/"):]
    if text != "/":
        text = text.rstrip("/")
    if not text:
        text = DEFAULT_REMOTE_DIR
    if not REMOTE_RE.fullmatch(text) or "/../" in f"{text}/" or "/./" in f"{text}/":
        raise ValueError("远程项目目录需为 ~/patrol_robot 或 /opt/patrol_robot 这类路径")
    return text


def normalize_profile(raw: dict, base: dict | None = None, strict: bool = False) -> dict:
    data = dict(base or default_profile())
    source = raw or {}
    for key in PROFILE_KEYS:
        if key in source:
            data[key] = source[key]

    name = _clean_text(data.get("name"), "默认服务器", 40) or "默认服务器"
    host = _clean_text(data.get("host"), "", 253)
    backup_host = _clean_text(data.get("backup_host"), "", 253)
    if host and not _valid_host(host):
        if strict:
            raise ValueError("主服务器地址格式不正确")
        host = ""
    if backup_host and not _valid_host(backup_host):
        if strict:
            raise ValueError("备用服务器地址格式不正确")
        backup_host = ""
    if strict and not host:
        raise ValueError("请填写主服务器地址")

    ssh_user = _clean_text(data.get("ssh_user"), "ubuntu", 64)
    if not USER_RE.fullmatch(ssh_user) or ssh_user.startswith("-"):
        if strict:
            raise ValueError("SSH 用户名只允许字母、数字、点、下划线和短横线")
        ssh_user = "ubuntu"

    remote_dir = normalize_remote_dir(data.get("remote_dir"))
    ssh_port = _parse_port(data.get("ssh_port"), DEFAULT_SSH_PORT, "SSH 端口", strict)
    console_port = _parse_port(data.get("console_port"), DEFAULT_CONSOLE_PORT, "监控端口", strict)
    backend_port = _parse_port(data.get("backend_port"), DEFAULT_BACKEND_PORT, "后台端口", strict)

    console_url = _clean_text(data.get("console_url"), "", 500)
    backend_url = _clean_text(data.get("backend_url"), "", 500)
    if strict:
        console_url = _valid_url(console_url)
        backend_url = _valid_url(backend_url)
    else:
        try:
            console_url = _valid_url(console_url)
        except ValueError:
            console_url = ""
        try:
            backend_url = _valid_url(backend_url)
        except ValueError:
            backend_url = ""

    vmrun = _clean_text(data.get("vmrun"), "", 500)
    vmx = _clean_text(data.get("vmx"), "", 500)
    vmx_name = _clean_text(data.get("vmx_name"), "", 120)
    if strict:
        for label, value in (("vmrun 路径", vmrun), ("虚拟机文件路径", vmx)):
            if value and not PATH_RE.fullmatch(value):
                raise ValueError(f"{label}不能包含引号或换行")
    if vmx and not vmx_name:
        vmx_name = re.split(r"[\\/]", vmx)[-1]

    password = _clean_password(data.get("ssh_password", ""))
    return {
        "name": name,
        "host": host,
        "backup_host": backup_host,
        "ssh_port": ssh_port,
        "ssh_user": ssh_user,
        "ssh_password": password,
        "remote_dir": remote_dir,
        "console_port": console_port,
        "backend_port": backend_port,
        "console_url": console_url,
        "backend_url": backend_url,
        "vmrun": vmrun,
        "vmx": vmx,
        "vmx_name": vmx_name,
    }


def public_profile(profile: dict) -> dict:
    item = {key: profile.get(key, "") for key in PROFILE_KEYS if key != "ssh_password"}
    item["has_password"] = bool(profile.get("ssh_password"))
    return item


def _read_legacy_bat() -> dict:
    values: dict[str, str] = {}
    if not LEGACY_CONFIG.is_file():
        return values
    text = LEGACY_CONFIG.read_text(encoding="utf-8", errors="replace")
    for line in text.splitlines():
        match = re.match(r'^\s*set\s+"([A-Za-z0-9_]+)=(.*)"\s*$', line, re.I)
        if not match:
            match = re.match(r"^\s*set\s+([A-Za-z0-9_]+)=(.*)$", line, re.I)
        if match:
            values[match.group(1).upper()] = match.group(2).replace("%%", "%")
    return values


def _profile_from_legacy() -> dict | None:
    values = _read_legacy_bat()
    if not values:
        return None
    primary = values.get("IP") or values.get("HOST") or ""
    alternate = values.get("HOST") or ""
    if alternate == primary:
        alternate = ""
    profile = default_profile()
    profile.update({
        "name": "当前服务器",
        "host": primary,
        "backup_host": alternate,
        "ssh_user": values.get("SSH_USER") or "ubuntu",
        "ssh_port": values.get("SSH_PORT") or DEFAULT_SSH_PORT,
        "remote_dir": values.get("REMOTE_DIR") or DEFAULT_REMOTE_DIR,
        "console_port": values.get("CONSOLE_PORT") or DEFAULT_CONSOLE_PORT,
        "backend_port": values.get("BACKEND_PORT") or DEFAULT_BACKEND_PORT,
        "vmrun": values.get("VMRUN") or "",
        "vmx": values.get("VMX") or "",
        "vmx_name": values.get("VMX_NAME") or "",
    })
    return normalize_profile(profile)


def load_store() -> dict:
    warning = ""
    if PROFILE_FILE.is_file():
        try:
            raw = json.loads(PROFILE_FILE.read_text(encoding="utf-8"))
            profiles = [
                normalize_profile(item)
                for item in raw.get("profiles", [])
                if isinstance(item, dict)
            ]
            if profiles:
                names = {item["name"] for item in profiles}
                active = raw.get("active") or profiles[0]["name"]
                if active not in names:
                    active = profiles[0]["name"]
                return {"version": 1, "active": active, "profiles": profiles, "warning": warning}
            warning = "本地配置中没有可用方案，已读取旧版配置。"
        except Exception as exc:
            warning = f"本地配置读取失败，已尝试读取旧版配置：{exc}"

    legacy = _profile_from_legacy()
    if legacy is None:
        legacy = default_profile()
    return {
        "version": 1,
        "active": legacy["name"],
        "profiles": [legacy],
        "warning": warning,
        "from_legacy": not PROFILE_FILE.is_file(),
    }


def public_store(store: dict) -> dict:
    return {
        "version": 1,
        "active": store["active"],
        "profiles": [public_profile(item) for item in store["profiles"]],
        "warning": store.get("warning", ""),
        "from_legacy": bool(store.get("from_legacy", False)),
    }


def save_store(store: dict) -> None:
    PRIVATE_DIR.mkdir(parents=True, exist_ok=True)
    payload = {
        "version": 1,
        "active": store["active"],
        "profiles": store["profiles"],
    }
    temp = PROFILE_FILE.with_suffix(".tmp")
    temp.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    os.replace(temp, PROFILE_FILE)


def _bat_value(value: str) -> str:
    return str(value or "").replace('"', "").replace("%", "%%").replace("\r", "").replace("\n", "")


def write_legacy_config(profile: dict) -> None:
    host = profile.get("host", "")
    backup = profile.get("backup_host") or host
    vmx = profile.get("vmx", "")
    vmx_name = profile.get("vmx_name") or (re.split(r"[\\/]", vmx)[-1] if vmx else "")
    lines = [
        "@echo off",
        "rem 本文件由服务器连接配置页面生成，仅保存在本机，请勿上传",
        f'set "IP={_bat_value(host)}"',
        f'set "HOST={_bat_value(backup)}"',
        f'set "SSH_USER={_bat_value(profile.get("ssh_user", "ubuntu"))}"',
        f'set "SSH_PORT={_bat_value(profile.get("ssh_port", DEFAULT_SSH_PORT))}"',
        f'set "CONSOLE_PORT={_bat_value(profile.get("console_port", DEFAULT_CONSOLE_PORT))}"',
        f'set "BACKEND_PORT={_bat_value(profile.get("backend_port", DEFAULT_BACKEND_PORT))}"',
        f'set "REMOTE_DIR={_bat_value(profile.get("remote_dir", DEFAULT_REMOTE_DIR))}"',
        f'set "VMRUN={_bat_value(profile.get("vmrun", ""))}"',
        f'set "VMX={_bat_value(vmx)}"',
        f'set "VMX_NAME={_bat_value(vmx_name)}"',
        "",
    ]
    LEGACY_CONFIG.write_bytes("\r\n".join(lines).encode("utf-8"))


def find_profile(store: dict, name: str | None = None) -> dict:
    if name:
        for item in store["profiles"]:
            if item["name"] == name:
                return item
        raise ValueError(f"未找到配置方案：{name}")
    active = store.get("active")
    for item in store["profiles"]:
        if item["name"] == active:
            return item
    return store["profiles"][0]


def _decode_output(data: bytes) -> str:
    if not data:
        return ""
    for encoding in ("utf-8-sig", "utf-8", "gbk"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", "replace")


def _format_host(host: str) -> str:
    if ":" in host and not host.startswith("["):
        return f"[{host}]"
    return host


def console_targets(profile: dict) -> list[dict]:
    targets: list[dict] = []
    primary = profile.get("console_url") or ""
    if not primary:
        host = profile.get("host") or ""
        if host:
            primary = f"http://{_format_host(host)}:{profile.get('console_port', DEFAULT_CONSOLE_PORT)}"
    if primary:
        targets.append({"label": "主入口", "url": primary.rstrip("/"), "host": profile.get("host", "")})

    backup_host = profile.get("backup_host") or ""
    if backup_host and backup_host != profile.get("host"):
        backup = f"http://{_format_host(backup_host)}:{profile.get('console_port', DEFAULT_CONSOLE_PORT)}"
        if backup.rstrip("/") != primary.rstrip("/"):
            targets.append({"label": "备用入口", "url": backup.rstrip("/"), "host": backup_host})
    return targets


def backend_targets(profile: dict) -> list[dict]:
    targets: list[dict] = []
    explicit = profile.get("backend_url") or ""
    if explicit:
        targets.append({"label": "后台入口", "url": explicit.rstrip("/"), "host": profile.get("host", "")})
        return targets
    for label, host in (("后台主入口", profile.get("host", "")), ("后台备用入口", profile.get("backup_host", ""))):
        if host and all(item["host"] != host for item in targets):
            targets.append({
                "label": label,
                "url": f"http://{_format_host(host)}:{profile.get('backend_port', DEFAULT_BACKEND_PORT)}",
                "host": host,
            })
    return targets


def _opener():
    return urllib.request.build_opener(urllib.request.ProxyHandler({}))


def http_probe(url: str, method: str = "GET", timeout: float = 4.0, body: bytes | None = None) -> dict:
    request = urllib.request.Request(url, data=body, method=method)
    try:
        with _opener().open(request, timeout=timeout) as response:
            response.read(4096)
            return {"ok": 200 <= response.status < 400, "status": response.status, "error": ""}
    except urllib.error.HTTPError as exc:
        return {"ok": False, "status": exc.code, "error": f"HTTP {exc.code}"}
    except Exception as exc:
        return {"ok": False, "status": 0, "error": str(exc)}


def probe_console(profile: dict) -> list[dict]:
    results = []
    for target in console_targets(profile):
        result = http_probe(f"{target['url']}/api/state", timeout=4.0)
        results.append({
            "label": target["label"],
            "url": target["url"],
            "host": target["host"],
            "ok": result["ok"],
            "error": result["error"],
        })
    return results


def resolve_console(profile: dict) -> tuple[str | None, list[dict]]:
    results = probe_console(profile)
    for item in results:
        if item["ok"]:
            return item["url"], results
    return None, results


def _find_csc() -> Path | None:
    windir = Path(os.environ.get("WINDIR", r"C:\Windows"))
    candidates = [
        windir / "Microsoft.NET" / "Framework64" / "v4.0.30319" / "csc.exe",
        windir / "Microsoft.NET" / "Framework" / "v4.0.30319" / "csc.exe",
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def _user_tag() -> str:
    name = os.environ.get("USERNAME") or os.environ.get("USER") or "local"
    return hashlib.sha256(name.encode("utf-8", "replace")).hexdigest()[:12]


def _askpass_runtime_dir() -> tuple[Path | None, str]:
    candidates: list[Path] = []
    override = os.environ.get(ASKPASS_DIR_ENV)
    if override:
        candidates.append(Path(override))
    local_appdata = os.environ.get("LOCALAPPDATA")
    if local_appdata:
        candidates.append(Path(local_appdata) / "InspectionRobot")
    temp_dir = tempfile.gettempdir()
    if temp_dir:
        candidates.append(Path(temp_dir) / "InspectionRobot")
    program_data = os.environ.get("ProgramData")
    if program_data:
        candidates.append(Path(program_data) / "InspectionRobot" / _user_tag())
    public_dir = os.environ.get("PUBLIC")
    if public_dir:
        candidates.append(Path(public_dir) / "InspectionRobot" / _user_tag())

    for candidate in candidates:
        if not str(candidate).isascii():
            continue
        try:
            candidate.mkdir(parents=True, exist_ok=True)
        except OSError:
            continue
        return candidate, ""
    return None, "没有可用的纯英文本地路径来存放 SSH 密码辅助程序"


def ensure_askpass_helper() -> tuple[Path | None, str]:
    if not ASKPASS_SOURCE.is_file():
        return None, "缺少 SSH 密码辅助程序源码"
    runtime_dir, dir_error = _askpass_runtime_dir()
    if runtime_dir is None:
        return None, dir_error
    exe_path = runtime_dir / "ssh_askpass.exe"
    if exe_path.is_file() and exe_path.stat().st_mtime >= ASKPASS_SOURCE.stat().st_mtime:
        return exe_path, ""
    csc = _find_csc()
    if csc is None:
        return None, "未找到 .NET Framework 编译器，无法启用自动填写密码"
    try:
        proc = subprocess.run(
            [
                str(csc),
                "/nologo",
                "/optimize+",
                "/target:exe",
                f"/out:{exe_path}",
                str(ASKPASS_SOURCE),
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=30,
        )
    except Exception as exc:
        return None, f"编译 SSH 密码辅助程序失败：{exc}"
    if proc.returncode != 0 or not exe_path.is_file():
        detail = _decode_output(proc.stdout).strip().splitlines()
        message = detail[-1] if detail else f"csc 退出码 {proc.returncode}"
        return None, f"编译 SSH 密码辅助程序失败：{message}"
    return exe_path, ""


def _ssh_env(profile: dict) -> tuple[dict, str]:
    env = os.environ.copy()
    password = profile.get("ssh_password") or ""
    if not password:
        return env, ""
    helper, error = ensure_askpass_helper()
    if helper is None:
        return env, error
    env["SSH_ASKPASS"] = str(helper)
    env["SSH_ASKPASS_REQUIRE"] = "force"
    env["DISPLAY"] = env.get("DISPLAY") or "localhost:0"
    env["PATROL_SSH_ANSWER"] = password
    return env, ""


def ssh_hosts(profile: dict) -> list[tuple[str, str]]:
    items: list[tuple[str, str]] = []
    primary = profile.get("host") or ""
    if primary:
        items.append(("主地址", primary))
    backup = profile.get("backup_host") or ""
    if backup and backup != primary:
        items.append(("备用地址", backup))
    return items


def build_ssh_command(
    profile: dict,
    host: str,
    remote_command: str | None = None,
    interactive: bool = False,
    batch_mode: bool | None = None,
) -> list[str]:
    command = [
        "ssh",
        "-p",
        str(profile.get("ssh_port", DEFAULT_SSH_PORT)),
        "-o",
        "ConnectTimeout=7",
        "-o",
        "StrictHostKeyChecking=accept-new",
    ]
    if interactive:
        command.extend(["-o", "LogLevel=INFO"])
    else:
        if batch_mode is None:
            batch_mode = not bool(profile.get("ssh_password"))
        command.extend(["-o", "LogLevel=ERROR", "-o", f"BatchMode={'yes' if batch_mode else 'no'}"])
        if not batch_mode:
            command.extend(["-o", "NumberOfPasswordPrompts=1"])
    command.append(f"{profile.get('ssh_user', 'ubuntu')}@{host}")
    if remote_command:
        command.append(remote_command)
    return command


def remote_script_command(profile: dict, script_name: str, args: list[str] | None = None) -> str:
    remote_dir = normalize_remote_dir(profile.get("remote_dir"))
    if remote_dir.startswith("~/"):
        script_path = f'"$HOME/{remote_dir[2:]}/scripts/{script_name}"'
    else:
        script_path = f"'{remote_dir}/scripts/{script_name}'"
    suffix = (" " + " ".join(args)) if args else ""
    return f"bash {script_path}{suffix}"


def _creation_flags(hide_window: bool) -> int:
    if os.name == "nt" and hide_window:
        return getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return 0


def _run_process(
    command: list[str],
    env: dict,
    timeout: float,
    on_line: Callable[[str], None] | None,
    hide_window: bool,
    stdin_null: bool,
) -> tuple[int, str, bool]:
    kwargs = {
        "env": env,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.STDOUT,
        "stdin": subprocess.DEVNULL if stdin_null else None,
        "creationflags": _creation_flags(hide_window),
    }
    try:
        proc = subprocess.Popen(command, **kwargs)
    except FileNotFoundError as exc:
        return -1, f"未找到命令：{command[0]}（{exc}）", False
    except Exception as exc:
        return -1, f"启动命令失败：{exc}", False

    if on_line is None:
        try:
            raw, _ = proc.communicate(timeout=timeout)
            return proc.returncode, _decode_output(raw), False
        except subprocess.TimeoutExpired:
            proc.kill()
            raw, _ = proc.communicate()
            return -1, _decode_output(raw) + f"\n[超时] 命令执行超过 {int(timeout)} 秒。", True

    import queue
    import threading

    lines: list[str] = []
    messages: "queue.Queue[str | None]" = queue.Queue()

    def reader():
        assert proc.stdout is not None
        for line in iter(proc.stdout.readline, b""):
            messages.put(_decode_output(line).rstrip("\r\n"))
        messages.put(None)

    thread = threading.Thread(target=reader, daemon=True)
    thread.start()
    deadline = time.monotonic() + timeout
    timed_out = False
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            timed_out = True
            proc.kill()
            break
        try:
            item = messages.get(timeout=min(0.4, remaining))
        except queue.Empty:
            if proc.poll() is not None and messages.empty():
                break
            continue
        if item is None:
            break
        lines.append(item)
        on_line(item)
    try:
        return_code = proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
        return_code = proc.wait(timeout=5)
    if timed_out:
        lines.append(f"[超时] 命令执行超过 {int(timeout)} 秒。")
    return return_code, "\n".join(lines), timed_out


def run_ssh_command(
    profile: dict,
    host: str,
    remote_command: str,
    timeout: float = 30,
    allow_prompt: bool = False,
    on_line: Callable[[str], None] | None = None,
    hide_window: bool = True,
) -> dict:
    if not shutil.which("ssh"):
        return {
            "ok": False,
            "code": -1,
            "host": host,
            "output": "",
            "error": "未找到系统 ssh 命令，请先安装 OpenSSH 客户端。",
        }
    env, helper_error = _ssh_env(profile)
    helper_note = ""
    has_password = bool(profile.get("ssh_password"))
    if helper_error:
        if allow_prompt:
            env = os.environ.copy()
            helper_note = f"{helper_error}，将在终端中提示输入密码。"
        else:
            return {
                "ok": False,
                "code": -1,
                "host": host,
                "output": "",
                "error": helper_error,
            }
    if has_password and not helper_error:
        batch_mode = False
    else:
        batch_mode = not allow_prompt
    command = build_ssh_command(
        profile,
        host,
        remote_command=remote_command,
        interactive=False,
        batch_mode=batch_mode,
    )
    if helper_note and on_line:
        on_line(f"[提示] {helper_note}")
    code, output, timed_out = _run_process(
        command,
        env,
        timeout,
        on_line,
        hide_window,
        stdin_null=not allow_prompt,
    )
    error = ""
    if code != 0:
        if timed_out:
            error = f"连接或执行超时（{int(timeout)} 秒）"
        elif code == 255:
            error = "SSH 连接失败，请检查地址、端口、用户名、密码或服务器防火墙"
        else:
            error = f"远程命令返回退出码 {code}"
    return {
        "ok": code == 0,
        "code": code,
        "host": host,
        "output": output,
        "error": error,
    }


def run_ssh_with_fallback(
    profile: dict,
    remote_command: str,
    timeout: float = 30,
    allow_prompt: bool = False,
    on_line: Callable[[str], None] | None = None,
    hide_window: bool = True,
) -> dict:
    candidates = ssh_hosts(profile)
    if not candidates:
        return {"ok": False, "code": -1, "host": "", "output": "", "error": "未配置服务器地址"}
    last_result = None
    for index, (label, host) in enumerate(candidates):
        if on_line:
            if index == 0:
                on_line(f"[连接] {label} {profile.get('ssh_user', 'ubuntu')}@{host}:{profile.get('ssh_port', DEFAULT_SSH_PORT)}")
            else:
                on_line(f"[换源] 主地址不可达，尝试{label} {host}…")
        result = run_ssh_command(
            profile,
            host,
            remote_command,
            timeout=timeout,
            allow_prompt=allow_prompt,
            on_line=on_line,
            hide_window=hide_window,
        )
        last_result = result
        if result["ok"]:
            return result
        if result["code"] not in (255, -1):
            return result
    return last_result or {"ok": False, "code": -1, "host": "", "output": "", "error": "SSH 连接失败"}


def test_connection(profile: dict) -> dict:
    http_results = probe_console(profile)
    ssh_results = []
    for label, host in ssh_hosts(profile):
        result = run_ssh_command(
            profile,
            host,
            "echo ok",
            timeout=12,
            allow_prompt=False,
            on_line=None,
            hide_window=True,
        )
        summary = result["output"].strip().splitlines()
        last_line = summary[-1] if summary else ""
        ssh_results.append({
            "label": label,
            "host": host,
            "ok": result["ok"],
            "error": "" if result["ok"] else (result["error"] or last_line),
        })
    return {
        "ok": any(item["ok"] for item in http_results) or any(item["ok"] for item in ssh_results),
        "http": http_results,
        "ssh": ssh_results,
    }


def _open_url(url: str) -> bool:
    try:
        return bool(webbrowser.open(url))
    except Exception:
        return False


def open_monitor(profile: dict, view: str | None = None) -> dict:
    base, probes = resolve_console(profile)
    if not base:
        return {
            "ok": False,
            "message": "监控平台无响应，请先运行诊断或一键修复服务。",
            "details": probes,
        }
    query = f"/?r={int(time.time() * 1000)}"
    fragment = f"#fs={view}" if view else ""
    url = f"{base}{query}{fragment}"
    opened = _open_url(url)
    return {
        "ok": True,
        "message": f"已打开监控入口 {base}",
        "url": url,
        "opened": opened,
        "details": probes,
    }


def open_backend(profile: dict) -> dict:
    targets = backend_targets(profile)
    if not targets:
        return {"ok": False, "message": "未配置管理后台地址。"}
    details = []
    for target in targets:
        probe = http_probe(f"{target['url']}/admin", timeout=4.0)
        details.append({**target, "ok": probe["ok"], "error": probe["error"]})
        if probe["ok"]:
            opened = _open_url(f"{target['url']}/admin")
            return {
                "ok": True,
                "message": f"已打开管理后台 {target['url']}/admin",
                "url": f"{target['url']}/admin",
                "opened": opened,
                "details": details,
            }
    return {"ok": False, "message": "管理后台无响应，请确认后端服务已启动。", "details": details}


def start_patrol(profile: dict) -> dict:
    base, probes = resolve_console(profile)
    if not base:
        return {
            "ok": False,
            "message": "监控平台无响应，无法发送开始巡检指令。",
            "details": probes,
        }
    result = http_probe(f"{base}/api/mission/start", method="POST", timeout=6.0, body=b"")
    if not result["ok"]:
        return {
            "ok": False,
            "message": f"开始巡检指令发送失败：{result['error']}",
            "details": probes,
        }
    url = f"{base}/?r={int(time.time() * 1000)}"
    opened = _open_url(url)
    return {
        "ok": True,
        "message": "已发送开始巡检指令，并打开监控页面。",
        "url": url,
        "opened": opened,
        "details": probes,
    }


def open_ssh_terminal(profile: dict) -> dict:
    hosts = ssh_hosts(profile)
    if not hosts:
        return {"ok": False, "message": "未配置服务器地址。"}
    host = hosts[0][1]
    env, helper_error = _ssh_env(profile)
    note = ""
    if helper_error:
        env = os.environ.copy()
        note = f"{helper_error}，登录时请在终端内手动输入密码。"
    command = build_ssh_command(profile, host, interactive=True)
    if os.name == "nt":
        flags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
        try:
            subprocess.Popen(["cmd.exe", "/k", subprocess.list2cmdline(command)], env=env, creationflags=flags)
        except Exception as exc:
            return {"ok": False, "message": f"打开 SSH 终端失败：{exc}"}
    else:
        try:
            subprocess.Popen(command, env=env)
        except Exception as exc:
            return {"ok": False, "message": f"打开 SSH 终端失败：{exc}"}
    message = f"已打开 SSH 终端：{profile.get('ssh_user', 'ubuntu')}@{host}:{profile.get('ssh_port', DEFAULT_SSH_PORT)}"
    if note:
        message = f"{message}。{note}"
    return {"ok": True, "message": message}


def run_diagnose(
    profile: dict,
    on_line: Callable[[str], None] | None = None,
    hide_window: bool = True,
    allow_prompt: bool = False,
) -> dict:
    remote_command = remote_script_command(profile, "diagnose_patrol.sh")
    result = run_ssh_with_fallback(
        profile,
        remote_command,
        timeout=45,
        allow_prompt=allow_prompt,
        on_line=on_line,
        hide_window=hide_window,
    )
    if result["ok"]:
        return {"ok": True, "message": "服务器端诊断完成。", "host": result["host"]}
    return {
        "ok": False,
        "message": result.get("error") or "服务器端诊断失败。",
        "host": result.get("host", ""),
    }


def _wait_for_console(profile: dict, seconds: int, on_line: Callable[[str], None] | None = None) -> str | None:
    deadline = time.monotonic() + seconds
    last_note = 0
    while time.monotonic() <= deadline:
        base, _ = resolve_console(profile)
        if base:
            return base
        elapsed = int(time.monotonic() - (deadline - seconds))
        if on_line and elapsed - last_note >= 10:
            on_line(f"[等待] 监控接口尚未就绪，已等待 {elapsed} 秒…")
            last_note = elapsed
        time.sleep(2)
    return None


def run_repair(
    profile: dict,
    force: bool = False,
    on_line: Callable[[str], None] | None = None,
    hide_window: bool = True,
    allow_prompt: bool = False,
    open_after: bool = False,
) -> dict:
    args = ["--force"] if force else []
    remote_command = remote_script_command(profile, "repair_services.sh", args)
    result = run_ssh_with_fallback(
        profile,
        remote_command,
        timeout=220,
        allow_prompt=allow_prompt,
        on_line=on_line,
        hide_window=hide_window,
    )
    if not result["ok"]:
        return {
            "ok": False,
            "message": result.get("error") or "服务修复命令执行失败。",
            "host": result.get("host", ""),
        }
    base, probes = resolve_console(profile)
    if not base:
        base = _wait_for_console(profile, 12, on_line)
    if not base:
        return {
            "ok": False,
            "message": "修复命令已完成，但监控接口仍无响应，请运行诊断查看日志。",
            "host": result["host"],
            "details": probes,
        }
    if on_line:
        on_line(f"[完成] 监控接口已恢复：{base}")
    if open_after:
        _open_url(f"{base}/?r={int(time.time() * 1000)}")
    return {
        "ok": True,
        "message": "服务已恢复，监控入口可正常访问。",
        "host": result["host"],
        "url": base,
    }


def run_start_server(
    profile: dict,
    on_line: Callable[[str], None] | None = None,
    hide_window: bool = True,
) -> dict:
    base, _ = resolve_console(profile)
    if base:
        if on_line:
            on_line(f"[正常] 服务器已在线：{base}")
        _open_url(f"{base}/?r={int(time.time() * 1000)}")
        return {"ok": True, "message": "服务器在线，已打开监控页面。", "url": base}

    vmrun = os.path.expandvars(os.path.expanduser(profile.get("vmrun") or ""))
    vmx = os.path.expandvars(os.path.expanduser(profile.get("vmx") or ""))
    if not vmrun or not vmx:
        return {
            "ok": False,
            "message": "当前方案未设置本机 VMware 虚拟机。比赛服务器请确认已开机，或填写正确的地址与密码后重试。",
        }
    if not Path(vmrun).is_file():
        return {"ok": False, "message": f"未找到 vmrun：{vmrun}"}
    if not Path(vmx).is_file():
        return {"ok": False, "message": f"未找到虚拟机文件：{vmx}"}
    vmx_name = profile.get("vmx_name") or re.split(r"[\\/]", vmx)[-1]
    flags = _creation_flags(hide_window)

    def run_vmrun(args: list[str], timeout: int = 30) -> subprocess.CompletedProcess:
        return subprocess.run(
            [vmrun, *args],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=timeout,
            creationflags=flags,
        )

    try:
        listing = _decode_output(run_vmrun(["list"]).stdout)
        running = any(line.strip().lower().endswith(vmx_name.lower()) for line in listing.splitlines())
        if not running:
            if on_line:
                on_line(f"[启动] 正在无界面启动虚拟机：{vmx_name}")
            started = run_vmrun(["start", vmx, "nogui"], timeout=60)
            if started.returncode != 0:
                detail = _decode_output(started.stdout).strip().splitlines()
                return {
                    "ok": False,
                    "message": "vmrun 启动失败：" + (detail[-1] if detail else f"退出码 {started.returncode}"),
                }
        else:
            if on_line:
                on_line("[正常] 虚拟机已在运行，等待监控服务就绪…")
    except Exception as exc:
        return {"ok": False, "message": f"调用 vmrun 失败：{exc}"}

    if on_line:
        on_line("[等待] 正在等待服务器与巡检服务启动，最长约 120 秒…")
    deadline = time.monotonic() + 120
    last_note = 0
    while time.monotonic() < deadline:
        base, _ = resolve_console(profile)
        if base:
            if on_line:
                on_line(f"[完成] 服务器已就绪：{base}")
            _open_url(f"{base}/?r={int(time.time() * 1000)}")
            return {"ok": True, "message": "服务器已启动并打开监控页面。", "url": base}
        waited = int(120 - (deadline - time.monotonic()))
        if on_line and waited - last_note >= 15:
            on_line(f"[等待] 已等待 {waited} 秒…")
            last_note = waited
        time.sleep(2)
    return {
        "ok": False,
        "message": "等待超时，虚拟机可能已开机但巡检服务尚未就绪，请运行一键修复。",
    }
