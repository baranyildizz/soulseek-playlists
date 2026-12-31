"""The "?" window: short how-to guides with headings and a search over all of them."""
from __future__ import annotations

import html
import re
import unicodedata

from PySide6.QtCore import QEvent, QPoint, QRect, QRectF, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QTextBrowser, QTreeWidget, QTreeWidgetItem, QVBoxLayout,
                               QWidget)

import guide_text
from i18n import EN, language, tr


def load(code=None) -> list[dict]:
    """Guides in reading order: id, title, section, extra search words and text."""
    english = (code or language()) == 'en'
    source = guide_text.EN if english else guide_text.TR
    if english:
        # Button names are written as in the source and shown as the interface translates them.
        source = re.sub(r'\*\*([^*:]+)(:?)\*\*', lambda m: f'**{EN.get(m[1], m[1])}{m[2]}**', source)
    guides, section = [], ''
    for line in source.strip().split('\n'):
        if line.startswith('# '):
            section = line[2:].strip()
        elif line.startswith('## '):
            ident, title, words = (part.strip() for part in line[3:].split('|'))
            guides.append({'id': ident, 'title': title, 'section': section, 'words': words, 'text': ''})
        else:
            guides[-1]['text'] += line + '\n'
    return guides


def plain(text) -> str:
    text = unicodedata.normalize('NFD', text.casefold().replace('ı', 'i'))
    return ''.join(c for c in text if not unicodedata.combining(c))


def search(guides, query) -> list[dict]:
    """Guides holding every word, title matches first; all of them for an empty query."""
    words = plain(query).split()
    if not words:
        return guides
    ranked = []
    for guide in guides:
        fields = [(plain(guide['title']), 9), (plain(guide['words']), 4), (plain(guide['text']), 1)]
        points = [max((worth for text, worth in fields if word in text), default=0) for word in words]
        if all(points):
            ranked.append((-sum(points), len(ranked), guide))
    return [guide for *_, guide in sorted(ranked, key=lambda r: r[:2])]


def to_html(guide, guides, accent) -> str:
    titles = {g['id']: g['title'] for g in guides}

    def inline(text):
        text = re.sub(r'\*\*([^*]+)\*\*', r'<b>\1</b>', html.escape(text))
        return re.sub(r'\[\[(\w+)\]\]', lambda m: f'<a style="color:{accent}" href="guide:{m[1]}">{html.escape(titles[m[1]])}</a>', text)
    out, kind = [f'<h2>{html.escape(guide["title"])}</h2>'], ''
    for line in guide['text'].split('\n') + ['']:
        item = re.match(r'(\d+\.|-) (.*)', line)
        wanted = ('ul' if item[1] == '-' else 'ol') if item else ''
        if wanted != kind:
            out.append((f'</{kind}>' if kind else '') + (f'<{wanted}>' if wanted else ''))
            kind = wanted
        if item:
            out.append(f'<li style="margin-bottom:7px">{inline(item[2])}</li>')
        elif line.strip():
            out.append(f'<p style="line-height:140%">{inline(line)}</p>')
    return ''.join(out)


class GuideDialog(QDialog):
    tour_requested = Signal()

    def __init__(self, parent=None, dark=False):
        super().__init__(parent)
        self.setWindowTitle(tr('Rehber'))
        self.resize(900, 600)
        self.guides = load()
        self.accent = '#5cc4b4' if dark else '#126b64'
        row = QHBoxLayout(self)
        row.setContentsMargins(14, 14, 14, 14)
        row.setSpacing(12)
        side = QWidget()
        side.setFixedWidth(300)
        column = QVBoxLayout(side)
        column.setContentsMargins(0, 0, 0, 0)
        self.query = QLineEdit()
        self.query.setPlaceholderText(tr('Ne yapmak istiyorsun?'))
        self.query.setClearButtonEnabled(True)
        self.query.textChanged.connect(self.fill)
        column.addWidget(self.query)
        self.list = QTreeWidget()
        self.list.setHeaderHidden(True)
        self.list.setRootIsDecorated(False)
        self.list.setIndentation(14)
        self.list.currentItemChanged.connect(self.show_current)
        self.list.itemClicked.connect(lambda item: item.setExpanded(not item.isExpanded()) if item.childCount() else None)
        column.addWidget(self.list, 1)
        tour = QPushButton(tr('▶ Kısa tanıtımı başlat'))
        tour.setToolTip(tr('Uygulamanın bölümlerini ekranda sırayla gösterir'))
        tour.setAutoDefault(False)
        tour.clicked.connect(self.tour_requested)
        column.addWidget(tour)
        row.addWidget(side)
        self.text = QTextBrowser()
        self.text.setObjectName('guideText')
        self.text.setOpenLinks(False)
        self.text.document().setDocumentMargin(18)
        self.text.anchorClicked.connect(self.follow)
        row.addWidget(self.text, 1)
        self.fill()

    def fill(self, *_):
        query = self.query.text().strip()
        found = search(self.guides, query)
        self.list.blockSignals(True)
        self.list.clear()
        sections = {}
        for guide in found:
            item = QTreeWidgetItem([guide['title']])
            item.setData(0, Qt.ItemDataRole.UserRole, guide['id'])
            if query:
                self.list.addTopLevelItem(item)     # best match first, without headings
                continue
            if guide['section'] not in sections:
                head = sections[guide['section']] = QTreeWidgetItem([guide['section']])
                font = head.font(0)
                font.setBold(True)
                head.setFont(0, font)
                head.setFlags(Qt.ItemFlag.ItemIsEnabled)
                self.list.addTopLevelItem(head)
            sections[guide['section']].addChild(item)
        self.list.expandAll()
        self.list.blockSignals(False)
        if found:
            self.open_guide(found[0]['id'])
        else:
            self.text.setHtml('<p>' + html.escape(tr('Bununla ilgili bir rehber yok. Başka bir sözcük dene.')) + '</p>')

    def open_guide(self, ident):
        for item in self.list.findItems('', Qt.MatchFlag.MatchContains | Qt.MatchFlag.MatchRecursive):
            if item.data(0, Qt.ItemDataRole.UserRole) == ident:
                self.list.setCurrentItem(item)
                self.show_current(item)
                return

    def show_current(self, item, *_):
        ident = item.data(0, Qt.ItemDataRole.UserRole) if item else None
        guide = next((g for g in self.guides if g['id'] == ident), None)
        if guide:
            self.text.setHtml(to_html(guide, self.guides, self.accent))

    def follow(self, url: QUrl):
        if url.scheme() == 'guide':
            if self.query.text():
                self.query.clear()
            self.open_guide(url.path())


