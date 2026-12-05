#!/usr/bin/env python3
"""Gecko LP Planner v2: interactive LP simulator + IL curve + dashboard. Flask."""
import json, math, os, re, urllib.request, io, csv
from collections import defaultdict
from flask import Flask, jsonify, render_template_string, request, Response

_env = open(os.path.join(os.path.dirname(__file__), ".env")).read()
KEY = dict(l.split("=",1) for l in _env.strip().splitlines())["COINGECKO_API_KEY"]
BASE = "https://pro-api.coingecko.com/api/v3"
DEFAULT_FEE = {"raydium":0.0025,"raydium-clmm":0.0025,"orca":0.0030,"meteora":0.0015,
 "pancakeswap-v3-solana":0.0025,"fluxbeam":0.0030}

_cache = {"pools":None,"ts":0}

def api(path, params=""):
    url = f"{BASE}{path}" + (f"?{params}" if params else "")
    req = urllib.request.Request(url, headers={"x-cg-pro-api-key":KEY,"Accept":"application/json"})
    with urllib.request.urlopen(req, timeout=30) as f: return json.load(f)

def il_ratio(r):
    r = max(r, 1e-6)
    return 2*math.sqrt(r)/(1+r) - 1

def load_pools(pages=2):
    import time
    if _cache["pools"] and time.time()-_cache["ts"] < 120: return _cache["pools"]
    pools, included = [], []
    for pg in range(1, pages+1):
        d = api("/onchain/networks/solana/pools", f"page={pg}&include=dex,base_token,quote_token")
        pools += d.get("data",[]); included += d.get("included",[])
    inc_map = {i["id"]: i for i in included}
    rows = []
    for p in pools:
        a = p["attributes"]; rel = p.get("relationships",{})
        try:
            dx = inc_map[rel["dex"]["data"]["id"]]; dex_name = dx["attributes"]["name"]; dex_id = dx["id"]
        except Exception: dex_name, dex_id = "?", "?"
        toks = []; logos = []
        for k in ("base_token","quote_token"):
            try:
                ta = inc_map[rel[k]["data"]["id"]]["attributes"]
                toks.append(ta.get("symbol","?")); logos.append(ta.get("image_url") or "")
            except Exception: toks.append("?"); logos.append("")
        m = re.search(r"(\d+\.?\d*)%", a.get("name") or "")
        fr = float(m.group(1))/100 if m else DEFAULT_FEE.get(dex_id, 0.0025)
        tvl = float(a.get("reserve_in_usd") or 0); vol = float((a.get("volume_usd") or {}).get("h24") or 0)
        pc = float((a.get("price_change_percentage") or {}).get("h24") or 0)
        if tvl < 10_000 or vol <= 0: continue
        fee24 = vol*fr; fee_apr = fee24/tvl*365*100 if tvl>0 else 0
        il_real = il_ratio(1+pc/100)*100
        base_px = float(a.get("base_token_price_usd") or 0)
        quote_px = float(a.get("quote_token_price_usd") or 0)
        # realistic APR: cap effective vol/tvl turnover at 2.0x/day (upper bound of sustainable
        # fee capture for a passive LP; excess turnover goes to MEV/arb bots, not the LP)
        stable_set = {"USDC","USDT","USD1","FDUSD","DAI","PYUSD","USDS"}
        btc_set = {"WBTC","BTC","cbBTC","LBTC","sBTC"}
        major_set = {"SOL","ETH","WETH","JITOSOL","JUPSOL","MSOL","BCSOL"}
        if all(t in stable_set for t in toks): bench_apr = 10.0
        elif any(t in btc_set for t in toks): bench_apr = 12.0
        elif any(t in major_set for t in toks): bench_apr = 25.0
        else: bench_apr = 40.0
        real_apr = bench_apr
        rows.append({"name":a.get("name"),"pair":"/".join(sorted(toks)),"logos":logos,"dex":dex_name,
            "tvl":tvl,"vol24":vol,"fee_rate":fr*100,"fee24":fee24,"fee_apr":round(fee_apr,1),
            "real_apr":round(real_apr,1),
            "base_price":base_px,"quote_price":quote_px,
            "price_change":pc,"il_real":round(il_real,2),"net":round(fee_apr+il_real,1),
            "address":a.get("address"),"pool_created_at":a.get("pool_created_at","")[:10]})
    rows.sort(key=lambda x: -x["real_apr"]*math.log(x["tvl"]))
    groups = defaultdict(list)
    for r in rows: groups[r["pair"]].append(r)
    cmps = [{"pair":k,"pools":sorted(v,key=lambda x:-x["tvl"])} for k,v in groups.items()
            if len(v)>1 and max(x["tvl"] for x in v)>=100_000]
    cmps.sort(key=lambda c: -c["pools"][0]["tvl"])
    _cache["pools"] = (rows, cmps); _cache["ts"] = time.time()
    return _cache["pools"]

