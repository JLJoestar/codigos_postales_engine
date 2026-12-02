# Motor de consulta de códigos postales de México

Motor para el catálogo nacional de códigos postales de Correos de México
(159,560 asentamientos, 32 estados). Las estructuras de datos son propias. La biblioteca
estándar solo se usa para leer el CSV, para graficar y como línea base de comparación.

## Requisitos

- Python 3.10 o superior (probado con 3.13).
- `matplotlib` para generar las gráficas: `pip install -r requirements.txt`

## Datos

El archivo `data/codigos_postales.csv` **no está en el repositorio**. El aviso oficial del
catálogo permite solo uso particular y prohíbe comercializarlo o distribuirlo a terceros.
Antes de publicar el proyecto, confirmar los términos con Correos de México.

Para usarlo, colocar el CSV en `data/` con estas columnas, en este orden:
`Código Postal, Estado, Municipio, Ciudad, Tipo de Asentamiento, Asentamiento, Clave de Oficina`.

## Estructura

Cada módulo tiene su carpeta con un solo archivo `.py`. Ese archivo contiene la implementación
y genera sus propios CSV y PNG en `results/`.

| Carpeta | Archivo | Contenido | Comando | Genera |
|---|---|---|---|---|
| `modulo_a/` | `indices.py` | Arreglo dinámico, tabla hash, BST, trie, normalización | `python3 -m modulo_a.indices` | `modulo_a_indices.csv`, `modulo_a_bst_altura.png` |
| `modulo_b/` | `ordenamiento.py` | Inserción, mezcla, heap, llaves múltiples, Top-K | `python3 -m modulo_b.ordenamiento` | `modulo_b_ordenamiento.csv`, `modulo_b_top10.csv`, `modulo_b_ordenamiento.png` |
| `modulo_c/` | `grafo.py` | Grafo de municipios, BFS, Dijkstra | `python3 -m modulo_c.grafo` | `modulo_c_grados.csv`, `modulo_c_bfs.csv`, `modulo_c_rutas.csv`, `modulo_c_grados.png` |
| `modulo_d/` | `historial.py` | Pila para deshacer/rehacer, cola de lotes | `python3 -m modulo_d.historial` | `modulo_d_historial.csv`, `modulo_d_cola_lotes.csv` |
| `booster_lru/` | `lru.py` | Caché LRU (booster) | `python3 -m booster_lru.lru` | `booster_lru.csv`, `booster_lru.png` |
| `nucleo/` | `motor.py` | Carga del CSV, motor que une todo, línea base, benchmark y demo | `python3 -m nucleo.motor --demo` y `--benchmark` | `benchmark.csv` y gráficas `benchmark_*.png` |

Además:
- `tests/`: 42 pruebas unitarias. `python3 -m unittest discover -s tests -p 'test_*.py' -t .`
- `docs/`: reporte técnico, guion del pitch, guía de defensa y bitácora de IA.
- `results/`: todas las salidas generadas.

Los comandos se ejecutan desde la raíz del repositorio. El benchmark completo tarda varios minutos.

## Uso del motor

```python
from nucleo.motor import load_csv, PostalEngine

registros, reporte = load_csv("data/codigos_postales.csv")
e = PostalEngine(list(registros), lru_capacity=1024)

e.lookup(97000)                          # código postal exacto (hash + LRU)
e.range(97000, 97299)                    # rango de códigos postales (BST)
e.autocomplete("merida", limit=10)       # autocompletado por nombre (trie)
e.sort(algorithm="mezcla")               # ordenar por estado, municipio, asentamiento
e.top_municipios(5)                      # Top-K por número de asentamientos (heap)
e.vecinos("Yucatán", "Mérida", hops=2)   # BFS
e.ruta(("Yucatán", "Mérida"), ("Yucatán", "Progreso"))   # Dijkstra
e.run("lookup", 97000); e.undo(); e.redo()               # historial
e.enqueue("lookup", 97000); e.process_batch()            # cola de lotes
```

## Complejidad

| Operación | Fuerza bruta | Motor | Estructura |
|---|---|---|---|
| Búsqueda exacta | O(n) | O(1) promedio | Tabla hash, sondeo lineal |
| Rango de k resultados | O(n) | O(h + k) | BST sin balancear |
| Autocompletado de prefijo p | O(n · L) | O(p + nodos recorridos) | Trie |
| Ordenar n registros | O(n log n) con `sorted` | O(n log n) mezcla y heap; O(n²) inserción | Algoritmos propios |
| Top-K | O(n log n) | O(n log k) | Heap mínimo de tamaño k |
| BFS | — | O(V + E) de la vecindad | Lista de adyacencia |
| Dijkstra | — | O((V + E) log V) | Heap binario propio |
| LRU get y put | — | O(1) promedio | Hash + lista doblemente enlazada |

Ver `docs/reporte_tecnico.md` para las decisiones de diseño y las mediciones.

## Limitaciones

- El BST no se balancea. Con entradas ordenadas degenera en lista. El benchmark lo muestra.
- El grafo usa el sector postal (3 primeros dígitos) como aproximación de contigüidad. No hay coordenadas.
- El caché LRU guarda solo búsquedas exactas por código postal.
- El autocompletado busca por prefijo del nombre completo, no por palabra interna.
