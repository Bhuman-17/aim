# app/schemas/

Pydantic shapes for API input and output (`<subject>_schemas.py`). Input classes end in `Create`/`Update`, output classes in `Out`. Validation errors here become clear 422 responses.

- `document_schemas.py`: `DocumentOut` (your notes). `ChatMessageIn.document_ids` (max 5) attaches notes to a chat message.
- `progress_schemas.py`: `ProgressOut` (per goal: cards, burndown, weeks, steps) and the Ask box (`InsightQuestionIn` / `InsightAnswerOut`).
- `trip_schemas.py`: `TripOut` (map pins, days with weather, forecast note, local money with the rate date).
- `team_schemas.py`: teams, members, invites (`InviteOut.sent` / `link` only right after inviting), shared goals and steps, `WorkloadOut`, `CommonSlotOut`, `TeamDeletedOut`, `GoalUnsharedOut`.
- `voice_schemas.py`: `VoiceStatusOut`, `VoiceTokenOut`, `SpeakIn`.
