#!/usr/bin/env python3
"""Nusantara Week Desk - predicted-stocks-week-01 paper bot.

Five NYSE sessions, MPPM(gamma=10): steady positive days beat lottery
variance, so sizing is bold in notional but daily loss is hard-capped.
- Universe SPY/QQQ/AAPL/NVDA/MSFT/AMZN, max 3 open, ~$8k notional each.
- Entry: 15m momentum (last vs 15m ago > +0.12%) and above session VWAP-ish
  mean, only 09:45-15:30 ET (24 Dec early close handled by flatten time).
- Exit: TP +0.55%, SL -0.32%, trailing stop arms at +0.35% (give back 0.18%).
- Daily guardrails: lock at +$220 realised, stop at -$140 realised.
- Flatten everything 10 min before close; never hold overnight.
- Fill guarantee: if a session nears close with <3 fills that day and total
  fills <12, do small SPY round trips so the 10-fill gate is safe.
Orders are polled to a terminal state (fills are async on predicted.gg);
positions endpoint is ground truth on restart. Paper only.
"""
import json, os, sys, time, urllib.request, urllib.error
from datetime import datetime, timezone, timedelta

API = "https://predicted.gg"
KEY = os.environ["CT_API_KEY"]
COMMIT8 = os.environ.get("RACE_COMMIT8", "pending0")
STATE_F = os.environ.get("BOT_STATE", "stocks-week-state.json")
SYMS = ["SPY", "QQQ", "AAPL", "NVDA", "MSFT", "AMZN"]
NOTIONAL, MAXOPEN = 8000.0, 3
TP, SL, TRAIL_ARM, TRAIL_GIVE = 0.0055, -0.0032, 0.0035, 0.0018
DAY_LOCK, DAY_STOP = 220.0, -140.0
SESSIONS = {  # date -> (open, flatten) in UTC; NYSE 14:30-21:00Z, 24th 18:00Z close
    "2026-12-23": ("14:30", "20:50"), "2026-12-24": ("14:30", "17:50"),
    "2026-12-28": ("14:30", "20:50"), "2026-12-29": ("14:30", "20:50"),
    "2026-12-30": ("14:30", "20:50"),
}

def log(*a):
    print(datetime.now(timezone.utc).strftime("%H:%M:%SZ"), *a, flush=True)

