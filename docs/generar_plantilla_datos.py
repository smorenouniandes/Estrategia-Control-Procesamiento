"""Genera la plantilla de insumos (esquema, sin datos reales).

Produce `docs/PLANTILLA_DATOS.xlsx`: un borrador con la ESTRUCTURA exacta que el
pipeline espera de DATA1, DATA2 y DATA3 (nombres de columna, filas de cabecera,
hojas por dominio), con 2-3 filas de ejemplo FICTICIO para que cualquiera pueda
reproducir el ejercicio sin acceder a los datos reales del banco.

No contiene información sensible: los valores son inventados.

Uso:
    python3 docs/generar_plantilla_datos.py
"""
from __future__ import annotations
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

OUT = Path(__file__).resolve().parent / "PLANTILLA_DATOS.xlsx"

# --- estilos -------------------------------------------------------------
AZUL = PatternFill("solid", fgColor="1F4E78")
GRIS = PatternFill("solid", fgColor="D9D9D9")
VERDE = PatternFill("solid", fgColor="C6E0B4")
AMAR = PatternFill("solid", fgColor="FFE699")
BANNER = PatternFill("solid", fgColor="BDD7EE")
F_HDR = Font(color="FFFFFF", bold=True, size=10)
F_BOLD = Font(bold=True)
F_TITLE = Font(bold=True, size=14, color="1F4E78")
BORDE = Border(*[Side(style="thin", color="999999")] * 4)
WRAP = Alignment(wrap_text=True, vertical="top")


def _hdr(ws, fila, valores, fill=AZUL, font=F_HDR):
    for j, v in enumerate(valores, start=1):
        c = ws.cell(row=fila, column=j, value=v)
        c.fill = fill
        c.font = font
        c.border = BORDE


def _fila(ws, fila, valores):
    for j, v in enumerate(valores, start=1):
        c = ws.cell(row=fila, column=j, value=v)
        c.border = BORDE


def _anchos(ws, anchos):
    for j, w in enumerate(anchos, start=1):
        ws.column_dimensions[get_column_letter(j)].width = w


# =========================================================================
# Hoja 0 · LÉEME (guía)
# =========================================================================
def hoja_leeme(wb):
    ws = wb.active
    ws.title = "LÉEME"
    ws.column_dimensions["A"].width = 110
    filas = [
        ("Plantilla de insumos — Procesamiento Asignación de Talento 2027", F_TITLE),
        ("", None),
        ("Qué es este archivo", F_BOLD),
        ("Borrador del ESQUEMA que el pipeline espera de los tres Excel de entrada "
         "(DATA1, DATA2, DATA3).", None),
        ("Solo define columnas y estructura, con filas de ejemplo FICTICIO. No hay "
         "datos reales de personas.", None),
        ("", None),
        ("Cómo usarlo", F_BOLD),
        ("1. Reemplaza las filas de ejemplo por los datos reales (respeta nombres y "
         "orden de columnas).", None),
        ("2. Guarda cada hoja como su Excel: DATA1_personas.xlsx, DATA2_demanda.xlsx, "
         "DATA3_staffq4.xlsx.", None),
        ("3. Déjalos en la carpeta Data/ (se buscan por patrón DATA1*/DATA2*/DATA3*).", None),
        ("4. Ejecuta:  python -m procesamiento.run", None),
        ("", None),
        ("Reglas de estructura que el pipeline da por hecho", F_BOLD),
        ("• DATA1 (hoja 'Matriz Skills'): cabecera en la 2ª fila. Col. 1-6 = identidad; de la "
         "7ª en adelante = skills (una columna por skill, valor 0-4).", None),
        ("   Las columnas de la cola que empiezan por 'Códigos…' o 'Resumen…' se "
         "ignoran (no son skills).", None),
        ("• DATA2 generado (una hoja POR DOMINIO, p.ej. 'ENG X Mesa', 'GRM X Mesa'): 1ª fila = banner de "
         "grupos (se ignora); cabecera en la 2ª fila.", None),
        ("   El dominio se obtiene del prefijo de la hoja. El generador combina "
         "ENG-Matriz e Iniciativas según el mapa DOMINIOS de config.py.", None),
        ("• DATA3 (hoja 'Staffing Systems Q4 2026'): cabecera en la 1ª fila. Una persona puede tener "
         "varias filas (varias SDA); el pipeline las consolida por 'Código'.", None),
        ("", None),
        ("Leyenda de colores de cabecera", F_BOLD),
        ("Verde  = columna USADA por el pipeline (obligatoria para el cálculo).", None),
        ("Amarillo = columna informativa / de validación (se lee pero no es crítica).", None),
        ("Gris   = columna que el pipeline NO usa (puede ir vacía o con cualquier dato).", None),
    ]
    r = 1
    for txt, font in filas:
        c = ws.cell(row=r, column=1, value=txt)
        if font:
            c.font = font
        c.alignment = WRAP
        r += 1
    ws.cell(row=20, column=1).fill = VERDE
    ws.cell(row=21, column=1).fill = AMAR
    ws.cell(row=22, column=1).fill = GRIS


