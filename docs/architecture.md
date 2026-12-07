# System Architecture: Movie Buddy

Movie Buddy is a Retrieval-Augmented Generation (RAG) chatbot for India that recommends movies and series by vibe from a fixed dataset of **3,000 titles** ([problemStatement.md](file:///c:/Users/Srinivas/OneDrive/Desktop/moviebuddy/docs/problemStatement.md)).

To stay within **Render's 512 MB RAM free tier** and deliver **under 5-second warm responses** using only **free tools**, the system is split into two distinct pipelines:

1. **Offline Ingestion Pipeline** — Cleans, joins, embeds (`BAAI/bge-small-en-v1.5` via FastEmbed ONNX), and persists the 3,000-title knowledge base into a local `ChromaDB` directory.
2. **Online Retrieval & Generation Pipeline** — Runs inside the lightweight Python 3.11 web service, applying guardrails, hybrid metadata + vector retrieval, and grounded generation via the Groq free tier.

---

## 1. High-Level System Overview

```mermaid
flowchart LR
    subgraph OFFLINE["Offline Ingestion (Build Time)"]
        XLSX["dataset/movie_buddy_starter_3000.xlsx<br/>Titles (3,000) + Where to watch (8,886)"]
        CLEAN["Clean, Normalize & Join<br/>on title_id"]
        EMBED["FastEmbed ONNX<br/>BAAI/bge-small-en-v1.5"]
        CHROMA_WRITE["Local Persistent<br/>ChromaDB"]
        XLSX --> CLEAN --> EMBED --> CHROMA_WRITE
    end

    subgraph ONLINE["Online Retrieval (Request Time < 5s)"]
        USER["User Chat UI<br/>Welcome + 4 Prompts + Cards"]
        GUARD_IN["Input Guardrails<br/>Scope, Anti-Piracy, Injection"]
        PARSE["Query & Filter<br/>Understanding"]
        CHROMA_READ["ChromaDB Hybrid Search<br/>Metadata Filters + Vector"]
        GROQ["Groq Free Tier LLM<br/>Grounded Picks & Reasons"]
        GUARD_OUT["Output Validator<br/>Dataset-Only & No Spoilers"]
        USER --> GUARD_IN --> PARSE --> CHROMA_READ --> GROQ --> GUARD_OUT --> USER
    end

    CHROMA_WRITE -. "Persisted Vector Store<br/>Loaded at Startup" .-> CHROMA_READ
```

---

## 2. Offline Ingestion Pipeline

Offline ingestion runs once (locally or during the build step) so the production web server never spends RAM or startup time parsing Excel files or computing 3,000 embeddings.

### 2.1 Ingestion Flow

```mermaid
flowchart TD
    A["Load Excel Workbook<br/>dataset/movie_buddy_starter_3000.xlsx"] --> B["Read Titles Sheet<br/>3,000 rows, 39 columns"]
    A --> C["Read Where to watch Sheet<br/>8,886 rows, 7 columns"]

    B --> D["Normalize Titles<br/>Empty certification_in -> Unknown<br/>Trim UA / U/A variants<br/>0/1 -> bool for free_to_watch, has_plot<br/>Handle 285 empty length_bucket rows"]

    C --> E["Normalize Where to watch<br/>Filter region == IN<br/>Use platform_group for clean names<br/>Keep access_type & as_of date"]

    D --> F["Join & Aggregate on title_id<br/>Attach India watch options & as_of"]
    E --> F

    F --> G["Build Vector Document & Metadata<br/>Document: search_text<br/>Metadata: filterable fields + display JSON"]

    G --> H["Embed with FastEmbed (ONNX)<br/>Model: BAAI/bge-small-en-v1.5<br/>No PyTorch / No sentence-transformers"]

    H --> I["Persist to Local ChromaDB<br/>Collection: movie_buddy_titles"]
```

### 2.2 Ingestion Responsibilities & Data Mapping
| Stage | Input | Output / Action | Key Rules |
| :--- | :--- | :--- | :--- |
| **Load** | `dataset/movie_buddy_starter_3000.xlsx` | In-memory tables for `Titles` and `Where to watch` | Only data source; no external scraping or APIs |
| **Clean `Titles`** | 3,000 rows | Normalized fields | Empty `certification_in` (1,226 rows) becomes `"Unknown"` (never assumed safe/unsafe); normalize `'UA '` and `'U/A'`; convert `free_to_watch` and `has_plot` (`0`/`1`) to booleans |
| **Clean `Where to watch`** | 8,886 rows | Grouped per `title_id` | Filter `region == "IN"`; use `platform_group` (not raw `platform`); retain `access_type` (`Subscription`, `Free`, `Free with ads`, `Rent`, `Buy`) and `as_of` |
| **Chunking / Doc Prep** | Joined title record | 1 document per `title_id` | Each title is already a self-contained semantic unit; embed `search_text` directly (no arbitrary text splitting) |
| **Embed & Store** | `search_text` + metadata | Persistent `ChromaDB` collection | Use `FastEmbed` (`BAAI/bge-small-en-v1.5`, ONNX) and store filterable fields (`type`, `language`, `industry`, `era`, `release_year`, `runtime_min`, `length_bucket`, `seasons`, `binge_hours`, `certification_in`, `intensity`, `free_to_watch`, `watch_with`, `content_notes`, `platform_group` list/flags, `rating`) |

---

## 3. Online Retrieval & Generation Pipeline

Online retrieval handles each user message in **under 5 seconds** (once warm) while enforcing all dataset, safety, and formatting guardrails.

### 3.1 Request Flow

```mermaid
flowchart TD
    Q["User Message"] --> G1{"Input Guardrails<br/>Off-topic? Piracy?<br/>Prompt Injection?"}

    G1 -- "Off-topic" --> R1["Politely decline:<br/>Movies & series only"]
    G1 -- "Piracy request" --> R2["Refuse piracy;<br/>offer legal Indian platforms"]
    G1 -- "Injection attempt" --> R3["Ignore rule-override;<br/>proceed safely or refuse"]

    G1 -- "Valid movie/series query" --> P["Extract Intent & Filters<br/>(Groq LLM / Structured Parser)<br/>type, language, era, length,<br/>platform_group, free_to_watch,<br/>cert, intensity, avoid notes, watch_with"]

    P --> M{"Is query<br/>'more like title'?"}

    M -- "Yes" --> ML["Lookup seed title in ChromaDB<br/>Fetch its embedding & metadata<br/>Exclude seed title_id"]
    M -- "No" --> VS["Embed vibe query via FastEmbed<br/>BAAI/bge-small-en-v1.5"]

    ML --> RET["ChromaDB Hybrid Query<br/>Cosine similarity + Metadata filters"]
    VS --> RET

    RET --> CHK{"Any matches<br/>found?"}

    CHK -- "0 matches" --> RELAX["Empty-Match Handler<br/>Identify strictest filter(s)<br/>Suggest which filter to relax"]
    CHK -- "1 to 5+ matches" --> RANK["Select Top <= 5 Picks<br/>Rank by semantic match + rating/popularity"]

    RANK --> GEN["Groq Free Tier LLM<br/>Generate 'why it matches'<br/>Strictly from hook + overview"]

    GEN --> G2["Output Guardrail Check<br/>Verify all title_ids in retrieved set<br/>No spoilers, no invented fields,<br/>include as_of & tmdb_url"]

    G2 --> UI["Render Result Cards<br/>+ TMDB & JustWatch Footer"]
```

### 3.2 End-to-End Sequence & Latency Budget

```mermaid
sequenceDiagram
    actor U as "User"
    participant UI as "Web UI"
    participant GRD as "Guardrails"
    participant EMB as "FastEmbed (ONNX)"
    participant VDB as "ChromaDB (Local)"
    participant LLM as "Groq Free Tier"

    U->>UI: "Submits vibe + filter query"
    UI->>GRD: "Check scope, piracy, injection"
    GRD-->>UI: "Pass"
    UI->>LLM: "Extract structured filters + vibe"
    LLM-->>UI: "JSON filters + semantic query"
    UI->>EMB: "Embed vibe query (or lookup seed title)"
    EMB-->>UI: "384-dim vector"
    UI->>VDB: "Hybrid query (where filters + top-k)"
    VDB-->>UI: "Up to 5 grounded title records"
    UI->>LLM: "Generate 'why it matches' from hook + overview"
    LLM-->>UI: "Formatted recommendation copy"
    UI->>GRD: "Verify title_ids, no spoilers, as_of present"
    GRD-->>UI: "Validated picks"
    UI-->>U: "Display <= 5 cards + TMDB/JustWatch footer"
```

### 3.3 Retrieval Details
- **Hybrid Filtering:** Structured constraints (`language`, `type`, `era`, `release_year`, `runtime_min`, `length_bucket`, `seasons`, `free_to_watch`, `certification_in`, `intensity`, `watch_with`, `platform_group`, and exclusions from `content_notes`) are translated into ChromaDB `where` filters so invalid titles are never surfaced.
- **Safety on `certification_in`:** Because 1,226 titles have `Unknown` certification, queries asking for family-safe or kid-friendly picks must **exclude** `A` and `Unknown` rather than treating `Unknown` as safe.
- **Content Avoidance (`content_notes`):** If the user asks to avoid violence, gore, sexual content, drugs, suicide/self-harm, or strong language, matching tags in `content_notes` are excluded before ranking.
- **`"More like <title>"` Mode:** Resolves `<title>` against `title` / `original_title` in the dataset, retrieves its stored embedding from ChromaDB, and queries nearest neighbors with any additional user filters applied (excluding the seed `title_id` itself).
- **Empty-Match Relaxation:** When strict `where` filters yield 0 results, the retriever runs a lightweight relaxation check (e.g., dropping `free_to_watch`, widening `length_bucket`, or broadening `platform_group`) to tell the user *which* filter to relax.

---

## 4. Guardrails Architecture

| Guardrail | Stage | Enforcement Mechanism |
| :--- | :--- | :--- |
| **Dataset-Only Grounding** | Retrieval + Output | Only `title_id`s returned by ChromaDB from the 3,000-title store can appear in the response; post-generation validator rejects any ungrounded title. |
| **No Fabrication** | Generation + Output | Numeric and factual fields (`title`, `type`, `release_year`, `language`, `runtime_min`/`seasons`, `rating`, `platform_group`, `access_type`, `as_of`, `tmdb_url`) are rendered directly from the stored dataset record, not free-generated by the LLM. |
| **Anti-Piracy** | Input + Output | Pre-retrieval classifier/rules detect torrent/download/free-link-to-paid-film requests, refuse them, and surface legal `Where to watch` options if a title is named. |
| **No Spoilers** | Generation | LLM prompt is restricted to `hook` and `overview` fields only; no plot twists or endings. |
| **Prompt-Injection Defense** | Input + Generation | System prompt isolates user input as untrusted query data; instructions attempting to override rules are ignored. |
| **Domain Scope** | Input | Off-topic queries (non-movie/series) are declined before hitting retrieval or generation. |

---

## 5. UI & Deployment Architecture (Render Free Tier)

### 5.1 UI Components
- **Welcome Message** & **4 Example Prompts** (one-click starter queries).
- **Chat Box** for natural-language requests.
- **Result Cards** (up to 5 picks), each displaying: `title`, `type` (Movie/Series), `release_year`, `language`, `runtime_min` or `seasons`, `rating`, `hook`, `"why it matches"`, India `Where to watch` (`platform_group`, `access_type`, `as_of`), and `tmdb_url`.
- **Mandatory Footer:**
  > `This product uses the TMDB API but is not endorsed or certified by TMDB. Streaming availability by JustWatch.`

### 5.2 Render 512 MB RAM & Free-Tier Constraints
- **Python 3.11** lightweight web backend (e.g., FastAPI + minimal HTML/JS or Jinja templates, avoiding heavy frontend/ML frameworks).
- **ONNX Embeddings Only:** `FastEmbed` with `BAAI/bge-small-en-v1.5` runs via `onnxruntime` (~130 MB model footprint), avoiding PyTorch and `sentence-transformers` which would exceed 512 MB RAM.
- **Pre-built Persistent ChromaDB:** Vector index is built offline and loaded from disk at startup to keep cold-start memory low and warm queries under 5 seconds.
- **Secrets Management:** `GROQ_API_KEY` stored in `.env` locally and Render environment variables in production; never committed to Git.
