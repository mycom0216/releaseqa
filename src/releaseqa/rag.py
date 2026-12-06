"""검색 -> 근거 줄 추출 -> 인용 포함 답변. 근거가 약하면 기권. 버전 질의는 결정적으로 처리."""
from __future__ import annotations
from dataclasses import dataclass, field, asdict
from pathlib import Path

from .bm25 import BM25, tokenize
from .chunker import Chunk, load_chunks
from .queries import route
from .version import fmt

DEFAULT_DATA = Path(__file__).resolve().parents[2] / "data" / "releases"
ABSTAIN_MSG = "릴리스 노트에서 근거를 찾지 못했습니다. 담당자에게 문의하세요."


@dataclass
class Citation:
    chunk_id: str
    version: str
    date: str
    category: str
    score: float | None = None


@dataclass
class Answer:
    question: str
    abstained: bool
    mode: str            # "deterministic" | "retrieval" | "abstain"
    text: str
    coverage: float | None = None
    citations: list[Citation] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def render(chunks: list[Chunk]) -> str:
    if not chunks:
        return "조건에 해당하는 변경이 없습니다."
    return "\n\n".join(f"[{c.id} · {c.date}]\n{c.text}" for c in chunks)


class ReleaseQA:
    def __init__(self, chunks: list[Chunk], min_coverage: float = 0.2, top_k: int = 3):
        self.chunks, self.min_coverage, self.top_k = chunks, min_coverage, top_k
        self.index = BM25([f"{c.version_str} {c.category} {c.text}" for c in chunks])

    @classmethod
    def from_dir(cls, path: str | Path = DEFAULT_DATA, **kw) -> "ReleaseQA":
        return cls(load_chunks(path), **kw)

    @staticmethod
    def _cite(c: Chunk, score: float | None = None) -> Citation:
        return Citation(c.id, c.version_str, c.date, c.category,
                        None if score is None else round(score, 3))

    def deterministic(self, question: str) -> Answer | None:
        r = route(question, self.chunks)
        if r is None:
            return None
        kind, payload = r
        if kind == "unknown_version":
            return Answer(question, True, "abstain",
                          f"{fmt(payload)} 버전은 릴리스 노트에 없습니다.")
        return Answer(question, False, "deterministic", render(payload),
                      None, [self._cite(c) for c in payload])

    # 검색 점수와 별도로 핵심 질문어를 근거가 얼마나 설명하는지 비율로 구한다. 점수가 있다고 해서 충분히 근거 있는 답이라는 뜻은 아니다.
    def _coverage(self, q_tokens: list[str], idx: int) -> float:
        """질의 용어 중 이 청크가 덮는 IDF 가중 비율. 코퍼스에 없는 용어는 미충족으로 계산."""
        uniq = set(q_tokens)
        total = sum(self.index.idf(t) for t in uniq)
        hit = sum(self.index.idf(t) for t in uniq if t in self.index.tf[idx])
        return hit / total if total else 0.0

    # 버전 조건이 분명한 질문은 정확한 필터 경로를 우선하고, 그 경로가 적용되지 않을 때만 텍스트 검색으로 관련 문단을 찾는다.
    # 정해진 규칙으로 답을 계산할 수 있는 질문과, 문서에서 관련 근거를 찾아야 하는 질문을 구분합니다.
    # 답이 예상과 다를 때는 먼저 어느 분기를 탔는지 확인한 다음 검색 점수나 기준을 살펴보세요.
    def ask(self, question: str) -> Answer:
        det = self.deterministic(question)
        if det is not None:
            return det
        hits = self.index.search(question, self.top_k)
        if not hits:
            return Answer(question, True, "abstain", ABSTAIN_MSG, 0.0)
        q = tokenize(question)
        cov = self._coverage(q, hits[0][0])
        if cov < self.min_coverage:
            return Answer(question, True, "abstain", ABSTAIN_MSG, round(cov, 3))
        cites = [self._cite(self.chunks[i], s) for i, s in hits]
        return Answer(question, False, "retrieval", self._compose(q, hits[:2]),
                      round(cov, 3), cites)

    def _compose(self, q: list[str], hits: list[tuple[int, float]]) -> str:
        qs, parts = set(q), []
        for i, _ in hits:
            c = self.chunks[i]
            lines = [l for l in c.text.splitlines() if l.strip()]
            scored = [(len(qs & set(tokenize(l))), n, l) for n, l in enumerate(lines)]
            top = sorted(scored, key=lambda x: (-x[0], x[1]))[:3]
            picked = [l for ov, _, l in sorted(top, key=lambda x: x[1]) if ov > 0]
            if picked:
                parts.append(f"[{c.id} · {c.date}]\n" + "\n".join(picked))
        return "\n\n".join(parts) or ABSTAIN_MSG
