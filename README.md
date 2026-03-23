# Sports Aggregator

Fantasy sports projections and betting odds aggregator for **NFL, MLB, and NHL**.

- Collects expert projections from **free** (FantasyPros, Rotowire) and **premium** (Establish the Run, 4for4, FantasyLabs, DobberHockey, RotoGrinders) sources
- Aggregates betting lines from 40+ sportsbooks via [The Odds API](https://the-odds-api.com/)
- Exports data to formatted **Excel spreadsheets**
- Includes a **mobile PWA** — install to your phone's home screen and run the scraper from anywhere
- Auto-scheduled data refresh (every 60 min for odds, every 6 hrs for projections)
- Deploy to **Render.com free tier** for 24/7 cloud hosting

---

## Quick Start (Local)

### 1. Install dependencies

```bash
pip install -r requirements.txt
playwright install chromium
```

### 2. Configure environment

```bash
cp .env.example .env
```

Edit `.env` and fill in:
- `THE_ODDS_API_KEY` — get a free key at [the-odds-api.com](https://the-odds-api.com/)
- Any premium fantasy site credentials you have (leave blank to skip that scraper)

### 3. Run

```bash
python main.py
```

Open **http://localhost:8000** in your browser — or visit from your phone on the same Wi-Fi.

---

## Mobile App Installation

**iOS (Safari):**
1. Open the app URL in Safari
2. Tap the Share icon (box with arrow) → **Add to Home Screen** → **Add**
3. The app launches fullscreen from your home screen

**Android (Chrome):**
1. Open the app URL in Chrome
2. Tap the menu (⋮) → **Add to Home screen**, or tap the install prompt in the address bar

---

## Cloud Deployment (Render.com)

Deploy for free so the scraper runs 24/7 without your laptop:

1. Push this repo to GitHub
2. Go to [render.com](https://render.com) → New → Web Service → connect your repo
3. Render auto-detects `render.yaml` — click **Deploy**
4. In the Render dashboard, set your environment variables (API key + credentials)
5. Visit your Render URL on your phone and install the PWA

> **Free tier note:** The service sleeps after 15 min of inactivity. The first request after sleep takes ~30s to wake up. Upgrade to the $7/month plan for always-on.

---

## Manual Commands

```bash
# Fetch betting odds only
python main.py fetch-odds

# Fetch all projections only
python main.py fetch-projections

# Export to Excel (outputs to ./exports/)
python main.py export

# Start server without auto-scheduler
python main.py --no-scheduler
```

---

## API Reference

Swagger UI: **http://localhost:8000/api/docs**

| Endpoint | Description |
|---|---|
| `GET /api/health` | Last run times and job status |
| `GET /api/projections?sport=nfl&position=QB&source=fantasypros` | Query projections |
| `GET /api/odds?sport=nfl&market=h2h&bookmaker=draftkings` | Query odds lines |
| `GET /api/games?sport=nfl` | List upcoming games |
| `POST /api/jobs/run?type=all` | Trigger manual scrape |
| `GET /api/export` | Download latest Excel file |

---

## Data Sources

### Free (no credentials needed)
| Source | Sports | Data |
|---|---|---|
| **FantasyPros** | NFL, MLB, NHL | Consensus expert projections |
| **Rotowire** | NFL, MLB, NHL | Daily/weekly projections |

### Betting Odds
| Source | Sports | Books |
|---|---|---|
| **The Odds API** | NFL, MLB, NHL | DraftKings, FanDuel, BetMGM, Caesars, BetRivers, + 35 more |

### Premium (credentials required in `.env`)
| Source | Sports | Focus |
|---|---|---|
| **Establish the Run** | NFL | RB/WR DFS projections |
| **4for4** | NFL | Accuracy-ranked projections |
| **FantasyLabs** | NFL, MLB, NHL | DFS optimizer + projections |
| **DobberHockey** | NHL | Best dedicated NHL source |
| **RotoGrinders** | NFL, MLB, NHL | DFS projections |

---

## Excel Export

Each export creates `exports/sports_data_YYYY-MM-DD_HH-MM.xlsx` with sheets:

- **NFL/MLB/NHL Projections** — all sources, all players, stat columns flattened
- **NFL/MLB/NHL Odds** — game lines by bookmaker and market type
- **Player Props** — over/under lines for individual player stats

---

## Configuration

All settings via `.env` (see `.env.example` for full reference):

```ini
THE_ODDS_API_KEY=          # Required for odds
ETR_USERNAME=              # Premium: Establish the Run
ETR_PASSWORD=
FOUR_FOR_FOUR_USERNAME=    # Premium: 4for4
FOUR_FOR_FOUR_PASSWORD=
FANTASYLABS_USERNAME=      # Premium: FantasyLabs
FANTASYLABS_PASSWORD=
DOBBERHOCKEY_USERNAME=     # Premium: DobberHockey
DOBBERHOCKEY_PASSWORD=
ROTOGRINDERS_USERNAME=     # Premium: RotoGrinders
ROTOGRINDERS_PASSWORD=

ENABLE_NFL=true
ENABLE_MLB=true
ENABLE_NHL=true
ODDS_REFRESH_INTERVAL=60        # minutes
PROJECTIONS_REFRESH_INTERVAL=360
```

Scrapers with empty credentials are **automatically skipped** — no errors.

---

## Running Tests

```bash
pytest tests/
```

Tests use fixture HTML/JSON files and in-memory SQLite — no network required.

---

## Project Structure

```
├── config.py              # All settings (pydantic-settings)
├── main.py                # Entry point (CLI + Uvicorn)
├── scrapers/
│   ├── base.py            # BaseScraper, AuthenticatedScraper, PlaywrightScraper
│   ├── fantasy/           # FantasyPros, Rotowire, ETR, 4for4, FantasyLabs, DobberHockey, RotoGrinders
│   └── odds/              # The Odds API client
├── models/                # SQLModel DB tables + enums
├── storage/               # SQLite engine + CRUD helpers
├── export/                # Excel exporter (openpyxl)
├── scheduler/             # APScheduler job definitions
├── api/                   # FastAPI routes
│   └── routes/            # projections, odds, jobs, health
└── frontend/              # PWA (Jinja2 templates + vanilla JS)
    ├── templates/index.html
    └── static/            # style.css, app.js, manifest.json, sw.js
```
