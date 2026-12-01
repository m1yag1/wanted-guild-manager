# Post events a set time before they start

* Status: proposed
* Date: 2026-12-01

## Context and Problem Statement

Guild managers plan events days ahead, as they did with the TLGM calendar. If every event posts the moment it's made, the sign-up channel fills with far-off events, in whatever order they were typed. Members should see an event when it's close, and the channel should read in start order.

## Decision

* **Two event plugin settings, not commands.** `WGM_EVENT_POST_HOURS` (default 24, 0 posts right away) says how long before the start an event is posted. `WGM_EVENT_POST_EARLIEST` (default 09:00 in `WGM_TIMEZONE`, `any` for any time) keeps posts from going out overnight. A post due earlier in the day waits until then, unless that's after sign-ups close. `/wgm event settings` shows them. Changing them means changing the deploy environment and redeploying.
* **The post time is stored on the event.** Create works out `event.post_at` from the settings, and edit works it out again when the start moves. An event with `post_at` and no post, not cancelled or deleted, is waiting. Storing it keeps the job a plain query, and lets the dev seed's posts-soon preset post in two minutes whatever the settings say. A new setting applies to events made after the redeploy.
* **A job posts them.** An event plugin job, on the close job's interval, posts due events soonest start first, in the event channel (or where the event was made if none is set). A post Discord refuses stays waiting for the next run, and `/wgm event list` shows it as overdue.
* **Nobody joins a waiting event.** It shows in `/wgm event list` and can be edited or cancelled, but sign-ups, admin add and remove, and reminders wait for the post.

## Consequences

### Positive

* Events post in start order, a day out, during the day.
* No new command: the slash command list stays short.

### Negative

* An event made inside the window posts at once, so it can land after a later event that's already up. Discord can't reorder posts.
* Admins can't change the post time from Discord; it takes a redeploy.
* Every command that touches a post has to handle an event without one.

## Considered Alternatives

* A `/wgm event post-time` command with per-server settings in the database: one more command for something that rarely changes.
* A post time per event: more options on create, and one rule for the server is enough.
* Working out the post time from the settings each time instead of storing it: a new setting would reach waiting events too, but the seed couldn't make an event that posts soon, and the job would need the settings to find due events.
