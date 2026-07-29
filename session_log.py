"""
分析记录系统
每次分析运行一次，自动存档，可回溯对比

用法: python session_log.py
输出: sessions/YYYY-MM-DD.json
"""

import json, os
from datetime import datetime

date = datetime.now().strftime('%Y-%m-%d')
os.makedirs('sessions', exist_ok=True)

# 加载最新数据
data = {}
for f in ['market_data.json', 'backtest_results.json', 'data/full_market_data.json']:
    try:
        with open(f, 'r', encoding='utf-8') as fh:
            data[f.replace('/','_').replace('.json','')] = json.load(fh)
    except:
        pass

# 每次分析时填写的快照
snapshot = {
    "date": date,
    "funds": {
        "110020": {"nav": None, "7d_change": None, "pe_pct": 86.6},
        "160119": {"nav": None, "7d_change": None, "pe_pct": 85.3},
        "159558": {"nav": None, "7d_change": None, "pe_pct": 93.6},
        "159992": {"nav": None, "7d_change": None},
        "588000": {"nav": None, "7d_change": None},
        "159928": {"nav": None, "trigger_signals": "1.5/5"},
        "513070": {"nav": None, "7d_change": None, "pe_pct": 0.58},
    },
    "macro": {
        "gdp": 4.3, "cpi": 1.0, "ppi": 4.1, "pmi": 50.3,
        "us_fed_rate": "3.50-3.75", "sep_hike_prob": 82,
        "oil_brent": None, "rmb_usd": 6.78,
        "korea_chip_export": "+180.6%",
        "credit_spread_5y": "34bp(3.9%分位)",
    },
    "sectors": {
        "消费": {"stage": "初期", "signals_lit": 1.5, "ready": False},
        "医药": {"stage": "加速后期", "7d_flow": None},
        "半导体": {"stage": "出清末期", "7d_flow": None},
        "银行": {"stage": "加速后期"},
        "新能源": {"stage": "横盘"},
    },
    "predictions": {
        "hs300_year_end": 5120,
        "zz500_year_end": 7900,
        "top_fund": "159558 +22%",
        "bottom_fund": "515710 +2%",
    },
    "risk_flags": [
        "9月加息概率82%",
        "卢麒元930向心坍缩",
        "费半传导A股科技",
        "消费触发信号未到",
    ],
    "data_sources": data  # 底层原始数据
}

filepath = f'sessions/{date}.json'
with open(filepath, 'w', encoding='utf-8') as f:
    json.dump(snapshot, f, ensure_ascii=False, indent=2, default=str)

# 自动生成对比报告
session_files = sorted(os.listdir('sessions'))
if len(session_files) >= 2:
    prev_file = f'sessions/{session_files[-2]}'
    with open(prev_file, 'r', encoding='utf-8') as f:
        prev = json.load(f)

    print(f"=== 对比 {prev['date']} → {date} ===")

    # 基金对比
    for code in ['110020','160119']:
        curr_nav = snapshot['funds'][code].get('nav')
        prev_nav = prev['funds'][code].get('nav')
        if curr_nav and prev_nav:
            chg = (curr_nav - prev_nav) / prev_nav * 100
            print(f"  {code}: {prev_nav} → {curr_nav} ({chg:+.2f}%)")

    # 阶段变化
    for sector in snapshot['sectors']:
        curr_stage = snapshot['sectors'][sector]['stage']
        prev_stage = prev['sectors'].get(sector, {}).get('stage', '?')
        if curr_stage != prev_stage:
            print(f"  {sector}: {prev_stage} → {curr_stage} ***阶段转变***")

print(f"\n记录已保存: {filepath}")
print(f"累计 {len(session_files)} 次分析记录")
