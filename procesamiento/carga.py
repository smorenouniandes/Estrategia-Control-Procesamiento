"""Capa 1 · Carga y normalización.

Produce `personas` (pool = staff Q4 ⨝ skills de DATA1) y `slots` (demanda DATA2),
según §2 del proceso estándar. Toda transformación se acumula en un reporte.
"""
from __future__ import annotations
import re
from dataclasses import dataclass, field
import pandas as pd

from . import config as C
from .tiempo import trimestres_2027_de, parse_trimestre, parse_fecha, Q1_2027


# =========================================================================
# Reporte de normalización
# =========================================================================
@dataclass
class Reporte:
    notas: list[str] = field(default_factory=list)
    revision: list[dict] = field(default_factory=list)   # personas excluidas/BACKLOG

    def add(self, msg: str):
        self.notas.append(msg)

    def excluir(self, codigo, nombre, motivo, estado="EXCLUIDA"):
        self.revision.append({"codigo": codigo, "nombre": nombre,
                              "estado": estado, "motivo": motivo})

    def dump(self) -> str:
        return "\n".join(f"  - {n}" for n in self.notas)


# =========================================================================
# Normalizadores atómicos
# =========================================================================
def _parse_skill(valor) -> int:
    if pd.isna(valor):
        return 0
    if isinstance(valor, (int, float)):
        v = int(valor)
        return v if C.SKILL_MIN <= v <= C.SKILL_MAX else 0
    s = str(valor).strip().lower()
    return C.SKILL_LABEL_TO_INT.get(s, 0)


def _norm_seniority(valor) -> str:
    if pd.isna(valor):
        return C.SENIORITY_DESCONOCIDO
    s = str(valor).strip().lower()
    return C.SENIORITY_VALIDOS.get(s, C.SENIORITY_DESCONOCIDO)


def familia_persona(rol) -> str | None:
    """Familia ÚNICA que cubre la persona (LT/DEV/QA). None si no mapea.

    No se infiere LT por seniority. Un rol que ya venga normalizado a LT/DEV/QA
    se respeta tal cual.
    """
    if pd.isna(rol):
        return None
    s = str(rol).strip().lower()
    if s == "" or s.startswith(C.ROL_PERSONA_BASURA):
        return None
    if s.upper() in C.FAMILIAS_VALIDAS:          # rol ya normalizado
        return s.upper()
    for prefijo, fam in C.ROL_PERSONA_A_FAMILIA:
        if s.startswith(prefijo):
            return fam
    return None  # rol fuera de LT/DEV/QA -> se reporta, no se asume


# =========================================================================
# 1a. Skills (DATA1) como tabla de consulta por Código
# =========================================================================
def cargar_skills(rep: Reporte) -> pd.DataFrame:
    # Cabecera en la 1ª fila (0-indexado); datos desde la 2ª.
    # Columnas 0..5 = identidad (Código, Nombre, Tipo, Empresa, Rol, Nivel);
    # 6.. = skills. Se toman como skill las columnas con nombre de texto cuyo
    # contenido sea la escala 0-4, hasta la 1ª columna no-skill de la cola.
    raw = pd.read_excel(C.DATA1_PATH, sheet_name="Hoja 1", header=None)
    nombres = raw.iloc[0].tolist()
    data = raw.iloc[1:].reset_index(drop=True)
    data.columns = nombres

    id_cols = nombres[:6]
    # columnas de skill: desde la 6 en adelante, con nombre de texto; se cortan
    # al topar las columnas de resumen de la cola ('Códigos ...', 'Resumen ...').
    skill_cols = []
    for i, c in enumerate(nombres):
        if i < 6 or not isinstance(c, str):
            continue
        cl = c.strip().lower()
        if cl.startswith(("códigos", "codigos", "resumen")):
            break
        skill_cols.append(c)

    df = pd.DataFrame()
    df["codigo"] = data[id_cols[0]].astype("string").str.strip()
    df["nombre"] = data[id_cols[1]].astype("string").str.strip()
    df["tipo_recurso_d1"] = data[id_cols[2]].astype("string").str.strip()
    df["rol_principal"] = data[id_cols[4]]
    df["seniority"] = data[id_cols[5]].map(_norm_seniority)
    df["familia"] = df["rol_principal"].map(familia_persona)

    skill_matrix = {c: data[c].map(_parse_skill).values for c in skill_cols}
    skills_df = pd.DataFrame(skill_matrix, index=df.index)

    n0 = len(df)
    dup = df["codigo"].duplicated(keep="first")
    df = df[~dup].reset_index(drop=True)
    skills_df = skills_df.loc[~dup.values].reset_index(drop=True)
    rep.add(f"Skills (DATA1): {n0} filas; {int(dup.sum())} códigos duplicados "
            f"eliminados -> {len(df)} perfiles únicos.")

    df.attrs["skill_cols"] = skill_cols
    return df.join(skills_df.add_prefix("skill::"))


