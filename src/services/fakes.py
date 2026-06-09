"""演示模式（DEMO_MODE=1）使用的内存假实现。

设计原则：
- **零外部依赖**：不 import requests / uiautomation / 飞书，纯内存模拟，
  因此在任何平台（含 CI / Linux）都能 import 与运行。
- **接口对齐**：只实现 `TaskEngine` 实际调用到的方法（对照 src/core/engine.py），
  方法签名与真实 `FeishuClient` / `WeChatRPA` 保持一致。
- **驱动状态流转**：预置 5 条演示客户，覆盖「待添加 → 已申请 → 已绑定」
  与「需回访 → 已发送」两条核心链路，让访客无需真实环境也能在日志里看到完整流程。

手机号尾号约定（驱动 FakeWeChatRPA 的关系判断）：偶数→陌生人（走申请流程），
奇数→已是好友（直接发送欢迎包）。
"""

from __future__ import annotations

import copy
from typing import Any, Callable, Dict, List, Optional

from loguru import logger


def _demo_records() -> List[Dict[str, Any]]:
    """预置演示数据。每次构造客户端都拷贝一份，避免跨实例污染。"""
    return [
        {
            "record_id": "rec_demo_1",
            "fields": {"姓名": "张三", "手机号": "13800000002", "微信绑定状态": "待添加"},
        },
        {
            "record_id": "rec_demo_2",
            "fields": {
                "姓名": "李四",
                "手机号": "13800000003",
                "微信绑定状态": "已申请",
                "昵称": "小四",
            },
        },
        {
            "record_id": "rec_demo_3",
            "fields": {
                "姓名": "王五",
                "手机号": "13800000005",
                "微信绑定状态": "已绑定",
                "微信号": "wxid_wangwu",
            },
        },
        {
            "record_id": "rec_demo_4",
            "fields": {
                "姓名": "赵六",
                "手机号": "13800000006",
                "微信绑定状态": "已绑定",
                "微信号": "wxid_zhaoliu",
                "沉睡预警": "需回访",
                "最近到店时间": "2026-04-01 14:00:00",
                "最近消费摘要": "到店做了一次面部护理",
            },
        },
        {
            "record_id": "rec_demo_5",
            "fields": {"姓名": "孙七", "手机号": "13800000007", "微信绑定状态": "待添加"},
        },
    ]


