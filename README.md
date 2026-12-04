# Gecko LP Planner

**LP Position Planner & Impermanent Loss Dashboard for Solana DEXes** built with the [Coingecko Onchain API](https://www.coingecko.com/en/api) for the **Long Tail Hackathon** (Coingecko × Superteam Earn), Trading & Financial Markets track.

## What it does

Helps a liquidity provider answer two questions **with real on-chain data**, before depositing a single dollar:

1. **Where is the fee income actually better?** Compare the same trading pair across DEXes (Orca, Raydium, Meteora, PumpSwap, PancakeSwap V3 …) using live 24h volume × fee tier ÷ TVL.
2. **What does a price move cost me?** Impermanent loss computed from each pool's real 24h price change, plus a user-definable stress scenario (e.g. +20%).

Judging criteria addressed directly: *numbers must be correct and risk must be visible*. Every row shows fee APR, real-h24 IL, net result, and a stress-test column side by side.

## Quick start

```bash
# 1. Get a (free or paid) Coingecko API key: https://www.coingecko.com/en/api
# 2. Clone and run
git clone <repo-url> && cd long-tail
uv venv .venv && uv pip install --python .venv/bin/python flask
echo "COINGECKO_API_KEY=CG-xxxxxxxx" > .env

# 3. CLI: top pools by fee APR + same-pair comparison
.venv/bin/python lp_planner_v2.py --top 12 --scenario 20

# 4. Web dashboard
.venv/bin/python app.py
# -> http://localhost:5000
```

Requires Python 3.10+ and `uv` (or plain `pip install flask`).

## The math (fully documented)

### Fee income
```
fee_income_24h = volume_usd_24h × fee_tier
fee_apr        = fee_income_24h / reserve_usd × 365 × 100
```
Fee tiers are taken from the pool name when present (e.g. `0.01%`), otherwise per-DEX defaults:

| DEX | default tier |
|---|---|
| Orca (Whirlpool) | 0.30% |
| Raydium AMM / CLMM | 0.25% |
| Meteora | 0.15% |
| PancakeSwap V3 (Solana) | 0.25% |

### Impermanent loss (constant-product floor)
```
r  = price_ratio  (e.g. 1.2 for a +20% move of token A vs token B)
IL = 2·√r / (1 + r) − 1
```
This is the *floor* for concentrated-liquidity positions: CL pools re-balance, so real IL differs but the CP model is the standard conservative benchmark. The dashboard shows **both** the real 24h IL (from each pool's actual price change) and a stress scenario.

### Sanity filters
- Pools with TVL < $10,000 are excluded: fee APR is meaningless there (a $2k pool can show 90,000% APR on one swap).
- Pools with zero 24h volume are excluded.

## API endpoints used

- `GET /onchain/networks/solana/pools` (paginated, `include=dex,base_token,quote_token`)
- Pool attributes: `volume_usd.h24`, `reserve_in_usd`, `price_change_percentage.h24`, `name`
- Relationships: dex name, token symbols

Works on any Coingecko plan that includes on-chain data (Analyst plan and above).

## Web dashboard

Dark-themed single-page dashboard:
- **Top pools by fee APR** (weighted by real TVL via log-liquidity ranking so dust pools don't dominate)
- **Same-pair comparison**: the same pair on multiple DEXes side by side, best fee APR highlighted
- Columns: TVL, 24h volume, fee tier, fee APR, real-24h IL, net, stress-test IL @ ±N%, net

JSON API: `GET /api/pools` returns `{rows, comparisons}`.



## How Coingecko API is used

- `GET /onchain/networks/solana/pools` (paginated, `include=dex,base_token,quote_token`) — the only data source. Pool attributes used: `volume_usd.h24`, `reserve_in_usd`, `price_change_percentage.h24`, `name` (fee tier), relationships for DEX name and token symbols.
- Attribution shown on every page the data appears, per the Coingecko attribution guide.

## How Solana is used

- All pools in the planner are Solana mainnet DEX pools: Orca, Raydium, Meteora, PumpSwap, PancakeSwap V3 (Solana) and others, fetched through Coingecko's Solana network endpoint (`networks/solana`).
- Pool addresses (Solana program accounts) are included in the CSV export for on-chain verification on Solscan.

## Roadmap

- [ ] Concentrated-liquidity (CLMM) IL model per price bin
- [ ] Historical fee-APR time series (7d/30d)
- [ ] Wallet-connect position simulator
- [ ] Multi-network (Ethereum, Base, Arbitrum)

## Disclaimer

Data provided by Coingecko. Estimates are for research purposes only not financial advice. IL is model-based; actual LP returns depend on pool mechanics, price path, and liquidity distribution.

---
Built for the Long Tail Hackathon Dec 2026. Track: **Trading & Financial Markets**.
