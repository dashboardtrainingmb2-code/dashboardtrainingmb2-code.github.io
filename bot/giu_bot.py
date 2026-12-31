"""Giữ bot luôn chạy, không cần cửa sổ. Bot tắt hoặc treo thì tự bật lại.
Điều khiển bằng file trong runtime: khoi_dong_lai.txt = chạy lại, dung.txt = tắt hẳn."""
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent
RUN = BASE / "runtime"
POLL, FROZEN = 5, 240       # giây


def take(name):
    """Có lệnh thì nhận và xóa file lệnh."""
    path = RUN / name
    if not path.exists():
        return False
    try:
        path.unlink()
    except OSError:
        return False
    return True


def note(text):
    with open(RUN / "giu_bot.log", "a", encoding="utf-8") as f:
        f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + text + "\n")


def start():
    exe = Path(sys.executable)
    if exe.name.lower() == "pythonw.exe":
        exe = exe.with_name("python.exe")
    return subprocess.Popen([str(exe), str(BASE / "app_stream.py")], cwd=BASE, stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def stop(child):
    if child.poll() is None:
        if os.name == "nt":         # .venv\python.exe có tiến trình con
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(child.pid)], capture_output=True,
                           creationflags=subprocess.CREATE_NO_WINDOW)
        else:
            child.kill()
    try:
        child.wait(15)
    except subprocess.TimeoutExpired:
        note("khong_dung_duoc")


def beat():
    try:
        return (RUN / "health.json").stat().st_mtime
    except OSError:
        return 0


def main():
    RUN.mkdir(exist_ok=True)
    lock = socket.socket()
    try:
        lock.bind(("127.0.0.1", 47614))
    except OSError:
        return                      # đã có trình giữ bot
    take("dung.txt"), take("khoi_dong_lai.txt")
    while True:
        child = start()
        note("bat_bot")
        last, quiet = beat(), 0     # đếm theo số lần kiểm tra, máy ngủ không bị tính là treo
        while True:
            time.sleep(POLL)
            if take("dung.txt"):
                stop(child)
                note("tat_theo_lenh")
                return
            if take("khoi_dong_lai.txt"):
                reason = "chay_lai_theo_lenh"
                break
            if child.poll() is not None:
                reason = f"bot_tu_thoat ma={child.returncode}"
                break
            now = beat()
            last, quiet = (now, 0) if now != last else (last, quiet + POLL)
            if quiet >= FROZEN:
                reason = "bot_treo"
                break
        note(reason)
        stop(child)
        time.sleep(POLL)


if __name__ == "__main__":
    main()
