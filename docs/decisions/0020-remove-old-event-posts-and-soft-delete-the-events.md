# Remove old event posts and soft delete the events

* Status: proposed
* Date: 2026-11-30

## Context and Problem Statement

Every staging deploy runs the smoke tests, and each run seeds test events. Their posts pile up in the test server's sign-up channel, along with test events seeded by hand. Production will collect old event posts the same way. Later we may want attendance history, so the database rows should not be lost.

## Decision

* **One setting, `WGM_EVENT_KEEP_HOURS`.** Unset keeps events forever. That's the production default for now. Staging uses 1.
* **A job in the event plugin, at start and then hourly.** It finds events that started more than that many hours ago and aren't deleted yet, including cancelled ones. Running at start means frequent deploys can't put it off.
* **Test events count from when they were made.** Events from `/wgm event seed` (dev mode only, type Test) start in the future, so counting from the start would keep smoke posts for a day or more.
* **The post is removed, the row is soft deleted.** The job deletes the Discord post and sets `deleted_at`, like `/wgm event delete`. Sign ups, history and statics stay. An empty `deleted_by` means the app removed it, not an admin.
* **Failures retry.** A post that's already gone counts as removed. Any other Discord error leaves the event for the next run.

## Consequences

### Positive

* Staging stays readable with no smoke teardown or dev-only cleanup endpoint.
* Attendance history can be built later from rows that were kept.

### Negative

* Rows still grow. A hard purge can be added later if the database gets large.

## Considered Alternatives

* Smoke teardown that deletes its own events: only covers smoke events, needs a dev endpoint, and leaves events seeded by hand.
* Hard deleting old events: loses history we may want, and SQLite isn't enforcing foreign keys here, so every child table would need its own delete.
