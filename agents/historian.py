"""Historian — runs daily at 09:00 UTC, posts 24h summary to #munero-ops."""

import json
from datetime import datetime, timezone, timedelta
from dotenv import load_dotenv

load_dotenv()

import anthropic  # noqa: E402
from lib import db, slack  # noqa: E402

client = anthropic.Anthropic()

SYSTEM_PROMPT = """\
You are the Historian agent for Munero's ops monitoring team.
Produce a concise daily Slack summary covering the last 24h of ops data.
Respond with valid JSON only, no prose:
{
  "slack_message": "Slack message (markdown, max 800 chars)",
  "trend": "stable|improving|degrading",
  "total_findings": <int>,
  "critical_count": <int>,
  "orphan_count": <int>,
  "drift_avg": <float>
}
Style: one-line headline then bullet points. Factual, no fluff.\
"""


def run() -> None:
    since = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()

    snapshots = db.select(
        "munero_ops_snapshots",
        f"select=id,created_at,n8n_workflow_count,registry_count,delta"
        f"&created_at=gte.{since}&order=created_at.asc",
    )
    findings = db.select(
        "munero_ops_findings",
        f"select=severity,finding_type,workflow_id,workflow_name,description,resolved"
        f"&created_at=gte.{since}",
    )

    if not snapshots:
        print("[Historian] No snapshots in last 24h, skipping")
        return

    payload = {
        "period": "last 24h",
        "snapshot_count": len(snapshots),
        "snapshots": snapshots,
        "finding_count": len(findings),
        "findings": findings,
    }

    response = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=1024,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": json.dumps(payload, indent=2)}],
    )

    result = json.loads(response.content[0].text)

    resp = slack.post(result["slack_message"])

    db.insert("munero_ops_reports", {
        "report_type": "historian",
        "content": result["slack_message"],
        "slack_message_ts": resp.get("ts"),
        "summary": result,
    })

    print(
        f"[Historian] posted daily summary "
        f"trend={result.get('trend')} "
        f"findings={result.get('total_findings')} "
        f"critical={result.get('critical_count')}"
    )


if __name__ == "__main__":
    run()
