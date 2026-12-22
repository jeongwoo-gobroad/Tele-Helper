"""Render examples. Public live captures come from screen_walk and lesson_walk."""

import argparse
import os
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PyQt6.QtCore import QObject, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QFont, QImage
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QAbstractButton, QApplication

from tele.store import DEFAULTS
from tele.ui import Window
from tele.vision import annotated, cell_mark, grid_shape, mock_camera, phone_view


class Demo(QObject):
    changed = pyqtSignal(str, dict)
    frame = pyqtSignal(object)
    mock = True
    helper_name = "가족"
    preferences = {**DEFAULTS, "ai_voice": "seoyeon", "ai_volume": 80, "ai_speed": 90}

    def action(self, name, data):
        if name in ("reserve", "shutdown"):
            raise AssertionError("preview only")
        if name == "settings":
            self.changed.emit(name, data)


@patch("tele.ui.window.korean_time", return_value=datetime(2026, 12, 22, 10, 8))
def render(folder, clock):
    folder.mkdir(parents=True, exist_ok=True)
    app = QApplication([])
    app.setFont(QFont("Noto Sans CJK KR"))
    demo = Demo()
    window = Window(demo, QSize(720, 1280))
    window.show()
    app.processEvents()

    def tap(*names):
        for name in names:
            button = window.page.findChild(QAbstractButton, name)
            assert button and button.isEnabled(), name
            QTest.mouseClick(button, Qt.MouseButton.LeftButton)
            app.processEvents()

    def say(message):
        tap("record", "record")
        demo.changed.emit("transcript", {"text": message})
        app.processEvents()

    def save(name, *, home=True):
        QTest.qWait(150)
        if not window.grab().save(str(folder / (name + ".png"))):
            raise OSError(name)
        if home:
            tap("home")

    view = phone_view(*mock_camera())
    image = annotated(view.frame, cell_mark("D3", grid_shape(view.phone), view.bounds))
    frame = QImage(image.data, 480, 960, image.strides[0], QImage.Format.Format_BGR888).copy()
    save("home")
    tap("remote", "confirm")
    demo.changed.emit("status", {"text": "가족과 연결됐어요."})
    demo.changed.emit("note", {"text": "분홍색 사진 그림을 눌러 보세요."})
    demo.frame.emit(frame)
    save("remote")
    tap("reserve", "day-plus", "time-plus")
    say("손주 사진을 가족에게 보내는 방법이 궁금해요.")
    save("reserve")
    tap("chat", "web-reference")
    say("지구와 화성의 달은 몇 개인가요?")
    tap("send")
    demo.changed.emit("reply", {
        "text": "지구는 달이 한 개, 화성은 두 개예요.",
        "chart": [{"label": "지구", "value": 1}, {"label": "화성", "value": 2}],
        "unit": "개",
        "sources": [{"title": "NASA · 태양계의 위성", "url": "https://science.nasa.gov/solar-system/moons/"}],
    })
    save("chat")
    tap("learn")
    save("learn", home=False)
    tap("일본어", "초급", "길 묻기")
    demo.changed.emit("reply", {"text": "駅はどこですか。\n역은 어디예요?"})
    say("駅はどこですか。")
    tap("send")
    demo.changed.emit("reply", {"text": "まっすぐです。\n곧장 가시면 돼요."})
    save("learn-study")
    tap("learn", "conversation", "일본어", "하")
    demo.changed.emit("reply", {"text": "こんにちは。何を話しましょうか。"})
    say("公園を散歩しました。")
    tap("send")
    demo.changed.emit("reply", {"text": "いいですね。公園で何を見ましたか。"})
    save("learn-conversation", home=False)
    tap("review")
    demo.changed.emit("review", {
        "text": "산책한 곳을 잘 말했어요. 언제 갔는지도 덧붙여 보세요.\n"
                "今朝、公園を散歩しました。\n오늘 아침에 공원을 산책했어요.",
    })
    save("learn-review")
    tap("history")
    demo.changed.emit("history", {"items": [
        {"date": "2026.12.22 10:05", "mode": "assist", "title": "휴대전화에서 사진 찾기"},
        {"date": "2026.12.21 18:10", "mode": "remote", "title": "메시지 글씨 크게 바꾸기"},
        {"date": "2026.12.21 15:30", "mode": "learn", "title": "식당에서 물 부탁하기"},
        {"date": "2026.12.20 11:00", "mode": "chat", "title": "지구와 화성의 달 비교하기"},
    ]})
    save("history")
    clock.return_value = datetime(2026, 12, 22, 20, 8)
    demo.changed.emit("settings", {"theme": "auto"})
    tap("settings")
    save("settings")
    tap("settings", "ai-voice")
    save("voice")
    tap("shutdown")
    save("shutdown")
    window.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path, help="Output directory for the sample PNG screens")
    render(parser.parse_args().folder)
