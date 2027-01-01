"""Nguồn KPI. GitHub: đọc Supabase của Trainer Hub, chỉ GET. Máy bot: đọc bản số liệu đã mã hóa."""
import json
import threading
import time
from datetime import datetime, timedelta

import requests

import hub_kpi
import settings
from khoa import Box

SNAPSHOT_URL = f"https://raw.githubusercontent.com/{settings.REPO}/bot-data/snapshot.enc"
CACHE_SECONDS = 300


class SourceError(Exception):
    """Lỗi nguồn; nội dung là mã ngắn an toàn để ghi log."""


def months(now):
    """Tháng này và tháng trước."""
    first = now.replace(day=1)
    return [now.strftime("%Y-%m"), (first - timedelta(days=1)).strftime("%Y-%m")]


def _get(table, order, **query):
    base = settings.env("SUPABASE_URL").rstrip("/") + "/rest/v1/" + table
    key = settings.env("SUPABASE_SERVICE_KEY")
    rows, size = [], 1000
    while True:
        try:
            reply = requests.get(base, timeout=40, params={**query, "order": order, "limit": size, "offset": len(rows)},
                                 headers={"apikey": key, "Authorization": "Bearer " + key})
            part = reply.json() if reply.status_code == 200 else None
        except (requests.RequestException, ValueError):
            part = None
        if not isinstance(part, list):
            raise SourceError("supabase_" + table)
        rows += part
        if len(part) < size:
            return rows


def read_hub(now):
    use = months(now)
    tables = {
        "trainers": _get("mb2_trainers", "name", select="name,area"),
        "pg_staff": _get("mb2_pg_staff", "code", select="code,trainer,area"),
        "kpi_coaching": _get("mb2_kpi_coaching", "snap_date.desc,username", select="*",
                             period=f"in.({','.join(use)})"),
        "media_programs": _get("mb2_media_programs", "campaign_type,program_id", select="*"),
        "media_staff": _get("mb2_media_staff", "campaign_type,program_id,employee_code",
                            select="campaign_type,program_id,employee_code,area,approved,target,updated_at"),
        "media_month": _get("mb2_media_month", "month,key", select="month,key,data",
                            key="in.(cfg,demo,tmap,ftf,org,tassign)", month=f"in.(all,{','.join(use)})"),
    }
    if not tables["trainers"]:
        raise SourceError("trainers_empty")
    return {"made_at": now.isoformat(timespec="seconds"),
            "months": {m: hub_kpi.build_month(tables, m, now) for m in use}}


class SnapshotReader:
    """Tải bản mới tối đa 5 phút một lần. Mất mạng thì dùng bản đã tải, báo cáo luôn ghi mốc số liệu."""

    def __init__(self, url=SNAPSHOT_URL):
        self.url, self.at, self.data, self.lock = url, 0.0, None, threading.Lock()

    def __call__(self):
        with self.lock:
            if self.data is None or time.monotonic() - self.at > CACHE_SECONDS:
                try:
                    reply = requests.get(self.url, timeout=(10, 20))
                    reply.raise_for_status()
                    self.data = json.loads(Box("snapshot").open(reply.content))
                    self.at = time.monotonic()
                except (requests.RequestException, ValueError, settings.ConfigError):
                    if self.data is None:
                        raise SourceError("snapshot_unavailable") from None
            return self.data


def age_hours(snapshot, now):
    return (now - datetime.fromisoformat(snapshot["made_at"])).total_seconds() / 3600
