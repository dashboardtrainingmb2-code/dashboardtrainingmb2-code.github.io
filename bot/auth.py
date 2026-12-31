"""Phân quyền phía máy chủ. Khóa duy nhất là staff ID từ sự kiện đã xác thực."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Principal:
    staff_id: str
    role: str            # leader | trainer
    trainer_key: str


def resolve(cfg, staff_id):
    staff_id = str(staff_id or "")
    if not staff_id:
        return None
    if staff_id == cfg.get("leader_staff_id"):
        return Principal(staff_id, "leader", "")
    for t in cfg.get("trainers", []):
        if t["staff_id"] == staff_id and t["active"]:
            return Principal(staff_id, "trainer", t["trainer_key"])
    return None


def active_principals(cfg):
    ids = [cfg.get("leader_staff_id")] + [t["staff_id"] for t in cfg.get("trainers", [])]
    return [p for p in (resolve(cfg, i) for i in ids) if p]
