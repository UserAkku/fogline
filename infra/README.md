# Infrastructure variants

`template.yaml` on this branch is the **HTTPS variant**: CloudFront in front of a
private web bucket, through an origin access control, with the bucket policy
scoped to the distribution. It is what the stack should run once the AWS account
verification clears and CloudFront will create new distributions.

Two things to know before deploying it:

- `deploy.sh` writes `web/config.js` with the API URL and syncs `web/` to the
  `WebBucketName` output, then invalidates `DistributionId`. Both outputs exist
  in this template.
- The stack currently deployed in ap-south-1 is the S3 static-website variant:
  the site is served over http from the web bucket, because CloudFront refused
  new distributions while the account was in verification. Everything else -
  EventBridge, Lambda, DynamoDB, S3, API Gateway - is identical between the two.

Switching means re-running `./infra/deploy.sh` from this branch; the outputs
change from an S3 website endpoint to a CloudFront domain, so `web/config.js`
and any URL in the write-up have to be updated in the same pass.
