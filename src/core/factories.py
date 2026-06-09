"""客户端工厂：根据 DEMO_MODE 返回真实或演示用的飞书 / 微信客户端。

为什么需要工厂层？
- `src.services.wechat` 在模块顶层 `import uiautomation`，该库依赖 Windows + 真实
  微信窗口，访客机器上 import 即崩。因此演示模式下**绝不能 import 真实 wechat 模块**。
- 解法：把对真实实现的 import 全部延迟到函数内部。DEMO_MODE=1 时只 import
  `src.services.fakes`（纯内存、零外部依赖），真实模式才 import 真实类。

这样 `src.core.engine` 只依赖本工厂，import engine 不会触发 uiautomation，
使得引擎在非 Windows 环境（如 CI）也能被导入与测试。
"""

from __future__ import annotations

from typing import Any, Dict


def _is_demo(cfg: Dict[str, str]) -> bool:
    return (cfg.get("DEMO_MODE") or "0") == "1"


def make_feishu_client(cfg: Dict[str, str]) -> Any:
    """构造飞书客户端；DEMO_MODE=1 时返回内存假实现。"""
    if _is_demo(cfg):
        from src.services.fakes import FakeFeishuClient

        return FakeFeishuClient(cfg)

    from src.services.feishu import FeishuClient

    return FeishuClient(
        app_id=cfg.get("FEISHU_APP_ID"),
        app_secret=cfg.get("FEISHU_APP_SECRET"),
        task_table_url=cfg.get("FEISHU_TABLE_URL"),
        profile_table_url=cfg.get("FEISHU_PROFILE_TABLE_URL"),
    )


def make_wechat_rpa(cfg: Dict[str, str]) -> Any:
    """构造微信 RPA；DEMO_MODE=1 时返回桩实现，避免导入 uiautomation。"""
    if _is_demo(cfg):
        from src.services.fakes import FakeWeChatRPA

        return FakeWeChatRPA(exec_path=cfg.get("WECHAT_EXEC_PATH", ""))

    from src.services.wechat import WeChatRPA

    return WeChatRPA(exec_path=cfg.get("WECHAT_EXEC_PATH", ""))
