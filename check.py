"""Open the MIFOTRA listings page, collect the jobs, and record which are new."""
import json, os, re, sys, time, hashlib
from datetime import datetime, timezone
from pathlib import Path

URL = os.environ.get("JOBS_URL", "https://recruitment.mifotra.gov.rw/applicant/advertisements")
TITLE = ("jobtitle", "positiontitle", "positionname", "postname", "jobname", "title", "position", "name")
ORG = ("institutionname", "institution", "organisation", "organization", "employer", "company")
DEADLINE = ("deadline", "closingdate", "enddate", "expirydate", "expirationdate", "applicationdeadline")
POSTS = ("numberofposts", "numberofpositions", "noofposts", "posts", "vacancies")

def norm(key):
    return re.sub(r"[^a-z]", "", key.lower())

def pick(item, names, depth=0):
    """Return the first matching text value, looking inside nested objects too."""
    keys = {norm(k): v for k, v in item.items()}
    for n in names:
        v = keys.get(n)
        if isinstance(v, (str, int)) and str(v).strip():
            return str(v).strip()
        if isinstance(v, dict):
            inner = pick(v, ("name", "title") + names, depth + 1)
            if inner:
                return inner
    if depth < 1:
        for v in keys.values():
            if isinstance(v, dict):
                found = pick(v, names, depth + 1) if names != TITLE else ""
                if found:
                    return found
    return ""

def lists_in(data):
    if isinstance(data, list):
        rows = [x for x in data if isinstance(x, dict)]
        if rows:
            yield rows
        for x in data:
            yield from lists_in(x)
    elif isinstance(data, dict):
        for x in data.values():
            yield from lists_in(x)

def extract(payloads):
    """A job list is any list whose rows have a title AND a deadline or institution."""
    jobs = {}
    for data in payloads:
        for rows in lists_in(data):
            for row in rows:
                title, org, end = pick(row, TITLE), pick(row, ORG), pick(row, DEADLINE)
                if not title or not (end or org):
                    continue
                key = str(row.get("id") or hashlib.sha1(f"{title}|{org}|{end}".encode()).hexdigest()[:12])
                jobs[key] = {"id": key, "title": title, "institution": org,
                             "deadline": end[:10], "posts": pick(row, POSTS)}
    return list(jobs.values())

def capture():
    from playwright.sync_api import sync_playwright
    payloads, seen = [], []
    def on_response(r):
        if "json" in r.headers.get("content-type", ""):
            try:
                payloads.append(r.json()); seen.append(r.url)
            except Exception:
                pass
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.on("response", on_response)
        page.goto(URL, wait_until="domcontentloaded", timeout=90000)
        time.sleep(20)
        text = page.inner_text("body")
        browser.close()
    return payloads, seen, text

def main():
    payloads, seen, text = capture()
    jobs = extract(payloads)
    if not jobs:  # keep the old list; save evidence so the reader can be fixed
        Path("debug.json").write_text(json.dumps(
            {"urls": seen, "page_text": text[:5000], "data": payloads}, indent=1)[:200000])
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
