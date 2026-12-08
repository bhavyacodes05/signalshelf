# SignalShelf

A reader opens a learning library for the first time. They have no clicks or history. Can three declared interests give them a better shelf than the same “most popular” list everyone gets?

SignalShelf is a local recommendation lab. Pick interests in the browser, see six recommendations with a reason on each card, and flip to the popularity baseline without losing your selection.

## Run it on Windows

Requires Python 3.10+; the app has no dependencies, keys, or network calls.

```powershell
py -3 app.py
```

Open [127.0.0.1:8082](http://127.0.0.1:8082). If the port is busy, pass `--port 8092`. On macOS/Linux use `python3`.

**60-second demo:** Start with no selected interests. Pick **Machine Learning** and **Data Engineering**. Read why the first card appeared, switch to **Most popular**, then switch back. Hit **Clear all** to show the fallback. The evaluation card above the shelf stays fixed because it describes an offline holdout, not your current click.

## How the ranking works

- **Personalized:** A logistic regression trained with L2 regularization and batch gradient descent scores the candidate articles from six features, including declared interest matches, article length, and historical item popularity. It sees no current user interactions.
- **Baseline:** Rank every reader’s shelf by smoothed popularity from the training cohort alone. This is also the no-interest fallback.
- **Evaluation:** Train on 180 generated readers and score 56 separately generated, held-out readers against the same 36-item catalog. Item popularity is cross-fitted in five folds for the model’s training rows and recomputed on the full training cohort for inference. The test labels never enter either ranking.

| Method | NDCG@5 | Recall@5 |
| --- | ---: | ---: |
| Personalized | 0.5658 | 0.3855 |
| Popularity | 0.2862 | 0.1801 |

These are deterministic **synthetic** results. The generator intentionally rewards relevant topics, so the comparison helps validate the prototype but is not proof of engagement gain or real-world generalization. NDCG measures how early the relevant items show up; recall measures how many of all relevant items appear in the first five.

There is no collection of user behavior, targeting, or production serving. The catalog is small and hand-tagged, it has no collaborative signals or long-term preferences, and the card reasons describe available signals rather than proving causality. A real study would need consented data, logged exposure, stronger baselines and evaluation with real readers.

## Verify

```powershell
py -3 -m unittest discover -s tests -v
```

Optional browser regression check (Playwright is for tests only; needs Chromium):

```powershell
py -3 -m pip install playwright
py -3 -m playwright install chromium
py -3 tests/browser_check.py
```

The browser check uses the same app command as above, picks its own local port, and verifies tag changes, baseline switching, reset, metrics, no page errors, and desktop/mobile layout.

The ranker and mock data live in `recommender.py`, the HTTP API in `app.py`, and the framework-free browser UI in `web/`.
