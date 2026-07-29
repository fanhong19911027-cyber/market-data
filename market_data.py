"""
全自动市场数据获取工具 v2.0
两层架构：轻量API(Sina/蛋卷/AKShare) + 深度Playwright(东方财富API)
每层独立运行，Playwright层解决防火墙拦截问题

用法: python market_data.py          # 仅轻量层(快，15秒)
      python market_data.py --full   # 全量数据(含Playwright，30秒)
输出: market_data.json (结构化数据)
"""

import os, json, re, time, sys
from datetime import datetime

# ====== 第一步：彻底清除代理 ======
for k in ['HTTPS_PROXY', 'https_proxy', 'HTTP_PROXY', 'http_proxy', 'ALL_PROXY']:
    os.environ.pop(k, None)

import requests
SESSION = requests.Session()
SESSION.trust_env = False
SESSION.proxies = {'http': None, 'https': None}
SESSION.headers.update({
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
})

RESULT = {"updated": datetime.now().isoformat()}

# ====== 第二步：指数实时行情（新浪） ======
def get_index_sina(codes):
    """codes: sh000001, sz399300, sh000905, sh000688"""
    url = f"https://hq.sinajs.cn/list={','.join(codes)}"
    r = SESSION.get(url, headers={'Referer': 'https://finance.sina.com.cn'}, timeout=10)
    data = {}
    for line in r.text.strip().split(';\n'):
        if not line.strip():
            continue
        m = re.search(r'hq_str_(\w+)="(.+)"', line)
        if m:
            parts = m.group(2).split(',')
            data[m.group(1)] = {
                'name': parts[0],
                'price': float(parts[1]),
                'change': float(parts[2]),
                'change_pct': float(parts[3]),
                'volume': int(parts[4]),
                'turnover': int(parts[5])
            }
    return data

# ====== 第三步：基金净值（通过AKShare + 易方达API） ======
def get_fund_nav(code):
    """直接用易方达/南方基金API，不走东方财富"""
    try:
        import akshare as ak
        df = ak.fund_open_fund_info_em(symbol=code, indicator='单位净值走势')
        last = df.iloc[-1]
        return {
            'date': str(last['净值日期']),
            'nav': float(last['单位净值']),
            'daily_change': float(last['日增长率']) if '日增长率' in df.columns else None
        }
    except Exception as e:
        print(f"  NAV {code} error: {e}")
        return None

# ====== 第四步：北向资金（AKShare已验证可行） ======
def get_northbound():
    try:
        import akshare as ak
        df = ak.stock_hsgt_hist_em(symbol='沪股通')
        last = df.iloc[-1]
        return {
            'date': str(last['日期']),
            'sh_net': float(last.get('当日成交净买额', 0) or 0)
        }
    except Exception as e:
        print(f"  北向 error: {e}")
        return None

# ====== 第五步：估值PE（蛋卷基金API - 客户端筛选方案） ======
def get_valuation():
    """从蛋卷基金获取指数估值（API返回全部指数，客户端筛选目标）"""
    targets = {
        'SH000300': '沪深300',
        'SH000905': '中证500',
        'SH000688': '科创50',
    }
    result = {}
    try:
        r = SESSION.get('https://danjuanfunds.com/djapi/index_eva/dj', timeout=10)
        if r.status_code == 200:
            items = r.json().get('data', {}).get('items', [])
            for item in items:
                code = item.get('index_code', '')
                if code in targets:
                    result[targets[code]] = {
                        'pe': item.get('pe'),
                        'pe_percentile': item.get('pe_percentile'),
                        'pb': item.get('pb'),
                        'pb_percentile': item.get('pb_percentile'),
                        'dividend_yield': item.get('yeild'),
                        'date': item.get('date'),
                    }
    except Exception as e:
        print(f"  估值 error: {e}")
    return result

# ====== 第六步：ETF净值（新浪行情直接算） ======
def get_etf_prices():
    """从新浪获取ETF实时价格"""
    etfs = {
        '159928': 'sz159928',
        '515710': 'sh515710',
        '513070': 'sh513070',
    }
    codes = list(etfs.values())
    url = f"https://hq.sinajs.cn/list={','.join(codes)}"
    r = SESSION.get(url, headers={'Referer': 'https://finance.sina.com.cn'}, timeout=10)
    data = {}
    for line in r.text.strip().split(';\n'):
        m = re.search(r'hq_str_(\w+)="(.+)"', line)
        if m:
            parts = m.group(2).split(',')
            if len(parts) > 3:
                data[m.group(1)] = {
                    'name': parts[0],
                    'price': float(parts[2]) if parts[2] else 0,
                    'change_pct': float(parts[3]) if parts[3] else 0,
                }
    result = {}
    for code, sina_code in etfs.items():
        if sina_code in data:
            result[code] = data[sina_code]
    return result

