"""
Natural language incident report generator.

Takes investigation results and generates a structured, human-readable
Markdown incident report.
"""

import datetime
from datasentinel.models import Incident


def generate_report(incident: Incident, tenant_name: str) -> str:
    """
    Generate a full Markdown incident report from an investigated incident.
    """
    severity_emoji = {
        "critical": "🔴",
        "high": "🟠",
        "medium": "🟡",
        "low": "🟢",
        "info": "🔵",
    }

    sev_val = incident.severity.value if hasattr(incident.severity, "value") else str(incident.severity)
    emoji = severity_emoji.get(sev_val, "⚪")
    now = datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%d %H:%M UTC")

    report_lines = [
        f"# {emoji} Incident Report: {incident.title}",
        "",
        f"**Incident ID:** INC-{incident.id:04d}",
        f"**Tenant:** {tenant_name}",
        f"**Severity:** {emoji} {sev_val.upper()}",
        f"**Status:** {incident.status.value if hasattr(incident.status, 'value') else incident.status}",
        f"**Detected:** {incident.created_at}",
        f"**Report Generated:** {now}",
        "",
        "---",
        "",
        "## What Changed",
        "",
        incident.description_md or "_No description available_",
        "",
    ]

    # Root cause
    if incident.root_cause:
        report_lines.extend([
            "---",
            "",
            "## Root Cause Analysis",
            "",
            incident.root_cause,
            "",
        ])

    # Remediation options
    remediation = incident.remediation
    if remediation:
        report_lines.extend([
            "---",
            "",
            "## Recommended Remediation",
            "",
            "> ⚠️ **Safety Note:** All SQL below runs in EXPLAIN/dry-run mode only. "
            "No data will be modified automatically.",
            "",
        ])

        for i, rem in enumerate(remediation, 1):
            action = rem.get("action", "N/A")
            sql = rem.get("sql_preview", "")
            risk = rem.get("risk", "unknown")

            risk_badge = {"low": "🟢 Low", "medium": "🟡 Medium", "high": "🔴 High"}.get(risk, risk)

            report_lines.extend([
                f"### Option {i}: {action}",
                f"**Risk Level:** {risk_badge}",
                "",
            ])
            if sql:
                report_lines.extend([
                    "```sql",
                    sql,
                    "```",
                    "",
                ])

    # Agent investigation steps (if available)
    if incident.agent_runs:
        latest_run = incident.agent_runs[-1]
        steps = latest_run.steps
        if steps:
            report_lines.extend([
                "---",
                "",
                "## Investigation Timeline",
                "",
            ])
            for step in steps:
                phase = step.get("phase", "unknown").upper()
                reasoning = step.get("reasoning", "")[:200]
                tool = step.get("tool_name", "")
                report_lines.append(
                    f"- **Step {step.get('step_number', '?')} ({phase})**: {reasoning}"
                    + (f" [Tool: `{tool}`]" if tool else "")
                )
            report_lines.append("")

    return "\n".join(report_lines)
