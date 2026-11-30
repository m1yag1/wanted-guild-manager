# Collect feedback in its own plugin

* Status: proposed
* Date: 2026-11-29

## Context and Problem Statement

Members want to tell admins things about the guild and about the bot itself, sometimes without being named. Admins need to see it all, mark it handled and answer. Members want to see their own feedback and any answers.

## Decision

A `feedback` plugin (ADR 0013), on by default, owns `/wgm feedback ...`.

* **Types per server, with hints.** `feedback_type` rows are copied from a starter list the first time a server needs them, like event types: Guild, wgm-feature and wgm-bug. Each has a hint shown in the empty text box, such as a user story for features or steps to reproduce for bugs. Admins list, add, remove and change hints with `/wgm feedback types`. A table rather than an enum, so admins add types without a release.
* **Send.** `/wgm feedback send type anonymous` opens a form; anyone in the server can send. Feedback is numbered per server (#12).
* **Anonymous means not stored.** With `anonymous:True` the sender's ID and name are never saved, so nobody can find out who sent it, admins and database owners included. The cost: no DM for replies, and it never appears in anyone's own list.
* **List.** Members see their own feedback; admins see everyone's (or their own with `mine`), by type and open or all, 5 per page with each one's latest reply.
* **Done.** `/wgm feedback done number` marks it handled. Nothing is deleted.
* **Replies.** `/wgm feedback reply number` opens a form; the reply is saved and DMed to the sender.
* **Forms open at once.** Slash commands normally answer "thinking..." and finish later (ADR 0010), but Discord can't show a form after that. Subcommands marked `opens_form` run before answering, so they must answer within 3 seconds.

## Consequences

### Positive

* Members choose how named they are, and anonymous really is anonymous.
* One place for guild and bot feedback, with a history admins can work through.

### Negative

* Anonymous senders can't be answered privately or rate-limited.
* `opens_form` commands must stay fast: a slow database call there fails the command.

## Considered Alternatives

* Anonymous hidden from admins but stored: lets admins reply privately, but members have to trust whoever can read the database.
* A feedback channel: no code, but no anonymity and no way to track what's handled.
* One combined bot type (feature and bug together): fewer types, but one hint can't fit both.
