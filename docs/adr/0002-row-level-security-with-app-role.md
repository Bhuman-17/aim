# 0002 — Row-level security, with the app connecting as a non-owner role

**Status:** accepted (Day 1)

## Decision
Every table has RLS policies. The app connects as `pilot_app` (not the table owner) and sets
`app.user_id` per transaction. Lookups that must happen before the user is known (first sign-in)
and the space list (to avoid policy recursion) use SECURITY DEFINER functions.

## Options considered
1. Filter by user in every query in Python. One forgotten WHERE leaks data.
2. RLS with FORCE on the owner role (FinDoc's approach). Works, but SECURITY DEFINER helpers then
   recurse through `memberships`.
3. RLS + separate non-owner runtime role. **Chosen.** Same guarantee, simpler helpers.

## Evidence
Tested on Day 1 against Postgres 16: a second user saw 0 of the first user's goals and events,
could not insert into their space, and an unfiltered UPDATE changed 0 rows.
