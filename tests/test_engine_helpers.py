"""TaskEngine 模块级纯函数测试。

注意：import engine 会经由工厂层延迟 import wechat，因此本测试在非 Windows / 无微信
环境也能正常导入（验证了 demo 模式的延迟 import 改造）。
"""

from src.core.engine import (
    _extract_phone_and_name,
    _load_welcome_steps,
    _normalize_welcome_step,
)


# ---------------- _extract_phone_and_name ----------------
def test_extract_phone_and_name_string():
    phone, name = _extract_phone_and_name({"手机号": "13800000000", "姓名": "张三"})
    assert phone == "13800000000" and name == "张三"


def test_extract_phone_and_name_int():
    phone, _name = _extract_phone_and_name({"手机号": 13800000000})
    assert phone == "13800000000"


def test_extract_phone_and_name_feishu_objects():
    phone, name = _extract_phone_and_name(
        {"手机号": [{"full_number": "139"}], "姓名": [{"text": "李四"}]}
    )
    assert phone == "139" and name == "李四"


# ---------------- _normalize_welcome_step ----------------
def test_normalize_welcome_step_types():
    assert _normalize_welcome_step({"type": "text", "content": "hi"}) == {"type": "text", "content": "hi"}
    assert _normalize_welcome_step({"type": "image", "path": "a.png"}) == {"type": "image", "path": "a.png"}
    link = _normalize_welcome_step({"type": "link", "url": "http://x", "title": "t"})
    assert link == {"type": "link", "url": "http://x", "title": "t"}


def test_normalize_welcome_step_invalid():
    assert _normalize_welcome_step({"type": "text", "content": ""}) is None
    assert _normalize_welcome_step({"type": "unknown"}) is None
    assert _normalize_welcome_step({}) is None


# ---------------- _load_welcome_steps ----------------
def test_load_welcome_steps_json():
    cfg = {"WELCOME_STEPS": '[{"type":"text","content":"欢迎"}]'}
    assert _load_welcome_steps(cfg) == [{"type": "text", "content": "欢迎"}]


def test_load_welcome_steps_bad_json_fallback_to_legacy():
    cfg = {
        "WELCOME_STEPS": "not a json",
        "WELCOME_TEXT": "hello",
        "WELCOME_IMAGE_PATHS": "a.png|b.png",
    }
    steps = _load_welcome_steps(cfg)
    assert {"type": "text", "content": "hello"} in steps
    assert {"type": "image", "path": "a.png"} in steps
    assert {"type": "image", "path": "b.png"} in steps


def test_load_welcome_steps_empty():
    assert _load_welcome_steps({}) == []
