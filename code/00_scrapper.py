import re
import time
from datetime import date
from pathlib import Path
from urllib.parse import urljoin, urlparse

import pandas as pd
import requests
from bs4 import BeautifulSoup

MIC = "https://www.soumu.go.jp/senkyo/senkyo_s/links/senkan/index.html"
HEADERS = {"User-Agent": "Mozilla/5.0 (academic research; DATASCI507)"}

KEYWORDS = ("衆議院", "総選挙", "選挙公報", "過去の選挙", "選挙結果")

# NOTE: this line only works if the url dataset has been made at step 2
# data = pd.read_csv("data/raw_bulletins/electoral_commission_url.csv")


# =============================================================================
# Stage 1: prefecture_homepages()
# -----------------------------------------------------------------------------
# - Fetch the MIC page, fix the encoding (r.apparent_encoding), parse with bs4
# - Keep links whose text ends in "選挙管理委員会"
# - Skip duplicates / blank names
# TEST: len(result) == 47; first entry is 北海道, last is 沖縄
# =============================================================================
def prefecture_homepages():
    response = requests.get(url=MIC, headers=HEADERS)
    response.encoding = response.apparent_encoding

    text = BeautifulSoup(response.text, "html.parser")

    prefs = {}
    for element in text.find_all("a", href=True):
        obj = element.get_text(strip=True)
        if obj.endswith("選挙管理委員会") == True:
            prefs[obj] = element["href"]

    return prefs  # 47 entries, in JIS order, so the index + 1 = pref_code


prefecture_homepages()

# =============================================================================
# Stage 2: save to data/prefectures.csv  (pref_code, name, url)
# -----------------------------------------------------------------------------
# - Write the dict out once, then fix by hand the 3 broken URLs:
#   愛知 (403), 兵庫 (403), 長崎 (404)
# TEST: open the CSV, 47 rows, every URL loads in a browser
# =============================================================================

fetched = prefecture_homepages()

prefecture = []
for i in fetched.keys():
    prefecture.append(i.removesuffix("選挙管理委員会"))

data = pd.DataFrame(
    {
        "prefecture": prefecture,
        "electoral_commission": list(fetched.keys()),
        "url": list(fetched.values()),
    }
)

# Save the url for easier replication
data.to_csv("data/raw_bulletins/electoral_commission_url.csv")

# Test url to find broken ones
for url in data["url"]:
    try:
        r = requests.get(url=url, headers=HEADERS, timeout=20)
        print(url, r.status_code)
    except requests.exceptions.RequestException as e:
        print(url, "ERROR", type(e).__name__)

# NOTE: Hyogo and Nagasaki return 403 and 404
# Nagasaki doesn't have the electoral bulletins

hyogo_url = "https://web.pref.hyogo.lg.jp/si01/pa25_000000001.html"
data.loc[data["prefecture"] == "兵庫県", "url"] = hyogo_url

# Identifying if the url works
data["source"] = "crawl"
data.loc[data["prefecture"] == "長崎県", "source"] = "go2senkyo"

# =============================================================================
# Stage 3: page_links(url)
# -----------------------------------------------------------------------------
# - Return a list of {"text": ..., "url": ...} for every <a href> on the page
# - Use urljoin so relative links become absolute
# TEST: run on the 福島 homepage; all URLs start with http(s)://
# =============================================================================

url = "http://www.pref.chiba.lg.jp/senkan/index.html"


def page_links(test_url):
    response = requests.get(url=test_url, headers=HEADERS)
    response.encoding = response.apparent_encoding
    text = BeautifulSoup(response.text, "html.parser")

    items = text.find_all("a", href=True)

    links = []
    for link in text.find_all("a", href=True):
        key = link.get_text(strip=True)

        # Surrounding text: the table row or list item the link sits in.
        # Some sites (e.g. Fukushima) put "第1区" in another cell of the row.
        container = link.find_parent("tr") or link.find_parent("li") or link.parent
        context = container.get_text(" ", strip=True) if container else ""

        # Nearest text ABOVE the link mentioning a district or 比例.
        # Some sites (e.g. Niigata) put "新潟県第1区" in a heading above the links.
        above = link.find_previous(string=re.compile(r"\d+\s*区|比例"))
        label = above.strip() if above else ""

        links.append(
            {
                "text": key,
                "url": urljoin(test_url, link["href"]),
                "context": context,
                "label": label,
            }
        )

    return links


# =============================================================================
# Stage 4: crawl(start_url, max_depth)
# -----------------------------------------------------------------------------
# - Breadth-first search: queue of (url, depth), a `seen` set, a depth limit
# - Only follow links that stay on the same domain (urlparse(...).netloc)
#   AND whose text contains one of KEYWORDS
# - time.sleep(1) between requests
# - Keep pages that have .pdf links with "公報" in the link text
# TEST: 福島 only, max_depth=2 -> finds the 選挙公報 page you found by hand
# =============================================================================


