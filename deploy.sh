#!/usr/bin/env bash
# OpenClaw 极简集成一键部署脚本
set -e

echo "🚀 开始按照 OpenClaw 极简集成方案初始化自媒体运营工作流..."

# 1. 检查环境变量
if [ ! -f .env ]; then
  echo "⚠️ 找不到 .env 文件，正在从 .env.example 复制..."
  cp .env.example .env
  echo "请在部署后记得修改 .env 文件填入大模型使用的 API Key！"
  sleep 2
fi

# 2. 启动基础环境容器（移除了 Celery 和 Redis 后的极简版本）
echo "📦 正在使用 docker-compose 启动网关底座与能力层服务..."
docker compose up -d
echo "⏳ 等待主要服务初始化..."
sleep 10

# 3. 检查并安装 OpenClaw
if ! command -v openclaw &> /dev/null
then
    echo "⚠️ 未安装 openclaw，正在通过 npm 尝试安装最新版 (需要 Node 环境)..."
    npm install -g openclaw || echo "如果由于权限等问题出错，请手动运行 \`npm install -g openclaw\`"
else
    echo "✅ 检测到系统中已安装 openclaw: $(npx openclaw --version)"
fi

# 4. 配置 Claude / OpenClaw MCP 环境 (此步骤模拟用户人工添加 mcpServer 配置，或提醒用户)
echo "--------------------------------------------------------"
echo "✅ 第 1 步完成：容器后台已启动！"
echo "🔗 接下来，我们需要通过 openclaw 注入原生的定时任务。"
echo ""

# 5. 向 OpenClaw 注册原生的 Cron 定时任务
echo "📅 正在向 OpenClaw 注入【极简版周报/数据分析】定时任务..."

# 将 Gateway 内部定时周报改版为 MCP 触发
# 使用 "isolated" 会话以免打扰主工作流
npx openclaw cron add \
  --name "自媒体数据周报" \
  --cron "0 9 * * 1" \
  --session isolated \
  --message "调用获取运营数据和分析评论的工具，生成一份本周的自媒体运营分析周报。" || echo "⚠️ 注入周报任务失败，可能是由于 OpenClaw 后台未启动。您可以稍后手动添加。"

# 可选：定时抓取任务
npx openclaw cron add \
  --name "数据采集任务" \
  --cron "0 8 * * *"\
  --session isolated \
  --message "静默调用相关 MCP 工具确保今天的最新阅读/播放数据被采集到数据库中待用。" || echo "⚠️ 注入数据采集任务失败，可能是由于 OpenClaw 后台未启动。您可以稍后手动添加。"

echo "--------------------------------------------------------"
echo "🎉 部署完成！"
echo "您现在可以通过终端直接与平台大脑交互了："
echo "建议执行命令：npx openclaw，进入对话后尝试说："
echo "👉 『帮我用 Kimi 写一篇关于 AI 自动化的文章，生成图文后排期明天早上发布到微信公众号和知乎。』"
echo "--------------------------------------------------------"