class Tour(QWidget):
    """Introduces the window: dims it, lights up one part at a time and explains it."""
    finished = Signal()

    def __init__(self, window, steps):
        super().__init__(window)
        # A part that is hidden right now is explained without a light instead of pointing nowhere.
        self.steps, self.index = steps, 0
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.card = QFrame(self)
        self.card.setObjectName('tourCard')
        self.card.setFixedWidth(360)
        box = QVBoxLayout(self.card)
        box.setContentsMargins(18, 16, 18, 14)
        box.setSpacing(10)
        self.title, self.text, self.count = QLabel(), QLabel(), QLabel()
        self.title.setObjectName('detailTitle')
        self.count.setObjectName('muted')
        self.text.setWordWrap(True)
        self.title.setWordWrap(True)
        box.addWidget(self.title)
        box.addWidget(self.text)
        row = QHBoxLayout()
        self.skip = QPushButton(tr('Tanıtımı geç'))
        self.back = QPushButton(tr('Geri'))
        self.next = QPushButton()
        self.next.setObjectName('primary')
        self.skip.clicked.connect(self.end)
        self.back.clicked.connect(lambda: self.go(self.index - 1))
        self.next.clicked.connect(lambda: self.go(self.index + 1))
        row.addWidget(self.count)
        row.addStretch()
        for button in (self.skip, self.back, self.next):
            row.addWidget(button)
        box.addLayout(row)
        window.installEventFilter(self)
        self.setGeometry(window.rect())
        self.show()
        self.raise_()
        self.setFocus()
        self.go(0)

    def go(self, index):
        if index >= len(self.steps):
            return self.end()
        self.index = max(0, index)
        _widget, title, text = self.steps[self.index]
        self.title.setText(title)
        self.text.setText(text)
        self.count.setText(f'{self.index + 1} / {len(self.steps)}')
        self.back.setVisible(self.index > 0)
        last = self.index == len(self.steps) - 1
        self.skip.setVisible(not last)
        self.next.setText(tr('Başlayalım') if last else tr('İleri'))
        self.place()

    def light(self) -> QRect:
        widget = self.steps[self.index][0]
        if widget is None or not widget.isVisible():
            return QRect()
        return QRect(widget.mapTo(self.parentWidget(), QPoint(0, 0)), widget.size()).adjusted(-5, -5, 5, 5).intersected(
            self.rect().adjusted(3, 3, -3, -3))

    def place(self):
        """Card beside the lit part where there is room, otherwise in the middle of it."""
        # Wrapped labels need the real width to report their height.
        inner = self.card.width() - 36
        self.title.setFixedHeight(self.title.heightForWidth(inner))
        self.text.setFixedHeight(self.text.heightForWidth(inner))
        self.card.adjustSize()
        size, light, gap = self.card.size(), self.light(), 14
        spot = QRect(QPoint(0, 0), size)
        spot.moveCenter(light.center() if light.isValid() else self.rect().center())
        if light.isValid():
            if light.right() + gap + size.width() < self.width():
                spot.moveLeft(light.right() + gap)
            elif light.left() - gap - size.width() > 0:
                spot.moveRight(light.left() - gap)
            elif light.bottom() + gap + size.height() < self.height():
                spot.moveTop(light.bottom() + gap)
            elif light.top() - gap - size.height() > 0:
                spot.moveBottom(light.top() - gap)
        x = max(10, min(spot.x(), self.width() - size.width() - 10))
        y = max(10, min(spot.y(), self.height() - size.height() - 10))
        self.card.move(x, y)
        self.update()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        shade, light = QPainterPath(), self.light()
        shade.addRect(QRectF(self.rect()))
        if light.isValid():
            hole = QPainterPath()
            hole.addRoundedRect(QRectF(light), 8, 8)
            shade = shade.subtracted(hole)
        painter.fillPath(shade, QColor(0, 0, 0, 150))
        if light.isValid():
            painter.setPen(QPen(QColor('#3fb8a6'), 2))
            painter.drawRoundedRect(QRectF(light), 8, 8)

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.Resize:
            self.setGeometry(self.parentWidget().rect())
            self.place()
        return super().eventFilter(watched, event)

    def mousePressEvent(self, event):
        event.accept()          # the window below is only shown, not used

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.end()
        elif event.key() in (Qt.Key.Key_Right, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.go(self.index + 1)
        elif event.key() == Qt.Key.Key_Left:
            self.go(self.index - 1)

    def end(self):
        self.parentWidget().removeEventFilter(self)
        self.hide()
        self.finished.emit()
        self.deleteLater()
