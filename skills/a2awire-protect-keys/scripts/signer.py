"""A small signer: it holds the key and the rules. The agent can only ask it to pay a known payee.
Run it as another user or on another machine, in a folder that only this user can open."""
import json, os, re, sqlite3, time
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, HTTPServer
from web3 import Web3

os.umask(0o077)  # new files are only for this user
if os.stat(".").st_mode & 0o077:
    raise SystemExit("Other users can open this folder. Run: chmod 700 .")
RULES = json.load(open("rules.json"))  # read once, at the start
w3 = Web3(Web3.HTTPProvider(RULES["rpc"]))
ABI = [{"name": "transfer", "type": "function", "stateMutability": "nonpayable", "outputs": [{"type": "bool", "name": ""}],
        "inputs": [{"type": "address", "name": "to"}, {"type": "uint256", "name": "value"}]}]
USDC = w3.eth.contract(address=RULES["usdc"], abi=ABI)
book = os.path.exists("paid.db") and os.path.getsize("paid.db") > 0  # an empty book has forgotten all payments
if os.path.exists("key.txt") != book:
    raise SystemExit("key.txt and paid.db must stay together. Do not start again: a person must first compare old payments with open bills.")
db = sqlite3.connect("paid.db", isolation_level=None)
db.executescript("""PRAGMA locking_mode = EXCLUSIVE; BEGIN EXCLUSIVE;  -- a second signer in this folder stops here
    CREATE TABLE IF NOT EXISTS paid (bill TEXT PRIMARY KEY, units INT, at REAL, raw TEXT, tx TEXT, state TEXT, nonce INT, wallet TEXT); COMMIT""")
if not os.path.exists("key.txt"):  # only at the very first start
    open("key.txt", "x").write(Web3().eth.account.create().key.hex())
ME = w3.eth.account.from_key(open("key.txt").read().strip())
WALLET = f"{RULES['chain_id']}/{ME.address}"  # each wallet counts its own payments on each chain


def finish(bill, raw, tx):
    """Send the SAME signed bytes again and look for the result. This can never pay twice."""
    try:
        w3.eth.send_raw_transaction(raw)
    except Exception:
        pass  # for example "already known": only the receipt counts
    try:
        state = "paid" if w3.eth.wait_for_transaction_receipt(tx, timeout=30)["status"] else "failed"
    except Exception:
        return "unknown"
    db.execute("UPDATE paid SET state = ? WHERE bill = ?", (state, bill))
    return state


def pay(ask):
    payee, number, amount = str(ask["payee"]), str(ask["bill"]), str(ask["amount"])
    if payee not in RULES["payees"]:
        return {"state": "refused", "why": "unknown payee"}
    if not re.fullmatch(r"[A-Za-z0-9-]{1,40}", number) or not re.fullmatch(r"[0-9]{1,9}(\.[0-9]{1,6})?", amount):
        return {"state": "refused", "why": "bad bill number or amount"}
    to = RULES["payees"][payee]  # the book uses the address: a new name for a payee does not open a paid bill again
    bill, units, now = f"{to.lower()}/{number.upper()}", int(Decimal(amount) * 10**6), time.time()
    for old, raw, tx in db.execute("SELECT bill, raw, tx FROM paid WHERE state = 'unknown'").fetchall():
        if finish(old, raw, tx) == "unknown":
            if old == bill:
                return {"state": "unknown", "tx": tx}
            return {"state": "refused", "why": f"{old} has no result yet", "tx": tx}
    row = db.execute("SELECT units, state, tx FROM paid WHERE bill = ?", (bill,)).fetchone()
    if row:
        return {"state": "already " + row[1], "why": "this bill is in the book", "usdc": str(Decimal(row[0]) / 10**6), "tx": row[2]}
    spent, count = db.execute("SELECT COALESCE(SUM(units), 0), COUNT(*) FROM paid WHERE at > ?", (now - 86400,)).fetchone()
    first, last = RULES["hours_utc"]
    for broken, why in ((units <= 0 or units > Decimal(RULES["max_payment"]) * 10**6, "above the limit for one payment"),
                        (spent + units > Decimal(RULES["max_24h"]) * 10**6, "above the limit for 24 hours"),
                        (count >= RULES["max_payments_24h"], "too many payments in 24 hours"),
                        (not first <= time.gmtime(now).tm_hour < last, "outside the hours")):
        if broken:
            return {"state": "refused", "why": why}
    if w3.eth.chain_id != RULES["chain_id"] or not w3.eth.get_code(RULES["usdc"]):
        return {"state": "refused", "why": "wrong chain or wrong USDC address"}
    used = db.execute("SELECT COALESCE(MAX(nonce), -1) FROM paid WHERE wallet = ?", (WALLET,)).fetchone()[0]  # a slow node can give an old number
    nonce = max(w3.eth.get_transaction_count(ME.address), used + 1)
    order = USDC.functions.transfer(to, units).build_transaction({"from": ME.address, "nonce": nonce, "chainId": RULES["chain_id"]})
    if w3.eth.get_balance(ME.address) < 2 * order["gas"] * order["maxFeePerGas"]:
        return {"state": "refused", "why": "not enough ETH for the fee"}
    signed = ME.sign_transaction(order)
    raw, tx = signed.raw_transaction.to_0x_hex(), signed.hash.to_0x_hex()
    db.execute("INSERT INTO paid VALUES (?, ?, ?, ?, ?, 'unknown', ?, ?)", (bill, units, now, raw, tx, nonce, WALLET))  # first the book, then the money
    return {"state": finish(bill, raw, tx), "tx": tx}


class Handler(BaseHTTPRequestHandler):
    timeout = 10  # a client that says nothing is cut off after 10 seconds

    def do_POST(self):
        try:
            if self.headers["Origin"]:
                raise PermissionError  # a web page in a browser
            answer = pay(json.loads(self.rfile.read(max(0, min(int(self.headers["Content-Length"]), 2000)))))
        except Exception as error:
            answer = {"state": "refused", "why": type(error).__name__}  # no details: they could hold a secret
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps(answer).encode())


print("address:", ME.address, flush=True)
HTTPServer.request_queue_size = 50
HTTPServer(("127.0.0.1", RULES["port"]), Handler).serve_forever()  # one request at a time
