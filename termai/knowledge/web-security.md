# Web application security

Only test applications you are authorized to test.

## Checklist
- Authentication: login, logout, password reset, MFA, session fixation.
- Authorization: horizontal (IDOR) and vertical (role) access control.
- Input handling: SQLi, XSS, SSTI, command injection, SSRF, XXE, deserialization.
- Business logic: race conditions, price/quantity tampering, workflow bypass.
- File handling: upload restrictions, path traversal, content-type trust.
- Transport & headers: TLS, HSTS, CSP, cookies (Secure, HttpOnly, SameSite).
- Information disclosure: stack traces, debug endpoints, `.git/`, backups, source maps.

## Common tools
- Proxy/analysis: Burp Suite, mitmproxy, ZAP.
- Fuzzing: ffuf, wfuzz (rate-limited).
- Parameter discovery: `arjun`, `paramspider`.
- Nuclei templates for known issues: `nuclei -u https://target -severity high,critical`.
- SQLi validation (authorized, non-destructive): manual payloads, `sqlmap --batch --risk=1 --level=1`.

## Vulnerability classes to remember
- IDOR: change object IDs and check the server enforces ownership.
- SSRF: test internal addresses/cloud metadata only if in scope; do not exfiltrate.
- XSS: context matters (HTML, attribute, JS, URL). Use a harmless alert payload.
- SSTI: identify template engine fingerprint before any payload.
- Deserialization: dangerous; validate in an isolated environment.

## Reporting
For each finding: endpoint, request/response evidence, impact, CVSS, and a
concrete fix (input validation, output encoding, authorization checks, etc.).
