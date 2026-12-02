"""의존성 없는 BM25. 한글은 글자 bigram, 질문 어미 bigram은 STOP으로 제거."""
from __future__ import annotations
import math
import re
from collections import Counter

_TOKEN = re.compile(r"[A-Za-z0-9_\-.]+|[가-힣]+")
# 질문 어미/조사 성격의 흔한 bigram (검색 변별력 없음)
STOP = frozenset(
    "어떻 떻게 하나 나요 되나 인가 가요 알려 려줘 주세 세요 에서 에는 무엇 엇인 인지 지요 "
    "어떤 떤가 무슨 있나 있는 었나 었는 어느 느버 버전 언제 제인 인가 은요 는요 이었 해줘 "
    "얼마 마로 로바 바뀌 뀌었 늘었 어요 니까 습니 니다 전에".split()
)


def tokenize(text: str) -> list[str]:
    out: list[str] = []
    for m in _TOKEN.findall(text.lower()):
        if "가" <= m[0] <= "힣":
            out.extend([m] if len(m) == 1 else [m[i:i + 2] for i in range(len(m) - 1)])
        else:
            out.append(m.strip("."))
    return [t for t in out if t and t not in STOP]


class BM25:
    def __init__(self, docs: list[str], k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.tf = [Counter(tokenize(d)) for d in docs]
        self.len = [sum(c.values()) for c in self.tf]
        self.avg = (sum(self.len) / len(docs)) if docs else 0.0
        self.n = len(docs)
        df: Counter = Counter()
        for c in self.tf:
            df.update(c.keys())
        self.df = df

    def idf(self, term: str) -> float:
        # 인덱스에 없는 용어는 df=0 -> 가장 희귀한 용어로 취급
        d = self.df.get(term, 0)
        return math.log(1 + (self.n - d + 0.5) / (d + 0.5))

    def score(self, q_tokens: list[str], i: int) -> float:
        s, tf, dl = 0.0, self.tf[i], self.len[i]
        for t in set(q_tokens):
            f = tf.get(t, 0)
            if f:
                s += self.idf(t) * f * (self.k1 + 1) / (
                    f + self.k1 * (1 - self.b + self.b * dl / self.avg))
        return s

    def search(self, query: str, k: int = 3) -> list[tuple[int, float]]:
        q = tokenize(query)
        ranked = sorted(((i, self.score(q, i)) for i in range(self.n)),
                        key=lambda x: -x[1])
        return [r for r in ranked[:k] if r[1] > 0]
