"""Small line pictograms drawn for the touch display."""

from functools import lru_cache

from PyQt6.QtCore import QByteArray, Qt
from PyQt6.QtGui import QIcon, QPainter, QPixmap
from PyQt6.QtSvg import QSvgRenderer

ART = {
    "brand": '<path d="M3 4h12v10H9l-4 4v-4H3Z" fill="currentColor"/>'
             '<path d="M18 9h3v10h-2v3l-3-3h-5"/>'
             '<path d="M6 9h6M9 6v6" stroke="white"/>',
    "remote": '<path d="M5 3H3c-1 0-1 2-.7 4.1A19 19 0 0 0 17 21.7c2 .3 4 .3 4-.7v-4l-5-2-2.5 2.1A17 17 0 0 1 7 10.5L9.1 8 7 3Z"/>'
              '<path d="M13 3h8v7h-3l-3 2v-2h-2Z"/>',
    "reserve": '<rect x="3" y="5" width="18" height="16" rx="3"/>'
               '<path d="M3 10h18M8 3v4m8-4v4M9 15l2 2 4-4"/>',
    "assist": '<rect x="4" y="2" width="13" height="20" rx="3"/>'
              '<path d="M9 5h3m-2 14h1M13 11l8 2-3 2 2 3-2 1-2-3-2 3Z" fill="currentColor"/>',
    "chat": '<path d="M13 17a9 9 0 0 1-4-.3L4 19l.7-4C-.5 8.5 5.2 2 12 2s12.2 6.5 7.3 12.5"/>'
            '<path d="M7 9h.2m4.8 0h.2M17 9h.2M16 18v1m3-3v5m3-4v3"/>',
    "learn": '<path d="M2 6h12M8 3v3m4 0C11 11 8 14 3 16m2-7c1 2 3 4 6 5m1 7 4.5-12L21 21m-7-4h5"/>',
    "history": '<path d="M3 5v5h5M3.5 9a9 9 0 1 1 .3 7M12 7v5l4 2"/>',
    "settings": '<circle cx="12" cy="12" r="3.2"/>'
                '<path d="M10 2h4l.7 2.4 2 .9 2.3-1.1L21.8 7l-1.1 2.3.9 2 1.4.5v2.1l-2 1-.8 1.6.9 2.4-2.4 2.1-2.5-1-1.6.7-.6 1.3h-4l-.7-2.4-2-.9L5 19.8 2.2 17l1.1-2.3-.9-2L1 12.2v-2.1l2-1 .8-1.6-.9-2.4L5.3 3l2.5 1 1.6-.7Z"/>',
    "shutdown": '<path d="M12 2v9M6.5 5.5a9 9 0 1 0 11 0"/>',
    "back": '<path d="m14 4-8 8 8 8"/>',
    "home": '<path d="M3 10 12 3l9 7v10a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1Z"/>',
    "record": '<rect x="9" y="2" width="6" height="13" rx="3"/>'
              '<path d="M5 11a7 7 0 0 0 14 0m-7 7v4m-4 0h8"/>',
    "stop": '<rect x="5" y="5" width="14" height="14" fill="currentColor" rx="2"/>',
    "check": '<path d="m4 12 5 5L20 6"/>',
    "plus": '<path d="M4 12h16M12 4v16"/>',
    "minus": '<path d="M4 12h16"/>',
}


@lru_cache(maxsize=96)
def icon(name: str, color: str, size: int) -> QIcon:
    body = ART[name].replace("currentColor", color)
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
        f'stroke="{color}" stroke-width="1.85" stroke-linecap="round" '
        f'stroke-linejoin="round">{body}</svg>'
    )
    renderer = QSvgRenderer(QByteArray(svg.encode()))
    pixels = QPixmap(size * 2, size * 2)
    pixels.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixels)
    renderer.render(painter)
    painter.end()
    return QIcon(pixels)
