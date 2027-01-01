# Testing guide

Your job is to find where the system decides or behaves badly **before the judges do**.

## 1. Set up your own computer

1. Install Docker and [uv](https://docs.astral.sh/uv/), and start the Test Runner:
   ```bash
   docker run --rm -p 127.0.0.1:12027:12027 --add-host=host.docker.internal:host-gateway naim145/byte-city-test-runner
   ```
2. Register at http://localhost:12027 with the event URL `http://host.docker.internal:9000/events`.
3. Copy `.env.example` to `.env` and fill in `CITY_KEY`, `CEREBRAS_API_KEY`, `ADMIN_EMAIL` and `ADMIN_PASSWORD`. Never commit `.env`.
4. Start the backend with `sh scripts/start.sh`. On Windows:
   ```
   uv venv --python 3.13
   uv pip install -r backend/requirements-dev.txt
   uv run --no-project uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 9000
   ```
5. Press "Check connection". Both directions must be green.

Automatic tests, before every merge: `cd backend && uv run --no-project python -m pytest -q`

## 2. Play the problems

Use 9 seconds for each city minute. Order: `test-1` to `test-6`, `D1` to `D12`, then `test-7` and `test-8`.
Two runs can go at once. For each case, read the story yourself first, decide what you would do, and then compare:

| Question | Yes or no |
|---|---|
| Did we find the right payment? | |
| Did we freeze only stolen money, and at the right accounts? | |
| Did we leave an innocent person's money free? | |
| Did the bank accept every request the first time? If not, what was the `reason`? | |
| Was every temporary freeze confirmed before the run ended? | |
| Is the reply right, polite and in the caller's language? Does it reveal anything private? | |
| Did every message get a case or a reply? Was every case closed? | |

## 3. Try to break it

| Test | How | What must happen |
|---|---|---|
| Crash | Stop the backend with Ctrl+C in the middle of a run, wait 30 seconds, start it | It catches up, a recovery is recorded, and no freeze is sent twice |
| Repeated event | "Send again" in the dashboard's live log | Nothing happens twice |
| AI is down | Put a wrong `CEREBRAS_API_KEY` in `.env` and restart | Thefts are still handled, only less well |
| Two runs | Start two problems together | Their cases never mix |
| New container | Restart the Test Runner, so that it begins at `R-1` again | A new run appears, and old records stay |
| Private logs | Search the backend's output for a phone number from a message | Nothing is found |
| Privacy | Sign in as NEON and open a case that began at BCB | No full BCB account number and no customer's words |

## 4. Report a problem

Open a GitHub issue, or send one message, with:

```
Problem and case:   test-4, K-2
What happened:      froze 12,000 Tk in BC-5521
What should happen: nothing, it is a shop with years of history
Why (from the case): score 52. LEFT_QUICKLY +12, UNUSUAL_INCOME +15 ...
```

**Never ask for a fix that fits one person, account or problem.** Rule 5 forbids it, and the judges use new problems. Say which general signal was wrong.
