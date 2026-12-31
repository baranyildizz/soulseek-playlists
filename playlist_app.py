"""Soulseek Playlists — native Windows UI, no browser/server required."""
from __future__ import annotations

from i18n import note_text, set_language, tr
import ctypes
import html
import json
import queue
import re
import sqlite3
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path

from PySide6.QtCore import Qt, QObject, QThread, Signal, QTimer, QLockFile, QUrl, QSettings, QSize, QRectF
from PySide6.QtGui import (QAction, QColor, QDesktopServices, QIcon, QPainter, QPixmap, QPalette, QPen, QPainterPath,
                           QKeySequence, QShortcut, QTextDocument, QAbstractTextDocumentLayout, QImage,
                           QTextCursor, QTextFormat)
from PySide6.QtWidgets import (
    QProgressDialog, QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QListWidget,
    QListWidgetItem, QTableWidget, QTableWidgetItem, QHeaderView, QSplitter, QFileDialog, QDialog, QComboBox,
    QDialogButtonBox, QPlainTextEdit, QMessageBox, QProgressBar, QSystemTrayIcon, QMenu, QAbstractItemView,
    QFrame, QLineEdit, QSizePolicy, QSizeGrip, QToolButton, QButtonGroup, QCheckBox, QInputDialog,
    QStyledItemDelegate, QStyle, QFormLayout, QScrollArea, QTextEdit,
)
from audio import audio_metadata, find_ffmpeg
from engine import Engine
from matching import (Candidate, Track, clock, detect_layout, mismatch_html, normalize_tracklist, parse_tracks,
                      quality_allowed, quality_label, queries, read_list_text, swap_line)
from ocr import OcrError, recognize_image
from guide import GuideDialog, Tour
from updater import VERSION, UpdateCheck, UpdateInstall, kind as install_kind
from store import Store
from app_setup import data_root, load_settings, SetupDialog

ROOT = data_root()
IMAGE_SUFFIXES = ('.png', '.jpg', '.jpeg', '.bmp', '.webp')
ACTIVE_ATTEMPTS = ('queued', 'downloading', 'finishing', 'submitting')
# Filter chips: key -> (label, track statuses)
FILTERS = [
    ('all', 'Tümü', None),
    ('done', 'Tamamlandı', {'done'}),
    ('active', 'İniyor', {'ready', 'waiting', 'downloading'}),
    ('searching', 'Aranıyor', {'pending', 'not_found', 'retry_wait'}),
    ('attention', 'Seçim bekliyor', {'review', 'deferred'}),
    ('suspicious', 'Şüpheli kalite', None),
    ('skipped', 'Atlandı', {'skipped'}),
]


def suspicious(t):
    return t['status'] == 'done' and 'şüpheli' in (t.get('quality_note') or '')


def matches_filter(key, statuses, t):
    if key == 'suspicious':
        return suspicious(t)
    return statuses is None or t['status'] in statuses
# status -> (light background, light text, dark background, dark text)
COLORS = {
    'done': ('#dff3e8', '#176442', '#26342c', '#91dfb3'),
    'downloading': ('#dceef8', '#185d7a', '#24313a', '#a8d8ee'),
    'waiting': ('#fff1cf', '#725500', '#37301e', '#e9cf87'),
    'ready': ('#e1f2ee', '#17665c', '#243331', '#9edfcf'),
    'searching': ('#e8eef9', '#34527a', '#283040', '#c4d4ee'),
    'review': ('#eee8f7', '#5f477b', '#302a3a', '#d8c0eb'),
    'deferred': ('#eee8f7', '#5f477b', '#302a3a', '#d8c0eb'),
    'other': ('#edf0f3', '#4f5f70', '#2e2e2e', '#cfcfcf'),
}
STYLE = '''
QWidget { background:#f4f6f9; color:#1c2938; font-family:"Segoe UI"; font-size:13px; }
QMainWindow { background:#f4f6f9; }
QLabel#title { font-size:20px; font-weight:700; }
QLabel#brand { font-size:17px; font-weight:700; }
QLabel#section { font-size:11px; font-weight:700; color:#627286; padding-top:6px; }
QLabel#detailTitle { font-size:16px; font-weight:700; }
QFrame#titleBar { background:transparent; }
QLabel#muted { color:#627286; }
QFrame#listPanel, QFrame#detailPanel { background:white; border:1px solid #dfe5ec; border-radius:6px; }
QFrame#listPanel QListWidget { border:0; border-radius:5px; }
QFrame#listPanel QLabel { background:transparent; padding:8px; border-top:1px solid #dfe5ec; }
QFrame#detailPanel QLabel, QFrame#detailPanel QCheckBox { background:transparent; }
QFrame#banner { background:#fff4d6; border:1px solid #e5c66f; border-radius:6px; }
QFrame#banner QLabel { background:transparent; color:#684d00; }
QPushButton { background:white; border:1px solid #ccd6e2; padding:6px 10px; border-radius:6px; }
QPushButton:hover { background:#e6eef4; }
QPushButton:pressed, QToolButton:pressed { background:#ccd6e2; }
QToolButton:hover { background:#e6eef4; }
QPushButton:disabled { color:#a1abba; }
QPushButton#primary { background:#126b64; color:white; border:0; font-weight:600; }
QPushButton#primary:hover { background:#0d5751; }
QPushButton#primary:pressed { background:#0a4540; }
QPushButton#primary:disabled { background:#9fb8b5; color:white; }
QPushButton#chip { border:1px solid #dfe5ec; border-radius:13px; padding:4px 11px; background:white; }
QPushButton#chip:checked { background:#126b64; color:white; border-color:#126b64; font-weight:600; }
QPushButton#chipAttention { border:1px solid #e5c66f; border-radius:13px; padding:4px 11px; background:#fff4d6; color:#684d00; font-weight:600; }
QPushButton#chipAttention:checked { background:#d98d00; color:white; border-color:#d98d00; }
QToolButton { background:white; border:1px solid #ccd6e2; padding:5px 10px; border-radius:6px; }
QToolButton::menu-indicator { image:none; width:0; }
QPushButton#themeToggle { padding:0; min-width:30px; max-width:30px; min-height:30px; max-height:30px; border-radius:15px; }
QPushButton#windowControl { padding:0; min-width:34px; max-width:34px; min-height:30px; max-height:30px; border:0; border-radius:5px; background:transparent; }
QPushButton#windowControl:hover { background:#e6eef4; }
QPushButton#closeControl { padding:0; min-width:34px; max-width:34px; min-height:30px; max-height:30px; border:0; border-radius:5px; background:transparent; }
QPushButton#closeControl:hover { background:#c74343; }
QTreeWidget, QTextBrowser { background:white; border:1px solid #dfe5ec; border-radius:6px; outline:0; }
QTreeWidget { selection-background-color:transparent; show-decoration-selected:0; padding:4px; }
QTreeWidget::item { padding:7px 4px; border-radius:5px; }
QTreeWidget::item:hover { background:#edf1f6; }
QTreeWidget::item:selected { background:#e0f0ec; color:#134a45; }
QTreeWidget::branch, QTreeWidget::branch:selected, QTreeWidget::branch:hover { background:transparent; border-image:none; image:none; }
QFrame#tourCard { background:white; border:1px solid #dfe5ec; border-radius:10px; }
QFrame#tourCard QLabel { background:transparent; }
QTextBrowser#guideText { font-size:14px; }
QListWidget, QTableWidget, QPlainTextEdit { background:white; border:1px solid #dfe5ec; border-radius:6px; }
QListWidget::item { padding:10px 8px; margin:3px; border-radius:5px; }
QListWidget::item:hover { background:#edf1f6; }
QListWidget::item:selected { background:#e0f0ec; color:#134a45; }
QTableWidget { alternate-background-color:#f5f6f8; gridline-color:#edf0f3; selection-background-color:#e5e9ed; selection-color:#1c2938; }
QTableWidget::item { padding:5px; }
QTableWidget::item:selected { background:#e5e9ed; color:#1c2938; }
QHeaderView::section { background:#edf1f6; padding:7px; border:0; border-bottom:1px solid #dfe5ec; font-weight:600; }
QProgressBar { border:0; background:#e1e7ee; border-radius:2px; }
QProgressBar::chunk { background:#27998a; border-radius:2px; }
QLineEdit, QComboBox { background:white; padding:6px; border:1px solid #ccd6e2; border-radius:5px; }
QToolTip { background:#edf1f6; color:#1c2938; border:1px solid #ccd6e2; }
QAbstractScrollArea::corner { background:transparent; }
QScrollBar:vertical { background:transparent; width:10px; margin:2px; }
QScrollBar::handle:vertical { background:#bcc7d3; min-height:30px; border-radius:4px; }
QScrollBar::handle:vertical:hover { background:#91a2b5; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height:0; border:0; background:transparent; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background:transparent; }
QScrollBar:horizontal { background:transparent; height:10px; margin:2px; }
QScrollBar::handle:horizontal { background:#bcc7d3; min-width:30px; border-radius:4px; }
QScrollBar::handle:horizontal:hover { background:#91a2b5; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width:0; border:0; background:transparent; }
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background:transparent; }
'''


def theme_style(dark):
    if not dark:
        return STYLE
    colors = {'#f4f6f9': '#141414', '#1c2938': '#e6e6e6', 'white': '#202020', '#627286': '#ababab',
              '#dfe5ec': '#383838', '#ccd6e2': '#484848', '#e6eef4': '#2d2d2d', '#a1abba': '#777777',
              '#e0f0ec': '#333333', '#134a45': '#f0f0f0', '#f5f6f8': '#252525', '#edf0f3': '#303030',
              '#e5e9ed': '#3a3a3a', '#edf1f6': '#292929', '#e1e7ee': '#333333', '#fff4d6': '#29261e',
              '#e5c66f': '#5a5034', '#684d00': '#ead18b', '#d98d00': '#b97900', '#bcc7d3': '#515151',
              '#91a2b5': '#707070', '#9fb8b5': '#355550'}
    return re.sub('|'.join(re.escape(k) for k in colors), lambda m: colors[m.group()], STYLE)


SILENT_AFTER = 180      # seconds without news from the worker; one slow request takes under a minute


