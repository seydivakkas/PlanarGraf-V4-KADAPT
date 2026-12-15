# PlanarGraf V3 — Araştırma motorları

Windows: ZIP'i çıkar, `baslat.bat` çalıştır. Python 3.10+ gerekir. İlk bağımlılık kurulumu internet gerektirebilir. Sonrasında internet gerekmez.
Diğer sistemler: `python -m pip install -r requirements.txt`, ardından `python sunucu.py`. Tarayıcıda http://127.0.0.1:8765 açılır.

## Kullanım
- Graf editörü: düğüm ekle, iki düğüm seçip bağla, sil, sürükle, geri al, JSON / kenar listesi / matris içe aktar.
- Çözüm laboratuvarı: Greedy, yerel kenar değişimi, ILP, eski hibrit, LDT+ (2024), ΔSearch MPS (2026), ΔSearch + ILP.
- Çizim stüdyosu: optimizasyonu etkinleştir ve AngleBalancer, EdgeBalancer, FaceBalancer veya hibrit uyarlama seç. Beş normalize metrik ve bağımsız geometrik doğrulama vardır.
- Kuratowski analizi: doğrudan K5/K3,3, alt bölüntü sertifikaları ve kaldırılacak kenarların gerçek çözüm izi.
- Karşılaştırma: yedi gerçek çözüm motoru, aynı graf ve ayarlar. Rapor merkezinden Markdown, JSON ve koordinatlar dışa aktarılabilir.

## Akademik durum
`ARASTIRMA.md` V3 teknik raporudur; `onceki_surume_ait/` klasöründeki Word raporu, ekran görüntüleri ve test kayıtları tarihsel V2 dokümanlarıdır. Yeni LDT+ ve ΔSearch bağımsız implementasyonlardır. Pupyrev'in Balancer yaklaşımı sayısal gradyanlı uyarlamadır; orijinal kod ve makale deneyleri yeniden üretilmemiştir. ILP ancak çözücü optimumluğu kanıtlarsa kesin sonuç olarak işaretlenir. Süre bütçesi optimizasyon içindir; ön/son işlemler ve çizim ek süre alabilir. Basit yönsüz graf, 60 düğüm ve 200 kenar sınırı. Windows kabul testi yapılmadı.

## Testler
`python -m unittest test_motor test_arastirma -v`
`test_arastirma_sonuclari.txt`: 8 örnek × 7 çözüm motoru, 8 örnek × 4 çizim modu ve Graph Atlas 1253 × 2 motor kontrolü. Atlas testi yalnızca planarlık, düğüm ve kenar altkümesi kontrolüdür; geometrik çizim testi değildir.
