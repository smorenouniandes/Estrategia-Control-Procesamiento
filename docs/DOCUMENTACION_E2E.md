# Documentación técnica E2E — Procesamiento inicial y Golden Set

> **Contrato vigente del modelo:** consulta [../../Modelo/README.md](../../Modelo/README.md). Las secciones de elegibilidad y scoring anteriores en este documento son históricas; no uses sus flags como configuración activa.

**Proyecto:** Asignación de Talento 2027
**Componente:** `procesamiento/` — pipeline previo al modelo de optimización
**Salida:** *golden set*, dataset estandarizado que consumen por igual el modelo
CP-SAT (`Estrategia&Control`) y el modelo MILP (`Optimizacion`).
**Alcance:** desde los Excel fuente hasta el golden set. El motor de
optimización queda fuera.

Documento de referencia de decisiones de negocio: `../PROCESO_ESTANDAR_PREMODELO.md`.

---

## 1. Visión general

El pipeline convierte tres bases crudas (personas con skills, demanda de plazas,
staff disponible) en un conjunto de artefactos limpios, trazables y reproducibles.
Un solo comando ejecuta las tres capas en orden y escribe el golden set.

```
 ENTRADA (Excel)                PIPELINE (3 capas)                SALIDA (golden set)
 ───────────────                ──────────────────                ───────────────────
DATA1_personas.xlsx ──────────────┐
ENG-Matriz.xlsx ──┐               │
Iniciativas.xlsx ─┴─▶ construir DATA2 ─▶ 1. Carga + Normalización ─▶ personas · slots
DATA3_staffq4.xlsx ─────────────────┘                 (demanda.py / carga.py)
                                      │
                                      ▼
                            2. Prefiltrado            ──▶  candidatos (+score)
                               (prefiltrado.py)
                                      │
                                      ▼
                            3. Validación             ──▶  matriz · cobertura · resumen
                               (validacion.py)
                                      │
                                      ▼
                            Serialización (CSV)       ──▶  modelo/ + reportes/
                               (golden.py)
```

**Principios** (detallados en el proceso estándar):
1. Un contrato de datos fijo por etapa.
2. Reglas de negocio en el prefiltrado, nunca en el motor.
3. Toda transformación es trazable (reporte de normalización).
4. Lo no asignable se reporta, no se descarta en silencio.

**Reproducibilidad:** el resultado depende de los cuatro Excel fuente de `../DATA/`
y los parámetros de `config.py`. DATA2 se deriva en cada ejecución; no se consume
el DATA2 preexistente. El `resumen.json` registra conteos y configuración, de modo que
cualquier golden set es rastreable a sus insumos y a su configuración.

---

## 2. Bases de entrada y su esquema

Los archivos fuente viven en `../DATA/`: `DATA1*`, `DATA3*`, `ENG-Matriz.xlsx` e
`Iniciativas.xlsx`. El paquete construye `Data/DATA2_demanda_generada.xlsx` antes
de normalizar la demanda. Las hojas fuente de plazas tienen cabeceras en la segunda
fila, celdas combinadas, columnas sucias y mezcla de tipos.

### 2.1 `DATA1_personas.xlsx` — hoja `Matriz Skills`
Catálogo de ~1.680 perfiles con su matriz de skills. **Tabla de consulta por
`Código`**, no es el pool.

- **Estructura:** fila 0 = banner; **fila 1 = nombres de columna**; fila 2+ = datos.
- **160 columnas.** Las 6 primeras son identidad; las ~153 siguientes son skills.

| # | Columna | Uso en el pipeline |
|---|---|---|
| 0 | `Código` | clave de cruce con el staff |
| 1 | `Nombre` | informativo |
| 2 | `Tipo de Recurso` | se conserva como dato de DATA1; no se valida contra interno/externo |
| 3 | `Empresa` | no usado |
| 4 | `Rol Principal` | → **familia** LT/DEV/QA |
| 5 | `Nivel del Rol Actual` | → **seniority** normalizado |
| 6–158 | `Java`, `Python`, `aso`, `cobol`, … | nivel de skill por persona |

