"""Módulo C: grafo de municipios.

Nodos: municipios. Aristas: comparten sector postal (3 primeros dígitos), con peso
1 + |diferencia de CP promedio| / 100. BFS por saltos y Dijkstra con heap propio.

Genera sus CSV y PNG con:  python3 -m modulo_c.grafo
"""

import os as _os
import sys as _sys
# Permite ejecutar este archivo directamente (botón Run, o python ruta/al/archivo.py)
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
from modulo_a.indices import HashTable, DynamicArray
from modulo_b.ordenamiento import BinaryHeap


class _Queue:
    """Cola propia con lista enlazada (la usa BFS)."""

    class _N:
        __slots__ = ("v", "nxt")

        def __init__(self, v):
            self.v = v
            self.nxt = None

    def __init__(self):
        self.head = None
        self.tail = None
        self.n = 0

    def enqueue(self, v):
        node = self._N(v)
        if self.tail is None:
            self.head = self.tail = node
        else:
            self.tail.nxt = node
            self.tail = node
        self.n += 1

    def dequeue(self):
        node = self.head
        self.head = node.nxt
        if self.head is None:
            self.tail = None
        self.n -= 1
        return node.v

    def __len__(self):
        return self.n


class Graph:
    def __init__(self):
        self.names = DynamicArray()        # id -> nombre
        self.index = HashTable()           # nombre -> id
        self.adj = DynamicArray()          # id -> DynamicArray de (vecino, peso)
        self.edges = 0

    def add_node(self, name):
        if name in self.index:
            return self.index[name]
        nid = len(self.names)
        self.names.append(name)
        self.index.put(name, nid)
        self.adj.append(DynamicArray())
        return nid

    def add_edge(self, u, v, weight=1.0):
        if u == v:
            return
        self.adj[u].append((v, weight))
        self.adj[v].append((u, weight))
        self.edges += 1

    def node_id(self, name):
        return self.index.get(name)

    def neighbors(self, u):
        return self.adj[u]

    def bfs_within(self, start, hops):
        """Todos los nodos a como máximo `hops` aristas de `start`.

        Devuelve lista de (nombre, saltos), con start incluido a 0 saltos.
        Complejidad O(V + E) limitada a la vecindad.
        """
        n = len(self.names)
        depth = [-1] * n
        depth[start] = 0
        q = _Queue()
        q.enqueue(start)
        out = []
        while len(q):
            u = q.dequeue()
            out.append((self.names[u], depth[u]))
            if depth[u] == hops:
                continue
            for v, _ in self.adj[u]:
                if depth[v] < 0:
                    depth[v] = depth[u] + 1
                    q.enqueue(v)
        return out

    def dijkstra(self, src, dst):
        """Camino de costo mínimo. Devuelve (costo, [nombres]) o (inf, [])."""
        n = len(self.names)
        INF = float("inf")
        dist = [INF] * n
        prev = [-1] * n
        dist[src] = 0.0
        h = BinaryHeap()
        h.push(0.0, src)
        while h:
            d, u = h.pop()
            if d > dist[u]:
                continue            # entrada obsoleta
            if u == dst:
                break
            for v, w in self.adj[u]:
                nd = d + w
                if nd < dist[v]:
                    dist[v] = nd
                    prev[v] = u
                    h.push(nd, v)
        if dist[dst] == INF:
            return INF, []
        path = []
        cur = dst
        while cur != -1:
            path.append(self.names[cur])
            cur = prev[cur]
        path.reverse()
        return dist[dst], path


# ---------- salidas del módulo C: python3 -m modulo_c.grafo ----------

def _rutas():
    import os
    raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(raiz, "data", "codigos_postales.csv"), os.path.join(raiz, "results")


def main():
    import csv
    import os
    import random
    from nucleo.motor import load_csv, build_municipio_graph

    datos, salida = _rutas()
    os.makedirs(salida, exist_ok=True)
    registros = list(load_csv(datos)[0])
    g, _, _ = build_municipio_graph(registros)
    n = len(g.names)
    print(f"Municipios: {n}, aristas: {g.edges}")

    grados = {}
    for i in range(n):
        d = len(g.adj[i])
        grados[d] = grados.get(d, 0) + 1
    with open(os.path.join(salida, "modulo_c_grados.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["grado", "municipios"])
        for d in sorted(grados):
            w.writerow([d, grados[d]])

    centrales = sorted(range(n), key=lambda i: len(g.adj[i]), reverse=True)[:5]
    with open(os.path.join(salida, "modulo_c_bfs.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["municipio", "saltos_maximos", "municipios_alcanzados"])
        for c in centrales:
            for h in [1, 2, 3]:
                w.writerow([g.names[c], h, len(g.bfs_within(c, h))])

    rng = random.Random(42)
    pares = []
    for _ in range(10):
        a = rng.randrange(n)
        # destino alcanzable: un vecino a 2 saltos de a
        alc = [x for x, d in g.bfs_within(a, 2) if d == 2]
        if alc:
            pares.append((a, g.node_id(rng.choice(alc))))
    with open(os.path.join(salida, "modulo_c_rutas.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["origen", "destino", "costo", "saltos_en_ruta", "ruta"])
        for a, b in pares:
            costo, ruta = g.dijkstra(a, b)
            w.writerow([g.names[a], g.names[b], round(costo, 4), len(ruta) - 1, " -> ".join(ruta)])

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    xs = sorted(grados)
    fig, ax = plt.subplots(figsize=(7, 4.2))
    ax.bar(xs, [grados[x] for x in xs])
    ax.set_xlabel("aristas por municipio (grado)")
    ax.set_ylabel("municipios")
    ax.set_title("Módulo C: distribución de grados del grafo")
    ax.grid(True, axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(os.path.join(salida, "modulo_c_grados.png"), dpi=130)
    print("Escrito en", salida)


if __name__ == "__main__":
    main()
