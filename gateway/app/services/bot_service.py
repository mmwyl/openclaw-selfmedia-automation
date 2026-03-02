"""
Bot 消息处理服务 — 完整实现
真实调用 Gateway 内部 API，支持飞书/钉钉双渠道
"""
import json
import logging
import re
import uuid
from typing import Any, Dict, List, Optional

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

INTENT_PATTERNS = {
    "get_analytics":  [r"数据", r"播放量", r"阅读量", r"上(周|月)", r"统计", r"运营.*情况", r"表现如何", r"涨粉"],
    "create_content": [r"帮我写", r"生成.*文章", r"写.*稿", r"创作", r"生成.*脚本", r"做.*内容", r"写一篇"],
    "publish_content":[r"发布", r"发到", r"推送到", r"同步到", r"发出去"],
    "get_trending":   [r"热点", r"选题", r"推荐.*话题", r"最近.*流行", r"爆款", r"什么内容好"],
    "generate_report":[r"周报", r"月报", r"报告", r"总结", r"汇报"],
    "check_publish":  [r"发布.*状态", r"发出去了吗", r"发布结果", r"是否发布"],
    "list_content":   [r"我的内容", r"最近生成", r"内容列表"],
}

PLATFORM_ALIASES = {
    "公众号": "wechat", "微信": "wechat",
    "知乎": "zhihu",
    "抖音": "douyin",
    "b站": "bilibili", "B站": "bilibili", "哔哩哔哩": "bilibili",
    "小红书": "xiaohongshu",
    "头条": "toutiao", "今日头条": "toutiao",
    "百家号": "baijiahao",
    "视频号": "shipinhao",
    "快手": "kuaishou",
    "全部": "all", "所有": "all",
    "全平台": "all",
}


