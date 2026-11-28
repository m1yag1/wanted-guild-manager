# Deploy staging from GitHub Actions

* Status: proposed
* Date: 2026-11-28

## Context and Problem Statement

Staging is deployed by hand with `inv deploy`, `inv discord.register-commands` and `inv status` from the owner's machine. Every merged pull request should reach staging without that step, so it can be tried in the test Discord server right away. Production comes later and should only ever get a build that staging already ran.

## Decision

A `Deploy staging` workflow runs the same invoke tasks in GitHub Actions.

* **When it runs:**
  * After CI passes for a push to main.
  * When the Auto-merge workflow merges a pull request. Merges made with the workflow's own token don't start other workflows, so Auto-merge starts this one itself.
  * By hand from the Actions tab, for any branch, to try a branch in the test server.
* **One deploy at a time.** A newer deploy waits for the running one, and replaces an older one that's still waiting.
* **Secrets live in a GitHub `staging` environment:**
  * a CI-only SSH key
  * the droplet's host key, so CI never trusts an unknown server
  * the droplet's address
  * the contents of `.env.staging`
* **The CI key:** its public half is committed in `deploy/keys/ci-staging.pub`. The provision playbook authorizes it for the deploy user next to the owner's key. Removing it from `extra_keys` in `deploy/droplet.toml` and provisioning again revokes it.
* **Bot permissions:** the bot GitHub App can't create environments or write secrets. The owner creates the environment and sets its secrets.

Promoting a release to production is a separate decision for when production exists. The plan is to deploy the exact build staging ran, behind an approval.

## Consequences

### Positive

* Every merge reaches staging within minutes, with migrations, the Discord endpoint and the slash commands updated.
* CI and people deploy the same way, so a broken deploy shows up the same in both places.
* The CI key can be revoked without touching the owner's key.

### Negative

* The deploy user has passwordless sudo, so the CI key can do anything on the droplet. Anyone who can change a workflow on a branch could misuse it, which today means only the owner and the bot.
* A deploy from a branch replaces what's on staging until the next merge to main.

## Considered Alternatives

* A deploy service such as a webhook on the droplet: another thing to run and secure.
* Pull-based updates (the droplet polls for new releases): slower, and harder to see when a deploy failed.
* Giving the bot the Administration and Secrets permissions: broader than it needs.
