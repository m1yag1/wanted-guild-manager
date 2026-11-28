# Repository settings

GitHub settings for this repository, kept in code and applied with:

```bash
uv run inv github.apply-settings --dry-run   # show what would change
uv run inv github.apply-settings             # apply with your gh login
```

- `repo.json`: merge options (rebase only, so each PR's commits land as they
  are), branch cleanup, features in use, Dependabot security settings, and
  secret scanning with push protection (free on public repositories).
- `main-ruleset.json`: protects `main` (PR and CI required, linear history, no
  force-push or deletion). GitHub only allows rulesets on private repositories
  on a paid plan, so the task skips it with a message until then.

- `labels.json`: labels the task creates or updates, such as `automerge`.

Dependabot version updates are configured in `.github/dependabot.yml`.

## Auto-merge

The Auto-merge workflow rebase-merges a pull request as soon as the "Lint,
types and tests" check passes (right away if it already has), once either:

- **The repository owner approves its latest commit.** Approve it in GitHub's
  review screen. A push after the approval, or a later "Request changes", means
  it waits for a new approval. Only the owner's review counts; the bot
  (`m1yag1-agent[bot]`) never approves anything.
- **It has the `automerge` label.** Add it from the GitHub app or with
  `gh pr edit <number> --add-label automerge`. No approval is needed. Remove
  the label to cancel.

Dependabot's patch and minor updates get the label automatically
(`.github/workflows/dependabot.yml`); major updates wait for review.