def human_wait(seconds):
    seconds = max(0, int(seconds))
    if seconds >= 3600:
        return tr('{h} sa {m} dk').format(h=seconds // 3600, m=seconds % 3600 // 60)
    if seconds >= 60:
        return tr('{m} dk').format(m=seconds // 60)
    return tr('{s} sn').format(s=seconds)


def status_view(t, attempts, now):
    """(color key, human text) for a track row."""
    s = t['status']
    if t.get('search_id'):
        return 'searching', tr('Aranıyor…')
    if t.get('upgrade') and s in ('pending', 'not_found', 'retry_wait', 'review', 'ready'):
        return 'searching', tr('Daha iyisi aranıyor')
    if s == 'done':
        return 'done', tr('Tamamlandı')
    if s == 'downloading':
        percent = max((a['bytes'] * 100 / max(1, a['size']) for a in attempts), default=0)
        return 'downloading', tr('İniyor · %{percent}').format(percent=f'{percent:.0f}')
    if s == 'waiting':
        return 'waiting', tr('Peer kuyruğunda')
    if s == 'ready':
        return 'ready', tr('Kaynak bulundu')
    if s == 'review':
        return 'review', tr('Seçim bekliyor')
    if s == 'deferred':
        return 'deferred', tr('Sonraya bırakıldı')
    if s == 'skipped':
        return 'other', tr('Atlandı')
    wait = (t.get('next_search') or 0) - now
    if s == 'pending':
        return 'other', tr('Sırada') if wait <= 0 else tr('Sırada · {wait}').format(wait=human_wait(wait))
    label = tr('Bulunamadı') if s == 'not_found' else tr('Yeni kaynak aranacak')
    return 'other', label + (tr(' · {wait} sonra').format(wait=human_wait(wait)) if wait > 0 else '')


_DOTS = {}


def dot_icon(color):
    """Painted status dot; never depends on a font having a symbol glyph."""
    if color not in _DOTS:
        pix = QPixmap(12, 12)
        pix.fill(Qt.GlobalColor.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setBrush(QColor(color))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(2, 2, 8, 8)
        p.end()
        _DOTS[color] = QIcon(pix)
    return _DOTS[color]


def app_icon():
    pix = QPixmap(64, 64)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setBrush(QColor('#126b64'))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawRoundedRect(2, 2, 60, 60, 15, 15)
    p.setBrush(QColor('white'))
    for x, h in [(16, 16), (26, 34), (36, 24), (46, 42)]:
        p.drawRoundedRect(x, 32 - h // 2, 5, h, 2, 2)
    p.end()
    return QIcon(pix)


def ui_icon(kind, color):
    """Small vector icons remain centered and sharp at every Windows scale."""
    pix = QPixmap(24, 24)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor(color), 1.7)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    if kind == 'minimize':
        p.drawLine(6, 13, 18, 13)
    elif kind == 'maximize':
        p.drawRoundedRect(6, 6, 12, 12, 1, 1)
    elif kind == 'restore':
        p.drawRoundedRect(8, 5, 11, 11, 1, 1)
        p.drawRoundedRect(5, 8, 11, 11, 1, 1)
    elif kind == 'close':
        p.drawLine(7, 7, 17, 17)
        p.drawLine(17, 7, 7, 17)
    elif kind == 'sun':
        p.drawEllipse(8, 8, 8, 8)
        for a, b, c, d in [(12, 4, 12, 6), (12, 18, 12, 20), (4, 12, 6, 12), (18, 12, 20, 12),
                           (6, 6, 8, 8), (16, 16, 18, 18), (18, 6, 16, 8), (8, 16, 6, 18)]:
            p.drawLine(a, b, c, d)
    elif kind == 'moon':
        path = QPainterPath()
        path.addEllipse(5, 4, 14, 16)
        cut = QPainterPath()
        cut.addEllipse(10, 2, 12, 14)
        p.fillPath(path.subtracted(cut), QColor(color))
    elif kind == 'more':
        p.setBrush(QColor(color))
        for x in (6, 12, 18):
            p.drawEllipse(x - 1, 11, 2, 2)
    p.end()
    return QIcon(pix)


class ElidedLabel(QLabel):
    """Single-line labels never force the layout off-screen."""
    def __init__(self, text=''):
        super().__init__(text)
        self.setMinimumWidth(40)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

    def setText(self, text):
        super().setText(text)
        self.setToolTip(text)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setPen(self.palette().color(QPalette.ColorRole.WindowText))
        painter.drawText(self.contentsRect(), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                         self.fontMetrics().elidedText(self.text(), Qt.TextElideMode.ElideRight,
                                                       self.contentsRect().width()))


class HtmlDelegate(QStyledItemDelegate):
    """Renders Qt.UserRole HTML (highlighted file names) inside table cells."""
    def paint(self, painter, option, index):
        html = index.data(Qt.ItemDataRole.UserRole)
        if not html:
            return super().paint(painter, option, index)
        self.initStyleOption(option, index)
        option.text = ''
        option.widget.style().drawControl(QStyle.ControlElement.CE_ItemViewItem, option, painter, option.widget)
        doc = QTextDocument()
        doc.setDefaultFont(option.font)
        doc.setDocumentMargin(2)
        doc.setTextWidth(option.rect.width() - 6)
        color = option.palette.color(QPalette.ColorRole.Text).name()
        doc.setHtml(f'<span style="color:{color}">{html}</span>')
        painter.save()
        painter.translate(option.rect.left() + 3, option.rect.top() + max(0, (option.rect.height() - doc.size().height()) / 2))
        painter.setClipRect(QRectF(0, 0, option.rect.width() - 6, option.rect.height()))
        doc.documentLayout().draw(painter, QAbstractTextDocumentLayout.PaintContext())
        painter.restore()


class TitleBar(QFrame):
    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName('titleBar')

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.window().windowHandle():
            self.window().windowHandle().startSystemMove()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.window().toggle_maximize()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)


_LOGGED = {}


def log_error(root, error):
    """Append an unexpected error to logs/app-error.log; must never raise itself.

    Only database and file errors keep their message: other texts could hold server
    replies or credentials. The same error is written at most once in ten minutes.
    """
    try:
        frames = traceback.extract_tb(error.__traceback__)
        place = ' < '.join(f'{Path(f.filename).name}:{f.lineno} {f.name}' for f in reversed(frames))
        key = (type(error).__name__, place)
        if time.time() - _LOGGED.get(key, 0) < 600:
            return
        _LOGGED[key] = time.time()
        message = f' · {error}' if isinstance(error, (sqlite3.Error, OSError)) else ''
        path = Path(root) / 'logs' / 'app-error.log'
        path.parent.mkdir(exist_ok=True)
        if path.is_file() and path.stat().st_size > 1_000_000:
            path.replace(path.with_suffix('.old.log'))
        with path.open('a', encoding='utf-8') as stream:
            stream.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {key[0]}{message} · {place}\n")
    except Exception:
        pass


class Worker(QThread):
    snapshot = Signal(dict)
    notice = Signal(str)
    handled = Signal()          # one per command, in the order they were sent

    def __init__(self, root, config):
        super().__init__()
        self.root = root
        self.config = config
        self.commands = queue.Queue()
        self.keep_awake = False

    def stay_awake(self, active):
        """Keep Windows from sleeping while transfers are running."""
        if sys.platform != 'win32' or active == self.keep_awake:
            return
        ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
        ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | (ES_SYSTEM_REQUIRED if active else 0))
        self.keep_awake = active

    def run(self):
        """Keep the engine working; an unexpected error restarts it instead of ending the thread."""
        try:
            while not self.isInterruptionRequested():
                try:
                    self.work()
                except Exception as error:
                    log_error(self.root, error)
                    for _ in range(20):
                        if self.isInterruptionRequested():
                            break
                        self.msleep(250)
        finally:
            self.stay_awake(False)

    def work(self):
        store = Store(self.root, self.config.get('gui_playlist_output_dir'))
        try:
            engine = Engine(store, self.config)
            engine.user_waiting = lambda: not self.commands.empty()
            last = 0
            while not self.isInterruptionRequested():
                while not self.commands.empty():
                    action, payload = self.commands.get()
                    try:
                        engine.command(action, payload)
                    except Exception as e:
                        if not isinstance(e, ValueError):
                            log_error(self.root, e)
                            store.db.rollback()
                        self.notice.emit(str(e) if isinstance(e, ValueError) else tr('İşlem yapılamadı; dosya erişimini kontrol edin.'))
                    finally:
                        self.handled.emit()
                    last = 0
                if not last:            # show the result of a click before the next network request
                    self.snapshot.emit(store.snapshot())
                    last = time.time()
                try:
                    engine.tick()
                except Exception as e:
                    # The window only names the error; the log file has the place in the code.
                    log_error(self.root, e)
                    store.db.rollback()
                    store.set_setting('connection', tr('İşlem hatası: {name} · işler korunuyor').format(name=type(e).__name__))
                    engine.connected = False            # reconnecting also replaces this message
                    self.msleep(2000)
                if time.time() - last > 1:
                    data = store.snapshot()
                    self.stay_awake(any(a['status'] in ACTIVE_ATTEMPTS for a in data['attempts']))
                    self.snapshot.emit(data)
                    last = time.time()
                self.msleep(300)
        finally:
            store.db.close()
            store.db.close()


def pending_label(action):
    """What a click shows until the worker has carried it out."""
    return {
        'approve': tr('Seçiminiz gönderiliyor…'), 'skip_track': tr('Atlanıyor…'), 'defer_track': tr('Sonraya bırakılıyor…'),
        'restore_track': tr('Geri alınıyor…'), 'manual_search': tr('Arama başlatılıyor…'), 'edit_track': tr('Ad düzeltiliyor…'),
        'upgrade_track': tr('Daha iyisi isteniyor…'), 'upgrade_suspicious': tr('Daha iyileri isteniyor…'),
        'retry': tr('Yeniden arama hazırlanıyor…'), 'cancel': tr('İptal ediliyor…'), 'rename_job': tr('Adı değiştiriliyor…'),
        'relayout': tr('Sütunlar değiştiriliyor…'), 'remove_job': tr('Kaldırılıyor…'),
    }.get(action, tr('İşleniyor…'))


JOB_ACTIONS = ('upgrade_suspicious', 'retry', 'cancel', 'rename_job', 'relayout', 'remove_job')


class MetadataLoader(QObject):
    """Reads length and bitrate of finished files outside the UI thread; newest request first."""
    loaded = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.results = {}
        self.requested = set()
        self.queue = queue.LifoQueue()
        threading.Thread(target=self.run, daemon=True).start()

    def get(self, path, version):
        key = (path, version)
        if key not in self.requested:
            self.requested.add(key)
            self.queue.put(key)
        return self.results.get(key)

    def run(self):
        shown = time.time()
        while True:
            key = self.queue.get()
            try:
                self.results[key] = audio_metadata(key[0])
            except Exception:
                self.results[key] = {'extension': Path(key[0]).suffix[1:]}
            if self.queue.empty() or time.time() - shown > 0.5:
                shown = time.time()
                try:
                    self.loaded.emit()
                except RuntimeError:        # the window is gone
                    return


class ImportDialog(QDialog):
    def __init__(self, path, parent=None, name=None):
        super().__init__(parent)
        self.path = Path(path)
        self.is_csv = self.path.suffix.lower() == '.csv'
        self.setWindowTitle(tr('Playlist ekle'))
        self.resize(720, 520)
        box = QVBoxLayout(self)
        form = QFormLayout()
        self.name = QLineEdit(name or self.path.stem)
        form.addRow(tr('Playlist adı'), self.name)
        self.layout_choice = QComboBox()
        if self.is_csv:
            self.layout_choice.addItem(tr('CSV sütunları (başlıktan okunur)'), 'csv')
        else:
            self.layout_choice.addItem(tr('Sanatçı - Şarkı'), 'artist_title')
            self.layout_choice.addItem(tr('Şarkı - Sanatçı'), 'title_artist')
            try:
                detected = detect_layout(self.path)
            except (OSError, ValueError):
                detected = 'artist_title'
            index = self.layout_choice.findData(detected)
            self.layout_choice.setItemText(index, self.layout_choice.itemText(index) + tr('  (otomatik algılandı)'))
            self.layout_choice.setCurrentIndex(index)
        form.addRow(tr('Sütun sırası'), self.layout_choice)
        box.addLayout(form)
        self.preview = QTableWidget(0, 3)
        self.preview.setHorizontalHeaderLabels([tr('Sanatçı'), tr('Şarkı'), tr('Süre')])
        self.preview.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.preview.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.preview.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.preview.verticalHeader().hide()
        box.addWidget(self.preview)
        self.search_only = QCheckBox(tr('Önce yalnızca ara — hiçbir dosya indirme (sonuçları görmek için)'))
        box.addWidget(self.search_only)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        box.addWidget(self.summary)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(tr('Playlist oluştur'))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr('Vazgeç'))
        self.ok = buttons.button(QDialogButtonBox.StandardButton.Ok)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        box.addWidget(buttons)
        self.layout_choice.currentIndexChanged.connect(self.refresh)
        self.refresh()

    def payload(self):
        return {'source': str(self.path), 'layout': self.layout_choice.currentData(),
                'mode': 'preview' if self.search_only.isChecked() else 'fast', 'name': self.name.text().strip()}

    def refresh(self):
        try:
            tracks = parse_tracks(self.path, self.layout_choice.currentData())
            self.preview.setRowCount(min(len(tracks), 60))
            for i, t in enumerate(tracks[:60]):
                for col, value in enumerate([t.artist, t.title, clock(t.duration) if t.duration else '—']):
                    self.preview.setItem(i, col, QTableWidgetItem(value))
            timed = sum(1 for t in tracks if t.duration)
            extra = tr(' · {timed} parçada süre var; kısa sürümler (radio edit, önizleme) otomatik elenir.').format(
                timed=timed) if timed else ''
            self.summary.setText(tr('{count} parça{extra}\nOluşturduktan sonra Başlat’a basın.').format(
                count=len(tracks), extra=extra))
            self.ok.setEnabled(True)
        except Exception as e:
            self.summary.setText(str(e) if isinstance(e, ValueError) else tr('Dosya UTF-8 metin olarak okunamadı.'))
            self.ok.setEnabled(False)


