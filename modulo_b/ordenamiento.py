"""Módulo B: ordenamiento y ranking.

Inserción (cuadrático), mezcla (divide y vencerás) y heap; orden por varias llaves;
Top-K con heap propio.

Genera sus CSV y PNG con:  python3 -m modulo_b.ordenamiento
"""

import os as _os
import sys as _sys
# Permite ejecutar este archivo directamente (botón Run, o python ruta/al/archivo.py)
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
from modulo_a.indices import normalize


class BinaryHeap:
    """Min-heap sobre un arreglo. Cada elemento es (prioridad, valor).

    Las prioridades deben ser comparables con `<`. Para desempatar sin
    comparar valores, usar prioridades tipo (clave, secuencia).
    """

    def __init__(self):
        self._a = []

    def push(self, priority, value):
        a = self._a
        a.append((priority, value))
        i = len(a) - 1
        while i > 0:
            parent = (i - 1) // 2
            if a[i][0] < a[parent][0]:
                a[i], a[parent] = a[parent], a[i]
                i = parent
            else:
                break

    def pop(self):
        a = self._a
        if not a:
            raise IndexError("heap vacío")
        top = a[0]
        last = a.pop()
        if a:
            a[0] = last
            n = len(a)
            i = 0
            while True:
                l, r = 2 * i + 1, 2 * i + 2
                smallest = i
                if l < n and a[l][0] < a[smallest][0]:
                    smallest = l
                if r < n and a[r][0] < a[smallest][0]:
                    smallest = r
                if smallest == i:
                    break
                a[i], a[smallest] = a[smallest], a[i]
                i = smallest
        return top

    def peek(self):
        return self._a[0]

    def __len__(self):
        return len(self._a)

    def __bool__(self):
        return bool(self._a)


def top_k(items, k, key=lambda x: x):
    """Los k elementos con mayor `key`, en orden descendente.

    Mantiene un min-heap de tamaño k: O(n log k), frente a O(n log n) de ordenar todo.
    """
    if k <= 0:
        return []
    h = BinaryHeap()
    seq = 0
    for item in items:
        pri = (key(item), -seq)   # -seq: a igual clave, gana el que llegó antes
        seq += 1
        if len(h) < k:
            h.push(pri, item)
        elif pri > h.peek()[0]:
            h.pop()
            h.push(pri, item)
    out = []
    while h:
        out.append(h.pop()[1])
    out.reverse()
    return out



def insertion_sort(items, key=lambda x: x):
    a = [(key(x), x) for x in items]
    for i in range(1, len(a)):
        cur = a[i]
        j = i - 1
        while j >= 0 and a[j][0] > cur[0]:
            a[j + 1] = a[j]
            j -= 1
        a[j + 1] = cur
    return [x for _, x in a]


def merge_sort(items, key=lambda x: x):
    pairs = [(key(x), x) for x in items]
    return [x for _, x in _merge_sort(pairs)]


def _merge_sort(a):
    n = len(a)
    if n <= 1:
        return a
    mid = n // 2
    left = _merge_sort(a[:mid])
    right = _merge_sort(a[mid:])
    out = []
    i = j = 0
    while i < len(left) and j < len(right):
        if right[j][0] < left[i][0]:
            out.append(right[j])
            j += 1
        else:       # <= conserva el orden original en empates (estable)
            out.append(left[i])
            i += 1
    out.extend(left[i:])
    out.extend(right[j:])
    return out


def heap_sort(items, key=lambda x: x):
    h = BinaryHeap()
    for seq, x in enumerate(items):
        h.push((key(x), seq), x)     # seq desempata sin comparar valores
    return [h.pop()[1] for _ in range(len(h))]


def make_key(*fields):
    """Llave compuesta para ordenar por varios campos.

    Campos de texto se normalizan (sin acentos ni mayúsculas). Campos
    numéricos se comparan tal cual. Ejemplo: make_key('estado', 'municipio').
    """
    def key(reg):
        parts = []
        for f in fields:
            v = getattr(reg, f)
            parts.append(normalize(v) if isinstance(v, str) else v)
        return tuple(parts)
    return key


# ---------- salidas del módulo B: python3 -m modulo_b.ordenamiento ----------

def _rutas():
    import os
    raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(raiz, "data", "codigos_postales.csv"), os.path.join(raiz, "results")


def main():
    import csv
    import os
    import random
    import time
    from nucleo.motor import load_csv

    datos, salida = _rutas()
    os.makedirs(salida, exist_ok=True)
    registros = list(load_csv(datos)[0])
    llave = make_key("estado", "municipio", "asentamiento")
    rng = random.Random(42)
    filas = []
    for n in [1000, 10000, 50000, len(registros)]:
        muestra = registros if n >= len(registros) else rng.sample(registros, n)
        fila = {"n": len(muestra)}
        referencia = sorted(muestra, key=llave)
        for nombre, fn in [("sorted_biblioteca", None), ("mezcla", merge_sort), ("heap", heap_sort),
                           ("insercion", insertion_sort)]:
            if nombre == "insercion" and n > 10000:
                fila[nombre + "_s"] = ""
                continue
            t0 = time.perf_counter()
            if fn is None:
                resultado = sorted(muestra, key=llave)
            else:
                resultado = fn(muestra, key=llave)
            fila[nombre + "_s"] = round(time.perf_counter() - t0, 4)
            assert [llave(r) for r in resultado] == [llave(r) for r in referencia], nombre
        filas.append(fila)
        print(fila)

    cps = [r.cp for r in registros]
    top = top_k(cps, 10)
    assert top == sorted(cps, reverse=True)[:10], "Top-K no coincide"
    filas_top = [{"posicion": i + 1, "cp": c} for i, c in enumerate(top)]

    ruta_csv = os.path.join(salida, "modulo_b_ordenamiento.csv")
    with open(ruta_csv, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(filas[0].keys()))
        w.writeheader()
        w.writerows(filas)
    with open(os.path.join(salida, "modulo_b_top10.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["posicion", "cp"])
        w.writeheader()
        w.writerows(filas_top)

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(7, 4.2))
    ns = [f["n"] for f in filas]
    for nombre in ["sorted_biblioteca", "mezcla", "heap", "insercion"]:
        pts = [(f["n"], f[nombre + "_s"]) for f in filas if f[nombre + "_s"] != ""]
        ax.plot([p[0] for p in pts], [p[1] for p in pts], marker="o", label=nombre)
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("registros (n)")
    ax.set_ylabel("segundos")
    ax.set_title("Módulo B: tiempo de ordenamiento")
    ax.grid(True, which="both", alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(os.path.join(salida, "modulo_b_ordenamiento.png"), dpi=130)
    print("Escrito:", ruta_csv)


if __name__ == "__main__":
    main()
