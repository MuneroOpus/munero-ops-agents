"""Reviewer — runs hourly at :05, classifies findings, escalates to Slack if needed."""

import json
from dotenv import load_dotenv

load_dotenv()

import anthropic  # noqa: E402
from lib import db, slack  # noqa: E402

client = anthropic.Anthropic()

SYSTEM_PROMPT = """\
You are the Reviewer agent for Munero's ops monitoring team.
Assess Inspector findings and produce a concise severity report.
Respond with valid JSON only, no prose:
{
  "overall_severity": "critical|high|medium|low|clean",
  "summary": "1-2 sentence plain English summary",
  "action_required": true|false,
  "slack_message": "Slack message (markdown ok, max 500 chars)",
  "escalate": true|false
}
Rules:
- escalate=true only when overall_severity is critical or high
- action_required=true if any integrity_violation or active orphan exists
- slack_message must include: severity badge, n8n count, orphan count, top issues\
"""


def run() -> None:
    # Get most recent snapshot
    snapshots = db.select(
        "munero_ops_snapshots",
        "select=id,created_at,n8n_workflow_count,registry_count,delta&order=created_at.desc&limit=1",
    )
    if not snapshots:
        print("[Reviewer] No snapshots found")
        return

    snapshot = snapshots[0]
    snapshot_id = snapshot["id"]

    # Skip if already reviewed
    existing = db.select(
        "munero_ops_reports",
        f"select=id&report_type=eq.reviewer&snapshot_id=eq.{snapshot_id}&limit=1",
    )
    if existing:
        print(f"[Reviewer] snapshot {snapshot_id} already reviewed, skipping")
        return

    findings = db.select(
        "munero_ops_findings",
        f"select=severity,finding_type,workflow_id,workflow_name,description"
        f"&snapshot_id=eq.{snapshot_id}",
    )

    response = client.messages.create(
        model="claude-opus-4-7",
        max_tokens=1024,
        system=SYSTEM_PROMPT,
        messages=[{
            "role": "user",
            "content": (
                f"Snapshot:\n{json.dumps(snapshot, indent=2)}\n\n"
                f"Findings ({len(findings)}):\n{json.dumps(findings, indent=2)}"
            ),
        }],
    )

    result = json.loads(response.content[0].text)

    slack_ts = None
    if result.get("escalate") or result.get("action_required"):
        resp = slack.post(result["slack_message"])
        slack_ts = resp.get("ts")

    db.insert("munero_ops_reports", {
        "report_type": "reviewer",
        "snapshot_id": snapshot_id,
        "content": result["slack_message"],
        "slack_message_ts": slack_ts,
        "summary": result,
    })

    print(
        f"[Reviewer] snapshot={snapshot_id} "
        f"severity={result['overall_severity']} "
        f"escalated={result.get('escalate')} "
        f"action_required={result.get('action_required')}"
    )


if __name__ == "__main__":
    run()
