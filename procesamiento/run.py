"""Orquestador del procesamiento inicial -> golden set.

Pipeline:  Carga/Normalización -> Prefiltrado -> Validación -> golden_set/

Ejecuta sobre la data real (DATA1/2/3 en la raíz del workspace) aplicando las
decisiones de PROCESO_ESTANDAR_PREMODELO.md. Produce el dataset único que
consumen el modelo CP-SAT y el modelo MILP.
"""
from __future__ import annotations
import sys
from datetime import datetime, timezone
import pandas as pd

# permite 'python run.py' (directo) y 'python -m procesamiento.run'
if __package__ in (None, ""):
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from procesamiento import config as C
from procesamiento.demanda import generar_data2
from procesamiento.carga import (Reporte, cargar_skills, cargar_staff,
                                         construir_pool, cargar_slots,
                                         resolver_continuidad)
from procesamiento.prefiltrado import construir_candidatos
from procesamiento.validacion import (matriz_elegibilidad,
                                              reporte_cobertura, resumen_cobertura)
from procesamiento.golden import escribir_golden_set


def linea(c="="):
    print(c * 78)


def main():
    linea()
    print("PROCESAMIENTO INICIAL — Golden Set compartido (CP-SAT / MILP)")
    print(f"Dominios={sorted(C.DOMINIOS_SELECCIONADOS)} | "
          f"capacidad_teorica_100={C.CAPACIDAD_UNIFORME} | "
          f"nivel_skill_por_seniority={C.SKILL_MIN_POR_SENIORITY}")
    linea()

    rep = Reporte()

    # ---------- Capa 1: carga + normalización ----------
    filas_data2 = generar_data2()
    rep.add(f"DATA2 construido en {C.DATA2_PATH.name} desde las fuentes:")
    for hoja_salida, detalle in filas_data2.items():
        rep.add(
            f"  [{hoja_salida}] {detalle['archivo_fuente']} / "
            f"{detalle['hoja_fuente']}: {detalle['filas_con_rol']} filas con Rol."
        )
    staff = cargar_staff(rep)
    skills = cargar_skills(rep)
    personas = construir_pool(staff, skills, rep)
    slots = cargar_slots(rep)
    # continuidad efectiva: cruza las SDA de las personas con las de la demanda
    personas = resolver_continuidad(personas, slots, rep)

    # correspondencia oferta<->demanda por dominio (aviso, no aborta)
    dom_oferta = set(personas["dominio"].dropna().unique()) - {""}
    dom_demanda = set(slots["dominio"].dropna().unique()) - {""}
    solo_demanda = sorted(dom_demanda - dom_oferta)
    solo_oferta = sorted(dom_oferta - dom_demanda)
    if solo_demanda:
        rep.add(f"[AVISO] dominios con demanda pero SIN oferta de personas "
                f"(quedarán sin cubrir): {solo_demanda}.")
    if solo_oferta:
        rep.add(f"[AVISO] dominios con personas pero SIN demanda "
                f"(no se usarán): {solo_oferta}.")

    print("\n[1] CARGA Y NORMALIZACIÓN")
    print(rep.dump())

    # ---------- Capa 2: prefiltrado ----------
    candidatos, pref = construir_candidatos(personas, slots)
    print("\n[2] PREFILTRADO")
    print(f"  - Combinaciones posibles: {pref['combinaciones_posibles']:,}")
    print(f"  - Combinaciones viables:  {pref['combinaciones_viables']:,}")
    print(f"  - Reducción:              {pref['reduccion_pct']:.1f}%")

    # ---------- Capa 3: validación ----------
    M = matriz_elegibilidad(candidatos, personas, slots)
    cob = reporte_cobertura(slots, pref)
    res_cob = resumen_cobertura(cob)
    print("\n[3] VALIDACIÓN")
    print(f"  - Matriz: {M.shape[0]} personas x {M.shape[1]} slots, "
          f"{int(M.values.sum()):,} celdas viables.")
    print(f"  - Slots cubribles: {res_cob['slots_cubribles']}/"
          f"{res_cob['slots_totales']}")
    if res_cob["slots_sin_candidato"]:
        print(f"  - Sin candidato ({res_cob['slots_sin_candidato']}), causas: "
              f"{res_cob['causas_sin_candidato']}")

    # ---------- excepciones de continuidad ----------
    # Persona CON continuidad (FIJO/FLEX) que no tiene NINGÚN par candidato: su
    # SDA no abre una plaza compatible con su rol/seniority. No se puede asignar
    # en este ejercicio; se reporta (no se fuerza, es imposible: no hay slot).
    candidatos_df = pd.DataFrame(candidatos)
    con_par = set(candidatos_df["codigo"]) if len(candidatos_df) else set()
    con_cont = personas[personas["estado"].isin(
        ["CONTINUIDAD_FIJO", "CONTINUIDAD_FLEX"])]
    sin_plaza = con_cont[~con_cont["codigo"].isin(con_par)].copy()
    cont_sin_plaza_df = pd.DataFrame(columns=[
        "codigo", "nombre", "dominio", "familia", "seniority", "estado",
        "sdas_continuidad", "motivo"])
    if len(sin_plaza):
        filas_exc = []
        for _, p in sin_plaza.iterrows():
            suyos = set(p["sdas_continuidad"])
            sus = slots[slots["sdas_grupo"].map(lambda g: bool(set(g) & suyos))]
            fams = sorted(sus["familia"].dropna().unique().tolist())
            motivo = (f"Su SDA {sorted(suyos)} no abre plaza compatible con su "
                      f"rol '{p['familia']}' (familias en la SDA: {fams or 'ninguna'}).")
            filas_exc.append({
                "codigo": p["codigo"], "nombre": p.get("nombre"),
                "dominio": p["dominio"], "familia": p["familia"],
                "seniority": p["seniority"], "estado": p["estado"],
                "sdas_continuidad": sorted(suyos), "motivo": motivo,
            })
        cont_sin_plaza_df = pd.DataFrame(filas_exc)
    print("\n[3b] CONTINUIDAD SIN PLAZA")
    print(f"  - Personas con continuidad sin plaza para su rol: "
          f"{len(cont_sin_plaza_df)} (ver reportes/continuidad_sin_plaza.csv).")

    # ---------- golden set ----------
    revision_df = pd.DataFrame(rep.revision) if rep.revision else pd.DataFrame(
        columns=["codigo", "nombre", "estado", "motivo"])
    backlog_df = pd.DataFrame(rep.backlog) if rep.backlog else pd.DataFrame(
        columns=["codigo", "nombre", "rol_principal", "familia", "seniority", "motivo"])
    continuidad_ambigua_df = pd.DataFrame(rep.continuidad_ambigua)
    resumen = {
        "generado": datetime.now(timezone.utc).isoformat(),
        "parametros": {
            "CAPACIDAD_UNIFORME": C.CAPACIDAD_UNIFORME,
            "DOMINIOS_SELECCIONADOS": sorted(C.DOMINIOS_SELECCIONADOS),
            "SKILL_MIN_POR_SENIORITY": C.SKILL_MIN_POR_SENIORITY,
        },
        "conteos": {
            "personas": int(len(personas)),
            "slots": int(len(slots)),
            "candidatos": int(len(candidatos)),
            "personas_revision": int(len(revision_df)),
            "backlog": int(len(backlog_df)),
            "continuidad_ambigua": int(len(continuidad_ambigua_df)),
            "continuidad_sin_plaza": int(len(cont_sin_plaza_df)),
        },
        "prefiltrado": {k: v for k, v in pref.items()
                        if k not in ("candidatos_por_slot", "causa_por_slot",
                                     "slots_sin_candidato")},
        "cobertura": res_cob,
    }

    escribir_golden_set(
        C.OUT_DIR, personas, slots, candidatos_df, cob, resumen, revision_df,
        rep.dump(), cont_sin_plaza_df, backlog_df, continuidad_ambigua_df)
    print(f"\n[OK] Golden set -> {C.OUT_DIR}")
    print("     modelo/   (entrada de los modelos):  personas.csv · slots.csv · candidatos.csv")
    print("     reportes/ (auditoría):               CONTEXTO_MODELO.md · cobertura.csv ·")
    print("                                          resumen.json · revision_personas.csv ·")
    print("                                          backlog.csv · continuidad_ambigua.csv ·")
    print("                                          reporte_normalizacion.txt")
    linea()


if __name__ == "__main__":
    main()
