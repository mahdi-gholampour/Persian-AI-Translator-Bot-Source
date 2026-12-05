import base64
import hashlib
import json
from pathlib import Path
import sys
from playwright.sync_api import sync_playwright,expect

root=Path(sys.argv[1]).resolve()
with sync_playwright() as p:
    browser=p.chromium.launch()
    captures=[]
    for width,height in [(1280,900),(390,844)]:
        page=browser.new_page(viewport={"width":width,"height":height})
        page.goto((root/"walkthrough.html").as_uri())
        expect(page.locator("article")).to_have_count(6)
        expect(page.locator(".blocked")).to_contain_text("denied by allowlist")
        expect(page.locator(".reply").first).to_have_text("سلام، گزارش آماده است.")
        assert not page.evaluate("document.documentElement.scrollWidth>window.innerWidth")
        name=f"walkthrough-{width}.jpg"
        page.screenshot(path=str(root/name),type="jpeg",quality=82,full_page=True)
        raw=(root/name).read_bytes()
        captures.append({"file":name,"sha256":hashlib.sha256(raw).hexdigest()})
        b64=base64.b64encode(raw).decode("ascii")
        for i in range(0,len(b64),1000):
            print("TRANSLATOR_CAPTURE",name,b64[i:i+1000])
        page.close()
    browser.close()
(root/"browser-results.json").write_text(json.dumps(captures,indent=2)+"\n")
print("TRANSLATOR_BROWSER",json.dumps(captures))
