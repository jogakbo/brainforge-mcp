"""0.3 engine sync with the canonical rules (Jogakbo knowledge-base `scripts/`).

The knowledge-base copy is canonical: rules are made and tried there on a wiki that
an agent edits daily, then ported here in general form. These tests pin the ported
behaviour so a later edit cannot silently drop it.
  - wiki_lint: a quoted date ("2026-12-11") is the same YAML value (KB f506217)
  - link_review: hub-only link proposals are refused unless --hub-ok (KB D36, ddd6a51)
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ENG = Path(__file__).resolve().parent.parent / "src" / "llm_wiki_mcp" / "engines"
sys.path.insert(0, str(ENG))
import link_review  # noqa: E402
import wiki_lint  # noqa: E402


def page(root: Path, rel: str, fm: str, body: str = "text") -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(f"---\n{fm}\n---\n{body}\n", encoding="utf-8")


class QuotedDate(unittest.TestCase):
    def test_quoted_date_is_valid(self):
        self.assertEqual(wiki_lint.check_dates('created: "2026-12-11"\n'), [])
        self.assertEqual(wiki_lint.check_dates("created: '2026-12-11'\n"), [])
        self.assertTrue(wiki_lint.check_dates("created: 2026/12/11\n"))


class HubRule(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        page(root, "concepts/rl.md", "title: RL\ntype: concept\nslug: rl")
        page(root, "concepts/grpo.md", "title: GRPO\ntype: concept\nslug: grpo")
        for i in range(4):   # four pages link to `rl` -> it becomes an auto hub
            page(root, f"references/p{i}.md", f"title: P{i}\ntype: reference\nslug: p{i}\nrelated: [rl]")
        page(root, "references/new.md", "title: New\ntype: reference\nslug: new")
        self.r = link_review.Review(root, root / "ledger.json", ["reference"], ["concept"], hubs=[])

    def tearDown(self):
        self.tmp.cleanup()

    def test_most_linked_concept_is_a_hub(self):
        self.assertIn("rl", self.r.hubs)
        self.assertNotIn("grpo", self.r.hubs)

    def test_hub_only_proposal_refused(self):
        self.assertEqual(self.r.propose("new", "rl", "uses RL"), 1)
        self.assertFalse(self.r.ledger.exists())

    def test_hub_ok_and_specific_concept_accepted(self):
        self.assertEqual(self.r.propose("new", "rl", "about RL itself", hub_ok=True), 0)
        self.assertEqual(self.r.propose("new", "rl,grpo", "improves GRPO"), 0)

    def test_user_listed_hub(self):
        r = link_review.Review(self.r.wiki, self.r.ledger, ["reference"], ["concept"], hubs=["grpo"])
        self.assertTrue(r.is_hub_only(["grpo"]))


if __name__ == "__main__":
    unittest.main()
