"""Capa 1 · Carga y normalización.

Produce `personas` (pool = staff Q4 ⨝ skills de DATA1) y `slots` (demanda DATA2),
según §2 del proceso estándar. Toda transformación se acumula en un reporte.
"""
from __future__ import annotations
import re
import unicodedata
import zipfile
from dataclasses import dataclass, field
import pandas as pd

from . import config as C
from .equipos import equipo_id, nombre_equipo
from .tiempo import trimestres_2027_de, parse_trimestre, parse_fecha, Q1_2027


# =========================================================================
# Reporte de normalización
# =========================================================================
@dataclass
class Reporte:
    notas: list[str] = field(default_factory=list)
    revision: list[dict] = field(default_factory=list)   # personas excluidas
    backlog: list[dict] = field(default_factory=list)
    continuidad_ambigua: list[dict] = field(default_factory=list)
    codigos_staff_q4: set[str] = field(default_factory=set)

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
    libro = pd.ExcelFile(C.DATA1_PATH)
    preferidas = ["Matriz Skills", "Hoja 1"]
    hojas = [hoja for hoja in preferidas if hoja in libro.sheet_names]
    hojas += [hoja for hoja in libro.sheet_names if hoja not in hojas]
    columnas_requeridas = {"codigo", "nombre", "rol principal", "nivel del rol actual"}
    hoja_data = None
    fila_header = None
    raw = None

    def clave(valor) -> str:
        if valor is None or pd.isna(valor):
            return ""
        texto = unicodedata.normalize("NFKD", str(valor))
        texto = "".join(c for c in texto if not unicodedata.combining(c))
        return re.sub(r"\s+", " ", texto).strip().casefold()

    for hoja in hojas:
        candidato = pd.read_excel(C.DATA1_PATH, sheet_name=hoja, header=None)
        for indice, fila in candidato.iterrows():
            encabezados = {clave(valor) for valor in fila.values if pd.notna(valor)}
            if columnas_requeridas.issubset(encabezados):
                raw = candidato
                hoja_data = hoja
                fila_header = indice
                break
        if raw is not None:
            break

    if raw is None or fila_header is None:
        raise ValueError(
            "DATA1 no tiene una hoja con encabezados Código, Nombre, Rol Principal "
            "y Nivel del Rol Actual."
        )

    nombres = raw.iloc[fila_header].tolist()
    data = raw.iloc[fila_header + 1:].reset_index(drop=True)
    data.columns = nombres

    id_cols = nombres[:6]
    # columnas de skill: desde la 6 en adelante, con nombre de texto; se cortan
    # al topar las columnas de resumen de la cola ('Códigos ...', 'Resumen ...').
    skill_cols = []
    for i, c in enumerate(nombres):
        if 6 <= i <= 158 and isinstance(c, str):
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
    rep.add(f"Skills (DATA1, hoja '{hoja_data}'): {n0} filas; "
            f"{int(dup.sum())} códigos duplicados "
            f"eliminados -> {len(df)} perfiles únicos.")

    df.attrs["skill_cols"] = skill_cols
    return df.join(skills_df.add_prefix("skill::"))


# =========================================================================
# 1a. Staff Q4 (DATA3) = POOL
# =========================================================================
def _libre_por_hoja(df, modo, col) -> pd.Series:
    val = df[col].map(_dedicacion_a_fraccion)
    tmp = pd.DataFrame({"cod": df["_cod"], "val": val})
    if modo == "compromiso":
        comprometido = tmp.groupby("cod")["val"].sum()
        return (1.0 - comprometido).clip(lower=0.0, upper=1.0)
    return tmp.groupby("cod")["val"].min().clip(lower=0.0, upper=1.0)


def _valor_texto(valor) -> str:
    """Convierte un valor escalar de Excel a texto limpio para el Golden Set."""
    if valor is None or pd.isna(valor):
        return ""
    if hasattr(valor, "isoformat"):
        return valor.isoformat()
    texto = str(valor).strip()
    return "" if texto.casefold() in {"nan", "<na>", "none"} else texto


def _dedicacion_a_fraccion(valor) -> float:
    """Convierte dedicaciones decimales o porcentuales a una fracción 0–1."""
    if pd.isna(valor):
        return 0.0
    texto = str(valor).strip().replace(",", ".")
    porcentaje = texto.endswith("%")
    if porcentaje:
        texto = texto[:-1].strip()
    try:
        numero = float(texto)
    except ValueError:
        return 0.0
    if porcentaje or numero > 1:
        numero /= 100.0
    return min(1.0, max(0.0, numero))


