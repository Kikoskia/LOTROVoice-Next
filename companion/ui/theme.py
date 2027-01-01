"""Colours, type and the style sheet. One dark look that sits well beside the game."""
import functools

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

BACK, PANEL, RAISED, LINE = '#101c1e', '#17282b', '#203638', '#2c474a'
TEXT, MUTED, FAINT = '#f1f1e9', '#a3b8b5', '#7d9592'
GOLD, GOLD_HIGH, ON_GOLD = '#e8c377', '#f5d898', '#221a08'
GREEN, AMBER, RED = '#7ecba9', '#e8c377', '#ee9482'
SERIF = ['Constantia', 'Georgia', 'DejaVu Serif']
SANS = ['Segoe UI Variable Text', 'Segoe UI', 'DejaVu Sans']
PORTRAITS = ['#9c5f4a', '#5f7f63', '#4f7490', '#8a6a9c', '#997739', '#4d8583', '#94596d', '#6d7a46', '#5d66a0', '#a05c86', '#3f7d6c']


def serif(size, weight=QFont.Weight.Normal):
    font = QFont()
    font.setFamilies(SERIF)
    font.setPixelSize(size)
    font.setWeight(weight)
    return font


# Drawn for this project on a 24 unit grid.
ICONS = {
    'play': '<path d="M8 5.2v13.6L19 12z" fill="C"/>',
    'pause': '<rect x="6.5" y="5" width="4" height="14" rx="1" fill="C"/><rect x="13.5" y="5" width="4" height="14" rx="1" fill="C"/>',
    'stop': '<rect x="6" y="6" width="12" height="12" rx="2" fill="C"/>',
    'replay': '<path d="M5 12a7 7 0 1 0 2.3-5.2" S/><path d="M7.6 2.9v4.3h4.3" S/>',
    'volume': '<path d="M4 9.5v5h3.5L12 18.5v-13L7.5 9.5z" fill="C"/><path d="M15 9a4 4 0 0 1 0 6M17.6 6.4a8 8 0 0 1 0 11.2" S/>',
    'now': '<path d="M4 10v4M8 6.5v11M12 9v6M16 4.5v15M20 10v4" S/>',
    'cast': '<circle cx="9" cy="8.5" r="3.5" S/><path d="M2.8 19.5c.6-3.6 3-5.5 6.200-5.5s5.600 1.900 6.200 5.500M15.500 5.400a3.400 3.400 0 0 1 0 6.200M17.800 14.600c1.900.800 3.100 2.500 3.500 4.900" S/>',
    'settings': '<path d="M4 7h9M19 7h1M4 17h2M12 17h8" S/><circle cx="16" cy="7" r="2.500" S/><circle cx="9" cy="17" r="2.500" S/>',
    'check': '<path d="M5 12.500l4.500 4.500L19 7.500" S/>',
    'close': '<path d="M6.500 6.500l11 11M17.500 6.500l-11 11" S/>',
    'search': '<circle cx="10.500" cy="10.500" r="5.500" S/><path d="M15 15l4.500 4.500" S/>',
    'down': '<path d="M7 10l5 5 5-5" S/>',
}
MARK = ('<path d="M12 2.500c4.800 0 8.500 3.400 8.500 7.700 0 4.300-3.700 7.700-8.500 7.700-.8 0-1.600-.1-2.300-.3L5.200 21l.8-4.700'
        'C4.400 14.800 3.500 12.600 3.500 10.200c0-4.300 3.700-7.700 8.500-7.700z" fill="#e8c377"/>'
        '<path d="M8 8.800v2.800M10.700 7v6.400M13.400 8.200v4M16.100 6.600v7.200" stroke="#17282b" stroke-width="1.500" stroke-linecap="round"/>')


@functools.lru_cache(maxsize=256)
def draw(body, size, colour=TEXT):
    stroke = f'fill="none" stroke="{colour}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"'
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">{body.replace(" S/>", " "+stroke+"/>").replace(chr(34)+"C"+chr(34), chr(34)+colour+chr(34))}</svg>'
    scale = 3
    pixmap = QPixmap(size*scale, size*scale)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    QSvgRenderer(QByteArray(svg.encode())).render(painter, QRectF(0, 0, size*scale, size*scale))
    painter.end()
    pixmap.setDevicePixelRatio(scale)
    return pixmap


@functools.lru_cache(maxsize=128)
def icon(name, colour=TEXT, size=20):
    result = QIcon(draw(ICONS[name], size, colour))
    result.addPixmap(draw(ICONS[name], size, '#51686a'), QIcon.Mode.Disabled)
    return result


def app_icon():
    result = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        pixmap = QPixmap(draw(MARK, size))
        pixmap.setDevicePixelRatio(1)
        result.addPixmap(pixmap.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio,
                                       Qt.TransformationMode.SmoothTransformation))
    return result


def mix(a, b, amount):
    a, b = QColor(a), QColor(b)
    return QColor(*(round(x+(y-x)*amount) for x, y in zip(a.getRgb()[:3], b.getRgb()[:3])))


