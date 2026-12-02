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
_COLS_LISTA_PERSONAS = [
    "sdas_vigentes_2027", "sdas_continuidad", "equipos_continuidad",
    "staffing_assignments",
]
_COLS_LISTA_SLOTS = ["skills_obligatorias", "trimestres", "sdas_grupo"]


def _jsonify(v):
    if isinstance(v, (set, frozenset)):
        return json.dumps(sorted(v), ensure_ascii=False)
    if isinstance(v, list):
        return json.dumps(v, ensure_ascii=False, default=str)
    return v


def _csv_friendly(df: pd.DataFrame, cols_lista) -> pd.DataFrame:
    out = df.copy()
    for c in cols_lista:
        if c in out.columns:
            out[c] = out[c].map(_jsonify)
    return out


def escribir_golden_set(out_dir, personas, slots, candidatos_df,
                        cobertura, resumen, revision_df, reporte_txt,
                        cont_sin_plaza_df=None, backlog_df=None,
                        continuidad_ambigua_df=None):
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
    if backlog_df is None:
        backlog_df = pd.DataFrame(columns=[
            "codigo", "nombre", "rol_principal", "familia", "seniority", "motivo"])
    backlog_df.to_csv(reportes / "backlog.csv", index=False)
    if continuidad_ambigua_df is None:
        continuidad_ambigua_df = pd.DataFrame(columns=[
            "codigo", "nombre", "sda", "equipos_posibles", "motivo"])
    continuidad_ambigua_df.to_csv(reportes / "continuidad_ambigua.csv", index=False)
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
    """Documenta el contrato entre Golden Set y el modelo de asignación."""
    n_per = len(personas)
    n_slot = len(slots)
    n_cand = len(candidatos_df)
    est = (personas["estado"].value_counts().to_dict()
           if "estado" in personas.columns else {})
    n_fijo = est.get("CONTINUIDAD_FIJO", 0)
    n_flex = est.get("CONTINUIDAD_FLEX", 0)
    n_candp = est.get("CANDIDATO", 0)
    doms = sorted(slots["dominio"].dropna().unique().tolist()) if n_slot else []
    return f"""# Contrato del Golden Set para el MILP

Generado: {resumen.get("generado", "")}
Dominios: {doms}
Conteos: {n_per} personas · {n_slot} plazas · {n_cand} pares.
Continuidad: {n_fijo} personas con un equipo actual · {n_flex} con varios · {n_candp} sin equipo actual en demanda.

`personas.csv`, `slots.csv` y `candidatos.csv` son la entrada única del modelo.
`candidatos.csv` conserva los pares del mismo dominio y los pares de continuidad
que pueden relajar el rol. No contiene asignaciones.

El MILP aplica reglas adicionales al construir sus pares: el seniority debe
estar informado; para asignaciones nuevas admite seniority exacto, un nivel
superior o uno inferior (este último se penaliza), y excluye diferencias
mayores. Las asignaciones nuevas requieren al menos una skill obligatoria
presente: una coincidencia se penaliza y dos o más no; cero no se asigna.
Cualquier nivel positivo cuenta como presencia, aunque un nivel inferior al
sugerido por seniority recibe una penalización blanda. Continuidad está exenta
de la regla de skills y puede conservarse fuera de la banda de seniority.

## Personas

- `codigo`, `dominio`, `familia`, `seniority`, `es_interno` identifican a cada
  persona. El dominio es un filtro obligatorio.
- `staffing_assignments` preserva SDA, equipo, dedicación y fechas del Staffing Q4.
- `equipos_continuidad` lista los equipos actuales que aparecen en la demanda.
- `skill::<nombre>` conserva los niveles de Matriz de Skills (0–4).

## Plazas

Una fila de `slots.csv` es una plaza de 1 FTE e incluye `slot_id`, `equipo`,
`dominio`, familia/rol, seniority, tipo solicitado, SDA, skills obligatorias,
fechas y trimestres.

## Pares candidatos

El procesamiento poda dominio distinto, seniority no identificado, familias
inválidas y las restricciones LT que siguen siendo duras. Conserva pares con rol
distinto cuando hay continuidad en el equipo, y también pares con 0 o 1 skills
para que el MILP aplique sus reglas de asignación. El MILP requiere al menos una
skill presente para asignaciones nuevas; continuidad está exenta. Para nuevas
asignaciones también aplica la banda de seniority exacto, +1 o -1; continuidad
puede conservarse fuera de esa banda y está exenta de la penalización por nivel
de skill inferior al sugerido.
Las métricas incluyen continuidad, dedicación, rol, seniority, niveles de skills
y sustitución interno/externo.

## Prioridades del modelo

1. Mantener las asignaciones de continuidad por equipo, preservando las externas
   y usando la mayor dedicación como desempate; continuidad puede superar el rol,
   el seniority y las skills.
2. Maximizar las nuevas asignaciones internas.
3. Maximizar la cobertura global; los externos completan las plazas restantes.
4. Priorizar rol coincidente, luego seniority exacto, +1 y -1.
5. En asignaciones nuevas, exigir al menos una skill presente; exactamente una
   se penaliza incluso si la plaza pide una sola skill, y dos o más no reciben
   penalización por cantidad. Continuidad está exenta.
6. Penalizar de forma blanda los niveles inferiores a lo sugerido por seniority;
   continuidad también está exenta de esta penalización.

## Reportes

- `cobertura.csv`: candidatos y estado de cada plaza antes del solver.
- `revision_personas.csv`: registros excluidos que requieren revisión.
- `continuidad_sin_plaza.csv` y `continuidad_ambigua.csv`: continuidad no
  identificable o sin plaza para asignar.
- `backlog.csv`: personas de Matriz de Skills que no aparecen en Staffing Q4;
  son informativas y no entran en el modelo.
- `resumen.json` y `reporte_normalizacion.txt`: parámetros, conteos y trazabilidad.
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