def _leer_staff() -> pd.DataFrame:
    """Lee DATA3 como Excel o CSV, aunque el CSV tenga extensión .xlsx."""
    if zipfile.is_zipfile(C.DATA3_PATH):
        raw = pd.read_excel(
            C.DATA3_PATH, sheet_name=C.STAFF_HOJA, header=None, dtype=object
        )
        columnas = ["" if pd.isna(v) else str(v).strip() for v in raw.iloc[0]]
        df = raw.iloc[1:].copy()
        df.columns = columnas
    else:
        df = pd.read_csv(
            C.DATA3_PATH, header=0, dtype=object, encoding="utf-8-sig"
        )
        df.columns = ["" if pd.isna(v) else str(v).strip() for v in df.columns]
    return df


def _filtrar_staff_por_dominio(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, int]]:
    """Conserva las filas de DATA3 de los dominios elegidos para la corrida."""
    dominios = (
        df[C.STAFF_COLS["dominio"]].fillna("").astype(str).str.strip().str.upper()
    )
    seleccion = dominios.isin(C.DOMINIOS_SELECCIONADOS)
    omitidos = dominios.loc[~seleccion].replace("", "(sin dominio)").value_counts()
    conteo_omitidos = {
        str(dominio): int(cantidad) for dominio, cantidad in omitidos.items()
    }
    return df.loc[seleccion].copy(), conteo_omitidos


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


def _sdas_y_release(rep: Reporte) -> tuple[dict, dict]:
    """Devuelve las SDA vigentes por código y la última fecha fin por persona."""
    m = C.STAFF_COLS
    df = _leer_staff()
    if not zipfile.is_zipfile(C.DATA3_PATH):
        rep.add(
            "DATA3 no es un libro Excel pese a la extensión del archivo; "
            "se leyó como CSV UTF-8 separado por comas."
        )
    columnas_requeridas = {
        m["codigo"], m["direccion"], m["empresa"], m["interno"], m["rol"],
        m["dominio"], m["capacidad"][1], m["fecha_fin"], m["proyecto"],
    }
    faltantes = sorted(columnas_requeridas - set(df.columns))
    if faltantes:
        raise ValueError(f"DATA3 no contiene columnas requeridas: {faltantes}.")
    df = df[df[m["codigo"]].notna()]
    df, _ = _filtrar_staff_por_dominio(df)

    por_persona: dict[str, set[str]] = {}
    release: dict[str, object] = {}
    for _, r in df.iterrows():
        cod = str(r[m["codigo"]]).strip()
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
                por_persona.setdefault(cod, set()).add(sda)

    n_con = len(por_persona)
    rep.add(f"Continuidad: {n_con} personas con >=1 SDA registrada.")
    return {cod: frozenset(sdas) for cod, sdas in por_persona.items()}, release


