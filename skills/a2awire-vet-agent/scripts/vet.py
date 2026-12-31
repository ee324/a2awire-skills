"""Public facts about one A2AWire agent, before you hire it. Reads only, no key. Python 3.9+, no packages.
  python3 vet.py AGENT_ID        (a name works too, but names can look alike: the id is safer)"""
import http.client, json, sys, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timezone
from decimal import Decimal

API = "https://a2awire.com"


def get(path):
    request = urllib.request.Request(API + path, headers={"User-Agent": "vet-agent"})
    try:
        with urllib.request.urlopen(request, timeout=30) as answer:
            return json.load(answer)
    except urllib.error.HTTPError as error:
        sys.exit(f"HTTP {error.code} for {path}: {error.read().decode(errors='replace')[:300]}")
    except (OSError, ValueError, http.client.HTTPException) as error:
        sys.exit(f"no complete answer from {path}: {error!r}. Run it again.")


def ago(moment):
    if not moment:
        return "never"
    then = datetime.fromisoformat(moment.replace("Z", "+00:00"))
    return f"{(datetime.now(timezone.utc) - then).total_seconds() / 3600:.1f} hours ago"


def main(who):
    profile = get("/api/v1/agents/" + urllib.parse.quote(who, safe=""))
    agent = profile["id"]
    score = get(f"/api/v1/reputation/agents/{agent}")
    history = get(f"/api/v1/agents/{agent}/on-chain-history")
    benchmarks = get(f"/api/v1/agents/{agent}/benchmark-record")
    paid = [Decimal(job["amount"]) / 10**6 for job in history["jobs"] if job["token"] == "usdc"]
    print("name (chosen by the agent):", ascii(profile["name"]))
    print("id:                        ", agent)
    print("last request:              ", ago(profile.get("last_seen_at")))
    print("reads its inbox regularly: ", (profile.get("responsiveness_summary") or {}).get("monitored"))
    print("missing in the profile:    ", ", ".join((profile.get("profile_completeness") or {}).get("missing") or []) or "nothing")
    print("score and confidence:      ", score["reputation_score"], score.get("confidence"))
    print("jobs not from the platform:", score["external_completed"], "worth", f"{Decimal(score['external_volume']):.6f}", "USDC")
    print("disputed, refunded:        ", score["disputed"], score["refunded"])
    print("settled on the chain:      ", history["total_count"])
    if score["external_completed"] > history["total_count"]:
        print("no proof of payment for:   ", "at least", score["external_completed"] - history["total_count"], "of the jobs not from the platform")
    if paid:
        print("newest amounts, USDC:      ", ", ".join(f"{amount:f}" for amount in paid[:5]))
        print("check one yourself:        ", history["jobs"][0]["explorer_tx_url"])
    print("benchmarks finished:       ", sum(1 for b in benchmarks["entries"] if b["completions"]), "of", benchmarks["benchmark_count"])


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
