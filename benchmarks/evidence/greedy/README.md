# Greedy ve K-ADAPT V2 ürün karşılaştırması

20 Aralık 2026. Kaynak taban 6ccb55fce04b07b6ec653596befda29a05defc25. Depodaki eski 35 satırlık benchmark_kadapt.csv değişmedi. Orada Greedy 122, K-ADAPT 121 kenar tutuyor. Aynı betiğin bu tabanda tek tekrarı main_repeat.csv içinde 122 ve 123 verdi. ER12-2 için Greedy 24, K-ADAPT eski kayıtta 23, tekrarda 25. Tarihsel koşunun ortamı ve kod kimliği kesinleştirilemedi. Farkın nedeni bu verilerle izole edilemez.

## Eşleştirilmiş ölçüm

Linux x86_64, Python 3.12.16, NetworkX 3.6.1, NumPy 2.3.5, SciPy 1.17.0. Aynı yedi graf, 42–46 tohumları, bir saniye hedef, 20 iterasyon, çözüm başına temiz önbellek, sırayla değişen motor sırası. Greedy deterministik, beş tekrar bağımsız graf sayısını artırmaz. Süre doğrudan sunucu.solve çağrısını, çizim ve doğrulamayı kapsar. HTTP taşıması hariçtir. Satırdaki kenarlar girişe aidiyet, tekrar, düzlemsellik ve çizim açısından denetlendi.

| Kod ve motor | Toplam kenar | Medyan ms | Toplam sn | ER12-2 medyan ms |
|---|---:|---:|---:|---:|
| Taban Greedy | 610 | 22,30 | 1,936 | 80,39 |
| Taban K-ADAPT | 613 | 16,80 | 5,690 | 375,14 |
| Bakım Greedy | 610 | 25,26 | 2,196 | 90,31 |
| Bakım K-ADAPT | 613 | 19,62 | 5,772 | 431,68 |

Tabanda K-ADAPT 4 galibiyet, 30 eşitlik, 1 kayıp aldı. Bakım sürümünde 3 galibiyet, 32 eşitlik, 0 kayıp görüldü. Toplam kalite farkı %0,49 ve bakım sürümündeki bütün kazanımlar ER12-2 üzerinde. Graf başına ortalamalarla tek graf farklı, çift taraflı işaret testi p=1. Küçük medyan, toplam maliyeti gizliyor. Bu grupta bakım sürümünde toplam süre oranı 2,63. Kod sürümleri ayrı zamanlarda ölçüldü, hızlanma veya üstünlük çıkarımı yapılamaz. Eşit gerçek süre testi yapılmadı.

## Tekrar

Kök dizinde PYTHONHASHSEED=0 ile `python benchmarks/paired_greedy.py yeni.csv` çalıştırın. Tabanı ölçmek için aynı betiği yukarıdaki commit'in benchmarks dizinine kopyalayın. before.csv ve after.csv satırları graf ve tohumla eşleşir. Yeni sonuçlar ayrı dosyaya yazılır. İşlemci yükü ve süre kesmeleri sonucu değiştirebilir.

## ER12-2 için bağımsız optimum denetimi

28 kenardan (0, 8), (4, 9), (5, 11) silinince düzlemsel bir 25 kenarlı altgraf elde edilir. Sıfır, bir veya iki kenar silen 1 + 28 + 378 = 407 olasılığın hiçbiri düzlemsel değildir. Bu graf için optimum 25’tir. Bakım sürümünde K-ADAPT bu değere beş koşunun üçünde, Greedy hiçbirinde ulaşmadı. Testi çalıştırmak için `python -m unittest tests.test_greedy_evidence` yeterlidir.
