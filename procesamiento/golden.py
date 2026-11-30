"""Golden set: serialización y carga del dataset estandarizado compartido.

`escribir_golden_set` emite los artefactos; `cargar_golden_set` los reconstruye
para que CP-SAT y MILP partan de la misma base. Ver README.md.

Organización (solo CSV):
  golden_set/
    modelo/      -> entrada directa de los modelos (personas, slots, candidatos)
    reportes/    -> auditoría para humanos (cobertura, resumen, revisión, traza)
"""
from __future__ import annotations
import json
from dataclasses import dataclass
from pathlib import Path
import pandas as pd

# subcarpetas
SUBDIR_MODELO = "modelo"
SUBDIR_REPORTES = "reportes"

# columnas cuyo contenido es lista/set y se serializa como JSON dentro de la celda.
# 'familia' y 'dominio' son escalares (una sola familia LT/DEV/QA, un solo dominio).
_COLS_LISTA_PERSONAS = ["sdas_vigentes_2027", "sdas_continuidad"]
_COLS_LISTA_SLOTS = ["skills_obligatorias", "trimestres", "sdas_grupo"]


def _jsonify(v):
    if isinstance(v, (set, frozenset)):
        return json.dumps(sorted(v), ensure_ascii=False)
    if isinstance(v, list):
        return json.dumps(v, ensure_ascii=False)
    return v


def _csv_friendly(df: pd.DataFrame, cols_lista) -> pd.DataFrame:
    out = df.copy()
    for c in cols_lista:
        if c in out.columns:
            out[c] = out[c].map(_jsonify)
    return out


