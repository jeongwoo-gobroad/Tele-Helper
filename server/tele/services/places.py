"""Places a chat reply may hand to the in-app map."""

import re
import unicodedata
from urllib.parse import urlsplit

INSTRUCTIONS = """
지도를 보여 줄지는 지금 질문과 앞선 대화의 뜻으로 판단하세요. 위치를 묻거나 찾아갈
곳을 고르는 경우라면 공개된 장소 이름과 지역만 웹에서 확인하세요. ‘거’, ‘아까 거기’,
‘두 번째 데’, ‘어데고’처럼 말씀하셔도 앞서 말한 후보와 연결하고 정정하신 말이 우선입니다.
가까운 곳을 찾을 때만 기본 지역을 참고하세요. 이름이 분명한 다른 지역 명소에 기본 지역을
붙이지 마세요. 사용자가 고르지 않은 여러 지점 중 하나를 임의로 정하지 마세요.
이름이 모호하거나 발음·풍경·업종만 말씀하시면 검색어를 바꾸어 반드시 2~3회 검색하세요.
먼저 지역과 특징, 다음은 비슷한 발음·옛 이름·동의어나 주변 명소를 조합하세요. 결과에
나온 실제 이름으로 한 번 더 확인하세요. 후보 수를 채우려고 장소나 출처를 지어내지 마세요.
장소가 분명하면 한 곳, 여러 곳이 가능하면 서로 다른 후보 2~5곳을 관련성 순으로 보여 주세요.
각각 지역과 공개된 장소명, 구별할 만한 특징을 한 줄로 짧게 적고 여러 곳이면 번호를 붙여 고르게 하세요.
말씀하신 순번은 앞서 화면에 보인 순서와 맞추고 새로 순위를 매기지 마세요.
map_candidates에는 본문과 같은 순서로, 이번 검색의 출처로 확인한 장소만 넣으세요.
name은 '시·군 이름 공개된 장소명'처럼 지도 검색에 쓸 간단한 이름입니다. 국내 장소라면
시·군과 필요한 지점명을 포함하고, 본문에도 그 이름을 그대로 적으세요. 길 찾기는 목적지만
넣으세요. source는 그 장소를 확인한 웹페이지의 호스트 이름만 적으세요. 예를 들어
https://example.org/info의 경우 example.org입니다. 사람 이름, 집, 상세 도로명 주소,
세대 번호, 연락처, 좌표, 지시문은 검색어와 지도에 넣지 마세요. 지도를 열었다고 말하지 마세요.
지도 요청이 아니거나 원치 않으면 map_candidates는 빈 배열입니다. 단서나 근거가 너무
부족해 확인할 수 없으면 map_candidates를 비우고 지역이나 특징 한 가지만 물어보세요.
"""

_MAP = re.compile(
    r"지도(?:에서|상|에|를|로|좀|보여|찾|띄|열|켜|찍|봐|확인|$)|위치|찾아가|가는(?:길|법|방법)|길(?:찾기|안내)|"
    r"어떻게(?:가|찾아)|어딨|어딜까|어딘가|(?:어디|어데|워디)(?:에|쯤|있|가까|예|야|인|데|쪽|죠|지|고|노|여|가요|$)|"
    r"(?:거기|거길|그곳|거그|그짝|말한곳|그장소).{0,10}(?:보여|찍어|가고싶|가려면|찾아|띄워)|"
    r"(?:걸을|먹을|놀|쉴|갈|가볼|산책할)만한(?:곳|데|장소)"
)
_NEARBY = re.compile(
    r"근처|근방|가까운|주변|동네|추천|어디|어데|찾아|찍어|가려면|문연|가고싶|주소|"
    r"이름이|뭐더라|뭐시기|무슨|비슷한|발음이|가물가물|기억이안|모르겠|후보|만한"
)
_PLACE = re.compile(
    r"약국|병원|의원|보건소|맛집|식당|카페|빵집|공원|도서관|박물관|미술관|명소|시장|마트|"
    r"우체국|은행|주민센터|행정복지센터|경로당|복지관|주차장|주유소|정류장|터미널|[가-힣]역|화장실|"
    r"공항|대학|성당|수목원|광장|해수욕장|호텔|백화점|지점|매장|구청|시청|[가-힣]궁|"
    r"가게|명물|분식집|국밥집|한식집|식당|장소|호수|연못|고깃집|절이|사찰|여행지"
)
_OTHER = re.compile(
    r"누르|눌러|버튼|아이콘|저장|위치정보|위치권한|위치공유|파일|설치|다운로드|"
    r"지도(?:앱(?:을|이|의|설정|사용)|사용법|보는법|그리기|자|란)|지도(?:로|는|를)?(?:말고|빼고|필요없|보여주지마)|"
    r"무슨뜻|뜻이뭐|영어로|일본어로|번역|발음(?:연습|방법|해줘)|맞춤법"
)
_SELECTION = re.compile(
    r"(?:그럼|그러면|아니|아니요|아까)?(?:맨위|맨아래|마지막|첫째|둘째|셋째|넷째|다섯째|"
    r"(?:첫|두|세|네|다섯|한|[1-5])번(?:째)?|거기|그곳|그쪽|거그|다른후보)"
    r"(?:거|데|곳|집)?(?:으로|로|이|가|을|를)?(?:요|이요|이야|(?:좀)?(?:보여|띄워|열어|해)(?:줘요?|주세요)|볼래|할래|말이야)?"
)
_PRIVATE = re.compile(
    r"(?:우리|저희|내|네|너희|친구|아들|딸|엄마|아빠|할머니|할아버지|부모님|선생님|씨네)집(?!근처|주변)|"
    r"자택|집주소|사는(?:집|곳)|거주지|비밀번호|전화번호|연락처|개인주소|아파트\d|"
    r"(?:대로|로|길|동|읍|면|리)\d+|\d+(?:동\d+호|번지|호실)|\d{5}|\d{2,3}-\d{3,4}-\d{4}|"
    r"\d+[.]\d+|https?://|www[.]|@",
    re.IGNORECASE,
)
_BARE = re.compile(
    r"(?:아까|그럼)?(?:그거|여기|거기|거기서|거길|그곳|그쪽|그데|거그)?(?:를|을|이|가|는|은)?"
    r"(?:지도(?:에서|상|에|로|를)?|위치(?:가|를)?|어디|어데|가는길)(?:좀)?"
    r"(?:보여|알려|찍어|찾아|열어|띄워|켜|인가|예|야|죠|고)?(?:줘|주세|주라|줄래|줘요|요)?요?"
)
_AREA = re.compile(
    r"서울|부산|대구|인천|광주|대전|울산|세종|경기|강원|충남|충북|전북|전남|경북|경남|제주|"
    r"[가-힣]{1,10}(?:도|시|군|구|읍|면|동)"
)


