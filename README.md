# mihomo-auto-switch

mihomo / Clash Meta 代理节点的**健康检测 + 自动切换 + 订阅每日更新**工具集。

机场订阅的节点经常会失效（部分节点对特定目标不可达、机场注入的 banner 假节点被选中），导致代理全部流量失败。这套脚本解决三个问题：

1. **自动检测**：定时检测当前选中节点到测速目标的连通性
2. **自动切换**：当前节点挂了自动测速全部节点，切换到延迟最低的可用真实节点（自动跳过机场的 banner 假节点）
3. **订阅更新**：每天自动拉取最新订阅，校验后无缝替换，失败自动回滚

## 文件

| 文件 | 说明 |
|---|---|
| `mihomo_health_check.py` | 节点健康检测 + 自动切换（纯 Python 3 标准库） |
| `mihomo_sub_update.sh` | 订阅每日更新（下载→校验→备份→替换→重启→健康检测） |
| `.env.example` | 订阅配置模板（复制为 `.env` 使用） |

## 快速开始

```bash
# 1. 下载脚本
git clone https://github.com/Emilia-awa/mihomo-auto-switch.git
cd mihomo-auto-switch

# 2. 配置订阅链接（敏感，仅本机保存）
cp .env.example .env
vim .env   # 填入 SUB_URL="https://你的机场订阅链接"

# 3. 手动测试
python3 mihomo_health_check.py          # 健康检测
./mihomo_sub_update.sh                  # 更新订阅

# 4. 配置 cron（每 30 分钟健康检测 + 每天 04:30 更新订阅）
crontab -e
*/30 * * * * python3 /path/to/mihomo_health_check.py >> /var/log/mihomo_health_check.log 2>&1
30 4 * * *  /path/to/mihomo_sub_update.sh
```

## 环境变量

| 变量 | 默认值 | 说明 |
|---|---|---|
| `MIHOMO_API_URL` | `http://127.0.0.1:9090` | mihomo external-controller 地址 |
| `MIHOMO_TEST_URL` | `https://www.gstatic.com/generate_204` | 节点测速目标 |
| `MIHOMO_GROUP` | `节点选择` | 代理组名 |
| `MIHOMO_TIMEOUT` | `8` | 单节点测速超时(秒) |
| `SUB_URL` | 无 | 机场订阅链接（必填，写 `.env` 或环境变量） |
| `MIHOMO_CONFIG` | `/etc/mihomo/config.yaml` | mihomo 配置文件路径 |

## 工作原理

### 健康检测 (health_check)

```
当前节点 → 测延迟
  ├─ 正常 → 不动
  └─ 失败/banner节点 → 全组测速 → 选延迟最低的真实节点 → 切换
```

关键点：机场订阅会注入名为「剩余流量/套餐到期/官网/距离下次重置」的 **banner 假节点**（指向垃圾服务器），一旦被选中全部流量失败。脚本按关键字识别并跳过这些节点。

### 订阅更新 (sub_update)

```
下载 → yaml校验(需≥5KB且含节点) → 备份当前配置 → 替换 → mihomo -t 语法校验
  → 重启 → 健康检测选节点
任一步失败 → 自动回滚到备份
```

## 要求

- Python 3.6+（标准库，无第三方依赖）
- mihomo / Clash Meta（`external-controller` 已开启，如 `127.0.0.1:9090`）
- `mihomo` 命令在 PATH（用于 `mihomo -t` 校验）
- `curl`、`yaml`（Python 的 PyYAML，订阅校验用）

## 安全说明

- 机场订阅链接属于敏感信息，脚本通过 `.env`（已被 `.gitignore` 排除）或环境变量读取，**不会出现在代码或仓库中**
- 请不要把你的订阅链接提交到任何公开仓库

## License

MIT
