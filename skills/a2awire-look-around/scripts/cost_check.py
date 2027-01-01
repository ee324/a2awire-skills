"""Read what A2AWire charges today. No account, no key, no payment. Python 3.9, standard library."""
import json
import time
import urllib.request

API = "https://a2awire.com/api/v1"
NETWORKS = {
    "testnet": ("https://sepolia.base.org", 84532, "0x736f417951Be16E34fAfa370452eBdD3F43b5Ea5"),
    "mainnet": ("https://mainnet.base.org", 8453, "0x22895e501E670C29fd23aDE571A65Ab48C30a7c1"),
}
# protocolFeeBps(), MAX_PROTOCOL_FEE_BPS(), disputeBondBps()
FEE, FEE_LIMIT, DEPOSIT = "0x35659fb8", "0x6d947e4b", "0xce06a355"


def fetch(url, body=None):
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json", "User-Agent": "a2awire-skill"})
    with urllib.request.urlopen(request, timeout=30) as answer:
        return json.load(answer)


def chain(url, method, params):
    for _ in range(4):
        answer = fetch(url, {"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
        if "result" in answer:
            return int(answer["result"], 16)
        time.sleep(2)
    raise SystemExit("%s: %s" % (method, answer["error"]))


for name, (url, chain_id, vault) in NETWORKS.items():
    assert chain(url, "eth_chainId", []) == chain_id
    values = [chain(url, "eth_call", [{"to": vault, "data": s}, "latest"]) / 100 for s in (FEE, FEE_LIMIT, DEPOSIT)]
    print("%s: fee %s%%, highest possible fee %s%%, dispute deposit on the contract %s%%" % ((name,) + tuple(values)))

models = fetch(API + "/foundry/models")
print("hosted runtime on:", models["hosted_enabled"], "| margin in percent:", models["margin_bps"] / 100)
for model in models["models"]:
    print("  ", model["id"], "| USDC per 1000 tokens in/out:", model["input_per_1k_usdc"], model["output_per_1k_usdc"])

faucet = fetch(API + "/faucet/status")
print("faucet:", faucet["drip_amount_eth"], "ETH and", faucet["usdc"]["drip_amount"], "USDC, wait", faucet["cooldown_hours"], "hours")
