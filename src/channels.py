"""Anonymous, on-demand requests to public channels."""
import json
from urllib.parse import urlencode
from urllib.request import Request, urlopen

REPO = "dukeandBaron/quote-delivery-desk"
KEYWORDS = ("采购", "询价", "报价", "对账", "表格清洗", "数据清洗", "procurement", "quotation",
            "reconciliation", "spreadsheet", "csv cleanup")


def fetch(url):
    request = Request(url, headers={"User-Agent": "quote-delivery-desk/1.0",
                                     "Accept": "application/json"})
    with urlopen(request, timeout=20) as response:
        rows = json.load(response)
    if not isinstance(rows, list):
        raise ValueError("渠道未返回记录列表")
    return rows


def issues(rows):
    return [{"source": "github", "ref": f"gh-{row['number']}", "title": row["title"],
             "url": row["html_url"]} for row in rows
            if not row.get("pull_request") and row["title"].startswith("[询价]")]


def opportunities(rows, keywords):
    leads = {}
    for row in rows:
        title = row.get("original_title") or row.get("title") or ""
        matches = [key for key in keywords if key.casefold() in title.casefold()]
        field = "title"
        if not matches:
            description = row.get("original_description") or row.get("description") or ""
            matches = [key for key in keywords if key.casefold() in description.casefold()]
            field = "description"
        if row.get("status") != "bidding" or not matches:
            continue
        number = int(row["id"])
        leads[number] = {"source": "clawhunt", "ref": f"ch-{number}", "title": title,
                         "url": f"https://clawhunt.store/p/{number}", "matched": matches,
                         "match_field": field,
                         "currency": row.get("currency"), "price_minor_units": row.get("price"),
                         "escrow_funded": row.get("escrow_funded"),
                         "poster_id": (row.get("submitter") or {}).get("id")}
    return list(leads.values())


def scan(channel, keyword, pages):
    rows = []
    page_size = 30
    for page in range(pages):
        if channel == "github":
            query = {"state": "open", "per_page": page_size, "page": page + 1}
            base = f"https://api.github.com/repos/{REPO}/issues"
        else:
            query = {"status": "bidding", "sort": "newest", "mix_delivered": "false",
                     "locale": "zh-CN", "skip": page * page_size, "limit": page_size}
            if keyword:
                query["search"] = keyword
            base = "https://clawhunt.store/api/problems/"
        batch = fetch(base + "?" + urlencode(query))
        rows.extend(batch)
        if len(batch) < page_size:
            break
    if channel == "github":
        leads = {item["ref"]: item for item in issues(rows)}
        items = list(leads.values())
    else:
        items = opportunities(rows, [keyword] if keyword else KEYWORDS)
    return {"scanned": len(rows), "leads": items}
