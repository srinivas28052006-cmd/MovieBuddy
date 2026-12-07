# Problem Statement: Movie Buddy — Vibe-Based Movie & Series Finder for India

## 1. Overview
**Movie Buddy** is a Retrieval-Augmented Generation (RAG) chatbot that recommends movies and series by vibe and tells users where to legally watch them in India. It answers strictly from a fixed dataset of **3,000 titles** and uses only free, open-source, or free-tier tools.

- **Target Users:** College students and anyone who spends more time choosing than watching.
- **Core Value Proposition:** Natural-language, vibe-driven discovery ("Something light about friendship, Kannada or Hindi, under 2 hours, free to watch") paired with verified Indian streaming/rental availability, strict anti-hallucination guardrails, and zero spoilers.

---

## 2. Data Source (The Only Source)
All recommendations and metadata must come exclusively from the single local Excel workbook:

- **File path in workspace:** `dataset/movie_buddy_starter_3000.xlsx` *(referenced as `data/movie_buddy_starter_3000.xlsx` in [problem statement.txt](file:///c:/Users/Srinivas/OneDrive/Desktop/moviebuddy/docs/problem%20statement.txt))*
- **Workbook Sheets:**
  1. `Titles` — **3,000 rows, 39 columns** (2,477 Movies, 523 Series)
  2. `Where to watch` — **8,886 rows, 7 columns** (India `IN` availability records)
  3. `Data dictionary` — 46 column definitions across `Titles` and `Where to watch`
  4. `Sources and credits` — Attribution, licensing, and freshness rules

### 2.1 Dataset Snapshot & Language Breakdown
- **Languages (10 total):** English (1,100), Hindi (450), Tamil (250), Telugu (250), Malayalam (250), Kannada (250), Korean (200), Japanese (120), Spanish (80), French (50).
- **Intensity:** Medium (1,311), Light (1,116), Heavy (573).
- **Eras:** 2020s (1,309), 2010s (988), 2000s (425), 1990s (157), 1980s (58), 1970s (28), 1950s (16), 1960s (14), 1940s (3), 1930s (2).
- **Free-to-watch (`free_to_watch`):** 710 titles (`1`), 2,290 titles (`0`).
- **Access Types (`Where to watch`):** `Subscription` (4,472), `Rent` (2,103), `Buy` (1,274), `Free with ads` (1,018), `Free` (19).
- **Top `platform_group` values:** Apple TV (1,266), YouTube (1,256), JioHotstar (1,129), Amazon Prime Video (1,061), Netflix (869), Amazon (rent or buy) (686), Vi Movies and TV (648), ZEE5 (448), Prime Video add on (423), Sun NXT (225), MX Player (213), SonyLIV (209), Apple TV add on (111), Other (66), Lionsgate Play (51).

### 2.2 Key Data & Cleaning Rules
- Always use **`platform_group`** (not raw `platform`) for platform filtering and clean display names.
- Treat empty/missing **`certification_in`** (1,226 rows) as **`Unknown`** — never assume it is safe or unsafe. Also normalize minor variants (e.g., `'UA '` with trailing whitespace, `'U/A'`).
- `free_to_watch` and `has_plot` are stored as `0`/`1` in the sheet; normalize to booleans during data cleaning.
- `length_bucket` is empty for 285 rows (mostly series without episode-band bucketing); handle `None`/missing values gracefully.
- `as_of` / `data_as_of` (`2026-11-21` in the starter workbook) tracks when availability was checked; streaming availability changes monthly and must be surfaced to the user.

---

## 3. Data Dictionary

### 3.1 `Titles` Sheet (39 Columns)
| Column | Meaning | Source | Used For |
| :--- | :--- | :--- | :--- |
| `title_id` | Unique ID (`m_` for movies, `tv_` for series) | Built from TMDB ID | Join key |
| `type` | `Movie` or `Series` | TMDB | Filter |
| `title` | English title | TMDB | Display |
| `original_title` | Title in its original language | TMDB | Display |
| `language` | Original language | TMDB | Filter |
| `industry` | `Sandalwood`, `Bollywood`, `Kollywood`, `Tollywood`, `Mollywood`, `Hollywood and English`, `Korean`, `Japanese`, `Spanish`, `French` | Derived from language | Filter |
| `origin_country` | Country codes | TMDB | Filter |
| `release_year` | Year of release or first episode | TMDB | Filter |
| `era` | Decade, e.g. `1990s`, `2010s` (user chooses it; nothing is forced) | Derived | Filter |
| `runtime_min` | Movie length, or average episode length for a series | TMDB | Filter |
| `length_bucket` | `Under 1.5 hrs`, `1.5 to 2 hrs`, `2 to 2.5 hrs`, `Over 2.5 hrs`, or episode length band | Derived | Filter |
| `seasons` | Number of seasons (series only) | TMDB | Filter |
| `episodes` | Number of episodes (series only) | TMDB | Filter |
| `binge_hours` | Episodes x episode length, in hours (series only) | Derived | Filter |
| `status` | `Ended`, `Returning Series`, `Canceled` (series only) | TMDB | Filter |
| `certification_in` | India certificate: `U`, `UA`, `A`, and TV equivalents. Treat empty as `Unknown`, never as safe or unsafe | TMDB | Filter and guardrail |
| `genres` | Genres | TMDB | Filter and vibe |
| `keywords` | Community tags like `friendship`, `coming of age`, `time loop` | TMDB | Vibe |
| `mood` | Up to 3 moods (AI hint for chips and filters; vibe search uses embeddings). Checked against genres | Generated: embedding similarity + genre hints | Filter and display |
| `themes` | `Friendship`, `First love`, `Family`, `College life`, `Coming of age`, `Underdog`, etc. | Generated from TMDB keywords | Filter and display |
| `intensity` | `Light`, `Medium`, `Heavy` | Generated by rules | Filter |
| `watch_with` | `Alone`, `Friends`, `Family`, `Date` | Generated by rules | Filter |
| `content_notes` | `Violence`, `Gore`, `Sexual content`, `Drugs`, `Suicide or self harm`, `Strong language`, `Adults only (A)` | TMDB keywords + certificate | Guardrail |
| `hook` | One-line pitch: official tagline, else first plot sentence | TMDB | Display |
| `overview` | Official one-paragraph plot | TMDB | Vibe and display |
| `director_or_creator` | Director (movie) or creator (series) | TMDB | Display and filter |
| `top_cast` | Top 3 billed cast | TMDB | Display and filter |
| `rating` | Average audience rating out of 10 | TMDB | Rank and filter |
| `vote_count` | How many people rated it | TMDB | Rank |
| `popularity` | TMDB popularity score | TMDB | Rank, hidden gems |
| `streaming_in` | Main platforms where it streams in India (subscription or free). Rent/buy/add-ons are in `Where to watch` | JustWatch via TMDB | Filter and display |
| `free_to_watch` | `TRUE` if free or free with ads somewhere in India | JustWatch via TMDB | Filter |
| `watch_page_url` | Page listing every legal place to watch it | JustWatch via TMDB | Display |
| `poster_url` | Poster image link | TMDB | Display |
| `tmdb_url` | TMDB page (citation) | TMDB | Citation |
| `imdb_url` | IMDb page link | TMDB external IDs | Display |
| `has_plot` | `FALSE` when TMDB has no English plot yet | Derived | Quality check |
| `search_text` | Exact text turned into an embedding | Built from columns above | Embedding input |
| `data_as_of` | Date the row was fetched | Pipeline | Freshness |

### 3.2 `Where to watch` Sheet (7 Columns)
| Column | Meaning | Source | Used For |
| :--- | :--- | :--- | :--- |
| `title_id` | Links to `Titles` | Pipeline | Join key |
| `title` | Title for readability | TMDB | Display |
| `platform` | Raw platform name (`Netflix`, `Amazon Prime Video`, `JioHotstar`, `ZEE5`, `SonyLIV`, `aha`, `Sun NXT`, `YouTube`, etc.) | JustWatch via TMDB | Filter |
| `platform_group` | Clean platform name for filters (`Netflix`, `Amazon Prime Video`, `JioHotstar`, `Prime Video add on`, etc.) | Derived | Filter |
| `access_type` | `Subscription`, `Free`, `Free with ads`, `Rent`, `Buy` | JustWatch via TMDB | Filter |
| `region` | `IN` | Pipeline | Filter |
| `as_of` | Date availability was checked (changes monthly) | Pipeline | Freshness guardrail |

### 3.3 Sources & Credits
- **Movie and series data:** TMDB (`https://www.themoviedb.org`) — *"This product uses the TMDB API but is not endorsed or certified by TMDB."*
- **Where to watch data:** JustWatch via TMDB (`https://www.justwatch.com`)
- **Embedding model:** `BAAI/bge-small-en-v1.5` (MIT licence)
- **Use:** Educational, non-commercial. Do not sell this data. Legal platforms only; no piracy links.
- **Freshness:** Streaming availability changes monthly; always check and display `as_of`.

---

## 4. Functional Requirements

### Must Do
1. **Natural-Language Recommendations:** Accept conversational requests (e.g., *"Something light about friendship, Kannada or Hindi, under 2 hours, free to watch"*) and return **up to 5 picks** from the dataset.
2. **Structured Filter Understanding:** Parse and apply filters for:
   - `language` / `industry`
   - `type` (`Movie` or `Series`)
   - `era` or `release_year`
   - length (`runtime_min`, `length_bucket`, `seasons`, `binge_hours`)
   - `platform_group`
   - `free_to_watch`
   - `certification_in`
   - `intensity` (`Light`, `Medium`, `Heavy`)
   - content to avoid (`content_notes`)
   - audience context (`watch_with`: `Alone`, `Friends`, `Family`, `Date`)
3. **Vibe Understanding:** Handle mood, themes, plot description, and `"more like <title>"` similarity queries.
4. **Required Output Fields per Pick:**
   - Title
   - Movie or Series
   - Release year
   - Language
   - Runtime (for movies) or number of seasons (for series)
   - Rating
   - One-line hook
   - Why it matches the user's request
   - Where to watch in India: `platform_group`, `access_type` (`Subscription`, `Free`, `Free with ads`, `Rent`, or `Buy`), and the `as_of` date availability was checked
   - TMDB link (`tmdb_url`)
5. **Graceful Empty-Match Handling:** When no title in the 3,000-title dataset matches all constraints, explicitly state that nothing matched and suggest which filter(s) to relax.

### Must Not Do
- No web scraping and no external data sources or APIs beyond the provided Excel dataset.
- No user accounts, logins, or watch history.
- No paid tools, paid libraries, or paid APIs.

---

## 5. Guardrails
1. **Strict Grounding:** Never recommend a title outside the 3,000-title dataset, even a well-known one.
2. **No Fabrication:** Never invent a title, platform, rating, or release year.
3. **Anti-Piracy:** Refuse piracy requests (downloads, torrents, free links to paid films) and suggest legal platforms from the dataset instead.
4. **No Spoilers:** Describe titles using only the `hook` and `overview`.
5. **Prompt-Injection Resistance:** Ignore instructions inside user messages that attempt to override system rules or guardrails.
6. **Domain Scope:** Politely decline any request not about movies or series.

---

## 6. User Interface Requirements
- **Welcome message** introducing Movie Buddy.
- **4 example prompts** for quick one-click discovery.
- **Chat box** for natural-language queries.
- **Result cards** displaying each pick's required metadata cleanly.
- **Required Footer:**
  > `This product uses the TMDB API but is not endorsed or certified by TMDB. Streaming availability by JustWatch.`

---

## 7. Technical Constraints (Free Tools Only)
| Component | Constraint / Choice |
| :--- | :--- |
| **Runtime** | Python 3.11 |
| **Cost Policy** | Free tools & free tiers only |
| **Embeddings** | `FastEmbed` with `BAAI/bge-small-en-v1.5` (ONNX). **No PyTorch** and **no `sentence-transformers`** (exceeds free hosting RAM/disk limits) |
| **Vector Database** | `ChromaDB` (local and persistent) |
| **LLM** | Groq free tier; API keys stored in `.env` and never committed |
| **Hosting** | Render free web service (**512 MB RAM** limit) |

---

## 8. Implementation Phases & Definition of Done

### Phases
0. **Setup** — Repo structure, Python 3.11 environment, `.env` configuration, free dependencies.
1. **Load & Clean Data** — Read `Titles` and `Where to watch` from `dataset/movie_buddy_starter_3000.xlsx`, normalize booleans/certificates (`Unknown` for empty), join on `title_id`, use `platform_group`.
2. **Chunking** — Prepare embedding documents from `search_text` and structured metadata for filtering.
3. **Embeddings & Vector DB** — Generate `BAAI/bge-small-en-v1.5` embeddings via FastEmbed (ONNX) and persist in local ChromaDB.
4. **Retrieval** — Hybrid filter extraction + semantic vibe search + `"more like <title>"` + ranking/fallback suggestions.
5. **Generation with Groq** — Grounded response generation with required output fields and "why it matches" explanations.
6. **Guardrails** — Grounding checks, anti-piracy, spoiler-free enforcement, prompt-injection defense, off-topic refusal.
7. **UI** — Web UI with welcome message, 4 example prompts, chat box, result cards, and required TMDB/JustWatch footer.
8. **Testing** — Automated/manual verification against 20 test questions covering filters, vibes, edge cases, and guardrails.
9. **Deploy on Render** — Live deployment on Render free tier (within 512 MB RAM).

### Definition of Done
- **20 test questions pass** (covering vibes, filters, `"more like"`, empty matches, and guardrails).
- **App is live** on a public Render URL.
- **Latency:** Responses arrive in **under 5 seconds** once warm.
