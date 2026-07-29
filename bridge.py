"""
Claude-Codex 桥接脚本 — Codex 桌面端每天运行
功能: 数据采集 + 预警检查 + 提醒标记

用法: python bridge.py
输出: data/alert_flag.txt (有预警=1) / data/session_request.txt (分析请求)
推送到GitHub → Claude端 git pull 后读取
"""

import json, os, sys
from datetime import datetime, timedelta

today = datetime.now()

# ==========================================
# 第一步：数据采集
# ==========================================
print("[1/4] 数据采集...")
os.system("python market_data.py 2>&1 | tail -2")
os.system("python backtest.py 2>&1 | tail -2")

# ==========================================
# 第二步：加载最新数据
# ==========================================
data = {}
for f in ['market_data.json', 'backtest_results.json']:
    try:
        with open(f, 'r', encoding='utf-8') as fh:
            data[f.replace('.json','')] = json.load(fh)
    except:
        pass

# ==========================================
# 第三步：预警规则检查
# ==========================================
alerts = []

# 从market_data.json提取
mkt = data.get('market_data', {})
val = mkt.get('valuation', {})
indices = mkt.get('indices', {})

# 规则1: PE分位突破阈值
for name, v in val.items():
    pct = (v.get('pe_percentile') or 0) * 100
    if pct < 20:
        alerts.append(f"[低估值] {name} PE分位={pct:.1f}% < 20%")
    if pct > 90:
        alerts.append(f"[高估值] {name} PE分位={pct:.1f}% > 90%")

# 规则2: 极端涨跌
for k, idx in indices.items():
    chg = idx.get('change_pct', 0)
    if chg < -3:
        alerts.append(f"[暴跌] {idx.get('name','')} {chg:+.2f}%")

# 规则3: 北向异常
nb = mkt.get('northbound', {})
nb_net = nb.get('hk2sh_net_buy', 0)
if abs(nb_net) > 500:
    alerts.append(f"[北向极端] 净买额={nb_net}亿")

# 规则4: 日期检查
day_of_week = today.weekday()
day_of_month = today.day
session_request = None

if day_of_week == 0 or day_of_month == 15 or day_of_month >= 28:
    label = "月初" if day_of_month <= 7 else "月中" if 10 <= day_of_month <= 20 else "月底"
    session_request = label + "分析"

# ==========================================
# 第四步：写入标记文件
# ==========================================
os.makedirs('data', exist_ok=True)

# 写入预警
with open('data/alert_flag.txt', 'w', encoding='utf-8') as f:
    f.write(f"# {today.strftime('%Y-%m-%d %H:%M')}\n")
    if alerts:
        f.write("1\n")  # 有预警
        for a in alerts:
            f.write(f"{a}\n")
    else:
        f.write("0\n")  # 无预警

# 写入分析请求
with open('data/session_request.txt', 'w', encoding='utf-8') as f:
    f.write(f"# {today.strftime('%Y-%m-%d %H:%M')}\n")
    f.write(f"{session_request or '无特殊请求'}\n")

print(f"\n[2/4] 预警检查: {len(alerts)} 条")
for a in alerts:
    print(f"  {a}")

print(f"\n[3/4] 分析请求: {session_request or '无'}")

# ==========================================
# 第五步：推送到GitHub
# ==========================================
print(f"\n[4/4] 推送GitHub...")
os.system("git add data/ && git diff --staged --quiet || (git commit -m 'bridge: auto check' && git push)")
print("完成。Claude下次分析时会读到这些标记。")
