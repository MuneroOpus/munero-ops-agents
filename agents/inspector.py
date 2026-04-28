"""Inspector — runs hourly, snapshots n8n + registry, writes findings to Supabase."""

import sys
from dotenv import load_dotenv

load_dotenv()

from lib import db, n8n  # noqa: E402

CRITICAL_IDS = {
    "VLtUJEjZieZ8tm0k",  # Squad V
    "ngXXEluax6qps24F",  # S15
    "BtleC2RQJSLuGuXi",  # J
    "dAy26Te2vjO06QFu",  # K v0.2
    "QdJfRVoF38nDp5MQ",  # K v1
    "B2SN9SZKinje3Ul3",  # K v2
}

DEBUG_WHITELIST = {
    "p4HZU9xkWO1v7FVq",
    "3hXrtMyWGF9Qwohz",
    "li1PQIYjdN6tx0zv",
    "OdnsQAKAZAbAEcqL",
    "Ceo2Ob7YEffw8GoK",
    "aZ1DfcuxLRLX2kAx",
}


def run() -> str:
    # 1. Fetch n8n workflows
    n8n_workflows = n8n.get_all_workflows()
    n8n_ids = {w["id"] for w in n8n_workflows}
    n8n_by_id = {w["id"]: w for w in n8n_workflows}
    active_count = sum(1 for w in n8n_workflows if w.get("active"))

    # 2. Fetch registry — all three ID columns + status
    registry_rows = db.select(
        "munero_workflow_registry",
        "select=workflow_id,tester_workflow_id,backup_workflow_id,status,workflow_name",
    )
    registry_ids: set[str] = set()
    for row in registry_rows:
        for col in ("workflow_id", "tester_workflow_id", "backup_workflow_id"):
            if row.get(col):
                registry_ids.add(row[col])

    # 3. Write snapshot
    snapshot = db.insert(
        "munero_ops_snapshots",
        {
            "n8n_workflow_count": len(n8n_ids),
            "registry_count": len(registry_rows),
            "active_count": active_count,
            "workflow_ids": list(n8n_ids),
            "registry_ids": list(registry_ids),
        },
    )[0]
    snapshot_id = snapshot["id"]

    # 4. Build findings
    findings = []

    # Integrity check: critical IDs must exist in n8n
    for cid in CRITICAL_IDS:
        if cid not in n8n_ids:
            findings.append({
                "snapshot_id": snapshot_id,
                "severity": "critical",
                "finding_type": "integrity_violation",
                "workflow_id": cid,
                "description": f"Critical workflow {cid} is MISSING from n8n",
            })

    # Orphans: in n8n but not in registry or whitelist
    known_ids = registry_ids | DEBUG_WHITELIST
    for oid in n8n_ids - known_ids:
        wf = n8n_by_id[oid]
        findings.append({
            "snapshot_id": snapshot_id,
            "severity": "high" if wf.get("active") else "medium",
            "finding_type": "orphan",
            "workflow_id": oid,
            "workflow_name": wf.get("name"),
            "description": (
                f"Workflow '{wf.get('name')}' ({oid}) in n8n but not in registry "
                f"(active={wf.get('active')})"
            ),
        })

    # Ghost entries: in registry but missing from n8n
    for gid in registry_ids - n8n_ids:
        findings.append({
            "snapshot_id": snapshot_id,
            "severity": "medium",
            "finding_type": "ghost_registry_entry",
            "workflow_id": gid,
            "description": f"Registry references {gid} which no longer exists in n8n",
        })

    # Count drift summary (always emitted)
    drift = len(n8n_ids) - len(registry_rows)
    findings.append({
        "snapshot_id": snapshot_id,
        "severity": "high" if abs(drift) > 10 else ("medium" if drift != 0 else "info"),
        "finding_type": "count_drift",
        "description": f"n8n={len(n8n_ids)} workflows, registry={len(registry_rows)} rows, delta={drift:+d}",
    })

    # 5. Persist findings
    if findings:
        db.insert("munero_ops_findings", findings)

    orphan_count = sum(1 for f in findings if f["finding_type"] == "orphan")
    critical_count = sum(1 for f in findings if f["severity"] == "critical")
    print(
        f"[Inspector] snapshot={snapshot_id} "
        f"n8n={len(n8n_ids)} registry={len(registry_rows)} "
        f"orphans={orphan_count} critical={critical_count} total_findings={len(findings)}"
    )
    return snapshot_id


if __name__ == "__main__":
    run()