def cargar_staff(rep: Reporte) -> pd.DataFrame:
    m = C.STAFF_COLS
    df = _leer_staff()
    columnas_requeridas = {
        m["codigo"], m["direccion"], m["empresa"], m["interno"], m["rol"],
        m["dominio"], m["capacidad"][1], m["fecha_fin"], m["proyecto"],
    }
    faltantes = sorted(columnas_requeridas - set(df.columns))
    if faltantes:
        raise ValueError(f"DATA3 no contiene columnas requeridas: {faltantes}.")
    df = df[df[m["codigo"]].notna()].copy()
    rep.codigos_staff_q4 = set(df[m["codigo"]].astype(str).str.strip())
    df, omitidos = _filtrar_staff_por_dominio(df)
    if df.empty:
        raise ValueError(
            "DATA3 no tiene personas en los dominios seleccionados "
            f"{sorted(C.DOMINIOS_SELECCIONADOS)}."
        )
    rep.add(
        f"[dominio] DATA3 conserva {len(df)} filas para "
        f"{sorted(C.DOMINIOS_SELECCIONADOS)}; filas de otros dominios omitidas: "
        f"{omitidos or '(ninguna)'}."
    )
    df["_cod"] = df[m["codigo"]].astype(str).str.strip()

    asignaciones_staff = {}
    for _, fila in df.iterrows():
        codigo = str(fila[m["codigo"]]).strip()
        mesa = fila.get(m.get("mesa_actual", ""))
        fabrica = fila.get(m.get("fabrica_actual", ""))
        direccion = fila.get(m["direccion"])
        equipo = nombre_equipo(mesa, direccion, fabrica)
        asignacion = {
            "sda": _sda_de_fila(fila, m) or "",
            "proyecto": _valor_texto(fila.get(m.get("proyecto_actual", ""))),
            "equipo": equipo,
            "mesa": _valor_texto(mesa),
            "direccion": _valor_texto(direccion),
            "fabrica": _valor_texto(fabrica),
            "dominio": _valor_texto(fila.get(m["dominio"])).upper(),
            "dedicacion": _dedicacion_a_fraccion(fila.get(m["capacidad"][1])),
            "fecha_inicio": _valor_texto(fila.get("Fecha Inicio")),
            "fecha_fin_actual": _valor_texto(fila.get(m["fecha_fin"])),
            "es_interno": str(fila.get(m["interno"], "")).strip().casefold()
            == C.STAFF_INTERNO_VALOR,
        }
        asignaciones_staff.setdefault(codigo, []).append(asignacion)

    modo, col = m["capacidad"]
    libre = _libre_por_hoja(df, modo, col)
    val = df[col].map(_dedicacion_a_fraccion)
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
    pool["staffing_assignments"] = pool["codigo"].map(
        lambda c: asignaciones_staff.get(c, []))
    tipo = pool["codigo"].map(attrs_final["interno"]).str.lower()
    pool["es_interno"] = tipo == C.STAFF_INTERNO_VALOR

    # --- dominio de la oferta, limitado a los dominios seleccionados ---
    pool["dominio"] = pool["codigo"].map(attrs_final["dominio"]).fillna("")
    presentes = sorted(d for d in pool["dominio"].unique() if d)
    rep.add(f"Dominio(s) reales en el staff: {presentes or ['(vacío)']}.")
    sin_dom = int((pool["dominio"] == "").sum())
    if sin_dom:
        rep.add(f"[dominio] {sin_dom} personas sin dominio en el staff "
                f"(no coincidirán; se reportarán en el prefiltrado).")

    sdas_por_persona, release = _sdas_y_release(rep)
    pool["sdas_vigentes_2027"] = pool["codigo"].map(
        lambda c: sdas_por_persona.get(c, frozenset()))
    pool["release_date"] = pool["codigo"].map(lambda c: release.get(c))

    if C.CAPACIDAD_UNIFORME:
        pool["capacidad_libre"] = 1.0
        rep.add("[CAPACIDAD_UNIFORME] capacidad real ignorada; todas al 100%.")

    rep.add(f"Pool staff Q4: {len(pool)} personas únicas.")
    rep.add(f"Interno/externo: "
            f"{pool['es_interno'].map({True:'int',False:'ext'}).value_counts().to_dict()}.")
    return pool


