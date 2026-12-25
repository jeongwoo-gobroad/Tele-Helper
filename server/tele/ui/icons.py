"""Offline Lucide icons and the Tele Helper logo."""

from functools import lru_cache

from PyQt6.QtCore import QByteArray, Qt
from PyQt6.QtGui import QIcon, QPainter, QPixmap
from PyQt6.QtSvg import QSvgRenderer

from .lucide import ART

BRAND = ('<path d="M3 4h12v10H9l-4 4v-4H3Z" fill="currentColor"/>'
         '<path d="M18 9h3v10h-2v3l-3-3h-5"/>'
         '<path d="M6 9h6M9 6v6" stroke="white"/>')


@lru_cache(maxsize=96)
def icon(name: str, color: str, size: int) -> QIcon:
    body = BRAND.replace("currentColor", color) if name == "brand" else ART[name]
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
