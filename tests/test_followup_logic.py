"""回访核心纯逻辑测试（不依赖网络/UI）。覆盖 evaluate_candidate 全分支等。"""

from datetime import datetime, timedelta

from src.services.followup import (
    FollowupCandidate,
    FollowupRuntimeConfig,
    _fallback_message,
    _is_quiet_hours,
    build_snapshot_hash,
    evaluate_candidate,
    load_followup_runtime_config,
    make_followup_candidate,
)

# 一个非静默时段的基准时间，避免 quiet_hours 干扰其它断言
NOON = datetime(2026, 6, 1, 12, 0, 0)


def _cfg(**overrides) -> FollowupRuntimeConfig:
    base = dict(
        enabled=True,
        dry_run=False,
        poll_interval=300,
        batch_limit=5,
        visit_delay_days=7,
        consume_delay_days=10,
        cooldown_days=7,
        daily_cap=50,
        hourly_cap=10,
        quiet_start_hour=22,
        quiet_end_hour=8,
        prompt_version="v1",
        llm_base_url="",
        llm_api_key="",
        llm_model="gpt-4o-mini",
        llm_timeout=30,
        llm_max_tokens=180,
        llm_retry_count=2,
    )
    base.update(overrides)
    return FollowupRuntimeConfig(**base)


def _cand(**overrides) -> FollowupCandidate:
    base = dict(
        record_id="rec1",
        wechat_id="wxid_1",
        nickname="测试客户",
        phone="13800000000",
        last_visit_at=None,
        last_consume_at=None,
        last_consume_summary="",
        last_followup_at=None,
        followup_status="",
        followup_snapshot_hash="",
        followup_attempts=0,
        sleep_warning="",
    )
    base.update(overrides)
    return FollowupCandidate(**base)


def _decide(cand, cfg=None, now=NOON, hour_sent=0, day_sent=0):
    return evaluate_candidate(cand, cfg or _cfg(), now, hour_sent, day_sent)


# ---------------- evaluate_candidate 各分支 ----------------
def test_skip_missing_record_id():
    assert _decide(_cand(record_id="")).reason_code == "missing_record_id"


def test_skip_missing_phone():
    assert _decide(_cand(phone="")).reason_code == "missing_phone"


def test_skip_already_sending():
    assert _decide(_cand(followup_status="发送中")).reason_code == "already_sending"


def test_skip_cooldown():
    cand = _cand(last_followup_at=NOON - timedelta(days=1))
    d = _decide(cand, _cfg(cooldown_days=7))
    assert d.decision == "skip" and d.reason_code == "cooldown"


def test_skip_quiet_hours():
    night = datetime(2026, 6, 1, 23, 0, 0)
    d = evaluate_candidate(_cand(sleep_warning="需回访"), _cfg(), night, 0, 0)
    assert d.reason_code == "quiet_hours"


def test_skip_hourly_cap():
    d = _decide(_cand(sleep_warning="需回访"), hour_sent=10)
    assert d.reason_code == "hourly_cap_reached"


def test_skip_daily_cap():
    d = _decide(_cand(sleep_warning="需回访"), day_sent=50)
    assert d.reason_code == "daily_cap_reached"


def test_send_sleep_warning():
    d = _decide(_cand(sleep_warning="需回访"))
    assert d.decision == "send" and d.reason_code == "eligible_sleep_warning"


def test_send_eligible_visit():
    d = _decide(_cand(last_visit_at=NOON - timedelta(days=8)))
    assert d.decision == "send" and d.reason_code == "eligible_visit"


def test_send_eligible_consume():
    d = _decide(_cand(last_consume_at=NOON - timedelta(days=11)))
    assert d.decision == "send" and d.reason_code == "eligible_consume"


def test_skip_missing_activity_data():
    assert _decide(_cand()).reason_code == "missing_activity_data"


def test_skip_not_due_yet():
    d = _decide(_cand(last_visit_at=NOON - timedelta(days=1)))
    assert d.reason_code == "not_due_yet"


# ---------------- _is_quiet_hours ----------------
def test_quiet_hours_cross_midnight():
    # 22 点 -> 次日 8 点
    assert _is_quiet_hours(datetime(2026, 1, 1, 23), 22, 8) is True
    assert _is_quiet_hours(datetime(2026, 1, 1, 3), 22, 8) is True
    assert _is_quiet_hours(datetime(2026, 1, 1, 12), 22, 8) is False


def test_quiet_hours_same_day():
    assert _is_quiet_hours(datetime(2026, 1, 1, 12), 8, 22) is True
    assert _is_quiet_hours(datetime(2026, 1, 1, 23), 8, 22) is False


def test_quiet_hours_equal_disabled():
    assert _is_quiet_hours(datetime(2026, 1, 1, 10), 10, 10) is False


# ---------------- build_snapshot_hash ----------------
def test_snapshot_hash_idempotent_and_sensitive():
    c1 = _cand(last_consume_summary="护理A")
    c2 = _cand(last_consume_summary="护理A")
    c3 = _cand(last_consume_summary="护理B")
    assert build_snapshot_hash(c1, "v1") == build_snapshot_hash(c2, "v1")
    assert build_snapshot_hash(c1, "v1") != build_snapshot_hash(c3, "v1")


# ---------------- make_followup_candidate ----------------
def test_make_candidate_parsing():
    fields = {
        "微信号": "wxid_x",
        "昵称": "小明",
        "手机号": [{"full_number": "13800000000"}],
        "最近到店时间": 1700000000000,  # 毫秒时间戳
        "最近消费摘要": "做了护理",
        "回访尝试次数": "2",
    }
    cand = make_followup_candidate({"record_id": "r1"}, fields)
    assert cand.record_id == "r1"
    assert cand.wechat_id == "wxid_x"
    assert cand.phone == "13800000000"
    assert cand.last_visit_at is not None
    assert cand.last_consume_summary == "做了护理"
    assert cand.followup_attempts == 2


# ---------------- _fallback_message ----------------
def test_fallback_message_non_empty():
    assert _fallback_message(_cand()).strip()
    assert _fallback_message(_cand(last_consume_summary="做了护理")).strip()


# ---------------- load_followup_runtime_config clamp ----------------
def test_runtime_config_clamp():
    cfg = load_followup_runtime_config({"FOLLOWUP_POLL_INTERVAL": "10", "FOLLOWUP_ENABLED": "1"})
    assert cfg.poll_interval == 60  # 下限 60
    assert cfg.enabled is True
