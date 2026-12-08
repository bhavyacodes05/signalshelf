# Run and verify SignalShelf

The demo needs Python 3.10+ and no app dependencies, credentials, or network services.

```powershell
py -3 app.py
```

Open [127.0.0.1:8082](http://127.0.0.1:8082). If the port is occupied, use `py -3 app.py --port 8092` and open port 8092 instead. On macOS/Linux replace `py -3` with `python3`. Press Ctrl+C when finished.

Run the built-in model and HTTP checks:

```powershell
py -3 -m unittest discover -s tests -v
```

Optional browser regression test (desktop and mobile viewport, real Chromium):

```powershell
py -3 -m pip install playwright
py -3 -m playwright install chromium
py -3 tests/browser_check.py
```

Set `SIGNALSHELF_CHROMIUM` to an existing Chromium executable only if you prefer a locally installed browser. The check starts its own instance of the documented app command on a temporary local port.
