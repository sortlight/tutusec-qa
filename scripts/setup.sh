#!/usr/bin/env sh
# Create .env with random secrets. Never overwrites an existing file.
set -eu
cd "$(dirname "$0")/.."
if [ -f .env ]; then echo ".env already exists, nothing changed."; exit 0; fi
rand() { od -An -N24 -tx1 /dev/urandom | tr -d ' \n'; }
umask 077
while IFS= read -r line || [ -n "$line" ]; do
  case "$line" in
    TUTUSEC_ACCESS_TOKEN=|TUTUSEC_SIGNING_KEY=|TUTUSEC_RUNNER_SECRET=|POSTGRES_PASSWORD=|ZAP_API_KEY=|MOBSF_API_KEY=) printf '%s%s\n' "$line" "$(rand)" ;;
    *) printf '%s\n' "$line" ;;
  esac
done < .env.example > .env
echo "Created .env. Your access token for signing in:"
sed -n 's/^TUTUSEC_ACCESS_TOKEN=//p' .env
