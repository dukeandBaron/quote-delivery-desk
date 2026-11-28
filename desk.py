import argparse
import csv
import json
import sqlite3
import sys

from src import channels, orders, quotes


def main():
    parser = argparse.ArgumentParser(description="采购报价复核与渠道工作台")
    commands = parser.add_subparsers(dest="command", required=True)
    inbox = commands.add_parser("inbox", help="读取 GitHub 公开询价或外部机会")
    inbox.add_argument("--source", choices=("github", "clawhunt", "all"), default="all")
    inbox.add_argument("--keyword", help="ClawHunt 检索词，同时用于标题筛选")
    inbox.add_argument("--pages", type=int, choices=range(1, 11), default=1)
    quote = commands.add_parser("review", help="生成报价复核 JSON")
    quote.add_argument("request")
    quote.add_argument("catalog")
    quote.add_argument("--out", required=True)
    track = commands.add_parser("record", help="记录操作者确认的订单事件")
    track.add_argument("ref")
    track.add_argument("state", choices=orders.STATES)
    track.add_argument("--evidence", required=True)
    track.add_argument("--received-cents", type=int)
    track.add_argument("--db", default="artifacts/orders.sqlite3")
    history = commands.add_parser("ledger", help="查看本地订单事件和到账记录")
    history.add_argument("--ref")
    history.add_argument("--db", default="artifacts/orders.sqlite3")
    args = parser.parse_args()
    if args.command == "inbox":
        sources = ("github", "clawhunt") if args.source == "all" else (args.source,)
        results = {}
        failed = False
        for source in sources:
            try:
                results[source] = channels.scan(source, args.keyword, args.pages)
            except (OSError, ValueError, KeyError) as exc:
                results[source] = {"error": str(exc)}
                failed = True
        print(json.dumps(results, ensure_ascii=False, indent=2))
        return int(failed)
    if args.command == "review":
        result = quotes.review(args.request, args.catalog)
        quotes.export(result, args.out)
        print(f"已匹配 {result['matched']} 行，待确认 {result['pending']} 行，"
              f"匹配小计 CNY {result['matched_total_cny']}")
    elif args.command == "ledger":
        print(json.dumps(orders.ledger(args.db, args.ref), ensure_ascii=False, indent=2))
    else:
        print(orders.record(args.db, args.ref, args.state, args.evidence, args.received_cents))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, csv.Error, sqlite3.Error) as exc:
        sys.exit(str(exc))
