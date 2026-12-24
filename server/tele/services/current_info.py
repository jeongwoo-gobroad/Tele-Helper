"""Which chat questions need fresh information, and which need a place?"""

import re
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
_WEATHER = re.compile(
    r"날씨|일기예보|미세먼지|대기질|황사|강수|폭우|폭염|한파|태풍|체감온도|우산|"
    r"(?:비|눈)(?:가|이|는|도)?(?:올|오|내리|내릴|와|소식|예보|그쳐|그칠)|"
    r"(?:오늘|내일|모레|지금|주말|아침|낮|밤|바깥|밖).{0,16}(?:기온|몇도|온도|춥|추워|덥|더워|더울|추울|맑|흐려)"
)
_LOCAL = re.compile(r"근처|가까운|주변|동네|우리지역|문연약국|영업시간|버스도착|교통상황")
_RECENT = re.compile(r"오늘|내일|모레|지금|현재|이번주|이번달|최근|실시간|최신|요즘")
_LIVE = re.compile(r"뉴스|속보|미세먼지|환율|주가|시세|유가|기름값|경기결과|경기일정|개표|열차시간")
_EXPLAIN = re.compile(r"영어로|일본어로|번역|무슨뜻|뜻이뭐|비유|정의|원리|생기는이유|발음|맞춤법")
_FOLLOW = re.compile(r"(?:그럼|그러면|그런데|그리고)?(?:내일|모레|주말|오후|오전|저녁|밤|거기|[가-힣]{2,8})(?:은|는|도)(?:요|어때|어때요)?")


def chat_context(env, history, *, place=False):
    turns = [re.sub(r"[\s?.!,~]+", "", m["content"]) for m in history if m["role"] == "user"]
    query = turns[-1]
    now = datetime.now(KST).strftime("%Y-%m-%d %H시")
    prompt = f"한국 시각은 {now}입니다. "
    if not place and _EXPLAIN.search(query):
        return False, prompt
    # '그럼 내일은?'도 직전 날씨 질문에 이어 검색해요.
    weather = bool(_WEATHER.search(query) or (
        _FOLLOW.fullmatch(query) and any(_WEATHER.search(s) for s in turns[-3:-1])
    ))
    local = place or weather or bool(_LOCAL.search(query))
    live = local or bool(_LIVE.search(query) or (
        _RECENT.search(query) and re.search(r"가격|기온|온도|운행|경기|소식|상황|일정|발표|결과", query)
    ))
    if local:
        region = (env.get("TELE_DEFAULT_REGION") or "").strip()
        if re.fullmatch(r"[가-힣A-Za-z][가-힣A-Za-z ·-]{0,47}", region):
            prompt += f"""
지역은 지금 질문에 나온 곳이 가장 우선입니다. 앞서 사용자가 지역을 지정했고 이어지는
질문이면 그 지역을 유지하세요. 대화에서 지역을 지정하지 않았을 때만 기본 지역
‘{region}’을 사용하세요. 이 경우 위치를 되묻지 마세요. 답에 기준 지역을 밝혀 주세요.
검색에는 공개된 시·군·구와 필요한 주제만 사용하고 상세 주소나 개인 정보는 넣지 마세요.
"""
        else:
            prompt += "지역이 필요한데 대화에서 알 수 없다면 시·군·구를 한 번만 물어보세요. "
    if live:
        prompt += "지금 바뀔 수 있는 내용입니다. 반드시 웹을 검색하고 날짜가 맞는 최신 자료를 확인하세요. "
    if weather:
        prompt += """
날씨는 대상 지역과 날짜를 넣어 기상청 등 예보 페이지를 검색하세요. 첫 자료가 부실하면
다른 예보 제공처나 가까운 관측소, 상위 시·군의 같은 날짜 예보를 다시 찾아보세요.
구 단위 자료가 없다는 이유만으로 답변을 거절하지 마세요. 대신 어느 지역 자료인지
분명히 밝히고 확인된 하늘 상태·기온·비 소식 중 질문에 필요한 내용을 쉽게 전하세요.
현재 관측과 예보를 구별하고 지난 날짜의 수치나 확인하지 못한 수치는 만들지 마세요.
"""
    return live, prompt
