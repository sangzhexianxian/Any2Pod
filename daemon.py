# -*- coding: utf-8 -*-
"""
Any2Pod - 守护进程包装器
自动恢复、日志轮转、状态报告
"""

import asyncio
import os
import sys
import subprocess
import time
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

LOG_FILE = "daemon.log"
MAX_LOG_SIZE = 5 * 1024 * 1024  # 5MB
MAX_RESTART_INTERVAL = 300  # 最大重启间隔 5分钟


def log(msg):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def rotate_logs():
    """日志超过 5MB 则归档"""
    if os.path.exists(LOG_FILE) and os.path.getsize(LOG_FILE) > MAX_LOG_SIZE:
        backup = f"daemon_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
        os.rename(LOG_FILE, backup)
        log(f"日志已归档: {backup}")


def run_main_process():
    """启动 main.py 子进程"""
    return subprocess.Popen(
        [sys.executable, "-u", "main.py", "--daemon"],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        cwd=os.path.dirname(os.path.abspath(__file__)),
        creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
    )


def main():
    log("=" * 60)
    log("  Any2Pod 守护进程启动")
    log("  工作目录: " + os.path.dirname(os.path.abspath(__file__)))
    log("=" * 60)

    restart_count = 0
    backoff = 5

    while True:
        rotate_logs()

        log(f"启动主进程 (第 {restart_count + 1} 次)...")
        process = run_main_process()

        try:
            for line in process.stdout:
                line = line.rstrip()
                if line:
                    print(line)
                    with open(LOG_FILE, "a", encoding="utf-8") as f:
                        f.write(line + "\n")
        except Exception as e:
            log(f"读取进程输出出错: {e}")

        process.wait()
        exit_code = process.returncode
        restart_count += 1

        log(f"主进程退出 (code={exit_code})")

        if exit_code == 0:
            log("正常退出，5秒后重启...")
            backoff = 5
        else:
            log(f"异常退出，{backoff}秒后重启...")
            time.sleep(backoff)
            backoff = min(backoff * 2, MAX_RESTART_INTERVAL)


if __name__ == "__main__":
    main()
