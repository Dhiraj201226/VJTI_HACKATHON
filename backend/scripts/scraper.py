import asyncio
import os
import time
from playwright.async_api import async_playwright

DOWNLOAD_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "mahGRs", "raw_pdfs"))
os.makedirs(DOWNLOAD_DIR, exist_ok=True)

TARGET_URL = "https://gr.maharashtra.gov.in/1145/Government-Resolutions"

async def download_grs():
    async with async_playwright() as p:
        # Launch Chromium (set headless=False if you want to watch it work!)
        browser = await p.chromium.launch(headless=False)
        
        # We use a context that automatically accepts downloads and routes them to our folder
        context = await browser.new_context(accept_downloads=True)
        page = await context.new_page()
        
        print(f"Navigating to {TARGET_URL}...")
        await page.goto(TARGET_URL)
        
        # Give the site a few seconds to fully load the ASP.NET components
        await page.wait_for_timeout(5000)
        
        print("Searching for GR download links...")
        
        total_downloaded = 0
        current_page = 1
        
        while True:
            print(f"--- Scraping Page {current_page} ---")
            
            # The GR site usually has download links inside tables.
            # We look for anchor tags that contain '.pdf' OR have a title containing 'Download' OR have a class for download buttons.
            # You may need to tweak this selector if the Maharashtra portal updates their UI.
            download_links = await page.locator("a[href$='.pdf']").all()
            
            print(f"Found {len(download_links)} potential GR documents on this page.")
            
            for idx, link_element in enumerate(download_links):
                try:
                    href = await link_element.get_attribute("href")
                    if href:
                        from urllib.parse import urljoin
                        href = urljoin("https://gr.maharashtra.gov.in/", href)
                            
                        # Download directly via HTTP GET
                        response = await page.request.get(href)
                        pdf_data = await response.body()
                        
                        filename = os.path.join(DOWNLOAD_DIR, f"scraped_gr_pg{current_page}_{idx}.pdf")
                        with open(filename, "wb") as f:
                            f.write(pdf_data)
                            
                        print(f"Downloaded: {filename}")
                        total_downloaded += 1
                except Exception as e:
                    # Replace unsupported unicode chars like right-arrows in the Playwright trace so Windows terminal doesn't crash
                    safe_error = str(e).encode('ascii', 'ignore').decode('ascii')
                    print(f"Failed to download link {idx}: {safe_error}")
            
            # Now look for the "Next" pagination button to go to the next page of GRs
            # Now look for the "Next" pagination button to go to the next page of GRs
            # We dumped the HTML and discovered the site uses Marathi localized numbers and a specific ID!
            next_button = page.locator("#SitePH_ucPaging_lnkNext")
            
            if await next_button.count() > 0 and await next_button.first.is_visible():
                print("Moving to next page...")
                await next_button.first.click()
                await page.wait_for_timeout(3000) # Wait for next page to load
                current_page += 1
            else:
                print("No more pages found. Scraping complete!")
                break
                
        print(f"\nSuccessfully downloaded {total_downloaded} GRs to {DOWNLOAD_DIR}")
        await browser.close()

if __name__ == "__main__":
    asyncio.run(download_grs())
