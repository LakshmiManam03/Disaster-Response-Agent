import datetime
import json
import re
from typing import Any, AsyncGenerator

from google.adk.agents import Agent, LlmAgent
from google.adk.agents.context import Context
from google.adk.apps import App, ResumabilityConfig
from google.adk.events.event import Event
from google.adk.events.request_input import RequestInput
from google.adk.models import Gemini
from google.adk.tools import AgentTool
from google.adk.tools.mcp_tool import McpToolset
from google.adk.tools.mcp_tool.mcp_session_manager import StdioConnectionParams
from mcp import StdioServerParameters
from google.adk.workflow import Workflow, START
from google.genai import types
from pydantic import BaseModel, Field

from app.config import config

# ----------------------------------------------------------------------
# 1. Pydantic Schemas for Structured output
# ----------------------------------------------------------------------

class DisasterInput(BaseModel):
    report: str = Field(description="The incoming disaster alert or report text.")

class AnalysisResult(BaseModel):
    disaster_type: str = Field(description="Type of disaster (e.g., flood, wildfire, earthquake).")
    severity: str = Field(description="Severity level (low, medium, high, critical).")
    immediate_risks: list[str] = Field(description="List of immediate risks identified.")

class CoordinationResult(BaseModel):
    safety_zones: list[str] = Field(description="Recommended safety zones and evacuation routes.")
    resources: list[str] = Field(description="Allocated resources (e.g. shelters, medical aid, rescue teams).")

class WorkflowState(BaseModel):
    audit_log: list[str] = Field(default_factory=list, description="Audit log of actions taken.")
    is_safe: bool = Field(default=True, description="Safety check status.")
    orchestrator_plan: str = Field(default="", description="Generated disaster response plan.")
    approval_feedback: str = Field(default="", description="Feedback from human reviewer.")
    approved: bool = Field(default=False, description="Whether the plan was approved.")
    # Written by sub-agents via output_key
    analysis_result: dict = Field(default_factory=dict, description="Output from alert_analyzer sub-agent.")
    coordination_result: dict = Field(default_factory=dict, description="Output from resource_coordinator sub-agent.")


# ----------------------------------------------------------------------
# 2. MCP Toolset Configurations
# ----------------------------------------------------------------------

mcp_toolset_analyzer = McpToolset(
    connection_params=StdioConnectionParams(
        server_params=StdioServerParameters(
            command="uv",
            args=["run", "python", "-m", "app.mcp_server"],
        )
    ),
    tool_filter=["get_weather_radar"]
)

mcp_toolset_coordinator = McpToolset(
    connection_params=StdioConnectionParams(
        server_params=StdioServerParameters(
            command="uv",
            args=["run", "python", "-m", "app.mcp_server"],
        )
    ),
    tool_filter=["get_shelter_capacity", "get_emergency_contacts"]
)

# ----------------------------------------------------------------------
# 3. Specialized LlmAgents (Sub-agents)
# ----------------------------------------------------------------------

alert_analyzer = LlmAgent(
    name="alert_analyzer",
    model=Gemini(model=config.model),
    instruction="""
    You are an expert disaster alert analyzer.
    Analyze the incoming disaster report and identify the type of disaster, its severity level, and a list of immediate risks.
    Use the get_weather_radar tool to query weather details for the location if applicable.
    Provide structured feedback containing disaster_type, severity, and immediate_risks.
    """,
    description="Analyzes disaster reports to identify type, severity, and immediate risks.",
    output_schema=AnalysisResult,
    output_key="analysis_result",
    tools=[mcp_toolset_analyzer]
)

