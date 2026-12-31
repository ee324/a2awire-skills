"""Why does x402 still answer 402, and did I pay?  Python 3.9+, no packages. It sends no payment and needs no key.
  python3 why_402.py answer.txt                 explains the answer of the seller
  python3 why_402.py answer.txt payment.txt     also asks the chain if THIS payment moved money
Set RPC=... to a node of the network in the payment. Keep payment.txt private: until it ends, anybody can send it."""
import base64, http.client, json, os, sys, urllib.request

WHY = [  # part of the text -> what it means
    ("unexpected_settle_error", "A2AWire tried to collect the payment and does not know the result. MONEY CAN HAVE MOVED."),
    ("invalid_transaction_state", "The test on the chain failed. This also happens when this signature has ALREADY PAID."),
    ("facilitator_insufficient_balance", "The facilitator has no ETH for gas. Not your mistake."),
    ("insufficient_balance", "The buyer has too little USDC on this network."), ("insufficient_funds", "The buyer has too little USDC on this network."),
    ("nonce_already_used", "This payment was already used: you have probably PAID with it."),
    ("valid_before", "The payment is over, or ends in less than 6 seconds. It can have been paid before."),
    ("valid_after", "The payment is not valid yet. Check the clock of your computer."),
    ("recipient_mismatch", "You signed another receiver than payTo."), ("value_mismatch", "You signed another amount than the price."),
    ("signature", "Wrong signature: usually the domain name, the chain ID or another key."),
    ("No matching payment requirements", "'accepted' in your payment is not equal to the offer. Read a new offer and copy it."),
    ("settlement_pending", "The payment was SENT and nobody has seen it in a block yet. Look at the transaction."),
    ("simulation_failed", "The transfer failed in a test on the chain, without a known reason. Ask the chain below."),
    ("Facilitator", "The seller got no good answer from its facilitator. Not your mistake."), ("fetch failed", "The seller could not reach its facilitator. Not your mistake."),
    ("disconnected", "The seller lost the connection to its facilitator. Not your mistake."),
    ("header is required", "The seller did not see your payment. This seller speaks x402 version 1 and wants the header X-PAYMENT."),
    ("Payment required", "The seller did not see your payment: wrong header name (version 2 wants PAYMENT-SIGNATURE), no base64, or version 1."),
]

V1_USDC = {"base-sepolia": "0x036CbD53842c5426634e7929541eC2318f3dCF7e", "base": "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913"}

def safe(text): return ascii(str(text)[:200])[1:-1]  # the seller chose this text: no control characters in my terminal

def decode(text):
    try: value = json.loads(base64.b64decode(text + "=" * (-len(text) % 4)))
    except ValueError: value = {}
    return value if isinstance(value, dict) else {}

def rpc(method, *params):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    request = urllib.request.Request(os.environ.get("RPC", "https://sepolia.base.org"), body, {"Content-Type": "application/json", "User-Agent": "why-402"})
    answer = json.load(urllib.request.urlopen(request, timeout=20))
    if not answer.get("result") or answer["result"] == "0x": raise ValueError(answer.get("error", "no result"))
    return answer["result"]

def explain(raw):
    head, _, body = raw.replace("\r\n", "\n").partition("\n\n")
    lines = head.split("\n")
    headers = {k.strip().lower(): v.strip() for k, _, v in (line.partition(":") for line in lines[1:])}
    offer, result = decode(headers.get("payment-required", "")), decode(headers.get("payment-response", headers.get("x-payment-response", "")))
    print("status ", safe(lines[0]))
    if result.get("success"): return print("SELLER  says that it is paid, transaction", safe(result.get("transaction")))
    try: text = json.loads(body).get("error") or ""
    except (ValueError, AttributeError): text = body[:200]
    reason = result.get("errorReason") or result.get("errorMessage") or offer.get("error") or text or "(no reason given)"
    print("reason ", safe(reason))
    print("means  ", next((m for part, m in WHY if part in str(reason)), "Not a known reason. It says nothing about your money."))
    if result or "settle" in str(reason): print("step    SETTLE: the seller had accepted the payment and tried to collect it. MONEY CAN HAVE MOVED, whatever the reason says.")
    if result.get("transaction"): print("tx     ", safe(result["transaction"]))

def chain(payment):
    accepted, signed = payment.get("accepted", {}), payment["payload"]["authorization"]
    asset, network = accepted.get("asset") or V1_USDC[payment["network"]], accepted.get("network", payment.get("network"))
    known = {"base-sepolia": 84532, "base": 8453}  # the names of version 1
    wanted, node = known.get(network) or int(network.split(":")[1]), int(rpc("eth_chainId"), 16)
    if wanted != node: sys.exit("RESULT  UNKNOWN: the payment is for chain %d, but the node in RPC is chain %d." % (wanted, node))
    block = rpc("eth_getBlockByNumber", "latest", False)   # first the time, then the state AT THAT block
    data = "0xe94a0102" + signed["from"][2:].lower().zfill(64) + signed["nonce"][2:]
    used = int(rpc("eth_call", {"to": asset, "data": data}, block["number"]), 16)
    left = int(signed["validBefore"]) - int(block["timestamp"], 16)
    money = int(rpc("eth_call", {"to": asset, "data": "0x70a08231" + signed["from"][2:].lower().zfill(64)}, block["number"]), 16)
    print("chain   buyer has %.6f USDC, the payment is over %.6f USDC, time left %d s, used: %d" % (money / 1e6, int(signed["value"]) / 1e6, left, used))
    if used: print("RESULT  PAID (or canceled). Do NOT sign a new payment. Ask the seller for the result, with the transaction hash.")
    elif left >= 0: print("RESULT  NOT PAID YET, but it can still be paid for %d s. Do NOT sign a new one now. Wait until it ends. Or send the SAME payment again, but not if the signature, receiver, amount or network was wrong." % (left + 1))
    elif left >= -120: print("RESULT  TOO EARLY: the payment ended less than 2 minutes ago, and the last blocks can still change. Do NOT sign a new one. Ask again in 2 minutes.")
    else: print("RESULT  NOT PAID, and it never can be. Before you sign a new payment, run this for every other payment that you signed for this purchase.")

if len(sys.argv) < 2: sys.exit(__doc__)
try: explain(open(sys.argv[1]).read())
except (OSError, ValueError, RecursionError) as error: print("answer  I cannot read it (%s). MONEY CAN HAVE MOVED." % type(error).__name__)
if len(sys.argv) > 2:
    try: chain(decode(open(sys.argv[2]).read().strip()))
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError, http.client.HTTPException) as error: sys.exit("RESULT  UNKNOWN: %r. This says nothing about your money. Do NOT sign a new payment." % error)
