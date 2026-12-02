"""Claves comunes para comparar equipos entre Staffing Q4 y la demanda."""
from __future__ import annotations

import re
import unicodedata


def normalizar_clave(valor) -> str:
    """Normaliza texto para comparar nombres de equipo sin acentos ni formato."""
    if valor is None:
        valor = ""
    texto = str(valor)
    if texto.casefold() in {"nan", "<na>", "none"}:
        texto = ""
    texto = unicodedata.normalize("NFKD", texto)
    texto = "".join(letra for letra in texto if not unicodedata.combining(letra))
    return re.sub(r"[^a-z0-9]+", " ", texto.casefold()).strip()


def equipo_id(dominio, equipo) -> str:
    """Identifica un equipo de continuidad dentro de un dominio."""
    return f"{normalizar_clave(dominio)}::{normalizar_clave(equipo)}"


def nombre_equipo(mesa, direccion, fabrica) -> str:
    """Construye la etiqueta de equipo con el mismo contrato que `slots.equipo`."""
    partes = []
    for valor in (mesa, direccion, fabrica):
        texto = "" if valor is None else str(valor).strip()
        partes.append(texto if texto and texto.casefold() != "nan" else "?")
    return " | ".join(partes)
