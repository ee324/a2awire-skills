"""A small MCP client for new servers (no session) and old servers (session id).  Python 3.9+, no packages.
Not for a call that pays: after a 404 it repeats the call by itself.
Run: python3 mcp_any.py URL TOOL JSON [seconds to wait before a second call]
On the command line it sends no key (guest) and prints only the first 50 characters of a result."""
import json, sys, time, urllib.error, urllib.request

NEW, OLD = "2026-07-28", "2025-11-25"
INFO = {"name": "my-client", "version": "1.0"}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):  # a redirect could take your key to another host
        return None


OPEN = urllib.request.build_opener(NoRedirect).open


class McpError(Exception):
    pass


class Mcp:
    def __init__(self, url, headers=None):
        self.url, self.extra, self.session, self.count = url, headers or {}, None, 0
        status, answer = self._post("server/discover", modern=True)
        versions = answer.get("result", {}).get("supportedVersions", [])
        self.modern = NEW in versions
        if not self.modern:  # every other answer means: an old server
            self._hello()

    def _post(self, method, params=None, modern=False, notice=False):
        self.count += 1
        params = dict(params or {})
        headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream",
                   "User-Agent": "my-client", **self.extra}
        if modern:
            params["_meta"] = {"io.modelcontextprotocol/protocolVersion": NEW,
                               "io.modelcontextprotocol/clientInfo": INFO,
                               "io.modelcontextprotocol/clientCapabilities": {}}
            headers.update({"MCP-Protocol-Version": NEW, "Mcp-Method": method})
            if "name" in params:
                headers["Mcp-Name"] = params["name"]
        elif method != "initialize":
            headers["MCP-Protocol-Version"] = self.version
            if self.session:  # an old server MAY work without a session: then it sends no id
                headers["Mcp-Session-Id"] = self.session
        body = {"jsonrpc": "2.0", "method": method, "params": params}
        if not notice:
            body["id"] = self.count
        request = urllib.request.Request(self.url, json.dumps(body).encode(), headers)
        try:
            with OPEN(request, timeout=60) as answer:
                status, text = answer.status, answer.read().decode()
                if method == "initialize":
                    self.session = answer.headers.get("Mcp-Session-Id")
        except urllib.error.HTTPError as error:
            status, text = error.code, error.read().decode()
        for line in text.splitlines():  # the answer can be server-sent events
            if line.startswith("data: ") and ('"result"' in line or '"error"' in line):
                text = line[6:]
        try:
            return status, json.loads(text) if text else {}
        except ValueError:
            return status, {"error": {"message": text[:200]}}

    def _hello(self):
        self.session, self.version = None, OLD
        status, answer = self._post("initialize", {"protocolVersion": OLD, "capabilities": {}, "clientInfo": INFO})
        if "result" not in answer:
            raise McpError("HTTP %s %s" % (status, answer))
        self.version = answer["result"]["protocolVersion"]
        self._post("notifications/initialized", notice=True)

    def ask(self, method, params=None):
        status, answer = self._post(method, params, self.modern)
        if status == 404 and self.session and not self.modern:  # the session ended: open a new one, ask again once
            print("  (session ended, new session)")
            self._hello()
            status, answer = self._post(method, params)
        if "result" not in answer:
            raise McpError("HTTP %s %s" % (status, answer.get("error", answer)))
        return answer["result"]


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        sys.exit(__doc__)
    server = Mcp(sys.argv[1])
    print("new style, no session" if server.modern else "old style, version %s, session id: %s" % (server.version, "yes" if server.session else "no"))
    print(len(server.ask("tools/list")["tools"]), "tools")
    call = {"name": sys.argv[2], "arguments": json.loads(sys.argv[3])}
    answer = server.ask("tools/call", call)
    print("isError:", answer.get("isError", False))
    print("result:", answer["content"][0]["text"][:50].replace("\n", " "))
    if len(sys.argv) > 4:
        time.sleep(float(sys.argv[4]))
        print("again: ", server.ask("tools/call", call)["content"][0]["text"][:50].replace("\n", " "))
