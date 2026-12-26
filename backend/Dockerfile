# Targets: api, worker. Build context is the project root.
FROM golang:1.27-alpine AS osv
RUN CGO_ENABLED=0 go install github.com/google/osv-scanner/v2/cmd/osv-scanner@v2.8.1

FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin tutusec && install -d -o tutusec -g tutusec -m 700 /data /osv
WORKDIR /app
COPY backend/requirements.txt .
RUN pip install -r requirements.txt

FROM base AS rules
ARG COMMUNITY_RULES=true
COPY scripts/fetch_semgrep_rules.py .
# A failed download must not break the build: the bundled rules still work, and the UI shows which set is in use.
RUN mkdir -p /rules && if [ "$COMMUNITY_RULES" = "true" ]; then python fetch_semgrep_rules.py /rules || echo "Community rules not included"; fi

FROM base AS api
COPY backend/alembic.ini .
COPY backend/migrations migrations
COPY backend/tutusec tutusec
USER tutusec
EXPOSE 8000
CMD ["uvicorn", "tutusec.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-server-header"]

FROM base AS worker
COPY backend/requirements-scanners.txt .
RUN python -m venv /opt/scanners && /opt/scanners/bin/pip install -r requirements-scanners.txt
COPY --from=osv /go/bin/osv-scanner /usr/local/bin/osv-scanner
COPY --from=rules /rules /opt/semgrep-rules
COPY backend/tutusec tutusec
ENV TUTUSEC_SEMGREP_BIN=/opt/scanners/bin/semgrep TUTUSEC_SEMGREP_COMMUNITY_RULES=/opt/semgrep-rules
USER tutusec
CMD ["python", "-m", "tutusec.worker"]
