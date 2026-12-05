# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.5.1] - 2026-12-05

### Fixed

- **statics**: Show unposted events as "not posted yet"
- **statics**: Allow building statics up to an hour after the start

## [0.5.0] - 2026-12-04

### Added

- **events**: Repeat events bi-weekly
- **events**: Number the event list and its statics buttons

### Build

- **deps**: Bump the python group with 2 updates
- **deps-dev**: Bump cross-spawn from 7.0.6 to 7.1.2 in /web

### Fixed

- **release**: Prepend only the new release to the changelog

## [0.4.0] - 2026-12-02

### Added

- **events**: Repeat events weekly

### Fixed

- **discord**: Number suggestions that share a name
- **events**: Clear staging test events an hour after they are made

## [0.3.0] - 2026-12-01

### Added

- **events**: Choose when events are posted with WGM_EVENT_POST_HOURS
- **events**: Wait to post far-off events and post them on time
- **events**: List upcoming events a page at a time
- **logs**: Log how long commands, buttons and jobs take

### Fixed

- **discord**: Never leave a slash command thinking

## [0.2.1] - 2026-12-01

### Fixed

- **events**: Bring back the class Confirm button

## [0.2.0] - 2026-12-01

### Added

- **discord**: Show the running version with /wgm version
- **discord**: Show the version in the /wgm help header
- **events**: Remove old event posts after WGM_EVENT_KEEP_DAYS

### Fixed

- **events**: Rename Guild Bosses event type to Guild Raid
- **events**: Keep the class step from being skipped
- **events**: Don't add bots to rosters
- **events**: Sort class suggestions and match on weapons
- **deploy**: Retry dropped SSH connections and add fail2ban

### Miscellaneous Tasks

- **claude**: Pre-approve read-only inv tasks and bot commands

## [0.1.0] - 2026-11-30

### Added

- **site**: Add event sign-up prototype with full test coverage
- **api**: Add Litestar app with a ping endpoint served by Granian
- **discord**: Verify signed interactions and answer Discord's ping
- **deploy**: Create, provision and deploy to the staging droplet with invoke and Ansible
- **discord**: Answer /wgm help and register the command with Discord
- **db**: Add events and sign ups with Advanced Alchemy, SQLite and migrations
- **events**: Create and list events with /wgm, limited to wgm-admin
- **events**: Post events in a configured channel with sign-up buttons and a live roster
- **events**: Close sign-ups before the start and lock the post
- **plugins**: Group /wgm commands into plugins and add test events in dev mode
- **events**: Edit, cancel and delete events from a picker
- **events**: Let admins change the roster any time and ask why members can't come
- **events**: Ask members which class they're bringing
- **events**: Draw event posts as one colored box
- **events**: Remember Not attending reasons
- **events**: Keep members signed up when they press their answer again
- **events**: Add an optional description under the event title
- **events**: Let each server choose its event types
- **events**: Show who posted an event under its buttons
- **events**: Add a hundred more shark facts
- **tasks**: Run git and gh as the m1yag1-agent bot
- **events**: Turn statics on or off per event type
- **web**: Add the static builder page from the Lovable draft
- **web**: Serve the static builder page at /builder
- **web**: Move members from a menu, fill slots by role and lock shivers
- **web**: Use the shark avatar for the icon and logo
- **statics**: Store each event's statics and check the rules when saving
- **statics**: Add /wgm static build and channel, with one-time builder links
- **builder**: Sign in with the one-time link, then load and save the board
- **statics**: Publish the statics in the static check-ins channel
- **builder**: Keep the demo at /demo and ask Discord about admins once a minute
- **builder**: Let smoke tests get a builder link in dev mode
- **statics**: Number shivers like the team does: 1. Hammerhead
- **web**: Connect the builder page to the real board
- **statics**: List members like the sign-up post: name, then class
- **events**: Cancel every upcoming event at once with /wgm event cancel-all
- **events**: Name test events after who made them and when
- **discord**: Add wgm-guildmate role, member listing and DMs
- **events**: Answer sign-up buttons from a DM
- **events**: Remind members who have not answered with /wgm event remind
- **feedback**: Add the feedback plugin with types and hints
- **feedback**: Send feedback with /wgm feedback send
- **feedback**: List feedback and mark it done
- **feedback**: Admins reply to feedback with /wgm feedback reply
- **feedback**: List feedback oldest first
- **droplet**: Attach a Reserved IP so the address survives rebuilds
- **deploy**: Add the production environment

### Build

- Add pre-commit hooks for ruff, mypy, prettier, tests and commit messages

### Changed

- **api**: Build the app with create_app() and run it through litestar-granian
- Remove the web prototype and adopt the domain layout in src/wgm
- Use attrs for plain classes instead of dataclasses
- **events**: Move queries into repositories and keep shark facts in the database

### Continuous Integration

- Run pre-commit checks and tests on every pull request
- Pin setup-uv to v10.4.0, which has no v10 tag
- Merge pull requests labelled automerge once CI passes
- Auto-merge Dependabot patch and minor updates once CI passes
- **github**: Merge pull requests when the owner approves them
- **deploy**: Deploy staging from GitHub Actions
- **release**: Prepare, tag and deploy releases to production
- **release**: Release by merging a release/vX.Y.Z pull request
- **release**: Deploy production from the release tag

### Documentation

- **adr**: Record decisions for the prototype, tooling, hosting and releases
- **adr**: Share one droplet between staging and production
- **adr**: Propose a Discord slash-command bot backed by SQLite
- **adr**: Group bot commands under /wgm with role-scoped subcommands
- **adr**: Propose automatic role setup for the bot
- **adr**: Propose a Litestar backend on Granian for Discord interactions
- **adr**: Plan offline tests with respx and log access for the backend
- **adr**: Accept Advanced Alchemy on SQLite for storage
- **adr**: Remove references to unrelated local projects
- **adr**: Use an injected fake Discord client in tests instead of mocks
- **readme**: Add the guild's ASCII art banner
- Add a from-scratch setup guide
- Keep the setup guide to the bot itself
- Bring the README up to date and link the setup guide
- **adr**: Record reminders, feedback and smoke tests; accept 0013-0015
- **release**: Register production commands in the guild server too
- Drop personal names from comments

### Fixed

- **ci**: Skip the local-only no-commit-to-branch hook in CI
- **tasks**: Pass gh request bodies as a file so calls stay fast
- **web**: Make browsers load the new builder page after a deploy
- **discord**: Wait out rate limits instead of failing
- **deploy**: Remove old releases as root
- **release**: End CHANGELOG.md with a single newline

### Miscellaneous Tasks

- Initialize repository with uv, dark-madr and git-cliff
- Skip .claude in prettier checks
- **skills**: Track the Litestar agent skills for this project
- Merge main into docs/accept-adr-0011
- **github**: Manage repository settings and Dependabot as code
- **github**: Turn on secret scanning and push protection
- **db**: Strip unused imports from the migration template and migrations

### Testing

- **web**: Try the builder in a real browser with Playwright
- **web**: Drag members out of the tray with a finger
- **web**: Steady the finger drag out of the tray
- Smoke test live staging with Playwright after each deploy
- Sign in on staging in the smoke tests