SHEET = f'''
* {{ color:{TEXT}; font-size:14px; outline:none; }}
QWidget#root, QDialog {{ background:{BACK}; }}
QWidget#side {{ background:{PANEL}; border-right:1px solid {LINE}; }}
QWidget#bar {{ background:{PANEL}; border-top:1px solid {LINE}; }}
QFrame#card {{ background:{PANEL}; border:1px solid {LINE}; border-radius:14px; }}
QFrame#rule {{ background:{LINE}; max-height:1px; min-height:1px; border:none; }}
QLabel#title {{ font-size:23px; font-weight:600; }}
QLabel#head {{ font-size:16px; font-weight:600; }}
QLabel#muted {{ color:{MUTED}; }}
QLabel#small {{ color:{FAINT}; font-size:12px; }}
QLabel#brand {{ font-size:15px; font-weight:600; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ background:transparent; border:none; }}
QPushButton {{ background:{RAISED}; border:1px solid {LINE}; border-radius:9px; padding:8px 15px; }}
QPushButton:hover {{ background:#29464a; }}
QPushButton:pressed {{ background:#1b2f31; }}
QPushButton:focus, QComboBox:focus, QLineEdit:focus {{ border:1px solid {GOLD}; }}
QPushButton:disabled {{ color:#5d7476; background:{PANEL}; }}
QPushButton#primary {{ background:{GOLD}; color:{ON_GOLD}; border:1px solid {GOLD}; font-weight:600; }}
QPushButton#primary:hover {{ background:{GOLD_HIGH}; }}
QPushButton#primary:focus {{ border:2px solid {TEXT}; padding:7px 14px; }}
QPushButton#primary:disabled {{ background:{RAISED}; color:#6c8486; border:1px solid {LINE}; }}
QPushButton#plain {{ background:transparent; border:1px solid transparent; color:{MUTED}; padding:8px 10px; }}
QPushButton#plain:hover {{ color:{TEXT}; background:{RAISED}; }}
QPushButton#plain:focus {{ border:1px solid {GOLD}; }}
QPushButton#nav {{ text-align:left; background:transparent; border:1px solid transparent; color:{MUTED}; padding:10px 12px; border-radius:10px; }}
QPushButton#nav:hover {{ background:{RAISED}; color:{TEXT}; }}
QPushButton#nav:checked {{ background:{RAISED}; color:{TEXT}; font-weight:600; }}
QPushButton#nav:focus {{ border:1px solid {GOLD}; }}
QToolButton {{ background:transparent; border:1px solid transparent; border-radius:17px; min-width:34px; min-height:34px; }}
QToolButton:hover {{ background:{RAISED}; }}
QToolButton:focus {{ border:1px solid {GOLD}; }}
QToolButton#play {{ background:{GOLD}; border-radius:24px; min-width:44px; min-height:44px; }}
QToolButton#play:hover {{ background:{GOLD_HIGH}; }}
QToolButton#play:disabled {{ background:{RAISED}; }}
QToolButton#play:focus {{ border:2px solid {TEXT}; }}
QLineEdit, QComboBox {{ background:{BACK}; border:1px solid {LINE}; border-radius:9px; padding:8px 11px; selection-background-color:{GOLD}; selection-color:{ON_GOLD}; }}
QComboBox::drop-down {{ border:none; width:26px; }}
QComboBox QAbstractItemView {{ background:{RAISED}; border:1px solid {LINE}; selection-background-color:#33565a; padding:4px; }}
QSlider {{ min-height:24px; }}
QSlider#centred::sub-page:horizontal {{ background:{LINE}; }}
QSlider::groove:horizontal {{ height:4px; background:{LINE}; border-radius:2px; }}
QSlider::sub-page:horizontal {{ background:{GOLD}; border-radius:2px; }}
QSlider::handle:horizontal {{ background:{TEXT}; width:16px; height:16px; margin:-6px 0; border-radius:8px; }}
QSlider::handle:horizontal:focus {{ background:{GOLD_HIGH}; }}
QProgressBar {{ background:{LINE}; border:none; border-radius:3px; max-height:6px; min-height:6px; }}
QProgressBar::chunk {{ background:{GOLD}; border-radius:3px; }}
QListWidget {{ background:transparent; border:none; }}
QListWidget::item {{ border-radius:10px; }}
QListWidget::item:hover {{ background:#1c3033; }}
QListWidget::item:selected {{ background:{RAISED}; }}
QTextEdit {{ background:transparent; border:none; }}
QScrollBar:vertical {{ background:transparent; width:10px; margin:2px; }}
QScrollBar::handle:vertical {{ background:{LINE}; border-radius:3px; min-height:32px; }}
QScrollBar::handle:vertical:hover {{ background:#3e6165; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ height:0; background:none; }}
QScrollBar:horizontal {{ height:0; }}
QToolTip {{ background:{RAISED}; border:1px solid {LINE}; padding:5px; }}
QMenu {{ background:{RAISED}; border:1px solid {LINE}; padding:5px; }}
QMenu::item {{ padding:7px 20px; border-radius:6px; }}
QMenu::item:selected {{ background:#33565a; }}
'''