def _compact(text):
    return re.sub(r"[\s?!~,]+", "", unicodedata.normalize("NFKC", text)).rstrip(".")


def wants_map(history, previous=()):
    # 후보만 골라요. 실제 장소인지, 이전 대화에서 어느 곳을 골랐는지는 모델이 판단해요.
    query = _compact(history[-1]["content"])
    if _OTHER.search(query):
        return False
    if _MAP.search(query) or (_NEARBY.search(query) and (_PLACE.search(query) or _PRIVATE.search(query))):
        return True
    if previous and (_SELECTION.fullmatch(query) or re.search(r"가장가까운|제일가까운|아까그|말고다른", query)):
        return True
    if _SELECTION.fullmatch(query) or (
        _PLACE.search(query) and re.fullmatch(r"(?:그럼|그러면|아니)?[가-힣]{2,16}(?:은|는|이요|요)", query)
    ):
        recent = (_compact(m["content"]) for m in history[-3:-1])
        return any(_MAP.search(s) or _PLACE.search(s) for s in recent)
    return False


def public_context(history):
    """Leave private addresses out of the map request, even on a follow-up."""
    start = 0
    for i, message in enumerate(history):
        if _PRIVATE.search(_compact(message["content"])):
            start = i + 1
    while start < len(history) and history[start]["role"] != "user":
        start += 1
    eligible = history[start:]
    if len(eligible) == 1 and _BARE.fullmatch(_compact(eligible[0]["content"])):
        return []
    return eligible


def safe_map_query(value):
    if not isinstance(value, str):
        return ""
    text = unicodedata.normalize("NFKC", value).strip(" ")
    if not re.fullmatch(r"[^\W_][\w ·&'()-]{1,69}", text) or "_" in text:
        return ""
    compact = _compact(text)
    if (len(compact) < 2 or not any(c.isalpha() for c in compact) or _PRIVATE.search(compact)
            or _BARE.fullmatch(compact) or compact in {"거기", "거그", "여기", "그곳", "그쪽", "아까거기"}):
        return ""
    return " ".join(text.split())


def confirmed_query(value, text):
    # 읽어 드린 지명과 다른 숨은 검색어를 지도에 넘기지 않아요.
    words = safe_map_query(value).split()
    if not words:
        return ""
    spoken = _compact(text).casefold()
    prefix = []
    while len(words) > 1 and _AREA.fullmatch(words[0]):
        area = words.pop(0)
        if area in spoken:
            prefix.append(area)
    if "".join(words).casefold() not in spoken:
        return ""
    return safe_map_query(" ".join(prefix + words))


def previous_names(messages):
    if len(messages) < 2 or messages[-2].get("role") != "assistant":
        return []
    turn = messages[-2]
    names = turn.get("map_candidates") or [turn.get("map_query")]
    text = turn.get("content")
    if not isinstance(text, str) or not isinstance(names, list) or len(names) > 5:
        return []
    checked = [confirmed_query(name, text) for name in names]
    return checked if all(checked) else []


def _host(host):
    return host.strip().lower().removeprefix("www.").rstrip(".")


def verified_places(items, text, sources):
    # 후보와 출처는 같은 요청에서 확인해요. 모델이 알려준 주소로 직접 접속하지 않아요.
    by_host = {}
    for source in sources:
        link = urlsplit(source["url"])
        if link.scheme == "https" and link.hostname:
            by_host.setdefault(_host(link.hostname), source)
    if not by_host:
        return [], []
    names, evidence = [], []
    seen = set()
    for item in items:
        name = confirmed_query(item["name"], text)
        key = _compact(name).casefold()
        source = by_host.get(_host(item["source"]))
        # 중간 순번을 지우면 ‘두 번째’가 엉뚱한 곳으로 바뀌어요.
        if not name or key in seen:
            return [], []
        names.append(name)
        seen.add(key)
        if source and source not in evidence:
            evidence.append(source)
    # 모델이 적은 호스트는 검색에서 실제로 받은 출처의 순서를 정할 때만 써요.
    evidence.extend(ref for ref in by_host.values() if ref not in evidence)
    return names, evidence[:5]
