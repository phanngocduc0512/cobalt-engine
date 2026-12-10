# Cobalt Engine

An AI-powered customer support assistant built with Google Gemini and the OptiSigns Help Center knowledge base. The project includes automated article scraping, Markdown conversion, document indexing, and daily knowledge base synchronization.

**Live demo:** https://chat-web-production-67fc000f.up.railway.app

## 1. Setup

**Requirements:** Python 3.11+, Docker (optional), and a Google Gemini API key.

```bash
git clone https://github.com/phanngocduc0512/cobalt-engine.git
cd cobalt-engine

python3.11 -m venv venv
source venv/bin/activate

pip install -r requirements.txt
cp .env.sample .env
```

Configure the following environment variables in `.env`:

- `GEMINI_API_KEY`: Your Google Gemini API key.
- `GEMINI_FILE_SEARCH_STORE_NAME`: Your Gemini File Search Store name.
- `SYNC_HOUR` / `SYNC_MINUTE` / `SYNC_TIMEZONE` (optional): Daily sync time. Default `9` / `0` / `Asia/Ho_Chi_Minh`.
- `ADMIN_TOKEN` (optional): Enables `POST /api/sync` for manual sync, sent in the `X-Admin-Token` header.

## 2. Run locally

### Chat UI + daily scheduler

```bash
source venv/bin/activate
uvicorn src.web.app:app --port 8000
```

Open http://localhost:8000 to chat with OptiBot.

| Endpoint | Description |
| --- | --- |
| `GET /` | Chat UI |
| `POST /api/chat` | `{"question": "..."}` → `{"answer", "sources"}` |
| `GET /health` | Health check and next scheduled sync time |
| `POST /api/sync` | Manual sync (requires `ADMIN_TOKEN`) |

The web process also runs the scheduler: the knowledge base is synchronized **every day at 09:00** (`Asia/Ho_Chi_Minh` by default).
Run a single instance only; multiple instances would each run the sync.

### One-off sync

```bash
python main.py
```

The synchronization job:

- Fetches articles from the OptiSigns Help Center (first `ARTICLE_LIMIT` articles plus `EXTRA_ARTICLE_IDS`, both in `src/sync/daily_sync.py`).
- Converts article content into clean Markdown files with source metadata.
- Detects new and updated articles using content hashes.
- Uploads only new or changed documents to Gemini File Search (the old version is deleted after the new one is uploaded).

Logs are stored in `logs/daily_sync.log`.

Synchronization state is maintained in `data/state/sync_manifest.json`.

## 3. Run with Docker

The image runs **one sync cycle and exits** by default (exit code `0` means success). This is what a cloud scheduler (Railway, DigitalOcean, ...) starts on a cron.

```bash
docker build -t cobalt-engine .

docker run --rm --env-file .env cobalt-engine
```

Sync state does not need a persistent disk: each document stored in Gemini carries its content hash (`sha256`) in custom metadata, and the next run compares against it. `data/state/sync_manifest.json` is only a seed for documents uploaded before this was added.

Run the chat UI with its in-process 09:00 scheduler instead (single instance only):

```bash
docker run -d -p 8000:8000 --env-file .env cobalt-engine \
  uvicorn src.web.app:app --host 0.0.0.0 --port 8000
```

## Deploying the daily job

Use any platform that can run a container on a cron schedule. Schedules are usually UTC, so 09:00 in Vietnam (`Asia/Ho_Chi_Minh`) is `0 2 * * *`.

- Start command: `python main.py` (the image default).
- Environment variables: `GEMINI_API_KEY`, `GEMINI_FILE_SEARCH_STORE_NAME`.

## 4. Knowledge Base and Chunking Strategy

The assistant uses Gemini File Search with the `gemini-embedding-001` embedding model.

- Maximum chunk size: 500 tokens.
- Chunk overlap: 50 tokens.

The overlap preserves context between adjacent chunks and improves retrieval when relevant information spans multiple sections.

## 5. Daily Job and Verification

**Deployment:** the sync runs as a container job on [Railway](https://railway.com) (service `sync-job`, project `optibot-daily-sync`).

- Start command: `python main.py` (one sync cycle, then exit).
- Cron schedule: `0 2 * * *` (UTC), which is 09:00 in Vietnam (`Asia/Ho_Chi_Minh`).
- Environment variables: `GEMINI_API_KEY`, `GEMINI_FILE_SEARCH_STORE_NAME`.
- State: the content hash of every document is stored in Gemini custom metadata, so the job does not need a persistent disk.

**Chat web app:** Railway service `chat-web` in the same project, start command `uvicorn src.web.app:app --host 0.0.0.0 --port 8000`, with `PORT=8000` and `ENABLE_SCHEDULER=false` (the sync is already handled by `sync-job`).

**Daily job logs:** the log of a real run on Railway is saved in [`docs/evidence/railway-daily-sync.log`](docs/evidence/railway-daily-sync.log). Result of that run:

```
Added: 0
Updated: 2
Skipped: 104
Failed: 0
OptiBot Daily Sync completed successfully.
```

The same run in the Railway dashboard: Project `optibot-daily-sync` → service `sync-job` → Deployments → View logs (requires a Railway login).

**Assistant test screenshot:** `docs/images/assistant-youtube-answer.png`

The assistant is configured to answer only from the uploaded documentation and cite relevant article URLs.
