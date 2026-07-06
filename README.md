# Apple Silicon Benchmark

[繁體中文版 README](README.zh-TW.md)

An interactive, single-file comparison webpage for Apple Silicon chips (and select competitors), plus a small FastAPI-backed CRUD system and CLI tools for maintaining the underlying dataset.

## What this is

- **64 chips** (Apple M1–M5 base/Pro/Max/Ultra, A-series mobile chips, and comparison points such as Windows ARM/Intel/AMD laptops, NVIDIA GPUs, and older Intel MacBook Pros) across **33 data fields** (CPU/GPU benchmark scores, memory bandwidth, TDP, process node, transistor count, LLM inference speed, etc.).
- Every numeric field carries a confidence marker so you know how trustworthy the number is:
  - `✅` — verified personally via screenshot
  - `★` — sourced from NanoReview / NotebookCheck / other media benchmarks
  - `~` — estimated (e.g. derived from a related benchmark via a conversion ratio)
  - `—` — no data available (null)
  - `n/a` — metric doesn't apply to this chip type

## Live demo

No server required. Just open `apple_silicon_benchmark.html` directly in a browser (double-click it, or open via `file://`). All data is embedded in the page as a JavaScript array — there's no build step and no external API dependency for viewing the site.

## Data management: FastAPI CRUD backend

`crud_server.py` is a small FastAPI application (default: `http://localhost:8765`) that lets you edit the chip dataset programmatically or through the companion `crud_panel.html` GUI, instead of hand-editing the JS array in `apple_silicon_benchmark.html`.

Every write operation:
1. Creates a timestamped backup of the HTML file in `backups/` before touching anything.
2. Regenerates the `const D=[...]` array from the in-memory chip list.
3. Validates the resulting JavaScript syntax with `node -e` before writing.
4. Writes the new HTML back to disk only if validation passes.

### API endpoints

| Method | Path | Description |
|---|---|---|
| GET | `/chips` | List all chips, each annotated with its array index |
| GET | `/chips/{index}` | Get a single chip's full record |
| POST | `/chips` | Append a new chip to the dataset |
| PUT | `/chips/{index}` | Replace a chip's record at the given index |
| DELETE | `/chips/{index}` | Remove a chip at the given index |
| POST | `/chips/reorder` | Reorder chips (e.g. for drag-and-drop UIs) given a full permutation of indices |
| GET | `/backup` | Download a fresh timestamped backup of the current HTML |
| POST | `/validate` | Validate a chip JSON object against the schema without writing anything |
| GET | `/stats` | Field-coverage and type-distribution statistics across the dataset |

Interactive API docs are available at `http://localhost:8765/docs` once the server is running (FastAPI's built-in Swagger UI).

### Running the server

```bash
pip install -r requirements_crud.txt
python crud_server.py
```

The server starts on `http://0.0.0.0:8765`. Then open `crud_panel.html` in a browser to use the GUI, or call the endpoints directly with `curl`/`requests`.

## CLI tools

### `sync_tool.py` — dataset CLI

A standalone command-line tool for inspecting and editing the chip dataset without needing the API server running. It reads/writes `apple_silicon_benchmark.html` directly, using the same backup + Node.js syntax-validation safety flow as the API.

Commands: `list`, `search <query>`, `show <index>`, `add` (interactive or `--from <json file>`), `edit <index> --field <name> --value <value> [--confidence <marker>]`, `delete <index>`, `report` (field coverage report), `backup`, `restore --file <backup>`, `validate`.

### `researcher_tool.py` — data acquisition CLI

A CLI for pulling benchmark numbers from third-party sources (NanoReview, TopCPU, and DuckDuckGo-assisted discovery) and turning them into schema-compliant JSON drafts for review before they're submitted to the CRUD API. Numeric fields from multiple sources are merged; if independent sources disagree by more than 10%, the value is automatically downgraded to the `~` (estimated) confidence marker and the conflict is recorded.

Commands: `sources` (list supported data sources), `fetch <source> <slug>`, `search <chip name>`, `suggest <chip name>` (produces a reviewable JSON draft cached under `research_cache/`), `submit <chip name>` (suggest → validate → `POST /chips`), `update <index> <chip name>` (suggest → `PUT /chips/{index}`), `audit-missing` (lists chips with fields that could be backfilled from the web), `clear-cache`.

Requires `crud_server.py` to be running for the `submit`/`update`/`audit-missing` commands, since those call the API.

## Data sources

Per the in-page legend: benchmark figures come from a mix of (a) screenshots taken directly by the maintainer, (b) third-party benchmark aggregators and media (NanoReview, NotebookCheck, and similar sites), and (c) estimates derived from related benchmarks via documented conversion ratios (e.g. Cinebench R15 approximated from R23 ÷ 6.5). Each cell's confidence marker (see above) tells you which bucket it falls into. There is no single authoritative bulk data source — see the CLI tools above for how individual entries are sourced and updated over time.

## Requirements

- Python 3.11+ (for `crud_server.py`, `sync_tool.py`, `researcher_tool.py`)
- Node.js 14+ (used by the CRUD backend/CLI to validate the JS array syntax before writing)
- A modern browser (for the main page and `crud_panel.html`)

## Screenshots

<!-- TODO: Victor 補圖 -->

## License

MIT — see [LICENSE](LICENSE).
