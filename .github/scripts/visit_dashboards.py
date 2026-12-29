"""Open every Streamlit dashboard shown on ayrhills.com, and wake any that is asleep.

Streamlit puts an app to sleep after 12 hours without visitors. Only a real browser counts as a
visitor, because the page has to connect to the app. The addresses are read from the website, so a
dashboard added to ayrhills.com/dashboards is visited without a change here.

    python visit_dashboards.py            visit the dashboards on the website
    python visit_dashboards.py URL ...    visit these addresses instead
"""

import asyncio
import os
import re
import sys
from urllib.parse import urljoin, urlsplit

from playwright.async_api import async_playwright

LIST_PAGE = "https://ayrhills.com/dashboards"
STREAMLIT = re.compile(r"https://[a-z0-9-]+\.streamlit\.app")
WAKE_BUTTON = re.compile("get this app back up", re.I)
READY_SECONDS = 240  # a sleeping app has to install and start again
STAY_SECONDS = 15
TRIES = 2


async def find_dashboards(browser):
    """The Streamlit addresses on the dashboards page and on the pages it links to."""
    page = await browser.new_page()
    try:
        await page.goto(LIST_PAGE, wait_until="domcontentloaded", timeout=60_000)
        found = set(STREAMLIT.findall(await page.content()))
        links = await page.locator("a[href]").evaluate_all("all => all.map(a => a.href)")
        site = urlsplit(LIST_PAGE).netloc
        pages = {
            urljoin(link, urlsplit(link).path)
            for link in links
            if urlsplit(link).netloc == site and "labor-market" in link
        }
        for address in sorted(pages):
            await page.goto(address, wait_until="domcontentloaded", timeout=60_000)
            here = set(STREAMLIT.findall(await page.content()))
            if not here:
                raise RuntimeError(f"No Streamlit address found on {address}")
            found |= here
        return sorted(found)
    finally:
        await page.close()


async def visit(browser, address):
    """Wait until the dashboard itself is on screen. Returns whether it had to be woken."""
    page = await browser.new_page()
    woken = False
    try:
        await page.goto(address, wait_until="domcontentloaded", timeout=60_000)
        for _ in range(READY_SECONDS):
            wake = page.get_by_role("button", name=WAKE_BUTTON)
            if not woken and await wake.count():
                await wake.first.click()
                woken = True
            for frame in page.frames:
                # The dashboard runs in a frame inside Streamlit's page, so look in each one.
                if STREAMLIT.match(frame.url) and await frame.locator(
                    '[data-testid="stApp"] h1'
                ).count():
                    if await frame.locator('[data-testid="stException"]').count():
                        raise RuntimeError("the dashboard shows an error")
                    await asyncio.sleep(STAY_SECONDS)
                    return woken
            await asyncio.sleep(1)
        raise RuntimeError(f"the dashboard did not appear within {READY_SECONDS} seconds")
    finally:
        await page.close()


async def visit_with_retry(browser, address):
    was_asleep = False
    for attempt in range(1, TRIES + 1):
        try:
            was_asleep = await visit(browser, address) or was_asleep
            print(f"{'Woken' if was_asleep else 'Awake'}: {address}", flush=True)
            return True
        except Exception as problem:
            print(f"Try {attempt} failed: {address}: {problem}", flush=True)
    return False


async def main(addresses):
    async with async_playwright() as playwright:
        # BROWSER_PATH is only for running this where Playwright's own browser is not installed.
        browser = await playwright.chromium.launch(
            executable_path=os.environ.get("BROWSER_PATH") or None
        )
        addresses = addresses or await find_dashboards(browser)
        if not addresses:
            raise SystemExit("No dashboards found on the website")
        results = await asyncio.gather(*(visit_with_retry(browser, a) for a in addresses))
        await browser.close()
    if not all(results):
        raise SystemExit("At least one dashboard could not be opened")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:]))