# =========================================================================
# Hoja DATA1 · personas + skills
# =========================================================================
def hoja_data1(wb):
    ws = wb.create_sheet("DATA1_personas (Matriz Skills)")
    identidad = ["Código", "Nombre", "Tipo de Recurso", "Empresa",
                 "Rol Principal", "Nivel del Rol Actual"]
    skills = ["Java", "Python", "SQL", "AWS (Amazon Web Services)", "Testing QA"]
    cola = ["Rol Homologado", "Códigos BAU únicamente", "Resumen por persona"]
    cabecera = identidad + skills + cola
    _hdr(ws, 1, cabecera, fill=GRIS)
    # recolorear según uso
    usadas = {"Código", "Tipo de Recurso", "Rol Principal", "Nivel del Rol Actual"}
    info = {"Nombre"}
    for j, v in enumerate(cabecera, start=1):
        c = ws.cell(row=1, column=j)
        if v in usadas or v in skills:
            c.fill = VERDE
        elif v in info:
            c.fill = AMAR
        else:
            c.fill = GRIS
        c.font = F_BOLD

    ej = [
        ["P0001", "Persona Ejemplo 1", "Interno", "Empresa A", "Desarrollador",
         "Senior",  3, 2, 4, 1, 0,  "DEV", "", ""],
        ["P0002", "Persona Ejemplo 2", "Externo", "Empresa B", "QA",
         "Mid-Level", 0, 1, 2, 0, 4,  "QA", "", ""],
        ["P0003", "Persona Ejemplo 3", "Interno", "Empresa A", "Tech Manager",
         "Lead",    4, 3, 3, 2, 1,  "LT", "", ""],
    ]
    for i, row in enumerate(ej, start=2):
        _fila(ws, i, row)
    _anchos(ws, [10, 20, 16, 14, 18, 18] + [10] * len(skills) + [16, 22, 20])
    # nota
    n = len(cabecera) + 2
    ws.cell(row=1, column=n,
            value="← Col 1-6 identidad · 7+ skills (0-4) · cola 'Códigos/Resumen' se ignora"
            ).font = Font(italic=True, color="888888")


# =========================================================================
# Hojas DATA2 · demanda (una por dominio). ENG sin col 'Dominio'; GRM con ella.
# =========================================================================
def _banner_data2(con_dominio: bool):
    # fila 1: grupos combinados sobre las columnas de skills. Aquí se marca el
    # arranque de cada grupo; el resto va vacío (el pipeline ignora esta fila).
    base = [None] * (14 if con_dominio else 13)
    base += ["WORKSPACE", "PRIORIDAD", "TAMAÑO INICIATIVA",
             "CAPA PERFILES REQUERIDOS", None,
             "CAPA SKILLS TÉCNICOS REQUERIDOS", None, None, None, None,
             "CAPA SKILLS FUNCIONALES REQUERIDOS", None, None, None, None,
             "SKILLS OPCIONALES", None, None, None, None]
    return base


def _hdr_data2(con_dominio: bool):
    cols = ["Mesa", "Foco estratégico (Fábrica)"]
    if con_dominio:
        cols += ["Dominio"]            # GRM la trae; ENG no. El pipeline la ignora.
    cols += ["SDATOOL", "Nombre Proyecto", "Fecha Inicio", "Fecha Fin",
             "Dirección", "Estado", "Ref", "SW - Non SW", "TOTAL FTEs (Σ)",
             "Internal", "External", "Workspace", "Score", "Tamaño",
             "Rol", "Seniority",
             "Habilidades técnicas obligatorias 1", "Habilidades técnicas obligatorias 2",
             "Habilidades técnicas obligatorias 3", "Habilidades técnicas obligatorias 4",
             "Habilidades técnicas obligatorias 5",
             "Habilidades funcionales obligatorias 1", "Habilidades funcionales obligatorias 2",
             "Habilidades funcionales obligatorias 3", "Habilidades funcionales obligatorias 4",
             "Habilidades funcionales obligatorias 5",
             "Habilidades sugerida 1", "Habilidades sugerida 2", "Habilidades sugerida 3",
             "Nivel general skills técnicos", "Nivel IA"]
    return cols


