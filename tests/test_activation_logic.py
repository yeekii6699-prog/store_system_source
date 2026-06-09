"""激活码核心逻辑测试。纯函数直接断言；validate_activation_code 用注入的 stub 跑五条路径。"""

from datetime import datetime, timedelta

import pytest

from src.services import activation
from src.services.activation import (
    _is_activation_bound,
    _is_activation_disabled,
    _normalize_code_text,
    _normalize_machine_id,
    generate_machine_id,
    get_remaining_days,
    validate_activation_code,
)


@pytest.fixture(autouse=True)
def _disable_demo(monkeypatch):
    """隔离测试：确保 DEMO_MODE 短路不被触发，且不依赖开发机 config.ini。"""
    monkeypatch.setattr(activation, "get_config", lambda: {"DEMO_MODE": "0"})


# ---------------- get_remaining_days 多类型输入 ----------------
def test_remaining_days_future_string():
    future = (datetime.now() + timedelta(days=10)).strftime("%Y-%m-%d %H:%M:%S")
    assert get_remaining_days(future) > 0


def test_remaining_days_past_string():
    past = (datetime.now() - timedelta(days=5)).strftime("%Y-%m-%d %H:%M:%S")
    assert get_remaining_days(past) < 0


def test_remaining_days_millis():
    future_ms = int((datetime.now() + timedelta(days=3)).timestamp() * 1000)
    assert get_remaining_days(future_ms) > 0


def test_remaining_days_list_wrapped():
    future = (datetime.now() + timedelta(days=10)).strftime("%Y-%m-%d %H:%M:%S")
    assert get_remaining_days([future]) > 0


def test_remaining_days_none_and_unparseable():
    assert get_remaining_days(None) == 0
    assert get_remaining_days("") == 0
    assert get_remaining_days("not-a-date") == 0


# ---------------- 机器码与归一化 ----------------
def test_generate_machine_id_stable():
    a, b = generate_machine_id(), generate_machine_id()
    assert a == b and len(a) == 16


def test_normalize_machine_id_ignores_case_and_seps():
    assert _normalize_machine_id("AB-cd 12") == _normalize_machine_id("abcd12")


def test_normalize_code_text():
    assert _normalize_code_text(" a1b2-c3d4 ") == "A1B2C3D4"


def test_status_helpers():
    assert _is_activation_disabled("已禁用")
    assert _is_activation_disabled("该码已禁用")
    assert _is_activation_bound("已激活")
    assert _is_activation_bound("已绑定")
    assert not _is_activation_bound("未使用")


# ---------------- validate_activation_code 五条路径 ----------------
class _ActivationStub:
    """最小激活码飞书客户端桩，返回可控记录。"""

    def __init__(self, fields):
        self.activation_table_url = "demo://activation"
        self.activation_field_code = "激活码"
        self._fields = fields

    def list_fields(self, table_url):
        return [{"field_name": "激活码"}]

    def _extract_record_id(self, record):
        return record.get("record_id", "")

    def search_by_field(self, field_name, value, table_url=None):
        return [{"record_id": "rec_act", "fields": self._fields}]

    def list_records(self, table_url, page_size=500):
        return []

    def update_record(self, *args, **kwargs):
        return None


def _validate(fields, machine_id="M1"):
    return validate_activation_code("AAAA-BBBB-CCCC-DDDD", machine_id=machine_id,
                                    feishu_client=_ActivationStub(fields))


def test_validate_unused():
    ok, _msg, info = _validate({"使用状态": "未使用", "时长（天）": 30})
    assert ok and info["status"] == "未使用" and info["validity_days"] == 30


def test_validate_activated_remaining():
    future = int((datetime.now() + timedelta(days=20)).timestamp() * 1000)
    ok, _msg, info = _validate({"使用状态": "已激活", "到期时间": future, "机器ID": "M1"})
    assert ok and info["remaining_days"] > 0


def test_validate_expired():
    past = int((datetime.now() - timedelta(days=2)).timestamp() * 1000)
    ok, msg, _info = _validate({"使用状态": "已激活", "到期时间": past, "机器ID": "M1"})
    assert not ok and "过期" in msg


def test_validate_machine_mismatch():
    future = int((datetime.now() + timedelta(days=20)).timestamp() * 1000)
    ok, msg, _info = _validate({"使用状态": "已激活", "到期时间": future, "机器ID": "OTHER"})
    assert not ok and "其他机器" in msg


def test_validate_disabled():
    ok, msg, _info = _validate({"使用状态": "已禁用"})
    assert not ok and "禁用" in msg