- **Valores de skill:** etiquetas `0 - Nulo … 4 - Experto`, enteros, o texto libre.
- **Supuesto:** si un `Código` está duplicado, se conserva la **primera** aparición.

### 2.2 DATA2 generado — hojas `<dominio> X Mesa`
`procesamiento.demanda` toma `ENG X Mesa` de `ENG-Matriz.xlsx` y las hojas
`<dominio> X Mesa` de `Iniciativas.xlsx`, y las combina en
`Data/DATA2_demanda_generada.xlsx`. Cada fila con `Rol` es una necesidad; las
columnas `Internal`/`External` indican cuántos FTE de cada tipo pide. El dominio
se obtiene de la entrada activa en `config.DOMINIOS`. El generador incluye solo las
hojas activas; las otras hojas fuente quedan intactas.

- **Estructura:** fila 0 = banner; **fila 1 = nombres**; fila 2+ = datos.
- **Celdas combinadas:** la identidad de proyecto (Mesa, Fábrica, fechas…) aparece
  una sola vez y se arrastra hacia abajo (forward-fill).

| Columna | Uso |
|---|---|
| `Mesa` | identidad de equipo / grupo |
| `Foco estratégico (Fábrica)` | identidad de equipo / grupo |
| `SDATOOL` | SDA del proyecto (continuidad) |
| `Nombre Proyecto` | informativo |
| `Fecha Inicio`, `Fecha Fin` | ventana temporal → trimestres 2027 |
| `Dirección` | identidad de equipo; dominio |
| `Estado` | `Stock`/`Flow` (lo sucio → `Flow`) |
| `Internal`, `External` | nº de plazas de cada tipo → expansión a slots |
| `Rol` | → **familia** del slot |
| `Seniority` | seniority requerido |
| `Habilidades técnicas obligatorias 1..5` | skills duras del slot |
| `Habilidades funcionales obligatorias 1..5` | skills duras del slot |
| `Habilidades sugerida 1..3` | **no** se usan |
| `Nivel general skills técnicos`, `Nivel IA` | **no** se usan |

### 2.3 `DATA3_staffq4.xlsx` — hoja `Staffing Systems Q4 2026` = **POOL** de personas disponibles
Staff del Q4 en una sola hoja, con el dominio por persona (ENG/GRM). Es la fuente de
verdad de quién está disponible, de su dominio y de su tipo interno/externo.

| Columna | Uso |
|---|---|
| `Código` | clave de cruce con DATA1 |
| `Nombre` | informativo |
| `Dirección` | dirección de mayor peso |
| `Empresa` | informativo |
| `Interno` | `es_interno` **autoritativo** |
| `Rol` | informativo (`rol_staff`); la familia viene de DATA1 |
| `Dominio` | dominio **real** de la persona (ENG/GRM) |
| `% Dedicación` | capacidad (modo `compromiso`) |
| `SDATOOL` / `SDATOOL - Proyecto` | SDA de la persona (continuidad) |
| `Fecha Fin Actual` | `release_date` (informativo; hoy no filtra) |

- **Modo `compromiso`:** la columna `% Dedicación` es la dedicación ya ocupada por
  fila → capacidad libre = 1 − Σ de la persona.
- Una persona puede tener **varias filas** (varias SDA); se consolidan: dedicación
  por SDA sumada, dirección = la de mayor peso, `release_date` = mayor `Fecha Fin`.
- El mapeo exacto de columnas vive en `config.STAFF_COLS`.

---

## 3. Capa 1 · Carga y normalización (`carga.py`)

**Objetivo:** producir dos tablas limpias, `personas` y `slots`, con tipos fijos.
**Entrada:** DATA1, DATA3 y DATA2 recién generado. **Salida:** `personas` (DataFrame), `slots` (DataFrame),
y un objeto `Reporte` con la traza y la lista de revisión.

