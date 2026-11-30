# Decisiones de diseño

Registro de las decisiones tomadas sobre el procesamiento, con su justificación.
Cada decisión es **conmutable por un flag** en `procesamiento/config.py` salvo que
se indique lo contrario; ninguna se eliminó del código, solo se fijó su valor.

Referencia conceptual: `docs/PROCESO_ESTANDAR_PREMODELO.md`.

---

## D1 · Base del pool = Staff Q4
El universo de personas asignables es el **Staff Q4 (DATA3)**, enriquecido con las
skills de DATA1 por `Código`. No al revés.
**Por qué:** el staff define disponibilidad real (capacidad, tipo interno/externo,
fechas). DATA1 trae ~1.680 perfiles, muchos no asignables. Partir del staff evita
arrastrar gente que no está en juego.

## D2 · Interno/externo autoritativo = Staff Q4
El tipo interno/externo lo manda el staff. La discrepancia con DATA1 se **reporta**,
no se resuelve en silencio.

## D3 · Familia de rol única: LT / DEV / QA
Cada persona y cada slot se homologan a **una sola** familia (no un conjunto).
**No se infiere LT por seniority Lead**: solo roles de liderazgo explícitos son LT.
Un rol que no cae en LT/DEV/QA **no se descarta en silencio**: se reporta en
`revision_personas.csv` con el rol crudo.
**Flags:** `FAMILIAS_VALIDAS`, catálogos `ROL_SLOT_A_FAMILIA` / `ROL_PERSONA_A_FAMILIA`.

## D4 · Multidominio, con regla dura de dominio igual
La corrida procesa **varios dominios (ENG/GRM) en un solo golden set**. El dominio
de la **oferta** se lee del dato real del staff (DATA3, columna `Dominio`); el de la
**demanda** es el **nombre de la hoja** de DATA2. La regla dura exige que persona y
slot compartan el mismo dominio (ENG↔ENG, GRM↔GRM): nunca se cruza. El pipeline
valida que los dominios reales de staff y demanda estén dentro del conjunto permitido
y **aborta** si el staff trae un dominio fuera de él; la falta de par oferta↔demanda
se **avisa**, no aborta.
**Flag:** `DOMINIOS_VALIDOS` (`{"ENG", "GRM"}`).

## D5 · Excepción QA sin skills
Un slot QA puede no declarar skills obligatorias y aun así tener candidatos (entra
por rol + seniority). Si declara skills, se exigen. El respaldo sin skills exige
coincidencia de dominio.
**Flag:** `QA_SIN_SKILLS_OK`.

## D6 · Continuidad de SDA como regla dura (confinamiento)
La SDA (`SDATOOL-#####`) representa un proyecto y pertenece al **equipo completo**,
no al cargo de la fila. El grupo de continuidad de un slot es su **equipo
`(Mesa, Dirección, Foco)`**: todos los slots de un mismo equipo comparten el
conjunto de **todas las SDA válidas del equipo** (`sdas_grupo`), sin importar el
rol. Una persona con continuidad (≥1 SDA efectiva) **solo** es elegible para slots
de equipos que comparten una de sus SDA (`confinado_a_sda`), y dentro de ese equipo
puede cubrir cualquier rol; sin continuidad, es elegible a cualquier mesa de su
dominio.
La continuidad de cada persona se resuelve así: se conservan solo sus SDA que
**están en la demanda** (ver D6b); sobre esas, si hay ≥1 "fuerte"
(dedicación ≥ `UMBRAL_SDA_FUERTE`) se toman todas las fuertes, si no, la de mayor
dedicación. Estados resultantes: `CONTINUIDAD_FIJO` (1 SDA), `CONTINUIDAD_FLEX`
(≥2), `CANDIDATO` (0). La continuidad es **preferente, no una pre-asignación**: toda
persona es variable `x[p,s]` del motor; el score la prioriza (peso 1e6).
**Flags:** `CONTINUIDAD_DURA`, `UMBRAL_SDA_FUERTE`.

## D6b · Continuidad efectiva (solo si la SDA sigue en la demanda)
Una SDA de la persona cuenta para continuidad **solo si existe en la demanda** (hay
al menos un slot con esa SDA). Si ninguna de sus SDA está en la demanda, su proyecto
no continúa en el ejercicio y la persona se **libera** a `CANDIDATO` (compite por
mesas de su dominio).
**Flag:** `CONTINUIDAD_SOLO_SI_HAY_DEMANDA`.

## D6c · Fechas de liberación y vigencia de SDA desactivadas
Para este ejercicio no se consideran fechas de inicio/fin de mesa, SDA ni proyecto:
basta con que la mesa/SDA siga presente en la demanda. Las columnas de fecha se
conservan en los CSV como información, pero no filtran. La vigencia de la SDA la
determina la demanda, no la `Fecha Fin` de la persona.
**Flags:** `APLICAR_LIBERACION` (`False`), `EXIGIR_SDA_VIGENTE_2027` (`False`).

## D7 · Seniority como filtro duro
Seniority dentro de **±1 nivel** es regla dura; además puntúa en el score.
**Flag:** `SENIORITY_DURA`.

## D8 · Skills obligatorias ≥ 1 como filtro duro
La persona debe cubrir al menos 1 skill obligatoria del slot (salvo excepción QA,
D5). Cualquier nivel positivo cuenta; no hay umbral de nivel por seniority.
**Flag:** `SKILLS_MIN_OBLIGATORIAS`.

## D9 · Sustitución interno/externo salvo LT
Si falta el tipo pedido, se admite el opuesto y se marca la sustitución. **LT nunca**
admite sustitución (siempre interno).
**Flag:** `SUSTITUCION_INT_EXT`.

## D10 · Score lexicográfico
Preferencia por orden: continuidad > dominio > nº skills cubiertas > ajuste de
seniority. Alternativa disponible: fit continuo ponderado.
**Flag:** `MODO_SCORE` (`"lexicografico"` | `"ponderado"`).

## D11 · Reglas de asignación fuera del procesamiento
Composición de equipo (1 LT, ≤7 FTE por mesa), máx. 2 proyectos simultáneos,
maximización de cobertura y mezcla int/ext **no** están en el procesamiento: son del
motor (CP-SAT / MILP). El procesamiento solo decide **elegibilidad**.

## D12 · Insumos en `Data/`, salida en `golden_set/`
Los tres Excel van en `Data/` (ignorados por git). El golden set se genera en
`golden_set/` en la raíz del repo (también ignorado). El código se busca los Excel
por patrón de nombre (`DATA1*`, `DATA2*`, `DATA3*`).

---

## Pendiente real
- **Capacidad**: hoy uniforme al 100% (`CAPACIDAD_UNIFORME=True`). Cambiar a
  capacidad real cuando se valide la calidad de DATA3.
- **Nueva data de personas** con roles ya normalizados a LT/DEV/QA: al subirla,
  el reporte "rol fuera de LT/DEV/QA" debe quedar vacío.
