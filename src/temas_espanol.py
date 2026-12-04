"""Qué tipo de correo en español detecta bien el modelo: aciertos por tema.

Ejecutar desde la raíz del repo (necesita los datasets, ver data/README.md):
    python -m src.temas_espanol        # escribe reports/deteccion_por_tema_es.csv

Usa los correos en español de validación y prueba (418) y el modelo solo, sin reglas. El tema se asigna con
palabras clave, así que un correo puede caer en varios temas (por ejemplo, banco + actualizar datos). Con grupos
pequeños (menos de unos 10 correos) el porcentaje es solo una tendencia.
"""

from pathlib import Path

import pandas as pd

from src.clasificador import UMBRAL, cargar_modelo
from src.entrenar import cargar_datos
from src.preprocesamiento import limpiar_texto

RUTA_SALIDA = Path(__file__).resolve().parents[1] / "reports" / "deteccion_por_tema_es.csv"

# Palabras clave de cada tema (expresiones regulares sobre el texto en minúsculas).
TEMAS = {
    "banco o tarjeta": r"\bbanc|tarjeta|\bbac\b|bcr|davivienda|santander|bbva",
    "cuenta suspendida o bloqueada": r"suspend|bloque|desactiv|restring",
    "contraseña o acceso": r"contrase|clave|acceso|inicio de sesi|credencial",
    "actualizar o verificar datos": r"actualiz|verific|confirm",
    "paquetes y envíos": r"paquete|env[ií]o|correos de|dhl|entrega",
    "premios, sorteos y regalos": r"premio|sorteo|ganad|regalo|gratis",
    "facturas y pagos": r"factura|pago|cobro|deuda|reembolso",
    "hacienda y gobierno": r"hacienda|tribut|impuesto|gobierno|ministerio|seguridad social",
    "trabajo y RR. HH.": r"empleo|trabajo|vacante|n[oó]mina|recursos humanos",
    "transferencias y dinero urgente": r"transferen|giro|wire",
}


def tabla_por_tema():
    vectorizador, modelo, _, _ = cargar_modelo()
    datos = cargar_datos()
    entreno = datos["train"][datos["train"]["idioma"] == "es"]
    evaluados = pd.concat([datos["val"], datos["test"]])
    evaluados = evaluados[evaluados["idioma"] == "es"].copy()
    evaluados["prob"] = modelo.predict_proba(vectorizador.transform(evaluados["texto"].map(limpiar_texto)))[:, 1]

    filas = []
    for tema, patron in TEMAS.items():
        en_entreno = entreno["texto"].str.lower().str.contains(patron)
        en_eval = evaluados["texto"].str.lower().str.contains(patron)
        phishing = evaluados[en_eval & (evaluados["label"] == 1)]
        legitimos = evaluados[en_eval & (evaluados["label"] == 0)]
        filas.append({
            "tema": tema,
            "phishing_entrenamiento": int((en_entreno & (entreno["label"] == 1)).sum()),
            "phishing_evaluados": len(phishing),
            "phishing_detectados": round(float((phishing["prob"] >= UMBRAL).mean()), 3) if len(phishing) else None,
            "legitimos_evaluados": len(legitimos),
            "legitimos_bien": round(float((legitimos["prob"] < UMBRAL).mean()), 3) if len(legitimos) else None,
        })
    return pd.DataFrame(filas)


def main():
    tabla = tabla_por_tema()
    tabla.to_csv(RUTA_SALIDA, index=False)
    print(tabla.to_string(index=False))
    print(f"\nGuardado: {RUTA_SALIDA.relative_to(RUTA_SALIDA.parents[1])}")


if __name__ == "__main__":
    main()
