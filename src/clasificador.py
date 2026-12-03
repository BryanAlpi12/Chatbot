"""Carga el modelo final y analiza un correo.

Es el único lugar que sabe cómo se usa el modelo. La app y el chatbot solo llaman a
`analizar_correo(texto)` y reciben un diccionario con el veredicto y su explicación.
"""

import json
from functools import lru_cache
from pathlib import Path

import joblib
import numpy as np

from src.indicadores import _fragmento_original, detectar_indicadores, evaluar_riesgo
from src.preprocesamiento import PALABRAS_VACIAS_EN, detectar_idioma, limpiar_texto

CARPETA_MODELO = Path(__file__).resolve().parents[1] / "models" / "v2"

# Umbrales elegidos en el notebook 04 (sección 3): se decide con 0,5, pero entre 0,40 y 0,60
# el modelo acierta mucho menos (71 % en español contra 97 % fuera), así que ahí se dice "dudoso".
UMBRAL = 0.5
ZONA_DUDA = (0.40, 0.60)

# Un correo con menos palabras útiles que esto no da evidencia suficiente para el modelo.
MIN_PALABRAS = 5

# Palabras vacías que no se muestran como "influyentes": tienen peso en el modelo, pero
# decirle al usuario que "la", "esto" o "the" lo hizo sospechar no explica nada. Lista en español (sin
# tildes, como queda el texto limpio) más la de inglés de NLTK que ya usa la limpieza. Un término de dos
# palabras se oculta solo si las dos son vacías ("de seguridad" se muestra).
_PALABRAS_VACIAS = set("""
el la los las lo le les un una unos unas de del al a ante bajo con contra desde en entre hacia hasta para por
segun sin sobre tras y e o u ni que pero sino mas aunque porque pues como cuando donde mientras si no ya muy
tan tanto se su sus mi mis tu tus nuestro nuestra nuestros nuestras vuestro vuestra me te nos os yo usted ustedes
el ella ellos ellas este esta estos estas esto ese esa esos esas eso aquel aquella aquello cual cuales quien
quienes cuyo es son ser sera seran fue fueron era eran sido siendo esta estan estaba estar estado ha han he hemos
habia hay haber tiene tienen tener tengo hace hacer puede pueden poder todo toda todos todas otro otra otros
otras mismo misma algo alguno alguna nada cada ambos tambien solo aqui ahi alli asi bien medio vez
""".split()) | PALABRAS_VACIAS_EN


@lru_cache(maxsize=1)
def cargar_modelo():
    """Carga vectorizador, modelo y metadata una sola vez (lru_cache los guarda en memoria)."""
    vectorizador = joblib.load(CARPETA_MODELO / "tfidf.joblib")
    modelo = joblib.load(CARPETA_MODELO / "modelo.joblib")
    metadata = json.loads((CARPETA_MODELO / "metadata.json").read_text(encoding="utf-8"))
    return vectorizador, modelo, vectorizador.get_feature_names_out(), metadata


def version_modelo():
    return cargar_modelo()[3]["version"]


def texto_suficiente(texto):
    """True si, después de limpiar, quedan al menos MIN_PALABRAS palabras."""
    return len(limpiar_texto(texto).split()) >= MIN_PALABRAS


def veredicto_desde_probabilidad(prob):
    if ZONA_DUDA[0] <= prob < ZONA_DUDA[1]:
        return "dudoso"
    return "phishing" if prob >= UMBRAL else "legitimo"


def _es_vacia(termino):
    return all(p in _PALABRAS_VACIAS for p in termino.split())


def palabras_influyentes(vector, modelo, nombres, n=5):
    """Términos del correo que más movieron la decisión.

    En una regresión logística, el aporte de cada término es su valor TF-IDF en este
    correo por su coeficiente. Positivo empuja hacia phishing y negativo, hacia legítimo.
    Devuelve los `n` de mayor aporte en cada dirección.
    """
    fila = vector.tocoo()
    aportes = fila.data * modelo.coef_[0][fila.col]
    terminos = nombres[fila.col]
    orden = np.argsort(aportes)
    hacia_phishing = [(str(terminos[i]), round(float(aportes[i]), 3)) for i in orden[::-1]
                      if aportes[i] > 0 and not _es_vacia(terminos[i])][:n]
    hacia_legitimo = [(str(terminos[i]), round(float(aportes[i]), 3)) for i in orden
                      if aportes[i] < 0 and not _es_vacia(terminos[i])][:n]
    return hacia_phishing, hacia_legitimo


def analizar_correo(texto, n_palabras=5):
    """Analiza el texto de un correo y devuelve el veredicto con su explicación.

    Devuelve un diccionario:
        veredicto              "phishing" | "legitimo" | "dudoso"
        probabilidad_phishing  número entre 0 y 1
        palabras_influyentes   términos que empujaron hacia el veredicto: [(término, aporte), ...]
        palabras_hacia_phishing / palabras_hacia_legitimo   ambas direcciones, para explicar en detalle
        como_aparece           {término del vocabulario: cómo está escrito en el correo, con tildes}
        indicadores            señales detectadas con reglas (src/indicadores.py)
        veredicto_modelo       lo que dijo el modelo antes del ajuste por reglas
        ajuste                 None o la regla que cambió el veredicto, "R1" a "R7" (ver indicadores.evaluar_riesgo)
        idioma                 "es" | "en"
        texto_suficiente       False si el texto es demasiado corto para confiar en el modelo
    """
    vectorizador, modelo, nombres, _ = cargar_modelo()
    vector = vectorizador.transform([limpiar_texto(texto)])
    prob = float(modelo.predict_proba(vector)[0, 1])
    hacia_phishing, hacia_legitimo = palabras_influyentes(vector, modelo, nombres, n_palabras)
    veredicto_modelo = veredicto_desde_probabilidad(prob)
    indicadores = detectar_indicadores(texto)
    veredicto, ajuste = evaluar_riesgo(prob, indicadores, veredicto_modelo)
    # Cómo aparece cada término en el correo ("direccion general" -> "dirección general"), solo para mostrarlo.
    # Los marcadores (__url__...) y los pares que cruzan un signo de puntuación se dejan como están.
    como_aparece = {t: _fragmento_original(t, texto).lower() for t, _ in hacia_phishing + hacia_legitimo
                    if "__" not in t}
    return {
        "veredicto": veredicto,
        "probabilidad_phishing": prob,
        "palabras_influyentes": hacia_legitimo if veredicto == "legitimo" else hacia_phishing,
        "palabras_hacia_phishing": hacia_phishing,
        "palabras_hacia_legitimo": hacia_legitimo,
        "como_aparece": como_aparece,
        "indicadores": indicadores,
        "veredicto_modelo": veredicto_modelo,
        "ajuste": ajuste,
        "idioma": detectar_idioma(texto),
        "texto_suficiente": texto_suficiente(texto),
    }
