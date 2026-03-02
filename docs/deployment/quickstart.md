# OpenClaw 自媒体自动化运营平台 — 部署文档

## 快速开始（15 分钟上线）

### 前置要求
- Linux 服务器（建议 4C8G+，50GB+ 磁盘）
- Docker 20.10+ & Docker Compose 2.x
- 公网 IP（Bot Webhook 接收需要）
- 至少一个大模型 API Key（Kimi / GLM / 通义千问等）

---

### 第一步：拉取代码

```bash
git clone https://github.com/mmwyl/openclaw-selfmedia-automation.git
cd openclaw-selfmedia-automation
```

### 第二步：配置环境变量

```bash
cp .env.example .env
```

**必填项（最少配置）：**

```bash
# 生成随机密钥
APP_SECRET_KEY=$(openssl rand -hex 32)
AITOEARN_API_KEY=$(openssl rand -hex 16)

# 数据库密码（自定义）
POSTGRES_PASSWORD=YourStrongPassword123
REDIS_PASSWORD=YourRedisPassword123
AITOEARN_MONGO_PASSWORD=YourMongoPassword123

# 更新连接 URL（保持密码一致）
DATABASE_URL=postgresql+asyncpg://selfmedia:YourStrongPassword123@postgres:5432/selfmedia
REDIS_URL=redis://:YourRedisPassword123@redis:6379/0

# 至少一个大模型 API Key
MOONSHOT_API_KEY=sk-...        # Kimi
# ZAI_API_KEY=...              # GLM
# DASHSCOPE_API_KEY=...        # 通义千问
# MINIMAX_API_KEY=...          # MiniMax

# 品牌信息
BRAND_NAME=你的品牌名称
BRAND_TONE=专业、实用、亲切
```

### 第三步：启动服务

```bash
docker compose up -d

# 等待所有服务健康（约 2-3 分钟）
docker compose ps
```

预期输出（所有服务 healthy/running）：
```
NAME                STATUS
gateway             running (healthy)
postgres            running (healthy)
redis               running (healthy)
aitoearn-server     running
aitoearn-web        running
celery-worker       running
nginx               running
```

### 第四步：验证部署

```bash
# Gateway API 健康检查
curl http://localhost:8000/health
# 期望：{"status":"ok","version":"0.1.0"}

# 查看可用 LLM
curl http://localhost:8000/api/v1/llm/providers/available

# 测试内容生成
curl -X POST http://localhost:8000/api/v1/content/create \
  -H "Content-Type: application/json" \
  -d '{"topic":"自动化运营的5个关键场景","content_type":"article"}'
```

访问：
- **API 文档**：http://你的IP:8000/docs
- **AiToEarn 后台**：http://你的IP:3000
- **Celery 监控**：http://你的IP:5555

---

## 数据库迁移

```bash
# 进入 gateway 容器
docker compose exec gateway bash

# 执行迁移（首次部署）
alembic upgrade head

# 查看迁移状态
alembic current
```

---

## 配置 AiToEarn 平台账号

1. 访问 http://你的IP:3000 登录 AiToEarn 后台
2. 进入「渠道管理」→ 添加平台账号

| 平台 | 绑定方式 |
|------|---------|
| 微信公众号 | AppID + AppSecret |
| 抖音/小红书/B站 | 扫码登录 |
| 今日头条/百家号 | 账号密码 |
| 视频号 | 微信扫码 |

---

## 配置飞书 Bot（Sprint 3）

1. 访问 [飞书开放平台](https://open.feishu.cn) → 创建企业自建应用
2. 添加权限：`im:message:send_as_bot`、`im:message.p2p_msg:readonly`
3. 配置事件订阅 URL：`http://你的公网IP/webhook/feishu`
4. 将 App ID、App Secret 填入 `.env`：
   ```
   FEISHU_APP_ID=cli_xxxxxxxxxx
   FEISHU_APP_SECRET=xxxxxxxxxx
   FEISHU_REPORT_CHAT_IDS=oc_xxxxxxxxxx  # 推送周报的群 ID
   ```
5. 重启 Bot 服务：`docker compose restart feishu-bot`

---

## 配置钉钉 Bot（Sprint 3）

1. 钉钉群 → 智能群助手 → 添加机器人 → 自定义
2. 安全设置选「加签」，记录 Secret
3. 配置 Webhook URL：`http://你的公网IP/webhook/dingtalk`
4. 填入 `.env`：
   ```
   DINGTALK_WEBHOOK_URL=https://oapi.dingtalk.com/robot/send?access_token=xxx
   DINGTALK_SECRET=SEC_xxxxxxxxxx
   ```

---

## 数据采集（MediaCrawler）

MediaCrawler 需要平台 Cookie，配置后自动按周采集：

```bash
# 填入 .env
XHS_COOKIE=你的小红书Cookie
DOUYIN_COOKIE=你的抖音Cookie
BILIBILI_COOKIE=你的B站Cookie
```

手动触发采集（测试）：
```bash
curl -X POST http://localhost:8080/api/crawl \
  -d '{"platform":"xhs","period":"yesterday"}'
```

---

## 告警配置（Sprint 4）

当任意平台曝光量环比下跌超过阈值时自动告警：

```bash
# 告警阈值（百分比），默认 30%
ALERT_DROP_THRESHOLD=30

# 确保飞书/钉钉已配置（告警走同一渠道）
```

---

## 品牌 Prompt 精调（Sprint 4）

通过 API 实时调整 AI 创作风格，无需重启：

```bash
# 查看当前配置
GET /api/v1/brand/config

# 更新品牌语气
PUT /api/v1/brand/config
{"brand_tone": "活泼、年轻化、口语化，面向Z世代"}

# 覆盖文章 Prompt 模板
PUT /api/v1/brand/prompt-templates/article
{"system_prompt": "你是...（自定义模板）"}

# 快速测试效果
POST /api/v1/brand/test-prompt
{"topic": "测试主题", "content_type": "article"}
```

---

## 常见问题

**Q: Gateway 启动失败，提示数据库连接错误**
```bash
# 检查 postgres 是否健康
docker compose logs postgres
# 确认 DATABASE_URL 中密码与 POSTGRES_PASSWORD 一致
```

**Q: AiToEarn 发布失败**
```bash
# 查看 gateway 日志
docker compose logs gateway --tail=100
# 确认 AITOEARN_API_KEY 与 aitoearn-server 的 INTERNAL_TOKEN 一致
```

**Q: 飞书 Bot 不响应**
```bash
# 检查 feishu-bot 日志
docker compose logs feishu-bot
# 确认公网能访问 http://你的IP/webhook/feishu
curl -X POST http://你的IP/webhook/feishu -d '{"type":"url_verification","challenge":"test"}'
```

**Q: LLM 调用失败**
```bash
# 测试 API Key
python scripts/test_llm_providers.py
# 检查网络（部分服务器需要代理访问国际模型）
```
