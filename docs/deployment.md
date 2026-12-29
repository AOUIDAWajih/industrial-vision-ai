# Deployment

| Part | Host | Free plan limits that matter here |
|---|---|---|
| Web app | Vercel | None at this scale |
| API and model | Render, Docker, Frankfurt | 0.1 CPU, 512 MB, no persistent disk, sleeps after 15 minutes without a request |
| Database | Neon, PostgreSQL, Frankfurt | Sleeps when idle and wakes up in about a second |
| Images | Vercel Blob, private store | Writes are counted: an inspection uses one |

Nothing depends on a personal computer. No service needs a payment card.

## What a visitor notices

The first visit after a quiet period has to wake the API up, which took 22 seconds when measured.
The web app says so, lets the visitor
choose a photo meanwhile, and starts the inspection by itself when the server answers. No external
service pings the API to keep it awake: the free hours are shared by all the services of the
account, so it would use them up.

## Continuous deployment

Each push to `main` runs the tests ([ci.yml](../.github/workflows/ci.yml)): linters, unit and API
tests, and end-to-end tests in a real browser with the published model.

* The API is deployed by the last job, only when all the others passed, through a Render deploy
  hook stored in the repository secret `RENDER_DEPLOY_HOOK`.
* Vercel builds and deploys the web app on its own at each push.

The API migrates its database when it starts. The interface and the API are versioned together, so
a change that breaks the API contract must be deployed in two steps.

## Setting it up

1. **Database.** Create a Neon project and copy the *direct* connection string, not the pooled one:
   the API keeps its own small pool.
2. **Image store.** Create a private Vercel Blob store and get its read-write token. Vercel gives
   short-lived credentials by default, which only work for code hosted by Vercel.
3. **API.** Create a Render web service from this repository: runtime Docker, Dockerfile
   `backend/Dockerfile`, context `.`, health check `/health`, and these variables:

   | Variable | Value |
   |---|---|
   | `APP_ENV` | `production` (refuses to start without a database) |
   | `DATABASE_URL` | secret, from step 1 |
   | `BLOB_READ_WRITE_TOKEN` | secret, from step 2; without it, images are lost at each restart |
   | `CORS_ORIGINS` | address of the web app |
   | `CLIENT_IP_HEADER` | `CF-Connecting-IP` |
   | `ANALYSES_PER_CLIENT_HOURLY` | `30` |
   | `ANALYSES_TOTAL_DAILY` | `60`, to spare the writes of the image store; the counter restarts with the server |
   | `RETENTION_DAYS` | `30` |

4. **Web app.** Import the repository in Vercel with `frontend` as root directory, and set
   `VITE_API_URL` to the address of the API. It is read at build time.
5. **Deployments.** Copy the deploy hook of the Render service into the GitHub secret
   `RENDER_DEPLOY_HOOK`.

Secrets are only typed in the dashboards of these services, never in the repository. After a change
in Render, choose *Save, rebuild, and deploy*: *Save and deploy* starts the previous build again.

## Checking a deployed site

`/ready` answers `{"ready": true, "database": true, "model": true}`. The tests marked `@smoke`
then run real inspections against the public address (three analyses):

```bash
docker compose build e2e
docker compose run --rm --no-deps -e HOST_RULES= -e BASE_URL=https://your-site.example e2e \
  npx playwright test --grep @smoke --workers 1
```

The workflow [check-site.yml](../.github/workflows/check-site.yml) does the same from GitHub, on
demand: *Actions → Check the public site → Run workflow*.