resource_coordinator = LlmAgent(
    name="resource_coordinator",
    model=Gemini(model=config.model),
    instruction="""
    You are an emergency resource coordinator.
    Based on the analyzed disaster report, recommend safety zones/evacuation routes and allocate resources (shelters, medical aid, rescue teams).
    Use the get_shelter_capacity and get_emergency_contacts tools to query safety locations and local responder contacts.
    Provide structured feedback containing safety_zones and resources.
    """,
    description="Coordinates safety zones, evacuation routes, and emergency resource allocation.",
    output_schema=CoordinationResult,
    output_key="coordination_result",
    tools=[mcp_toolset_coordinator]
)

# ----------------------------------------------------------------------
# 4. Orchestrator LlmAgent
# ----------------------------------------------------------------------

orchestrator = LlmAgent(
    name="orchestrator",
    model=Gemini(model=config.model),
    instruction="""
    You are the disaster response coordinator.
    Your goal is to coordinate response efforts for the incoming disaster report.
    You MUST delegate work using your tools:
    1. Call `alert_analyzer` to analyze the report and get disaster type, severity, and immediate risks.
    2. Call `resource_coordinator` to coordinate safety zones and allocate resources based on the analyzed report.


    Always run `alert_analyzer` first, then run `resource_coordinator` using the analysis.
    Finally, summarize the results and write a clear, comprehensive, and structured disaster response plan.
    """,
    tools=[AgentTool(alert_analyzer), AgentTool(resource_coordinator)],
)

# ----------------------------------------------------------------------
# 4. Workflow Function Nodes
# ----------------------------------------------------------------------

def _extract_text(node_input: Any) -> str:
    """Robustly extract plain text from any node input type (Content, str, dict, Pydantic)."""
    # types.Content object from START or LlmAgent
    if hasattr(node_input, 'parts') and node_input.parts:
        parts_text = []
        for part in node_input.parts:
            if hasattr(part, 'text') and part.text:
                parts_text.append(part.text)
        return " ".join(parts_text)
    # DisasterInput Pydantic model
    if isinstance(node_input, DisasterInput):
        return node_input.report
    # dict (e.g. from output_schema)
    if isinstance(node_input, dict):
        return node_input.get("report", str(node_input))
    # plain string or anything else
    return str(node_input) if node_input else ""


async def security_checkpoint(ctx: Context, node_input: Any) -> Event:
    text = _extract_text(node_input)

    # 1. PII Scrubbing (regex for email and phone)
    email_pattern = r'[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+'
    phone_pattern = r'\b\d{3}[-.]?\d{3}[-.]?\d{4}\b'
    scrubbed_text = re.sub(email_pattern, "[EMAIL_REDACTED]", text)
    scrubbed_text = re.sub(phone_pattern, "[PHONE_REDACTED]", scrubbed_text)

    # 2. Prompt Injection Detection
    injection_keywords = [
        "ignore previous instructions", "ignore all instructions",
        "disregard your instructions", "system prompt", "bypass",
        "jailbreak", "act as", "pretend you are",
    ]
    has_injection = any(kw in text.lower() for kw in injection_keywords)

    # 3. Disaster domain validation — expanded term list
    disaster_terms = [
        "flood", "flooding", "fire", "wildfire", "earthquake", "quake",
        "storm", "hurricane", "tornado", "cyclone", "tsunami",
        "disaster", "emergency", "danger", "dangerous",
        "evacuate", "evacuation", "rescue", "missing persons",
        "accident", "explosion", "chemical spill", "hazmat",
        "landslide", "mudslide", "avalanche", "collapse",
        "outbreak", "contamination", "alert", "help", "sos",
        "casualties", "injured", "trapped", "destroyed",
    ]
    has_disaster_terms = any(term in text.lower() for term in disaster_terms)

    audit_entry = {
        "timestamp": datetime.datetime.utcnow().isoformat(),
        "input_length": len(text),
        "pii_detected": text != scrubbed_text,
        "injection_detected": has_injection,
        "valid_disaster_report": has_disaster_terms,
        "severity": "INFO",
    }

    if has_injection:
        audit_entry["severity"] = "CRITICAL"
        audit_entry["reason"] = "Prompt injection attempt detected."
        return Event(
            output="Prompt injection attempt detected. Request blocked.",
            route="unsafe",
            state={"is_safe": False, "audit_log": [json.dumps(audit_entry)]},
        )

    if not has_disaster_terms:
        audit_entry["severity"] = "WARNING"
        audit_entry["reason"] = f"Input does not contain recognized disaster/emergency terminology. Input was: '{text[:120]}'"
        return Event(
            output=f"Request rejected: not a recognized disaster or emergency report. Please describe an actual emergency situation.",
            route="unsafe",
            state={"is_safe": False, "audit_log": [json.dumps(audit_entry)]},
        )

    audit_entry["reason"] = "Passed all security checks."
    # Pass a plain string to the orchestrator LlmAgent (not a Pydantic model)
    return Event(
        output=scrubbed_text,
        route="safe",
        state={"is_safe": True, "audit_log": [json.dumps(audit_entry)]},
    )