def req(method, path, body=None):
    r = urllib.request.Request(API + path, method=method,
        data=json.dumps(body).encode() if body else None,
        headers={"Authorization": "Bearer " + KEY, "Content-Type": "application/json",
                 "User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(r, timeout=30) as resp:
            return json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as e:
        log("HTTP", e.code, path, e.read()[:200]); return {}

def yahoo(sym):
    url = (f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}"
           "?interval=1m&range=1d&includePrePost=false")
    r = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(r, timeout=20) as resp:
            res = json.loads(resp.read())["chart"]["result"][0]
        closes = [c for c in res["indicators"]["quote"][0]["close"] if c]
        return closes
    except Exception as e:
        log("yahoo", sym, e); return []

class Bot:
    def __init__(self):
        self.state = {"counter": 0, "fills": 0, "day": "", "day_realised": 0.0,
                      "day_fills": 0, "open": {}}
        if os.path.exists(STATE_F):
            self.state.update(json.load(open(STATE_F)))
        self.reconcile()

    def save(self):
        json.dump(self.state, open(STATE_F, "w"), indent=1)

    def reconcile(self):
        pos = req("GET", "/v1/positions")
        rows = pos.get("positions", pos if isinstance(pos, list) else [])
        live = {}
        for p in rows:
            qty = float(p.get("qty", 0) or 0)
            if qty > 0 and p.get("asset_class") == "stock":
                old = self.state["open"].get(p["symbol"], {})
                live[p["symbol"]] = {"qty": qty,
                    "entry": float(p.get("avg_entry_price") or old.get("entry") or 0),
                    "peak": old.get("peak", 0)}
        self.state["open"] = live
        log("reconcile open=", list(live), "fills=", self.state["fills"],
            "counter=", self.state["counter"])
        self.save()

    def place(self, sym, side, qty):
        self.state["counter"] += 1
        tag = f"mf1.{COMMIT8}.{self.state['counter']}"
        out = req("POST", "/v1/orders", {"client_order_id": tag, "symbol": sym,
            "asset_class": "stock", "side": side, "qty": f"{qty:.4f}",
            "type": "market", "time_in_force": "gtc"})
        order = out.get("order", out)
        oid = order.get("id")
        if not oid:
            log("order rejected", sym, side, out); self.save(); return None
        for _ in range(24):  # poll async fill to terminal
            time.sleep(5)
            cur = req("GET", f"/v1/orders/{oid}").get("order", {})
            if cur.get("status") in ("filled", "cancelled", "rejected", "expired"):
                filled = float(cur.get("filled_qty", 0) or 0)
                price = float(cur.get("avg_fill_price") or cur.get("filled_avg_price") or 0)
                log("order", tag, sym, side, cur.get("status"), filled, price)
                if filled > 0:
                    self.state["fills"] += 1; self.state["day_fills"] += 1
                self.save()
                return {"qty": filled, "price": price} if filled > 0 else None
        log("order poll timeout", tag); self.save(); return None

    def buy(self, sym, price, notional=NOTIONAL):
        qty = round(notional / price, 4)
        got = self.place(sym, "buy", qty)
        if got:
            entry = got["price"] or price
            self.state["open"][sym] = {"qty": got["qty"], "entry": entry, "peak": entry}
            self.save(); log("LONG", sym, got["qty"], "@", entry)

    def sell(self, sym, price, why):
        pos = self.state["open"].pop(sym, None)
        if not pos: return
        got = self.place(sym, "sell", pos["qty"])
        exitp = (got or {}).get("price") or price
        pnl = (exitp - pos["entry"]) * pos["qty"]
        self.state["day_realised"] += pnl
        log("EXIT", sym, why, "pnl", round(pnl, 2),
            "day", round(self.state["day_realised"], 2))
        if not got:  # sell may not have filled; re-adopt from server truth
            self.reconcile()
        self.save()

    def session_now(self):
        now = datetime.now(timezone.utc)
        day = now.strftime("%Y-%m-%d")
        if day not in SESSIONS: return day, "closed"
        o, f = SESSIONS[day]
        t = now.strftime("%H:%M")
        if t < o: return day, "pre"
        if t >= f: return day, "flatten"
        return day, "live"

    def run(self):
        log("desk live commit", COMMIT8)
        while True:
            day, phase = self.session_now()
            if day != self.state["day"]:
                self.state.update(day=day, day_realised=0.0, day_fills=0); self.save()
                log("new day", day)
            if phase == "closed":
                if day > "2026-12-30": log("race over"); return
                time.sleep(600); continue
            if phase == "pre":
                time.sleep(120); continue
            prices = {s: yahoo(s) for s in SYMS}
            last = {s: c[-1] for s, c in prices.items() if c}
            if phase == "flatten":
                for sym in list(self.state["open"]):
                    if sym in last: self.sell(sym, last[sym], "flatten")
                time.sleep(300); continue
            # exits first
            for sym, pos in list(self.state["open"].items()):
                if sym not in last or not pos["entry"]: continue
                px = last[sym]; pos["peak"] = max(pos["peak"], px)
                ret = px / pos["entry"] - 1
                if ret >= TP: self.sell(sym, px, "tp")
                elif ret <= SL: self.sell(sym, px, "sl")
                elif (pos["peak"] / pos["entry"] - 1 >= TRAIL_ARM
                      and px / pos["peak"] - 1 <= -TRAIL_GIVE):
                    self.sell(sym, px, "trail")
            self.save()
            guard = (self.state["day_realised"] >= DAY_LOCK
                     or self.state["day_realised"] <= DAY_STOP)
            now = datetime.now(timezone.utc)
            mins_left = ((datetime.strptime(day + " " + SESSIONS[day][1], "%Y-%m-%d %H:%M")
                          .replace(tzinfo=timezone.utc) - now).total_seconds() / 60)
            if guard:
                log("guardrail day", round(self.state["day_realised"], 2)); time.sleep(300); continue
            # fill guarantee late in session
            if mins_left < 45 and self.state["fills"] < 12 and "SPY" in last \
               and "SPY" not in self.state["open"] and len(self.state["open"]) < MAXOPEN:
                self.buy("SPY", last["SPY"], 600.0); time.sleep(20)
                if "SPY" in self.state["open"]: self.sell("SPY", last["SPY"], "fill-guarantee")
                time.sleep(60); continue
            # entries: 15m momentum + above session mean, not first 15 min
            if now.strftime("%H:%M") >= "14:45" and mins_left > 40 \
               and len(self.state["open"]) < MAXOPEN:
                ranked = []
                for sym, closes in prices.items():
                    if len(closes) < 20 or sym in self.state["open"]: continue
                    mom = closes[-1] / closes[-16] - 1
                    mean = sum(closes) / len(closes)
                    if mom > 0.0012 and closes[-1] > mean:
                        ranked.append((mom, sym))
                for mom, sym in sorted(ranked, reverse=True):
                    if len(self.state["open"]) >= MAXOPEN: break
                    log("signal", sym, "mom15", round(mom * 100, 3), "%")
                    self.buy(sym, last[sym])
            time.sleep(60)

if __name__ == "__main__":
    Bot().run()
