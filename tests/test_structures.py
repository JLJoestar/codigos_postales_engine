"""Pruebas de las estructuras base: arreglo, hash, BST, trie, heap, caché, historial."""
import os as _os
import sys as _sys
# Permite ejecutar este archivo directamente (botón Run, o python ruta/al/archivo.py)
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
import random
import unittest

from modulo_a.indices import BST
from modulo_a.indices import HashTable
from modulo_b.ordenamiento import BinaryHeap, top_k
from modulo_d.historial import BatchQueue, LinkedStack, UndoRedo
from modulo_a.indices import DynamicArray
from booster_lru.lru import LRUCache
from modulo_a.indices import Trie
from modulo_a.indices import hash_key, normalize


class TestDynamicArray(unittest.TestCase):
    def test_append_grows_and_indexes(self):
        a = DynamicArray(capacity=2)
        for i in range(100):
            a.append(i)
        self.assertEqual(len(a), 100)
        self.assertEqual(a[0], 0)
        self.assertEqual(a[-1], 99)
        self.assertEqual(list(a), list(range(100)))

    def test_index_out_of_range(self):
        a = DynamicArray([1, 2])
        with self.assertRaises(IndexError):
            a[5]


class TestHashTable(unittest.TestCase):
    def test_put_get_contains(self):
        h = HashTable()
        h.put(97000, "Mérida")
        self.assertEqual(h.get(97000), "Mérida")
        self.assertIn(97000, h)
        self.assertNotIn(1, h)
        self.assertEqual(h.get(1, "x"), "x")

    def test_update_does_not_grow(self):
        h = HashTable()
        h.put("a", 1)
        h.put("a", 2)
        self.assertEqual(len(h), 1)
        self.assertEqual(h["a"], 2)

    def test_resize_keeps_all_keys(self):
        h = HashTable(capacity=4)
        for i in range(5000):
            h.put(i, i * 2)
        self.assertEqual(len(h), 5000)
        self.assertTrue(all(h.get(i) == i * 2 for i in range(5000)))

    def test_collisions_resolved_by_linear_probing(self):
        # Fuerza colisiones: claves que caen en el mismo slot de una tabla de 8.
        h = HashTable(capacity=8)
        keys = [k for k in range(2000) if hash_key(k) & 7 == 3][:5]
        for k in keys:
            h.put(k, k)
        for k in keys:
            self.assertEqual(h.get(k), k)
        self.assertGreater(h.probes, h.lookups)

    def test_delete_with_tombstones_keeps_chain(self):
        h = HashTable(capacity=8)
        keys = [k for k in range(2000) if hash_key(k) & 7 == 0][:4]
        for k in keys:
            h.put(k, k)
        self.assertTrue(h.delete(keys[1]))
        self.assertNotIn(keys[1], h)
        self.assertEqual(h.get(keys[2]), keys[2])
        self.assertEqual(len(h), 3)
        self.assertFalse(h.delete(keys[1]))

    def test_tuple_keys(self):
        h = HashTable()
        h.put(("Yucatán", "Mérida"), 1)
        self.assertEqual(h.get(("Yucatán", "Mérida")), 1)
        self.assertIsNone(h.get(("Yucatán", "Progreso")))


class TestBST(unittest.TestCase):
    def test_search_and_range(self):
        t = BST()
        for k in [50, 30, 70, 20, 40, 60, 80]:
            t.insert(k, k * 10)
        self.assertEqual(t.search(40), 400)
        self.assertIsNone(t.search(45))
        self.assertEqual(t.range_query(30, 60), [300, 400, 500, 600])
        self.assertEqual(t.range_query(81, 100), [])
        self.assertEqual(t.range_query(0, 1000), [200, 300, 400, 500, 600, 700, 800])

    def test_range_matches_brute_force(self):
        rng = random.Random(1)
        keys = rng.sample(range(10000), 800)
        t = BST()
        for k in keys:
            t.insert(k, k)
        for _ in range(50):
            lo = rng.randrange(10000)
            hi = lo + rng.randrange(800)
            expected = sorted(k for k in keys if lo <= k <= hi)
            self.assertEqual(t.range_query(lo, hi), expected)

    def test_sorted_input_degenerates(self):
        t = BST()
        for k in range(300):
            t.insert(k, k)
        self.assertEqual(t.height(), 300)   # lista enlazada, no árbol

    def test_sorted_input_no_recursion_error(self):
        t = BST()
        for k in range(5000):      # más profundo que el límite de recursión
            t.insert(k, k)
        self.assertEqual(len(t.range_query(10, 14)), 5)


