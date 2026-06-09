"""飞书客户端的纯解析方法测试（零网络）。静态方法直接调用；实例方法用 __new__ 绕过构造。"""

from urllib.parse import urlparse

import pytest

from src.services.feishu import FeishuClient


# ---------------- 静态解析方法 ----------------
def test_extract_phone_text():
    assert FeishuClient._extract_phone_text([{"full_number": "+8613800000000"}]) == "+8613800000000"
    assert FeishuClient._extract_phone_text("13800000000") == "13800000000"
    assert FeishuClient._extract_phone_text(13800000000) == "13800000000"
    assert FeishuClient._extract_phone_text([{"text": "123"}]) == "123"
    assert FeishuClient._extract_phone_text(None) == ""


def test_safe_get_first_str():
    assert FeishuClient._safe_get_first_str(["a", "b"]) == "a"
    assert FeishuClient._safe_get_first_str(" x ") == "x"
    assert FeishuClient._safe_get_first_str(None) == ""


def test_dedupe_records_by_id():
    items = [
        {"record_id": "r1"},
        {"recordId": "r1"},  # 重复
        {"record_id": "r2"},
        {"x": 1},  # 无 id
    ]
    out = FeishuClient._dedupe_records_by_id(items)
    assert len(out) == 2


def test_timestamp_to_text():
    assert FeishuClient._timestamp_to_text(0) == ""
    assert FeishuClient._timestamp_to_text(-5) == ""
    assert "20" in FeishuClient._timestamp_to_text(1700000000)  # 秒
    assert "20" in FeishuClient._timestamp_to_text(1700000000000)  # 毫秒


def test_normalize_field_name():
    assert FeishuClient._normalize_field_name(" A_b C ") == "abc"


def test_is_invalid_filter_error():
    assert FeishuClient._is_invalid_filter_error(Exception("InvalidFilter field_name xxx"))
    assert not FeishuClient._is_invalid_filter_error(Exception("some other error"))


# ---------------- 实例解析方法（__new__ 绕过 __init__，避免触发 get_config/网络） ----------------
def _bare_client() -> FeishuClient:
    client = FeishuClient.__new__(FeishuClient)
    client._wiki_token_cache = {}
    return client


def test_normalize_table_url_standard_api():
    client = _bare_client()
    url = "https://open.feishu.cn/open-apis/bitable/v1/apps/appXXX/tables/tblYYY/records"
    assert client._normalize_table_url(url) == url


def test_normalize_table_url_with_table_param():
    client = _bare_client()
    url = "https://example.feishu.cn/base/apps/appXXX/tables/tblYYY?table=tblYYY"
    out = client._normalize_table_url(url)
    assert "appXXX" in out and "tblYYY" in out


def test_normalize_table_url_invalid_raises():
    client = _bare_client()
    with pytest.raises(ValueError):
        client._normalize_table_url("https://example.com/foo/bar")


def test_extract_table_id():
    client = _bare_client()
    parsed = urlparse("https://x.feishu.cn/wiki/tok123?table=tblABC")
    assert client._extract_table_id(parsed) == "tblABC"


def test_parse_table_info_from_api_path():
    client = _bare_client()
    parts = ["open-apis", "bitable", "v1", "apps", "appXXX", "tables", "tblYYY", "records"]
    app_token, table_id = client._parse_table_info_from_api_path(parts)
    assert app_token == "appXXX" and table_id == "tblYYY"