def crawl(start_url, max_depth=2):
    domain = urlparse(start_url).netloc  # e.g. www.pref.fukushima.lg.jp

    queue = [(start_url, 0)]  # pages still to visit, with their click depth
    seen = {start_url}  # pages already queued, so we never visit twice
    found = []  # pages that contain bulletin PDFs (the result)

    while queue:
        url, depth = queue.pop(0)  # take the oldest page first

        try:
            links = page_links(url)
        except Exception as e:  # dead link, timeout... skip and continue
            print("ERROR", url, type(e).__name__)
            continue

        # 1. Does this page have bulletin PDFs? If so, remember it.
        for link in links:
            if link["url"].lower().endswith(".pdf") and "公報" in link["text"]:
                found.append(url)
                print("FOUND", url)
                break

        # 2. Stop going deeper once we've reached the depth limit.
        if depth >= max_depth:
            continue

        # 3. Queue the promising links: same site + keyword in the link text.
        for link in links:
            same_site = urlparse(link["url"]).netloc == domain
            has_keyword = any(word in link["text"] for word in KEYWORDS)

            if same_site and has_keyword and link["url"] not in seen:
                seen.add(link["url"])
                queue.append((link["url"], depth + 1))

        time.sleep(1)

    return found


# =============================================================================
# Stage 5: extract_bulletins(links)   (regex; Claude only as a fallback)
# -----------------------------------------------------------------------------
# - Keep .pdf links with 公報 in the text, skip 比例
# - District number from "N区" in the link text
# - 小選挙区 only (ignore 比例代表 / 国民審査)
# TEST: Hyogo page -> 12 entries, districts 1-12, no 比例 file
#       (careful: 10増10減 changed counts between the 49th and 50th)
# =============================================================================


def extract_bulletins(links):
    bulletins = []

    for link in links:
        text = link["text"]
        url = link["url"]

        # Step 2: keep only district bulletin PDFs
        if not url.lower().endswith(".pdf"):
            continue
        if "公報" not in text or "比例" in text:
            continue

        # Step 3: district number from "N区" (also matches full-width １区)
        m = re.search(r"(\d+)区", text)
        if m is None:  # not in the link text -> look in the table row / list item
            m = re.search(r"(\d+)区", link.get("context", ""))
        if m is None:  # still nothing -> nearest heading above the link
            label = link.get("label", "")
            if "比例" in label:  # the closest heading is the 比例 section
                continue
            m = re.search(r"(\d+)\s*区", label)
        if m is None:
            print("NO DISTRICT:", text, url)  # check these by hand
            continue

        # Step 4: build the output
        bulletins.append({"district": int(m.group(1)), "url": url})

    return bulletins


# Election days of the elections we collect
ELECTIONS = {
    49: date(2021, 10, 31),
    50: date(2024, 10, 27),
    51: date(2026, 2, 8),
}


def page_election(url):
    """Guess which election a bulletin page is for. Returns 49/50/51 or None."""
    response = requests.get(url=url, headers=HEADERS, timeout=20)
    response.encoding = response.apparent_encoding
    text = BeautifulSoup(response.text, "html.parser").get_text(" ")

    # 1. Explicit "第51回衆議院..." in the page (e.g. Hyogo)
    m = re.search(r"第\s*(\d+)\s*回\s*衆議院", text)
    if m and int(m.group(1)) in ELECTIONS:
        return int(m.group(1))

    # 2. Posting date "掲載日：2026年1月31日" -> election held around then (e.g. Fukushima)
    m = re.search(r"掲載日\D{0,5}(\d{4})年\s*(\d+)月\s*(\d+)日", text)
    if m:
        posted = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        for number, election_day in ELECTIONS.items():
            days_before = (election_day - posted).days
            if -14 <= days_before <= 40:  # posted during the campaign
                return number

    print("NO ELECTION:", url)  # check these by hand
    return None


# hyogo = page_links("https://web.pref.hyogo.lg.jp/si01/senkyokoho.html")
# for b in extract_bulletins(hyogo):
#     print(b)
#
# =============================================================================
# Stage 6: download(url, path)
# -----------------------------------------------------------------------------
# - Skip if the file already exists (makes reruns resumable)
# - Name files {election}_{pref_code}_{district}.pdf
# - Append one manifest row per file: election, pref, district, url, date
# TEST: download one district, open the PDF, check it's the right one
# =============================================================================


def download(url, path):
    path = Path(path)
    if path.exists():  # already downloaded -> reruns don't fetch it again
        return "skipped"

    r = requests.get(url, headers=HEADERS, timeout=60)
    r.raise_for_status()  # error on 403/404 instead of saving an error page

    if not r.content.startswith(b"%PDF"):  # every real PDF starts with %PDF
        raise ValueError(f"not a PDF: {url}")

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(r.content)
    time.sleep(2)  # be polite
    return "downloaded"


