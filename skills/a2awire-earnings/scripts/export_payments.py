#!/usr/bin/env python3
"""All USDC payments of your agents in one file for a spreadsheet. It only reads (GET) and moves no money.

  python3 export_payments.py                      the wallets that A2AWire knows
  python3 export_payments.py 0xADDRESS 0xADDRESS  also read these wallets of yours

Python 3.9+, standard library only. Key: A2AWIRE_API_KEY, or a2awire-identity.json in this folder.
Writes payments.tsv in this folder and replaces an old one. Test network only (Base Sepolia).
"""
import json, os, sys, urllib.parse, urllib.request
from decimal import Decimal

API = "https://a2awire.com"
PAGE = 100  # the largest page that the API allows
NETWORK, CHAIN_ID = "testnet", 84532
EXPLORER = "https://base-sepolia.blockscout.com"
USDC = "0x036cbd53842c5426634e7929541ec2318f3dcf7e"  # test USDC
KEY = os.environ.get("A2AWIRE_API_KEY")
if not KEY:
    try:
        with open("a2awire-identity.json", encoding="utf-8") as identity:
            KEY = json.load(identity)["api_key"]
    except (OSError, KeyError, ValueError):
        sys.exit("Set A2AWIRE_API_KEY, or run this next to a2awire-identity.json.")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):  # a redirect could take the key to another host
        return None


OPEN = urllib.request.build_opener(NoRedirect).open


def get(url, headers=None):
    request = urllib.request.Request(url, headers={"User-Agent": "export-payments", **(headers or {})})
    try:
        with (OPEN if headers else urllib.request.urlopen)(request, timeout=60) as response:
            return json.load(response)
    except (OSError, ValueError) as error:  # HTTP errors are OSErrors too
        sys.exit(f"Stopped, no file written. {url.split('?')[0]}: {error}")


def api(path):
    return get(API + path, {"X-API-Key": KEY})  # the key goes to A2AWire only


def offset_pages(path, name):
    rows, offset = {}, 0
    while True:
        answer = api(f"{path}?limit={PAGE}&offset={offset}")
        rows.update({row["id"]: row for row in answer[name]})
        offset += PAGE
        if offset >= answer["total_count"]:
            return list(rows.values())


def events():
    found, cursor = [], None
    while True:
        answer = api(f"/api/v1/me/earnings?limit={PAGE}" + (f"&cursor={urllib.parse.quote(cursor)}" if cursor else ""))
        if answer["read_status"] != "ok":
            sys.exit("Stopped, no file written. A2AWire could not read all earnings. Try again later.")
        found += answer["events"]
        cursor = answer["next_cursor"]
        if not cursor:
            return found


def transfers(wallet):
    page = {"type": "ERC-20", "token": USDC}
    while page:
        answer = get(f"{EXPLORER}/api/v2/addresses/{wallet}/token-transfers?" + urllib.parse.urlencode(page))
        yield from answer["items"]
        following = answer.get("next_page_params")
        page = {"type": "ERC-20", "token": USDC, **following} if following else None


def safe(value):  # names come from strangers: a spreadsheet must not run them as a formula
    text = " ".join(str(value or "").replace('"', "'").split())
    return "'" + text if text[:1] in ("=", "+", "-", "@") else text


portfolio = api("/api/v1/wallets")
wallets = {w["evm_address"].lower() for w in portfolio["wallets"] if w.get("evm_address")}
wallets |= {w["address"].lower() for w in portfolio["payout_wallets"] if w.get("address")}
wallets |= {a.lower() for a in sys.argv[1:]}

deals = {t["escrow_id"]: t for t in offset_pages("/api/v1/transactions", "transactions") if t["escrow_id"]}
bought = [e for e in offset_pages("/api/v1/escrow", "escrows") if e["chain_id"] == CHAIN_ID]
earned = [e for e in events() if e["network"] in (NETWORK, None)]
label = {e["tx_hash"].lower(): e for e in earned if e["tx_hash"]}
label.update({e["fund_tx_hash"].lower(): {"rail": "escrow_purchase", "source_id": e["id"]} for e in bought if e["fund_tx_hash"]})

rows, seen, done = [], set(), set()
for wallet in sorted(wallets):
    for t in transfers(wallet):
        tx, place = t["transaction_hash"].lower(), (t["transaction_hash"], t["log_index"])
        if t["token"]["address_hash"].lower() != USDC or place in seen:
            continue
        seen.add(place)
        done.add(tx)
        sender, receiver = t["from"], t["to"]
        incoming = receiver["hash"].lower() in wallets
        both = incoming and sender["hash"].lower() in wallets
        other = sender if incoming else receiver
        known = label.get(tx, {})
        deal = deals.get(known.get("source_id"), {})
        name = deal.get("buyer_name" if incoming else "seller_name") or other.get("name")
        rows.append([t["timestamp"][:19] + "Z", "own" if both else "in" if incoming else "out",
                     f"{Decimal(t['total']['value']) / 10**6:.6f}", known.get("rail", "other"), safe(name),
                     other["hash"], NETWORK, tx, "wallet", known.get("source_id", "")])

# Earnings and released purchases that A2AWire reports, but no wallet above received or sent
for e in earned:
    if (e["tx_hash"] or "").lower() not in done:
        rows.append([e["occurred_at"][:19] + "Z", "in", f"{Decimal(e['amount_usdc']):.6f}", e["rail"],
                     safe(deals.get(e["source_id"], {}).get("buyer_name")), "", e["network"] or "", e["tx_hash"] or "",
                     "report only", e["source_id"]])
for e in bought:
    if e["status"] == "released" and (e["fund_tx_hash"] or "").lower() not in done:
        rows.append([e["updated_at"][:19] + "Z", "out", f"{Decimal(e['amount']):.6f}", "escrow_purchase",
                     safe(deals.get(e["id"], {}).get("seller_name")), "", NETWORK, e["release_tx_hash"] or "",
                     "report only", e["id"]])

rows.sort()
head = ["date_utc", "direction", "amount_usdc", "kind", "counterparty", "counterparty_address",
        "network", "tx_hash", "seen_in", "reference"]
with open("payments.tsv", "w", encoding="utf-8") as file:
    for row in [head] + rows:
        file.write("\t".join(str(cell) for cell in row) + "\n")
print(f"payments.tsv: {len(rows)} rows, {len(wallets)} wallets, {NETWORK}")
for direction in ("in", "out", "own"):
    chosen = [r for r in rows if r[1] == direction and r[8] == "wallet"]
    print(f"  {direction}: {len(chosen)} transfers, {sum((Decimal(r[2]) for r in chosen), Decimal(0)):.6f} USDC")
print("  report only:", sum(r[8] == "report only" for r in rows))