class BotService:
    """飞书/钉钉 Bot 消息处理，真实调用 Gateway 内部 API"""

    def __init__(self):
        # 调用自身 Gateway（容器内部地址）
        self._gw = httpx.AsyncClient(
            base_url="http://gateway:8000/api/v1",
            timeout=httpx.Timeout(90.0, connect=5.0),
        )
        self._feishu = httpx.AsyncClient(
            base_url="https://open.feishu.cn",
            timeout=10.0,
        )
        self._feishu_token_cache: Optional[str] = None

    # ═══════════════════════════════════════════════════
    # 消息入口
    # ═══════════════════════════════════════════════════

    async def handle_feishu_message(self, body: Dict[str, Any]) -> None:
        try:
            event = body.get("event", {})
            msg   = event.get("message", {})
            sender = event.get("sender", {})
            chat_id  = msg.get("chat_id", "")
            open_id  = sender.get("sender_id", {}).get("open_id", "")

            if msg.get("msg_type") != "text":
                return
            text = json.loads(msg.get("content", "{}")).get("text", "").strip()
            if not text:
                return

            await self._process(text, reply_target=chat_id or open_id, source="feishu")
        except Exception as e:
            logger.error(f"处理飞书消息失败: {e}", exc_info=True)

    async def handle_dingtalk_message(self, body: Dict[str, Any]) -> None:
        try:
            text    = body.get("text", {}).get("content", "").strip()
            webhook = body.get("sessionWebhook", "")
            if not text:
                return
            await self._process(text, reply_target=webhook, source="dingtalk")
        except Exception as e:
            logger.error(f"处理钉钉消息失败: {e}", exc_info=True)

    # ═══════════════════════════════════════════════════
    # 核心路由
    # ═══════════════════════════════════════════════════

    async def _process(self, text: str, reply_target: str, source: str) -> None:
        intent = self._detect_intent(text)
        logger.info(f"[{source}] intent={intent} text={text[:60]}")

        try:
            if intent == "get_analytics":
                reply = await self._handle_analytics(text)

            elif intent == "get_trending":
                reply = await self._handle_trending()

            elif intent == "generate_report":
                reply = await self._handle_report(reply_target, source)

            elif intent == "create_content":
                reply = await self._handle_create(text, reply_target, source)

            elif intent == "publish_content":
                reply = await self._handle_publish(text)

            elif intent == "check_publish":
                reply = await self._handle_check_publish(text)

            else:
                reply = self._help_text()

        except Exception as e:
            logger.error(f"处理意图 {intent} 失败: {e}", exc_info=True)
            reply = f"⚠️ 处理请求时出错：{str(e)[:100]}\n请稍后重试或联系管理员"

        await self._reply(reply_target, reply, source)

    # ═══════════════════════════════════════════════════
    # 各意图处理
    # ═══════════════════════════════════════════════════

    async def _handle_analytics(self, text: str) -> str:
        period = "last_week" if any(w in text for w in ["上周", "本周", "这周"]) else \
                 "last_month" if any(w in text for w in ["上月", "本月", "这月"]) else "last_week"
        label  = {"last_week": "上周", "last_month": "上月"}.get(period, "近期")

        try:
            resp = await self._gw.get("/analytics/summary", params={"period": period})
            resp.raise_for_status()
            data = resp.json()
        except Exception as e:
            logger.warning(f"获取数据失败: {e}")
            return f"⚠️ 暂时无法获取数据（{e}），请确认 MediaCrawler 已采集数据"

        s = data.get("summary", {})
        platforms = data.get("by_platform", [])

        lines = [
            f"📊 **{label}运营数据汇总**",
            f"总曝光：**{s.get('total_views',0):,}**  |  总播放：**{s.get('total_plays',0):,}**  |  新增粉丝：**{s.get('total_followers_gained',0):,}**",
            "─────────────────────",
        ]
        icons = {"wechat":"📱","douyin":"🎬","bilibili":"📺","xiaohongshu":"📕",
                 "zhihu":"💡","toutiao":"📰","shipinhao":"📹","kuaishou":"⚡"}
        for p in platforms:
            icon = icons.get(p["platform"], "🔹")
            reach = p.get("views", 0) + p.get("plays", 0)
            trend = f" ({'↑' if (p.get('change_pct') or 0) >= 0 else '↓'}{abs(p.get('change_pct') or 0):.1f}%)" \
                    if p.get("change_pct") is not None else ""
            lines.append(
                f"{icon} **{p['platform'].upper()}**：{reach:,}{trend}  互动 {p.get('likes',0)+p.get('comments',0):,}  收藏 {p.get('favorites',0):,}"
            )

        # Top 内容
        top = data.get("top_content") or []
        if top:
            lines += ["─────────────────────", "🔥 **最热内容**"]
            for i, item in enumerate(top[:3], 1):
                lines.append(f"{i}. {item.get('title','?')} — {item.get('total_reach',0):,} 曝光")

        return "\n".join(lines)

    async def _handle_trending(self) -> str:
        try:
            resp = await self._gw.get("/trending/topics", params={"count": 8})
            resp.raise_for_status()
            data = resp.json()
            topics = data.get("topics", [])
        except Exception as e:
            logger.warning(f"获取热点失败: {e}")
            return "⚠️ 暂时无法获取热点数据，请稍后重试"

        if not topics:
            return "🔍 暂无热点数据，请先配置 AiToEarn Trend Radar 数据源"

        lines = ["🔥 **本周推荐选题**", "─────────────────────"]
        for i, t in enumerate(topics[:6], 1):
            lines.append(f"{i}. **{t.get('title','?')}**")
            if t.get("reason"):
                lines.append(f"   ↳ {t['reason']}")
            if t.get("suggested_angle"):
                lines.append(f"   💡 建议角度：{t['suggested_angle']}")
        lines.append("─────────────────────")
        lines.append("💬 回复「帮我写《选题名称》」可直接生成对应内容")
        return "\n".join(lines)

    async def _handle_report(self, reply_target: str, source: str) -> str:
        """异步生成并推送报告"""
        try:
            # 先告知用户开始生成
            gen_resp = await self._gw.post("/reports/generate", json={"period": "last_week", "format": "feishu_card"})
            gen_resp.raise_for_status()
            report_id = gen_resp.json().get("report_id", "")
            # 触发推送
            await self._gw.post(f"/reports/push", params={"report_id": report_id, "target": source})
            return "📈 报告生成中，稍后将推送到本群 ✅"
        except Exception as e:
            return f"⚠️ 报告生成失败：{str(e)[:80]}"

    async def _handle_create(self, text: str, reply_target: str, source: str) -> str:
        topic = self._extract_topic(text)
        if not topic:
            return "请告诉我内容主题，例如：\n「帮我写一篇《XX产品功能介绍》」\n「生成抖音脚本：低代码工具对比」"

        # 判断内容类型
        content_type = "article"
        if any(w in text for w in ["脚本", "视频", "抖音", "b站", "B站", "视频号"]):
            content_type = "video_script"
        elif any(w in text for w in ["小红书", "种草", "笔记"]):
            content_type = "xhs_post"

        try:
            resp = await self._gw.post("/content/create", json={
                "topic": topic,
                "content_type": content_type,
                "brand_tone": "professional",
            })
            resp.raise_for_status()
            data = resp.json()
            content_id = data.get("content_id", "")
            return (
                f"✅ 已开始生成：**《{topic}》**\n"
                f"类型：{content_type}  |  内容ID：`{content_id}`\n\n"
                f"生成完成后访问预览：\n`GET /api/v1/content/{content_id}/render`\n\n"
                f"确认内容后回复：「发布 {content_id} 到[平台]」"
            )
        except Exception as e:
            return f"⚠️ 创建内容失败：{str(e)[:80]}"

    async def _handle_publish(self, text: str) -> str:
        # 提取 content_id（UUID 格式）
        m = re.search(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", text, re.I)
        if not m:
            return (
                "请提供内容 ID，格式：\n"
                "「发布 xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx 到公众号」\n\n"
                "内容 ID 在生成内容时会返回"
            )
        content_id = m.group(0)

        # 提取平台
        platforms = []
        for alias, code in PLATFORM_ALIASES.items():
            if alias in text:
                if code == "all":
                    platforms = ["all"]
                    break
                if code not in platforms:
                    platforms.append(code)
        if not platforms:
            platforms = ["wechat"]

        try:
            resp = await self._gw.post("/publish/", json={
                "content_id": content_id,
                "platforms": platforms,
            })
            resp.raise_for_status()
            data = resp.json()
            plat_str = "、".join(platforms)
            return (
                f"📤 已提交发布任务！\n"
                f"内容：`{content_id}`\n"
                f"目标平台：{plat_str}\n"
                f"任务数：{data.get('message','')}\n\n"
                f"可回复「发布状态 {content_id}」查询结果"
            )
        except Exception as e:
            return f"⚠️ 发布失败：{str(e)[:80]}"

    async def _handle_check_publish(self, text: str) -> str:
        m = re.search(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", text, re.I)
        if not m:
            return "请提供内容 ID 来查询发布状态"
        content_id = m.group(0)
        try:
            resp = await self._gw.get(f"/publish/content/{content_id}")
            resp.raise_for_status()
            data = resp.json()
            tasks = data.get("tasks", [])
            if not tasks:
                return f"内容 `{content_id}` 尚未创建发布任务"
            lines = [f"📋 **发布状态** — `{content_id[:8]}...`"]
            status_icons = {"success":"✅","failed":"❌","publishing":"⏳","pending":"🕐","pending_manual":"👆"}
            for t in tasks:
                icon = status_icons.get(t["status"], "❓")
                url  = f"\n   🔗 {t['platform_post_url']}" if t.get("platform_post_url") else ""
                lines.append(f"{icon} {t['platform'].upper()}：{t['status']}{url}")
            return "\n".join(lines)
        except Exception as e:
            return f"⚠️ 查询失败：{str(e)[:80]}"

    # ═══════════════════════════════════════════════════
    # 工具方法
    # ═══════════════════════════════════════════════════

    def _detect_intent(self, text: str) -> str:
        for intent, patterns in INTENT_PATTERNS.items():
            for p in patterns:
                if re.search(p, text):
                    return intent
        return "unknown"

    def _extract_topic(self, text: str) -> Optional[str]:
        for pat in [r"[《「【](.+?)[》」】]", r"[：:]\s*(.+?)$", r"关于(.+?)(?:的|，|。|$)"]:
            m = re.search(pat, text)
            if m:
                return m.group(1).strip()
        # 去掉动词前缀后剩余内容
        cleaned = re.sub(r"^(帮我写|生成|写|创作|做)\s*(一篇|一个|一条)?\s*", "", text).strip()
        return cleaned if len(cleaned) >= 3 else None

    def _help_text(self) -> str:
        return (
            "👋 **自媒体运营助手**\n\n"
            "📊 **查数据**\n「上周各平台数据」「小红书本月数据」\n\n"
            "✍️ **生成内容**\n「帮我写一篇《XX产品功能介绍》」\n「生成抖音脚本：低代码工具对比」\n\n"
            "📤 **发布内容**\n「发布 [内容ID] 到公众号和知乎」\n\n"
            "🔥 **找热点选题**\n「最近有什么热点选题」\n\n"
            "📈 **生成报告**\n「生成上周运营周报」\n\n"
            "📋 **查发布状态**\n「发布状态 [内容ID]」"
        )

    # ═══════════════════════════════════════════════════
    # 发送消息
    # ═══════════════════════════════════════════════════

    async def _reply(self, target: str, text: str, source: str) -> None:
        if source == "feishu":
            await self._send_feishu(target, text)
        elif source == "dingtalk":
            await self._send_dingtalk(target, text)

    async def _send_feishu(self, chat_id: str, text: str) -> None:
        try:
            token = await self._get_feishu_token()
            await self._feishu.post(
                "/open-apis/im/v1/messages",
                headers={"Authorization": f"Bearer {token}"},
                params={"receive_id_type": "chat_id"},
                json={
                    "receive_id": chat_id,
                    "msg_type": "interactive",
                    "content": json.dumps({
                        "config": {"wide_screen_mode": True},
                        "elements": [{"tag": "div", "text": {"tag": "lark_md", "content": text}}],
                    }),
                },
            )
        except Exception as e:
            logger.error(f"飞书发送失败: {e}")

    async def _send_dingtalk(self, webhook_url: str, text: str) -> None:
        try:
            async with httpx.AsyncClient(timeout=10.0) as c:
                await c.post(webhook_url, json={
                    "msgtype": "markdown",
                    "markdown": {"title": "运营助手", "text": text},
                })
        except Exception as e:
            logger.error(f"钉钉发送失败: {e}")

    async def _get_feishu_token(self) -> str:
        if self._feishu_token_cache:
            return self._feishu_token_cache
        resp = await self._feishu.post(
            "/open-apis/auth/v3/tenant_access_token/internal",
            json={"app_id": settings.FEISHU_APP_ID, "app_secret": settings.FEISHU_APP_SECRET},
        )
        token = resp.json().get("tenant_access_token", "")
        self._feishu_token_cache = token
        return token

    async def close(self):
        await self._gw.aclose()
        await self._feishu.aclose()
