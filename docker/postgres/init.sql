-- Local development only. Creates the runtime role the app connects as.
-- The migration (0001) grants it access and turns on row-level security.
-- On Neon, create this role in the dashboard (or run: CREATE ROLE pilot_app LOGIN PASSWORD '...').
CREATE ROLE pilot_app LOGIN PASSWORD 'pilot_app';
CREATE EXTENSION IF NOT EXISTS vector;
