"""
Bot Webhook 回调端点 — 完整实现（含真实签名验证）
POST /api/v1/webhooks/feishu    飞书消息回调
POST /api/v1/webhooks/dingtalk  钉钉消息回调
POST /api/v1/webhooks/feishu/card 飞书卡片交互回调
"""
import base64
import hashlib
import hmac
import json
import logging
import time
from typing import Any, Dict

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from fastapi.responses import JSONResponse

from app.core.config import settings
from app.services.bot_service import BotService

logger = logging.getLogger(__name__)
router = APIRouter()


# ─────────────────────────────────────────────────────────
# 飞书 Webhook
# ─────────────────────────────────────────────────────────
@router.post("/feishu", include_in_schema=False, summary="飞书 Bot 回调")
async def feishu_webhook(request: Request, background_tasks: BackgroundTasks):
    raw  = await request.body()
    body: Dict[str, Any] = json.loads(raw)

    # 1. 解密（Encrypt Key 模式）
    if settings.FEISHU_ENCRYPT_KEY and "encrypt" in body:
        try:
            body = _decrypt_feishu(body["encrypt"], settings.FEISHU_ENCRYPT_KEY)
        except Exception as e:
            logger.error(f"飞书消息解密失败: {e}")
            raise HTTPException(status_code=400, detail="解密失败")

    # 2. URL 验证握手
    if body.get("type") == "url_verification":
        logger.info("飞书 URL 验证握手")
        return {"challenge": body.get("challenge", "")}

    # 3. Token 校验（v2 事件）
    header = body.get("header", {})
    token  = header.get("token", "")
    if settings.FEISHU_VERIFICATION_TOKEN and token != settings.FEISHU_VERIFICATION_TOKEN:
        logger.warning(f"飞书 token 校验失败: {token!r}")
        raise HTTPException(status_code=401, detail="token 校验失败")

    # 4. 忽略 Bot 自己发出的消息（防循环）
    event  = body.get("event", {})
    sender = event.get("sender", {})
    if sender.get("sender_type") == "app":
        return {"code": 0}

    # 5. 后台处理（不阻塞 webhook 响应）
    service = BotService()
    background_tasks.add_task(service.handle_feishu_message, body)
    return {"code": 0}


@router.post("/feishu/card", include_in_schema=False, summary="飞书卡片交互回调")
async def feishu_card(request: Request, background_tasks: BackgroundTasks):
    body   = await request.json()
    action = body.get("action", {})
    tag    = action.get("tag", "")
    value  = action.get("value", {})
    logger.info(f"飞书卡片交互: tag={tag} value={value}")

    # 根据 tag 路由动作（可扩展）
    if tag == "create_content":
        topic = value.get("topic", "")
        if topic:
            service = BotService()
            open_id = body.get("open_id", "")
            background_tasks.add_task(
                service._handle_create, f"帮我写《{topic}》", open_id, "feishu"
            )
    return {"toast": {"type": "success", "content": "已收到，处理中..."}}


# ─────────────────────────────────────────────────────────
# 钉钉 Webhook
# ─────────────────────────────────────────────────────────
@router.post("/dingtalk", include_in_schema=False, summary="钉钉 Bot 回调")
async def dingtalk_webhook(request: Request, background_tasks: BackgroundTasks):
    # 签名验证
    if settings.DINGTALK_SECRET:
        if not _verify_dingtalk(request):
            raise HTTPException(status_code=401, detail="钉钉签名验证失败")

    body = await request.json()

    # 钉钉只支持文本消息
    if body.get("msgtype") != "text":
        return JSONResponse({"msgtype": "text", "text": {"content": "暂时只支持文本消息"}})

    service = BotService()
    background_tasks.add_task(service.handle_dingtalk_message, body)
    # 钉钉要求立即返回，实际回复通过 sessionWebhook 异步发出
    return JSONResponse({"msgtype": "text", "text": {"content": "处理中..."}})


# ─────────────────────────────────────────────────────────
# 签名工具
# ─────────────────────────────────────────────────────────
def _decrypt_feishu(encrypted: str, encrypt_key: str) -> Dict[str, Any]:
    """AES-256-CBC 解密飞书消息体"""
    try:
        from cryptography.hazmat.backends import default_backend
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    except ImportError:
        raise RuntimeError("请安装 cryptography: pip install cryptography")

    key              = hashlib.sha256(encrypt_key.encode()).digest()
    encrypted_bytes  = base64.b64decode(encrypted)
    iv, content      = encrypted_bytes[:16], encrypted_bytes[16:]
    cipher           = Cipher(algorithms.AES(key), modes.CBC(iv), backend=default_backend())
    decryptor        = cipher.decryptor()
    decrypted        = decryptor.update(content) + decryptor.finalize()
    pad_len          = decrypted[-1]
    return json.loads(decrypted[:-pad_len].decode("utf-8"))


def _verify_dingtalk(request: Request) -> bool:
    """验证钉钉 HMAC-SHA256 签名"""
    timestamp = request.headers.get("timestamp", "")
    sign      = request.headers.get("sign", "")
    if not timestamp or not sign:
        return False
    # 时间窗口：±60s，防重放
    try:
        ts = int(timestamp)
        if abs(time.time() * 1000 - ts) > 60_000:
            logger.warning("钉钉时间戳超窗口")
            return False
    except ValueError:
        return False

    string_to_sign = f"{timestamp}\n{settings.DINGTALK_SECRET}".encode("utf-8")
    hmac_code      = hmac.new(
        settings.DINGTALK_SECRET.encode("utf-8"),
        string_to_sign,
        digestmod=hashlib.sha256,
    ).digest()
    expected = base64.b64encode(hmac_code).decode("utf-8")
    return expected == sign
