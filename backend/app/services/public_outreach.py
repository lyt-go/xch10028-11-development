"""公众传播 -- 考古成果公众科普资料管理。依赖各模块产出。"""
from __future__ import annotations
from typing import Any
from app.services.base import BaseModuleService
from app.store import store


class PublicOutreachService(BaseModuleService):
    MODULE = "public_outreach"
    ENTITY = "传播资料"
    LIST_FIELDS = ["资料名称", "传播主题", "目标受众", "资料形式", "发布时间", "制作人", "传播次数", "备注说明"]
    REQUIRED_FIELDS = ["资料名称", "传播主题", "目标受众"]
    STATUS_ORDER = ["制作中", "已发布", "已下架", "待更新"]
    ACTION_RULES = {"发布资料": "已发布", "下架资料": "已下架", "更新内容": "待更新"}
    NEGATIVE_ACTIONS = []
    LINK_FIELD = "传播主题"
    LINK_TARGET = "site_register"
    LINK_TARGET_FIELD = "遗址名称"
    CROSS_CHECK = [
        {"actions": ["发布资料"], "module": "site_register",
         "link_field": "传播主题", "target_field": "遗址名称",
         "require_statuses": ["发掘中", "已回填", "已入库"], "require_exists": True},
    ]

    def outreach_material_sources(self, outreach_id: int) -> dict[str, Any]:
        """传播资料素材源：汇总可用的发掘资料。"""
        entry = store.find(self.MODULE, outreach_id)
        if entry is None:
            return {"ok": False, "message": f"传播资料 {outreach_id} 不存在"}
        topic = entry.get("传播主题", "")
        matched_sites = [r for r in store.rows("site_register")
                         if topic in str(r.get("遗址名称", "")) or topic in str(r.get("遗址类型", ""))]
        published_reports = [r for r in store.rows("field_report") if r.get("status") == "已发布"]
        published_papers = [r for r in store.rows("academic_paper") if r.get("status") == "已发表"]
        all_photos = store.rows("photography_log")
        licensed_photos = [p for p in all_photos
                           if p.get("status") == "已归档"
                           and str(p.get("许可状态") or "有效") == "有效"]
        source_count = len(matched_sites) + len(published_reports) + len(published_papers)
        return {
            "ok": True, "outreach": entry,
            "available_sites": len(matched_sites),
            "available_reports": len(published_reports),
            "available_papers": len(published_papers),
            "available_photos": len(licensed_photos),
            "revoked_photos": sum(1 for p in all_photos
                                  if str(p.get("许可状态") or "") == "已撤回"),
            "total_sources": source_count,
            "ready_to_publish": source_count >= 2,
        }

    def review_for_public(self, outreach_id: int) -> dict[str, Any]:
        """公众传播用原申请继续审看，并附上本次预展的通行回执说明。"""
        from app.services import service_for

        application = store.find(self.MODULE, outreach_id)
        if application is None:
            return {"ok": False, "message": f"传播资料 {outreach_id} 不存在"}
        sharing_service = service_for("audience_sharing")
        review = sharing_service.review_application(outreach_id) if sharing_service else None
        return {
            "ok": True,
            "原申请": application,
            "可继续审看": True,
            "预展通行回执": (review or {}).get("通行回执", []),
            "本次预展对外仍可使用的内容": (review or {}).get("本次预展对外仍可使用的内容", []),
            "暂停原因": (review or {}).get("暂停原因", []),
            "说明": (review or {}).get("说明")
            or "该传播资料没有关联预展共享权限，按原申请继续审看",
        }

    def notification_audit(self, outreach_id: int) -> dict[str, Any]:
        """制作人核对先前通知的受众与实际交付的预览号。"""
        from app.services import service_for

        if store.find(self.MODULE, outreach_id) is None:
            return {"ok": False, "message": f"传播资料 {outreach_id} 不存在"}
        sharing_service = service_for("audience_sharing")
        if sharing_service is None:
            return {"ok": False, "message": "受众共享权限服务未注册"}
        return sharing_service.notification_audit(outreach_id)