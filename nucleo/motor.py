"""Núcleo: carga del CSV, motor que une los índices, línea base de fuerza bruta,
benchmark completo y demo.

    python3 -m nucleo.motor --demo        demo para el pitch
    python3 -m nucleo.motor --benchmark   benchmark completo (CSV y PNG en results/)
"""

import csv
import os
import random
import sys
import time
import tracemalloc
from modulo_a.indices import BST, Trie, HashTable, DynamicArray, normalize
from modulo_b.ordenamiento import top_k, make_key, merge_sort, insertion_sort, heap_sort
from modulo_c.grafo import Graph
from modulo_d.historial import BatchQueue, UndoRedo
from booster_lru.lru import LRUCache


class Registro:
    """Una fila del catálogo: un asentamiento dentro de un código postal."""

    __slots__ = ("cp", "estado", "municipio", "ciudad", "tipo", "asentamiento", "oficina")

    def __init__(self, cp, estado, municipio, ciudad, tipo, asentamiento, oficina):
        self.cp = int(cp)            # código postal como entero (permite rangos)
        self.estado = estado
        self.municipio = municipio
        self.ciudad = ciudad
        self.tipo = tipo
        self.asentamiento = asentamiento
        self.oficina = oficina

    def cp_str(self):
        return f"{self.cp:05d}"

    def __repr__(self):
        return (f"Registro({self.cp_str()}, {self.asentamiento!r}, "
                f"{self.municipio!r}, {self.estado!r})")

    def __eq__(self, other):
        return isinstance(other, Registro) and all(
            getattr(self, s) == getattr(other, s) for s in self.__slots__)

    def __hash__(self):
        return hash(tuple(getattr(self, s) for s in self.__slots__))



EXPECTED = ["Código Postal", "Estado", "Municipio", "Ciudad",
            "Tipo de Asentamiento", "Asentamiento", "Clave de Oficina"]


def load_csv(path):
    """Devuelve (registros: DynamicArray de Registro, reporte: dict)."""
    report = {"filas_leidas": 0, "cp_invalido": 0, "campos_vacios": 0,
              "duplicados": 0, "cargadas": 0}
    records = DynamicArray()
    seen = HashTable(1 << 18)

    with open(path, encoding="utf-8-sig", newline="") as fh:
        reader = csv.reader(fh)
        header = [h.strip() for h in next(reader)]
        if header != EXPECTED:
            raise ValueError(f"Encabezado inesperado: {header}")
        for row in reader:
            report["filas_leidas"] += 1
            if len(row) != 7:
                report["campos_vacios"] += 1
                continue
            row = [c.strip() for c in row]
            cp, estado, municipio, ciudad, tipo, asent, oficina = row
            if cp.isdigit() and len(cp) < 5:
                cp = cp.zfill(5)
            if not (cp.isdigit() and len(cp) == 5):
                report["cp_invalido"] += 1
                continue
            if not (estado and municipio and asent):
                report["campos_vacios"] += 1
                continue
            key = (cp, estado, municipio, ciudad, tipo, asent, oficina)
            if key in seen:
                report["duplicados"] += 1
                continue
            seen.put(key, True)
            records.append(Registro(int(cp), estado, municipio, ciudad,
                                    tipo, asent, oficina))
            report["cargadas"] += 1
    return records, report



def bf_lookup(records, cp):
    return [r for r in records if r.cp == cp]


def bf_range(records, lo, hi):
    return [r for r in records if lo <= r.cp <= hi]


def bf_autocomplete(records, prefix, limit=10):
    p = normalize(prefix)
    out = []
    for r in records:
        if normalize(r.asentamiento).startswith(p):
            out.append(r)
    out.sort(key=lambda r: normalize(r.asentamiento))
    return out[:limit]


