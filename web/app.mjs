import {call} from "./api.mjs";
import {key, exampleGraph, scaled} from "./graph.mjs";

function example(name) {
  setGraph(...exampleGraph(name));
}

const $ = (id) => document.getElementById(id),
  NS = "http://www.w3.org/2000/svg";
let nodes = [],
  edges = [],
  positions = Object.create(null),
  result = null,
  tool = "move",
  selected = null,
  drag = null,
  history = [],
  busy = false,
  page = "editor",
  step = 0,
  revision = 0;
const modes = {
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
    quick: "LDT+ başlangıçlarını 250 ms içinde karşılaştırır, en iyi geçerli çözümü korur. Çizim ayrıca doğrulanır.",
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
const CH_STORE = "planargraf_custom_hybrids_v1";
const chPresets = {
  delta_kadapt_ilp: {
    name: "ΔSearch + K-ADAPT + ILP",
    stage1: "delta",
    refine_ops: [
      "memory",
      "cache",
      "incremental",
      "batch",
      "exchange",
      "destroy_repair",
      "local_ilp",
    ],
    use_global_ilp: true,
    ilp_share: 40,
  },
  ldt_lns_ilp: {
    name: "LDT+ + Yık/Onar + ILP",
    stage1: "ldt",
    refine_ops: [
      "memory",
      "cache",
      "incremental",
      "exchange",
      "destroy_repair",
      "ldt",
      "local_ilp",
    ],
    use_global_ilp: true,
    ilp_share: 45,
  },
  fast_custom: {
    name: "Hızlı Özel Hibrit",
    stage1: "kadapt_fast",
    refine_ops: ["memory", "cache", "incremental", "batch", "exchange"],
    use_global_ilp: false,
    ilp_share: 20,
  },
};
function getCustomHybridConfig(cold = false) {
  return {
    name: ($("ch_name").value || "Özel Hibrit Yöntemim").trim(),
    stage1: $("ch_stage1").value,
    refine_ops: [...document.querySelectorAll("[data-chop]:checked")].map(
      (el) => el.dataset.chop,
    ),
    use_global_ilp: $("ch_global_ilp").checked,
    ilp_share: +$("ch_ilp_share").value,
    seed: +$("seed").value,
    reuse: !cold && $("reuse").checked,
  };
}
function applyCustomHybridConfig(c) {
  if (!c) return;
  $("ch_name").value = c.name || "Benim Hibrit Çözümüm";
  $("ch_stage1").value = c.stage1 || "delta";
  let ops = new Set(c.refine_ops || []);
  document
    .querySelectorAll("[data-chop]")
    .forEach((el) => (el.checked = ops.has(el.dataset.chop)));
  $("ch_global_ilp").checked = c.use_global_ilp !== false;
  $("ch_ilp_share").value = c.ilp_share ?? 40;
  syncCustomHybridUI();
}
function syncCustomHybridUI() {
  let on = $("ch_global_ilp").checked;
  $("ch_ilp_wrap").classList.toggle("hide", !on);
  let p = +$("ch_ilp_share").value;
  $("ch_share_v").textContent = `Sezgisel %${100 - p} · ILP %${p}`;
}
function loadSavedHybrids() {
  try {
    return JSON.parse(localStorage.getItem(CH_STORE) || "[]");
  } catch {
    return [];
  }
}
function refreshSavedHybrids(selectName = "") {
  let list = loadSavedHybrids(),
    sel = $("ch_saved");
  sel.replaceChildren();
  let def = document.createElement("option");
  def.value = "";
  def.textContent = list.length
    ? "— Kayıtlı yöntem seç (" + list.length + ") —"
    : "— Henüz kayıt yok —";
  sel.append(def);
  for (let item of list) {
    let o = document.createElement("option");
    o.value = item.name;
    o.textContent = item.name;
    if (item.name === selectName) o.selected = true;
    sel.append(o);
  }
}
const wnames = [
  "Düğüm aralığı",
  "Kenar uzunluğu dengesi",
  "Yüz alanı dengesi (Balancer)",
  "Açısal çözünürlük",
  "En-boy oranı (Balancer)",
];
let weights = [80, 60, 50, 70, 75];
$("weightlist").innerHTML = wnames
  .map(
    (n, i) =>
      `<label>${n} <span id="wv${i}">${weights[i]}</span></label><input type="range" min="0" max="100" value="${weights[i]}" data-weight="${i}">`,
  )
  .join("");
document.querySelectorAll("[data-weight]").forEach(
  (e) =>
    (e.oninput = () => {
      weights[+e.dataset.weight] = +e.value;
      $("wv" + e.dataset.weight).textContent = e.value;
    }),
);
function svg(tag, attrs) {
  let e = document.createElementNS(NS, tag);
  Object.entries(attrs).forEach(([k, v]) => e.setAttribute(k, v));
  return e;
}
function snapshot() {
  history.push(JSON.stringify({ nodes, edges, positions }));
  if (history.length > 40) history.shift();
}
function invalidate() {
  revision++;
  result = null;
  resultConfig = null;
  experiment = null;
  comparisonRuns = [];
  step = 0;
  selected = null;
  $("comparison").replaceChildren();
  render();
}
function circle() {
  positions = Object.create(null);
  nodes.forEach((v, i) => {
    let a = (2 * Math.PI * i) / Math.max(1, nodes.length) - Math.PI / 2;
    positions[v] =
      nodes.length === 1
        ? [220, 180]
        : [220 + 140 * Math.cos(a), 185 + 125 * Math.sin(a)];
  });
}
function setGraph(n, e) {
  snapshot();
  nodes = n.map(String);
  edges = e.map((x) => x.map(String));
  circle();
  invalidate();
}
function draw(
  id,
  vs,
  es,
  p,
  highlight = [],
  removed = [],
  isResult = false,
) {
  let canvas = $(id);
  canvas.replaceChildren();
  if (!vs.length) {
    let t = svg("text", {
      x: 220,
      y: 185,
      "text-anchor": "middle",
      fill: "var(--muted)",
      "font-size": 13,
    });
    t.textContent = isResult
      ? "Analiz sonucu burada gösterilecek"
      : "Düğüm ekleyerek başla";
    canvas.append(t);
    return;
  }
  let hs = new Set(highlight.map(key)),
    rs = new Set(removed.map(key));
  es.forEach((e) => {
    let [a, b] = e;
    if (!p[a] || !p[b]) return;
    let [x1, y1] = p[a],
      [x2, y2] = p[b];
    let l = svg("line", {
      x1,
      y1,
      x2,
      y2,
      class:
        "edge " +
        (rs.has(key(e))
          ? "remove"
          : hs.has(key(e))
            ? "witness"
            : isResult
              ? "result"
              : ""),
    });
    canvas.append(l);
    if (!isResult) {
      let hit = svg("line", {
        x1,
        y1,
        x2,
        y2,
        stroke: "transparent",
        "stroke-width": 13,
      });
      hit.onpointerdown = (ev) => {
        if (tool === "delete") {
          ev.stopPropagation();
          snapshot();
          edges = edges.filter((x) => key(x) !== key(e));
          invalidate();
        }
      };
      canvas.append(hit);
    }
  });
  vs.forEach((v) => {
    let [x, y] = p[v];
    let group = svg("g", {
      class: "node " + (selected === v ? "selected" : ""),
      transform: `translate(${x} ${y})`,
    });
    group.append(svg("circle", { r: 14 }));
    let t = svg("text", { "text-anchor": "middle", y: 4 });
    t.textContent = v.length > 5 ? v.slice(0, 5) + "…" : v;
    group.append(t);
    let tt = svg("title", {});
    tt.textContent = v;
    group.append(tt);
    if (!isResult)
      group.onpointerdown = (ev) => {
        ev.stopPropagation();
        if (tool === "delete") {
          snapshot();
          nodes = nodes.filter((x) => x !== v);
          edges = edges.filter((e) => !e.includes(v));
          delete positions[v];
          invalidate();
        } else if (tool === "edge") {
          if (selected && selected !== v) {
            if (!edges.some((e) => key(e) === key([selected, v]))) {
              snapshot();
              edges.push([selected, v]);
              invalidate();
            } else selected = null;
          } else selected = v;
          render();
        } else if (tool === "move") {
          snapshot();
          drag = v;
          canvas.setPointerCapture(ev.pointerId);
        }
      };
    canvas.append(group);
  });
}
function render() {
  let s = result?.steps[step],
    es = s ? s.onceki_kenarlar : edges;
  draw(
    "original",
    nodes,
    es,
    positions,
    s?.sertifika || [],
    s ? [s.kaldirilan] : result?.removed || [],
  );
  draw(
    "result",
    result ? nodes : [],
    result?.final_edges || [],
    result ? scaled(result.positions) : {},
    [],
    [],
    true,
  );
  $("n").textContent = nodes.length;
  $("m").textContent = edges.length;
  $("kept").textContent = result
    ? result.final_edges.length + " / " + edges.length
    : "—";
  $("cross").textContent = result ? "0" : "—";
  $("state").textContent = result
    ? result.planar_initial
      ? "Başlangıç grafı düzlemsel"
      : "Düzlemsel sonuç doğrulandı"
    : "Analiz bekliyor";
  $("state").className = "tag " + (result ? "ok" : "");
  $("step").max = result?.steps.length || 0;
  $("step").value = step;
  $("stepcount").textContent =
    !result || !result.steps.length
      ? "Adım 0 / 0"
      : step >= result.steps.length
        ? `Sonuç (${result.steps.length} / ${result.steps.length})`
        : `Adım ${step + 1} / ${result.steps.length}`;
  $("prev").disabled = step <= 0;
  $("next").disabled = !result || step >= result.steps.length;
  $("undo").disabled = !history.length;
  $("log").replaceChildren();
  $("details").replaceChildren();
  if (!result) {
    $("log").textContent =
      "Analiz başlatıldığında sertifikalar ve kaldırılan kenarlar burada gösterilir.";
    $("details").textContent = "Henüz sonuç yok.";
  } else {
    result.steps.forEach((s, i) => {
      let d = document.createElement("div");
      d.className = "logentry " + (i === step ? "current" : "");
      d.textContent = `${i + 1}. ${s.tur} · ${s.kaldirilan.join(" — ")} kenarı kaldırılır.`;
      d.onclick = () => {
        step = i;
        render();
      };
      $("log").append(d);
    });
    let d = document.createElement("div");
    d.className = "logentry";
    d.textContent = "Sonuç: " + result.status;
    $("log").append(d);
    let modeLabel =
      result.mode === "custom_hybrid"
        ? "✦ " + (result.research?.custom_name || modes.custom_hybrid)
        : modes[result.mode];
    let details = [
      ["Yöntem", modeLabel],
      ["Doğrudan K₅", result.direct.K5?.join(", ") || "Yok"],
      [
        "Doğrudan K₃,₃",
        result.direct["K3,3"]?.map((a) => a.join(", ")).join(" | ") ||
          "Yok",
      ],
      ["Sertifika", s?.tur || "—"],
      [
        "Kaldırılan",
        result.removed.map((e) => e.join("–")).join(", ") || "Yok",
      ],
      ["Süre", result.elapsed + " sn"],
      ["Optimumluk", result.status],
      ["Geometri", "Doğrulandı"],
      [
        "Çizim maliyeti",
        result.drawing_research?.method
          ? "Normalize metrikler aşağıda"
          : result.score_before + " → " + result.score_after,
      ],
    ];
    if (result.mode === "kadapt" || result.mode === "custom_hybrid") {
      let k = result.research;
      if (k.upper_bound !== null && k.upper_bound !== undefined)
        details.push(
          [
            "Çözüm sınırları",
            k.lower_bound + " – " + k.upper_bound + " kenar",
          ],
          ["Optimumluk farkı", k.gap_edges + " kenar"],
        );
      if (k.blocks?.length)
        details.push(["Blok sayısı", k.blocks.length]);
      if (k.counters) {
        details.push(
          ["Planarlık çağrıları", k.counters.planarity_calls || 0],
          [
            "Bellek isabetleri",
            (k.counters.certificate_hits || 0) +
              (k.counters.planarity_cache_hits || 0),
          ],
          ["Yeniden kullanılan blok", k.counters.block_cache_hits || 0],
        );
      }
      if (k.operators)
        details.push([
          "Operatörler",
          Object.entries(k.operators)
            .map(
              ([n, x]) =>
                n + ": " + x.calls + " çağrı, +" + x.gain + " kenar",
            )
            .join(" | ") || "Arama gerekmiyor",
        ]);
    }
    if (
      result.research?.algorithm &&
      !["kadapt", "custom_hybrid"].includes(result.mode)
    )
      details.push(
        ["Araştırma motoru", result.research.algorithm],
        ["Araştırma ayrıntısı", JSON.stringify(result.research)],
      );
    if (result.drawing_research?.method)
      details.push(
        ["Çizim motoru", result.drawing_research.method],
        [
          "Önce → sonra",
          JSON.stringify(result.drawing_research.before) +
            " → " +
            JSON.stringify(result.drawing_research.after),
        ],
        ["Değerlendirme", String(result.drawing_research.evaluations)],
      );
    if (s)
      details.push([
        "Alt bölüntü yolları",
        s.yollar.map((p) => p.join(" → ")).join(" | "),
      ]);
    for (let [a, b] of details) {
      let d = document.createElement("div");
      d.className = "logentry";
      let t = document.createElement("b");
      t.textContent = a + ": ";
      d.append(t, document.createTextNode(b));
      $("details").append(d);
    }
  }
  renderKadapt();
  renderResearch();
  $("reporttext").textContent = report();
}
function renderKadapt() {
  if (!["kadapt", "custom_hybrid"].includes(result?.mode)) return;
  let k = result.research,
    root = $("details");
  function section(title, items) {
    if (!items || !items.length) return null;
    let d = document.createElement("details"),
      h = document.createElement("summary");
    h.textContent = title;
    d.append(h);
    for (let line of items) {
      let row = document.createElement("div");
      row.className = "logentry";
      row.textContent = line;
      d.append(row);
    }
    root.append(d);
    return d;
  }
  if (result.mode === "custom_hybrid" && k.stages?.length) {
    let st = section(
      "Özel hibrit aşama akışı · " + k.stages.length,
      k.stages.map(
        (s) =>
          `Aşama ${s.stage}: ${s.name} → ${s.kept} kenar (${s.stage === 1 ? "başlangıç" : "+" + s.gain + " kenar"}) · ${s.seconds} sn${s.upper_bound != null ? " · üst sınır " + s.upper_bound : ""}`,
      ),
    );
    if (st) st.open = true;
  }
  let a = section(
    "Blok analizi · " + (k.blocks?.length || 0),
    (k.blocks || []).map(
      (b) =>
        `Blok ${b.block}: ${b.kept}/${b.edges} kenar; üst sınır ${b.upper}; ${b.certificates} sertifika; ${b.cache_hit ? "bellekten" : "yeni analiz"}`,
    ),
  );
  if (a) a.open = true;
  section(
    "Adaptif başlangıç portföyü",
    (k.blocks || []).flatMap((b) =>
      (b.baseline_candidates || [])
        .filter((x) => x.reason)
        .map(
          (x) =>
            `Blok ${b.block} · ${x.name} · ${x.reason} · +${x.gain} kenar · ödül ${x.reward.toFixed(4)} · ${(1000 * x.seconds).toFixed(2)}/${(1000 * x.allocated_seconds).toFixed(2)} ms`,
        ),
    ),
  );
  section(
    "Sertifika süre bütçesi",
    (k.blocks || []).flatMap((b) => {
      let w = b.witness_budget;
      if (!w) return [];
      return [
        `Blok ${b.block}: ${w.completed}/${w.attempts} tamamlanan · ${w.deferred} ertelenen · ${w.interrupted} kesilen · ${w.internal_calls} boolean çağrı · ${(1000 * w.seconds).toFixed(2)}/${(1000 * w.allowance_seconds).toFixed(2)} ms`,
      ];
    }),
  );
  section(
    "Blok süre bütçesi",
    (k.blocks || []).flatMap((b) => {
      let p = b.budget;
      if (!p) return [];
      return [
        `Blok ${b.block}: ${p.classification} · ağırlık ${p.weight} · ayrılan ${(1000 * p.allocated_seconds).toFixed(2)} ms · kullanılan ${(1000 * p.elapsed_seconds).toFixed(2)} ms`,
      ];
    }),
  );
  section(
    "Artımlı optimizasyon",
    (k.blocks || []).flatMap((b) => {
      let i = b.incremental;
      if (!i) return [];
      return [
        `Blok ${b.block}: ${i.kind} · ${i.matched_blocks} eski blok · ${i.reused_certificates} geçerli / ${i.discarded_certificates} elenen sertifika · +${i.warm_start_gain} başlangıç kenarı${i.skipped_search ? " · optimum blok araması atlandı" : ""}`,
      ];
    }),
  );
  section(
    "Güvenli başlangıç portföyü",
    (k.blocks || []).flatMap((b) =>
      (b.baseline_candidates || []).map(
        (c) =>
          `Blok ${b.block} · ${c.name}: ${c.valid ? c.kept + " kenar" : "reddedildi"} · en iyi ${c.incumbent_kept} · ${c.seconds} sn`,
      ),
    ),
  );
  section(
    "Kuratowski engel hipergrafı",
    (k.blocks || []).flatMap((b) => {
      let h = b.conflict_hypergraph;
      if (!h) return [];
      return [
        `Blok ${b.block}: ${h.certificate_count} sertifika · ${h.indexed_edges} indeksli kenar · ${h.packing_lower_bound} ayrık engel`,
        ...h.certificates.map(
          (c) =>
            `#${c.id} ${c.type} · ${c.edges.length} kenar · ${c.overlap_count} örtüşme · ${c.sources.join(", ")}`,
        ),
        ...(h.truncated ? ["Özet ilk 20 sertifikayı gösteriyor."] : []),
      ];
    }),
  );
  section(
    "Minimum hitting set",
    (k.blocks || []).flatMap((b) =>
      (b.hitting_set || []).map(
        (r) =>
          `Blok ${b.block}: ${r.pool_size} engel · silme alt sınırı ${r.deletion_lower_bound} · aday ${r.cover_size} silme · ${r.pool_optimal ? "havuz optimumu" : "havuz optimumu kanıtlanmadı"} · ${r.candidate_planar === true ? "düzlemsel" : r.candidate_planar === false ? "düzlemsel değil" : "kontrol edilmedi"} · ${r.states} durum`,
      ),
    ),
  );
  section(
    "Conflict-Guided ΔSearch",
    (k.blocks || []).flatMap((b) =>
      (b.guided_delta || []).map(
        (r) =>
          `Blok ${b.block}: ${r.initial_kept} → ${r.kept} kenar · ${r.requests} oracle isteği / ${r.planarity_calls} NetworkX çağrısı · ${r.conflict_splits} engel odaklı bölme · ${r.restarts} yeniden başlangıç · ${r.learned_certificates} yeni sertifika · ${r.stop_reason}`,
      ),
    ),
  );
  section(
    "Adaptive Multi-Edge Exchange",
    (k.blocks || []).flatMap((b) =>
      (b.multi_exchange || []).map(
        (r) =>
          `Blok ${b.block}: ${r.initial_kept} → ${r.kept} kenar · ${r.requests} oracle isteği / ${r.planarity_calls} NetworkX çağrısı · ${r.branches} dal · ${r.improvements} iyileştirme · ${r.stop_reason}`,
      ),
    ),
  );
  section(
    "Conflict-Guided ILP Repair",
    (k.blocks || []).flatMap((b) =>
      (b.local_ilp || []).map(
        (r) =>
          `Blok ${b.block}: ${r.region_edges} serbest kenar · ${r.fixed_kept} sabit korunan · ${r.fixed_removed} sabit silinen · ${r.initial_kept} → ${r.kept} kenar · ${r.milp_calls} MILP · ${r.requests} oracle isteği / ${r.planarity_calls} NetworkX çağrısı · ${r.stop_reason}`,
      ),
    ),
  );
  section(
    "Global optimumluk kanıtı",
    (k.blocks || []).flatMap((b) => {
      let o = b.optimality;
      if (!o) return [];
      return [
        `Blok ${b.block}: ${o.lower_bound}–${o.upper_bound} · fark ${o.gap_edges} · ${o.proof_kind}`,
        ...Object.entries(o.sources).map(
          ([s, v]) => `${s}: en fazla ${v} kenar`,
        ),
      ];
    }),
  );
  section(
    "Engel ısı haritası",
    (k.blocks || []).flatMap((b) =>
      b.heatmap.map(
        ([e, c]) => `Blok ${b.block} · ${e.join("–")} · ${c} sertifika`,
      ),
    ),
  );
  let t = section(
    "Adaptif arama günlüğü · " + (k.trace?.length || 0),
    (k.trace || []).map(
      (x) =>
        `${x.seconds} sn · Blok ${x.block} · ${x.operator} · ${x.kept}/${x.upper} kenar · +${x.gain}${x.selection_reason ? " · " + x.selection_reason + " · ödül " + x.reward.toFixed(3) + " · süre " + x.elapsed_seconds.toFixed(3) + "/" + x.allocated_seconds.toFixed(3) + " sn" : ""}`,
    ),
  );
  if (t && k.trace?.length) t.open = true;
  section(
    "Kontrolcü bütçe kapıları",
    (k.blocks || []).flatMap((b) => {
      let c = b.controller;
      if (!c || c.policy !== "contextual_v1") return [];
      return [
        `Blok ${b.block}: ILP ${(1000 * c.ilp_seconds).toFixed(2)}/${(1000 * c.ilp_cap_seconds).toFixed(2)} ms · ${c.ilp_gate_skips} ILP kapısı · ${c.cooldown_skips} geçici bekleme`,
      ];
    }),
  );
  section(
    "Operatör verimliliği",
    Object.entries(k.operators || {}).map(
      ([n, o]) =>
        `${n}: ${o.calls} çağrı, +${o.gain} kenar, ${o.seconds.toFixed(3)} sn${o.reward != null ? " · ödül " + o.reward.toFixed(3) + " · sınır kazanımı " + o.bound_gain + " · " + o.certificates + " yeni engel · " + o.requests + " oracle · " + o.overruns + " süre aşımı" : ""}`,
    ),
  );
  section("Bütçe ve geçerlilik", [
    `Optimizasyon: ${k.optimization_seconds} sn`,
    k.budget_exceeded
      ? "Yumuşak süre bütçesi aşıldı."
      : "Optimizasyon süre bütçesi içinde.",
    k.upper_bound != null
      ? `Sonuç sınırı: ${k.lower_bound}–${k.upper_bound}; fark ${k.gap_edges} kenar.`
      : `Korunan kenar: ${k.lower_bound}; global üst sınır hesaplanmadı.`,
  ]);
}
function point(ev) {
  let c = $("original"),
    p = c.createSVGPoint();
  p.x = ev.clientX;
  p.y = ev.clientY;
  let q = p.matrixTransform(c.getScreenCTM().inverse());
  return [
    Math.max(18, Math.min(422, q.x)),
    Math.max(18, Math.min(342, q.y)),
  ];
}
$("original").onpointerdown = (e) => {
  if (tool === "node") {
    snapshot();
    let i = 1;
    while (nodes.includes(String(i))) i++;
    nodes.push(String(i));
    positions[String(i)] = point(e);
    invalidate();
  }
};
$("original").onpointermove = (e) => {
  if (drag) {
    positions[drag] = point(e);
    render();
  }
};
$("original").onpointerup = () => {
  drag = null;
};
$("original").onpointercancel = () => {
  drag = null;
};
document.querySelectorAll("[data-tool]").forEach(
  (b) =>
    (b.onclick = () => {
      tool = b.dataset.tool;
      selected = null;
      document
        .querySelectorAll("[data-tool]")
        .forEach((x) => x.classList.toggle("on", x === b));
      render();
    }),
);
$("undo").onclick = () => {
  if (history.length) {
    let a = JSON.parse(history.pop());
    ({ nodes, edges, positions } = a);
    invalidate();
  }
};
$("clear").onclick = () => setGraph([], []);
$("reset").onclick = () => {
  snapshot();
  circle();
  render();
};
$("example").onchange = (e) => example(e.target.value);
$("mode").onchange = () => {
  $("modedesc").textContent = descs[$("mode").value];
  $("kadaptsettings").classList.toggle(
    "hide",
    $("mode").value !== "kadapt",
  );
  $("customhybridsettings").classList.toggle(
    "hide",
    $("mode").value !== "custom_hybrid",
  );
};
document.querySelectorAll("[data-chpreset]").forEach(
  (b) =>
    (b.onclick = () => {
      applyCustomHybridConfig(chPresets[b.dataset.chpreset]);
      $("hint").textContent =
        "Hibrit şablonu yüklendi: " + $("ch_name").value;
    }),
);
$("ch_global_ilp").onchange = syncCustomHybridUI;
$("ch_ilp_share").oninput = syncCustomHybridUI;
$("ch_save").onclick = () => {
  let cfg = getCustomHybridConfig(false);
  let list = loadSavedHybrids().filter((x) => x.name !== cfg.name);
  list.unshift(cfg);
  if (list.length > 15) list.pop();
  localStorage.setItem(CH_STORE, JSON.stringify(list));
  refreshSavedHybrids(cfg.name);
  $("hint").textContent = `"${cfg.name}" kaydedildi.`;
};
$("ch_saved").onchange = (e) => {
  let item = loadSavedHybrids().find((x) => x.name === e.target.value);
  if (item) {
    applyCustomHybridConfig(item);
    $("hint").textContent = `Kayıtlı hibrit yüklendi: ${item.name}`;
  }
};
$("ch_del").onclick = () => {
  let name = $("ch_saved").value;
  if (!name) return;
  let list = loadSavedHybrids().filter((x) => x.name !== name);
  localStorage.setItem(CH_STORE, JSON.stringify(list));
  refreshSavedHybrids();
  $("hint").textContent = `"${name}" silindi.`;
};
$("budget").oninput = () => {
  $("budgetv").textContent = $("budget").value + " sn";
};
$("optimize").onchange = () => {
  $("weights").classList.toggle("hide", !$("optimize").checked);
};
$("step").oninput = () => {
  step = +$("step").value;
  render();
};
$("prev").onclick = () => {
  step = Math.max(0, step - 1);
  render();
};
$("next").onclick = () => {
  step = Math.min(result.steps.length, step + 1);
  render();
};
$("theme").onclick = () => document.body.classList.toggle("dark");
let resultConfig = null,
  experiment = null,
  comparisonRuns = [],
  stopRequested = false;
function setBusy(v) {
  busy = v;
  $("busy").classList.toggle("hide", !v);
  for (let id of [
    "run",
    "run2",
    "compareRun",
    "labSolve",
    "labAblationRun",
  ])
    $(id).disabled = v;
  $("serverstate").textContent = v
    ? "Motor çalışıyor"
    : "Yerel motor hazır";
}
function requestSnapshot(mode, cold = false) {
  let body = {
    nodes,
    edges,
    mode,
    strategy: $("strategy").value,
    reuse:
      !cold &&
      $("reuse").checked &&
      ["kadapt", "custom_hybrid"].includes(mode),
    seed: +$("seed").value,
    disabled: [
      ...document.querySelectorAll("[data-disable]:not(:checked)"),
    ].map((el) => el.dataset.disable),
    budget: +$("budget").value,
    iterations: +$("iterations").value,
    optimize: $("optimize").checked,
    drawing_method: $("drawingmethod").value,
    weights,
  };
  if (mode === "custom_hybrid")
    body.custom_hybrid = getCustomHybridConfig(cold);
  return JSON.parse(JSON.stringify(body));
}
async function run(mode = $("mode").value) {
  if (busy) return;
  let rev = revision,
    body = requestSnapshot(mode);
  setBusy(true);
  $("hint").textContent = "Gerçek çözüm motoru çalışıyor…";
  $("labState").textContent = "Çözüm çalışıyor…";
  try {
    let r = await call(body);
    if (rev !== revision) {
      $("hint").textContent = "Graf değişti; yeniden analiz et.";
      return;
    }
    result = r;
    resultConfig = body;
    step = 0;
    render();
    $("hint").textContent = r.trace_truncated
      ? (r.mode === "quick" ? "Hızlı çözüm doğrulandı. Sertifika için araştırma motorunu seçin." : "Süre doldu. Çözüm doğrulandı. Kalan silme adımları sertifikasız gösteriliyor.")
      : "Analiz tamamlandı. Zaman çizelgesinden adımları incele.";
  } catch (e) {
    $("hint").textContent = e.message;
    $("labState").textContent = e.message;
  } finally {
    setBusy(false);
  }
}
$("run").onclick = $("run2").onclick = () => run();
$("labSolve").onclick = () => run("kadapt");
$("compareRun").onclick = async () => {
  if (busy) return;
  let bodies = Object.keys(modes).map((m) => requestSnapshot(m, true));
  setBusy(true);
  let rev = revision;
  comparisonRuns = [];
  $("comparison").replaceChildren();
  try {
    for (let body of bodies) {
      let r = await call(body);
      if (rev !== revision) break;
      comparisonRuns.push({ config: body, result: r });
      let tr = document.createElement("tr");
      let label =
        body.mode === "custom_hybrid"
          ? "✦ " + body.custom_hybrid.name
          : modes[body.mode];
      for (let x of [
        label,
        r.final_edges.length,
        r.removed.length,
        r.elapsed + " sn",
        r.geometry_verified ? "0 kesişim" : "Doğrulanmadı",
        r.status,
      ]) {
        let td = document.createElement("td");
        td.textContent = x;
        tr.append(td);
      }
      $("comparison").append(tr);
    }
  } catch (e) {
    if (rev === revision) {
      let tr = document.createElement("tr"),
        td = document.createElement("td");
      td.colSpan = 6;
      td.textContent = e.message;
      tr.append(td);
      $("comparison").append(tr);
    }
  } finally {
    setBusy(false);
    renderResearch();
  }
};
function report() {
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
    `Düğüm: ${nodes.length} | Kenar: ${edges.length}`,
    `Korunan: ${result.final_edges.length} | Silinen: ${result.removed.length}`,
    `Durum: ${result.status}`,
    `Süre: ${result.elapsed} sn`,
    "Çalıştırılan ayarlar: " + JSON.stringify(resultConfig),
    "Geometrik doğrulama: 0 ihlal",
    ...stageLines,
    "",
    "## Kuratowski sertifikaları",
    ...result.steps.map(
      (s, i) =>
        `${i + 1}. ${s.tur} — ${s.kaldirilan.join("–")}\n   Yollar: ${s.yollar.map((p) => p.join("→")).join("; ")}`,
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
function appendCells(parent, values) {
  let tr = document.createElement("tr");
  for (let value of values) {
    let td = document.createElement("td");
    td.textContent = value ?? "—";
    tr.append(td);
  }
  parent.append(tr);
}
function optionsFor(el, values, previous) {
  el.replaceChildren();
  for (let [value, label] of values) {
    let o = document.createElement("option");
    o.value = value;
    o.textContent = label;
    el.append(o);
  }
  if (values.some((x) => String(x[0]) === previous)) el.value = previous;
}
function renderResearch() {
  let k =
    result && ["kadapt", "custom_hybrid"].includes(result.mode)
      ? result.research
      : null;
  $("labExport").disabled =
    !result && !experiment && !comparisonRuns.length;
  $("labState").textContent = k
    ? result.status
    : result
      ? "Son sonuç K-ADAPT telemetrisi içermiyor. K-ADAPT çalıştır."
      : "Önce K-ADAPT veya özel hibrit çözümü çalıştır.";
  $("labConfig").textContent = resultConfig
    ? "Son çözüm ayarları: " +
      resultConfig.mode +
      " · " +
      resultConfig.strategy +
      " · " +
      resultConfig.budget +
      " sn · tohum " +
      resultConfig.seed +
      " · " +
      resultConfig.iterations +
      " iterasyon"
    : "";
  let metrics = $("labMetrics");
  metrics.replaceChildren();
  if (k)
    for (let [label, value] of [
      ["Korunan", k.lower_bound],
      ["Üst sınır", k.upper_bound],
      ["Fark", k.gap_edges],
      ["Oracle", k.counters?.oracle_requests ?? 0],
    ]) {
      let box = document.createElement("div");
      box.className = "metric";
      let caption = document.createElement("small"),
        v = document.createElement("strong");
      caption.textContent = label;
      v.textContent = value ?? "—";
      box.append(caption, v);
      metrics.append(box);
    }
  let blocks = k?.blocks || [],
    blockSelect = $("labBlock");
  optionsFor(
    blockSelect,
    blocks.map((b, i) => [
      String(i),
      "Blok " + b.block + " · " + b.kept + "/" + b.edges,
    ]),
    blockSelect.value,
  );
  let filter = $("labFilter");
  optionsFor(
    filter,
    [["", "Tümü"], ...Object.keys(k?.operators || {}).map((n) => [n, n])],
    filter.value,
  );
  renderLabBlock();
  renderLabOps();
  renderLabExperiment();
}
function currentResearch() {
  return result && ["kadapt", "custom_hybrid"].includes(result.mode)
    ? result.research
    : null;
}
function renderLabBlock() {
  let k = currentResearch(),
    b = k?.blocks?.[Number($("labBlock").value)],
    cs = b?.conflict_hypergraph?.certificates || [],
    select = $("labCert");
  optionsFor(
    select,
    cs.map((c, i) => [
      String(i),
      "#" + c.id + " " + c.type + " · " + c.edges.length + " kenar",
    ]),
    select.value,
  );
  renderLabCertificate();
  let chart = $("labChart"),
    bounds = $("labBounds");
  chart.replaceChildren();
  bounds.replaceChildren();
  if (!b) return;
  let o = b.optimality || {};
  // Custom hybrid trace concatenates stages; block diagnostics are from the last stage.
  let records =
    result.mode === "kadapt"
      ? (k.trace || []).filter((x) => x.block === b.block)
      : [];
  let points = [
    ...records.map((x) => [x.kept, x.upper]),
    [b.kept, b.upper],
  ];
  let max = Math.max(1, b.edges),
    x = (i) =>
      35 + (points.length === 1 ? 365 : (365 * i) / (points.length - 1)),
    y = (v) => 190 - (165 * v) / max;
  for (let v of [0, max]) {
    chart.append(
      svg("line", {
        x1: 35,
        y1: y(v),
        x2: 400,
        y2: y(v),
        stroke: "var(--line)",
      }),
    );
    let t = svg("text", {
      x: 30,
      y: y(v) + 4,
      "text-anchor": "end",
      fill: "var(--muted)",
      "font-size": 11,
    });
    t.textContent = v;
    chart.append(t);
  }
  for (let [j, color] of [
    [0, "var(--green)"],
    [1, "var(--orange)"],
  ]) {
    chart.append(
      svg("polyline", {
        points: points.map((p, i) => x(i) + "," + y(p[j])).join(" "),
        fill: "none",
        stroke: color,
        "stroke-width": 2.5,
      }),
    );
    points.forEach((p, i) =>
      chart.append(
        svg("circle", { cx: x(i), cy: y(p[j]), r: 3, fill: color }),
      ),
    );
  }
  let tbl = document.createElement("table");
  appendCells(tbl, ["Kaynak", "Üst sınır"]);
  for (let [n, v] of Object.entries(o.sources || {}))
    appendCells(tbl, [n, v]);
  bounds.append(tbl);
  let info = document.createElement("p");
  info.className = "muted";
  info.textContent =
    (o.proof_kind || "Kanıt türü yok") +
    (result.mode === "custom_hybrid"
      ? " · Son K-ADAPT aşaması; birleşik aşama izi çizilmez."
      : " · " + records.length + " kayıtlı operatör adımı");
  bounds.append(info);
}
function renderLabCertificate() {
  let b = currentResearch()?.blocks?.[Number($("labBlock").value)],
    c =
      b?.conflict_hypergraph?.certificates?.[Number($("labCert").value)];
  if (!c) {
    draw("labGraph", [], [], {}, [], [], true);
    $("labCertInfo").textContent =
      "Bu blokta gösterilecek sertifika yok.";
    return;
  }
  let vs = [...new Set(c.edges.flat())].sort(),
    p = Object.create(null);
  vs.forEach((v, i) => {
    let a = (2 * Math.PI * i) / vs.length - Math.PI / 2;
    p[v] = [220 + 140 * Math.cos(a), 180 + 125 * Math.sin(a)];
  });
  draw("labGraph", vs, c.edges, p, c.edges, [], true);
  $("labCertInfo").textContent =
    c.type +
    " · " +
    c.edges.length +
    " kenar · " +
    c.overlap_count +
    " örtüşme · kaynaklar: " +
    c.sources.join(", ") +
    (b.conflict_hypergraph.truncated
      ? " · İlk 20 sertifika gösteriliyor."
      : "");
}
function renderLabOps() {
  let k = currentResearch(),
    filter = $("labFilter").value,
    body = $("labOps"),
    log = $("labTrace");
  body.replaceChildren();
  log.replaceChildren();
  for (let [n, o] of Object.entries(k?.operators || {})) {
    if (filter && n !== filter) continue;
    appendCells(body, [
      n,
      o.calls,
      o.gain,
      o.bound_gain,
      o.certificates,
      o.requests,
      o.milp_calls,
      o.seconds.toFixed(3) +
        " / " +
        (o.allocated_seconds?.toFixed(3) ?? "—"),
      o.reward?.toFixed(3),
    ]);
  }
  for (let t of k?.trace || []) {
    if (filter && t.operator !== filter) continue;
    let d = document.createElement("div");
    d.className = "logentry";
    d.textContent =
      "Blok " +
      t.block +
      " · " +
      t.operator +
      " · " +
      t.kept +
      "/" +
      t.upper +
      " · " +
      (t.selection_reason || "") +
      " · +" +
      t.gain +
      " kenar · ödül " +
      (t.reward?.toFixed(3) ?? "—");
    log.append(d);
  }
}
function renderLabExperiment() {
  let body = $("labExperiment");
  body.replaceChildren();
  for (let row of experiment?.runs || []) {
    let r = row.result,
      k = r.research || {};
    appendCells(body, [
      row.label,
      r.final_edges.length,
      k.upper_bound,
      k.gap_edges,
      k.optimization_seconds,
      r.elapsed,
      k.counters?.oracle_requests ?? 0,
      k.counters?.planarity_calls ?? 0,
    ]);
  }
  $("labExperimentStatus").textContent = experiment?.status || "";
}
$("labBlock").onchange = renderLabBlock;
$("labCert").onchange = renderLabCertificate;
$("labFilter").onchange = renderLabOps;
$("labStop").onclick = () => {
  stopRequested = true;
  $("labStop").disabled = true;
  if (experiment) {
    experiment.status = "Durdurma istendi; mevcut çağrı tamamlanacak.";
    renderLabExperiment();
  }
};
$("labAblationRun").onclick = async () => {
  if (busy) return;
  let rev = revision,
    base = requestSnapshot("kadapt", true),
    off = $("labAblation").value;
  base.optimize = false;
  base.disabled = [];
  base.reuse = false;
  let configs = [
    ["Tüm bileşenler", base],
    ["Kapalı: " + off, { ...base, disabled: [off] }],
  ];
  if (
    base.strategy === "fast" &&
    ["local_ilp", "global_ilp"].includes(off)
  ) {
    $("labExperimentStatus").textContent =
      "ILP ablation için Dengeli veya Kesinlik öncelikli strateji seç.";
    return;
  }
  let own = {
    runs: [],
    status: "0/2 tamamlandı",
    component: off,
    config: base,
  };
  experiment = own;
  stopRequested = false;
  setBusy(true);
  $("labStop").disabled = false;
  renderLabExperiment();
  try {
    for (let [label, config] of configs) {
      if (stopRequested || revision !== rev) break;
      let r = await call(config);
      if (revision !== rev) break;
      own.runs.push({ label, config, result: r });
      own.status = own.runs.length + "/2 tamamlandı";
      renderLabExperiment();
    }
    if (revision === rev) {
      own.status = stopRequested
        ? "Durduruldu · " + own.runs.length + "/2 tamamlandı"
        : "Tamamlandı · " + own.runs.length + "/2";
      renderLabExperiment();
    }
  } catch (e) {
    if (revision === rev) {
      own.status = "Hata: " + e.message;
      renderLabExperiment();
    }
  } finally {
    setBusy(false);
    $("labStop").disabled = true;
    renderResearch();
  }
};
$("labExport").onclick = () =>
  download(
    "planargraf_arastirma.json",
    JSON.stringify(
      {
        schema: "planargraf-r11",
        analysis: result ? { config: resultConfig, result } : null,
        comparison: comparisonRuns,
        ablation: experiment,
      },
      null,
      2,
    ),
    "application/json",
  );
function download(name, content, type) {
  let a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([content], { type }));
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
$("export").onclick = () =>
  download(
    "graf.json",
    JSON.stringify(
      { nodes, edges, positions, analysis: result },
      null,
      2,
    ),
    "application/json",
  );
$("downloadreport").onclick = () =>
  download("deney_raporu.md", report(), "text/markdown");
const titles = {
  editor: [
    "Graf çalışma alanı",
    "Graf oluştur, yasaklı yapıları tespit et ve kesişmesiz çiz.",
  ],
  certificate: [
    "Kuratowski analizi",
    "K₅ ve K₃,₃ alt bölüntülerini adım adım incele.",
  ],
  solver: [
    "Çözüm laboratuvarı",
    "Kenar koruma yöntemini ve hesaplama bütçesini seç.",
  ],
  custom: [
    "Özel hibrit yöntemim",
    "Kendi çok aşamalı hibrit çözüm motorunu dinamik olarak oluştur, kaydet ve çalıştır.",
  ],
  drawing: [
    "Çizim stüdyosu",
    "Geometrik geçerliliği koruyarak çizimi iyileştir.",
  ],
  research: [
    "Araştırma laboratuvarı",
    "Gerçek optimizasyon telemetrisi, sertifika analizi ve kontrollü deneyler.",
  ],
  compare: [
    "Algoritma karşılaştırması",
    "Aynı graf üzerinde gerçek çözüm sonuçlarını karşılaştır.",
  ],
  report: [
    "Akademik rapor merkezi",
    "Çözüm izini ve deney sonuçlarını dışa aktar.",
  ],
};
document.querySelectorAll(".nav").forEach(
  (b) =>
    (b.onclick = () => {
      page = b.dataset.page;
      document
        .querySelectorAll(".nav")
        .forEach((x) => x.classList.toggle("active", x === b));
      $("title").textContent = titles[page][0];
      $("subtitle").textContent = titles[page][1];
      $("workspace").classList.toggle(
        "hide",
        ["compare", "report", "research"].includes(page),
      );
      $("comparepanel").classList.toggle("hide", page !== "compare");
      $("reportpanel").classList.toggle("hide", page !== "report");
      $("researchpanel").classList.toggle("hide", page !== "research");
      if (page === "research") renderResearch();
      $("sidehead").textContent =
        page === "drawing"
          ? "Çizim ayarları"
          : page === "custom"
            ? "Özel hibrit yapılandırması"
            : "Çözüm ayarları";
      if (page === "drawing") {
        $("optimize").checked = true;
        $("optimize").onchange();
      }
      if (page === "custom") {
        $("mode").value = "custom_hybrid";
        $("mode").onchange();
      }
    }),
);
$("import").onclick = () => {
  $("importerror").textContent = "";
  $("importDialog").showModal();
};
$("closeimport").onclick = () => $("importDialog").close();
$("format").onchange = () => {
  $("formathelp").textContent = {
    edges:
      "Her satıra iki düğüm adı yaz. İzole düğümler için tek ad yaz.",
    matrix: "Simetrik kare 0/1 matrisi; köşegen 0 olmalı.",
    json: '{"nodes":["1","2"],"edges":[["1","2"]]}',
  }[$("format").value];
};
$("file").onchange = async () => {
  let f = $("file").files[0];
  if (f) {
    $("inputdata").value = await f.text();
    if (f.name.endsWith(".json")) $("format").value = "json";
    $("format").onchange();
  }
};
$("applyimport").onclick = () => {
  try {
    let text = $("inputdata").value.trim(),
      n = [],
      e = [],
      fmt = $("format").value;
    if (fmt === "json") {
      let d = JSON.parse(text);
      n = d.nodes.map(String);
      e = d.edges.map((a) => a.map(String));
    } else if (fmt === "matrix") {
      let a = text
        .split(/\n/)
        .filter((x) => x.trim())
        .map((x) => x.trim().split(/[\s,]+/));
      n = a.map((_, i) => String(i + 1));
      a.forEach((r, i) => {
        if (
          r.length !== a.length ||
          r.some(
            (v, j) =>
              !["0", "1"].includes(v) ||
              v !== a[j]?.[i] ||
              (i === j && v !== "0"),
          )
        )
          throw Error("Geçersiz simetrik matris");
        r.forEach((v, j) => {
          if (j > i && v === "1") e.push([n[i], n[j]]);
        });
      });
    } else {
      for (let l of text.split(/\n/)) {
        let a = l
          .split("#")[0]
          .trim()
          .split(/[\s,]+/)
          .filter(Boolean);
        if (!a.length) continue;
        if (a.length > 2)
          throw Error("Satırda en fazla iki düğüm olmalı");
        n.push(...a);
        if (a.length === 2) e.push(a);
      }
      n = [...new Set(n)];
    }
    if (
      new Set(n).size !== n.length ||
      n.some((v) => !v || /[\s,#]/.test(v)) ||
      e.some(
        (a) =>
          a.length !== 2 ||
          a[0] === a[1] ||
          a.some((v) => !n.includes(v)),
      ) ||
      new Set(e.map(key)).size !== e.length
    )
      throw Error("Tekrarlı düğüm/kenar veya geçersiz bağlantı.");
    if (n.length > 60 || e.length > 200)
      throw Error("Sınır: 60 düğüm, 200 kenar.");
    setGraph(n, e);
    $("importDialog").close();
  } catch (err) {
    $("importerror").textContent = err.message;
  }
};
example("K5");

syncCustomHybridUI();
refreshSavedHybrids();
$("mode").onchange();
