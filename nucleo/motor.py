"""Núcleo: carga del CSV, motor que une los índices, línea base de fuerza bruta,
benchmark completo y demo.

    python3 -m nucleo.motor --demo        demo para el pitch
    python3 -m nucleo.motor --benchmark   benchmark completo (CSV y PNG en results/)
"""

import os as _os
import sys as _sys
# Permite ejecutar este archivo directamente (botón Run, o python ruta/al/archivo.py)
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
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
    """Una fila de la base. Los campos que no existan en la base quedan vacíos o en None."""

    __slots__ = ("cp", "estado", "municipio", "asentamiento", "fila")

    def __init__(self, cp, estado, municipio, asentamiento, fila=()):
        self.cp = cp                 # entero de 5 dígitos, o None si la base no tiene CP válido
        self.estado = estado
        self.municipio = municipio
        self.asentamiento = asentamiento
        self.fila = fila             # valores originales de la fila, por si se necesitan

    def cp_str(self):
        return "" if self.cp is None else f"{self.cp:05d}"

    def __repr__(self):
        return f"Registro({self.cp_str()}, {self.asentamiento!r}, {self.municipio!r}, {self.estado!r})"

    def __eq__(self, other):
        return isinstance(other, Registro) and self.fila == other.fila and self.cp == other.cp

    def __hash__(self):
        return hash((self.cp, self.fila))


# Nombres aceptados para cada campo lógico (sin acentos, minúsculas, guiones bajos como espacios).
ALIAS = {
    "cp": ["codigo postal", "cp", "codigo", "d codigo", "zip", "postal code"],
    "estado": ["estado", "d estado", "state"],
    "municipio": ["municipio", "d mnpio", "mnpio", "municipality", "alcaldia"],
    "asentamiento": ["asentamiento", "d asenta", "colonia", "nombre", "name", "neighborhood"],
}


def detectar_columnas(encabezado, mapa=None):
    """Índice de columna para cada campo lógico, o None si no se encontró.

    `mapa` permite indicar el nombre exacto de la columna, p. ej. {"cp": "Clave"}.
    """
    nombres = [normalize(h).replace("_", " ") for h in encabezado]
    cols = {}
    for campo, alias in ALIAS.items():
        cols[campo] = None
        if mapa and campo in mapa:
            if mapa[campo] in encabezado:
                cols[campo] = encabezado.index(mapa[campo])
            continue
        for a in alias:
            if a in nombres:
                cols[campo] = nombres.index(a)
                break
    return cols


def _leer_csv(raw):
    """CSV: detecta codificación (UTF-8 o Windows) y separador (coma, punto y coma o tabulador)."""
    import io
    try:
        texto = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = raw.decode("cp1252", errors="replace")
    primera = texto.split("\n", 1)[0]
    separador = max([",", ";", "\t"], key=lambda d: primera.count(d))
    return [fila for fila in csv.reader(io.StringIO(texto), delimiter=separador)]


def _leer_xlsx(path):
    """XLSX (Excel moderno): primera hoja, leída con la biblioteca estándar."""
    import re
    import zipfile
    import xml.etree.ElementTree as ET
    ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    with zipfile.ZipFile(path) as z:
        nombres = z.namelist()
        compartidas = []
        if "xl/sharedStrings.xml" in nombres:
            for si in ET.fromstring(z.read("xl/sharedStrings.xml")).iter(ns + "si"):
                compartidas.append("".join(t.text or "" for t in si.iter(ns + "t")))
        hojas = sorted(n for n in nombres if n.startswith("xl/worksheets/sheet") and n.endswith(".xml"))
        candidatas = [ET.fromstring(z.read(h)) for h in hojas]
    raiz = max(candidatas, key=lambda r: max((len(f.findall(ns + "c")) for f in r.iter(ns + "row")), default=0))
    filas = []
    for fila in raiz.iter(ns + "row"):
        celdas = {}
        for c in fila.findall(ns + "c"):
            letras = "".join(ch for ch in c.get("r", "A") if ch.isalpha())
            col = 0
            for ch in letras:
                col = col * 26 + (ord(ch.upper()) - 64)
            col -= 1
            tipo = c.get("t")
            v = c.find(ns + "v")
            if tipo == "s":
                valor = compartidas[int(v.text)] if v is not None else ""
            elif tipo == "inlineStr":
                valor = "".join(t.text or "" for t in c.iter(ns + "t"))
            else:
                valor = v.text if v is not None and v.text is not None else ""
                if re.fullmatch(r"-?\d+\.0+", valor):      # 1000.0 -> 1000
                    valor = valor.split(".")[0]
            celdas[col] = valor
        filas.append([celdas.get(i, "") for i in range(max(celdas) + 1)] if celdas else [])
    return filas


