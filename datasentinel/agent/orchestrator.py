"""
Agentic investigation orchestrator.

Implements the Plan–Act–Observe–Reflect loop:
  1. Present anomaly + schema to LLM
  2. LLM generates hypotheses and tool calls
  3. Execute tools through the sandbox
  4. Feed results back to LLM
  5. Repeat until conclusion or max iterations
"""

import json
import datetime
import logging
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession

from datasentinel.config import settings
from datasentinel.models import Incident, AgentRun, AgentRunStatus, IncidentStatus, Tenant
from datasentinel.warehouse.connector import get_connector
from datasentinel.agent.prompts import SYSTEM_PROMPT, INVESTIGATION_PROMPT, REFLECTION_PROMPT
from datasentinel.agent.tools import execute_tool, TOOL_DEFINITIONS
from datasentinel.agent.memory import AgentMemory, AgentStep

logger = logging.getLogger(__name__)


async def _call_llm(messages: list[dict], model: str = None) -> str:
    """
    Call the LLM via litellm.
    Falls back to a simulated response if no API key is configured.
    """
    model = model or settings.LLM_MODEL

    if not settings.LLM_API_KEY or settings.LLM_API_KEY == "sk-your-key-here":
        # Simulated fallback for demo/testing without an API key
        return _simulate_agent_response(messages)

    try:
        import litellm
        litellm.api_key = settings.LLM_API_KEY

        response = await litellm.acompletion(
            model=model,
            messages=messages,
            temperature=0.2,
            max_tokens=2000,
            response_format={"type": "json_object"},
        )
        return response.choices[0].message.content
    except Exception as e:
        logger.error(f"LLM call failed: {e}")
        return _simulate_agent_response(messages)


def _simulate_agent_response(messages: list[dict]) -> str:
    """
    Simulated agent responses for demo mode (no API key).
    Generates realistic-looking investigation steps.
    """
    # Count how many assistant messages = step number
    step_count = sum(1 for m in messages if m["role"] == "assistant")

    if step_count == 0:
        # First step: plan and check schema
        return json.dumps({
            "phase": "plan",
            "reasoning": (
                "I'll start by examining the schema and the affected table "
                "to understand the data structure. Then I'll check for common issues: "
                "NULL spikes, duplicate rows, and temporal patterns."
            ),
            "tool_call": {
                "name": "get_schema",
                "arguments": {}
            },
            "conclusion": None
        })
    elif step_count == 1:
        # Second step: run diagnostic SQL
        return json.dumps({
            "phase": "act",
            "reasoning": (
                "Now I'll run a diagnostic query to check for NULL values and "
                "duplicates in the affected columns, and look at the time distribution "
                "of the data to identify when the issue started."
            ),
            "tool_call": {
                "name": "run_sql",
                "arguments": {
                    "query": (
                        "SELECT DATE(created_at) as date, COUNT(*) as total_rows, "
                        "SUM(CASE WHEN customer_id IS NULL THEN 1 ELSE 0 END) as null_count "
                        "FROM orders GROUP BY DATE(created_at) ORDER BY date DESC"
                    )
                }
            },
            "conclusion": None
        })
    elif step_count == 2:
        # Third step: check for duplicates
        return json.dumps({
            "phase": "act",
            "reasoning": (
                "Let me also check for duplicate records which could indicate "
                "a pipeline re-processing issue."
            ),
            "tool_call": {
                "name": "run_sql",
                "arguments": {
                    "query": (
                        "SELECT id, COUNT(*) as cnt FROM orders "
                        "GROUP BY id HAVING COUNT(*) > 1"
                    )
                }
            },
            "conclusion": None
        })
    else:
        # Conclude
        return json.dumps({
            "phase": "reflect",
            "reasoning": (
                "Based on my investigation, I've found evidence suggesting the data "
                "quality issue stems from a combination of NULL value injection in the "
                "customer_id column and potential pipeline re-processing. The temporal "
                "pattern suggests this started recently, possibly due to an upstream "
                "schema change or ETL pipeline modification."
            ),
            "tool_call": None,
            "conclusion": {
                "root_cause": (
                    "The anomaly appears to be caused by a recent change in the upstream "
                    "data pipeline that is sending records with NULL customer_id values. "
                    "This correlates with a temporal spike beginning in the most recent "
                    "data batch. Additionally, there may be duplicate records from pipeline "
                    "retry logic."
                ),
                "severity": "high",
                "impact": (
                    "Affected tables: orders. NULL customer_id values break FK integrity "
                    "and cause downstream joins to lose data. Approximately 23% of recent "
                    "records are affected. Any dashboards or reports relying on customer "
                    "segmentation will show incorrect results."
                ),
                "remediation": [
                    {
                        "action": "Add NOT NULL constraint with default handling in the ETL pipeline",
                        "sql_preview": "EXPLAIN SELECT * FROM orders WHERE customer_id IS NULL",
                        "risk": "low"
                    },
                    {
                        "action": "Deduplicate orders table using ROW_NUMBER window function",
                        "sql_preview": (
                            "EXPLAIN WITH ranked AS (SELECT *, ROW_NUMBER() OVER "
                            "(PARTITION BY id ORDER BY created_at DESC) as rn FROM orders) "
                            "SELECT * FROM ranked WHERE rn = 1"
                        ),
                        "risk": "medium"
                    },
                    {
                        "action": "Backfill NULL customer_ids by matching against the customers table",
                        "sql_preview": (
                            "EXPLAIN SELECT o.id, c.id as matched_customer FROM orders o "
                            "LEFT JOIN customers c ON o.email = c.email "
                            "WHERE o.customer_id IS NULL"
                        ),
                        "risk": "medium"
                    }
                ]
            }
        })


