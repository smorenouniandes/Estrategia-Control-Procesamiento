"""Capa 2 · Prefiltrado: reglas duras (poda) + score blando (preferencia).

`es_elegible` aplica solo los filtros duros que no puede relajar el modelo:
dominio y datos identificables. `score` publica métricas de preferencia; el MILP
decide las asignaciones y las penalizaciones.
"""
from __future__ import annotations
import pandas as pd

from . import config as C
from .equipos import equipo_id, normalizar_clave


# =========================================================================
# helpers de skills / seniority
# =========================================================================
def _nivel_skill(persona_row, skill_nombre: str) -> int:
    col = f"skill::{skill_nombre}"
    if col not in persona_row.index:
        objetivo = normalizar_clave(skill_nombre)
        col = next((nombre for nombre in persona_row.index
                    if nombre.startswith("skill::")
                    and normalizar_clave(nombre.removeprefix("skill::")) == objetivo), "")
    if col in persona_row.index:
        v = persona_row[col]
        return int(v) if pd.notna(v) else 0
    return 0


def skills_cubiertas(persona_row, skills_obligatorias) -> int:
    """Nº de skills obligatorias que la persona posee (nivel >= 1)."""
    return sum(1 for s in skills_obligatorias if _nivel_skill(persona_row, s) >= 1)


def nivel_minimo_skill(seniority_slot) -> int:
    """Devuelve el umbral de skill fijado para el seniority solicitado."""
    return C.SKILL_MIN_POR_SENIORITY.get(str(seniority_slot).strip(), 0)


def skills_cubiertas_al_nivel(persona_row, skills_obligatorias,
                              seniority_slot) -> int:
    """Cuenta skills que alcanzan el nivel mínimo del seniority solicitado."""
    minimo = nivel_minimo_skill(seniority_slot)
    if not minimo:
        return 0
    return sum(1 for skill in skills_obligatorias
               if _nivel_skill(persona_row, skill) >= minimo)


def skills_faltantes(persona_row, skills_obligatorias) -> list[str]:
    return [s for s in skills_obligatorias if _nivel_skill(persona_row, s) == 0]


def seniority_match(seniority_persona, seniority_slot) -> str:
    sp = C.SENIORITY_ORDEN.get(str(seniority_persona).strip())
    ss = (C.SENIORITY_ORDEN.get(str(seniority_slot).strip())
          if pd.notna(seniority_slot) else None)
    if sp is None or ss is None:
        return "sin_dato"
    if sp == ss:
        return "coincide"
    return "por_encima" if sp > ss else "por_debajo"


# =========================================================================
# Reglas duras (§3.1)
# =========================================================================
def es_elegible(persona_row, slot_row) -> tuple[bool, str]:
    """Construye pares del mismo dominio para que el MILP puntúe preferencias."""
    familia = slot_row["familia"]
    if pd.isna(familia):
        return False, "slot_sin_familia"

    # dominio único (duro): persona y slot deben coincidir en el dominio activo
    if slot_row.get("dominio") and persona_row.get("dominio") != slot_row["dominio"]:
        return False, "dominio"

    continuidad = tiene_continuidad(persona_row, slot_row)
    coincide_rol = persona_row.get("familia") == familia
    if not coincide_rol and not continuidad:
        return False, "familia"

    # LT conserva la regla estructural de interno + Lead. La continuidad puede
    # superar el rol, pero no convierte a un externo en LT interno.
    if familia == C.FAMILIA_LT:
        if not bool(persona_row.get("es_interno")):
            return False, "lt_requiere_interno"
        if persona_row.get("seniority") != "Lead" and not continuidad:
            return False, "lt_requiere_lead"
        if not bool(slot_row["requiere_interno"]):
            return False, "lt_requiere_interno"

    # Este prefiltrado exige seniority identificable, pero conserva sus pares
    # inferiores y los de 0/1 skills. El MILP aplica después sus bandas de
    # seniority y el mínimo de skill presente para asignaciones nuevas.
    if seniority_match(persona_row.get("seniority"), slot_row.get("seniority_req")) == "sin_dato":
        return False, "seniority_sin_dato"

    # fecha de liberación (solo si APLICAR_LIBERACION). Desactivada en este
    # ejercicio: no se consideran fechas de inicio/fin; basta con que la mesa/SDA
    # siga en la demanda.
    if C.APLICAR_LIBERACION:
        rel = persona_row.get("release_date")
        from .tiempo import parse_fecha  # import local para evitar ciclo
        from datetime import date
        inicio = parse_fecha(slot_row.get("fecha_inicio_orig")) or date(2027, 1, 1)
        if rel is not None and rel >= inicio:
            return False, "liberacion"

    return True, ""