class FakeFeishuClient:
    """内存版飞书客户端，模拟客户表的增删改查。"""

    def __init__(self, cfg: Optional[Dict[str, str]] = None) -> None:
        self._records: List[Dict[str, Any]] = _demo_records()
        self._next_id = 100
        # 与真实 FeishuClient 对齐的属性，供激活码等路径读取
        self.profile_table_url = "demo://profile"
        self.task_table_url = "demo://task"
        self.activation_table_url = "demo://activation"
        self.activation_field_code = "激活码"
        logger.info("[演示] 飞书客户端已就绪（内存假数据，共 {} 条记录）", len(self._records))

    # ---------------- 基础工具 ----------------
    def get_token(self) -> str:
        return "demo-tenant-token"

    @staticmethod
    def _extract_record_id(record: Dict[str, Any]) -> str:
        return str(record.get("record_id") or record.get("recordId") or "")

    def _find(self, record_id: str) -> Optional[Dict[str, Any]]:
        for rec in self._records:
            if rec.get("record_id") == record_id:
                return rec
        return None

    # ---------------- 任务查询 / 更新 ----------------
    def fetch_tasks_by_status(self, statuses: List[str]) -> List[Dict[str, Any]]:
        wanted = {s for s in statuses if s}
        return [
            copy.deepcopy(rec)
            for rec in self._records
            if rec["fields"].get("微信绑定状态") in wanted
        ]

    def fetch_new_tasks(self) -> List[Dict[str, Any]]:
        return self.fetch_tasks_by_status(["待添加"])

    def update_status(self, record_id: str, status: str) -> None:
        self.update_record(record_id, {"微信绑定状态": status})

    def update_record(
        self, record_id: str, fields: Dict[str, Any], table_url: Optional[str] = None
    ) -> None:
        rec = self._find(record_id)
        if rec is None:
            logger.warning("[演示] 更新记录失败：未找到 {}", record_id)
            return
        rec["fields"].update(fields)
        logger.info("[演示] 更新记录 {} -> {}", record_id, fields)

    # ---------------- 搜索 ----------------
    def search_by_field(
        self, field_name: str, value: Any, table_url: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        return [
            copy.deepcopy(rec)
            for rec in self._records
            if str(rec["fields"].get(field_name) or "") == str(value)
        ]

    def search_by_nickname(self, nickname: str) -> List[Dict[str, Any]]:
        if not nickname or not nickname.strip():
            return []
        return self.search_by_field("昵称", nickname.strip())

    def _find_profile_by_phone(self, phone: str) -> Optional[str]:
        items = self.search_by_field("手机号", phone)
        return self._extract_record_id(items[0]) if items else None

    def create_record(self, fields: Dict[str, Any]) -> str:
        self._next_id += 1
        record_id = f"rec_demo_{self._next_id}"
        self._records.append({"record_id": record_id, "fields": dict(fields)})
        logger.info("[演示] 新建记录 {} -> {}", record_id, fields)
        return record_id

    def upsert_contact_profile(
        self,
        wechat_id: str,
        nickname: Optional[str] = None,
        phone: Optional[str] = None,
        remark: Optional[str] = None,
        status: Optional[str] = None,
    ) -> str:
        wechat_id = (wechat_id or "").strip()
        if not wechat_id:
            raise ValueError("wechat_id is required for upsert_contact_profile")

        # 优先按手机号匹配，再按昵称匹配，最后新建（与真实实现一致）
        record_id = self._find_profile_by_phone(phone) if phone else None
        if not record_id and nickname:
            items = self.search_by_field("昵称", nickname)
            record_id = self._extract_record_id(items[0]) if items else None

        update_fields: Dict[str, Any] = {"微信号": wechat_id}
        if phone:
            update_fields["手机号"] = phone
        if nickname:
            update_fields["昵称"] = nickname
        if status:
            update_fields["微信绑定状态"] = status

        if record_id:
            self.update_record(record_id, update_fields)
            return record_id
        return self.create_record(update_fields)

    # ---------------- 回访 ----------------
    def fetch_followup_candidates(self, page_size: int = 20) -> List[Dict[str, Any]]:
        normalized: List[Dict[str, Any]] = []
        for rec in self._records:
            fields = rec["fields"]
            if fields.get("沉睡预警") != "需回访":
                continue
            phone = str(fields.get("手机号") or "")
            if not phone:
                continue
            merged = dict(fields)
            merged["followup_phone"] = phone
            merged["followup_sleep_warning"] = fields.get("沉睡预警")
            merged["followup_last_visit"] = fields.get("最近到店时间")
            merged["followup_last_consume"] = fields.get("最近消费时间")
            merged["followup_consume_summary"] = fields.get("最近消费摘要")
            merged["followup_status"] = fields.get("回访状态") or ""
            merged["followup_last_sent_at"] = fields.get("回访发送时间") or 0
            merged["followup_snapshot"] = fields.get("回访快照指纹") or ""
            merged["followup_attempts"] = fields.get("回访尝试次数") or 0
            normalized.append(
                {
                    "record_id": rec["record_id"],
                    "recordId": rec["record_id"],
                    "fields": merged,
                }
            )
        return normalized

    def fetch_followup_record_groups(
        self, page_size: int = 200
    ) -> Dict[str, List[Dict[str, Any]]]:
        pending = [
            {
                "record_id": rec["record_id"],
                "customer": rec["fields"].get("昵称") or rec["fields"].get("姓名") or "",
                "wechat_id": rec["fields"].get("微信号") or "",
                "phone": str(rec["fields"].get("手机号") or ""),
                "sleep_warning": rec["fields"].get("沉睡预警") or "",
                "followup_status": rec["fields"].get("回访状态") or "",
                "followup_message": rec["fields"].get("回访消息") or "",
                "followup_reason": rec["fields"].get("回访原因") or "",
                "followup_last_sent_ts": 0,
                "followup_last_sent_text": "",
            }
            for rec in self._records
            if rec["fields"].get("沉睡预警") == "需回访"
        ]
        completed = [
            {
                "record_id": rec["record_id"],
                "customer": rec["fields"].get("昵称") or rec["fields"].get("姓名") or "",
                "wechat_id": rec["fields"].get("微信号") or "",
                "phone": str(rec["fields"].get("手机号") or ""),
                "sleep_warning": rec["fields"].get("沉睡预警") or "",
                "followup_status": rec["fields"].get("回访状态") or "",
                "followup_message": rec["fields"].get("回访消息") or "",
                "followup_reason": rec["fields"].get("回访原因") or "",
                "followup_last_sent_ts": 0,
                "followup_last_sent_text": "",
            }
            for rec in self._records
            if rec["fields"].get("回访状态") in ("已回访", "已发送")
        ]
        return {"pending": pending, "completed": completed}

    def update_followup_state(self, record_id: str, fields: Dict[str, Any]) -> None:
        mapping = {
            "followup_status": "回访状态",
            "followup_last_sent_at": "回访发送时间",
            "followup_reason": "回访原因",
            "followup_snapshot": "回访快照指纹",
            "followup_message": "回访消息",
            "followup_attempts": "回访尝试次数",
        }
        mapped = {mapping.get(k, k): v for k, v in fields.items()}
        self.update_record(record_id, mapped)

    def count_followup_sent_since(self, start_ts: int, end_ts: int) -> int:
        # 演示模式不限流，恒返回 0
        return 0

    def list_fields(self, table_url: str) -> List[Dict[str, Any]]:
        return [{"field_name": "微信绑定状态"}, {"field_name": "手机号"}, {"field_name": "激活码"}]

    def list_records(self, table_url: str, page_size: int = 5) -> List[Dict[str, Any]]:
        return [copy.deepcopy(rec) for rec in self._records[:page_size]]

    # ---------------- 激活码（演示模式下通常被短路，保留以防直接调用） ----------------
    def search_activation_code(self, code: str) -> List[Dict[str, Any]]:
        return [
            {
                "record_id": "rec_demo_activation",
                "fields": {
                    "激活码": code,
                    "使用状态": "已激活",
                    "到期时间": "2099-12-31 23:59:59",
                    "机器ID": "",
                },
            }
        ]

    def get_activation_record(self, code: str) -> Optional[Dict[str, Any]]:
        items = self.search_activation_code(code)
        return items[0] if items else None


class _FakeWindow:
    """模拟 uiautomation 窗口控件，提供引擎用到的最小接口。"""

    def Exists(self, *args: Any, **kwargs: Any) -> bool:
        return True

    def SetActive(self, *args: Any, **kwargs: Any) -> bool:
        return True

    def SetFocus(self, *args: Any, **kwargs: Any) -> bool:
        return True

    def SendKeys(self, *args: Any, **kwargs: Any) -> None:
        return None


class _FakeContacts:
    """模拟 wechat._contacts 子模块。"""

    def _click_send_message_button(self) -> bool:
        logger.info("[演示] 点击『发消息』按钮")
        return True


class FakeWeChatRPA:
    """桩版微信 RPA：所有 UI 操作只打日志返回成功，并驱动演示状态流转。"""

    def __init__(self, exec_path: Optional[str] = None) -> None:
        self.exec_path = exec_path
        self.button_timeout = 3.0
        self._contacts = _FakeContacts()
        self._last_keyword = ""
        logger.info("[演示] 微信 RPA 已就绪（桩实现，不操作真实微信）")

    def _search_and_open_profile(self, keyword: Any) -> _FakeWindow:
        self._last_keyword = str(keyword or "")
        logger.info("[演示] 搜索并打开资料卡: {}", keyword)
        return _FakeWindow()

    def _has_add_friend_not_found_popup(self) -> bool:
        return False

    def _detect_relationship_state(
        self, containers: Any, timeout: float = 6.0
    ) -> str:
        # 手机号尾号：奇数→已是好友，偶数→陌生人（演示两条路径）
        tail = self._last_keyword[-1:] if self._last_keyword else ""
        if tail.isdigit() and int(tail) % 2 == 1:
            return "friend"
        return "stranger"

    def _extract_nickname_from_profile(self, win: Any, *args: Any, **kwargs: Any) -> str:
        return f"演示昵称-{self._last_keyword[-4:]}" if self._last_keyword else "演示昵称"

    def _click_button(self, name: str, *args: Any, **kwargs: Any) -> bool:
        logger.info("[演示] 点击按钮: {}", name)
        return True

    def _handle_confirm_dialog(
        self, windows: Any, buttons: Any, timeout: float = 8.0
    ) -> bool:
        logger.info("[演示] 处理确认弹窗")
        return True

    def send_welcome_package(
        self, search_keys: Any, steps: Any, already_in_chat: bool = False
    ) -> bool:
        logger.info("[演示] 发送欢迎包给 {}（共 {} 步）", search_keys, len(steps or []))
        for step in steps or []:
            logger.info("[演示]   · {}", step)
        return True

    def scan_new_friends_via_contacts(
        self,
        feishu: Any,
        welcome_enabled: bool,
        steps: Any,
        abort_check: Optional[Callable[[], bool]] = None,
    ) -> int:
        """演示被动监控：把『已申请』的客户推进为『已绑定』。"""
        applied = feishu.fetch_tasks_by_status(["已申请"])
        count = 0
        for item in applied:
            if abort_check and abort_check():
                break
            record_id = item.get("record_id")
            fields = item.get("fields", {})
            phone = str(fields.get("手机号") or "")
            feishu.upsert_contact_profile(
                wechat_id=f"wxid_demo_{record_id}",
                nickname=fields.get("昵称"),
                phone=phone,
                status="已绑定",
            )
            if welcome_enabled and phone:
                self.send_welcome_package([phone], steps)
            logger.info(
                "[演示] 新好友通过验证: {} → 已绑定", fields.get("姓名") or record_id
            )
            count += 1
        return count
