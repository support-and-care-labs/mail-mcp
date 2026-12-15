# CLAUDE.md - mail-mcp

This file provides guidance to Claude Code (claude.ai/code) when working with the **mail-mcp** project.

## Project Overview

The **mail-mcp** project is an MCP (Model Context Protocol) server for accessing and analyzing Apache Maven mailing list archives. It provides tools to retrieve and process historical email discussions from Maven mailing lists (dev@maven.apache.org and users@maven.apache.org).

## Part of maven-mcps

This is one MCP server within the **maven-mcps** umbrella project. See `../CLAUDE.md` for the overall repository structure.

### Sibling MCP Projects

*(Currently mail-mcp is the only project. Future siblings will be listed here with 1-2 line descriptions. Read their CLAUDE.md files for details.)*

## Data Structure

- `data/dev/` - Contains 290 monthly mbox files from dev@maven.apache.org (July 2002-present, ~764MB)
  - Format: `YYYY-MM.mbox` (e.g., `2024-10.mbox`)
  - Content: ASCII/SGML text in standard Unix mbox format
- `data/users/` - Contains 296 monthly mbox files from users@maven.apache.org (Nov 2002-present, ~787MB)
  - Same format as dev/
- **Combined storage**: ~1.5GB for mbox files, ~2GB recommended with contingency
- `src/mail_mcp/` - Python source code
- `docs/` - Project-specific documentation in AsciiDoc format (Antora module tree)
- `docs/modules/development/pages/adr/` - Architecture Decision Records
- `tests/unit/`, `tests/integration/` - pytest suites; the integration tests need the Compose stack running
- `tmp/` - Temporary files during processing
- `README.adoc` - Project overview and getting started guide
- `../docs/modules/development/pages/adr/` - Project-wide Architecture Decision Records (umbrella repository)

## Common Commands

### Retrieve Mailing List Archives

```bash
# Download a specific month (to current directory)
poetry run retrieve-mbox --date 2024-10

# Download to a specific directory
poetry run retrieve-mbox --date 2024-10 --output-dir data/dev

# Download from users@ list
poetry run retrieve-mbox --date 2024-09 --list users@maven.apache.org --output-dir data/users

# Show help
poetry run retrieve-mbox --help
```

### Update Current Month (Scheduled Task)

```bash
# Update all configured mailing lists (dev@ and users@)
poetry run update-current-month --all --data-dir ./data

# Update a specific list
poetry run update-current-month --list dev@maven.apache.org --data-dir ./data

# This runs automatically every 20 minutes via the scheduler container
```

### Script Details: retrieve-mbox (Python)

- **Purpose**: Downloads mbox files from Apache's mail archive API
- **API Endpoint**: `https://lists.apache.org/api/mbox.lua`
- **Dependencies**: Python 3.11+, httpx (managed via Poetry)
- **Installation**: `poetry install` (creates virtual environment automatically)
- **Arguments**:
  - `--date <yyyy-mm>` (required): Year and month to retrieve
  - `--list <list@domain>` (optional): Mail list address (default: dev@maven.apache.org)
  - `--output-dir <path>` (optional): Output directory (default: current directory)
- **Output**: Creates `<yyyy-mm>.mbox` in specified directory
- **Error Handling**: Validates date format, checks HTTP status, uses atomic file moves
- **Location**: `src/mail_mcp/cli/retrieve_mbox.py`

### Script Details: update-current-month (Python)

- **Purpose**: Downloads and re-indexes the current month's mbox file(s)
- **Use Case**: Keeps the Elasticsearch index up-to-date with latest emails
- **Dependencies**: Python 3.11+, httpx, elasticsearch client
- **Arguments**:
  - `--all` (optional): Update all configured mailing lists (from MAIL_MCP_MAILING_LISTS)
  - `--list <list@domain>` (optional): Mail list address (default: dev@maven.apache.org)
  - `--data-dir <path>` (optional): Data directory (default: /app/data)
- **Environment Variables**:
  - `MAIL_MCP_MAILING_LISTS`: Comma-separated list of mailing lists (default: dev@maven.apache.org)
- **Location**: `src/mail_mcp/cli/update_current_month.py`

### Script Details: check-staleness (Python)

- **Purpose**: Reports whether the Elasticsearch index has fallen behind the upstream archives
- **Use Case**: Health check for the scheduler container; a stale index surfaces as `unhealthy`
- **Exit codes**: 0 if every configured list is current, 1 if any is stale
- **Arguments**:
  - `--threshold-minutes <N>` (optional): How long outstanding messages may sit unindexed before the index counts as stale (default: `MAIL_MCP_STALENESS_THRESHOLD_MINUTES`, 90)
