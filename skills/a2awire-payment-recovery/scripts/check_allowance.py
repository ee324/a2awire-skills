"""May SPENDER take AMOUNT of USDC from OWNER now? Reads only: no private key, sends nothing. Python 3.9+, no packages.
  python3 check_allowance.py OWNER SPENDER 1.50
SPENDER is the address that calls transferFrom: usually a contract, not the shop that gets the money. RPC=... for another node."""
import http.client, json, os, re, sys, time, urllib.error, urllib.request
from decimal import Decimal

RPC = os.environ.get("RPC", "https://sepolia.base.org")
USDC = {84532: "0x036CbD53842c5426634e7929541eC2318f3dCF7e", 8453: "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913"}
APPROVAL = "0x8c5be1e5ebec7d5bd14f71427d1e84f3dd0314c0f7b2291e5b200ac8c7c3b925"
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"


def ask(method, *params):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": list(params)}).encode()
    request = urllib.request.Request(RPC, body, {"Content-Type": "application/json", "User-Agent": "check-allowance"})
    try:
        for wait in (3, 6, 12, 0):                                 # 429: the free node is busy, so wait and ask again
            try:
                with urllib.request.urlopen(request, timeout=30) as r: answer = json.load(r)
                break
            except urllib.error.HTTPError as error:
                if error.code != 429 or not wait: raise
                time.sleep(wait)
        if answer.get("result") in (None, "0x"): raise ValueError(answer.get("error", "empty answer"))
        return answer["result"]
    except (OSError, ValueError, http.client.HTTPException) as error: sys.exit(f"UNKNOWN: {method} gave no result ({error!r}). This says nothing about your payment.")


def pad(address): return address[2:].lower().zfill(64)


def main(owner, spender, amount):
    if not all(re.fullmatch("0x[0-9a-fA-F]{40}", a) for a in (owner, spender)): sys.exit("STOP: an address is 0x and 40 characters.")
    if not re.fullmatch(r"\d+(\.\d{1,6})?", amount) or Decimal(amount) == 0: sys.exit("STOP: write the amount like 1.50, more than 0, with at most 6 decimals.")
    chain = int(ask("eth_chainId"), 16)
    if chain not in USDC: sys.exit(f"UNKNOWN: this script does not know chain {chain}")
    token, units = USDC[chain], int(Decimal(amount) * 10**6)       # USDC has 6 decimals
    read = lambda data, block: int(ask("eth_call", {"to": token, "data": data}, block), 16)
    allowed, waiting = (read("0xdd62ed3e" + pad(owner) + pad(spender), block) for block in ("latest", "pending"))
    balance = read("0x70a08231" + pad(owner), "latest")
    print(f"chain {chain}, USDC {token}\nneeded {units} units, allowed {allowed}, balance {balance}")
    head = int(ask("eth_blockNumber"), 16)
    found = []
    for end in range(head, max(head - 1000, 0), -200):             # the last 1000 blocks, about 3 minutes
        found = ask("eth_getLogs", {"address": token, "fromBlock": hex(max(end - 199, 0)), "toBlock": hex(end), "topics": [[APPROVAL, TRANSFER], "0x" + pad(owner)]}) + found
    for log in found:
        kind = "approved" if log["topics"][0] == APPROVAL else "PAID to"
        print(f"  block {int(log['blockNumber'], 16)}: owner {kind} 0x{log['topics'][2][26:]} {int(log['data'], 16)} units, {log['transactionHash']}")
    paid = any(log["topics"][0] == TRANSFER for log in found if int(log["data"], 16))
    others = [log for log in found if log["topics"][0] == APPROVAL and log["topics"][2][26:] != pad(spender)[24:] and int(log["data"], 16)]
    if paid: return "LOOK FIRST. USDC left this wallet a moment ago, see above. If that was this payment, it is DONE: do not approve or pay again."
    if waiting < allowed: return "LOOK FIRST. A transaction that uses or changes this allowance is on its way. Do not send another one."
    older = "\nDid you try to pay before? Look for that payment in a block explorer first: this script saw only the last 1000 blocks (about 3 minutes)."
    if allowed >= units and balance >= units: return "ENOUGH. Allowance and balance are enough. This does not say that the payment is still open." + older
    if allowed >= units: return "NO. The allowance is enough, the balance is not (\"transfer amount exceeds balance\")." + older
    if waiting >= units: return "NOT YET. An approve is on its way. Wait for its block." + older
    if allowed and allowed * 10**6 <= units: return "NO. The allowance is about a million times too small: 1 USDC is 1000000 units." + older
    if others: return "NO. The owner approved another address, see above." + older
    return "NO. The allowance is too small. A used allowance also looks like this." + older


if __name__ == "__main__":
    if len(sys.argv) != 4: sys.exit(__doc__)
    print("ANSWER:", main(*sys.argv[1:]))
