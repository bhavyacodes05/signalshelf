# Deploy SignalShelf on Vercel

Import the Git repository from Vercel's **New Project** screen. If you cannot see it, grant the Vercel GitHub integration access to that repository, then retry.

| Vercel dashboard field | Value |
| --- | --- |
| Framework preset | Flask (also specified in `vercel.json`) |
| Root directory | Repository root (default, `./`) |
| Production branch | `main` |
| Build, install, and output-directory overrides | Off |
| Environment variables | None |

The [Vercel Python runtime](https://vercel.com/docs/functions/runtimes/python) detects the Flask dependency and loads `vercel_app:app` from `pyproject.toml`. It uses Python 3.12. The page, static assets, and API are served from the same origin; no second frontend project or rewrite is necessary.

The model starts from deterministic synthetic data in each new Python process. There is no database, writing to local disk, external API, background task, or persistence across instances. Page feedback is request input and is not retained by application code; the hosting platform has its own request and runtime logging policies.

After deploying, check `/api/health` for `{"status":"ok","catalog_items":36}`, open the homepage, select a reader preset, try **More like this** or **Hide**, and switch to **Most popular**. The hosted API should preserve the UI behavior of the local demo.

## Verify the hosting entry point locally

With Python 3.12, install the pinned Flask dependency from `pyproject.toml`, plus the browser test tools:

```powershell
py -3.12 -m pip install flask==3.1.3 playwright
py -3.12 -m playwright install chromium
py -3.12 tests/browser_check.py --production
```

This drives the exported WSGI app in Chromium, without a cloud deployment or credentials. For the dependency-free CLI, see [RUN.md](RUN.md).