- **Note**: An unreachable stats API is deliberately *not* reported as stale - that is a network problem, not a lagging index
- **Location**: `src/mail_mcp/cli/check_staleness.py`

### Docker Compose Services

The `docker-compose.yml` defines the following services:

- **elasticsearch**: Elasticsearch 9.5.4 for storing and searching email data
- **kibana**: Kibana for data visualization (optional, profile: `analysis`)
- **mail-mcp**: The MCP server (HTTP transport on port 58080)
- **scheduler**: Runs every 20 minutes to fetch and re-index the current month's mbox for all configured lists (dev@ and users@). Its health check reports whether the index is actually current, so a stuck updater shows up as `unhealthy` in `docker ps`

All services have `restart: unless-stopped` policy - they automatically restart when Docker restarts.

```bash
# Start core services (Elasticsearch, mail-mcp, scheduler)
# Note: Kibana is NOT started by default
docker compose up -d

# Start Kibana for data exploration (optional, on-demand)
docker compose --profile analysis up -d kibana

# Stop Kibana when done with analysis
docker compose stop kibana

# View scheduler logs
docker compose logs -f scheduler

# Manually trigger an update (runs inside scheduler container)
docker compose exec scheduler update-current-month
```

## Architecture

### Current State
- **Python 3.11+**: Single-language codebase using Python
- **Poetry**: Dependency management and virtual environment
- **Data retrieval infrastructure**: CLI tools for downloading and indexing mbox files
- **MCP server**: FastMCP-based server with Streamable HTTP transport
- **Multi-list support**: dev@maven.apache.org and users@maven.apache.org
- **Data storage**: mbox files NOT tracked in Git (regenerable)

### Technology Stack
- **Python 3.11+**: Implementation language
- **httpx**: Async HTTP client for Apache API requests
- **Elasticsearch 9.x**: Storage backend for email search (server and Kibana 9.5.4, client `elasticsearch>=9.0.0,<10`; see ADR-0001)
- **FastMCP**: MCP server framework with Streamable HTTP transport
- **mbox format**: Standard Unix mailbox format
- **Apache Lists API**: REST API for accessing mail archives

## Development Notes

### Documentation Standards
- **All documentation must be in AsciiDoc format** (`.adoc` files)
- **AsciiDoc formatting conventions (lists, line breaks, etc.) are defined in `~/.claude/CLAUDE.md`** (global configuration)
- See `../CLAUDE.md` for full documentation standards and project structure
- See `../docs/modules/development/pages/adr/0001-documentation-standards.adoc` for project-wide ADRs
- Project overview: `README.adoc`
- Project-specific detailed documentation: `docs/` (an Antora module tree; the
  umbrella `antora-local-playbook.yml` pulls it in, so pages live under
  `docs/modules/<module>/pages/`)
- Project-specific architecture decisions: `docs/modules/development/pages/adr/`
- Build the site from the umbrella directory with `make build-local`

### Architecture Decisions
All under `docs/modules/development/pages/adr/`:
- `0001-storage-and-access-strategy.adoc` - Storage backend selection (Elasticsearch chosen)
- `0002-technology-stack.adoc` - Technology stack (Python 3.11+, libraries, project structure)
- `0003-archive-url-resolution.adoc` - How archive URLs are resolved for search hits
- `0004-lenient-mypy-configuration.adoc` - Why mypy runs lenient for the MVP
- `0005-smart-update-strategy.adoc` - Incremental re-indexing of the current month

### Data Management
- **Data files are NOT tracked in Git** - the `data/` directory is excluded from version control
- All mbox files can be regenerated at any time using `poetry run retrieve-mbox`
- This keeps the repository size manageable (~1.5GB of data not in Git)
- When cloning this repository, retrieve needed data using: `poetry install && poetry run retrieve-mbox --date YYYY-MM`

### Virtual Environment
- **Poetry manages dependencies** - automatically creates `.venv/` directory
- **Setup**: `poetry config virtualenvs.in-project true && poetry install`
- **Activation**:
  - Manual: `poetry shell` (or use `poetry run <command>`)
  - Automatic: `direnv` (optional) - see README.adoc for `.envrc` example
