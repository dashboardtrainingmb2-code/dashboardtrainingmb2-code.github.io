"""Nhập Client Secret trên điện thoại. Khóa không hiện ra màn hình, chỉ lưu trong vùng riêng của Termux."""
import getpass
import os
import re
import sys
from pathlib import Path

import requests
from dotenv import dotenv_values

BOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BOT))
import settings
from khoa import Box
from thiet_lap import CLIENT_ID, looks_like_secret

ENV = BOT / ".env"


def problem(secret):
    """None nếu khóa đúng."""
    try:
        reply = requests.post("https://api.dingtalk.com/v1.0/oauth2/accessToken", timeout=(10, 20),
                              json={"appKey": CLIENT_ID, "appSecret": secret})
        if 400 <= reply.status_code < 500:
            return "Khóa không đúng."
        if not reply.json().get("accessToken"):
            return "mang"
    except (requests.RequestException, ValueError):
        return "mang"
    try:
        Box("config", secret).open((BOT / "config.enc").read_bytes())
    except settings.ConfigError:
        return "Khóa đúng với DingTalk nhưng không mở được bảng quyền."
    return None


def clean(text):
    """Bỏ ký hiệu dán của terminal và khoảng trắng."""
    return re.sub(r"\x1b\[20[01]~|\s", "", text or "")


def what_is_wrong(text):
    """Nói đã nhận gì, không in nội dung."""
    if not text:
        return "Chưa nhận được gì. Nhấn giữ vùng chữ, chọn Paste rồi mới bấm Enter."
    if "curl" in text or "http" in text:
        return "Bộ nhớ tạm vẫn là lệnh cài hoặc một đường link, chưa phải khóa. Copy lại Client Secret."
    if "*" in text:
        return "Đây là khóa đã bị che dấu *. Bấm biểu tượng copy cạnh khóa, đừng bôi đen."
    return f"Nhận được {len(text)} ký tự, chưa giống Client Secret. Copy lại từ trang DingTalk."


def main():
    secret = (dotenv_values(ENV).get("DINGTALK_CLIENT_SECRET") or "") if ENV.exists() else ""
    while True:
        if not looks_like_secret(secret):
            print("\n>>> Dán Client Secret rồi bấm Enter (khóa không hiện ra, đó là bình thường). Bỏ qua: gõ q")
            secret = clean(getpass.getpass("Client Secret: "))
        if secret == "q":
            return 1
        if not looks_like_secret(secret):
            print(what_is_wrong(secret))
            continue
        why = problem(secret)
        if why == "mang":
            print("Không kết nối được DingTalk. Kiểm tra mạng rồi chạy lại lệnh cài.")
            return 1
        if why:
            print(why)
            secret = ""
            continue
        fd = os.open(ENV, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(f"DINGTALK_CLIENT_ID={CLIENT_ID}\nDINGTALK_ROBOT_CODE={CLIENT_ID}\nDINGTALK_CLIENT_SECRET={secret}\n")
        print("KHÓA ĐÚNG, đã lưu trên máy này.")
        return 0


if __name__ == "__main__":
    sys.exit(main())
