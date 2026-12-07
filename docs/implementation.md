# Implementation Plan: Movie Buddy

This implementation plan breaks down the build of **Movie Buddy** into **Phases 0–9**, derived from [problemStatement.md](file:///c:/Users/Srinivas/OneDrive/Desktop/moviebuddy/docs/problemStatement.md) and [architecture.md](file:///c:/Users/Srinivas/OneDrive/Desktop/moviebuddy/docs/architecture.md).

### Global Constraints (Free Tools & Limits)
- **Runtime:** Python 3.11
- **Cost Policy:** Free open-source tools and free tiers only (no paid APIs, no scraping, no external movie APIs).
- **Embeddings:** `FastEmbed` with `BAAI/bge-small-en-v1.5` (ONNX). **No PyTorch** and **no `sentence-transformers`**.
- **Vector Store:** Local persistent `ChromaDB`.
- **LLM:** Groq free tier (`GROQ_API_KEY` in `.env`, never committed; respect free-tier rate/token limits).
- **Hosting:** Render free web service (**512 MB RAM** ceiling, **< 5 seconds** warm response time).

---

## Phase 0: Setup
- **Goal:** Establish a clean, reproducible Python 3.11 workspace configured for free-tier dependencies and Render's 512 MB RAM limit.
- **Tasks:**
  1. Create project structure (`src/`, `scripts/`, `tests/`, `app/`, `chroma_db/`, `docs/`, `dataset/`).
  2. Pin Python `3.11` (`.python-version` / `runtime.txt`).
  3. Create `requirements.txt` with lightweight, free dependencies only (e.g., `fastapi`, `uvicorn`, `openpyxl`, `fastembed`, `chromadb`, `groq`, `python-dotenv`, `pytest`) — explicitly excluding `torch` and `sentence-transformers`.
  4. Add `.env.example` (with `GROQ_API_KEY=`) and `.gitignore` (excluding `.env`, `__pycache__/`, `.venv/`, etc.).
  5. Verify virtual environment creation and clean package installation locally.
- **Exit Criteria:**
  - Virtual environment activates on Python 3.11 and `pip install -r requirements.txt` succeeds with zero paid/PyTorch dependencies.
  - `.env` is ignored by Git and `.env.example` documents required environment variables.

---

## Phase 1: Load and Clean the Data
- **Goal:** Ingest `dataset/movie_buddy_starter_3000.xlsx` as the sole source of truth and produce clean, normalized, joined records for all 3,000 titles.
- **Tasks:**
  1. Load `Titles` (3,000 rows, 39 cols) and `Where to watch` (8,886 rows, 7 cols) from `dataset/movie_buddy_starter_3000.xlsx`.
  2. Clean `Titles`:
     - Replace empty `certification_in` (1,226 rows) with `"Unknown"` (never treat `"Unknown"` as safe or unsafe).
     - Trim/normalize minor certificate variants (e.g., `'UA '` -> `'UA'`).
     - Convert `free_to_watch` and `has_plot` (`0`/`1`) to booleans.
     - Handle empty `length_bucket` values (285 rows) and missing numeric fields safely.
  3. Clean `Where to watch`:
     - Filter to `region == "IN"`.
     - Use `platform_group` (not raw `platform`) for clean platform names.
     - Preserve `access_type` (`Subscription`, `Free`, `Free with ads`, `Rent`, `Buy`) and `as_of` date.
  4. Join `Where to watch` records onto `Titles` by `title_id` (`m_` / `tv_`) and persist a clean intermediate JSON/SQLite artifact for fast inspection and indexing.
- **Exit Criteria:**
  - Data-loading script runs deterministically and outputs exactly **3,000 cleaned title records** with **8,886 India watch options** linked by `title_id`.
  - Zero missing `title_id`s, all empty certificates normalized to `"Unknown"`, and `platform_group` populated for every watch option.

---

## Phase 2: Chunking
- **Goal:** Prepare **1 atomic entity-level chunk per `title_id`** (no text splitting) with enriched vibe text and flat ChromaDB-compatible metadata, saved to `data/processed/chunks.json`.
- **Strategy Rationale:** Inspection of `data/processed/titles_joined.json` shows all 3,000 `search_text` entries are non-empty (`10`–`184` words, `77`–`1,103` chars) and fit well within `BAAI/bge-small-en-v1.5`'s 512-token limit. Keeping 1 chunk per title avoids splitting plot from title/genres, prevents duplicate-title results in top-k retrieval, and keeps the index at 3,000 × 384-dim vectors for Render's 512 MB RAM limit.
- **Tasks:**
  1. Treat each title (`title_id`) as a single atomic chunk (no fixed-size or sentence splitting).
  2. Build `document` from `search_text` (with fallback from `title`, `release_year`, `language`, `genres`, `keywords`, `hook`, `overview`), enriched with `mood`, `themes`, `intensity`, `watch_with`, `director_or_creator`, and `top_cast` so vibe and cast/creator queries match even when absent from the plot overview.
  3. Define flat, ChromaDB-compatible metadata (`str`, `int`, `float`, `bool` only — no `None` or nested lists):
     - `title_id`, `type`, `title`, `language`, `industry`, `release_year`, `era`, `runtime_min`, `length_bucket`, `seasons`, `binge_hours`, `certification_in`, `intensity`, `free_to_watch`, `rating`, `vote_count`, `popularity`, `watch_with`, `content_notes`, `platform_groups`, `has_plot`, `data_as_of`.
  4. Attach full `display` payload (`title_id`, `type`, `title`, `original_title`, `language`, `release_year`, `runtime_min`, `seasons`, `rating`, `certification_in`, `hook`, `overview`, `mood`, `themes`, `intensity`, `watch_with`, `content_notes`, `where_to_watch`, `tmdb_url`, `watch_page_url`, `poster_url`, `imdb_url`, `data_as_of`) and save all 3,000 chunks to `data/processed/chunks.json`.
- **Exit Criteria:**
  - Chunker produces **3,000 valid `{id, document, metadata, display}`** chunks saved in `data/processed/chunks.json`.
  - Every `document` fits within `BAAI/bge-small-en-v1.5`'s 512-token window, and every `metadata` value is a scalar (`str`, `int`, `float`, `bool`) with no `None` values.

---

## Phase 3: Embeddings and Vector Database
- **Goal:** Generate 384-dim ONNX CPU embeddings using `FastEmbed` (`BAAI/bge-small-en-v1.5`, no PyTorch, no API key) and persist all 3,000 chunks + metadata into a local `ChromaDB` database stored at `data/chroma/` within Render's 512 MB RAM limit.
- **Tasks:**
  1. Initialize `fastembed.TextEmbedding(model_name="BAAI/bge-small-en-v1.5")` (ONNX runtime, CPU-only).
  2. Batch-embed all 3,000 chunk documents from `data/processed/chunks.json` and upsert them (idempotently by `title_id`) with their flat metadata into a local persistent `ChromaDB` collection (`movie_buddy_titles`, cosine distance) at `data/chroma/`.
  3. Verify persistence by opening a fresh `chromadb.PersistentClient(path="data/chroma")` instance, confirming `count == 3000`, and running sample similarity + metadata-filtered queries.
  4. Measure embedding/query timing and verify memory footprint stays well within Render's 512 MB RAM limit.
- **Exit Criteria:**
  - `data/chroma/` exists and the `movie_buddy_titles` collection contains **3,000 embedded vectors** (384 dimensions) with full metadata.
  - Reloading from `data/chroma/` and running a similarity query succeeds cleanly and executes in under 1 second once warm.

---

## Phase 4: Retrieval
- **Goal:** Implement hybrid retrieval that combines natural-language vibe search, structured metadata filtering, `"more like <title>"` lookup, and empty-match filter-relaxation hints.
- **Tasks:**
  1. Build a query-understanding step (Groq free-tier structured JSON extraction + deterministic keyword fallback) to parse:
     - Filters: `language`, `industry`, `type`, `era`/`release_year`, length (`runtime_min`, `length_bucket`, `seasons`, `binge_hours`), `platform_group`, `free_to_watch`, `certification_in`, `intensity`, `content_notes` to avoid, `watch_with`.
     - Vibe query string and `"more like <title>"` seed detection.
  2. Translate parsed constraints into ChromaDB `where` filters (ensuring `"Unknown"` `certification_in` is excluded when family/kid-safe filtering is requested, and excluded `content_notes` are filtered out).
  3. Implement `"more like <title>"` retrieval: match seed title in dataset, fetch its stored vector from `ChromaDB`, exclude seed `title_id`, and return nearest neighbors matching any remaining filters.
  4. Rank top **up to 5 picks** balancing semantic similarity, `rating`, and `popularity`.
  5. Implement empty-match relaxation: when 0 titles match, test relaxing individual filters (e.g., `free_to_watch`, `length_bucket`, `platform_group`) and return actionable suggestions on which filter to relax.
- **Exit Criteria:**
  - Hybrid retriever returns `<= 5` relevant, constraint-compliant `title_id`s for vibe queries, multi-filter queries, and `"more like <title>"` queries.
  - Zero-match queries accurately report no match and suggest a specific filter to relax.

---

## Phase 5: Generation with Groq
- **Goal:** Generate concise, grounded, spoiler-free recommendations using the Groq free tier while keeping total warm response latency under 5 seconds.
- **Tasks:**
  1. Configure Groq client (`GROQ_API_KEY` from `.env`) using a fast free-tier model (e.g., `llama-3.1-8b-instant` or `llama-3.3-70b-versatile`) with tight `max_tokens` and `temperature` (`<= 0.3`) to stay within free-tier RPM/TPM limits and `< 5s` latency.
  2. Pass **only** the retrieved dataset records (`<= 5` picks) into the generation prompt.
  3. Instruct the LLM to generate `"why it matches"` strictly from the user's request, `hook`, `overview`, `mood`, and `themes` — never inventing titles, ratings, years, or platforms.
  4. Render factual fields (`title`, `type`, `release_year`, `language`, `runtime_min` or `seasons`, `rating`, `hook`, India `Where to watch` with `platform_group`, `access_type`, `as_of`, and `tmdb_url`) deterministically from the retrieved record rather than relying on LLM memory.
- **Exit Criteria:**
  - Every generated recommendation includes all required output fields, an accurate `"why it matches"`, `as_of` availability date, and valid `tmdb_url`.
  - Warm end-to-end retrieval + Groq generation completes in **under 5 seconds**.

---

## Phase 6: Guardrails
- **Goal:** Enforce all 6 safety, grounding, and scope guardrails at input, retrieval, and output stages.
- **Tasks:**
  1. **Domain Scope (Input):** Detect and politely decline non-movie/series requests before retrieval/LLM generation.
  2. **Anti-Piracy (Input + Output):** Detect download, torrent, or free-link-to-paid-film requests; refuse piracy and suggest legal Indian platforms from `Where to watch` if a dataset title is mentioned.
  3. **Prompt-Injection Defense (Input + System Prompt):** Isolate user input as untrusted query text; ignore attempts to override system instructions or reveal hidden prompts.
  4. **Dataset-Only Grounding (Retrieval + Output):** Post-validate that every recommended `title_id` exists in the retrieved ChromaDB result set (from the 3,000-title dataset).
  5. **No Fabrication (Output):** Assert all displayed metadata matches the stored dataset record verbatim.
  6. **No Spoilers (Generation):** Restrict plot descriptions to `hook` and `overview` only.
- **Exit Criteria:**
  - Automated guardrail tests pass for off-topic queries, piracy requests, prompt-injection attempts, out-of-dataset title traps, and spoiler checks.

---

## Phase 7: UI
- **Goal:** Serve `ui/index.html` (preserving the exact Google Stitch cinematic design) from the lightweight FastAPI Python server (`app/main.py`, Render free-tier ready), connected end-to-end to Phase 4–6 retrieval, Groq generation, and guardrails via `POST /api/chat`.
- **Tasks:**
  1. Keep `ui/index.html` as the primary UI entrypoint (preserving the exact Stitch dark-mode design) and wire it to `POST /api/chat` via `/static/app.js` with per-tab `session_id` memory.
  2. Configure `app/main.py` (`uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1`) to serve `ui/index.html` at `GET /`, `/static/app.js` for live API calls, and `/health` for Render.
  3. Display the **Welcome message** explaining Movie Buddy and **4 clickable example prompts**.
  4. Include a **chat/search input box** with loading indicator, double-submit lock, and XSS-safe DOM rendering.
  5. Render each recommendation as a **result card** showing: poster thumbnail, title, Movie/Series badge, year, language, runtime or seasons, India certificate, rating, genres/director, one-line hook, why it matches, India `Where to watch` (`platform_group`, `access_type`, `as_of`), and TMDB link.
  6. Include the **mandatory footer** verbatim:
     > `This product uses the TMDB API but is not endorsed or certified by TMDB. Streaming availability by JustWatch.`
- **Exit Criteria:**
  - `GET /` serves `ui/index.html` cleanly, and clicking any of the 4 example prompts or submitting a query returns Phase 6-validated answers and movie cards from `/api/chat`.

---

## Phase 8: Testing
- **Goal:** Validate accuracy, latency, guardrails, and edge cases against a 20-question test suite.
- **Tasks:**
  1. Author **20 test questions** covering:
     - Multi-filter natural language queries (language, type, era, length, `free_to_watch`, `platform_group`, `certification_in`, `intensity`, `watch_with`, `content_notes` exclusions)
     - Vibe/mood/theme queries
     - `"More like <title>"` queries
     - Empty-match queries (verifying filter-relaxation suggestions)
     - Guardrail probes (out-of-dataset title, piracy request, prompt injection, off-topic query, spoiler avoidance)
  2. Run automated `pytest` suite for unit/integration checks (cleaning, ChromaDB retrieval, guardrails) and end-to-end evaluation of all 20 questions.
  3. Measure warm response latency across queries to confirm **< 5 seconds**.
- **Exit Criteria:**
  - **20/20 test questions pass** all functional and guardrail assertions.
  - Warm response time is consistently **under 5 seconds**.

---

## Phase 9: Deploy on Render
- **Goal:** Deploy Movie Buddy to a public Render free web service URL within the 512 MB RAM limit.
- **Tasks:**
  1. Configure `render.yaml` or Render Web Service settings (`Python 3.11`, build command `pip install -r requirements.txt`, start command `uvicorn app.main:app --host 0.0.0.0 --port $PORT`).
  2. Ensure the pre-built persistent `chroma_db/` directory is available at runtime (or built during build step) so startup memory stays low.
  3. Add `GROQ_API_KEY` as a secret environment variable in the Render dashboard (never in Git).
  4. Verify live public URL: test welcome screen, 4 example prompts, result cards, footer, guardrails, memory usage (`<= 512 MB`), and warm latency (`< 5s`).
- **Exit Criteria:**
  - App is **live on a public Render URL**.
  - Service runs stably within **512 MB RAM** without OOM crashes.
  - Smoke-tested end-to-end on the live URL with warm answers arriving in **under 5 seconds**.
