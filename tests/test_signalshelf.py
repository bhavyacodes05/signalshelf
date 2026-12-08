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


if __name__ == "__main__":
    unittest.main()