def _leer_html(raw):
    """Tabla HTML guardada con extensión .xls (así las entrega Correos de México)."""
    from html.parser import HTMLParser

    class Tabla(HTMLParser):
        def __init__(self):
            super().__init__()
            self.filas, self.fila, self.celda = [], None, None

        def handle_starttag(self, tag, attrs):
            if tag == "tr":
                self.fila = []
            elif tag in ("td", "th"):
                self.celda = []

        def handle_endtag(self, tag):
            if tag in ("td", "th") and self.celda is not None:
                self.fila.append(" ".join("".join(self.celda).split()))
                self.celda = None
            elif tag == "tr" and self.fila is not None:
                self.filas.append(self.fila)
                self.fila = None

        def handle_data(self, d):
            if self.celda is not None:
                self.celda.append(d)

    p = Tabla()
    try:
        p.feed(raw.decode("utf-8-sig"))
    except UnicodeDecodeError:
        p.feed(raw.decode("iso-8859-1"))
    return p.filas


def _leer_xls_binario(path):
    try:
        import xlrd
    except ImportError:
        raise ValueError("Este .xls es del formato antiguo de Excel. Ábranlo en Excel y guárdenlo "
                         "como .xlsx o .csv, o instalen xlrd con: pip install xlrd")
    libro = xlrd.open_workbook(path)
    mejor, mejor_ancho = [], -1
    for hoja in libro.sheets():           # la hoja de datos es la de más columnas (la otra suele ser una nota)
        filas = []
        for i in range(hoja.nrows):
            fila = []
            for c in hoja.row(i):
                if c.ctype == xlrd.XL_CELL_NUMBER and c.value == int(c.value):
                    fila.append(str(int(c.value)))
                else:
                    fila.append(str(c.value).strip())
            filas.append(fila)
        ancho = max((len(f) for f in filas), default=0)
        if ancho > mejor_ancho:
            mejor, mejor_ancho = filas, ancho
    return mejor


def leer_filas(path):
    """Lista de filas (listas de texto) de un CSV, XLSX, XLS o tabla HTML con extensión .xls."""
    with open(path, "rb") as fh:
        raw = fh.read()
    if raw[:2] == b"PK":
        return _leer_xlsx(path)
    if raw[:4] == b"\xd0\xcf\x11\xe0":
        return _leer_xls_binario(path)
    if raw.lstrip()[:1] == b"<":
        return _leer_html(raw)
    return _leer_csv(raw)


def load_csv(path, mapa=None):
    """Carga una base (CSV, XLSX, XLS o HTML) con cualquier encabezado reconocible.

    Devuelve (registros: DynamicArray de Registro, reporte: dict).
    Reglas:
      - Antes del encabezado se saltan filas vacías o de aviso.
      - Filas vacías o con menos columnas que el encabezado: se descartan y se cuentan.
      - Código postal: se rellena con ceros a 5 dígitos. Si no es válido, el registro se
        conserva con cp=None (sigue disponible para autocompletado).
      - Duplicados exactos (todas las columnas iguales): se conserva una sola fila.
    """
    report = {"filas_leidas": 0, "vacias": 0, "malformadas": 0, "sin_cp": 0,
              "duplicados": 0, "cargadas": 0, "columnas": {}}
    records = DynamicArray()
    seen = HashTable(1 << 18)

    filas = leer_filas(path)
    encabezado, cols, inicio = None, None, 0
    for i, fila in enumerate(filas):
        fila = [c.strip() for c in fila]
        if not any(fila):
            continue
        candidato = detectar_columnas(fila, mapa)
        if any(v is not None for v in candidato.values()):
            encabezado, cols, inicio = fila, candidato, i + 1
            break
    if encabezado is None:
        raise ValueError("No reconozco ninguna columna. Usen mapa=... con los nombres de sus columnas.")
    report["columnas"] = {k: (encabezado[v] if v is not None else None) for k, v in cols.items()}

    for fila in filas[inicio:]:
        report["filas_leidas"] += 1
        fila = [c.strip() for c in fila]
        if not any(fila):
            report["vacias"] += 1
            continue
        if len(fila) < len(encabezado):
            report["malformadas"] += 1
            continue
        clave = tuple(fila[:len(encabezado)])
        if clave in seen:
            report["duplicados"] += 1
            continue
        seen.put(clave, True)

        def campo(nombre):
            i = cols[nombre]
            return fila[i] if i is not None else ""

        cp_txt = campo("cp")
        if cp_txt.isdigit() and len(cp_txt) < 5:
            cp_txt = cp_txt.zfill(5)
        if cp_txt.isdigit() and len(cp_txt) == 5:
            cp = int(cp_txt)
        else:
            cp = None
            report["sin_cp"] += 1
        records.append(Registro(cp, campo("estado"), campo("municipio"),
                                campo("asentamiento"), tuple(fila)))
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
        if r.cp is None or not r.municipio:
            continue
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
            self.trie.insert(r.asentamiento, r)
            if r.cp is None:
                continue
            bucket = self.by_cp.get(r.cp)
            if bucket is None:
                bucket = DynamicArray()
                self.by_cp.put(r.cp, bucket)
            bucket.append(r)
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
            if gid is None:          # sin CP o sin municipio: no es un nodo del grafo
                continue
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
    records, rep = load_csv(ruta_datos())
    records = [r for r in records if r.cp is not None]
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


