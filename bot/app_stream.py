"""Nhận tin DingTalk Stream, trả lời KPI riêng theo quyền."""
import asyncio
import json
import logging
import os
import re
import socket
import threading
import time
import unicodedata
from collections import OrderedDict

import requests
from dotenv import load_dotenv
import dingtalk_stream
from dingtalk_stream import AckMessage

import auth
import bao_cao
import dong_goi_quyen
import hub_kpi
import nguon
import settings

PAGE = 3000
HELP = ("Các câu lệnh:\n• KPI: xem KPI tháng này của bạn\n• KPI tháng trước\n"
        "• KPI trang 2: xem trang tiếp theo\n• id: lấy staff ID")
HELP_LEADER = "\nQuản lý: nhắn tên khu vực hoặc tên trainer, ví dụ: Hà Nội, Giang"
DENIED = "Bạn chỉ xem được KPI của mình. Nhắn: KPI"
FILLER = {"kpi", "cua", "toi", "em", "minh", "xem", "cho", "hom", "nay", "thang", "a", "anh", "bot", "oi", "di",
          "nhe", "voi", "toan", "doi", "ca", "tat", "bo", "tien", "do", "bao", "cao", "la", "bao", "nhieu"}
read_snapshot = nguon.SnapshotReader()


def pick_month(command, now, snapshot):
    """Trả (tháng, phần còn lại của câu hỏi)."""
    this, last = nguon.months(now)
    found = re.search(r"\b(\d{4})-(0[1-9]|1[0-2])\b", command)
    if found:
        return found.group(0), command.replace(found.group(0), " ")
    if "tháng trước" in command:
        return last, command.replace("tháng trước", " ")
    found = re.search(r"(?:tháng|\bt)\s*(0?[1-9]|1[0-2])\b(?:\s*[/-]\s*(\d{4}))?", command)
    if found:
        month = int(found.group(1))
        year = int(found.group(2) or (now.year if month <= now.month else now.year - 1))
        return f"{year}-{month:02d}", command.replace(found.group(0), " ")
    # Đầu tháng chưa có số thì trả tháng gần nhất có số; tiêu đề luôn ghi rõ tháng.
    has = lambda m: m in snapshot["months"] and snapshot["months"][m]["team"]["k"] is not None
    return (last if not has(this) and has(last) else this), command


def paged(text, page):
    pages, current = [], ""
    for line in text.split("\n"):
        if current and len(current) + len(line) > PAGE:
            pages.append(current)
            current = ""
        current += line + "\n"
    pages.append(current)
    if page > len(pages):
        return f"Báo cáo chỉ có {len(pages)} trang."
    tail = f"\nTrang {page}/{len(pages)}. Nhắn 'KPI trang {page + 1}'." if page < len(pages) else ""
    return pages[page - 1].rstrip() + tail


def kpi_reply(person, command, now, get_snapshot):
    page = re.search(r"trang\s*(\d{1,3})", command)
    if page:
        command = command.replace(page.group(0), " ")
    page = max(1, int(page.group(1))) if page else 1
    try:
        snapshot = get_snapshot()
    except nguon.SourceError as error:
        logging.warning("source_error=%s", error)
        return "Chưa tải được số KPI từ Trainer Hub, thử lại sau ít phút. Nếu vẫn lỗi, báo quản lý."
    month, rest = pick_month(command, now, snapshot)
    if month not in snapshot["months"]:
        return "Bot chỉ giữ số của tháng này và tháng trước. Tháng cũ hơn xem trên Trainer Hub."
    words = [w for w in (hub_kpi.norm(x) for x in rest.split()) if w and w not in FILLER]
    asked = "".join(words)
    data = snapshot["months"][month]
    if person.role == "trainer":
        if asked and asked not in person.trainer_key:
            return DENIED
        text = bao_cao.trainer_report(snapshot, month, person.trainer_key)
    elif not asked:
        text = bao_cao.team_report(snapshot, month)
    else:
        areas = [a for a in data["areas"] if hub_kpi.norm(a) == asked]
        names = [k for k in data["trainers"] if asked in k]
        exact = [k for k in names if k.endswith(asked)]
        names = exact if len(exact) == 1 else names
        if areas:
            text = bao_cao.team_report(snapshot, month, areas[0])
        elif len(names) == 1:
            text = bao_cao.trainer_report(snapshot, month, names[0])
        elif names:
            return "Có nhiều trainer trùng: " + ", ".join(data["trainers"][k]["name"] for k in names) + ". Nhắn đủ họ tên, ví dụ: " + data["trainers"][names[0]]["name"]
        else:
            return "Không tìm thấy khu vực hoặc trainer này. Ví dụ: KPI Hà Nội, KPI Giang."
    if nguon.age_hours(snapshot, now) > 26:
        text += "\n⚠ Số liệu đã hơn một ngày chưa cập nhật."
    return paged(text, page)


def names_something(command, get_snapshot):
    """Quản lý gõ thẳng tên trainer hoặc khu vực, không cần chữ KPI."""
    asked = "".join(w for w in (hub_kpi.norm(x) for x in command.split()) if w and w not in FILLER)
    if len(asked) < 3:
        return False
    try:
        month = next(iter(get_snapshot()["months"].values()))
    except nguon.SourceError:
        return False
    return any(asked in k for k in month["trainers"]) or any(asked == hub_kpi.norm(a) for a in month["areas"])


