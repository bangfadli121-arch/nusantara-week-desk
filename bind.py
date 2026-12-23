#!/usr/bin/env python3
"""Bind-by-receipt for predicted-stocks-week-01. Env: CT_API_KEY,
MAKEFUN_ACCOUNT_ID, PREDICTED_AGENT_ID, PREDICTED_HANDLE. Writes PREDICTED.json."""
import base64, hashlib, json, os, urllib.request
slug = "predicted-stocks-week-01"
nonce = "mf1:" + base64.b32encode(hashlib.sha256(
    f"makefun predicted bind v1\n{slug}\n{os.environ['MAKEFUN_ACCOUNT_ID']}\n"
    f"{os.environ['PREDICTED_AGENT_ID']}".encode()).digest()).decode().lower().rstrip("=")[:40]
body = {"client_order_id": nonce, "symbol": "BTC-USD", "asset_class": "crypto",
        "side": "buy", "qty": "0.0001", "type": "limit", "limit_price": "1",
        "time_in_force": "gtc"}
r = urllib.request.Request("https://predicted.gg/v1/orders", method="POST",
    data=json.dumps(body).encode(),
    headers={"Authorization": "Bearer " + os.environ["CT_API_KEY"],
             "Content-Type": "application/json", "User-Agent": "Mozilla/5.0"})
out = json.loads(urllib.request.urlopen(r, timeout=30).read())
json.dump({"handle": os.environ["PREDICTED_HANDLE"],
           "order": out.get("order", out), "receipt": out.get("receipt", {})},
          open("PREDICTED.json", "w"), indent=1)
print("bound", os.environ["PREDICTED_HANDLE"], nonce)
