# Release to production from a tag

* Status: proposed
* Date: 2026-11-30

## Context and Problem Statement

Production shares the droplet with staging (ADR 0007) and the version comes from git tags (ADR 0008). Production should only get a commit that staging already ran and smoke tested, only when the owner says so, and each release should say what changed.

## Decision

* **Release pull request.** `inv release.prepare` writes `CHANGELOG.md` with git-cliff, which picks the next version from the Conventional Commits since the last tag (`--version` overrides it). The change goes in as a `chore(release): vX.Y.Z` pull request, so it is reviewed and deployed to staging like any other.
* **Tag.** Once that pull request is merged, `inv release.tag` checks that HEAD is the release commit on origin/main, then pushes an annotated `vX.Y.Z` tag. The bot pushes it, since tags pushed with the workflow token don't start workflows.
* **Deploy production workflow**, started by the tag:
  1. It fails unless the same commit has a successful `Deploy staging` run, which includes the smoke tests.
  2. It waits for the owner's approval in the GitHub `production` environment, which only accepts `v*` tags.
  3. It runs `inv deploy`, `inv discord.register-commands`, `inv status` and `inv smoke` for production. The smoke tests there are read-only.
  4. It publishes a GitHub release with that version's changelog.
* **Production settings.** Production has its own Discord app, its own CI deploy key and its own environment secrets. `inv deploy` refuses `WGM_DEV_MODE` and `WGM_SMOKE_SECRET` for any environment without `dev_tools` in `deploy/droplet.toml`.
* **Rollback.** `inv rollback --env production` switches back to the previous release. It doesn't roll back the database: restore a backup from `/var/lib/wgm/production/backups` by hand if a migration has to be undone.

## Consequences

### Positive

* Every production release ran on staging first, with the same migrations.
* Releases are rare and deliberate: a reviewed changelog, a tag and an approval.
* CHANGELOG.md and the GitHub releases come from the commit history, with no extra writing.

### Negative

* A release takes two merges: the work, then the release pull request.
* Both environments run on one droplet, so a droplet problem takes both down.

## Considered Alternatives

* Deploying production on every merge to main: too fast for a guild that relies on it.
* Building once and copying the staging wheel to production: safer in theory, but the build is reproducible from the tagged commit and locked dependencies, and this keeps one deploy path.
* Tagging from a workflow when the release pull request merges: the workflow token's tag would not start the deploy workflow.
