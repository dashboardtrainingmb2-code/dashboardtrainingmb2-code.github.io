"""Mã hóa config.json thành config.enc để đưa lên GitHub. Bot đang chạy cũng tự gọi khi config.json đổi."""
import os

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


if __name__ == "__main__":
    settings.utf8_console()
    load_dotenv(settings.BASE / ".env", override=False, encoding="utf-8-sig")
    seal()
    print("Da tao config.enc")
