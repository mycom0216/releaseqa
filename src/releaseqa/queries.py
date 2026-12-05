"""결정적(규칙 기반) 질의: 버전 범위·구간·단일 버전. RAG를 거치지 않는다.

의미 정의
- after V   : 버전 > V   ('이후', 'after', 'since', '초과')
- ge V      : 버전 >= V  ('이상')
- before V  : 버전 < V   ('이전', 'before', '미만')
- le V      : 버전 <= V  ('이하', '까지', 'until')
- between A B: A < 버전 <= B (A 자신은 제외·B는 포함). 'between', '사이'
- 방향 키워드는 문장에서 가장 가까운 버전(앞쪽 우선, 없으면 뒤쪽)에 붙는다.
  예) 'v1.1.0 이후 v1.3.0 이하' -> after v1.1.0 AND le v1.3.0
- 단일 버전 + 분류 키워드(방향 키워드 없음): 정확히 그 버전의 해당 분류
"""
from __future__ import annotations

from .chunker import CATEGORIES, Chunk
from .version import Version, find_versions_pos

_CATEGORY_WORDS = (  # 먼저 매칭되는 것이 이긴다
    ("Breaking", ("breaking", "호환", "깨지")),
    ("Removed", ("removed", "제거", "삭제")),
    ("Fixed", ("fixed", "수정", "버그", "고쳐")),
    ("Added", ("added", "추가", "신규")),
    ("Changed", ("changed", "변경", "바뀐")),
)
_BETWEEN_WORDS = ("between", "사이")
_DIRECTION_WORDS = (
    ("ge", ("이상",)),
    ("le", ("이하", "까지", "until")),
    ("after", ("이후", "after", "since", "초과")),
    ("before", ("이전", "before", "미만")),
)


def category_from(text: str) -> str | None:
    t = text.lower()
    for cat, words in _CATEGORY_WORDS:
        if any(w in t for w in words):
            return cat
    return None


def select(chunks: list[Chunk], *, after: Version | None = None, ge: Version | None = None,
           before: Version | None = None, le: Version | None = None,
           category: str | None = None) -> list[Chunk]:
    if category is not None and category not in CATEGORIES:
        raise ValueError(f"알 수 없는 분류: {category}")
    out = []
    # 네 가지 경계 조건을 모두 만족하는 청크만 남긴다. 하한·상한과 포함 여부는 다르므로 내부에서 하나의 뭉뚱그린 범위 비교로 합치지 않는다.
    for c in chunks:
        v = c.version
        if after is not None and not v > after:
            continue
        if ge is not None and not v >= ge:
            continue
        if before is not None and not v < before:
            continue
        if le is not None and not v <= le:
            continue
        if category is not None and c.category != category:
            continue
        out.append(c)
    return sorted(out, key=lambda c: (c.version, CATEGORIES.index(c.category)))


def between(chunks: list[Chunk], a: Version, b: Version,
            category: str | None = None) -> list[Chunk]:
    # 사용자가 뒤쪽 버전을 먼저 말해도 범위 방향을 똑같이 해석한다. 프로젝트에서 정한 구간은 낮은 버전 제외, 높은 버전 포함이다.
    lo, hi = sorted((a, b))
    return select(chunks, after=lo, le=hi, category=category)


def _nearest_version(vers: list[tuple[int, int, Version]], kw_start: int, kw_end: int):
    before = [v for v in vers if v[1] <= kw_start]
    if before:
        return max(before, key=lambda v: v[1])[2]
    after = [v for v in vers if v[0] >= kw_end]
    if after:
        return min(after, key=lambda v: v[0])[2]
    return None


def _constraints(text: str, vers) -> dict[str, Version]:
    t = text.lower()
    found: dict[str, Version] = {}
    for name, words in _DIRECTION_WORDS:
        for w in words:
            i = t.find(w)
            if i < 0:
                continue
            v = _nearest_version(vers, i, i + len(w))
            if v is not None:
                found[name] = v
                break
    return found


def route(question: str, chunks: list[Chunk]):
    """결정적 질의면 ('found', 청크목록) 또는 ('unknown_version', 버전)을, 아니면 None을 반환."""
    vers = find_versions_pos(question)
    if not vers:
        return None
    cat = category_from(question)
    t = question.lower()
    distinct = sorted({v[2] for v in vers})
    if any(w in t for w in _BETWEEN_WORDS) and len(distinct) >= 2:
        return "found", between(chunks, distinct[0], distinct[-1], cat)
    # 버전이 명시되고 해석 가능한 범위가 있으면 검색 순위로 추측하지 않는다. 명시된 숫자 경계를 먼저 적용해야 결과에 범위 밖 항목이 섞이지 않는다.
    cons = _constraints(question, vers)
    if cons:
        return "found", select(chunks, **cons, category=cat)
    if cat is not None and len(distinct) == 1:
        v = distinct[0]
        if v not in {c.version for c in chunks}:
            return "unknown_version", v
        return "found", select(chunks, ge=v, le=v, category=cat)
    return None
