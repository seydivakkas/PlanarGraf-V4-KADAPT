# PlanarGraf V5 — K-ADAPT

**Kuratowski Rehberli Adaptif Hibrit Düzlemselleştirme ve Graf Analiz Laboratuvarı**

[![Lisans](https://img.shields.io/badge/license-All%20Rights%20Reserved-red?style=flat-square)](LICENSE)
![Sürüm](https://img.shields.io/badge/version-5.0.0-315ce8?style=flat-square)
![Python](https://img.shields.io/badge/python-3.11%2B-3776ab?style=flat-square)
![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20macOS-16846d?style=flat-square)

**PlanarGraf V5**, dışarıdan girilen veya etkileşimli olarak çizilen basit yönsüz grafların düzlemselliğini test eden, düzlemselliği engelleyen **Kuratowski alt bölüntülerini ($K_5$ ve $K_{3,3}$)** tespit edip adım adım görselleştiren, kaldırılacak kenarları en aza indirmeye çalışan (**Maximum Planar Subgraph**) ve kalan graf için **tam sayı geometrik doğrulamadan geçen sıfır kesişimli çizimler** üreten yerel, tamamen Türkçe bir araştırma laboratuvarıdır.

> Uygulama tamamen yerel çalışır (`http://127.0.0.1:8765`); harici bir sunucuya veri göndermez.

![V4 tarihsel arayüz görüntüsü](docs/images/V4_ekran_goruntusu.png)

---

## Temel Özellikler

- **Dinamik Graf Editörü (`index.html`)**: Fare ile düğüm ekleme, kenar bağlama, düğüm sürükleme, silme, geri alma, dairesel yerleşim sıfırlama, açık/koyu tema ve hazır demo grafları.
- **Çoklu Format İçe / Dışa Aktarım**: **JSON**, **komşuluk matrisi (0/1)** ve **kenar listesi (TXT/CSV)** içe aktarma; analiz sonuçlarını JSON ve akademik Markdown raporu (`.md`) olarak dışa aktarma.
- **Kuratowski Sertifika Analizi (`algoritma.py`)**: Doğrudan $K_5$ / $K_{3,3}$ tespiti, alt bölüntü çekirdek düğümleri ve ara yollarının çıkarılması, her adımda hangi yasaklı yapının hangi kenar kaldırılarak çözüldüğünü gösteren etkileşimli zaman çizelgesi.
- **K-ADAPT V2 Motoru (`kadapt.py`)**:
  - Çift bağlantılı bileşen (**biconnected block**) ayrıştırması; köprülerin ve düzlemsel blokların doğrudan korunması.
  - Blok bazlı **Kuratowski Sertifika Belleği (Conflict Memory)** ve **Engel Isı Haritası (Conflict Heatmap)**.
  - **UCB tarzı adaptif operatör seçimi** (`batch`, `exchange`, `destroy_repair`, `ldt`, `local_ilp`, `global_ilp`).
  - **Artımlı yeniden optimizasyon**: 128 blok kapasiteli süreç içi önbellek ve değişen bloklar için bağımsız doğrulamalı sıcak başlangıç (warm start).
  - **Global Üst Sınır ve Optimumluk Kanıtı**: Euler sınırı ($3n-6$, iki parçalı blokta $2n-4$), kenar-ayrık Kuratowski paketleme sınırı ve global blok ILP dual sınırının birleşimi.
- **✦ Özel Hibrit Yöntemim (Dinamik Oluşturucu)**: Kullanıcının kendi çok aşamalı hibrit algoritmasını anlık olarak kurmasına olanak tanır:
  - **1. Aşama (Başlangıç Motoru)**: `ΔSearch MPS`, `LDT+`, `K-ADAPT Hızlı`, `Greedy` veya `Yerel Kenar Değişimi` seçimi.
  - **2. Aşama (Dinamik İyileştirme)**: Engel belleği, planarlık önbelleği, artımlı blok yeniden kullanımı, `Batch`, `Exchange`, `Yık/Onar (LNS)`, `LDT+` ve `Yerel ILP` bileşenlerini tek tek açıp kapatma.
  - **3. Aşama (Kesinlik ve Bütçe Paylaşımı)**: İsteğe bağlı Global Blok ILP optimumluk kanıtı ve dinamik Sezgisel/ILP süre payı kaydırıcısı.
  - **Şablonlar, Kayıt ve Karşılaştırma**: Hazır hibrit şablonları, tarayıcıda (`localStorage`) kendi adıyla kaydetme/yükleme, aşama bazlı kazanç dökümü ve diğer 8 standart motorla aynı tabloda soğuk karşılaştırma.
- **On Çözüm Seçeneği ve Soğuk Karşılaştırma**: Aynı grafı `Hızlı LDT+`, `K-ADAPT V2`, `✦ Özel Hibrit Yöntemim`, `Greedy`, `Yerel Kenar Değişimi`, `LDT+ (ESA 2024)`, `ΔSearch MPS (2026)`, `ΔSearch + ILP`, `Kuratowski + ILP` ve `Hibrit` motorlarında ortak 250 ms arama hedefiyle karşılaştırma. Blok önbelleği ve isteğe bağlı çizim iyileştirmesi kapalıdır. Tablodaki toplam süre son doğrulamayı ve çizimi içerir.
- **Çizim Optimizasyon Stüdyosu (`arastirma.py`)**: Chrobak–Payne başlangıç yerleşimi üzerine **Pupyrev (GD 2026)** esinli softmax barysentrik `AngleBalancer`, `EdgeBalancer`, `FaceBalancer` ve `Hibrit Balancer` uyarlamaları.
- **Bağımsız Tam Sayı Geometrik Doğrulama**: Teslim edilen her çizim; düğüm çakışması, düğümün kenar üzerinde kalması ve iki kenarın kesişmesi açısından kesin tam sayı yönelim aritmetiğiyle doğrulanır (**0 kesişim garantisi**). Geçersiz aday çizimler reddedilir.

---

## Sistem Mimarisi (K-ADAPT V2)

```mermaid
flowchart TD
  A[Dinamik Graf Editörü / İçe Aktarma] --> B[Girdi Doğrulama]
  B --> C[Çift Bağlantılı Blok Ayrıştırma]
  C --> D[Sertifika Belleği ve Artımlı Blok Önbelleği]
  D --> E[Çatışma Odaklı Başlangıç]
  E --> F[UCB Adaptif Operatör Kontrolcüsü]
  F --> G[Batch / Exchange / Yık-Onar / LDT+ / Yerel & Global ILP]
  G --> H{Planar ve Geçerli mi?}
  H -->|Hayır| F
  H -->|Evet| I[En İyi Çözümü ve Üst Sınırı Güncelle]
  I --> F
  I --> J[Blokları Birleştir]
  J --> K[Kuratowski Silme İzi Yeniden Kurulumu]
  K --> L[Chrobak–Payne + İsteğe Bağlı Balancer Optimizasyonu]
  L --> M[Bağımsız Tam Sayı Geometrik Doğrulama]
  M --> N[Etkileşimli Arayüz ve Akademik Rapor]
```

Ayrıntılı teknik mimari için [docs/MIMARI.md](docs/MIMARI.md), V3 araştırma motorları için [docs/ARASTIRMA.md](docs/ARASTIRMA.md) dosyalarına bakınız.

---

## Hızlı Başlangıç

### Gereksinimler
- **Python 3.11+**
- Bağımlılıklar: `networkx>=3.2,<4`, `scipy>=1.11,<2`, `numpy>=1.26,<3`

### Windows (Hazır Sürüm — Python Gerektirmez)
[GitHub Releases](https://github.com/seydivakkas/PlanarGraf-V4-KADAPT/releases) sayfasından **yayımlanmış en güncel Windows EXE** dosyasını indirip çift tıklamanız yeterlidir. Yerel sunucu otomatik başlar ve tarayıcı açılır.

### Windows (Kaynak Koddan Tek Tıkla)
Depoyu indirdikten sonra **`baslat.bat`** dosyasına çift tıklayın. Betik bağımlılıkları kontrol eder, yerel sunucuyu başlatır ve tarayıcıyı otomatik açar.

### Komut Satırı (Windows / Linux / macOS)
```bash
python -m pip install -r requirements.txt
python sunucu.py
```
Tarayıcı otomatik açılmazsa şu adrese gidin: `http://127.0.0.1:8765`

Tarayıcı açmadan yalnızca sunucuyu başlatmak için:
```bash
python sunucu.py --no-browser
```

---

## Demo Grafları ve Doğrulama Tablosu

Aşağıdaki değerler sistemin hazır demo grafları üzerindeki gerçek çözüm ve doğrulama çıktılarıdır:

| Graf | Düğüm | İlk Kenar | Silinen | Korunan Kenar | Kesişim | Durum |
|---|---:|---:|---:|---:|---:|---|
| $K_5$ | 5 | 10 | 1 | 9 | 0 | Optimum kanıtlandı |
| $K_{3,3}$ | 6 | 9 | 1 | 8 | 0 | Optimum kanıtlandı |
| $K_5$ alt bölüntüsü | 6 | 11 | 1 | 10 | 0 | Optimum kanıtlandı |
| $K_{3,3}$ alt bölüntüsü | 7 | 10 | 1 | 9 | 0 | Optimum kanıtlandı |
| $K_5 + K_{3,3}$ | 11 | 19 | 2 | 17 | 0 | Optimum kanıtlandı |
| $K_6$ | 6 | 15 | 3 | 12 | 0 | Optimum kanıtlandı |
| Küp grafı (planar) | 8 | 12 | 0 | 12 | 0 | Başlangıçta düzlemsel |

---

## Testler ve Benchmark

Tüm testler standart `unittest` (veya isteğe bağlı `pytest`) ile proje kökünden çalıştırılır:

```bash
# K-ADAPT V2 kabul testleri (1.253 Graph Atlas, 6 düğüme kadar kesin enumerasyon,
# 24 API senaryosu, blok önbellek/düzenleme, ablation ve tükenmiş bütçe)
python -m unittest tests.test_kadapt -v

# V2/V3 motor ve araştırma regresyon testleri
python -m unittest tests.test_motor tests.test_arastirma -v

# Tüm testleri tek komutta çalıştırma
python -m unittest discover -s tests -v

# Keşif amaçlı eşleştirilmiş benchmark (yeni benchmark_kadapt_run.csv üretir)
python benchmarks/benchmark_kadapt.py

# Greedy ve K-ADAPT, 7 graf × 5 eşleştirilmiş tekrar. Yeni çıktı yolu kullanın.
python benchmarks/paired_greedy.py yeni_olcum.csv
```

---

## Hızlı çekirdek ve araştırma yolu

**Varsayılan arayüz seçimi çok başlangıçlı LDT+.** [M03 kararı ve ölçüm yöntemi](benchmarks/M03.md). API çağrısında `"mode": "quick"` kullanın. Bu seçimde süre hedefi 250 ms, son doğrulama NetworkX üzerindedir. Araştırma laboratuvarı ve `kadapt` seçimi tam V2'yi kullanır. Modu olmayan eski API istemcilerinde Greedy korunur. Hızlı modda silme listesi sertifikasız gösterilir.

Yalnız çekirdek için `python -m pip install .`, Rustworkx desteği için `python -m pip install ".[native]"` kullanın. Uygulama, Windows ve araştırma testleri için requirements.txt gereklidir. Kurulu paketten örnek kullanım aşağıdadır.

```python
from time import monotonic
import networkx as nx
from planargraf import multistart_ldt
from planargraf.native import native  # isteğe bağlı

h, info = multistart_ldt(
    nx.complete_graph(6), monotonic() + 0.25, planarity_check=native
)
```

## Ürün ve araştırma sınırı

Depo adındaki V4 tarihsel. Uygulama ve paket sürümü 5.0.0, ürünün K-ADAPT motoru V2. R15.02–04 modülleri araştırma deneylerinde kullanılıyor. Bu modüller sunucuya bağlı değil. Ayrı dallardaki sonraki sonuçlar bu ürünün performansı olarak yorumlanamaz.

**Greedy karşılaştırması** — [Ölçümler, sınırlamalar ve gerçek kenar kümeleri](benchmarks/evidence/greedy/README.md). Yedi graf üzerinde üstünlük kanıtlanmadı. Çözüm kalitesi, toplam süre ve medyan süre ayrı raporlanır.

API süre ayarı için saniye cinsinden `budget` veya tam sayı olarak `budget_ms` (1–120000) gönderilebilir. İkisi birlikte reddedilir. Hızlı mod en fazla 250 ms kullanır. Yanıtta gerçek hedef `budget_ms` olarak verilir.

Yerel HTTP hizmeti bir eşzamanlı çözüm ve sekiz bağlantı işçisiyle sınırlıdır. Ardışık karşılaştırmalarda dakika kotası uygulanmaz. Tarayıcı aynı kaynaktan JSON göndermelidir. Origin göndermeyen yerel istemciler kullanılabilir. Hatalı istek 400, kaynak ihlali 403, büyük gövde 413, yanlış içerik tipi 415, meşgul motor 429, iç hata 500 döndürür. Bu kontroller kimlik doğrulama sağlamaz. 60 düğüm ve 200 kenar sınırı korunur.

Süre hedefi yumuşaktır. Devam eden tek bir çözücü çağrısı ve zorunlu son doğrulama sınırı aşabilir. `budget_exceeded` çözüm süresini, `trace_truncated` sertifika üretiminin süre nedeniyle kesildiğini bildirir. Eksik adımlarda sertifika alanı boş kalır. Geometri denetimi her zaman yapılır.

## Proje Yapısı

```text
.
├── .github/
│   ├── workflows/ci.yml              # Çoklu OS & Python sürümü CI testleri + HTTP duman testi
│   ├── ISSUE_TEMPLATE/               # Hata ve özellik önerisi şablonları
│   └── PULL_REQUEST_TEMPLATE.md      # PR doğrulama kontrol listesi
├── benchmarks/
│   ├── benchmark_kadapt.py           # Soğuk karşılaştırma benchmark betiği
│   ├── paired_greedy.py             # Eşleştirilmiş ölçüm
│   ├── evidence/greedy/              # Ham kenar kümeleri ve yöntem
│   └── benchmark_kadapt.csv          # 35 gerçek ölçüm sonucu (7 graf × 5 motor)
├── docs/
│   ├── MIMARI.md                     # K-ADAPT V2 teknik mimari ve algoritma ayrıntıları
│   ├── ARASTIRMA.md                  # V3 araştırma motorları (LDT+, ΔSearch, Balancer) raporu
│   ├── images/
│   │   └── V4_ekran_goruntusu.png    # V4 arayüz ekran görüntüsü
│   └── archive/                      # Önceki V2/V3 sürüm belgeleri ve görselleri
├── tests/
│   ├── test_kadapt.py                # K-ADAPT V2 kabul testleri
│   ├── test_motor.py                 # Temel çözüm motorları regresyon testleri
│   └── test_arastirma.py             # Araştırma ve çizim motoru testleri
├── algoritma.py                      # Graf modeli, Kuratowski çözümü, Chrobak–Payne, geometri kontrolü
├── arastirma.py                      # LDT+, ΔSearch MPS ve softmax barysentrik Balancer uyarlamaları
├── kadapt.py                         # K-ADAPT V2 blok ayrıştırmalı adaptif hibrit optimizasyon motoru
├── adaptif_kontrolcu.py               # Kontrol politikaları
├── artimli_optimizasyon.py           # Blok önbelleği
├── baslangic_portfoyu.py             # Başlangıç seçimi
├── blok_butcesi.py                   # Süre tahsisi
├── coklu_kenar_degisim.py            # Çoklu kenar değişimi
├── engel_butcesi.py                  # Sertifika çıkarma bütçesi
├── engel_delta.py                    # Çatışma rehberli arama
├── engel_hipergrafi.py               # Çatışma kayıtları
├── engel_ilp.py                      # Bölgesel onarım
├── hitting_set.py                    # Örtü tabanlı onarım
├── optimalite.py                     # Sınırların doğrulanması
├── surum.py                          # Uygulama ve algoritma kimliği
├── kadapt_v3_core.py                 # R15.02
├── kadapt_v3_anytime.py              # R15.03
├── kadapt_v3_face.py                 # R15.04
├── sunucu.py                         # Yerel HTTP API ve sunucu (127.0.0.1:8765)
├── src/planargraf/                   # Bağımsız LDT+ çekirdeği ve Rustworkx seçeneği
├── web/                              # ES modülleri, API, graf işlemleri ve CSS
├── index.html                        # Etkileşimli Türkçe tek sayfa graf laboratuvarı
├── baslat.bat                        # Windows hızlı başlatıcı
├── requirements.txt                  # Python bağımlılıkları
├── pyproject.toml                    # Proje meta verileri ve pytest yapılandırması
├── CHANGELOG.md                      # Sürüm geçmişi (V2 → V3 → V4)
└── LICENSE                           # Özel lisans (Tüm Hakları Saklıdır)
```

---

## Bilimsel Dürüstlük ve Sınırlar

- **Kapsam**: Yalnızca basit, yönsüz graflar desteklenir; mevcut etkileşimli sürüm **en fazla 60 düğüm ve 200 kenar** ile sınırlandırılmıştır.
- **NP-Hardlık ve Bütçe**: Minimum kenar silme (Maximum Planar Subgraph) NP-hard bir problemdir. Süre bütçesi yumuşak sınırdır (sertifika çıkarımı, çizim ve raporlama ek süre alabilir); kesinlik öncelikli stratejide dahi süre dolduğunda optimumluk kanıtlanamayabilir.
- **Keşif Benchmark Notu**: `benchmarks/benchmark_kadapt.csv` içindeki 35 soğuk ölçümde (7 graf × 5 motor, 1 sn bütçe) toplam korunan kenarlar Greedy: 122, K-ADAPT: 121, LDT+: 119, ΔSearch: 119, ΔSearch+ILP: 119 şeklindedir. Bu küçük keşif deneyi istatistiksel üstünlük kanıtı değildir; yeni 2.160 koşuluk çalışma için [M03 sonuçlarına](benchmarks/M03.md) bakın.
- **Bağımsız Uyarlamalar**: `LDT+`, `ΔSearch MPS` ve `Balancer` uygulamaları makale yazarlarının resmi kodları değil, bu proje için geliştirilmiş bağımsız uyarlamalardır (ayrıntılar için [docs/ARASTIRMA.md](docs/ARASTIRMA.md)).

---

## Kaynakça

1. Kuratowski, K. (1930). *Sur le problème des courbes gauches en topologie*. Fundamenta Mathematicae, 15, 271–283.
2. Brandes, U. (2009). *The left-right planarity test*. Technical Report.
3. Chrobak, M., & Payne, T. H. (1995). *A linear-time algorithm for drawing a planar graph on a grid*. Information Processing Letters, 54(4), 241–246.
4. Ropke, S., & Pisinger, D. (2006). *An Adaptive Large Neighborhood Search Heuristic for the Pickup and Delivery Problem with Time Windows*. Transportation Science, 40(4).
5. Călinescu, G., & Uniyal, S. (2024). *Local Optimization Algorithms for Maximum Planar Subgraph*. ESA 2024. https://doi.org/10.4230/LIPIcs.ESA.2024.38
6. Arasu, R. S. V., & Gupta, R. (2026). *Solving Subgraph Extraction Problems Using ΔSearch*. Ön baskı. https://arxiv.org/abs/2606.13834
7. Pupyrev, S. (2026). *How to Draw a Planar Graph: An Experimental Evaluation*. GD 2026. https://doi.org/10.4230/LIPIcs.GD.2026.3

---

## Lisans

Bu proje **Özel Lisans — Tüm Hakları Saklıdır** kapsamındadır. Ayrıntılı şartlar için [LICENSE](LICENSE) dosyasına bakınız.

Telif Hakkı (c) 2026 **Seydi Eryılmaz** ([@seydivakkas](https://github.com/seydivakkas)). Yazarın açık yazılı izni olmaksızın kopyalanamaz, çoğaltılamaz, değiştirilemez veya dağıtılamaz.


### R02 — Multi-Baseline Safe-Fallback

K-ADAPT, düzlemsel olmayan her blokta kalan yumuşak arama bütçesinin en çok %45'ini başlangıç portföyüne ayırır. Kuratowski Greedy, LDT+, ΔSearch uyarlaması ve tohumlu çoklu başlangıç adayları sırayla denenir; optimumluk sınırına ulaşılırsa veya süre biterse kalan adaylar çalıştırılmaz. Her adayın düğüm/kenar geçerliliği ve planarlığı denetlenir, en iyi geçerli aday korunur. `research.baseline_lower_bound`, `baseline_gain` ve blok başına `baseline_candidates` alanları kararları açıklar. Bu güvence yalnızca gerçekten üretilmiş blok adayları içindir; eşit süreyle bağımsız tam-graf algoritmalarını geçme garantisi değildir. `disabled: ['baselines']` portföyü ablation için kapatır. Özel hibrit motorunun sonraki iyileştirme/ILP aşamalarında portföy yeniden çalıştırılmaz.


### R03 — Kuratowski Conflict Hypergraph

`engel_hipergrafi.py` her çift bağlantılı blok için özgün kenarları hipergraf düğümü, doğrulanmış K5/K3,3 alt bölüntülerini hiperkenar olarak tutar. Ters indeks; içerilen engel sorgusu, ortak kenar/örtüşme, kenar ısı haritası ve ayrık sertifika paketleme alt sınırını sağlar. LDT+ ve ΔSearch K-ADAPT içinde ortak oracle'a bağlanır; ILP aynı havuzun geçerli kesitlerini kullanır. Standalone araştırma modları değişmeden çalışır. Sayaçlar doğrudan NetworkX çağrılarını ve oracle isteklerini ayırır (NetworkX'in karşı örnek üretimi içindeki çağrılar ayrıca ölçülmez). `memory` ayarı eskisi gibi yalnızca sertifika ön elemesini kapatır; tam öğrenme ablation çalışması sonraki fazdır. API blok özeti en çok 20 sertifikayı gösterir, çözüm motorunun havuzu bundan etkilenmez. R04 hitting set optimizasyonu henüz dahil değildir.


### R04 — Minimum Hitting Set Engine

`hitting_set.py` kayıtlı Kuratowski hiperkenarlarını vurmak için önce maksimum kapsama greedy seçimi, ardından (balanced/exact modlarında) bütçeli ve durum sınırlı dal-sınır araması kullanır. Ayrık sertifika paketleme güvenli silme alt sınırıdır; tamamlanan kesin arama havuz optimumunu kanıtlar. Havuz tam olmak zorunda değildir: aday graf bağımsız planarlık oracle'ından geçer, başarısızsa yeni sertifika öğrenilir ve en iyi düzlemsel incumbent korunur. Hitting set alt sınırı tam grafın silme alt sınırı olarak güvenlidir; havuz optimumu tek başına global MPS optimumu değildir. Operatör kalan blok süresinin %30'unu hedefler, en fazla 4 kesit turu ve tur başına 5000 dal-sınır durumu kullanır; bunlar yumuşak limitlerdir. API ve arayüz havuz ve aday durumlarını ayrı gösterir. `disabled: ['hitting_set']` operatörü kapatır. Özel hibritte isteğe bağlıdır. R04 performans üstünlüğü iddiası içermez.


### R05 — Conflict-Guided ΔSearch

`engel_delta.py` özgün DeltaSearch makalesinin birebir uygulaması değil, MPS'e özel bir grup ekleme ve yeniden başlangıç operatörüdür. Ortak hipergrafın yakın tamamlanan engelleri aday grupların önceliğini belirler. Başarısız grubun Kuratowski sertifikasından seçilen yüksek baskılı kenar ayrıştırılır; sertifika yoksa dengeli bölme uygulanır. Başarılı gruplar yalnızca planarlık oracle'ı üzerinden kabul edilir. Yerel maksimumları aşmak için en iyi çözümün çalışma kopyasından en çok üç engel ilişkili kenar çıkarılır ve eksik kenarlar önce denenir; en iyi geçerli çözüm hiçbir zaman düşürülmez. Her çağrı kalan blok bütçesinin %25'ini hedefler, en çok 80 oracle isteği ve iki yeniden başlangıç kullanır. Bunlar yumuşak süre ve deneysel parametrelerdir. API `guided_delta` kayıtları gerçek üst seviye NetworkX çağrılarını oracle isteklerinden ayırır. `disabled: ['guided_delta']` ile operatör kapatılabilir. Standalone ΔSearch referans uyarlaması korunur. Performans üstünlüğü veya özgünlük kanıtı değildir.


### R06 — Adaptive Multi-Edge Exchange

`coklu_kenar_degisim.py` mevcut düzlemsel çözümün dışında kalan 2–4 kenarı birlikte eklemeyi dener. Eklenen grup kilitlidir; yeni Kuratowski engelleri ortaya çıktığında yalnızca mevcut çözümün sertifikada bulunan kenarları üzerinden dallanır. k ekleme için en fazla k−1 silmeye izin verilir; yalnızca pozitif kazançlı ve oracle tarafından doğrulanmış değişimler en iyi çözümü günceller. Başarısız denemede genişlik artar, başarılı denemede 2'ye döner. Kalan blok süresinin %25'i, en çok 80 oracle isteği, 12 deneme ve düğüm başına 4 dal deneysel varsayılanlardır. Arama sınırlıdır, eksiksiz k-exchange veya optimumluk garantisi yoktur. API `multi_exchange` telemetrisi, özel hibrit seçimi ve `disabled: ['multi_exchange']` ile ablation desteklenir.


### R07 — Conflict-Guided ILP Repair

`engel_ilp.py` yerel ILP için rastgele örnekleme yerine Kuratowski engel örtüşmesiyle büyüyen deterministik bir bölge seçer. Eksik kenar tohumları çağrılar arasında sırayla değişir. En çok 30 bölge kenarı ikili karar değişkenidir; dışarıdaki kenarlar incumbent değerinde sabit kalır. Sabit silinmiş kenarla zaten vurulan sertifikalar modele girmez; diğerleri bölgesel artık kesitlere dönüştürülür. Modelde incumbent+1 iyileştirme eşiği ve geçerli blok üst sınırı vardır. Aday planarlık oracle'ıyla doğrulanır, yeni engel öğrenilirse model yeniden çözülür. Her operatör çağrısında kalan blok süresinin %35'i, en çok sekiz MILP turu hedeflenir (yumuşak süre). Bölgesel infeasibility veya dual değer global optimumluk kanıtı değildir. Global ILP ayrı kalır. API `local_ilp` kayıtları bölge, sabit kenarlar, çözümcü durumları, kesitler ve oracle çağrılarını raporlar. Eski `local_ilp` ayarı/özel hibrit seçimi korunur. Performans üstünlüğü henüz kanıtlanmadı.


### R08 — Adaptive Operator Controller

`adaptif_kontrolcu.py` blok başına operatörleri keşif ve maliyet duyarlı UCB benzeri seçim ile yönetir. Ödül, doğrulanmış kenar kazanımı + 0.75 × üst sınır iyileşmesi + 0.08 × en çok 5 yeni sertifika katkısını; süre, oracle isteği, üst seviye NetworkX çağrısı ve MILP maliyetiyle normalize eder. UCB terimi keşfi korur; uygun olmayan operatörler atlanır, exact modda global ILP ilk tercih edilir. Süre payı gözlemlere ve durgunluğa göre değişir; tüm adaptif operatörler aynı blok deadline'ı içindeki kendi yumuşak süre dilimini kullanır. Zorunlu doğrulama, başlatılmış solver/oracle çağrısı ve başlangıç/tamamlama aşamaları sert süre garantisi vermez. API `controller`, `operators` ve `trace` alanları karar gerekçelerini, bütçe, maliyet ve ödül bileşenlerini raporlar. Katsayılar deneysel varsayılanlardır; istatistiksel optimum politika veya performans üstünlüğü iddia edilmez.


### R09 — Global Optimality Engine

`optimalite.py` her blokta geçerli üst sınırları monoton bir kayıt defterinde toplar: orijinal kenar sayısı, Euler, iki parçalı/üçgensiz graf sınırı, ayrık Kuratowski paketleme, tamsayı kapasiteleriyle doğrulanmış kesirli paketleme, hitting set silme alt sınırı, aynı blok önbelleği ve yalnız global MILP dual bilgisi. Kesirli paketleme en çok 128 doğrulanmış sertifikayı ve 2/3/4 ölçeklerini kullanır; ağırlık toplamı her kenarda en çok 1 olduğundan toplam ağırlığın yukarı yuvarlanması güvenli silme alt sınırıdır. Bu sezgisel paketleme eksiksiz LP çözümü değildir. Global MILP seyrek matris kullanır, sonlu ve uygun durumlu dual değerler muhafazakâr biçimde yukarı yuvarlanır; incumbent ile çelişen değerler reddedilir. Sayısal solver bilgisi bağımsız biçimsel kanıt değildir. Bölgesel ILP dual/infeasibility bilgisi global sınır olamaz. API `optimality` alanı kaynakları, sıkılaşma geçmişini, blok toplamını ve combinatorial / solver_or_cache / not_proven ayrımını gösterir. Aynı blok önbelleği kanıtın önceki çalışmadan geldiğini belirtir. Özel hibrit aşamalarındaki blok kayıtları son K-ADAPT çağrısına aittir; nihai üst sınır aşamaların minimumudur. Süre bütçesi yumuşaktır.


### R10 — Incremental Optimization V2

`artimli_optimizasyon.py` 128 blokluk thread-safe LRU önbelleği ve çağrı başında sabit snapshot kullanır. Aynı kenar/düğüm kümesine sahip kanıtlanmış optimum blokların araması atlanır; son birleşik graf yine bağımsız planarlık kontrolünden geçer. Değişen, bölünen veya birleşen bloklar ortak kenarlar üzerinden eşleştirilir. Eski çözüm parçaları yalnız mevcut kenarlara indirgenir, adaylar oracle ile doğrulanır; birleşim otomatik olarak düzlemsel kabul edilmez. Yalnız tamamen mevcut graf içinde kalan Kuratowski sertifikaları aktarılır. Eski üst sınır yalnız birebir aynı blokta geçerlidir. Arama bütçesi optimumluğu henüz kanıtlanmamış bloklara ayrılır; warm start için blok bütçesinin %20'si hedeflenir. `reuse=False` veya `disabled=['incremental']` cache okuma/yazmayı kapatır. Cache process-local ve içerik tabanlıdır; geçmiş farklı graflardan da geçerli parçalar kullanılabilir. Blok ayrıştırması her çağrıda yeniden hesaplanır: tam dinamik planarlık veri yapısı değildir. API `incremental` ve blok kayıtları yeniden kullanımı raporlar. Hızlanma R12 deneylerinde ölçülecektir.


### R11 — Interactive Research Laboratory

Yeni Araştırma laboratuvarı ekranı gerçek K-ADAPT/özel hibrit yanıtından blok, Kuratowski sertifikası, üst-alt sınırlar, operatör telemetrisi ve kayıtlı karar izini gösterir. Özel hibrit blok kayıtları son K-ADAPT aşamasına aittir; aşamalar arası iz tek blok grafiği olarak çizilmez. Sertifika çizimi inceleme amaçlıdır, düzlemsel çizim değildir. Kontrollü tek bileşen ablation iki gerçek API çağrısı çalıştırır: tüm bileşenler ve seçili bileşen kapalı. Graf, tohum, bütçe, strateji ve iterasyonlar sabit; çizim optimizasyonu ve blok cache iki koşulda kapalıdır. Fast stratejide ILP ablation reddedilir. Durdurma yalnız sonraki istekleri engeller; çalışan sunucu işlemini kesmez. Karşılaştırma ve tek çözüm ayarları başlangıçta snapshot alınır, graf değişirse eski sonuçlar gösterilmez. JSON dışa aktarım gerçek istekleri ve sonuçları içerir. Yeni Chromium Playwright CI işi canlı yerel sunucu üzerinden kullanıcı akışını sınar; npm yalnız CI/geliştirme için gereklidir. Tek tekrar bilimsel benchmark değildir; R12 istatistiksel değerlendirmeyi ele alır.


## V5 sürüm adayı (R13)

Uygulama sürümü 5.0.0, araştırma algoritması K-ADAPT V2 olarak adlandırılır. `surum.py` API ve paketleme sürüm kaynağıdır. R01–R12 algoritmik katmanları korunur; kısa bütçede hızlı başlangıç portföyü pahalı karşı örnek çıkarımından önce çalışır. LDT ve Delta başlangıç istekleri boolean planarlık kontrolü kullanır; sonraki arama sertifika öğrenmeye devam eder. Bu değişikliğin kalite/hız etkisi yeni deneylerle ölçülmelidir. [V5 sürüm kabul protokolü](docs/R13_RELEASE.md) ve [benchmark protokolü](docs/R12_BENCHMARK.md). V5 henüz yayımlanmadı; PR üzerinde EXE ve taşınabilir paket yalnız CI artifact olarak hazırlanır. Tam benchmark ve karşılaştırmalı bilimsel sonuçlar yayın öncesi ayrı değerlendirilmelidir.


### R14.02 — Karmaşıklığa duyarlı blok bütçesi

`blok_butcesi.py` varsayılan `weighted` politikada basit grafın küçük düzlemsel bloklarını doğrudan, diğer blokları boolean planarlık kontrolüyle ön sınıflandırır. Düzlemsel ve birebir önbellekte optimum bloklar sıfır arama ağırlığı alır. Kalan bloklar kenar sayısı + iki kat Euler fazlası ile ağırlıklandırılır; kullanılmayan süre sonraki bloklara kalır. Ön sınıflandırma ve son doğrulama bütçeye dahildir, süre garantisi yumuşaktır. `optimize(..., block_budget='equal')` ve K-ADAPT API alanı `block_budget` eski eşit dağıtımı korur. Özel hibrit aşamaları varsayılan ağırlıklı politikayı kullanır. API/arayüz blok bazlı ayrılan/gerçek süreyi gösterir. Ayrı `benchmarks/block_budget_benchmark.py` aynı kaynak kodda, aynı graf/seed/bütçe ile iki politikayı kıyaslar. Ağırlık formülü deneysel; sertifika çıkarımı R14.03'e bırakılmıştır. [R14.02 protokolü](docs/R14_02_BLOCK_BUDGET.md).


### R14.03 — Sertifika çıkarma bütçesi

`engel_butcesi.py` sertifika aramasına blok süresinin en çok %25’ini ayırmayı hedefler. Tamamlanmamış sertifikalar atılır. Basit düzlemsellik kontrolleri adayları tek başına eleyebilir. `witness_policy='eager'` eski yöntemi korur. Bütçeli çıkarım içindeki ek çağrılar `witness_internal_calls` ile sayılır. NetworkX’in eager iç çağrıları bu sayıya dahil değildir. [Protokol](docs/R14_03_WITNESS_BUDGET.md)

### R14.04 — Uyarlamalı başlangıç portföyü

`baslangic_portfoyu.py` her blokta yöntem başına en fazla iki çağrı yapar. İlk tercih LDT ve ΔSearch yönündedir. Sonraki paylar geçerli kaliteye, süreye ve blok büyüklüğüne göre belirlenir. Portföy payı %45’tir. Varsayılan `adaptive`, tarihsel karşılaştırmalarda `fixed` kullanılır. API süre, kazanım, ödül ve tahsisi raporlar. [Protokol](docs/R14_04_PORTFOLIO.md)

### R14.05 — Bağlama duyarlı kontrolcü

Varsayılan `controller_policy='contextual'` optimumluk açığı, ölçülen maliyet ve üstel ortalamayı kullanır. Katkısız işlemleri geçici olarak durdurur ve ILP süresini izler. `legacy` R08 davranışını korur. Bu seçimler sezgiseldir. Matematiksel sınırları değiştirmez ve kesin süre garantisi sağlamaz. [Protokol](docs/R14_05_CONTROLLER.md)

### R14.06 — Performans regresyonu

Aynı ortamda gerçek R13 kaynak sürümü, beş kümülatif politika ve LDT/Delta referansları karşılaştırılır. Ayrı enstrümantasyonlu koşular gerçek global feasible incumbent kayıtlarını üretir; bağımsız bütçe noktaları anytime izi olarak sunulmaz. Yeni sentetik test grafı örnekleri geliştirme graflarından ayrı etiketlenir. [Deney protokolü](docs/R14_06_REGRESSION.md).


### R14.07 — Sabitlenmiş tam akademik karşılaştırma

Ayrı araştırma workflow'u 3.825 orijinal ve 1.020 yeni sentetik test deneyi çalıştırır. Aynı seri ortam, ayrı cohort istatistikleri, bağımsız kenar/planarlık denetimi ve ham kayıtlar; tam rapor yalnız eksiksiz ve geçerli matristen üretilir. [R14.07 protokolü](docs/R14_07_FULL_ACADEMIC.md). Release veya performans üstünlüğü iddiası yoktur.
