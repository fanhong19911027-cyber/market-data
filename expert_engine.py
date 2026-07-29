"""
专家级预测引擎 v1.0
7个模块：贝叶斯更新 / 基准率 / 多信号 / 系统性拆解 / 不确定性量化 / 反向论证 / 追踪预测

用法: python expert_engine.py
依赖: market_data.json + backtest_results.json
"""

import json, os, math
from datetime import datetime

TODAY = datetime.now().strftime('%Y-%m-%d')
os.makedirs('sessions', exist_ok=True)

# ==========================================
# 1. 贝叶斯更新引擎
# ==========================================
class BayesianEngine:
    """每次新信息进来，更新概率"""
    def __init__(self):
        self.predictions = {
            "hs300_year_end_5120": {
                "prior": 0.55, "current": 0.55, "updates": [],
                "signals": {
                    "politburo_positive": {"weight": 0.08, "triggered": False},
                    "changxin_smooth": {"weight": 0.05, "triggered": False},
                    "mid_report_clear": {"weight": 0.05, "triggered": False},
                    "fed_hike": {"weight": -0.10, "triggered": False},
                    "pmi_below50": {"weight": -0.10, "triggered": False},
                    "credit_impulse_positive": {"weight": 0.08, "triggered": False},
                }
            },
            "anjing_12m_up44": {
                "prior": 0.65, "current": 0.65, "updates": [],
                "signals": {
                    "q2_earning_beat": {"weight": 0.08, "triggered": False},
                    "prepared_food_index_rise": {"weight": 0.05, "triggered": False},
                    "gov_buy_in": {"weight": -0.15, "triggered": False},
                    "food_safety_event": {"weight": -0.30, "triggered": False},
                }
            },
        }

    def update(self, pred_name, signal_name, triggered=True):
        """单个信号触发 → 更新概率"""
        if pred_name not in self.predictions: return None
        pred = self.predictions[pred_name]
        if signal_name not in pred["signals"]: return None

        sig = pred["signals"][signal_name]
        if not triggered:
            return pred["current"]

        # 贝叶斯更新：新概率 = 旧概率 + 信号权重 * (1 - 旧概率) if positive
        delta = sig["weight"] * (1 - pred["current"]) if sig["weight"] > 0 else sig["weight"] * pred["current"]
        pred["current"] = max(0.05, min(0.95, pred["current"] + delta))
        pred["signals"][signal_name]["triggered"] = True
        pred["updates"].append({
            "date": TODAY, "signal": signal_name,
            "old_prob": round(pred["current"] - delta, 3),
            "new_prob": round(pred["current"], 3)
        })
        return pred["current"]

bayes = BayesianEngine()

# ==========================================
# 2. 基准率引擎
# ==========================================
BASE_RATES = {
    "pe_above_80_buy_12m_win": 0.20,      # PE>80%分位买入12月胜率
    "pe_above_80_buy_12m_avg_return": -0.178,
    "pe_below_10_buy_12m_win": 0.90,      # PE<10%分位买入12月胜率
    "pe_below_10_buy_12m_avg_return": 0.253,
    "contract_liability_up_12m_win": 1.00, # 合同负债↑ 买入12月胜率
    "contract_liability_up_12m_avg_return": 1.77,
    "fed_sep_hike_prob": 0.82,            # 9月加息概率
    "fed_jul_hold_prob": 0.65,            # 7月不加息概率
    "mid_report_beats_percent": 0.60,      # 中报预喜率
}

def get_base_rate(event_name):
    """查基准率"""
    return BASE_RATES.get(event_name, None)

# ==========================================
# 3. 多信号交叉验证
# ==========================================
def multi_signal_check(fund_code, signals):
    """至少3/5个信号同向 → 才给绿灯"""
    score = sum(1 for s in signals.values() if s)
    verdict = "GO" if score >= 3 else "WAIT" if score >= 2 else "STOP"
    return {"score": score, "total": len(signals), "verdict": verdict}

# ==========================================
# 4. 系统性拆解
# ==========================================
def decompose_question(question_type):
    """把大问题拆成子问题矩阵"""
    templates = {
        "sector_outlook": [
            "订单还在增长吗？(SEMI/合同负债)",
            "价格还在涨吗？(ASP趋势)",
            "外部传导风险多大？(费半/关税)",
            "资金在进还是出？(主力/北向/ETF)",
            "估值位置在哪？(PE分位)",
            "出清进度？(滥竽占比变化)",
        ],
        "stock_entry": [
            "PEG < 1？(PE / 利润增速)",
            "产业资本在买吗？(增持/回购)",
            "威科夫阶段？(Spring/SOS/LPS)",
            "解禁风险？(6个月内有无解禁)",
            "政府持股风险？(国资占比/成本)",
            "反向风险是什么？(最大可能怎么错)",
        ],
        "macro_direction": [
            "信用脉冲方向？(M1-M2剪刀差)",
            "房地产止跌了吗？(周度成交)",
            "政策在发力吗？(专项债/MLF)",
            "出口在支撑吗？(韩国芯片出口)",
            "外部冲击风险？(油价/美联储/关税)",
        ]
    }
    return templates.get(question_type, [])

