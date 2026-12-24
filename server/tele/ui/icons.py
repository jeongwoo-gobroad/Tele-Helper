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
    "map": '<path d="M20 10c0 5-8 12-8 12S4 15 4 10a8 8 0 1 1 16 0Z"/><circle cx="12" cy="10" r="3"/>',
    "web": '<circle cx="12" cy="12" r="9"/><ellipse cx="12" cy="12" rx="4" ry="9"/><path d="M3 12h18"/>',
    "home": '<path d="M3 10 12 3l9 7v10a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1Z"/>',
    "record": '<rect x="9" y="2" width="6" height="13" rx="3"/>'
              '<path d="M5 11a7 7 0 0 0 14 0m-7 7v4m-4 0h8"/>',
    "voice": '<path d="M3 9h4l5-5v16l-5-5H3zM16 8a6 6 0 0 1 0 8M19 5a10 10 0 0 1 0 14"/>',
    "headset": '<path d="M3 14v-3a9 9 0 0 1 18 0v5c0 3-2 5-5 5h-3"/>'
               '<rect x="3" y="11" width="4.5" height="7" rx="1.6" fill="currentColor"/>'
               '<rect x="16.5" y="11" width="4.5" height="7" rx="1.6" fill="currentColor"/>'
               '<path d="M11 21h2" stroke-width="3"/>',
    "headset-off": '<path d="M3 14v-3q0-2 .8-3.7M7.5 3.2A9 9 0 0 1 21 11v5M16 21h-3"/>'
                   '<rect x="3" y="11" width="4.5" height="7" rx="1.6" fill="currentColor"/>'
                   '<path d="M16.5 12q.2-1 1.6-1H21v5Z" fill="currentColor"/>'
                   '<path d="M11 21h2" stroke-width="3"/><path d="M2 2l20 20" stroke-width="2.3"/>',
    "wifi": '<path d="M2 8q10-9 20 0M5.3 12q6.7-6 13.4 0M8.5 16q3.5-3 7 0"/>'
            '<circle cx="12" cy="20" r="1" fill="currentColor"/>',
    "wifi-mid": '<path d="M5.3 12q6.7-6 13.4 0M8.5 16q3.5-3 7 0"/>'
                '<circle cx="12" cy="20" r="1" fill="currentColor"/>',
    "wifi-low": '<path d="M8.5 16q3.5-3 7 0"/><circle cx="12" cy="20" r="1" fill="currentColor"/>',
    "wifi-off": '<path d="m3 3 18 18M2 8q1.3-1.2 3-2M9 4q7-1.5 13 4M5.3 12q2-2 4-2.4M15 10l3.7 2M8.5 16q3.5-3 7 0"/>'
                '<circle cx="12" cy="20" r="1" fill="currentColor"/>',
    "refresh": '<path d="M21 4v6h-6M3 20v-6h6M4 8a9 9 0 0 1 16.5 1M20 16a9 9 0 0 1-16.5-1"/>',
    "lock": '<rect x="5" y="10" width="14" height="11" rx="3"/><path d="M8 10V7a4 4 0 0 1 8 0v3m-4 5v2"/>',
    "qr": '<path d="M3 3h6v6H3zM15 3h6v6h-6zM3 15h6v6H3zM14 14h3v3h4M14 21h3m4-7v-1m0 8v-1"/>',
    "expand": '<path d="m5 9 7 7 7-7"/>',
    "collapse": '<path d="m5 15 7-7 7 7"/>',
    "stop": '<rect x="5" y="5" width="14" height="14" fill="currentColor" rx="2"/>',
    "check": '<path d="m4 12 5 5L20 6"/>',
    "light": '<circle cx="12" cy="12" r="4.5"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5"/>',
    "dark": '<path d="M20.8 14a9 9 0 0 1-10.8-10.8A9 9 0 1 0 20.8 14Z"/>',
    "auto": '<circle cx="12" cy="12" r="9"/><path d="M12 3a9 9 0 0 1 0 18Z" fill="currentColor"/>',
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


@lru_cache(maxsize=8)
def flag(language: str, height: int) -> QPixmap:
    # 국기 글리프가 없는 기기에서도 같은 배지가 보이게 한다.
    if language == "일본어":
        width = 195
        body = '<circle cx="97.5" cy="65" r="39" fill="#bc002d"/>'
    else:
        width = 247
        stripes = "".join(
            f'<rect y="{y}" width="247" height="10" fill="#b31942"/>'
            for y in range(0, 130, 20)
        )
        stars = "".join(
            f'<path transform="translate({x*98.8/12:.2f},{y*7})" fill="white" '
            'd="M0 -4L.9 -1.24H3.8L1.45 .47 2.35 3.24 0 1.53 -2.35 3.24 -1.45 .47 -3.8 -1.24H-.9Z"/>'
            for y in range(1, 10) for x in range(1 if y % 2 else 2, 12, 2)
        )
        body = stripes + '<rect width="98.8" height="70" fill="#0a3161"/>' + stars
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} 130">'
        f'<rect width="{width}" height="130" fill="white"/>{body}'
        f'<rect width="{width}" height="130" stroke="#91a5c0" stroke-width="4" fill="none"/></svg>'
    )
    image = QPixmap(round(height * width / 130) * 3, height * 3)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    QSvgRenderer(QByteArray(svg.encode())).render(painter)
    painter.end()
    return image.scaledToHeight(height, Qt.TransformationMode.SmoothTransformation)
