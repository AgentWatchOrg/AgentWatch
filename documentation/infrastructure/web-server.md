# Web server

FastAPI app in `lib/src/agent_watch/rest_api/` (package `agent_watch.rest_api`, extra `rest-api`), calling `agent_watch.api`. Every merge to main that passes `Test agent-watch library` is deployed.

- API: http://52.60.176.146
- Swagger: [http://52.60.176.146/docs](http://52.60.176.146/docs)
- OpenAPI schema: http://52.60.176.146/openapi.json

## Endpoints
| Method | Path | Returns |
|---|---|---|
| GET | `/health` | `{"status": "ok"}` |
| POST | `/v1/events` | `IngestionBatchResult`: how many of the batch's events were accepted, rejected (with a reason), or were duplicates of an already-accepted event. Requires an `X-Api-Key` header matching `AGENT_WATCH_INGESTION_API_KEY`. At most 1000 events per batch. Accepted events are committed to the [event store](#event-store) before the response and [exported to Splunk](splunk.md#export-agentwatch-telemetry) afterwards. |

## Event store
Accepted events are kept in SQLite. One row per event: the whole event as JSON, plus `event_id`, `timestamp`, `host`, `session_id` (null when attribution is unknown), `received_at`, and `exported_at` (null until Splunk accepts it). Exported events stay in the store; nothing deletes old events yet.

| Variable | Purpose |
|---|---|
| `AGENT_WATCH_EVENT_DATABASE_PATH` | SQLite file. When unset, events are kept in memory and lost on restart. The deployed server sets `/var/lib/agent-watch/events.sqlite3` in its systemd unit. |

Inspect it on the server through SSM Session Manager:
```bash
sudo sqlite3 /var/lib/agent-watch/events.sqlite3 \
  "SELECT count(*), count(exported_at) FROM events"
```

## Secrets
The server's secrets live only in GitHub repository secrets. Never set them in AWS by hand.

| Repository secret | Server variable | Holds |
|---|---|---|
| `BOARD_WEBHOOK_SECRET` | `GITHUB_WEBHOOK_SECRET` | Secret shared with the org webhook |
| `PROJECT_TOKEN` | `PROJECT_BOARD_TOKEN` | The same board token the rollover workflow uses |
| `INGESTION_API_KEY` | `AGENT_WATCH_INGESTION_API_KEY` | The key agents must send as `X-Api-Key` to `POST /v1/events` |

On every deploy, `deploy-agent-watch-web-server.yml` mirrors them into SSM Parameter Store: it writes each one that is set and deletes the copy of each one that is not (SecureString, `/agent-watch/rest-api/<variable in kebab case>`), and the deploy script writes that path into `/etc/agent-watch/rest-api.env` for the service. The deploy role may only write that path and the instance role may only read it. Parameter Store is a relay, not a second copy to maintain: it is overwritten from GitHub on each deploy.

Change a secret, then redeploy so the server picks it up:
```bash
gh secret set PROJECT_TOKEN -R AgentWatchOrg/AgentWatch
gh workflow run deploy-agent-watch-web-server.yml -R AgentWatchOrg/AgentWatch
```

## Run locally
```bash
pip install -e "lib[development]"
uvicorn agent_watch.rest_api.application:application --reload --port 8001
```
Swagger at http://127.0.0.1:8001/docs. Port 8001, not FastAPI's default 8000, so this can run alongside [local Splunk](splunk.md), which uses 8000 for its web UI.

## Test
```bash
cd lib && mypy src tests && pytest
```
The REST API tests are part of `run_type_checks_and_unit_tests`, which runs on every PR and must pass to merge.

## Hosting
| Piece | Value |
|---|---|
| Stack | CloudFormation `agent-watch-web-server`, template `infrastructure/web-server/agent-watch-web-server-stack.yml` |
| Account, region | `786714620860`, `ca-central-1` |
| Instance | `t4g.nano`, Amazon Linux 2023, 1 GB swap, Elastic IP `52.60.176.146` |
| Access | Port 80 only. No SSH; use SSM Session Manager. |
| Service | systemd `agent-watch-web-server`, uvicorn on port 80, code in `/opt/agent-watch` |

## Deploy
After `Test agent-watch library` passes on main, `deploy-agent-watch-web-server.yml` assumes the stack's GitHub OIDC role and, through SSM, resets the instance's checkout to that commit and runs its `infrastructure/web-server/deploy_web_server.sh`: reinstall `lib[rest-api]`, install the systemd unit, restart. Repository variables `WEB_SERVER_*` hold the role, instance, region, and URL.

Redeploy without a code change:
```bash
gh workflow run deploy-agent-watch-web-server.yml -R AgentWatchOrg/AgentWatch
```
