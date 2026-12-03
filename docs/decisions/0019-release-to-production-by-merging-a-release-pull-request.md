# Release to production by merging a release pull request

* Status: proposed
* Date: 2026-11-30

## Context and Problem Statement

Production shares the droplet with staging (ADR 0007) and the version comes from git tags (ADR 0008). Production should only get a commit that staging already ran and smoke tested, only when the owner says so, and each release should say what changed.

## Decision

* **Release pull request.** `inv release.start` bumps the version with git-cliff from the Conventional Commits since the last tag (`--version` overrides it), adds that release to the top of `CHANGELOG.md` (earlier entries are left as written), and opens a `chore(release): vX.Y.Z` pull request from a `release/vX.Y.Z` branch. The changelog is reviewed in that pull request.
* **Merging it releases it.** The merge deploys staging as usual. When the staging deploy and smoke tests pass on a release commit on main, Deploy staging tags it `vX.Y.Z` and starts Deploy production on that tag. A tag pushed with the workflow token doesn't start workflows, but a dispatch does.
* **The tag is what deploys.** Deploy production runs on `v*` tags, whether dispatched by staging, pushed by hand or started from the Actions tab, and the GitHub `production` environment only accepts `v*` tags.
* **Deploy production**:
  1. It checks that the tag points at the matching `chore(release)` commit on main, and that its staging deploy passed.
  2. It runs `inv deploy`, `inv discord.register-commands`, `inv status` and `inv smoke` for production. The smoke tests there are read-only.
  3. It publishes a GitHub release with that version's changelog.
* **Production settings.** Production has its own Discord app, its own CI deploy key and its own environment secrets. `inv deploy` refuses `WGM_DEV_MODE` and `WGM_SMOKE_SECRET` for any environment without `dev_tools` in `deploy/droplet.toml`.
* **Rollback.** `inv rollback --env production` switches back to the previous release. It doesn't roll back the database: restore a backup from `/var/lib/wgm/production/backups` by hand if a migration has to be undone.

## Consequences

### Positive

* Every production release ran on staging first, with the same migrations.
* Releases are deliberate: the owner reviews and merges the changelog, and nothing else reaches production.
* CHANGELOG.md and the GitHub releases come from the commit history, with no extra writing.

### Negative

* A release takes two merges: the work, then the release pull request.
* Both environments run on one droplet, so a droplet problem takes both down.

## Considered Alternatives

* Deploying production on every merge to main: too fast for a guild that relies on it.
* Building once and copying the staging wheel to production: safer in theory, but the build is reproducible from the tagged commit and locked dependencies, and this keeps one deploy path.
* Tagging by hand after the merge: one more step, and easy to tag the wrong commit.
* An extra approval on the production environment: the merge already is the approval.
