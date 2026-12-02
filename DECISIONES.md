# Decisiones de diseño

> **Actualización:** las reglas vigentes del modelo independiente se consolidan en [Modelo/README.md](../Modelo/README.md). Las decisiones históricas de este archivo que mencionen confinamiento, flags de elegibilidad o scoring anterior están superadas por ese contrato.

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

## D2 · Tipo interno/externo autoritativo = Staff Q4
El tipo interno/externo lo manda el staff. `Tipo de Recurso` de DATA1 no se usa
para validar ese dato. La validación cruzada entre fuentes se hace por familia de
rol (D3), no por interno/externo.

## D3 · Familia de rol única: LT / DEV / QA
Cada persona y cada slot se homologan a **una sola** familia (no un conjunto).
**No se infiere LT por seniority Lead**: solo roles de liderazgo explícitos son LT.
Un rol que no cae en LT/DEV/QA **no se descarta en silencio**: se reporta en
`revision_personas.csv` con el rol crudo.
`DATA1.Rol Principal` determina la familia para elegibilidad; la familia derivada
de `DATA3.Rol` se compara y las discrepancias se reportan sin excluir personas.
**Flags:** `FAMILIAS_VALIDAS`, catálogos `ROL_SLOT_A_FAMILIA` / `ROL_PERSONA_A_FAMILIA`.

## D4 · Multidominio, con regla dura de dominio igual
La corrida procesa **varios dominios (ENG/GRM) en un solo golden set**. El dominio
de la **oferta** se lee del dato real del staff (DATA3, columna `Dominio`); el de la
**demanda** es el prefijo de la hoja `<dominio> X Mesa` del DATA2 generado. La regla
dura exige que persona y slot compartan el mismo dominio. El mapa `DOMINIOS` de
`config.py` especifica los dominios disponibles y cuáles filtrar para la corrida;
los demás permanecen en los Excel fuente.
**Configuración:** `procesamiento/config.py` → `DOMINIOS`.

## D5 · Excepción QA sin skills
Un slot QA puede no declarar skills obligatorias y aun así tener candidatos (entra
por rol + seniority). Si declara skills, se exigen. El respaldo sin skills exige
coincidencia de dominio.
**Flag:** `QA_SIN_SKILLS_OK`.

## D6 · Continuidad de SDA como regla dura (confinamiento)
La SDA (`SDATOOL-#####`) representa un proyecto y pertenece a la mesa/proyecto, no
al cargo de la fila. El grupo de continuidad de un slot es el **equipo** (dominio,
Mesa, Dirección y Fábrica), y reúne todas sus SDA válidas. Una persona con
continuidad (≥1 SDA efectiva) **solo** es elegible para slots de sus SDA
(`confinado_a_sda`); sin continuidad, es elegible a cualquier mesa de su dominio.
La continuidad de cada persona se resuelve conservando todas sus SDA que
**están en la demanda** (ver D6b); no se usa umbral ni dedicación para seleccionarlas. Estados resultantes: `CONTINUIDAD_FIJO` (1 SDA), `CONTINUIDAD_FLEX`
(≥2), `CANDIDATO` (0). La continuidad es **preferente, no una pre-asignación**: toda
persona es variable `x[p,s]` del motor; el score la prioriza (peso 1e6).
**Flag:** `CONTINUIDAD_DURA`.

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

## D7 · Seniority en el MILP
El prefiltrado exige seniority identificable. Para asignaciones nuevas, el MILP
admite exacto, un nivel superior y un nivel inferior (esta última opción tiene
menor prioridad); diferencias mayores de un nivel no generan par asignable.
La continuidad puede conservarse fuera de banda.

## D8 · Presencia de skills en el MILP
Las asignaciones nuevas requieren al menos una skill obligatoria presente; cero
coincidencias no se asignan. Una coincidencia se penaliza y dos o más no reciben
penalización por cantidad. Continuidad está exenta. Cualquier nivel positivo
cuenta, y el nivel bajo lo sugerido por seniority se penaliza de forma blanda.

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

## D12 · Fuentes en `../DATA/`, derivado en `Data/`, salida en `golden_set/`
DATA1, DATA3, ENG-Matriz e Iniciativas se leen desde `DATA/` en la raíz del
workspace. Antes de cargar plazas, `procesamiento.demanda` construye
`Data/DATA2_demanda_generada.xlsx`: ENG sale de `ENG-Matriz.xlsx` y las otras hojas
`<dominio> X Mesa` salen de `Iniciativas.xlsx`. El DATA2 preexistente no es fuente
de ejecución. DATA2 generado y golden set se ignoran en Git.

---

## Pendiente real
- **Capacidad**: hoy uniforme al 100% (`CAPACIDAD_UNIFORME=True`). Cambiar a
  capacidad real cuando se valide la calidad de DATA3.
- **Nueva data de personas** con roles ya normalizados a LT/DEV/QA: al subirla,
  el reporte "rol fuera de LT/DEV/QA" debe quedar vacío.