### 3.1 Construcción del pool de personas

Tres pasos encadenados:

**(a) `cargar_staff(rep)` — POOL base desde DATA3.**
- Lee la hoja `Staffing Systems Q4 2026`, calcula capacidad libre por persona (modo
  `compromiso`: libre = 1 − Σ de sus filas).
- **Consolida** persona presente en varias filas: dirección = la de mayor peso;
  dedicación por SDA sumada.
- Filtra las filas por los dominios activos en `config.DOMINIOS` y deriva `es_interno` (autoritativo),
  `dominio`, `sdas_vigentes_2027` y `release_date`.
- Si `CAPACIDAD_UNIFORME=True`, fija toda capacidad a 1.0.
- *Salida:* 1 fila por persona del staff (hoy 214).

**(b) `cargar_skills(rep)` — tabla de consulta desde DATA1.**
- Normaliza skills a entero 0–4, seniority a vocabulario controlado, y
  `Rol Principal` → **familia única** LT/DEV/QA (`familia_persona`).
- Deduplica por `Código`.
- *Salida:* 1 fila por perfil único (hoy 1.679), con las columnas `skill::<nombre>`.

**(c) `construir_pool(staff, skills, rep)` — cruce `staff ⨝ skills` por `codigo`.**
- *left join* del staff con las skills.
- **Excluye y reporta** (no descarta en silencio):
  - staff sin perfil en DATA1 (no hay skills → inservible);
  - persona con rol fuera de LT/DEV/QA (se registra el rol crudo).
- Valida los roles de DATA3 y DATA1: los homologa a LT/DEV/QA, reporta las
  discrepancias entre fuentes y conserva DATA1 como familia usada por elegibilidad.
- *Salida:* `personas` (hoy 189).

**(d) `resolver_continuidad(personas, slots, rep)` — continuidad efectiva.**
- Cruza las SDA de cada persona con las SDA realmente presentes en la demanda
  (si `CONTINUIDAD_SOLO_SI_HAY_DEMANDA`): descarta las SDA de la persona que no
  aparecen en ningún slot.
- Conserva todas las SDA que quedan, sin umbral de dedicación, y fija
  `sdas_continuidad` y `estado` (`CONTINUIDAD_FIJO` / `CONTINUIDAD_FLEX` /
  `CANDIDATO`). Se ejecuta **después** de `cargar_slots`, porque necesita la demanda.

### 3.2 Construcción de los slots (`cargar_slots(rep)`)

- Forward-fill de identidad de proyecto (celdas combinadas).
- Una fila con `Rol` = una necesidad; `Rol` → **familia** del slot.
- **Multidominio:** `config.DOMINIOS` filtra las filas de DATA3 y las hojas
  de DATA2. El dominio del slot procede de la hoja definida en esa configuración; el de las
  personas, de la columna `Dominio` del staff. El prefiltrado exige coincidencia
  exacta y descarta pares de dominios distintos.
- **Grupo de continuidad = equipo:** `sdas_grupo` reúne todas las SDA válidas del
  equipo (dominio, Mesa, Dirección y Fábrica); queda vacío si ninguna fila tiene SDA.
- Skills obligatorias = técnicas + funcionales no vacías; sugeridas descartadas.
- Ventana `[inicio, fin]` → lista de `trimestres` de 2027 (recortada; informativa).
- **Expansión a plazas de 1 FTE:** por cada unidad en `Internal`/`External` se crea
  un `slot_id` con `requiere_interno` True/False.
- *Salida:* `slots` (hoy 162 plazas desde 156 filas de demanda).

### 3.3 Reglas de normalización aplicadas