def escribir_golden_set(out_dir, personas, slots, candidatos_df,
                        cobertura, resumen, revision_df, reporte_txt,
                        cont_sin_plaza_df=None):
    """Escribe el golden set en CSV, separado en modelo/ y reportes/."""
    out = Path(out_dir)
    modelo = out / SUBDIR_MODELO
    reportes = out / SUBDIR_REPORTES
    modelo.mkdir(parents=True, exist_ok=True)
    reportes.mkdir(parents=True, exist_ok=True)

    # --- ENTRADA DE LOS MODELOS (modelo/) ---
    _csv_friendly(personas, _COLS_LISTA_PERSONAS).to_csv(
        modelo / "personas.csv", index=False)
    _csv_friendly(slots, _COLS_LISTA_SLOTS).to_csv(
        modelo / "slots.csv", index=False)
    candidatos_df.to_csv(modelo / "candidatos.csv", index=False)

    # --- REPORTES DE AUDITORÍA (reportes/) ---
    cobertura.to_csv(reportes / "cobertura.csv", index=False)
    revision_df.to_csv(reportes / "revision_personas.csv", index=False)
    # excepciones: personas con continuidad que no tienen plaza para su rol
    if cont_sin_plaza_df is None:
        cont_sin_plaza_df = pd.DataFrame(columns=[
            "codigo", "nombre", "dominio", "familia", "seniority", "estado",
            "sdas_continuidad", "motivo"])
    _csv_friendly(cont_sin_plaza_df, ["sdas_continuidad"]).to_csv(
        reportes / "continuidad_sin_plaza.csv", index=False)
    (reportes / "resumen.json").write_text(
        json.dumps(resumen, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8")
    (reportes / "reporte_normalizacion.txt").write_text(
        reporte_txt, encoding="utf-8")

    # contexto para el modelo (cómo leer y usar cada archivo)
    (reportes / "CONTEXTO_MODELO.md").write_text(
        _contexto_modelo(personas, slots, candidatos_df, resumen),
        encoding="utf-8")


def _contexto_modelo(personas, slots, candidatos_df, resumen) -> str:
    """Documento de contexto: qué es cada archivo del golden set y cómo debe
    usarlo el modelo para asignar correctamente (incluye continuidad de SDA)."""
    n_per = len(personas)
    n_slot = len(slots)
    n_cand = len(candidatos_df)
    est = (personas["estado"].value_counts().to_dict()
           if "estado" in personas.columns else {})
    n_fijo = est.get("CONTINUIDAD_FIJO", 0)
    n_flex = est.get("CONTINUIDAD_FLEX", 0)
    n_candp = est.get("CANDIDATO", 0)
    doms = sorted(slots["dominio"].dropna().unique().tolist()) if n_slot else []
    return f"""# Contexto del Golden Set para el modelo de asignación

Generado: {resumen.get("generado", "")}
Dominios de la corrida: {doms}
Conteos: {n_per} personas · {n_slot} slots · {n_cand} pares candidatos.
Estados de continuidad: CONTINUIDAD_FIJO={n_fijo} · CONTINUIDAD_FLEX={n_flex} · CANDIDATO={n_candp}.

Este documento explica QUÉ es cada archivo que el modelo consume, CÓMO leerlo y
CÓMO asignar respetando las reglas duras. Léelo antes de construir el modelo.

--------------------------------------------------------------------------
## 0. Idea general

El golden set NO es una asignación; es el **espacio de decisión ya filtrado**:
- `personas.csv` = OFERTA (1 fila = 1 persona, 1 FTE).
- `slots.csv`    = DEMANDA (1 fila = 1 plaza de 1 FTE a cubrir).
- `candidatos.csv` = pares (persona, slot) que YA cumplen todas las reglas duras,
  con un `score` de preferencia. Es el insumo PRINCIPAL del modelo.

El modelo define una variable binaria x[p,s] por CADA fila de `candidatos.csv`
(no por todo el producto persona×slot: lo imposible ya fue podado). Objetivo
típico: maximizar la suma de `score` de los pares elegidos, sujeto a las
restricciones de abajo.

--------------------------------------------------------------------------
## 1. candidatos.csv  (insumo principal)

Un par = "esta persona PODRÍA cubrir este slot". No es una asignación.
Columnas:
- `codigo`, `slot_id`     : identifican a la persona y la plaza del par.
- `idx_persona`           : índice de la persona en personas.csv (conveniencia).
- `estado`                : estado de continuidad de la PERSONA (ver §4).
- `decide_modelo` (bool)  : SIEMPRE True; toda persona es variable x[p,s] (§4).
- `confinado_a_sda` (bool): True si la persona solo puede ir a slots de su SDA (§4).
- `continuidad` (0/1)     : 1 si el par honra una SDA de continuidad de la persona.
- `dominio` (0/1)         : 1 si persona y slot comparten dominio (siempre 1 aquí,
                            porque el cruce de dominio ya se podó; es informativo).
- `n_skills_cubiertas`    : skills obligatorias del slot que la persona posee.
- `n_obligatorias`        : skills obligatorias que pide el slot.
- `seniority_match`       : coincide / por_encima / por_debajo / sin_dato.
- `sustitucion_int_ext`   : 1 si se cubre con el tipo (int/ext) opuesto al pedido.
- `score`                 : preferencia (mayor = mejor). Úsalo en el objetivo.

Cómo usarlo:
- Variables: x[p,s] ∈ {{0,1}} para cada fila.
- Objetivo:  max  Σ score[p,s] · x[p,s].

--------------------------------------------------------------------------
## 2. personas.csv  (oferta)

1 fila = 1 persona. Claves para las restricciones:
- `codigo`       : id único de la persona.
- `dominio`      : ENG / GRM. Dato real del staff.
- `familia`      : LT / DEV / QA (una sola por persona).
- `seniority`    : Junior / Mid-Level / Senior / Lead.
- `es_interno`   : True/False.
- `estado`       : CONTINUIDAD_FIJO / CONTINUIDAD_FLEX / CANDIDATO (ver §4).
- `sdas_continuidad` : JSON con la(s) SDA a la(s) que la persona está ligada (§4).
- `sdas_vigentes_2027` : JSON con TODAS las SDA que trae la persona (informativo).
- `skill::<nombre>`  : nivel 0-4 de cada skill (informativo; el filtro de skills
  ya se aplicó para construir los candidatos).

Restricción de unicidad (1 FTE): cada persona va a lo sumo a un slot:
    Σ_s x[p,s] ≤ 1   para toda persona p.

--------------------------------------------------------------------------
## 3. slots.csv  (demanda)

1 fila = 1 plaza de 1 FTE. Claves:
- `slot_id`      : id único de la plaza.
- `dominio`      : ENG / GRM = nombre de la hoja de origen.
- `mesa`         : OJO, NO es única: 'Mesa 1' existe en ENG y en GRM. La clave
                  única de mesa es la pareja (dominio, mesa).
- `familia`      : LT / DEV / QA que exige la plaza.
- `seniority_req`: seniority pedido.
- `requiere_interno` : True (plaza interna) / False (externa).
- `sda`          : SDA de la fila/cargo ('SDATOOL-#####') o vacío si TBD/sin SDA.
- `sdas_grupo`   : JSON con TODAS las SDA válidas del EQUIPO (Mesa, Dirección, Foco)
                  al que pertenece el slot (grupo de continuidad). Todos los slots
                  de un mismo equipo traen el mismo conjunto. Vacío si el equipo no
                  tiene ninguna SDA válida.
- `skills_obligatorias` : JSON con las skills que pide la plaza.
- `grupo_mesa_foco` : clave legible del equipo (dominio + Mesa + Dirección + Foco).

Restricción de cobertura: cada slot se cubre con a lo sumo una persona:
    Σ_p x[p,s] ≤ 1   para todo slot s.
(Un slot sin candidatos queda sin cubrir; ver cobertura.csv para la causa.)

--------------------------------------------------------------------------
## 4. Continuidad de la SDA  (REGLA DURA — leer con cuidado)

La SDA (SDATOOL-#####) representa un proyecto. Pertenece al EQUIPO completo
(Mesa, Dirección, Foco), no al cargo de una fila: todos los slots de un mismo
equipo comparten TODAS las SDA válidas del equipo (`sdas_grupo`), sin importar el
rol. Una persona "con continuidad" ya viene trabajando en una SDA de ese equipo y
puede cubrir cualquiera de sus roles (LT/DEV/QA), no solo la fila que trajo su SDA.

Cómo se decidió la continuidad de cada persona (ya resuelto en el golden set):
  1. De las SDA que trae la persona, se conservan solo las que ESTÁN en la
     demanda (si una SDA suya no aparece en ningún slot, su proyecto no continúa
     en este ejercicio y esa SDA se descarta).
  2. Sobre las que quedan: si hay >=1 SDA "fuerte" (dedicación >= umbral) se toman
     TODAS las fuertes; si no hay ninguna fuerte, se toma la de mayor dedicación.

IMPORTANTE: TODAS las personas son variables de decisión x[p,s] (incluidas las de
continuidad). La continuidad NO es una pre-asignación; es una RESTRICCIÓN DE
CONFINAMIENTO (a qué slots puede ir) + una PREFERENCIA fuerte (el score prioriza
la continuidad con el peso c·1e6). Esto evita el error de "fijar" a una persona a
un slot cuando su SDA tiene varias plazas o cuando compiten varias personas.

Columnas clave en candidatos.csv:
- `decide_modelo`    : SIEMPRE True. El modelo decide x[p,s] para todos.
- `confinado_a_sda`  : True si la persona tiene continuidad -> solo puede ir a los
  slots de SU(S) SDA (las filas de candidatos.csv ya están limitadas a esos; no
  hay pares de esa persona hacia fuera de su SDA).

Estados (columna `estado` en personas y en candidatos):
- CONTINUIDAD_FIJO (1 SDA): `confinado_a_sda=True`. El modelo elige en CUÁL de
  los slots de esa SDA la pone (puede haber varias plazas del mismo rol). No
  puede salir de su SDA.
- CONTINUIDAD_FLEX (>=2 SDA): `confinado_a_sda=True`, confinada a la UNIÓN de sus
  SDA. El modelo elige entre ellas.
- CANDIDATO (0 SDA): `confinado_a_sda=False`. Libre entre los slots de su dominio.

Cómo debe usarlo el modelo:
- Variable x[p,s] ∈ {{0,1}} para cada fila de candidatos.csv (todas).
- Σ_s x[p,s] <= 1 por persona ; Σ_p x[p,s] <= 1 por slot.
- Confinamiento: como candidatos.csv ya solo contiene pares confinados para la
  gente de continuidad, basta con NO crear variables fuera de ese archivo. Una
  persona con `confinado_a_sda=True` jamás tendrá un par hacia otra SDA.
- Preferencia: maximiza Σ score·x. El score ya hace que asignar a alguien en su
  continuidad valga mucho más que cualquier otra cosa (peso 1e6), así que el
  modelo preferirá honrar la continuidad SIN necesidad de forzarla.
- La continuidad es PREFERENTE, no obligatoria: si una SDA tiene más personas de
  continuidad que plazas, el modelo asignará a las que quepan (las de mayor
  score/ajuste) y el resto quedará sin asignar. Eso es correcto, no un error.

Excepción (reportes/continuidad_sin_plaza.csv): hay personas de continuidad cuya
SDA NO abre ninguna plaza compatible con su rol/seniority (p. ej. su SDA solo
tiene slots LT y la persona es DEV). Esas personas NO tienen ningún par en
candidatos.csv: no se pueden asignar en este ejercicio. Están listadas ahí con el
motivo; el modelo no debe intentar asignarlas (no existe variable para ellas).

Nota: que la continuidad reduzca el óptimo global es intencional
(continuidad > optimalidad). Es una decisión de negocio, no un error.

--------------------------------------------------------------------------
## 5. Reglas duras ya aplicadas (no re-filtrar, ya están en candidatos.csv)
- Dominio igual: persona y slot comparten dominio (ENG↔ENG, GRM↔GRM).
- Familia: la persona cubre la familia (LT/DEV/QA) del slot (LT exige Lead interno).
- Seniority: dentro de +-1 nivel (si SENIORITY_DURA).
- Skills: la persona cubre el mínimo de skills obligatorias (QA puede eximirse).
- Continuidad: §4.
- (Liberación por fechas está DESACTIVADA en esta corrida; ver resumen.json.)

--------------------------------------------------------------------------
## 6. Archivos de auditoría (NO entran al modelo)
- cobertura.csv            : por slot, nº de candidatos, si es cubrible y la causa.
- resumen.json             : parámetros de la corrida y conteos.
- revision_personas.csv    : personas excluidas (sin skills, rol fuera de LT/DEV/QA).
- reporte_normalizacion.txt: traza de todas las transformaciones de la carga.
"""


# =========================================================================
# Carga para consumo por los modelos
# =========================================================================
@dataclass
class GoldenSet:
    personas: pd.DataFrame
    slots: pd.DataFrame
    candidatos: pd.DataFrame
    cobertura: pd.DataFrame
    resumen: dict


def _parse_listas(df: pd.DataFrame, cols_lista) -> pd.DataFrame:
    out = df.copy()
    for c in cols_lista:
        if c in out.columns:
            out[c] = out[c].map(
                lambda v: json.loads(v) if isinstance(v, str) and v.strip() else [])
    return out


def cargar_golden_set(golden_dir) -> GoldenSet:
    """Reconstruye el golden set desde los CSV (modelo/ + reportes/)."""
    d = Path(golden_dir)
    modelo = d / SUBDIR_MODELO
    reportes = d / SUBDIR_REPORTES

    personas = _parse_listas(pd.read_csv(modelo / "personas.csv"),
                             _COLS_LISTA_PERSONAS)
    slots = _parse_listas(pd.read_csv(modelo / "slots.csv"), _COLS_LISTA_SLOTS)
    candidatos = pd.read_csv(modelo / "candidatos.csv")
    cobertura = pd.read_csv(reportes / "cobertura.csv")
    resumen = json.loads((reportes / "resumen.json").read_text(encoding="utf-8"))
    return GoldenSet(personas, slots, candidatos, cobertura, resumen)
