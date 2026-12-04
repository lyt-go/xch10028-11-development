"""摄影记录 -- 遗物和遗迹的专业摄影档案管理。上游依赖遗迹或遗物。"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from app.services.base import BaseModuleService
from app.store import store

LICENSE_ACTIVE = "有效"
LICENSE_REVOKED = "已撤回"


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _has_storage_license(photo: dict[str, Any]) -> bool:
    return str(photo.get("许可状态") or LICENSE_ACTIVE) == LICENSE_ACTIVE


REVOKE_ACTIONS = {"撤下原片许可", "撤回原片许可", "撤销原片许可"}


class PhotographyLogService(BaseModuleService):
    MODULE = "photography_log"
    ENTITY = "照片档案"
    LIST_FIELDS = ["拍摄对象", "拍摄类型", "拍摄角度", "比例尺", "存储位置", "拍摄人", "拍摄日期", "备注说明"]
    REQUIRED_FIELDS = ["拍摄对象", "拍摄类型", "拍摄角度"]
    STATUS_ORDER = ["待整理", "已整理", "已归档", "需重拍"]
    ACTION_RULES = {
        "整理归档": "已整理",
        "添加标注": "已归档",
        "申请重拍": "需重拍",
    }
    NEGATIVE_ACTIONS = []
    LINK_FIELD = "拍摄对象"
    LINK_TARGET = "feature_record"
    LINK_TARGET_FIELD = "遗迹编号"
    CROSS_CHECK = [
        {"actions": ["整理归档"], "module": "feature_record",
         "link_field": "拍摄对象", "target_field": "遗迹编号",
         "require_statuses": ["已记录", "已绘图"], "require_exists": True},
    ]

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        if action in REVOKE_ACTIONS:
            return self.revoke_original_license(entry_id)
        entry, message = super().run_action(entry_id, action)
        return (self.public_view(entry) if entry is not None else None), message

    def list_entries(self, **kwargs):
        rows, total = super().list_entries(**kwargs)
        return [self.public_view(row) for row in rows], total

    def revoke_original_license(self, entry_id: int) -> tuple[dict[str, Any] | None, str]:
        """摄影管理员撤掉原片许可：原片与原始路径不再对外提供。"""
        with store.edit(self.MODULE):
            photo = store.find(self.MODULE, entry_id)
            if photo is None:
                return None, f"照片档案 {entry_id} 不存在或已归档"
            photo["许可状态"] = LICENSE_REVOKED
            photo["原片撤权时间"] = _now()
            photo["备注说明"] = (
                f"{photo.get('备注说明') or ''}；摄影管理员已撤下原片许可"
            ).strip("；")
            photo["abnormal"] = True
            return self.public_view(photo), (
                f"照片 {photo.get('照片编号') or entry_id} 原片许可已撤回，"
                "不再对外交付原片或原始存储路径"
            )

    def get_entry(self, entry_id: int) -> dict[str, Any] | None:
        entry = super().get_entry(entry_id)
        return self.public_view(entry) if entry is not None else None

    @staticmethod
    def public_view(entry: dict[str, Any]) -> dict[str, Any]:
        """撤权后的照片记录不再回显原始存储路径。"""
        if _has_storage_license(entry):
            return entry
        entry = dict(entry)
        entry["原片可获取"] = False
        entry["原片路径可获取"] = False
        entry.pop("存储位置", None)
        return entry

    def original_asset(self, entry_id: int) -> dict[str, Any]:
        """馆内原片的取用入口：撤权后馆外一律不可取，也不暴露存储路径。"""
        photo = store.find(self.MODULE, entry_id)
        if photo is None:
            return {"ok": False, "message": f"照片档案 {entry_id} 不存在或已归档"}
        if not _has_storage_license(photo):
            return {
                "ok": False,
                "照片编号": photo.get("照片编号") or photo.get("id"),
                "许可状态": photo.get("许可状态") or LICENSE_REVOKED,
                "切换原因": "原片许可已撤回",
                "message": "原片已撤回，原片和原始存储路径均不可获取；如需对外请使用低清替代图",
            }
        return {
            "ok": True,
            "照片编号": photo.get("照片编号") or photo.get("id"),
            "许可状态": LICENSE_ACTIVE,
            "存储位置": photo.get("存储位置"),
            "message": "原片许可有效",
        }

    def storage_path(self, entry_id: int) -> dict[str, Any]:
        photo = store.find(self.MODULE, entry_id)
        if photo is None:
            return {"ok": False, "message": f"照片档案 {entry_id} 不存在或已归档"}
        if not _has_storage_license(photo):
            return {"ok": False, "message": "原片许可已撤回，原始存储路径不可获取"}
        return {"ok": True, "存储位置": photo.get("存储位置")}
