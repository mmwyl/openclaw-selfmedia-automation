# 🚀 OpenClaw 自媒体自动化运营平台 (MCP Server Edition)

> **生产级** · 多平台自媒体内容生产、发布、数据采集一体化平台。
> 本项目作为原生的 **MCP Server** 深度集成 OpenClaw，允许你通过任何支持 MCP 的智能体（如 Claude Desktop 或 OpenClaw Agent）下发指令，直接进行对话式的内容创作、排期发布、数据分析。

[![Python](https://img.shields.io/badge/Python-3.11+-blue.svg)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.111+-green.svg)](https://fastapi.tiangolo.com)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED.svg)](https://docker.com)
[![CI](https://img.shields.io/badge/CI-GitHub_Actions-2088FF.svg)](.github/workflows/ci.yml)
[![License](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

---

## 📋 目录

- [系统架构](#系统架构)
- [核心功能](#核心功能)
- [快速开始](#快速开始)
- [MCP 工具接入](#mcp-工具接入)
- [大模型配置](#大模型配置)
- [API 文档](#api-文档)
- [开发计划](#开发计划)

---

## 🏗️ 系统架构

```text
┌────────────────────────────────────────────────────────────────────────┐
│                          L1 用户交互层                                  │
│                支持 MCP 协议的客户端 (如 OpenClaw Agent)              │
└─────────────────────────────────┬──────────────────────────────────────┘
                                  │ MCP Tools (HTTP)
┌─────────────────────────────────▼──────────────────────────────────────┐
│                  L3 网关层 Gateway API（FastAPI · 本项目核心）            │
│                                                                        │
│  /content  /publish  /analytics  /trending  /reports                   │
│  /insights  /brand  /llm  /mcp                                         │
│                                                                        │
│  Celery Worker + Beat（定时任务：周报·告警·采集·发布重试）                 │
│  PostgreSQL（内容·发布任务·运营数据·LLM用量）                            │
│  Redis（任务队列·缓存）                                                  │
└──────┬────────────────────┬────────────────────┬───────────────────────┘
       │                    │                    │
┌──────▼──────┐     ┌───────▼────────┐   ┌───────▼─────────────────┐
│  AiToEarn   │     │MoneyPrinterPlus│   │MediaCrawler             │
│  (主控平台)  │     │  (视频生产线)    │   │(数据采集引擎)            │
│ ·多平台发布   │     │ ·生成脚本/配音  │   │ ·各类平台数据指标        │
│ ·AI创作/排期  │     │ ·批量混剪出片   │   │ ·用户评论及画像          │
└──────┬──────┘     └───────┬────────┘   └───────┬─────────────────┘
       │                    │                    │
┌──────▼────────────────────▼────────────────────▼───────────────────────┐
│                L5 存储与平台层（最终分发平台与数据源）                        │
│ 核心分发：公众号、知乎、抖音、B站、小红书、头条、百家号、视频号...              │
│ 长尾分发（Wechatsync配合）：搜狐号、网易号、企鹅号、CSDN 等                   │
└────────────────────────────────────────────────────────────────────────┘
```

## ✨ 核心功能

| 模块 | 功能 | 状态 |
|------|------|------|
| 🤖 **AI 内容生成** | 文章/脚本/图文，支持 Kimi·GLM·MiniMax·通义千问 | ✅ |
| 🎬 **视频自动化** | 借助 MoneyPrinterPlus 实现脚本→配音→混剪出片 | ✅ |
| 📤 **多平台发布** | 图文/视频基于 AiToEarn，长尾基于 Wechatsync，支持定时 | ✅ |
| 👀 **内容预览** | HTML实时预览/卡片预览/视频在线预览，确认后再发布 | ✅ |
| 📊 **运营数据** | MediaCrawler 定时采集，按周/月聚合，环比分析 | ✅ |
| 🔥 **智能选题** | AiToEarn Trend Radar + 历史爆款 + 评论词云三级推荐 | ✅ |
| 📈 **自动周报** | 每周一定时生成多平台数据对比及分析报告 | ✅ |
| 🔔 **异常告警** | 播放量骤降·账号 Cookie 失效·服务异常自动通知 | ✅ |
| 💡 **数据洞察** | 数据驱动内容：提取评论痛点，依据数据反哺下一周选题 | ✅ |
| 🎨 **品牌配置** | 运行时热更新品牌语气、Prompt 模板 | ✅ |
| 🔌 **MCP 接入** | 10 个 MCP Tools 供 OpenClaw Agent 调用（含生成/发布/分析等） | ✅ |

## 🌐 平台覆盖

基于开源项目的合理分工，平台覆盖及技术实现如下：

- **图文核心**：微信公众号、知乎、百家号、今日头条 *(via AiToEarn API + Wechatsync)*
- **图文长尾**：搜狐号、网易号、企鹅号、CSDN、开源中国 等 *(via Wechatsync 半自动)*
- **视频核心**：抖音、视频号、小红书、B站 *(via AiToEarn API)*
- **视频长尾**：今日头条（视频）、快手 *(via AiToEarn)*
- **混合平台**：小红书（图文+视频）*(AiToEarn + MPP 分别处理)*

---

## 🚀 快速开始

### 环境要求

- Docker & Docker Compose v2+
- 至少配置一个大模型 API Key（Kimi / GLM / MiniMax / 通义千问）

### 1. 克隆仓库

```bash
git clone https://github.com/mmwyl/openclaw-selfmedia-automation.git
cd openclaw-selfmedia-automation
```

### 2. 配置环境变量

```bash
cp .env.example .env
```

**最少需要填写：**

```env
# 数据库密码（自定义）
POSTGRES_PASSWORD=your_strong_password
REDIS_PASSWORD=your_redis_password
AITOEARN_MONGO_PASSWORD=your_mongo_password

# 应用密钥
APP_SECRET_KEY=$(openssl rand -hex 32)
AITOEARN_API_KEY=$(openssl rand -hex 16)

# 至少一个大模型 API Key
MOONSHOT_API_KEY=sk-xxx        # Kimi
# ZAI_API_KEY=xxx              # GLM
# MINIMAX_API_KEY=xxx          # MiniMax
# DASHSCOPE_API_KEY=xxx        # 通义千问

# 品牌信息
BRAND_NAME=你的品牌名
BRAND_PRODUCT_KEYWORDS=关键词1,关键词2
```

### 3. 启动服务

```bash
docker compose up -d
```

### 4. 验证

```bash
# API 文档（含所有接口说明）
open http://localhost:8000/docs

# AiToEarn 后台（绑定平台账号）
open http://localhost:3000

# Celery 任务监控
open http://localhost:5555
```

### 5. 验证大模型可用性

```bash
python scripts/test_llm_providers.py
```

---

## 🔌 MCP 工具接入

### Claude Desktop 配置

将以下内容添加到 `claude_desktop_config.json`：

```json
{
  "mcpServers": {
    "openclaw-selfmedia": {
      "command": "npx",
      "args": ["-y", "@modelcontextprotocol/server-fetch"],
      "env": {
        "MCP_SERVER_URL": "http://localhost:8000/api/v1/mcp"
      }
    }
  }
}
```

### 可用 MCP 工具（10 个）

| 工具 | 功能 |
|------|------|
| `create_content` | 生成内容，返回 content_id |
| `preview_content` | 查看内容状态和预览链接 |
| `revise_content` | 修改内容正文 |
| `publish_content` | 发布到指定平台（支持定时） |
| `get_publish_status` | 查询发布结果 |
| `get_analytics` | 获取运营数据（周/月） |
| `get_trending` | 获取热点选题推荐 |
| `generate_report` | 生成周报并推送 Bot |
| `search_comments` | 分析用户评论关键词 |
| `schedule_post` | 创建定时发布任务 |



---

## 🤖 大模型配置

支持 **17 个模型**，按内容类型自动路由，主模型失败自动 fallback。

| Provider | 环境变量 | 推荐场景 | 申请链接 |
|----------|----------|---------|---------|
| **Kimi** | `MOONSHOT_API_KEY` | 长文章、视频脚本 | [platform.moonshot.cn](https://platform.moonshot.cn) |
| **GLM** | `ZAI_API_KEY` | 深度推理、技术内容 | [z.ai](https://z.ai) |
| **MiniMax** | `MINIMAX_API_KEY` | 视频脚本（1M 上下文）| [platform.minimax.io](https://platform.minimax.io) |
| **通义千问** | `DASHSCOPE_API_KEY` | 批量生成（Flash 低价）| [bailian.console.aliyun.com](https://bailian.console.aliyun.com) |
| OpenAI | `OPENAI_API_KEY` | 备用 | — |
| Claude | `ANTHROPIC_API_KEY` | 备用 | — |

---

## 📡 API 文档

启动服务后访问：**http://localhost:8000/docs**

主要接口：

```
POST /api/v1/content/create         生成内容（异步）
GET  /api/v1/content/{id}           查询内容详情
GET  /api/v1/content/{id}/render    HTML 预览页
PUT  /api/v1/content/{id}           修改内容

POST /api/v1/publish/               发布内容
GET  /api/v1/publish/content/{id}   查询发布状态

GET  /api/v1/analytics/summary      运营数据汇总
GET  /api/v1/analytics/top-content  最热内容排行
POST /api/v1/analytics/ingest       写入采集数据

GET  /api/v1/trending/topics        热点选题推荐

POST /api/v1/reports/generate       生成报告

GET  /api/v1/llm/providers          所有大模型列表
GET  /api/v1/llm/providers/available 已配置的可用模型
POST /api/v1/llm/test               快速测试模型

GET  /api/v1/mcp/tools              MCP 工具列表
POST /api/v1/mcp/tools/call         调用 MCP 工具

POST /api/v1/insights/from-analytics 从历史数据生成选题
POST /api/v1/insights/from-comments  从评论生成优化建议
GET  /api/v1/insights/content-gaps   发现内容空白点

GET  /api/v1/brand/config           品牌配置
PUT  /api/v1/brand/config           更新品牌配置
POST /api/v1/brand/test-prompt      测试 Prompt 效果
```

---

## 📅 开发计划

- [x] **Sprint 1**：基础架构、Docker Compose、AiToEarn 部署
- [x] **Sprint 2**：ORM 模型（Content/PublishTask/Analytics/LLMLog）、Service 层、Celery 任务
- [x] **Sprint 3**：Gateway API 完整实现（10 个模块）、MCP Server（10 工具）、国内大模型集成（17 个模型）
- [x] **Sprint 4**：数据→选题闭环、自动报告生成、异常告警、品牌配置热更新、测试套件、CI/CD

---

## 📁 项目结构

```
openclaw-selfmedia-automation/
├── gateway/                    # 核心 Gateway API（FastAPI）
│   ├── app/
│   │   ├── api/v1/endpoints/   # 10 个业务模块
│   │   │   ├── content.py      # 内容生产
│   │   │   ├── publish.py      # 内容发布
│   │   │   ├── analytics.py    # 数据分析
│   │   │   ├── trending.py     # 热点选题
│   │   │   ├── reports.py      # 运营报告
│   │   │   ├── insights.py     # 数据洞察（Sprint 4）
│   │   │   ├── brand.py        # 品牌配置（Sprint 4）
│   │   │   ├── llm.py          # LLM 管理
│   │   │   └── mcp.py          # MCP 工具端点
│   │   ├── core/
│   │   │   ├── llm/            # LLM 路由层（providers/router/content_builder）
│   │   │   └── alert/          # 告警服务（Sprint 4）
│   │   ├── mcp/server.py       # MCP 工具实现（10 个工具）
│   │   ├── models/content.py   # 4 张 ORM 表
│   │   ├── services/           # 5 个 Service（内容/发布/分析/报告/选题）
│   │   └── tasks/              # 4 类 Celery 任务
│   ├── tests/                  # 单元/集成测试
│   ├── alembic/                # 数据库迁移
│   └── requirements.txt
├── crawler/tasks/scheduler.py  # MediaCrawler 采集调度
├── infra/                      # Nginx / PostgreSQL 配置
├── scripts/test_llm_providers.py
├── docker-compose.yml
└── .env.example
```

---

## 🤝 贡献指南

详见 [CONTRIBUTING.md](CONTRIBUTING.md)

## 📄 License

[MIT License](LICENSE)
