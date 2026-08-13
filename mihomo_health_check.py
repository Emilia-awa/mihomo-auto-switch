#!/usr/bin/env python3
"""
mihomo 节点健康检测 + 自动切换
================================
检测 mihomo/clash 当前选中节点到测试目标的连通性，异常时自动测速全部节点，
切换到延迟最低的可用真实节点（自动跳过机场订阅里的 banner 信息节点）。

依赖: 仅 Python 3 标准库，无第三方依赖。
适用: mihomo (Clash Meta) / Clash，external-controller 已开启。

配置方式(环境变量，均可选):
    MIHOMO_API_URL    API 地址，默认 http://127.0.0.1:9090
    MIHOMO_TEST_URL   节点测速目标，默认 https://www.gstatic.com/generate_204
    MIHOMO_GROUP      代理组名，默认 节点选择
    MIHOMO_TIMEOUT    单节点测速超时(秒)，默认 8

用法:
    python3 mihomo_health_check.py
    # 配合 cron 每 30 分钟运行一次:
    */30 * * * * python3 /path/to/mihomo_health_check.py >> /var/log/mihomo_health_check.log 2>&1
"""
import json
import os
import sys
import time
import urllib.request
import urllib.parse

API = os.environ.get("MIHOMO_API_URL", "http://127.0.0.1:9090")
TEST_URL = os.environ.get(
    "MIHOMO_TEST_URL", "https://www.gstatic.com/generate_204"
)
GROUP = os.environ.get("MIHOMO_GROUP", "节点选择")
TIMEOUT = int(os.environ.get("MIHOMO_TIMEOUT", "8"))

# banner 信息节点特征关键字：机场订阅常注入"剩余流量/到期/官网"等假节点，
# 名字长这样但指向垃圾服务器，选中会导致全流量失败
INFO_NODE_KEYWORDS = ["剩余流量", "套餐到期", "官网", "距离下次重置"]

# 固定跳过的特殊项
SKIP = {"DIRECT", "自动选择", "REJECT", "GLOBAL"}


def api_get(path: str) -> dict:
    req = urllib.request.Request(API + path)
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read().decode())


def api_put(path: str, data: dict) -> int:
    req = urllib.request.Request(
        API + path,
        data=json.dumps(data).encode(),
        headers={"Content-Type": "application/json"},
        method="PUT",
    )
    with urllib.request.urlopen(req, timeout=15) as r:
        return r.status


def is_info_node(name: str) -> bool:
    """判断是否为机场注入的 banner 假节点"""
    return any(k in name for k in INFO_NODE_KEYWORDS)


def get_current() -> str:
    d = api_get("/proxies/" + urllib.parse.quote(GROUP))
    return d.get("now", "")


def test_node_delay(name: str):
    """测单节点延迟，成功返回 ms(int)，失败/超时返回 None"""
    path = "/proxies/" + urllib.parse.quote(name) + "/delay"
    path += "?url=" + urllib.parse.quote(TEST_URL) + "&timeout=" + str(TIMEOUT * 1000)
    try:
        d = api_get(path)
        delay = d.get("delay", 0)
        return delay if delay and delay > 0 else None
    except Exception:
        return None


def trigger_group_delay_test():
    """触发整组测速（后台预热所有节点延迟）"""
    path = "/group/" + urllib.parse.quote(GROUP) + "/delay"
    path += "?url=" + urllib.parse.quote(TEST_URL) + "&timeout=" + str(TIMEOUT * 1000)
    try:
        api_get(path)
    except Exception:
        pass


def main() -> int:
    current = get_current()
    print(f"[check] 当前节点: {current}", flush=True)

    # 1. 当前节点健康检测（banner 节点直接视为不可用）
    cur_delay = test_node_delay(current) if not is_info_node(current) else None
    if cur_delay is not None:
        print(f"[check] 当前节点正常 ({cur_delay}ms)，无需切换", flush=True)
        return 0

    print(f"[check] 当前节点不可用或为 banner 节点，开始测速全部节点...", flush=True)

    # 2. 全组测速预热
    trigger_group_delay_test()
    time.sleep(6)

    # 3. 逐个测速，收集可用节点
    d = api_get("/proxies/" + urllib.parse.quote(GROUP))
    results = {}
    for node in d.get("all", []):
        if node in SKIP or is_info_node(node):
            continue
        delay = test_node_delay(node)
        if delay is not None:
            results[node] = delay

    if not results:
        print("[check] ❌ 没有可用节点！请检查机场订阅是否过期", flush=True)
        return 1

    # 4. 切换到延迟最低的节点
    best = min(results.items(), key=lambda x: x[1])
    api_put("/proxies/" + urllib.parse.quote(GROUP), {"name": best[0]})
    print(f"[check] ✅ 已切换到 {best[0]} ({best[1]}ms)", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