class OcrThread(QThread):
    done = Signal(list)
    failed = Signal(str)

    def __init__(self, image, recognize):
        super().__init__()
        self.image = image
        self.recognize = recognize

    def run(self):
        try:
            self.done.emit(list(self.recognize(self.image)))
        except OcrError as e:
            self.failed.emit(str(e))
        except Exception:
            self.failed.emit(tr('Ekran görüntüsü okunamadı.'))


class ListDialog(QDialog):
    """A pasted list or a screenshot (Windows OCR) → editable "Artist - Title" lines → new playlist.

    Timestamps, numbering and invisible characters are removed and every line is
    turned into "Artist - Title" on its own; lines whose order had to be guessed are
    highlighted so they can be flipped with one click before anything is searched.
    """
    def __init__(self, image=None, parent=None, recognize=None, text=None):
        super().__init__(parent)
        self.ocr = image is not None
        self.guessed = []
        self.setWindowTitle(tr('Ekran görüntüsünden playlist') if self.ocr else tr('Listeden playlist'))
        self.resize(1080 if self.ocr else 760, 640)
        box = QVBoxLayout(self)
        form = QFormLayout()
        self.name = QLineEdit(time.strftime(tr('Ekran görüntüsü %Y-%m-%d %H.%M') if self.ocr else tr('Liste %Y-%m-%d %H.%M')))
        form.addRow(tr('Playlist adı'), self.name)
        box.addLayout(form)
        row = QHBoxLayout()
        if self.ocr:
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            picture = QLabel()
            picture.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
            pixmap = QPixmap.fromImage(image)
            picture.setPixmap(pixmap if pixmap.width() <= 520 else pixmap.scaledToWidth(520, Qt.TransformationMode.SmoothTransformation))
            scroll.setWidget(picture)
            row.addWidget(scroll, 1)
        right = QVBoxLayout()
        hint = QLabel(tr('Her satır bir parça: <b>Sanatçı - Şarkı</b>. Metin tanıma “I/1”, “rn/m” gibi harfleri '
                         'karıştırabilir; aramadan önce adları göz ucuyla kontrol edin.') if self.ocr else
                      tr('Her satır bir parça: <b>Sanatçı - Şarkı</b>. Zaman damgaları ve “Şarkı - Sanatçı” satırları '
                         'otomatik düzeltilir; sarı satırların sırası tahmindir, kontrol edin.'))
        hint.setWordWrap(True)
        right.addWidget(hint)
        tools = QHBoxLayout()
        self.tidy_button = QPushButton(tr('Düzenle'))
        self.tidy_button.setToolTip(tr('Zaman damgalarını, numaraları ve görünmez karakterleri temizler; '
                                       'her satırın sırasını belirler'))
        self.tidy_button.clicked.connect(self.tidy)
        self.swap_button = QPushButton(tr('⇄ Sanatçı / Şarkı'))
        self.swap_button.setToolTip(tr('Seçili satırlarda sanatçı ile şarkının yerini değiştirir'))
        self.swap_button.clicked.connect(self.swap_selected)
        tools.addWidget(self.tidy_button)
        tools.addWidget(self.swap_button)
        tools.addStretch()
        right.addLayout(tools)
        self.text = QPlainTextEdit()
        self.text.setPlaceholderText(tr('Okunuyor…') if self.ocr else tr('Listeyi buraya yapıştırın veya yazın…'))
        self.text.textChanged.connect(self.validate)
        right.addWidget(self.text, 1)
        self.summary = QLabel(tr('Windows metin tanıma çalışıyor…') if self.ocr else '')
        self.summary.setWordWrap(True)
        right.addWidget(self.summary)
        row.addLayout(right, 1)
        box.addLayout(row, 1)
        self.search_only = QCheckBox(tr('Önce yalnızca ara — hiçbir dosya indirme'))
        box.addWidget(self.search_only)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(tr('Playlist oluştur'))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr('Vazgeç'))
        self.ok = buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.ok.setEnabled(False)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        box.addWidget(buttons)
        self.thread = None
        if self.ocr:
            self.text.setEnabled(False)
            if recognize is None:
                ffmpeg = find_ffmpeg(str(load_settings_safe(ROOT).get('ffmpeg_path') or ''))
                recognize = lambda img: recognize_image(img, ffmpeg)
            self.thread = OcrThread(image, recognize)
            self.thread.done.connect(self.loaded)
            self.thread.failed.connect(self.failed)
            self.thread.start()
        elif text:
            self.loaded(text.splitlines())
        else:
            self.validate()

    def loaded(self, raw_lines):
        self.text.setEnabled(True)
        lines, self.guessed = normalize_tracklist(raw_lines, ocr=self.ocr)
        self.text.setPlainText('\n'.join(lines))
        self.text.setFocus()
        self.highlight()
        self.validate()

    def failed(self, message):
        self.text.setEnabled(True)
        self.summary.setText(message + tr(' Listeyi elle yazabilir veya yapıştırabilirsiniz.'))

    def tidy(self):
        self.loaded(self.text.toPlainText().splitlines())

    def lines(self):
        return [line.strip() for line in self.text.toPlainText().splitlines() if line.strip()]

    def highlight(self):
        """Yellow background on the lines whose column order was guessed."""
        selections = []
        document = self.text.document()
        for number in self.guessed:
            block = document.findBlockByNumber(number - 1)
            if not block.isValid():
                continue
            selection = QTextEdit.ExtraSelection()
            selection.format.setBackground(QColor('#5a5034' if self.palette().color(QPalette.ColorRole.Base).lightness() < 128
                                                  else '#fff1cf'))
            selection.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
            selection.cursor = QTextCursor(block)
            selections.append(selection)
        self.text.setExtraSelections(selections)

    def swap_selected(self):
        cursor = self.text.textCursor()
        document = self.text.document()
        first = document.findBlock(cursor.selectionStart()).blockNumber()
        last = document.findBlock(cursor.selectionEnd()).blockNumber()
        rows = self.text.toPlainText().split('\n')
        for index in range(first, min(last, len(rows) - 1) + 1):
            rows[index] = swap_line(rows[index])
        self.guessed = [n for n in self.guessed if not first + 1 <= n <= last + 1]
        self.text.setPlainText('\n'.join(rows))
        self.highlight()
        block = document.findBlockByNumber(first)
        self.text.setTextCursor(QTextCursor(block))

    def validate(self):
        lines = self.lines()
        bad = [i for i, line in enumerate(lines, 1) if not re.search(r'\s[-–—]\s', line)]
        if not lines:
            self.summary.setText(tr('Parça bulunamadı.') if self.text.isEnabled() else self.summary.text())
        elif bad:
            self.summary.setText(tr('{count} satır · ayırıcısı olmayan satır: {lines}').format(
                count=len(lines), lines=', '.join(map(str, bad[:12])))
                + tr(' (“Sanatçı - Şarkı” biçiminde düzeltin veya silin)'))
        else:
            text = tr('{count} parça hazır.').format(count=len(lines))
            if self.guessed:
                text += ' ' + tr('Sırası tahmin edilen satırlar: {lines} — yanlışsa satıra tıklayıp ⇄ ile çevirin.').format(
                    lines=', '.join(map(str, self.guessed[:15])))
            self.summary.setText(text)
        self.ok.setEnabled(bool(lines) and not bad)

    def done(self, result):
        if self.thread is not None and self.thread.isRunning():
            self.thread.wait(5000)
        super().done(result)


OcrDialog = ListDialog      # screenshot entry point (kept for scripts and tests)


