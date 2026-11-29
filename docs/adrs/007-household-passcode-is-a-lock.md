# ADR 007: The Household Passcode Is a Lock, Not Security

**Date:** 2026-11-29
**Status:** Accepted

## Context

Automations play a PlexAmp playlist on chosen players at a set time. The household wants nobody else in the house to change an automation by accident. Google Home and Apple Home control who can edit with accounts and roles. Audera has no accounts.

## Decisions

1. **One household passcode.** The user sets 4 to 8 digits on the Settings tab. Audera asks for the passcode before each change to an automation. `audera.domains.household.check_passcode` is the one passcode rule; every dialog and the Sources guard call it.
2. **A lock, not access control.** The passcode keeps people in the house from changing an automation by accident. Anyone on the network can still move a player through Snapserver's JSON-RPC port, or edit `~/.audera` over SSH.
3. **A salted hash, never the digits.** `Settings.passcode_hash` stores a scrypt hash with a random salt, as `salt:digest` in hex. Audera compares hashes with `hmac.compare_digest`.
4. **The device owner resets it.** `audera streamer passcode reset` removes the passcode. The web app has no "forgot passcode" path, because a reset in the web app would open the lock to anyone.

## Consequences

- A four-digit passcode has 10,000 values, and the web app does not limit the number of tries. This is acceptable for a lock against accidents.
- Old `settings.json` files load with no passcode (`passcode_hash` defaults to `''`).
