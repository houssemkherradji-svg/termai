# Network security

Authorized testing only. Prefer read-only checks first.

## Discovery and mapping
- Host discovery: `nmap -sn 10.0.0.0/24`
- Service/version: `nmap -sV -p- <target>`
- OS fingerprint: `nmap -O <target>` (may be noisy)
- Packet capture: `tcpdump -i eth0 -nn host <target>` / `tshark`

## Common services to review
- SSH: version, auth methods, weak keys/config.
- HTTP(S): redirects, TLS config (`testssl.sh`, `sslscan`).
- SMB: `enum4linux-ng`, `smbclient -L`, null sessions (in scope only).
- DNS: zone transfer attempt `dig AXFR @ns example.com` (authorized domains).
- Databases: never brute force; check exposed management ports and auth config.

## TLS / crypto
- `testssl.sh https://target`
- `nmap --script ssl-enum-ciphers -p 443 <target>`
- Flag: TLS 1.0/1.1, weak ciphers, expired/misissued certs, no HSTS.

## Pivoting and segmentation
- Understand allowed paths before any pivoting. Document each hop.
- Check egress filtering; do not attempt to bypass monitoring outside scope.

## Defensive lens
- Segment networks, least privilege, disable unused services.
- Centralise logs; alert on scanning and auth anomalies.
- Patch management and asset inventory are the highest-value controls.
