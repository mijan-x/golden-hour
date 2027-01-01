# Deployment: Vercel and Supabase

```
Byte City ──POST /events──► Event API (Vercel Function) ──saves──► Supabase Postgres
                                                                    ▲      │
Officers ──► Portal (Vercel, static) ──/api──► same Function ───────┘      │ reads new events
                                                                           ▼
Byte City API ◄──look up, freeze, close──────────────── Engine (Vercel Daemon, always on)
                                                                           │
                                                            Cerebras ◄─────┘ reads messages and scans
```

**Why two parts?** A function is cheap and always reachable, but it stops working after its answer. The engine must keep time for 11 minutes: confirm freezes, renew them and close cases. So the function only saves events, and the daemon does the work. If the engine stops, events are still saved, and it continues from the database.

**Why only one engine?** Two could freeze the same money twice. A lease in the database lets one work, and the next one waits. During a deployment the old and new engine overlap for a moment, so this matters.

## 1. Supabase

1. Create a project in **Southeast Asia (Singapore)**. Use only letters and digits in the database password.
2. Press **Connect**, choose **Transaction pooler** (port 6543) and copy the address. Put your password in it.

Our tables are in the schema `golden_hour`, not `public`, so Supabase's public web API doesn't show them.

## 2. Vercel

1. Push the repository, with the front end in `frontend/`.
2. **Add New > Project**, import the repository, and leave the Root Directory as it is. `vercel.json` describes everything.
3. Add these environment variables for **Production**: `CITY_URL`, `CITY_KEY`, `CEREBRAS_API_KEY`, `ADMIN_EMAIL`, `ADMIN_PASSWORD`, `DATABASE_URL`.
4. Deploy. Open `https://YOUR-PROJECT.vercel.app/api/health`. It must say `"engine_running": true`.

A changed variable works only after **Redeploy**.

**Or with one command:** `.venv/bin/python scripts/deploy.py`. It tests the database password, asks which Vercel account to use, sends the settings in `.env` there, pushes the code and deploys it. Run it again after any change.

## 3. Rehearse against the Test Runner

The engine online can't reach a laptop, so open a tunnel: `brew install cloudflared`, then `cloudflared tunnel --url http://localhost:12027`.
Set `CITY_URL` on Vercel to the address it prints and `CITY_KEY` to the Test Runner's key, and redeploy. In the Test Runner, change the event URL to `https://YOUR-PROJECT.vercel.app/events`.

## 4. For the judges

1. When the Evaluator's email comes, set its `CITY_URL` and `CITY_KEY` on Vercel, and redeploy.
2. Check the address and key: `curl -H "Authorization: Bearer KEY" URL/v1/documents`
3. Submit `https://YOUR-PROJECT.vercel.app/events`: the production address, not a deployment's own address.

## 5. Stop and restart the backend

In the dashboard: **Daemons > engine > Scale**, set 0 to stop, and 1 to start again. Or:

```bash
npx vercel daemons scale engine sin1=0    # stop
npx vercel daemons scale engine sin1=1    # start
```

After a restart, the admin panel shows how long the engine was away and what it caught up on.

## Limits we know

- Daemons and Services are in beta on Vercel. The engine is a plain container, so it can run on any other host.
- The free plan stops daemons after 5 hours of active CPU time or 420 GB-hours of memory in a month.
