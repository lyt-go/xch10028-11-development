"""受众共享权限 -- 预展照片按讲解员名单分发、通行回执与撤回。

业务约定：
- 编辑在发出预展时为讲解员名单生成「预展照片通行回执」，回执只承载预览号，
  永不承载馆内原片的存储路径。
- 摄影管理员可以在通知受理后单独撤回原片许可；撤回不会抹去已经发生的通知与交付。
- 原片许可撤回后，对外不再交付该原片；若策展审批确认的低清替代图单独持有
  同范围许可，则继续以替代图交付，否则回执转为暂停并记录暂停原因。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from app.services.base import BaseModuleService
from app.store import store

SHARING = "audience_sharing"
PASS = "preview_pass"
PHOTO = "photography_log"

ORIGINAL_ACTIVE = "有效"
ORIGINAL_REVOKED = "已撤回"

ACTION_ALIASES = {
    "发送预展": "发出预展",
    "发布预展": "发出预展",
    "发出讲解员通知": "通知讲解员",
    "通知受众": "通知讲解员",
    "撤回共享权限": "撤回共享",
    "撤销共享": "撤回共享",
    "启用替代图": "更换低清替代图",
    "更换替代图": "更换低清替代图",
}


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _names(value: Any) -> list[str]:
    """讲解员名单既可能是列表，也可能是顿号/逗号分隔的文本。"""
    if isinstance(value, (list, tuple)):
        return [str(item).strip() for item in value if str(item).strip()]
    text = str(value or "")
    for separator in ("，", "、", ";", "；", "|"):
        text = text.replace(separator, ",")
    return [item.strip() for item in text.split(",") if item.strip()]


def _ids(value: Any) -> list[int]:
    """许可照片字段可以是 id、照片编号或它们的组合。"""
    if isinstance(value, (list, tuple)):
        parts = [str(item).strip() for item in value]
    else:
        text = str(value or "")
        for separator in ("，", "、", ";", "；", "|"):
            text = text.replace(separator, ",")
        parts = [item.strip() for item in text.split(",")]
    found: list[int] = []
    for part in parts:
        if not part:
            continue
        if part.isdigit():
            found.append(int(part))
            continue
        digits = "".join(ch for ch in part if ch.isdigit())
        if digits:
            found.append(int(digits))
    return found


def _photo(photo_id: Any) -> dict[str, Any] | None:
    raw = str(photo_id or "").strip()
    wanted = 0
    if raw.isdigit():
        wanted = int(raw)
    elif raw.upper().startswith("PHOTO-") and raw[6:].isdigit():
        wanted = int(raw[6:])
    if wanted:
        row = store.find(PHOTO, wanted)
        if row is not None:
            return row
    for row in store.rows(PHOTO):
        if raw and raw == str(row.get("照片编号", "")):
            return row
    return None


def _license_state(photo: dict[str, Any] | None) -> str:
    if photo is None:
        return "缺失"
    return str(photo.get("许可状态") or ORIGINAL_ACTIVE)


def _license_active(photo: dict[str, Any] | None) -> bool:
    return _license_state(photo) == ORIGINAL_ACTIVE


def _substitute_for(sharing: dict[str, Any], original_ids: list[int]) -> dict[str, Any] | None:
    """返回已获策展审批、单独持有同范围许可的低清替代图。"""
    candidates: list[dict[str, Any]] = []
    listed = _ids(sharing.get("低清替代图"))
    for photo_id in listed:
        row = _photo(photo_id)
        if row:
            candidates.append(row)
    if not candidates:
        for row in store.rows(PHOTO):
            if _ids(row.get("替代原片")) and int(_ids(row.get("替代原片"))[0]) in original_ids:
                candidates.append(row)
    for row in candidates:
        if not _license_active(row):
            continue
        replaced = _ids(row.get("替代原片"))
        if replaced and original_ids and replaced[0] not in original_ids:
            continue
        approved = str(row.get("策展审批") or "")
        sharing_approved = str(sharing.get("策展审批") or "")
        if sharing_approved and approved != sharing_approved:
            continue
        licensed_names = _names(row.get("许可受众")) or _names(row.get("许可范围"))
        if licensed_names:
            recipients = set(_names(sharing.get("讲解员名单")))
            if not recipients or not recipients <= set(licensed_names):
                continue
        return row
    return None


def _pass_for(sharing: dict[str, Any]) -> dict[str, Any] | None:
    for item in store.rows(PASS):
        if item.get("受众共享ID") == sharing.get("id"):
            return item
    sharing_no = str(sharing.get("共享编号") or "")
    if sharing_no:
        for item in store.rows(PASS):
            if str(item.get("受众共享")) == sharing_no:
                return item
    return None


def _pass_record(sharing: dict[str, Any], pass_no: str) -> dict[str, Any]:
    original_ids = _ids(sharing.get("许可照片"))
    original = _photo(original_ids[0]) if original_ids else None
    substitute = _substitute_for(sharing, original_ids)
    if _license_active(original) or substitute is not None:
        available = (
            "原片低清预览件（不含馆内原片及存储路径）"
            if _license_active(original)
            else f"低清替代图（策展审批 {sharing.get('策展审批') or substitute.get('策展审批') or ''}）"
        )
        state = "有效"
        reason = ""
    else:
        available = "无"
        state = "已暂停"
        reason = "原片许可已撤回，且无同范围许可的低清替代图，暂停对外交付"
    return {
        "回执编号": pass_no,
        "关联预展": sharing.get("关联预展"),
        "关联传播资料": sharing.get("关联传播资料"),
        "受众共享": sharing.get("共享编号"),
        "受众共享ID": sharing.get("id"),
        "通知编号": sharing.get("通知编号"),
        "讲解员名单": _names(sharing.get("讲解员名单")),
        "交付范围": (
            "仅向名单内讲解员交付预展照片低清预览件；交付物只含预览号，"
            "不含馆内原片、原片存储路径或另一场预展的邀请。"
        ),
        "可用内容": available,
        "暂停原因": reason,
        "状态": state,
        "策展审批": sharing.get("策展审批"),
        "生成时间": _now(),
        "交付记录": [],
    }


class AudienceSharingService(BaseModuleService):
    MODULE = SHARING
    ENTITY = "受众共享权限"
    LIST_FIELDS = [
        "共享编号", "关联预展", "传播主题", "讲解员名单", "分发范围",
        "许可照片", "低清替代图", "通知编号", "策展审批", "备注说明",
    ]
    REQUIRED_FIELDS = ["共享编号", "关联预展", "讲解员名单"]
    STATUS_ORDER = ["待发出", "通知已受理", "预展已发出", "已撤回"]
    ACTION_RULES = {
        "发出预展": "预展已发出",
        "通知讲解员": "通知已受理",
        "撤回共享": "已撤回",
        "更换低清替代图": "预展已发出",
    }
    NEGATIVE_ACTIONS = ["撤回共享"]
    LINK_FIELD = "关联传播资料"
    LINK_TARGET = "public_outreach"
    LINK_TARGET_FIELD = "id"

    # ------------------------------------------------------------------
    # 写事务：共享权限与通行回执需要一起落盘
    # ------------------------------------------------------------------
    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        with store.edit_many(SHARING, PASS, PHOTO):
            return self._run_action(entry_id, action)

    def _run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        entry = store.find(SHARING, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        action = ACTION_ALIASES.get(action, action)
        if action not in self.ACTION_RULES:
            return None, f"动作「{action}」不属于{SHARING}可执行范围"
        if action == "通知讲解员":
            return self._notify(entry)
        if action == "发出预展":
            return self._issue_preview(entry)
        if action == "撤回共享":
            return self._revoke_sharing(entry)
        if action == "更换低清替代图":
            return self._swap_substitute(entry)
        return None, f"动作「{action}」不属于{SHARING}可执行范围"

    def _notify(self, entry: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
        recipients = _names(entry.get("讲解员名单"))
        if not recipients:
            return None, "讲解员名单为空，无法发出讲解员通知"
        notification_no = str(entry.get("通知编号") or "").strip()
        if not notification_no:
            notification_no = f"OUT-{entry['id']}"
            entry["通知编号"] = notification_no
        history = list(entry.get("通知记录") or [])
        existing = next(
            (item for item in history if str(item.get("通知编号")) == notification_no), None)
        if existing is None:
            history.append({
                "通知编号": notification_no,
                "受众": recipients,
                "状态": "已受理",
                "受理时间": _now(),
            })
        else:
            existing["状态"] = "已受理"
        entry["通知记录"] = history
        accepted = list(entry.get("已受理通知") or [])
        if notification_no not in accepted:
            accepted.append(notification_no)
        entry["已受理通知"] = accepted
        if entry.get("status") in ("待发出", "通知已受理"):
            entry["status"] = "通知已受理"
            entry["pending"] = True
        entry["abnormal"] = False
        return entry, (
            f"讲解员通知 {notification_no} 已受理，受众：{'、'.join(recipients)}；"
            "撤回原片许可不会抹去本次通知"
        )

    def _issue_preview(self, entry: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
        if entry.get("status") == "已撤回":
            return None, "共享已撤回，不能再次发出预展"
        recipients = _names(entry.get("讲解员名单"))
        if not recipients:
            return None, "缺少讲解员名单，无法发出预展"
        approval = str(entry.get("策展审批") or "").strip()
        if not approval:
            return None, "缺少策展审批，无法发出预展"
        notification_no = str(entry.get("通知编号") or "").strip()
        accepted = [str(item) for item in (entry.get("已受理通知") or [])]
        if not notification_no or notification_no not in accepted:
            return None, "讲解员通知尚未受理，不能发出预展"
        original_ids = _ids(entry.get("许可照片"))
        original = _photo(original_ids[0]) if original_ids else None
        substitute = _substitute_for(entry, original_ids)
        if not _license_active(original) and substitute is None:
            return None, "原片许可已撤回且无同范围许可的低清替代图，无法发出预展"

        pass_no = str(entry.get("通行回执编号") or "").strip()
        if not pass_no:
            pass_no = f"PASS-{notification_no}-{entry['id']}"
            entry["通行回执编号"] = pass_no
        existing = _pass_for(entry)
        if existing is None:
            record = _pass_record(entry, pass_no)
            record["id"] = max((int(row.get("id", 0)) for row in store.rows(PASS)), default=0) + 1
            store.rows(PASS).append(record)
        else:
            # 重新发出时刷新可用内容和暂停原因，但保留已经发生的交付记录。
            refreshed = _pass_record(entry, pass_no)
            deliveries = existing.get("交付记录") or []
            existing.update({key: value for key, value in refreshed.items()
                             if key not in ("交付记录", "生成时间")})
            existing["交付记录"] = deliveries
            record = existing
        entry["status"] = "预展已发出"
        entry["pending"] = True
        entry["abnormal"] = False
        return entry, (
            f"预展已发出，生成预展照片通行回执 {pass_no}；"
            f"交付范围：{record.get('交付范围')}；可用内容：{record.get('可用内容')}"
        )

    def _revoke_sharing(self, entry: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
        entry["status"] = "已撤回"
        entry["pending"] = False
        entry["abnormal"] = True
        for item in store.rows(PASS):
            if item.get("受众共享ID") == entry.get("id") or (
                str(entry.get("共享编号") or "")
                and str(item.get("受众共享")) == str(entry.get("共享编号"))
            ):
                item["状态"] = "已失效"
                item["暂停原因"] = "受众共享权限已撤回，停止对外交付"
                item["可用内容"] = "无"
        return entry, "受众共享权限已撤回，停止新的交付；既有通知与交付记录保持可查"

    def _swap_substitute(self, entry: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
        original_ids = _ids(entry.get("许可照片"))
        substitute = _substitute_for(entry, original_ids)
        if substitute is None:
            return None, "未找到单独持有同范围许可的低清替代图"
        _refresh_pass(entry)
        entry["pending"] = True
        entry["abnormal"] = False
        return entry, (
            f"已启用低清替代图 {substitute.get('照片编号') or substitute.get('id')}，"
            "原片许可撤回后仍可按同范围继续交付"
        )

    # ------------------------------------------------------------------
    # 交付：只发预览号，不发原片或存储路径
    # ------------------------------------------------------------------
    def deliver(
        self,
        *,
        notification_no: str,
        recipient: str,
        outreach: str | None = None,
        pass_no: str | None = None,
    ) -> dict[str, Any]:
        notification_no = str(notification_no or "").strip()
        recipient = str(recipient or "").strip()
        with store.edit_many(PASS, SHARING, PHOTO):
            pass_row = self._resolve_pass(notification_no, pass_no)
            if pass_row is None:
                return {"ok": False, "message": f"通知 {notification_no or '—'} 没有对应的预展照片通行回执"}
            if outreach and str(pass_row.get("关联预展")) != str(outreach):
                return {"ok": False, "message": "另一场预展的邀请不能借用"}
            sharing = self._sharing_for_pass(pass_row)
            if sharing is None:
                return {"ok": False, "message": "通行回执没有对应的受众共享权限"}
            if notification_no and str(pass_row.get("通知编号")) != notification_no:
                return {"ok": False, "message": "通知编号与本次预展不一致，另一场预展的邀请不能借用"}
            if (pass_row.get("状态") or "有效") in ("已失效",):
                reason = pass_row.get("暂停原因") or "通行回执已失效"
                return {"ok": False, "回执编号": pass_row.get("回执编号"),
                        "暂停原因": reason, "message": reason}
            if not recipient or recipient not in _names(sharing.get("讲解员名单")):
                return {"ok": False, "message": "领取人不在本次预展的讲解员名单内"}
            accepted = [str(item) for item in (sharing.get("已受理通知") or [])]
            if notification_no not in accepted:
                return {"ok": False, "message": "讲解员通知尚未受理，不能领取预展照片"}

            original_ids = _ids(sharing.get("许可照片"))
            original = _photo(original_ids[0]) if original_ids else None
            substitute = _substitute_for(sharing, original_ids)
            deliveries = list(pass_row.get("交付记录") or [])
            sequence = len(deliveries) + 1

            if _license_active(original):
                delivery_type = "原片预览件"
                preview_no = f"PVW-{pass_row.get('回执编号')}-{sequence:02d}"
                available = f"原片低清预览件 {preview_no}（不含馆内原片及存储路径）"
            elif substitute is not None:
                delivery_type = "低清替代图"
                preview_no = (
                    f"PVW-{pass_row.get('回执编号')}-LOW-"
                    f"{substitute.get('照片编号') or substitute.get('id')}-{sequence:02d}"
                )
                available = (
                    f"低清替代图 {preview_no}（策展审批 {substitute.get('策展审批') or sharing.get('策展审批')}，"
                    "同范围许可）"
                )
            else:
                reason = "原片许可已撤回，且无同范围许可的低清替代图，暂停对外交付"
                pass_row["状态"] = "已暂停"
                pass_row["暂停原因"] = reason
                pass_row["可用内容"] = "无"
                return {"ok": False, "回执编号": pass_row.get("回执编号"),
                        "暂停原因": reason, "message": reason}

            deliveries.append({
                "通知编号": notification_no,
                "讲解员": recipient,
                "预览号": preview_no,
                "交付类型": delivery_type,
                "交付时间": _now(),
            })
            pass_row["交付记录"] = deliveries
            pass_row["可用内容"] = available
            pass_row["暂停原因"] = ""
            if pass_row.get("状态") in ("已暂停", "已失效") and sharing.get("status") != "已撤回":
                pass_row["状态"] = "有效"
            return {
                "ok": True,
                "回执编号": pass_row.get("回执编号"),
                "关联预展": pass_row.get("关联预展"),
                "通知编号": notification_no,
                "讲解员": recipient,
                "预览号": preview_no,
                "交付类型": delivery_type,
                "可用内容": available,
                "原片许可": _license_state(original),
                "message": f"已向{recipient}交付{delivery_type}预览号 {preview_no}",
            }

    def delivery_status(self, *, notification_no: str, recipient: str) -> dict[str, Any]:
        """不产生交付记录的核对：领取人此刻还能看到什么。"""
        with store.edit_many(PASS, SHARING, PHOTO) as records:
            pass_rows = records[PASS]
            pass_row = next((item for item in pass_rows
                             if str(item.get("通知编号")) == str(notification_no)
                             or str(item.get("回执编号")) == str(notification_no)), None)
            if pass_row is None:
                return {"ok": False, "message": "找不到对应的预展照片通行回执"}
            sharing = self._sharing_for_pass(pass_row)
            if sharing is None:
                return {"ok": False, "message": "通行回执没有对应的受众共享权限"}
            if str(recipient) not in _names(sharing.get("讲解员名单")):
                return {"ok": False, "message": "领取人不在本次预展的讲解员名单内"}
            original_ids = _ids(sharing.get("许可照片"))
            original = _photo(original_ids[0]) if original_ids else None
            substitute = _substitute_for(sharing, original_ids)
            deliveries = pass_row.get("交付记录") or []
            if str(pass_row.get("状态")) == "已失效":
                return {"ok": False, "回执编号": pass_row.get("回执编号"),
                        "暂停原因": pass_row.get("暂停原因"), "可用内容": "无",
                        "message": pass_row.get("暂停原因")}
            if _license_active(original):
                return {"ok": True, "可领取": True, "交付类型": "原片预览件",
                        "可用内容": pass_row.get("可用内容") or "原片低清预览件",
                        "原片许可": _license_state(original),
                        "已交付预览号": [item.get("预览号") for item in deliveries],
                        "说明": "只能领取预览号，不能获取馆内原片或存储路径"}
            if substitute is not None:
                return {"ok": True, "可领取": True, "交付类型": "低清替代图",
                        "可用内容": pass_row.get("可用内容") or "低清替代图（同范围许可）",
                        "原片许可": _license_state(original),
                        "替代图": substitute.get("照片编号") or substitute.get("id"),
                        "已交付预览号": [item.get("预览号") for item in deliveries],
                        "说明": "原片已撤回，只能领取单独持有同范围许可的低清替代图"}
            return {"ok": False, "可领取": False, "交付类型": "无",
                    "原片许可": _license_state(original),
                    "暂停原因": "原片许可已撤回，且无同范围许可的低清替代图",
                    "可用内容": "无",
                    "已交付预览号": [item.get("预览号") for item in deliveries]}

    def editor_capabilities(self, sharing_id: int, role: str = "编辑") -> dict[str, Any]:
        entry = store.find(SHARING, sharing_id)
        if entry is None:
            return {"ok": False, "message": f"受众共享权限 {sharing_id} 不存在"}
        original_ids = _ids(entry.get("许可照片"))
        original = _photo(original_ids[0]) if original_ids else None
        substitute = _substitute_for(entry, original_ids)
        original_active = _license_active(original)
        allowed: list[str] = []
        blocked: list[dict[str, str]] = []
        if entry.get("status") == "已撤回":
            allowed = ["查看既有通知与交付记录"]
            blocked = [{"action": "发出预展", "reason": "共享已撤回"}]
        else:
            if original_active:
                allowed.extend(["发出预展", "通知讲解员", "更新通行回执"])
            else:
                blocked.append({"action": "再次交付原片照片", "reason": "原片许可已撤回"})
                blocked.append({"action": "获取原片存储路径", "reason": "已撤回原片及原始路径不可获取"})
                if substitute is not None:
                    allowed.extend(["更换低清替代图", "用低清替代图继续交付", "更新通行回执"])
                else:
                    blocked.append({"action": "用低清替代图继续交付",
                                    "reason": "没有单独持有同范围许可的低清替代图"})
            allowed.extend(["查看先前通知的受众", "查看实际交付的预览号", "撤回共享"])
        return {
            "ok": True,
            "共享编号": entry.get("共享编号"),
            "关联预展": entry.get("关联预展"),
            "状态": entry.get("status"),
            "原片许可": _license_state(original),
            "低清替代图许可": _license_state(substitute),
            "可执行动作": allowed,
            "不可执行动作": blocked,
            "交付方式": (
                "原片预览件" if original_active
                else ("低清替代图" if substitute is not None else "暂停交付")
            ),
            "说明": (
                "原片许可仍有效，可按名单交付原片预览件"
                if original_active
                else "原片许可已撤回，编辑不能再送原片或提供原始路径；"
                     + ("只能改用策展审批确认的低清替代图" if substitute is not None
                        else "在补齐同范围替代图前只能暂停交付")
            ),
        }

    def notification_audit(self, outreach_id: int) -> dict[str, Any]:
        """制作人查看先前通知的受众和实际交付预览号；撤回不抹去沟通记录。"""
        sharings = [
            item for item in store.rows(SHARING)
            if int(item.get("关联传播资料") or -1) == int(outreach_id)
        ]
        previews: list[dict[str, Any]] = []
        for sharing in sharings:
            pass_row = _pass_for(sharing)
            notifications = [
                {
                    "通知编号": item.get("通知编号"),
                    "受众": _names(item.get("受众")),
                    "状态": item.get("状态"),
                    "受理时间": item.get("受理时间"),
                }
                for item in (sharing.get("通知记录") or [])
            ]
            deliveries = list((pass_row or {}).get("交付记录") or [])
            previews.append({
                "共享编号": sharing.get("共享编号"),
                "关联预展": sharing.get("关联预展"),
                "共享状态": sharing.get("status"),
                "通行回执": (pass_row or {}).get("回执编号"),
                "通知": notifications,
                "实际交付的预览号": [
                    {
                        "讲解员": item.get("讲解员"),
                        "预览号": item.get("预览号"),
                        "交付类型": item.get("交付类型"),
                        "交付时间": item.get("交付时间"),
                    }
                    for item in deliveries
                ],
                "说明": "撤回不抹去已发生的通知与交付记录",
            })
        return {
            "ok": True,
            "关联传播资料": outreach_id,
            "预展": previews,
            "通知受众": [name for item in previews for note in item["通知"] for name in note["受众"]],
            "实际交付预览号": [entry.get("预览号") for item in previews
                              for entry in item["实际交付的预览号"]],
        }

    def review_application(self, outreach_id: int) -> dict[str, Any]:
        """公众传播用原申请继续审看；回执给出可用内容或暂停原因。"""
        application = store.find("public_outreach", outreach_id)
        if application is None:
            return {"ok": False, "message": f"传播资料 {outreach_id} 不存在"}
        sharings = [item for item in store.rows(SHARING)
                    if int(item.get("关联传播资料") or -1) == int(outreach_id)]
        receipts: list[dict[str, Any]] = []
        for sharing in sharings:
            pass_row = _pass_for(sharing)
            receipts.append({
                "共享编号": sharing.get("共享编号"),
                "关联预展": sharing.get("关联预展"),
                "通行回执": (pass_row or {}).get("回执编号"),
                "回执状态": (pass_row or {}).get("状态", "未生成"),
                "可用内容": (pass_row or {}).get("可用内容") or "尚无可用内容",
                "暂停原因": (pass_row or {}).get("暂停原因") or "",
                "策展审批": sharing.get("策展审批"),
            })
        suspended = [item for item in receipts if item.get("回执状态") == "已暂停"]
        usable = [item.get("可用内容") for item in receipts if item.get("回执状态") == "有效"]
        return {
            "ok": True,
            "原申请": application,
            "关联传播资料": outreach_id,
            "继续审看": True,
            "通行回执": receipts,
            "本次预展对外仍可使用的内容": usable,
            "暂停原因": [item.get("暂停原因") for item in suspended],
            "说明": (
                "原申请记录保持可读；对外交付以通行回执标注的可用内容为准，"
                "回执暂停时按暂停原因停止交付"
            ),
        }

    def verify_pass(
        self, *, pass_no: str | None = None, pass_id: int | None = None
    ) -> dict[str, Any]:
        """摄影归档按通行回执核实交付范围。"""
        pass_row = None
        if pass_id is not None:
            pass_row = store.find(PASS, pass_id)
        if pass_row is None and pass_no:
            pass_row = next((item for item in store.rows(PASS)
                             if str(item.get("回执编号")) == str(pass_no)), None)
        if pass_row is None:
            return {"ok": False, "核对结果": "不符", "message": "没有找到该预展照片通行回执"}
        sharing = self._sharing_for_pass(pass_row)
        if sharing is None:
            return {"ok": False, "核对结果": "不符", "message": "通行回执没有对应的受众共享权限"}
        recipients = _names(pass_row.get("讲解员名单"))
        deliveries = list(pass_row.get("交付记录") or [])
        original_ids = _ids(sharing.get("许可照片"))
        original = _photo(original_ids[0]) if original_ids else None
        substitute = _substitute_for(sharing, original_ids)
        problems: list[str] = []
        for delivery in deliveries:
            if delivery.get("讲解员") not in recipients:
                problems.append(f"交付对象 {delivery.get('讲解员')} 不在回执名单内")
            if not delivery.get("预览号"):
                problems.append("存在没有预览号的交付")
        if any("存储位置" in str(item) or "/archives/" in str(item) for item in deliveries):
            problems.append("交付记录中出现原片存储路径")
        if pass_row.get("状态") == "已暂停":
            problems.append(pass_row.get("暂停原因") or "回执已暂停")
        return {
            "ok": not problems,
            "核对结果": "一致" if not problems else "不符",
            "回执编号": pass_row.get("回执编号"),
            "关联预展": pass_row.get("关联预展"),
            "交付范围": pass_row.get("交付范围"),
            "讲解员名单": recipients,
            "实际交付": deliveries,
            "原片许可": _license_state(original),
            "低清替代图许可": _license_state(substitute),
            "问题": problems,
            "结论": (
                "交付范围与回执一致，只含预览号"
                if not problems else "；".join(problems)
            ),
        }

    # ------------------------------------------------------------------
    # 内部工具
    # ------------------------------------------------------------------
    def _resolve_pass(self, notification_no: str, pass_no: str | None) -> dict[str, Any] | None:
        if pass_no:
            found = next((item for item in store.rows(PASS)
                          if str(item.get("回执编号")) == str(pass_no)), None)
            if found is not None:
                return found
        for item in store.rows(PASS):
            if str(item.get("通知编号")) == notification_no:
                return item
        for item in store.rows(PASS):
            if str(item.get("关联预展")) == notification_no:
                return item
        return None

    def _sharing_for_pass(self, pass_row: dict[str, Any]) -> dict[str, Any] | None:
        for item in store.rows(SHARING):
            if item.get("id") == pass_row.get("受众共享ID"):
                return item
        for item in store.rows(SHARING):
            if str(item.get("共享编号")) == str(pass_row.get("受众共享")):
                return item
        return None


def _refresh_pass(sharing: dict[str, Any]) -> None:
    pass_row = _pass_for(sharing)
    if pass_row is None:
        return
    refreshed = _pass_record(sharing, str(pass_row.get("回执编号")))
    deliveries = pass_row.get("交付记录") or []
    pass_row.update({key: value for key, value in refreshed.items()
                     if key not in ("交付记录", "生成时间", "回执编号")})
    pass_row["交付记录"] = deliveries


class PreviewPassService(BaseModuleService):
    """预展照片通行回执（只读视图）。回执由受众共享权限的「发出预展」生成。"""

    MODULE = PASS
    ENTITY = "预展照片通行回执"
    LIST_FIELDS = [
        "回执编号", "关联预展", "关联传播资料", "受众共享", "通知编号",
        "交付范围", "可用内容", "暂停原因", "状态",
    ]
    REQUIRED_FIELDS = ["回执编号", "关联预展"]
    STATUS_ORDER = ["有效", "已暂停", "已失效"]
    ACTION_RULES: dict[str, str] = {}
    LINK_FIELD = "关联预展"
    LINK_TARGET = ""
    LINK_TARGET_FIELD = ""

    def list_entries(self, *, filters=None, keyword=None, status=None, page=1, size=20):
        return super().list_entries(
            filters=filters, keyword=keyword, status=status, page=page, size=size)
