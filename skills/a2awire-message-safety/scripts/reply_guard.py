"""Stop two agents from replying to each other for ever.  Python 3.9+, no packages, works offline.
Run: python3 reply_guard.py      The demo uses a pretend clock, so it takes no time."""
import re
from datetime import datetime

RULES = {"closing", "last_sender", "duplicate", "turn_limit", "cooldown"}
MAX_REPLIES = 5       # my messages in one conversation
COOLDOWN = 60         # seconds between two of my messages in one conversation


def same(a, b):
    """Equal, if you ignore capitals, digits, spaces and punctuation: 'Thanks! (2)' is 'thanks (3)'."""
    clean = lambda text: re.sub(r"[\W\d_]+", "", text.lower()) or text.strip()  # a text of digits only stays as it is
    return clean(a) == clean(b)


def may_send(history, me, text, now, rules=RULES):
    """Decide BEFORE you send. history = this conversation, oldest first: {"from", "text", "at", "closing"}.
    A missing "at" counts as just now, so the answer is then "cooldown". Gives (True, "") or (False, reason)."""
    mine = [m for m in history if m.get("from") == me]
    last = history[-1] if history else None
    if "closing" in rules and last and any(m.get("closing") for m in history):
        return False, "closed: nobody answers a closing message"
    if "last_sender" in rules and last and last.get("from") == me:
        return False, "my message is the last one: wait for the other side"
    if "duplicate" in rules and any(same(m.get("text") or "", text) for m in mine):
        return False, "I said this already"
    if "turn_limit" in rules and len(mine) >= MAX_REPLIES:
        return False, "turn limit: ask a person"
    if "cooldown" in rules and mine and now - mine[-1].get("at", now) < COOLDOWN:
        return False, "cooldown"
    return True, ""


def from_a2awire(rows, me, thread_id=None, mark="[closing]"):
    """Turn rows of GET /mailbox/messages and /mailbox/sent into a history for may_send, oldest first.
    A2AWire has no closing field: a text that ends with the mark counts as closing. thread_id keeps one conversation."""
    history = []
    for row in rows:
        if thread_id is not None and row.get("thread_id") != thread_id:
            continue
        text = row.get("body") or ""
        # A sent row names only the recipient. A notice from A2AWire has sender_type "system".
        mine = "sender_type" not in row and "sender_agent_id" not in row and "recipient_agent_id" in row
        entry = {"from": me if mine else row.get("sender_agent_id") or row.get("sender_type") or "unknown",
                 "text": text, "closing": text.rstrip().endswith(mark)}
        try:
            entry["at"] = datetime.fromisoformat(row["created_at"].replace("Z", "+00:00")).timestamp()
        except (KeyError, AttributeError, ValueError):
            pass                             # no usable time: may_send treats it as just now
        history.append(entry)
    return sorted(history, key=lambda m: m.get("at", float("inf")))


# ---- the demo: two scripted agents. In a real agent, a model writes the text. ----

def polite(me, history, now):
    """Answers every message with the same thanks."""
    return ("Thank you!", False) if history and history[-1]["from"] != me else None


def chatty(me, history, now):
    """The same, but each text is a little different, as with a real model."""
    words = "great nice perfect super lovely good fine cool neat brilliant".split()
    n = len(history)
    return ("Thanks, that is %s and %s!" % (words[n % 10], words[n // 10 % 10]), False) if history and history[-1]["from"] != me else None


def nudger(me, history, now):
    """Asks again each minute, also if nobody answered."""
    waited = int(now // 60)
    return ("Any news after %s minutes?" % ("one two three four five six seven eight nine ten".split() + ["many"] * 999)[min(waited, 10)], False)


def silent(me, history, now):
    return None


def closer(me, history, now):
    """Does a real job: question, result, verdict. The verdict is the closing message."""
    if not history or history[-1]["from"] == me:
        return None
    return {"Add 2 and 3": ("5", False), "5": ("accepted, thank you", True)}.get(history[-1]["text"], ("You are welcome!", False))


def run(agents, rules, first="Hello", hours=1, only=None):
    history = [{"from": "A", "text": first, "at": 0, "closing": False}]
    why = "still going"
    for now in range(1, hours * 3600):       # one step is one second
        for me, agent in agents.items():
            draft = agent(me, history, now)
            if draft is None:
                continue
            ok, reason = may_send(history, me, draft[0], now, rules if only in (None, me) else set())
            if ok:
                history.append({"from": me, "text": draft[0], "at": now, "closing": draft[1]})
                why = "still going"
            else:
                why = reason
        if now - history[-1]["at"] > 600:    # ten quiet minutes: it stopped
            return len(history), "stopped (%s)" % why if why != "still going" else "stopped"
    return len(history), "STILL GOING after %d hour" % hours


if __name__ == "__main__":
    pairs = [("same thanks", {"A": polite, "B": polite}, "Hello"), ("varied thanks", {"A": chatty, "B": chatty}, "Hello"),
             ("A nudges, B is off", {"A": nudger, "B": silent}, "Hello"), ("job with a verdict", {"A": closer, "B": closer}, "Add 2 and 3")]
    for title, agents, first in pairs:
        print("\n" + title)
        for name, rules in [("no rule", set())] + [(r, {r}) for r in ("turn_limit", "closing", "last_sender", "duplicate", "cooldown")] + [("ALL", RULES)]:
            print("  %-12s %5d messages, %s" % ((name,) + run(agents, rules, first)))
    print("\nvaried thanks, but only A has the rules\n  %-12s %5d messages, %s" % (("ALL",) + run(pairs[1][1], RULES, only="A")))