| Campo | Regla |
|---|---|
| skill | etiqueta/num → 0–4; no parseable → 0 |
| seniority | `{Junior, Mid-Level, Senior, Lead}`; otro → `DESCONOCIDO` |
| familia persona | una de LT/DEV/QA; sin mapeo → reporte (no se infiere LT por Lead) |
| int/ext | autoritativo = Staff Q4 |
| dominio persona | dato real del staff (DATA3); se conserva si su entrada está activa en `config.DOMINIOS` |
| dominio slot | prefijo `<dominio>` del nombre de hoja `<dominio> X Mesa` |
| estado slot | `Stock`/`Flow`; sucio → `Flow` |
| SDA | solo `SDATOOL-<n>` válido; `TBD`/vacío → sin grupo de continuidad |
| capacidad | libre = 1 − Σ dedicación; uniforme 100% si el flag está activo |
| tiempo | trimestres 2027, recortado; sin fecha → los 4 trimestres (informativo) |

---

## 4. Capa 2 · Prefiltrado (`prefiltrado.py`)

**Objetivo:** reducir el espacio de decisión y puntuar la preferencia.
**Entrada:** `personas`, `slots`. **Salida:** lista `candidatos` + reporte de poda.

### 4.1 Reglas duras — `es_elegible(persona, slot) → (bool, causa)`

Se evalúan en orden barato→caro; la primera que falla da la causa de rechazo:

1. **slot sin familia** → descarta el slot.
2. **dominio** — persona y slot deben compartir dominio (ENG↔ENG, GRM↔GRM); nunca
   se cruza entre dominios.
3. **familia** — la familia única de la persona debe ser la del slot.
   - **LT**: además exige persona de familia LT, **Lead**, **interna**, y slot
     interno (LT no admite sustitución de tipo).
   - **DEV/QA**: si el tipo int/ext no coincide, pasa solo si `SUSTITUCION_INT_EXT`
     (se marca la sustitución); si no, se rechaza.
4. **seniority** (si `SENIORITY_DURA`) — máx. 1 nivel de diferencia; sin dato rechaza.
5. **skills** — ≥ `SKILLS_MIN_OBLIGATORIAS` registradas. **Excepción QA:** un slot
   QA sin skills declaradas pasa (si `QA_SIN_SKILLS_OK`), exigiendo dominio.
6. **liberación** — solo si `APLICAR_LIBERACION` (hoy **desactivada**): no filtra.
7. **continuidad** (si `CONTINUIDAD_DURA`) — persona con continuidad solo es elegible
   para slots de sus SDA (`sdas_continuidad ∩ sdas_grupo`); sin continuidad, libre en
   su dominio.

### 4.2 Score blando — `score(persona, slot) → dict`

Expone **todas las componentes crudas** (para que cada motor arme su criterio) más
un escalar `score` listo para ordenar. Según `MODO_SCORE`:

- **`lexicografico`** (por defecto): `continuidad > dominio > nº skills cubiertas >
  ajuste seniority`, con pesos posicionales amplios para no mezclar niveles.
- **`ponderado`**: `0.8·fit_skills + 0.2·fit_seniority + bonus_continuidad`.

Componentes: `continuidad`, `dominio`, `n_skills_cubiertas`, `n_obligatorias`,
`seniority_match`, `sustitucion_int_ext`.

### 4.3 Salida

`construir_candidatos` devuelve la lista de candidatos viables (un dict por par
`persona×slot` elegible) y un `reporte` con: combinaciones posibles vs. viables,
% de reducción, candidatos por slot, **causa por slot** y slots sin candidato.

*Corrida actual:* 30.618 combinaciones posibles → 4.716 viables (**reducción 84,6%**).

---

## 5. Capa 3 · Validación (`validacion.py`)

**Objetivo:** formalizar la elegibilidad como insumo del motor y entregar el
diagnóstico de cobertura. **Entrada:** `candidatos`, `personas`, `slots`, reporte de
poda. **Salida:** matriz, cobertura, resumen.

- **`matriz_elegibilidad`** → `DataFrame[bool]` `[código persona × slot_id]`. Se
  calcula en memoria para el resumen; **no se escribe como archivo** (es
  equivalente a `candidatos`).
