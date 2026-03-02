"""
飞书 Bot 独立服务
接收飞书事件订阅推送，转发到 Gateway 处理
"""
import hashlib
import hmac
import json
import logging
import os
import base64
import time
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

GATEWAY_URL     = os.getenv("GATEWAY_URL", "http://gateway:8000")
ENCRYPT_KEY     = os.getenv("FEISHU_ENCRYPT_KEY", "")
VERIFY_TOKEN    = os.getenv("FEISHU_VERIFICATION_TOKEN", "")
APP_ID          = os.getenv("FEISHU_APP_ID", "")
APP_SECRET      = os.getenv("FEISHU_APP_SECRET", "")

_token_cache: dict = {"token": "", "expires": 0}


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.client = httpx.AsyncClient(base_url=GATEWAY_URL, timeout=30.0)
    logger.info(f"飞书 Bot 启动，Gateway: {GATEWAY_URL}")
    yield
    await app.state.client.aclose()


app = FastAPI(title="飞书 Bot", lifespan=lifespan)


@app.get("/health")
def health():
    return {"status": "ok", "service": "feishu-bot"}


@app.post("/webhook/feishu")
async def feishu_event(request: Request):
    """接收飞书事件推送"""
    raw = await request.body()
    body = json.loads(raw)

    # 解密（如果配置了 Encrypt Key）
    if ENCRYPT_KEY and "encrypt" in body:
        body = _decrypt_feishu(body["encrypt"])

    # URL 验证握手（首次配置时飞书会发此请求）
    if body.get("type") == "url_verification":
        challenge = body.get("challenge", "")
        logger.info("飞书 URL 验证握手")
        return {"challenge": challenge}

    # Token 校验
    header = body.get("header", {})
    if VERIFY_TOKEN and header.get("token") != VERIFY_TOKEN:
        raise HTTPException(status_code=401, detail="token mismatch")

    # 忽略 Bot 自己发的消息，避免死循环
    event = body.get("event", {})
    sender = event.get("sender", {})
    if sender.get("sender_type") == "app":
        return {"code": 0}

    # 转发到 Gateway webhook 处理
    try:
        resp = await request.app.state.client.post(
            "/api/v1/webhooks/feishu", json=body
        )
        resp.raise_for_status()
    except Exception as e:
        logger.error(f"转发到 Gateway 失败: {e}")
        # 不返回错误，避免飞书重试风暴

    return {"code": 0}


@app.post("/webhook/feishu/card")
async def feishu_card_action(request: Request):
    """飞书卡片交互回调（按钮点击等）"""
    body = await request.json()
    action = body.get("action", {})
    tag    = action.get("tag", "")
    value  = action.get("value", {})
    logger.info(f"卡片交互: tag={tag} value={value}")

    # 转发到 Gateway 处理
    try:
        await request.app.state.client.post(
            "/api/v1/webhooks/feishu/card", json=body
        )
    except Exception as e:
        logger.error(f"卡片回调转发失败: {e}")

    return {"toast": {"type": "success", "content": "操作已处理"}}


def _decrypt_feishu(encrypted: str) -> dict:
    """AES-256-CBC 解密飞书消息体"""
    try:
        key = hashlib.sha256(ENCRYPT_KEY.encode()).digest()
        encrypted_bytes = base64.b64decode(encrypted)
        iv  = encrypted_bytes[:16]
        content = encrypted_bytes[16:]
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
        from cryptography.hazmat.backends import default_backend
        cipher = Cipher(algorithms.AES(key), modes.CBC(iv), backend=default_backend())
        decryptor = cipher.decryptor()
        decrypted = decryptor.update(content) + decryptor.finalize()
        # 去掉 PKCS7 padding
        pad_len = decrypted[-1]
        return json.loads(decrypted[:-pad_len].decode())
    except ImportError:
        # cryptography 未安装时跳过解密
        logger.warning("cryptography 未安装，跳过飞书消息解密")
        return {}
    except Exception as e:
        logger.error(f"飞书消息解密失败: {e}")
        return {}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8100)
