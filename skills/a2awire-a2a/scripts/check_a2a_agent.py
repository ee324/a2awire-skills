"""Check an A2A agent: card, transport, version, one message.  Python 3.9+, no packages.
Run: python3 check_a2a_agent.py https://agent.example.com                  reads the card only
     python3 check_a2a_agent.py https://agent.example.com --send "hello"   sends ONE message too
A key, if the agent needs one: A2A_KEY=... (sent as "Authorization: Bearer")."""
import json, os, sys, urllib.error, urllib.request, uuid
from urllib.parse import urlsplit

PATHS = ["/.well-known/agent-card.json", "/.well-known/agent.json"]  # current, old
WHY = {
    -32700: "The agent could not read the JSON.",
    -32600: "The request has the wrong form.",
    -32601: "Unknown method. 1.0 says SendMessage, 0.3 says message/send. Use the names of the version in the card.",
    -32602: "Wrong fields. 1.0: role ROLE_USER, parts [{\"text\": ...}]. 0.3: role user, parts [{\"kind\": \"text\", \"text\": ...}]. messageId is needed.",
    -32603: "The agent itself failed. Look at its log.",
    -32001: "Task not found (standard meaning).", -32002: "The task cannot be cancelled any more.",
    -32003: "No push notifications.", -32004: "Not supported, for example a message to a finished task.",
    -32005: "The agent does not accept this kind of content.", -32006: "The code of the agent sent its events in a wrong order, or none.",
    -32009: "Wrong A2A version. Look at protocolVersion in the card.",
}
REASON = {"VERSION_NOT_SUPPORTED": -32009, "INVALID_PARAMS": -32602, "TASK_NOT_FOUND": -32001, "METHOD_NOT_FOUND": -32601}
HTTP = {401: "The agent wants a key.", 403: "The key is not allowed to do this.", 404: "Wrong address, or task not found.",
        405: "Wrong address or wrong HTTP method.", 415: "Wrong Content-Type.", 429: "Too many requests. Wait."}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):  # a redirect could take the key to another host
        return None


OPEN = urllib.request.build_opener(NoRedirect).open


def call(url, body=None, headers=None):
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, data, dict({"User-Agent": "a2a-check", "Accept": "application/json"}, **(headers or {})))
    try:
        with OPEN(request, timeout=60) as answer:
            status, text = answer.status, answer.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as error:
        status, text = error.code, error.read().decode("utf-8", "replace")
    except (urllib.error.URLError, OSError) as error:
        return 0, str(error)
    try:
        return status, json.loads(text)
    except ValueError:
        return status, text[:200]


def find_card(base):
    for path in PATHS:
        status, card = call(base + path)
        is_card = isinstance(card, dict) and "skills" in card and ("supportedInterfaces" in card or "url" in card)
        print("card  %s -> %s%s" % (path, status or "no connection: " + str(card), "" if is_card or status != 200 else ", but this is not an A2A card"))
        if is_card:
            return card
    sys.exit("No card found. Is this the root address of the agent?")


def interfaces(card):
    """The same shape for 1.0 and 0.3 cards: (transport, version, address)."""
    if "supportedInterfaces" in card:
        return [(i.get("protocolBinding"), i.get("protocolVersion", "1.0"), i["url"]) for i in card["supportedInterfaces"]]
    version = card.get("protocolVersion", "0.3")
    found = [(card.get("preferredTransport", "JSONRPC"), version, card["url"])]
    for extra in card.get("additionalInterfaces") or []:
        if (extra["transport"], version, extra["url"]) not in found:
            found.append((extra["transport"], version, extra["url"]))
    return found


