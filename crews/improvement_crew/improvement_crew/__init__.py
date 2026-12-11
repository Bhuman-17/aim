"""AIm's Improvement Crew (CrewAI). See crews/README.md.

CrewAI sends anonymous usage telemetry by default and offers to upload traces; AIm's crew switches both
off before crewai loads.
"""

import os

os.environ.setdefault("CREWAI_DISABLE_TELEMETRY", "true")
os.environ.setdefault("OTEL_SDK_DISABLED", "true")
os.environ.setdefault("CREWAI_TRACING_ENABLED", "false")  # no "View trace?" prompt, nothing sent