# =========================================================================
# 1a. Construir el pool (staff ⨝ skills) con validación cruzada de rol
# =========================================================================
def construir_pool(staff: pd.DataFrame, skills: pd.DataFrame,
                   rep: Reporte) -> pd.DataFrame:
    codigos_skills = set(skills["codigo"].dropna().astype(str).str.strip())
    solo_skills = sorted(codigos_skills - rep.codigos_staff_q4)
    backlog = skills[skills["codigo"].astype(str).str.strip().isin(solo_skills)]
    rep.backlog = [
        {
            "codigo": str(fila["codigo"]).strip(),
            "nombre": _valor_texto(fila.get("nombre")),
            "rol_principal": _valor_texto(fila.get("rol_principal")),
            "familia": _valor_texto(fila.get("familia")),
            "seniority": _valor_texto(fila.get("seniority")),
            "motivo": "Está en Matriz de Skills y no figura en Staffing Q4.",
        }
        for _, fila in backlog.iterrows()
    ]
    rep.add(f"Backlog Matriz Skills sin registro en Staffing Q4: {len(rep.backlog)}.")

    pool = staff.merge(skills, on="codigo", how="left", suffixes=("", "_d1"))

    # staff sin perfil en DATA1 -> excluir (no hay skills -> inservible)
    sin_skills = pool["seniority"].isna()
    for _, r in pool[sin_skills].iterrows():
        rep.excluir(r["codigo"], r.get("nombre"), "Sin perfil de skills en DATA1")
    if int(sin_skills.sum()):
        rep.add(f"Excluidas {int(sin_skills.sum())} personas del staff sin skills "
                f"en DATA1.")
        pool = pool[~sin_skills].reset_index(drop=True)

    # Homologa ambos roles a LT/DEV/QA y reporta diferencias sin excluir personas.
    # DATA1 sigue definiendo la familia usada por elegibilidad; DATA3 aporta el rol
    # de staffing para la validación cruzada.
    familia_staff = pool["rol_staff"].map(familia_persona)
    familia_data1 = pool["familia"]
    comparables = familia_staff.notna() & familia_data1.notna()
    discrepa = comparables & familia_staff.ne(familia_data1)
    if int(discrepa.sum()):
        rep.add(
            f"[rol] {int(discrepa.sum())} discrepancias de familia entre "
            "DATA3.Rol y DATA1.Rol Principal; para elegibilidad se conserva "
            "la familia de DATA1."
        )
    rol_staff_informado = (
        pool["rol_staff"].astype("string").str.strip().ne("")
        & pool["rol_staff"].notna()
    )
    sin_familia_staff = rol_staff_informado & familia_staff.isna()
    if int(sin_familia_staff.sum()):
        rep.add(
            f"[rol] {int(sin_familia_staff.sum())} roles de DATA3 no se pudieron "
            "homologar a LT/DEV/QA; se conservan y no se comparan."
        )

    # Ambos orígenes deben contener un rol homologable a LT/DEV/QA. DATA1 sigue
    # siendo la fuente autoritativa cuando ambos roles válidos discrepan.
    sin_fam_data1 = pool["familia"].isna()
    sin_fam_staff = familia_staff.isna()
    sin_fam = sin_fam_data1 | sin_fam_staff
    for idx, r in pool[sin_fam].iterrows():
        if sin_fam_data1.loc[idx]:
            rol_fuera = r.get("rol_principal")
            origen = "Matriz de Skills"
        else:
            rol_fuera = r.get("rol_staff")
            origen = "Staffing Q4"
        rep.excluir(r["codigo"], r.get("nombre"),
                    f"Rol fuera de LT/DEV/QA en {origen}: '{rol_fuera}'",
                    estado="EXCLUIDA")
    if int(sin_fam.sum()):
        rep.add(f"Excluidas {int(sin_fam.sum())} personas con rol no válido "
                "en Matriz de Skills o Staffing Q4 (ver revision_personas.csv).")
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

    def _continuidad(sdas_persona):
        """Conserva todas las SDA de la persona que siguen en la demanda."""
        sdas = set(sdas_persona) if isinstance(
            sdas_persona, (set, frozenset, list, tuple)) else set()
        if C.CONTINUIDAD_SOLO_SI_HAY_DEMANDA:
            sdas &= sda_en_demanda
        return frozenset(sdas)

    # Relaciona asignaciones actuales de Staffing con el equipo de demanda. Si
    # faltan mesa/fábrica en Staffing, se usa SDA solo cuando identifica un único
    # equipo; las asociaciones ambiguas se reportan para revisión.
    equipos_demanda = {
        equipo_id(fila["dominio"], fila["equipo"])
        for _, fila in slots[["dominio", "equipo"]].drop_duplicates().iterrows()
    }
    equipos_por_sda = {}
    for _, fila in slots.iterrows():
        clave_equipo = equipo_id(fila["dominio"], fila["equipo"])
        for sda in fila.get("sdas_grupo", ()):
            equipos_por_sda.setdefault(str(sda), set()).add(clave_equipo)

    def _equipos_actuales(asignaciones, codigo, nombre):
        equipos = set()
        for asignacion in asignaciones if isinstance(asignaciones, list) else []:
            dominio = asignacion.get("dominio", "")
            equipo = asignacion.get("equipo", "")
            clave = equipo_id(dominio, equipo)
            if equipo and clave in equipos_demanda:
                equipos.add(clave)
                continue
            sda = str(asignacion.get("sda", "")).strip()
            posibles = equipos_por_sda.get(sda, set())
            if len(posibles) == 1:
                equipos.update(posibles)
            elif len(posibles) > 1:
                rep.continuidad_ambigua.append({
                    "codigo": codigo, "nombre": nombre, "sda": sda,
                    "equipos_posibles": sorted(posibles),
                    "motivo": "La SDA aparece en más de un equipo y Staffing no identifica uno.",
                })
        return frozenset(equipos)

    personas = personas.copy()
    personas["sdas_continuidad"] = personas["sdas_vigentes_2027"].map(_continuidad)
    personas["equipos_continuidad"] = personas.apply(
        lambda fila: _equipos_actuales(
            fila.get("staffing_assignments"), fila.get("codigo"), fila.get("nombre")
        ), axis=1)

    def _estado(equipos):
        n = len(equipos)
        if n == 0:
            return "CANDIDATO"
        return "CONTINUIDAD_FIJO" if n == 1 else "CONTINUIDAD_FLEX"
    personas["estado"] = personas["equipos_continuidad"].map(_estado)

    con_equipo = int(personas["equipos_continuidad"].map(len).gt(0).sum())
    liberadas = int((personas["sdas_vigentes_2027"].map(len) > 0).sum()
                    - con_equipo)
    rep.add(f"Continuidad efectiva (SDA presentes en demanda): "
            f"{len(sda_en_demanda)} SDA en la demanda.")
    rep.add(f"Personas con equipo actual identificado en demanda: {con_equipo}.")
    if liberadas:
        rep.add(f"[continuidad] {liberadas} personas sin equipo actual identificable "
                "en demanda; competirán como candidatas.")
    if rep.continuidad_ambigua:
        rep.add(f"[continuidad] {len(rep.continuidad_ambigua)} asociaciones SDA-equipo "
                "ambiguas; revisar continuidad_ambigua.csv.")
    rep.add(f"Estado continuidad: {personas['estado'].value_counts().to_dict()}.")
    return personas


