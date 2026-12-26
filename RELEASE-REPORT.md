# TutuSec QA release report

26 December 2026

## Version 1.1.1

Website changes only. The scanners, API and database are the same as in 1.1.0, which the rest of this report covers.

- Start testing and Documentation now show how to download, install and update the project on Windows, Mac and Linux
- The demo recording fits the window, and has a full screen button
- The footer links to the source code

| Check | Result |
| --- | --- |
| Frontend | 29 passed |
| End to end, against the Docker stack | 13 passed |
| Backend | 100 passed |
| Accessibility rules on the changed pages, desktop and phone | 0 violations |
| Recording fully visible at 1366, 1536, 1920, 844 and 390 px wide | Passed |

Not tested: full screen on a real iPhone or Android phone, and the Windows commands on a Windows computer.

# Version 1.1.0

## Summary

**The source is ready to publish on GitHub under the Apache License 2.0.** No real credential was found in the source, build or documentation, and all automated tests pass from a clean copy of the release archive.

The audit found no Critical or High issues. It found two Medium and seven Low issues that could be fixed, and all nine are fixed. Five Low issues remain, described below.

Not tested: the AI analyst with a live key, Windows and macOS, a real Netlify deployment, the CI workflow on GitHub, and the online osv.dev service. This review does not show that the application is completely secure.

## Changes made

### Interface

- Workspace redesigned to match the Kyntra reference in red, charcoal and black: collapsible sidebar with groups, top bar, severity cards, tables with tabs and row menus
- New working controls: search across findings, notifications, light and dark theme, account menu, assessment history
- Change figures on the cards are findings found minus findings fixed in the last seven days, from stored results
- The invented Harbour Shop data and its banner are removed. The demo is a silent 38-second recording of a real assessment of the bundled sample. Waiting time is shortened, and the cursor and captions are added.
- Footer credits Kolawole Ogundana and links to LinkedIn, GitHub and X

### Defects fixed

| Defect | Effect |
| --- | --- |
| Offline dependency database folder was not writable on a new installation | With `TUTUSEC_OSV_OFFLINE=true`, dependency checks failed for every new user. Present in 1.0.0. |
| MobSF health check used a page that is turned off | A working container was shown as unhealthy |

## Security review

### Fixed

| Severity | Issue | Fix |
| --- | --- | --- |
| Medium | A ZIP with millions of empty entries used over 500 MB of memory before it was refused, enough to stop the API | The size of the file list is checked first. The same file is now refused using 36 MB. |
| Medium | A 495-byte API file with nested YAML aliases exhausted the worker's memory | Alias expansion is limited before objects are built |
| Low | Interactive API documentation could be read without signing in | Off by default |
| Low | Sign-in details for a test were stored unencrypted during an assessment | Encrypted, and still deleted at the end |
| Low | Tool errors could show internal folder paths | Paths are removed |
| Low | Python packages used by other packages were not locked | All locked with hashes |
| Low | ZAP and MobSF used the changeable `latest` tag | ZAP pinned by version, MobSF by digest |
| Low | Semgrep rules came from a branch that can change | Pinned to one commit |
| Low | A usual `.gitignore` would have missed several local files, or dropped a file the sample needs | Rewritten and tested with a trial commit |

### Unresolved

| Severity | Issue | Position |
| --- | --- | --- |
| Low | Semgrep 1.190.0, the newest version, requires `mcp` 1.29.0 (five advisories) and `wcmatch` 8.5.2 (two advisories) | TutuSec QA never starts Semgrep's MCP feature. Slow pattern matching is cut off by the time limit. Update when Semgrep allows it. |
| Low | The limit on failed sign-ins counts everyone behind the web container together | Someone who can reach the site can block new sign-ins for five minutes at a time. Limit access at the firewall or reverse proxy. |
| Low | One session cannot be revoked on its own. It lasts up to 12 hours. | Changing `TUTUSEC_SIGNING_KEY` ends all sessions |
| Low | The worker reads untrusted files and has network and database access | It runs without root, with a read-only system and resource limits |
| Low | Without Docker there is no container isolation | Documented as suitable only for trusted code |
| Informational | Pillow 13.0.0, the newest version, has CVE-2026-137940 and no fix | It concerns crafted TIFF files in a function that is not used here |
| Informational | The page may connect to any HTTPS address | Needed because the backend address is the owner's choice |
| Informational | Python, Node.js, nginx and PostgreSQL images follow version tags | Rebuild regularly for security updates |

### Checked, no issue found

Sign-in on every endpoint except health and sign-in, allowed websites (CORS), database queries, command execution, path traversal, links in archives, file type checks, internal addresses and cloud metadata, scan scope, error responses, access token in logs, browser security headers and debug settings.

