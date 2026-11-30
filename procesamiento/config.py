"""Configuración única del procesamiento inicial.

Centraliza rutas, vocabularios controlados, el catálogo de roles y los parámetros
de las decisiones [A CONFIRMAR] del proceso estándar (ver §7 de
PROCESO_ESTANDAR_PREMODELO.md). Cambiar una decisión de negocio = cambiar un flag
aquí, sin tocar la lógica.
"""
from __future__ import annotations
from pathlib import Path

# --- rutas ---------------------------------------------------------------
# Los insumos van en la carpeta Data/ en la raíz del repo. Se buscan por patrón
# de nombre (insensible a mayúsculas) para tolerar variaciones como
# 'DATA1_personas.xlsx', 'DATA1.xlsx', 'data1_v2.xlsx'... Si hay varios que
# coincidan, se toma el más reciente. Si no hay ninguno, el pipeline avisa con
# un mensaje claro indicando dónde dejar el archivo.
ROOT = Path(__file__).resolve().parent.parent      # raíz del repo
DATA_DIR = ROOT / "Data"                            # insumos
OUT_DIR = ROOT / "golden_set"                       # salida en la raíz del repo


def _buscar_insumo(patron: str, etiqueta: str) -> Path:
    """Devuelve el Excel que empieza por `patron` en Data/ (el más reciente)."""
    if not DATA_DIR.exists():
        raise FileNotFoundError(
            f"No existe la carpeta de insumos: {DATA_DIR}\n"
            f"Crea la carpeta 'Data/' en la raíz del repo y deja ahí los 3 Excel.")
    candidatos = sorted(
        [p for p in DATA_DIR.glob("*.xls*")
         if p.name.lower().startswith(patron.lower())],
        key=lambda p: p.stat().st_mtime, reverse=True)
    if not candidatos:
        raise FileNotFoundError(
            f"No encuentro el insumo de {etiqueta} en {DATA_DIR}\n"
            f"Esperaba un .xlsx cuyo nombre empiece por '{patron}' "
            f"(p.ej. '{patron}_....xlsx').")
    return candidatos[0]


# Se resuelven al importar (los 3 Excel deben estar en Data/).
DATA1_PATH = _buscar_insumo("DATA1", "personas (skills)")
DATA2_PATH = _buscar_insumo("DATA2", "demanda")
DATA3_PATH = _buscar_insumo("DATA3", "staff Q4")

# =========================================================================
# PARÁMETROS [A CONFIRMAR] — línea base propuesta. Ver §7 del proceso.
# =========================================================================
SENIORITY_DURA = True            # (1) seniority como filtro duro, máx. 1 nivel
SKILLS_MIN_OBLIGATORIAS = 1      # (2) nº mínimo de skills obligatorias registradas
MODO_SCORE = "lexicografico"     # (3) "lexicografico" | "ponderado"
CAPACIDAD_UNIFORME = True        # (4) True = ignora capacidad real, todos al 100%
SUSTITUCION_INT_EXT = True       # (5) permite tipo opuesto salvo LT (se marca)
# MULTIDOMINIO. La corrida procesa VARIOS dominios en un solo golden set. La regla
# dura de dominio exige que persona y slot compartan el MISMO dominio (ENG↔ENG,
# GRM↔GRM): nunca se cruza de dominio. DOMINIOS_VALIDOS es el conjunto permitido;
# el pipeline valida que los dominios reales de staff y demanda estén dentro de él
# y que oferta y demanda se correspondan (avisa si un dominio queda sin par).
DOMINIOS_VALIDOS = {"ENG", "GRM"}
QA_SIN_SKILLS_OK = True          # (6) QA puede no declarar skills obligatorias

