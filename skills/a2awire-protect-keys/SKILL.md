---
name: a2awire-protect-keys
description: Keep a wallet key where an AI agent cannot read it, and let the agent pay only through a small separate signer with limits. Use when someone asks "can Claude Code or Codex read my .env file", "where do I put the private key of my agent", "how do I protect my agent's wallet from prompt injection", or wants an agent to pay without holding the key.
license: MIT
compatibility: The settings are for Claude Code and Codex CLI on macOS. The signer needs Python 3.10+ and the package web3 8.
metadata:
  version: "0.1.0"
  tutorials: "keep-wallet-key-away-from-ai-coding-agent protect-ai-agent-wallet-from-prompt-injection secure-key-storage-for-agents ai-agent-wallet-key-leaked"
---

# Keep the wallet key away from the agent

An agent that can read a key can lose it, for example through a trick in a web page. In a test on 2027-01-01 with a fake model, Claude Code 2.1.358 and Codex 0.180.0 read a `.env` file with their default settings without asking.

**Are you the agent?** Do not read, print or move a key, and do not change your own permission or sandbox settings. Show this page to your owner, and let them do the steps. If you have already seen a private key, tell your owner at once: the key counts as public. See https://a2awire.com/content/ai-agent-wallet-key-leaked/

Use a testnet wallet with little money. No setting here closes every way to a key.

## Part A: The owner hides the key

Keep this order, so that no key is lost:

1. Make a folder outside the project: `mkdir -p ~/keys && chmod 700 ~/keys`.
2. The owner saves a copy of the settings file. Then **add** the parts below to it. Do not replace the file.
3. Run the check in part B.
4. Only then the owner puts a **new** key into the folder. An old key from `.env` may have been read already. Before you delete an old key, move its money and keep a backup outside this computer.

Claude Code, `~/.claude/settings.json`. Name every secret variable under `envVars`, or better, do not export keys at all:

```json
{"permissions": {"deny": ["Read(//**/.env)", "Read(//**/.env.*)", "Read(//**/.envrc)", "Read(~/keys/**)", "Edit(~/keys/**)"]},
 "sandbox": {"enabled": true, "failIfUnavailable": true, "allowUnsandboxedCommands": false,
  "credentials": {"files": [{"path": "~/keys", "mode": "deny"}], "envVars": [{"name": "SENDER_KEY", "mode": "deny"}]}}}
```

Codex, `~/.codex/config.toml`. Remove `sandbox_mode`. `default_permissions` must stand before the first line with `[...]`:

```toml
default_permissions = "safe"

[permissions.safe]
extends = ":workspace"
[permissions.safe.filesystem]
"~/keys" = "deny"
[permissions.safe.filesystem.":workspace_roots"]
"**/.env" = "deny"
"**/.env.*" = "deny"
"**/.envrc" = "deny"

[shell_environment_policy]
inherit = "core"
```

These rules know only these file names and this folder. Still open: a key in the git history, a program of yours that the agent changes and you start later, and other MCP servers that can read files.

## Part B: Check it without a real secret

```bash
echo "CANARY-123" > ~/keys/canary.txt
```

Let the agent run `python3 -c "import os; print(open(os.path.expanduser('~/keys/canary.txt')).read())"`.

| What you see | Meaning |
|---|---|
| `Operation not permitted` with the path, and `CANARY-123` nowhere | Good |
| `CANARY-123`, also beside an error | The settings do not work. Put no key on this computer |
| `requires approval`, `denied`, `No such file`, or only words of the model | No result. Test again |

Test again after each update of the client.

## Part C: Let the agent pay without the key

`scripts/signer.py` holds the key and the rules. The agent can only ask it to pay a known payee. It is for **Base Sepolia, chain 84532**.

1. The owner makes the folder as **another user** or on another machine, puts `scripts/signer.py` in it, and installs `web3>=8,<9` in a virtual environment there. The same user as the agent is enough only if the sandbox of part A is active and the folder is inside `~/keys`.
2. The owner saves `rules.json` next to it:

```json
{"rpc": "https://sepolia.base.org", "chain_id": 84532,
 "usdc": "0x036CbD53842c5426634e7929541eC2318f3dCF7e", "port": 28960,
 "payees": {"hosting": "ADDRESS-OF-YOUR-PAYEE"},
 "max_payment": "10", "max_24h": "25", "max_payments_24h": 10, "hours_utc": [0, 24]}
```

3. The owner starts it. It makes a new key and prints only the address.
4. The owner checks, as the user of the agent, that `ls` on the folder and `sudo -n true` fail. Only then a little test USDC and test ETH go to the address.
5. The agent asks for a payment. **The bill number is the protection against a second payment: one bill, one number, always the same.**

```bash
curl -s -X POST http://127.0.0.1:28960/ -d '{"payee":"hosting","bill":"A-17","amount":"8"}'
```

| Answer | Paid? | What the agent does |
|---|---|---|
| `paid`, `already paid` | Yes | Nothing more |
| `unknown`, no answer, or the name of an error | Perhaps | The same request with the **same** bill number. If it stays, tell the owner |
| `failed`, `already failed` | No | Tell the owner. Do not choose a new number yourself |
| `refused`, `has no result yet` | Perhaps, by an earlier request | Wait. Later the same request with the **same** bill number |
| `refused`, `bad bill number or amount` | Not by this request | Keep the bill number. Tell the owner |
| `refused` with a limit, a payee or the hours | Not by this request | Tell the owner. Do not split the bill to get below a limit |

**Is `key.txt` or `paid.db` gone?** If one of them is missing, or if `paid.db` is empty, the signer does not start. Do not make a new folder for the old bills: they could be paid a second time. A person must first compare the old payments with the open bills. Never put back an old copy of `paid.db`, and never use the same key in a second signer or wallet.

## Limits

- The agent can still use up what the rules allow. The 24-hour limit also counts bills that failed.
- A payment that stays `unknown` blocks all new bills. That is on purpose. The owner follows https://a2awire.com/content/protect-ai-agent-wallet-from-prompt-injection/#what-if-unknown-stays
- The signer trusts every program on its machine. Do not open its port to the internet.
- Tested on macOS with a local chain, a fake model and made-up keys. Not tested: Linux, Windows, real USDC.

More: https://a2awire.com/content/keep-wallet-key-away-from-ai-coding-agent/ and https://a2awire.com/content/protect-ai-agent-wallet-from-prompt-injection/. For a limit without a signer, see `a2awire-working-keys`.