## Secrets review

| Area | Result |
| --- | --- |
| Source, configuration, documentation and samples (Gitleaks and a search for this installation's own secrets) | No real credential |
| Built frontend | No credential, private address or source map |
| Git history | None exists. The project was never a Git repository. |
| `.env.example` | Empty secret fields only |

Two files hold made-up values on purpose: `samples/demo-shop/.env`, which the practice scan must detect, and `backend/tests/conftest.py`. GitHub secret scanning may mention them. No rotation is needed.

## Dependency audit

| Part | Result |
| --- | --- |
| Frontend | 0 known vulnerabilities. Nothing missing, unused or out of date. |
| API and worker | 1 advisory without a fix (Pillow, above) |
| Semgrep environment | 7 advisories in 2 packages, held back by Semgrep (above) |
| Browser runner | 0 known vulnerabilities |
| Docker | All images build and start. Ports, volumes, start order, health checks and required variables checked. |

No major versions were changed. `cryptography` was added.

## Tests

### Passed

Run from the extracted `TutuSec-QA-GitHub-Ready.zip` with the final code, except where noted.

| Test | Result |
| --- | --- |
| Backend, with real Semgrep and OSV-Scanner | 100 passed |
| Frontend | 27 passed |
| End to end in Chromium, desktop and phone | 11 passed |
| Python lint, TypeScript check, production build | Passed |
| Accessibility rules (WCAG A and AA) on 12 pages in both themes | 0 violations |
| New installation: setup script, Compose build and start, health, database tables | Passed |
| `demo-shop` upload | Completed in 38 s: 2 critical, 8 high, 11 medium, 1 informational |
| Fixed version uploaded and retested | Finding verified as fixed |
| Practice site with active testing | Completed: 8 security findings, 2 QA failures |
| Android test package | Completed: 6 findings |
| ZAP stopped on purpose | Completed with gaps. Semgrep results kept. |
| Offline vulnerability database, first download | Passed, through the test network's proxy |
| Damaged ZIP, wrong type, path traversal, cloud metadata and internal addresses, wrong token | All refused with a clear message |
| Without Docker, following the README | Ran. The four container tools were reported as not run. |
| `dist` served with the Netlify headers and routing rule (built project) | Direct links and refresh work, the video plays, and the site connects to a backend |
| Footer links, text and layout from 320 px | Passed. The profile pages were not opened. |

### Failed

None in the final run. Failures found on the way are fixed and listed above.

### Blocked by the test environment

- OSV-Scanner against the online osv.dev service, which is the default mode
- Opening the LinkedIn and X profiles

### Not run

- AI analyst with a live Anthropic or OpenAI key. It is implemented and tested with a simulated provider only.
- `scripts/setup.ps1` on Windows, and any run on macOS or ARM computers
- Deployment to Netlify, and the GitHub Actions workflow on GitHub
- A full-size commercial mobile app

## Deployment checks

| Item | Status |
| --- | --- |
| Netlify build settings | In `netlify.toml`: base `frontend`, command `npm run build`, publish `dist` |
| Netlify environment variables | None needed |
| Without a backend | The workspace says a backend is needed and shows no results |
| Backend hosting | Needs Docker and 8 GB of memory. GitHub and Netlify cannot run it. |

## Outstanding requirements

| Needed | For |
| --- | --- |
| Computer or server with Docker, 8 GB of memory and 15 GB of disk | Scanning |
| HTTPS server | Use by other devices through the public site |
| API key | AI analyst, optional |
| Review of the Semgrep Rules License | Any commercial service. `SEMGREP_COMMUNITY_RULES=false` avoids those rules. |

## GitHub publication checklist

- [x] No secrets, local databases, logs, uploads or reports in the archive
- [x] `.gitignore`, `.env.example`, README, security policy, contribution guide, changelog and third-party notices
- [x] Issue forms, pull request template, CI workflow and dependency updates
- [x] Apache License 2.0 in `LICENSE`, with the copyright notice in `NOTICE`
- [x] Set Git to use your GitHub no-reply email address, because commit emails are public
- [x] Create the repository and push
- [x] Repository address in `README.md` and `frontend/public/config.json`
- [ ] In **Settings**, turn on private vulnerability reporting, secret scanning and branch protection
- [x] The first CI run passed

## Recommended next steps

1. Push to a private repository. Make it public after CI passes.
2. Try the setup on your own Windows computer.
3. Deploy the frontend to Netlify from the repository.
4. Test the AI analyst with a live key and a low spending limit.
5. Tag `v1.1.0` and attach `dist.zip` to the GitHub release.
