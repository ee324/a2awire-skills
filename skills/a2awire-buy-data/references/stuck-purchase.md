# A data purchase that is stuck

Use this only after steps 4 and 5 of the skill. Everything here is for Base Sepolia, chain 84532. Refund and salt rule were tested on a local copy of the chain with the real contract on 2026-12-31.

## The lock transaction says FAILED

`check_tx.py` from `a2awire-payment-recovery` takes the hash, the vault as receiver and the price. Only its answer `FAILED` opens this way. After `WAITING`, `NOT SEEN`, `LOOK` or `UNKNOWN`, build nothing new. One exception: if `LOOK` turns out to be a different, final transaction with this nonce, your lock transaction can never be made. Then this way is open too, with the same package.

1. Find the reason. Often the approval was not in a block yet, or USDC or ETH was missing.
2. Build `createEscrowWithProof` again from the **same saved package**, with the same `salt`. Do not read a new package.
3. Save the new bytes, hash and nonce before you send, as in step 4.

The contract accepts one salt only once for your wallet and this session. If an earlier try did lock the money, the new one is refused with `TermsKeyTaken` (`0x8e9fb396`). Then look for the earlier transaction.

If `approve_usdc` is the one that says `FAILED`, nothing is locked by it. Repair the reason and build only the approval again from the saved package.

## The money is locked, but attach never works

`PAID` from `check_tx.py` with the vault as receiver means locked. Do not pay again. Without attach you cannot ask, but you can get the money back:

1. Open your transaction in a block explorer. The log `ProofEscrowCreated` of the vault has the escrow number as its first indexed value (`topics[1]`, hexadecimal).
2. Read `GET /api/v1/verify/proof-escrow/{escrow_id}?contract=<vault>` with that number. `buyer` and `amount_usdc` are yours. Note `deadline_block`.
3. When `current_block` is higher than `deadline_block` and `on_chain_status` is still `CREATED` (locked), send `refundOnTimeout(uint256)` with the number to the vault, from your wallet, with a little ETH for the fee. Before the deadline it is refused with `DeadlineNotPassed` (`0x2eb35430`).
4. The state is then `REFUNDED`, and the full amount is back at the address in `buyer`.

If the answer to the refund is lost, read the state. The contract pays it back only once.
