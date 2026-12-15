# PlanarGraf V4 — K-ADAPT teknik mimarisi

## Amaç ve kapsam
Basit yönsüz grafın düğümlerini koruyarak en çok kenarlı düzlemsel altgrafı aramak; K5/K3,3 alt bölüntülerini, çıkarılan kenarları ve kesişmesiz çizimi açıklamak. Ürün sınırı 60 düğüm / 200 kenar. Minimum silme problemi NP-hard olduğundan genel durumda hız veya optimumluk garantisi yoktur.

```mermaid
flowchart TD
  A[Graf editörü] --> B[Girdi doğrulama]
  B --> C[Çift bağlantılı bloklar]
  C --> D[Sertifika belleği ve önceki blok çözümü]
  D --> E[Çatışma odaklı başlangıç]
  E --> F[Adaptif operatör kontrolcüsü]
  F --> G[Toplu ekleme / Kenar değişimi / Yık-onar / LDT+ / ILP]
  G --> H{Planar ve geçerli mi?}
  H -->|Hayır| F
  H -->|Evet| I[En iyi çözümü ve sınırı güncelle]
  I --> F
  I --> J[Blokları birleştir]
  J --> K[Kuratowski silme izi]
  K --> L[Chrobak-Payne ve isteğe bağlı çizim optimizasyonu]
  L --> M[Geometrik doğrulama]
  M --> N[Arayüz / Rapor]
```

## Katmanlar
| Dosya | Sorumluluk |
|---|---|
| index.html | Dinamik graf editörü; yöntem, strateji, tohum, bütçe ve ablation ayarları; blok, sertifika, operatör ve sonuç görünümü |
| sunucu.py | Yerel HTTP API; girdiler, eski motorlar, K-ADAPT yönlendirmesi, sertifika izi, çizim ve doğrulama |
| kadapt.py | Blok ayrıştırma, engel belleği, puanlama, adaptif operatörler, ILP, sınır ve artımlı blok önbelleği |
| algoritma.py | Graf modeli, doğrudan yasaklı altgraf örnekleri, sertifika sınıflandırma, düzlemsel koordinatlar, tam sayı geometrisi |
| arastirma.py | V3 LDT+, ΔSearch MPS, barycentrik Balancer uyarlamaları |
| tests/test_kadapt.py | Atlas, bağımsız küçük optimum, API, düzenleme/bellek, rastgele ve ablation, süre tükenmesi testleri |
| benchmarks/benchmark_kadapt.py | Soğuk karşılaştırma ve düzenleme tekrarları, ham CSV (`benchmarks/benchmark_kadapt.csv`) |

## Algoritma
1. Her çift bağlantılı bloğu bağımsız çöz; köprüler korunur, izole düğümler birleşimde kalır. Bir grafın düzlemselliği bloklarına ayrılır; dolayısıyla blok başına maksimum kenar toplamı global maksimumdur.
2. Başlangıç geçerli bir kapsayan ormandır. Geçerli önceki blok çözümü varsa kullan. Değişen blokta aynı düğüm kümesine sahip eski bloğun kenar kesişimini sıcak başlangıç olarak doğrula. Önceki sertifikaların yalnızca tüm kenarları yeni blokta mevcutsa kullan.
3. Kuratowski sertifikasını küme olarak sakla. Sertifika tamamen adayda bulunuyorsa aday düzlemsel değildir; yeniden test gerekmez. Tam kenar kümesine göre ayrı planarlık önbelleği de vardır. Heatmap, kayıtlı sertifikalarda görülme sayısıdır; bütün olası engelleri saymaz.
4. Sertifika sıklığı + düğüm derecesi + deterministik sıralamayla çıkarma adayı seç. Planar başlangıç üzerinde eksik kenarları toplu ekle; başarısız grubu ikiye böl. Bu, V3 ΔSearch'in toplu ekleme fikrinden esinlenen ortak durum operatörüdür, orijinal ΔSearch algoritmasının birebir uygulaması değildir.
5. Altı operatör: batch, exchange, destroy_repair, ldt, local_ilp, global_ilp. Başarı ödülü, en iyi çözümün kazandığı kenar / operatör saniyesidir; UCB tarzı keşif bonusu kullanılmaktadır. Yık-onar sınırlı kötüleşmeyi kabul edebilir, en iyi çözüm asla kötüleşmez. Kenar değişiminde bir sertifika kırıldıktan sonra diğer engeller kalabileceğinden yeniden planarlık kontrolü zorunludur.
6. ILP değişkeni her orijinal kenarın tutulup tutulmadığını belirtir. Amaç tutulan kenarları maksimize etmektir. Her sertifika için en az bir kenarın çıkarılması kısıtı eklenir. Yerel ILP en çok 30 kenarlı bir bölgede dışarıdaki seçimleri sabitler; yerel dual sınır global optimum kanıtı değildir. Global blok ILP tüm blok kenarlarını serbest bırakır ve geçerli üst sınır sağlar. Her tamsayılı aday planarlık testinden geçer.
7. Üst sınır: Euler 3n−6; iki parçalı blokta 2n−4; kenar-ayrık saklanan Kuratowski sertifikalarının sayısı; varsa global blok ILP dual sınırı. Blok sınırlarının toplamı global üst sınırdır. Geçerli altgrafın kenar sayısı üst sınıra ulaşırsa optimumluk kanıtlanır. Aksi halde fark raporlanır.
8. Her blok için bütçe kalan süreye göre paylaştırılır. Sonuç her an geçerli aday olarak bellekte tutulur; mevcut HTTP uç noktası yalnız tamamlandığında sonuç döndürür, canlı SSE/iptal henüz yok. NetworkX sertifika çıkarımı, LDT tamamlama, ILP başlangıcı, rapor ve çizim bütçeyi aşabilir; süre yumuşak bütçedir.
9. Birleşik sonuç bağımsız planarlık kontrolü, silme izinin tekrar kurulması, Chrobak–Payne çizimi ve tam sayı geometrik doğrulaması ile teslim edilir. Çizim optimizasyonu isteğe bağlı ve kenar seçiminden ayrıdır; Balancer uyarlamaları V3'ten korunmuştur.

