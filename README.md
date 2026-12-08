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

## 2. Run locally

```bash
python main.py
```

The synchronization job:

- Fetches articles from the OptiSigns Help Center.
- Converts article content into clean Markdown files.
- Detects new and updated articles using content hashes.
- Uploads only new or changed documents to Gemini File Search.

Logs are stored in `logs/daily_sync.log`.

Synchronization state is maintained in `data/state/sync_manifest.json`.

## 3. Run with Docker

```bash
docker build -t cobalt-engine .

docker run --rm --env-file .env \
  -v "$(pwd)/data:/app/data" \
  -v "$(pwd)/logs:/app/logs" \
  cobalt-engine
```

The container executes one synchronization cycle and exits. Exit code `0` indicates successful execution.

## 4. Knowledge Base and Chunking Strategy

The assistant uses Gemini File Search with the `gemini-embedding-001` embedding model.

- Maximum chunk size: 500 tokens.
- Chunk overlap: 50 tokens.

The overlap preserves context between adjacent chunks and improves retrieval when relevant information spans multiple sections.

## 5. Daily Job and Verification

- **Daily job logs:** [Add deployed job logs URL]
- **Assistant test screenshot:** `docs/images/assistant-youtube-answer.png`

The assistant is configured to answer only from the uploaded documentation and cite relevant article URLs.
