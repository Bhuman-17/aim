# app/services/

Business logic (`<subject>_service.py`): what happens, in what order. Services receive a `UserContext`, call repositories for data, skills for maths and agents for the model. No SQL, no HTTP.

- `chat_service.py`: runs the planner graph for one request and turns it into server-sent events; books an approved plan in its own transaction before resuming the graph.
- `plan_service.py`: draft plan -> timetable preview (via the scheduling skill for the plan shape) -> booking (goal, answers, steps, work sessions).
- `calendar_service.py`: events, clashes, free slots / `free_blocks`.
