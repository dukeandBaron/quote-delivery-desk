"""Exact SKU and unit matching for CNY quotations."""
import csv
import hashlib
import io
import json
import os
import re
import tempfile
from collections import defaultdict
from decimal import Decimal
from pathlib import Path


def read_table(path, fields, limit):
    with Path(path).open("rb") as stream:
        raw = stream.read(2_000_001)
    if len(raw) > 2_000_000:
        raise ValueError(f"{path}: 文件超过 2 MB")
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    if sorted(reader.fieldnames or []) != sorted(fields):
        raise ValueError(f"{path}: CSV 表头应为 {', '.join(fields)}")
    rows = []
    for index, row in enumerate(reader, 1):
        if index > limit or None in row or any(value is None for value in row.values()):
            raise ValueError(f"{path}: 第 {index} 条记录列数有误或超出 {limit} 条上限")
        rows.append({key: value.strip() for key, value in row.items()})
    if not rows:
        raise ValueError(f"{path}: 缺少数据行")
    return rows, hashlib.sha256(raw).hexdigest()


def review(request_path, catalog_path):
    requests, request_hash = read_table(request_path, ("sku", "unit", "quantity"), 50)
    catalog, catalog_hash = read_table(catalog_path, ("sku", "unit", "unit_price_cny"), 200)
    prices = defaultdict(list)
    units = defaultdict(set)
    for index, row in enumerate(catalog, 1):
        sku, unit, price = row["sku"], row["unit"], row["unit_price_cny"]
        if not sku or not unit or not re.fullmatch(r"[0-9]{1,9}(\.[0-9]{1,2})?", price):
            raise ValueError(f"目录第 {index} 条的 SKU、单位或单价无效")
        prices[sku, unit].append((index, Decimal(price)))
        units[sku].add(unit)

    total = Decimal("0.00")
    confirmed = 0
    lines = []
    for index, row in enumerate(requests, 1):
        sku, unit, quantity = row["sku"], row["unit"], row["quantity"]
        matches = prices.get((sku, unit), [])
        result = dict(request_record=index, **row, status="待确认")
        if not re.fullmatch(r"[1-9][0-9]{0,8}", quantity):
            result["reason"] = "数量需为正整数，最多九位"
        elif not sku or not unit:
            result["reason"] = "缺少 SKU 或单位"
        elif sku not in units:
            result["reason"] = "目录无此 SKU"
        elif not matches:
            result["reason"] = "单位不符，目录单位为 " + "、".join(sorted(units[sku]))
        elif len(matches) > 1:
            result["reason"] = "目录存在多条相同 SKU 与单位的记录"
        else:
            catalog_index, unit_price = matches[0]
            amount = int(quantity) * unit_price
            total += amount
            confirmed += 1
            result.update(status="已匹配", catalog_record=catalog_index,
                          unit_price_cny=f"{unit_price:.2f}", amount_cny=f"{amount:.2f}")
        lines.append(result)
    return {"currency": "CNY", "matched_total_cny": f"{total:.2f}",
            "matched": confirmed, "pending": len(lines) - confirmed,
            "request_sha256": request_hash, "catalog_sha256": catalog_hash, "lines": lines}


def export(report, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        temporary = Path(tmp.name)
    try:
        temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                             encoding="utf-8", newline="\n")
        if os.name == "nt":
            os.rename(temporary, path)
        else:
            os.link(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
