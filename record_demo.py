"""Automated Playwright demo recorder for TraceROI (saves a 1080p .webm video in demo_recordings/).

Prerequisites:
    pip install playwright
    playwright install chromium

Usage (with backend on :8000 and frontend on :3000):
    python record_demo.py
"""

from __future__ import annotations

from pathlib import Path
from playwright.sync_api import sync_playwright

BASE_URL = "http://localhost:3000"
VIDEO_DIR = Path("demo_recordings")


def main() -> None:
    VIDEO_DIR.mkdir(exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False, slow_mo=350)
        context = browser.new_context(
            viewport={"width": 1920, "height": 1080},
            record_video_dir=str(VIDEO_DIR),
            record_video_size={"width": 1920, "height": 1080},
        )
        page = context.new_page()

        # 1. Executive Dashboard (0:00 - 0:45)
        page.goto(BASE_URL, wait_until="networkidle")
        page.wait_for_timeout(4000)
        selects = page.locator("select")
        selects.nth(0).select_option("chatbot")
        page.wait_for_timeout(3000)
        selects.nth(0).select_option("")
        selects.nth(1).select_option("channel")
        page.wait_for_timeout(3000)
        selects.nth(1).select_option("industry")
        page.wait_for_timeout(3000)

        # 2. Transactions & Digital Twin (0:45 - 2:15)
        page.get_by_role("link", name="Transactions & Twin").click()
        page.wait_for_timeout(3000)

        # Ingest a live transaction
        page.get_by_role("button", name="Ingest Live Transaction").click()
        page.wait_for_timeout(2000)
        page.get_by_role("button", name="Ingest & Evaluate").click()
        page.wait_for_timeout(3500)

        # Inspect looped vs success transactions
        for tx_id in ("tx_chat_002", "tx_chat_001", "tx_ins_001"):
            btn = page.locator("button", has_text=tx_id).first
            if btn.count() > 0:
                btn.click()
                page.wait_for_timeout(3500)

        page.mouse.wheel(0, 450)
        page.wait_for_timeout(3000)
        page.mouse.wheel(0, -450)

        # 3. Visual Configuration Studio (2:15 - 3:30)
        page.get_by_role("link", name="Configuration Studio").click()
        page.wait_for_timeout(3000)

        for ind in ("Insurance", "Healthcare", "Chatbot"):
            item = page.locator("button", has_text=ind).first
            if item.count() > 0:
                item.click()
                page.wait_for_timeout(3000)

        page.mouse.wheel(0, 400)
        page.wait_for_timeout(2500)
        page.mouse.wheel(0, -400)

        # Briefly show Raw JSON toggle and switch back to Visual Studio
        page.get_by_role("button", name="Raw JSON").click()
        page.wait_for_timeout(2500)
        page.get_by_role("button", name="Visual Studio").click()
        page.wait_for_timeout(2500)

        # 4. Leakage Detector & What-If Simulator (3:30 - 4:45)
        page.get_by_role("link", name="Leakage & Simulator").click()
        page.wait_for_timeout(4000)
        page.mouse.wheel(0, 450)
        page.wait_for_timeout(2500)
        page.get_by_role("button", name="Run What-If Simulation").click()
        page.wait_for_timeout(4000)

        # 5. Return to Executive Dashboard for Wrap-Up (4:45 - 5:00)
        page.get_by_role("link", name="Executive Dashboard").click()
        page.wait_for_timeout(4000)

        video_path = page.video.path() if page.video else None
        context.close()
        browser.close()

        print(f"Demo recording saved to: {video_path}")


if __name__ == "__main__":
    main()