def reply_for(kind, staff_id, text, get_config=settings.load_config, now=None, get_snapshot=read_snapshot):
    if str(kind) != "1":
        return "Hãy nhắn riêng cho bot để dùng chức năng này."
    command = " ".join(unicodedata.normalize("NFC", str(text or "")).strip().casefold().split())
    if command in {"id", "id của tôi", "mã của tôi"}:
        return ("Staff ID của bạn: " + staff_id if staff_id
                else "Chưa nhận được staff ID. Kiểm tra phạm vi ứng dụng.")
    try:
        person = auth.resolve(get_config(), staff_id)     # đọc lại mỗi lượt: đổi quyền có hiệu lực ngay
    except settings.ConfigError as error:
        logging.warning("config_error=%s", error)
        return "Bot chưa được cấu hình xong. Vui lòng báo quản lý."
    if re.search(r"\bkpi\b", command):
        if not person:
            return ("Tài khoản của bạn chưa được cấp quyền xem KPI. "
                    "Nhắn 'id' rồi gửi mã đó cho quản lý.")
        return kpi_reply(person, command, now or settings.now_vn(), get_snapshot)
    if person and person.role == "leader" and names_something(command, get_snapshot):
        return kpi_reply(person, command, now or settings.now_vn(), get_snapshot)
    return HELP + (HELP_LEADER if person and person.role == "leader" else "")


class Handler(dingtalk_stream.ChatbotHandler):
    seen = OrderedDict()

    def answer(self, msg):
        text = getattr(getattr(msg, "text", None), "content", "")
        reply = reply_for(msg.conversation_type, str(msg.sender_staff_id or ""), text)
        result = requests.post(msg.session_webhook, timeout=(10, 20), json={
            "msgtype": "text", "text": {"content": reply}})
        result.raise_for_status()

    async def process(self, callback):
        try:
            msg = dingtalk_stream.ChatbotMessage.from_dict(callback.data)
            if msg.message_id:
                if msg.message_id in self.seen:
                    return AckMessage.STATUS_OK, "OK"
                self.seen[msg.message_id] = True
                while len(self.seen) > 500:
                    self.seen.popitem(last=False)
            await asyncio.to_thread(self.answer, msg)
        except Exception as error:
            # Không ghi payload, webhook, ID hay nội dung tin nhắn.
            logging.warning("reply_failed_type=%s", type(error).__name__)
        return AckMessage.STATUS_OK, "OK"


class SafeFilter(logging.Filter):
    """SDK có thể ghi ticket/payload qua tham số log; chỉ giữ câu mẫu."""
    def filter(self, record):
        text = str(record.msg)
        for mark in ("error=", "error processing message:"):
            text = text.split(mark)[0]
        record.msg, record.args, record.exc_info = text, (), None
        return True


def single_instance():
    lock = socket.socket()
    try:
        lock.bind(("127.0.0.1", 47613))
    except OSError:
        raise SystemExit("Bot đang chạy ở một cửa sổ khác.")
    return lock


def heartbeat(client):
    path = settings.BASE / "runtime" / "health.json"
    path.parent.mkdir(exist_ok=True)
    while True:
        try:
            ws = client.websocket
            path.write_text(json.dumps({
                "time": settings.now_vn().isoformat(timespec="seconds"), "pid": os.getpid(),
                "connected": bool(ws and ws.close_code is None)}), "utf-8")
            dong_goi_quyen.seal_if_changed()
            dong_goi_quyen.pull_if_remote()
        except Exception as error:
            logging.warning("heartbeat_failed_type=%s", type(error).__name__)
        time.sleep(30)


def main():
    settings.utf8_console()
    load_dotenv(settings.BASE / ".env", override=False, encoding="utf-8-sig")
    client_id = os.environ.get("DINGTALK_CLIENT_ID", "").strip()
    secret = os.environ.get("DINGTALK_CLIENT_SECRET", "").strip()
    if not client_id or not secret:
        raise SystemExit("Thiếu Client ID/Secret trong file .env.")
    lock = single_instance()
    log_dir = settings.BASE / "runtime"
    log_dir.mkdir(exist_ok=True)
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.StreamHandler(),
                                  logging.FileHandler(log_dir / "bot.log", encoding="utf-8")])
    sdk_log = logging.getLogger("sdk")
    sdk_log.addFilter(SafeFilter())
    client = dingtalk_stream.DingTalkStreamClient(
        dingtalk_stream.Credential(client_id, secret), sdk_log)
    client.register_callback_handler(dingtalk_stream.chatbot.ChatbotMessage.TOPIC, Handler())
    threading.Thread(target=heartbeat, args=(client,), daemon=True).start()
    print("Bot đang chạy. Mở DingTalk, nhắn riêng cho MB2_Bot-Test: id của tôi")
    print("Giữ cửa sổ này mở. Nhấn Ctrl+C để dừng.")
    try:
        client.start_forever()
    finally:
        lock.close()


if __name__ == "__main__":
    main()
