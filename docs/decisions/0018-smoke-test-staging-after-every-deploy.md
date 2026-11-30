# Smoke test staging after every deploy

* Status: proposed
* Date: 2026-11-29

## Context and Problem Statement

Unit tests use a fake Discord API and a local database (ADR 0010), so they can't catch a broken deploy: missing settings, a bad nginx or certificate setup, or wiring between the builder page and its API. Checking staging by hand after each merge is slow and easy to skip.

## Decision

Playwright tests run against the live staging site as the last step of the Deploy staging workflow (ADR 0014), and by hand with `uv run inv smoke`.

* **Same suite, another target.** `WGM_SITE` points the web e2e tests (`web/e2e/staging.spec.ts`) at the deployed site instead of a local preview. Tests use the actor (screenplay) pattern like the other e2e tests.
* **What they check:** `/ping`, the HTTPS redirect, cache headers on the builder, the API refusing unsigned or signed-out requests, and the `/demo` page.
* **Signed in, without Discord.** A dev-mode-only endpoint, `POST /api/dev/builder-link`, guarded by `WGM_SMOKE_SECRET`, seeds a test event and returns a builder link as the bot would. The tests sign in with it, load and save a board, and check a stale save is refused. Dev mode is staging only.
* **Nothing that reaches members.** Publishing statics and sending reminder DMs stay out of smoke tests; they're checked by hand.
* **Test data is kept and labeled.** Test events use the Test type and say who and when (`· smoke`); links and sessions expire on their own.

## Consequences

### Positive

* Every deploy is checked end to end through the real HTTPS site and database.
* A failing deploy shows up in the workflow, not in Discord.

### Negative

* A dev-only endpoint and a secret to keep out of production.
* Staging collects test events over time.

## Considered Alternatives

* Checking by hand after each deploy: no extra code, but skipped when busy.
* Driving Discord itself in tests: closest to real use, but Discord has no supported way to automate a user client.