def bf_autocomplete_pre(records, normalized_names, prefix, limit=10):
    """Variante justa: los nombres ya vienen normalizados (no se normalizan en cada consulta)."""
    p = normalize(prefix)
    hits = [i for i, s in enumerate(normalized_names) if s.startswith(p)]
    hits.sort(key=lambda i: normalized_names[i])
    return [records[i] for i in hits[:limit]]


def bf_sort(records):
    return sorted(records, key=lambda r: (normalize(r.estado), normalize(r.municipio), normalize(r.asentamiento)))



SORT_ALGORITHMS = {
    "insercion": insertion_sort,
    "mezcla": merge_sort,
    "heap": heap_sort,
}

SECTOR_DIVISOR = 100   # aristas entre municipios que comparten los 3 primeros dígitos
WEIGHT_SCALE = 100.0   # peso = 1 + |diferencia de CP promedio| / WEIGHT_SCALE


def build_municipio_graph(records):
    """Grafo de municipios.

    Nodo: un municipio (estado + municipio).
    Arista: dos municipios comparten al menos un "sector" postal, es decir,
    los mismos 3 primeros dígitos de su código postal. Los sectores agrupan
    zonas de reparto vecinas, así que es una aproximación de contigüidad
    geográfica, ya que el catálogo no trae coordenadas.
    Peso: 1 + |CP promedio de A − CP promedio de B| / 100. Cada salto cuesta
    al menos 1, y entre dos vecinas de sector distinto cuenta además su
    distancia numérica. Dijkstra prefiere así cadenas de zonas cercanas.
    Devuelve (grafo, tabla normalizada -> nombre visible).
    """
    munis = HashTable(1 << 12)   # (estado_n, municipio_n) -> [nombre, suma_cp, n, sectores]
    for r in records:
        nk = (normalize(r.estado), normalize(r.municipio))
        info = munis.get(nk)
        if info is None:
            info = [f"{r.municipio}, {r.estado}", 0, 0, HashTable(8)]
            munis.put(nk, info)
        info[1] += r.cp
        info[2] += 1
        info[3].put(r.cp // SECTOR_DIVISOR, True)

    g = Graph()
    lookup = HashTable(len(munis) * 2 + 16)
    ids = HashTable(len(munis) * 2 + 16)
    sectors = HashTable(1 << 12)   # sector -> DynamicArray de (id, promedio)
    for nk, info in munis.items():
        gid = g.add_node(info[0])
        lookup.put(nk, info[0])
        ids.put(nk, gid)
        mean = info[1] / info[2]
        for sec, _ in info[3].items():
            bucket = sectors.get(sec)
            if bucket is None:
                bucket = DynamicArray()
                sectors.put(sec, bucket)
            bucket.append((gid, mean))

    seen_pairs = HashTable(1 << 16)
    for _, bucket in sectors.items():
        n = len(bucket)
        for i in range(n):
            ui, um = bucket[i]
            for j in range(i + 1, n):
                vi, vm = bucket[j]
                pair = (ui, vi) if ui < vi else (vi, ui)
                if pair in seen_pairs:
                    continue
                seen_pairs.put(pair, True)
                w = 1.0 + abs(um - vm) / WEIGHT_SCALE
                g.add_edge(ui, vi, w)
    return g, lookup, ids


class PostalEngine:
    def __init__(self, records, lru_capacity=1024):
        self.records = DynamicArray()
        self.by_cp = HashTable(max(16, len(records)))
        self.bst = BST()
        self.trie = Trie()
        for r in records:
            self.records.append(r)
            bucket = self.by_cp.get(r.cp)
            if bucket is None:
                bucket = DynamicArray()
                self.by_cp.put(r.cp, bucket)
            bucket.append(r)
            self.trie.insert(r.asentamiento, r)
        # El BST guarda una entrada por código postal distinto (su bucket),
        # no una por registro: menos inserciones y el mismo resultado.
        for cp, bucket in self.by_cp.items():
            self.bst.insert(cp, bucket)

        self.graph, self._muni_names, self._muni_ids = build_municipio_graph(self.records)
        self._counts = self._build_counts()
        self.cache = LRUCache(lru_capacity)
        self.history = UndoRedo()
        self.pending = BatchQueue()

    # ---------- consultas básicas (usan los índices) ----------

    def lookup(self, cp):
        """Registros de un código postal. Pasa primero por el caché LRU."""
        cp = int(cp)
        cached = self.cache.get(cp)
        if cached is not None:
            return cached
        bucket = self.by_cp.get(cp)
        result = list(bucket) if bucket is not None else []
        self.cache.put(cp, result)
        return result

    def range(self, lo, hi):
        """Registros con lo <= CP <= hi, en orden de código postal."""
        out = []
        for bucket in self.bst.range_query(int(lo), int(hi)):
            for r in bucket:
                out.append(r)
        return out

    def autocomplete(self, prefix, limit=10):
        """Asentamientos cuyo nombre empieza con `prefix`, en orden alfabético."""
        return self.trie.prefix_search(prefix, limit=limit)

    def sort(self, fields=("estado", "municipio", "asentamiento"), algorithm="mezcla", limit=None):
        """Ordena el catálogo por varios campos. Algoritmo: insercion | mezcla | heap."""
        if algorithm not in SORT_ALGORITHMS:
            raise ValueError(f"algoritmo desconocido: {algorithm}")
        ordered = SORT_ALGORITHMS[algorithm](list(self.records), key=make_key(*fields))
        return ordered[:limit] if limit is not None else ordered

    def top_municipios(self, k=10):
        """Los k municipios con más asentamientos (heap de tamaño k). Devuelve [(conteo, nombre)]."""
        pairs = []
        for _, gid in self._muni_ids.items():
            pairs.append((self._counts.get(gid, 0), self.graph.names[gid]))
        return top_k(pairs, k, key=lambda x: x[0])

    def _build_counts(self):
        """Asentamientos por municipio, guardados por id de nodo del grafo."""
        counts = HashTable(1 << 12)
        for r in self.records:
            gid = self._muni_ids.get((normalize(r.estado), normalize(r.municipio)))
            counts.put(gid, counts.get(gid, 0) + 1)
        return counts

    # ---------- grafo ----------

    def vecinos(self, estado, municipio, hops=1):
        """Municipios alcanzables en <= hops saltos (BFS). Devuelve [(nombre, saltos)]."""
        gid = self._resolve_muni(estado, municipio)
        if gid is None:
            return None
        return self.graph.bfs_within(gid, hops)

    def ruta(self, origen, destino):
        """Ruta de menor costo entre dos municipios (Dijkstra).

        origen y destino son tuplas (estado, municipio). Devuelve (costo, [nombres]).
        """
        a = self._resolve_muni(*origen)
        b = self._resolve_muni(*destino)
        if a is None or b is None:
            return None
        return self.graph.dijkstra(a, b)

    def _resolve_muni(self, estado, municipio):
        return self._muni_ids.get((normalize(estado), normalize(municipio)))

    # ---------- historial y lotes ----------

    def _exec(self, name, args):
        return getattr(self, name)(*args)

    def run(self, name, *args):
        """Ejecuta una consulta y la registra para deshacer/rehacer."""
        self.history.do((name, args))
        return self._exec(name, args)

    def undo(self):
        q = self.history.undo()
        return None if q is None else self._exec(*q)

    def redo(self):
        q = self.history.redo()
        return None if q is None else self._exec(*q)

    def enqueue(self, name, *args):
        self.pending.enqueue((name, args))

    def process_batch(self):
        """Ejecuta todas las consultas pendientes en orden FIFO."""
        out = []
        while len(self.pending):
            name, args = self.pending.dequeue()
            out.append((name, args, self._exec(name, args)))
        return out


# ---------- benchmark ----------
DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "codigos_postales.csv")
OUT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "results")
SEED = 42
N_LOOKUP = 200
N_RANGE = 200
N_AUTOCOMPLETE = 30          # la fuerza bruta normaliza cada fila: es lenta a propósito
RANGE_WIDTH = 300            # p. ej. 97000–97299
INSERTION_MAX_N = 10000      # O(n²): por encima de esto no se mide


