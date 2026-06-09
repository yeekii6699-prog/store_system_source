"""演示模式 fake 的冒烟测试：守护 demo 流转不回归。"""

from src.services.fakes import FakeFeishuClient, FakeWeChatRPA


def test_apply_then_passive_flow():
    f = FakeFeishuClient()
    w = FakeWeChatRPA()

    rec1 = next(r for r in f._records if r["record_id"] == "rec_demo_1")
    assert rec1["fields"]["微信绑定状态"] == "待添加"

    # 模拟主动添加：搜索 -> 陌生人 -> 标记已申请
    w._search_and_open_profile("13800000002")  # 偶数尾号 -> 陌生人
    assert w._detect_relationship_state([], 6.0) == "stranger"
    f.update_status("rec_demo_1", "已申请")
    assert rec1["fields"]["微信绑定状态"] == "已申请"

    # 被动监控：已申请 -> 已绑定
    count = w.scan_new_friends_via_contacts(f, welcome_enabled=False, steps=[], abort_check=None)
    assert count >= 1
    assert rec1["fields"]["微信绑定状态"] == "已绑定"


def test_friend_path_odd_phone():
    w = FakeWeChatRPA()
    w._search_and_open_profile("13800000007")  # 奇数尾号 -> 已是好友
    assert w._detect_relationship_state([], 6.0) == "friend"


def test_followup_candidates():
    f = FakeFeishuClient()
    cands = f.fetch_followup_candidates()
    assert any(c["record_id"] == "rec_demo_4" for c in cands)
    c4 = next(c for c in cands if c["record_id"] == "rec_demo_4")
    assert c4["fields"]["followup_sleep_warning"] == "需回访"
    assert c4["fields"]["followup_phone"] == "13800000006"


def test_upsert_contact_profile_updates_existing():
    f = FakeFeishuClient()
    rid = f.upsert_contact_profile(wechat_id="wxid_new", phone="13800000003", status="已绑定")
    rec2 = next(r for r in f._records if r["record_id"] == "rec_demo_2")
    # rec_demo_2 手机号 13800000003，应被匹配并更新，而非新建
    assert rid == "rec_demo_2"
    assert rec2["fields"]["微信号"] == "wxid_new"
    assert rec2["fields"]["微信绑定状态"] == "已绑定"
