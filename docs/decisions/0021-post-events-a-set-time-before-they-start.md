# Post events a set time before they start

* Status: proposed
* Date: 2026-11-30

## Context and Problem Statement

Guild managers plan events days ahead, as they did with the TLGM calendar. If every event posts the moment it's made, the sign-up channel fills with far-off events, in whatever order they were typed. Members should see an event when it's close, and the channel should read in start order.

## Decision

* **A server setting, not a per-event one.** `guild_settings.post_hours` (default 24) says how long before the start an event is posted. 0 posts right away, as before. `/wgm event post-time` changes it and `/wgm event settings` shows it.
* **An earliest time of day.** `guild_settings.post_earliest` (minutes after midnight in the bot's time zone, unset for any time) keeps posts from going out overnight. A post due earlier in the day waits until then, unless that's after sign-ups close.
* **Waiting is derived, not stored.** An event with no post yet, not cancelled or deleted, is waiting. Its post time is worked out from the setting, so changing the setting applies to every waiting event.
* **A job posts them.** An event plugin job posts due events, soonest start first.
* **Nobody joins a waiting event.** It shows in `/wgm event list`, can be edited or cancelled, but sign-ups, admin add and remove, and reminders wait for the post.

## Consequences

### Positive

* Events post in start order, a day out, during the day.
* Old events and servers that set 0 hours behave as before.

### Negative

* An event made inside the window posts at once, so it can land after a later event that's already up. Discord can't reorder posts.
* Every command that touches a post has to handle an event without one.

## Considered Alternatives

* A post time per event: more options on create, and Mike wants one rule for the server.
* Storing the post time on the event: changing the setting would then need to rewrite waiting events.
