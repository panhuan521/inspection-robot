#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""本地隐私隔离检查：阻止把个人配置、凭据、内网地址等提交或推送到远程仓库。"""

from __future__ import annotations

import argparse
import ipaddress
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DENYLIST_FILE = ROOT / ".privacy-denylist"

ALLOWED_EMAIL_DOMAINS = {"example.com", "users.noreply.github.com", "noreply.github.com"}
ALLOWED_SECRET_VALUES = {
    "123456",
    "root",
    "password",
    "passwd",
    "secret",
    "token",
    "changeme",
}
BLOCK_BASENAMES = {
    "本地私有配置.bat",
    ".privacy-denylist",
    "二维码.png",
    "backend_pkg.tar",
    "server_profiles.json",
    "ssh_askpass.exe",
}
BLOCK_PATHS = {
    "deploy/run_seed_debug2.py",
    "deploy/upload_admin.py",
    "miniprogram/project.config.local.json",
}


def _net(first: int, second: int, prefix: int):
    return ipaddress.ip_network(f"{first}.{second}.0.0/{prefix}")


PRIVATE_NETWORKS = (
    _net(10, 0, 8),
    _net(100, 64, 10),
    _net(169, 254, 16),
    _net(172, 16, 12),
    _net(192, 168, 16),
)


