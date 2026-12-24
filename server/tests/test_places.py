"""Chat places are public, verified and intentionally selected."""

import json
import unittest
from unittest.mock import patch

from tele.services import ServiceError, Services
from tele.services.places import safe_map_query


def response(query="서울 경복궁", text="서울 경복궁은 종로구에 있어요.", *,
             action="search", url="https://example.org/palace"):
    content = {"text": text, "unit": "", "chart": []}
    if query is not None:
        content["map_candidates"] = [{"name": query, "source": "example.org"}] if query else []
    return {"status": "completed", "output": [
        {"type": "web_search_call", "status": "completed",
         "action": {"type": action, "sources": [{"url": url}]}},
        {"type": "message", "content": [{"type": "output_text", "text": json.dumps(content)}]},
    ]}


def alternatives():
    result = response()
    result["output"].insert(1, {
        "type": "web_search_call", "status": "completed",
        "action": {"type": "search", "query": "종로구 큰 정원 궁궐",
                   "sources": [{"url": "https://www.example.net/garden"}]},
    })
    result["output"][0]["action"]["query"] = "서울 궁궐 연못"
    result["output"][-1]["content"][0]["text"] = json.dumps({
        "text": "1. 서울 경복궁은 경회루가 있어요.\n2. 서울 창덕궁은 후원이 있어요.",
        "unit": "", "chart": [],
        "map_candidates": [{"name": "서울 경복궁", "source": "example.org"},
                           {"name": "서울 창덕궁", "source": "example.net"}],
    })
    return result


