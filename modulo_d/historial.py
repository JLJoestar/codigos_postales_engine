"""Módulo D: historial de consultas.

Pila enlazada para deshacer y rehacer, y cola FIFO para lotes de consultas pendientes.

Genera sus CSV con:  python3 -m modulo_d.historial
"""



class _SNode:
    __slots__ = ("v", "nxt")

    def __init__(self, v, nxt):
        self.v = v
        self.nxt = nxt


class LinkedStack:
    def __init__(self):
        self.top = None
        self.n = 0

    def push(self, v):
        self.top = _SNode(v, self.top)
        self.n += 1

    def pop(self):
        if self.top is None:
            raise IndexError("pila vacía")
        v = self.top.v
        self.top = self.top.nxt
        self.n -= 1
        return v

    def peek(self):
        if self.top is None:
            raise IndexError("pila vacía")
        return self.top.v

    def clear(self):
        self.top = None
        self.n = 0

    def __len__(self):
        return self.n


class UndoRedo:
    def __init__(self):
        self._undo = LinkedStack()
        self._redo = LinkedStack()
        self.current = None

    def do(self, query):
        if self.current is not None:
            self._undo.push(self.current)
        self.current = query
        self._redo.clear()

    def undo(self):
        """Regresa la consulta anterior, o None si no hay nada que deshacer."""
        if len(self._undo) == 0:
            return None
        self._redo.push(self.current)
        self.current = self._undo.pop()
        return self.current

    def redo(self):
        if len(self._redo) == 0:
            return None
        self._undo.push(self.current)
        self.current = self._redo.pop()
        return self.current

    def can_undo(self):
        return len(self._undo) > 0

    def can_redo(self):
        return len(self._redo) > 0


class _QNode:
    __slots__ = ("v", "nxt")

    def __init__(self, v):
        self.v = v
        self.nxt = None


class BatchQueue:
    """Cola FIFO de consultas pendientes."""

    def __init__(self):
        self.head = None
        self.tail = None
        self.n = 0

    def enqueue(self, query):
        node = _QNode(query)
        if self.tail is None:
            self.head = self.tail = node
        else:
            self.tail.nxt = node
            self.tail = node
        self.n += 1

    def dequeue(self):
        if self.head is None:
            raise IndexError("cola vacía")
        node = self.head
        self.head = node.nxt
        if self.head is None:
            self.tail = None
        self.n -= 1
        return node.v

    def __len__(self):
        return self.n


# ---------- salidas del módulo D: python3 -m modulo_d.historial ----------

def _salida():
    import os
    raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(raiz, "results")


def main():
    import csv
    import os
    import time

    salida = _salida()
    os.makedirs(salida, exist_ok=True)

    # Escenario: consultas numeradas, deshacer y rehacer, y una cola de lote.
    historial = UndoRedo()
    filas = []

    def paso(nombre, fn, arg=None):
        t0 = time.perf_counter()
        resultado = fn() if arg is None else fn(arg)
        dt = time.perf_counter() - t0
        filas.append({
            "paso": len(filas) + 1,
            "operacion": nombre,
            "actual": historial.current,
            "en_pila_deshacer": len(historial._undo),
            "en_pila_rehacer": len(historial._redo),
            "microsegundos": round(dt * 1e6, 2),
        })
        return resultado

    for q in ["consulta 97000", "consulta 97100", "consulta 97300"]:
        paso("do", historial.do, q)
    paso("undo", historial.undo)
    paso("undo", historial.undo)
    paso("redo", historial.redo)
    paso("do (borra rehacer)", historial.do, "consulta 97010")
    paso("redo sin nada que rehacer", historial.redo)

    with open(os.path.join(salida, "modulo_d_historial.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(filas[0].keys()))
        w.writeheader()
        w.writerows(filas)

    # Cola de lotes: throughput de encolar y desencolar.
    rows = []
    for n in [10000, 100000, 1000000]:
        cola = BatchQueue()
        t0 = time.perf_counter()
        for i in range(n):
            cola.enqueue(i)
        t_enc = time.perf_counter() - t0
        t0 = time.perf_counter()
        while len(cola):
            cola.dequeue()
        t_des = time.perf_counter() - t0
        rows.append({"n": n, "encolar_s": round(t_enc, 4), "desencolar_s": round(t_des, 4),
                     "encolar_us_por_op": round(t_enc / n * 1e6, 4),
                     "desencolar_us_por_op": round(t_des / n * 1e6, 4)})
        print(rows[-1])
    with open(os.path.join(salida, "modulo_d_cola_lotes.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print("Escritos en", salida)


if __name__ == "__main__":
    main()
