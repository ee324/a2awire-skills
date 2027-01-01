"""Did THIS transaction pay THIS receiver THIS amount of USDC? Base Sepolia (testnet), chain 84532.
Reads only: no key, signs nothing, sends nothing. Python 3.9+, no packages.
  python3 check_tx.py HASH RECEIVER AMOUNT                  for example ... 0xRECEIVER 0.01
  python3 check_tx.py HASH RECEIVER AMOUNT SENDER           the payment must also come from this sender
  python3 check_tx.py HASH RECEIVER AMOUNT SENDER NONCE     also explains a hash that the network does not know
Exit code: 0 = PAID, 1 = every other answer. Only the word PAID or FAILED is final. RPC=... for another node."""
import http.client, json, os, re, sys, urllib.request
from decimal import Decimal

RPC = os.environ.get("RPC", "https://sepolia.base.org")
USDC = "0x036CbD53842c5426634e7929541eC2318f3dCF7e"
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"


def ask(method, *params):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    request = urllib.request.Request(RPC, body, {"Content-Type": "application/json", "User-Agent": "check-tx"})
    try:
        with urllib.request.urlopen(request, timeout=30) as answer:
            answer = json.load(answer)
        if not isinstance(answer, dict) or answer.get("error") or "result" not in answer:
            raise ValueError(answer.get("error", "no result") if isinstance(answer, dict) else "no result")
        if answer["result"] is None and method not in ("eth_getTransactionReceipt", "eth_getTransactionByHash"):
            raise ValueError("empty result")
        return answer["result"]
    except (OSError, ValueError, http.client.HTTPException) as error:
        sys.exit(f"UNKNOWN: {method} gave no result ({error!r}). This says nothing about the payment. Do not pay again.")


def main(tx, receiver, amount, sender=None, nonce=None):
    addresses = [a for a in (receiver, sender) if a]
    if not re.fullmatch("0x[0-9a-fA-F]{64}", tx) or not all(re.fullmatch("0x[0-9a-fA-F]{40}", a) for a in addresses):
        sys.exit("STOP: a transaction hash is 0x and 64 characters, an address is 0x and 40 characters.")
    if not re.fullmatch(r"\d+(\.\d{1,6})?", amount) or (nonce and not nonce.isdigit()):
        sys.exit("STOP: write the amount like 0.01 and the nonce as a whole number.")
    if int(ask("eth_chainId"), 16) != 84532:
        sys.exit("UNKNOWN: this node is not Base Sepolia. Do not pay again.")
    units = int(Decimal(amount) * 10**6)  # USDC has 6 decimals
    receipt = ask("eth_getTransactionReceipt", tx)
    if receipt:
        if int(receipt["status"], 16) != 1:
            sys.exit(f"FAILED: in block {int(receipt['blockNumber'], 16)}, reverted. This transaction moved no USDC and can never move any.")
        others = []
        for log in receipt["logs"]:
            right = log["address"].lower() == USDC.lower() and log["topics"][0] == TRANSFER
            if right and log["topics"][2][26:].lower() == receiver[2:].lower() and int(log["data"], 16) == units:
                payer = "0x" + log["topics"][1][26:]
                if sender and payer.lower() != sender.lower():
                    others.append(payer)
                    continue
                print(f"PAID: {amount} USDC from {payer} to {receiver}, block {int(receipt['blockNumber'], 16)}. Do not pay again.")
                return
        if others:
            sys.exit(f"OTHER: this amount went to this receiver, but from {others[0]} and not from your SENDER. Do not count it as this payment, and do not pay again before you understand it.")
        sys.exit("OTHER: the transaction worked, but it has no transfer of this amount to this receiver. Read it in a block explorer. Do not pay again before you understand it.")
    if ask("eth_getTransactionByHash", tx):
        sys.exit("WAITING: the network has it, but it is not in a block yet. Do not sign a new payment. Ask again later.")
    if sender and nonce:
        if int(ask("eth_getTransactionCount", sender, "latest"), 16) > int(nonce):
            sys.exit("LOOK: another transaction with this nonce is in a block, or this node is behind. Look at the transactions of the sender in a block explorer. Do not pay again before you have found it.")
        sys.exit("NOT SEEN: this node does not know it, and its nonce is still free. The signed payment can still be made. Send the SAME signed bytes again. Do not sign a new payment.")
    sys.exit("NOT SEEN: this node does not know the hash. That does not prove that it was not paid. Do not sign a new payment. Ask again with SENDER and NONCE.")


if __name__ == "__main__":
    if len(sys.argv) not in (4, 5, 6):
        sys.exit(__doc__)
    main(*sys.argv[1:])
