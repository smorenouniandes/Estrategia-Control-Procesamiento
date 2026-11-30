"""Genera un PDF que explica el flujo del procesamiento inicial (multidominio).

Usa matplotlib (motor mathtext) para que las fórmulas se vean en estilo LaTeX,
sin depender de una instalación de LaTeX. Salida: docs/flujo_procesamiento_inicial.pdf

Refleja el pipeline actual:
 - MULTIDOMINIO (ENG/GRM) con regla dura de dominio igual (ENG↔ENG, GRM↔GRM).
 - Continuidad de SDA como regla DURA, con 3 estados (FIJO / FLEX / CANDIDATO).
 - Regla de liberación por fechas DESACTIVADA.
El documento sigue un ejemplo pequeño de punta a punta.
"""
from __future__ import annotations
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

matplotlib.rcParams["mathtext.fontset"] = "cm"   # Computer Modern -> aspecto LaTeX
matplotlib.rcParams["font.family"] = "DejaVu Sans"

AZUL = "#004481"
AQUA = "#1973B8"
CLARO = "#DEF2FB"
GRIS = "#5A6872"
VERDE = "#2E7D32"
ROJO = "#C62828"

OUT = Path(__file__).resolve().parent / "flujo_procesamiento_inicial.pdf"


# --------------------------------------------------------------------------
def nueva_pagina(pdf):
    fig = plt.figure(figsize=(8.27, 11.69))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.axis("off")
    return fig, ax


def cerrar(pdf, fig):
    pdf.savefig(fig); plt.close(fig)


def titulo(ax, y, texto, size=17, color=AZUL):
    ax.text(0.06, y, texto, fontsize=size, color=color, weight="bold", va="top")


def subtitulo(ax, y, texto, size=12.5, color=AQUA):
    ax.text(0.06, y, texto, fontsize=size, color=color, weight="bold", va="top")


def parrafo(ax, y, texto, size=10, color="#20262B", x=0.06):
    ax.text(x, y, texto, fontsize=size, color=color, va="top", ha="left")
    return y


def formula(ax, y, tex, size=13, color="#101418", x=0.10):
    ax.text(x, y, tex, fontsize=size, color=color, va="top")


def bullet(ax, y, texto, size=10, color="#20262B", x=0.09):
    ax.text(x, y, "•", fontsize=size, color=AQUA, va="top", weight="bold")
    ax.text(x + 0.025, y, texto, fontsize=size, color=color, va="top")


def caja(ax, x, y, w, h, texto, fc=CLARO, ec=AZUL, fs=9, tc="#101418"):
    ax.add_patch(FancyBboxPatch((x, y), w, h,
                 boxstyle="round,pad=0.006,rounding_size=0.012",
                 linewidth=1.3, edgecolor=ec, facecolor=fc))
    ax.text(x + w / 2, y + h / 2, texto, fontsize=fs, ha="center", va="center",
            color=tc, weight="bold")


def flecha(ax, x1, y1, x2, y2, color=GRIS):
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>",
                 mutation_scale=14, linewidth=1.5, color=color))


def tabla(ax, y, headers, filas, anchos, x0=0.06):
    alto = 0.028
    x = x0
    for h, w in zip(headers, anchos):
        ax.add_patch(FancyBboxPatch((x, y - alto), w, alto, boxstyle="square,pad=0",
                     facecolor=AZUL, edgecolor="white", linewidth=1))
        ax.text(x + w / 2, y - alto / 2, str(h), fontsize=8, color="white",
                ha="center", va="center", weight="bold")
        x += w
    yy = y - alto
    for fila in filas:
        x = x0
        for v, w in zip(fila, anchos):
            ax.add_patch(FancyBboxPatch((x, yy - alto), w, alto, boxstyle="square,pad=0",
                         facecolor="white", edgecolor="#B0BEC5", linewidth=0.8))
            ax.text(x + w / 2, yy - alto / 2, str(v), fontsize=8, ha="center",
                    va="center", color="#101418")
            x += w
        yy -= alto


def pie(ax, n):
    ax.text(0.94, 0.02, f"{n}", fontsize=9, color=GRIS, ha="right")
    ax.text(0.06, 0.02, "Procesamiento inicial · Golden Set (multidominio)",
            fontsize=8, color=GRIS, ha="left")


