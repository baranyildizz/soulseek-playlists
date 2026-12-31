"""Texts of the in-app guide, in both interface languages.

SECTION lines start with "# ", guides with "## id | title | extra search words". Inside a guide:
"1. " numbered and "- " dotted lists, **bold**, and [[id]] as a link to another guide.
"""

TR = '''
# Başlarken
## ilk | İlk listeni indir | başlangıç nasıl kullanılır yeni
1. Bir metin dosyasına her satıra bir parça yaz: **Sanatçı - Şarkı**. Tirenin iki yanında boşluk olsun.
2. Dosyayı pencereye sürükle.
3. Açılan pencerede **Playlist oluştur**'a bas. Liste soldaki menünün sonuna eklenir ve seçilir.
4. Sağ üstteki **Başlat**'a bas. Yeni listeler sen başlatana kadar bekler.

İlk denemede 1–3 parçalık kısa bir liste kullan. Başka ekleme yolları: [[ekle]].
## ekle | Liste eklemenin yolları | txt csv spotify exportify yapıştır ctrl+v ekran görüntüsü resim youtube
- **Dosya:** TXT veya CSV'yi pencereye bırak ya da **+ Ekle**'yi kullan.
- **Yapıştır:** listeyi kopyala, pencerede **Ctrl+V** yap. Zaman damgaları ve numaralar temizlenir.
- **Ekran görüntüsü:** resmi kopyalayıp **Ctrl+V** yap. Yazılar okunur, sen düzeltip onaylarsın.
- **Spotify:** listeni Exportify ile CSV olarak al. Süreler de geldiği için kısa sürümler elenir.

Sarı satırlarda sanatçı ile şarkının sırası tahmindir. Yanlışsa satıra tıklayıp **⇄ Sanatçı / Şarkı**'ya bas.

# Listeler
## coklu | Birden fazla listeyi durdur veya başlat | shift ctrl çoklu seçim toplu duraklat
1. Soldaki menüde ilk listeye tıkla.
2. **Shift** ile sonuncusuna tıkla ya da **Ctrl** ile tek tek seç.
3. Sağ tıkla, **Seçilenleri duraklat** veya **Seçilenleri başlat**'ı seç.

Duraklatılan listede yeni arama yapılmaz, başlamış indirmeler tamamlanır.
## klasor | İnen dosyalar nerede? | klasör m3u8 rapor rekordbox xml dj
- Listeye sağ tıkla, **Klasörü aç**'ı seç. Her listenin kendi klasörü vardır.
- Klasörde müzikler, **.m3u8** çalma listesi, **rapor.csv** ve rekordbox için **XML** bulunur.
- Listedeki sıra, dosyanın parça numarası etiketine yazılır.

**Listeden kaldır** yalnızca uygulamadaki kaydı siler, inen dosyalar yerinde kalır.
## hizli | Yeni liste neden hemen inmiyor? | yavaş bekliyor sırada
- Aynı anda birkaç arama yapılır. Hiç aranmamış parçalar önce gelir, yine de uzun liste zaman alır.
- Bazen Soulseek bir süre hiç sonuç vermez. Uygulama ara verip parçaları yeniden arar.
- Dosyayı veren kişi seni sırada bekletebilir ya da çevrimdışı olabilir. Başka kaynak denenir.

Uygulamayı açık bırakman yeterli. Durumların anlamı: [[durum]].

# Parçalar
## durum | Durumlar ne demek? | bekliyor kuyruk bulunamadı duraklatıldı ⏳
- **Sırada:** aranmayı bekliyor.
- **Aranıyor:** şu an Soulseek'te aranıyor.
- **Kaynak bulundu:** indirme için yer bekliyor.
- **Peer kuyruğunda:** dosyayı veren kişi seni sıraya aldı.
- **İniyor:** yüzdesiyle birlikte görünür.
- **Seçim bekliyor:** yalnızca benzer sürümler bulundu, karar senin: [[secim]].
- **Yeni kaynak aranacak:** denenen kaynaklar olmadı, yazan süre sonra yeniden aranır.
- **Bulunamadı:** şimdilik yok, giderek uzayan aralıklarla yeniden aranır: [[yok]].
- **⏳** tıkladığın işlemin alındığını ve sırada olduğunu gösterir.
## secim | "Seçim bekliyor" parçaları | onay remix edit m4a düşük kalite aday bunu indir
1. Üstteki **Seçim bekliyor** düğmesine bas, yalnızca bu parçalar kalsın.
2. Bir parçaya tıkla. Sağda bulunan dosyalar çıkar, farklı olan sözcükler renklidir.
3. Uygun olanı seçip **Bunu indir**'e bas.

Hiçbiri olmuyorsa **Atla**, sonra bakacaksan **Sonraya bırak**. İkisini de **Geri al** ile çevirebilirsin.
Farklı remix, M4A ve düşük kaliteli MP3 sana sorulmadan inmez.
## yok | Parça bulunamıyorsa | bulunamadı elle arama adı düzelt
1. Parçaya tıkla, sağda adını kontrol et. Sanatçı ile şarkı yer değiştirmiş ya da ad kesilmiş olabilir.
2. **Adı düzelt…** ile düzelt, parça yeniden aranır.
3. Olmazsa sağdaki arama kutusuna daha kısa bir şey yazıp **Ara**'ya bas.

Bir listedeki bütün eksikleri hemen yeniden aramak için **Tekrar ara**'yı kullan.
Edit, mashup ve az bilinen parçalar Soulseek'te hiç olmayabilir.
## kalite | Şüpheli kalite ve daha iyisi | sahte flac spektrum khz ffmpeg bitrate
Kalite sütununda **şüpheli** yazan dosya, düşük kaliteli bir MP3'ten çevrilmiş olabilir.

1. Parçaya tıkla, **Daha iyisini bul**'a bas. Yenisi bulunana kadar eski dosya yerinde kalır.
2. Bütün liste için sağ tıkla, **Şüpheli dosyalar için daha iyisini bul**'u seç.

Bu kontrol için bilgisayarda **ffmpeg** kurulu olmalıdır.

# Sorun çıkarsa
## baglanti | Bağlantı sorunları | port modem cgnat bağlanılamadı ip yönlendirme
Üst satırda **Soulseek bağlı** yazıyorsa temel bağlantı tamamdır.

"Kaynağa bağlanılamadı" sık çıkıyorsa dışarıdan gelen bağlantılar sana ulaşmıyor olabilir:

1. Modemde slskd'nin giriş portunu (Ayarlar'da yazar) bu bilgisayara yönlendir, **TCP** seç.
2. Modemin WAN IP'si **100.64–100.127** ile başlıyorsa yönlendirme işe yaramaz. İnternet sağlayıcından "CGNAT'tan çıkmak, genel IP almak" iste.

Yönlendirme olmadan da indirme olur, yalnızca bazı kişilere ulaşılamaz.
## ret | Kullanıcılar neden reddediyor? | rejected banned paylaşım too many files
- **Hiç paylaşımın yoksa** birçok kişi dosya vermez. slskd'de bir klasör paylaşabilirsin. O klasördeki her dosyayı herkes görebilir.
- **Çok istek** gönderilirse "Too many files" denir. Uygulama bir kişiye aynı anda en fazla 5 istek açar ve ret gelince ara verir.
- **Engelleyen** kişi 30 gün denenmez.
## durdu | Uygulama durduysa | takıldı çalışmıyor hata log günlük kapat
- Pencereyi kapatmak uygulamayı kapatmaz, saatin yanına küçültür. Tam kapatmak için oradaki simgeye sağ tıklayıp **Tamamen çık**'ı seç.
- Üstte **⚠ Arka plan yanıt vermiyor** yazarsa uygulamayı tamamen kapatıp yeniden aç. İşler kaldığı yerden sürer.
- Neler yaptığını sağ alttaki **Günlük**'te görürsün. Beklenmedik hatalar veri klasöründeki **logs/app-error.log** dosyasına yazılır.

# Uygulama
## guncelle | Güncelleme | yeni sürüm github
Uygulama her açılışta yeni sürüme bakar ve kurmadan önce sorar. Ayarların ve listelerin korunur.

Hemen bakmak için saatin yanındaki simgeye sağ tıkla, **Güncellemeleri denetle**'yi seç. Kapatmak istersen **Ayarlar**'da seçeneği var.
## kisayol | Kısayollar | klavye tuş
- **Ctrl+V:** kopyalanan listeyi veya ekran görüntüsünü ekle
- **Boşluk:** seçili parçayı dinle
- **Çift tıklama:** inmiş parçayı dinle
- **Shift / Ctrl + tıklama:** birden fazla liste seç
- **F1:** bu rehber
'''