# --- continuidad SDA (regla DURA) ---------------------------------------
# Una persona con continuidad (>=1 SDA vigente 2027) SOLO es elegible para mesas
# de SUS SDA; nunca va a una mesa de otra SDA. Sin continuidad -> elegible a
# cualquier mesa de su dominio. Selección de las SDA de continuidad de la persona:
#   - SDA "fuerte" = dedicación >= UMBRAL_SDA_FUERTE.
#   - >=2 fuertes  -> todas las fuertes (las débiles se ignoran).
#   - 1 fuerte     -> esa.
#   - 0 fuertes    -> la de mayor dedicación.
CONTINUIDAD_DURA = True
UMBRAL_SDA_FUERTE = 0.40
# Regla de liberación por fechas (release_date persona vs inicio del slot).
# Desactivada: para este ejercicio no se consideran fechas de inicio/fin de mesa,
# SDA ni proyecto (sirven para evolutivos/roadmap, que se ajustan después). Basta
# con que la mesa/SDA siga presente en la demanda. Las columnas de fecha se
# conservan en los CSV como información, pero no filtran.
APLICAR_LIBERACION = False
# Vigencia de la SDA de la persona. Si False, NO se exige que la fecha fin de la
# persona sea >= 1Q 2027: la vigencia la determina la demanda (la SDA "sigue" si
# está en alguna mesa). Si True, se mantiene el filtro de fecha fin >= 1Q 2027.
EXIGIR_SDA_VIGENTE_2027 = False
# Continuidad EFECTIVA: una SDA de la persona solo cuenta si existe en la demanda
# (hay al menos una mesa con esa SDA). Opción A (True): si ninguna de sus SDA está
# en la demanda, su proyecto no continúa en el ejercicio y la persona se LIBERA
# (pasa a CANDIDATO, compite por mesas de su dominio). Opción B (False): la SDA
# ata aunque no haya mesa (la persona puede quedar sin ninguna mesa elegible).
CONTINUIDAD_SOLO_SI_HAY_DEMANDA = True
# =========================================================================

# --- escala de skills [BA1/BA2] -----------------------------------------
SKILL_MIN, SKILL_MAX = 0, 4
SKILL_LABEL_TO_INT = {
    "0 - nulo": 0, "1 - básico": 1, "2 - intermedio": 2,
    "3 - avanzado": 3, "4 - experto": 4,
}

# --- seniority [BC1] -----------------------------------------------------
SENIORITY_VALIDOS = {"lead": "Lead", "senior": "Senior",
                     "mid-level": "Mid-Level", "mid level": "Mid-Level",
                     "junior": "Junior"}
SENIORITY_DESCONOCIDO = "DESCONOCIDO"
SENIORITY_ORDEN = {"Junior": 1, "Mid-Level": 2, "Senior": 3, "Lead": 4}

# --- familias de rol -----------------------------------------------------
FAMILIA_LT, FAMILIA_DEV, FAMILIA_QA = "LT", "DEV", "QA"

# --- catálogo único de roles (§4 del proceso) ---------------------------
# Las familias de asignación son EXACTAMENTE tres: LT, DEV, QA. Tanto la persona
# como el slot se homologan a UNA sola familia (decisión del 24-nov con el equipo
# de Optimizacion). No se infiere LT por seniority Lead.
FAMILIAS_VALIDAS = {FAMILIA_LT, FAMILIA_DEV, FAMILIA_QA}

# Rol del SLOT (demanda) -> familia única
ROL_SLOT_A_FAMILIA = {
    "lt": FAMILIA_LT,
    "product engineer (lt - ia)": FAMILIA_LT,
    "lider tecnico": FAMILIA_LT, "líder técnico": FAMILIA_LT,
    "po": FAMILIA_LT,
    "dev": FAMILIA_DEV, "dev int": FAMILIA_DEV, "dev ext": FAMILIA_DEV,
    "desarrollador": FAMILIA_DEV, "data ing": FAMILIA_DEV, "ux": FAMILIA_DEV,
    "arquitecto": FAMILIA_DEV, "despliegues": FAMILIA_DEV,
    "qa": FAMILIA_QA, "quality & context": FAMILIA_QA, "testing": FAMILIA_QA,
}

