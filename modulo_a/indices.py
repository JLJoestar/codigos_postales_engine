"""Módulo A: almacenamiento e índices.

Arreglo dinámico, tabla hash con sondeo lineal, BST para rangos, trie para
autocompletado, y las funciones de normalización y hash propias.

Genera sus CSV y PNG con:  python3 -m modulo_a.indices
"""

import os as _os
import sys as _sys
# Permite ejecutar este archivo directamente (botón Run, o python ruta/al/archivo.py)
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
import unicodedata


MASK32 = 0xFFFFFFFF


def normalize(text):
    """Minúsculas, sin acentos, espacios colapsados. Así 'Mérida  Centro' == 'merida centro'."""
    if text is None:
        return ""
    t = unicodedata.normalize("NFD", str(text).strip())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return " ".join(t.lower().split())


def hash_key(key):
    """Hash propio de 32 bits para enteros, cadenas y tuplas de ellos.

    - Enteros: multiplicación de Knuth (constante áurea de 32 bits). Como la
      constante es impar, claves consecutivas caen en slots distintos.
    - Cadenas: FNV-1a sobre cada carácter.
    - Tuplas: combinación posicional de los hashes de cada elemento.
    """
    if isinstance(key, bool):
        key = int(key)
    if isinstance(key, int):
        return (key * 2654435761) & MASK32
    if isinstance(key, str):
        h = 2166136261
        for ch in key:
            h = ((h ^ ord(ch)) * 16777619) & MASK32
        return h
    if isinstance(key, tuple):
        h = 0x345678
        for part in key:
            h = ((h * 1000003) ^ hash_key(part)) & MASK32
        return h
    raise TypeError(f"Tipo de clave no soportado: {type(key).__name__}")



class DynamicArray:
    __slots__ = ("_data", "_n")

    def __init__(self, items=None, capacity=8):
        self._data = [None] * max(capacity, 1)
        self._n = 0
        if items is not None:
            for x in items:
                self.append(x)

    def append(self, value):
        if self._n == len(self._data):
            self._grow(len(self._data) * 2)
        self._data[self._n] = value
        self._n += 1

    def _grow(self, new_cap):
        new = [None] * new_cap
        for i in range(self._n):
            new[i] = self._data[i]
        self._data = new

    def __getitem__(self, i):
        if i < 0:
            i += self._n
        if not 0 <= i < self._n:
            raise IndexError("índice fuera de rango")
        return self._data[i]

    def __setitem__(self, i, value):
        if not 0 <= i < self._n:
            raise IndexError("índice fuera de rango")
        self._data[i] = value

    def __len__(self):
        return self._n

    def __iter__(self):
        for i in range(self._n):
            yield self._data[i]

    def __bool__(self):
        return self._n > 0

    def __repr__(self):
        return f"DynamicArray({list(self)!r})"



_EMPTY = object()
_DELETED = object()


