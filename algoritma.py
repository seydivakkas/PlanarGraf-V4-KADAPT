import itertools as it
import json
import math
import time

import networkx as nx
from networkx.algorithms.planar_drawing import combinatorial_embedding_to_pos


def kenar(u, v):
    return tuple(sorted((u, v)))


def graf_olustur(nodes, edges):
    g = nx.Graph()
    for v in nodes:
        if not isinstance(v, str) or not v or any(c.isspace() or c in ",#" for c in v):
            raise ValueError("Düğüm adı boşluk, virgül veya # içeremez.")
        if v in g:
            raise ValueError(f"Tekrarlı düğüm: {v}")
        g.add_node(v)
    for edge in edges:
        if (
            not isinstance(edge, (list, tuple))
            or len(edge) != 2
            or not all(isinstance(v, str) for v in edge)
        ):
            raise ValueError("Kenar iki düğüm adından oluşmalıdır.")
        u, v = edge
        if u == v or u not in g or v not in g or g.has_edge(u, v):
            raise ValueError(f"Geçersiz veya tekrarlı kenar: {u} {v}")
        g.add_edge(u, v)
    return g


def metinden_graf(nodes, text):
    edges = []
    for i, line in enumerate(text.splitlines(), 1):
        p = line.split("#", 1)[0].replace(",", " ").split()
        if not p:
            continue
        if len(p) != 2:
            raise ValueError(f"{i}. satırda iki düğüm gerekli.")
        edges.append(p)
    vs = nodes.replace(",", " ").split() or list(
        dict.fromkeys(v for e in edges for v in e)
    )
    return graf_olustur(vs, edges)


def matristen_graf(text):
    rows = [
        line.replace(",", " ").split() for line in text.splitlines() if line.strip()
    ]
    n = len(rows)
    if any(len(r) != n or any(x not in ("0", "1") for x in r) for r in rows):
        raise ValueError("Kare 0/1 matrisi gerekli.")
    if any(
        rows[i][i] != "0" or any(rows[i][j] != rows[j][i] for j in range(n))
        for i in range(n)
    ):
        raise ValueError("Matris simetrik, köşegen sıfır olmalı.")
    return graf_olustur(
        [str(i + 1) for i in range(n)],
        [
            (str(i + 1), str(j + 1))
            for i in range(n)
            for j in range(i + 1, n)
            if rows[i][j] == "1"
        ],
    )


def json_graf(text):
    d = json.loads(text)
    if (
        not isinstance(d, dict)
        or not isinstance(d.get("nodes"), list)
        or not isinstance(d.get("edges"), list)
    ):
        raise ValueError("nodes ve edges dizileri gerekli.")
    if any(not isinstance(e, list) or len(e) != 2 for e in d["edges"]):
        raise ValueError("Kenarlar ikili dizi olmalı.")
    return graf_olustur(
        [str(v) for v in d["nodes"]], [(str(u), str(v)) for u, v in d["edges"]]
    )


ORNEKLER = [
    "K5",
    "K3,3",
    "K5 alt bölüntüsü",
    "K3,3 alt bölüntüsü",
    "K5 + K3,3",
    "K6",
    "Küp (planar)",
    "Bağlantısız",
]


def ornek(ad):
    if ad == "K5":
        g = nx.complete_graph(5)
    elif ad == "K3,3":
        g = nx.complete_bipartite_graph(3, 3)
    elif ad == "K5 alt bölüntüsü":
        g = nx.complete_graph(5)
        g.remove_edge(0, 1)
        g.add_edges_from([(0, 5), (5, 1)])
    elif ad == "K3,3 alt bölüntüsü":
        g = nx.complete_bipartite_graph(3, 3)
        g.remove_edge(0, 3)
        g.add_edges_from([(0, 6), (6, 3)])
    elif ad == "K5 + K3,3":
        g = nx.disjoint_union(nx.complete_graph(5), nx.complete_bipartite_graph(3, 3))
    elif ad == "K6":
        g = nx.complete_graph(6)
    elif ad == "Küp (planar)":
        g = nx.convert_node_labels_to_integers(nx.cubical_graph())
    elif ad == "Bağlantısız":
        g = nx.disjoint_union(nx.cycle_graph(4), nx.path_graph(3))
        g.add_node(7)
    else:
        raise ValueError("Bilinmeyen örnek")
    return nx.relabel_nodes(g, {v: str(v + 1) for v in g})