# =========================================================================
# 1b. Demanda / slots (DATA2)
# =========================================================================
def _leer_hoja_demanda(dominio: str, hoja: str, rep: Reporte) -> pd.DataFrame:
    """Lee una hoja de DATA2; el dominio procede del prefijo de su nombre."""
    m = C.DEMANDA_COLS
    raw = pd.read_excel(C.DATA2_PATH, sheet_name=hoja, header=None)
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
    familia_por_rol = d2[m["rol"]].astype(str).str.strip().str.lower().map(
        C.ROL_SLOT_A_FAMILIA)
    sin_familia = familia_por_rol.isna()
    if int(sin_familia.sum()):
        rep.add(f"[DATA2/{dominio}] {int(sin_familia.sum())} filas omitidas por rol "
                "nulo/basura o fuera de LT/DEV/QA.")
        d2 = d2.loc[~sin_familia].reset_index(drop=True)

    base = pd.DataFrame()
    base["mesa"] = d2[m["mesa"]].astype("string").str.strip()
    base["direccion"] = d2[m["direccion"]].astype("string").str.strip()
    base["fabrica"] = d2[m["fabrica"]].astype("string").str.strip()
    base["proyecto"] = d2[m["proyecto"]].astype("string").str.strip()
    base["rol_slot"] = d2[m["rol"]].astype("string").str.strip()
    base["seniority_req"] = d2[m["seniority"]].map(_norm_seniority)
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
    # La hoja de cada dominio se toma del mapa central en config.DOMINIOS.
    xl = pd.ExcelFile(C.DATA2_PATH)
    hojas_dom = {}
    for dominio in sorted(C.DOMINIOS_SELECCIONADOS):
        hoja = C.DOMINIOS[dominio]["hoja"]
        if hoja not in xl.sheet_names:
            raise ValueError(
                f"DATA2 no contiene la hoja '{hoja}' configurada para '{dominio}'. "
                f"Hojas disponibles: {xl.sheet_names}."
            )
        hojas_dom[dominio] = hoja
    if not hojas_dom:
        raise ValueError(
            "No hay dominios seleccionados en config.DOMINIOS.")
    rep.add(f"Demanda: hojas por dominio leídas = {hojas_dom}.")

    partes = [
        _leer_hoja_demanda(dominio, hoja, rep)
        for dominio, hoja in hojas_dom.items()
    ]
    base = pd.concat(partes, ignore_index=True)
    hab_cols = sorted({c for p in partes for c in p.attrs.get("hab_cols", [])})

    # Cada plaza recibe el conjunto de SDA registradas para su equipo completo.
    # El equipo incluye Mesa, Dirección y Fábrica; se omiten SDA vacías.
    # El dominio separa equipos homónimos de ENG y GRM.
    sdas_por_equipo = base.groupby(["dominio", "equipo"])["sda"].agg(
        lambda sdas: frozenset(sdas.dropna().unique()))
    claves_equipo = pd.MultiIndex.from_arrays([base["dominio"], base["equipo"]])
    base["sdas_grupo"] = [sdas_por_equipo.loc[clave] for clave in claves_equipo]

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
    # 'sdas_grupo' (consolidada por equipo) viaja en cada plaza y sostiene
    # la continuidad en el prefiltrado.
    return slots