class DetailPanel(QFrame):
    """Everything about the selected track: why, candidates, manual search and choices."""
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.setObjectName('detailPanel')
        self.track_id = None
        self.rows = []
        self.shown_state = None
        box = QVBoxLayout(self)
        box.setContentsMargins(12, 10, 12, 10)
        box.setSpacing(6)
        self.title = QLabel(tr('Bir parça seçin'))
        self.title.setObjectName('detailTitle')
        self.title.setWordWrap(True)
        box.addWidget(self.title)
        self.status = QLabel('')
        self.status.setObjectName('muted')
        self.status.setWordWrap(True)
        self.status.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        box.addWidget(self.status)
        row = QHBoxLayout()
        self.play = QPushButton(tr('Dinle'))
        self.play.clicked.connect(self.play_file)
        self.reveal = QPushButton(tr('Klasörde göster'))
        self.reveal.clicked.connect(self.reveal_file)
        self.rename = QPushButton(tr('Adı düzelt…'))
        self.rename.clicked.connect(self.edit_track)
        self.better = QPushButton(tr('Daha iyisini bul'))
        self.better.setToolTip(tr('Daha iyi bir kaynak arar; doğrulanmış daha iyi dosya inene kadar mevcut dosya yerinde kalır'))
        self.better.clicked.connect(lambda: self.window.send('upgrade_track', self.track_id))
        for b in (self.play, self.reveal, self.better, self.rename):
            row.addWidget(b)
        row.addStretch()
        box.addLayout(row)

        box.addWidget(self.section(tr('ELLE ARA')))
        search = QHBoxLayout()
        self.query = QLineEdit()
        self.query.setPlaceholderText(tr('Soulseek’te aranacak sözcükler'))
        self.query.returnPressed.connect(self.manual_search)
        self.search_button = QPushButton(tr('Ara'))
        self.search_button.clicked.connect(self.manual_search)
        search.addWidget(self.query, 1)
        search.addWidget(self.search_button)
        box.addLayout(search)

        box.addWidget(self.section(tr('ADAYLAR')))
        # One cell per candidate: full file name (differing version in red) over a grey detail line.
        self.table = QTableWidget(0, 1)
        self.table.setItemDelegateForColumn(0, HtmlDelegate(self.table))
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setDefaultSectionSize(58)
        self.table.setShowGrid(False)
        self.table.itemSelectionChanged.connect(self.selection_changed)
        self.table.cellDoubleClicked.connect(lambda *_: self.approve())
        box.addWidget(self.table, 3)
        self.reason = QLabel('')
        self.reason.setWordWrap(True)
        self.reason.setObjectName('muted')
        box.addWidget(self.reason)
        actions = QHBoxLayout()
        self.download = QPushButton(tr('Bunu indir'))
        self.download.setObjectName('primary')
        self.download.clicked.connect(self.approve)
        self.skip = QPushButton(tr('Atla'))
        self.skip.clicked.connect(lambda: self.choice('skip_track'))
        self.later = QPushButton(tr('Sonraya bırak'))
        self.later.clicked.connect(lambda: self.choice('defer_track'))
        self.restore = QPushButton(tr('Geri al'))
        self.restore.clicked.connect(lambda: self.choice('restore_track'))
        for b in (self.download, self.skip, self.later, self.restore):
            actions.addWidget(b)
        box.addLayout(actions)

        box.addWidget(self.section(tr('DENEMELER VE GEÇMİŞ')))
        self.history = QPlainTextEdit()
        self.history.setReadOnly(True)
        box.addWidget(self.history, 2)
        self.show_track(None)

    @staticmethod
    def section(text):
        label = QLabel(text)
        label.setObjectName('section')
        return label

    def track(self):
        return next((t for t in self.window.data.get('tracks', []) if t['id'] == self.track_id), None)

    def show_track(self, track_id):
        changed = track_id != self.track_id
        self.track_id = track_id
        t = self.track()
        for widget in (self.play, self.reveal, self.better, self.rename, self.query, self.search_button, self.table,
                       self.download, self.skip, self.later, self.restore, self.history):
            widget.setVisible(t is not None)
        if t is None:
            self.title.setText(tr('Bir parça seçin'))
            self.status.setText(tr('Durumunu, adaylarını ve geçmişini burada görürsünüz. '
                                   'Bulunamayan parçayı elle arayabilir veya adını düzeltebilirsiniz.'))
            self.reason.setText('')
            return
        if changed:
            plan = queries(Track(t['artist'], t['title']))
            self.query.setText(t.get('query') or (plan[0] if plan else ''))
        self.refresh(force=changed)

    def refresh(self, force=False):
        t = self.track()
        if t is None:
            return self.show_track(None)
        job = next((j for j in self.window.data.get('jobs', []) if j['id'] == t['job']), {})
        attempts = [a for a in self.window.data.get('attempts', []) if a['track'] == t['id']]
        busy = self.window.pending_text(track=t['id'])
        _key, text = self.window.track_state(t, [a for a in attempts if a['status'] in ACTIVE_ATTEMPTS], time.time())
        self.title.setText(f"{t['artist']} — {t['title']}")
        duration = f" · {clock(t['duration'])}" if t.get('duration') else ''
        note = (tr(' · spektrum {note}').format(note=note_text(t['quality_note']))
                if t.get('quality_note') not in (None, '', '—') else '')
        self.status.setText(f"{job.get('name', '')} #{t['position']}{duration} · {text}{note}\n{t['detail']}")
        done = t['status'] == 'done'
        has_file = bool(t['path']) and (done or bool(t.get('upgrade')))
        active = any(a['status'] in ACTIVE_ATTEMPTS for a in attempts)
        self.play.setVisible(has_file)
        self.reveal.setVisible(has_file)
        self.better.setVisible(done)
        self.better.setEnabled(self.window.worker is not None and not busy)
        self.better.setObjectName('primary' if suspicious(t) else '')
        self.better.style().unpolish(self.better)
        self.better.style().polish(self.better)
        self.rename.setVisible(not done and not t.get('upgrade'))
        self.rename.setEnabled(not active and not busy)
        self.search_button.setEnabled(not done and not t.get('search_id') and not busy)
        held = t['status'] in ('skipped', 'deferred')
        self.skip.setVisible(not done and not held)
        self.later.setVisible(not done and not held)
        self.restore.setVisible(held)
        for b in (self.skip, self.later, self.restore):
            b.setEnabled(not active and self.window.worker is not None and not busy)
        # Rebuild the candidate list only when something about this track changed.
        state = (t['id'], t['status'], t['detail'], len(attempts), t.get('search_id'))
        if force or state != self.shown_state:
            self.shown_state = state
            self.load_candidates(t)
            self.load_history(t, attempts)
        self.selection_changed()

    def load_candidates(self, t):
        selected = self.rows[self.table.currentRow()]['id'] if 0 <= self.table.currentRow() < len(self.rows) else None
        self.rows = self.window.reader().rows(
            'SELECT * FROM candidates WHERE track=? ORDER BY eligible DESC, score DESC LIMIT 60', (t['id'],))
        track = Track(t['artist'], t['title'], t['position'], t.get('duration'))
        self.table.setRowCount(len(self.rows))
        for i, r in enumerate(self.rows):
            c = json.loads(r['data'])
            name = Path(c['filename'].replace('\\', '/')).name
            recommended = i == 0 and r['eligible']
            slot = tr('boş slot') if c.get('free_upload_slot') else tr('kuyruk {n}').format(n=c.get('queue_length', '?'))
            size = f" · {c['size'] / 1048576:.0f} MB" if c.get('size') else ''
            length = f" · {clock(c['length'])}" if c.get('length') else ''
            meta = (f"{quality_label(c)}{size}{length} · {c['peer']} · {slot} · "
                    + tr('puan {score}').format(score=f"{c['score']:.0f}"))
            badge = f'<b style="color:#1f8f6a">{tr("★ Önerilen")}</b> · ' if recommended else ''
            item = QTableWidgetItem(name)
            item.setToolTip(c['filename'] + '\n' + c.get('reason', ''))
            item.setData(Qt.ItemDataRole.UserRole, mismatch_html(track, c['filename'])
                         + f'<br><span style="color:#8a96a5; font-size:11px">{badge}{html.escape(meta)}</span>')
            self.table.setItem(i, 0, item)
            if r['id'] == selected:
                self.table.selectRow(i)
        if self.rows and self.table.currentRow() < 0:
            self.table.selectRow(0)

    def load_history(self, t, attempts):
        lines = []
        for a in attempts:
            stamp = time.strftime('%d.%m %H:%M', time.localtime(a['created']))
            label = {'succeeded': tr('tamamlandı'), 'failed': tr('başarısız'), 'cancelled': tr('iptal'),
                     'queued': tr('kuyrukta'), 'downloading': tr('iniyor'), 'submitting': tr('gönderiliyor'),
                     'finishing': tr('doğrulanıyor')}.get(a['status'], a['status'])
            lines.append(f"{stamp}  {a['peer']} · {label} · {a['detail']}")
        marker = f"{t['artist']} — {t['title']}"
        for e in self.window.reader().rows(
                "SELECT created, message FROM events WHERE job=? AND (message LIKE ? OR message LIKE ?) "
                "ORDER BY id DESC LIMIT 25", (t['job'], f'%{marker}%', f"%· {t['title']} ·%")):
            lines.append(time.strftime('%d.%m %H:%M', time.localtime(e['created'])) + '  ' + e['message'])
        self.history.setPlainText('\n'.join(lines) or tr('Henüz deneme yok.'))

    def selection_changed(self):
        row = self.table.currentRow()
        t = self.track()
        if not (t and 0 <= row < len(self.rows)):
            self.download.setEnabled(False)
            self.reason.setText(tr('Henüz aday yok. Elle arayabilir veya adı düzeltebilirsiniz.') if t and t['status'] != 'done' else '')
            return
        c = json.loads(self.rows[row]['data'])
        job = next((j for j in self.window.data.get('jobs', []) if j['id'] == t['job']), {})
        active = any(a['track'] == t['id'] and a['status'] in ACTIVE_ATTEMPTS for a in self.window.data.get('attempts', []))
        allowed = quality_allowed(Candidate.from_dict(c), manual=True)
        self.download.setVisible(t['status'] != 'done')
        self.download.setEnabled(bool(allowed and not active and not self.window.pending_text(track=t['id']) and self.window.worker and job.get('mode') != 'preview'
                                      and job.get('status') != 'cancelled'))
        self.reason.setText(c.get('reason', '') + ('' if not active else tr(' · Aktif indirme sürüyor.')))

    def approve(self):
        row = self.table.currentRow()
        if 0 <= row < len(self.rows) and self.download.isEnabled():
            self.window.send('approve', {'track': self.track_id, 'candidate': self.rows[row]['id']})

    def choice(self, action):
        if self.track_id:
            self.window.send(action, self.track_id)

    def manual_search(self):
        if self.track_id and self.query.text().strip():
            self.window.send('manual_search', {'track': self.track_id, 'query': self.query.text()})

    def edit_track(self):
        t = self.track()
        if not t:
            return
        text, ok = QInputDialog.getText(self, tr('Adı düzelt'), tr('Sanatçı - Şarkı'), text=f"{t['artist']} - {t['title']}")
        if not ok:
            return
        parts = re.split(r'\s+[-–—]\s+', text.strip(), maxsplit=1)
        if len(parts) != 2:
            QMessageBox.warning(self, tr('Adı düzelt'), tr('Sanatçı ve şarkıyı boşluk-tire-boşluk ile ayırın.'))
            return
        self.window.send('edit_track', {'track': t['id'], 'artist': parts[0], 'title': parts[1]})

    def play_file(self):
        t = self.track()
        if t and t['path']:
            QDesktopServices.openUrl(QUrl.fromLocalFile(t['path']))

    def reveal_file(self):
        t = self.track()
        if t and t['path']:
            reveal_in_explorer(t['path'])


def reveal_in_explorer(path):
    if sys.platform == 'win32':
        subprocess.Popen(['explorer', '/select,', str(Path(path))])
    else:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(path).parent)))