# ==========================================================================
# PÁGINA 1 — Portada + flujo
# ==========================================================================
def pagina_portada(pdf):
    fig, ax = nueva_pagina(pdf)
    ax.add_patch(FancyBboxPatch((0, 0.9), 1, 0.1, boxstyle="square,pad=0",
                                facecolor=AZUL, edgecolor="none"))
    ax.text(0.06, 0.95, "Procesamiento inicial", fontsize=24, color="white",
            weight="bold", va="center")
    ax.text(0.06, 0.915, "Flujo multidominio (ENG/GRM), continuidad dura y ejemplo",
            fontsize=11.5, color="white", va="center")

    titulo(ax, 0.86, "1. ¿Qué hace el pipeline?")
    parrafo(ax, 0.825,
            "Toma tres Excel (personas, demanda y staff) y produce un 'golden set':\n"
            "el dataset único y validado que consumen los modelos CP-SAT y MILP.\n"
            "Procesa VARIOS dominios (ENG y GRM) en una sola corrida. Se ejecuta\n"
            "con  python -m procesamiento.run.")

    subtitulo(ax, 0.745, "Orden de ejecución (run.py orquesta todo)")
    y = 0.705
    caja(ax, 0.18, y, 0.64, 0.045,
         "config.py — rutas, dominios válidos {ENG, GRM} y parámetros (se importa)",
         fc="#F0F0F0", ec=GRIS, fs=8.5)
    flecha(ax, 0.5, y, 0.5, y - 0.013)

    capas = [
        ("CAPA 1 · carga.py", "DATA3→staff · DATA1→skills · join→personas · DATA2→slots", CLARO),
        ("CAPA 1b · resolver_continuidad()", "cruza SDA de personas con la demanda → estado FIJO/FLEX/CANDIDATO", "#E8F5E9"),
        ("CAPA 2 · prefiltrado.py", "persona × slot → reglas duras + score → candidatos", "#FDEBD0"),
        ("CAPA 3 · validacion.py", "matriz de elegibilidad + cobertura por slot", "#E3F2FD"),
        ("SALIDA · golden.py", "golden_set/modelo/*.csv + golden_set/reportes/* (+ CONTEXTO_MODELO.md)", "#EDE7F6"),
    ]
    y -= 0.07
    for i, (t, d, fc) in enumerate(capas):
        h = 0.062
        ax.add_patch(FancyBboxPatch((0.12, y - h), 0.76, h,
                     boxstyle="round,pad=0.006,rounding_size=0.012",
                     linewidth=1.3, edgecolor=AZUL, facecolor=fc))
        ax.text(0.15, y - 0.016, t, fontsize=10, weight="bold", color=AZUL)
        ax.text(0.15, y - 0.043, d, fontsize=8.3, color="#20262B")
        if i < len(capas) - 1:
            flecha(ax, 0.5, y - h, 0.5, y - h - 0.013)
        y -= h + 0.025

    subtitulo(ax, y - 0.005, "Las dos reglas DURAS que garantiza el pipeline")
    bullet(ax, y - 0.045, "Dominio igual: una persona ENG solo cubre slots ENG; GRM solo GRM.")
    formula(ax, y - 0.085, r"$dominio(p) = dominio(s)$", size=12)
    bullet(ax, y - 0.125, "Continuidad de SDA: quien ya trabaja en un proyecto (SDA) que sigue")
    parrafo(ax, y - 0.155, "    en la demanda queda ligado a él; no se mueve a otra SDA.", x=0.09)

    pie(ax, 1)
    cerrar(pdf, fig)


