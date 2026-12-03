"""Screenshots of every mock: desktop (1440x900) and an iPhone-sized phone, full page."""
import glob, os
from playwright.sync_api import sync_playwright
HERE = os.path.dirname(os.path.abspath(__file__))
with sync_playwright() as p:
    b = p.chromium.launch(executable_path='/opt/pw-browsers/chromium', args=['--no-sandbox'])
    desk = b.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=1)
    phone = b.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
    for f in sorted(glob.glob(os.path.join(HERE, "[0-9]-*.html"))):
        base = f[:-5]
        for pg, suffix, full in ((desk, "", False), (phone, "-mobile", False), (phone, "-mobile-full", True)):
            pg.set_viewport_size({"width": pg.viewport_size["width"], "height": 900 if pg is desk else 844})
            pg.goto("file://" + f); pg.wait_for_timeout(700)
            if full:  # a viewport as tall as the page, so the fixed tab bar sits at the bottom
                pg.set_viewport_size({"width": 390, "height": pg.evaluate("document.documentElement.scrollHeight")})
                pg.wait_for_timeout(200)
            pg.screenshot(path=base + suffix + ".png")
    b.close()