def dogrudan_yapilar(g):
    k5 = k33 = None
    for clique in nx.find_cliques(g):
        if len(clique) >= 5:
            k5 = sorted(clique)[:5]
            break
    aday = sorted(v for v in g if g.degree(v) >= 3)
    ns = {v: set(g[v]) for v in aday}
    for a, b, c in it.combinations(aday, 3):
        ortak = ns[a] & ns[b] & ns[c]
        if len(ortak) >= 3:
            k33 = [[a, b, c], sorted(ortak)[:3]]
            break
    return {"K5": k5, "K3,3": k33}


def sertifika_coz(h):
    branch = sorted(v for v in h if h.degree(v) != 2)
    core = nx.Graph()
    core.add_nodes_from(branch)
    seen = set()
    paths = []
    for a in branch:
        for b in sorted(h[a]):
            if kenar(a, b) in seen:
                continue
            path = [a, b]
            seen.add(kenar(a, b))
            while h.degree(path[-1]) == 2:
                prev, cur = path[-2:]
                nxt = next(v for v in h[cur] if v != prev)
                e = kenar(cur, nxt)
                if e in seen:
                    raise RuntimeError("Geçersiz sertifika yolu")
                seen.add(e)
                path.append(nxt)
            if path[-1] == a or core.has_edge(a, path[-1]):
                raise RuntimeError("Geçersiz çekirdek")
            core.add_edge(a, path[-1])
            paths.append(path)
    if seen != {kenar(*e) for e in h.edges}:
        raise RuntimeError("Eksik sertifika")
    if nx.is_isomorphic(core, nx.complete_graph(5)):
        kind = "K5"
    elif nx.is_isomorphic(core, nx.complete_bipartite_graph(3, 3)):
        kind = "K3,3"
    else:
        raise RuntimeError("Sertifika sınıflandırılamadı")
    return kind, branch, paths