class HashTable:
    MAX_LOAD = 0.7

    def __init__(self, capacity=16):
        cap = 8
        while cap < capacity:
            cap *= 2
        self._cap = cap
        self._keys = [_EMPTY] * cap
        self._vals = [None] * cap
        self._size = 0      # claves vivas
        self._used = 0      # slots no vacíos (vivos + lápidas)
        self.probes = 0     # sondeos totales (para medir colisiones)
        self.lookups = 0

    def _find(self, key):
        """Devuelve (índice, encontrado). Si no se encuentra, el índice es donde insertar."""
        self.lookups += 1
        mask = self._cap - 1
        i = hash_key(key) & mask
        first_free = -1
        while True:
            self.probes += 1
            k = self._keys[i]
            if k is _EMPTY:
                return (first_free if first_free >= 0 else i), False
            if k is _DELETED:
                if first_free < 0:
                    first_free = i
            elif k == key:
                return i, True
            i = (i + 1) & mask

    def put(self, key, value):
        idx, found = self._find(key)
        if found:
            self._vals[idx] = value
            return
        if self._keys[idx] is _EMPTY:
            self._used += 1
        self._keys[idx] = key
        self._vals[idx] = value
        self._size += 1
        if self._used > self._cap * self.MAX_LOAD:
            self._resize(self._cap * 2)

    def get(self, key, default=None):
        idx, found = self._find(key)
        return self._vals[idx] if found else default

    def __getitem__(self, key):
        idx, found = self._find(key)
        if not found:
            raise KeyError(key)
        return self._vals[idx]

    def __setitem__(self, key, value):
        self.put(key, value)

    def __contains__(self, key):
        return self._find(key)[1]

    def delete(self, key):
        idx, found = self._find(key)
        if not found:
            return False
        self._keys[idx] = _DELETED
        self._vals[idx] = None
        self._size -= 1
        return True

    def _resize(self, new_cap):
        old_keys, old_vals = self._keys, self._vals
        self._cap = new_cap
        self._keys = [_EMPTY] * new_cap
        self._vals = [None] * new_cap
        self._size = 0
        self._used = 0
        for k, v in zip(old_keys, old_vals):
            if k is not _EMPTY and k is not _DELETED:
                self.put(k, v)

    def items(self):
        for k, v in zip(self._keys, self._vals):
            if k is not _EMPTY and k is not _DELETED:
                yield k, v

    def keys(self):
        for k, _ in self.items():
            yield k

    def __len__(self):
        return self._size

    def load_factor(self):
        return self._size / self._cap

    def avg_probes(self):
        return self.probes / self.lookups if self.lookups else 0.0



class _Node:
    __slots__ = ("key", "value", "left", "right")

    def __init__(self, key, value):
        self.key = key
        self.value = value
        self.left = None
        self.right = None


class BST:
    def __init__(self):
        self.root = None
        self.size = 0          # claves distintas

    def insert(self, key, value):
        """Inserta la clave; si ya existe, reemplaza su valor."""
        if self.root is None:
            self.root = _Node(key, value)
            self.size += 1
            return
        node = self.root
        while True:
            if key == node.key:
                node.value = value
                return
            if key < node.key:
                if node.left is None:
                    node.left = _Node(key, value)
                    self.size += 1
                    return
                node = node.left
            else:
                if node.right is None:
                    node.right = _Node(key, value)
                    self.size += 1
                    return
                node = node.right

    def search(self, key):
        node = self.root
        while node is not None:
            if key == node.key:
                return node.value
            node = node.left if key < node.key else node.right
        return None

    def range_query(self, lo, hi):
        """Valores de las claves con lo <= clave <= hi, en orden de clave.

        Poda: si el nodo está por debajo de lo, se descarta su subárbol
        izquierdo; si está por encima de hi, se detiene el recorrido.
        """
        out = []
        stack = []
        node = self.root
        while stack or node is not None:
            while node is not None:
                if node.key < lo:
                    node = node.right
                else:
                    stack.append(node)
                    node = node.left
            if not stack:          # todo el árbol quedó por debajo de lo
                break
            node = stack.pop()
            if node.key > hi:
                break
            out.append(node.value)
            node = node.right
        return out

    def height(self):
        if self.root is None:
            return 0
        best = 0
        stack = [(self.root, 1)]
        while stack:
            node, d = stack.pop()
            if d > best:
                best = d
            if node.left is not None:
                stack.append((node.left, d + 1))
            if node.right is not None:
                stack.append((node.right, d + 1))
        return best



class _TNode:
    __slots__ = ("ch", "child", "sibling", "records")

    def __init__(self, ch):
        self.ch = ch
        self.child = None        # primer hijo
        self.sibling = None      # siguiente hermano (ordenado por ch)
        self.records = None      # registros cuya clave termina aquí


