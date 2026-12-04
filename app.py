#!/usr/bin/env python3
"""Gecko LP Planner: Web Dashboard (Flask). Run: python3 app.py -> http://localhost:5000"""
import json, math, os, urllib.request
from collections import defaultdict
from flask import Flask, jsonify, render_template_string

_env = open(os.path.join(os.path.dirname(__file__), ".env")).read()
KEY = dict(l.split("=",1) for l in _env.strip().splitlines())["COINGECKO_API_KEY"]
BASE = "https://pro-api.coingecko.com/api/v3"
DEFAULT_FEE = {"raydium":0.0025,"raydium-clmm":0.0025,"orca":0.0030,"meteora":0.0015,
 "pancakeswap-v3-solana":0.0025,"fluxbeam":0.0030}
import re

def api(path, params=""):
    url = f"{BASE}{path}" + (f"?{params}" if params else "")
    req = urllib.request.Request(url, headers={"x-cg-pro-api-key":KEY,"Accept":"application/json"})
    with urllib.request.urlopen(req, timeout=30) as f: return json.load(f)

def il(r): return 2*math.sqrt(max(r,0.0001))/(1+max(r,0.0001)) - 1

def load_pools(dex=None, pages=2):
    pools, included = [], []
    for pg in range(1, pages+1):
        p = f"page={pg}&include=dex,base_token,quote_token" + (f"&dex={dex}" if dex else "")
        d = api("/onchain/networks/solana/pools", p)
        pools += d.get("data",[]); included += d.get("included",[])
    inc_map = {i["id"]: i for i in included}
    rows = []
    for p in pools:
        a = p["attributes"]; rel = p.get("relationships",{})
        try:
            dx = inc_map[rel["dex"]["data"]["id"]]; dex_name = dx["attributes"]["name"]; dex_id = dx["id"]
        except Exception: dex_name, dex_id = "?", "?"
        toks = []
        for k in ("base_token","quote_token"):
            try: toks.append(inc_map[rel[k]["data"]["id"]]["attributes"].get("symbol","?"))
            except Exception: toks.append("?")
        m = re.search(r"(\d+\.?\d*)%", a.get("name") or "")
        fr = float(m.group(1))/100 if m else DEFAULT_FEE.get(dex_id, 0.0025)
        tvl = float(a.get("reserve_in_usd") or 0); vol = float((a.get("volume_usd") or {}).get("h24") or 0)
        pc = float((a.get("price_change_percentage") or {}).get("h24") or 0)
        if tvl < 10_000 or vol <= 0: continue
        fee24 = vol*fr; fee_apr = fee24/tvl*365*100 if tvl>0 else 0
        il_real = il(1+pc/100)*100
        rows.append({"name":a.get("name"),"pair":"/".join(sorted(toks)),"dex":dex_name,
            "tvl":tvl,"vol24":vol,"fee_rate":fr*100,"fee24":fee24,"fee_apr":round(fee_apr,1),
            "price_change":pc,"il_real":round(il_real,2),"net":round(fee_apr+il_real,1),
            "il20":round(il(1.2)*100,2),"net20":round(fee_apr+il(1.2)*100,1),
            "address":a.get("address")})
    rows.sort(key=lambda x: -x["fee_apr"]*math.log(x["tvl"]))
    groups = defaultdict(list)
    for r in rows: groups[r["pair"]].append(r)
    cmp = [{"pair":k,"pools":sorted(v,key=lambda x:-x["tvl"])} for k,v in groups.items()
           if len(v)>1 and max(x["tvl"] for x in v)>=100_000]
    cmp.sort(key=lambda c: -c["pools"][0]["tvl"])
    return rows[:80], cmp[:8]

TPL = """<!doctype html><html><head><meta charset=utf-8><title>Gecko LP Planner · Solana LP Position Planner</title>
<style>
body{background:#05202f;color:#eaecef;font-family:-apple-system,Segoe UI,Roboto,sans-serif;margin:0;padding:24px}
h1{color:#1aad6e;margin:0 0 4px} .sub{color:#76839a;margin-bottom:20px}
table{border-collapse:collapse;width:100%;margin-bottom:32px}
th{background:#0d2d3f;color:#1aad6e;text-align:left;padding:8px 10px;border:1px solid #1c3a4d;font-size:13px}
td{padding:7px 10px;border:1px solid #1c3a4d;font-size:13px} tr:hover td{background:#0d2d3f}
.num{text-align:right;font-variant-numeric:tabular-nums}
.pos{color:#1aad6e}.neg{color:#f6465d}.tag{background:#1aad6e;color:#05202f;border-radius:10px;padding:2px 8px;font-size:11px;font-weight:600}
.best{outline:1px solid #1aad6e}
h2,h3{color:#eaecef}
</style></head><body>
<h1>Gecko LP Planner</h1>
<div class=sub>Solana LP position planner: fee income vs impermanent loss, powered by Coingecko onchain data · Long Tail Hackathon</div>
<h2>Top pools by fee APR (weighted by real TVL)</h2>
<table><tr><th>Pool</th><th>DEX</th><th>TVL $</th><th>Vol 24h $</th><th>Fee %</th><th>Fee APR %</th><th>IL h24 real %</th><th>Net h24 %</th><th>IL @+20% %</th><th>Net @+20 %</th></tr>
{% for r in rows %}<tr><td>{{r.name}}</td><td><span class=tag>{{r.dex}}</span></td>
<td class=num>{{"{:,.0f}".format(r.tvl)}}</td><td class=num>{{"{:,.0f}".format(r.vol24)}}</td>
<td class=num>{{r.fee_rate}}</td><td class=num>{{r.fee_apr}}</td>
<td class=num class="{{'neg' if r.il_real<0 else 'pos'}}">{{r.il_real}}</td>
<td class=num>{{r.net}}</td><td class=num class=neg>{{r.il20}}</td><td class=num>{{r.net20}}</td></tr>{% endfor %}</table>
<h2>Same pair, multiple DEXes: where should you provide?</h2>
{% for c in cmp %}<h3>{{c.pair}}</h3><table><tr><th>DEX</th><th>TVL $</th><th>Vol 24h $</th><th>Fee APR %</th></tr>
{% for p in c.pools %}<tr class="{{'best' if p.fee_apr == c.pools|map(attribute='fee_apr')|max}}"><td>{{p.dex}}</td>
<td class=num>{{"{:,.0f}".format(p.tvl)}}</td><td class=num>{{"{:,.0f}".format(p.vol24)}}</td>
<td class=num>{{p.fee_apr}}</td></tr>{% endfor %}</table>{% endfor %}
<div class=sub style=margin-top:24px>Data: Coingecko onchain API (pro). IL = constant-product floor 2·√r/(1+r)−1. Fee tiers: pool-name tier if shown, else per-DEX defaults (documented in README). Not financial advice.</div>
</body></html>"""

app = Flask(__name__)
@app.route("/")
def index():
    rows, cmp = load_pools()
    return render_template_string(TPL, rows=rows, cmp=cmp)
@app.route("/api/pools")
def api_pools():
    rows, cmp = load_pools()
    return jsonify({"rows":rows,"comparisons":cmp})

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