def timed_avg(fn, args_list):
    t0 = time.perf_counter()
    for args in args_list:
        fn(*args)
    return (time.perf_counter() - t0) / len(args_list)


def build_engine_timed(sample):
    t0 = time.perf_counter()
    e = PostalEngine(list(sample), lru_capacity=1024)
    return e, time.perf_counter() - t0


def build_peak_mb(sample):
    tracemalloc.start()
    e = PostalEngine(list(sample), lru_capacity=1024)
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    del e
    return peak / 1e6


def bst_heights(sample):
    """Altura del BST con las mismas claves en orden ordenado y en orden aleatorio."""
    cps = sorted({r.cp for r in sample})
    sorted_tree = BST()
    for c in cps:
        sorted_tree.insert(c, c)
    shuffled = cps[:]
    random.Random(SEED).shuffle(shuffled)
    rnd_tree = BST()
    for c in shuffled:
        rnd_tree.insert(c, c)
    return len(cps), sorted_tree.height(), rnd_tree.height()


def lru_experiment(engine, sample, n_queries=5000):
    """Carga de trabajo realista: 80% de las consultas van a 50 códigos populares."""
    rng = random.Random(SEED)
    cps = sorted({r.cp for r in sample})
    popular = rng.sample(cps, min(50, len(cps)))
    engine.cache.reset_stats()
    for _ in range(n_queries):
        cp = rng.choice(popular) if rng.random() < 0.8 else rng.choice(cps)
        engine.lookup(cp)
    return engine.cache.hit_rate()


