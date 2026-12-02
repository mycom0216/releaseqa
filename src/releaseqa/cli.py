from __future__ import annotations
import argparse
import json
import sys

from .chunker import CATEGORIES
from .evaluate import run_eval
from .queries import between, select
from .rag import ReleaseQA, render
from .server import serve
from .version import parse


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="releaseqa")
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("ask")
    a.add_argument("question")
    b = sub.add_parser("between", help="A < 버전 <= B 의 변경 목록")
    b.add_argument("a")
    b.add_argument("b")
    b.add_argument("--category", choices=CATEGORIES)
    k = sub.add_parser("breaking", help="Breaking 변경 목록")
    k.add_argument("--after", help="이 버전 초과만(예: v1.2)")
    sub.add_parser("eval")
    s = sub.add_parser("serve")
    s.add_argument("--port", type=int, default=8000)
    args = p.parse_args(argv)
    try:
        qa = ReleaseQA.from_dir()
        if args.cmd == "ask":
            r = qa.ask(args.question)
            print(r.text)
            print(f"\n[{r.mode}] " + ("(기권)" if r.abstained
                                      else "근거: " + ", ".join(c.chunk_id for c in r.citations)))
        elif args.cmd == "between":
            print(render(between(qa.chunks, parse(args.a), parse(args.b), args.category)))
        elif args.cmd == "breaking":
            after = parse(args.after) if args.after else None
            print(render(select(qa.chunks, after=after, category="Breaking")))
        elif args.cmd == "eval":
            print(json.dumps(run_eval(qa), ensure_ascii=False, indent=2))
        else:
            serve(qa, args.port)
    except ValueError as e:
        print(f"오류: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
