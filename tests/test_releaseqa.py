import contextlib
import io
import json
import sys
import threading
import unittest
import urllib.parse
import urllib.request
from http.server import HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from releaseqa import cli
from releaseqa.chunker import parse_notes
from releaseqa.evaluate import run_eval
from releaseqa.queries import between, category_from, route, select
from releaseqa.rag import ReleaseQA
from releaseqa.server import make_handler
from releaseqa.version import find_versions, fmt, parse


def ids(chunks):
    return [c.id for c in chunks]


class TestVersion(unittest.TestCase):
    def test_parse_pads_missing_parts(self):
        self.assertEqual(parse("v1.2"), (1, 2, 0))
        self.assertEqual(parse("1.2.3"), (1, 2, 3))
        self.assertEqual(parse("v1.2"), parse("v1.2.0"))

    def test_numeric_not_lexical_compare(self):
        self.assertGreater(parse("v1.10.0"), parse("v1.9.0"))
        self.assertGreater(parse("v1.2.10"), parse("v1.2.9"))

    def test_parse_rejects_garbage(self):
        for bad in ("abc", "v1", "1.2.3.4", ""):
            with self.assertRaises(ValueError):
                parse(bad)

    def test_find_versions_in_sentence(self):
        self.assertEqual(find_versions("v1.2 이후 v1.4.0 이하"), [(1, 2, 0), (1, 4, 0)])
        self.assertEqual(find_versions("버전 정보 없음"), [])
        self.assertEqual(fmt((1, 4, 0)), "v1.4.0")


class TestChunker(unittest.TestCase):
    def test_chunk_ids_and_dates(self):
        cs = parse_notes("## v1.0.0 (2025-01-02)\n\n### Added\n- a\n- b\n\n### Fixed\n- c\n")
        self.assertEqual(ids(cs), ["v1.0.0#Added", "v1.0.0#Fixed"])
        self.assertEqual(cs[0].date, "2025-01-02")
        self.assertEqual(cs[0].text, "- a\n- b")

    def test_unknown_category_rejected(self):
        with self.assertRaises(ValueError):
            parse_notes("## v1.0.0 (2025-01-02)\n### Deprecated\n- x\n")

    def test_duplicate_chunk_rejected(self):
        with self.assertRaises(ValueError):
            parse_notes("## v1.0.0 (2025-01-02)\n### Added\n- a\n### Added\n- b\n")


