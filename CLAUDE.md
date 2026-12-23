# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

A Model Context Protocol (MCP) server providing DuckDuckGo web search and webpage content fetching. Built with Python on the MCP Python SDK's `MCPServer` (formerly FastMCP). Published to PyPI as `duckduckgo-mcp-server`.

## Commands

```bash
# Install dependencies
uv sync

# Run the server
uv run duckduckgo-mcp-server

# Run with MCP Inspector (for interactive testing)
mcp dev src/duckduckgo_mcp_server/server.py

# Run all tests (unit + e2e)
uv run python -m pytest src/duckduckgo_mcp_server/ -v

# Run only unit tests
uv run python -m pytest src/duckduckgo_mcp_server/test_server.py -v

# Run only e2e MCP protocol tests
uv run python -m pytest src/duckduckgo_mcp_server/test_e2e.py -v

# Run a single test
uv run python -m pytest src/duckduckgo_mcp_server/test_server.py::TestRateLimiter::test_acquire_removes_expired_entries

# Build package
uv build

# Lint (ruff) — matches the CI `quality` job
uv run ruff check .

# Audit dependencies for known vulnerabilities (informational)
uv run --with pip-audit pip-audit --desc
```

## Architecture

Single-module server in `src/duckduckgo_mcp_server/server.py` with these main classes:

- **`DuckDuckGoSearcher`** — Scrapes DuckDuckGo's HTML endpoint (`html.duckduckgo.com/html`) via POST requests. Parses results with BeautifulSoup. Handles SafeSearch (`kp` param) and region (`kl` param) configuration.
- **`WebContentFetcher`** — Fetches arbitrary URLs, strips non-content elements (script, style, nav, header, footer), and returns cleaned text truncated to 8000 chars. PDFs (by content type or `%PDF-` signature) go through `_pdf_to_text` (pypdf, in a worker thread, with size and time limits). Parsed pages are kept in an in-memory `TTLCache` so pagination does not re-download.
- **`RateLimiter`** — Sliding-window limiter (default). `TokenBucketLimiter` is the optional burst-then-smooth strategy. `HostRateLimiter` adds a per-host fetch cap. HTTP 429 honors `Retry-After` and retries once. Cache hits skip the fetch limiter.
- **`TTLCache`** — TTL + LRU cache used by `fetch_content`. Disabled when TTL or max entries is 0.
- **`LinkRegistry`** — In-memory LRU map behind `ref://<id>` tokens (issue #43). Search output replaces URLs longer than `DDG_REF_URL_THRESHOLD` with tokens; `fetch_content` resolves them before the SSRF guard; `expand_link` returns the original. Shared module-level instance `links`.

Three MCP tools are exposed: `search`, `fetch_content`, and `expand_link`.

## Configuration

Environment variables read at startup (not per-request):
- `DDG_SAFE_SEARCH`: `STRICT` | `MODERATE` (default) | `OFF`
- `DDG_REGION`: Region code like `us-en`, `cn-zh`, `jp-ja`, `wt-wt`
- `DDG_ALLOW_PRIVATE_URLS`: `1`/`true` to let `fetch_content` reach loopback/private/link-local/metadata addresses (default off — SSRF guard). Also settable via `--allow-private-urls`.
- `DDG_SEARCH_BACKEND`: `auto` (default) | `httpx` | `curl` — HTTP backend for the search tool. Both backends send the browser form-submission headers in `SEARCH_FORM_HEADERS` (`Origin`, `Referer`, `Sec-Fetch-Site: same-origin`); without them DuckDuckGo usually answers HTTP 202 with an anomaly page (blocks can still occur with them). `auto` falls back to curl_cffi Chrome TLS impersonation if a block (HTTP 202/403) still occurs; `curl`/fallback need the `[browser]` extra. Also settable via `--search-backend`; the `search` tool's `backend` argument overrides it per call.
- `DDG_ALLOWED_HOSTS` / `DDG_ALLOWED_ORIGINS`: comma-separated Host/Origin allow-lists for the HTTP transports (DNS-rebinding protection). Needed behind a reverse proxy / in Docker to avoid `421 Misdirected Request`. Also `--allowed-hosts` / `--allowed-origins`, or `--disable-dns-rebinding-protection` (`DDG_DISABLE_DNS_REBINDING_PROTECTION`).
- `DDG_CA_CERTS`: path to a PEM CA bundle for verifying TLS on outbound requests (needed behind TLS-intercepting proxies — httpx no longer reads `SSL_CERT_FILE`). `DDG_SSL_VERIFY=0` disables verification entirely (discouraged). Also `--ca-certs` / `--no-ssl-verify`. Applies to all four client sites (httpx + curl_cffi, search + fetch).
- `DDG_RATE_LIMIT_STRATEGY`: `sliding` (default) or `token_bucket`. Also `--rate-limit-strategy`.
- `DDG_SEARCH_RPM` / `DDG_FETCH_RPM` / `DDG_FETCH_HOST_RPM`: rate-limit caps (defaults 30 / 20 / 0; the per-host cap is opt-in). Also `--search-rpm` / `--fetch-rpm` / `--fetch-host-rpm`.
- `DDG_CACHE_TTL` / `DDG_CACHE_MAX_ENTRIES`: in-memory `fetch_content` cache (default 300s / 64 entries). `0` disables. Also `--cache-ttl` / `--cache-max-entries`.
- `DDG_PARSE_MODE`: default `fetch_content` extractor (`text` / `main` / `markdown`). Also `--parse-mode`. Per-call `parse_mode` overrides it. Cache keys include the mode.
- `DDG_REF_URL_THRESHOLD`: result URLs longer than this are shown as `ref://` tokens (default 120, `0` disables). Also `--ref-url-threshold`.

## Testing

- **Unit tests** (`test_server.py`): 128 tests using `unittest` style with `unittest.mock.patch` to mock httpx. Covers rate limiter, search parsing, content fetching errors, and configuration.
- **E2E tests** (`test_e2e.py`): 8 tests using `pytest-asyncio` with the MCP SDK's in-memory `mcp.client.Client(server)` for MCP client/server testing.
- **CI**: GitHub Actions (`.github/workflows/test.yml`) runs a `test` job (pytest on Python 3.10–3.14), a `package` job (installs the built wheel and starts it over stdio via `.github/scripts/smoke_installed_server.py`), and a `quality` job (`ruff check` — blocking — plus a non-blocking `pip-audit` dependency scan), all using `astral-sh/setup-uv`.

## Key Dependencies

- `mcp[cli]>=2.1.1,<3` (`MCPServer` API; v1's `mcp.server.fastmcp` no longer exists)
- `httpx>=0.28.1` + `httpcore>=1.0.8` (async HTTP client; httpcore 1.0.8+ required for Python 3.14)
- `beautifulsoup4` (HTML parsing)
- `pypdf` (PDF text extraction)
- Dev: `pytest`, `pytest-asyncio`, `anyio`
- Build system: `hatchling`
- Package manager: `uv`
- Python: `>=3.10`, tested through `3.14`
