"""Device-local display name for the family member providing help."""

import re
import unicodedata
from collections.abc import Mapping


def helper_name(env: Mapping[str, str]) -> str:
    value = unicodedata.normalize("NFC", (env.get("TELE_HELPER_NAME") or "").strip())
    # 한 줄에 표시할 짧은 호칭만 받아요. 긴 이름이나 잘못된 설정은 가족으로 표시해요.
    return value if re.fullmatch(r"[가-힣A-Za-z](?:[가-힣A-Za-z ]{0,4}[가-힣A-Za-z])?", value) else "가족"


def with_particle(name: str, pair: str) -> str:
    consonant, vowel = pair.split("/")
    last = name[-1]
    # 한글 완성형은 받침이 없는 글자부터 28자씩 묶여 있어요.
    if "가" <= last <= "힣":
        has_final = (ord(last) - ord("가")) % 28 != 0
    else:
        has_final = last.lower() not in "aeiouy"
    return name + (consonant if has_final else vowel)