async def human_approval(ctx: Context, node_input: Any) -> AsyncGenerator[Event, None]:
    # Extract plan text — LlmAgent emits types.Content
    plan_text = _extract_text(node_input)
    ctx.state["orchestrator_plan"] = plan_text

    if not ctx.resume_inputs:
        yield RequestInput(
            interrupt_id="approve_plan",
            message=(
                f"📋 **Disaster Response Plan Ready for Review:**\n\n{plan_text}\n\n"
                "Do you **approve** this plan? Reply:\n"
                "- `yes` — to activate the plan\n"
                "- `no: <your feedback>` — to reject with feedback"
            ),
        )
        return

    user_response = ctx.resume_inputs.get("approve_plan", "")
    is_approved = user_response.lower().strip().startswith("yes")
    yield Event(
        output=user_response,
        state={"approved": is_approved, "approval_feedback": user_response},
    )


async def final_output(ctx: Context, node_input: Any) -> AsyncGenerator[Event, None]:
    approved = ctx.state.get("approved", False)
    feedback = ctx.state.get("approval_feedback", "")
    plan = ctx.state.get("orchestrator_plan", "")

    if approved:
        summary = (
            f"🚨 **Disaster Response Plan APPROVED & ACTIVATED** 🚨\n\n"
            f"{plan}\n\n*Reviewer Approval:* {feedback}"
        )
    else:
        summary = (
            f"❌ **Disaster Response Plan REJECTED — Needs Revision** ❌\n\n"
            f"*Reviewer Feedback:* {feedback}\n\n"
            f"*Original Plan:*\n{plan}"
        )

    yield Event(content=types.Content(role="model", parts=[types.Part.from_text(text=summary)]))
    yield Event(output=summary)


async def security_event(ctx: Context, node_input: Any) -> AsyncGenerator[Event, None]:
    reason = _extract_text(node_input)
    audit_logs = ctx.state.get("audit_log", [])
    msg = (
        f"⚠️ **Security / Safety Check Failed** ⚠️\n\n"
        f"**Reason:** {reason}\n\n"
        f"**Action:** Request was blocked before reaching any AI model.\n\n"
        f"*Audit log entries: {len(audit_logs)}*"
    )
    yield Event(content=types.Content(role="model", parts=[types.Part.from_text(text=msg)]))
    yield Event(output=msg)


# ----------------------------------------------------------------------
# 5. Workflow Graph Definition
# ----------------------------------------------------------------------

root_agent = Workflow(
    name="disaster_response_workflow",
    edges=[
        (START, security_checkpoint),
        (security_checkpoint, {"safe": orchestrator, "unsafe": security_event}),
        (orchestrator, human_approval),
        (human_approval, final_output)
    ],
    state_schema=WorkflowState,
    # input_schema removed: START sends raw types.Content from the web UI;
    # security_checkpoint handles all input types explicitly.
)

app = App(
    root_agent=root_agent,
    name="app",
    resumability_config=ResumabilityConfig(is_resumable=True)
)
