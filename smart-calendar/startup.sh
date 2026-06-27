#!/bin/bash
# 智能日程管家 — 开机自启脚本
# 放在 ~/ 下，通过 Windows 任务计划程序调起

echo "[$(date)] 启动智能日程管家..."

# 1. 等 Docker 就绪
for i in $(seq 1 30); do
  if docker info > /dev/null 2>&1; then break; fi
  echo "  等待 Docker... ($i)"
  sleep 2
done

# 2. 启动项目容器
cd /home/zhouziheng/ai_project/smart-calendar
docker compose up -d
echo "  容器已启动"

# 3. 启动 Tailscale（如果还没跑）
if ! pgrep -x tailscaled > /dev/null; then
  sudo nohup tailscaled > /tmp/tailscaled.log 2>&1 &
  sleep 3
  echo "  Tailscale 已启动"
fi

# 4. 暴露 8000 端口（如果还没暴露）
if ! tailscale funnel status 2>/dev/null | grep -q "8000"; then
  sudo tailscale funnel --bg --https=443 http://localhost:8000
  echo "  Funnel 已启用"
fi

echo "[$(date)] 启动完成。手机访问 https://你的节点名.tailnet-name.ts.net"