# ==========================================================================
# PÁGINA 2 — Qué ENTRA
# ==========================================================================
def pagina_entrada(pdf):
    fig, ax = nueva_pagina(pdf)
    titulo(ax, 0.95, "2. Qué ENTRA — ejemplo pequeño")
    parrafo(ax, 0.915,
            "Seguimos a UNA persona (dominio GRM) y sus slots a través del pipeline.\n"
            "Valores ilustrativos (persona ficticia P-EJEMPLO), fieles a la lógica.")

    subtitulo(ax, 0.86, "DATA1 (skills por Código) — cargar_skills()")
    tabla(ax, 0.83,
          ["Código", "Rol Principal", "Seniority", "Python", "Selenium"],
          [["P-EJEMPLO", "Desarrollador", "Senior", "3 - avanzado", "0 - nulo"]],
          [0.13, 0.19, 0.15, 0.16, 0.16])
    parrafo(ax, 0.755,
            "Etiquetas de skill → enteros 0–4.  Rol 'Desarrollador' → familia DEV.")

    subtitulo(ax, 0.715, "DATA3 (staff = pool, una hoja con Dominio) — cargar_staff()")
    tabla(ax, 0.685,
          ["Código", "Dominio", "Interno", "SDATOOL", "% Dedic."],
          [["P-EJEMPLO", "GRM", "Interno", "SDATOOL-AAAA", "0.55"],
           ["P-EJEMPLO", "GRM", "Interno", "SDATOOL-BBBB", "0.30"],
           ["P-EJEMPLO", "GRM", "Interno", "SDATOOL-CCCC", "0.10"]],
          [0.14, 0.14, 0.14, 0.22, 0.14])
    parrafo(ax, 0.58,
            "Una persona puede tener VARIAS filas (varios proyectos/SDA). El dominio\n"
            "viene por fila (GRM). La selección de su SDA de continuidad se decide\n"
            "después, cruzando con la demanda (ver página 4).")

    subtitulo(ax, 0.515, "DATA2 (demanda = slots, una hoja por dominio) — cargar_slots()")
    tabla(ax, 0.485,
          ["Hoja", "Mesa", "SDATOOL", "Rol", "Seniority", "Internal"],
          [["GRM", "Mesa 3", "SDATOOL-BBBB", "Desarrollador", "Senior", "1"]],
          [0.10, 0.13, 0.21, 0.19, 0.14, 0.12])
    parrafo(ax, 0.41,
            "El dominio del slot = NOMBRE de la hoja (GRM). Cada fila se expande a\n"
            "plazas de 1 FTE (una por Internal/External). La SDA pertenece a la mesa\n"
            "completa: todos los roles de esa SDA forman su grupo de continuidad.")

    subtitulo(ax, 0.335, "Resultado de la Capa 1 (registros normalizados)")
    caja(ax, 0.08, 0.235, 0.40, 0.085,
         "persona P-EJEMPLO\nfamilia=DEV · Senior · interno · GRM\nSDA que trae: AAAA, BBBB, CCCC",
         fc=CLARO, fs=8.3)
    caja(ax, 0.52, 0.235, 0.40, 0.085,
         "slot S (uno de varios)\nfamilia=DEV · Senior · req_int=True\nGRM · sda=SDATOOL-BBBB",
         fc="#FDEBD0", ec="#B9770E", fs=8.3)

    parrafo(ax, 0.19,
            "Qué se descarta ya aquí (se reporta en revision_personas.csv):", color=GRIS)
    bullet(ax, 0.165, "Persona del staff sin perfil en DATA1 → EXCLUIDA (sin skills).")
    bullet(ax, 0.135, "Rol que no cae en LT/DEV/QA → EXCLUIDA.")
    bullet(ax, 0.105, "Si el staff trae un dominio fuera de {ENG, GRM} → el pipeline ABORTA.")

    pie(ax, 2)
    cerrar(pdf, fig)


