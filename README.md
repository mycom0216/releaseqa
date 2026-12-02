# ReleaseQA

릴리스 노트·변경 이력 질의 RAG — **근거 인용 + 근거 없으면 기권 + 버전 범위 질의는 규칙으로 정확히 처리**.
외부 의존성 없음(Python 표준 라이브러리). 코퍼스는 직접 만든 가상 서비스(Orbit Gateway)의 릴리스 노트 10개 버전입니다.

## 실행
```bash
cd releaseqa
set PYTHONPATH=src            # PowerShell: $env:PYTHONPATH="src"
python -m releaseqa ask "환불 API는 어느 버전에서 추가됐나요?"
python -m releaseqa ask "v1.2 이후 Breaking 변경은?"     # 결정적 처리(RAG 우회)
python -m releaseqa between v1.1.0 v1.4.0 --category Fixed
python -m releaseqa breaking --after v1.4.0
python -m releaseqa eval      # 골든셋 평가
python -m releaseqa serve     # http://127.0.0.1:8000
python -I -m unittest discover -s tests
```

## 동작
1. 질문에 버전이 있으면 **결정적 라우터**가 먼저 처리한다(`이후/이상/이전/이하/사이`, 단일 버전+분류). 숫자 단위로 비교하므로 `v1.10.0 > v1.9.0`.
2. 그 외는 **RAG**: 토큰화(한글 bigram) → BM25 상위 3 청크 → IDF 가중 커버리지 검사(미달 시 기권) → 겹침 줄 추출 → `v버전#분류` 인용과 함께 답변.
3. 릴리스 노트에 없는 버전을 물으면 기권한다.

구간 의미: `after V` = 버전 > V, `between A B` = A < 버전 ≤ B (A 제외, B 포함).

## 구조
```
data/releases/   가상 릴리스 노트 (마크다운)
src/releaseqa/   version · chunker · bm25 · queries · rag · evaluate · cli · server
eval/golden.json 골든셋 (답변 13 + 기권 4)
docs/            요구사항 분석서·명세서, 데이터 정의서, 개발일정표, 포트폴리오, 순서도
tests/           unittest 29개
```

## 현재 평가 (합성 데이터, 회귀 방지용)
hit@1 1.00 · hit@3 1.00 · 오기권 0.00 · 기권 정확도 1.00 · 결정적 질의 정확 일치 3/3

주의: 기권 불용어를 골든셋을 보며 조정했고 코퍼스와 골든셋을 같은 사람이 썼으므로 낙관적인 수치입니다. 한계는 [docs/04_포트폴리오.md](docs/04_포트폴리오.md) 참고.

## 문서
- [01 요구사항 분석서](docs/01_요구사항분석서.md)
- [02 요구사항 명세서](docs/02_요구사항명세서.md)
- [03 개발 일정표](docs/03_개발일정표.md)
- [04 포트폴리오](docs/04_포트폴리오.md)
- [05 순서도](docs/05_순서도.md)
- [06 데이터 정의서](docs/06_데이터정의서.md)