class Trie:
    def __init__(self):
        self.root = _TNode("")
        self.nodes = 1
        self.keys = 0

    def _find_child(self, node, ch):
        c = node.child
        while c is not None and c.ch < ch:
            c = c.sibling
        if c is not None and c.ch == ch:
            return c
        return None

    def _get_or_add_child(self, node, ch):
        prev = None
        c = node.child
        while c is not None and c.ch < ch:
            prev = c
            c = c.sibling
        if c is not None and c.ch == ch:
            return c
        new = _TNode(ch)
        new.sibling = c
        if prev is None:
            node.child = new
        else:
            prev.sibling = new
        self.nodes += 1
        return new

    def insert(self, key, record):
        key = normalize(key)
        if not key:
            return
        node = self.root
        for ch in key:
            node = self._get_or_add_child(node, ch)
        if node.records is None:
            node.records = []
            self.keys += 1
        node.records.append(record)

    def _node_for(self, prefix):
        node = self.root
        for ch in prefix:
            node = self._find_child(node, ch)
            if node is None:
                return None
        return node

    def prefix_search(self, prefix, limit=None):
        """Registros cuyo nombre normalizado empieza con `prefix`, en orden alfabético."""
        prefix = normalize(prefix)
        start = self._node_for(prefix) if prefix else self.root
        if start is None:
            return []
        out = []
        # DFS iterativo en preorden; como los hermanos están ordenados,
        # el resultado sale en orden alfabético.
        stack = [start]
        while stack:
            node = stack.pop()
            if node.records is not None:
                out.extend(node.records)
                if limit is not None and len(out) >= limit:
                    return out[:limit]
            # apilar hermanos en orden inverso para visitar el primero primero
            kids = []
            c = node.child
            while c is not None:
                kids.append(c)
                c = c.sibling
            for c in reversed(kids):
                stack.append(c)
        return out[:limit] if limit is not None else out


# ---------- salidas del módulo A: python3 -m modulo_a.indices ----------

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
    rng = random.Random(42)
    filas = []
    for n in [1000, 10000, 50000, len(registros)]:
        muestra = registros if n >= len(registros) else rng.sample(registros, n)

        t0 = time.perf_counter()
        por_cp = HashTable(len(muestra))
        for r in muestra:
            b = por_cp.get(r.cp)
            if b is None:
                b = DynamicArray()
                por_cp.put(r.cp, b)
            b.append(r)
        t_hash = time.perf_counter() - t0

        t0 = time.perf_counter()
        trie = Trie()
        for r in muestra:
            trie.insert(r.asentamiento, r)
        t_trie = time.perf_counter() - t0

        cps = sorted({r.cp for r in muestra})
        ordenado = BST()
        for c in cps:
            ordenado.insert(c, c)
        barajado = cps[:]
        random.Random(42).shuffle(barajado)
        aleatorio = BST()
        for c in barajado:
            aleatorio.insert(c, c)

        filas.append({
            "n": len(muestra),
            "claves_cp_distintas": len(cps),
            "hash_construccion_s": round(t_hash, 4),
            "hash_factor_carga": round(por_cp.load_factor(), 3),
            "hash_sondeos_promedio": round(por_cp.avg_probes(), 3),
            "bst_altura_entrada_ordenada": ordenado.height(),
            "bst_altura_entrada_aleatoria": aleatorio.height(),
            "trie_construccion_s": round(t_trie, 4),
            "trie_nodos": trie.nodes,
        })
        print(filas[-1])

    ruta_csv = os.path.join(salida, "modulo_a_indices.csv")
    with open(ruta_csv, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(filas[0].keys()))
        w.writeheader()
        w.writerows(filas)

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(7, 4.2))
    ax.plot([f["n"] for f in filas], [f["bst_altura_entrada_ordenada"] for f in filas], marker="o", label="entrada ordenada")
    ax.plot([f["n"] for f in filas], [f["bst_altura_entrada_aleatoria"] for f in filas], marker="o", label="entrada aleatoria")
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("registros (n)")
    ax.set_ylabel("altura del BST (niveles)")
    ax.set_title("Módulo A: altura del BST")
    ax.grid(True, which="both", alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(os.path.join(salida, "modulo_a_bst_altura.png"), dpi=130)
    print("Escrito:", ruta_csv)


if __name__ == "__main__":
    main()