# ==========================================================================
# PÁGINA 3 — Reglas duras
# ==========================================================================
def pagina_reglas(pdf):
    fig, ax = nueva_pagina(pdf)
    titulo(ax, 0.95, "3. Cómo se TRANSFORMA — reglas duras (poda)")
    parrafo(ax, 0.915,
            "prefiltrado.py cruza cada persona con cada slot. es_elegible() aplica\n"
            "las reglas DURAS: si una falla, el par se descarta con una causa.")

    subtitulo(ax, 0.855, "Las reglas duras, en orden")
    reglas = [
        ("Dominio único", r"$dominio(p) = dominio(s)$",
         "ENG solo con ENG, GRM solo con GRM. Nunca se cruza de dominio."),
        ("Familia del rol", r"$familia(p) = familia(s)$",
         "Una familia por persona (LT/DEV/QA). LT exige Lead interno."),
        ("Interno / externo", r"$req\_int(s) = es\_int(p)$",
         "En DEV/QA se permite sustitución si SUSTITUCION_INT_EXT; LT no."),
        ("Seniority (si dura)", r"$|\,S_p - S_s\,| \leq 1$",
         "Junior=1, Mid=2, Senior=3, Lead=4; máx. un nivel de distancia."),
        ("Skills obligatorias", r"$\#\{s_k : nivel_p(s_k)\geq 1\} \geq SKILLS\_MIN$",
         "Cubrir el mínimo. QA puede no declarar skills (respaldo)."),
        ("Continuidad de SDA", r"$SDA_{cont}(p)\,\cap\,SDA(s) \neq \varnothing$",
         "Si la persona tiene continuidad, el slot debe ser de su SDA (pág. 4)."),
    ]
    y = 0.82
    for nombre, tex, desc in reglas:
        ax.text(0.06, y, "✓", fontsize=11, color=VERDE, weight="bold")
        ax.text(0.095, y, nombre, fontsize=10, color=AZUL, weight="bold", va="top")
        ax.text(0.40, y + 0.004, tex, fontsize=11, color="#101418", va="top")
        ax.text(0.095, y - 0.026, desc, fontsize=8.6, color="#394149", va="top")
        y -= 0.066

    caja(ax, 0.1, y - 0.04, 0.8, 0.05,
         "DESACTIVADA en esta corrida: la regla de LIBERACIÓN por fechas.\n"
         "No se miran fechas de inicio/fin; basta con que la mesa/SDA siga en la demanda.",
         fc="#FFF3E0", ec="#B9770E", fs=9, tc="#8A5A00")

    subtitulo(ax, y - 0.105, "Aplicado al ejemplo (P-EJEMPLO, slot DEV de SDATOOL-BBBB)")
    checks = [
        ("Dominio", "GRM = GRM", True),
        ("Familia", "DEV = DEV", True),
        ("Interno", "req_int=True, es_int=True", True),
        ("Seniority", "Senior(3) vs Senior(3) → |0| ≤ 1", True),
        ("Skills", "cubre ≥ SKILLS_MIN", True),
        ("Continuidad", "BBBB ∈ su SDA de continuidad", True),
    ]
    yy = y - 0.14
    for nombre, det, ok in checks:
        ax.text(0.09, yy, "•", color=AQUA, fontsize=10, weight="bold")
        ax.text(0.115, yy, f"{nombre}:", fontsize=9.3, color=AZUL, weight="bold", va="top")
        ax.text(0.33, yy, det, fontsize=9.3, color="#20262B", va="top")
        ax.text(0.88, yy, "PASA", fontsize=9, color=VERDE, weight="bold", va="top", ha="right")
        yy -= 0.028

    caja(ax, 0.1, yy - 0.05, 0.8, 0.045,
         "Las reglas pasan → (P-EJEMPLO, slot) es CANDIDATO viable en esa SDA",
         fc="#E8F5E9", ec=VERDE, fs=10, tc=VERDE)

    pie(ax, 3)
    cerrar(pdf, fig)


