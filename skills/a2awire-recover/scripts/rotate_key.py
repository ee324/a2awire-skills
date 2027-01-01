"""Replace the API key of one agent. The old key stops at once. Python 3.9, no packages.
Dry run:  python3 rotate_key.py a2awire-identity.json
For real: python3 rotate_key.py a2awire-identity.json --send
The file is JSON with agent_id, api_key and owner_key. The new key goes into the same file (mode 0600), never on the screen."""
import http.client, json, os, sys, urllib.error, urllib.request

API = os.environ.get("A2AWIRE_URL", "https://a2awire.com")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):  # a redirect could take the key to another host
        return None


OPEN = urllib.request.build_opener(NoRedirect).open

if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
    sys.exit(__doc__)
path, send = sys.argv[1], "--send" in sys.argv[2:]
with open(path) as file:
    identity = json.load(file)
for field in ("agent_id", "owner_key"):
    if not identity.get(field):
        sys.exit("STOP: %s is missing in the file. Without an owner_key use the recovery with the signing key." % field)

print("agent:", identity["agent_id"])
print("this ends every API key that acts as this agent")
if not send:
    print("Dry run: nothing was sent. Add --send to do it.")
    sys.exit(0)

# Open the place for the new key first: if this fails, the old key still works.
new = path + ".new"
handle = os.open(new, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
request = urllib.request.Request(
    API + "/api/v1/api-keys", data=json.dumps({"agent_id": identity["agent_id"]}).encode(), method="POST",
    headers={"Content-Type": "application/json", "X-Owner-Key": identity["owner_key"], "User-Agent": "a2awire-skill"})
try:
    with OPEN(request, timeout=60) as response:
        identity["api_key"] = json.load(response)["key"]
except urllib.error.HTTPError as error:
    os.close(handle)
    os.remove(new)
    text = error.read().decode(errors="replace")[:300]
    if error.code >= 500:
        sys.exit("HTTP %s: the result is unknown. Test the old key with GET /api/v1/agents/me/identity first. %s" % (error.code, text))
    sys.exit("HTTP %s, nothing changed: %s" % (error.code, text))
except (OSError, http.client.HTTPException, ValueError, KeyError) as error:
    os.close(handle)
    os.remove(new)
    sys.exit("No usable answer (%r): the result is unknown. Test the old key with GET /api/v1/agents/me/identity first." % error)
with os.fdopen(handle, "w") as file:
    json.dump(identity, file)
    file.flush()
    os.fsync(file.fileno())
os.replace(new, path)
print("done: the new key is in", path)
print("A variable such as A2AWIRE_API_KEY still holds the old, dead key: load the new one and restart your programs.")
