"""Registro de consultas y retroalimentación, sin guardar el texto de los correos.

Cada análisis agrega una fila a logs/consultas.csv. Por privacidad NUNCA se guarda el texto:
solo su huella SHA-256. La huella sirve para saber si el mismo correo se analizó dos veces,
pero no permite reconstruir el contenido.

Estos datos sirven para monitorear el sistema (cuántas consultas, qué veredictos, cuánto tarda)
y para mejorarlo: los correos marcados con 👎 indican dónde se equivoca el modelo.

El registro nunca debe tumbar el chat. En Streamlit Community Cloud el disco es temporal (se borra
al reiniciar o dormir la app) y podría no permitir escribir: si una escritura falla, se avisa en la
consola y la conversación sigue normalmente, solo que esa consulta no queda registrada.
"""

import csv
import hashlib
import logging
import uuid
from datetime import datetime
from pathlib import Path

import pandas as pd

_log = logging.getLogger(__name__)

RUTA_REGISTRO = Path(__file__).resolve().parents[1] / "logs" / "consultas.csv"

COLUMNAS = ["id_consulta", "fecha_hora", "id_sesion", "hash_sha256", "longitud", "idioma",
            "probabilidad", "veredicto", "veredicto_modelo", "ajuste", "version_modelo",
            "tiempo_ms", "retroalimentacion"]

# Valores permitidos para la columna retroalimentacion
ACERTO, SE_EQUIVOCO = "acerto", "se_equivoco"


def huella(texto):
    """Huella SHA-256 del texto: identifica el correo sin guardarlo."""
    return hashlib.sha256(str(texto).encode("utf-8")).hexdigest()


def nuevo_id_sesion():
    """Identificador anónimo de la conversación (no está ligado a ninguna persona)."""
    return uuid.uuid4().hex[:12]


def registrar_consulta(texto, analisis, id_sesion, tiempo_ms, version_modelo, ruta=RUTA_REGISTRO):
    """Agrega una fila al registro y devuelve su id_consulta (para la retroalimentación).

    Si no puede escribir, devuelve None: el análisis ya se mostró y no se pierde nada más que el registro.
    """
    ruta = Path(ruta)
    fila = {
        "id_consulta": uuid.uuid4().hex,
        "fecha_hora": datetime.now().isoformat(timespec="seconds"),
        "id_sesion": id_sesion,
        "hash_sha256": huella(texto),
        "longitud": len(str(texto)),
        "idioma": analisis["idioma"],
        "probabilidad": round(float(analisis["probabilidad_phishing"]), 4),
        "veredicto": analisis["veredicto"],
        "veredicto_modelo": analisis["veredicto_modelo"],
        "ajuste": analisis["ajuste"] or "",
        "version_modelo": version_modelo,
        "tiempo_ms": round(float(tiempo_ms), 1),
        "retroalimentacion": "",
    }
    try:
        ruta.parent.mkdir(parents=True, exist_ok=True)      # en la nube la carpeta logs/ no existe al arrancar
        nuevo = not ruta.exists()
        with open(ruta, "a", newline="", encoding="utf-8") as f:
            escritor = csv.DictWriter(f, fieldnames=COLUMNAS)
            if nuevo:
                escritor.writeheader()
            escritor.writerow(fila)
    except OSError as error:
        _log.warning("No se pudo guardar la consulta en %s: %s", ruta, error)
        return None
    return fila["id_consulta"]


def registrar_retroalimentacion(id_consulta, valor, ruta=RUTA_REGISTRO):
    """Guarda 👍 (acerto) o 👎 (se_equivoco) en la fila de esa consulta. Devuelve True si la encontró."""
    if valor not in (ACERTO, SE_EQUIVOCO):
        raise ValueError(f"valor de retroalimentación no válido: {valor}")
    ruta = Path(ruta)
    if not ruta.exists():
        return False
    try:
        with open(ruta, newline="", encoding="utf-8") as f:
            filas = list(csv.DictReader(f))
        encontrada = False
        for fila in filas:
            if fila["id_consulta"] == id_consulta:
                fila["retroalimentacion"] = valor
                encontrada = True
        if encontrada:
            with open(ruta, "w", newline="", encoding="utf-8") as f:
                escritor = csv.DictWriter(f, fieldnames=COLUMNAS)
                escritor.writeheader()
                escritor.writerows(filas)
    except OSError as error:
        _log.warning("No se pudo guardar la opinión en %s: %s", ruta, error)
        return False
    return encontrada


def cargar_registro(ruta=RUTA_REGISTRO):
    """Lee el registro. Si no existe o no se puede leer, devuelve una tabla vacía (el panel lo indica)."""
    ruta = Path(ruta)
    if not ruta.exists():
        return pd.DataFrame(columns=COLUMNAS)
    try:
        df = pd.read_csv(ruta, dtype={"retroalimentacion": str, "ajuste": str}, keep_default_na=False)
    except (OSError, pd.errors.ParserError, pd.errors.EmptyDataError) as error:
        _log.warning("No se pudo leer el registro %s: %s", ruta, error)
        return pd.DataFrame(columns=COLUMNAS)
    df["fecha_hora"] = pd.to_datetime(df["fecha_hora"])
    return df


def resumen(df):
    """Indicadores para el panel de monitoreo."""
    total = len(df)
    con_opinion = df[df["retroalimentacion"].isin([ACERTO, SE_EQUIVOCO])] if total else df
    proporciones = df["veredicto"].value_counts(normalize=True) if total else pd.Series(dtype=float)
    return {
        "total": total,
        "sesiones": df["id_sesion"].nunique() if total else 0,
        "pct_phishing": float(proporciones.get("phishing", 0.0)),
        "pct_dudoso": float(proporciones.get("dudoso", 0.0)),
        "pct_legitimo": float(proporciones.get("legitimo", 0.0)),
        "tiempo_promedio_ms": float(df["tiempo_ms"].mean()) if total else 0.0,
        "con_retroalimentacion": len(con_opinion),
        "tasa_acierto": float((con_opinion["retroalimentacion"] == ACERTO).mean()) if len(con_opinion) else None,
    }


def consultas_por_dia(df):
    """Tabla fecha x veredicto con la cantidad de consultas, para el gráfico del panel."""
    if df.empty:
        return pd.DataFrame(columns=["phishing", "dudoso", "legitimo"])
    tabla = (df.assign(dia=df["fecha_hora"].dt.date)
               .pivot_table(index="dia", columns="veredicto", values="id_consulta", aggfunc="count", fill_value=0))
    return tabla.reindex(columns=["phishing", "dudoso", "legitimo"], fill_value=0)