# ==========================================================================
# PÁGINA 4 — Continuidad de SDA (el corazón del cambio)
# ==========================================================================
def pagina_continuidad(pdf):
    fig, ax = nueva_pagina(pdf)
    titulo(ax, 0.95, "4. Continuidad de la SDA — regla dura")
    parrafo(ax, 0.915,
            "La SDA (SDATOOL-#####) es el proyecto. Pertenece al EQUIPO completo\n"
            "(Mesa, Dirección, Foco), no al cargo: todos los slots del equipo comparten\n"
            "TODAS sus SDA, sin importar el rol. Quien ya trabaja en una SDA del equipo\n"
            "que SIGUE en la demanda, puede cubrir cualquier rol de ese equipo.")

    subtitulo(ax, 0.85, "Cómo se elige la SDA de continuidad de cada persona")
    parrafo(ax, 0.815, "Dos pasos, EN ESTE ORDEN:")
    bullet(ax, 0.785, "1) Conservar solo las SDA de la persona que ESTÁN en la demanda.")
    parrafo(ax, 0.758, "    (si su SDA no aparece en ningún slot, su proyecto no continúa).", x=0.09)
    bullet(ax, 0.725, "2) Sobre las que quedan, aplicar el umbral de dedicación:")
    formula(ax, 0.69, r"$SDA\ fuerte \Leftrightarrow dedicacion \geq 0.40$", size=12)
    parrafo(ax, 0.655, "    ≥1 fuerte → todas las fuertes;  0 fuertes → la de mayor dedicación.", x=0.09)

    subtitulo(ax, 0.60, "Los 3 estados resultantes (columna 'estado')")
    tabla(ax, 0.57,
          ["estado", "nº SDA", "confinado_a_sda", "papel en el modelo"],
          [["CONTINUIDAD_FIJO", "1", "True", "variable, solo en su SDA"],
           ["CONTINUIDAD_FLEX", "≥2", "True", "variable, unión de sus SDA"],
           ["CANDIDATO", "0", "False", "variable, libre en su dominio"]],
          [0.24, 0.10, 0.18, 0.30])

    subtitulo(ax, 0.44, "Aplicado al ejemplo (P-EJEMPLO)")
    parrafo(ax, 0.405,
            "Trae AAAA (0.55), BBBB (0.30), CCCC (0.10). Paso 1: solo BBBB está\n"
            "en la demanda → se descartan AAAA y CCCC (sus proyectos no continúan).\n"
            "Paso 2: queda 1 sola SDA → es su continuidad aunque sea 'débil'.")
    caja(ax, 0.1, 0.30, 0.8, 0.055,
         "P-EJEMPLO → estado = CONTINUIDAD_FIJO · SDA = {SDATOOL-BBBB}\n"
         "variable confinada SOLO a los slots DEV de esa SDA · confinado_a_sda = True",
         fc="#E8F5E9", ec=VERDE, fs=9.5, tc=VERDE)

    subtitulo(ax, 0.245, "Qué debe hacer el modelo (TODAS son variables x[p,s])")
    bullet(ax, 0.215, "FIJO/FLEX (confinado_a_sda=True): variable, pero solo entre los")
    parrafo(ax, 0.188, "    slots de su SDA. El modelo elige cuál; no puede salir de su SDA.", x=0.09)
    bullet(ax, 0.158, "CANDIDATO: variable x[p,s] libre entre slots de su dominio.")
    bullet(ax, 0.128, "Preferente, no obligatoria: si hay más gente que plazas en la SDA,")
    parrafo(ax, 0.101, "    el modelo mete a las que quepan (el score prioriza continuidad).", x=0.09)

    parrafo(ax, 0.06,
            "Excepción: quien no tenga plaza para su rol en su SDA no tiene par y\n"
            "va a reportes/continuidad_sin_plaza.csv (no se puede asignar aquí).",
            color=GRIS, size=9)

    pie(ax, 4)
    cerrar(pdf, fig)


# ==========================================================================
# PÁGINA 5 — Score
# ==========================================================================
def pagina_score(pdf):
    fig, ax = nueva_pagina(pdf)
    titulo(ax, 0.95, "5. Score — preferencia (no decide, ordena)")
    parrafo(ax, 0.915,
            "A cada candidato viable se le asigna un score. El modelo lo maximiza;\n"
            "no define quién ES elegible (eso son las reglas duras).")

    subtitulo(ax, 0.86, "Modo lexicográfico (por defecto)")
    parrafo(ax, 0.825,
            "Prioridad estricta: continuidad > dominio > nº skills > seniority.")
    formula(ax, 0.775,
            r"$score = c\cdot 10^{6} + d\cdot 10^{4} + n_{sk}\cdot 10^{2} + r_{sen}$",
            size=14)
    bullet(ax, 0.725, r"$c$ = 1 si el par honra una SDA de continuidad de la persona.", x=0.09)
    bullet(ax, 0.695, r"$d$ = 1 si el dominio coincide (siempre aquí tras la poda).", x=0.09)
    bullet(ax, 0.665, r"$n_{sk}$ = nº de skills obligatorias cubiertas.", x=0.09)
    bullet(ax, 0.635, r"$r_{sen}$ = coincide 3, por encima 2, por debajo 1, sin dato 0.", x=0.09)

    subtitulo(ax, 0.575, "Modo ponderado (MODO_SCORE = 'ponderado')")
    formula(ax, 0.515,
            r"$score = w_{sk}\cdot fit_{sk} + w_{sen}\cdot fit_{sen} + (bonus\ si\ continuidad)$",
            size=12.5)
    formula(ax, 0.455,
            r"$fit_{sk} = \dfrac{n_{cubiertas}}{n_{oblig}}, \quad w_{sk}=0.8,\; w_{sen}=0.2,\; bonus=0.15$",
            size=12)

    subtitulo(ax, 0.39, "El objetivo del modelo")
    formula(ax, 0.33,
            r"$\max \; \sum_{(p,s)} score_{p,s} \cdot x_{p,s}$", size=14, color=AZUL)
    parrafo(ax, 0.28,
            "sujeto a:  cada persona en ≤ 1 slot,  cada slot con ≤ 1 persona,\n"
            "y las asignaciones FIJAS de continuidad ya puestas.")
    formula(ax, 0.215, r"$\sum_{s} x_{p,s} \leq 1 \quad\quad \sum_{p} x_{p,s} \leq 1$",
            size=13)

    parrafo(ax, 0.15,
            "El score da la preferencia; las reglas duras (páginas 3 y 4) ya\n"
            "garantizaron que ningún par imposible llegue a esta etapa.",
            color=GRIS, size=9.5)

    pie(ax, 5)
    cerrar(pdf, fig)


