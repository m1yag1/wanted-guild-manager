# Repeat events weekly, one week at a time

* Status: proposed
* Date: 2026-12-02

## Context and Problem Statement

Most guild events happen on the same day and time every week, such as Siege on Saturday at 20:00. Admins make each one by hand with `/wgm event create`. They want to set it up once. Each week still needs its own sign ups, statics and reminder, and its post shouldn't go up a week early.

## Decision

* **A series is a template.** `event_series` keeps the title, type, description, weekday, start time, close minutes and who made it. Each week is a normal `event` with a `series_id`. Nothing carries over from one week to the next: sign ups, statics and reminders are per week.
* **`repeat:weekly` on `/wgm event create`.** The date and time typed are the first week. `once` is the default and works as before.
* **Or `repeat:bi-weekly`, every 2 weeks.** Siege and Inter-server alternate Sundays, so each one is every other week. The series keeps `every_weeks` and its `first_day`, and weeks are counted from that day.
* **One week exists at a time.** A job on `close_check_seconds` finds series that are still repeating (`stopped_at` empty) whose latest week has started, and makes the next one. It waits with a `post_at` from the post time settings (ADR 0021), so the posting job puts it up as usual. The latest week counts even if it was cancelled or deleted, so skipping one week doesn't stop the series. If the app was down, missed weeks are skipped, not made late. A unique `(series_id, starts_at)` keeps the job from making a week twice.
* **Times are the wall clock in the guild's time zone.** The series stores the start as a local time with its zone (`WGM_TIMEZONE`, America/New_York). The next week is the first scheduled day at least half a step after the latest week, at that time, converted to UTC. So 20:00 stays 20:00 when daylight saving starts or ends, and moving one week a few days doesn't shift the series.
* **Changing a series comes next.** Edit, cancel and delete will get a scope option, this week or all weeks, and the list will mark repeating events. Until then an admin changes one week at a time.

## Consequences

### Positive

* Admins set up a weekly event once.
* Each week is an ordinary event, so posting, closing, reminders, statics and the list work without changes.
* A change to the series reaches every week not made yet, with nothing to rewrite.

### Negative

* Weeks after the next one aren't in `/wgm event list`, so admins can't see or cancel them ahead of time.
* A series can't be stopped or changed from Discord until the scope option lands.

## Considered Alternatives

* Making the weeks ahead of time, such as the next 8: they'd show in the list, but changing the series means rewriting every future row, and they'd need tidying when it stops.
* Storing a UTC time and adding 7 days: the start would move an hour twice a year.
* Copying the last week's roster forward: members would show as attending weeks they never answered.