# =========================================================================
# 1a. Staff Q4 (DATA3) = POOL
# =========================================================================
def _libre_por_hoja(df, modo, col) -> pd.Series:
    val = pd.to_numeric(df[col], errors="coerce").fillna(0.0)
    tmp = pd.DataFrame({"cod": df["_cod"], "val": val})
    if modo == "compromiso":
        comprometido = tmp.groupby("cod")["val"].sum()
        return (1.0 - comprometido).clip(lower=0.0, upper=1.0)
    return tmp.groupby("cod")["val"].min().clip(lower=0.0, upper=1.0)


def _sda_de_fila(r, m) -> str | None:
    """Código SDATOOL de una fila del staff. Prefiere la columna limpia 'SDATOOL';
    si falta, lo extrae de 'SDATOOL - Proyecto'."""
    val = r.get(m["sda"])
    if pd.notna(val):
        mt = re.search(r"(?i)\b(SDATOOL-\d+)\b", str(val))
        if mt:
            return mt.group(1).upper()
    proj = str(r.get(m["proyecto"], ""))
    mt = re.search(r"(?i)\b(SDATOOL-\d+)\b", proj)
    return mt.group(1).upper() if mt else None


def _sdas_dedicacion_y_release(rep: Reporte) -> tuple[dict, dict]:
    """(dedicación por SDA y por código, release_date por código).

    Devuelve {codigo: {sda: dedicacion_total}} con TODAS las SDA de la persona
    (consolidando filas repetidas). NO decide aún fuerte/débil: la selección de
    continuidad se hace en resolver_continuidad(), que primero filtra por la
    demanda (Opción A) y luego aplica el umbral sobre lo que queda.
    release_date = mayor fecha fin entre TODAS las filas de la persona.
    """
    m = C.STAFF_COLS
    raw = pd.read_excel(C.DATA3_PATH, sheet_name=C.STAFF_HOJA, header=None)
    hdr = raw.iloc[0].tolist()
    df = raw.iloc[1:].copy(); df.columns = hdr
    df = df[df[m["codigo"]].notna()]

    por_sda: dict[str, dict[str, float]] = {}
    release: dict[str, object] = {}
    for _, r in df.iterrows():
        cod = str(r[m["codigo"]]).strip()
        ded = pd.to_numeric(r.get(m["capacidad"][1]), errors="coerce")
        ded = float(ded) if pd.notna(ded) else 0.0
        fin_ord = parse_trimestre(r.get(m["fecha_fin"]))
        fin_date = parse_fecha(r.get(m["fecha_fin"]), fin_trimestre=True)
        if fin_date is not None:
            prev = release.get(cod)
            if prev is None or fin_date > prev:
                release[cod] = fin_date
        vigente = (not C.EXIGIR_SDA_VIGENTE_2027) or (
            fin_ord is not None and fin_ord >= Q1_2027)
        if vigente:
            sda = _sda_de_fila(r, m)
            if sda:
                d = por_sda.setdefault(cod, {})
                d[sda] = d.get(sda, 0.0) + ded

    n_con = len(por_sda)
    rep.add(f"Continuidad: {n_con} personas con >=1 SDA registrada.")
    return por_sda, release


