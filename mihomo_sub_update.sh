#!/usr/bin/env bash
"""
mihomo 订阅每日自动更新脚本
============================
从机场订阅 URL 下载最新配置 → 校验有效性 → 备份 → 替换 → 语法校验 → 重启
→ 健康检测选节点。任一步失败自动回滚到上一份可用配置。

安全: 订阅 URL 不硬编码在脚本里，从环境变量 SUB_URL 读取(或 .env 文件)，
      避免公开仓库泄露机场订阅链接。

配置方式(环境变量):
    SUB_URL            订阅 URL(必填，也可写在 .env 文件)
    MIHOMO_CONFIG      mihomo 配置文件路径，默认 /etc/mihomo/config.yaml
    MIHOMO_TEST_URL    健康检测测速目标(传给 health_check 脚本)

用法:
    SUB_URL="https://your-airport.example/sub" ./mihomo_sub_update.sh
    # 或创建 .env 文件后直接运行
    # cron 每天运行一次:
    # 30 4 * * * /path/to/mihomo_sub_update.sh
"""
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# 加载 .env（若存在，可放 SUB_URL 等变量）
if [ -f "$SCRIPT_DIR/.env" ]; then
    set -a; source "$SCRIPT_DIR/.env"; set +a
fi

: "${SUB_URL:?❌ 未设置 SUB_URL 环境变量，请在 .env 中填写机场订阅链接}"
CONFIG="${MIHOMO_CONFIG:-/etc/mihomo/config.yaml}"
BACKUP="${CONFIG}.bak"
TMP="/tmp/mihomo_sub_new.yaml"
LOG="/var/log/mihomo_sub_update.log"
HEALTH_CHECK="${SCRIPT_DIR}/mihomo_health_check.py"

log() { echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*" >> "$LOG"; }

log "===== 开始更新订阅 ====="

# 1. 下载新配置
if ! curl -sL -A "clash-verge/v2.0.0" -o "$TMP" --max-time 60 "$SUB_URL"; then
    log "❌ 下载失败，中止"
    exit 1
fi
SIZE=$(stat -c%s "$TMP" 2>/dev/null || echo 0)
log "下载完成: ${SIZE}B"
if [ "$SIZE" -lt 5000 ]; then
    log "❌ 文件过小(${SIZE}B)，疑似失败，中止"
    exit 1
fi

# 2. 校验 yaml 有效性 + 节点存在
if ! python3 - "$TMP" <<'PYEOF' >> "$LOG" 2>&1
import sys, yaml
d = yaml.safe_load(open(sys.argv[1]))
proxies = d.get('proxies', [])
if not proxies:
    print('❌ yaml 无节点，中止')
    sys.exit(1)
print(f'✅ yaml 有效，{len(proxies)} 个节点')
PYEOF
then
    log "❌ yaml 校验失败"
    exit 1
fi

# 3. 备份当前配置
cp "$CONFIG" "$BACKUP"
log "已备份当前配置 → ${BACKUP}"

# 4. 替换配置
cp "$TMP" "$CONFIG"
chmod 644 "$CONFIG"

# 5. 语法校验
if ! mihomo -t -d "$(dirname "$CONFIG")" > /tmp/mihomo_test.log 2>&1; then
    log "❌ 语法校验失败，回滚"
    tail -5 /tmp/mihomo_test.log >> "$LOG"
    cp "$BACKUP" "$CONFIG"
    exit 1
fi
log "✅ 语法校验通过"

# 6. 重启 mihomo
if ! systemctl restart mihomo 2>/dev/null; then
    # 非 systemd 环境回退：直接重启进程
    pkill -x mihomo || true
    sleep 1
    nohup mihomo -d "$(dirname "$CONFIG")" > /dev/null 2>&1 &
fi
sleep 8
if ! systemctl is-active mihomo > /dev/null 2>&1 && ! pgrep -x mihomo > /dev/null; then
    log "❌ mihomo 重启失败，回滚"
    cp "$BACKUP" "$CONFIG"
    systemctl restart mihomo 2>/dev/null || true
    exit 1
fi
log "✅ mihomo 重启成功"

# 7. 健康检测选节点
sleep 3
if [ -x "$HEALTH_CHECK" ]; then
    "$HEALTH_CHECK" >> "$LOG" 2>&1 || true
fi

log "✅ 订阅更新完成"
