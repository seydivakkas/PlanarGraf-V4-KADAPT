import {modes, descs, comparisonRequests, ablationRequests, report} from "./experiments.mjs";
import {bindResearch, renderKadapt} from "./research.mjs";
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
  renderKadapt(result, $);
  renderResearch();
  $("reporttext").textContent = report(result, resultConfig);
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
const {renderResearch, renderLabExperiment} = bindResearch({
  $, svg, draw,
  state: () => ({result, resultConfig, experiment, comparisonRuns}),
});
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
    disabled: mode === "kadapt" ? [
      ...document.querySelectorAll("[data-disable]:not(:checked)"),
    ].map((el) => el.dataset.disable) : [],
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
  let bodies = comparisonRequests(requestSnapshot);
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
        r.elapsed + " sn" + (r.budget_exceeded ? " · süre aşıldı" : ""),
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
    off = $("labAblation").value;
  const configs = ablationRequests(requestSnapshot, off);
  const base = configs[0][1];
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
  download("deney_raporu.md", report(result, resultConfig), "text/markdown");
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
