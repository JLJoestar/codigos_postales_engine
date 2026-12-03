"""Booster: caché LRU con tabla hash y lista doblemente enlazada.

Genera sus CSV y PNG con:  python3 -m booster_lru.lru
"""

import os as _os
import sys as _sys
# Permite ejecutar este archivo directamente (botón Run, o python ruta/al/archivo.py)
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
from modulo_a.indices import HashTable


class _DNode:
    __slots__ = ("key", "value", "prev", "next")

    def __init__(self, key, value):
        self.key = key
        self.value = value
        self.prev = None
        self.next = None


class LRUCache:
    def __init__(self, capacity):
        if capacity < 1:
            raise ValueError("capacidad debe ser >= 1")
        self.capacity = capacity
        self._map = HashTable(capacity * 2)
        self._head = _DNode(None, None)   # centinela: más reciente = head.next
        self._tail = _DNode(None, None)   # centinela: menos reciente = tail.prev
        self._head.next = self._tail
        self._tail.prev = self._head
        self.hits = 0
        self.misses = 0

    def _unlink(self, node):
        node.prev.next = node.next
        node.next.prev = node.prev

    def _push_front(self, node):
        node.prev = self._head
        node.next = self._head.next
        self._head.next.prev = node
        self._head.next = node

    def get(self, key, default=None):
        node = self._map.get(key)
        if node is None:
            self.misses += 1
            return default
        self.hits += 1
        self._unlink(node)
        self._push_front(node)
        return node.value

    def put(self, key, value):
        node = self._map.get(key)
        if node is not None:
            node.value = value
            self._unlink(node)
            self._push_front(node)
            return
        if len(self._map) >= self.capacity:
            lru = self._tail.prev
            self._unlink(lru)
            self._map.delete(lru.key)
        node = _DNode(key, value)
        self._map.put(key, node)
        self._push_front(node)

    def __len__(self):
        return len(self._map)

    def __contains__(self, key):
        return key in self._map

    def hit_rate(self):
        total = self.hits + self.misses
        return self.hits / total if total else 0.0

    def reset_stats(self):
        self.hits = 0
        self.misses = 0


# ---------- salidas del booster: python3 -m booster_lru.lru ----------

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
    cps = sorted({r.cp for r in registros})
    rng = random.Random(42)
    populares = rng.sample(cps, min(50, len(cps)))
    # Carga: 80% a códigos populares, 20% al azar. Misma secuencia para cada capacidad.
    carga = [rng.choice(populares) if rng.random() < 0.8 else rng.choice(cps) for _ in range(20000)]

    filas = []
    for cap in [16, 64, 256, 1024, 4096]:
        cache = LRUCache(cap)
        t0 = time.perf_counter()
        for cp in carga:
            if cache.get(cp) is None:
                cache.put(cp, cp)
        dt = time.perf_counter() - t0
        filas.append({"capacidad": cap, "consultas": len(carga), "aciertos": cache.hits,
                      "fallos": cache.misses, "tasa_aciertos_pct": round(cache.hit_rate() * 100, 2),
                      "microsegundos_por_consulta": round(dt / len(carga) * 1e6, 3)})
        print(filas[-1])

    ruta_csv = os.path.join(salida, "booster_lru.csv")
    with open(ruta_csv, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(filas[0].keys()))
        w.writeheader()
        w.writerows(filas)

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(7, 4.2))
    ax.plot([f["capacidad"] for f in filas], [f["tasa_aciertos_pct"] for f in filas], marker="o")
    ax.set_xscale("log", base=2)
    ax.set_xlabel("capacidad del caché (entradas)")
    ax.set_ylabel("tasa de aciertos (%)")
    ax.set_ylim(0, 100)
    ax.set_title("Booster LRU: aciertos según capacidad")
    ax.grid(True, which="both", alpha=0.3)
    fig.tight_layout()
    fig.savefig(os.path.join(salida, "booster_lru.png"), dpi=130)
    print("Escrito:", ruta_csv)


if __name__ == "__main__":
    main()
