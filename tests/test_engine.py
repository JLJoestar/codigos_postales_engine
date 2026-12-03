"""Pruebas del motor completo: carga sucia, sorting, grafo, historial, caché."""
import os as _os
import sys as _sys
# Permite ejecutar este archivo directamente (botón Run, o python ruta/al/archivo.py)
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
import os
import tempfile
import unittest

from nucleo.motor import PostalEngine
from nucleo.motor import load_csv
from modulo_b.ordenamiento import heap_sort, insertion_sort, make_key, merge_sort

HEADER = "Código Postal,Estado,Municipio,Ciudad,Tipo de Asentamiento,Asentamiento,Clave de Oficina\n"
FIXTURE = HEADER + "\n".join([
    "97000,Yucatán,Mérida,Mérida,Colonia,Mérida Centro,97001",
    "97000,Yucatán,Mérida,Mérida,Colonia,Itzaes,97001",
    "97010,Yucatán,Mérida,,Fraccionamiento,Madrid,97001",
    "97100,Yucatán,Progreso,Progreso,Colonia,Progreso Centro,97320",
    "97300,Yucatán,Umán,,Colonia,Umán Centro,97390",
    "1000,Ciudad de México,Álvaro Obregón,,Colonia,Tlacopac,01000",     # CP con cero inicial
    "9700,Yucatán,Mérida,,Colonia,Sin CP completo,97001",               # CP corto: se rellena
    "abc,Yucatán,Mérida,,Colonia,CP basura,97001",                      # CP inválido: se descarta
    "97000,Yucatán,,,Colonia,Sin municipio,97001",                      # municipio vacío: se descarta
    "97000,Yucatán,Mérida,Mérida,Colonia,Mérida Centro,97001",          # duplicado exacto
    "97000,Yucatán,Mérida,Mérida,Colonia,Mérida Centro",                # columnas insuficientes
    "97110,Yucatán,Mérida,Mérida,Colonia,Caucel Norte,97001",          # sector 971: conecta con Progreso
    "97330,Yucatán,Progreso,Progreso,Colonia,Chicxulub Puerto,97320",  # sector 973: conecta con Umán
]) + "\n"