def cargar_staff(rep: Reporte) -> pd.DataFrame:
    m = C.STAFF_COLS
    raw = pd.read_excel(C.DATA3_PATH, sheet_name=C.STAFF_HOJA, header=None)
    hdr = raw.iloc[0].tolist()
    df = raw.iloc[1:].copy(); df.columns = hdr
    df = df[df[m["codigo"]].notna()].copy()
    df["_cod"] = df[m["codigo"]].astype(str).str.strip()

    modo, col = m["capacidad"]
    libre = _libre_por_hoja(df, modo, col)
    val = pd.to_numeric(df[col], errors="coerce").fillna(0.0)
    tmp = pd.DataFrame({
        "cod": df["_cod"].values,
        "direccion": df[m["direccion"]].astype(str).str.strip().values,
        "empresa": df[m["empresa"]].astype(str).str.strip().values,
        "interno": df[m["interno"]].astype(str).str.strip().values,
        "rol": df[m["rol"]].astype(str).str.strip().values,
        "dominio": df[m["dominio"]].astype(str).str.strip().str.upper().values,
        "peso": val.values,
    })
    attrs_final = tmp.groupby("cod").agg(
        empresa=("empresa", "first"), interno=("interno", "first"),
        rol=("rol", "first"), dominio=("dominio", "first"))
    libre_final = libre
    # dirección = aquella donde la persona concentra más dedicación
    pesos_g = tmp.groupby(["cod", "direccion"])["peso"].sum().reset_index()
    idx = pesos_g.groupby("cod")["peso"].idxmax()
    dir_final = pesos_g.loc[idx].set_index("cod")["direccion"]
    rep.add(f"[DATA3] filas={len(df)} personas={df['_cod'].nunique()} modo='{modo}'.")

    pool = pd.DataFrame({"codigo": libre_final.index})
    pool["capacidad_libre"] = pool["codigo"].map(libre_final)
    pool["direccion"] = pool["codigo"].map(dir_final)
    pool["empresa"] = pool["codigo"].map(attrs_final["empresa"])
    pool["rol_staff"] = pool["codigo"].map(attrs_final["rol"])
    tipo = pool["codigo"].map(attrs_final["interno"]).str.lower()
    pool["es_interno"] = tipo == C.STAFF_INTERNO_VALOR

    # --- dominio REAL de la oferta (staff), validado contra DOMINIOS_VALIDOS ---
    pool["dominio"] = pool["codigo"].map(attrs_final["dominio"]).fillna("")
    presentes = sorted(d for d in pool["dominio"].unique() if d)
    rep.add(f"Dominio(s) reales en el staff: {presentes or ['(vacío)']}.")
    fuera = [d for d in presentes if d not in C.DOMINIOS_VALIDOS]
    if fuera:
        raise ValueError(
            f"El staff trae dominios {fuera} que no están en DOMINIOS_VALIDOS "
            f"{sorted(C.DOMINIOS_VALIDOS)}. Añádelos a DOMINIOS_VALIDOS o corrige "
            f"la data de origen.")
    sin_dom = int((pool["dominio"] == "").sum())
    if sin_dom:
        rep.add(f"[dominio] {sin_dom} personas sin dominio en el staff "
                f"(no coincidirán; se reportarán en el prefiltrado).")

    ded_por_sda, release = _sdas_dedicacion_y_release(rep)
    # dedicación por SDA (dict) y conjunto crudo de SDA de la persona
    pool["ded_por_sda"] = pool["codigo"].map(lambda c: ded_por_sda.get(c, {}))
    pool["sdas_vigentes_2027"] = pool["ded_por_sda"].map(
        lambda d: frozenset(d.keys()))
    pool["release_date"] = pool["codigo"].map(lambda c: release.get(c))

    if C.CAPACIDAD_UNIFORME:
        pool["capacidad_libre"] = 1.0
        rep.add("[CAPACIDAD_UNIFORME] capacidad real ignorada; todas al 100%.")

    rep.add(f"Pool staff Q4: {len(pool)} personas únicas.")
    rep.add(f"Interno/externo: "
            f"{pool['es_interno'].map({True:'int',False:'ext'}).value_counts().to_dict()}.")
    return pool


