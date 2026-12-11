"""AIm's Improvement Crew (CrewAI). See crews/README.md.

CrewAI sends anonymous usage telemetry by default; AIm's crew switches it off before crewai loads.
"""

import os

os.environ.setdefault("CREWAI_DISABLE_TELEMETRY", "true")
os.environ.setdefault("OTEL_SDK_DISABLED", "true")
