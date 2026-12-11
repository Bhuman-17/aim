# app/models/

One file per table (or two closely related tables). Must match the migrations in `alembic/versions/`. Change a table = change the model AND add a migration.

- `document.py`: `documents` (uploaded PDFs) and `chunks` (page-tagged text, `embedding vector(1536)`, generated `tsv`). Day 4, migration 0004.
- `invitation.py`: `invitations` (team invites: email, role, sha256 of the token, expiry, accepted). Day 6, migration 0005.
- `user_fact.py`: `user_facts` (what AIm remembers about a user: one value per key, category, source chat/user). Memory Keeper, migration 0011.
- `notification.py`: `notifications` (what AIm did on its own, linked to the plan change Undo reverses). Migration 0012, which also adds `preferences.autonomy`.
  Migration 0014 adds `dedupe_key` (unique per user), `link`, the reminder kinds, and the reminder / quiet-hours / briefing columns on `preferences`.
- `feedback.py`: `feedback` (👍/👎; a 👎 may carry what the user chose to share) and `review_items` (the reviewers' queue: feedback, safety refusals by category, eval items; open / escalated / resolved). Migration 0015.
- `goal.py`: `goals.links` / `goals.budget` (migration 0013) keep the approved plan's "Book and do" links and budget split.
- `chat.py`: `chats` (one per conversation: title, `title_source` auto | user, booked `goal_id`) and `chat_items` (the transcript in order: messages, question cards, answers, plan cards, re-plans, booked). Migration 0016.
- `goal_revision.py`: `goal_revisions`: one change to a booked plan (source page | chat, status proposed | applied | rejected | undone, summary lines, before/after snapshots). Migration 0017.
- `photo_cache.py`: `photo_cache`: Unsplash answers shared by everyone, keyed by a sha256 of the search words (no user text). Migration 0018.
- `lookup_cache.py`: `lookup_cache`: places, forecasts and exchange rates shared by everyone, keyed by a sha256 (no place text). Migration 0022.
