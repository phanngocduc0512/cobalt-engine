# Cobalt Engine

An AI-powered customer support assistant built with Google Gemini and the OptiSigns Help Center knowledge base. The project includes automated article scraping, Markdown conversion, document indexing, and daily knowledge base synchronization.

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

```bash
docker build -t cobalt-engine .

docker run -d --name optibot -p 8000:8000 --env-file .env \
  -v "$(pwd)/data:/app/data" \
  -v "$(pwd)/logs:/app/logs" \
  cobalt-engine
```

The container serves the chat UI on port 8000 and runs the daily 09:00 sync inside the same process.
Mount `data/` as a persistent volume, otherwise the sync manifest is lost on restart.

Run a single sync cycle instead (exit code `0` means success):

```bash
docker run --rm --env-file .env \
  -v "$(pwd)/data:/app/data" -v "$(pwd)/logs:/app/logs" \
  cobalt-engine python main.py
```

## 4. Knowledge Base and Chunking Strategy

The assistant uses Gemini File Search with the `gemini-embedding-001` embedding model.

- Maximum chunk size: 500 tokens.
- Chunk overlap: 50 tokens.

The overlap preserves context between adjacent chunks and improves retrieval when relevant information spans multiple sections.

## 5. Daily Job and Verification

- **Daily job logs:** [Add deployed job logs URL]
- **Assistant test screenshot:** `docs/images/assistant-youtube-answer.png`

The assistant is configured to answer only from the uploaded documentation and cite relevant article URLs.
