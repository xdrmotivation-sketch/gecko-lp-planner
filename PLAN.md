# Long Tail Hackathon — LP Position Planner (aktif build)

## Status 4 Des 2026
- API key Analyst plan [REDACTED] -> /home/agentuser/long-tail/.env (chmod 600), access ends 31 Des 2026
- Base URL pro-api.coingecko.com/api/v3, header x-cg-pro-api-key, on-chain endpoints VERIFIED (pools/trending/dexes 200 OK)
- Core CLI: lp_planner_v2.py (jalan, real data Solana — Raydium/Orca/Meteora/PumpSwap/Pancakeswap)
- Web dashboard: app.py + .venv (flask 3.1.3), http://localhost:5000 — VERIFIED 200, screenshot /home/agentuser/lp_planner_dashboard.png
- API endpoint /api/pools: rows=34, comparisons=3 (SOL/USDC multi-DEX)

## Fitur sudah jalan
- Fee APR dari volume h24 x fee tier (pool-name tier > per-DEX default; Raydium .25% Orca .30% Meteora .15%)
- IL konstant-product 2*sqrt(r)/(1+r)-1: kolom IL real (price change h24) + skenario +20%
- Same-pair comparison antar DEX (best fee APR ditandai)
- Filter sanity: TVL < $10k dibuang (fee APR memecong nonsense)

## TODO next
1. README end-to-end (runs from README requirement) + install script
2. Demo video script 3 menit (wajib? cek submission rules)
3. Submit ke Superteam track Trading & Financial Markets sebelum 15 Des
4. Progress post X tag @coingecko_api @superteam
5. Deployment publik (opsional: deploy dashboard biar juri bisa buka langsung)

## Link resmi
- Hackathon: superteam.fun/earn/hackathon/long-tail
- Klaim Analyst: tally.so/r/4arjxO (DONE)
- Track kita: listing/long-tail-trading-and-financial-markets-with-coingecko-data
- Results: 22 Des 2026. Prize $25K USDC + API plans; Track1 cash $3K/$2K/$1.25K


## Update 4 Des (sore)
- README.md DONE (end-to-end, math documented, quick start)
- GitHub repo public DONE: github.com/xdrmotivation-sketch/gecko-lp-planner (main + gh-pages; .env excluded via .gitignore)
- GitHub Pages LIVE: https://xdrmotivation-sketch.github.io/gecko-lp-planner/ (static snapshot; banner arahkan run lokal utk live data)
- Cloudflared/localhost.run/pinggy tunnel gagal (429 rate-limit / no URL) -> fallback GitHub Pages OK
- Submission requirements terverifikasi (dari track listing):
  * WAJIB: public GitHub repo + link live app/demo + demo video max 3 menit (YouTube/Loom/X)
  * Judging incl "Design and demo: clear UX & clear 3-minute story"
  * Solana integration: meaningful use of onchain data (kita: Coingecko onchain API Solana pools) - cukup
  * Submit di listing page sebelum deadline 15 Des
- Draft X progress post: /home/agentuser/long-tail/x_post.txt (user posting manual)

## Remaining
1. User: post X (draft siap) + record demo video 3 menit (bisa di-phase akhir)
2. Agent: CLMM IL model per price bin (nilai plus besar), grafik IL curve, input modal, filter UI
3. Snapshot gh-pages refresh berkala tiap ada perubahan signifikan
