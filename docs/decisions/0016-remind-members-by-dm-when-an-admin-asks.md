# Remind members by DM when an admin asks

* Status: proposed
* Date: 2026-11-29

## Context and Problem Statement

Members forget to answer event posts, and admins chase them one by one. The Discord server has 300+ members, but only the in-game guild's members should be asked. ADR 0010 planned reminders as a timed background task. Admins would rather decide when to nudge, and a timer would DM people who already said they'd answer later.

## Decision

`/wgm event remind event:<pick>` (wgm-admin) DMs the members who haven't answered.

* **Who:** members with the `wgm-guildmate` role, which `/wgm setup` creates, minus bots and anyone who already answered. Listing members needs the Server Members Intent.
* **When:** only when an admin runs it, and only once per event (`event.reminded_at`, `reminded_by`). Closed and cancelled events are refused.
* **Confirm first:** a private "DM N members?" with Send and Not now, since DMs can't be unsent. Who to DM is worked out again on Send.
* **The DM holds the sign-up buttons.** Pressing one records the answer, updates the post and redraws the DM. In a DM Discord sends the user but not the member, so the member is looked up in the event's server.
* **In the background:** DMs go out after the answer, with the client's 429 retry. The private reply then says how many were sent and names the members whose privacy settings block DMs.
* **No opt-out:** being in the guild means getting reminders.

This replaces ADR 0010's line about reminders running as a background task.

## Consequences

### Positive

* Admins decide when and for which event, and nobody gets more than one reminder per event.
* Members can answer from the DM without finding the post.

### Negative

* Admins must keep `wgm-guildmate` up to date.
* Members with closed DMs can't be reached; admins only get their names.

## Considered Alternatives

* A timed reminder (for example a day before closing): automatic, but DMs everyone at a time nobody chose, and needs per-server settings.
* Pinging in the event channel: one message, but it pings the whole role and members ignore it.
* Per-server on/off setting: not needed while reminders only go out when an admin asks.
