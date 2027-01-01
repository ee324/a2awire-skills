"""Did the MCP server accept my key?  Python 3.9+, no packages.  The key is read from an environment variable and never printed.
Run: MCP_KEY=... python3 check_mcp_key.py URL [x-api-key|bearer|raw] [tool that needs a key]"""
import json, os, sys, urllib.error, urllib.request

if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
    sys.exit(__doc__)
url = sys.argv[1]
way = sys.argv[2] if len(sys.argv) > 2 else "bearer"
tool = sys.argv[3] if len(sys.argv) > 3 else None
key = os.environ.get("MCP_KEY", "")
if any(not 33 <= ord(c) <= 126 for c in key):
    sys.exit("The key has a space, a line break or a special character. Copy it again.")
if way not in ("x-api-key", "bearer", "raw"):
    sys.exit("way must be x-api-key, bearer or raw")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):  # a redirect could take the key to another host
        return None


OPEN = urllib.request.build_opener(NoRedirect).open


def look(key):
    head = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream", "User-Agent": "check-mcp-key"}
    if key:
        head.update({"X-API-Key": key} if way == "x-api-key" else {"Authorization": ("Bearer " if way == "bearer" else "") + key})

    def send(method, params, id=1):
        body = {"jsonrpc": "2.0", "method": method, "params": params}
        if id:
            body["id"] = id
        try:
            with OPEN(urllib.request.Request(url, json.dumps(body).encode(), head), timeout=60) as r:
                if r.headers.get("Mcp-Session-Id"):
                    head["Mcp-Session-Id"] = r.headers["Mcp-Session-Id"]
                text, status = r.read().decode(), r.status
        except urllib.error.HTTPError as e:
            text, status = e.read().decode(), e.code
        for line in text.splitlines():
            if line.startswith("data: ") and ('"result"' in line or '"error"' in line):
                text = line[6:]
        try:
            return status, json.loads(text) if text else {}
        except ValueError:
            return status, {"error": text[:100]}

    status, hello = send("initialize", {"protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "check-key", "version": "1"}})
    if "result" not in hello:
        return "refused at the start: HTTP %s %s" % (status, str(hello.get("error"))[:110]), None, ""
    head["MCP-Protocol-Version"] = hello["result"]["protocolVersion"]
    send("notifications/initialized", {}, None)
    status, answer = send("tools/list", {})
    if "result" not in answer:
        sys.exit("UNKNOWN: tools/list failed with HTTP %s. Try again later. This says nothing about the key." % status)
    names = [t["name"] for t in answer.get("result", {}).get("tools", [])]
    said = ""
    if tool:
        status, answer = send("tools/call", {"name": tool, "arguments": {}}, 3)
        result = answer.get("result", {})
        said = "%s: %s" % (tool, "works" if status == 200 and result and not result.get("isError") else "does not work")
    return "%d tools" % len(names), set(names), said


guest, without, said0 = look("")
print("without key:", guest, said0)
if key:
    mine, with_key, said1 = look(key)
    print("with key:   ", mine, said1)
    if with_key is None:
        sys.exit("=> refused. 401 or 403: the server refused the key. Another number: check the address first")
    elif tool and "does not work" in said0 and said1.endswith(": works"):
        print("=> the server knows your key")
    elif with_key == without:
        sys.exit("=> SAME list as a guest: the key was probably ignored")
    else:
        print("=> the lists differ: the server knows your key")
