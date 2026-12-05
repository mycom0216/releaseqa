"""시맨틱 버전 파싱·비교. 숫자 단위로 비교하므로 v1.10.0 > v1.9.0 이다."""
from __future__ import annotations
import re

Version = tuple[int, int, int]

# 앞에 영숫자/점이 붙지 않은 'v1.2', 'v1.2.3', '1.2' 형태. 뒤에 숫자가 이어지면 제외.
_FIND = re.compile(r"(?<![A-Za-z0-9.])v?(\d+)\.(\d+)(?:\.(\d+))?(?!\d)")


# 생략된 패치 번호를 0으로 맞춰 동일 버전을 같은 값으로 비교한다. 버전을 글자순으로 정렬하면 1.10과 1.9의 순서가 잘못된다.
def _tuple(m: re.Match) -> Version:
    return int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)


def parse(text: str) -> Version:
    m = _FIND.fullmatch(text.strip())
    if not m:
        raise ValueError(f"버전 형식이 아닙니다: {text!r}")
    return _tuple(m)


def find_versions_pos(text: str) -> list[tuple[int, int, Version]]:
    """문장에서 (시작, 끝, 버전)을 등장 순서대로 모두 찾는다(중복 유지)."""
    # 문장에서 각 버전이 나온 위치도 넘긴다. 두 버전이 등장하는 질문에서는 '이후'나 '까지'가 어느 버전을 수식하는지 위치가 필요하다.
    return [(m.start(), m.end(), _tuple(m)) for m in _FIND.finditer(text)]


def find_versions(text: str) -> list[Version]:
    return [v for _, _, v in find_versions_pos(text)]


def fmt(v: Version) -> str:
    return "v{}.{}.{}".format(*v)
