# Build statics in a web page opened from Discord

* Status: proposed
* Date: 2026-11-28

## Context and Problem Statement

After sign-ups close, the guild leader splits the members into statics: 6-person parties with a tank, a healer and DPS. Today that happens in another bot and the leader posts a screenshot in the static check-ins channel. Dragging people between parties is slow in slash commands, and the leader does it on a phone. Some event types, such as Guild Bosses, are fought as one big group and need no statics.

## Decision

* **Statics per event.** Attendance changes every fight, so each event gets its own statics, built from its sign-ups.
* **A flag per event type.** `event_type.statics`, on by default, off for Guild Bosses. Admins change it with `/wgm event types action:statics`.
* **A web page served by the app.** A mobile-first page at `/builder` in this repo, served by the same Litestar app as the Discord endpoint, with its API under `/api`. The first draft comes from Lovable.
* **Opened from Discord with a one-time link.** `/wgm static build` replies privately with a link holding a random token (stored hashed, 10 minutes, one use). The page swaps it for a 12-hour session cookie. Every save and publish checks the wgm-admin role again.
* **Publish posts in Discord.** The bot posts the statics in the server's static check-ins channel and edits that post when they change.
* **Shared rules.** Commands and the web API use the same services, so settings and rules live in one place.

## Consequences

### Positive

* Admins build statics on a phone and members see them in Discord, with no screenshots.
* One app, one origin: no CORS, simple cookies, one deploy.

### Negative

* A JavaScript app to build, test and deploy alongside the Python one.
* The page can't be bookmarked: admins start from Discord each time.

## Considered Alternatives

* Discord OAuth login: client secrets and redirect URLs per environment, and the bot still has to read member roles. Can be added later as a second way in.
* Hosting the page separately (Lovable, GitHub Pages): needs CORS and cross-site cookies.
* Building statics with slash commands and buttons: too many steps per member.
