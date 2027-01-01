"""Was this A2AWire escrow paid, refunded, or is the money still locked? Base Sepolia (testnet).
Reads only: no key, signs nothing, sends nothing. Python 3.9+, no packages.
  python3 check_escrow.py ESCROW_UUID          a direct escrow, id like 6527515d-...
  python3 check_escrow.py NUMBER VAULT         a data purchase: proof_escrow_id and escrow_contract_address of the session
Exit code: 0 = the contract gave a clear answer, 1 = no answer (UNKNOWN). UNKNOWN never means "not paid"."""
import http.client, json, re, sys, urllib.error, urllib.request
from decimal import Decimal

API, RPC = "https://a2awire.com", "https://sepolia.base.org"
DIRECT = "0x736f417951Be16E34fAfa370452eBdD3F43b5Ea5"  # EscrowVault: direct escrows
PROOF = {"0xeF8D2f4257Bb810B7f425Fef7BEb0aC98238d35e".lower(),  # live vault for data purchases
         "0xBE9138464a69290f88583c3397dc939DF3641E2c".lower()}  # its retired first version
DIRECT_STATUS = ["NONE", "LOCKED", "PAID TO THE SELLER", "REFUNDED TO THE BUYER", "DISPUTED ON THE CONTRACT (locked)", "CANCELLED (refunded to the buyer)"]
PROOF_STATUS = ["NONE", "LOCKED", "PAID TO THE SELLER", "REFUNDED TO THE BUYER"]


def unknown(why):
    sys.exit(f"UNKNOWN: {why}\nThis does not say that the payment failed. Do not pay again.")


def fetch(url, body=None):
    request = urllib.request.Request(url, json.dumps(body).encode() if body else None,
                                     {"Content-Type": "application/json", "User-Agent": "check-escrow"})
    try:
        with urllib.request.urlopen(request, timeout=30) as answer:
            return json.load(answer)
    except urllib.error.HTTPError as error:
        unknown(f"HTTP {error.code}: {error.read().decode(errors='replace')[:300]}")
    except (OSError, ValueError, http.client.HTTPException) as error:
        unknown(repr(error))


def read_chain(contract, selector, number):
    call = {"to": contract, "data": f"{selector}{number:064x}"}
    answer = fetch(RPC, {"jsonrpc": "2.0", "id": 1, "method": "eth_call", "params": [call, "latest"]})
    data = (answer.get("result") or "")[2:]
    if not data:
        unknown(f"the contract {contract} gave no escrow {number}: {answer.get('error', 'empty answer')}")
    return [int(data[i:i + 64], 16) for i in range(0, len(data), 64)]


def main(args):
    if len(args) == 2 and args[0].isdigit():
        number, vault = int(args[0]), args[1]
        if vault.lower() not in PROOF:
            unknown("this script does not know that vault address")
        words = read_chain(vault, "0xd2800416", number)  # getProofEscrow(uint256)
        buyer, seller, _, amount, deadline = words[:5]
        status, record = PROOF_STATUS[words[7]], "not asked"
    elif len(args) == 1 and re.fullmatch(r"[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", args[0]):
        saved = fetch(f"{API}/api/v1/verify/escrow/{args[0]}")
        record = saved["status"]
        if any("sepolia" not in str(link) for link in (saved.get("explorer_tx_urls") or {}).values()):
            unknown("this escrow is not on Base Sepolia, and this script reads only that network")
        if not saved.get("on_chain_id"):
            unknown(f"A2AWire has no contract number for this escrow. Its record says {record!r}, fund transaction {saved.get('fund_tx_hash')}")
        now = fetch(f"{API}/api/v1/verify/contract").get("address") or ""
        if now.lower() != DIRECT.lower():
            unknown("A2AWire now uses another vault than this script knows")
        number, vault = int(saved["on_chain_id"]), DIRECT
        words = read_chain(vault, "0x7d19e596", number)  # getEscrow(uint256)
        buyer, seller, amount, _, deadline = words[:5]
        status = DIRECT_STATUS[words[6]]
        if Decimal(str(saved["amount"])) * 10**6 != amount:
            unknown(f"escrow {number} on {vault} has another amount than the record. It can be another contract")
    else:
        sys.exit(__doc__)
    print(f"escrow    {number} on {vault}\ncontract  {status}\nA2AWire   {record}\namount    {Decimal(amount) / 10**6} USDC\n"
          f"buyer     0x{buyer:040x}\nseller    0x{seller:040x}\ndeadline  block {deadline}")


if __name__ == "__main__":
    main(sys.argv[1:])
