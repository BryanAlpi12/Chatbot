"""Fase 12.4: las explicaciones solo citan lo que existe en el correo y nunca quedan vacías."""

import random
import re
from pathlib import Path

import pandas as pd
import pytest

from src.clasificador import cargar_modelo
from src.conversacion import (Estado, explicacion_detallada, lineas_indicadores, lineas_palabras, responder,
                              senales_ausentes)
from src.evaluar_bateria import cargar_bateria, texto_del_caso
from src.preprocesamiento import limpiar_texto

RAIZ = Path(__file__).resolve().parents[1]
BATERIA = [texto_del_caso(c) for _, c in cargar_bateria().iterrows()]
PRUEBAS2 = pd.read_csv(RAIZ / "data" / "casos_pruebas2.csv")["texto"].tolist()
CORREOS = BATERIA + PRUEBAS2
_RE_CITA = re.compile(r"«([^»]+)»|“([^”]+)”")


def _analizar(texto):
    r = responder(texto, Estado(esperando_correo=True), random.Random(0))
    assert r.analisis is not None
    return r


@pytest.mark.parametrize("texto", CORREOS)
def test_toda_cita_existe_en_el_correo(texto):
    r = _analizar(texto)
    explicacion = "\n".join([r.texto, explicacion_detallada(r.analisis, "es"), explicacion_detallada(r.analisis, "en")]
                            + lineas_indicadores(r.analisis, "es") + lineas_indicadores(r.analisis, "en"))
    citas = [a or b for a, b in _RE_CITA.findall(explicacion)]
    for cita in citas:
        assert cita.lower() in texto.lower(), f"cita inventada: {cita!r}"
    for i in r.analisis["indicadores"]:
        assert i["fragmento"].lower() in texto.lower(), i["id"]


@pytest.mark.parametrize("texto", CORREOS)
def test_nunca_afirma_que_falta_una_senal_que_si_esta(texto):
    analisis = _analizar(texto).analisis
    ausentes = senales_ausentes(analisis, "es")
    nombres_ausentes = {"solicita_datos": "pedidos de datos", "solicitud_financiera": "pedidos de dinero",
                        "enlaces": "enlaces", "urgencia": "urgencia", "premio_dinero": "premios"}
    for i in analisis["indicadores"]:
        if i["id"] in nombres_ausentes:
            assert nombres_ausentes[i["id"]] not in ausentes, i["id"]


@pytest.mark.parametrize("texto", CORREOS)
def test_ninguna_seccion_queda_vacia(texto):
    analisis = _analizar(texto).analisis
    for idioma in ["es", "en"]:
        for lineas in [lineas_indicadores(analisis, idioma), lineas_palabras(analisis, idioma)]:
            assert lineas and all(l.strip() for l in lineas)


def test_secciones_vacias_tienen_texto_explicito():
    analisis = {"indicadores": [], "palabras_hacia_phishing": [], "palabras_hacia_legitimo": []}
    assert lineas_indicadores(analisis, "es")[0].startswith("No encontré señales de reglas")
    assert "no destacó palabras" in lineas_palabras(analisis, "es")[0]


@pytest.mark.parametrize("texto", BATERIA)
def test_palabras_del_modelo_estan_en_el_correo_y_el_aporte_es_tfidf_por_coeficiente(texto):
    analisis = _analizar(texto).analisis
    vectorizador, modelo, nombres, _ = cargar_modelo()
    limpio = limpiar_texto(texto)
    vector = vectorizador.transform([limpio]).toarray()[0]
    # Los términos tal como los arma el TF-IDF (descarta palabras de una letra, como la "p" de "p. m.")
    analizador = vectorizador.build_analyzer()
    terminos_del_correo = set(analizador(limpio))
    indice = {t: i for i, t in enumerate(nombres)}
    for termino, aporte in analisis["palabras_hacia_phishing"] + analisis["palabras_hacia_legitimo"]:
        assert termino in terminos_del_correo, termino                       # está en el correo limpio
        j = indice[termino]
        assert aporte == pytest.approx(vector[j] * modelo.coef_[0][j], abs=1e-3)
    for linea in lineas_palabras(analisis, "es") + lineas_palabras(analisis, "en"):
        assert "__" not in linea                                             # sin marcadores internos
