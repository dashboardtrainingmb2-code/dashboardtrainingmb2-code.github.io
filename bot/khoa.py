"""Mã hóa dữ liệu bot đặt trên repo công khai. Khóa suy ra từ Client Secret của ứng dụng DingTalk,
nên máy bot và GitHub dùng chung mà không cần thêm khóa mới. Đổi Client Secret thì phải tạo lại các bản mã hóa."""
import base64

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

import settings


class Box:
    def __init__(self, purpose, secret=None):
        secret = secret or settings.env("DINGTALK_CLIENT_SECRET")
        raw = HKDF(SHA256(), 32, b"MB2_Bot", purpose.encode()).derive(secret.encode())
        self._f = Fernet(base64.urlsafe_b64encode(raw))

    def seal(self, text):
        return self._f.encrypt(text.encode())

    def open(self, blob):
        try:
            return self._f.decrypt(blob).decode()
        except InvalidToken:
            raise settings.ConfigError("decrypt_failed") from None
