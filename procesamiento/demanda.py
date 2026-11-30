"""Construye DATA2 desde las hojas configuradas para los dominios seleccionados.

La fuente y el nombre de hoja de cada dominio se declaran en config.DOMINIOS. Se
conserva el formato tabular para que carga.cargar_slots aplique el contrato y reglas.
"""
from __future__ import annotations

import re
import unicodedata

import pandas as pd

from . import config as C


_COLUMNAS_REQUERIDAS = {
    "mesa",
    "foco estrategico (fabrica)",
    "sdatool",
    "nombre proyecto",
    "fecha inicio",
    "fecha fin",
    "direccion",
    "estado",
    "internal",
    "external",
    "rol",
    "seniority",
}
def _clave(valor: object) -> str:
    """Normaliza texto de hojas y encabezados para comparar sin tildes/caso."""
    if valor is None or pd.isna(valor):
        return ""
    texto = unicodedata.normalize("NFKD", str(valor))
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", texto).strip().casefold()


def _buscar_hoja_estricta(hojas: list[str], esperada: str, archivo: str) -> str:
    coincidencias = [hoja for hoja in hojas if _clave(hoja) == _clave(esperada)]
    if len(coincidencias) != 1:
        raise ValueError(
            f"{archivo}: se esperaba una hoja '{esperada}', "
            f"pero se encontraron {coincidencias or 'ninguna'}."
        )
    return coincidencias[0]


def _leer_hoja_mesa(ruta, hoja: str) -> tuple[pd.DataFrame, int]:
    """Carga una hoja cruda, valida el contrato y cuenta filas con rol."""
    raw = pd.read_excel(ruta, sheet_name=hoja, header=None, dtype=object)
    if raw.empty:
        raise ValueError(f"La hoja '{hoja}' de '{ruta.name}' está vacía.")

    filas_header = []
    for indice, fila in raw.iterrows():
        presentes = {_clave(valor) for valor in fila.values if pd.notna(valor)}
        if _COLUMNAS_REQUERIDAS.issubset(presentes):
            filas_header.append(indice)
    if len(filas_header) != 1:
        raise ValueError(
            f"'{ruta.name}' / '{hoja}': no se pudo identificar una única fila "
            "de encabezados de demanda con Mesa, Rol, Seniority, Internal y External."
        )

    fila_header = filas_header[0]
    if fila_header != C.DEMANDA_HEADER_FILA:
        raise ValueError(
            f"'{ruta.name}' / '{hoja}': los encabezados están en la fila "
            f"{fila_header + 1}; se esperaba la fila {C.DEMANDA_HEADER_FILA + 1}."
        )

    encabezados = [_clave(valor) for valor in raw.iloc[fila_header].values]
    indice_rol = next(i for i, valor in enumerate(encabezados) if valor == "rol")
    filas_con_rol = int(raw.iloc[fila_header + 1:, indice_rol].notna().sum())
    if filas_con_rol == 0:
        raise ValueError(f"'{ruta.name}' / '{hoja}' no contiene filas con Rol.")
    return raw, filas_con_rol


def generar_data2() -> dict[str, dict[str, object]]:
    """Genera DATA2_demanda_generada.xlsx y devuelve filas de demanda por hoja.

    Los dominios, sus archivos fuente y sus hojas se configuran en
    config.DOMINIOS. Solo se copian hojas cuya opción `seleccionado` esté activa.
    """
    desconocidos = sorted(C.DOMINIOS_SELECCIONADOS - C.DOMINIOS.keys())
    if desconocidos:
        raise ValueError(
            f"Los dominios seleccionados no están configurados en config.DOMINIOS: "
            f"{desconocidos}."
        )

    if not C.DOMINIOS_SELECCIONADOS:
        raise ValueError("Activa al menos un dominio en config.DOMINIOS.")

    seleccionadas: list[tuple[str, object, str]] = []
    hojas_por_archivo: dict[object, list[str]] = {}
    for dominio in sorted(C.DOMINIOS_SELECCIONADOS):
        detalle = C.DOMINIOS[dominio]
        ruta = detalle["archivo"]
        hoja_configurada = detalle["hoja"]
        if ruta not in hojas_por_archivo:
            hojas_por_archivo[ruta] = pd.ExcelFile(ruta).sheet_names
        hoja_real = _buscar_hoja_estricta(
            hojas_por_archivo[ruta], hoja_configurada, ruta.name
        )
        seleccionadas.append((hoja_configurada, ruta, hoja_real))

    data2_por_hoja: list[tuple[str, pd.DataFrame, int]] = []
    for nombre_salida, ruta, hoja in seleccionadas:
        raw, filas = _leer_hoja_mesa(ruta, hoja)
        data2_por_hoja.append((nombre_salida, raw, filas))

    C.GENERATED_DATA_DIR.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(C.DATA2_PATH, engine="openpyxl") as writer:
        for nombre_salida, raw, _ in data2_por_hoja:
            raw.to_excel(writer, sheet_name=nombre_salida, index=False, header=False)

    return {
        nombre: {
            "archivo_fuente": ruta.name,
            "hoja_fuente": hoja,
            "filas_con_rol": filas,
        }
        for (nombre, _, filas), (_, ruta, hoja) in zip(data2_por_hoja, seleccionadas)
    }
