"""Pruebas del clasificador: forma del resultado y equivalencia con el notebook 02b."""

from pathlib import Path

import pandas as pd
import pytest

from src.clasificador import ZONA_DUDA, analizar_correo, veredicto_desde_probabilidad

RAIZ = Path(__file__).resolve().parents[1]


def test_resultado_tiene_la_forma_esperada():
    r = analizar_correo("Estimado cliente, su cuenta será suspendida. Ingrese a http://x.xyz y confirme su clave.")
    assert set(r) >= {"veredicto", "probabilidad_phishing", "palabras_influyentes", "indicadores", "idioma"}
    assert r["veredicto"] in {"phishing", "legitimo", "dudoso"}
    assert 0 <= r["probabilidad_phishing"] <= 1
    assert r["idioma"] == "es"
    assert all(isinstance(p, str) and isinstance(a, float) for p, a in r["palabras_influyentes"])


def test_predicciones_identicas_al_notebook_02b():
    # El notebook 02b guardó la probabilidad de v2 para cada caso de prueba.
    casos = pd.read_csv(RAIZ / "reports" / "casos_prueba_v1_v2.csv").fillna("")
    for _, caso in casos.iterrows():
        prob = analizar_correo(caso["texto"])["probabilidad_phishing"]
        assert prob == pytest.approx(caso["prob_v2"], abs=1e-12), caso["id"]


@pytest.mark.parametrize("prob, esperado", [
    (0.05, "legitimo"), (0.39, "legitimo"), (ZONA_DUDA[0], "dudoso"), (0.5, "dudoso"),
    (0.59, "dudoso"), (ZONA_DUDA[1], "phishing"), (0.97, "phishing"),
])
def test_zona_de_duda(prob, esperado):
    assert veredicto_desde_probabilidad(prob) == esperado


def test_texto_corto_se_marca_como_insuficiente():
    assert analizar_correo("Hola, ¿cómo estás?")["texto_suficiente"] is False
    assert analizar_correo("")["texto_suficiente"] is False
