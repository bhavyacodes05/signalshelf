import json
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import urlopen

from app import make_server
from recommender import SignalShelf, catalog, metrics_at_k, synthetic_sessions


class RecommenderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.shelf = SignalShelf()

    def test_empty_profile_falls_back_to_popularity(self):
        self.assertEqual(
            self.shelf.recommendations((), "personalized"),
            self.shelf.recommendations((), "popular"),
        )

    def test_personalized_rank_changes_and_explains_a_direct_match(self):
        ml = self.shelf.recommendations(("ml",), "personalized")
        cloud = self.shelf.recommendations(("cloud",), "personalized")
        self.assertNotEqual(ml[0]["id"], cloud[0]["id"])
        self.assertEqual(ml[0]["topic"], "ml")
        self.assertIn("Direct match: Machine Learning", ml[0]["reasons"])

    def test_popularity_baseline_ignores_interest(self):
        self.assertEqual(
            self.shelf.recommendations(("systems",), "popular"),
            self.shelf.recommendations(("cloud",), "popular"),
        )

    def test_training_and_test_sessions_are_disjoint_and_reproducible(self):
        records = catalog()
        a = synthetic_sessions(records, "train", 6, 82)
        b = synthetic_sessions(records, "test", 6, 299)
        self.assertFalse({s.id for s in a} & {s.id for s in b})
        self.assertEqual(a, synthetic_sessions(records, "train", 6, 82))
        self.assertNotEqual(a[0].relevant, b[0].relevant)

    def test_metric_rewards_earlier_hits_and_penalizes_recall_misses(self):
        ndcg_top, recall = metrics_at_k(["a", "x", "b"], frozenset({"a", "b"}), 2)
        ndcg_late, _ = metrics_at_k(["x", "a", "b"], frozenset({"a", "b"}), 2)
        self.assertGreater(ndcg_top, ndcg_late)
        self.assertEqual(recall, .5)
        self.assertEqual(metrics_at_k(["a", "b"], frozenset({"a", "b"}), 2), (1., 1.))

    def test_baseline_and_personalized_share_held_out_eval(self):
        stats = self.shelf.metrics
        self.assertEqual((stats["training_users"], stats["test_users"], stats["evaluated_users"]), (180, 56, 56))
        self.assertEqual(stats, SignalShelf().metrics)
        self.assertGreater(stats["methods"]["personalized"]["ndcg"], stats["methods"]["popular"]["ndcg"])


    def test_feedback_boosts_other_candidates_but_not_the_exact_liked_card(self):
        initial = self.shelf.recommendations((), "personalized")
        changed = self.shelf.recommendations((), "personalized", liked=("cloud-2",))
        self.assertNotEqual([i["id"] for i in initial], [i["id"] for i in changed])
        self.assertTrue(any(any("Matches liked topics: Cloud" in reason for reason in i["reasons"])
                            for i in changed if i["id"] != "cloud-2"))
        self.assertEqual(self.shelf.feedback_boost(self.shelf.by_id["cloud-2"], ("cloud-2",)), (0., ()))
        other = self.shelf.by_id["cloud-1"]
        self.assertEqual(self.shelf.feedback_boost(other, ("cloud-2",)),
                         self.shelf.feedback_boost(other, ("cloud-2", "cloud-3", "cloud-4")))

    def test_mix_and_hide_only_apply_to_personalized_view(self):
        original = self.shelf.recommendations(("ml",), "personalized")
        hidden = (original[0]["id"],)
        mixed = self.shelf.recommendations(("ml",), "personalized", hidden=hidden, diverse=True)
        self.assertNotIn(hidden[0], [i["id"] for i in mixed])
        self.assertEqual(len(mixed), 6)
        self.assertLessEqual(max(sum(i["topic"] == key for i in mixed)
                                 for key in {i["topic"] for i in mixed}), 2)
        self.assertTrue(any(i["unrestricted_rank"] > i["rank"] for i in mixed))
        baseline = self.shelf.recommendations(("ml",), "popular")
        self.assertEqual(baseline, self.shelf.recommendations(
            ("ml",), "popular", hidden=hidden, liked=("cloud-2",), diverse=True))

    def test_live_feedback_is_not_applied_to_evaluation_slices(self):
        baseline_metrics = json.dumps(self.shelf.metrics)
        self.shelf.recommendations(("ml",), "personalized", liked=("cloud-1",), hidden=("ml-1",), diverse=True)
        self.assertEqual(baseline_metrics, json.dumps(self.shelf.metrics))
        counts = [part["evaluated_users"] for part in self.shelf.metrics["slices"]]
        self.assertEqual(counts, [28, 20, 8])
        self.assertEqual(sum(counts), self.shelf.metrics["evaluated_users"])


class AppTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = make_server()
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def fetch(self, path):
        with urlopen(self.base + path, timeout=3) as resp:
            return resp.headers["Content-Type"], resp.read()

    def test_browser_entrypoint_and_assets(self):
        mime, html = self.fetch("/")
        self.assertIn("text/html", mime)
        self.assertIn(b'id="recommendations"', html)
        self.assertIn(b"/app.js", html)
        self.assertIn("javascript", self.fetch("/app.js")[0])
        self.assertIn("text/css", self.fetch("/style.css")[0])

    def test_recommendations_over_http(self):
        _, payload = self.fetch("/api/recommendations?tag=ml&tag=data&method=personalized")
        data = json.loads(payload)
        self.assertEqual(data["method"], "personalized")
        self.assertEqual(data["tags"], ["ml", "data"])
        self.assertEqual(len(data["items"]), 6)
        self.assertIn(data["items"][0]["topic"], {"ml", "data"})

    def test_invalid_input_is_rejected(self):
        for path in (
            "/api/recommendations?tag=wat",
            "/api/recommendations?tag=ml&tag=data&tag=cloud&tag=systems",
            "/api/recommendations?method=popular&method=personalized",
            "/api/recommendations?method=other",
            "/api/recommendations?unknown=one",
        ):
            with self.subTest(path=path), self.assertRaises(HTTPError) as error:
                self.fetch(path)
            self.assertEqual(error.exception.code, 400)

    def test_no_history_fallback_visible_in_api(self):
        _, payload = self.fetch("/api/recommendations?method=personalized")
        self.assertEqual(json.loads(payload)["method"], "popular")


    def test_session_reranking_over_http_and_control_group_stability(self):
        _, payload = self.fetch("/api/recommendations?tag=ml&like=cloud-2&hide=ml-1&diverse=1")
        data = json.loads(payload)
        self.assertEqual(data["applied_feedback"], {"liked": 1, "hidden": 1, "diverse": True})
        self.assertNotIn("ml-1", [i["id"] for i in data["items"]])
        self.assertIn("popularity_rank", data["items"][0])
        _, baseline = self.fetch("/api/recommendations?method=popular")
        _, same = self.fetch("/api/recommendations?method=popular&tag=ml&like=cloud-2&hide=ml-1&diverse=1")
        self.assertEqual(json.loads(baseline)["items"], json.loads(same)["items"])
        self.assertEqual(json.loads(same)["applied_feedback"], {"liked": 0, "hidden": 0, "diverse": False})

    def test_rejects_unrecognized_conflicting_or_excessive_feedback(self):
        for path in (
            "/api/recommendations?like=missing",
            "/api/recommendations?like=ml-1&hide=ml-1",
            "/api/recommendations?diverse=true",
            "/api/recommendations?diverse=1&diverse=0",
            "/api/recommendations?like=ml-1&like=ml-2&like=ml-3&like=ml-4&like=ml-5&like=ml-6&hide=cloud-1&hide=cloud-2&hide=cloud-3",
        ):
            with self.subTest(path=path), self.assertRaises(HTTPError) as error:
                self.fetch(path)
            self.assertEqual(error.exception.code, 400)


if __name__ == "__main__":
    unittest.main()
