from playwright.sync_api import sync_playwright
import time
import urllib.request

BASE_URL = "http://localhost:8050"

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page()
    page.goto(BASE_URL)
    time.sleep(2)
    page.screenshot(path="frontend_ready.png")
    browser.close()