class TestTrie(unittest.TestCase):
    def test_prefix_is_accent_and_case_insensitive(self):
        tr = Trie()
        tr.insert("Mérida Centro", "A")
        tr.insert("Merida Norte", "B")
        tr.insert("Itzaes", "C")
        self.assertEqual(tr.prefix_search("MERIDA"), ["A", "B"])
        self.assertEqual(tr.prefix_search("itz"), ["C"])
        self.assertEqual(tr.prefix_search("zzz"), [])

    def test_limit_and_alphabetical_order(self):
        tr = Trie()
        for name in ["Cb", "Ca", "Cc", "Cd"]:
            tr.insert(name, name)
        self.assertEqual(tr.prefix_search("c", limit=2), ["Ca", "Cb"])

    def test_empty_prefix_returns_everything_up_to_limit(self):
        tr = Trie()
        tr.insert("b", 1)
        tr.insert("a", 2)
        self.assertEqual(tr.prefix_search("", limit=10), [2, 1])


class TestHeap(unittest.TestCase):
    def test_heap_pops_in_order(self):
        h = BinaryHeap()
        vals = [5, 3, 9, 1, 7, 2]
        for v in vals:
            h.push(v, str(v))
        out = [h.pop()[0] for _ in range(len(vals))]
        self.assertEqual(out, sorted(vals))

    def test_pop_empty_raises(self):
        with self.assertRaises(IndexError):
            BinaryHeap().pop()

    def test_top_k_matches_sorting(self):
        rng = random.Random(7)
        data = [rng.randrange(1000) for _ in range(500)]
        self.assertEqual(top_k(data, 10), sorted(data, reverse=True)[:10])

    def test_top_k_larger_than_input_and_zero(self):
        self.assertEqual(top_k([3, 1, 2], 10), [3, 2, 1])
        self.assertEqual(top_k([3, 1, 2], 0), [])


class TestLRU(unittest.TestCase):
    def test_evicts_least_recently_used(self):
        c = LRUCache(2)
        c.put("a", 1)
        c.put("b", 2)
        c.get("a")          # a ahora es la más reciente
        c.put("c", 3)       # desaloja b
        self.assertIn("a", c)
        self.assertNotIn("b", c)
        self.assertIn("c", c)
        self.assertEqual(len(c), 2)

    def test_hit_rate(self):
        c = LRUCache(10)
        c.put(1, "x")
        c.get(1)
        c.get(2)
        self.assertEqual(c.hits, 1)
        self.assertEqual(c.misses, 1)
        self.assertAlmostEqual(c.hit_rate(), 0.5)

    def test_put_updates_existing_without_eviction(self):
        c = LRUCache(2)
        c.put("a", 1)
        c.put("b", 2)
        c.put("a", 10)
        self.assertEqual(c.get("a"), 10)
        self.assertIn("b", c)


class TestHistory(unittest.TestCase):
    def test_stack(self):
        s = LinkedStack()
        s.push(1)
        s.push(2)
        self.assertEqual(s.pop(), 2)
        self.assertEqual(s.peek(), 1)
        s.pop()
        with self.assertRaises(IndexError):
            s.pop()

    def test_undo_redo_sequence(self):
        u = UndoRedo()
        u.do("q1")
        u.do("q2")
        u.do("q3")
        self.assertEqual(u.undo(), "q2")
        self.assertEqual(u.undo(), "q1")
        self.assertIsNone(u.undo())
        self.assertEqual(u.redo(), "q2")
        u.do("nueva")       # una consulta nueva borra el rehacer
        self.assertFalse(u.can_redo())
        self.assertEqual(u.current, "nueva")

    def test_batch_queue_is_fifo(self):
        q = BatchQueue()
        for x in ["a", "b", "c"]:
            q.enqueue(x)
        self.assertEqual([q.dequeue(), q.dequeue(), q.dequeue()], ["a", "b", "c"])
        self.assertEqual(len(q), 0)


class TestUtil(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(normalize("  Mérida   Centro "), "merida centro")
        self.assertEqual(normalize("Quintana Roo"), "quintana roo")

    def test_hash_is_deterministic_and_32bit(self):
        self.assertEqual(hash_key("abc"), hash_key("abc"))
        self.assertLess(hash_key(("a", 1)), 2 ** 32)
        with self.assertRaises(TypeError):
            hash_key(1.5)


if __name__ == "__main__":
    unittest.main()
