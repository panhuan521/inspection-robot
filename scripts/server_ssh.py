from __future__ import annotations

import argparse
import sys

from connection_core import (
    find_profile,
    load_store,
    run_diagnose,
    run_repair,
    test_connection,
)


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="使用本机配置执行远程诊断与修复")
    parser.add_argument("action", choices=("diagnose", "repair", "test"))
    parser.add_argument("--force", action="store_true", help="强制重启仿真栈")
    parser.add_argument("--profile", default="", help="指定配置方案名称，默认使用当前启用方案")
    args = parser.parse_args()

    try:
        store = load_store()
        profile = find_profile(store, args.profile or None)
    except Exception as exc:
        print(f"[错误] 读取本地配置失败：{exc}")
        return 1
    if not profile.get("host"):
        print("[错误] 尚未配置服务器地址，请先运行「服务器连接配置.bat」。")
        return 1

    auth_mode = "已保存密码" if profile.get("ssh_password") else "本机密钥或终端输入"
    print(
        f"[配置] {profile['name']} | {profile['ssh_user']}@{profile['host']}:{profile['ssh_port']} "
        f"| 远程目录 {profile['remote_dir']} | 认证方式 {auth_mode}"
    )

    if args.action == "diagnose":
        result = run_diagnose(profile, on_line=print, hide_window=False, allow_prompt=True)
    elif args.action == "repair":
        result = run_repair(
            profile,
            force=args.force,
            on_line=print,
            hide_window=False,
            allow_prompt=True,
            open_after=False,
        )
    else:
        result = test_connection(profile)
        for item in result.get("http", []):
            print(f"[HTTP] {item['label']} {item['url']} -> {'正常' if item['ok'] else item.get('error') or '不可达'}")
        for item in result.get("ssh", []):
            print(f"[SSH] {item['label']} {item['host']} -> {'正常' if item['ok'] else item.get('error') or '连接失败'}")

    if result.get("ok"):
        if args.action != "test":
            print(f"[完成] {result.get('message', '操作完成')}")
        return 0
    print(f"[错误] {result.get('message', '操作失败')}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
