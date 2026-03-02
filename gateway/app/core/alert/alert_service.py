"""
异常告警服务（Sprint 4）
检测数据暴跌 / 发布失败 / 服务异常，推送到飞书/钉钉
"""
import json
import logging
from enum import Enum
from typing import Optional

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)


class AlertLevel(str, Enum):
    INFO    = "info"
    WARNING = "warning"
    ERROR   = "error"
    CRITICAL= "critical"

LEVEL_COLOR = {
    AlertLevel.INFO:     "green",
    AlertLevel.WARNING:  "yellow",
    AlertLevel.ERROR:    "red",
    AlertLevel.CRITICAL: "red",
}
LEVEL_EMOJI = {
    AlertLevel.INFO:     "ℹ️",
    AlertLevel.WARNING:  "⚠️",
    AlertLevel.ERROR:    "❌",
    AlertLevel.CRITICAL: "🚨",
}


class AlertService:
    """统一告警推送：飞书卡片 + 钉钉 Markdown"""

    async def send(
        self,
        title: str,
        message: str,
        level: AlertLevel = AlertLevel.WARNING,
        context: Optional[dict] = None,
    ) -> None:
        logger.log(
            logging.WARNING if level in (AlertLevel.WARNING, AlertLevel.ERROR, AlertLevel.CRITICAL)
            else logging.INFO,
            f"[ALERT][{level.value.upper()}] {title}: {message}",
        )
        # 并发推送
        tasks = []
        if settings.FEISHU_REPORT_CHAT_IDS:
            tasks.append(self._push_feishu(title, message, level, context))
        if settings.DINGTALK_WEBHOOK_URL:
            tasks.append(self._push_dingtalk(title, message, level, context))

        import asyncio
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    async def _push_feishu(self, title, message, level, context):
        try:
            token = await self._feishu_token()
            ctx_lines = "\n".join(f"**{k}**：{v}" for k, v in (context or {}).items())
            card = {
                "header": {
                    "title": {"tag": "plain_text", "content": f"{LEVEL_EMOJI[level]} {title}"},
                    "template": LEVEL_COLOR[level],
                },
                "elements": [
                    {"tag": "div", "text": {"tag": "lark_md", "content": message}},
                ],
            }
            if ctx_lines:
                card["elements"].append(
                    {"tag": "div", "text": {"tag": "lark_md", "content": ctx_lines}}
                )
            async with httpx.AsyncClient(base_url="https://open.feishu.cn", timeout=10.0) as c:
                for chat_id in settings.feishu_chat_ids:
                    await c.post(
                        "/open-apis/im/v1/messages",
                        headers={"Authorization": f"Bearer {token}"},
                        params={"receive_id_type": "chat_id"},
                        json={"receive_id": chat_id, "msg_type": "interactive",
                              "content": json.dumps(card)},
                    )
        except Exception as e:
            logger.error(f"飞书告警推送失败: {e}")

    async def _push_dingtalk(self, title, message, level, context):
        try:
            ctx_text = "\n".join(f"> **{k}**：{v}" for k, v in (context or {}).items())
            md = f"### {LEVEL_EMOJI[level]} {title}\n\n{message}"
            if ctx_text:
                md += f"\n\n{ctx_text}"
            async with httpx.AsyncClient(timeout=10.0) as c:
                await c.post(settings.DINGTALK_WEBHOOK_URL, json={
                    "msgtype": "markdown",
                    "markdown": {"title": title, "text": md},
                })
        except Exception as e:
            logger.error(f"钉钉告警推送失败: {e}")

    async def _feishu_token(self) -> str:
        async with httpx.AsyncClient(base_url="https://open.feishu.cn", timeout=10.0) as c:
            resp = await c.post(
                "/open-apis/auth/v3/tenant_access_token/internal",
                json={"app_id": settings.FEISHU_APP_ID, "app_secret": settings.FEISHU_APP_SECRET},
            )
            return resp.json().get("tenant_access_token", "")


async def check_analytics_drop(db) -> None:
    """
    定期检查各平台数据暴跌（Celery Beat 调用）
    跌幅超过 ALERT_DROP_THRESHOLD% 时告警
    """
    from sqlalchemy import func, select
    from app.models.content import Analytics
    from datetime import datetime, timedelta, timezone

    alerter = AlertService()
    now   = datetime.now(timezone.utc)
    week1_start = now - timedelta(days=7)
    week2_start = now - timedelta(days=14)

    try:
        # 本周 vs 上周按平台聚合
        async with db() as session:
            curr = await session.execute(
                select(Analytics.platform, func.sum(Analytics.views + Analytics.plays).label("reach"))
                .where(Analytics.stat_date >= week1_start)
                .group_by(Analytics.platform)
            )
            prev = await session.execute(
                select(Analytics.platform, func.sum(Analytics.views + Analytics.plays).label("reach"))
                .where(Analytics.stat_date >= week2_start, Analytics.stat_date < week1_start)
                .group_by(Analytics.platform)
            )
            curr_map = {r.platform: r.reach or 0 for r in curr.all()}
            prev_map = {r.platform: r.reach or 0 for r in prev.all()}

        threshold = settings.ALERT_DROP_THRESHOLD
        for platform, curr_reach in curr_map.items():
            prev_reach = prev_map.get(platform, 0)
            if prev_reach <= 0:
                continue
            drop_pct = (prev_reach - curr_reach) / prev_reach * 100
            if drop_pct >= threshold:
                await alerter.send(
                    title=f"{platform.upper()} 数据暴跌告警",
                    message=f"本周曝光量相比上周下跌 **{drop_pct:.1f}%**，超过告警阈值 {threshold}%",
                    level=AlertLevel.WARNING,
                    context={
                        "平台": platform,
                        "本周曝光": f"{curr_reach:,}",
                        "上周曝光": f"{prev_reach:,}",
                        "跌幅": f"{drop_pct:.1f}%",
                    },
                )
    except Exception as e:
        logger.error(f"数据告警检查失败: {e}")