- **No system pollution**: All Python packages installed in isolated virtual environment
- **Dev tools**: `poetry install --extras dev` (the `dev` extra carries pytest,
  mypy, ruff and testcontainers)
- **A `.venv` never survives being copied or moved.** Its console scripts carry
  the absolute interpreter path in their shebang, so after a move `make
  typecheck` fails with `make: mypy: No such file or directory` while
  `python -m mypy` still works, and `poetry install` reports nothing wrong.
  Delete the directory and run `poetry install --extras dev` again
- `poetry.lock` is gitignored and governs local development only: both CI and
  the Dockerfile install from `pyproject.toml` with pip. Still run `poetry lock`
  after every dependency change - a stale lock pinned the 8.x Elasticsearch
  client against the 9.5.4 server for a while without anything failing

### Testing
- `make ci` runs the same three steps as GitHub Actions: `ruff check`,
  `mypy src/`, and the unit tests
- `make test` runs the unit tests only (no Docker, under a second)
- `make test-all` adds `tests/integration/`, which starts a real Elasticsearch
  through testcontainers and takes about 40 seconds
- The integration container's image is pinned in `tests/conftest.py` as
  `ELASTICSEARCH_IMAGE`. **Keep it in step with `docker-compose.yml`**: the 9.x
  client sends a compatibility header that an 8.x server rejects with
  `media_type_header_exception`, and `test_elasticsearch_connection` compares
  the reported version against that constant so the two cannot drift apart
- `tests/conftest.py` defines its own `ElasticsearchTestContainer`.
  testcontainers' `ElasticSearchContainer` keeps a table of known major
  versions and raises `ValueError: Unknown elasticsearch version given: 9` in
  its constructor, so it cannot start the version we run

### MCP Tools Available
The MCP server exposes the following tools:
- `list_available_lists`: List all indexed mailing lists with document counts
- `search_emails`: Full-text search across email archives
  - `query` (required), `list_name`, `from_address`, `from_date`, `to_date`,
    `days_back`, `has_jira`, `has_vote`, `size`, `sort_by`
  - `sort_by` is `relevance` (default) or `date` (newest first)
- `search_by_contributor`: Find all emails from a specific contributor
  - `contributor` (required), `list_name`, `from_date`, `to_date`, `days_back`, `size`
- `get_message`: Retrieve a specific message by ID
- `get_thread`: Retrieve an entire email thread
- `find_references`: Find emails referencing JIRA issues or GitHub PRs

#### Date Filtering
- `from_date` / `to_date` take `YYYY-MM-DD`, or `YYYY-MM` for a whole month
- Both bounds are inclusive: Elasticsearch rounds a date-only `gte` down to the
  start of the day and a date-only `lte` up to its last millisecond, so
  `to_date="2026-10-31"` includes mail sent at 22:25 on that day
- `days_back` is the relative alternative - a window from now back N days
- Combining `days_back` with `from_date`/`to_date` is an error, as is a
  malformed date; both are reported instead of silently ignored

#### Strict Argument Validation
`create_server()` builds a `StrictArgumentsFastMCP` instead of a plain
`FastMCP`. The MCP SDK registers tool handlers with `validate_input=False` and
derives the argument model from the function signature with Pydantic's default
`extra="ignore"`, so an argument no tool declares used to be dropped without a
word - a caller that misremembered a parameter name got a confident answer to a
question it never asked. The subclass checks argument names in `call_tool`
against the published `inputSchema` from `list_tools()` and raises a `ToolError`
naming the accepted arguments.

#### Header Decoding and Document IDs
- RFC 2047 encoded words in `Subject` and in the display name of `From` are
  decoded at parse time (`EmailParser.decode_mime_header`). Without that the
  words inside an encoded word are not indexed as words, so even the ASCII parts
  of such a subject (`VOTE`, `GSoC`, `DISCUSS`) were unfindable
- Headers without encoded words pass through byte-exact; an unknown charset
  falls back to UTF-8 with replacement, and a malformed encoded word is kept as
  it is
- Mail without a `Message-ID` header gets a placeholder id derived from a
  **sha256 digest**, never `hash()`: Python randomizes string hashing per
  process, and because the id doubles as the Elasticsearch document id, each
  indexing run used to insert another copy instead of updating its own earlier
  document

## Context for Future Claude Instances

**Remember**:
- This project is part of the maven-mcps multi-project repository
- Check `../CLAUDE.md` for overall repository context
- When referencing other MCP servers, read their specific CLAUDE.md files
- This file is the single source of truth for mail-mcp implementation details