class TestLoader(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8")
        self.tmp.write(FIXTURE)
        self.tmp.close()

    def tearDown(self):
        os.unlink(self.tmp.name)

    def test_dirty_rows_are_counted_and_skipped(self):
        recs, rep = load_csv(self.tmp.name)
        self.assertEqual(rep["filas_leidas"], 13)
        self.assertEqual(rep["malformadas"], 1)     # columnas insuficientes: se descarta
        self.assertEqual(rep["duplicados"], 1)      # duplicado exacto: se descarta
        self.assertEqual(rep["sin_cp"], 1)          # CP inválido: se conserva con cp=None
        self.assertEqual(len(recs), 11)             # sin municipio y CP inválido se conservan
        self.assertEqual(rep["cargadas"], len(recs))

    def test_leading_zero_and_short_cp(self):
        recs, _ = load_csv(self.tmp.name)
        cps = {r.cp for r in recs}
        self.assertIn(1000, cps)      # 01000 CDMX
        self.assertIn(9700, cps)      # 09700 se guarda como entero 9700, con ceros al mostrar
        self.assertEqual(recs[5].cp_str(), "01000")


class TestEngine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8")
        tmp.write(FIXTURE)
        tmp.close()
        cls.path = tmp.name
        recs, _ = load_csv(tmp.name)
        cls.engine = PostalEngine(list(recs), lru_capacity=4)

    @classmethod
    def tearDownClass(cls):
        os.unlink(cls.path)

    def test_lookup_exact(self):
        res = self.engine.lookup(97000)
        self.assertEqual({r.asentamiento for r in res}, {"Mérida Centro", "Itzaes", "Sin municipio"})
        self.assertEqual(self.engine.lookup(99999), [])

    def test_range(self):
        res = self.engine.range(97000, 97100)
        self.assertEqual([r.cp for r in res], [97000, 97000, 97000, 97010, 97100])  # incluye el de municipio vacío

    def test_autocomplete(self):
        self.assertEqual([r.asentamiento for r in self.engine.autocomplete("merida")],
                         ["Mérida Centro"])
        self.assertEqual([r.asentamiento for r in self.engine.autocomplete("pro")],
                         ["Progreso Centro"])

    def test_sort_multikey_all_algorithms_agree(self):
        results = [self.engine.sort(algorithm=a) for a in ("insercion", "mezcla", "heap")]
        self.assertEqual(results[0], results[1])
        self.assertEqual(results[1], results[2])
        keys = [(r.estado, r.municipio) for r in results[1]]
        self.assertEqual(keys, sorted(keys, key=lambda t: (t[0].lower(), t[1].lower())))
        self.assertEqual(results[1][0].estado, "Ciudad de México")

    def test_top_municipios(self):
        top = self.engine.top_municipios(1)
        self.assertEqual(top[0][1], "Mérida, Yucatán")
        self.assertEqual(top[0][0], 6)   # 5 con CP válido + "CP basura", que tiene municipio pero CP inválido

    def test_vecinos_bfs(self):
        one = dict(self.engine.vecinos("Yucatán", "Mérida", hops=1))
        self.assertEqual(one["Mérida, Yucatán"], 0)
        self.assertEqual(one["Progreso, Yucatán"], 1)     # comparte sector 971
        self.assertNotIn("Umán, Yucatán", one)            # está a 2 saltos
        two = dict(self.engine.vecinos("Yucatán", "Mérida", hops=2))
        self.assertEqual(two["Umán, Yucatán"], 2)         # Mérida -> Progreso -> Umán
        self.assertIsNone(self.engine.vecinos("Nope", "Nope"))

    def test_ruta_dijkstra(self):
        cost, path = self.engine.ruta(("Yucatán", "Mérida"), ("Yucatán", "Progreso"))
        self.assertEqual(path[0], "Mérida, Yucatán")
        self.assertEqual(path[-1], "Progreso, Yucatán")
        self.assertGreater(cost, 0)
        self.assertEqual(self.engine.ruta(("Yucatán", "Mérida"), ("Yucatán", "Nope")), None)

    def test_undo_redo_queries(self):
        e = PostalEngine(list(load_csv(self.path)[0]), lru_capacity=4)
        e.run("lookup", 97000)
        e.run("lookup", 97100)
        self.assertEqual(e.undo()[0].cp, 97000)
        self.assertEqual(e.redo()[0].cp, 97100)

    def test_batch_queue_processes_in_order(self):
        e = PostalEngine(list(load_csv(self.path)[0]), lru_capacity=4)
        e.enqueue("lookup", 97000)
        e.enqueue("lookup", 97100)
        out = e.process_batch()
        self.assertEqual([o[1] for o in out], [(97000,), (97100,)])
        self.assertEqual(len(e.pending), 0)

    def test_lru_hit_rate_on_repeats(self):
        e = PostalEngine(list(load_csv(self.path)[0]), lru_capacity=4)
        e.lookup(97000)
        e.lookup(97000)
        e.lookup(97000)
        self.assertEqual(e.cache.hits, 2)
        self.assertEqual(e.cache.misses, 1)


class TestSorting(unittest.TestCase):
    def test_algorithms_match_builtin_on_random_numbers(self):
        import random
        rng = random.Random(3)
        data = [rng.randrange(-100, 100) for _ in range(300)]
        expected = sorted(data)
        self.assertEqual(insertion_sort(data), expected)
        self.assertEqual(merge_sort(data), expected)
        self.assertEqual(heap_sort(data), expected)

    def test_merge_sort_is_stable(self):
        pairs = [(1, "a"), (0, "b"), (1, "c"), (0, "d")]
        out = merge_sort(pairs, key=lambda p: p[0])
        self.assertEqual(out, [(0, "b"), (0, "d"), (1, "a"), (1, "c")])

    def test_make_key_normalizes_text(self):
        class R:
            estado = "Yucatán"
            municipio = "Mérida"
        self.assertEqual(make_key("estado", "municipio")(R()), ("yucatan", "merida"))


if __name__ == "__main__":
    unittest.main()


class TestFormatos(unittest.TestCase):
    ENCABEZADO = ["Clave", "Provincia", "Ciudad", "Nombre"]

    def _archivo(self, texto, sufijo):
        f = tempfile.NamedTemporaryFile("w", suffix=sufijo, delete=False, encoding="utf-8")
        f.write(texto)
        f.close()
        self.addCleanup(os.unlink, f.name)
        return f.name

    def test_csv_con_punto_y_coma(self):
        ruta = self._archivo("Clave;Provincia;Ciudad;Nombre\n1001;Norte;X;Centro\n", ".csv")
        recs, rep = load_csv(ruta, mapa={"cp": "Clave", "estado": "Provincia",
                                         "municipio": "Ciudad", "asentamiento": "Nombre"})
        self.assertEqual(len(recs), 1)
        self.assertEqual(recs[0].cp, 1001)
        self.assertEqual(recs[0].asentamiento, "Centro")

    def test_html_con_fila_de_aviso_antes_del_encabezado(self):
        html = ("<html><body><table>"
                "<tr><td>Aviso: uso particular</td></tr>"
                "<tr><td>Código Postal</td><td>Estado</td><td>Municipio</td><td>Asentamiento</td></tr>"
                "<tr><td>97000</td><td>Yucatán</td><td>Mérida</td><td>Centro</td></tr>"
                "</table></body></html>")
        ruta = self._archivo(html, ".xls")
        recs, rep = load_csv(ruta)
        self.assertEqual(len(recs), 1)
        self.assertEqual(rep["columnas"]["cp"], "Código Postal")

    def test_sin_columnas_reconocibles_avisa(self):
        ruta = self._archivo("foo,bar\n1,2\n", ".csv")
        with self.assertRaises(ValueError):
            load_csv(ruta)
