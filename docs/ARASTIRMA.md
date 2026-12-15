# PlanarGraf V3 — Güncel teknik rapor ve literatür

## Amaç ve kapsam
Dışarıdan alınan basit yönsüz grafın planarlığını kontrol etmek, Kuratowski engellerini bulmak, silinen kenarları açıklamak ve bağımsız geometrik doğrulamadan geçen kesişmesiz düz çizgili graf üretmek. F5 ifadesi K5 olarak yorumlanmıştır. Tüm düğümler korunur; sezgisel yöntemler minimum silme garantisi vermez.

## Sistem akışı
Girdi doğrulama → Left-Right planarlık testi → Kuratowski sertifikası → çözüm motoru → sonuç altgrafı → gerçek sertifika tabanlı silme izi → Chrobak–Payne başlangıç yerleşimi → isteğe bağlı Balancer → tam sayı koordinatlarla geometrik kontrol → sonuç / rapor.

## 2024: LDT ve LDT+
Călinescu ve Uniyal, ESA 2024, bölüm 4. Üçgen ve elmas (K4'ten bir kenarı çıkararak elde edilen 5 kenarlı blok) yapılarıyla çalışılır. Boş spanning altgraftan başlanır. Ayrı üç bileşeni birleştiren üçgen eklenir. Böyle bir üçgen kalmadığında ağırlıklı spanning forest oluşturulur: elmasın iki taban düğümü arasındaki kenar ağırlık 2, uçları bağlayan kenarlar ağırlık 1; üçgende iki ağaç kenarı ağırlık 1. Ağırlık 1 olan bir ağaç kenarı geçici kaldırılarak dört ayrı bileşene dağılmış bir elmas aranır. Önceki üçgen çıkarılır veya elmasın bir ucu ayrılır ve yeni elmas eklenir. Döngü sayısı artar. Son aşamada bileşenler orijinal kenarlarla döngü yaratmadan bağlanır. Uygulamamız sonrasında planarlık korunarak maksimal kenar tamamlama uygular (LDT+). Zaman/iterasyon sınırı nedeniyle tam LDT yakınsaması ve teorik 5/12 garantisi her koşulda iddia edilmez. MTLK4 (matroid parity) ve GDLDT uygulanmamıştır.

## 2026: ΔSearch MPS ve hibrit
Arasu ve Gupta, arXiv:2606.13834, §3 ve §5.1.1. Ödül korunan kenar sayısı; düzlemsel olmayan adayın cezası sonsuzdur. Boş altgrafla başlanır. Öncelik kuyruğundan bir kenar grubu alınır ve birlikte eklenir. Düzlemsel ise kabul; değilse geri alınıp iki gruba bölünür. Tek kenarlı başarısız işlemler elenir; planarlık kalıtsal olduğundan daha fazla ekleme bu kenarı geçerli yapamaz. Grup önceliği ebeveyn grubunun ödülüne dayanır. Çoklu başlangıçta sabit tohumla farklı kenar sıraları denenir; en iyi sonuç maksimal tamamlanır. Bu, genel ΔSearch kütüphanesi değil, MPS'ye özel bağımsız uygulamadır. Hibrit seçenekte bu çözüm ILP'nin mevcut en iyi geçerli çözümü olur. ILP, bulunan her Kuratowski engeli için tüm engel kenarlarının aynı anda seçilemeyeceği bir kesit ekler. Kesin optimum yalnızca çözücü kanıtı varsa bildirilir; doğrudan MILP warm-start kullanılmaz.

## 2026: Pupyrev çizim yöntemleri
Pupyrev (GD 2026), §2.2 ve §2.3. Araştırma bir karşılaştırmalı çalışma olup klasik yöntemler yanında AngleBalancer, EdgeBalancer, FaceBalancer ve Hybrid önerir. V3 uyarlaması: planarlık gömme bilgisi üçgenlenir; dış üçgen sabitlenir; iç düğümler pozitif softmax ağırlıklarıyla komşularının ağırlıklı ortalamasında konumlanır. Doğrusal denklem sistemi çözülerek koordinatlar hesaplanır. L-BFGS-B ile açı, kenar uzunluğu veya üçgenlenmiş yüz alanı hedefi optimize edilir. Hibrit, adayları beş normalize ölçütün ağırlıklı toplamıyla seçer. Ölçütler: en yakın komşu aralığı, kenar uzunluğu sapması, üçgen alanı dengesi, açısal çözünürlük, en-boy oranı. Başlangıç metriği Tutte çizimine aittir. Bu uyarlama makaledeki analitik/adjoint gradyan yerine sayısal gradyan, orijinal yüzler yerine eklenmiş üçgen yüzler ve farklı hibrit aday kümesi kullanır; tüm 13 makale algoritması veya deneysel veri kümeleri entegre edilmemiştir. Koordinatlar tam sayıya ölçeklenir, geçersiz aday reddedilir; gerekirse başlangıç çizimi korunur. Düğüm ve kenar kesişimleri bağımsız olarak doğrulanır.

## Deneysel doğrulama
V3 testleri: 8 hazır graf × 7 çözüm motoru = 56 uçtan uca Python çözümü; 8 hazır graf × 4 Balancer seçeneği = 32 çizim senaryosu. Her senaryoda planarlık, düğüm korunumu, kenar sayısı ve geometrik doğrulama kontrol edilir. Graph Atlas 1253 × 2 = 2506 ek altgraf doğrulaması (geometri değil). Test kaydı: test_arastirma_sonuclari.txt. Küçük graflarda veya süre bütçesi dolduğunda Balancer başlangıç çizimini koruyabilir. Orijinal yayınların benchmark sonuçlarının yeniden üretildiği iddia edilmez.

## Kaynakça
1. Kuratowski, K. (1930). Sur le problème des courbes gauches en topologie. Fundamenta Mathematicae 15, 271–283.
2. Brandes, U. (2009). The left-right planarity test. Technical report.
3. Chrobak, M., Payne, T. H. (1995). A linear-time algorithm for drawing a planar graph on a grid. Information Processing Letters 54(4), 241–246.
4. Călinescu, G., Uniyal, S. (2024). Local Optimization Algorithms for Maximum Planar Subgraph. ESA 2024. https://doi.org/10.4230/LIPIcs.ESA.2024.38
5. Arasu, R. S. V., Gupta, R. (2026). Solving Subgraph Extraction Problems Using ΔSearch. Ön baskı. https://arxiv.org/abs/2606.13834
6. Pupyrev, S. (2026). How to Draw a Planar Graph: An Experimental Evaluation. GD 2026. https://doi.org/10.4230/LIPIcs.GD.2026.3
