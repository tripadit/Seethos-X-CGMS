# OWASP ZAP Automated Baseline Security Scanning Guide

This document describes how to execute automated **OWASP Zed Attack Proxy (ZAP)** baseline vulnerability scans against the Budhanilkantha Municipality CGMS staging and pre-production environments.

---

## 1. Automated Scan via Docker (Recommended)

The official OWASP ZAP Docker container provides a zero-dependency scanning harness that crawls the application, verifies security headers, checks for IDOR vulnerabilities, inspects cookie safety, and detects common web application weaknesses.

### 1.1 Running the Baseline Scan

Run against your local or staging deployment:

```bash
docker run --rm -v $(pwd)/zap_reports:/zap/wrk/:rw \
    -t ghcr.io/zaproxy/zaproxy:stable zap-baseline.py \
    -t https://YOUR_DOMAIN_HERE/ \
    -r zap_report.html \
    -J zap_report.json \
    -w zap_report.md \
    -m 5
```

#### Command Flag Breakdown
- `-t <target>`: Target URL to inspect (staging or local URL).
- `-r <filename.html>`: Generates an interactive visual HTML vulnerability report.
- `-J <filename.json>`: Machine-readable JSON summary for CI/CD gates.
- `-w <filename.md>`: Markdown report for pull request and issue tracking.
- `-m <minutes>`: Spider crawling maximum duration in minutes (default 5m).

### 1.2 Full API Scan (OpenAPI Specification)

To test all REST API endpoints defined in the OpenAPI schema:

```bash
docker run --rm -v $(pwd)/zap_reports:/zap/wrk/:rw \
    -t ghcr.io/zaproxy/zaproxy:stable zap-api-scan.py \
    -t https://YOUR_DOMAIN_HERE/api/schema/ \
    -f openapi \
    -r zap_api_report.html \
    -J zap_api_report.json
```

---

## 2. CI/CD Integration (GitHub Actions)

Add the baseline scan into `.github/workflows/security_scan.yml`:

```yaml
name: "OWASP ZAP Dynamic Security Scan"

on:
  schedule:
    - cron: '0 3 * * 1'  # Every Monday at 03:00 UTC
  workflow_dispatch:

jobs:
  zap_scan:
    runs-on: ubuntu-latest
    name: "Scan Production / Staging Target"
    steps:
      - name: Checkout Code
        uses: actions/checkout@v4

      - name: Run OWASP ZAP Baseline Scan
        uses: zaproxy/action-baseline@v0.12.0
        with:
          target: 'https://YOUR_DOMAIN_HERE/'
          rules_file_name: '.zap/rules.tsv'
          cmd_options: '-a'
```

---

## 3. ZAP Rules Configuration (`.zap/rules.tsv`)

To tune alerts and suppress benign environmental notices without ignoring genuine security issues, configure a rules TSV file:

| Rule ID | Action | Description |
|---|---|---|
| `10020` | `IGNORE` | Anti-CSRF Tokens Check (API endpoints use Bearer JWT) |
| `10038` | `WARN`   | Content Security Policy (CSP) Header Not Set |
| `10021` | `FAIL`   | X-Content-Type-Options Header Missing |
| `10016` | `FAIL`   | Web Browser XSS Protection Not Enabled |
| `10054` | `FAIL`   | Cookie without SameSite Attribute |
| `10055` | `FAIL`   | CSP: script-src unsafe-eval |
| `40012` | `FAIL`   | Cross Site Scripting (Reflected) |
| `40014` | `FAIL`   | Cross Site Scripting (Persistent) |
| `40018` | `FAIL`   | SQL Injection |
| `90022` | `FAIL`   | Application Error Disclosure (HTTP 500 stack traces) |

---

## 4. Remediation Checklist for CGMS Production

Before promoting a release to live production:
1. Verify `X-Content-Type-Options: nosniff` is returned on all endpoints.
2. Confirm `Content-Security-Policy` and `Permissions-Policy` headers are active.
3. Validate that unhandled exceptions return sanitized JSON (`error: "An internal server error occurred."`) without Python tracebacks.
4. Verify that the public tracking endpoint strictly strips citizen names, phone numbers, and coordinates.
