# Disaster Response Agent - Submission Write-up

## Title
Disaster Response Agent: Graph-Based Emergency Coordination Agent

## Elevator Pitch
Disaster Response Agent is a graph-driven multi-agent system that filters emergency reports, automatically sanitizes sensitive PII, and leverages custom MCP tools to draft actionable safety and evacuation plans with human-in-the-loop validation.

## Problem Statement
During large-scale emergency situations (floods, fires, earthquakes), responders and dispatchers are overwhelmed with raw, unstructured communications. Extracting core incident details (location, severity), identifying nearby shelter assets, routing first responders, and coordinating resources is manual, slow, and error-prone. Additionally, transmitting raw transcripts often leaks sensitive PII, and deploying LLMs without robust prompt-injection protection exposes the system to prompt injection exploits.

## Solution Details
We implemented a robust graph workflow utilizing ADK 2.0 graph topologies, structured with:
- **`START` Node:** Receives raw text query from the user.
- **`security_checkpoint` Node (Function Node):** Scrubs PII, checks for prompt injection keywords, and validates that queries belong strictly to the emergency/disaster domain.
- **`orchestrator` Agent (`LlmAgent`):** Actively calls specialized sub-agents via `AgentTool` to perform task-oriented analysis and resource coordinating.
- **`alert_analyzer` Agent (`LlmAgent`):** Performs critical disaster classification, risk assessments, and fetches real-time local weather radar data.
- **`resource_coordinator` Agent (`LlmAgent`):** Dynamically allocates emergency shelters and retrieves emergency contacts.
- **`human_approval` Node (HITL validation):** Intercepts the generated response, presenting the summary to the dispatcher/user for manual approval or feedback.
- **`final_output` / `security_event` Nodes (Function Nodes):** Terminal nodes that deliver the approved plan or security violation logs.

Graph-based workflows are selected to ensure safety boundaries (e.g., prompt injection checks always run *before* any LLM receives inputs, and human verification is a mandatory gate before final response execution).

## MCP Tools Created
Built using the Python MCP SDK (`FastMCP`) and run as a stdio subprocess:

1. **`get_shelter_capacity(location: str) -> str`**
   - **What it does:** Fetches list of open emergency shelters, their maximum capacity, current occupancy, and status (e.g.,FIU Arena, Moscone Center).
   - **Why useful:** Allows the coordinator to identify nearby safe shelters without manually searching directories.

2. **`get_weather_radar(location: str) -> str`**
   - **What it does:** Queries weather warnings (flash floods, heavy wind, storm spikes) for the emergency location.
   - **Why useful:** Warns the coordinator of active meteorological dangers that could impact rescue operations.

3. **`get_emergency_contacts(location: str) -> str`**
   - **What it does:** Returns location-specific contact numbers for dispatch, fire department, and local Red Cross chapters.
   - **Why useful:** Inserts exact first responder hotlines directly into the finalized action plan.

## Security Guardrails
- **PII Scrubbing:** Regular expressions scrub and redact phone numbers and email addresses into `[PHONE_REDACTED]` and `[EMAIL_REDACTED]`.
- **Prompt Injection Block:** Scans inputs for malicious override keywords (`ignore previous instructions`, `bypass`, `jailbreak`, etc.) and immediately routes execution to the terminal `security_event` node.
- **Domain Filter:** Restricts processing to text queries containing known emergency terms (`flood`, `fire`, `quake`, `evacuate`, `sos`, etc.).
- **Audit Logging:** Every checkpoint execution compiles a structured JSON entry logging validation decisions (INFO, WARNING, or CRITICAL) to track system status.

## Future Enhancements
- **Dynamic Live Ingestion:** Connect to real-time police scanners or Twitter/X firehose feeds using open APIs.
- **True Routing Coordinates:** Integrate mapping APIs (Google Maps API) for visual routing in the playground UI.
- **Persistence:** Switch session storage to Google Cloud SQL for persistence across multiple dispatcher shifts.

## Instructions to Run and Test
1. Clone the project code and set up `.env` containing your `GOOGLE_API_KEY`.
2. Install local dependencies:
   ```bash
   uv sync --link-mode=copy
   ```
3. Start the playground UI:
   - **Windows:** `uv run adk web app --host 127.0.0.1 --port 18081 --reload_agents`
   - **macOS / Linux:** `make playground`
4. Access http://127.0.0.1:18081 in your browser and select the `disaster_response_workflow` agent.
