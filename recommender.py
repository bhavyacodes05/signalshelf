"""A small, deterministic logistic ranker for zero-history recommendations."""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
import math
import random

TOPICS = {
    "systems": ("Systems", "SY"),
    "data": ("Data Engineering", "DE"),
    "ml": ("Machine Learning", "ML"),
    "cloud": ("Cloud", "CL"),
    "product": ("Product Engineering", "PE"),
    "security": ("App Security", "AS"),
}
COLLECTION = {
    "systems": [
        ("The Life of a Write", "data", "Trace a request from an API call through a write-ahead log."),
        ("A Queue with Receipts", "cloud", "Design acknowledgements and backpressure into a tiny job runner."),
        ("Outage at Platform 7", "cloud", "Walk through a cascading failure and decide where to cut retries."),
        ("Cache Me If You Can", "product", "Compare cache-aside with expiry using a busy event listing."),
        ("A Dictionary Across Machines", "security", "Reason about partitions using an isolated key-value store."),
        ("Reading p99", "data", "Spot the latency spike that disappears in the average."),
    ],
    "data": [
        ("The Pipeline That Lied", "ml", "Find a freshness issue hiding behind seemingly good metrics."),
        ("Exactly Once, Maybe", "systems", "Follow a duplicate event through delivery and deduplication."),
        ("Schema on a Moving Train", "cloud", "Evolve a live schema without breaking two downstream readers."),
        ("The Missing Hour", "product", "Reconcile a chart that quietly lost a batch of activity."),
        ("A Warehouse in Miniature", "cloud", "Build an incremental aggregate and test a backfill."),
        ("Trust the Join?", "ml", "Diagnose leakage introduced by an innocent-looking join."),
    ],
    "ml": [
        ("A Model That Says No", "product", "Choose when a prediction should defer to a human."),
        ("The Quiet Drift", "data", "Separate a change in inputs from a fall in model quality."),
        ("Search Without a History", "systems", "Build recommendations that work from a short list of interests."),
        ("A Forecast with Holes", "data", "Learn why low recorded sales can hide strong demand."),
        ("A Confidently Wrong Score", "security", "Read a reliability diagram and measure calibration."),
        ("An Embedding's Neighbourhood", "product", "See where similarity search succeeds and where it struggles."),
    ],
    "cloud": [
        ("Blue Meets Green", "systems", "Release a new service beside the old one and compare signals."),
        ("The Restore Drill", "security", "Test a backup by restoring it, not by checking a green icon."),
        ("Cloud Bill Detective", "product", "Find the cost spike in a mock metering feed."),
        ("Dead Letters at Dawn", "data", "Follow a poisoned job to a quarantine queue."),
        ("One Region Down", "systems", "Choose what a rented service should do during a regional outage."),
        ("A Bucket With Boundaries", "security", "Split object access by task and review the resulting permissions."),
    ],
    "product": [
        ("The Button Got Pressed Twice", "systems", "Make a repeated save feel predictable to a real user."),
        ("First Run, No History", "ml", "Design onboarding that asks for enough, but not too much."),
        ("Ten People, One Seat", "systems", "Explain a race condition to someone trying to book a ticket."),
        ("The Uncomfortable Metric", "data", "Review a product metric that rewards the wrong behaviour."),
        ("The Empty State", "ml", "Give a new user somewhere useful to go before the first event."),
        ("A Settings Page Worth Testing", "security", "Make the consequences of a permission change visible."),
    ],
    "security": [
        ("A Key Too Many", "cloud", "Prune unnecessary access in a fictional cloud account."),
        ("The Audit That Made Sense", "data", "Build a testable record of important configuration changes."),
        ("A Data Exit Interview", "product", "Plan deletion checks for a fictional account lifecycle."),
        ("Scope Before Sharing", "systems", "Explain tenant isolation using a sample API design."),
        ("A Safer Upload Box", "cloud", "Separate uploaded objects from application code and credentials."),
        ("Privacy by Footnote", "ml", "Choose what an ML service should and should not log."),
    ],
}
FEATURES = ("bias", "primary_match", "related_match", "both_tags", "popular", "beginner")
MAX_TAGS = 3
MAX_FEEDBACK = 8
DEMO_RESULT_COUNT = 6
DIVERSITY_SOFT_CAP = 2


@dataclass(frozen=True)
class Item:
    id: str
    title: str
    topic: str
    related: str
    description: str
    minutes: int


def catalog() -> tuple[Item, ...]:
    return tuple(
        Item(f"{topic}-{index + 1}", title, topic, related, description,
             (9, 14, 20, 17, 23, 12)[index])
        for topic, rows in COLLECTION.items()
        for index, (title, related, description) in enumerate(rows)
    )


