# EDM geliştirme planı · v0.1 canlı kabulü ve v0.2

7 Aralık 2026 · Önerilen yol haritası · İncelenen sürüm `0.1.0rc1` · [Kaynak sürüm](https://github.com/smitelagwar/EDM/tree/92d52fc1a38a41160814cac9739ea9cf950b038d)

**Hedef** Windows uygulamasında “Alan aracını seç, çizimi yap ve sonucu kontrol et” gibi bir işi, pencere taşındığında veya görünüm değiştiğinde de doğru tamamlayabilmek. Öncelik sırası canlı kabul, hedefi bulma, eylemin sonucunu doğrulama ve ölçülen darboğazları giderme.

## Başlangıç durumu

- Yerel HEAD ile GitHub `main` aynı commit’te. Eski planın 27 görevi tamamlanmış. Mevcut sürüm ekran yakalama, yakınlaştırma, UI Automation (UIA), Türkçe OCR, çizim ve sıralı eylemleri içeriyor. [İlk sürüm raporu](FINAL-REPORT.md)
- 7 Aralık’ta birim ve entegrasyon paketindeki 222 test geçti. `edm doctor` bu makinede Windows 10, 2560×1440 tek monitör, %100 ölçek, Türkçe OCR ve etkileşimli kullanıcı masaüstü bildirdi. Bu incelemede canlı fare/klavye senaryoları çalıştırılmadı. Önceki raporda L ve M senaryoları bekliyor. [Kabul matrisi](02-TEST-VE-KABUL.md)
- Canlı kabul betiği etkileşimsiz oturumu önceden tespit ediyor. Testler başladıktan sonra raporun genel sonucunu yalnızca pytest çıkış kodundan üretiyor. Koşu sırasında atlanan veya listeden düşen zorunlu bir senaryo bu yolla gözden kaçabilir. [Mevcut kabul betiği](../../scripts/run-live-acceptance.ps1)

## 1. Canlı kabulü güvenilir hale getir

**İlk teslim** L senaryolarını test kimlikleriyle eşleyen küçük bir liste ve bu listeyi pytest’in yapılandırılmış çıktısıyla karşılaştıran rapor. Başarı, hata, atlama ve eksik senaryo ayrı görünsün. Aynı günün iki koşusu birbirini ezmesin. M1–M8 gerçek uygulama denemeleri kendi kanıt ve ortam bilgileriyle ayrı raporlansın.

**Kabul** Bir zorunlu senaryoyu atlayan ve bir senaryoyu hiç toplamayan iki test koşusunda genel durum “eksik” çıkmalı. Tüm zorunlu L senaryoları gerçek kullanıcı masaüstünde geçince mevcut T6.3 kuralına göre v0.1.0 kararı verilebilir. %125/%150 DPI ve ikinci ekran gibi koşullar yalnızca gerçekten denenen donanım için kaydedilmeli. Canlı koşular aynı masaüstünde sırayla yapılmalı. [Mevcut sürüm kuralı](01-UYGULAMA-PLANI.md)

## 2. Küçük ve benzer görünen hedefleri bul

**Teslim** Mevcut UIA, OCR ve yakınlaştırmayı tek bir hedef arama işleminde birleştir. Önce hedef pencereyi ve araç çubuğu gibi bölgeyi sınırla. UIA adı ve rolüyle ara, ardından bölgesel OCR ve yakınlaştırmayı kullan. Sonuç her aday için gözlem kimliği, konum ve eşleşme gerekçesi taşısın. Birden fazla eşdeğer adayda istemci adayları görebilsin. Etiketsiz CAD ikonları için yerel görsel eşleştirmeyi yalnızca ilk üç yöntemle kaçırılan örneklerde dene.

**Kabul** En az 30 etiketli hedef içeren yerel bir doğrulama kümesi hazırla. Türkçe metin, yinelenen düğme adı, etiketsiz ribbon ikonu ve ekranda bulunmayan hedef örnekleri olsun. Başlangıç hedefi, tekil ve görünür hedeflerde en az %90 doğru ilk aday ve belirsiz ya da bulunmayan hedeflerde sıfır otomatik tıklama. Sonucu mevcut tek yöntemli aramayla aynı örneklerde karşılaştır.

## 3. Eylemin sonucunu doğrula

**Teslim** Mevcut `run_sequence` ve `wait_for` üzerine isteğe bağlı adım-sonu koşulları ekle. Örneğin bir düğmeden sonra beklenen diyalog açılmalı, bir alana yazdıktan sonra değer geri okunabilmeli. Yanıt, tamamlanan son adımı ve gözlenen sonucu içersin. Pencere taşınırsa yeni gözlem al. Sonucu belirsiz bir yazma, çizme veya kaydetme eylemini yeniden göndermeden önce uygulamanın durumunu oku.

**Kabul** Test uygulamasında geciken diyalog, taşınan pencere ve eylemden hemen sonra oluşan zaman aşımı senaryolarını onar kez çalıştır. Yinelenen metin veya çift çizgi sayısı sıfır olmalı. İptalden sonra basılı tuş veya fare düğmesi kalmamalı. Eski CLI/MCP çağrıları yeni alanlar verilmeden aynı testleri geçmeli.

## 4. Kullanıcının işinde uçtan uca ölç

| Pilot | İş | Bağımsız başarı kanıtı |
| --- | --- | --- |
| AutoCAD veya AutoCAD LT | Boş test çiziminde iki bilinen nokta arasında çizgi çiz, kaydet ve yeniden aç. | Yeniden açılan dosyada tek çizgi bulunur. Uç noktalar, çizim biriminde önceden belirlenen tolerans içindedir. |
| ideCAD | Örnek projenin kopyasında bir aks oluştur, kaydet ve yeniden aç. | Yeniden açılan projede aksın adı, konumu ve sayısı beklenen değerlerle eşleşir. |
| Standart Windows diyaloğu | Türkçe karakter içeren bir geçici dosyayı adıyla seç ve aç. | Açılan dosyanın yolu ve içeriği beklenen geçici dosyayla eşleşir. |

Her pilotu sabit başlangıç dosyasından, önce bugünkü sürümle sonra aday sürümle beşer kez çalıştır. Görev başarısını, yanlış hedef sayısını, kullanıcı müdahalesini, süreyi ve gönderilen görsel baytını kaydet. **Önerilen v0.2 kabulü** üç pilotun da beş koşuda tamamlanması, yanlış hedefe işlem yapılmaması ve sonuçların kayıttan yeniden denetlenebilmesi. Eksik lisans, uygulama veya ekran düzeni varsa ilgili satır beklemede kalır.

## 5. Performans yatırımlarını ölçüme bağla

Ekran yakalama, kırpma, kodlama, OCR ve istemciye aktarım sürelerini ayrı ölç. Sabit görevleri aynı makinede en az 30 kez çalıştırıp ortanca ve 95. yüzdelik süreyi, görsel boyutunu ve hedef bulma doğruluğunu kaydet. Önce değişen bölgeyi göndermeyi ve gereksiz tam ekran karelerini azaltmayı dene. Yakalama baskın kalırsa DXGI için küçük bir prototip aç. Önerilen benimseme eşiği, aynı doğruluk ve canlı kabul sonuçlarıyla hedef işte 95. yüzdelik sürenin en az %20 azalmasıdır. [Mevcut performans ve ürün fikirleri](IDEAS.md)

## Teslim sırası ve ilk iş

1. İlk değişiklik kabul raporlayıcısı ve atlama/eksik senaryo regresyon testleri olsun. Ardından etkileşimli masaüstünde L matrisinin başlangıç raporunu üret.
2. Hedef arama ile adım-sonu doğrulaması ortak gözlem ve hata yanıtı biçimini paylaşsın. İkisini ayrı değişiklikler halinde geliştir ve aynı pilotlarla birlikte sınayarak yayıma hazırla.
3. İlk pilot koşularını geliştirmeden önce al. Son karşılaştırmadan sonra v0.2 kapsamına girecek performans değişikliklerini seç. Sistem tepsisi ve kullanıcının gösterdiği akışı yeniden oynatma fikirlerini pilotlarda karşılaşılan müdahale nedenlerine göre yeniden sırala.

Yüzdeler ve tekrar sayıları önerilen kabul eşikleridir. Gerçekleşen ölçümler her koşunun sürümü, ortamı ve tarihiyle ayrıca kaydedilir.