class TestQueries(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qa = ReleaseQA.from_dir()
        cls.chunks = cls.qa.chunks

    def test_corpus_has_enough_versions(self):
        self.assertGreaterEqual(len({c.version for c in self.chunks}), 8)

    def test_after_is_exclusive_boundary(self):
        # v1.4.0 이후 -> v1.4.0 자신은 제외
        got = ids(select(self.chunks, after=parse("v1.4.0"), category="Breaking"))
        self.assertEqual(got, ["v1.6.0#Breaking", "v1.7.0#Breaking"])
        # v1.2 == v1.2.0 이므로 v1.2.0#Breaking 은 제외
        self.assertNotIn("v1.2.0#Breaking",
                         ids(select(self.chunks, after=parse("v1.2"), category="Breaking")))

    def test_ge_and_le_include_boundary(self):
        self.assertIn("v1.4.0#Breaking",
                      ids(select(self.chunks, ge=parse("v1.4.0"), category="Breaking")))
        self.assertIn("v1.4.0#Breaking",
                      ids(select(self.chunks, le=parse("v1.4.0"), category="Breaking")))

    def test_before_is_exclusive(self):
        self.assertEqual(ids(select(self.chunks, before=parse("v1.2.0"), category="Fixed")),
                         ["v1.1.0#Fixed", "v1.1.1#Fixed"])

    # 인접한 버전 범위를 이어 붙일 때 경계 릴리스가 두 번 집계되지 않도록 하한과 상한을 다르게 처리한다.
    def test_between_lower_exclusive_upper_inclusive(self):
        got = ids(between(self.chunks, parse("v1.1.0"), parse("v1.3.0"), "Fixed"))
        self.assertEqual(got, ["v1.1.1#Fixed", "v1.3.0#Fixed"])

    def test_between_is_order_insensitive(self):
        a = between(self.chunks, parse("v1.1.0"), parse("v1.4.0"))
        b = between(self.chunks, parse("v1.4.0"), parse("v1.1.0"))
        self.assertEqual(ids(a), ids(b))

    def test_results_sorted_by_version_then_category(self):
        got = select(self.chunks)
        keys = [(c.version, ["Added", "Changed", "Fixed", "Removed", "Breaking"].index(c.category))
                for c in got]
        self.assertEqual(keys, sorted(keys))

    def test_route_two_directions_pair_with_nearest_version(self):
        kind, got = route("v1.1.0 이후 v1.3.0 이하 Fixed 항목은?", self.chunks)
        self.assertEqual(kind, "found")
        self.assertEqual(ids(got), ["v1.1.1#Fixed", "v1.3.0#Fixed"])

    def test_route_numeric_version_order(self):
        kind, got = route("v1.10.0 이후 변경은?", self.chunks)
        self.assertEqual((kind, got), ("found", []))

    def test_route_single_version_category(self):
        kind, got = route("v1.4 Breaking 변경 알려줘", self.chunks)
        self.assertEqual(ids(got), ["v1.4.0#Breaking"])

    def test_route_unknown_version(self):
        self.assertEqual(route("v9.9.9에서 추가된 기능은?", self.chunks), ("unknown_version", (9, 9, 9)))

    # 버전 조건을 읽을 수 있는 질문만 구조화 조회로 보낸다. 버전 번호를 지어내지 않고 일반 검색으로 건넨다.
    def test_route_without_version_goes_to_rag(self):
        self.assertIsNone(route("환불 API는 언제 추가됐나요?", self.chunks))
        self.assertIsNone(route("v1.4.0 환불 API 설명해줘", self.chunks))  # 분류·방향 키워드 없음

    def test_category_keywords(self):
        self.assertEqual(category_from("Breaking 변경"), "Breaking")
        self.assertEqual(category_from("제거된 기능"), "Removed")
        self.assertEqual(category_from("버그 수정"), "Fixed")
        self.assertIsNone(category_from("그냥 질문"))


class TestAsk(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qa = ReleaseQA.from_dir()

    def test_retrieval_answer_cites_source(self):
        a = self.qa.ask("환불 API는 어느 버전에서 추가됐나요?")
        self.assertFalse(a.abstained)
        self.assertEqual(a.mode, "retrieval")
        self.assertEqual(a.citations[0].chunk_id, "v1.4.0#Added")
        self.assertIn(a.citations[0].chunk_id, a.text)

    def test_deterministic_answer_mode(self):
        a = self.qa.ask("v1.2 이후 Breaking 변경은?")
        self.assertEqual(a.mode, "deterministic")
        self.assertEqual([c.chunk_id for c in a.citations],
                         ["v1.4.0#Breaking", "v1.6.0#Breaking", "v1.7.0#Breaking"])

    def test_abstains_out_of_scope(self):
        for q in ("점심 메뉴 추천해줘", "Kubernetes 배포 방법을 알려줘",
                  "Orbit의 월 구독 요금은 얼마인가요?"):
            self.assertTrue(self.qa.ask(q).abstained, q)

    def test_unknown_version_abstains(self):
        a = self.qa.ask("v9.9.9에서 추가된 기능은?")
        self.assertTrue(a.abstained)
        self.assertEqual(a.mode, "abstain")

    def test_golden_quality_gate(self):
        r = run_eval(self.qa)
        self.assertGreaterEqual(r["hit@3"], 0.9, r["misses"])
        self.assertEqual(r["false_abstain_rate"], 0.0)
        self.assertGreaterEqual(r["abstain_accuracy"], 0.75)
        done, total = r["deterministic_exact"].split("/")
        self.assertEqual(done, total)


class TestCli(unittest.TestCase):
    def run_cli(self, *argv):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = cli.main(list(argv))
        return code, buf.getvalue()

    def test_between(self):
        code, out = self.run_cli("between", "v1.1.0", "v1.3.0", "--category", "Fixed")
        self.assertEqual(code, 0)
        self.assertIn("v1.1.1#Fixed", out)
        self.assertNotIn("v1.1.0#Fixed", out)

    def test_breaking_after(self):
        code, out = self.run_cli("breaking", "--after", "v1.4.0")
        self.assertEqual(code, 0)
        self.assertIn("v1.6.0#Breaking", out)
        self.assertNotIn("v1.4.0#Breaking", out)

    def test_bad_version_exit_code_2(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = cli.main(["between", "abc", "v1.0.0"])
        self.assertEqual(code, 2)


class TestServer(unittest.TestCase):
    def test_api_ask_over_http(self):
        qa = ReleaseQA.from_dir()
        srv = HTTPServer(("127.0.0.1", 0), make_handler(qa))
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            port = srv.server_address[1]
            q = urllib.parse.quote("v1.2 이후 Breaking 변경은?")
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/ask?q={q}", timeout=5) as r:
                body = json.loads(r.read().decode("utf-8"))
            self.assertEqual(body["mode"], "deterministic")
            self.assertEqual(len(body["citations"]), 3)
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=5) as r:
                self.assertIn("ReleaseQA", r.read().decode("utf-8"))
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()
