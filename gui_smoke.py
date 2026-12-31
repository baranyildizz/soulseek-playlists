"""Offscreen GUI verification; no live API or download requests."""
import os
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
import json
import tempfile
import time
from pathlib import Path

from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import QApplication

from engine import Engine
from matching import Candidate
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter
from matching import swap_line
from playlist_app import STYLE, ImportDialog, ListDialog, OcrDialog, Window, Worker
from store import Store

HERE = Path(__file__).parent
app = QApplication([])
for font in ('segoeui.ttf', 'segoeuib.ttf', 'seguisym.ttf'):
    QFontDatabase.addApplicationFont(rf'C:\Windows\Fonts\{font}')
app.setStyle('Fusion')
app.setStyleSheet(STYLE)


def commands(worker):
    items = []
    while not worker.commands.empty():
        items.append(worker.commands.get_nowait())
    return items


with tempfile.TemporaryDirectory() as folder:
    root = Path(folder)
    source = root / 'Akşam Seti.txt'
    source.write_text('Prospa - Don’t Stop\nSammy Virji - If U Need It\nTim Deluxe - JAS - Club Mix\n'
                      'Oden & Fatzo - Fly Away\n', encoding='utf-8')
    store = Store(root)
    job = store.add_job(source, 'artist_title')
    store.update('jobs', job, status='active')
    tracks = store.rows('SELECT * FROM tracks ORDER BY position')
    store.update('tracks', tracks[0]['id'], status='done', detail='Tamamlandı', quality_note='15 kHz · şüpheli')
    store.update('tracks', tracks[1]['id'], status='waiting', detail='Queued, Remotely')
    store.update('tracks', tracks[2]['id'], status='review', detail='"Tim Deluxe JAS": 40 ses dosyası · 0 güvenli eşleşme')
    store.update('tracks', tracks[3]['id'], status='not_found', next_search=time.time() + 5400)
    store.event(job, 'Aranıyor · Tim Deluxe — JAS - Club Mix · "Tim Deluxe JAS"')
    store.set_setting('connection', 'slskd · Soulseek bağlı')
    store.set_setting('share_warning', '1')
    store.set_setting('spectrum_revision', 'cliff-1')
    for i, (name, score) in enumerate([(r'Tim Deluxe\The Radicle\16 - Tim Deluxe - JAS (Dub).flac', 89),
                                       (r'x\Tim Deluxe - JAS.mp3', 89)]):
        c = Candidate(f'peer{i}', name, 30000000, None if name.endswith('flac') else 320, name[-4:].strip('.'),
                      0, 1000000, True, bit_depth=16, sample_rate=44100, score=score, reason='Sürüm farklı: dub')
        store.execute('INSERT INTO candidates VALUES(?,?,?,?,?,?,?,?)',
                      (f'cand{i}', tracks[2]['id'], c.peer, c.filename, json.dumps(c.to_dict()), score, 0, time.time()))

    worker = Worker(root, {})
    window = Window(root, worker)
    window.receive(store.snapshot())
    window.show()
    app.processEvents()
    assert window.table.rowCount() == 4
    assert window.table.horizontalHeaderItem(4).text() == 'Kalite'
    assert window.chips['attention'].text() == 'Seçim bekliyor 1' and window.chips['attention'].isVisible()
    assert not window.chips['skipped'].isVisible()
    assert window.banner.isVisible()
    assert window.retry_button.isVisible()
    assert window.toggle_button.text() == 'Duraklat'
    assert 'şüpheli' in window.table.item(0, 4).text()
    assert window.table.item(3, 0).text().startswith('Bulunamadı · 1 sa ')

    # A refresh must not move the playlist menu, also when a playlist is added
    long = store.snapshot()
    long['jobs'] = [dict(long['jobs'][0])] + [dict(long['jobs'][0], id=f'x{i}', name=f'Liste {i}') for i in range(60)]
    window.receive(long)
    app.processEvents()
    bar = window.jobs.verticalScrollBar()
    assert bar.maximum() > 20
    bar.setValue(bar.maximum() - 5)
    position = bar.value()
    window.receive(long)
    app.processEvents()
    assert bar.value() == position, 'menu jumped on refresh'
    window.receive(dict(long, jobs=long['jobs'] + [dict(long['jobs'][0], id='new', name='Yeni')]))
    app.processEvents()
    assert bar.value() == position, 'menu jumped when a playlist was added'
    assert window.job_id == job
    window.receive(store.snapshot())
    app.processEvents()

    # A silent worker is shown instead of the last "connected"
    received, window.received_at = window.received_at, time.time() - 600
    window.update_clock()
    assert window.connection.text().startswith('⚠') or '10 dakika' in window.connection.toolTip()
    window.received_at = received
    window.update_clock()

    # Unexpected errors (locked database …) are logged and the worker goes on
    import sqlite3
    import playlist_app
    calls = []

    class FlakyStore(Store):
        def snapshot(self):
            calls.append(1)
            if len(calls) == 1:
                raise sqlite3.OperationalError('database is locked')
            return super().snapshot()

    class IdleEngine:
        connected = True

        def __init__(self, store, config): pass

        def tick(self): pass

    originals = playlist_app.Store, playlist_app.Engine
    playlist_app.Store, playlist_app.Engine = FlakyStore, IdleEngine
    flaky = Worker(root, {})
    flaky.start()
    deadline = time.time() + 15
    while len(calls) < 3 and time.time() < deadline:
        time.sleep(0.1)
    alive = flaky.isRunning()
    flaky.requestInterruption()
    assert flaky.wait(8000) and alive and len(calls) >= 3, 'worker did not survive an error'
    playlist_app.Store, playlist_app.Engine = originals
    log = (root / 'logs' / 'app-error.log').read_text(encoding='utf-8')
    assert 'database is locked' in log and 'snapshot' in log

    # Dropped files: the dialog opens after the drop, and the new playlist is shown
    from PySide6.QtCore import QMimeData, QPoint, QPointF, QUrl
    from PySide6.QtGui import QDragEnterEvent, QDropEvent
    from PySide6.QtWidgets import QDialog
    import playlist_app as module
    opened = []

    def accept(dialog):
        opened.append((type(dialog).__name__, dialog.name.text(), dialog.ok.isEnabled()))
        return QDialog.DialogCode.Accepted

    executes = module.ImportDialog.exec, module.ListDialog.exec
    module.ImportDialog.exec = module.ListDialog.exec = accept
    for name, text in (('duz.txt', 'A Band - One\n'), ('tiresiz.txt', 'One by A Band\nTwo by B Band\n')):
        (root / name).write_text(text, encoding='utf-8')
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(str(root / name))])
        before = len(opened)
        app.sendEvent(window, QDragEnterEvent(QPoint(50, 50), Qt.DropAction.CopyAction, mime,
                                              Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))
        app.sendEvent(window, QDropEvent(QPointF(50, 50), Qt.DropAction.MoveAction | Qt.DropAction.CopyAction, mime,
                                         Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))
        assert len(opened) == before, 'dialog opened inside the drop'
        deadline = time.time() + 5
        while len(opened) == before and time.time() < deadline:
            app.processEvents()
    module.ImportDialog.exec, module.ListDialog.exec = executes
    assert opened == [('ImportDialog', 'duz', True), ('ListDialog', 'tiresiz', True)], opened
    # This worker never runs, like one that is busy or stopped: lists must appear all the same.
    names = [j['name'] for j in store.rows('SELECT name FROM jobs ORDER BY created')]
    assert names[-2:] == ['duz', 'tiresiz'] and not commands(worker), names
    assert window.jobs.currentRow() == window.jobs.count() - 1 and window.job_title.text() == 'tiresiz'
    for i in range(40):
        store.db.execute('INSERT INTO jobs(id,name,folder,source,mode,status,created,layout) VALUES(?,?,?,?,?,?,?,?)',
                         (f'many{i}', f'Liste {i}', f'f{i}', '', 'fast', 'paused', time.time(), ''))
    store.db.commit()
    window.receive(store.snapshot())
    app.processEvents()
    window.jobs.verticalScrollBar().setValue(0)
    stale = store.snapshot()
    window.add_playlist({'source': str(root / 'duz.txt'), 'layout': 'artist_title', 'name': 'En yeni'})
    app.processEvents()
    bar = window.jobs.verticalScrollBar()
    assert bar.maximum() > 10 and bar.value() == bar.maximum(), 'new playlist is not scrolled into view'
    assert window.job_title.text() == 'En yeni'
    window.receive(stale)
    assert window.job_title.text() == 'En yeni', 'an older snapshot removed the new playlist'
    window.toggle_button.click()
    assert store.one("SELECT status FROM jobs WHERE name='En yeni'")['status'] == 'active'
    assert window.toggle_button.text() == 'Duraklat' and not commands(worker)
    # Shift-select several playlists and pause / start them together
    from PySide6.QtTest import QTest
    store.execute("UPDATE jobs SET status='active' WHERE id LIKE 'many%'")
    window.receive(store.snapshot())
    window.jobs.scrollToTop()
    rows = [i for i in range(window.jobs.count()) if str(window.jobs.item(i).data(Qt.ItemDataRole.UserRole)).startswith('many')][:4]

    def click(row, modifier=Qt.KeyboardModifier.NoModifier, button=Qt.MouseButton.LeftButton):
        QTest.mouseClick(window.jobs.viewport(), button, modifier, window.jobs.visualItemRect(window.jobs.item(row)).center())

    click(rows[0])
    click(rows[3], Qt.KeyboardModifier.ShiftModifier)
    click(rows[1], button=Qt.MouseButton.RightButton)
    window.receive(store.snapshot())
    assert len(window.jobs.selectedItems()) == 4, 'selection lost'
    window.receive(dict(store.snapshot(), jobs=store.snapshot()['jobs'] + [dict(store.snapshot()['jobs'][0], id='extra')]))
    assert len(window.jobs.selectedItems()) == 4, 'selection lost when a playlist was added'
    window.receive(store.snapshot())
    menu = window.context_menu()
    assert [(a.text(), a.isEnabled()) for a in menu.actions()] == [('Seçilenleri duraklat (4)', True), ('Seçilenleri başlat (0)', False)]
    menu.actions()[0].trigger()
    assert store.one("SELECT COUNT(*) n FROM jobs WHERE id LIKE 'many%' AND status='paused'")['n'] == 4
    assert store.one("SELECT COUNT(*) n FROM jobs WHERE id LIKE 'many%' AND status='active'")['n'] == 36
    window.context_menu().actions()[1].trigger()
    assert store.one("SELECT COUNT(*) n FROM jobs WHERE id LIKE 'many%' AND status='active'")['n'] == 40
    click(rows[2])
    assert window.context_menu().actions()[0].text() == 'Duraklat' and len(window.context_menu().actions()) > 5
    for row in store.rows('SELECT id FROM jobs WHERE id!=?', (job,)):
        store.remove_job(row['id'])
    window.job_id = job
    window.receive(store.snapshot())
    assert window.job_id == job

    # A click is visible at once, before the worker has done anything
    window.table.selectRow(2)
    app.processEvents()
    window.detail.choice('skip_track')
    assert window.table.item(2, 0).text() == '⏳ Atlanıyor…' and 'Atlanıyor' in window.detail.status.text()
    assert not window.detail.skip.isEnabled() and window.footer.text().startswith('⏳ 1 işleminiz sırada')
    window.action('retry')
    assert '⏳ Yeniden arama' in window.jobs.item(0).text() and not window.retry_button.isEnabled()
    window.receive(store.snapshot())                    # a refresh in between must not hide it
    assert window.table.item(2, 0).text() == '⏳ Atlanıyor…'
    assert [a for a, _ in commands(worker)] == ['skip_track', 'retry']
    worker.handled.emit()
    worker.handled.emit()
    window.receive(store.snapshot())
    assert window.table.item(2, 0).text() == 'Seçim bekliyor' and not window.pending and window.detail.skip.isEnabled()
    window.toggle_button.click()
    assert window.table.item(3, 0).text() == 'Bulunamadı · duraklatıldı'
    window.toggle_button.click()
    assert window.table.item(3, 0).text().startswith('Bulunamadı · 1 sa')
    window.detail.show_track(None)
    window.table.clearSelection()

    # A newer release is offered; hidden windows ask when they are opened, skipped versions stay quiet
    offers = []
    offer = Window.offer_update
    Window.offer_update = lambda self: offers.append(self.update_ready)
    newer = {'version': '99.0.0', 'url': 'x', 'sha256': '', 'size': 1, 'page': ''}
    window.update_found(newer, False)
    window.preferences.setValue('skipped_update', '99.0.0')
    window.update_found(newer, False)
    assert offers == [newer]
    window.update_found(newer, True)
    assert len(offers) == 2
    window.preferences.remove('skipped_update')
    window.update_ready = None
    Window.offer_update = offer

    # The guide: search, links and both themes
    window.guide_button.click()
    assert window.guide.isVisible() and 'İlk listeni indir' in window.guide.text.toPlainText()
    app.processEvents()
    window.guide.grab().save(str(HERE / 'guide-preview.png'))
    window.guide.query.setText('modem')
    assert 'WAN IP' in window.guide.text.toPlainText()
    window.guide.query.setText('zzzz')
    assert 'rehber yok' in window.guide.text.toPlainText()
    window.guide.follow(QUrl('guide:secim'))
    assert window.guide.query.text() == '' and 'Bunu indir' in window.guide.text.toPlainText()
    # The tour starts from the guide, lights the real parts and leaves the window usable
    window.guide.tour_requested.emit()
    assert window.tour is not None and window.tour.title.text().startswith('Soulseek Playlists') and not window.tour.light().isValid()
    for step in range(1, len(window.tour.steps)):
        window.tour.next.click()
        app.processEvents()
        assert window.tour.light().isValid(), window.tour.title.text()
        assert window.tour.rect().contains(window.tour.card.geometry()), window.tour.title.text()
        if step == 4:
            window.grab().save(str(HERE / 'tour-preview.png'))
    window.tour.next.click()
    app.processEvents()
    assert window.tour is None and window.preferences.value('tour_seen', False, type=bool)
    window.start_tour()
    window.tour.skip.click()
    assert window.tour is None
    window.toggle_theme()
    window.open_guide('durum')
    app.processEvents()
    window.guide.grab().save(str(HERE / 'guide-dark-preview.png'))
    window.guide.close()
    window.toggle_theme()
    app.processEvents()

    # Filter chip → only the track that needs a decision
    window.set_filter('attention')
    assert window.table.rowCount() == 1
    window.table.selectRow(0)
    app.processEvents()
    detail = window.detail
    assert detail.title.text() == 'Tim Deluxe — JAS - Club Mix'
    assert detail.table.rowCount() == 2
    dub = next(i for i in range(2) if 'Dub' in detail.table.item(i, 0).text())
    assert '(Dub)</b>' in detail.table.item(dub, 0).data(256)
    assert '#d9534f' not in detail.table.item(1 - dub, 0).data(256)
    detail.table.selectRow(dub)
    assert detail.download.isEnabled()
    detail.approve()
    assert commands(worker) == [('approve', {'track': tracks[2]['id'], 'candidate': 'cand0'})]
    detail.query.setText('Tim Deluxe JAS club')
    detail.manual_search()
    detail.choice('defer_track')
    assert [c[0] for c in commands(worker)] == ['manual_search', 'defer_track']
    engine = Engine(store, {'slskd_url': 'http://localhost:5030'}, api=object())
    engine.command('defer_track', tracks[2]['id'])
    window.receive(store.snapshot())
    app.processEvents()
    assert detail.restore.isVisible() and not detail.skip.isVisible()
    window.set_filter('suspicious')
    assert window.table.rowCount() == 1 and window.chips['suspicious'].text() == 'Şüpheli kalite 1'
    window.table.selectRow(0)
    app.processEvents()
    assert detail.better.isVisible()
    detail.better.click()
    assert commands(worker) == [('upgrade_track', tracks[0]['id'])]
    window.set_filter('all')
    window.table.selectRow(2)
    app.processEvents()
    window.grab().save(str(HERE / 'gui-preview.png'))

    window.toggle_theme()
    app.processEvents()
    assert window.dark
    window.grab().save(str(HERE / 'gui-dark-preview.png'))
    reopened = Window(root)
    assert reopened.dark
    reopened.quitting = True
    reopened.close()
    window.toggle_theme()

    window.open_logs()
    assert 'Tim Deluxe JAS' in window.logs.toPlainText()
    window.log_dialog.hide()
    assert 'JAS' in window.latest_event.text()

    dialog = ImportDialog(source, window)
    assert dialog.ok.isEnabled() and dialog.preview.rowCount() == 4
    assert dialog.payload()['mode'] == 'fast' and dialog.payload()['name'] == 'Akşam Seti'
    csv_source = root / 'spotify.csv'
    csv_source.write_text('Track Name,Artist Name(s),Duration (ms)\nDon\'t Stop,Prospa,185000\n', encoding='utf-8')
    dialog = ImportDialog(csv_source, window)
    assert dialog.ok.isEnabled() and dialog.preview.item(0, 2).text() == '3:05'
    assert dialog.payload()['layout'] == 'csv'
    # Screenshot import: editable preview from OCR lines (stubbed, then real Windows OCR).
    def wait(dialog):
        deadline = time.time() + 60
        while dialog.thread.isRunning() and time.time() < deadline:
            app.processEvents()
            time.sleep(0.05)
        app.processEvents()

    image = QImage(900, 160, QImage.Format.Format_RGB32)
    image.fill(QColor('#1e1e1e'))
    painter = QPainter(image)
    painter.setPen(QColor('#e6e6e6'))
    painter.setFont(QFont('Segoe UI', 13))
    for row, text in enumerate(['00:00:00 Disco Party Baby (Original Mix) by Vampire Sex',
                                '00:03:12 Tell Me by Marius Acke', '00:06:20 Be Real by Kolter']):
        painter.drawText(12, 40 + row * 40, text)
    painter.end()
    dialog = OcrDialog(image, window, recognize=lambda img: ['00:00:00 Tell Me by Marius Acke', '01', 'Kolter - Be Real'])
    wait(dialog)
    assert dialog.lines() == ['Marius Acke - Tell Me', 'Kolter - Be Real'] and dialog.ok.isEnabled()
    dialog.text.setPlainText('Marius Acke - Tell Me\nBe Real Kolter')
    assert not dialog.ok.isEnabled() and 'ayırıcısı olmayan satır: 2' in dialog.summary.text()
    dialog.reject()
    # Pasted text with timestamps, invisible characters and mixed column order.
    pasted = ('0:00 Tresor (Extended Mix) - Magic Flowers, Beni Hana\n3:58 Devotion - Lance Savali\n'
              '14:25 \u2060Chave (Original Mix) - Lance Savali\n23:03 Hackney 2001 - Red Room\n')
    listed = ListDialog(parent=window, text=pasted)
    assert listed.lines()[0] == 'Magic Flowers, Beni Hana - Tresor (Extended Mix)'
    assert listed.lines()[2] == 'Lance Savali - Chave (Original Mix)' and listed.guessed == [4]
    assert len(listed.text.extraSelections()) == 1 and listed.ok.isEnabled()
    assert 'tahmin' in listed.summary.text()
    cursor = listed.text.textCursor()
    cursor.movePosition(cursor.MoveOperation.End)
    listed.text.setTextCursor(cursor)
    flipped = swap_line(listed.lines()[3])
    listed.swap_selected()
    assert listed.lines()[3] == flipped and listed.guessed == [] and not listed.text.extraSelections()
    listed.grab().save(str(HERE / 'list-preview.png'))
    listed.reject()
    empty = ListDialog(parent=window)
    empty.text.setPlainText('1. Prospa – Don’t Stop\nJ cole-G.O.M.D (NOG REMIX)')
    empty.tidy()
    assert empty.lines() == ["Prospa - Don't Stop", 'J cole - G.O.M.D (NOG REMIX)']
    empty.reject()
    if os.name == 'nt':
        real = OcrDialog(image, window)
        wait(real)
        assert real.lines() == ['Vampire Sex - Disco Party Baby (Original Mix)', 'Marius Acke - Tell Me',
                                'Kolter - Be Real'], real.lines()
        real.grab().save(str(HERE / 'ocr-preview.png'))
        real.reject()
    # English interface: same data, translated widgets.
    from i18n import set_language
    from app_setup import SetupDialog, load_settings
    set_language('en')
    english = Window(root, worker)
    english.receive(store.snapshot())
    english.show()
    app.processEvents()
    assert english.chips['all'].text() == 'All 4' and english.toggle_button.text() == 'Pause'
    assert english.table.horizontalHeaderItem(0).text() == 'Status'
    english.set_filter('all')
    english.table.selectRow(2)
    app.processEvents()
    assert english.detail.download.text() == 'Download this'
    english.grab().save(str(HERE / 'gui-en-preview.png'))
    settings = SetupDialog(root, load_settings(root))
    settings.show()
    app.processEvents()
    settings.grab().save(str(HERE / 'settings-en-preview.png'))
    settings.close()
    english.quitting = True
    english.close()
    set_language('tr')
    window.quitting = True
    window.close()
    store.db.close()
print('GUI smoke passed: chips, details panel, candidates, manual search, choices, import (TXT/CSV), themes.')