class Window(QMainWindow):
    def __init__(self, root=ROOT, worker=None):
        super().__init__()
        self.root = Path(root)
        self.worker = worker
        self.data = {}
        self.job_id = None
        self.track_ids = []
        self.quitting = False
        self.received_at = 0
        self.filter_key = 'all'
        self.share_dismissed = False
        self.next_notice = 0
        self.last_log_id = None
        self.job_states = {}
        self._reader = None
        self.preferences = QSettings(str(self.root / 'ui.ini'), QSettings.Format.IniFormat)
        self.dark = self.preferences.value('theme', 'light') == 'dark'
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        self.setWindowTitle('Soulseek Playlists')
        self.setWindowIcon(app_icon())
        self.resize(1360, 820)
        self.setMinimumSize(1040, 620)
        self.setAcceptDrops(True)
        self.job_status = {}
        self.job_tracks = {}
        self.track_attempts = {}
        self.local_write = 0.0
        self.guide = self.tour = None
        self.update_ready = None        # a newer release the user has not been asked about yet
        self.update_check = self.update_install = None
        self.finish_update = None       # command main() starts after everything is closed
        self.pending = []               # clicks the worker has not carried out yet, oldest first
        self.row_signatures = []
        self.metadata = MetadataLoader(self)
        self.metadata.loaded.connect(self.render_tracks)
        self.show_new_job = False
        container = QWidget()
        self.setCentralWidget(container)
        layout = QVBoxLayout(container)
        layout.setContentsMargins(14, 10, 14, 8)
        layout.setSpacing(8)

        # Title bar
        self.title_bar = TitleBar(self)
        head = QHBoxLayout(self.title_bar)
        head.setContentsMargins(0, 0, 0, 0)
        head.setSpacing(7)
        brand = QLabel('Soulseek Playlists')
        brand.setObjectName('brand')
        head.addWidget(brand)
        self.connection = ElidedLabel(tr('Bağlanıyor…'))
        self.connection.setObjectName('muted')
        head.addWidget(self.connection, 1)
        settings_button = QPushButton(tr('Ayarlar'))
        settings_button.clicked.connect(self.open_settings)
        head.addWidget(settings_button)
        self.guide_button = QPushButton('?')
        self.guide_button.setObjectName('themeToggle')
        self.guide_button.setToolTip(tr('Rehber (F1)'))
        self.guide_button.clicked.connect(lambda: self.open_guide())
        head.addWidget(self.guide_button)
        QShortcut(QKeySequence(Qt.Key.Key_F1), self, activated=self.open_guide)
        self.theme_button = QPushButton()
        self.theme_button.setObjectName('themeToggle')
        self.theme_button.clicked.connect(self.toggle_theme)
        head.addWidget(self.theme_button)
        self.minimize_button = self.window_button('minimize', tr('Küçült'), self.showMinimized)
        self.maximize_button = self.window_button('maximize', tr('Büyüt'), self.toggle_maximize)
        self.close_button = self.window_button('close', tr('Tepsiye küçült'), self.close, True)
        for b in (self.minimize_button, self.maximize_button, self.close_button):
            head.addWidget(b)
        layout.addWidget(self.title_bar)

        # Share warning
        self.banner = QFrame()
        self.banner.setObjectName('banner')
        banner = QHBoxLayout(self.banner)
        banner.setContentsMargins(10, 6, 6, 6)
        banner_text = QLabel(tr('slskd’de paylaşılan klasör yok. Birçok Soulseek kullanıcısı hiç paylaşımı olmayanlara '
                                'dosya vermiyor (“Rejected”). slskd ayarlarından bir müzik klasörü paylaşmanız önerilir.'))
        banner_text.setWordWrap(True)
        banner.addWidget(banner_text, 1)
        open_slskd = QPushButton(tr('slskd’yi aç'))
        open_slskd.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(str(load_settings_safe(self.root).get(
            'slskd_url', 'http://localhost:5030')))))
        banner.addWidget(open_slskd)
        dismiss = QPushButton(tr('Kapat'))
        dismiss.clicked.connect(self.dismiss_banner)
        banner.addWidget(dismiss)
        self.banner.hide()
        layout.addWidget(self.banner)

        splitter = QSplitter()
        layout.addWidget(splitter, 1)

        # Left: playlists
        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 10, 0)
        left_head = QHBoxLayout()
        left_head.addWidget(QLabel(tr('PLAYLISTLER')))
        left_head.addStretch()
        add = self.add_button = QPushButton(tr('+ Ekle'))
        add.setToolTip(tr('TXT, CSV veya ekran görüntüsü ekleyin, pencereye sürükleyin ya da Ctrl+V ile yapıştırın'))
        add.setObjectName('primary')
        add_menu = QMenu(add)
        add_menu.addAction(tr('Dosyadan (TXT, CSV, ekran görüntüsü)…')).triggered.connect(self.choose)
        add_menu.addAction(tr('Liste yapıştır veya yaz…')).triggered.connect(lambda: self.import_text(''))
        add.setMenu(add_menu)
        left_head.addWidget(add)
        lv.addLayout(left_head)
        panel = QFrame()
        panel.setObjectName('listPanel')
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(0, 0, 0, 0)
        panel_layout.setSpacing(0)
        self.jobs = QListWidget()
        self.jobs.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)     # Shift / Ctrl
        self.jobs.setToolTip(tr('Shift veya Ctrl ile birden fazla playlist seçip sağ tıklayın'))
        self.jobs.currentItemChanged.connect(self.select_job)
        self.jobs.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.jobs.customContextMenuRequested.connect(
            lambda pos: self.context_menu().exec(self.jobs.viewport().mapToGlobal(pos)) if self.jobs.itemAt(pos) else None)
        panel_layout.addWidget(self.jobs, 1)
        hint = QLabel(tr('TXT, CSV veya ekran görüntüsü bırakın; ya da Ctrl+V ile yapıştırın.'))
        hint.setWordWrap(True)
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint.setObjectName('muted')
        panel_layout.addWidget(hint)
        lv.addWidget(panel, 1)
        splitter.addWidget(left)

        # Middle: playlist
        middle = QWidget()
        mv = QVBoxLayout(middle)
        mv.setContentsMargins(0, 0, 10, 0)
        job_head = QHBoxLayout()
        self.job_title = QLabel(tr('Bir playlist ekleyin'))
        self.job_title.setObjectName('title')
        job_head.addWidget(self.job_title)
        self.path_label = ElidedLabel('')
        self.path_label.setObjectName('muted')
        job_head.addWidget(self.path_label, 1)
        self.toggle_button = QPushButton(tr('Başlat'))
        self.toggle_button.setObjectName('primary')
        self.toggle_button.clicked.connect(self.toggle_job)
        job_head.addWidget(self.toggle_button)
        self.retry_button = QPushButton(tr('Tekrar ara'))
        self.retry_button.setToolTip(tr('Bulunamayanları bütün sorgularla hemen yeniden arar'))
        self.retry_button.clicked.connect(lambda: self.action('retry'))
        job_head.addWidget(self.retry_button)
        self.more_button = QToolButton()
        self.more_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.more_button.setToolTip(tr('Diğer işlemler'))
        job_head.addWidget(self.more_button)
        mv.addLayout(job_head)
        chips = QHBoxLayout()
        chips.setSpacing(6)
        self.chip_group = QButtonGroup(self)
        self.chip_group.setExclusive(True)
        self.chips = {}
        for key, label, _statuses in FILTERS:
            chip = QPushButton(tr(label))
            chip.setObjectName('chipAttention' if key in ('attention', 'suspicious') else 'chip')
            chip.setCheckable(True)
            chip.clicked.connect(lambda checked=False, k=key: self.set_filter(k))
            self.chip_group.addButton(chip)
            chips.addWidget(chip)
            self.chips[key] = chip
        self.chips['all'].setChecked(True)
        chips.addStretch()
        self.filter = QLineEdit()
        self.filter.setPlaceholderText(tr('Sanatçı veya şarkı ara…'))
        self.filter.setMinimumWidth(150)
        self.filter.setMaximumWidth(260)
        self.filter.textChanged.connect(self.render_tracks)
        chips.addWidget(self.filter)
        mv.addLayout(chips)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(4)
        mv.addWidget(self.progress)
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels([tr('Durum'), '#', tr('Sanatçı'), tr('Şarkı'), tr('Kalite'), tr('Süre')])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().hide()
        self.table.setAlternatingRowColors(True)
        self.table.setWordWrap(False)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        for col, width in enumerate([165, 34, 130, 200, 125, 62]):
            self.table.setColumnWidth(col, width)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.table.itemSelectionChanged.connect(self.track_selected)
        self.table.cellDoubleClicked.connect(self.play_row)
        mv.addWidget(self.table, 1)
        splitter.addWidget(middle)

        # Right: details
        self.detail = DetailPanel(self)
        splitter.addWidget(self.detail)
        splitter.setSizes([190, 740, 430])
        splitter.setStretchFactor(1, 1)

        # Footer
        self.log_dialog = QDialog(self)
        self.log_dialog.setWindowTitle(tr('Canlı günlük · tüm playlistler'))
        self.log_dialog.resize(920, 500)
        log_layout = QVBoxLayout(self.log_dialog)
        self.logs = QPlainTextEdit()
        self.logs.setReadOnly(True)
        self.logs.setMaximumBlockCount(5000)
        log_layout.addWidget(self.logs)
        bottom = QHBoxLayout()
        self.latest_event = ElidedLabel(tr('Henüz işlem yok'))
        self.latest_event.setObjectName('muted')
        bottom.addWidget(self.latest_event, 1)
        self.footer = QLabel()
        self.footer.setObjectName('muted')
        bottom.addWidget(self.footer)
        log_button = QPushButton(tr('Günlük'))
        log_button.clicked.connect(self.open_logs)
        bottom.addWidget(log_button)
        self.size_grip = QSizeGrip(self)
        self.size_grip.setFixedSize(15, 15)
        bottom.addWidget(self.size_grip)
        layout.addLayout(bottom)

        self.tray = QSystemTrayIcon(self.windowIcon(), self)
        self.tray.setToolTip(f'Soulseek Playlists {VERSION}')
        menu = QMenu()
        menu.addAction(tr('Uygulamayı göster')).triggered.connect(self.reveal)
        menu.addAction(tr('Güncellemeleri denetle')).triggered.connect(lambda: self.check_updates(manual=True))
        menu.addAction(tr('Tamamen çık')).triggered.connect(self.quit_app)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda why: self.reveal() if why in (
            QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick) else None)
        self.tray.messageClicked.connect(lambda: (self.reveal(), self.set_filter('attention')))
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.show()
        if worker:
            worker.snapshot.connect(self.receive)
            worker.handled.connect(self.command_handled)
            worker.notice.connect(lambda msg: QMessageBox.warning(self, tr('İşlem bilgisi'), msg))
        QShortcut(QKeySequence.StandardKey.Paste, self, activated=self.paste_list)
        QShortcut(QKeySequence(Qt.Key.Key_Space), self.table, activated=lambda: self.detail.play_file())
        self.clock = QTimer(self)
        self.clock.timeout.connect(self.update_clock)
        self.clock.start(1000)
        self.apply_theme()
        self.select_job()

    # ---------------------------------------------------------------- chrome
    def window_button(self, kind, tooltip, callback, close=False):
        button = QPushButton()
        button.setObjectName('closeControl' if close else 'windowControl')
        button.setProperty('iconKind', kind)
        button.setToolTip(tooltip)
        button.setAccessibleName(tooltip)
        button.clicked.connect(callback)
        return button

    def update_window_icons(self):
        color = '#e6e6e6' if self.dark else '#344050'
        self.theme_button.setIcon(ui_icon('sun' if self.dark else 'moon', color))
        self.theme_button.setIconSize(QSize(18, 18))
        self.minimize_button.setIcon(ui_icon('minimize', color))
        self.minimize_button.setIconSize(QSize(18, 18))
        self.maximize_button.setIcon(ui_icon('restore' if self.isMaximized() else 'maximize', color))
        self.maximize_button.setToolTip(tr('Geri al') if self.isMaximized() else tr('Büyüt'))
        self.maximize_button.setIconSize(QSize(18, 18))
        self.close_button.setIcon(ui_icon('close', color))
        self.close_button.setIconSize(QSize(18, 18))
        self.more_button.setIcon(ui_icon('more', color))

    def toggle_maximize(self):
        self.showNormal() if self.isMaximized() else self.showMaximized()
        QTimer.singleShot(0, self.update_window_icons)

    def apply_theme(self):
        app = QApplication.instance()
        palette = app.style().standardPalette()
        if self.dark:
            for role, color in {'Window': '#141414', 'WindowText': '#e6e6e6', 'Base': '#202020',
                                'AlternateBase': '#252525', 'Text': '#e6e6e6', 'Button': '#202020',
                                'ButtonText': '#e6e6e6', 'Highlight': '#3a3a3a', 'HighlightedText': '#ffffff',
                                'ToolTipBase': '#292929', 'ToolTipText': '#e6e6e6'}.items():
                palette.setColor(getattr(QPalette.ColorRole, role), QColor(color))
        app.setPalette(palette)
        app.setStyleSheet(theme_style(self.dark))
        self.theme_button.setToolTip(tr('Açık moda geç') if self.dark else tr('Koyu moda geç'))
        self.update_window_icons()
        self.render_tracks()

    def toggle_theme(self):
        self.dark = not self.dark
        self.preferences.setValue('theme', 'dark' if self.dark else 'light')
        self.preferences.sync()
        self.apply_theme()

    def nativeEvent(self, event_type, message):
        if sys.platform == 'win32':
            from ctypes import wintypes
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == 0x0084 and not self.isMaximized():  # WM_NCHITTEST: resize from the frameless edge
                bounds = wintypes.RECT()
                user32 = ctypes.windll.user32
                user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
                if user32.GetWindowRect(msg.hWnd, ctypes.byref(bounds)):
                    x = ctypes.c_short(msg.lParam & 0xffff).value
                    y = ctypes.c_short((msg.lParam >> 16) & 0xffff).value
                    border = max(7, round(8 * user32.GetDpiForWindow(msg.hWnd) / 96))
                    left = bounds.left <= x < bounds.left + border
                    right = bounds.right - border <= x < bounds.right
                    top = bounds.top <= y < bounds.top + border
                    bottom = bounds.bottom - border <= y < bounds.bottom
                    for hit, code in ((top and left, 13), (top and right, 14), (bottom and left, 16),
                                      (bottom and right, 17), (left, 10), (right, 11), (top, 12), (bottom, 15)):
                        if hit:
                            return True, code
        return super().nativeEvent(event_type, message)

    # ---------------------------------------------------------------- data access
    def reader(self):
        """The window's own connection: candidates, history and the writes in write_now()."""
        if self._reader is None:
            self._reader = Store(self.root, getattr(self.worker, 'config', {}).get('gui_playlist_output_dir'))
        return self._reader

    def write_now(self, work):
        """Store a change at once and show it.

        The worker can be waiting for a peer for many seconds, and commands sent to it wait
        as long. Adding, starting and pausing playlists need only the database, not slskd.
        """
        store = self.reader()
        try:
            work(store)
        except (ValueError, OSError, sqlite3.Error) as error:
            store.db.rollback()
            log_error(self.root, error)
            QMessageBox.warning(self, 'Soulseek Playlists', str(error) if isinstance(error, ValueError)
                                else tr('İşlem yapılamadı; dosya erişimini kontrol edin.'))
            return False
        self.local_write = time.time()
        received = self.received_at
        self.receive(store.snapshot())
        self.received_at = received         # only the worker's own news proves that it is alive
        return True

    def add_playlist(self, payload):
        self.show_new_job = True
        if not self.write_now(lambda store: store.add_job(**payload)):
            self.show_new_job = False

    def send(self, action, payload):
        """Queue a command for the worker and show at once that it was received."""
        if not self.worker:
            return
        target = payload.get('track') or payload.get('job') if isinstance(payload, dict) else payload
        self.pending.append({'action': action, 'job' if action in JOB_ACTIONS else 'track': target, 'since': time.time()})
        self.worker.commands.put((action, payload))
        self.show_pending()

    def command_handled(self):
        if self.pending:
            self.pending.pop(0)         # the snapshot with the result follows immediately

    def show_pending(self):
        self.update_job_rows()
        self.select_job()
        self.detail.refresh()
        self.update_clock()

    def pending_text(self, **target):
        """Text of the newest unfinished click on this track=… or job=…, or ''."""
        (kind, ident), = target.items()
        return next((pending_label(p['action']) for p in reversed(self.pending)
                     if p.get(kind) == ident), '')

    def track_state(self, t, attempts, now):
        """status_view plus what the user just clicked and whether the playlist is paused."""
        busy = self.pending_text(track=t['id'])
        if busy:
            return 'searching', '⏳ ' + busy
        key, text = status_view(t, attempts, now)
        if (self.job_status.get(t['job']) == 'paused' and not t.get('search_id')
                and t['status'] in ('pending', 'ready', 'retry_wait', 'not_found')):
            return 'other', tr('Bulunamadı · duraklatıldı') if t['status'] == 'not_found' else tr('Duraklatıldı')
        return key, text

    def current_job(self):
        return next((j for j in self.data.get('jobs', []) if j['id'] == self.job_id), None)

    # ---------------------------------------------------------------- import
    def open_settings(self):
        try:
            dialog = SetupDialog(self.root, load_settings(self.root), self)
        except (OSError, ValueError):
            QMessageBox.warning(self, tr('Ayarlar'), tr('Ayar dosyası okunamadı; mevcut dosya korunuyor.'))
            return
        if dialog.exec() == QDialog.DialogCode.Accepted:
            QMessageBox.information(self, tr('Ayarlar kaydedildi'), tr('Ayarlar bir sonraki açılışta uygulanacak.\n'
                                    'Tepsi menüsünden Tamamen çık seçip uygulamayı yeniden açın.'))

    def open_guide(self, ident=None):
        if self.guide is not None:
            self.guide.close()
        self.guide = GuideDialog(self, self.dark)       # built anew: the theme may have changed
        self.guide.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.guide.tour_requested.connect(self.start_tour)
        self.guide.destroyed.connect(lambda: setattr(self, 'guide', None))
        if ident:
            self.guide.open_guide(ident)
        self.guide.show()
        self.guide.query.setFocus()

    def start_tour(self):
        """Shown by itself on a new installation, later from the guide."""
        if self.guide is not None:
            self.guide.close()
        if self.tour is not None:
            return
        self.preferences.setValue('tour_seen', True)
        self.tour = Tour(self, [
            (None, tr('Soulseek Playlists’e hoş geldin'),
             tr('Şarkı listeni verirsin, uygulama her parçayı Soulseek’te arar, doğru sürümü seçip indirir. '
                'Bir dakikada nerede ne var, bakalım.')),
            (self.add_button, tr('1. Listeni ekle'),
             tr('Bir metin dosyasını pencereye sürükle ya da listeyi kopyalayıp Ctrl+V yap. Her satır: Sanatçı - Şarkı. '
                'Ekran görüntüsü ve Spotify CSV’si de olur.')),
            (self.jobs, tr('2. Listelerin burada'),
             tr('Yeni liste en alta eklenir ve seçilir. Shift ile birkaçını seçip sağ tıklayarak birlikte durdurabilir '
                'veya başlatabilirsin.')),
            (self.toggle_button, tr('3. Başlat’a bas'),
             tr('Yeni liste sen başlatana kadar bekler. İlk denemede 1–3 parçalık kısa bir liste kullan.')),
            (self.table, tr('4. Parçaları izle'),
             tr('Her parçanın durumu burada yazar. “Seçim bekliyor” olanlarda karar senin: parçaya tıkla, sağdan uygun '
                'dosyayı seçip Bunu indir’e bas.')),
            (self.connection, tr('Bağlantı durumu'),
             tr('“Soulseek bağlı” yazıyorsa hazırsın. Pencereyi kapatınca uygulama saatin yanında çalışmaya devam eder.')),
            (self.guide_button, tr('Takılırsan buraya bak'),
             tr('Rehber her zaman burada. Ne yapmak istediğini yazıp arayabilirsin. Bu tanıtımı da oradan yeniden açabilirsin.')),
        ])
        self.tour.finished.connect(lambda: setattr(self, 'tour', None))

    def choose(self):
        paths, _ = QFileDialog.getOpenFileNames(self, tr('Playlist seç'), str(self.root),
                                                tr('Şarkı listesi veya ekran görüntüsü (*.txt *.csv *.png *.jpg *.jpeg *.bmp *.webp)'))
        for path in paths:
            self.import_any(path)

    def import_path(self, path, name=None):
        if not path.lower().endswith('.csv'):
            try:
                parse_tracks(path, 'artist_title')
            except ValueError:          # lines without " - ": open them in the editor, which can fix most
                return self.import_text(read_list_text(path), name or Path(path).stem)
            except OSError:
                QMessageBox.warning(self, tr('Playlist ekle'), tr('Dosya okunamadı: {name}').format(name=Path(path).name))
                return
        dialog = ImportDialog(path, self, name)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.add_playlist(dialog.payload())

    def import_screenshot(self, image):
        self.import_list(ListDialog(image, self))

    def import_text(self, text='', name=None):
        dialog = ListDialog(parent=self, text=text)
        if name:
            dialog.name.setText(name)
        self.import_list(dialog)

    def import_list(self, dialog):
        if dialog.exec() == QDialog.DialogCode.Accepted:
            folder = self.root / 'imports'
            folder.mkdir(exist_ok=True)
            path = folder / f'list-{int(time.time())}.txt'
            path.write_text('\n'.join(dialog.lines()) + '\n', encoding='utf-8')
            # Lines are already "Artist - Title"; detecting the order again could flip them all.
            self.add_playlist({'source': str(path), 'layout': 'artist_title', 'name': dialog.name.text().strip(),
                                 'mode': 'preview' if dialog.search_only.isChecked() else 'fast'})

    def paste_list(self):
        if QApplication.focusWidget() and isinstance(QApplication.focusWidget(), (QLineEdit, QPlainTextEdit)):
            return
        mime = QApplication.clipboard().mimeData()
        if mime is not None and mime.hasImage():
            image = QApplication.clipboard().image()
            if not image.isNull():
                self.import_screenshot(image)
                return
        text = QApplication.clipboard().text().strip()
        if not text:
            QMessageBox.information(self, tr('Yapıştır'), tr('Panoda "Sanatçı - Şarkı" satırları veya ekran görüntüsü bulunamadı.'))
            return
        self.import_text(text)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls() and any(
                u.isLocalFile() and u.toLocalFile().lower().endswith(('.txt', '.csv') + IMAGE_SUFFIXES)
                for u in event.mimeData().urls()):
            event.acceptProposedAction()

    def dropEvent(self, event):
        paths = [url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()]
        event.setDropAction(Qt.DropAction.CopyAction)       # never let Explorer treat it as a move
        event.accept()
        # A dialog opened inside the drop would block Explorer and stay behind its window.
        QTimer.singleShot(0, lambda: self.import_dropped(paths))

    def import_dropped(self, paths):
        self.raise_()
        self.activateWindow()
        for path in paths:
            self.import_any(path)

    def import_any(self, path):
        if path.lower().endswith(IMAGE_SUFFIXES):
            self.import_screenshot(QImage(path))
        elif path.lower().endswith(('.txt', '.csv')):
            self.import_path(path)

    # ---------------------------------------------------------------- playlist actions
    def context_menu(self):
        """Right-click menu: start / pause for every selected playlist, the rest for a single one."""
        chosen = {item.data(Qt.ItemDataRole.UserRole) for item in self.jobs.selectedItems()}
        jobs = [job for job in self.data.get('jobs', []) if job['id'] in chosen]
        single = len(jobs) < 2
        menu = self.job_menu() if single else QMenu(self)
        first = menu.actions()[0] if menu.actions() else None
        for action, label, one, state in (('pause', tr('Seçilenleri duraklat ({n})'), tr('Duraklat'), 'active'),
                                          ('start', tr('Seçilenleri başlat ({n})'), tr('Başlat'), 'paused')):
            ids = [job['id'] for job in jobs if job['status'] == state]
            if single and not ids:
                continue
            entry = QAction(one if single else label.format(n=len(ids)), menu)
            entry.setEnabled(bool(ids))
            entry.triggered.connect(lambda _=False, ids=ids, action=action: self.set_job_states(ids, action))
            menu.insertAction(first, entry)
        if single and first:
            menu.insertSeparator(first)
        return menu

    def set_job_states(self, ids, action):
        def work(store):
            for ident in ids:
                store.set_job_state(ident, action)
        self.write_now(work)

    def job_menu(self):
        job = self.current_job()
        menu = QMenu(self)
        if not job:
            return menu
        folder = Path(job['folder'])
        menu.addAction(tr('Klasörü aç')).triggered.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder))))
        xml = next(folder.glob('*.rekordbox.xml'), None) if folder.is_dir() else None
        action = menu.addAction(tr('rekordbox XML’ini göster'))
        action.setEnabled(bool(xml))
        action.triggered.connect(lambda: reveal_in_explorer(xml))
        action = menu.addAction(tr('Raporu aç (rapor.csv)'))
        action.setEnabled((folder / 'rapor.csv').is_file())
        action.triggered.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder / 'rapor.csv'))))
        count = sum(1 for t in self.data.get('tracks', []) if t['job'] == job['id'] and suspicious(t))
        action = menu.addAction(tr('Şüpheli dosyalar için daha iyisini bul ({count})').format(count=count))
        action.setEnabled(count > 0)
        action.triggered.connect(lambda: self.send('upgrade_suspicious', job['id']))
        menu.addSeparator()
        menu.addAction(tr('Yeniden adlandır…')).triggered.connect(self.rename_job)
        if job.get('layout') in ('artist_title', 'title_artist'):
            other = 'title_artist' if job['layout'] == 'artist_title' else 'artist_title'
            label = tr('Şarkı - Sanatçı') if other == 'title_artist' else tr('Sanatçı - Şarkı')
            menu.addAction(tr('Sütun sırasını değiştir ({label})').format(label=label)).triggered.connect(
                lambda: self.send('relayout', {'job': job['id'], 'layout': other}))
        menu.addSeparator()
        menu.addAction(tr('İşi iptal et')).triggered.connect(lambda: self.action('cancel'))
        menu.addAction(tr('Listeden kaldır…')).triggered.connect(self.remove_job)
        return menu

    def rename_job(self):
        job = self.current_job()
        if job:
            name, ok = QInputDialog.getText(self, tr('Yeniden adlandır'), tr('Playlist adı'), text=job['name'])
            if ok and name.strip():
                self.send('rename_job', {'job': job['id'], 'name': name})

    def remove_job(self):
        job = self.current_job()
        if job and QMessageBox.question(self, tr('Listeden kaldır'), tr(
                '“{name}” listeden kaldırılsın mı?\nİndirilmiş dosyalar ve klasör silinmez; aktif istekler iptal edilir.'
                ).format(name=job['name'])
                                        ) == QMessageBox.StandardButton.Yes:
            self.send('remove_job', job['id'])

    def toggle_job(self):
        job = self.current_job()
        if job:
            self.action('pause' if job['status'] == 'active' else 'start')

    def action(self, action):
        if not self.job_id:
            return
        if action == 'cancel' and QMessageBox.question(
                self, tr('İşi iptal et'), tr('Bu playlist’in indirme istekleri iptal edilsin mi? Tamamlanan dosyalar korunacak.')
        ) != QMessageBox.StandardButton.Yes:
            return
        if action in ('start', 'pause'):
            job = self.job_id
            self.write_now(lambda store: store.set_job_state(job, action))
        else:
            self.send(action, self.job_id)

    # ---------------------------------------------------------------- snapshot → widgets
    def sync_job_rows(self, ids):
        """Match the menu's rows to the playlists without moving the scroll position.

        This runs on every refresh (about once a second), so rows are only rebuilt when a
        playlist was added or removed; otherwise the menu would jump while being scrolled.
        """
        role = Qt.ItemDataRole.UserRole
        if [self.jobs.item(i).data(role) for i in range(self.jobs.count())] == ids:
            return
        bar = self.jobs.verticalScrollBar()
        position = bar.value()
        chosen = {item.data(role) for item in self.jobs.selectedItems()}
        self.jobs.clear()
        for ident in ids:
            item = QListWidgetItem('\n')        # two lines, so the row already has its final height
            item.setData(role, ident)
            self.jobs.addItem(item)
            if ident == self.job_id:
                self.jobs.setCurrentItem(item)
        if self.job_id in chosen:               # setCurrentItem leaves only one row selected
            for i in range(self.jobs.count()):
                self.jobs.item(i).setSelected(self.jobs.item(i).data(role) in chosen)
        self.jobs.doItemsLayout()               # the scroll range is needed before restoring the position
        bar.setValue(position)

    def update_job_rows(self):
        """Name, progress and state of every playlist in the menu."""
        jobs = self.data.get('jobs', [])
        if self.jobs.count() != len(jobs):
            return
        names = {'active': tr('çalışıyor'), 'paused': tr('duraklatıldı'), 'completed': tr('tamamlandı'),
                 'cancelled': tr('iptal'), 'preview_complete': tr('arama testi bitti')}
        for row, job in enumerate(jobs):
            tracks = self.job_tracks.get(job['id'], [])
            done = sum(t['status'] == 'done' for t in tracks)
            attention = sum(t['status'] == 'review' for t in tracks)
            busy = self.pending_text(job=job['id'])
            state = '⏳ ' + busy if busy else names.get(job['status'], job['status'])
            text = (f"{job['name']}\n{done}/{len(tracks)} · {state}"
                    + (tr(' · {n} seçim').format(n=attention) if attention else ''))
            if self.jobs.item(row).text() != text:
                self.jobs.item(row).setText(text)

    def receive(self, data):
        if data.get('taken', self.local_write) < self.local_write:
            self.received_at = time.time()
            return              # read before the change just made here; it would make it vanish briefly
        self.data = data
        self.received_at = time.time()
        self.job_status = {job['id']: job['status'] for job in data['jobs']}
        self.job_tracks = {job['id']: [] for job in data['jobs']}
        for t in data['tracks']:
            self.job_tracks.setdefault(t['job'], []).append(t)
        self.track_attempts = {}
        for a in data.get('attempts', []):
            if a['status'] in ACTIVE_ATTEMPTS:
                self.track_attempts.setdefault(a['track'], []).append(a)
        self.jobs.blockSignals(True)
        added = [job['id'] for job in data['jobs'] if job['id'] not in self.job_states]
        reveal = self.show_new_job and bool(added)
        if reveal:                      # the playlist just created: open it, it is waiting for "Start"
            self.show_new_job = False
            self.job_id = added[-1]
            self.filter_key = 'all'
            self.chips['all'].setChecked(True)
        self.sync_job_rows([job['id'] for job in data['jobs']])
        self.update_job_rows()
        for job in data['jobs']:
            if self.job_states.get(job['id']) == 'active' and job['status'] == 'completed':
                self.tray.showMessage(tr('Playlist tamamlandı'), tr('{name} · {done} parça hazır.').format(
                    name=job['name'], done=sum(t['status'] == 'done' for t in self.job_tracks[job['id']])),
                                      QSystemTrayIcon.MessageIcon.Information, 8000)
            self.job_states[job['id']] = job['status']
        if not self.jobs.currentItem() and self.jobs.count():
            self.jobs.setCurrentRow(0)
        if reveal:
            self.jobs.scrollToItem(self.jobs.currentItem())
        self.jobs.blockSignals(False)
        self.select_job()
        self.update_clock()
        self.banner.setVisible(bool(data.get('share_warning')) and not self.share_dismissed)
        reviews = [t for t in data['tracks'] if t['status'] == 'review']
        new = [t for t in reviews if not self.preferences.value(f"notified/{t['id']}/review", False, type=bool)]
        if new and time.time() >= self.next_notice:
            self.next_notice = time.time() + 60
            for t in new:
                self.preferences.setValue(f"notified/{t['id']}/review", True)
            self.preferences.sync()
            self.tray.showMessage(tr('Seçim bekleyen şarkılar'), tr(
                '{count} parça için yalnızca benzer sürümler bulundu. Seçmek için tıklayın.').format(count=len(reviews)),
                QSystemTrayIcon.MessageIcon.Information, 10000)
        if data.get('events'):
            event = data['events'][0]
            name = next((j['name'] for j in data['jobs'] if j['id'] == event['job']), 'Uygulama')
            self.latest_event.setText(time.strftime('%H:%M:%S', time.localtime(event['created'])) + ' · ' + name + ' · ' + event['message'])
            if self.log_dialog.isVisible() and self.last_log_id != event['id']:
                self.open_logs(reveal=False)
            self.last_log_id = event['id']
        self.detail.refresh()

    def dismiss_banner(self):
        self.share_dismissed = True
        self.banner.hide()

    def select_job(self, *_):
        item = self.jobs.currentItem()
        self.job_id = item.data(Qt.ItemDataRole.UserRole) if item else None
        job = self.current_job()
        for widget in (self.toggle_button, self.more_button, self.retry_button):
            widget.setEnabled(bool(job))
        self.more_button.setMenu(self.job_menu())
        if not job:
            self.job_title.setText(tr('Bir playlist ekleyin'))
            self.path_label.setText(tr('TXT / CSV ekleyin veya Ctrl+V ile şarkı listesini yapıştırın.'))
            self.retry_button.hide()
            self.render_tracks()
            return
        self.job_title.setText(job['name'])
        self.path_label.setText(job['folder'])
        running = job['status'] == 'active'
        self.toggle_button.setText(tr('Duraklat') if running else tr('Başlat'))
        self.toggle_button.setToolTip(tr('Yeni arama ve indirmeleri durdurur; başlamış transferler izlenmeye devam eder')
                                      if running else tr('Arama ve indirmeyi başlatır'))
        tracks = self.job_tracks.get(self.job_id, [])
        counts = {key: sum(matches_filter(key, statuses, t) for t in tracks) for key, _label, statuses in FILTERS}
        for key, label, _statuses in FILTERS:
            self.chips[key].setText(f'{tr(label)} {counts[key]}')
            self.chips[key].setVisible(key in ('all', 'done') or counts[key] > 0 or self.filter_key == key)
        unresolved = sum(t['status'] in ('not_found', 'review', 'retry_wait') for t in tracks)
        self.retry_button.setVisible(unresolved > 0)
        self.retry_button.setEnabled(not self.pending_text(job=self.job_id))
        done = counts['done'] + counts['skipped']
        self.progress.setMaximum(max(1, len(tracks)))
        self.progress.setValue(done)
        self.progress.setToolTip(tr('{done} tamamlandı · {skipped} atlandı · {total} parça').format(
            done=counts['done'], skipped=counts['skipped'], total=len(tracks)))
        self.render_tracks()

    def set_filter(self, key):
        self.filter_key = key
        self.chips[key].setChecked(True)
        self.select_job()

    def visible_tracks(self):
        statuses = next(s for k, _l, s in FILTERS if k == self.filter_key)
        term = self.filter.text().casefold()
        return [t for t in self.job_tracks.get(self.job_id, [])
                if matches_filter(self.filter_key, statuses, t)
                and term in (t['artist'] + ' ' + t['title']).casefold()]

    def render_tracks(self):
        tracks = self.visible_tracks()
        selected = self.detail.track_id
        scroll = self.table.verticalScrollBar().value()
        self.table.blockSignals(True)
        if selected not in {t['id'] for t in tracks}:
            self.table.clearSelection()        # the highlighted row must match the details panel
        self.table.setRowCount(len(tracks))
        del self.row_signatures[len(tracks):]
        self.track_ids = []
        now = time.time()
        for i, t in enumerate(tracks):
            self.track_ids.append(t['id'])
            attempts = self.track_attempts.get(t['id'], [])
            key, text = self.track_state(t, attempts, now)
            meta = self.track_metadata(t)
            if meta:
                quality = quality_label(meta)
            else:
                quality = ' / '.join(dict.fromkeys(a.get('quality', '—') for a in attempts)) or '—'
            note = t.get('quality_note') or ''
            if 'şüpheli' in note:
                quality += tr(' · şüpheli ({khz} kHz)').format(khz=note.split(' ')[0])
            length = meta.get('length') if meta else t.get('duration')
            values = [text, str(t['position']), t['artist'], t['title'], quality, clock(length) if length else '—']
            # Only touch rows that look different; long lists refresh every second.
            signature = (*values, key, t['detail'], note, self.dark, bool(meta))
            changed = i >= len(self.row_signatures) or self.row_signatures[i] != signature
            if i >= len(self.row_signatures):
                self.row_signatures.append(signature)
            self.row_signatures[i] = signature
            for c, value in enumerate(values if changed else ()):
                item = QTableWidgetItem(value)
                item.setToolTip(t['detail'] if c == 0 else value)
                if c == 0:
                    light_bg, light_fg, dark_bg, dark_fg = COLORS.get(key, COLORS['other'])
                    item.setBackground(QColor(dark_bg if self.dark else light_bg))
                    item.setForeground(QColor(dark_fg if self.dark else light_fg))
                    item.setIcon(dot_icon(dark_fg if self.dark else light_fg))
                    font = item.font()
                    font.setBold(True)
                    item.setFont(font)
                if c == 4 and 'şüpheli' in note:
                    item.setForeground(QColor('#e0a33a' if self.dark else '#a35d00'))
                    item.setToolTip(tr('Spektrum {note}: MP3’ten dönüştürülmüş olabilir.').format(note=note_text(note)))
                if c == 5 and not meta and t.get('duration'):
                    item.setForeground(QColor('#8a96a5'))
                    item.setToolTip(tr('Listedeki süre'))
                self.table.setItem(i, c, item)
            if t['id'] == selected and not (self.table.currentRow() == i and self.table.item(i, 0).isSelected()):
                self.table.selectRow(i)
        self.table.blockSignals(False)
        self.table.verticalScrollBar().setValue(scroll)

    def track_metadata(self, t):
        if not t['path'] or not (t['status'] == 'done' or t.get('upgrade')):
            return {}
        # The hash changes with every delivery, so a replaced file is read again.
        return self.metadata.get(t['path'], t.get('hash') or '') or {}

    def track_selected(self):
        row = self.table.currentRow()
        if 0 <= row < len(self.track_ids):
            self.detail.show_track(self.track_ids[row])

    def play_row(self, row, _column):
        if 0 <= row < len(self.track_ids):
            self.detail.show_track(self.track_ids[row])
            self.detail.play_file()

    def update_clock(self):
        silent = time.time() - self.received_at if self.received_at else 0
        if silent > SILENT_AFTER:
            self.connection.setText(tr('⚠ Arka plan {minutes} dakikadır yanıt vermiyor; uygulamayı kapatıp açın').format(
                minutes=int(silent // 60)))
        else:
            self.connection.setText(self.data.get('connection', tr('Bağlanıyor…')))
        tracks = self.data.get('tracks', [])
        searching = sum(1 for t in tracks if t.get('search_id'))
        transfers = sum(1 for a in self.data.get('attempts', []) if a['status'] in ACTIVE_ATTEMPTS)
        library = self.data.get('library_files', 0)
        parts = [tr('{n} arama').format(n=searching), tr('{n} transfer').format(n=transfers)]
        if library:
            parts.append(tr('kütüphane {n} dosya').format(n=f'{library:,}'.replace(',', '.')))
        if self.pending:
            waited = int(time.time() - self.pending[0]['since'])
            parts.insert(0, tr('⏳ {n} işleminiz sırada').format(n=len(self.pending)) + (
                tr(' · {s} sn · arka plan bir kullanıcıya bağlanıyor').format(s=waited) if waited >= 3 else ''))
        self.footer.setText(' · '.join(parts))
        updated = time.strftime('%H:%M:%S', time.localtime(self.received_at)) if self.received_at else tr('bekleniyor')
        self.footer.setToolTip(tr('Son motor güncellemesi: {time}').format(time=updated))

    def open_logs(self, *_, reveal=True):
        events = self.reader().rows('SELECT e.*, j.name FROM events e LEFT JOIN jobs j ON j.id=e.job ORDER BY e.id')
        self.logs.setPlainText('\n'.join(time.strftime('%H:%M:%S', time.localtime(e['created'])) + '  ['
                                         + str(e['name'] or 'Uygulama') + '] ' + e['message'] for e in events))
        self.logs.verticalScrollBar().setValue(self.logs.verticalScrollBar().maximum())
        if reveal:
            self.log_dialog.show()
            self.log_dialog.raise_()

    # ---------------------------------------------------------------- window lifecycle
    def reveal(self):
        self.showNormal()
        # Recover windows left on a disconnected monitor as well as hidden launches.
        screens = QApplication.screens()
        frame = self.frameGeometry()
        if screens and not any(s.availableGeometry().contains(frame.center()) for s in screens):
            area = QApplication.primaryScreen().availableGeometry()
            self.resize(min(self.width(), area.width()), min(self.height(), area.height()))
            frame = self.frameGeometry()
            frame.moveCenter(area.center())
            self.move(frame.topLeft())
        if sys.platform == 'win32':
            # STARTUPINFO/SW_HIDE can hide the native window while Qt thinks it is visible.
            from ctypes import wintypes
            user32 = ctypes.windll.user32
            user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
            user32.SetForegroundWindow.argtypes = [wintypes.HWND]
            handle = int(self.winId())
            user32.ShowWindow(handle, 9)  # SW_RESTORE
            user32.ShowWindow(handle, 5)  # SW_SHOW
            user32.SetForegroundWindow(handle)
        self.raise_()
        self.activateWindow()
        if self.update_ready:
            QTimer.singleShot(300, self.offer_update)

    # ---------------------------------------------------------------- updates
    def check_updates(self, manual=False):
        if self.update_check is not None and self.update_check.isRunning():
            return
        if manual:
            self.reveal()
        self.update_check = UpdateCheck(self)
        self.update_check.found.connect(lambda release: self.update_found(release, manual))
        if manual:
            self.update_check.nothing.connect(lambda text: QMessageBox.information(self, tr('Güncelleme'), text))
        self.update_check.start()

    def update_found(self, release, manual):
        if not manual and self.preferences.value('skipped_update', '') == release['version']:
            return
        self.update_ready = release
        if self.isVisible():
            self.offer_update()
        else:
            self.tray.showMessage(tr('Yeni sürüm var'), tr('Soulseek Playlists {version} hazır. Kurmak için pencereyi açın.').format(
                version=release['version']), QSystemTrayIcon.MessageIcon.Information, 10000)

    def offer_update(self):
        release, self.update_ready = self.update_ready, None
        if not release or self.quitting:
            return
        if self.tour is not None:           # one thing at a time
            self.update_ready = release
            self.tour.finished.connect(lambda: QTimer.singleShot(300, self.offer_update))
            return
        automatic = install_kind() == 'git' or (install_kind() == 'package' and release['url'])
        box = QMessageBox(self)
        box.setWindowTitle(tr('Yeni sürüm var'))
        box.setText(tr('Soulseek Playlists {new} çıktı. Sizde {old} var. Güncelleyeyim mi?').format(
            new=release['version'], old=VERSION))
        box.setInformativeText(tr('Ayarlarınız, playlistleriniz ve inen dosyalar korunur. Uygulama bir kez kapanıp açılır.')
                               if automatic else tr('Bu kurulum kendini güncelleyemiyor; indirme sayfası açılacak.'))
        yes = box.addButton(tr('Güncelle') if automatic else tr('Sayfayı aç'), QMessageBox.ButtonRole.AcceptRole)
        box.addButton(tr('Sonra'), QMessageBox.ButtonRole.RejectRole)
        skip = box.addButton(tr('Bu sürümü atla'), QMessageBox.ButtonRole.DestructiveRole)
        box.exec()
        if box.clickedButton() is skip:
            self.preferences.setValue('skipped_update', release['version'])
        elif box.clickedButton() is yes:
            if automatic:
                self.start_update(release)
            else:
                QDesktopServices.openUrl(QUrl(release['page']))

    def start_update(self, release):
        dialog = QProgressDialog(tr('Güncelleme indiriliyor…'), None, 0, 100, self)
        dialog.setWindowTitle(tr('Güncelleme'))
        dialog.setWindowModality(Qt.WindowModality.WindowModal)
        dialog.setMinimumDuration(0)
        dialog.setAutoClose(False)
        dialog.setAutoReset(False)
        dialog.setValue(0)
        self.update_install = UpdateInstall(release, self.root, self)
        self.update_install.progress.connect(dialog.setValue)

        def ready(command):
            dialog.setLabelText(tr('Uygulama kapanıp yeni sürümle açılacak…'))
            self.finish_update = command
            self.quit_app()

        def failed(message):
            dialog.close()
            QMessageBox.warning(self, tr('Güncelleme'), message)
        self.update_install.ready.connect(ready)
        self.update_install.failed.connect(failed)
        self.update_install.start()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == event.Type.WindowStateChange and hasattr(self, 'maximize_button'):
            self.size_grip.setVisible(not self.isMaximized())
            QTimer.singleShot(0, self.update_window_icons)

    def closeEvent(self, event):
        if not self.quitting and self.tray.isVisible():
            self.hide()
            event.ignore()
            self.tray.showMessage('Soulseek Playlists', tr('Arka planda çalışıyor. Tepsi simgesinden tekrar açabilirsiniz.'))
            return
        if not self.quitting:
            event.ignore()
            self.quit_app()
            return
        if self._reader is not None:
            self._reader.db.close()
            self._reader = None
        event.accept()

    def quit_app(self):
        if self.quitting:
            return
        self.quitting = True
        self.footer.setText(tr('İşler kaydediliyor…'))
        self.setEnabled(False)
        if self.worker:
            self.worker.requestInterruption()
            self.worker.finished.connect(QApplication.instance().quit)
            if not self.worker.isRunning():
                QApplication.instance().quit()
        else:
            QApplication.instance().quit()


def load_settings_safe(root):
    try:
        return load_settings(root)
    except (OSError, ValueError):
        return {}


def main():
    root = ROOT
    app = QApplication(sys.argv)
    app.setApplicationName('Soulseek Playlists')
    app.setStyle('Fusion')
    app.setStyleSheet(STYLE)
    app.setQuitOnLastWindowClosed(False)
    set_language(load_settings_safe(root).get('language', 'auto'))
    if '--package-check' in sys.argv:
        from package_check import run
        return run(app, sys.argv[sys.argv.index('--package-check') + 1])
    if '--connection-check' in sys.argv:
        from package_check import connection_check
        pos = sys.argv.index('--connection-check')
        return connection_check(sys.argv[pos + 1], sys.argv[pos + 2])
    if '--delivery-check' in sys.argv:
        from package_check import delivery_check
        pos = sys.argv.index('--delivery-check')
        return delivery_check(sys.argv[pos + 1], sys.argv[pos + 2])
    if '--lifecycle-check' in sys.argv:
        from package_lifecycle import attach
        pos = sys.argv.index('--lifecycle-check')
        phase, folder, output = sys.argv[pos + 1:pos + 4]
        if phase not in ('first', 'restart'):
            return 2
        root = Path(folder).resolve()
        lifecycle_timer = attach(app, root, phase, output)  # noqa: F841 (kept alive)
    root.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(root / 'playlist-app.lock'))
    lock.setStaleLockTime(0)
    if not lock.tryLock(0):
        # Ask the existing instance to reveal itself on the next UI tick.
        (root / 'show-window.signal').touch()
        return 0
    try:
        config = load_settings(root)
    except (OSError, ValueError):
        QMessageBox.warning(None, tr('Ayarlar okunamadı'), tr('config.json okunamadı. Dosya korunuyor; ayar dosyasını kontrol edin.'))
        return 1
    if not (root / 'config.json').exists() or (getattr(sys, 'frozen', False) and not config.get('setup_complete')):
        setup = SetupDialog(root, config)
        if setup.exec() != QDialog.DialogCode.Accepted:
            return 0
        config = setup.config
    worker = Worker(root, config)
    window = Window(root, worker)
    timer = QTimer(window)

    def reveal_requested():
        signal = root / 'show-window.signal'
        if signal.exists():
            signal.unlink()
            window.reveal()
    timer.timeout.connect(reveal_requested)
    timer.start(700)
    worker.start()
    if '--minimized' not in sys.argv:
        window.show()
        QTimer.singleShot(0, window.reveal)
    if ('--minimized' not in sys.argv and '--lifecycle-check' not in sys.argv
            and not window.preferences.value('tour_seen', False, type=bool) and not window.reader().one('SELECT 1 FROM jobs')):
        QTimer.singleShot(1200, window.start_tour)      # a new installation
    if config.get('check_updates', True) and '--lifecycle-check' not in sys.argv:
        QTimer.singleShot(4000, window.check_updates)
    result = app.exec()
    for thread in (window.update_check, window.update_install):
        if thread is not None:
            thread.wait(20000)
    worker.requestInterruption()
    worker.wait()
    lock.unlock()
    if window.finish_update:
        from slskd_runtime import external_environment, external_library_search
        with external_library_search():
            subprocess.Popen(window.finish_update, cwd=str(root), env=external_environment(), close_fds=True,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    return result


if __name__ == '__main__':
    raise SystemExit(main())
