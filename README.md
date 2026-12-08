# SignalShelf

A reader opens a learning library with no clicks or history. Can a couple of interests give them a better shelf than the same “most popular” list everyone sees?

SignalShelf makes that comparison visible. It is a cold-start ML demo with an explainable six-card shelf, reversible reader feedback, and an optional diversity rule. The 36 learning cards cover systems, data engineering, ML, cloud, product engineering, and application security.

## Interview showcase

1. Start without interests to show the fallback. Choose **ML learner** to watch a completely new reader get a different shelf. Each card explains its topic match and includes its rank on the popularity baseline.
2. Click **More like this** to boost other cards that share the liked card’s topic, or **Hide** to remove an item. **Mix topics** shifts the shelf toward more variety, even if it means not showing the six individually highest-scoring items.
3. Switch to **Most popular** to show an unchanged control group. Switch back to see the session settings restored, or undo individual actions in the feedback area.
4. Split **Held-out ranking results** by number of declared interests. The sample count changes with the cohort, so you can see when a large score is based on few readers.

The front end keeps feedback only on the current page. It does not create a profile or retrain the model. Local preview and verification are in [RUN.md](docs/RUN.md); hosted deployment is described in [DEPLOY.md](docs/DEPLOY.md).

## How the ranking works

- **Cold-start model:** L2-regularized logistic regression with batch gradient descent. It scores candidates using direct and adjacent topic matches, article length, and training popularity. It does not need the reader’s click history.
- **Baseline:** Smoothed popularity from the training cohort. No tags, feedback, or mix setting influence the control.
- **Serving rules:** The personalized shelf applies a bounded boost to other cards with overlapping liked topics, excludes hidden cards, and can prefer at most two per primary topic. If there aren’t enough candidates, it fills remaining slots in score order. The rules do not change the trained weights or the benchmark.
- **Offline evaluation:** Use 180 generated readers for training and a disjoint set of 56 for evaluation. Item popularity is cross-fitted in five folds for model training and inferred from all training readers when ranking. Test labels do not enter the features, training, or serving rules.

| Cold-start method | NDCG@5 | Recall@5 |
| --- | ---: | ---: |
| Personalized | 0.5658 | 0.3855 |
| Popularity | 0.2862 | 0.1801 |

NDCG rewards relevant items appearing early; recall measures the share of all relevant items retrieved in the first five. Both are deterministic **synthetic** results, and this generator intentionally makes topic matches predictive. They verify the experiment, not an increase in real engagement. The feedback heuristic and diversity trade-off are shown interactively but are not part of these numbers.

The catalog is small and hand-tagged; the available explanations describe signals, not causality. A real rollout would need consented data, logged exposure, stronger baselines, and evaluation of multiple outcomes, including how well diversity and relevance coexist.

## Design

`recommender.py` contains the catalog, training and ranking logic; `http_routes.py` serves the same read-only responses to the dependency-free local app and the Vercel WSGI entry point; `web/` contains the browser interface. The trained parameters and holdout summary are fixed at startup. For each request, the service validates the bounded list of known topic/item IDs and applies its serving rules without mutable per-reader state.
