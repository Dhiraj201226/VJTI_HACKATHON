import asyncio
import os
from playwright.async_api import async_playwright

TARGET_URL = "https://gr.maharashtra.gov.in/1145/Government-Resolutions"
OUTPUT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "page_dump.html"))

async def dump_page():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        print(f"Navigating to {TARGET_URL}...")
        await page.goto(TARGET_URL)
        await page.wait_for_timeout(5000)
        
        content = await page.content()
        with open(OUTPUT, "w", encoding="utf-8") as f:
            f.write(content)
            
        print(f"Page dumped to {OUTPUT}")
        await browser.close()

if __name__ == "__main__":
    asyncio.run(dump_page())
