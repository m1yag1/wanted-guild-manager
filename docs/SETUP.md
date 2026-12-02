# Setting up staging from scratch

Every step to bring the bot up on a fresh droplet, Discord app and test
server. Run the commands from the repository root. The README covers local
development.

## 1. Tools

- `uv`, `invoke`, `git-cliff`, Node.js 24, `gh`
- `doctl` (`doctl auth init`) and `ansible-playbook`

```bash
uv sync
uv run pre-commit install --hook-type pre-commit --hook-type commit-msg --hook-type pre-push
npm --prefix web ci
```

## 2. SSH key for DigitalOcean

```bash
ssh-keygen -t ed25519 -f ~/.ssh/wgm_do
doctl compute ssh-key import wgm-do --public-key-file ~/.ssh/wgm_do.pub
ssh-add --apple-use-keychain ~/.ssh/wgm_do
```

The name and path must match `deploy/droplet.toml`.

## 3. Discord app

In the [Developer Portal](https://discord.com/developers/applications), create
one app per environment (for example "WGM Staging").

- **Bot > Privileged Gateway Intents:** turn on Server Members Intent. Leave
  Presence and Message Content off.
- **Interactions Endpoint URL:** leave it to `inv deploy`, which sets it.
  Never save the General Information page while that field is blank: Discord
  clears the endpoint and every command answers "The application did not
  respond". Fix it with `uv run inv discord.set-endpoint`.

## 4. `.env.staging`

```bash
cp .env.example .env.staging
```

Fill in (names only here; never commit the file):

- `WGM_DISCORD_PUBLIC_KEY`, `WGM_DISCORD_APPLICATION_ID` (General Information)
- `WGM_DISCORD_BOT_TOKEN` (Bot > Reset Token)
- `WGM_DISCORD_GUILD_ID` (the test server's ID)
- `WGM_DEV_MODE=true`
- `WGM_PUBLIC_URL` (the staging URL, after step 5)
- `WGM_SMOKE_SECRET` (any long random string, such as `openssl rand -hex 32`)
- `WGM_EVENT_KEEP_HOURS=1` (removes test event posts an hour after they're made)

## 5. Droplet and first deploy

```bash
uv run inv droplet.up                 # create, attach a Reserved IP, provision; prints the URL
uv run inv deploy                     # build, deploy, set the Discord endpoint
uv run inv discord.register-commands
uv run inv status                     # service, version, /ping, certificate, endpoint
```

Put the printed URL in `WGM_PUBLIC_URL` and deploy again.

The droplet gets a DigitalOcean Reserved IP, so the URL stays the same when
the droplet is rebuilt. `inv droplet.down` keeps the Reserved IP (it costs
money while unattached) and the next `inv droplet.up` reattaches it;
`inv droplet.down --release-ip` deletes it too.

## 6. Test server

1. Open `uv run inv discord.invite-url` and add the app to the server.
2. The bot's channel access comes from its managed role (named after the app).
   It needs View Channel, Send Messages, Embed Links and Read Message History.
   The invite doesn't ask for Read Message History, so add it to that role.
   Don't add channel overrides for the bot member that deny any of these.
3. Run `/wgm setup` (needs Manage Server). It creates the `wgm-admin` role.
4. Give `wgm-admin` to yourself and to the bot (smoke tests act as the bot).
5. `/wgm event channel` picks where event posts go.
6. `/wgm static channel` picks where published statics go.

## 7. Smoke tests

```bash
uv run inv smoke --install   # first time: installs Chromium
uv run inv smoke
```

The signed-in tests need `WGM_SMOKE_SECRET`, dev mode, the bot's `wgm-admin`
role and an event channel.

## 8. Deploys from GitHub Actions

Each merge to main deploys staging (`.github/workflows/deploy-staging.yml`,
ADR 0014). Set this up once with your own `gh` login, since the bot can't
create environments or write secrets.

1. Create a `staging` environment under the repository's Settings >
   Environments.
2. Make a CI-only deploy key, commit its public half and authorize it:

   ```bash
   ssh-keygen -t ed25519 -N "" -f ~/.ssh/wgm_ci_staging
   cp ~/.ssh/wgm_ci_staging.pub deploy/keys/ci-staging.pub
   uv run inv droplet.provision
   ```

3. Set the environment's secrets:

   ```bash
   gh secret set STAGING_SSH_KEY -R m1yag1/wanted-guild-manager --env staging < ~/.ssh/wgm_ci_staging
   gh secret set STAGING_KNOWN_HOSTS -R m1yag1/wanted-guild-manager --env staging < ~/.ssh/wgm_known_hosts
   gh secret set STAGING_IP -R m1yag1/wanted-guild-manager --env staging --body "<droplet IP>"
   gh secret set STAGING_ENV -R m1yag1/wanted-guild-manager --env staging < .env.staging
   ```

Run the `STAGING_ENV` command again whenever `.env.staging` changes (for
example a new `WGM_SMOKE_SECRET`). Otherwise the next CI deploy installs the
old values. After a new droplet, set `STAGING_KNOWN_HOSTS` again (new host
key); `STAGING_IP` only changes if the Reserved IP was released.

## 9. Production

Production runs on the same droplet at the bare `<ip-dashed>.sslip.io`
hostname, with its own Discord app (ADR 0019).

1. Create the production Discord app like step 1, turn on Server Members
   Intent, and add it to the guild's server. Set `WGM_DISCORD_GUILD_ID` to
   that server, like staging. Leave `WGM_DEV_MODE` and `WGM_SMOKE_SECRET` out
   of `.env.production` (`inv deploy` refuses them there).
2. Create a `production` environment that only allows `v*` tags.
3. Set its secrets, like step 8, with the `ci-production` key:
   `PRODUCTION_SSH_KEY`, `PRODUCTION_KNOWN_HOSTS`, `PRODUCTION_IP` and
   `PRODUCTION_ENV` (from `.env.production`).

To release, from a clean checkout (as the bot, so the pull request runs CI):

```bash
uv run inv github.bot --run "uv run inv release.start"
```

It opens a `release/vX.Y.Z` pull request with the changelog. Merging it
deploys staging; once staging passes, the commit is tagged `vX.Y.Z`, the tag
deploys production, and the GitHub release is published.

`uv run inv rollback --env production` goes back to the previous release
(code only; restore a database backup by hand if needed).
