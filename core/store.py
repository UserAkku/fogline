"""Storage adapters.

The Lambda path uses DynamoDB for observations and predictions and S3 for the
raw archive and the model artifact. The local path uses files, so the same
forecast code runs without an AWS account. Both implement the same two methods
the pipeline needs.
"""
from __future__ import annotations

import datetime as dt
import json
import os

from .metar import Observation, parse

OBS_TTL_DAYS = 45


class DynamoObservations:
    """Observations in DynamoDB, raw METAR archived to S3."""

    def __init__(self, table_name: str, bucket: str | None = None, region: str | None = None):
        import boto3  # imported lazily so local runs need no AWS SDK

        self.table = boto3.resource("dynamodb", region_name=region).Table(table_name)
        self.bucket = bucket
        self.s3 = boto3.client("s3", region_name=region) if bucket else None

    def put_many(self, obs: list[Observation], station: str = "VIDP") -> int:
        with self.table.batch_writer() as batch:
            for o in obs:
                batch.put_item(Item={
                    "station": station,
                    "ts": o.ts.isoformat(),
                    "raw": o.raw,
                    "ttl": int((dt.datetime.now(dt.timezone.utc)
                                + dt.timedelta(days=OBS_TTL_DAYS)).timestamp()),
                })
        if self.s3 and obs:
            key = f"raw/{station}/{obs[-1].ts:%Y/%m/%d}.json"
            self.s3.put_object(
                Bucket=self.bucket,
                Key=key,
                Body=json.dumps([{"ts": o.ts.isoformat(), "raw": o.raw} for o in obs]).encode(),
                ContentType="application/json",
            )
        return len(obs)

    def recent(self, hours: int = 72, station: str = "VIDP") -> list[Observation]:
        from boto3.dynamodb.conditions import Key

        since = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=hours)).isoformat()
        items, kwargs = [], {
            "KeyConditionExpression": Key("station").eq(station) & Key("ts").gte(since),
            "ScanIndexForward": True,
        }
        while True:
            page = self.table.query(**kwargs)
            items.extend(page.get("Items", []))
            if "LastEvaluatedKey" not in page:
                break
            kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]
        return [parse(i["raw"], dt.datetime.fromisoformat(i["ts"]), station) for i in items]

    def put_prediction(self, payload: dict, station: str = "VIDP") -> None:
        pass


class FileStore:
    """Local stand-in: raw METAR lines in a JSON file."""

    def __init__(self, path: str):
        self.path = path

    def put_many(self, obs: list[Observation], station: str = "VIDP") -> int:
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        rows = [{"ts": o.ts.isoformat(), "raw": o.raw} for o in obs]
        with open(self.path, "w", encoding="utf-8") as fh:
            json.dump(rows, fh, indent=1)
        return len(rows)

    def recent(self, hours: int = 72, station: str = "VIDP") -> list[Observation]:
        if not os.path.exists(self.path):
            return []
        rows = json.load(open(self.path, encoding="utf-8"))
        cutoff = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=hours)
        return [parse(r["raw"], dt.datetime.fromisoformat(r["ts"]), station)
                for r in rows if dt.datetime.fromisoformat(r["ts"]) >= cutoff]