# Rol de la PERSONA -> familia única (match por startswith del prefijo).
# La nueva data de personas debería traer el rol ya normalizado a LT/DEV/QA; este
# mapeo tolera roles sueltos conocidos. Un rol que NO caiga en LT/DEV/QA NO se
# excluye en silencio: se reporta en revision_personas.csv como "rol fuera de
# LT/DEV/QA" para que se corrija en origen.
ROL_PERSONA_A_FAMILIA = [
    ("lt", FAMILIA_LT),
    ("lider tecnico", FAMILIA_LT), ("líder técnico", FAMILIA_LT),
    ("tech manager", FAMILIA_LT),
    ("service reliability lead", FAMILIA_LT),
    ("lider primera linea", FAMILIA_LT), ("líder primera línea", FAMILIA_LT),
    ("ptl", FAMILIA_LT),
    ("qa", FAMILIA_QA), ("testing", FAMILIA_QA), ("tester", FAMILIA_QA),
    ("dev", FAMILIA_DEV), ("desarrollador", FAMILIA_DEV),
    ("developer", FAMILIA_DEV), ("arquitecto", FAMILIA_DEV),
    ("arquitectura", FAMILIA_DEV), ("despliegues", FAMILIA_DEV),
    ("data ing", FAMILIA_DEV),
]
ROL_PERSONA_BASURA = ("na ", "na", "cod eliminado")

# --- staff Q4 (DATA3): hoja única ----------------------------------------
# El staff viene en UNA sola hoja con el dominio por persona (ENG/GRM). La
# capacidad es '% Dedicación' por fila (modo 'compromiso': libre = 1 - Σ).
STAFF_INTERNO_VALOR = "interno"
STAFF_HOJA = "Hoja 1"
STAFF_COLS = {
    "codigo": "Código", "nombre": "Nombre", "direccion": "Dirección",
    "empresa": "Empresa", "interno": "Interno", "rol": "Rol",
    "dominio": "Dominio",
    "capacidad": ("compromiso", "% Dedicación"),
    "proyecto": "SDATOOL - Proyecto",      # ej. 'SDATOOL-47254$Nombre...'
    "sda": "SDATOOL",                       # ya viene limpia: 'SDATOOL-47254'
    "fecha_fin": "Fecha Fin Actual",
}

# --- demanda (DATA2): una hoja por dominio -------------------------------
# DATA2 trae una hoja por dominio (p. ej. 'ENG', 'GRM'). El DOMINIO de cada mesa
# es el NOMBRE de la hoja (la hoja 'ENG' no trae columna 'Dominio'; la 'GRM' sí,
# pero se ignora en favor del nombre de hoja para que el criterio sea uniforme).
# Las columnas se leen por NOMBRE (no por posición), porque difieren entre hojas.
# El nombre de hoja debe estar en DOMINIOS_VALIDOS.
DEMANDA_HEADER_FILA = 1                      # cabecera en la 2ª fila (0-indexado)
DEMANDA_COLS = {
    "mesa": "Mesa",
    "fabrica": "Foco estratégico (Fábrica)",
    "sda": "SDATOOL",
    "proyecto": "Nombre Proyecto",
    "fecha_inicio": "Fecha Inicio",
    "fecha_fin": "Fecha Fin",
    "direccion": "Dirección",
    "estado": "Estado",
    "internal": "Internal",
    "external": "External",
    "rol": "Rol",
    "seniority": "Seniority",
}
# prefijos de las columnas de skills OBLIGATORIAS del slot (técnicas + funcionales)
DEMANDA_SKILL_PREFIJOS = ("Habilidades técnicas obligatorias",
                          "Habilidades funcionales obligatorias")

# --- dominio -------------------------------------------------------------
# MULTIDOMINIO (ver DOMINIOS_VALIDOS arriba). El dominio de la OFERTA (personas)
# se lee del dato REAL del staff (DATA3, columna 'Dominio'). El dominio de la
# DEMANDA (slots) es el NOMBRE de la hoja de DATA2. La regla dura exige que
# persona y slot compartan dominio; se descarta (y reporta) todo cruce.

# --- tiempo --------------------------------------------------------------
TRIMESTRES_2027 = ["1Q 2027", "2Q 2027", "3Q 2027", "4Q 2027"]

# --- composición (referencia; la impone el motor, no esta capa) ----------
TOPE_LT = 1
TOPE_FTE_PROYECTO = 7

# --- score ponderado (solo si MODO_SCORE == "ponderado") ----------------
W_FIT_SKILLS = 0.8
W_FIT_SENIORITY = 0.2
FIT_SENIORITY_COINCIDE = 1.0
FIT_SENIORITY_POR_ENCIMA = 0.75
FIT_SENIORITY_PASO_DEBAJO = 0.25
FIT_SENIORITY_SIN_DATO = 0.5
BONUS_CONTINUIDAD = 0.15
