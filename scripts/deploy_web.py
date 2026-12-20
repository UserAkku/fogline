#!/usr/bin/env python3
"""Deploy the Fogline front end: web/ -> S3 bucket -> CloudFront invalidation.

Usage: python3 scripts/deploy_web.py [--dry-run]
Needs a boto3 install and an [fogline] profile in ~/.aws/credentials.
"""
import mimetypes
import sys
import time

import boto3

BUCKET = "fogline-web-916521377893-prod"
DISTRIBUTION = "E1A2LQNN2JO7S0"
FILES = [
    ("web/index.html", "text/html; charset=utf-8"),
    ("web/styles.css", "text/css; charset=utf-8"),
    ("web/app.js", "application/javascript; charset=utf-8"),
    # config.js is generated here, not copied: the repo copy is the local
    # placeholder (empty apiBase) and would break the deployed page.
    ("CONFIG", "application/javascript; charset=utf-8"),
]
STRAY = ["app (5).js"]
API_BASE = "https://i8e3edofg8.execute-api.ap-south-1.amazonaws.com/prod"


def main() -> int:
    dry = "--dry-run" in sys.argv
    prefix = ""
    for i, a in enumerate(sys.argv):
        if a == "--prefix":
            prefix = sys.argv[i + 1]
    session = boto3.Session(profile_name="fogline")
    s3 = session.client("s3")
    cf = session.client("cloudfront")

    for path, ctype in FILES:
        if path == "CONFIG":
            path = "web/config.js"
            body = (f'window.FOGLINE_CONFIG = {{ apiBase: "{API_BASE}" }};\n').encode()
        else:
            body = open(path, "rb").read()
        print(f"{'DRY ' if dry else ''}put {path} ({len(body)} bytes) as {ctype}")
        if not dry:
            s3.put_object(
                Bucket=BUCKET,
                Key=prefix + path.split("web/")[-1],
                Body=body,
                ContentType=ctype,
                CacheControl="public, max-age=0, must-revalidate",
            )

    for key in STRAY:
        print(f"{'DRY ' if dry else ''}delete stray s3://{BUCKET}/{key}")
        if not dry:
            s3.delete_object(Bucket=BUCKET, Key=key)

    if dry or prefix:
        print("staged only" if prefix else "dry run")
        return 0

    inv = cf.create_invalidation(
        DistributionId=DISTRIBUTION,
        InvalidationBatch={
            "Paths": {"Quantity": 1, "Items": ["/*"]},
            "CallerReference": f"fogline-{int(time.time())}",
        },
    )["Invalidation"]
    print(f"invalidation {inv['Id']} status={inv['Status']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
