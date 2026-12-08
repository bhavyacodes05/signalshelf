"""Optional UI verification, using a real Chromium via Playwright."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def browser_check(production: bool = False):
    # Run the WSGI callable that Vercel imports, or the dependency-free local CLI.
    if production:
        command = [sys.executable, "-c", """from wsgiref.simple_server import make_server
from vercel_app import app
with make_server("127.0.0.1", 0, app) as server:
    print(f"Serving at http://127.0.0.1:{server.server_port}", flush=True)
    server.serve_forever()
"""]
    else:
        command = [sys.executable, "app.py", "--port", "0"]
    with subprocess.Popen(
        command, cwd=ROOT,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    ) as server:
        try:
            entry = server.stdout.readline().strip().rsplit(" ", 1)[-1]
            if not entry.startswith("http://127.0.0.1:"):
                raise RuntimeError(f"Server failed to start: {server.stderr.read()}")
            binary = os.getenv("SIGNALSHELF_CHROMIUM")
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=binary)
                for width in (1280, 390):
                    page = browser.new_page(viewport={"width": width, "height": 900})
                    js_errors = []
                    page.on("pageerror", lambda error: js_errors.append(str(error)))
                    page.goto(entry)
                    health = page.request.get(f"{entry}/api/health")
                    assert health.ok and health.json() == {"status": "ok", "catalog_items": 36}
                    cards = page.locator("#recommendations li")
                    expect(cards).to_have_count(6)
                    expect(page.get_by_role("status")).to_contain_text("No interests yet")
                    original = cards.first.locator("h3").inner_text()
                    page.get_by_role("button", name="Machine Learning").click()
                    expect(page.get_by_role("status")).to_contain_text("Machine Learning")
                    expect(cards.first).to_contain_text("Direct match: Machine Learning")
                    assert original != cards.first.locator("h3").inner_text()
                    page.get_by_role("button", name="Most popular").click()
                    expect(page.get_by_role("status")).to_contain_text("Baseline:")
                    expect(cards.first.locator("h3")).to_have_text(original)
                    page.get_by_role("button", name="Personalized").click()
                    expect(cards.first).to_contain_text("Direct match:")
                    page.get_by_role("button", name="Cloud", exact=True).click()
                    page.get_by_role("button", name="Systems", exact=True).click()
                    expect(page.get_by_role("button", name="Data Engineering")).to_be_disabled()
                    page.get_by_role("button", name="Clear all").click()
                    expect(page.get_by_role("status")).to_contain_text("No interests yet")
                    expect(page.get_by_role("button", name="Data Engineering")).to_be_enabled()
                    page.get_by_role("button", name="ML learner").click()
                    expect(page.get_by_role("status")).to_contain_text("Machine Learning")
                    ranked_first = cards.first.locator("h3").inner_text()
                    page.get_by_role("button", name=f"More like this: {ranked_first}", exact=True).click()
                    expect(page.get_by_role("status")).to_contain_text("1 liked")
                    expect(page.get_by_role("button", name=f"Undo like: {ranked_first}")).to_be_visible()
                    page.get_by_role("button", name=f"Hide: {ranked_first}", exact=True).click()
                    expect(page.get_by_role("status")).to_contain_text("1 hidden")
                    expect(cards.get_by_role("heading", name=ranked_first, exact=True)).to_have_count(0)
                    page.get_by_role("checkbox", name="Mix topics").check()
                    expect(page.get_by_role("status")).to_contain_text("topic mix on")
                    expect(cards.filter(has_text="Moved up to vary topics").first).to_be_visible()
                    page.get_by_role("button", name="Most popular").click()
                    expect(page.get_by_role("status")).to_contain_text("Baseline:")
                    expect(page.get_by_role("checkbox", name="Mix topics")).to_be_disabled()
                    expect(cards.first.locator("h3")).to_have_text(original)
                    page.get_by_role("button", name="Personalized").click()
                    expect(page.get_by_role("status")).to_contain_text("1 hidden")
                    expect(page.get_by_role("checkbox", name="Mix topics")).to_be_checked()
                    page.get_by_role("button", name="Undo all").click()
                    expect(page.get_by_role("status")).not_to_contain_text("hidden")
                    expect(cards.get_by_role("heading", name=ranked_first, exact=True)).to_be_visible()
                    page.locator("#cohort").select_option("3")
                    expect(page.locator("#evaluation-detail")).to_contain_text("8 of 56")
                    expect(page.locator("#metrics")).to_contain_text("64.4%")
                    expect(page.locator("#metrics article")).to_have_count(2)
                    assert page.evaluate("document.documentElement.scrollWidth === window.innerWidth")
                    assert not js_errors, js_errors
                    page.close()
                browser.close()
        finally:
            server.terminate()
            server.wait(timeout=8)
    server_name = "Vercel WSGI entry point" if production else "dependency-free CLI"
    print(f"Chromium UI checks passed on the {server_name} at desktop and mobile widths.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--production", action="store_true", help="Serve the Vercel WSGI entry point locally.")
    browser_check(parser.parse_args().production)
