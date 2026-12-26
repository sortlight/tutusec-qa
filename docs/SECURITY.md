# Security design

| Threat | Control |
| --- | --- |
| Malicious archive | File list size, entry count, size, single-file and compression-ratio limits. Traversal, absolute paths, links, duplicate and encrypted entries are refused. Real bytes are counted during extraction. |
| Malicious YAML or JSON file | Deeply nested alias expansion is refused before the file is read into objects |
| Uploaded code running | Source is only read. Built pages open in a container with no internet, no database access, a read-only file system, no added privileges and the browser sandbox on. |
| Project disabling the scanners | `.semgrepignore` and `osv-scanner.toml` in uploads are ignored |
| Scanning someone else's site | Proof of control by file or meta tag, 30-day expiry, confirmation of permission, and a second switch for active tests |
| Server-side request forgery | Private and reserved addresses are refused unless the operator lists them. Link-local addresses, including cloud metadata, are always refused. Names are resolved and pinned by the proxy, so DNS changes cannot move a scan. |
| Scan leaving its target | The sandbox network has no route out except the scope proxy, which needs a signed, expiring credential for one host and port |
| Unauthorised API use | A random access token gives a 12-hour signed session. Failed sign-ins are limited. Only health and sign-in are open. Interactive API documentation is off unless `TUTUSEC_API_DOCS=true`. |
| Secrets in results | Values that look like credentials are masked before storage, reports or AI use |
| Prompt injection from scanned code | Evidence is sent as escaped data. Output is checked against the scanner's evidence. AI has no tools and cannot change findings. |
| Leaked test accounts | Sign-in details for an assessment are encrypted in the database and deleted when it ends |
| Changed or malicious dependency | Python packages are locked by hash, npm packages by lockfile, ZAP by version, MobSF by digest and Semgrep rules by commit |

Ports are bound to `127.0.0.1`. Every sensitive action is written to the activity log.

## Remaining risks

- The worker parses untrusted files with Semgrep and OSV-Scanner. It runs without root and with resource limits, but it has network and database access.
- Anyone with the access token has full control. Keep it private and use HTTPS outside your own computer.
- Masking works by pattern, so an unusual secret may remain in evidence. Review reports before sharing them.
- Encryption of test accounts uses a key derived from `TUTUSEC_SIGNING_KEY`, so someone with both `.env` and the database can read them. Use throwaway accounts.
- The limit on failed sign-ins counts everyone behind the web container together. Someone who can reach the site can block new sign-ins for five minutes at a time. Limit access with a firewall or your reverse proxy.
- A single session cannot be revoked. It lasts up to 12 hours. Changing the signing key ends all of them.
- The page may connect to any HTTPS address, because the backend address is your choice.
- Base images for Python, Node.js, nginx and PostgreSQL follow their version tag, so rebuild regularly for security updates.
- Running without Docker removes the container isolation. Use it only for code you trust.

To revoke all sessions, change `TUTUSEC_SIGNING_KEY` and run `docker compose up -d`.
