"""Slack Socket Mode extension: a DM you send to your Slack app becomes an
activity log check-in, exactly as if typed into the Dashboard's check-in box
(same skill extraction, same `checkin` source type).

Active only when both SKILLGROWTH_SLACK_APP_TOKEN (xapp-..., an app-level
token with `connections:write`) and SKILLGROWTH_SLACK_USER_ID (your own
Slack member id) are set. Messages from anyone else are ignored — this is a
single-user app, and a workspace may let other people DM the same app.

Uses slack_sdk's builtin threaded SocketModeClient: listeners run on its own
thread pool, so a slow LLM call never blocks the FastAPI event loop.
"""

import logging
import os
import uuid
from datetime import datetime, timezone

from sqlmodel import Session

from app.models import Settings
from app.services import record_evidence_and_extract

logger = logging.getLogger(__name__)


def record_message(payload: dict, user_id: str, engine):
    """Turn one Events API payload into a check-in. Returns the entry, or
    None if the event isn't a plain DM from `user_id`."""
    event = payload.get("event") or {}
    if event.get("type") != "message" or event.get("channel_type") != "im":
        return None
    # subtype covers edits/deletes/joins; bot_id covers the app's own posts.
    if event.get("subtype") or event.get("bot_id") or event.get("user") != user_id:
        return None
    text = (event.get("text") or "").strip()
    if not text:
        return None

    # Slack retries an event it thinks wasn't delivered; a stable id derived
    # from it makes record_evidence_and_extract return the existing entry
    # instead of filing a duplicate (the same path the offline queue uses).
    ts = event.get("ts", "")
    entry_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"slack:{payload.get('team_id')}:{event.get('channel')}:{ts}"))
    created_at = datetime.fromtimestamp(float(ts), tz=timezone.utc) if ts else None
    with Session(engine) as session:
        settings = session.get(Settings, 1)
        entry, _ = record_evidence_and_extract(
            session, "checkin", text, settings, entry_id=entry_id, created_at=created_at
        )
        return entry


def setup(app) -> None:
    app_token = os.environ.get("SKILLGROWTH_SLACK_APP_TOKEN")
    user_id = os.environ.get("SKILLGROWTH_SLACK_USER_ID")
    if not (app_token and user_id):
        return

    from slack_sdk.socket_mode import SocketModeClient  # noqa: PLC0415 (only needed when enabled)
    from slack_sdk.socket_mode.response import SocketModeResponse  # noqa: PLC0415

    from app.db import engine  # noqa: PLC0415

    client = SocketModeClient(app_token=app_token)

    def on_request(client, req):
        if req.type != "events_api":
            return
        # Ack before the LLM call: skill extraction can take ~30s, and Slack
        # retries anything not acked within 3s.
        client.send_socket_mode_response(SocketModeResponse(envelope_id=req.envelope_id))
        try:
            record_message(req.payload, user_id, engine)
        except Exception:
            # The entry itself is committed before extraction runs, so an
            # LLM failure only loses the skill links, same as the web UI.
            logger.exception("Slack extension: failed to record message")

    client.socket_mode_request_listeners.append(on_request)

    def start():
        # A bad token or no network must not stop the app from starting.
        try:
            client.connect()
            logger.info("Slack extension: connected via Socket Mode")
        except Exception:
            logger.exception("Slack extension: could not connect; Slack messages won't be recorded")

    # Same (deprecated but still supported) hook app/main.py uses; this
    # FastAPI version has no app.add_event_handler.
    app.on_event("startup")(start)
    app.on_event("shutdown")(client.close)
