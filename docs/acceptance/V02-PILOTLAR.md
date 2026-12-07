# EDM v0.2 pilot protokolü

Pilot dosyalarını ve ölçüm çıktılarını geçici çalışma klasöründe sakla. Başlangıç sürümünde ve aday sürümde aynı uygulama sürümünü, başlangıç dosyasını ve ekran düzenini kullan. Sürüm commit’ini, DPI’ı, çözünürlüğü ve pencere dilini sonuçla birlikte kaydet. Masaüstü denemelerini sırayla yürüt.

## Windows dosya açma diyaloğu

`scripts/edm_pilot.py dialog` gerçek Windows dosya açma diyaloğunda Türkçe dosya adını EDM ile yazar ve dosyayı seçer. Her koşuda hedef dosya ve benzer adlı bir yanıltıcı dosya oluşturulur. Bağımsız çocuk süreç seçilen yolun beklenen dosyaya çözümlenip çözümlenmediğini ve içeriğin SHA-256 özetini kaydeder. Başlangıç modu doğrudan Enter gönderir. `--candidate` modu Enter sonrasında diyaloğun kapanmasını da EDM ile doğrular.

```powershell
$pilotDir = New-Item -ItemType Directory -Path (
    Join-Path $env:TEMP ("edm-pilots-" + [guid]::NewGuid().ToString("N"))
)
uv run python scripts/edm_pilot.py dialog --out (Join-Path $pilotDir.FullName 'dialog-baseline.json')
uv run python scripts/edm_pilot.py dialog --candidate --out (Join-Path $pilotDir.FullName 'dialog-candidate.json')
```

Başlangıç ölçümü için aynı betiği `0.1.0rc1` checkout’unun Python ortamıyla çalıştır. Yanıltıcı dosyanın seçilmesi yanlış hedef, görünür odak doğrulanmadan işin durması başarısız koşu olarak kaydedilir. Kapanış ve hash birlikte başarılı olduğunda koşu geçer.

## Hedef arama ve aktarım ölçümü

```powershell
uv run python scripts/edm_pilot.py targets --out (Join-Path $pilotDir.FullName 'targets.json')
uv run python scripts/edm_pilot.py benchmark --out (Join-Path $pilotDir.FullName 'performance.json')
```

Hedef pilotu Türkçe adlı 24 tekil düğme, üç yinelenen düğme adı, üç bulunmayan hedef ve dört etiketsiz simge içerir. Hedeflerin gerçek konumunu pencereyi oluşturan süreç bildirir. Aday kutularının merkezini bu konumlarla karşılaştır. Hedefler sentetik bir araç panelini temsil eder. Ticari uygulama üzerindeki sonuçları AutoCAD ve ideCAD pilotlarından topla.

Performans pilotu 30 koşuda tam pencere ile hedef bölgeyi eşleştirir. Her koşuda yakalama, önizleme ölçekleme, OCR, görsel kodlama, yerel soket aktarımı ve toplam süre ölçülür. Aktarım ölçümüne Base64 JSON kodlaması ve yerel gönderim dahildir. Çıktı ortanca, 95. yüzdelik, görsel ve taşınan veri boyutu ile OCR doğruluğunu içerir. Adayın kullanılacağı gerçek istemci için MCP çağrısının tamamını ayrıca zamanla. DXGI kararını aynı hedef ve doğrulukla yapılan bu ölçümlere dayandır.

## AutoCAD LT çizgisi

1. Yeni ve boş bir model alanında başlayıp geçici bir DWG kullan. Eksen takımı Dünya UCS olsun. İki uç için `(100, 200, 0)` ve `(300, 450, 0)` beklenir.
2. EDM ile tek çizgiyi gir. Kaydet, kapat ve aynı dosyayı yeniden aç.
3. AutoCAD LT’de `QSELECT` ile LINE nesnelerini tüm model alanında say. Tek nesne için `LIST` çıktısında başlangıç ve bitişi doğrula. Uç sırası ters olabilir. Her koordinat için tolerans 0,01 çizim birimi.
4. Koşu başına seçilen nesne sayısını, iki ucu, geçen süreyi, EDM’nin döndürdüğü görsel baytlarını, yanlış hedefleri ve kullanıcı müdahalelerini kaydet. Beş başlangıç ve beş aday koşusunda yeni dosya oluştur.

## ideCAD aksı

1. Kaynağın kopyasını aç. Pilot katı, başlangıç aks envanterini, benzersiz pilot aks adını ve beklenen iki uç veya doğrultu ile konumu kaydet. Aksın toleransını model biriminde koşudan önce belirle.
2. EDM ile pilot aksı oluştur. Ayrı bir çıktı dosyasına kaydet, kapat ve ideCAD’de yeniden aç.
3. Yeniden açılan dosyanın aks özelliklerinden ve tam aks envanterinden adı, konumu ve toplam adet farkını kontrol et. İşlemden sonra pilot adı bir kez görünmeli ve toplam bir artmalı. Kaynak kopyanın hash’ini, çıktı yolunu ve ölçüm kanıtını kaydet.
4. Her koşuyu aynı başlangıç kopyasından başlat. Beş başlangıç ve beş aday koşusunda yanlış hedefler, müdahale, süre ve görsel baytlarını aynı biçimde ölç.

## Koşu kaydı

| Sürüm / commit | Uygulama / senaryo | Koşu | Sonuç | Bağımsız kanıt | Yanlış hedef | Müdahale | Süre (ms) | Görsel baytı |
| --- | --- | ---: | --- | --- | ---: | ---: | ---: | ---: |
| | | | | | | | | |

Lisans, model veya donanım engeli varsa gerçekleşen denemeyi ve engeli ayrı satırda kaydet.
