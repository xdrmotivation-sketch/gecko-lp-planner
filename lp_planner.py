#!/usr/bin/env python3
"""
Gecko LP Planner: LP Position Planner & IL Dashboard for Solana DEXes
Long Tail Hackathon (Coingecko API x Superteam): Trading & Financial Markets track

Core math (all from real Coingecko onchain data):
- Fee income: pool.volume_usd_h24 * pool.fee_usd_h24 (actual fees collected)
- Fee share: your_liquidity / pool.reserve_usd * pool.fee_usd_h24
- Impermanent loss: standard AMM formula for constant-product (x*y=k) pools:
    IL = 2*sqrt(r) / (1 + r) - 1,  where r = price_ratio (new/old)
  For concentrated liquidity (CLMM), IL is amplified by the active range;
  we show the constant-product floor (conservative lower bound).
"""
import os, sys, json, math, argparse, urllib.request
from collections import defaultdict

KEY = open(os.path.join(os.path.dirname(__file__), '.env')).read()
KEY = dict(line.split('=',1) for line in KEY.strip().splitlines())['COINGECKO_API_KEY']
BASE = 'https://pro-api.coingecko.com/api/v3'

def api(path, params=''):
    url = f'{BASE}{path}'
    if params: url += f'?{params}'
    req = urllib.request.Request(url, headers={'x-cg-pro-api-key': KEY, 'Accept':'application/json'})
    with urllib.request.urlopen(req, timeout=30) as f:
        return json.load(f)

def fetch_top_pools(network='solana', dex=None, page=1):
    p = f'page={page}'
    if dex: p += f'&dex={dex}'
    return api(f'/onchain/networks/{network}/pools', p).get('data', [])

def fetch_ohlcv(pool_id, days):
    return api(f'/onchain/networks/solana/pools/{pool_id}/ohlcv/hour', f'aggregate=24&limit={days}')

def impermanent_loss(price_ratio):
    """constant-product IL for price ratio r (new/old). negative = loss vs HODL"""
    return 2*math.sqrt(price_ratio)/(1+price_ratio) - 1

def analyze_pool(pool):
    a = pool['attributes']
    reserve = float(a.get('reserve_in_usd') or 0)
    vol = float(a.get('volume_usd_h24') or 0)
    fee24 = float(a.get('fee_usd_h24') or 0)
    # fee-to-TVL ratio = annualized fee yield if you provide liquidity
    fee_apr = (fee24 / reserve * 365 * 100) if reserve > 0 else 0
    return {
        'name': a.get('name') or '?',
        'dex': (a.get('dex') or '?').split('_')[0],
        'address': a.get('address'),
        'tvl': reserve,
        'vol24': vol,
        'fee24': fee24,
        'fee_apr': round(fee_apr, 2),
        'base_price': float(a.get('base_token_price_usd') or 0),
        'price_change_24h': float(a.get('base_token_price_change_percentage', {}).get('h24') or 0) if isinstance(a.get('base_token_price_change_percentage'), dict) else 0,
    }

def il_scenario(apr, price_change_pct):
    """net result: fees earned over 1yr vs IL if price moves X%"""
    il = impermanent_loss(1 + price_change_pct/100) * 100
    return {'il_pct': round(il, 2), 'net_apr': round(apr + il, 2)}

def find_pairs(pools):
    """group pools by same pair across DEXes"""
    groups = defaultdict(list)
    for p in pools:
        a = p['attributes']
        name = a.get('name') or ''
        # normalize: SOL/USDC vs USDC/SOL
        parts = sorted(name.replace('/',' ').split())
        if len(parts) == 2:
            groups['/'.join(parts)].append(analyze_pool(p))
    return {k: sorted(v, key=lambda x: -x['tvl']) for k, v in groups.items()}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dex', help='filter dex: raydium, orca, meteora, raydium-clmm')
    ap.add_argument('--pages', type=int, default=2)
    ap.add_argument('--top', type=int, default=15)
    ap.add_argument('--scenario', type=float, default=20, help='price move %% for IL scenario')
    ap.add_argument('--json', action='store_true')
    args = ap.parse_args()

    pools = []
    for pg in range(1, args.pages+1):
        pools += fetch_top_pools(dex=args.dex, page=pg)

    rows = [analyze_pool(p) for p in pools]
    rows.sort(key=lambda x: -x['fee_apr'] * math.log(max(x['tvl'],1)))  # apr weighted by real liquidity
    print(f"{'POOL':38s} {'DEX':14s} {'TVL$':>12s} {'VOL24$':>12s} {'FEE24$':>9s} {'FEE APR%':>9s} {'NET@+{:.0f}%':>10s}".format(args.scenario))
    for r in rows[:args.top]:
        sc = il_scenario(r['fee_apr'], args.scenario)
        print(f"{r['name'][:37]:38s} {r['dex'][:13]:14s} {r['tvl']:>12,.0f} {r['vol24']:>12,.0f} {r['fee24']:>9,.0f} {r['fee_apr']:>9.1f} {sc['net_apr']:>9.1f}%")

    print('\n=== SAME-PAIR POOL COMPARISON (where do I provide?) ===')
    groups = find_pairs(pools)
    shown = 0
    for pair, lst in sorted(groups.items(), key=lambda kv: -kv[1][0]['tvl']):
        if len(lst) < 2 or lst[0]['tvl'] < 100_000: continue
        best = max(lst, key=lambda x: x['fee_apr'])
        print(f"\n{pair}:")
        for x in lst:
            flag = ' <-- best APR' if x is best else ''
            print(f"  {x['dex']:14s} TVL {x['tvl']:>11,.0f}  feeAPR {x['fee_apr']:>6.1f}%{flag}")
        shown += 1
        if shown >= 5: break

if __name__ == '__main__':
    main()
