"""Gửi tối đa một tin Test; giữ trạng thái không rõ để đối soát."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import requests
from dotenv import load_dotenv

API = "https://api.dingtalk.com/v1.0/"


def classify(status, body, target=None):
    if isinstance(body, dict) and target in (
            (body.get("invalidStaffIdList") or [])
            + (body.get("flowControlledStaffIdList") or [])):
        return "failed", None  # API trả 200 nhưng loại người nhận này
    receipt = body.get("processQueryKey") if isinstance(body, dict) else None
    if 200 <= status < 300 and isinstance(receipt, str) and receipt.strip():
        return "accepted", receipt
    if 400 <= status < 500:
        return "failed", None
    return "unknown", None


def required(name):
    value = os.environ.get(name, "").strip()
    if not value:
        raise SystemExit("Thiếu biến cấu hình: " + name)
    return value


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--send-test", action="store_true")
    args = parser.parse_args()
    load_dotenv(Path(__file__).resolve().parent / ".env", override=False, encoding="utf-8-sig")
    client_id = required("DINGTALK_CLIENT_ID")
    secret = required("DINGTALK_CLIENT_SECRET")
    try:
        token_reply = requests.post(API + "oauth2/accessToken", json={
            "appKey": client_id, "appSecret": secret}, timeout=(10, 20))
        token_reply.raise_for_status()
        token = token_reply.json().get("accessToken")
        if not isinstance(token, str) or not token:
            raise ValueError("token_missing")
    except Exception as error:
        print(json.dumps({"token_ready": False,
                          "error_type": type(error).__name__}))
        raise SystemExit(1)
    if not args.send_test:
        print(json.dumps({"token_ready": True, "messages_sent": 0}))
        return
    robot = required("DINGTALK_ROBOT_CODE")
    target = required("TEST_STAFF_ID")
    runtime = Path("runtime")
    runtime.mkdir(mode=0o700, exist_ok=True)
    state = runtime / "probe_private.json"
    # Claim trước khi gửi; hai tiến trình không cùng vượt qua được.
    binding = hashlib.sha256(
        (client_id + "|" + robot + "|" + target).encode()).hexdigest()
    try:
        fd = os.open(state, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        raise SystemExit("Đã có trạng thái Test. Đối soát trước; không tự gửi lại.")
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump({"state": "sending", "binding": binding}, handle)
        handle.flush()
        os.fsync(handle.fileno())
    status, receipt = "unknown", None
    try:
        response = requests.post(API + "robot/oToMessages/batchSend",
            headers={"x-acs-dingtalk-access-token": token},
            json={"robotCode": robot, "userIds": [target],
                  "msgKey": "sampleText", "msgParam": json.dumps({
                      "content": "[TEST] Bot gửi tin riêng thành công."},
                      ensure_ascii=False)}, timeout=(10, 25))
        status, receipt = classify(response.status_code, response.json(), target)
    except Exception:
        # Có thể API đã nhận: giữ unknown, không retry POST.
        pass
    next_state = state.with_suffix(".next")
    try:
        fd = os.open(next_state, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump({"state": status, "binding": binding,
                       "receipt": receipt}, handle)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(next_state, state)
    except Exception:
        status = "unknown"  # Bằng chứng chưa được lưu chắc chắn.
    print(json.dumps({"accepted": int(status == "accepted"),
                      "failed": int(status == "failed"),
                      "uncertain": int(status == "unknown")}))
    if status != "accepted":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
