# Howler Scraper

Event scraper that extracts events from [Howler](https://www.howler.co.za) and inserts them into the Envibe MongoDB database. Includes a Streamlit dashboard for interactive scraping, duplicate review, and image cleanup.

## Architecture

```
howler-scraper/
├── main.py                 # CLI entry point
├── dashboard/app.py        # Streamlit web dashboard
├── scraper/
│   ├── client.py           # HTTP client with retry + rate limiting
│   ├── parser.py           # HTML/JSON-LD event parsing
│   ├── mapper.py           # Howler → Envibe event schema mapping
│   ├── geocoder.py         # Google Maps geocoding with MongoDB cache
│   ├── store.py            # MongoDB operations (events, reviews, runs)
│   ├── pipeline.py         # Scrape orchestration
│   ├── uploader.py         # GCS image upload
│   ├── cleanup.py          # Orphaned GCS image cleanup
│   └── config.py           # Environment configuration
└── tests/                  # Unit tests
```

## How It Works

1. **Discovery** — Paginates through Howler category listing pages to collect event URLs
2. **Parsing** — Fetches each event page and extracts structured data from JSON-LD (`@type: Event`)
3. **Geocoding** — Resolves event addresses to lat/lon via Google Maps API (cached in MongoDB)
4. **Image Upload** — Downloads event images and uploads to Google Cloud Storage
5. **Mapping** — Transforms Howler data into the Envibe event schema (dates, ticket categories, artists, etc.)
6. **Deduplication** — Checks for existing events by URL or name+date match; duplicates go to a review queue
7. **Storage** — Inserts new events into MongoDB, logs run history

## Setup

### Prerequisites

- Python 3.12+
- MongoDB instance
- Google Maps API key (for geocoding)
- GCS service account JSON (for image upload, optional)

### Installation

```bash
# Create virtual environment
python -m venv .venv
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Copy and configure environment
cp .env.example .env
# Edit .env with your credentials
```

### Environment Variables

| Variable | Description | Default |
|---|---|---|
| `MONGODB_CONNECTION_STRING` | MongoDB connection URI | `mongodb://localhost:27018/...` |
| `MONGODB_DATABASE_NAME` | Database name | `Envibe-prod` |
| `GOOGLE_MAPS_API_KEY` | Google Maps geocoding API key | — |
| `SCRAPE_DELAY_SECONDS` | Delay between HTTP requests | `1` |
| `USER_AGENT` | HTTP User-Agent header | `EnvibeHowlerScraper/1.0` |
| `GCS_SERVICE_ACCOUNT_PATH` | Path to GCS service account JSON | `./ziwava-service-account.json` |
| `GCS_BUCKET_NAME` | GCS bucket for event images | `envibe` |
| `ENABLE_IMAGE_UPLOAD` | Enable/disable GCS image upload | `true` |

## Usage

### CLI

```bash
# Scrape all categories
python main.py

# Scrape a specific category
python main.py --category festivals
python main.py --category music

# Dry run (no database writes)
python main.py --dry-run
```

### Streamlit Dashboard

```bash
streamlit run dashboard/app.py
```

The dashboard provides:

- **Scrape** — Start/pause/resume scraping with live progress, counters, and console log
- **Duplicate Review** — Side-by-side comparison of new vs existing events; approve, skip, or update
- **History** — View past scrape runs with statistics
- **Image Cleanup** — Scan GCS for orphaned images not referenced by any event and delete them

### Docker

```bash
# Run the dashboard (default)
docker compose up

# Run CLI scrape
docker compose run scraper python main.py --category all
```

## Testing

```bash
pip install -r requirements-dev.txt
pytest
```

## Scraped Categories

| Category | Howler ID |
|---|---|
| Festivals | 51 |
| Music | 17 |
