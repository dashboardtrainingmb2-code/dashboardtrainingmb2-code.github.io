"""Mã hóa config.json thành config.enc để đưa lên GitHub."""
from dotenv import load_dotenv

import settings
from khoa import Box

if __name__ == "__main__":
    settings.utf8_console()
    load_dotenv(settings.BASE / ".env", override=False, encoding="utf-8-sig")
    text = (settings.BASE / "config.json").read_text("utf-8-sig")
    settings.load_config()
    (settings.BASE / "config.enc").write_bytes(Box("config").seal(text))
    print("Da tao config.enc")
