"""골든셋 평가: hit@1/hit@3, 오기권율, 기권 정확도, 결정적 질의 정확 일치율."""
from __future__ import annotations
import json
from pathlib import Path

from .rag import ReleaseQA

DEFAULT_GOLDEN = Path(__file__).resolve().parents[2] / "eval" / "golden.json"


# 정해 둔 질문과 예상 근거를 같은 평가셋으로 반복해, 검색 계수나 버전 해석을 바꾼 뒤 이전 동작과 비교할 수 있게 한다.
def run_eval(qa: ReleaseQA, golden_path: str | Path = DEFAULT_GOLDEN) -> dict:
    items = json.loads(Path(golden_path).read_text(encoding="utf-8"))
    ans = [i for i in items if i["expect"]]
    una = [i for i in items if not i["expect"]]
    h1 = h3 = false_abstain = exact_ok = exact_n = 0
    misses: list[str] = []
    for it in ans:
        a = qa.ask(it["question"])
        ids = [c.chunk_id for c in a.citations]
        if a.abstained:
            false_abstain += 1
        if ids[:1] and ids[0] in it["expect"]:
            h1 += 1
        if any(i in it["expect"] for i in ids[:3]):
            h3 += 1
        else:
            misses.append(it["question"])
        if it.get("exact"):
            exact_n += 1
            if a.mode == "deterministic" and set(ids) == set(it["expect"]):
                exact_ok += 1
    correct_abstain = sum(1 for it in una if qa.ask(it["question"]).abstained)
    n = max(len(ans), 1)
    return {
        "answerable": len(ans), "unanswerable": len(una),
        "hit@1": round(h1 / n, 3), "hit@3": round(h3 / n, 3),
        "false_abstain_rate": round(false_abstain / n, 3),
        "abstain_accuracy": round(correct_abstain / max(len(una), 1), 3),
        "deterministic_exact": f"{exact_ok}/{exact_n}",
        "misses": misses,
    }
