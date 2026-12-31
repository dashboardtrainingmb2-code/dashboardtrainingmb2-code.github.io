"""Cấu hình chung. Không in giá trị cấu hình ra log."""
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

BASE = Path(__file__).resolve().parent
TZ = ZoneInfo("Asia/Saigon")
REPO = "dashboardtrainingmb2-code/dashboardtrainingmb2-code.github.io"


class ConfigError(Exception):
    """Lỗi cấu hình; nội dung là mã ngắn, không chứa dữ liệu riêng."""


def now_vn():
    return datetime.now(TZ)


def utf8_console():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def load_config():
    """Máy bot đọc config.json. GitHub không có file đó nên đọc bản mã hóa config.enc."""
    try:
        if (BASE / "config.json").exists():
            cfg = json.loads((BASE / "config.json").read_text("utf-8-sig"))
        else:
            from khoa import Box
            cfg = json.loads(Box("config").open((BASE / "config.enc").read_bytes()))
    except FileNotFoundError:
        raise ConfigError("config_missing") from None
    except ValueError:
        raise ConfigError("config_invalid_json") from None
    validate(cfg)
    return cfg


def validate(cfg):
    if not isinstance(cfg, dict):
        raise ConfigError("config_not_object")
    if cfg.get("environment") not in ("test", "production"):
        raise ConfigError("environment_invalid")
    ids, keys = [], []
    if cfg.get("leader_staff_id"):
        ids.append(cfg["leader_staff_id"])
    for t in cfg.get("trainers", []):
        if not (isinstance(t.get("staff_id"), str) and t["staff_id"].strip()
                and isinstance(t.get("trainer_key"), str) and t["trainer_key"].strip()
                and isinstance(t.get("active"), bool)):
            raise ConfigError("trainer_mapping_invalid")
        ids.append(t["staff_id"])
        keys.append(t["trainer_key"])
    if len(set(ids)) != len(ids) or len(set(keys)) != len(keys):
        raise ConfigError("mapping_duplicate")


def env(name):
    value = os.environ.get(name, "").strip()
    if not value:
        raise ConfigError("missing_" + name.lower())
    return value