- **`reporte_cobertura`** → por slot: `n_candidatos`, `cubrible`,
  `causa_sin_candidato` (la causa dominante de rechazo).
- **`resumen_cobertura`** → totales, cubribles, sin candidato, causas agregadas y
  detalle de los no cubribles.

Esta capa es un **entregable de valor**: dice qué demanda es imposible de cubrir y
por qué, antes de optimizar.

*Corrida actual:* 141/162 slots cubribles; 21 sin candidato (14 por `familia` —LT y
PO que el pool no cubre—, 7 por `dominio`).

---

## 6. Serialización del golden set (`golden.py`)

**Entrada:** las estructuras de las tres capas. **Salida:** artefactos en
`golden_set/`, todo en **CSV**, separados en dos subcarpetas según su uso:

```
golden_set/
├── modelo/     entrada de los modelos (personas, slots, candidatos)
└── reportes/   auditoría para humanos (cobertura, resumen, revisión, traza)
```

Las columnas de lista (`skills_obligatorias`, `trimestres`, `sdas_grupo`,
`sdas_vigentes_2027`) se serializan como JSON dentro de la celda.
`cargar_golden_set()` reconstruye las tablas y re-parsea esas columnas.

---

## 7. Artefactos del golden set

| Archivo | Carpeta | Uso | Contenido |
|---|---|---|---|
| `personas.csv` | `modelo/` | entrada modelo | pool normalizado (1 fila = persona) |
| `slots.csv` | `modelo/` | entrada modelo | demanda normalizada (1 fila = plaza 1 FTE) |
| `candidatos.csv` | `modelo/` | **entrada principal** | pares viables con score y componentes |
| `cobertura.csv` | `reportes/` | auditoría | cobertura y causa por slot |
| `resumen.json` | `reportes/` | auditoría | parámetros, conteos, resumen de cobertura |
| `revision_personas.csv` | `reportes/` | auditoría | excluidos con motivo |
| `continuidad_sin_plaza.csv` | `reportes/` | auditoría | personas con continuidad sin slot compatible para su rol |
| `reporte_normalizacion.txt` | `reportes/` | auditoría | traza de transformaciones |
| `CONTEXTO_MODELO.md` | `reportes/` | guía | cómo debe leer y usar el golden set el modelo |

> La matriz de elegibilidad `[persona × slot]` **no se materializa** como archivo:
> es equivalente a `candidatos` (misma relación en forma booleana). Si un modelo la
> necesita, la reconstruye en memoria a partir de `candidatos`.

### 7.1 Esquema de `personas`

| columna | tipo | descripción |
|---|---|---|
| `codigo` | str | id único (clave) |
| `nombre` | str | |
| `direccion` | str | dirección de mayor peso (staff) |
| `empresa` | str | |
| `rol_staff` | str | rol según staff (informativo) |
| `rol_principal` | str | rol según DATA1 |
| `familia` | enum | **una** de `{LT, DEV, QA}` |
| `seniority` | enum | `{Junior, Mid-Level, Senior, Lead, DESCONOCIDO}` |
| `es_interno` | bool | **autoritativo** (staff Q4) |
| `tipo_recurso_d1` | str | tipo según DATA1 (informativo; sin validación cruzada) |
| `dominio` | str | dominio **real** del staff (DATA3): `ENG` / `GRM` |
| `capacidad_libre` | float | FTE libre [0,1] |
| `release_date` | date? | fecha de liberación (informativa; no filtra) |
| `sdas_vigentes_2027` | list[str] | todas las SDA de la persona (informativo) |
| `sdas_continuidad` | list[str] | SDA efectivas de continuidad (cruzadas con la demanda) |
| `estado` | enum | `CONTINUIDAD_FIJO` / `CONTINUIDAD_FLEX` / `CANDIDATO` |
| `skill::<nombre>` | int 0–4 | una columna por skill |

### 7.2 Esquema de `slots`

