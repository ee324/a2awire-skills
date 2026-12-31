"""Find every USDC transfer TO an address since a time, on Base or Base Sepolia. Reads only, no key, sends nothing. Python 3.9+, no packages.
  python3 find_usdc.py 0xADDRESS 2026-12-31T12:00:00Z       run it again to go on: it remembers where it stopped
Settings: RPC (default https://sepolia.base.org), STEP (blocks per question, default 200), DB (default usdc.db), PAUSE (seconds, default 1)."""
import datetime, http.client, json, os, re, sqlite3, sys, time, urllib.error, urllib.request

RPC, PAUSE = os.environ.get("RPC", "https://sepolia.base.org"), float(os.environ.get("PAUSE", "1"))
USDC = {84532: "0x036CbD53842c5426634e7929541eC2318f3dCF7e", 8453: "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913"}
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"   # Transfer(address,address,uint256)


class Refused(Exception): """The node answered with an error, for example: too many blocks."""


def ask(method, *params):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": list(params)}).encode()
    for wait in (5, 10, 20, 40, 0):
        time.sleep(PAUSE)
        try:
            with urllib.request.urlopen(urllib.request.Request(RPC, body, {"Content-Type": "application/json", "User-Agent": "find-usdc"}), timeout=60) as r:
                answer = json.load(r)
            if answer.get("result") is not None: return answer["result"]
            raise Refused(str(answer.get("error", answer))[:200])
        except urllib.error.HTTPError as error:
            problem = f"HTTP {error.code} {error.read()[:200].decode(errors='replace')}"
            if error.code != 429 and error.code < 500: raise Refused(problem)
        except (OSError, ValueError, http.client.HTTPException) as error: problem = repr(error)
        if wait: print(f"  waiting {wait} s: {problem}", file=sys.stderr); time.sleep(wait)
    sys.exit(f"STOPPED: {problem}\nNothing is lost. Run the same command again later.")


def seconds(block): return int(ask("eth_getBlockByNumber", hex(block) if isinstance(block, int) else block, False)["timestamp"], 16)


def first_block(since, head):
    """The first block with a time >= since. There are never more than 5 blocks in a second, so the first guess is never too late."""
    low, width = max(0, head - (seconds(head) - since + 1) * 5), 10
    if low and seconds(low) >= since: low = 0                      # cannot happen on Base today; then search from the start
    while low + width < head and seconds(low + width) < since: low, width = low + width, width * 2
    high = min(low + width, head)
    while high - low > 1:
        middle = (low + high) // 2
        if seconds(middle) < since: low = middle
        else: high = middle
    return high


def transfers(token, address, first, last):
    """Yields (last block read, logs). Ranges touch but never overlap: the next one starts at the last block + 1."""
    good, bad, step = 0, None, int(os.environ.get("STEP", "200"))
    while first <= last:
        end = min(first + step - 1, last)
        try:
            logs = ask("eth_getLogs", {"address": token, "fromBlock": hex(first), "toBlock": hex(end), "topics": [TRANSFER, None, "0x" + address[2:].lower().zfill(64)]})
        except Refused as error:
            size = end - first + 1
            if size == 1: sys.exit(f"STOPPED: the node refuses even one block: {error}")
            print(f"  {size} blocks refused: {error}", file=sys.stderr)
            bad, good = size, good if good < size else 0
        else:
            yield end, logs
            first, good = end + 1, max(good, end - first + 1)
        if bad: step = (good + bad) // 2 if not good or bad - good > max(good // 10, 1) else good


def main(address, since):
    if not re.fullmatch("0x[0-9a-fA-F]{40}", address): sys.exit("STOP: the address must be 0x and 40 characters.")
    since = datetime.datetime.fromisoformat(since.replace("Z", "+00:00"))
    if since.tzinfo is None: sys.exit("STOP: write the time zone too, for example 2026-12-31T12:00:00Z (Z is UTC).")
    since = int(since.timestamp())
    chain = int(ask("eth_chainId"), 16)
    if chain not in USDC: sys.exit(f"STOPPED: this script does not know chain {chain}.")
    token, name = USDC[chain], f"{chain} {address.lower()} {since}"
    db = sqlite3.connect(os.environ.get("DB", "usdc.db"))
    db.execute("CREATE TABLE IF NOT EXISTS place(name TEXT PRIMARY KEY, next INTEGER)")
    db.execute("CREATE TABLE IF NOT EXISTS paid(name TEXT, block INTEGER, log INTEGER, tx TEXT, payer TEXT, units INTEGER, PRIMARY KEY(name, block, log))")
    head, final = (int(ask("eth_getBlockByNumber", tag, False)["number"], 16) for tag in ("latest", "finalized"))
    row = db.execute("SELECT next FROM place WHERE name=?", (name,)).fetchone()
    start = row[0] if row else first_block(since, head)
    print(f"chain {chain}, {'going on' if row else 'starting'} at block {start}, final up to {final}, newest {head}", file=sys.stderr)
    read = lambda logs: [(name, int(x["blockNumber"], 16), int(x["logIndex"], 16), x["transactionHash"], "0x" + x["topics"][1][26:], int(x["data"], 16)) for x in logs]
    for end, logs in transfers(token, address, start, final):
        with db:                                                   # payments and place are saved together, or not at all
            db.executemany("INSERT INTO paid VALUES(?,?,?,?,?,?)", read(logs))
            db.execute("INSERT OR REPLACE INTO place VALUES(?,?)", (name, end + 1))
    count = 0
    for row in db.execute("SELECT * FROM paid WHERE name=? ORDER BY block, log", (name,)): count += 1; print("final", *row[1:5], f"{row[5] / 1e6:.6f}")
    if head > final:                                               # not saved: these blocks can still change, so each run reads them again
        for _, logs in transfers(token, address, max(start, final + 1), head):
            for row in read(logs): count += 1; print("new  ", *row[1:5], f"{row[5] / 1e6:.6f}")

    print(f"{count} transfers found up to block {head}. An empty list does not prove that a payment failed: it can still be on its way.")

if __name__ == "__main__":
    if len(sys.argv) != 3: sys.exit(__doc__)
    try: main(*sys.argv[1:])
    except Refused as error: sys.exit(f"STOPPED: {error}\nNothing is lost. Run the same command again later.")