def bench_size(records, n, rows):
    rng = random.Random(SEED)
    sample = records if n >= len(records) else rng.sample(records, n)
    label = f"{n}"
    print(f"\n=== n = {len(sample)} ===")

    engine, build_s = build_engine_timed(sample)
    peak_mb = build_peak_mb(sample)
    rows.append((n, "construcción", "motor", build_s, "s"))
    rows.append((n, "memoria pico construcción", "motor", peak_mb, "MB"))
    print(f"construcción: {build_s:.2f} s   memoria pico: {peak_mb:.1f} MB")

    cps = sorted({r.cp for r in sample})
    lookup_args = [(rng.choice(cps),) for _ in range(N_LOOKUP)]
    t_bf = timed_avg(lambda cp: bf_lookup(sample, cp), lookup_args)
    t_ix = timed_avg(lambda cp: engine.by_cp.get(cp), lookup_args)
    rows.append((n, "búsqueda exacta por CP (promedio)", "fuerza bruta", t_bf * 1e6, "µs"))
    rows.append((n, "búsqueda exacta por CP (promedio)", "hash propia", t_ix * 1e6, "µs"))

    lo_min, lo_max = cps[0], cps[-1]
    range_args = []
    for _ in range(N_RANGE):
        lo = rng.randrange(lo_min, max(lo_min + 1, lo_max - RANGE_WIDTH))
        range_args.append((lo, lo + RANGE_WIDTH - 1))
    t_bf = timed_avg(lambda lo, hi: bf_range(sample, lo, hi), range_args)
    t_ix = timed_avg(lambda lo, hi: engine.bst.range_query(lo, hi), range_args)
    rows.append((n, "rango de CP de 300 valores (promedio)", "fuerza bruta", t_bf * 1e6, "µs"))
    rows.append((n, "rango de CP de 300 valores (promedio)", "BST", t_ix * 1e6, "µs"))

    names = [r.asentamiento for r in sample]
    prefixes = []
    for _ in range(N_AUTOCOMPLETE):
        nm = normalize(rng.choice(names))
        prefixes.append((nm[:4] if len(nm) >= 4 else nm,))
    t_bf = timed_avg(lambda p: bf_autocomplete(sample, p, 10), prefixes[:N_AUTOCOMPLETE])
    t_ix = timed_avg(lambda p: engine.trie.prefix_search(p, limit=10), prefixes)
    rows.append((n, "autocompletado por prefijo (promedio)", "fuerza bruta", t_bf * 1e6, "µs"))
    # Variante justa: la fuerza bruta no paga la normalización en cada consulta.
    pre_names = [normalize(s) for s in names]
    t_pre = timed_avg(lambda p: bf_autocomplete_pre(sample, pre_names, p, 10), prefixes[:N_AUTOCOMPLETE])
    rows.append((n, "autocompletado por prefijo (promedio)", "fuerza bruta (nombres pre-normalizados)", t_pre * 1e6, "µs"))
    rows.append((n, "autocompletado por prefijo (promedio)", "trie", t_ix * 1e6, "µs"))

    key = make_key("estado", "municipio", "asentamiento")
    t0 = time.perf_counter()
    bf_sort(sample)
    rows.append((n, "ordenar por estado, municipio, asentamiento", "sorted() de la biblioteca", time.perf_counter() - t0, "s"))
    for name, fn in [("mezcla (divide y vencerás)", merge_sort), ("heap", heap_sort)]:
        t0 = time.perf_counter()
        fn(sample, key=key)
        rows.append((n, "ordenar por estado, municipio, asentamiento", name, time.perf_counter() - t0, "s"))
    if n <= INSERTION_MAX_N:
        t0 = time.perf_counter()
        insertion_sort(sample, key=key)
        rows.append((n, "ordenar por estado, municipio, asentamiento", "inserción (cuadrático)", time.perf_counter() - t0, "s"))
    else:
        rows.append((n, "ordenar por estado, municipio, asentamiento", "inserción (cuadrático)", float("nan"), "s (no medido, O(n²))"))

    m, h_sorted, h_rnd = bst_heights(sample)
    rows.append((n, "altura del BST (claves distintas)", "entrada ordenada", h_sorted, f"niveles (m={m})"))
    rows.append((n, "altura del BST (claves distintas)", "entrada aleatoria", h_rnd, f"niveles (m={m})"))
    print(f"BST con {m} claves: altura ordenada={h_sorted}, aleatoria={h_rnd}")

    hit = lru_experiment(engine, sample)
    rows.append((n, "tasa de aciertos LRU (5 000 consultas, 80% populares)", "LRU 1024", hit * 100, "%"))
    print(f"LRU hit rate: {hit * 100:.1f}%")


