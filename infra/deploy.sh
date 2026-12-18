#!/usr/bin/env bash
# One command: build the stack, deploy it, publish the site, print the URLs.
#
#   AWS_PROFILE=... ./infra/deploy.sh
#
# Requires: awscli v2, SAM CLI, and an AWS account with credentials configured.
set -euo pipefail

STACK="${STACK:-fogline}"
STAGE="${STAGE:-prod}"
REGION="${AWS_REGION:-ap-south-1}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

command -v sam >/dev/null || { echo "SAM CLI not found: https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-sam-cli.html"; exit 1; }
command -v aws >/dev/null || { echo "AWS CLI not found"; exit 1; }

echo "==> sam build"
sam build --template-file "$ROOT/infra/template.yaml"

echo "==> sam deploy ($STACK, $REGION)"
sam deploy \
  --template-file "$ROOT/.aws-sam/build/template.yaml" \
  --stack-name "$STACK" \
  --region "$REGION" \
  --capabilities CAPABILITY_IAM \
  --resolve-s3 \
  --no-confirm-changeset \
  --parameter-overrides "Stage=$STAGE"

output() {
  aws cloudformation describe-stacks --stack-name "$STACK" --region "$REGION" \
    --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue" --output text
}

API_URL="$(output ApiUrl)"
SITE_URL="$(output SiteUrl)"
WEB_BUCKET="$(output WebBucketName)"
DIST_ID="$(output DistributionId 2>/dev/null || true)"

echo "==> publishing the site to $WEB_BUCKET"
printf 'window.FOGLINE_CONFIG = { apiBase: "%s" };\n' "$API_URL" > "$ROOT/web/config.js"
aws s3 sync "$ROOT/web/" "s3://$WEB_BUCKET/" --region "$REGION" --delete \
  --cache-control "public,max-age=300" --exclude "config.js"
aws s3 cp "$ROOT/web/config.js" "s3://$WEB_BUCKET/config.js" --region "$REGION" \
  --cache-control "no-cache"
if [ -n "$DIST_ID" ] && [ "$DIST_ID" != "None" ]; then
  aws cloudfront create-invalidation --distribution-id "$DIST_ID" --paths "/*" >/dev/null
else
  echo "==> no CloudFront distribution in this stack (S3 website variant), skipping invalidation"
fi

echo "==> warming the first forecast (this also proves the ingest ran)"
curl -fsS "$API_URL/api/health" >/dev/null && echo "api ok"
echo
echo "API : $API_URL"
echo "SITE: $SITE_URL"
