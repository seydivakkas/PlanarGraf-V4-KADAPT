export function renderKadapt(result, $) {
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
          `Blok ${b.block}: ${r.initial_kept} → ${r.kept} kenar · ${r.requests} oracle isteği / ${r.planarity_calls} düzlemsellik kontrolü · ${r.conflict_splits} engel odaklı bölme · ${r.restarts} yeniden başlangıç · ${r.learned_certificates} yeni sertifika · ${r.stop_reason}`,
      ),
    ),
  );
  section(
    "Adaptive Multi-Edge Exchange",
    (k.blocks || []).flatMap((b) =>
      (b.multi_exchange || []).map(
        (r) =>
          `Blok ${b.block}: ${r.initial_kept} → ${r.kept} kenar · ${r.requests} oracle isteği / ${r.planarity_calls} düzlemsellik kontrolü · ${r.branches} dal · ${r.improvements} iyileştirme · ${r.stop_reason}`,
      ),
    ),
  );
  section(
    "Conflict-Guided ILP Repair",
    (k.blocks || []).flatMap((b) =>
      (b.local_ilp || []).map(
        (r) =>
          `Blok ${b.block}: ${r.region_edges} serbest kenar · ${r.fixed_kept} sabit korunan · ${r.fixed_removed} sabit silinen · ${r.initial_kept} → ${r.kept} kenar · ${r.milp_calls} MILP · ${r.requests} oracle isteği / ${r.planarity_calls} düzlemsellik kontrolü · ${r.stop_reason}`,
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

export function bindResearch({ $, svg, draw, state }) {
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
    const { result, resultConfig, experiment, comparisonRuns } = state();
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
        result.budget_ms +
        " ms · tohum " +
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
    const { result } = state();
    return result && ["kadapt", "custom_hybrid"].includes(result.mode)
      ? result.research
      : null;
  }
  function renderLabBlock() {
    const { result } = state();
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
    const { experiment } = state();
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
  return { renderResearch, renderLabExperiment };
}
