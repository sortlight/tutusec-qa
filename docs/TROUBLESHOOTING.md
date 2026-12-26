# Troubleshooting

| Problem | Fix |
| --- | --- |
| `Run scripts/setup first` | `.env` is missing. Run `sh scripts/setup.sh`. |
| Port already in use | Change `WEB_PORT` or `API_PORT` in `.env`, then `docker compose up -d` |
| Build stops while downloading | Run the build again. Finished steps are kept. |
| Forgot the access token | It is `TUTUSEC_ACCESS_TOKEN` in `.env` |
| Too many failed sign-in attempts | Wait five minutes |
| "No TutuSec QA backend answered" | Check `docker compose ps` and the address. On another website, add that site to `TUTUSEC_CORS_ORIGINS` and restart. Use `https` unless the address is localhost. |
| Netlify page cannot reach localhost | Allow local network access in the browser, or open <http://localhost:8080> |
| Worker is offline | `docker compose logs worker`, then `docker compose up -d worker` |
| ZAP is not answering | Wait a minute after starting. If it stops again, give Docker more memory. |
| MobSF is not running | `docker compose --profile mobile up -d` |
| OSV-Scanner did not finish | It needs osv.dev. Set `TUTUSEC_OSV_OFFLINE=true` to use a downloaded copy. |
| Playwright is not available on Linux | Some hardened hosts block the browser sandbox. See `docker compose logs runner`. |
| No functional tests offered | Build your project and include `dist`, `build` or `out`, or add a live address |
| No dependency test offered | Include a lockfile such as `package-lock.json` or `requirements.txt` |
| Verification code not found | Open the file address in a private window. It must show only the code and must not redirect. |
| Database password error after editing `.env` | The password is fixed at first start. Restore the old value. |
| The archive contains too many files | The limit is 25,000. Leave out `node_modules` and build caches. |
| Not enough disk space | `docker system df` shows usage. `docker builder prune` frees build cache for all projects on the computer. |