def orient(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def on(a, b, p):
    return orient(a, b, p) == 0 and all(
        min(a[i], b[i]) <= p[i] <= max(a[i], b[i]) for i in (0, 1)
    )


def intersects(a, b, c, d):
    p, q, r, s = orient(a, b, c), orient(a, b, d), orient(c, d, a), orient(c, d, b)
    return (
        (p * q < 0 and r * s < 0)
        or on(a, b, c)
        or on(a, b, d)
        or on(c, d, a)
        or on(c, d, b)
    )


def geometrik_kontrol(g, pos):
    issues = []
    if set(g) != set(pos):
        return ["Koordinat kümesi hatalı"]
    for u, v in it.combinations(g, 2):
        if pos[u] == pos[v]:
            issues.append(f"Çakışan düğüm: {u}, {v}")
    for u, v in g.edges:
        for w in g:
            if w not in (u, v) and on(pos[u], pos[v], pos[w]):
                issues.append(f"{w} düğümü {u}-{v} üzerinde")
    for (u, v), (s, t) in it.combinations(g.edges, 2):
        if not ({u, v} & {s, t}) and intersects(pos[u], pos[v], pos[s], pos[t]):
            issues.append(f"Kesişim: {u}-{v} / {s}-{t}")
    return issues


def duzlem_konum(g):
    pos = {}
    offset = 0
    for comp in nx.connected_components(g):
        ok, emb = nx.check_planarity(g.subgraph(comp))
        if not ok:
            raise ValueError("Graf planar değil")
        emb.check_structure()
        raw = combinatorial_embedding_to_pos(emb)
        minx = min(x for x, y in raw.values())
        miny = min(y for x, y in raw.values())
        for v, (x, y) in raw.items():
            pos[v] = (int(x - minx + offset), int(y - miny))
        offset = max(x for x, y in pos.values()) + 3
    if geometrik_kontrol(g, pos):
        raise RuntimeError("Geometrik doğrulama başarısız")
    return pos


def analiz(g, *, deadline=math.inf):
    if g.is_directed() or g.is_multigraph() or nx.number_of_selfloops(g):
        raise ValueError("Basit yönsüz graf gerekli")
    orig = nx.Graph()
    orig.add_nodes_from(sorted(g))
    orig.add_edges_from(sorted(kenar(*e) for e in g.edges))
    h = orig.copy()
    steps = []
    planar, cert = nx.check_planarity(h, counterexample=True)
    direct = dogrudan_yapilar(h) if not planar else {"K5": None, "K3,3": None}
    initially_planar = planar
    while not planar:
        if time.monotonic() >= deadline:
            # Preserve connectivity if no feasible incumbent was reached in time.
            h = nx.minimum_spanning_tree(h)
            break
        kind, branch, paths = sertifika_coz(cert)
        witness = sorted(kenar(*e) for e in cert.edges)
        choices = sorted(witness, key=lambda e: (-h.degree(e[0]) - h.degree(e[1]), e))
        chosen = choices[0]
        for e in choices:
            if time.monotonic() >= deadline:
                break
            h.remove_edge(*e)
            ok = nx.check_planarity(h)[0]
            h.add_edge(*e)
            if ok:
                chosen = e
                break
        steps.append(
            {
                "tur": kind,
                "cekirdek": branch,
                "yollar": paths,
                "sertifika": witness,
                "onceki_kenarlar": sorted(kenar(*e) for e in h.edges),
                "kaldirilan": chosen,
            }
        )
        h.remove_edge(*chosen)
        if time.monotonic() >= deadline:
            if not nx.is_planar(h):
                h = nx.minimum_spanning_tree(h)
            break
        planar, cert = nx.check_planarity(h, counterexample=True)
    restored = []
    for step in reversed(steps):
        if time.monotonic() >= deadline:
            break
        e = step["kaldirilan"]
        h.add_edge(*e)
        if nx.check_planarity(h)[0]:
            restored.append(e)
        else:
            h.remove_edge(*e)
    pos = duzlem_konum(h)
    removed = sorted({kenar(*e) for e in orig.edges} - {kenar(*e) for e in h.edges})
    return {
        "nodes": list(orig),
        "edges": sorted(kenar(*e) for e in orig.edges),
        "direct": direct,
        "steps": steps,
        "restored": restored,
        "removed": removed,
        "final_edges": sorted(kenar(*e) for e in h.edges),
        "positions": pos,
        "crossings": 0,
        "planar_initial": initially_planar,
    }


def dairesel(nodes):
    n = max(1, len(nodes))
    return {
        v: (math.cos(2 * math.pi * i / n), math.sin(2 * math.pi * i / n))
        for i, v in enumerate(nodes)
    }


def ekrana(pos, w, h, pad=35):
    if not pos:
        return {}
    xs, ys = zip(*pos.values(), strict=False)
    dx = max(xs) - min(xs)
    dy = max(ys) - min(ys)
    scale = min(
        max(1, w - 2 * pad) / max(dx, 1e-9), max(1, h - 2 * pad) / max(dy, 1e-9)
    )
    if dx == dy == 0:
        scale = 1
    return {
        v: (
            w / 2 + (x - (max(xs) + min(xs)) / 2) * scale,
            h / 2 - (y - (max(ys) + min(ys)) / 2) * scale,
        )
        for v, (x, y) in pos.items()
    }
