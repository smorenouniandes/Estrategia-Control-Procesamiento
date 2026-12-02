# Contexto del proyecto — para retomar en futuras sesiones

> **Contrato vigente:** las reglas actuales del modelo independiente están documentadas en [Modelo/README.md](../Modelo/README.md). Las banderas y reglas de filtrado descritas más abajo corresponden a versiones anteriores y ya no describen el modelo actual.

> Documento de handoff. Léelo primero para continuar el trabajo sin perder
> contexto. Resume qué es el proyecto, qué está hecho, cómo está organizado y qué
> queda pendiente. Las decisiones de diseño están en `DECISIONES.md`; el detalle
> técnico en `docs/`.

## 1. Qué es este proyecto

Es la **etapa de procesamiento** de un sistema de asignación de talento a proyectos
2027. Toma tres bases crudas (personas+skills, demanda de plazas, staff disponible)
y produce un **golden set**: un dataset estandarizado y trazable que consumen por
igual dos modelos de optimización construidos por dos personas distintas:

- **CP-SAT** (OR-Tools) — repo/trabajo "Estrategia & Control".
- **MILP** (SciPy/HiGHS) — repo/trabajo "Optimización".

Este repositorio contiene **solo la etapa previa a los modelos**. Los motores de
optimización están fuera de alcance aquí.

**Frontera clave:** el procesamiento define **quién PUEDE** ir en cada plaza
(elegibilidad). Los modelos deciden **a QUIÉN** se asigna (asignación). Esa línea
no se cruza: las reglas de composición/optimización no viven en este repo.

## 2. Por qué existe (el problema que resuelve)

Las dos personas tenían pipelines de procesamiento distintos, lo que haría que sus
modelos partieran de universos de elegibilidad diferentes. Este repo **unifica** ese
procesamiento en una sola fuente de verdad, para que ambos modelos trabajen sobre
exactamente los mismos candidatos.

## 3. Estado actual (hecho)

- Pipeline completo y funcional: carga/normalización → prefiltrado → validación.
- Golden set reproducible en CSV, separado en `golden_set/modelo/` (entrada de los
  modelos) y `golden_set/reportes/` (auditoría).
- DATA1, DATA3, ENG-Matriz e Iniciativas se leen desde `../DATA/`; el paquete
  construye DATA2 en `Data/DATA2_demanda_generada.xlsx` antes de procesar.
- Multidominio (ENG/GRM) con regla dura de dominio igual y aviso de pares
  oferta↔demanda sin correspondencia.
- Continuidad de SDA como regla dura (confinamiento), resuelta contra la demanda.
- Documentación: E2E, arquitectura con diagramas, proceso estándar, decisiones.
- Repo en GitHub, con datos sensibles excluidos por `.gitignore`.

**Cifras de la última corrida (data real, multidominio ENG+GRM):** 214 staff → 189
personas asignables · 162 plazas · 4.716 candidatos viables (reducción 84,6%) ·
141/162 plazas cubribles (21 sin candidato: 14 por familia —faltan LT/PO en el
pool— y 7 por dominio).

## 4. Estructura del repositorio

```
├── README.md                 bienvenida + estructura + uso
├── DECISIONES.md             D1–D12, decisiones de diseño (conmutables por flag)
├── CONTEXTO_PROYECTO.md      este archivo
├── requirements.txt          pandas, openpyxl
├── Data/                     DATA2 derivado (ignorado por git)
├── procesamiento/            CÓDIGO (paquete Python)
│   ├── config.py   demanda.py carga.py prefiltrado.py validacion.py
│   ├── tiempo.py   golden.py  run.py
├── docs/                     documentación + diagramas + proceso estándar
└── golden_set/               SALIDA (ignorada; se regenera)
    ├── modelo/     personas.csv · slots.csv · candidatos.csv
    └── reportes/   cobertura.csv · resumen.json · revision_personas.csv ·
                    reporte_normalizacion.txt · continuidad_sin_plaza.csv ·
                    CONTEXTO_MODELO.md
```

## 5. Las tres capas (resumen)

1. **Carga/normalización** (`demanda.py`, `carga.py`): genera DATA2 con `ENG X Mesa`
   de ENG-Matriz y las hojas `<dominio> X Mesa` de Iniciativas; pool = Staff Q4 ⨝
   skills de DATA1 por `Código`; demanda → plazas de 1 FTE.