@dataclass(frozen=True)
class Session:
    id: str
    interests: tuple[str, ...]
    relevant: frozenset[str]


def synthetic_sessions(items: tuple[Item, ...], prefix: str, count: int, seed: int) -> tuple[Session, ...]:
    """Generate complete mock exposure. Labels never appear in model features."""
    rng = random.Random(seed)
    result = []
    for number in range(count):
        tags = tuple(rng.sample(tuple(TOPICS), rng.choices((1, 2, 3), (45, 42, 13))[0]))
        result.append(Session(f"{prefix}-{number}", tags, frozenset(
            item.id for item in items
            if rng.random() < (
                .025 + .36 * (item.topic in tags) + .17 * (item.related in tags)
                + .085 * (item.minutes <= 12)
                + .09 * (item.topic == "systems")
            )
        )))
    return tuple(result)


def sigmoid(logit: float) -> float:
    return 1.0 / (1.0 + math.exp(-max(-30.0, min(30.0, logit))))


def dot(left: tuple[float, ...], right: tuple[float, ...]) -> float:
    return sum(a * b for a, b in zip(left, right))


def feature_vector(tags: tuple[str, ...], item: Item, popularity: float) -> tuple[float, ...]:
    primary, secondary = item.topic in tags, item.related in tags
    return 1., float(primary), float(secondary), float(primary and secondary), popularity, float(item.minutes <= 12)


def learn(groups: dict[tuple[float, ...], list[int]], observations: int) -> tuple[float, ...]:
    weights = [0.] * len(FEATURES)
    for _ in range(340):
        accum = [0.] * len(FEATURES)
        for values, (seen, positives) in groups.items():
            diff = positives - seen * sigmoid(dot(tuple(weights), values))
            for i, value in enumerate(values):
                accum[i] += diff * value
        for i in range(len(weights)):
            weights[i] += .70 * (accum[i] / observations - (.007 * weights[i] if i else 0))
    return tuple(weights)


def metrics_at_k(ranked: list[str], relevant: frozenset[str], k: int) -> tuple[float, float]:
    if not relevant:
        return 0., 0.
    hits = [item in relevant for item in ranked[:k]]
    dcg = sum(hit / math.log2(i + 2) for i, hit in enumerate(hits))
    ideal = sum(1 / math.log2(i + 2) for i in range(min(k, len(relevant))))
    return dcg / ideal, sum(hits) / len(relevant)


