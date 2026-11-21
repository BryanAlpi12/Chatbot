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


# ---------------------------------------------------------------- prueba de humo

CASOS = pd.read_csv(RAIZ / "data" / "casos_prueba.csv").fillna("")


@pytest.mark.parametrize("caso", CASOS[CASOS["conjunto"] == "notebook 02"].to_dict("records"), ids=lambda c: c["id"])
def test_humo_12_correos_costarricenses(caso):
    """Los 12 correos escritos por Bryan (notebook 02) deben seguir bien clasificados con el modelo final."""
    assert analizar_correo(caso["texto"])["veredicto"] == caso["esperado"]


@pytest.mark.parametrize("caso", CASOS[(CASOS["conjunto"] == "Correos.md") & (CASOS["esperado"] != "corto")]
                         .to_dict("records"), ids=lambda c: c["id"])
def test_humo_correos_md(caso):
    """Los casos de Correos.md: correctos, y los 2 difíciles al menos como "dudoso"."""
    veredicto = analizar_correo(caso["texto"])["veredicto"]
    permitido = {caso["esperado"], "dudoso"} if caso["nota"] else {caso["esperado"]}
    assert veredicto in permitido


def test_el_modelo_cargado_es_la_version_final():
    from src.clasificador import cargar_modelo
    metadata = cargar_modelo()[3]
    assert metadata["version"] == "v2.1"
    assert metadata["metricas"]["prueba"]["es"]["f1"] > 0.95 and metadata["metricas"]["prueba"]["en"]["f1"] > 0.98
