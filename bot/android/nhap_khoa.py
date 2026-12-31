"""Nhập Client Secret trên điện thoại. Khóa không hiện ra màn hình, chỉ lưu trong vùng riêng của Termux."""
import getpass
import os
import re
import sys
import time
from pathlib import Path

import requests
from dotenv import dotenv_values

BOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BOT))
import settings
from khoa import Box
from thiet_lap import CLIENT_ID, looks_like_secret

ENV = BOT / ".env"


TOKEN_URL = "https://api.dingtalk.com/v1.0/oauth2/accessToken"


def opens_config(secret):
    """Khóa đúng thì mở được bảng quyền, không cần mạng."""
    try:
        Box("config", secret).open((BOT / "config.enc").read_bytes())
        return True
    except settings.ConfigError:
        return False


def network(secret, tries=3, wait=4):
    """None nếu DingTalk nhận khóa; nếu không thì mã lỗi, không chứa khóa."""
    why = ""
    for i in range(tries):
        if i:
            time.sleep(wait)
        try:
            reply = requests.post(TOKEN_URL, timeout=(10, 20), json={"appKey": CLIENT_ID, "appSecret": secret})
            try:
                body = reply.json()
            except ValueError:
                body = {}
            if body.get("accessToken"):
                return None
            why = f"HTTP {reply.status_code} {body.get('code', '')}".strip()
            if 400 <= reply.status_code < 500:
                return why
        except requests.RequestException as error:
            root = error
            while root.__cause__ or root.__context__:
                root = root.__cause__ or root.__context__
            why = f"{type(error).__name__} / {type(root).__name__} {getattr(root, 'errno', '') or ''}".strip()
    return why


def save(secret):
    fd = os.open(ENV, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(f"DINGTALK_CLIENT_ID={CLIENT_ID}\nDINGTALK_ROBOT_CODE={CLIENT_ID}\nDINGTALK_CLIENT_SECRET={secret}\n")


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
    if not secret:
        why = network("kiem-tra-mang")          # có mạng thì DingTalk trả lỗi HTTP 4xx
        print("Mạng tới DingTalk: " + ("tốt" if why and why.startswith("HTTP 4") else f"LỖI {why}"))
    while not (looks_like_secret(secret) and opens_config(secret)):
        if looks_like_secret(secret):
            print("Đúng định dạng nhưng không phải khóa đang dùng của bot. Copy lại Client Secret.")
        print("\n>>> Dán Client Secret rồi bấm Enter (khóa không hiện ra, đó là bình thường). Bỏ qua: gõ q")
        secret = clean(getpass.getpass("Client Secret: "))
        if secret == "q":
            return 1
        if not looks_like_secret(secret):
            print(what_is_wrong(secret))
    save(secret)
    print("KHÓA ĐÚNG, đã lưu trên máy này. Đang thử kết nối DingTalk...")
    why = network(secret)
    if why:
        print(f"Khóa đã lưu, không cần dán lại. Chưa nối được DingTalk: {why}")
        return 1
    print("Kết nối DingTalk tốt.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
