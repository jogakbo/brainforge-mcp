"""Optional source-kind checks (`source_kind`, `line_kind` in wiki-lint.json), off by default."""
import os
from pathlib import Path

import pytest

from llm_wiki_mcp.engines import line_kind, source_kind
from llm_wiki_mcp.engines import wiki_lint as wl

ENGINES = Path(wl.__file__).parent
KB_SCRIPTS = Path(os.environ.get("JOGAKBO_KB", "../knowledge-base")) / "scripts"

REF_UNKNOWN = """---
title: Some note
type: reference
tags: [misc]
sources:
  - url: https://example.org/post
---
Body.
"""

REF_TAGGED = """---
title: A paper
type: reference
tags: [misc]
source_kind: paper
sources:
  - url: https://arxiv.org/abs/2401.00001
---
## Results
- Accuracy is 91.2% on the benchmark.
- 게시글 제목은 7.3시간이라고 했다.
- Bad tag here 〔kind:rumor〕
"""


def _lint(tmp_path: Path, files: dict, **cfg) -> dict:
    (tmp_path / "references").mkdir()
    for name, text in files.items():
        (tmp_path / "references" / name).write_text(text, encoding="utf-8")
    conf = wl.load_config(None)
    conf.update({"index": None, "glossary": None, **cfg})
    return wl.Linter(tmp_path, conf).run()


def _msgs(report: dict, name: str, key: str) -> list[str]:
    for path, r in report["details"].items():
        if path.endswith(name):
            return r[key]
    return []


def test_off_by_default(tmp_path):
    rep = _lint(tmp_path, {"unknown.md": REF_UNKNOWN, "tagged.md": REF_TAGGED})
    assert not any("source kind" in w for w in _msgs(rep, "unknown.md", "warns"))
    assert not any("kind" in e for e in _msgs(rep, "tagged.md", "errors"))


def test_source_kind_warns_when_unknown(tmp_path):
    rep = _lint(tmp_path, {"unknown.md": REF_UNKNOWN, "tagged.md": REF_TAGGED}, source_kind=True)
    assert any("source kind unknown" in w for w in _msgs(rep, "unknown.md", "warns"))
    assert not any("source kind unknown" in w for w in _msgs(rep, "tagged.md", "warns"))


def test_line_kind_bad_tag_and_mixed_line(tmp_path):
    rep = _lint(tmp_path, {"tagged.md": REF_TAGGED}, line_kind=True)
    errs = _msgs(rep, "tagged.md", "errors")
    warns = _msgs(rep, "tagged.md", "warns")
    assert any("rumor" in e for e in errs)
    assert any("게시글" in w for w in warns)


def test_classify_by_host():
    assert source_kind.classify({"sources": [{"url": "https://github.com/a/b"}]})[0] == "code"
    assert line_kind.parse_tag("x 〔kind:news AICrier〕") == ("news", "AICrier")


@pytest.mark.parametrize("name", ["source_kind.py", "line_kind.py"])
@pytest.mark.skipif(not KB_SCRIPTS.exists(), reason="Jogakbo knowledge-base checkout not present")
def test_same_as_canonical(name):
    """These engines are verbatim copies of the Jogakbo knowledge-base scripts (source of truth)."""
    mine = (ENGINES / name).read_text(encoding="utf-8").replace("\r\n", "\n")
    theirs = (KB_SCRIPTS / name).read_text(encoding="utf-8").replace("\r\n", "\n")
    assert mine == theirs
