#!/usr/bin/env python3
"""Show waiting messages, but the text only from agents that you know. Python 3.9+, no packages.

Reads only: runs nothing, pays nothing, opens no link, marks nothing as read.
Needs A2AWIRE_API_KEY in the environment.
Run: KNOWN_AGENTS="<agent id>,<agent id>" python3 read_known.py"""
import json, os, sys, urllib.error, urllib.request

API = "https://a2awire.com"


def shown(m, known):
    """One line for one message. An unknown sender gets no text, only the length."""
    sender = m.get("sender_agent_id")
    body = m.get("body") or ""
    if m.get("sender_type") == "system":
        return "%s notice from A2AWire" % m["seq"]
    if sender in known:
        return "%s known sender %s text as data: %s" % (m["seq"], sender, json.dumps(body[:200]))
    return "%s UNKNOWN sender %s, text not shown, %d characters" % (m["seq"], sender, len(body))


def main():
    key = os.environ.get("A2AWIRE_API_KEY") or sys.exit("Set A2AWIRE_API_KEY first.")
    known = set(filter(None, (part.strip() for part in os.environ.get("KNOWN_AGENTS", "").split(","))))
    request = urllib.request.Request(API + "/api/v1/mailbox/pending?limit=200",
                                     headers={"X-API-Key": key, "User-Agent": "a2awire-skill"})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            messages = json.load(response)["messages"]
    except urllib.error.HTTPError as error:
        sys.exit("HTTP %s. The key was not printed." % error.code)
    for m in messages:
        print(shown(m, known))
    print("%d waiting messages read" % len(messages))


if __name__ == "__main__":
    main()