# ====== 第七步：深度数据（Playwright绕过防火墙访问东方财富API） ======
def get_deep_data():
    """使用Playwright访问东方财富数据API（浏览器绕过防火墙）"""
    for k in ['HTTPS_PROXY','https_proxy','HTTP_PROXY','http_proxy']:
        os.environ.pop(k, None)

    deep = {}

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return {"error": "playwright未安装: pip install playwright && python -m playwright install chromium"}

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()

        # 捕获API响应
        captured = {}
        def on_response(response):
            url = response.url
            try:
                body = response.text()
                if 'kamt/get' in url and 'jQuery' in body:
                    captured['northbound'] = body
                elif 'fund.eastmoney.com/f10/lsjz' in url and 'LSJZList' in body:
                    captured['etf_nav'] = body
                elif 'fund.eastmoney.com/f10/LSJZChart' in url:
                    captured['etf_history'] = body
                elif 'push2.eastmoney.com/api/qt/clist/get' in url and 'f3' in url and len(body) > 500:
                    captured['sector_flow'] = body
            except:
                pass
        page.on('response', on_response)

        # 加载页面触发API调用
        page.goto('https://data.eastmoney.com/hsgt/index.html', timeout=30000, wait_until='domcontentloaded')
        page.wait_for_timeout(5000)

        page.goto('https://fundf10.eastmoney.com/jjjz_159928.html', timeout=30000, wait_until='domcontentloaded')
        page.wait_for_timeout(3000)

        page.goto('https://data.eastmoney.com/bkzj/hy.html', timeout=30000, wait_until='domcontentloaded')
        page.wait_for_timeout(5000)

        browser.close()

    # 解析捕获的数据
    # 1. 北向资金
    if 'northbound' in captured:
        try:
            m = re.search(r'jQuery\d+_\d+\(({.+})\)', captured['northbound'])
            if m:
                d = json.loads(m.group(1)).get('data', {})
                sh2hk = d.get('sh2hk', {})
                hk2sh = d.get('hk2sh', {})
                deep['northbound'] = {
                    'date': sh2hk.get('date2', ''),
                    'sh2hk_net_buy': sh2hk.get('netBuyAmt', 0),
                    'hk2sh_net_buy': hk2sh.get('netBuyAmt', 0),
                    'sh2hk_buy_sell': sh2hk.get('buySellAmt', 0),
                    'hk2sh_buy_sell': hk2sh.get('buySellAmt', 0),
                }
        except Exception as e:
            deep['northbound_error'] = str(e)[:100]

    # 2. ETF净值
    if 'etf_nav' in captured:
        try:
            m = re.search(r'jQuery\d+_\d+\(({.+})\)', captured['etf_nav'])
            if m:
                nav_list = json.loads(m.group(1)).get('Data', {}).get('LSJZList', [])
                nav_data = []
                for item in nav_list[:10]:
                    nav_data.append({
                        'date': item.get('FSRQ'),
                        'nav': item.get('DWJZ'),
                        'change_pct': item.get('JZZZL'),
                    })
                deep['etf_159928_nav'] = {'count': len(nav_data), 'latest': nav_data[0] if nav_data else None}
        except Exception as e:
            deep['etf_nav_error'] = str(e)[:100]

    # 3. 行业资金流
    if 'sector_flow' in captured:
        try:
            d = json.loads(captured['sector_flow']).get('data', {})
            items = d.get('diff', [])
            flow_data = []
            for item in items[:10]:
                flow_data.append({
                    'name': item.get('f14', ''),
                    'change_pct': item.get('f3', 0),
                    'net_flow': item.get('f62', 0),
                })
            deep['sector_flow'] = {'count': len(flow_data), 'top10': flow_data}
        except Exception as e:
            deep['sector_flow_error'] = str(e)[:100]

    return deep

# ====== 主程序 ======
if __name__ == '__main__':
    print('=' * 50)
    print('市场数据采集工具 v1.0')
    print(f'时间: {datetime.now()}')
    print('=' * 50)

    # 1. 指数
    print('\n[1/6] 指数行情 (新浪)...')
    idx = get_index_sina(['s_sh000001', 's_sz399300', 's_sh000905', 's_sh000688'])
    RESULT['indices'] = idx
    for k, v in idx.items():
        print(f'  {v["name"]}: {v["price"]:.0f} ({v["change_pct"]:+.2f}%)')

    # 2. 基金净值
    print('\n[2/6] 基金净值 (AKShare)...')
    for code in ['110020', '160119', '588000']:
        nav = get_fund_nav(code)
        if nav:
            RESULT[f'fund_{code}'] = nav
            print(f'  {code}: {nav["nav"]} ({nav["date"]})')

    # 3. 北向资金
    print('\n[3/6] 北向资金 (AKShare)...')
    nb = get_northbound()
    if nb:
        RESULT['northbound'] = nb
        print(f'  日期: {nb["date"]}, 沪股通净买额: {nb["sh_net"]}亿')

    # 4. 估值
    print('\n[4/6] 指数估值 (蛋卷)...')
    val = get_valuation()
    RESULT['valuation'] = val
    for name, v in val.items():
        if v.get('pe'):
            pct = v.get('pe_percentile', 0) or 0
            print(f'  {name}: PE={v["pe"]:.2f}, PE分位={pct*100:.1f}%')

    # 5. ETF价格
    print('\n[5/6] 消费ETF行情 (新浪)...')
    etfs = get_etf_prices()
    RESULT['etfs'] = etfs
    for k, v in etfs.items():
        print(f'  {k}: {v["price"]:.3f} ({v["change_pct"]:+.2f}%)')

    # 6. Playwright深度层（--full模式）
    full = '--full' in sys.argv
    if full:
        print('\n--- Playwright深度采集 ---')
        deep_data = get_deep_data()
        RESULT['deep'] = deep_data
        for k, v in deep_data.items():
            if isinstance(v, dict) and 'count' in v:
                print(f'  {k}: {v["count"]} 条数据')
            elif isinstance(v, str):
                print(f'  {k}: {v[:80]}')

    # 7. 保存
    output = 'market_data.json'
    with open(output, 'w', encoding='utf-8') as f:
        json.dump(RESULT, f, ensure_ascii=False, indent=2, default=str)
    mode = '全量' if full else '轻量'
    print(f'\n[保存] {mode}数据 -> {output}')
    print(f'  共 {len(RESULT)-1} 个数据模块')