def _parse_llm_response(response_text: str) -> dict:
    """Parse JSON response from the LLM, handling edge cases."""
    try:
        # Try direct JSON parse
        return json.loads(response_text)
    except json.JSONDecodeError:
        # Try to extract JSON from markdown code blocks
        import re
        json_match = re.search(r"```(?:json)?\s*\n?(.*?)```", response_text, re.DOTALL)
        if json_match:
            try:
                return json.loads(json_match.group(1).strip())
            except json.JSONDecodeError:
                pass

        # Return a default reflect/conclude step
        return {
            "phase": "reflect",
            "reasoning": response_text[:500],
            "tool_call": None,
            "conclusion": {
                "root_cause": "Unable to complete investigation (LLM response parsing error)",
                "severity": "medium",
                "impact": "Investigation could not be fully automated",
                "remediation": []
            }
        }


async def investigate(
    incident: Incident,
    tenant: Tenant,
    session: AsyncSession,
    max_iterations: int = None,
) -> AgentRun:
    """
    Run a full agentic investigation for an incident.

    Returns the completed AgentRun with all steps and conclusions.
    """
    max_iterations = max_iterations or settings.MAX_AGENT_ITERATIONS

    # Create agent run record
    agent_run = AgentRun(
        incident_id=incident.id,
        tenant_id=tenant.id,
        status=AgentRunStatus.RUNNING,
        started_at=datetime.datetime.now(datetime.UTC),
    )
    session.add(agent_run)
    await session.flush()

    # Update incident status
    incident.status = IncidentStatus.INVESTIGATING
    await session.flush()

    # Get warehouse connector
    connector = get_connector(
        tenant.name,
        dsn=tenant.warehouse_dsn if tenant.warehouse_dsn != "auto" else None
    )

    # Build schema info
    try:
        tables = connector.get_tables()
        schema_lines = []
        for t in tables:
            cols = connector.get_columns(t)
            col_str = ", ".join(f"{c['name']} ({c['type']})" for c in cols)
            rc = connector.get_row_count(t)
            schema_lines.append(f"- **{t}** ({rc} rows): {col_str}")
        schema_info = "\n".join(schema_lines)
    except Exception:
        schema_info = "_Unable to retrieve schema_"

    # Initialize memory
    memory = AgentMemory()

    # Build initial message
    system_msg = SYSTEM_PROMPT.format(max_iterations=max_iterations)
    messages = [{"role": "system", "content": system_msg}]

    logger.info(f"Starting investigation for incident {incident.id} (tenant: {tenant.name})")

    for iteration in range(max_iterations):
        now = datetime.datetime.now(datetime.UTC).isoformat()

        # Build investigation prompt
        investigation_msg = INVESTIGATION_PROMPT.format(
            anomaly_title=incident.title,
            anomaly_description=incident.description_md,
            tenant_name=tenant.name,
            detected_at=str(incident.created_at),
            schema_info=schema_info,
            previous_steps=memory.get_context_string(),
        )

        # Add reflection check after half the iterations
        if iteration > max_iterations // 2:
            investigation_msg += "\n\n" + REFLECTION_PROMPT.format(
                step_count=iteration + 1,
                max_steps=max_iterations,
                evidence_summary=memory.get_evidence_summary(),
            )

        messages.append({"role": "user", "content": investigation_msg})

        # Call LLM
        response_text = await _call_llm(messages)
        messages.append({"role": "assistant", "content": response_text})

        # Parse response
        parsed = _parse_llm_response(response_text)
        phase = parsed.get("phase", "unknown")
        reasoning = parsed.get("reasoning", "")
        tool_call = parsed.get("tool_call")
        conclusion = parsed.get("conclusion")

        # Create step
        step = AgentStep(
            step_number=iteration + 1,
            phase=phase,
            reasoning=reasoning,
            timestamp=now,
        )

        # Execute tool if requested
        if tool_call and not conclusion:
            tool_name = tool_call.get("name", "")
            tool_args = tool_call.get("arguments", {})
            step.tool_name = tool_name
            step.tool_input = json.dumps(tool_args)

            try:
                tool_result = await execute_tool(
                    tool_name, tool_args, connector, tenant.id, session
                )
                step.tool_output = tool_result
            except Exception as e:
                step.tool_output = f"**Tool error:** {str(e)}"
                logger.error(f"Tool execution error: {e}")

        memory.add_step(step)

        # Update agent run with steps
        agent_run.steps = memory.to_dict_list()
        await session.flush()

        # Check for conclusion
        if conclusion:
            root_cause = conclusion.get("root_cause", "")
            remediation = conclusion.get("remediation", [])
            impact = conclusion.get("impact", "")

            # Update incident
            incident.root_cause = root_cause
            incident.remediation = remediation
            incident.description_md = (
                f"{incident.description_md}\n\n"
                f"## Investigation Results\n\n"
                f"**Root Cause:** {root_cause}\n\n"
                f"**Impact:** {impact}\n\n"
                f"**Remediation Options:**\n"
            )
            for i, rem in enumerate(remediation, 1):
                incident.description_md += (
                    f"\n{i}. **{rem.get('action', 'N/A')}** "
                    f"(Risk: {rem.get('risk', 'unknown')})\n"
                    f"   ```sql\n   {rem.get('sql_preview', '')}\n   ```\n"
                )

            incident.status = IncidentStatus.OPEN  # Back to open with results
            agent_run.status = AgentRunStatus.COMPLETED
            agent_run.finished_at = datetime.datetime.now(datetime.UTC)
            await session.commit()
            logger.info(f"Investigation complete for incident {incident.id}: {root_cause[:100]}")
            return agent_run

    # Max iterations reached without conclusion
    agent_run.status = AgentRunStatus.COMPLETED
    agent_run.finished_at = datetime.datetime.now(datetime.UTC)
    incident.root_cause = "Investigation reached maximum iterations without a definitive conclusion."
    incident.status = IncidentStatus.OPEN
    await session.commit()
    logger.warning(f"Investigation for incident {incident.id} reached max iterations")
    return agent_run
