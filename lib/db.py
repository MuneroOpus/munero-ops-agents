import os
import httpx

SUPABASE_URL = os.environ["SUPABASE_URL"]
SUPABASE_KEY = os.environ["SUPABASE_SERVICE_ROLE_KEY"]


def _headers() -> dict:
    return {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
        "Content-Type": "application/json",
        "Prefer": "return=representation",
    }


def select(table: str, query: str = "") -> list[dict]:
    url = f"{SUPABASE_URL}/rest/v1/{table}"
    if query:
        url += f"?{query}"
    with httpx.Client(timeout=30) as client:
        resp = client.get(url, headers=_headers())
        resp.raise_for_status()
        return resp.json()


def insert(table: str, rows: list[dict] | dict) -> list[dict]:
    if isinstance(rows, dict):
        rows = [rows]
    url = f"{SUPABASE_URL}/rest/v1/{table}"
    with httpx.Client(timeout=30) as client:
        resp = client.post(url, headers=_headers(), json=rows)
        if not resp.is_success:
            raise RuntimeError(f"Supabase {resp.status_code} on {table}: {resp.text}")
        return resp.json()
