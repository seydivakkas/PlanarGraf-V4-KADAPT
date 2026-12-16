# Değişiklik Günlüğü (Changelog)

## [5.0.0] — Sürüm adayı (henüz yayımlanmadı)
- R01–R10: bütçe ve doğruluk, başlangıç portföyü, ortak Kuratowski hipergrafı, hitting set, conflict-guided delta, çoklu değişim, bölgesel ILP, maliyet duyarlı kontrolcü, global sınırlar ve artımlı blok kullanımı.
- R11: araştırma laboratuvarı, sabit deney ayarları, gerçek Chromium kabulü.
- R12: çoklu seed/bütçe, gerçek ağlar, ablation ve eşleştirilmiş istatistikler.
- R13: kısa bütçe başlangıç sırası düzeltmesi, API sürüm bilgisi, gerçek benchmark çıktı denetimi, PR üzerinde Windows EXE ve taşınabilir paket kabulü. Tam performans üstünlüğü iddiası yok.

## [4.1.0] — Dinamik Özel Hibrit Yöntemim
### Eklenenler
- **Dinamik `custom_hybrid` Motoru (`sunucu.py`, `kadapt.py`)**:
  - `kadapt.optimize` fonksiyonuna bağımsız planarlık doğrulamalı `warm_edges` sıcak başlangıç desteği eklendi.
  - 3 aşamalı kullanıcı tanımlı hibrit boru hattı eklendi: 1. Aşama başlangıç motoru (`delta`, `ldt`, `kadapt_fast`, `greedy`, `local`) → 2. Aşama seçilebilir iyileştirme operatörleri → 3. Aşama isteğe bağlı Global Blok ILP ve dinamik bütçe paylaşımı (`ilp_share`).
  - Her aşamanın kenar kazancı, süresi ve üst sınırı raporlanır; sonuç monoton olarak korunur.
- **✦ Hibrit Yöntemim Arayüzü (`index.html`)**:
  - Sol menüye `✦ Hibrit yöntemim` sekmesi ve yöntem seçiciye `✦ Özel Hibrit Yöntemim · dinamik` seçeneği eklendi.
  - Yöntem adlandırma, 3 hazır hibrit şablonu, bileşen onay kutuları, Sezgisel/ILP süre payı kaydırıcısı ve `localStorage` tabanlı kaydet/yükle/sil desteği eklendi.
  - Karşılaştırma tablosu ve Markdown/JSON deney raporu kullanıcının kendi hibrit yöntemini ve aşama dökümünü içerecek şekilde genişletildi.
- **Test ve CI**:
  - `tests/test_kadapt.py` içine `test_custom_hybrid_stages_and_presets` eklendi.
  - `.github/workflows/ci.yml` içine `PYTHONUTF8=1` (Windows UTF-8 düzeltmesi) ve `custom_hybrid` HTTP duman testi eklendi.

## [4.0.0] — PlanarGraf V4 (K-ADAPT)
### Eklenenler
- **K-ADAPT V4 Motoru (`kadapt.py`)**:
  - Çift bağlantılı bileşen (biconnected block) ayrıştırması.
  - Blok bazlı Kuratowski sertifika havuzu (Conflict Memory) ve engel ısı haritası (Conflict Heatmap).
  - Tam kenar kümesi planarlık önbelleği ve 128 blok kapasiteli artımlı yeniden optimizasyon (block cache & warm start).
  - UCB tarzı ödül/süre tabanlı adaptif operatör kontrolcüsü (`batch`, `exchange`, `destroy_repair`, `ldt`, `local_ilp`, `global_ilp`).
  - Euler ($3n-6$, iki parçalı blokta $2n-4$), ayrık Kuratowski paketleme ve global blok ILP dual sınırlarının birleşiminden oluşan global üst sınır ve optimumluk kanıtı.
  - Strateji seçenekleri (`fast`, `balanced`, `exact`), deterministik tohum (`seed`), soğuk çalışma (`reuse=False`) ve bileşen kapatma (ablation) desteği.
- **K-ADAPT Laboratuvar Arayüzü (`index.html`)**:
  - Blok analizi, engel ısı haritası, adaptif arama günlüğü, operatör verimliliği ve bütçe/sınır raporları.
  - Sekiz çözüm motorunu aynı graf üzerinde soğuk karşılaştırma tablosu.
- **Doğrulama ve Altyapı**:
  - `tests/test_kadapt.py` (1.253 Graph Atlas grafı, 6 düğüme kadar tam enumerasyon optimum kontrolü, 24 API senaryosu, blok önbellek/düzenleme, rastgele/ablation ve tükenmiş bütçe testleri).
  - `benchmarks/benchmark_kadapt.py` ve `benchmarks/benchmark_kadapt.csv` (35 soğuk keşif ölçümü).
  - GitHub Actions CI iş akışı, özel lisans (`LICENSE`) ve standart depo yapısı.

## [3.0.0] — Araştırma Motorları (V3)
### Eklenenler
- **LDT+ (ESA 2024 uyarlaması)**: Üçgen/elmas bloklarıyla yerel optimizasyon ve maksimal tamamlama (`arastirma.py`).
- **ΔSearch MPS (2026 uyarlaması)** ve **ΔSearch + ILP**: Monoton toplu kenar ekleme, başarısız grup bölme ve çoklu başlangıç.
- **Pupyrev (GD 2026) esinli Balancer çizim motorları**: `AngleBalancer`, `EdgeBalancer`, `FaceBalancer` ve `Hibrit Balancer` softmax barysentrik uyarlamaları.
- V3 teknik raporu (`docs/ARASTIRMA.md`) ve regresyon testleri (`tests/test_arastirma.py`).

## [2.0.0] — Etkileşimli Laboratuvar ve Kesin ILP (V2)
### Eklenenler
- Yerel web tabanlı Türkçe etkileşimli graf editörü (`index.html`, `sunucu.py`), açık/koyu tema, geri alma, JSON/CSV/TXT/matris içe aktarımı.
- Kuratowski + SciPy MILP/HiGHS kesin çözücü ve yerel kenar değişimi sezgiseli.
- Chrobak–Payne başlangıç çizimi ve bağımsız tam sayı geometrik kesişim doğrulaması.
- Adım adım Kuratowski alt bölüntü sertifika izi ve Markdown/JSON rapor dışa aktarımı.
