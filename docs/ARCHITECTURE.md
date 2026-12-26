# Architecture

```
Browser ── web (nginx, static React) ── api (FastAPI) ── db (PostgreSQL)
                                                          │
                                worker ───────────────────┘
                                  │  Semgrep, OSV-Scanner, configuration and API file review
                                  ├── runner (Playwright, axe-core, Schemathesis)   no internet
                                  ├── zap                                           no internet
                                  ├── mobsf (optional)                              no internet
                                  └── signs a scope credential
                     runner, zap ── scopeproxy ── one verified host and port only
```

| Part | Folder | Role |
| --- | --- | --- |
| Frontend | `frontend/` | React, TypeScript, Vite, Tailwind CSS, Radix UI, Recharts. Static files only. |
| API | `backend/tutusec/` | Sign-in, uploads, targets, assessments, findings, reports, AI analyst |
| Worker | `backend/tutusec/worker.py` | Takes queued assessments from PostgreSQL and runs each engine |
| Engines | `backend/tutusec/engines/` | One class for each tool. `registry.py` lists them. |
| Runner | `runner/` | Opens untrusted pages in an isolated container |
| Scope proxy | `scopeproxy/` | The only way out of the sandbox network |

## Life of an assessment

1. The API validates the upload, detects the technology and queues an assessment.
2. The worker claims it, extracts source to a private temporary folder and checks target authorisation again.
3. Each engine reports `completed`, `failed`, `unavailable` or `skipped` with a reason. One failure does not stop the others.
4. Findings are matched to earlier ones by a stable fingerprint, so a repeat scan updates a finding instead of copying it.
5. A finding is marked fixed only if the engine covered the same scope again. A partly failed scan proves nothing.
6. The overall status is **Completed with gaps** if anything requested was not tested. If the worker dies, the assessment is marked failed.

## Choices

| Choice | Reason |
| --- | --- |
| PostgreSQL as the job queue (`SKIP LOCKED`) | Avoids running Redis and Celery for a single-owner tool |
| Separate runner container over HTTP | The worker does not need the Docker socket, which would give it control of the host |
| Own egress proxy | Enforces one host and port at network level, including redirects and page scripts |
| ReportLab for PDF | No browser needed and predictable output |
| axe-core added | Playwright has no accessibility rules of its own |
| Address set in `config.json` | A static build can change backend without a rebuild |

## Add an engine

Create a subclass of `Engine` in `backend/tutusec/engines/` with `probe()` and `run()`, and add it to `registry.py`. `probe()` must check the real tool. Raise `EngineError` with a plain message when a run fails, and set `covers` only to what the run really checked.