| columna | tipo | descripción |
|---|---|---|
| `slot_id` | str | id de plaza (1 FTE) |
| `mesa`, `direccion`, `fabrica` | str | identidad (la mesa es única por `(dominio, mesa)`) |
| `equipo` | str | `(Mesa, Dirección, Fábrica)` |
| `proyecto` | str | |
| `rol_slot` | str | rol original |
| `familia` | enum | **una** de `{LT, DEV, QA}` |
| `seniority_req` | enum | seniority pedido |
| `requiere_interno` | bool | tipo pedido |
| `dominio` | str | `ENG` / `GRM` (nombre de la hoja de DATA2) |
| `estado` | enum | `Stock`/`Flow` |
| `sda` | str? | SDA del slot |
| `sdas_grupo` | list[str] | SDA válidas del equipo (dominio, Mesa, Dirección, Fábrica) |
| `skills_obligatorias` | list[str] | vacío admitido solo para QA |
| `fecha_inicio_orig`, `fecha_fin_orig` | str | fechas originales |
| `trimestres` | list[str] | trimestres 2027 cubiertos |

### 7.3 Esquema de `candidatos`

| columna | tipo | descripción |
|---|---|---|
| `idx_persona` | int | índice en `personas` |
| `codigo` | str | persona |
| `slot_id` | str | plaza |
| `estado` | enum | estado de continuidad de la persona (ver §3.1d) |
| `decide_modelo` | bool | siempre `True`: toda persona es variable `x[p,s]` |
| `confinado_a_sda` | bool | `True` si la persona solo puede ir a slots de sus SDA |
| `continuidad` | 0/1 | SDA de la persona en `sdas_grupo` del slot |
| `dominio` | 0/1 | afinidad de dominio |
| `n_skills_cubiertas` | int | skills obligatorias que posee (nivel ≥1) |
| `n_obligatorias` | int | skills obligatorias del slot |
| `seniority_match` | enum | `coincide/por_encima/por_debajo/sin_dato` |
| `sustitucion_int_ext` | 0/1 | se cubrió con el tipo opuesto |
| `score` | num | escalar de preferencia (según `MODO_SCORE`) |

### 7.4 Esquema de `cobertura`

`slot_id, equipo, mesa, proyecto, rol_slot, familia, seniority_req,
requiere_interno, n_candidatos, cubrible, causa_sin_candidato`.

---

## 8. Cómo lo consume cada modelo

```python
from procesamiento.golden import cargar_golden_set

gs = cargar_golden_set("golden_set")
gs.personas     # DataFrame (modelo/personas.csv)
gs.slots        # DataFrame (modelo/slots.csv)
gs.candidatos   # DataFrame (modelo/candidatos.csv) — insumo principal
gs.cobertura    # DataFrame (reportes/cobertura.csv) — informativo
gs.resumen      # dict      (reportes/resumen.json) — informativo
```

Ambos modelos arrancan desde `gs` y solo divergen a partir de la frontera del
modelo. Las variables de decisión del motor se construyen sobre `gs.candidatos`;
ninguno vuelve a leer los Excel ni re-aplica reglas.

### 8.1 Contrato de uso del golden set (obligatorio para ambos modelos)

El golden set es la **única fuente de verdad** de la elegibilidad. Para que
CP-SAT y MILP optimicen sobre exactamente el mismo universo, ambos deben cumplir:

1. **Ningún modelo re-aplica reglas de elegibilidad.** `candidatos` ya es el
   resultado de aplicar todas las reglas duras (familia, LT, dominio, seniority,
   skills, int/ext, liberación). El motor lo trata como verdad dada; no vuelve a
   filtrar por rol, dominio, seniority ni skills.
2. **Ningún modelo lee los Excel de origen** ni recalcula normalizaciones. Solo
   consume los CSV de `golden_set/modelo/`.
