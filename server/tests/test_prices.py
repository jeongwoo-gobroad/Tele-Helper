"""Check shopping intent and product sources with synthetic search responses."""

import json
import unittest
from unittest.mock import patch

from tele.services import ServiceError, Services


QUESTION = "제주 삼다수 2리터 6개 한 묶음 가격을 쿠팡과 다른 쇼핑몰에서 배송비까지 포함해 비교해 주세요."
COUPANG = "https://www.coupang.com/vp/products/123?itemId=42"
MARKET = "https://store.example.org/goods/bottles"
DANAWA = "https://prod.danawa.com/info/?pcode=456"
PRICES = [{"label": "쿠팡", "value": 900}, {"label": "다른 판매처", "value": 950}]


def reply(*urls, annotations=(), text="묶음 가격을 비교했어요.", chart=(), unit=""):
    search = {"type": "web_search_call", "status": "completed",
              "action": {"sources": [{"type": "url", "url": url} for url in urls]}}
    data = {"text": text, "chart": chart, "unit": unit}
    part = {"type": "output_text", "text": json.dumps(data), "annotations": annotations}
    return {"status": "completed", "output": [search, {"type": "message", "content": [part]}]}


class PriceTest(unittest.TestCase):
    def setUp(self):
        self.service = Services({})
        transport = patch("tele.services.assistant.openai")
        self.send = transport.start()
        self.addCleanup(transport.stop)
        self.send.return_value = reply(COUPANG, MARKET)

    def chat(self, *questions, **kwargs):
        history = []
        for text in questions:
            if history:
                history.append({"role": "assistant", "content": "이전 답변입니다."})
            history.append({"role": "user", "content": text})
        return self.service.ask("chat", history, **kwargs)

    def payload(self):
        return self.send.call_args.kwargs["json"]

    def test_shopping_forces_web_even_if_unchecked(self):
        for questions in [
            (QUESTION,), ("쿠팡에서 삼다수 한 묶음 얼마예요?",),
            ("Coupang 생수 최저가",), ("손 세정제 가격을 좀 비교해 주세요.",),
            ("갤럭시 S25 어디가 제일 싸요?",), ("다나와 최저가 찾아주세요.",),
            ("쌀 10kg 가격 비교", "쿠팡은요?"),
        ]:
            with self.subTest(questions=questions):
                self.chat(*questions, web_required=False)
                payload = self.payload()
                self.assertEqual(payload["tool_choice"], "required")
                self.assertEqual(payload["tools"], [{"type": "web_search", "external_web_access": True}])
                self.assertEqual(payload["include"], ["web_search_call.action.sources"])
                self.assertEqual(payload["max_tool_calls"], 3)
                self.assertCountEqual(payload["text"]["format"]["schema"]["required"], ["text", "chart", "unit"])
        self.assertNotIn("웹 참고를 선택", payload["instructions"])
        self.chat(QUESTION, web_required=True)
        for phrase in ("웹 참고를 선택", "쿠팡", "다른 판매처", "같은 모델", "배송비", "회원가", "재고",
                       "단위당 가격", "주문, 구매, 결제는 하지 마세요", "과거 기록", "coupang.com",
                       "쿠팡 현재가는 확인하지 못했다고 말하세요", "과거 가격을 현재 가격 그래프에 넣지 마세요"):
            self.assertIn(phrase, self.payload()["instructions"])

    def test_non_shopping_stays_auto(self):
        for question in (
            "쿠팡 앱은 어떻게 열어요?", "쿠팡 주가가 얼마예요?", "쿠팡 배송은 얼마나 걸리나요?",
            "가격 비교란 무엇인가요?", "가격 비교를 영어로 뭐라고 해요?", "어떤 게 더 좋아요?",
            "사과 세 개가 3천 원이면 한 개 가격은 얼마야?", "3천 원과 5천 원 가격 비교해 줘.",
            "가격 대비 성능이 좋다는 건 무슨 뜻인가요?", "사과 두 개와 배 세 개를 비교해 줘.",
            "쿠팡 8천 원, 지마켓 9천 원의 차이를 계산해 줘.",
        ):
            with self.subTest(question=question):
                self.chat(QUESTION, question)
                self.assertEqual(self.payload()["tool_choice"], "auto")
                self.assertEqual(self.payload()["tools"], [{"type": "web_search"}])

    def test_only_current_search_product_links_reach_display(self):
        citations = [
            {"type": "url_citation", "url": COUPANG, "title": "생수 여섯 병"},
            {"type": "url_citation", "url": "https://invented.example.org/products/1"},
        ]
        self.send.return_value = reply(
            "https://store.example.org/", MARKET, COUPANG, COUPANG,
            "https://www.coupang.com/np/search?q=water", "http://bad.example.org/products/1",
            annotations=citations, chart=PRICES, unit="원/개",
            text="한 병에 900원이에요. ([상품](https://invented.example.org/products/1))",
        )
        answer = self.chat(QUESTION)
        self.assertEqual(answer["text"], "한 병에 900원이에요.")
        self.assertEqual(answer["chart"], PRICES)
        self.assertEqual(answer["unit"], "원/개")
        self.assertEqual([s["url"] for s in answer["sources"]], [COUPANG, MARKET])
        self.assertEqual(answer["sources"][0]["title"], "생수 여섯 병")

    def test_product_identity_ignores_tracking_but_keeps_model_and_option_ids(self):
        lotte = "https://lottemartzetta.com/products/OS123/details"
        variant = "https://www.coupang.com/vp/products/123?itemId=43"
        other = "https://prod.danawa.com/info/?pcode=789"
        self.send.return_value = reply(
            lotte + "?utm_source=search", lotte + "/?srsltid=abc#product", lotte,
            COUPANG, COUPANG + "&sourceType=search&rank=1", variant,
            DANAWA, DANAWA + "&utm_medium=referral", other,
        )
        result = self.chat(QUESTION)
        self.assertEqual([s["url"] for s in result["sources"]],
                         [lotte + "?utm_source=search", COUPANG, variant, DANAWA, other])

    def test_comparison_page_can_show_several_sellers_if_coupang_unavailable(self):
        chart = [{"label": "판매처 A", "value": 5400}, {"label": "판매처 B", "value": 5700}]
        self.send.return_value = reply(DANAWA, chart=chart, unit="원",
                                       text="쿠팡은 확인하지 못했어요. 두 곳의 가격은 300원 차이예요.")
        result = self.chat(QUESTION)
        self.assertEqual(result["chart"], chart)
        self.assertEqual([s["url"] for s in result["sources"]], [DANAWA])
        self.assertIn("확인하지 못했어요", result["text"])

    def test_incomparable_chart_is_hidden(self):
        for urls, unit, value in [
            ([COUPANG], "원", 900), ([COUPANG, MARKET], "개", 900),
            ([COUPANG, MARKET], "원", 0), ([COUPANG, MARKET], "원", -1),
        ]:
            with self.subTest(urls=urls, unit=unit, value=value):
                chart = [dict(PRICES[0], value=value), PRICES[1]]
                self.send.return_value = reply(*urls, chart=chart, unit=unit)
                answer = self.chat(QUESTION)
                self.assertEqual((answer["unit"], answer["chart"]), ("", []))

    def test_missing_product_source_or_search_rejects_without_retry(self):
        for state in ("completed", "failed", None):
            with self.subTest(state=state):
                self.send.reset_mock()
                result = reply(
                    "https://www.coupang.com/", "https://example.org/login?itemId=1",
                    "https://example.org:8443/goods/1", "https://127.0.0.1/goods/1",
                    "https://user@example.org/products/1", "http://example.org/products/1",
                    annotations=[{"type": "url_citation", "url": COUPANG}],
                )
                if state:
                    result["output"][0]["status"] = state
                else:
                    result["output"].pop(0)
                self.send.return_value = result
                with self.assertRaisesRegex(ServiceError, "상품 페이지|웹 검색"):
                    self.chat(QUESTION)
                self.send.assert_called_once()

    @patch("tele.services.assistant.stream_response")
    def test_stream_holds_prices_until_final_product_check(self, stream):
        updates = []
        final = reply(COUPANG, MARKET, text="묶음 가격은 5천 원이에요.")

        def events(env, payload, emit):
            emit({"type": "response.output_item.done", "item": final["output"][0]})
            emit({"type": "response.output_item.added", "output_index": 1,
                  "item": {"type": "message", "id": "m"}})
            emit({"type": "response.output_text.delta", "item_id": "m", "output_index": 1,
                  "delta": '{"text":"묶음 가격은 5천 원'})
            self.assertEqual(updates, [])
            return final

        stream.side_effect = events
        result = self.chat(QUESTION, on_text=updates.append)
        self.assertEqual(updates, [result["text"]])
        updates.clear()
        final = reply("https://www.coupang.com/np/search?q=water")
        with self.assertRaisesRegex(ServiceError, "상품 페이지"):
            self.chat(QUESTION, on_text=updates.append)
        self.assertEqual(updates, [])

    def test_offline_never_uses_example_prices(self):
        self.service.env["TELE_OFFLINE"] = "1"
        with self.assertRaisesRegex(ServiceError, "연습 모드"):
            self.chat(QUESTION)
        self.send.assert_not_called()