EN = '''
# Getting started
## ilk | Download your first list | start how to new
1. Write one track per line in a text file: **Artist - Title**. Put a space on both sides of the dash.
2. Drag the file onto the window.
3. Press **Playlist oluştur** in the window that opens. The list is added at the end of the menu and selected.
4. Press **Başlat** at the top right. New lists wait until you start them.

Use a short list of 1–3 tracks first. Other ways to add lists: [[ekle]].
## ekle | Ways to add a list | txt csv spotify exportify paste ctrl+v screenshot picture youtube
- **File:** drop a TXT or CSV on the window, or use **+ Ekle**.
- **Paste:** copy a list and press **Ctrl+V** in the window. Timestamps and numbers are removed.
- **Screenshot:** copy the picture and press **Ctrl+V**. The text is read; you correct and confirm it.
- **Spotify:** export your playlist as CSV with Exportify. It includes lengths, so short versions are left out.

On yellow lines the order of artist and title is a guess. If it is wrong, click the line and press **⇄ Sanatçı / Şarkı**.

# Playlists
## coklu | Pause or start several lists | shift ctrl multi select
1. Click the first list in the menu.
2. Click the last one with **Shift**, or pick single ones with **Ctrl**.
3. Right-click and choose to pause or start the selected lists.

A paused list is not searched; downloads that have begun are finished.
## klasor | Where are my files? | folder m3u8 report rekordbox xml dj
- Right-click a list and choose **Klasörü aç**. Every list has its own folder.
- It holds the music, an **.m3u8** playlist, **rapor.csv** and an **XML** file for rekordbox.
- The list order is written to the track number tag.

**Listeden kaldır…** only removes the entry in the app; the files stay.
## hizli | Why does a new list not download at once? | slow waiting queue
- A few searches run at a time. Tracks never searched before come first, but a long list takes time.
- Sometimes Soulseek returns nothing for a while. The app pauses and searches those tracks again.
- The other user may keep you in a queue or be offline. Another source is tried.

Just leave the app open. What the states mean: [[durum]].

# Tracks
## durum | What do the states mean? | waiting queue not found paused ⏳
- **Sırada:** waiting to be searched.
- **Aranıyor…:** being searched on Soulseek now.
- **Kaynak bulundu:** waiting for a download slot.
- **Peer kuyruğunda:** the other user has put you in a queue.
- **Downloading:** shown with its percentage.
- **Seçim bekliyor:** only similar versions were found, you decide: [[secim]].
- **Yeni kaynak aranacak:** the sources tried did not work; searched again after the time shown.
- **Bulunamadı:** nothing yet; searched again at growing intervals: [[yok]].
- **⏳** shows that your click was received and is waiting its turn.
## secim | Tracks that need your choice | approve remix edit m4a low quality candidate download this
1. Press the **Seçim bekliyor** button at the top to see only these tracks.
2. Click a track. The files found appear on the right; words that differ are coloured.
3. Select a suitable one and press **Bunu indir**.

If none fits, press **Atla**; to decide later, **Sonraya bırak**. **Geri al** undoes both.
Other remixes, M4A and low-quality MP3 are never downloaded without asking you.
## yok | When a track is not found | manual search fix name
1. Click the track and check its name on the right. Artist and title may be swapped, or the name cut off.
2. Correct it with **Adı düzelt…**; the track is searched again.
3. If that fails, type something shorter in the search box on the right and press **Ara**.

To search all missing tracks of a list again now, use **Tekrar ara**.
Edits, mashups and little-known tracks may not be on Soulseek at all.
## kalite | Suspect quality and better files | fake flac spectrum khz ffmpeg bitrate
A file marked **suspect** in the quality column may have been converted from a low-quality MP3.

1. Click the track and press **Daha iyisini bul**. The old file stays until a better one is found.
2. For the whole list, right-click it and choose to find better files for the suspect ones.

This check needs **ffmpeg** on the computer.

# Problems
## baglanti | Connection problems | port router cgnat could not connect ip forwarding
If the top line says **Soulseek connected**, the basic connection works.

If "Could not connect to the source" appears often, incoming connections may not reach you:

1. On your router, forward slskd's listening port (shown in Settings) to this computer, protocol **TCP**.
2. If the router's WAN IP starts with **100.64–100.127**, forwarding has no effect. Ask your provider for a public IP address (no CGNAT).

Downloads also work without forwarding; only some users cannot be reached.
## ret | Why do users refuse? | rejected banned share too many files
- **If you share nothing,** many people will not send files. You can share a folder in slskd. Everyone can see every file in it.
- **Too many requests** are answered with "Too many files". The app opens at most 5 requests per user and pauses after a refusal.
- Someone who **bans** you is not asked again for 30 days.
## durdu | If the app stops | stuck not working error log close
- Closing the window does not quit the app; it moves next to the clock. To quit, right-click the icon there and choose **Tamamen çık**.
- If the top line shows **⚠** and says the background does not respond, quit and reopen the app. It continues where it stopped.
- See what it is doing under **Günlük** at the bottom right. Unexpected errors are written to **logs/app-error.log** in the data folder.

# The app
## guncelle | Updates | new version github
The app looks for a new version at every start and asks before installing. Settings and lists are kept.

To check now, right-click the icon next to the clock and choose **Güncellemeleri denetle**. You can turn the check off in **Ayarlar**.
## kisayol | Shortcuts | keyboard keys
- **Ctrl+V:** add the copied list or screenshot
- **Space:** play the selected track
- **Double-click:** play a finished track
- **Shift / Ctrl + click:** select several lists
- **F1:** this guide
'''
