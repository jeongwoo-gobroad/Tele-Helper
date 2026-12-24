import locale


def prepare_audio_locale():
    # Pi의 PyAV가 FFmpeg의 한국어 오류 메시지를 ASCII로 읽으면 양쪽 변환이 멈춰요.
    if hasattr(locale, "LC_MESSAGES") and locale.setlocale(locale.LC_MESSAGES) != "C":
        locale.setlocale(locale.LC_MESSAGES, "C")