def hoja_data2(wb, dominio: str, con_dominio: bool):
    ws = wb.create_sheet(dominio)            # el NOMBRE de la hoja = dominio
    banner = _banner_data2(con_dominio)
    cab = _hdr_data2(con_dominio)
    # fila 1: banner
    for j, v in enumerate(banner, start=1):
        c = ws.cell(row=1, column=j, value=v)
        if v:
            c.fill = BANNER
            c.font = F_BOLD
    # fila 2: cabecera real
    usadas = {"Mesa", "Foco estratégico (Fábrica)", "SDATOOL", "Dirección",
              "Estado", "Internal", "External", "Rol", "Seniority",
              "Fecha Inicio", "Fecha Fin", "Nombre Proyecto"}
    for j, v in enumerate(cab, start=1):
        c = ws.cell(row=2, column=j, value=v)
        c.font = F_BOLD
        c.border = BORDE
        if v.startswith(("Habilidades técnicas obligatorias",
                         "Habilidades funcionales obligatorias")):
            c.fill = VERDE
        elif v in usadas:
            c.fill = VERDE
        elif v == "Dominio":
            c.fill = AMAR                    # presente en GRM; el pipeline la ignora
        else:
            c.fill = GRIS
    # 2 filas de ejemplo
    def ej_fila(mesa, sda, rol, sen, nint, next_, tec1, fun1):
        d = {"Mesa": mesa, "Foco estratégico (Fábrica)": "Fábrica X",
             "Dominio": dominio, "SDATOOL": sda, "Nombre Proyecto": "Proyecto Demo",
             "Fecha Inicio": "1Q 2027", "Fecha Fin": "4Q 2027",
             "Dirección": "Dirección Y", "Estado": "Stock", "Internal": nint,
             "External": next_, "Rol": rol, "Seniority": sen,
             "Habilidades técnicas obligatorias 1": tec1,
             "Habilidades funcionales obligatorias 1": fun1}
        return [d.get(c, "") for c in cab]
    ejemplos = [
        ej_fila("Mesa 1", "SDATOOL-10001", "LT", "Lead", 1, 0, "Java", "Liderazgo"),
        ej_fila("Mesa 1", "SDATOOL-10001", "DEV", "Senior", 2, 1, "Python", ""),
        ej_fila("Mesa 2", "SDATOOL-TBD", "QA", "Mid-Level", 0, 1, "", ""),
    ]
    for i, row in enumerate(ejemplos, start=3):
        _fila(ws, i, row)
    _anchos(ws, [14, 22] + ([10] if con_dominio else []) +
            [16, 18, 12, 12, 16, 10, 8, 12, 12, 10, 10, 12, 8, 10, 14, 14] +
            [24] * 13)


# =========================================================================
# Hoja DATA3 · staff Q4 (pool)
# =========================================================================
def hoja_data3(wb):
    ws = wb.create_sheet("DATA3_staffq4 (Staffing Systems Q4 2026)")
    cab = ["Código", "Nombre", "Dirección", "Servicio", "Empresa", "Preferred",
           "Interno", "Dominio", "Proyecto", "% Dedicación", "Rol", "Tecnología",
           "Forma de pago", "SDATOOL - Proyecto", "Perfil POST", "Agregador",
           "Tag local", "Fecha Inicio", "Fecha Fin Actual"]
    usadas = {"Código", "Dirección", "Empresa", "Interno", "Dominio",
              "% Dedicación", "Rol", "SDATOOL - Proyecto", "Fecha Fin Actual"}
    info = {"Nombre", "Proyecto"}
    for j, v in enumerate(cab, start=1):
        c = ws.cell(row=1, column=j, value=v)
        c.font = F_BOLD
        c.border = BORDE
        c.fill = VERDE if v in usadas else (AMAR if v in info else GRIS)
    ej = [
        ["P0001", "Persona Ejemplo 1", "Dirección Y", "Servicio 1", "Empresa A",
         "", "Interno", "ENG", "Proyecto Demo", 1.0, "Desarrollador", "Backend",
         "Fija", "SDATOOL-10001$Proyecto Demo", "", "", "", "1Q 2026", "4Q 2027"],
        ["P0003", "Persona Ejemplo 3", "Dirección Y", "Servicio 1", "Empresa A",
         "", "Interno", "ENG", "Proyecto Demo", 0.6, "Tech Manager", "",
         "Fija", "SDATOOL-10001$Proyecto Demo", "", "", "", "1Q 2026", "4Q 2027"],
        ["P0100", "Persona Ejemplo 4", "Dirección Z", "Servicio 2", "Empresa C",
         "", "Externo", "GRM", "Otro Proyecto", 1.0, "QA", "",
         "Variable", "SDATOOL-20002$Otro Proyecto", "", "", "", "2Q 2026", "4Q 2027"],
    ]
    for i, row in enumerate(ej, start=2):
        _fila(ws, i, row)
    _anchos(ws, [10, 20, 16, 12, 12, 10, 10, 10, 18, 12, 16, 12, 12, 30, 10, 10,
                 10, 12, 14])


def main():
    wb = Workbook()
    hoja_leeme(wb)
    hoja_data1(wb)
    hoja_data2(wb, "ENG", con_dominio=False)   # ENG NO trae columna Dominio
    hoja_data2(wb, "GRM", con_dominio=True)     # GRM SÍ la trae (se ignora)
    hoja_data3(wb)
    wb.save(OUT)
    print(f"Plantilla generada: {OUT}")


if __name__ == "__main__":
    main()