def ruta_datos():
    """Ruta del CSV: `--datos ruta.csv` o el archivo por omisión en data/."""
    if "--datos" in sys.argv:
        return sys.argv[sys.argv.index("--datos") + 1]
    return DATA


def demo():
    t0 = time.perf_counter()
    registros, rep = load_csv(ruta_datos())
    print(f"Carga: {rep['cargadas']} registros en {time.perf_counter() - t0:.2f} s")
    print(f"Columnas detectadas: {rep['columnas']}")
    print(f"Descartes: vacías {rep['vacias']}, malformadas {rep['malformadas']}, "
          f"sin CP {rep['sin_cp']}, duplicados {rep['duplicados']}")

    t0 = time.perf_counter()
    e = PostalEngine(list(registros), lru_capacity=1024)
    print(f"Índices en {time.perf_counter() - t0:.2f} s "
          f"(grafo: {len(e.graph.names)} municipios, {e.graph.edges} aristas)")

    con_cp = [r for r in registros if r.cp is not None]
    prefijo = next((r.asentamiento for r in registros if r.asentamiento), "")[:4]
    if con_cp:
        ej = con_cp[0]
        show(f"Búsqueda exacta {ej.cp_str()} (hash)", e.lookup(ej.cp))
        show(f"Rango {ej.cp_str()} a {ej.cp + 299:05d} (BST)", e.range(ej.cp, ej.cp + 299), limite=3)
    else:
        print("\nLa base no tiene códigos postales válidos: no hay hash, BST ni grafo.")
    if prefijo:
        show(f"Autocompletado '{prefijo}' (trie)", e.autocomplete(prefijo, limit=5))

    print("\nTop 5 municipios con más asentamientos (heap):")
    for conteo, nombre in e.top_municipios(5):
        print(f"   {conteo:>5}  {nombre}")

    if con_cp:
        # municipio con vecinos en el grafo, para que la demo muestre algo
        ej = next((r for r in con_cp[:2000] if r.municipio
                   and len(e.vecinos(r.estado, r.municipio, hops=1) or []) > 1), con_cp[0])
    if con_cp and ej.municipio:
        vecindad = e.vecinos(ej.estado, ej.municipio, hops=2) or []
        print(f"\nMunicipios a 2 saltos de {ej.municipio}, {ej.estado} (BFS): {len(vecindad)}")
        for nombre, saltos in vecindad[:6]:
            print(f"   {saltos}  {nombre}")
        cercanos = {nombre for nombre, saltos in vecindad if saltos >= 1}
        otro = next((r for r in con_cp if r.municipio and f"{r.municipio}, {r.estado}" in cercanos), None)
        if otro:
            costo, ruta = e.ruta((ej.estado, ej.municipio), (otro.estado, otro.municipio))
            print(f"\nRuta más corta a {otro.municipio}, {otro.estado} (Dijkstra): costo {costo:.2f}")
            print("   " + " -> ".join(ruta))

    if con_cp:
        e.run("lookup", ej.cp)
        e.run("range", ej.cp, ej.cp + 299)
        print("\nHistorial: deshacer ->", len(e.undo() or []), "registros de la consulta anterior")
        print("Rehacer  ->", len(e.redo() or []), "registros")
        e.enqueue("lookup", ej.cp)
    if prefijo:
        e.enqueue("autocomplete", prefijo)
    lote = e.process_batch()
    print(f"\nLote de {len(lote)} consultas procesadas en orden FIFO")
    print(f"\nCaché LRU: aciertos {e.cache.hits}, fallos {e.cache.misses}, "
          f"tasa {e.cache.hit_rate() * 100:.0f}%")

if __name__ == "__main__":
    if "--benchmark" in sys.argv:
        benchmark_completo()
    else:
        demo()