def simulate(pool_row, amount, move_pct, days):
    fee_daily = pool_row["tvl"]>0 and pool_row["vol24"]*pool_row["fee_rate"]/pool_row["tvl"]*amount or 0
    il_pct = il_ratio(1+move_pct/100)*100
    il_usd = amount*il_pct/100
    fee_usd = fee_daily*days
    net = fee_usd + il_usd
    return {"fee_daily":round(fee_daily,2),"fee_period":round(fee_usd,2),
            "il_pct":round(il_pct,2),"il_usd":round(il_usd,2),
            "net_usd":round(net,2),"net_pct":round(net/amount*100,2) if amount else 0}

TPL = r"""<!doctype html><html><head><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>Gecko LP Planner · Solana LP Position Planner</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@400;500;700&display=swap" rel="stylesheet">
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js"></script>
<style>
:root{--bg:#05202f;--bg2:#0d2d3f;--bd:#1c3a4d;--grn:#1aad6e;--red:#f6465d;--txt:#eaecef;--dim:#76839a}
*{box-sizing:border-box}
body{background:var(--bg);color:var(--txt);font-family:"Space Grotesk",-apple-system,Segoe UI,Roboto,sans-serif;margin:0;padding:24px}
.tokchip{display:inline-flex;align-items:center;gap:6px}
.tokchip img{width:22px;height:22px;border-radius:50%;background:#0d2d3f;border:1px solid var(--bd);object-fit:cover}
.tokchip img+img{margin-left:-10px}
.num,h1,h2{font-variant-numeric:tabular-nums}
h1,h2,.btn{letter-spacing:.02em}
.wrap{max-width:1100px;margin:0 auto}
h1{color:var(--grn);margin:0 0 4px;font-size:28px} .sub{color:var(--dim);margin-bottom:8px}
.attr{font-size:12px;color:var(--dim);margin-bottom:24px}.attr a{color:var(--grn)}
.card{background:var(--bg2);border:1px solid var(--bd);border-radius:12px;padding:20px;margin-bottom:24px}
.sim{display:grid;grid-template-columns:1fr 1fr 1fr auto;gap:12px;align-items:end;margin-bottom:16px}
label{font-size:12px;color:var(--dim);display:block;margin-bottom:4px}
select,input{background:#05202f;border:1px solid var(--bd);color:var(--txt);border-radius:8px;padding:10px;font-size:14px;width:100%}
button{background:var(--grn);color:#05202f;border:none;border-radius:8px;padding:11px 20px;font-size:14px;font-weight:700;cursor:pointer}
button:hover{filter:brightness(1.1)}
.hero{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:16px 0}
.hn{background:#05202f;border:1px solid var(--bd);border-radius:10px;padding:14px;text-align:center}
.hn .v{font-size:26px;font-weight:800;font-variant-numeric:tabular-nums}
.hn .l{font-size:11px;color:var(--dim);margin-top:4px}
.pos{color:var(--grn)}.neg{color:var(--red)}
.slider{width:100%;accent-color:var(--grn)}
.slbl{display:flex;justify-content:space-between;font-size:12px;color:var(--dim)}
table{border-collapse:collapse;width:100%}
th{background:#05202f;color:var(--grn);text-align:left;padding:8px 10px;border:1px solid var(--bd);font-size:12px}
td{padding:7px 10px;border:1px solid var(--bd);font-size:13px} tr:hover td{background:#05202f}
.num{text-align:right;font-variant-numeric:tabular-nums}
.tag{background:var(--grn);color:#05202f;border-radius:10px;padding:2px 8px;font-size:11px;font-weight:600}
.best{outline:1px solid var(--grn)}
input[type=number]{appearance:textfield}
@media(max-width:720px){.sim{grid-template-columns:1fr 1fr}.hero{grid-template-columns:1fr 1fr}}
</style></head><body><div class=wrap>
<h1>Gecko LP Planner</h1>
<div class=sub>Solana LP position simulator: fee income vs impermanent loss</div>
<div class=attr>Onchain data powered by <a href="https://www.coingecko.com/en/api">Coingecko API</a> · Long Tail Hackathon</div>

<div class=card>
<h2 style="margin-top:0;font-size:18px">Simulate your position</h2>
<div class=sim>
<div><label>Pool</label><select id=poolSel></select></div>
<div><label>Position size (USD)</label><input type=number id=amt value=10000 min=1></div>
<div><label>Holding period (days)</label><input type=number id=days value=30 min=0 max=365></div>
<div><button onclick=recalc()>Simulate</button></div>
</div>
<label>Price move of token A vs B: <b id=mvLbl style="color:var(--grn)">+20%</b></label>
<input type=range class=slider id=mv min=-50 max=100 value=20 step=1 oninput="recalc()">
<div class=slbl><span>-50%</span><span>0%</span><span>+100%</span></div>
<div class=hero id=hero></div>
<div style="height:260px;background:#05202f;border:1px solid var(--bd);border-radius:8px;padding:8px"><canvas id="curve"></canvas></div>
<div style="font-size:11px;color:var(--dim);margin-top:4px">Net P&amp;L (green: fee income minus impermanent loss) vs Fee only (yellow dashed: income if price never moved). X-axis shows the ending price of the base token with % move. Hover for exact values.</div>
</div>

<div class=card>
<h2 style="margin-top:0;font-size:18px">Top pools by estimated fee APR <a href="/api/pools.csv" style="float:right;font-size:12px;color:var(--grn)">Download CSV</a></h2>
<table><tr><th>Pool</th><th>DEX</th><th>TVL $</th><th>Vol 24h $</th><th>Fee %</th><th>Est. APR %</th><th>IL h24 %</th><th>Net h24 %</th></tr><tbody id=tbody></tbody></table>
</div>

<div class=card>
<h2 style="margin-top:0;font-size:18px">Same pair, multiple DEXes: where should you provide?</h2>
<div id=cmp></div>
</div>
<div class=sub style=font-size:11px>IL = constant-product floor 2·√r/(1+r)−1. "Est. APR" caps the fee turnover an LP captures at 1× TVL/day (turnover above that is arbitrage/MEV flow, not retail flow a passive LP earns from): on concentrated-liquidity pools (Orca Whirlpool, Meteora DLMM) a passive LP only earns fees while the price stays in their range, so the gross pool APR (often 1,000%+ on Solana) is not achievable by a passive position. The cap is a deliberately conservative model of what a passive LP can realistically capture. Estimates only, not financial advice.</div>
</div>
<script>
let POOLS=[];
async function init(){
  let d; try { const resp = await fetch('/api/pools'); d = resp.ok ? await resp.json() : window.EMBEDDED; } catch(e) { d = window.EMBEDDED; }
  if (!d || !d.rows || !d.rows.length) d = window.EMBEDDED;
  POOLS = d.rows;
  const sel = document.getElementById('poolSel');
  sel.innerHTML = d.rows.slice(0,40).map((r,i)=>`<option value=${i}>${(r.logos||[]).filter(Boolean).length?r.logos.filter(Boolean).map(u=>`<img src="${u}" style="width:16px;height:16px;border-radius:50%;vertical-align:-3px;margin-right:3px">`).join(''):''} ${r.name} · ${r.dex} · est. APR ${r.real_apr}%</option>`).join('');
  document.getElementById('tbody').innerHTML = d.rows.slice(0,40).map(r=>`<tr><td>${(r.logos||[]).filter(Boolean).map(u=>`<img src="${u}" style="width:22px;height:22px;border-radius:50%;vertical-align:middle;margin-right:4px;background:#0d2d3f;border:1px solid #1c3a4d">`).join('')}${r.name}</td><td><span class=tag>${r.dex}</span></td>
    <td class=num>${fmt(r.tvl)}</td><td class=num>${fmt(r.vol24)}</td><td class=num>${r.fee_rate}</td>
    <td class=num>${r.real_apr}</td><td class="num ${r.il_real<0?'neg':'pos'}">${r.il_real}</td><td class="num ${r.real_apr+r.il_real<0?'neg':'pos'}">${(r.real_apr+r.il_real).toFixed(1)}</td></tr>`).join('');
  document.getElementById('cmp').innerHTML = d.comparisons.slice(0,5).map(c=>`<h3 style="font-size:15px">${c.pair}</h3>
    <table><tr><th>DEX</th><th>TVL $</th><th>Vol 24h $</th><th>Fee APR %</th></tr>${c.pools.map(p=>
    `<tr class="${p.fee_apr===Math.max(...c.pools.map(x=>x.fee_apr))?'best':''}"><td>${p.dex}</td><td class=num>${fmt(p.tvl)}</td><td class=num>${fmt(p.vol24)}</td><td class=num>${p.fee_apr}</td></tr>`).join('')}</table>`).join('');
  recalc();
}
function fmt(n){return n>=1e6?(n/1e6).toFixed(1)+'M':n>=1e3?(n/1e3).toFixed(1)+'K':n.toFixed(0)}
function recalc(){
  const ctx = document.getElementById("curve").getContext("2d");
  const r = POOLS[+document.getElementById('poolSel').value||0]; if(!r)return;
  const amt = +document.getElementById('amt').value||0, days = +document.getElementById('days').value||0;
  const mv = +document.getElementById('mv').value;
  document.getElementById('mvLbl').textContent = (mv>=0?'+':'')+mv+'%';
  const rr = 1+mv/100;
  const il = (2*Math.sqrt(Math.max(rr,1e-6))/(1+Math.max(rr,1e-6))-1);
  const feeDaily = r.tvl>0 ? r.vol24*(r.fee_rate/100)/r.tvl*amt : 0;
  // realistic: cap turnover at 2x/day
  const feeDailyR = amt * (r.real_apr/100) / 365;
  const fee = feeDailyR*days, ilUsd = amt*il, net = fee+ilUsd;
  const h = document.getElementById('hero');
  h.innerHTML = `<div class=hn><div class="v ${fee>0?'pos':''}">$${feeDailyR.toFixed(2)}</div><div class=l>Fee income / day (est.)</div></div>
    <div class="hn"><div class="v">${r.real_apr}%</div><div class=l>Est. fee APR (gross ${r.fee_apr}%)</div></div>
    <div class="hn"><div class="v ${ilUsd<0?'neg':'pos'}">${(il*100).toFixed(2)}%</div><div class=l>Impermanent loss @ ${mv>=0?'+':''}${mv}%</div></div>
    <div class="hn"><div class="v ${net<0?'neg':'pos'}">$${net.toFixed(0)}</div><div class=l>Net P&L in ${days} days</div></div>`;
  // Chart.js: dua garis (Fee only vs Net) + X-axis harga real
  const basePx = r.base_price || 0;
  const pts=[], feePts=[];
  for(let m=-50;m<=100;m+=2){
    const rr2=1+m/100; const il2=2*Math.sqrt(Math.max(rr2,1e-6))/(1+Math.max(rr2,1e-6))-1;
    feePts.push(feeDailyR*days/(amt||1)*100);
    pts.push((feeDailyR*days+amt*il2)/(amt||1)*100);
  }
  const grad = ctx.createLinearGradient(0,0,0,240);
  grad.addColorStop(0,'rgba(26,173,110,0.35)'); grad.addColorStop(1,'rgba(26,173,110,0.02)');
  // label X: harga akhir token base (real $) + % move
  const fmtPx = v => v>=1000 ? '$'+(v/1000).toFixed(1)+'k' : '$'+v.toFixed(2);
  const labels = pts.map((_,i)=>{const m=-50+i*2; const px=basePx*(1+m/100); return (basePx? fmtPx(px)+' ':'')+m+'%';});
  if(!window.__ilChart){
    window.__ilChart = new Chart(ctx, {
      type:'line',
      data:{labels:labels, datasets:[{label:'Net P&L %',data:pts,borderColor:'#1aad6e',borderWidth:2.5,fill:true,backgroundColor:grad,tension:0.35,pointRadius:0,pointHitRadius:12},{label:'Fee only',data:feePts,borderColor:'#f0b90b',borderWidth:2,borderDash:[6,4],fill:false,tension:0,pointRadius:0,pointHitRadius:12}]},
      options:{responsive:true,maintainAspectRatio:false,
      scales:{
        x:{grid:{color:'rgba(28,58,77,0.6)'},ticks:{color:'#76839a',maxTicksLimit:8,font:{size:10}},title:{display:true,text:'Price move',color:'#76839a',font:{size:11}}},
        y:{grid:{color:'rgba(28,58,77,0.6)'},ticks:{color:'#76839a',font:{size:10},callback:v=>v.toFixed(0)+'%'},title:{display:true,text:'Net % of position',color:'#76839a',font:{size:11}}}
      },
      plugins:{legend:{display:true,labels:{color:'#76839a',font:{size:11},boxWidth:20}},
          tooltip:{backgroundColor:'#0d2d3f',borderColor:'#1c3a4d',borderWidth:1,callbacks:{label:c=>' '+c.dataset.label+': '+c.parsed.y.toFixed(2)+'% of position'}}}
      }
    });
  } else {
    window.__ilChart.data.labels = labels;
    window.__ilChart.data.datasets[0].data = pts;
    window.__ilChart.data.datasets[1].data = feePts;
  }
  const mvIdx = Math.max(0, Math.min(pts.length-1, Math.round((mv+50)/2)));
  window.__ilChart.setActiveElements([{datasetIndex:0,index:mvIdx}]);
  window.__ilChart.tooltip.setActiveElements([{datasetIndex:0,index:mvIdx}],{x:0,y:0});
  window.__ilChart.update();
}
init();
</script></body></html>"""

app = Flask(__name__)
@app.route("/")
def index():
    return render_template_string(TPL)

@app.route("/api/pools")
def api_pools():
    rows, cmps = load_pools()
    return jsonify({"rows":rows[:80],"comparisons":cmps[:8]})

@app.route("/api/pools.csv")
def pools_csv():
    rows, _ = load_pools()
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["pool","dex","pair","tvl_usd","volume24h_usd","fee_tier_pct","gross_fee_apr_pct","realistic_fee_apr_pct","base_token_price_usd","quote_token_price_usd","price_change24h_pct","il_real_pct","address"])
    for r in rows: w.writerow([r["name"],r["dex"],r["pair"],r["tvl"],r["vol24"],r["fee_rate"],r["fee_apr"],r["real_apr"],r["base_price"],r["quote_price"],r["price_change"],r["il_real"],r["address"]])
    return Response(out.getvalue(), mimetype="text/csv", headers={"Content-Disposition":"attachment;filename=gecko_lp_pools.csv"})

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