def write_csv(rows):
    os.makedirs(OUT_DIR, exist_ok=True)
    path = os.path.join(OUT_DIR, "benchmark.csv")
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["n", "métrica", "método", "valor", "unidad"])
        for r in rows:
            w.writerow([r[0], r[1], r[2], f"{r[3]:.6g}", r[4]])
    return path


def make_charts(rows):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    def series(metric):
        out = {}
        for n, m, meth, val, _ in rows:
            if m == metric:
                out.setdefault(meth, []).append((n, val))
        return out

    specs = [
        ("búsqueda exacta por CP (promedio)", "benchmark_busqueda_exacta.png", "µs por consulta"),
        ("rango de CP de 300 valores (promedio)", "benchmark_rango.png", "µs por consulta"),
        ("autocompletado por prefijo (promedio)", "benchmark_autocompletado.png", "µs por consulta"),
        ("ordenar por estado, municipio, asentamiento", "benchmark_ordenamiento.png", "segundos"),
    ]
    for metric, fname, ylabel in specs:
        fig, ax = plt.subplots(figsize=(7, 4.2))
        for meth, pts in series(metric).items():
            pts = [(n, v) for n, v in pts if v == v]   # descarta NaN
            ax.plot([p[0] for p in pts], [p[1] for p in pts], marker="o", label=meth)
        ax.set_xscale("log")
        ax.set_yscale("log")
        ax.set_xlabel("registros (n)")
        ax.set_ylabel(ylabel)
        ax.set_title(metric)
        ax.grid(True, which="both", alpha=0.3)
        ax.legend()
        fig.tight_layout()
        fig.savefig(os.path.join(OUT_DIR, fname), dpi=130)
        plt.close(fig)

    fig, ax = plt.subplots(figsize=(7, 4.2))
    for meth, pts in series("altura del BST (claves distintas)").items():
        ax.plot([p[0] for p in pts], [p[1] for p in pts], marker="o", label=meth)
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("registros (n)")
    ax.set_ylabel("altura del árbol (niveles)")
    ax.set_title("BST: altura con entrada ordenada vs aleatoria")
    ax.grid(True, which="both", alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(os.path.join(OUT_DIR, "benchmark_bst_altura.png"), dpi=130)
    plt.close(fig)


def benchmark_completo():
    rapido = "--rapido" in sys.argv
    records, rep = load_csv(DATA)
    records = list(records)
    print(f"Dataset: {len(records)} registros cargados ({rep})")
    sizes = [1000, 10000] if rapido else [1000, 10000, 50000, len(records)]
    rows = []
    for n in sizes:
        bench_size(records, n, rows)
    path = write_csv(rows)
    make_charts(rows)
    print(f"\nResultados: {path}")


# ---------- demo ----------
DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "codigos_postales.csv")