# =========================================================================
# 1a. Construir el pool (staff ⨝ skills) con validación cruzada int/ext
# =========================================================================
def construir_pool(staff: pd.DataFrame, skills: pd.DataFrame,
                   rep: Reporte) -> pd.DataFrame:
    pool = staff.merge(skills, on="codigo", how="left", suffixes=("", "_d1"))

    # staff sin perfil en DATA1 -> excluir (no hay skills -> inservible)
    sin_skills = pool["seniority"].isna()
    for _, r in pool[sin_skills].iterrows():
        rep.excluir(r["codigo"], r.get("nombre"), "Sin perfil de skills en DATA1")
    if int(sin_skills.sum()):
        rep.add(f"Excluidas {int(sin_skills.sum())} personas del staff sin skills "
                f"en DATA1.")
        pool = pool[~sin_skills].reset_index(drop=True)

    # validación cruzada int/ext (staff = autoritativo; se reporta discrepancia)
    d1 = pool["tipo_recurso_d1"].astype("string").str.strip().str.lower()
    d1_interno = d1.eq("interno")
    discrepa = pool["tipo_recurso_d1"].notna() & (d1_interno != pool["es_interno"])
    if int(discrepa.sum()):
        rep.add(f"[int/ext] {int(discrepa.sum())} discrepancias staff vs DATA1 "
                f"(prevalece staff Q4).")

    # sin familia LT/DEV/QA -> no asignable. Se REPORTA con el rol crudo para que
    # se corrija en origen; no se descarta en silencio.
    sin_fam = pool["familia"].isna()
    for _, r in pool[sin_fam].iterrows():
        rep.excluir(r["codigo"], r.get("nombre"),
                    f"Rol fuera de LT/DEV/QA: '{r.get('rol_principal')}'",
                    estado="EXCLUIDA")
    if int(sin_fam.sum()):
        rep.add(f"Excluidas {int(sin_fam.sum())} personas con rol fuera de "
                f"LT/DEV/QA (ver revision_personas.csv).")
        pool = pool[~sin_fam].reset_index(drop=True)

    rep.add(f"Pool final (staff ⨝ skills, familia LT/DEV/QA): {len(pool)}.")
    rep.add(f"Familias del pool: {pool['familia'].value_counts().to_dict()}.")
    # 'estado' y 'sdas_continuidad' se fijan en resolver_continuidad(), que cruza
    # las SDA de la persona con las SDA realmente presentes en la demanda.
    return pool


# =========================================================================
# 1c. Continuidad efectiva (cruza SDA de personas con la demanda)
# =========================================================================
def resolver_continuidad(personas: pd.DataFrame, slots: pd.DataFrame,
                         rep: Reporte) -> pd.DataFrame:
    """Fija 'sdas_continuidad' y 'estado' por persona según la demanda.

    Opción A (C.CONTINUIDAD_SOLO_SI_HAY_DEMANDA): una SDA de la persona solo
    cuenta si existe en algún grupo de mesa de la demanda. Si tras el filtro no
    le queda ninguna SDA, la persona se libera (CANDIDATO). Estado:
      0 SDA efectivas -> CANDIDATO
      1 SDA efectiva  -> CONTINUIDAD_FIJO
     >=2 SDA efectivas-> CONTINUIDAD_FLEX
    """
    # SDA presentes en la demanda (unión de todos los grupos = SDA de cada slot)
    sda_en_demanda = set()
    for g in slots["sdas_grupo"]:
        sda_en_demanda |= set(g) if isinstance(g, (set, frozenset, list, tuple)) else set()

    def _continuidad(ded_por_sda):
        """Opción A: 1) quedarse con las SDA de la persona que SÍ están en la
        demanda; 2) sobre esas, aplicar fuerte/débil.
          - 0 presentes          -> sin continuidad.
          - >=1 fuerte (>=umbral) -> todas las fuertes presentes.
          - 0 fuertes             -> la presente de mayor dedicación.
        """
        d = dict(ded_por_sda) if isinstance(ded_por_sda, dict) else {}
        if C.CONTINUIDAD_SOLO_SI_HAY_DEMANDA:
            d = {s: v for s, v in d.items() if s in sda_en_demanda}
        if not d:
            return frozenset()
        fuertes = {s for s, v in d.items() if v >= C.UMBRAL_SDA_FUERTE}
        if fuertes:
            return frozenset(fuertes)
        mayor = max(d.items(), key=lambda kv: kv[1])[0]
        return frozenset({mayor})

    personas = personas.copy()
    personas["sdas_continuidad"] = personas["ded_por_sda"].map(_continuidad)

    def _estado(sdas):
        n = len(sdas)
        if n == 0:
            return "CANDIDATO"
        return "CONTINUIDAD_FIJO" if n == 1 else "CONTINUIDAD_FLEX"
    personas["estado"] = personas["sdas_continuidad"].map(_estado)

    liberadas = int((personas["sdas_vigentes_2027"].map(len) > 0).sum()
                    - (personas["sdas_continuidad"].map(len) > 0).sum())
    rep.add(f"Continuidad efectiva (SDA presentes en demanda): "
            f"{len(sda_en_demanda)} SDA en la demanda.")
    if liberadas:
        rep.add(f"[continuidad] {liberadas} personas liberadas a CANDIDATO: "
                f"ninguna de sus SDA está en la demanda.")
    rep.add(f"Estado continuidad: {personas['estado'].value_counts().to_dict()}.")
    # 'ded_por_sda' es auxiliar (dict por fila); no va al golden set.
    personas = personas.drop(columns=["ded_por_sda"])
    return personas


