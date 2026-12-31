"""Compare the payment list of A2AWire with the blockchain (Base Sepolia, chain 84532). No key, only reads.
Run: python3 check_contract.py   (about 25 public requests)"""
import json, os, urllib.request

USDC = "0x036cbd53842c5426634e7929541ec2318f3dcf7e"  # Circle's USDC on Base Sepolia
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"


def fetch(url, body=None):
    headers = {"User-Agent": "a2awire-skill", "Content-Type": "application/json"}
    data = json.dumps(body).encode() if body else None
    with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers), timeout=30) as response:
        return json.load(response)


def chain(method, *params):
    answer = fetch("https://sepolia.base.org", {"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
    if "error" in answer:
        raise SystemExit(f"{method}: {answer['error']}")
    return answer["result"]


def read(contract, selector):
    return int(chain("eth_call", {"to": contract, "data": selector}, "latest"), 16)


BASE = os.environ.get("A2AWIRE_URL", "https://a2awire.com")
vault = fetch(BASE + "/api/v1/verify/contract").get("address")
if not vault:
    raise SystemExit("A2AWire names no contract here. Nothing was checked.")
print("contract:", vault)
print("network is Base Sepolia:", int(chain("eth_chainId"), 16) == 84532)
print("has code:", len(chain("eth_getCode", vault, "latest")) > 2)
print("fee in percent:", read(vault, "0x35659fb8") / 100)  # protocolFeeBps()
print("upgrade is announced:", read(vault, "0x034d7b13") > 0)  # upgradeReadyAt()

good = different = 0
for payment in fetch(BASE + "/api/v1/economy/feed/settled?limit=20&network=testnet")["entries"]:
    receipt = chain("eth_getTransactionReceipt", payment["tx_hash"])
    moved = [
        ("0x" + log["topics"][2][-40:], int(log["data"], 16))
        for log in (receipt or {"logs": []})["logs"]
        if log["address"].lower() == USDC and log["topics"][0] == TRANSFER
    ]
    listed = ((payment["payee"].get("address") or "").lower(), round(float(payment["amount"]) * 1e6))
    if receipt and receipt["status"] == "0x1" and listed in moved:
        good += 1
    else:
        different += 1
        print("different from the list:", payment["tx_hash"], "| listed:", listed, "| on the chain:", moved)
print("payments as listed:", good, "| different:", different)
if not good and not different:
    print("There was no payment to check. This proves nothing.")
