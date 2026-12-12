# Showcase account (development only)

A way to fill **your own development account** with the same content as "Explore a demo", so every tab
(Chat, Plans, Calendar, Insights, Library, You) has something real to show in screenshots and walkthroughs.

## What it creates

- 3 goals with approved plans: GATE CSE (effort), a first 5K (routine), a Dubai trip (itinerary),
  18 steps and 18 work sessions laid out around today
- 3 calendar events
- 4 memory facts (home city, preferred time and so on)

The content comes from `backend/app/services/demo_service.py`, the same code that builds the demo account.

## Run it

```bash
cd backend
uv run python scripts/seed_showcase.py --email you@example.com --replace-my-data
```

## What it does to your account

It **replaces** that account's own goals (with their steps and sessions), calendar events, memory facts
and chats. Without `--replace-my-data` it only explains this and stops.

## Safety

- Development only: it refuses any `APP_ENV` other than `development`, and there is no override.
- The account is looked up by email with one read-only query on the migration connection. Everything it
  writes goes through the app role (`pilot_app`) as that user, with row-level security on.
- It prints only the database host and the counts, never a URL, password or the email address.
- It never touches the shared demo account or anyone else's rows.

## Undo

Delete the showcase goals from the Plans tab and the facts from the You page, or run it again
(it replaces, it does not add).
