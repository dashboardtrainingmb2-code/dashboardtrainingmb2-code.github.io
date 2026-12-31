"""Mã hóa config.json thành config.enc để đưa lên GitHub. Bot đang chạy cũng tự gọi khi config.json đổi.
Máy không có config.json (điện thoại) thì ngược lại: tự tải config.enc mới từ GitHub."""
import json
import os
import time

import requests
from dotenv import load_dotenv

import settings
from khoa import Box


def seal():
    settings.load_config()          # cấu hình sai thì dừng, giữ bản cũ
    source, target = settings.BASE / "config.json", settings.BASE / "config.enc"
    temp = target.with_suffix(".tmp")
    temp.write_bytes(Box("config").seal(source.read_text("utf-8-sig")))
    os.replace(temp, target)


def seal_if_changed():
    source, target = settings.BASE / "config.json", settings.BASE / "config.enc"
    if source.exists() and (not target.exists() or source.stat().st_mtime > target.stat().st_mtime):
        seal()


URL = f"https://raw.githubusercontent.com/{settings.REPO}/main/bot/config.enc"
EVERY = 300
_last = -EVERY


def pull_if_remote():
    """Chỉ thay bảng quyền khi bản tải về mở được và hợp lệ."""
    global _last
    if (settings.BASE / "config.json").exists() or time.monotonic() - _last < EVERY:
        return
    _last = time.monotonic()
    reply = requests.get(URL, timeout=(10, 20))
    reply.raise_for_status()
    target = settings.BASE / "config.enc"
    if target.exists() and target.read_bytes() == reply.content:
        return
    settings.validate(json.loads(Box("config").open(reply.content)))
    temp = target.with_suffix(".tmp")
    temp.write_bytes(reply.content)
    os.replace(temp, target)


if __name__ == "__main__":
    settings.utf8_console()
    load_dotenv(settings.BASE / ".env", override=False, encoding="utf-8-sig")
    seal()
    print("Da tao config.enc")
