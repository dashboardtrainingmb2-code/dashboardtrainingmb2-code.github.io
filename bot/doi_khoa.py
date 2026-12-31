"""Đổi Client Secret trên máy này: chờ chủ ứng dụng bấm Copy khóa mới trên trang DingTalk, kiểm tra, lưu .env,
mã hóa lại config.enc và khởi động lại bot. Khóa không in ra; giữ trong bộ nhớ tạm để dán tiếp vào GitHub, điện thoại."""
import os
import sys
import time

import requests

import dong_goi_quyen
import settings
import thiet_lap

URL = "https://api.dingtalk.com/v1.0/oauth2/accessToken"


def accepted(secret):
    """True: DingTalk nhận; False: khóa sai; None: lỗi mạng."""
    try:
        reply = requests.post(URL, timeout=(10, 20), json={"appKey": thiet_lap.CLIENT_ID, "appSecret": secret})
        if reply.status_code == 200 and reply.json().get("accessToken"):
            return True
        return False if 400 <= reply.status_code < 500 else None
    except (requests.RequestException, ValueError):
        return None


def clipboard():
    import tkinter
    root = tkinter.Tk()
    root.withdraw()

    def read():
        root.update()
        try:
            return root.clipboard_get().strip()
        except tkinter.TclError:
            return ""
    return read


def main(read=None, sleep=time.sleep):
    settings.utf8_console()
    read = read or clipboard()
    text = thiet_lap.read_env()
    print(">>> Trên trang DingTalk, bấm biểu tượng COPY cạnh Client Secret. Đang chờ...", flush=True)
    refused = None
    while True:
        secret = read()
        if thiet_lap.looks_like_secret(secret) and secret != refused:
            ok = accepted(secret)
            if ok:
                break
            if ok is False:
                refused = secret
                print("Khóa vừa copy không đúng hoặc là khóa cũ. Copy lại khóa đang hiện trên trang.", flush=True)
            else:
                print("Lỗi mạng, thử lại...", flush=True)
        sleep(1)
    text = thiet_lap.put(text, "DINGTALK_CLIENT_SECRET", secret)
    temp = thiet_lap.ENV.with_suffix(".tmp")
    temp.write_text(text, "utf-8")
    os.replace(temp, thiet_lap.ENV)
    os.environ["DINGTALK_CLIENT_SECRET"] = secret
    dong_goi_quyen.seal()
    run = settings.BASE / "runtime"
    run.mkdir(exist_ok=True)
    (run / "khoi_dong_lai.txt").write_text("1")
    (run / "doi_khoa.txt").write_text(settings.now_vn().isoformat(timespec="seconds"))
    print("KHÓA MỚI ĐÚNG. Đã lưu trên máy tính và khởi động lại bot.")
    print("Khóa vẫn còn trong bộ nhớ tạm, dán tiếp vào GitHub.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
