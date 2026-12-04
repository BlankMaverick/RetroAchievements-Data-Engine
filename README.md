# RetroAchievements Data Engine

A portfolio project for collecting, storing, and exploring RetroAchievements player progress. It combines a Python data collection pipeline, PostgreSQL analytics, a FastAPI backend, and a React/Vite frontend. The hosted demo uses Cloudflare Workers for the frontend, Render for the API, and Neon for PostgreSQL.

## Try the demo

**Live app:** <https://ra-completionstats.blankmaverick.workers.dev/>

**Backend API:** <https://retroachievements-data-engine.onrender.com>

![alt text](image.png)

This app shows which of your [RetroAchievements](https://retroachievements.org/) games are closest to being completed, and which are worth your time next.

### How to find a profile

1. **Find the RetroAchievements username.** It's the name on the player's profile page. For example, the profile `https://retroachievements.org/user/BlankMaverick` has the username `BlankMaverick`. Usernames are not case-sensitive in most places, but copying it exactly is safest.
2. **Open the live app** and type the username into the **Search profile** box.
3. **Pick the result.** If the profile has been saved before, it opens right away. If not, the app shows matching accounts. Click **Open profile** on the right one.
4. **Wait for the first load.** A new profile takes a moment to collect, and the page updates by itself when it's ready.
5. **Explore the rankings.** Switch between:
   - **Closest to completion:** the games where you've earned the biggest share of achievements.
   - **Most remaining points:** the games with the largest score backlog.
   - **Balanced opportunities:** a mix of points left to earn and progress already made.
6. **Click Update profile** whenever you want a fresh snapshot of your latest progress.

**Tip:** If you see no suggestions, type the exact username. Partial-name search depends on a RetroAchievements website feature that sometimes blocks requests, but exact usernames still work.
To try it right away, search for `BlankMaverick`, the demo profile.

**Note:** The backend runs on a free hosting tier, so the first request after a quiet period may take up to a minute to wake up.

## Current capabilities

- Fetch a user's profile with `API_GetUserProfile.php`.
- Fetch all pages of their played-game completion progress with `API_GetUserCompletionProgress.php`.
- Fetch per-game possible and earned points with `API_GetUserProgress.php` in batches.
- Fetch detailed community achievement rates for the top five balanced opportunities.
- Save profile and completion progress as readable UTF-8 JSON files.
- Store collection snapshots, normalized progress, and raw API responses in PostgreSQL.
- Browse a saved profile and switch between closest-to-completion, remaining-points, and balanced-opportunity rankings through a local React and FastAPI interface.

The completion-progress response includes game and console identifiers/names, the number of core achievements, the user's earned achievement counts, and award dates. The endpoint supports pagination up to 500 records per request, and the client retrieves every page.

SQL calculates four rankings of up to five unfinished games. Closest to completion uses the fraction of core achievements earned (`NumAwarded / MaxPossible`), with fewer remaining achievements and title as tie-breakers. Most remaining points ranks by unearned points for players who want the largest score backlog. Balanced opportunities multiply unearned points by the fraction of possible points already earned. The script uses that SQL ranking to choose which games need detailed achievement data, then saves those API responses and reruns the SQL rankings. The community ranking averages unlock rates across the player's remaining achievements in those games; higher rates suggest those achievements are more approachable to the community. This community measure is an estimate, not a completion probability, and uses one API request per candidate game. None of these signals estimate playtime or personal preference.

## Requirements

- Python 3.13.7 (the documented development version)
- A RetroAchievements account and web API key
- Docker Desktop or another Docker Compose installation
- Node.js and npm for the React web interface
- The Python packages in `requirements.txt`

## Setup

Run these commands from the project root in **PowerShell**:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Create your local configuration file from the example, then edit `.env` and enter your RetroAchievements API key:

```powershell
Copy-Item .env.example .env
```

If you already have a `.env` file, keep it and check that it contains `RA_API_KEY=...` and the correct `DATABASE_URL`. `.env` is ignored by Git; never put a real key in `.env.example`.

Start the local PostgreSQL database from the project root:

```powershell
docker compose up -d
```

The Compose setup uses a local development database named `ra_data_engine` and persists its data in a Docker volume. Its default local credentials are `ra_user` / `ra_local_password`; change them in `docker-compose.yml` and set a matching `DATABASE_URL` if you use this database beyond local development.

## Run

Run the collector from the project root:

```powershell
python main.py
```

The target username is currently set to `BlankMaverick` in `main.py`. Change the `username` value there to collect another player's data. Do not commit your API key or share request URLs containing it.

The Python entry points load `.env` from the project root when they start. Values already set in the operating-system environment take precedence over values in `.env`.

## Browse a saved profile

Start PostgreSQL with `docker compose up -d`. In one PowerShell terminal, start the FastAPI backend:

```powershell
python -m uvicorn web_api:app --reload --host 127.0.0.1 --port 8000
```

In a second terminal, start the React development server:

```powershell
cd web
npm install
npm run dev
```

For local development, leave `VITE_API_BASE_URL` unset. The frontend uses relative `/api/...` URLs, and Vite proxies them to the local FastAPI server. For a production frontend hosted separately from FastAPI, set `VITE_API_BASE_URL` to the backend's public origin before building (for example, `https://api.example.com`):

```powershell
$env:VITE_API_BASE_URL = "https://api.example.com"
npm run build
```

For the Cloudflare Workers static-assets frontend, connect the Git repository and configure root directory `web`, build command `npm run build`, and build output directory `dist`. Set `VITE_API_BASE_URL` in the Worker's build environment to the deployed FastAPI origin, then trigger a new deployment; Vite embeds it in the frontend at build time. This value is a public URL, not a place for secrets. Configure SPA fallback in the Worker so paths such as `/profiles/username` serve `index.html`; see the hosted demo note above. The backend must allow browser requests from the deployed frontend origin through `CORS_ALLOWED_ORIGINS`.

Open the Vite URL printed in the terminal (normally <http://127.0.0.1:5173>). **Search profile** first requests `/api/profiles/{username}`; FastAPI checks PostgreSQL for a saved snapshot. If there is none, React asks FastAPI to search RetroAchievements for matching accounts and shows lightweight identity details. This account search does not collect game progress or write to PostgreSQL. If RA blocks its website search endpoint, the backend tries its documented exact-username profile endpoint and displays that one result if found; partial-name suggestions are then unavailable. Choose **Open profile** on one result to navigate to `/profiles/{username}` and collect/save only that player's game progress. **Update profile** appears on the profile page and fetches a fresh snapshot when clicked. Search uses RetroAchievements' website search endpoint, which is separate from its documented profile API. The backend loads `RA_API_KEY` from `.env`; the key stays on the Python side and is never sent to the browser. FastAPI's interactive API documentation is at <http://127.0.0.1:8000/docs>. A saved profile can be viewed with PostgreSQL alone; searching for uncached accounts and collecting an updated profile need the RetroAchievements service. Restart FastAPI after editing `.env` so it reads the updated configuration.

Web profile refresh runs in the background; the page checks its status and reloads the snapshot when collection finishes. The browser view uses the closest-to-completion, remaining-points, and balanced-opportunity SQL rankings. Refresh skips per-game community-detail requests, which are used by the command-line collector rather than this view.

## Deploy the API on Render

For a Render web service using this repository, keep the service root at the repository root, set the build command to `pip install -r requirements.txt`, and set the start command to `uvicorn web_api:app --host 0.0.0.0 --port $PORT`. Configure `RA_API_KEY` and Neon's pooled `DATABASE_URL` as secret environment variables in Render. Set `CORS_ALLOWED_ORIGINS` to the Cloudflare Workers frontend origin; comma-separate additional trusted origins if needed. Locally, this setting defaults to `http://127.0.0.1:5173`.

See the official documentation for [User Profile](https://api-docs.retroachievements.org/v1/get-user-profile.html) and [User Completion Progress](https://api-docs.retroachievements.org/v1/get-user-completion-progress.html).
The community-rate ranking uses [User Game Progress](https://api-docs.retroachievements.org/v1/get-game-info-and-user-progress.html).

## Project structure

```text
main.py                    Coordinates collection and output
web_api.py                 FastAPI JSON API for the React frontend
ra_data_engine/api.py      RetroAchievements API client
ra_data_engine/storage.py  JSON persistence helper
ra_data_engine/database.py PostgreSQL persistence for normalized and raw data
ra_data_engine/web_data.py Database lookup for the web API
ra_data_engine/schema.sql  PostgreSQL table definitions
sql/analysis_queries.sql   SQL rankings for manual inspection
web/src/App.jsx            React profile search and ranking page
web/src/App.css            React page styling
web/vite.config.js         React development server and API proxy
tests/                    Offline unit tests for API, orchestration, persistence, and JSON output
docker-compose.yml         Local PostgreSQL service
```

`main.py` is the collection script entry point. `web_api.py` serves JSON to the React frontend. `ra_data_engine/collection.py` coordinates collection and returns a result object; it can be called by another entry point without printing output or writing local JSON files. The API client centralizes requests, authentication parameters, timeouts, and API response handling. The database module stores snapshots and executes the analysis queries; `web_data.py` reads a saved snapshot for the API. The storage helper writes local JSON exports.

## Output

Run the script from the project root. It writes or overwrites:

- `user_profile.json` — the profile response.
- `user_completion_progress.json` — an object containing `Total` and `Results` for the user's played games.

The script prints the PostgreSQL collection run ID after saving. The JSON files are convenience exports; SQL reads normalized rows from the database for the displayed rankings. The JSON files and database snapshot are not written atomically as one unit. If API collection or database persistence fails, the JSON files are not opened.

## Query the collected data

The SQL in `sql/analysis_queries.sql` contains the four rankings calculated from normalized PostgreSQL tables. `main.py` runs equivalent parameterized queries automatically after each collection. To inspect the SQL manually, note the printed run ID and, in PowerShell, stream the queries into the database container, replacing `1` with that run ID:

```powershell
Get-Content .\sql\analysis_queries.sql | docker compose exec -T postgres psql -U ra_user -d ra_data_engine -v run_id=1
```

The community unlock query only covers games whose detailed achievement data was collected for that snapshot (currently the top five balanced opportunities). It averages the community unlock rate across achievements the player has not earned in either mode.

## Example analysis: games closest to completion

**Question:** Of the games in one collection snapshot that are not complete, which have the greatest share of core achievements earned?

The first query in [`sql/analysis_queries.sql`](sql/analysis_queries.sql) answers this for one `run_id`. It joins `game_progress` to `games` to get each game's title, then calculates:

```text
completion percent = NumAwarded / MaxPossible * 100
remaining achievements = MaxPossible - NumAwarded
```

It filters out rows with missing or invalid counts, games with no core achievements, and games already complete. It sorts by the **unrounded** completion fraction from highest to lowest, then by fewer remaining achievements, then title. Finally, it returns at most five games. The displayed percentage is rounded to one decimal place; two rows that both display `96.8%` can still be ordered by their more precise underlying fractions.

Applying those rules to the saved completion-progress export from 2026-11-25 puts `Pokémon Rumble [Subset - Professor Oak Challenge]` first: 262 of 265 core achievements earned (`98.9%`), with 3 remaining. This is one player's test/demo snapshot, not a finding about the wider RetroAchievements player base. It says this game has the highest completion share among the unfinished games in that snapshot; it does not say those last three achievements are easy.

The ordering also uses more precision than the displayed percentage. `Hatsune Miku: Project DIVA` (92 of 95) and `Poring Clicker` (151 of 156) both display as `96.8%`. Project DIVA's exact fraction is slightly higher, so it ranks ahead of Poring Clicker before the remaining-achievement tie-breaker is needed.

This ranking is a progress signal, not an estimate of effort: it treats each core achievement equally and does not account for difficulty, playtime, points, or personal interest. It describes the selected snapshot, so a later collection can produce a different order. The example above was checked against the saved JSON export and confirmed with the SQL query against PostgreSQL collection run 1.

## Error handling and current limitations

- Stops with a clear message if `RA_API_KEY` is missing.
- Uses a 10-second request timeout and handles request/HTTP failures without printing the request URL, which contains the API key.
- Reports invalid JSON and unexpected API response formats.
- Checks the expected top-level fields for completion progress, but does not validate every game record or profile field.
- The collection script target username is hardcoded. React can open and refresh a profile, but candidate search relies on RetroAchievements' website search endpoint rather than a documented API endpoint; that endpoint returned HTTP 403 (Cloudflare challenge) from this environment, so live candidate search remains unverified here.
- Recommendation rankings are heuristic; logging and scheduling are not implemented.

## Validation status

Run the offline test suite from the project root with:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The tests mock HTTP requests and database connections, so they do not need an API key, network access, or a running PostgreSQL server. They cover API authentication parameters, pagination, batching, malformed and unexpected responses, credential-safe errors, collection orchestration, database persistence mappings and ranking query execution, JSON encoding, and preserving existing exports when collection fails before writing. They do not verify live API behavior, PostgreSQL schema compatibility, or query results against a running server. The collection, point-summary request, and rankings have also been run manually against the target profile, including live community-rate responses. The React production build succeeded, and the FastAPI profile endpoint returned the saved PostgreSQL collection through the Vite proxy.

## AI-assisted development

AI tools are used as collaborators for planning, API research, implementation scaffolding, and code explanations. Project scope and design decisions remain mine. I review suggested changes and verify them with documentation and local checks where available; AI-generated code is not treated as validated until it has been checked. Work sessions and meaningful decisions are summarized in `SESSION_LOG.md` rather than recording every prompt or minor edit.
