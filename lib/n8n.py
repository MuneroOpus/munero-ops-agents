import os
import httpx

BASE_URL = os.environ["N8N_BASE_URL"]
API_KEY = os.environ["N8N_API_KEY"]


def _headers() -> dict:
    return {"X-N8N-API-KEY": API_KEY, "Accept": "application/json"}


def get_all_workflows() -> list[dict]:
    """Fetch all workflows from n8n, handling pagination."""
    workflows = []
    cursor = None
    with httpx.Client(timeout=30) as client:
        while True:
            params: dict = {"limit": 250}
            if cursor:
                params["cursor"] = cursor
            resp = client.get(f"{BASE_URL}/workflows", headers=_headers(), params=params)
            resp.raise_for_status()
            data = resp.json()
            workflows.extend(data.get("data", []))
            cursor = data.get("nextCursor")
            if not cursor:
                break
    return workflows
