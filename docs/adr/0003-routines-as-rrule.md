# 0003 — Routines stored once as RRULEs, expanded on demand

**Status:** accepted (Day 1)

## Decision
A recurring event (college every weekday, gym Mon/Wed/Fri) is one `events` row with an RFC 5545
`recurrence` rule. `skills/recurrence.py` expands it only for the dates being viewed or scheduled.

## Why
The old code deleted and re-inserted about 2,500 fixed events on every home page visit, the same
default routine for every user. RRULE is the standard Google Calendar uses, so a later Google sync
maps one-to-one.
