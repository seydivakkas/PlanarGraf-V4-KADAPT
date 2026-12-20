const key = (e) => JSON.stringify([...e].sort());
function complete(n) {
  let vs = Array.from({ length: n }, (_, i) => String(i + 1));
  return [vs, vs.flatMap((a, i) => vs.slice(i + 1).map((b) => [a, b]))];
}
function bip() {
  return [
    ["1", "2", "3", "4", "5", "6"],
    ["1", "2", "3"].flatMap((a) => ["4", "5", "6"].map((b) => [a, b])),
  ];
}
function exampleGraph(name) {
  let [n, e] = name.startsWith("K3")
    ? bip()
    : complete(name === "K6" ? 6 : 5);
  if (name.includes("alt bölüntüsü")) {
    let [a, b] = e.shift(),
      x = String(n.length + 1);
    n.push(x);
    e.push([a, x], [x, b]);
  }
  if (name === "K5 + K3,3") {
    let [b, f] = bip();
    n.push(...b.map((x) => String(+x + 5)));
    e.push(...f.map((x) => x.map((y) => String(+y + 5))));
  }
  if (name === "Küp (planar)") {
    n = Array.from({ length: 8 }, (_, i) => String(i + 1));
    e = [
      [1, 2],
      [2, 3],
      [3, 4],
      [4, 1],
      [5, 6],
      [6, 7],
      [7, 8],
      [8, 5],
      [1, 5],
      [2, 6],
      [3, 7],
      [4, 8],
    ];
  }
  if (name === "Bağlantısız") {
    n = ["1", "2", "3", "4", "5", "6", "7", "8"];
    e = [
      [1, 2],
      [2, 3],
      [3, 4],
      [4, 1],
      [5, 6],
      [6, 7],
    ];
  }
  return [n,e];
}
function scaled(p) {
  let vals = Object.values(p);
  if (!vals.length) return {};
  let xs = vals.map((a) => a[0]),
    ys = vals.map((a) => a[1]),
    minx = Math.min(...xs),
    maxx = Math.max(...xs),
    miny = Math.min(...ys),
    maxy = Math.max(...ys),
    s = Math.min(
      350 / Math.max(1, maxx - minx),
      255 / Math.max(1, maxy - miny),
    );
  return Object.fromEntries(
    Object.entries(p).map(([v, [x, y]]) => [
      v,
      [
        220 + (x - (minx + maxx) / 2) * s,
        185 - (y - (miny + maxy) / 2) * s,
      ],
    ]),
  );
}

export {key, exampleGraph, scaled};
