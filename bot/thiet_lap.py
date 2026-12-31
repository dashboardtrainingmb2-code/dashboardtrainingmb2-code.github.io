"""Thiết lập một lần: chờ chủ ứng dụng bấm Copy khóa trên trang DingTalk, lưu vào .env trên máy này.
Khóa không được in ra màn hình, không gửi đi đâu ngoài API DingTalk."""
import re
import subprocess
import sys
import time

import settings

CLIENT_ID = "dingh7h6b2k7ztx97mch"      # định danh công khai của ứng dụng, không phải khóa
ENV = settings.BASE / ".env"


def read_env():
    source = ENV if ENV.exists() else settings.BASE / ".env.example"
    return source.read_text("utf-8-sig")


def get(text, name):
    found = re.search(rf"^{name}=(.*)$", text, re.M)
    return found.group(1).strip() if found else ""


def put(text, name, value):
    line = f"{name}={value}"
    if re.search(rf"^{name}=.*$", text, re.M):
        return re.sub(rf"^{name}=.*$", lambda _: line, text, flags=re.M)
    return text.rstrip("\n") + "\n" + line + "\n"


def looks_like_secret(value):
    return bool(re.fullmatch(r"[A-Za-z0-9_-]{50,80}", value or ""))


def wait_for_copy():
    import tkinter
    root = tkinter.Tk()
    root.withdraw()
    try:
        while True:
            try:
                value = root.clipboard_get().strip()
            except tkinter.TclError:
                value = ""
            if looks_like_secret(value):
                root.clipboard_clear()
                root.clipboard_append(" ")
                root.update()
                return value
            time.sleep(0.5)
    finally:
        root.destroy()


def main():
    settings.utf8_console()
    text = read_env()
    for name in ("DINGTALK_CLIENT_ID", "DINGTALK_ROBOT_CODE"):
        if not get(text, name):
            text = put(text, name, CLIENT_ID)
    ENV.write_text(text, "utf-8")
    for _ in range(3):
        if not get(text, "DINGTALK_CLIENT_SECRET"):
            print("\n>>> Trên trang DingTalk, bấm biểu tượng COPY cạnh Client Secret.")
            print(">>> Máy sẽ tự nhận, không cần dán. Đang chờ...")
            text = put(text, "DINGTALK_CLIENT_SECRET", wait_for_copy())
            ENV.write_text(text, "utf-8")
            print("Đã nhận khóa và lưu vào .env trên máy này.")
        done = subprocess.run([sys.executable, str(settings.BASE / "probe_private.py")],
                              cwd=settings.BASE, capture_output=True, text=True, encoding="utf-8")
        print(done.stdout.strip())
        if done.returncode == 0:
            print("KHÓA ĐÚNG. Đang khởi động bot...")
            return 0
        if "HTTPError" not in done.stdout:
            print("Chưa kiểm tra được khóa do lỗi mạng. Khóa vẫn được giữ, hãy chạy lại sau.")
            return 1
        print("Khóa không khớp, bấm COPY lại đúng Client Secret.")
        text = put(text, "DINGTALK_CLIENT_SECRET", "")
        ENV.write_text(text, "utf-8")
    return 1


if __name__ == "__main__":
    sys.exit(main())
