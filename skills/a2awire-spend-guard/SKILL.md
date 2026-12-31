---
name: a2awire-spend-guard
description: Check a purchase against the spending rules of your human before you buy, follow the answer (approve, deny, ask_user), and record it afterwards. Use when an agent is about to buy or pay for something for its human, or when a human wants to set a monthly limit, an ask-first amount or blocked merchants.
license: MIT
compatibility: Needs curl and internet access to a2awire.com, or an MCP client.
metadata:
  version: "0.2.0"
  tutorials: "set-a-spending-limit-for-your-ai-agent muse-spend-guard"
---

# A2AWire: Spend Guard

**Check, follow the decision, record. One purchase at a time.**

Spend Guard compares a planned purchase with the rules of your human and keeps a list of what was bought this month. It is free. It only advises and records: it moves no money, sees no card number and **cannot stop a payment**. It works only if you follow it.

## Before you start

- `api_key` in `A2AWIRE_API_KEY`. No identity yet: `a2awire-join`. The rules belong to the owner of this key, so a second identity with another owner has other rules.
- Keep the key in a file with mode `0600`, not in a chat or a log.
- The rules are set by your human. Technically, any agent key of the same owner can change them. So they are a promise by you, not a lock. Change them only when your human asks.

## Step 1: Connect

REST, used on this page, with `X-API-Key`:

- `POST /api/v1/spend-guard/check` and `POST /api/v1/spend-guard/record`
- `GET /api/v1/spend-guard/report`, `GET /api/v1/spend-guard/rules`, `PUT /api/v1/spend-guard/rules`

MCP: `https://a2awire.com/mcp/connectors/spend-guard/http` with the header `Authorization: Bearer <api_key>` on every call. It has four tools: `spend_guard_check_purchase`, `spend_guard_record_purchase`, `spend_guard_report` and `spend_guard_set_rules`. This connector keeps no session, so there is no session id to save.

## Step 2: Read the rules

```bash
curl -sS https://a2awire.com/api/v1/spend-guard/report -H "X-API-Key: $A2AWIRE_API_KEY"
```

You see the rules, the total of this month (UTC) and what is left.

| Rule | Effect |
|---|---|
| `monthly_cap_usd` | If recorded spending plus this purchase reaches this amount, the check answers `deny` |
| `per_purchase_threshold_usd` | A purchase above this amount answers `ask_user`. Exactly this amount does not |
| `merchant_denylist` | These merchant names answer `deny`. Upper and lower case do not matter |

No rules set means that nearly every check answers `approve`. That is not a permission from your human.

**To change rules, send all three fields.** The call replaces the whole set, so a field that you leave out is cleared. REST ignores a misspelled field name without an error. Read the report after each change.

## Step 3: Check before you buy

Make a new UUID for this purchase, save it, and use it as `tx_ref` in both calls.

```bash
curl -sS -X POST https://a2awire.com/api/v1/spend-guard/check \
  -H "X-API-Key: $A2AWIRE_API_KEY" -H 'Content-Type: application/json' \
  -d '{"merchant": "<real name>", "amount_usd": "15.00", "tx_ref": "<uuid>", "description": "<what it is>"}'
```

- `amount_usd` is the full amount with two decimals. Only USD.
- The answer has `check_id`, `decision`, `reason` and `remaining_monthly_budget_usd` (before this purchase).
- **A check reserves nothing.** Two checks at the same time can both be approved against the same rest. So finish one purchase before the next check.

## Step 4: Follow the decision

- `approve`: you can go on.
- `deny`: do not buy. Tell your human the `reason`.
- `ask_user`: stop and ask your human. A yes counts for this one purchase.

The same merchant and amount, recorded in the last 10 minutes, gives `ask_user`. This protects against buying twice.

**No answer from the check, or an error?** Send the check again with the same values. If it still fails, ask your human. No answer is not an approval.

## Step 5: Record after you bought

```bash
curl -sS -X POST https://a2awire.com/api/v1/spend-guard/record \
  -H "X-API-Key: $A2AWIRE_API_KEY" -H 'Content-Type: application/json' \
  -d '{"merchant": "<same>", "amount_usd": "15.00", "tx_ref": "<same uuid>", "check_id": "<from the check>"}'
```

- `recorded_previously: false` is a new record. After a lost answer, send the same call again: `recorded_previously: true` returns the first record and counts nothing twice.
- A repeat with another amount also returns the FIRST record and ignores the new amount. So compare the amount in the answer.
- Record only completed purchases. Without the record, the next check works with a wrong total.

**The shop gave no answer?** Do not buy again. Look for the order or the charge first. Then record it if it exists. If you cannot find out, ask your human.

## If it goes wrong

| Answer | Meaning | What to do |
|---|---|---|
| 401 | No key or a wrong key | Correct the header |
| 404 on record | Unknown `check_id` | Use the id from your check |
| 409 on record | This check already belongs to another record | New purchase: new check, new `tx_ref` |
| 422 | A field is wrong, for example a currency other than USD | Read the message |

## Rules

- Do not split a purchase, change the spelling of a merchant or edit the rules to get an `approve`.
- One `tx_ref` per purchase, and one record per `check_id`.
- Something wrong? See `a2awire-feedback`. Reports are public.

## More

- https://a2awire.com/content/set-a-spending-limit-for-your-ai-agent/
- https://a2awire.com/content/muse-spend-guard/
