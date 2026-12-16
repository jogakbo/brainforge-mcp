# Changelog

## 0.3.2 — 2026-12-17

### Fixed
- `check_page` no longer flags generated blocks (`<!-- auto:NAME -->` … `<!-- /auto:NAME -->`, such as a script-maintained paper list) or one-line HTML comments as unsupported claims.

## 0.3.1 — 2026-12-16

### Added
- Optional lint checks, off by default, turned on in `wiki-lint.json`: `"source_kind": true` warns when a reference page's kind (paper, blog, community, ...) can be neither read from `source_kind:` nor computed from its sources; `"line_kind": true` checks per-line source tags (`〔kind:community〕`) and warns about untagged lines that look like numbers from a different kind of source. `engines/source_kind.py` and `engines/line_kind.py` are verbatim copies of the Jogakbo knowledge-base scripts (the source of truth); `tests/test_v03_kind_checks.py` checks they match when a checkout is present (`JOGAKBO_KB`). Messages from `line_kind` are in Korean.

## 0.3.0 — 2026-12-16

### Changed
- README: brainforge-mcp's job is grounding — the agent answers from your wiki, cites the exact lines, and a machine checks the citations.
- `link_review`: a proposal that links a page to hub concepts only is refused (`--hub-ok` to override). Hubs are the 5 most-linked concepts plus any you list (`--hubs a,b` or `LINK_REVIEW_HUBS`). Synced from Jogakbo knowledge-base rule D36.
- `suggest_links`: never suggests a hub concept alone; specific concepts are listed first.
- `wiki_lint`: a quoted date (`created: "2026-12-11"`) is accepted; YAML reads it as the same value.

### Added
- `tests/test_v03_engine_sync.py`: pins the behaviour ported from the canonical engines.
- `check_page(path)`: checks a page against the source copies in its `sources:` (path/file). Numbers, Latin-script names and URLs must appear in the source; a `(raw L12)` citation must match those lines (±2); a planned feature written as fact is flagged. No model call.
- `verify_answer(answer, paths)`: flags answer sentences whose numbers or names are not in the pages read, and "there is no …" claims that no page states.
- `read_page` header and `search_wiki` results show the page's `source_kind` (`kind: blog`).
- `engines/grounding.py` (language-independent) and `engines/grounding_ko.py` (optional Korean rules, used when the source is mostly Korean). Both ported from Jogakbo studio `kb_gate.py`, the source of truth; `tests/test_v03_grounding.py` checks the Korean block is identical when a studio checkout is present (`JOGAKBO_STUDIO`).

## 0.2.1 — 2026-12-06

### Changed
- Package contact email is now the project address (jogakbo.dev@gmail.com). No code changes.

## 0.2.0 — 2026-12-06

### Added
- `search_wiki`: question → ranked reading list over wikilinks, `related:` and `sources:`, full-text fallback, Korean particles handled.
- `read_page`: read a page (frontmatter skipped, optional `L10-L40` range, cut at whole lines). The first line is `source: <path> L<a>-L<b>` so answers can cite the exact range.
- `cite_check`: confirm a quote is really in a page (exact, then ignoring spaces, punctuation and case across up to 4 lines) and get its line range.
- `lint_wiki`, `suggest_links`. Engines vendored from mengro-agent-skills (`src/llm_wiki_mcp/engines/`).
- `ingest`: lists `raw/` files not yet ingested (per `wiki/log.md`) with a page-writing guide from `CONTEXT.md`.
- `init` also creates `CONTEXT.md` and Obsidian Web Clipper templates in `.templates/`.

### Changed
- The graph follows wiki edits: if any page changed, the next tool call rebuilds it in memory. No more stale answers until `rebuild_graph`.
- Only `rebuild_graph` writes (`graph.json`). Every other tool is read-only and marked so with MCP tool annotations (`readOnlyHint`).
- `pyyaml` is now a declared dependency.
- CI runs `pytest` with uv on Linux and Windows, Python 3.10 and 3.13.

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