3. **La elegibilidad vive en `candidatos`.** Es la lista de pares viables
   `(persona, slot)` con sus componentes de score, lista para construir las
   variables de decisión. Si un modelo prefiere una matriz booleana
   `[persona × slot]`, la deriva en memoria desde `candidatos`; no es un artefacto.
4. **Las preferencias blandas no son reglas.** El `score` y sus componentes
   (continuidad, dominio, skills, seniority) son insumos que el motor pondera en
   su objetivo; no filtran. Cada motor decide cómo usarlos.
5. **Las reglas de estructura/composición son del motor**, no del golden set:
   capacidad, máximo de proyectos simultáneos, 1 LT por equipo, tope de FTE por
   mesa, equilibrio interno/externo, maximización de cobertura. El golden set no
   las impone.

> En `Optimizacion`, la elegibilidad se recalcula dentro del solver
> (`eligibility()` en `asignacion_milp.py`) y la matriz de viabilidad es un
> parámetro **interno y opcional** del modelo, no un artefacto. Al promoverla al
> procesamiento, deja de ser responsabilidad del motor: pasa a ser insumo común.

---

## 9. Parámetros de configuración (`config.py`)

| parámetro | valor por defecto | efecto |
|---|---|---|
| `DOMINIOS` | mapa | archivo, hoja fuente y selección de cada dominio |
| `QA_SIN_SKILLS_OK` | `True` | slot QA sin skills tiene candidatos |
| `SENIORITY_DURA` | `True` | seniority filtro duro (±1 nivel) |
| `SKILLS_MIN_OBLIGATORIAS` | `1` | mínimo de skills (no aplica a QA) |
| `MODO_SCORE` | `"lexicografico"` | criterio del score |
| `CAPACIDAD_UNIFORME` | `True` | ignora capacidad real (todos 100%) |
| `SUSTITUCION_INT_EXT` | `True` | permite tipo opuesto salvo LT |
| `CONTINUIDAD_DURA` | `True` | continuidad de SDA como filtro duro (confinamiento) |
| `CONTINUIDAD_SOLO_SI_HAY_DEMANDA` | `True` | SDA cuenta solo si está en la demanda |
| `APLICAR_LIBERACION` | `False` | regla de liberación por fechas (desactivada) |
| `EXIGIR_SDA_VIGENTE_2027` | `False` | vigencia de SDA por fecha (desactivada) |

Cambiar una decisión de negocio = cambiar un flag y reejecutar. Ningún supuesto se
elimina del código; solo se conmuta su valor.

---

## 10. Ejecución y reproducibilidad

```bash
pip install -r requirements.txt   # pandas, openpyxl
python -m procesamiento.run                     # desde la raíz del repo
```

- Lee DATA1 y DATA3 de `../DATA/`, construye DATA2 desde ENG-Matriz e Iniciativas
  en `Data/`, y escribe `golden_set/` en la raíz del repo. Si falta una fuente o
  una hoja requerida, aborta con un mensaje claro.
- El `resumen.json` sella entrada (conteos) y configuración (parámetros), de modo
  que un golden set es reproducible: mismos Excel + mismos flags ⇒ mismo resultado.
- La ejecución imprime las tres capas y los conteos, y deja la traza completa en
  `reporte_normalizacion.txt`.

---

## 11. Trazabilidad y control de calidad

- **`revision_personas.csv`** — toda persona excluida con su motivo:
  `Sin perfil de skills en DATA1` o `Rol fuera de LT/DEV/QA: '<rol>'`.
  *Al subir la nueva data de personas (roles ya normalizados), este archivo no
  debería tener filas de "rol fuera de LT/DEV/QA".*
- **`reporte_normalizacion.txt`** — conteos de cada transformación (duplicados,
  exclusiones, familias, dominios, plazas).
- **`cobertura.csv` + `resumen.json`** — demanda no cubrible y su causa, antes de
  optimizar.

Estos tres artefactos permiten auditar por qué el golden set tiene exactamente las
personas, slots y candidatos que tiene.
