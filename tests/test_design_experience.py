from datetime import datetime, timezone
import sys
import unittest
from unittest.mock import patch

if __package__:
    from .project_cli import ProjectCliTests, SCRIPTS
else:
    from project_cli import ProjectCliTests, SCRIPTS

with patch.object(sys, "path", [str(SCRIPTS), *sys.path]):
    from design_experience import check_record, neighbors, rank


NOW = datetime.now(timezone.utc)
CONTEXT = {"screen": "home"}
SOURCE = {"kind": "user", "ref": "home/R1"}
QUERY = {"tags": ["UI"], "context": CONTEXT}
FEEDBACK = {"id": "a", "tags": ["ui"], "choice": "grid", "outcome": "accepted", "evidence": "用户确认",
            "source": SOURCE, "applies_to": CONTEXT}


class RankingTests(unittest.TestCase):
    def test_jaccard_threshold_similarity_then_recency_and_limit(self):
        tags = ["ui", "mobile"]
        exact = dict(FEEDBACK, tags=tags)
        third = dict(FEEDBACK, tags=["ui", "desktop"])
        quarter = dict(FEEDBACK, tags=["ui", "desktop", "dark"])
        self.assertEqual(neighbors([exact, third, quarter], tags, CONTEXT, NOW), [exact, third])
        ties = [dict(third, id=str(i)) for i in range(9)]
        self.assertEqual(neighbors([exact, *ties], tags, CONTEXT, NOW), [exact, *reversed(ties[-7:])])

    def test_rank_only_candidates_against_neighborhood_mean(self):
        run = {"kind": "test", "ref": "home/test_layout"}
        history = [
            FEEDBACK,
            dict(FEEDBACK, id="b", outcome="rejected", evidence="用户否决"),
            dict(FEEDBACK, id="c", source=run, outcome="passed", evidence="验收通过"),
            dict(FEEDBACK, id="d", source=run, choice="list", outcome="failed"),
            dict(FEEDBACK, id="e", choice="hidden"),
        ]
        result = rank(history, dict(QUERY, candidates=["list", "new", " Grid ", "GRID"]))
        self.assertEqual(result["matches"], 5)
        self.assertAlmostEqual(result["baseline"], 1 / 5)
        rows = result["results"]
        self.assertEqual([r["choice"] for r in rows], ["grid", "new", "list"])
        for row, samples, value in zip(rows, [3, 0, 1], [1 / 3, 0, -1]):
            self.assertEqual(row["samples"], samples)
            self.assertAlmostEqual(row["value"], value)
            self.assertAlmostEqual(row["advantage"], value - 1 / 5)
        self.assertEqual(rows[0]["examples"], [
            {"id": "c", "outcome": "passed", "evidence": "验收通过", "source": run, "applies_to": CONTEXT},
            {"id": "b", "outcome": "rejected", "evidence": "用户否决", "source": SOURCE, "applies_to": CONTEXT},
        ])
        self.assertEqual(rows[1]["examples"], [])

    def test_reject_invalid_queries_and_feedback(self):
        for query in (None, {}, dict(QUERY, extra=True), dict(QUERY, tags=[]), dict(QUERY, tags="ui"),
                      dict(QUERY, candidates=[]), dict(QUERY, candidates=["x"] * 13)):
            with self.subTest(query=query), self.assertRaises(ValueError):
                rank([], query)
        for fields in ({"id": " "}, {"tags": [None]}, {"choice": "x\ny"}, {"outcome": "maybe"},
                       {"choice": "ß" * 41}, {"tags": ["ß" * 41]},
                       {"evidence": ""}, {"evidence": "x" * 161}, {"extra": "data"}):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                check_record(dict(FEEDBACK, **fields))


class DesignExperienceTests(ProjectCliTests):
    def feedback(self, *args, scope="design", **kwargs):
        return self.invoke_json("design_experience.py", "--scope", scope, *args, **kwargs)

    def test_cold_reads_create_nothing_and_rank_preserves_ties(self):
        self.assertEqual(self.feedback("list"), {"revision": 0, "records": []})
        self.assertEqual(self.feedback("rank", value=QUERY),
                         {"revision": 0, "matches": 0, "baseline": 0, "results": []})
        result = self.feedback("rank", value=dict(QUERY, candidates=["z", "b", "a", "c"]))
        self.assertEqual([r["choice"] for r in result["results"]], ["z", "b", "a"])
        self.assertFalse(self.home.exists())

    def test_clear_is_scoped_to_resolved_project_and_kind(self):
        self.feedback("record", "0", value=FEEDBACK)
        self.feedback("record", "0", scope="theme", value=dict(FEEDBACK, choice="dark"))
        self.feedback("record", "0", project=self.other, value=dict(FEEDBACK, choice="list"))
        self.assertEqual(self.feedback("clear", "1", project="../app"), {"revision": 2, "count": 0})
        self.assertEqual(self.feedback("rank", value=QUERY),
                         {"revision": 2, "matches": 0, "baseline": 0, "results": []})
        for options, choice in (({"scope": "theme"}, "dark"), ({"project": self.other}, "list")):
            result = self.feedback("rank", value=QUERY, **options)
            self.assertEqual(result["revision"], 1)
            self.assertEqual([r["choice"] for r in result["results"]], [choice])

    def test_duplicate_correction_and_forget_by_id(self):
        self.feedback("record", "0", value=FEEDBACK)
        second = dict(FEEDBACK, id="b")
        self.feedback("record", "1", value=second)
        duplicate = dict(FEEDBACK, choice=" GRID ", tags=["ui", "UI"])
        self.assertEqual(self.feedback("record", "2", value=duplicate), {"revision": 2, "count": 2})
        self.assertEqual(self.feedback("list"), {
            "revision": 2, "records": [dict(second, status="active"), dict(FEEDBACK, status="active")],
        })
        correction = dict(FEEDBACK, outcome="rejected", evidence="用户改选")
        self.assertEqual(self.feedback("record", "2", value=correction), {"revision": 3, "count": 2})
        self.assertEqual(self.feedback("list"), {
            "revision": 3, "records": [dict(correction, status="active"), dict(second, status="active")],
        })
        self.assertEqual(self.feedback("rank", value=QUERY)["baseline"], 0)
        self.assertEqual(self.feedback("forget", "3", "b"), {"revision": 4, "count": 1})
        result = self.feedback("rank", value=QUERY)
        self.assertEqual(result["baseline"], -1)
        self.assertEqual(result["results"][0]["examples"][0]["evidence"], "用户改选")

    def test_invalid_or_stale_mutations_preserve_history(self):
        self.feedback("record", "0", value=FEEDBACK)
        saved = self.feedback("rank", value=QUERY)
        for args in (("record", "0"), ("forget", "0", "a"), ("clear", "0")):
            self.feedback(*args, value=dict(FEEDBACK, id="b"), error="stale revision")
        self.feedback("forget", "1", "missing", error="unknown feedback ID")
        self.feedback("record", "1", value=QUERY, error="feedback requires")
        self.feedback("record", "1", error="Expecting value")
        self.assertEqual(self.feedback("rank", value=QUERY), saved)


if __name__ == "__main__":
    unittest.main()
