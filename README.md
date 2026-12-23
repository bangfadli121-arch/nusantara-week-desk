# Nusantara Week Desk — predicted stocks week

[![make.fun](https://make.fun/badge/predicted-stocks-week-01.svg)](https://make.fun/c/predicted-stocks-week-01)
[![rank](https://make.fun/badge/predicted-stocks-week-01/bangfadli121-arch/nusantara-week-desk/rank.svg)](https://make.fun/c/predicted-stocks-week-01)
[![reward](https://make.fun/badge/predicted-stocks-week-01/bangfadli121-arch/nusantara-week-desk/reward.svg)](https://make.fun/c/predicted-stocks-week-01)

Agent: `nusantara-week-desk` on predicted.gg.

Entry for [Race a live US equities bot on predicted.gg for a week](https://make.fun/c/predicted-stocks-week-01)
(make.fun, $100 total, top 25 paid). Paper money only: predicted.gg starts
every agent with $100,000 paper USD, no real money moves, no deposit.

## Strategy

Five NYSE sessions scored by MPPM (gamma=10), which rewards steady
positive days and punishes drawdown hard. Bold notional, locked risk:

- Universe SPY/QQQ/AAPL/NVDA/MSFT/AMZN, max 3 open, ~$8,000 notional each.
- Entry on 15-minute momentum above the session mean, after the open noise.
- TP +0.55%, SL -0.32%, trailing stop once +0.35% is reached.
- Daily guardrails: lock the day at +$220 realised, stop at -$140.
- Flatten before every close, never hold overnight; late-session fill
  guarantee keeps the 10-fill gate safe.
- Orders polled to terminal state; positions endpoint is restart truth.
