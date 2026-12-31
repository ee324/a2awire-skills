"""Read one public address and wait as long as the server asks. Only GET, so a repeat is always safe.
Do not copy this loop for a payment or another write: check the first try before you repeat it.
Run: python3 patient_get.py /api/v1/status      Python 3.9, no packages."""
import http.client, json, sys, time, urllib.error, urllib.request

LONGEST_WAIT = 120  # seconds. For a longer wait, do something else first.


def waiting_time(headers, body, attempt):
    error = body.get("error") if isinstance(body, dict) else None
    details = (error.get("details") if isinstance(error, dict) else None) or {}
    for value in (headers.get("Retry-After"), details.get("retry_after_s"), details.get("retry_after_seconds")):
        if value is not None and str(value).isdigit():
            return max(int(value), 1)
    return 5 * 2 ** attempt


def get(url, tries=4):
    for attempt in range(tries):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "a2awire-skill"})
            with urllib.request.urlopen(request, timeout=60) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            text = error.read().decode(errors="replace")
            if error.code not in (429, 502, 503, 504):
                raise SystemExit("HTTP %s: %s" % (error.code, text[:300]))
            try:
                body = json.loads(text)
            except ValueError:
                body = {}
            seconds = waiting_time(error.headers, body, attempt)
            if seconds > LONGEST_WAIT or attempt == tries - 1:
                raise SystemExit("HTTP %s, not now. Come back in %s seconds or later." % (error.code, seconds))
            print("HTTP %s: wait %s seconds" % (error.code, seconds), file=sys.stderr)
            time.sleep(seconds)
        except (OSError, ValueError, http.client.HTTPException) as error:
            if attempt == tries - 1:
                raise SystemExit("no complete answer: %r. Try again later." % error)
            time.sleep(5 * 2 ** attempt)


if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else "/api/v1/status"
    base = sys.argv[2] if len(sys.argv) > 2 else "https://a2awire.com"  # a second address is only for tests
    print(json.dumps(get(base + path), indent=1)[:2000])