def build(transport, version, url, text):
    old = version.startswith("0.")
    message = {"messageId": str(uuid.uuid4()), "role": "user" if old else "ROLE_USER",
               "parts": [{"kind": "text", "text": text}] if old else [{"text": text}]}
    if old:
        message["kind"] = "message"
    if transport == "JSONRPC":
        return url, {"jsonrpc": "2.0", "id": 1, "method": "message/send" if old else "SendMessage", "params": {"message": message}}
    if old:  # 0.3 over plain HTTP has other names for the same things
        message = {"messageId": message["messageId"], "role": "ROLE_USER", "content": [{"text": text}]}
    return url.rstrip("/") + ("/v1/message:send" if old else "/message:send"), {"message": message}


def explain(status, answer):
    if not isinstance(answer, dict):
        return "HTTP %s, no JSON: %s\n      %s" % (status, answer, HTTP.get(status, ""))
    error = answer.get("error")
    if error is None and status < 400:
        return None
    if not isinstance(error, dict):
        return "HTTP %s: %s\n      %s" % (status, json.dumps(answer)[:300], HTTP.get(status, ""))
    code = error.get("code")
    for detail in error.get("details") or []:  # plain HTTP puts the reason here
        code = REASON.get(detail.get("reason"), code)
    return "HTTP %s, code %s: %s\n      %s" % (status, code, error.get("message"), WHY.get(code) or HTTP.get(status) or "Not a standard code. Read the message and the documentation of the agent.")


def texts(parts):
    return " ".join(str(p["text"]) for p in parts or [] if p.get("text"))


def main():
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        sys.exit(__doc__)
    base = sys.argv[1].rstrip("/")
    card = find_card(base)
    print("name  %s | skills: %d | streaming: %s" % (card.get("name"), len(card["skills"]), card.get("capabilities", {}).get("streaming", False)))
    ways = interfaces(card)
    for transport, version, url in ways:
        print("way   %s, version %s, %s" % (transport, version, url))
    needs_key = bool(card.get("securityRequirements") or card.get("security"))
    print("key   %s" % ("the card asks for one" if needs_key else "the card does not ask for one"))
    if "--send" not in sys.argv:
        print("done  Nothing was sent. A message can start real work: read the skills first, then use --send.")
        return
    usable = [w for w in ways if w[0] in ("JSONRPC", "HTTP+JSON")]
    if not usable:
        sys.exit("This script speaks JSONRPC and HTTP+JSON only.")
    transport, version, url = usable[0]
    if urlsplit(url)[:2] != urlsplit(base)[:2] and "--other-host" not in sys.argv:
        sys.exit("stop  The card sends messages to another host: %s. If that is right, add --other-host. "
                 "If it says localhost, the card has the wrong url." % url)
    address, body = build(transport, version, url, sys.argv[sys.argv.index("--send") + 1])
    headers = {"Content-Type": "application/json", "A2A-Version": ".".join(version.split(".")[:2])}
    if os.environ.get("A2A_KEY") and urlsplit(url)[:2] == urlsplit(base)[:2]:  # never to another host
        headers["Authorization"] = "Bearer " + os.environ["A2A_KEY"]
    status, answer = call(address, body, headers)
    problem = explain(status, answer) if status else "no connection to %s: %s" % (address, answer)
    if problem:
        sys.exit("send  FAILED. " + problem)
    result = answer.get("result", answer)
    task = result.get("task") or (result if result.get("kind") == "task" or "status" in result else None)
    if task:
        state = task["status"]["state"]
        print("send  ok, a task: %s, state %s" % (task["id"], state))
        said = texts((task["status"].get("message") or {}).get("parts")) or texts(p for a in task.get("artifacts") or [] for p in a["parts"])
        print("      " + said[:300])
        if state.lower().endswith(("submitted", "working")):
            print("      Not finished yet. Read the task again later with its id.")
        if "completed" in state.lower():
            print("      The state says that the agent stopped. It does not prove that the work is right: read the answer.")
    else:
        message = result.get("message") if isinstance(result.get("message"), dict) else result
        print("send  ok, a direct message, no task to follow\n      " + texts(message.get("parts"))[:300])


main()