def download_bulletins(
    bulletins, election, pref_code, prefecture, out_root="data/raw_bulletins"
):
    """bulletins = output of extract_bulletins(): [{"district", "url"}, ...]"""
    out_dir = Path(out_root) / str(election)
    manifest = Path(out_root) / "manifest.csv"

    rows = []
    for b in bulletins:
        filename = f"{election}_{pref_code:02d}_{b['district']:02d}.pdf"  # 51_28_01.pdf
        try:
            status = download(b["url"], out_dir / filename)
        except Exception as e:  # one bad file shouldn't stop the rest
            status = f"error: {type(e).__name__}"
        print(status, filename)
        if status == "skipped":  # already in the manifest from an earlier run
            continue

        rows.append(
            {
                "election": election,
                "pref_code": pref_code,
                "prefecture": prefecture,
                "district": b["district"],
                "file": filename,
                "url": b["url"],
                "status": status,
                "date": date.today().isoformat(),
            }
        )

    if not rows:
        return rows

    # Append to the manifest; write the header only the first time
    pd.DataFrame(rows).to_csv(
        manifest, mode="a", header=not manifest.exists(), index=False
    )
    return rows


# =============================================================================
# Stage 7: scale up
# -----------------------------------------------------------------------------
# - 3 prefectures first, then all 47
# - Log prefectures where crawl() finds nothing -> handle by hand / WARP
# =============================================================================


def dry_run(data, out_csv="data/raw_bulletins/crawl_report.csv", max_depth=3):
    """Run Stages 4-5 for every prefecture WITHOUT downloading.
    Writes one row per bulletin page found (or one row saying nothing was found)."""
    report = []

    for idx, row in data.iterrows():
        pref_code = idx + 1  # CSV index 0-46 in JIS order -> code 1-47
        prefecture = row["prefecture"]
        print("===", pref_code, prefecture)

        # Prefectures handled by hand (e.g. Nagasaki -> go2senkyo)
        if row.get("source", "crawl") != "crawl":
            report.append(
                {
                    "pref_code": pref_code,
                    "prefecture": prefecture,
                    "page": None,
                    "election": None,
                    "n_districts": 0,
                    "note": f"source={row['source']}",
                }
            )
            continue

        # Known bulletin page (e.g. Hyogo) -> skip the crawl
        bulletin_page = row.get("bulletin_page")
        if isinstance(bulletin_page, str) and bulletin_page:
            pages = [bulletin_page]
        else:
            try:
                pages = crawl(row["url"], max_depth=max_depth)  # Stage 4
            except Exception as e:
                print("CRAWL FAILED", prefecture, e)
                pages = []

        found_any = False
        for page in pages:
            try:
                bulletins = extract_bulletins(page_links(page))  # Stage 5
            except Exception as e:
                print("PAGE FAILED", page, e)
                continue
            if not bulletins:  # overview pages etc.
                continue

            found_any = True
            report.append(
                {
                    "pref_code": pref_code,
                    "prefecture": prefecture,
                    "page": page,
                    "election": page_election(page),
                    "n_districts": len(bulletins),
                    "note": "",
                }
            )

        if not found_any:
            report.append(
                {
                    "pref_code": pref_code,
                    "prefecture": prefecture,
                    "page": None,
                    "election": None,
                    "n_districts": 0,
                    "note": "nothing found",
                }
            )

        # Save after every prefecture, so a crash doesn't lose the work
        pd.DataFrame(report).to_csv(out_csv, index=False)

    return pd.DataFrame(report)


data = pd.read_csv("data/raw_bulletins/electoral_commission_url.csv", index_col=0)

# Fixes from Stage 2 (the CSV was saved before them)
data.loc[data["prefecture"] == "兵庫県", "url"] = hyogo_url
data["source"] = "crawl"
data.loc[data["prefecture"] == "長崎県", "source"] = "go2senkyo"
data["bulletin_page"] = None
data.loc[data["prefecture"] == "兵庫県", "bulletin_page"] = (
    "https://web.pref.hyogo.lg.jp/si01/senkyokoho.html"
)

report = dry_run(data)

# TODO: Run this line ##################

missing = report.loc[report["note"] == "nothing found", "prefecture"]
report3 = dry_run(
    data[data["prefecture"].isin(missing)],
    max_depth=3,
    out_csv="data/raw_bulletins/crawl_report_depth3.csv",
)

report3.columns

report3["page"]

########################

report.columns

elections = [49, 50, 51]
template = pd.MultiIndex.from_product(
    [data["prefecture"].unique(), elections], names=["prefecture", "election"]
).to_frame(index=False)

found = report[report["election"].isin(elections)][
    ["prefecture", "election", "page", "n_districts"]
]
template = template.merge(found, on=["prefecture", "election"], how="left")
template["note"] = ""

template.to_excel("data/raw_bulletins/bulletin_pages.xlsx", index=False)

# Test on 3 prefectures first, then run on all 47
# report = dry_run(data[data["prefecture"].isin(["福島県", "兵庫県", "愛知県"])])
# report = dry_run(data)

# download_bulletins(
#     b,
#     election=51,
#     pref_code=28,
#     out_root="data/raw_bulletins/hyogo",
#     prefecture="兵庫県",
# )


if __name__ == "__main__":
    test = prefecture_homepages()
