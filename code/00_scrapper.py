from urllib.parse import urljoin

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

# TODO: Finish this part


def page_links(url):
    return


test_url = "http://www.pref.chiba.lg.jp/senkan/index.html"

response = requests.get(url=test_url, headers=HEADERS)
response.encoding = response.apparent_encoding
text = BeautifulSoup(response.text, "html.parser")

items = text.find_all("a", href=True)

test_list = []

items[1]

text.get_text(skip=True)

links = []
for link in text.find_all("a", href=True):
    key = link.get_text(strip=True)
    links[key] = link.get_attribute_list("href")

print(links)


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


# =============================================================================
# Stage 5: extract_bulletins(links, pref, election)   (Claude API)
# -----------------------------------------------------------------------------
# - Send the link list of a found page; ask for JSON [{district, url}]
# - 小選挙区 only (ignore 比例代表 / 国民審査)
# TEST: number of districts == official count for that prefecture/election
#       (careful: 10増10減 changed counts between the 49th and 50th)
# =============================================================================


# =============================================================================
# Stage 6: download(url, path)
# -----------------------------------------------------------------------------
# - Skip if the file already exists (makes reruns resumable)
# - Name files {election}_{pref_code}_{district}.pdf
# - Append one manifest row per file: election, pref, district, url, date
# TEST: download one district, open the PDF, check it's the right one
# =============================================================================


# =============================================================================
# Stage 7: scale up
# -----------------------------------------------------------------------------
# - 3 prefectures first, then all 47
# - Log prefectures where crawl() finds nothing -> handle by hand / WARP
# =============================================================================


if __name__ == "__main__":
    test = prefecture_homepages()
