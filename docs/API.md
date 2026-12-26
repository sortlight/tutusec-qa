# API

Set `TUTUSEC_API_DOCS=true` in `.env` and restart to get interactive documentation at <http://localhost:8000/api/docs>. It can be read without signing in, so leave it off on a server.

```bash
TOKEN=$(curl -s localhost:8000/api/session -H 'Content-Type: application/json' -d '{"access_token":"YOUR_TOKEN"}' | python3 -c 'import json,sys; print(json.load(sys.stdin)["token"])')
curl -s localhost:8000/api/overview -H "Authorization: Bearer $TOKEN"
```

| Method and path | Purpose |
| --- | --- |
| `POST /api/session` | Exchange the access token for a session |
| `GET /api/status`, `PUT /api/engines/{id}` | Tool status, turn a tool on or off |
| `GET /api/overview` | Dashboard figures |
| `GET, POST /api/applications` | List or add applications |
| `GET, PATCH, DELETE /api/applications/{id}` | Read, edit or remove one |
| `POST /api/applications/{id}/artifacts?filename=app.zip` | Upload a file as the raw request body |
| `PUT, DELETE /api/applications/{id}/target` | Set or remove the live address |
| `POST /api/applications/{id}/target/verify`, `PUT …/target/active` | Prove control, allow active testing |
| `GET, POST /api/assessments` | List or start assessments |
| `GET, DELETE /api/assessments/{id}`, `POST …/cancel` | Read, delete or cancel one |
| `GET /api/assessments/{id}/report.pdf`, `POST …/ai-summary` | Report, AI summary |
| `GET /api/findings` | Filter by `severity`, `status`, `application_id`, `assessment_id`, `engine`, `q` |
| `GET /api/findings/summary` | Open, in progress, and found or fixed in the last seven days, for each severity |
| `GET, PATCH /api/findings/{id}`, `POST …/analyse`, `POST …/retest` | Read, change status, explain, retest |
| `GET /api/qa-results`, `GET /api/qa-results/{id}/screenshot` | QA results |
| `GET /api/audit`, `POST /api/data/delete-all` | Activity log, delete everything |

Errors return `{"detail": "plain message"}` with a matching status code.