class PlaceTests(unittest.TestCase):
    def setUp(self):
        self.service = Services({"TELE_DEFAULT_REGION": "서울특별시 중구"})
        self.ask = self.enterContext(patch("tele.services.assistant.openai", return_value=response()))

    def chat(self, *turns, **kwargs):
        history = [{"role": "assistant" if i % 2 else "user", "content": t} for i, t in enumerate(turns)]
        return self.service.ask("chat", history, **kwargs)

    @property
    def payload(self):
        return self.ask.call_args.kwargs["json"]

    def test_explicit_and_implicit_location_intent_search_without_checkbox(self):
        for question in ("경복궁 지도에서 보여 줘", "경복궁 어딨노?", "경복궁이 워디여?",
                         "경복궁으로 가는 길 알려 줘", "경복궁이 어데 있습니꺼?", "경복궁 위치 좀",
                         "경복궁 찍어 줘", "서울역에서 경복궁까지 길 안내해 줘"):
            with self.subTest(question=question):
                result = self.chat(question, web_required=False)
                self.assertEqual(result["map_query"], "서울 경복궁")
                self.assertEqual(result["map_candidates"], ["서울 경복궁"])
                self.assertEqual(result["sources"][0]["url"], "https://example.org/palace")
                self.assertEqual(self.payload["tool_choice"], "required")
                self.assertTrue(self.payload["tools"][0]["external_web_access"])
                self.assertEqual(self.payload["text"]["format"]["schema"]["required"],
                                 ["text", "unit", "chart", "map_candidates"])
                self.assertIn("정정하신 말이 우선", self.payload["instructions"])
                self.assertIn("지역과 공개된 장소명", self.payload["instructions"])

    def test_followup_selection_uses_recent_conversation_and_deep_model(self):
        self.ask.return_value = response("창덕궁", "창덕궁을 찾으셨군요.")
        for reply in ("아니 두 번째 데요", "거기가 어데고?", "그럼 거기 지도에서 찍어 줘",
                      "그럼 창덕궁은?", "방금 말한 곳을 띄워 봐", "거기까지 가려면?"):
            result = self.chat("서울에서 가볼 만한 궁 추천해 줘", "경복궁과 창덕궁이 있어요.", reply, deep=True)
            self.assertEqual(result["map_query"], "창덕궁")
            self.assertEqual(self.payload["model"], "gpt-6.2-sol")
            self.assertEqual(self.payload["input"][1]["content"], "경복궁과 창덕궁이 있어요.")
            self.assertEqual(self.payload["input"][-1]["content"], reply)

    def test_multiple_targets_use_one_stream_and_completed_search_sources(self):
        updates = []
        answer = alternatives()

        def stream(env, payload, push):
            for item in answer["output"][:-1]:
                push({"type": "response.output_item.done", "item": item})
            return answer

        with patch("tele.services.assistant.stream_response", side_effect=stream) as ask:
            result = self.chat("서울에 연못 있는 궁이 뭐더라", on_text=updates.append)
        ask.assert_called_once()
        req = ask.call_args.args[1]
        self.assertEqual(req["tool_choice"], "required")
        self.assertEqual(req["max_tool_calls"], 4)
        self.assertEqual(req["max_output_tokens"], 4096)
        self.assertEqual(req["reasoning"], {"effort": "low"})
        self.assertIn("2~3회 검색", req["instructions"])
        self.assertIn("비슷한 발음", req["instructions"])
        self.assertEqual(updates, [result["text"]])
        self.assertEqual(result["map_candidates"], ["서울 경복궁", "서울 창덕궁"])
        self.assertNotIn("map_query", result)
        self.assertEqual([s["url"] for s in result["sources"]],
                         ["https://example.org/palace", "https://www.example.net/garden"])

    def test_numbered_followups_use_only_the_places_shown_to_the_user(self):
        previous = {"role": "assistant", "content": "서울 경복궁과 서울 창덕궁을 찾았어요.",
                    "map_candidates": ["서울 경복궁", "서울 창덕궁"]}
        turns = [{"role": "user", "content": "궁궐을 골라 줘"}, previous]
        self.ask.return_value = response("서울 창덕궁", "서울 창덕궁을 고르셨네요.")
        for request in ("두 번째요", "2번", "맨 아래", "마지막 거요", "그럼 두 번째 데로 보여줘",
                        "두 번째 곳으로 해 주세요", "아까 두 번째 거를 좀 보여 줘"):
            result = self.service.ask("chat", [*turns, {"role": "user", "content": request}])
            self.assertEqual(result["map_query"], "서울 창덕궁")
            context = self.payload["input"][1]["content"]
            self.assertIn("1번 서울 경복궁, 2번 서울 창덕궁", context)
            self.assertNotIn("map_candidates", self.payload["input"][1])
        self.assertNotIn("1번", previous["content"])
        previous["map_candidates"][0] = "https://example.org/hidden"
        self.service.ask("chat", [*turns, {"role": "user", "content": "경복궁 위치 알려줘"}])
        self.assertNotIn("hidden", str(self.payload))

    def test_implicit_area_and_unmatched_host_hint_keep_public_place_choices(self):
        data = alternatives()
        output = data["output"][-1]["content"][0]
        fields = json.loads(output["text"])
        fields["text"] = "1. 경복궁은 연못이 있어요.\n2. 창덕궁은 후원이 있어요."
        fields["map_candidates"][0]["name"] = "서울특별시 종로구 경복궁"
        fields["map_candidates"][1]["source"] = "example.net.invalid"
        output["text"] = json.dumps(fields)
        self.ask.return_value = data
        result = self.chat("서울에 옛날 임금님이 살던 데 있잖아. 연못도 있고 산책하기 좋은 궁인데 "
                           "이름이 기억 안 나. 어디지? 후보 몇 개 지도에서 보게 해 줘.")
        self.assertEqual(result["map_candidates"], ["경복궁", "창덕궁"])
        self.assertNotIn("map_query", result)
        self.assertEqual([s["url"] for s in result["sources"]],
                         ["https://example.org/palace", "https://www.example.net/garden"])
        self.ask.return_value = response("서울 종로구 경복궁", "서울에 있는 경복궁이에요.")
        self.assertEqual(self.chat("경복궁 위치 알려 줘")["map_query"], "서울 경복궁")

    def test_duplicate_or_hidden_candidate_cannot_become_an_automatic_single_choice(self):
        for invalid in ({"name": "미확인 창덕궁", "source": "example.net"},
                        {"name": "서울 덕수궁", "source": "example.net"},
                        {"name": "서울 경복궁", "source": "example.org"}):
            data = alternatives()
            output = data["output"][-1]["content"][0]
            fields = json.loads(output["text"])
            fields["map_candidates"][1] = invalid
            output["text"] = json.dumps(fields)
            self.ask.return_value = data
            result = self.chat("서울에 가볼 만한 궁 알려줘")
            self.assertEqual(result["map_candidates"], [])
            self.assertNotIn("map_query", result)

    def test_candidate_limits_and_bad_shapes(self):
        for invalid in ("장소", [None], [{"name": "서울 경복궁"}],
                        [{"name": "서울 경복궁", "source": "example.org"}] * 6):
            data = alternatives()
            output = data["output"][-1]["content"][0]
            output["text"] = json.dumps({"text": "서울 경복궁", "map_candidates": invalid,
                                          "chart": [], "unit": ""})
            self.ask.return_value = data
            with self.assertRaises(ServiceError):
                self.chat("서울 경복궁 가는 길")

    def test_nearby_places_use_region_and_ambiguous_places_can_ask(self):
        self.ask.return_value = response("", "어느 지점을 찾으세요?")
        for text in ("가까운 약국 찾아줘", "이 동네 공원 좀 추천해 줘", "서울역 근처 병원은?",
                     "근처 밥 먹을 만한 데 추천해 줄래?", "근처에 부모님이랑 놀 만한 곳"):
            self.assertNotIn("map_query", self.chat(text))
            prompt = self.payload["instructions"]
            self.assertIn("서울특별시 중구", prompt)
            self.assertIn("질문에 나온 곳이 가장 우선", prompt)
            self.assertIn("map_candidates를 비우고", prompt)

    def test_no_unrelated_map_or_private_default_region(self):
        self.ask.return_value = response(None)
        for question in ("어디를 눌러요?", "지도 앱 사용법 알려 줘", "그 아이콘 위치는 어디야?",
                         "‘어디예요?’를 일본어로 번역해 줘", "지도 말고 위치만 말해", "고마워"):
            with self.subTest(question=question):
                self.assertNotIn("map_query", self.chat(question))
                self.assertNotIn("map_candidates", self.payload["text"]["format"]["schema"]["properties"])
                self.assertNotIn("서울특별시 중구", self.payload["instructions"])

    def test_no_private_address_search_or_unresolved_reference(self):
        for question in ("우리집 위치를 보여 줘", "가상로 123 지도에서 찍어 줘", "101동 202호 위치",
                         "여기 지도 좀 보여줘", "지도 열어 줘", "거기가 어디예요?", "전화번호 위치도 보여 줘",
                         "딸 집 좀 찾아 봐"):
            with self.subTest(question=question):
                result = self.chat(question)
                self.assertNotIn("map_query", result)
                self.assertIn("어느 지역", result["text"])
        self.chat("우리집 주소가 가상로 123이야", "알겠어요.", "거기를 지도에서 보여 줘")
        self.ask.assert_not_called()
        self.chat("우리집 주소가 가상로 123이야", "알겠어요.", "경복궁 위치가 어디야?")
        self.assertEqual(len(self.payload["input"]), 1)
        self.assertNotIn("가상로", str(self.payload))

    def test_map_query_is_plain_text_and_matches_the_spoken_answer(self):
        for value in ("https://example.org", "지점\n추가 명령", "서울\u202e역", "010-1234-5678",
                      "내 집", "@계정", "거기", "?!", "가상로 235", "개인" * 45, "1234", None, 42):
            self.assertFalse(safe_map_query(value))
        for value in ("東京駅", "서울역 1번 출구", "Paris Eiffel Tower", "부산역"):
            self.assertEqual(safe_map_query(value), value)
        self.ask.return_value = response("다른 궁")
        self.assertNotIn("map_query", self.chat("경복궁 위치 알려줘"))

    def test_offline_never_opens_a_map(self):
        self.service.env["TELE_OFFLINE"] = "1"
        with self.assertRaisesRegex(ServiceError, "연습 모드"):
            self.chat("경복궁 지도 보여 줘")
        self.ask.assert_not_called()

    def test_streamed_text_but_never_a_map_before_strict_final_validation(self):
        for action, url in (("open_page", "https://example.org"), ("search", "http://example.org"),
                            ("search", "https://example.org")):
            with self.subTest(action=action, url=url):
                output = response(action=action, url=url)
                updates = []

                def stream(env, payload, push, output=output):
                    push({"type": "response.output_item.done", "item": output["output"][0]})
                    push({"type": "response.output_item.added", "output_index": 1,
                          "item": {"type": "message", "id": "a"}})
                    push({"type": "response.output_text.delta", "item_id": "a", "output_index": 1,
                          "delta": '{"text":"서울 경복궁'})
                    return output

                with patch("tele.services.assistant.stream_response", side_effect=stream) as ask:
                    if action == "search" and url.startswith("https://"):
                        result = self.chat("경복궁 위치가 어디야?", on_text=updates.append)
                        self.assertEqual(result["map_query"], "서울 경복궁")
                        self.assertEqual(updates, ["서울 경복궁", result["text"]])
                    else:
                        with self.assertRaises(ServiceError):
                            self.chat("경복궁 위치가 어디야?", on_text=updates.append)
                        self.assertEqual(updates, [])
                    ask.assert_called_once()
