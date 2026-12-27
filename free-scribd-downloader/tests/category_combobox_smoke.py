"""Exercise real editable category controls in installed Windows UI.
Synthetic documents are queued paused; no URLs are acquired.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import sys
import tempfile
import traceback
from playwright.sync_api import expect, sync_playwright
from queue_edit_smoke import Engine

ALPHA="Research Alpha"
ARABIC="بحث ميداني"
NEW="New category"
URLS=["https://example.org/category-qa-1.pdf","https://example.org/category-qa-2.pdf"]

def run(args,scratch,screens,report):
    engine=None
    context=None
    errors=report["browser_errors"]
    def record(message):
        report["steps"].append(message)
        print("PASS:",message,flush=True)
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        def start(number):
            nonlocal engine,context
            engine=Engine(args,scratch,screens,number)
            context=browser.new_context(viewport={"width":1440,"height":1000})
            page=context.new_page()
            page.set_default_timeout(20000)
            page.on("pageerror",lambda err:errors.append(str(err)))
            page.on("dialog",lambda dialog:dialog.accept())
            page.goto(engine.url,wait_until="domcontentloaded")
            expect(page.locator("#statusNav [data-key=all]")).to_be_visible()
            if page.locator("html").get_attribute("lang")!="en":
                page.locator("#lang").click()
            expect(page.locator("html")).to_have_attribute("lang","en")
            return page
        def stop(page):
            page.locator("#menuExit").click()
            assert engine.proc.wait(timeout=30)==0
            context.close()
            engine.close()
        def toggle(page,field):
            page.locator(f'[aria-controls="{field}Options"].category-combo-toggle').click()
            expect(page.locator(f"#{field}Options")).to_be_visible()
        def option(page,field,value):
            return page.locator(f"#{field}Options [role=option]").filter(has_text=value)
        def create(page,url,category,choose_existing=False):
            page.locator("#add").click()
            expect(page.locator("#addDialog")).to_be_visible()
            page.locator("#links").fill(url)
            if choose_existing:
                toggle(page,"jobCategory")
                option(page,"jobCategory",category).click()
            else:
                page.locator("#jobCategory").fill(category)
            expect(page.locator("#jobCategory")).to_have_value(category)
            page.locator("#addPaused").check()
            page.locator("#submitAdd").click()
            expect(page.locator("#addDialog")).not_to_be_visible()
            found=[j for j in engine.state()["jobs"] if j["source"]==url]
            assert len(found)==1 and found[0]["status"]=="Paused" and found[0]["category"]==category
            return found[0]["id"]
        try:
            page=start(1)
            # No native clipboard changes are needed by this test. Keep it disabled.
            page.locator("#settings").click()
            page.locator("#clipboardMonitor").uncheck()
            page.locator('#settingsForm button[type=submit]').click()
            expect(page.locator("#settingsDialog")).not_to_be_visible()
            a=create(page,URLS[0],ALPHA)
            page.locator("#add").click()
            toggle(page,"jobCategory")
            expect(option(page,"jobCategory",ALPHA)).to_have_count(1)
            expect(option(page,"jobCategory","Uncategorized")).to_have_count(1)
            page.screenshot(path=str(screens/"01-add-dropdown.png"))
            page.locator("#jobCategory").press("Escape")
            expect(page.locator("#jobCategoryOptions")).not_to_be_visible()
            expect(page.locator("#addDialog")).to_be_visible()
            page.locator("[data-close=addDialog]").last.click()
            b=create(page,URLS[1],ARABIC)
            record("Add field accepts new English and Arabic names; arrow exposes remembered options, and Escape closes only the list")
            row=page.locator(f'#rows tr[data-id="{a}"]')
            row.dblclick()
            expect(page.locator("#editDialog")).to_be_visible()
            toggle(page,"editCategory")
            expect(option(page,"editCategory",ARABIC)).to_have_count(1)
            expect(option(page,"editCategory",ALPHA)).to_have_count(1)
            page.screenshot(path=str(screens/"02-edit-dropdown.png"))
            option(page,"editCategory",ARABIC).click()
            expect(page.locator("#editCategory")).to_have_value(ARABIC)
            page.locator("#editSubmit").click()
            expect(page.locator("#editDialog")).not_to_be_visible()
            assert engine.job(a)["category"]==ARABIC
            row.dblclick()
            expect(page.locator("#editDialog")).to_be_visible()
            page.locator("#editCategory").fill("Research")
            expect(page.locator("#editCategoryOptions")).to_be_visible()
            expect(page.locator("#editCategoryOptions [role=option]")).to_have_count(1)
            page.locator("#editCategory").press("ArrowDown")
            page.locator("#editCategory").press("Enter")
            expect(page.locator("#editCategory")).to_have_value(ALPHA)
            expect(page.locator("#editDialog")).to_be_visible()
            page.locator("#editSubmit").click()
            expect(page.locator("#editDialog")).not_to_be_visible()
            assert engine.job(a)["category"]==ALPHA
            record("Edit dropdown selects a saved option by mouse and filtered keyboard navigation; Enter selects without submitting")
            row.dblclick()
            page.locator("#editCategory").fill(NEW)
            page.locator("#editSubmit").click()
            expect(page.locator("#editDialog")).not_to_be_visible()
            assert engine.job(a)["category"]==NEW
            page.locator("#selectAll").check()
            page.locator("#category").click()
            expect(page.locator("#bulkCategoryDialog")).to_be_visible()
            toggle(page,"bulkCategory")
            option(page,"bulkCategory",ALPHA).click()
            expect(page.locator("#bulkCategory")).to_have_value(ALPHA)
            page.locator("#bulkCategorySubmit").click()
            expect(page.locator("#bulkCategoryDialog")).not_to_be_visible()
            assert all(j["category"]==ALPHA for j in engine.state()["jobs"])
            record("New category saved from edit; bulk dialog applies one existing category to both selected transfers")
            # The history persists even if all owning tasks are removed.
            if not page.locator("#selectAll").is_checked():page.locator("#selectAll").check()
            page.locator('[data-action=remove]').first.click()
            expect(page.locator("#rows tr[data-id]")).to_have_count(0)
            assert set(engine.state()["settings"]["categoryHistory"])=={ALPHA,ARABIC,NEW}
            stop(page)
            engine=None
            page=start(2)
            page.locator("#add").click()
            toggle(page,"jobCategory")
            for value in [ALPHA,ARABIC,NEW]:expect(option(page,"jobCategory",value)).to_have_count(1)
            page.screenshot(path=str(screens/"03-history-after-restart.png"))
            option(page,"jobCategory",NEW).click()
            expect(page.locator("#jobCategory")).to_have_value(NEW)
            page.locator("[data-close=addDialog]").last.click()
            assert not engine.state()["jobs"]
            assert not errors,errors
            stop(page)
            engine=None
            record("All category names remain selectable after deleting every transfer and restarting the installed engine")
            report["persistentHistory"]=True
            report["noRemoteAcquisition"]=True
        except BaseException:
            if context and context.pages:
                try:context.pages[0].screenshot(path=str(screens/"failure.png"),timeout=4000)
                except Exception:pass
            raise
        finally:
            if engine is not None:engine.close()
            browser.close()

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exe",type=Path,required=True)
    parser.add_argument("--report",type=Path,required=True)
    args=parser.parse_args()
    target=args.report.resolve()
    screens=target.parent/(target.stem+"-screenshots")
    screens.mkdir(parents=True,exist_ok=True)
    report={"ok":False,"platform":sys.platform,"steps":[],"browser_errors":[]}
    try:
        with tempfile.TemporaryDirectory(prefix="fsd-category-combo-") as temp:
            run(args,Path(temp).resolve(),screens,report)
        report["ok"]=True
    except BaseException:
        report["failure"]=traceback.format_exc()
        print(report["failure"],file=sys.stderr)
    finally:
        target.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    return 0 if report["ok"] else 1

if __name__=="__main__":raise SystemExit(main())