def show(titulo, registros, limite=5):
    print(f"\n{titulo}  ->  {len(registros)} resultado(s)")
    for r in list(registros)[:limite]:
        print(f"   {r.cp_str()}  {r.asentamiento:<35} {r.municipio}, {r.estado}")


def demo():
    t0 = time.perf_counter()
    records, rep = load_csv(DATA)
    print(f"Carga: {rep['cargadas']} registros en {time.perf_counter() - t0:.2f} s "
          f"(descartados: {rep['cp_invalido'] + rep['campos_vacios']}, duplicados: {rep['duplicados']})")

    t0 = time.perf_counter()
    e = PostalEngine(list(records), lru_capacity=1024)
    print(f"Índices construidos en {time.perf_counter() - t0:.2f} s "
          f"(grafo: {len(e.graph.names)} municipios, {e.graph.edges} aristas)")

    show("Búsqueda exacta 97000 (hash)", e.lookup(97000))
    show("Rango 97000–97299 (BST)", e.range(97000, 97299), limite=3)
    show("Autocompletado 'merida' (trie)", e.autocomplete("merida", limit=5))
    print("\nTop 5 municipios con más asentamientos (heap):")
    for conteo, nombre in e.top_municipios(5):
        print(f"   {conteo:>5}  {nombre}")

    print("\nVecinos a 1 salto de Mérida, Yucatán (BFS):")
    for nombre, saltos in e.vecinos("Yucatán", "Mérida", hops=1)[:6]:
        print(f"   {saltos}  {nombre}")

    costo, ruta = e.ruta(("Yucatán", "Mérida"), ("Yucatán", "Progreso"))
    print(f"\nRuta más corta Mérida -> Progreso (Dijkstra): costo {costo:.2f}")
    print("   " + " -> ".join(ruta))

    e.run("lookup", 97000)
    e.run("range", 97000, 97299)
    print("\nHistorial:", "deshacer ->", len(e.undo() or []), "registros de la consulta anterior")
    print("Rehacer  ->", len(e.redo() or []), "registros")

    e.enqueue("lookup", 97000)
    e.enqueue("autocomplete", "itz")
    lote = e.process_batch()
    print(f"\nLote de {len(lote)} consultas procesadas en orden FIFO")

    print(f"\nCaché LRU: aciertos {e.cache.hits}, fallos {e.cache.misses}, "
          f"tasa {e.cache.hit_rate() * 100:.0f}%")


if __name__ == "__main__":
    if "--benchmark" in sys.argv:
        benchmark_completo()
    else:
        demo()