# =========================================================================
# 1b. Demanda / slots (DATA2)
# =========================================================================
def _leer_hoja_demanda(dominio: str, rep: Reporte) -> pd.DataFrame:
    """Lee una hoja de DATA2 (un dominio). Columnas por NOMBRE; dominio = hoja."""
    m = C.DEMANDA_COLS
    raw = pd.read_excel(C.DATA2_PATH, sheet_name=dominio, header=None)
    hdr = raw.iloc[C.DEMANDA_HEADER_FILA].tolist()
    d2 = raw.iloc[C.DEMANDA_HEADER_FILA + 1:].reset_index(drop=True)
    d2.columns = hdr

    faltan = [v for v in m.values() if v not in d2.columns]
    if faltan:
        raise ValueError(f"[DATA2/{dominio}] faltan columnas esperadas: {faltan}.")

    # arrastrar atributos de proyecto que vienen combinados en celdas
    for c in (m["mesa"], m["fabrica"], m["sda"], m["proyecto"],
              m["fecha_inicio"], m["fecha_fin"], m["direccion"], m["estado"]):
        d2[c] = d2[c].ffill()
    d2 = d2[d2[m["rol"]].notna()].reset_index(drop=True)

    base = pd.DataFrame()
    base["mesa"] = d2[m["mesa"]].astype("string").str.strip()
    base["direccion"] = d2[m["direccion"]].astype("string").str.strip()
    base["fabrica"] = d2[m["fabrica"]].astype("string").str.strip()
    base["proyecto"] = d2[m["proyecto"]].astype("string").str.strip()
    base["rol_slot"] = d2[m["rol"]].astype("string").str.strip()
    base["seniority_req"] = d2[m["seniority"]].astype("string").str.strip()
    base["equipo"] = (base["mesa"].fillna("?") + " | " + base["direccion"].fillna("?")
                      + " | " + base["fabrica"].fillna("?"))

    est = d2[m["estado"]].astype("string").str.strip()
    base["estado"] = est.where(est.isin(["Stock", "Flow"]), other="Flow")
    sda = d2[m["sda"]].astype("string").str.strip().str.upper()
    # SDA válida = 'SDATOOL-<número>'. 'SDATOOL-TBD' o vacía NO son válidas:
    # esos slots no forman grupo de continuidad (nadie se ata a ellos).
    valida = sda.str.match(r"(?i)^SDATOOL-\d+$", na=False)
    base["sda"] = sda.where(valida, other=pd.NA)

    base["fecha_inicio_orig"] = d2[m["fecha_inicio"]].astype("string").str.strip()
    base["fecha_fin_orig"] = d2[m["fecha_fin"]].astype("string").str.strip()
    base["trimestres"] = [trimestres_2027_de(i, f)
                          for i, f in zip(base["fecha_inicio_orig"],
                                          base["fecha_fin_orig"])]
    base["familia"] = base["rol_slot"].str.lower().map(C.ROL_SLOT_A_FAMILIA)

    # dominio = NOMBRE de la hoja (criterio uniforme; ignora columna 'Dominio')
    base["dominio"] = dominio

    base["_internal"] = pd.to_numeric(d2[m["internal"]], errors="coerce").fillna(0)
    base["_external"] = pd.to_numeric(d2[m["external"]], errors="coerce").fillna(0)

    # skills obligatorias (técnicas + funcionales); se excluyen las 'sugerida'
    hab_cols = [c for c in d2.columns if isinstance(c, str)
                and c.strip().startswith(C.DEMANDA_SKILL_PREFIJOS)]

    def _skills_slot(row):
        return [str(row[c]).strip() for c in hab_cols
                if pd.notna(row[c]) and isinstance(row[c], str) and row[c].strip()]
    base["skills_obligatorias"] = d2.apply(_skills_slot, axis=1)

    rep.add(f"[DATA2/{dominio}] filas={len(base)}  hab_cols={len(hab_cols)}.")
    base.attrs["hab_cols"] = hab_cols
    return base


