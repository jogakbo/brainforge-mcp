# Changelog

## 0.2.0 (unreleased)

- New tools: `search_wiki`, `lint_wiki`, `suggest_links` (English output). Engines are
  vendored from mengro-agent-skills (`src/llm_wiki_mcp/engines/`).
- `lint_wiki` defaults match the `init` vault layout: no `type:` required, `sources:`
  resolved from the vault root, unwritten `[[pages]]` reported as warnings.
- Example vault now ships `examples/raw/articles/` so its `sources:` resolve.
- Tests (`tests/`) and GitHub Actions CI.

## 0.1.1 — 2026-12-05

### Fixed
- `--vault` now expands `~` and resolves relative paths. MCP clients start the server without a shell, so the README example `~/my-brain/wiki` pointed to a folder that did not exist.
- `--vault` accepts the vault root created by `init` as well as its `wiki/` folder.
- Starting without `--vault` and without a `./wiki` folder now stops with a clear error instead of silently reading an empty graph.
- `init` printed a client config for the old package name `llm-wiki-mcp`. It now prints `brainforge-mcp` with the correct `wiki/` path.

### Changed
- MCP server name is now `brainforge` (was `LLM Wiki MCP`).
- `fastmcp` is pinned to `>=3,<4`.
- Project links point to `github.com/jogakbo/brainforge-mcp`.
- Added `--version`.
- README: English quick start, absolute-path config examples for macOS and Windows, tool table with read/write column, troubleshooting.

### Added
- Tests for path handling, `init` output and the tools on the example wiki (`uv run pytest`).

## 0.1.0

- First release: `explain_node`, `find_path`, `causal_chain`, `graph_summary`, `rebuild_graph`, `init`.