def git_bytes(args, input_bytes=None):
    proc = subprocess.run(
        ["git", "-C", str(ROOT), "-c", "core.quotepath=false", *args],
        input=input_bytes,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    if proc.returncode != 0:
        msg = proc.stderr.decode("utf-8", "replace").strip()
        raise RuntimeError(msg or f"git {' '.join(args)} failed")
    return proc.stdout


def git_text(args, input_bytes=None):
    return git_bytes(args, input_bytes).decode("utf-8", "replace")


def git_ok(args) -> bool:
    proc = subprocess.run(
        ["git", "-C", str(ROOT), "-c", "core.quotepath=false", *args],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return proc.returncode == 0


def mask(value: str) -> str:
    text = re.sub(r"\s+", " ", value.strip())
    if len(text) <= 4:
        return "***"
    if len(text) <= 10:
        return text[0] + "***" + text[-1]
    return text[:2] + "***" + text[-2:]


def load_denylist():
    terms = []
    if not DENYLIST_FILE.is_file():
        return terms
    for line in DENYLIST_FILE.read_text(encoding="utf-8", errors="replace").splitlines():
        term = line.strip()
        if len(term) >= 3 and not term.startswith("#"):
            terms.append(term)
    return terms


def check_path(path: str):
    norm = path.replace("\\", "/")
    if norm.startswith("./"):
        norm = norm[2:]
    base = norm.rsplit("/", 1)[-1]
    if not base:
        return None
    if base == ".env.example":
        return None
    if base in BLOCK_BASENAMES or norm in BLOCK_PATHS:
        return "禁止上传的本地私有文件"
    if base == ".env" or base.startswith(".env."):
        return "环境变量文件（仅允许 .env.example）"
    if re.search(r"\.local(?:\.[^/]+)?$", base, re.I):
        return "本地私有配置/覆盖文件"
    if re.search(r"\.private(?:\.[^/]+)?$", base, re.I):
        return "私有配置文件"
    if base.endswith((".pem", ".key", ".p12", ".pfx")):
        return "密钥或证书文件"
    if base.startswith(("id_rsa", "id_ed25519")):
        return "SSH 私钥文件"
    if base.endswith((".db", ".sqlite", ".sqlite3")):
        return "本地数据库文件"
    if base.endswith(".log"):
        return "本地日志文件"
    if re.search(r"(?:二维码|qrcode|qr[-_]?code)\.(?:png|jpe?g|webp|gif|bmp)$", base, re.I):
        return "含账号令牌的二维码图片"
    if norm.startswith(("local_private/", "本地私有/", "deploy/private/")):
        return "本地私有目录"
    return None


def _bad_ip(match):
    try:
        ip = ipaddress.ip_address(match.group(0))
    except ValueError:
        return False
    if ip.is_loopback or ip.is_unspecified:
        return False
    return any(ip in net for net in PRIVATE_NETWORKS)


def _bad_email(match):
    email = match.group(0).strip().lower()
    domain = email.rsplit("@", 1)[-1]
    return domain not in ALLOWED_EMAIL_DOMAINS


def _bad_phone(match):
    value = match.group(0)
    return not re.fullmatch(r"1[3-9]\d0{5,}\d+", value)


def _bad_secret(match):
    value = (match.group(2) or "").strip()
    low = value.lower()
    if not value or low in ALLOWED_SECRET_VALUES:
        return False
    if any(
        marker in low
        for marker in ("your-", "your_", "example", "placeholder", "changeme", "mock", "test", "***", "<", "${")
    ):
        return False
    if re.fullmatch(r"[xX*.\-]+", value):
        return False
    return True


def _bad_url_token(match):
    value = match.group(1).strip().lower()
    return not any(marker in value for marker in ("your", "example", "placeholder", "xxxx", "test", "mock"))


def _email_from_meta(text: str):
    found = re.search(r"<([^<>]+)>", text)
    return found.group(1).strip() if found else ""


RULES = [
    (
        "内网或保留网段地址",
        re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])"),
        _bad_ip,
    ),
    (
        "局域网主机名",
        re.compile(r"\b[a-zA-Z0-9][a-zA-Z0-9-]{0,62}\.local\b(?!\.)", re.I),
        None,
    ),
    (
        "个人 Windows 用户目录路径",
        re.compile(r"(?i)\b[a-z]:\\(?:users|documents and settings)\\[^\\\s\"'<>|]+"),
        None,
    ),
    (
        "含隐私目录的本地路径",
        re.compile(r"(?i)\b[a-z]:\\[^\r\n\"'<>|]*(?:学校|个人|桌面)[^\r\n\"'<>|]*"),
        None,
    ),
    (
        "Linux 用户目录路径",
        re.compile(r"(?<![\w.-])/home/[A-Za-z0-9_.-]+(?:/[^\s\"'`]+)?"),
        None,
    ),
    (
        "个人邮箱地址",
        re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
        _bad_email,
    ),
    (
        "疑似真实手机号",
        re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)"),
        _bad_phone,
    ),
    (
        "微信小程序 AppID",
        re.compile(r"\bwx[0-9a-fA-F]{16}\b"),
        None,
    ),
    (
        "明文口令或密钥赋值",
        re.compile(
            r"""(?im)(?<![A-Za-z0-9_])(?:["']?)(pass(?:word|wd)?|secret(?:_key)?|api[_-]?key|appsecret|access[_-]?token|auth[_-]?token|token)(?:["']?)\s*[:=]\s*["']([^"'\r\n]{4,})["']"""
        ),
        _bad_secret,
    ),
    (
        "URL 中的令牌参数",
        re.compile(r"""(?i)[?&](?:token|access_token|secret|password|passwd|key)=([^&#\s"'<>]{8,})"""),
        _bad_url_token,
    ),
    (
        "私钥或云访问密钥",
        re.compile(
            r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----|AKIA[0-9A-Z]{16}|\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b"
        ),
        None,
    ),
]


def scan_content(path: str, data: bytes, findings: set, deny_terms):
    text = data.decode("utf-8", "replace")
    low = text.lower()
    for term in deny_terms:
        needle = term.lower()
        start = 0
        hits = 0
        while True:
            idx = low.find(needle, start)
            if idx < 0:
                break
            line = text.count("\n", 0, idx) + 1
            findings.add((path, line, "命中本地隐私词", mask(term)))
            hits += 1
            start = idx + len(needle)
            if hits >= 3:
                break
    if b"\x00" in data[:8192]:
        return
    for label, regex, validator in RULES:
        for match in regex.finditer(text):
            if validator is not None and not validator(match):
                continue
            line = text.count("\n", 0, match.start()) + 1
            findings.add((path, line, label, mask(match.group(0))))


