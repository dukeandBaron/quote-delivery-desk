"""On-demand reads of public channels, with a GitHub CLI transport fallback."""
import json
import shutil
import subprocess
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

REPO = "dukeandBaron/quote-delivery-desk"
KEYWORDS = ("采购", "询价", "报价", "对账", "表格清洗", "数据清洗", "procurement", "quotation",
            "reconciliation", "spreadsheet", "csv cleanup")


def fetch(url):
    request = Request(url, headers={"User-Agent": "quote-delivery-desk/1.0",
                                     "Accept": "application/json"})
    try:
        with urlopen(request, timeout=20) as response:
            rows = json.load(response)
    except HTTPError:
        raise
    except OSError:
        # Some Windows networks reset Python TLS while the GitHub CLI still works.
        parts = urlsplit(url)
        cli = shutil.which("gh")
        if not cli or parts.hostname != "api.github.com" or parts.path != f"/repos/{REPO}/issues":
            raise
        endpoint = parts.path.lstrip("/") + "?" + parts.query
        try:
            run = subprocess.run([cli, "api", "--hostname", "github.com", "--method", "GET", endpoint],
                                 timeout=22, check=True, capture_output=True)
        except subprocess.SubprocessError as exc:
            raise OSError("GitHub HTTPS 与 gh 备用通路均无法读取询价") from exc
        rows = json.loads(run.stdout)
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
