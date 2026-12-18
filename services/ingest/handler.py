"""Hourly METAR ingest.

Triggered by EventBridge once an hour. Pulls the last 60 hours of METAR for VIDP
from the Aviation Weather Center (falling back to the IEM archive), writes each
report to DynamoDB and archives the batch to S3.
"""
from __future__ import annotations

import os

from core.ingest import fetch_live
from core.store import DynamoObservations


def handler(event, context):  # noqa: ARG001
    station = os.environ.get("STATION", "VIDP")
    store = DynamoObservations(
        os.environ["OBS_TABLE"],
        os.environ.get("ARCHIVE_BUCKET"),
        os.environ.get("AWS_REGION"),
    )
    obs, source = fetch_live(station)
    written = store.put_many(obs, station)
    latest = obs[-1] if obs else None
    return {
        "station": station,
        "source": source,
        "ingested": written,
        "latest_ts": latest.ts.isoformat() if latest else None,
        "latest_vis_m": latest.vis_m if latest else None,
    }
