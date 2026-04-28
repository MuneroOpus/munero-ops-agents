import os
import httpx

SLACK_TOKEN = os.environ["SLACK_BOT_TOKEN"]
OPS_CHANNEL = os.environ["SLACK_OPS_CHANNEL"]


def post(message: str, channel: str = OPS_CHANNEL) -> dict:
    with httpx.Client(timeout=30) as client:
        resp = client.post(
            "https://slack.com/api/chat.postMessage",
            headers={"Authorization": f"Bearer {SLACK_TOKEN}"},
            json={"channel": channel, "text": message},
        )
        resp.raise_for_status()
        data = resp.json()
        if not data.get("ok"):
            raise RuntimeError(f"Slack error: {data.get('error')}")
        return data