class SignalShelf:
    def __init__(self) -> None:
        self.items = catalog()
        self.by_id = {item.id: item for item in self.items}
        # User IDs and RNG streams are strictly separate. Both methods see the same test users and catalog.
        train = synthetic_sessions(self.items, "train", 180, 82)
        test = synthetic_sessions(self.items, "test", 56, 299)
        # Cross-fit item popularity: a training user's own relevance label can't influence that row's feature.
        full_counts = Counter(i for session in train for i in session.relevant)
        self.popularity = {item.id: (full_counts[item.id] + 1) / (len(train) + 2) for item in self.items}
        folds = [Counter(i for j, session in enumerate(train) if j % 5 == fold for i in session.relevant)
                 for fold in range(5)]
        groups = defaultdict(lambda: [0, 0])
        for idx, session in enumerate(train):
            fold = idx % 5
            for item in self.items:
                rate = (full_counts[item.id] - folds[fold][item.id] + 1) / (len(train) - len(train) // 5 + 2)
                key = feature_vector(session.interests, item, round(rate, 2))
                groups[key][0] += 1
                groups[key][1] += int(item.id in session.relevant)
        self.weights = learn(groups, len(train) * len(self.items))
        self.metrics = self.evaluate(test, len(train))

    def score(self, tags: tuple[str, ...], item: Item) -> float:
        return sigmoid(dot(self.weights, feature_vector(tags, item, self.popularity[item.id])))

    def ordered(self, tags: tuple[str, ...], method: str) -> list[Item]:
        if method == "personalized" and tags:
            return sorted(self.items, key=lambda item: (-self.score(tags, item), item.id))
        return sorted(self.items, key=lambda item: (-self.popularity[item.id], item.id))

    def evaluate(self, test: tuple[Session, ...], training_users: int) -> dict:
        """Summarize the fixed holdout; live feedback and diversity never enter it."""
        k = 5
        evaluated = tuple(session for session in test if session.relevant)
        if not evaluated:
            raise ValueError("No test sessions with a relevant item")
        observations = {
            method: [
                (len(s.interests), *metrics_at_k(
                    [i.id for i in self.ordered(s.interests, method)], s.relevant, k
                ))
                for s in evaluated
            ]
            for method in ("personalized", "popular")
        }

        def aggregate(tag_count: int | None = None) -> dict:
            methods = {}
            for method, values in observations.items():
                stats = [(ndcg, recall) for n, ndcg, recall in values
                         if tag_count is None or n == tag_count]
                methods[method] = {
                    "ndcg": round(sum(ndcg for ndcg, _ in stats) / len(stats), 4) if stats else None,
                    "recall": round(sum(recall for _, recall in stats) / len(stats), 4) if stats else None,
                }
            return methods

        return {
            "k": k, "training_users": training_users, "test_users": len(test),
            "evaluated_users": len(evaluated), "methods": aggregate(),
            "slices": [
                {"tags": count, "evaluated_users": sum(len(s.interests) == count for s in evaluated),
                 "methods": aggregate(count)}
                for count in range(1, MAX_TAGS + 1)
            ],
        }

    def feedback_boost(self, item: Item, liked: tuple[str, ...]) -> tuple[float, tuple[str, ...]]:
        """Bound the hand-tuned effect; repeated themes do not stack endlessly."""
        themes = {self.by_id[identifier].topic for identifier in liked}
        # Do not reward the exact liked card simply for matching its own label.
        if item.id in liked:
            return 0., ()
        direct = item.topic in themes
        secondary = item.related in themes
        used = tuple(topic for topic in (item.topic, item.related)
                     if topic in themes)
        return min(.55, .46 * direct + .24 * secondary), used

    @staticmethod
    def topical_mix(ranked: list[Item]) -> list[Item]:
        """Prefer at most two per topic; backfill by original rank if necessary."""
        preferred, overflow = [], []
        seen: Counter[str] = Counter()
        for item in ranked:
            if seen[item.topic] < DIVERSITY_SOFT_CAP:
                preferred.append(item)
                seen[item.topic] += 1
            else:
                overflow.append(item)
        return preferred + overflow

    def recommendations(
        self, tags: tuple[str, ...], method: str, *,
        liked: tuple[str, ...] = (), hidden: tuple[str, ...] = (), diverse: bool = False
    ) -> list[dict]:
        # Baseline is a genuine control: no session signals or exclusions may alter it.
        personal_view = method == "personalized"
        effective_method = "personalized" if personal_view and (tags or liked) else "popular"
        if not personal_view:
            liked, hidden, diverse = (), (), False

        popularity_ranks = {item.id: position for position, item in
                            enumerate(self.ordered((), "popular"), 1)}
        cold_start_ranks = {item.id: position for position, item in
                            enumerate(self.ordered(tags, effective_method if tags else "popular"), 1)}
        scored = {}
        for item in self.items:
            boost, themes = self.feedback_boost(item, liked)
            score = (sigmoid(dot(self.weights, feature_vector(tags, item, self.popularity[item.id])) + boost)
                     if effective_method == "personalized" else self.popularity[item.id])
            scored[item.id] = score, themes

        excluded = set(hidden)
        ranked = sorted((item for item in self.items if item.id not in excluded),
                        key=lambda item: (-scored[item.id][0], item.id))
        unrestricted_ranks = {item.id: position for position, item in enumerate(ranked, 1)}
        ordered = self.topical_mix(ranked) if diverse else ranked

        results = []
        for index, item in enumerate(ordered[:DEMO_RESULT_COUNT], 1):
            score, themes = scored[item.id]
            reasons = []
            if effective_method == "personalized":
                if item.topic in tags:
                    reasons.append(f"Direct match: {TOPICS[item.topic][0]}")
                if item.related in tags:
                    reasons.append(f"Related to: {TOPICS[item.related][0]}")
                if themes:
                    reasons.append("Matches liked topics: " + ", ".join(TOPICS[topic][0] for topic in themes))
            if diverse and unrestricted_ranks[item.id] > index:
                reasons.append("Moved up to vary topics")
            if not reasons:
                reasons.append("Popular in the mock training cohort" if effective_method == "popular"
                               else "No tag match; ranked on other learned signals")
            results.append({
                "id": item.id, "rank": index, "title": item.title, "topic": item.topic,
                "label": TOPICS[item.topic][0], "code": TOPICS[item.topic][1],
                "description": item.description, "minutes": item.minutes,
                # Keep the original score field stable; document how it differs from an adjusted rank.
                "score": round(score, 4), "reasons": reasons,
                "cold_start_rank": cold_start_ranks[item.id],
                "popularity_rank": popularity_ranks[item.id],
                "unrestricted_rank": unrestricted_ranks[item.id],
            })
        return results
