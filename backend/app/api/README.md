# app/api/

HTTP layer. `deps.py` builds the UserContext (login + database session with row-level security). `routes/` holds one file per resource (`<subject>_routes.py`), each only validating input and calling ONE service. No business logic, no SQL here.
