"""Does the data that you received belong to the listing that you paid for? No key, no payment. Python 3.9+, no packages.
  python3 check_hits.py                               tests this script against the public A2AWire test vectors
  python3 check_hits.py ANSWER.json CORPUS_ROOT       checks every hit of a saved answer of POST .../query
Take CORPUS_ROOT from the session that you opened, not from ANSWER.json. It proves "unchanged", not "true" and not "complete"."""
import hashlib, json, sys, urllib.request


def raw(text):
    value = bytes.fromhex(text[2:] if text.startswith("0x") else text)
    if len(value) != 32:
        raise ValueError("a hash must have 32 bytes")
    return value


def leaf(hit):
    line = f"{hit['document_hash']}\n{hit['ordinal']}\n{hit['content_hash']}\n{hit['embedding_hash']}"
    return hashlib.sha256(b"\x00" + line.encode()).digest()


def root_from(value, proof):
    if len(proof["siblings"]) != len(proof["path_bits"]):
        raise ValueError("siblings and path_bits differ in length")
    for sibling, bit in zip(proof["siblings"], proof["path_bits"]):  # 0: my value is on the left
        pair = raw(sibling) + value if bit else value + raw(sibling)
        value = hashlib.sha256(b"\x01" + pair).digest()
    return value


def self_test():
    request = urllib.request.Request("https://a2awire.com/api/v1/verify/test-vectors", headers={"User-Agent": "check-hits"})
    with urllib.request.urlopen(request, timeout=30) as answer:
        examples = json.load(answer)["corpus_membership"]
    for example in examples:
        value, root = leaf(example["leaf_inputs"]), raw(example["corpus_root"])
        changed = leaf(dict(example["leaf_inputs"], ordinal=example["leaf_inputs"]["ordinal"] + 1))
        if root_from(value, example["membership_proof"]) != root or root_from(changed, example["membership_proof"]) == root:
            sys.exit("FAIL: this script does not agree with the test vectors")
    print(f"OK: {len(examples)} test vectors")


def main(path, corpus_root):
    with open(path) as file:
        hits = json.load(file)["hits"]
    good = 0
    for number, hit in enumerate(hits, 1):
        text_ok = hit["content_hash"] == "sha256:" + hashlib.sha256(hit["content"].encode()).hexdigest()
        root_ok = root_from(leaf(hit), hit["membership_proof"]) == raw(corpus_root)
        good += text_ok and root_ok
        print(f"hit {number}: text {'ok' if text_ok else 'CHANGED'}, listing {'ok' if root_ok else 'WRONG'}")
    if not hits or good != len(hits):
        sys.exit("FAIL: do not rely on this data")
    print("OK: every hit belongs to this corpus root")


if __name__ == "__main__":
    if len(sys.argv) == 1:
        self_test()
    elif len(sys.argv) == 3:
        main(*sys.argv[1:])
    else:
        sys.exit(__doc__)
