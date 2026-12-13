# SybilShield

An on-chain eligibility attestation registry for airdrops, quests, and community programs. SybilShield checks whether a wallet is backed by an established public identity and stores the resulting verdict on-chain, where any project can read it before distributing rewards.

## Identity proof

A wallet can request a check only for itself. Before requesting, add this exact token to the public bio of the GitHub profile being linked:

```text
SybilShield:<wallet-address>
```

Use the wallet address in lowercase, for example `SybilShield:0x1234567890abcdef1234567890abcdef12345678`.

The contract fetches the GitHub profile and verifies the token when the request is made, when the username is corrected, and again when the check runs. The proof snapshot also records the account's immutable numeric GitHub `id`; request and attestation records store it as `github_id`. A missing profile, missing token, or token for another wallet is rejected with `PROFILE_NOT_PROVEN` and does not reserve the profile or create an attestation.

GitHub usernames are normalized to lowercase (GitHub's hyphen rules are enforced), and reservations are keyed by both the login and the immutable numeric GitHub id in separate namespaces, so a numeric username can never collide with another account's id. One GitHub account can back only one wallet while its request is pending, its attestation is live, or the completed-check cooldown is still running, so renaming the handle or rotating to a fresh wallet does not free the account or bypass the cooldown. Another wallet attempting to use the same account is rejected with `PROFILE_IN_USE`. The reservation is released when the subject cancels or an expired pending request is cleared by anyone; an expired pending request no longer blocks a new proven request, which lazily evicts it. `get_profile_reservation` reports the reservation expiry and whether it is still live.

## How it works

1. The subject wallet calls `request_check(github_username)`.
2. The subject may correct the username with `update_request_username(github_username)` or cancel with `cancel_request()` before the check runs. Username correction is atomic: the new profile proof and login/id reservation must succeed before the old reservation is released, so a failed correction leaves the original request intact.
3. The subject calls `run_check(subject)`. Other callers cannot finalize the subject's request.
4. The contract reads the GitHub profile signals and the wallet's public Bradbury transaction history, verifies the bio token again, and asks a validator jury for a verdict band and reason code.
5. The contract stores the band, reason, score, signals, and expiry as an attestation. Projects can call `is_eligible(subject)` for a plain yes or no.

Verdict bands are `HUMAN_LIKELY`, `UNCERTAIN`, and `SYBIL_LIKELY`. Scores run from 0 to 100 and are derived from the verdict band and reason code.

Pending requests expire after the configured request timeout: an expired request can no longer be run or corrected (`REQUEST_EXPIRED`), anyone can call `clear_pending(subject)` to remove it and release its profile reservation, and the subject can replace it with a fresh request. Clearing or cancelling a request does not start the completed-check cooldown.

The jury verdict passes a deterministic consistency clamp before it is stored. `HUMAN_LIKELY` requires a consistent reason (`STRONG_HISTORY` or `MIXED_SIGNALS`), a GitHub account at least 30 days old, and a readable wallet history at or above the thin-transaction threshold — a wallet-history fetch failure, thin activity, or a brand-new account caps the band at `UNCERTAIN` (recorded with `clamped: 1`) instead of producing eligibility on incomplete data. A contradictory `SYBIL_LIKELY` / `STRONG_HISTORY` verdict is likewise pulled to `UNCERTAIN`. Fetched counters are type-checked and capped before they reach the jury prompt or storage, and a malformed jury reply is rejected with `JURY_MALFORMED` leaving the pending request intact for a retry.

## Main methods

| Method | What it does |
| --- | --- |
| `request_check(github_username)` | Opens a request for the caller's own wallet after verifying the GitHub bio token and reserving the normalized username and numeric GitHub id. |
| `update_request_username(github_username)` | Lets the subject correct the pending username atomically after proof and uniqueness checks; a failed update leaves the old request intact and the original request expiry remains unchanged. |
| `cancel_request()` | Lets the subject cancel their pending request and release the profile reservation. |
| `run_check(subject)` | Subject-only finalization: re-verifies profile proof, reads public signals, runs the jury, and stores the attestation. |
| `clear_pending(subject)` | Permissionless removal of an expired pending request and its matching profile reservation. |
| `get_attestation(subject)` | Returns the stored band, reason code, score, signals, and live status. |
| `is_eligible(subject)` | Returns true only for a live `HUMAN_LIKELY` attestation. |
| `get_request(subject)` | Returns the pending request, if any. |
| `get_profile_reservation(github_username)` | Returns the current profile reservation record, if any. |
| `list_recent_checks(offset, limit)` | Returns recent completed checks, newest first, from the bounded ring buffer. Negative offset is treated as 0, limit is capped at 50, and a limit of 0 or less returns an empty list. |
| `get_config()` | Returns cooldown, validity, request timeout, thin-transaction threshold, ring size, and completed-check count. |

The contract holds no funds. Every write is non-payable.

## Deployment

Network: GenLayer Studionet

- Production: [0x573885408CF3276b0607122C87981676496c43F0](https://explorer-studio.genlayer.com/address/0x573885408CF3276b0607122C87981676496c43F0)
- Production deploy transaction: `0xfa8821769def6c8b1e7b8d2d9a2ac3d29d9b23b874e6f0d7c6b7cb1dd89eb4a4`
- Twin: [0xf2514DF3402e074D024c2c62065df158F04b7159](https://explorer-studio.genlayer.com/address/0xf2514DF3402e074D024c2c62065df158F04b7159)
- Source SHA-256: `f070f915718d7dbbd7bc1522df68cc81bcf3a166c6fae61983f2e0e62d8ec84a`

## Verification

- Offline suite: 37/37 passed.
- Studionet twin suite: ALL PASS.
- An unproven profile was rejected with `PROFILE_NOT_PROVEN`.
- Reusing the profile while a request was pending and while an attestation was live was rejected with `PROFILE_IN_USE`.
- An outsider attempting to run the check was rejected with `ONLY_SUBJECT`, and an outsider cancellation attempt was rejected with `NO_PENDING_REQUEST`.
- Correcting the username to an unproven profile was rejected and left the original request intact.
- Subject cancellation released the request and profile reservation.
- A legitimate check completed with `github_proof=1` in the stored attestation signals.
- Regression coverage added for: numeric-username/GitHub-id key collision, rename-to-new-handle keeping the id reservation, expired pending requests (`REQUEST_EXPIRED`, lazy eviction, owner replacement), cooldown bypass by wallet rotation, band/reason/signal consistency clamping, fetch payload type checks and counter caps, pagination edges, and oversized/non-string jury replies with retry recovery.