# ==========================================
# 5. 不确定性量化
# ==========================================
def quantify_uncertainty(prediction_name, point_estimate, confidence):
    """给每个预测附置信区间"""
    intervals = {
        "hs300_year_end": {"ci_50": 0.08, "ci_80": 0.18, "ci_95": 0.30},
        "stock_12m": {"ci_50": 0.20, "ci_80": 0.40, "ci_95": 0.70},
    }
    config = intervals.get(prediction_name, {"ci_50": 0.10, "ci_80": 0.25, "ci_95": 0.50})

    return {
        "point": point_estimate,
        "confidence": confidence,
        "range_50": [point_estimate * (1 - config["ci_50"]), point_estimate * (1 + config["ci_50"])],
        "range_80": [point_estimate * (1 - config["ci_80"]), point_estimate * (1 + config["ci_80"])],
        "range_95": [point_estimate * (1 - config["ci_95"]), point_estimate * (1 + config["ci_95"])],
    }

# ==========================================
# 6. 反向论证
# ==========================================
def adversarial_check(thesis, risk_factors):
    """对于每个论题，列出最大的风险是什么"""
    report = {"thesis": thesis, "risks": []}
    for factor, prob, impact in risk_factors:
        report["risks"].append({
            "factor": factor,
            "probability": prob,
            "impact": impact,
            "expected_loss": round(prob * impact, 1)
        })
    report["worst_case"] = max(report["risks"], key=lambda r: r["expected_loss"])
    return report

# ==========================================
# 7. 追踪预测
# ==========================================
class PredictionTracker:
    """存储、验证、回溯每个预测"""
    def __init__(self):
        self.db_path = 'sessions/predictions.json'
        self.load()

    def load(self):
        try:
            with open(self.db_path, 'r', encoding='utf-8') as f:
                self.db = json.load(f)
        except:
            self.db = []

    def add(self, name, point, confidence, verify_date, conditions):
        entry = {
            "name": name, "point": point, "confidence": confidence,
            "created": TODAY, "verify_date": verify_date,
            "conditions": conditions, "verified": False, "actual": None
        }
        self.db.append(entry)
        self.save()
        return entry

    def verify(self, name, actual):
        for entry in self.db:
            if entry["name"] == name and not entry["verified"]:
                entry["verified"] = True
                entry["actual"] = actual
                entry["error"] = round(abs(actual - entry["point"]) / abs(entry["point"]) * 100, 1)
                entry["correct_direction"] = (actual - entry["point"]) * (entry["point"] > 0) > 0
                self.save()
                return entry
        return None

    def save(self):
        with open(self.db_path, 'w', encoding='utf-8') as f:
            json.dump(self.db, f, ensure_ascii=False, indent=2, default=str)

    def report(self):
        verified = [e for e in self.db if e.get("verified")]
        if not verified: return "无已验证的预测"
        avg_error = sum(e["error"] for e in verified) / len(verified)
        correct_dir = sum(1 for e in verified if e.get("correct_direction")) / len(verified) * 100
        return f"{len(verified)}条已验证 | 均值误差{avg_error:.1f}% | 方向正确率{correct_dir:.0f}%"

tracker = PredictionTracker()

# ==========================================
# 运行
# ==========================================
if __name__ == '__main__':
    print("=" * 50)
    print(f"专家级预测引擎 - {TODAY}")
    print("=" * 50)

    # 1. 贝叶斯
    print("\n[1/7] 贝叶斯更新")
    # 模拟：长鑫上市顺利 → 上调沪深300预测
    new_p = bayes.update("hs300_year_end_5120", "changxin_smooth")
    print(f"  沪深300年末5120: {bayes.predictions['hs300_year_end_5120']['prior']} → {bayes.predictions['hs300_year_end_5120']['current']}")
    print(f"  安井+44%: {bayes.predictions['anjing_12m_up44']['current']}")

    # 2. 基准率
    print("\n[2/7] 基准率")
    for k in ["pe_below_10_buy_12m_win", "contract_liability_up_12m_win"]:
        rate = get_base_rate(k)
        print(f"  {k}: {rate}")

    # 3. 多信号：安井食品
    print("\n[3/7] 多信号验证 (安井食品)")
    signals = {"PEG<1": True, "产业资本在买": True, "威科夫SOS": True, "无解禁": True, "利润>股价": True}
    result = multi_signal_check("安井食品", signals)
    print(f"  信号: {result['score']}/{result['total']} → {result['verdict']}")

    # 4. 拆解
    print("\n[4/7] 系统性拆解 (安井食品)")
    questions = decompose_question("stock_entry")
    for i, q in enumerate(questions):
        print(f"  {i+1}. {q}")

    # 5. 不确定性
    print("\n[5/7] 不确定性量化")
    uq = quantify_uncertainty("stock_12m", 44, 0.65)
    print(f"  安井12月+44%: 50%CI=[{uq['range_50'][0]:+.0f}%, {uq['range_50'][1]:+.0f}%]")

    # 6. 反向论证
    print("\n[6/7] 反向论证")
    risks = [("国资低价收购", 0.20, -30), ("原材料暴涨", 0.15, -15), ("食品安全", 0.03, -60), ("消费继续降级", 0.05, -10)]
    adv = adversarial_check("安井食品12月+44%", risks)
    print(f"  最大风险: {adv['worst_case']['factor']} (概率{adv['worst_case']['probability']}, 预期损失{adv['worst_case']['expected_loss']}%)")

    # 7. 追踪
    print("\n[7/7] 追踪预测")
    tracker.add("安井12月+44%", 44, 0.65, "2027-07-28", "PEG<1 + 利润>股价 + 威科夫SOS")
    tracker.add("沪深300年末5120", 5120, 0.55, "2026-12-31", "信用触底 + 政策温和 + 真货拉动")
    print(f"  {tracker.report()}")
