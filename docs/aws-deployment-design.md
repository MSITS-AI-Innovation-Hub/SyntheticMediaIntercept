# DeepTrace AWS deployment: demo (built) and DPS-grade design (not built)

> **Retired.** The AWS account that hosted the demo has been closed. This document is kept as reference for how the
> sandbox was assembled and for what a DPS-grade deployment would need. Account identifiers and names in it are placeholders.

Status label: the **demo** is built and measured on 2026-11-24. The **DPS-grade design** is a design only (target). Neither is a validated forensic system.

## 1. What is deployed now (demonstration only)

Purpose: let reviewers at the Showcase upload test media and get a report. **No DPS data or real case media may be uploaded.** DPS approval is required before any DPS media touches AWS.

```
viewer --HTTPS--> CloudFront (default certificate)
                     |  adds secret header X-Origin-Verify
                     v  HTTP :8000, only from CloudFront's origin-facing IP list
                  EC2 c6i.xlarge (Ubuntu 22.04, IMDSv2 only, encrypted EBS, no SSH, no key pair)
                     FastAPI app: login, upload limit 100 MB, reports deleted after 24 h,
                     working copy deleted right after analysis; a copy for playing
                     in the browser is kept with the report and deleted with it
```

| Control | Demo state |
|---|---|
| Network | Security group allows port 8000 only from the CloudFront origin-facing managed prefix list. No other inbound ports. |
| Origin check | App rejects any request without the secret `X-Origin-Verify` header. |
| Transport | HTTPS from viewer to CloudFront. CloudFront to EC2 is plain HTTP inside AWS (no certificate on the instance). **Gap vs production.** |
| Authentication | One shared demo login (password hashed with PBKDF2, 310k iterations), rate-limited, signed HttpOnly/Secure/SameSite=Strict cookie, 1-hour sessions. No MFA. **Gap vs production.** |
| Secrets | SSM Parameter Store SecureString. Not in user-data or the repo. |
| Storage | Encrypted EBS. Demo mode keeps no uploaded media after analysis. S3 bucket (code, models) has default encryption. |
| Audit | App audit log (logins, uploads, deletions) plus per-report audit trail with SHA-256. Account-level CloudTrail is the Control Tower organization trail. |
| Management | SSM Session Manager only. |
| Retention | Reports auto-deleted after 24 h. |

Known limits of the demo: single instance, no WAF, no malware scanning, shared login, instance has a public IP (reachable only from CloudFront ranges), CloudFront default TLS policy, no per-user case separation.

## 2. DPS-grade design (not built, for the Phase 2 conversation)

| Layer | Design |
|---|---|
| Network | Private VPC, private subnets for compute, no public IPs, no internet gateway route from compute. VPC endpoints for S3, SSM, KMS, CloudWatch, ECR. Model weights baked into the image so no outbound internet is needed. |
| Edge | Internal ALB with ACM certificate on a DPS domain, reached over site-to-site VPN or Direct Connect. If external access is ever needed: CloudFront VPC origin + AWS WAF (rate limits, managed rules). |
| Identity | DPS identity provider via IAM Identity Center or Cognito federation, MFA required, role-based access (examiner, reviewer, admin), per-user attribution in every audit entry. |
| Data | S3 buckets with KMS customer-managed keys, versioning, Object Lock (compliance mode) for evidence and audit logs, block public access, bucket policies denying non-TLS. Per-case prefixes. |
| Audit | CloudTrail with S3 data events, CloudWatch Logs, GuardDuty, AWS Config rules, log shipping to a separate security account. |
| Compute | Containerised service on ECS/EKS or EC2 in an auto-scaling group; GPU only if volumes need it. Patched, immutable images. |
| Hygiene | Antivirus/content scanning on upload, file-type verification, size limits, resource quotas, retention policy set by DPS counsel. |
| Governance | DPS approval of data handling before any DPS media is processed; written SOP; validation study on DPS-representative media; independent peer review (SWGDE 18-V-001 section 4.4.3.1). |

## 3. Teardown

`python deploy/deploy_demo.py down` terminates the instance, disables the distribution (delete it once Deployed) and removes the secrets. The instance should be stopped or torn down when the demo window ends.
