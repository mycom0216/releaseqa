"""릴리스 노트 마크다운을 (버전, 분류) 단위 청크로 분할한다."""
from __future__ import annotations
import re
from dataclasses import dataclass
from pathlib import Path

from .version import Version, fmt

CATEGORIES = ("Added", "Changed", "Fixed", "Removed", "Breaking")
_H_VER = re.compile(r"^##\s+v?(\d+)\.(\d+)\.(\d+)\s*\((\d{4}-\d{2}-\d{2})\)\s*$")
_H_CAT = re.compile(r"^###\s+(\S+)\s*$")


@dataclass(frozen=True)
class Chunk:
    id: str            # 예: v1.4.0#Breaking
    version: Version
    date: str
    category: str
    text: str          # 불릿 줄들 (줄바꿈으로 연결)

    @property
    def version_str(self) -> str:
        return fmt(self.version)


def parse_notes(text: str) -> list[Chunk]:
    chunks: list[Chunk] = []
    ver: Version | None = None
    date = ""
    cat: str | None = None
    buf: list[str] = []

    # 한 청크는 한 버전의 한 분류에 속한다. 분류가 바뀔 때 이전 본문을 먼저 확정해야, 인용에 표시되는 버전·분류와 실제 변경점이 맞는다.
    def flush() -> None:
        body = "\n".join(buf).strip()
        if ver is not None and cat is not None and body:
            chunks.append(Chunk(f"{fmt(ver)}#{cat}", ver, date, cat, body))

    for line in text.splitlines():
        m = _H_VER.match(line)
        if m:
            flush()
            ver = (int(m.group(1)), int(m.group(2)), int(m.group(3)))
            date, cat, buf = m.group(4), None, []
            continue
        m = _H_CAT.match(line)
        if m and ver is not None:
            flush()
            if m.group(1) not in CATEGORIES:
                raise ValueError(f"알 수 없는 분류 '{m.group(1)}' ({fmt(ver)})")
            cat, buf = m.group(1), []
            continue
        if cat is not None and line.strip().startswith("- "):
            buf.append(line.strip())
    flush()
    ids = [c.id for c in chunks]
    if len(ids) != len(set(ids)):
        raise ValueError("중복된 (버전, 분류) 청크가 있습니다")
    return chunks


def load_chunks(root: str | Path) -> list[Chunk]:
    out: list[Chunk] = []
    for p in sorted(Path(root).glob("*.md")):
        out.extend(parse_notes(p.read_text(encoding="utf-8")))
    return out
