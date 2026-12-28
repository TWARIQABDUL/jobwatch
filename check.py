"""Open the MIFOTRA listings page, collect the jobs, and record which are new."""
import json, os, re, sys, time, hashlib
from datetime import datetime, timezone
from pathlib import Path

URL = os.environ.get("JOBS_URL", "https://recruitment.mifotra.gov.rw/applicant/advertisements")
NEXT = ('.ant-pagination-next:not(.ant-pagination-disabled), .p-paginator-next:not([disabled]), '
        'li.next:not(.disabled) a, li.page-item:not(.disabled) a[aria-label*="next" i], '
        'button[aria-label*="next" i]:not([disabled]), button:has-text("Next"):not([disabled])')

def iso(text):
    try:
        return datetime.strptime(text, "%b %d, %Y").date().isoformat()
    except ValueError:
        return text

def extract(text):
    """Read the job cards from the text shown on the page.
    Each card is: title, institution, VIEW JOB PROFILE, ..., Posted on, date, Deadline, date."""
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    marks = [i for i, l in enumerate(lines) if l.upper() == "VIEW JOB PROFILE" and i >= 2]
    jobs = []
    for n, i in enumerate(marks):
        card = lines[i:marks[n + 1] - 2 if n + 1 < len(marks) else i + 15]
        after = lambda label: next((card[k + 1] for k, l in enumerate(card[:-1]) if l.lower() == label), "")
        title, org = lines[i - 2], lines[i - 1]
        posted, end = iso(after("posted on")), iso(after("deadline"))
        key = hashlib.sha1(f"{title}|{org}|{posted}".encode()).hexdigest()[:12]
        jobs.append({"id": key, "title": title, "institution": org, "deadline": end, "posts": ""})
    return jobs

def capture():
    from playwright.sync_api import sync_playwright
    found, text = {}, ""
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        for attempt in range(1, 4):  # the site is sometimes slow to answer
            try:
                page.goto(URL, wait_until="domcontentloaded", timeout=120000)
                break
            except Exception as error:
                print(f"Attempt {attempt} of 3 failed: {str(error).splitlines()[0]}")
                if attempt == 3:
                    browser.close()
                    sys.exit("MIFOTRA did not respond. The old job list is kept; the next run will try again.")
                time.sleep(60)
        try:
            page.get_by_text("VIEW JOB PROFILE").first.wait_for(timeout=60000)
        except Exception:
            pass
        time.sleep(5)
        for _ in range(30):  # go through the pages of the list
            text = page.inner_text("body")
            fresh = [j for j in extract(text) if j["id"] not in found]
            found.update({j["id"]: j for j in fresh})
            button = page.locator(NEXT).first
            if not fresh or not button.count():
                break
            try:
                button.click(timeout=5000)
            except Exception:
                break
            time.sleep(3)
        total = re.search(r"NEW JOB ADVERTISEMENTS\s*\((\d+)\)", text, re.I)
        if total and len(found) < int(total.group(1)):
            print(f"WARNING: read {len(found)} of {total.group(1)} jobs. Send these lines to get it fixed:")
            print(page.evaluate("""() => [...document.querySelectorAll('[class*="paginat" i]')]
                .map(e => e.outerHTML).join('\\n').slice(0, 2000)"""))
        browser.close()
    return list(found.values()), text

def main():
    jobs, text = capture()
    if not jobs:  # keep the old list; save evidence so the reader can be fixed
        Path("debug.json").write_text(json.dumps({"page_text": text[:100000]}, indent=1))
        sys.exit("No jobs found. See debug.json.")
    path = Path("docs/jobs.json")
    old = json.loads(path.read_text()) if path.exists() else {"jobs": []}
    first_seen = {j["id"]: j["first_seen"] for j in old["jobs"]}
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    new = [j for j in jobs if j["id"] not in first_seen]
    for j in jobs:
        j["first_seen"] = first_seen.get(j["id"], now)
    path.write_text(json.dumps({"checked_at": now, "source": URL, "jobs": jobs}, indent=1, ensure_ascii=False))
    Path("new.md").unlink(missing_ok=True)
    if new and old["jobs"]:  # no alert on the very first run
        Path("new.md").write_text("".join(
            f"- {j['title']} | {j['institution']} | deadline {j['deadline']}\n".replace("@", "(at)") for j in new)
            + f"\n{URL}\n")
    print(f"{len(jobs)} jobs, {len(new)} new")

if __name__ == "__main__":
    main()
