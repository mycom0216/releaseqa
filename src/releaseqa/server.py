"""표준 라이브러리 http.server 기반 데모 UI + /api/ask. 127.0.0.1 에만 바인딩한다."""
from __future__ import annotations
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

from .rag import ReleaseQA

PAGE = """<!doctype html><meta charset="utf-8"><title>ReleaseQA</title>
<body style="font-family:sans-serif;max-width:720px;margin:2rem auto;padding:0 1rem">
<h1>ReleaseQA</h1><p>릴리스 노트 질문 → 근거 인용 답변 (근거 없으면 기권)</p>
<form onsubmit="go(event)"><input id="q" style="width:75%;padding:.5rem" placeholder="예: v1.2 이후 Breaking 변경은?">
<button>질문</button></form><pre id="out" style="white-space:pre-wrap"></pre>
<script>
async function go(e) {
  e.preventDefault();
  const r = await fetch("/api/ask?q=" + encodeURIComponent(q.value));
  const j = await r.json();
  out.textContent = j.text + "\\n\\n[" + j.mode + "] " +
    (j.abstained ? "(기권)" : "근거: " + j.citations.map(c => c.chunk_id).join(", "));
}
</script>"""


# 서버와 CLI가 같은 ReleaseQA 객체의 규칙과 검색 방법을 사용한다. HTTP 계층은 질의 인자를 받고 JSON으로 바꾸는 경계에 머문다.
def make_handler(qa: ReleaseQA):
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            u = urlparse(self.path)
            if u.path == "/api/ask":
                q = parse_qs(u.query).get("q", [""])[0]
                body = json.dumps(qa.ask(q).to_dict(), ensure_ascii=False)
                ctype = "application/json"
            else:
                body, ctype = PAGE, "text/html"
            data = body.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", ctype + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *a):
            pass
    return H


def serve(qa: ReleaseQA, port: int = 8000) -> None:
    print(f"ReleaseQA on http://127.0.0.1:{port}")
    HTTPServer(("127.0.0.1", port), make_handler(qa)).serve_forever()
