"""
运营报告服务 — 完整实现
聚合数据 → 生成报告文本 → 推送飞书/钉钉卡片
"""
import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Optional

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.schemas.content import GenerateReportRequest
from app.services.analytics_service import AnalyticsService

logger = logging.getLogger(__name__)


class ReportService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self._analytics = AnalyticsService(db)

    async def create_report(self, request: GenerateReportRequest) -> str:
        return str(uuid.uuid4())

    async def generate(self, report_id: str, request: GenerateReportRequest) -> dict:
        """生成报告并返回结构化数据"""
        summary = await self._analytics.get_summary(request.period)
        top = await self._analytics.get_top_content(request.period, limit=5)

        report = {
            "report_id": report_id,
            "period": request.period,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "summary": summary.summary,
            "by_platform": [p.model_dump() for p in summary.by_platform],
            "top_content": top.get("top_content", []),
        }

        if request.format == "feishu_card":
            report["feishu_card"] = self._build_feishu_card(report)
        elif request.format == "markdown":
            report["markdown"] = self._build_markdown(report)

        return report

    async def push_to_bot(self, report_id: str, target: str = "feishu") -> dict:
        """推送已生成的报告到 Bot 群"""
        # 重新生成报告数据（生产环境应从 DB 缓存读取）
        req = GenerateReportRequest(period="last_week", format="feishu_card")
        report = await self.generate(report_id, req)

        results = {}
        if target in ("feishu", "both") and settings.FEISHU_REPORT_CHAT_IDS:
            for chat_id in settings.feishu_chat_ids:
                ok = await self._push_feishu(chat_id, report.get("feishu_card", {}))
                results[f"feishu:{chat_id}"] = "ok" if ok else "failed"

        if target in ("dingtalk", "both") and settings.DINGTALK_WEBHOOK_URL:
            ok = await self._push_dingtalk(report)
            results["dingtalk"] = "ok" if ok else "failed"

        return {"report_id": report_id, "push_results": results}

    # ── 飞书卡片构建 ─────────────────────────────────────
    def _build_feishu_card(self, report: dict) -> dict:
        period_label = {"last_week": "上周", "last_month": "上月"}.get(report["period"], report["period"])
        s = report["summary"]

        elements = [
            {
                "tag": "div",
                "text": {
                    "tag": "lark_md",
                    "content": (
                        f"**📊 {period_label}运营数据汇总**\n"
                        f"总曝光：**{s.get('total_views', 0):,}** | "
                        f"总播放：**{s.get('total_plays', 0):,}** | "
                        f"新增粉丝：**{s.get('total_followers_gained', 0):,}**"
                    ),
                },
            }
        ]

        # 各平台数据行
        for p in report["by_platform"]:
            trend = ""
            if p.get("change_pct") is not None:
                arrow = "↑" if p["change_pct"] >= 0 else "↓"
                trend = f" {arrow}{abs(p['change_pct'])}%"
            elements.append({
                "tag": "div",
                "text": {
                    "tag": "lark_md",
                    "content": (
                        f"**{p['platform'].upper()}** "
                        f"阅读/播放 {p.get('views',0)+p.get('plays',0):,}{trend} | "
                        f"互动 {p.get('likes',0)+p.get('comments',0):,} | "
                        f"收藏 {p.get('favorites',0):,}"
                    ),
                },
            })

        # Top 内容
        if report.get("top_content"):
            top_text = "\n".join(
                f"{i+1}. {item['title']} — 曝光 {item['total_reach']:,}"
                for i, item in enumerate(report["top_content"][:3])
            )
            elements.append({
                "tag": "div",
                "text": {"tag": "lark_md", "content": f"**🔥 Top 内容**\n{top_text}"},
            })

        return {
            "msg_type": "interactive",
            "card": {
                "header": {
                    "title": {"tag": "plain_text", "content": f"📈 {period_label}运营周报"},
                    "template": "blue",
                },
                "elements": elements,
            },
        }

    def _build_markdown(self, report: dict) -> str:
        period_label = {"last_week": "上周", "last_month": "上月"}.get(report["period"], report["period"])
        s = report["summary"]
        lines = [
            f"# 📊 {period_label}运营报告",
            f"生成时间：{report['generated_at'][:19]}",
            "",
            "## 总览",
            f"- 总曝光：{s.get('total_views', 0):,}",
            f"- 总播放：{s.get('total_plays', 0):,}",
            f"- 新增粉丝：{s.get('total_followers_gained', 0):,}",
            "",
            "## 各平台数据",
        ]
        for p in report["by_platform"]:
            trend = f"（环比 {'+' if p.get('change_pct', 0)>=0 else ''}{p.get('change_pct', 0)}%）" if p.get("change_pct") is not None else ""
            lines.append(
                f"- **{p['platform'].upper()}**：{p.get('views',0)+p.get('plays',0):,} 曝光{trend}，"
                f"互动 {p.get('likes',0)+p.get('comments',0):,}"
            )
        if report.get("top_content"):
            lines += ["", "## 🔥 Top 内容"]
            for i, item in enumerate(report["top_content"][:5]):
                lines.append(f"{i+1}. {item['title']} — {item['total_reach']:,} 曝光")
        return "\n".join(lines)

    # ── 推送实现 ─────────────────────────────────────────
    async def _push_feishu(self, chat_id: str, card: dict) -> bool:
        try:
            token = await self._get_feishu_token()
            async with httpx.AsyncClient(base_url="https://open.feishu.cn", timeout=10.0) as client:
                resp = await client.post(
                    "/open-apis/im/v1/messages",
                    headers={"Authorization": f"Bearer {token}"},
                    params={"receive_id_type": "chat_id"},
                    json={"receive_id": chat_id, "msg_type": "interactive",
                          "content": json.dumps(card.get("card", card))},
                )
                resp.raise_for_status()
                return True
        except Exception as e:
            logger.error(f"飞书推送失败 {chat_id}: {e}")
            return False

    async def _push_dingtalk(self, report: dict) -> bool:
        try:
            md = report.get("markdown") or self._build_markdown(report)
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(
                    settings.DINGTALK_WEBHOOK_URL,
                    json={"msgtype": "markdown", "markdown": {"title": "运营周报", "text": md}},
                )
                resp.raise_for_status()
                return True
        except Exception as e:
            logger.error(f"钉钉推送失败: {e}")
            return False

    async def _get_feishu_token(self) -> str:
        async with httpx.AsyncClient(base_url="https://open.feishu.cn", timeout=10.0) as client:
            resp = await client.post(
                "/open-apis/auth/v3/tenant_access_token/internal",
                json={"app_id": settings.FEISHU_APP_ID, "app_secret": settings.FEISHU_APP_SECRET},
            )
            return resp.json().get("tenant_access_token", "")