# =========================================================================
# Sustitución y continuidad
# =========================================================================
def es_sustitucion(persona_row, slot_row) -> bool:
    return bool(slot_row["requiere_interno"]) != bool(persona_row["es_interno"])


def _como_set(v):
    if isinstance(v, (set, frozenset)):
        return set(v)
    if isinstance(v, (list, tuple)):
        return set(v)
    return set()


def tiene_continuidad(persona_row, slot_row) -> bool:
    """True si la persona tiene una asignación Q4 en el equipo de la plaza."""
    suyos = _como_set(persona_row.get("equipos_continuidad"))
    clave = equipo_id(slot_row.get("dominio"), slot_row.get("equipo"))
    return clave in suyos


def dedicacion_continuidad(persona_row, slot_row) -> float:
    """Mayor dedicación actual de la persona en el equipo de la plaza."""
    clave = equipo_id(slot_row.get("dominio"), slot_row.get("equipo"))
    asignaciones = persona_row.get("staffing_assignments", [])
    if not isinstance(asignaciones, list):
        return 0.0
    return max((float(asignacion.get("dedicacion", 0) or 0)
                for asignacion in asignaciones
                if equipo_id(asignacion.get("dominio"), asignacion.get("equipo")) == clave),
               default=0.0)


def dominio_afin(persona_row, slot_row) -> bool:
    return bool(slot_row.get("dominio") and
                persona_row.get("dominio") == slot_row["dominio"])


# =========================================================================
# Score blando (§3.2)
# =========================================================================
def score(persona_row, slot_row) -> dict:
    """Devuelve componentes y un score auxiliar para auditoría.

    Expone métricas para auditoría. El MILP usa prioridades lexicográficas propias.
    """
    oblig = slot_row["skills_obligatorias"]
    n_cubiertas = skills_cubiertas_al_nivel(
        persona_row, oblig, slot_row["seniority_req"])
    cont = int(tiene_continuidad(persona_row, slot_row))
    dom = int(dominio_afin(persona_row, slot_row))
    rol = int(persona_row.get("familia") == slot_row.get("familia"))
    dedicacion = dedicacion_continuidad(persona_row, slot_row)
    sen_estado = seniority_match(persona_row["seniority"], slot_row["seniority_req"])

    comp = {
        "continuidad": cont,
        "continuidad_dedicacion": dedicacion,
        "dominio": dom,
        "rol_match": rol,
        "n_skills_cubiertas": n_cubiertas,
        "n_obligatorias": len(oblig),
        "nivel_minimo_skill": nivel_minimo_skill(slot_row["seniority_req"]),
        "seniority_match": sen_estado,
        "sustitucion_int_ext": int(es_sustitucion(persona_row, slot_row)),
    }

    rango_sen = {"coincide": 2, "por_encima": 2, "por_debajo": 1, "sin_dato": 0}
    comp["score"] = (cont * 10**12 + dedicacion * 10**9 + rol * 10**6
                     + rango_sen[sen_estado] * 10**3 + min(n_cubiertas, 99))
    return comp


# =========================================================================
# Construcción de candidatos
# =========================================================================
def construir_candidatos(personas: pd.DataFrame, slots: pd.DataFrame):
    """Lista de dicts candidatos viables + reporte de poda por slot."""
    candidatos = []
    por_slot = {s: 0 for s in slots["slot_id"]}
    causa_por_slot = {s: {} for s in slots["slot_id"]}

    personas_idx = personas.index.tolist()
    for _, slot in slots.iterrows():
        sid = slot["slot_id"]
        for i in personas_idx:
            p = personas.loc[i]
            ok, causa = es_elegible(p, slot)
            if ok:
                sc = score(p, slot)
                estado_p = p.get("estado", "CANDIDATO")
                candidatos.append({
                    "idx_persona": i, "codigo": p["codigo"], "slot_id": sid,
                    "estado": estado_p,
                    "decide_modelo": True,
                    **sc,
                })
                por_slot[sid] += 1
            else:
                causa_por_slot[sid][causa] = causa_por_slot[sid].get(causa, 0) + 1

    total = len(personas) * len(slots)
    reporte = {
        "combinaciones_posibles": total,
        "combinaciones_viables": len(candidatos),
        "reduccion_pct": 100.0 * (1 - len(candidatos) / total) if total else 0.0,
        "candidatos_por_slot": por_slot,
        "causa_por_slot": causa_por_slot,
        "slots_sin_candidato": [s for s, n in por_slot.items() if n == 0],
    }
    return candidatos, reporte