2. **Prefiltrado** (`prefiltrado.py`): `es_elegible()` aplica las reglas duras
   (familia, LT, dominio, seniority, skills, int/ext, liberación); `score()` calcula
   la preferencia blanda.
3. **Validación** (`validacion.py`): matriz de elegibilidad + cobertura con causa
   por plaza. Es el insumo del motor.

## 6. Reglas: dónde están y cómo se clasifican

- **Elegibilidad** (duras, en el procesamiento) → `prefiltrado.py::es_elegible`.
- **Normalización** (limpieza del dato) → `carga.py`.
- **Asignación** (composición/optimización) → NO están aquí; son del motor.
- **Fuente de negocio** (las 10 reglas originales) → ver `DECISIONES.md`, que mapea
  cada decisión de diseño a su regla.
- **Inventario completo y clasificación filtrado/asignación de TODAS las reglas**
  (negocio + diseño + CP-SAT + MILP) → `docs/REGLAS_FILTRADO_Y_ASIGNACION.md`.

## 7. Parámetros actuales (`procesamiento/config.py`)

| flag | valor | significado |
|---|---|---|
| `DOMINIOS` | mapa en `config.py` | define dominios, archivo/hoja fuente y selección para la corrida |
| `QA_SIN_SKILLS_OK` | `True` | slot QA sin skills admite candidatos |
| `SENIORITY_DURA` | `True` | seniority filtro duro (±1 nivel) |
| `SKILLS_MIN_OBLIGATORIAS` | `1` | mínimo de skills (no aplica a QA) |
| `MODO_SCORE` | `"lexicografico"` | criterio del score |
| `CAPACIDAD_UNIFORME` | `True` | ignora capacidad real (todos 100%) |
| `SUSTITUCION_INT_EXT` | `True` | permite tipo opuesto salvo LT |
| `CONTINUIDAD_DURA` | `True` | continuidad de SDA como filtro duro (confinamiento) |
| `CONTINUIDAD_SOLO_SI_HAY_DEMANDA` | `True` | SDA cuenta solo si está en la demanda |
| `APLICAR_LIBERACION` | `False` | regla de liberación por fechas (desactivada) |
| `EXIGIR_SDA_VIGENTE_2027` | `False` | vigencia de SDA por fecha (desactivada) |

Cambiar una decisión = cambiar un flag y reejecutar. Ningún supuesto se elimina.

## 8. Cómo ejecutar

```bash
pip install -r requirements.txt
# dejar DATA1*, DATA3*, ENG-Matriz.xlsx e Iniciativas.xlsx en ../DATA/
python -m procesamiento.run        # genera DATA2 y golden_set/
```

## 9. Pendientes / decisiones abiertas

- **Capacidad real**: hoy uniforme al 100% (`CAPACIDAD_UNIFORME=True`). Pasar a
  capacidad real cuando se valide la calidad de DATA3.
- **Nueva data de personas** con roles ya normalizados a LT/DEV/QA: al subirla,
  `golden_set/reportes/revision_personas.csv` no debería tener filas de
  "rol fuera de LT/DEV/QA".
- **Dominios seleccionados**: hoy ENG y GRM. Para agregar o activar un dominio,
  modifica solo el mapa `DOMINIOS` en `config.py`; los demás dominios se excluyen
  de esa corrida.

## 10. Forma de trabajo acordada (importante para continuar)

- **Validar la data primero.** Antes de modelar, revisar que las bases presentes
  sean consistentes (columnas, llaves de cruce `Código`/`SDATOOL`, rangos de skills,
  dominio). Reportar discrepancias; no rellenar en silencio.
- **Separar hard y soft.** Lo duro (qué es posible) vive en el prefiltrado; lo
  blando (qué es preferible) en el score. El golden set no impone reglas de
  asignación.
- **Datos sensibles nunca a git.** Los Excel y el golden set contienen datos reales
  de personas; están en `.gitignore`. Compartirlos solo por canal seguro.
- **Ante ambigüedad, preguntar** antes de codear; usar un supuesto y declararlo.

## 11. Repositorio

`https://github.com/smorenouniandes/Estrategia-Control-Procesamiento` · rama `main`.