# ==========================================================================
# PÁGINA 6 — Resultado final + archivos
# ==========================================================================
def pagina_resultado(pdf):
    fig, ax = nueva_pagina(pdf)
    titulo(ax, 0.95, "6. RESULTADO final — golden_set/")

    subtitulo(ax, 0.905, "Validación (Capa 3)")
    parrafo(ax, 0.87,
            "Matriz booleana persona × slot y cobertura por slot (cuántos\n"
            "candidatos tiene y, si no, la causa dominante de rechazo).")
    formula(ax, 0.81, r"$cubrible(s) = \left( \sum_{p} M_{p,s} \right) > 0$", size=13)

    subtitulo(ax, 0.76, "Archivos (solo CSV, + un contexto en Markdown)")
    caja(ax, 0.08, 0.615, 0.40, 0.11,
         "modelo/  (entra al modelo)\npersonas.csv  (oferta)\nslots.csv     (demanda)\ncandidatos.csv (pares+score)",
         fc="#E3F2FD", fs=8.3)
    caja(ax, 0.52, 0.595, 0.40, 0.13,
         "reportes/  (auditoría)\ncobertura.csv\nresumen.json\nrevision_personas.csv\nreporte_normalizacion.txt\nCONTEXTO_MODELO.md",
         fc="#F0F0F0", ec=GRIS, fs=8)

    subtitulo(ax, 0.57, "Lo que ve el modelo en candidatos.csv (el ejemplo)")
    tabla(ax, 0.54,
          ["codigo", "slot_id", "estado", "decide_modelo", "confinado_a_sda", "score"],
          [["P-EJEMPLO", "S0024", "CONTINUIDAD_FIJO", "True", "True", "1010203"]],
          [0.13, 0.12, 0.23, 0.15, 0.17, 0.12])

    subtitulo(ax, 0.455, "Recorrido de punta a punta")
    pasos = [
        "ENTRA: DATA1 (skills), DATA2 (demanda ENG/GRM), DATA3 (staff ENG/GRM).",
        "CAPA 1: normaliza y une → personas y slots (1 FTE c/u).",
        "CAPA 1b: continuidad efectiva → estado FIJO / FLEX / CANDIDATO.",
        "CAPA 2: reglas duras + score → candidatos viables.",
        "CAPA 3: matriz + cobertura.",
        "SALE: golden_set/ con CSV + CONTEXTO_MODELO.md para el modelo.",
    ]
    y = 0.42
    for i, p in enumerate(pasos, 1):
        ax.text(0.07, y, f"{i}", fontsize=9.5, color="white", ha="center", va="center",
                weight="bold", bbox=dict(boxstyle="circle,pad=0.3", fc=AQUA, ec="none"))
        ax.text(0.11, y, p, fontsize=9.2, color="#20262B", va="center")
        y -= 0.04

    formula(ax, 0.14,
            r"$DATA_{1,2,3} \rightarrow (personas,\,slots) \rightarrow candidatos \rightarrow golden\_set$",
            size=11.5, color=AZUL, x=0.06)
    ax.text(0.06, 0.10, "carga          prefiltrado          validación",
            fontsize=8.5, color=GRIS, va="top")

    pie(ax, 6)
    cerrar(pdf, fig)


def main():
    with PdfPages(OUT) as pdf:
        pagina_portada(pdf)
        pagina_entrada(pdf)
        pagina_reglas(pdf)
        pagina_continuidad(pdf)
        pagina_score(pdf)
        pagina_resultado(pdf)
        meta = pdf.infodict()
        meta["Title"] = "Flujo del procesamiento inicial — Golden Set (multidominio)"
        meta["Author"] = "Procesamiento inicial"
    print(f"PDF generado: {OUT}")


if __name__ == "__main__":
    main()