def list_tree_blobs(commit: str):
    raw = git_bytes(["ls-tree", "-r", "-z", commit])
    items = []
    for record in raw.split(b"\0"):
        if not record:
            continue
        meta, path = record.split(b"\t", 1)
        parts = meta.decode("utf-8", "replace").split()
        if len(parts) >= 3 and parts[1] == "blob":
            items.append((parts[2], path.decode("utf-8", "surrogateescape")))
    return items


def read_blobs_batch(shas):
    unique = list(dict.fromkeys(shas))
    if not unique:
        return {}
    proc = subprocess.run(
        ["git", "-C", str(ROOT), "cat-file", "--batch"],
        input=("\n".join(unique) + "\n").encode("utf-8"),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.decode("utf-8", "replace").strip())
    out = proc.stdout
    pos = 0
    result = {}
    for sha in unique:
        nl = out.find(b"\n", pos)
        if nl < 0:
            break
        header = out[pos:nl].decode("utf-8", "replace").split()
        pos = nl + 1
        if len(header) >= 3 and header[1] == "blob" and header[2].isdigit():
            size = int(header[2])
            result[sha] = out[pos : pos + size]
            pos += size + 1
        elif len(header) >= 3 and header[2].isdigit():
            pos += int(header[2]) + 1
    return result


def scan_commit_records(rev_args, findings, deny_terms):
    raw = git_bytes(
        ["log", "--format=%H%x1f%an%x1f%ae%x1f%cn%x1f%ce%x1f%B%x1e", *rev_args]
    )
    for record in raw.split(b"\x1e"):
        record = record.strip(b"\n")
        if not record:
            continue
        parts = record.split(b"\x1f", 5)
        if len(parts) < 6:
            continue
        sha = parts[0].decode("utf-8", "replace").strip()
        author_email = parts[2].decode("utf-8", "replace").strip()
        committer_email = parts[4].decode("utf-8", "replace").strip()
        for email in {author_email, committer_email}:
            if email and _email_bad_value(email):
                findings.add((f"commit {sha[:7]}", 0, "提交作者/提交者邮箱", mask(email)))
        scan_content(f"commit {sha[:7]}", parts[5], findings, deny_terms)


def _email_bad_value(email: str) -> bool:
    domain = email.strip().lower().rsplit("@", 1)[-1]
    return domain not in ALLOWED_EMAIL_DOMAINS


def scan_tag_object(sha: str, findings, deny_terms):
    if not git_ok(["cat-file", "-e", sha]):
        return
    if git_text(["cat-file", "-t", sha]).strip() != "tag":
        return
    raw = git_bytes(["cat-file", "-p", sha])
    text = raw.decode("utf-8", "replace")
    header, _, body = text.partition("\n\n")
    for line in header.splitlines():
        if line.startswith("tagger "):
            email = _email_from_meta(line)
            if email and _email_bad_value(email):
                findings.add((f"tag {sha[:7]}", 0, "标签作者邮箱", mask(email)))
    scan_content(f"tag {sha[:7]}", body.encode("utf-8"), findings, deny_terms)


def scan_revs(rev_args, findings, deny_terms):
    commits = git_text(["rev-list", *rev_args]).splitlines()
    if not commits:
        return
    scan_commit_records(rev_args, findings, deny_terms)
    blobs_by_sha = {}
    for commit in commits:
        for sha, path in list_tree_blobs(commit):
            blobs_by_sha.setdefault(sha, set()).add(path)
    for sha, paths in blobs_by_sha.items():
        for path in sorted(paths):
            problem = check_path(path)
            if problem:
                findings.add((path, 0, problem, ""))
    contents = read_blobs_batch(list(blobs_by_sha.keys()))
    for sha, data in contents.items():
        paths = sorted(blobs_by_sha[sha])
        scan_content(paths[0], data, findings, deny_terms)


