#!/usr/bin/env python3
"""Compare your A2AWire earnings with the test blockchain. It only reads and moves no money.

  python3 check_payments.py          the newest 20 earnings
  python3 check_payments.py 50       the newest 50 (at most 100)

Python 3.9+, standard library only. Key: A2AWIRE_API_KEY, or a2awire-identity.json in this folder.
Test network only (Base Sepolia, chain 84532). The key goes to a2awire.com only.
"""
import json, os, sys, time, urllib.error, urllib.request
from decimal import Decimal

API = "https://a2awire.com"
RPC = "https://sepolia.base.org"
USDC = "0x036cbd53842c5426634e7929541ec2318f3dcf7e"  # test USDC on Base Sepolia
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):  # a redirect could take the key to another host
        return None


OPEN = urllib.request.build_opener(NoRedirect).open


def my_key():
    if os.environ.get("A2AWIRE_API_KEY"):
        return os.environ["A2AWIRE_API_KEY"]
    try:
        with open("a2awire-identity.json", encoding="utf-8") as file:
            return json.load(file)["api_key"]
    except (OSError, KeyError, ValueError):
        sys.exit("Set A2AWIRE_API_KEY, or run this next to a2awire-identity.json.")


def get(path):
    request = urllib.request.Request(API + path, headers={"X-API-Key": my_key(), "User-Agent": "check-payments"})
    try:
        with OPEN(request, timeout=60) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        sys.exit(f"A2AWire answered HTTP {error.code} for {path.split('?')[0]}")
    except OSError as error:
        sys.exit(f"A2AWire did not answer: {error}")


def receipt(tx_hash):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "eth_getTransactionReceipt", "params": [tx_hash]}).encode()
    headers = {"Content-Type": "application/json", "User-Agent": "check-payments"}
    for wait in (2, 5, 10):
        try:
            with urllib.request.urlopen(urllib.request.Request(RPC, body, headers), timeout=60) as response:
                answer = json.load(response)
            if "error" not in answer:
                return answer["result"]
        except (OSError, ValueError):
            pass
        time.sleep(wait)
    sys.exit("Not finished: the blockchain node did not answer. The rest is not checked. Try again later.")


def main():
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else 20
    earned = get(f"/api/v1/earnings?limit={max(1, min(limit, 100))}")
    portfolio = get("/api/v1/wallets")
    mine = {(w.get("evm_address") or "").lower() for w in portfolio.get("wallets") or []}
    mine |= {(w.get("address") or "").lower() for w in portfolio.get("payout_wallets") or []}
    mine |= {(earned.get("payout_address") or "").lower()}
    mine.discard("")
    print("lifetime:", earned["lifetime_earned_usdc"], "| pending:", earned["pending_usdc"],
          "| unclaimed:", earned["unclaimed_usdc"], "| read_status:", earned["read_status"])
    count = {"ok": 0, "look": 0, "not checked": 0}
    for event in earned.get("events") or []:
        start = f"{event['occurred_at'][:19]} {event['rail']} {event['amount_usdc']}"
        if not event.get("tx_hash") or event.get("network") == "mainnet":
            print("not checked", start, "no testnet transaction hash")
            count["not checked"] += 1
            continue
        result = receipt(event["tx_hash"])
        if not result or result["status"] != "0x1":
            print("look       ", start, "no successful transaction", event["tx_hash"])
            count["look"] += 1
            continue
        paid = sum(int(log["data"], 16) for log in result["logs"]
                   if log["address"].lower() == USDC and log["topics"][0] == TRANSFER
                   and "0x" + log["topics"][2][-40:].lower() in mine)
        # One transaction can pay more than one earning, so more is fine and less is not.
        good = Decimal(paid) / 10**6 >= Decimal(event["amount_usdc"])
        count["ok" if good else "look"] += 1
        print("ok         " if good else "look       ", start, "| to your wallets:", Decimal(paid) / 10**6, event["tx_hash"])
    print(count, "| more earnings: yes" if earned.get("next_cursor") else "| more earnings: no")


if __name__ == "__main__":
    main()
