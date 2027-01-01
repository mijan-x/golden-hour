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
4. Deploy. Open `https://golden-hour-pied.vercel.app/api/health`. It must say `"engine_running": true`.

A changed variable works only after **Redeploy**.

**Or with one command:** `.venv/bin/python scripts/deploy.py --setup`. It tests the database password, asks which Vercel account to use, sends the settings in `.env` there, pushes the code and deploys it. After that, `scripts/deploy.py` alone deploys every code change and keeps the settings.

## 3. Rehearse against the Test Runner

The engine online can't reach a laptop, so open a tunnel: `brew install cloudflared`, then `cloudflared tunnel --url http://localhost:12027`.
Run `.venv/bin/python scripts/connect_city.py https://THE-ADDRESS-IT-PRINTS`. In the Test Runner, change the event URL to `https://golden-hour-pied.vercel.app/events`. Close the tunnel afterwards, because it shows our dashboard to anyone with the address.

## 4. For the judges

1. When the Evaluator's email comes, run `.venv/bin/python scripts/connect_city.py https://EVALUATOR-ADDRESS` and paste its key. It checks both, saves them on Vercel and deploys.
2. Open `/api/health`. It must say `"engine_running": true`.
3. Submit `https://golden-hour-pied.vercel.app/events`: the production address, not a deployment's own address.

**Change the admin password:** run `npx vercel env add ADMIN_PASSWORD --environment production --force`, type the new password, then run `scripts/deploy.py`. The old password stops working and every admin is signed out.

## 5. Stop and restart the backend

From the repository folder, signed in with `npx vercel login`:

```bash
npx vercel daemons scale engine sin1=0       # stop
npx vercel daemons scale engine --reset      # start again
npx vercel daemons inspect engine            # is it ready?
```

**Always start it again.** A stopped engine stays stopped, even after a new deployment, until you run the second command. The same switch is in the dashboard under **Daemons > engine > Scale**.

We tried this online on 1 January 2027, in the middle of `test-4`, just after two freezes worth 165,000 Tk were sent and before any bank had answered. The engine was away for 68 seconds. Five seconds after it came back, it had worked through everything that had waited, both freezes were in place, and nothing was sent twice.

After a restart, the admin panel shows how long the engine was away and what it caught up on.

## Limits we know

- Daemons and Services are in beta on Vercel. The engine is a plain container, so it can run on any other host.
- The free plan stops daemons after 5 hours of active CPU time or 420 GB-hours of memory in a month.