def scan_staged(findings, deny_terms):
    raw = git_bytes(["diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z"])
    for path_bytes in raw.split(b"\0"):
        if not path_bytes:
            continue
        path = path_bytes.decode("utf-8", "surrogateescape")
        problem = check_path(path)
        if problem:
            findings.add((path, 0, problem, ""))
        try:
            data = git_bytes(["show", f":{path}"])
        except RuntimeError:
            continue
        scan_content(path, data, findings, deny_terms)


def scan_all(findings, deny_terms):
    scan_revs(["--all"], findings, deny_terms)
    for sha in git_text(["for-each-ref", "refs/tags", "--format=%(objectname)"]).splitlines():
        scan_tag_object(sha.strip(), findings, deny_terms)
    raw = git_bytes(["ls-files", "-z"])
    for path_bytes in raw.split(b"\0"):
        if not path_bytes:
            continue
        path = path_bytes.decode("utf-8", "surrogateescape")
        problem = check_path(path)
        if problem:
            findings.add((path, 0, problem, ""))
        file_path = ROOT / path
        if file_path.is_file():
            scan_content(path, file_path.read_bytes(), findings, deny_terms)


def scan_pre_push(findings, deny_terms):
    lines = sys.stdin.read().splitlines()
    for line in lines:
        parts = line.split()
        if len(parts) < 4:
            continue
        _local_ref, local_sha, _remote_ref, remote_sha = parts[:4]
        if set(local_sha) == {"0"}:
            continue
        try:
            obj_type = git_text(["cat-file", "-t", local_sha]).strip()
        except RuntimeError:
            continue
        if obj_type == "tag":
            scan_tag_object(local_sha, findings, deny_terms)
        try:
            commit = git_text(["rev-parse", f"{local_sha}^{{commit}}"]).strip()
        except RuntimeError:
            continue
        rev_args = [commit]
        if set(remote_sha) != {"0"}:
            try:
                remote_commit = git_text(["rev-parse", f"{remote_sha}^{{commit}}"]).strip()
                if remote_commit:
                    rev_args.append("^" + remote_commit)
            except RuntimeError:
                pass
        scan_revs(rev_args, findings, deny_terms)


def main():
    parser = argparse.ArgumentParser(description="巡检机器人隐私隔离检查")
    parser.add_argument("--staged", action="store_true", help="只检查暂存区")
    parser.add_argument("--message-file", help="检查提交说明文件")
    parser.add_argument("--pre-push", action="store_true", help="pre-push 钩子：检查待推送内容")
    parser.add_argument("--all", action="store_true", help="检查全部历史、标签和当前跟踪文件")
    args = parser.parse_args()
    if not any((args.staged, args.message_file, args.pre_push, args.all)):
        parser.print_help()
        return 2

    deny_terms = load_denylist()
    findings = set()
    try:
        if args.staged:
            scan_staged(findings, deny_terms)
        if args.message_file:
            path = Path(args.message_file)
            scan_content("COMMIT_MSG", path.read_bytes(), findings, deny_terms)
        if args.pre_push:
            scan_pre_push(findings, deny_terms)
        if args.all:
            scan_all(findings, deny_terms)
    except Exception as exc:
        print(f"[隐私检查] 执行失败：{exc}", file=sys.stderr)
        return 2

    if not findings:
        print("[隐私检查] 通过：未发现个人隐私或敏感凭据。")
        return 0

    print("[隐私检查] 未通过，已阻止提交/推送：")
    ordered = sorted(findings)
    for path, line, rule, sample in ordered[:80]:
        loc = f"{path}:{line}" if line else path
        suffix = f"（{sample}）" if sample else ""
        print(f"  - {loc} -> {rule}{suffix}")
    if len(ordered) > 80:
        print(f"  ... 其余 {len(ordered) - 80} 项已省略")
    print("处理方式：删除或脱敏上述内容；仅本地使用的值请写入 本地私有配置.bat 或 .privacy-denylist（均已被忽略）。")
    return 1


if __name__ == "__main__":
    sys.exit(main())
