# Movie Buddy

Vibe-based movie and series finder for India, strictly grounded in a 3,000-title dataset using free tools only (`FastEmbed` `BAAI/bge-small-en-v1.5` ONNX, local `ChromaDB`, `Groq` free tier, `FastAPI`, and `Render` free tier).

## Local Setup & Run

```powershell
# 1. Create and activate venv, then install dependencies
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 2. Configure your free-tier Groq API key
copy .env.example .env
# Edit .env and set GROQ_API_KEY=...

# 3. Run the offline data pipeline (if data/processed or data/chroma are not yet built)
.\.venv\Scripts\python.exe scripts/run_phase1_ingest.py
.\.venv\Scripts\python.exe scripts/run_phase2_chunk.py
.\.venv\Scripts\python.exe scripts/run_phase3_embed.py

# 4. Run all tests (including the 20-question Phase 8 suite)
.\.venv\Scripts\python.exe -m pytest -v

# 5. Start the web app
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000** in your browser.

## Deploy on Render (Phase 9)

This repository includes [render.yaml](render.yaml) configured for Render's **free web service (512 MB RAM)**:
- **Runtime:** Python `3.11.9`
- **Build Command:** `pip install -r requirements.txt`
- **Start Command:** `uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1`
- **Health Check:** `/health`

### Deployment Steps
1. Push this repository to GitHub. Because `data/` is in `.gitignore`, force-add the pre-built runtime artifacts so Render starts fast without rebuilding embeddings:
   ```bash
   git add -f data/processed/chunks.json data/chroma
   git commit -m "Include pre-built chunks and ChromaDB index for Render"
   git push
   ```
2. In the [Render Dashboard](https://dashboard.render.com/), click **New + -> Blueprint** (or **Web Service**) and connect your GitHub repository.
3. Add `GROQ_API_KEY` under **Environment Variables** (keep `.env` out of Git).
4. Deploy and verify `/health` returns `{"status": "ok", "collection_count": 3000}` and warm chat responses arrive in under 5 seconds.

---
*This product uses the TMDB API but is not endorsed or certified by TMDB. Streaming availability by JustWatch.*
