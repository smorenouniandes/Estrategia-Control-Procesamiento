# Estrategia-Control-Procesamiento

Etapa de **procesamiento** previa al modelo de optimización de asignación de talento
2027. Toma las bases fuente (personas+skills, matriz ENG, iniciativas y staff),
construye la demanda estandarizada y produce el
**golden set**: el dataset estandarizado que consumen por igual el modelo CP-SAT y
el modelo MILP.

El procesamiento define **quién puede** ir en cada plaza (elegibilidad). Los modelos,
que viven fuera de este repo, deciden **a quién** se asigna.

## Estructura del repositorio

```
Estrategia-Control-Procesamiento/
├── README.md                 este archivo
├── DECISIONES.md             decisiones de diseño (conmutables por flag)
├── requirements.txt          dependencias (pandas, openpyxl)
├── Data/                     DATA2 generado (ignorado por git)
│   └── .gitkeep
├── procesamiento/            CÓDIGO — paquete Python
│   ├── config.py             rutas, flags, catálogo de roles
│   ├── demanda.py            construye DATA2 desde ENG-Matriz e Iniciativas
│   ├── carga.py              Capa 1: carga y normalización
│   ├── prefiltrado.py        Capa 2: reglas de elegibilidad + score
│   ├── validacion.py         Capa 3: matriz de elegibilidad + cobertura
│   ├── tiempo.py             utilidades de trimestres/fechas
│   ├── golden.py             escribe / carga el golden set
│   └── run.py                orquestador de las 3 capas
├── tests/                    pruebas automatizadas y fixtures
├── docs/                     DOCUMENTACIÓN
│   ├── DOCUMENTACION_E2E.md       flujo técnico de punta a punta
│   ├── REPORTE_ARQUITECTURA.md    diagramas funcional y técnico
│   ├── PROCESO_ESTANDAR_PREMODELO.md  decisiones de proceso (conceptual)
│   ├── README_paquete.md          detalle del paquete y del golden set
│   ├── generar_diagramas.py       regenera los diagramas
│   ├── arquitectura_funcional.png
│   └── arquitectura_tecnica.png
└── golden_set/               SALIDA (ignorada por git; se regenera)
    ├── modelo/     personas.csv · slots.csv · candidatos.csv
    └── reportes/   cobertura.csv · resumen.json · revision_personas.csv ·
                    reporte_normalizacion.txt · continuidad_sin_plaza.csv ·
                    CONTEXTO_MODELO.md
```

El procesamiento trabaja **multidominio** (ENG y GRM en una sola corrida) con
regla dura de dominio igual, y trata la **continuidad de SDA como regla dura**
(confinamiento). Detalle en `DECISIONES.md`.

## Datos (importante)

Los Excel fuente se leen desde `DATA/`, ubicada al mismo nivel que este repositorio.
El DATA2 derivado se escribe en `Data/` y el golden set en `golden_set/`; ambas
salidas están ignoradas por git.

## Uso

```bash
pip install -r requirements.txt

# Dejar los archivos fuente en ../DATA/:
#   DATA1_personas.xlsx · DATA3_staffq4.xlsx · ENG-Matriz.xlsx · Iniciativas.xlsx

python -m procesamiento.run      # construye DATA2 y genera golden_set/
```

En cada ejecución, `procesamiento.demanda` arma `Data/DATA2_demanda_generada.xlsx`:
usa la hoja `ENG X Mesa` de `ENG-Matriz.xlsx` para ENG y las hojas `<dominio> X Mesa`
de `Iniciativas.xlsx` para los demás dominios. El DATA2 que ya exista no se usa como
entrada. El único lugar para configurar dominios es `procesamiento/config.py`, en
el mapa `DOMINIOS`: cada entrada define el archivo, la hoja y si se selecciona para
la corrida. Para agregar un dominio, añade su entrada y activa `seleccionado`; la
selección filtra tanto DATA3 como la demanda.

La entrada de los modelos queda en `golden_set/modelo/` (`candidatos.csv` es el
insumo principal). Los archivos de `golden_set/reportes/` son auditoría.

## Esquema de los insumos (reproducir el ejercicio)

Los Excel reales no se versionan, pero el **esquema** (solo columnas, con filas de
ejemplo ficticio) sí: `docs/PLANTILLA_DATOS.xlsx`. Muestra la estructura esperada de
DATA1, DATA3 y del DATA2 derivado (cabeceras, hojas por dominio, columnas usadas vs.
ignoradas). Se regenera con `python docs/generar_plantilla_datos.py`.

## Más información

Las pruebas automatizadas y sus fixtures se mantienen en `tests/`, fuera del
paquete de producción `procesamiento/`.

- **Contexto para retomar el proyecto: `CONTEXTO_PROYECTO.md`** (empieza por aquí).
- Esquema de los insumos: `docs/PLANTILLA_DATOS.xlsx` (sin datos reales).
- Decisiones de diseño y flags: `DECISIONES.md`.
- Reglas de filtrado vs. asignación (inventario completo): `docs/REGLAS_FILTRADO_Y_ASIGNACION.md`.
- Flujo técnico detallado: `docs/DOCUMENTACION_E2E.md`.
- Arquitectura (diagramas): `docs/REPORTE_ARQUITECTURA.md`.
