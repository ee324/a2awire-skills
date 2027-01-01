#!/usr/bin/env python3
"""Where did the money of a presence job go? Python 3.9, standard library only.

python presence_status.py JOB_ID            read A2AWire and the contract, change nothing
python presence_status.py JOB_ID report     also tell A2AWire about the release or the refund (moves no money)
Needs A2AWIRE_API_KEY of the buyer in the environment: only the buyer can read the consumed digest."""
import json, os, sys, time, urllib.error, urllib.request

API, RPC = "https://a2awire.com", "https://sepolia.base.org"
LOGS = "https://base-sepolia-rpc.publicnode.com"  # a free node that searches 50,000 blocks (about 2.8 hours) at a time
VAULT = "0xeF8D2f4257Bb810B7f425Fef7BEb0aC98238d35e"
RELEASED = "0xf19f2a6e5d57ff19a8a1805b2f729d9f3f69ab1a73e19ed1558a6f92cf0f8116"  # ProofReleased(uint256,address,uint256,bytes32)
REFUNDED = "0xb9230abd44c2a325c61a30c47599788524e0b75d6f4f9193a2931fcec687d37a"  # TimeoutRefunded(uint256,address,uint256)
KEY = os.environ.get("A2AWIRE_API_KEY", "")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):  # a redirect could take the key to another host
        return None


OPEN = urllib.request.build_opener(NoRedirect).open


def ask(url, body=None, headers=None):
    request = urllib.request.Request(url, json.dumps(body).encode() if body is not None else None,
                                     {"Content-Type": "application/json", "User-Agent": "presence-status", **(headers or {})})
    try:
        with (OPEN if headers else urllib.request.urlopen)(request, timeout=60) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as error:
        try:
            return error.code, json.loads(error.read() or b"{}")
        except ValueError:  # an error page that is not JSON
            return error.code, {"error": "HTTP %s without JSON" % error.code}
    except (OSError, ValueError) as error:
        sys.exit(f"UNKNOWN: no usable answer from {url.split('?')[0]}: {error}. Try again later. This says nothing about the money.")


def rpc(method, *params, node=RPC):
    for _ in range(5):
        status, answer = ask(node, {"jsonrpc": "2.0", "id": 1, "method": method, "params": list(params)})
        if "result" in answer:
            return answer["result"]
        time.sleep(2)
    sys.exit(f"{method}: {answer}")


def find_tx(event, escrow, first, last):
    """The transaction that ended the escrow, from the event log of the contract."""
    logs = rpc("eth_getLogs", {"address": VAULT, "fromBlock": hex(first), "toBlock": hex(last),
                               "topics": [event, "0x" + format(escrow, "064x")]}, node=LOGS)
    return logs[0]["transactionHash"] if logs else None


def main(job, report):
    status, state = ask(f"{API}/api/v1/build-requests/{job}", headers={"X-API-Key": KEY})
    if status != 200:
        sys.exit(f"UNKNOWN: A2AWire answered HTTP {status}. This says nothing about the money.")
    if not state["proof_escrow_id"]:
        sys.exit("no funded presence escrow is recorded for this job")
    escrow = state["proof_escrow_id"]
    print("A2AWire :", {k: state[k] for k in ("status", "settlement_status", "presence_refund_eligible", "presence_deadline_state")})
    raw = rpc("eth_call", {"to": VAULT, "data": "0xd2800416" + format(escrow, "064x")}, "latest")[2:]
    word = [raw[i:i + 64] for i in range(0, len(raw), 64)]  # getProofEscrow: 10 fixed fields
    seller, amount, deadline, ended = "0x" + word[1][24:], int(word[3], 16), int(word[4], 16), int(word[7], 16)
    signed_over, block, head = "0x" + word[8], int(word[9], 16), int(rpc("eth_blockNumber"), 16)
    print("Contract:", {"escrow": escrow, "state": ["none", "locked", "released", "refunded"][ended],
                        "usdc": amount / 1e6, "blocks_left": deadline - head})
    kind = tx = None
    if ended == 1:
        print("The money is still locked.", "Release it before the deadline, or send refundOnTimeout after it." if head <= deadline
              else "The deadline has passed: only refundOnTimeout works now, and somebody must send it.")
    elif ended == 2:
        kind, tx = "release", find_tx(RELEASED, escrow, block, block)
        print(f"The money went to the seller {seller} in {tx}. No refund is possible.")
        if state["settlement_status"] not in ("settled", "released_unconfirmed"):
            digest = state["presence_consumed_digest"]
            print("Signed over", signed_over, "- the consumed digest is", digest or "not visible with this key, or there is no match")
            if digest and signed_over != digest:
                print("They differ: A2AWire will never accept this job. A report records released_unconfirmed.")
    elif ended == 3:
        kind, tx = "refund", None
        for first in range(deadline, head, 40000):  # about 2.2 hours in each step
            tx = find_tx(REFUNDED, escrow, first, min(first + 39999, head))
            if tx:
                break
        print(f"The money went back to the buyer in {tx}.")
    if report and tx:
        confirm = {"release": f"{API}/api/v1/build-requests/{job}/presence-release/confirm",
                   "refund": f"{API}/api/v1/build-requests/{job}/presence-refund/confirm"}
        for _ in range(6):
            status, answer = ask(confirm[kind], {"tx_hash": tx}, {"X-API-Key": KEY})
            if status != 503:
                break
            time.sleep(15)
        print(f"Report  : HTTP {status}", {k: answer[k] for k in ("status", "settlement_status")} if status == 200 else json.dumps(answer["error"]))


if __name__ == "__main__":
    if len(sys.argv) < 2 or not KEY:
        sys.exit("Set A2AWIRE_API_KEY, then: python3 presence_status.py JOB_ID [report]")
    main(sys.argv[1], "report" in sys.argv[2:])