def cargar_slots(rep: Reporte) -> pd.DataFrame:
    # una hoja por dominio; el dominio es el nombre de la hoja
    xl = pd.ExcelFile(C.DATA2_PATH)
    hojas_dom = [h for h in xl.sheet_names if h.strip().upper() in C.DOMINIOS_VALIDOS]
    if not hojas_dom:
        raise ValueError(
            f"DATA2 no tiene hojas de dominio. Hojas={xl.sheet_names}; "
            f"esperadas (DOMINIOS_VALIDOS)={sorted(C.DOMINIOS_VALIDOS)}.")
    rep.add(f"Demanda: hojas de dominio leídas = {hojas_dom}.")

    partes = [_leer_hoja_demanda(h.strip().upper(), rep) for h in hojas_dom]
    base = pd.concat(partes, ignore_index=True)
    hab_cols = sorted({c for p in partes for c in p.attrs.get("hab_cols", [])})

    # --- grupo de continuidad = EQUIPO (Mesa, Dirección, Foco) ---
    # La SDA pertenece al EQUIPO completo, no al cargo de la fila. El equipo se
    # identifica por (dominio, Mesa, Dirección, Foco): TODOS los slots de un mismo
    # equipo comparten el conjunto de TODAS las SDA válidas de ese equipo, sin
    # importar el rol. Así una persona con continuidad en una SDA del equipo puede
    # cubrir cualquier rol de ese equipo (LT/DEV/QA), no solo la fila que trajo su
    # SDA. Las SDA no válidas (vacía, SDATOOL-TBD, 'FVAL …') no entran al grupo.
    # Un equipo sin ninguna SDA válida tiene 'sdas_grupo' vacío: nadie se ata a él
    # por continuidad, pero sigue siendo cubrible por candidatos normales. El
    # dominio forma parte de la clave para no mezclar equipos homónimos entre ENG
    # y GRM (la SDA tampoco se comparte entre dominios).
    clave_equipo = ["dominio", "mesa", "direccion", "fabrica"]
    sdas_por_equipo = (
        base.loc[base["sda"].notna()]
        .groupby(clave_equipo)["sda"]
        .apply(lambda s: frozenset(s.dropna()))
        .to_dict())

    def _grupo_de(row):
        return sdas_por_equipo.get(
            tuple(row[k] for k in clave_equipo), frozenset())
    base["sdas_grupo"] = base.apply(_grupo_de, axis=1)
    # clave legible del equipo para auditoría (dominio + Mesa + Dirección + Foco)
    base["grupo_mesa_foco"] = base.apply(
        lambda r: f"{r['dominio']} || {r['mesa']} || {r['direccion']} || {r['fabrica']}",
        axis=1)

    # expansión a plazas de 1 FTE (una por unidad Internal/External)
    filas = []
    sid = 0
    for _, row in base.iterrows():
        n_int = int(row["_internal"])
        n_ext = int(row["_external"])
        for requiere_interno, n in ((True, n_int), (False, n_ext)):
            for _ in range(max(0, n)):
                r = row.to_dict()
                r.pop("_internal", None); r.pop("_external", None)
                r["slot_id"] = f"S{sid:04d}"
                r["requiere_interno"] = requiere_interno
                filas.append(r)
                sid += 1
    slots = pd.DataFrame(filas)

    n_fam_na = int(slots["familia"].isna().sum()) if len(slots) else 0
    if len(slots):
        rep.add(f"Demanda por dominio: "
                f"{slots['dominio'].value_counts().to_dict()}.")
    rep.add(f"Demanda: {len(base)} filas -> {len(slots)} plazas (1 FTE c/u).")
    rep.add(f"Equipos (Mesa,Dir,Fábrica): {slots['equipo'].nunique() if len(slots) else 0}.")
    rep.add(f"Familias de slot: "
            f"{slots['familia'].value_counts(dropna=False).to_dict() if len(slots) else {}}"
            + (f" | AVISO {n_fam_na} sin familia" if n_fam_na else ""))
    if len(slots):
        rep.add(f"Requieren interno: {int(slots['requiere_interno'].sum())}; "
                f"externo: {int((~slots['requiere_interno']).sum())}.")

    slots.attrs["hab_cols"] = hab_cols
    # 'sdas_grupo' (SDA del equipo Mesa+Dirección+Foco) viaja en cada plaza desde
    # 'base' y es la base de la continuidad en el prefiltrado.
    return slots
