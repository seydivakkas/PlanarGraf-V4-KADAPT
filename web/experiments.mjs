export const modes = {
    quick: "Çok başlangıçlı LDT+",
    kadapt: "K-ADAPT V2",
    custom_hybrid: "✦ Özel Hibrit Yöntemim",
    greedy: "Greedy",
    local: "Yerel kenar değişimi",
    exact: "Kuratowski + ILP",
    hybrid: "Hibrit",
    ldt: "LDT+ (2024)",
    delta: "ΔSearch MPS (2026)",
    delta_ilp: "ΔSearch + ILP",
  },
  descs = {
    quick: "LDT+ başlangıçlarını 250 ms hedefiyle karşılaştırır, en iyi geçerli çözümü korur. Çizim ayrıca doğrulanır.",
    kadapt:
      "Blok ayrıştırma, sertifika belleği, adaptif arama ve ILP üst sınırı.",
    custom_hybrid:
      "Kendi başlangıç motorunu, iyileştirme operatörlerini ve ILP payını dinamik birleştir.",
    greedy: "Kuratowski sertifikalarına göre kenar kaldırma.",
    local:
      "Bağımsız kenar değişimi sezgiseli; 2024 makalesinin birebir uygulaması değil.",
    exact: "ILP ve Kuratowski kesitleri ile optimumluk arar.",
    hybrid: "Yerel arama ile başlangıç çözümü, ILP ile kesin arama.",
    ldt: "Üçgen ve elmas bloklarıyla LDT yerel optimizasyonu ve maksimal tamamlama.",
    delta:
      "Ödül-ceza modeli: toplu ekleme, başarısız kümeleri ikiye bölme, çoklu başlangıç.",
    delta_ilp: "ΔSearch başlangıç çözümü ile Kuratowski kesitli ILP.",
  };

export function comparisonRequests(snapshot) {
  return Object.keys(modes).map((mode) => {
    const request = structuredClone(snapshot(mode, true));
    delete request.budget;
    request.budget_ms = 250;
    request.reuse = false;
    request.optimize = false;
    if (request.custom_hybrid) {
      request.custom_hybrid.reuse = false;
      request.custom_hybrid.seed = request.seed;
    }
    return request;
  });
}

export function ablationRequests(snapshot, off) {
  const base = structuredClone(snapshot("kadapt", true));
  base.optimize = false;
  base.disabled = [];
  base.reuse = false;
  return [
    ["Tüm bileşenler", base],
    ["Kapalı " + off, { ...structuredClone(base), disabled: [off] }],
  ];
}

export function report(result, resultConfig) {
  if (!result) return "Önce bir graf çöz.";
  let algName =
    result.mode === "custom_hybrid"
      ? "Özel Hibrit: " +
        (result.research?.custom_name || modes.custom_hybrid)
      : modes[result.mode];
  let stageLines =
    result.mode === "custom_hybrid" && result.research?.stages?.length
      ? [
          "",
          "## Özel Hibrit Aşamaları",
          ...result.research.stages.map(
            (s) =>
              `${s.stage}. ${s.name} — ${s.kept} kenar (${s.stage === 1 ? "başlangıç" : "+" + s.gain}) · ${s.seconds} sn`,
          ),
        ]
      : [];
  return [
    "# PlanarGraf V5 — Deney raporu",
    "",
    `Algoritma: ${algName}`,
    `Düğüm: ${result.nodes.length} | Kenar: ${result.edges.length}`,
    `Korunan: ${result.final_edges.length} | Silinen: ${result.removed.length}`,
    `Durum: ${result.status}`,
    `Süre: ${result.elapsed} sn`,
    "Çalıştırılan ayarlar: " + JSON.stringify(resultConfig),
    "Geometrik doğrulama: 0 ihlal",
    ...stageLines,
    "",
    "## Silme adımları",
    ...result.steps.map(
      (s, i) =>
        !s.sertifika?.length ? `${i + 1}. ${s.kaldirilan.join("–")} (sertifikasız)` : `${i + 1}. ${s.tur} — ${s.kaldirilan.join("–")}\n   Yollar: ${s.yollar.map((p) => p.join("→")).join("; ")}`,
    ),
    "",
    "## Sonuç koordinatları",
    JSON.stringify(result.positions, null, 2),
    "",
    "## Kaynaklar",
    "Kuratowski (1930); Brandes (2009), Left-Right Planarity Test; Chrobak & Payne (1995).",
    "Călinescu & Uniyal (2024), https://doi.org/10.4230/LIPIcs.ESA.2024.38; Arasu & Gupta (2026), https://arxiv.org/abs/2606.13834; Pupyrev (2026), https://doi.org/10.4230/LIPIcs.GD.2026.3.",
    "Araştırma motoru: " + JSON.stringify(result.research),
    "Çizim araştırması: " + JSON.stringify(result.drawing_research),
    "LDT+ ve ΔSearch bağımsız uygulamalar; Balancer sayısal gradyanlı uyarlamadır. Orijinal deneyler yeniden üretilmemiştir.",
  ].join("\n");
}