## Stratejiler
- Hızlı: sezgisel operatörler, ILP yok.
- Dengeli: tüm operatörler adaptif seçime açık.
- Kesinlik öncelikli: blok global ILP ilk operatör. Bütçe nedeniyle optimumluk garanti edilmez.
- Soğuk çalışma: blok belleği kapalı. Karşılaştırma ekranı bu seçeneği otomatik kullanır. Bellek süreç içinde 128 blok ile sınırlı; diske yazılmaz. Aynı tohum arama sırasını destekler, zaman tabanlı kararlar birebir deterministik değildir.

## Araştırma sınırları ve devam planı
Bu, K-ADAPT adlı deneysel hibrit prototiptir. Literatür karşılaştırması ve performans üstünlüğü iddiası henüz doğrulanmamıştır. H04 kullanıcı tanımlı kenar ağırlığı/koruma kısıtı yok; ağırlıksız maksimum kenar hedefi var. H06 açık 2→3 ve 3→4 komşuluk enumerasyonu yerine yık-onar uygulanır. H07 tam ALNS literatür implementasyonu değil, UCB tarzı seçim. H11 blok yapısı yeniden hesaplanır; dinamik planarlık veri yapısı kullanılmaz. Canlı olay akışı, iptal, sert süre limiti, kalıcı oturum, büyük graf desteği ve kapsamlı çok tohumlu benchmark sonraki aşamalardır. Karşılaştırma süreleri uçtan uca olup çizim/rapor maliyetini de içerir. V3 araştırma yöntemleri ve önceki teknik rapor arşivde korunur.

## Literatür
- Kuratowski (1930), Sur le problème des courbes gauches en topologie, Fundamenta Mathematicae.
- Chrobak & Payne (1995), A linear-time algorithm for drawing a planar graph on a grid, Information Processing Letters 54(4).
- Călinescu & Uniyal (2024), Local Optimization Algorithms for Maximum Planar Subgraph, ESA. https://doi.org/10.4230/LIPIcs.ESA.2024.38
- Arasu & Gupta (2026), Solving Subgraph Extraction Problems Using ΔSearch, ön baskı. https://arxiv.org/abs/2606.13834
- Pupyrev (2026), How to Draw a Planar Graph: An Experimental Evaluation. https://doi.org/10.4230/LIPIcs.GD.2026.3
- Ropke & Pisinger (2006), An Adaptive Large Neighborhood Search Heuristic for the Pickup and Delivery Problem with Time Windows, Transportation Science 40(4). https://doi.org/10.1287/trsc.1050.0135

2024/2026 kaynakları önceki V3 literatür araştırmasından aktarılmıştır. Bu belgede yeni literatür taraması veya bilimsel özgünlük kanıtı yapılmamıştır.

## Bu sürümde alınan test kayıtları
- K-ADAPT: 6 unittest grubu PASS (1.253 Atlas grafı, küçük optimum enumerasyonu, 24 API senaryosu, bellek/düzenleme, 16 rastgele/ablation ve tükenmiş bütçe).
- V3 regresyonu: 4 unittest grubu PASS.
- 35 soğuk karşılaştırma ölçümü: 7 graf × 5 motor, 1 saniye yumuşak optimizasyon bütçesi. Bu küçük örnekte toplam korunan kenar: Greedy 122, K-ADAPT 121, LDT+ 119, ΔSearch 119, ΔSearch+ILP 119. Bu ölçüm K-ADAPT'in Greedy'den üstün olduğunu göstermemektedir. Zamanlamalar platforma bağlıdır; kapsamlı benchmark gerekir.
- HTTP GET/POST gerçek sunucu üzerinden PASS. Chromium ortam politikası localhost gezinmesini engelledi; UI, aynı HTML üzerinde test taşımasıyla gerçek Python motoruna bağlanarak K5/K6 için PASS. Tam tarayıcı-HTTP uçtan uca ve Windows kabulü henüz tamamlanmadı.
