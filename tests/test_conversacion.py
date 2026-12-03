"""Los 11 casos obligatorios de la Fase 6, más algunos de borde."""

import random
from pathlib import Path

import pandas as pd
import pytest

from src.conversacion import Estado, parece_correo, responder, separar_correo

RAIZ = Path(__file__).resolve().parents[1]
CASOS = pd.read_csv(RAIZ / "data" / "casos_prueba.csv").fillna("").set_index("id")

PHISHING = ("Asunto: Acción requerida en su cuenta. Estimado cliente, detectamos un intento de acceso no "
            "autorizado a su cuenta del BCR. Para evitar el bloqueo definitivo, ingrese a "
            "http://bcr-verificacion.xyz/login y confirme su usuario y contraseña en las próximas 24 horas.")
CORREO_UNIVERSIDAD = CASOS.loc["md07", "texto"]


@pytest.fixture
def rng():
    return random.Random(42)   # respuestas variadas, pero reproducibles en los tests


def test_casos_1_a_5_conversacion_completa(rng):
    estado = Estado()

    # 1. "hola" -> saludo
    r = responder("hola", estado, rng)
    assert r.intencion == "saludo"

    # 2. quiere analizar, sin correo -> pide el correo
    r = responder("hola me llegó este correo, será real o es phishing?", estado, rng)
    assert r.intencion == "quiere_analizar"
    assert estado.esperando_correo
    assert "correo" in r.texto.lower()

    # 3. pega un phishing -> veredicto phishing
    r = responder(PHISHING, estado, rng)
    assert r.intencion == "correo_pegado"
    assert r.analisis["veredicto"] == "phishing"
    assert "🚨" in r.texto
    assert not estado.esperando_correo

    # 4. "¿por qué?" -> explica el análisis anterior
    r = responder("¿por qué?", estado, rng)
    assert r.intencion == "por_que"
    assert "probabilidad" in r.texto and "Señales concretas" in r.texto

    # 5. "ya le di clic 😟" -> pasos de respuesta a incidentes
    r = responder("ya le di clic 😟", estado, rng)
    assert r.intencion == "ya_hice_clic"
    assert "contraseña" in r.texto.lower() and "banco" in r.texto.lower()


def test_caso_6_mensaje_mixto_separa_la_introduccion(rng):
    estado = Estado()
    r = responder("hola, me llegó esto: Estimado cliente, su cuenta será suspendida en 24 horas, "
                  "ingrese aquí http://bit.ly/verifica-cuenta", estado, rng)
    assert r.intencion == "mensaje_mixto"
    assert r.introduccion == "hola, me llegó esto"
    assert r.analisis["veredicto"] in {"phishing", "dudoso"}
    assert "Separé tu mensaje" in r.texto


def test_caso_7_correo_de_la_universidad_es_legitimo(rng):
    r = responder(CORREO_UNIVERSIDAD, Estado(), rng)
    assert r.analisis["veredicto"] == "legitimo"
    assert "✅" in r.texto


@pytest.mark.parametrize("caso", ["md12", "md13"])
def test_caso_8_casos_dificiles_quedan_dudosos_con_explicacion(caso, rng):
    r = responder(CASOS.loc[caso, "texto"], Estado(), rng)
    assert r.analisis["veredicto"] == "dudoso"
    assert "⚠️" in r.texto
    assert r.analisis["ajuste"] in {"R1", "R2"}


def test_caso_9_mensaje_en_ingles_responde_en_ingles(rng):
    estado = Estado()
    r = responder("Hi, I got this email, is it phishing?", estado, rng)
    assert r.intencion == "quiere_analizar"
    assert estado.idioma == "en"
    assert "paste" in r.texto.lower()
    r = responder(CASOS.loc["md09", "texto"], estado, rng)
    assert r.analisis["veredicto"] == "phishing"
    assert "advice" in r.texto.lower()


def test_caso_10_fuera_de_tema(rng):
    r = responder("cuál es la capital de Francia", Estado(), rng)
    assert r.intencion == "fuera_de_tema"


@pytest.mark.parametrize("mensaje, intencion", [("", "vacio"), ("   ", "vacio"), ("asdf", "fuera_de_tema")])
def test_caso_11_vacio_o_sin_sentido_no_rompe(mensaje, intencion, rng):
    r = responder(mensaje, Estado(), rng)
    assert r.intencion == intencion
    assert r.texto


# ---------------------------------------------------------------- casos de borde

def test_por_que_sin_analisis_previo(rng):
    r = responder("¿por qué?", Estado(), rng)
    assert r.intencion == "por_que" and "Todavía no" in r.texto


def test_si_despues_de_la_oferta_da_los_pasos(rng):
    estado = Estado()
    responder(PHISHING, estado, rng)
    r = responder("sí", estado, rng)
    assert r.intencion == "que_hago"


def test_otro_correo_reinicia(rng):
    estado = Estado()
    responder(PHISHING, estado, rng)
    r = responder("quiero analizar otro", estado, rng)
    assert r.intencion == "otro_correo"
    assert estado.esperando_correo and estado.ultimo_analisis is None


def test_reportar_no_inventa_contactos(rng):
    r = responder("¿dónde lo reporto?", Estado(), rng)
    assert r.intencion == "reportar"
    assert "http" not in r.texto and not any(c.isdigit() for c in r.texto)


def test_relato_largo_no_se_confunde_con_correo(rng):
    estado = Estado(esperando_correo=True)
    r = responder("ya le di clic al enlace que me mandaron ayer y puse mi contraseña del banco, "
                  "estoy muy preocupado porque no sé si me van a robar la plata de la cuenta", estado, rng)
    assert r.intencion == "ya_hice_clic"


def test_correo_corto_cuando_se_esperaba_uno(rng):
    estado = Estado(esperando_correo=True)
    r = responder("Hola Ana, te adjunto el informe del trimestre para revisarlo.", estado, rng)
    assert r.intencion == "correo_pegado"     # 10 palabras: con esperando_correo se analiza


def test_ok_no_cambia_el_idioma(rng):
    estado = Estado()
    responder("Hello, can you help me?", estado, rng)
    responder("ok", estado, rng)
    assert estado.idioma == "en"


def test_heuristicas_de_correo():
    assert not parece_correo("hola me llegó este correo, será real o es phishing?")
    assert parece_correo("Estimado cliente, su cuenta será suspendida, ingrese a http://x.xyz")
    assert separar_correo("Asunto: Aviso importante de su cuenta. Estimado cliente, por favor revise.")[0] is None


def test_fuera_de_tema_mientras_espera_un_correo(rng):
    estado = Estado(esperando_correo=True)
    r = responder("cuál es la capital de Francia", estado, rng)
    assert r.intencion == "fuera_de_tema"
    assert "correo" in r.texto.lower()


def test_porcentajes_extremos_no_dicen_100():
    from src.conversacion import porcentaje
    assert porcentaje(0.9996) == ">99 %" and porcentaje(0.001) == "<1 %" and porcentaje(0.84) == "84 %"


# ---------------------------------------------------------------- correos de "pruebas 2"

PRUEBAS2 = pd.read_csv(RAIZ / "data" / "casos_pruebas2.csv")


@pytest.mark.parametrize("texto", ["Hello,\nWe attempted to deliver your package today, but additional information "
                                   "is required.\nPlease confirm your delivery details.\n[FICTIONAL-LINK]\nThank you",
                                   "Buenos días:\nNuestro sistema registra una factura pendiente asociada a su cuenta. "
                                   "Le solicitamos revisar el documento adjunto.\nDepartamento de Cobros"])
def test_saludo_inicial_no_se_separa_del_correo(texto, rng):
    r = responder(texto, Estado(), rng)
    assert r.intencion == "correo_pegado" and r.introduccion is None


def test_todos_los_correos_de_pruebas2_se_analizan(rng):
    for _, caso in PRUEBAS2.iterrows():
        r = responder(caso["texto"], Estado(), rng)
        assert r.analisis is not None, caso["id"]


def test_regresion_pruebas2(rng):
    """Línea base con v2.1: 23 correctos, 9 dudosos y 2 errores (P07 y P10).
    Si un cambio empeora esto, el test falla."""
    errores = []
    for _, caso in PRUEBAS2.iterrows():
        v = responder(caso["texto"], Estado(), rng).analisis["veredicto"]
        if v not in (caso["esperado"], "dudoso"):
            errores.append(caso["id"])
    assert len(errores) <= 2, errores


@pytest.mark.parametrize("texto", [
    "Hola Laura, te envío la presentación del avance del proyecto para que la revises antes del jueves.",
    "Felicidades, ganó un premio de $5.000. Haga clic aquí y envíe sus datos bancarios para reclamarlo.",
])
def test_correos_cortos_sin_encabezados_se_analizan(texto, rng):
    assert responder(texto, Estado(), rng).intencion == "correo_pegado"


def test_todos_los_casos_de_la_bateria_pasan_por_el_chat(rng):
    """Cada regla que puede aplicar evaluar_riesgo() tiene su explicación, y ningún caso rompe el chat."""
    from src.conversacion import MOTIVO_AJUSTE
    from src.evaluar_bateria import cargar_bateria, texto_del_caso
    assert {"R1", "R2", "R3", "R4", "R5", "R6", "R7"} <= set(MOTIVO_AJUSTE)
    for _, caso in cargar_bateria().iterrows():
        # Flujo normal: el usuario ya dijo que quiere revisar un correo. Pegados sin contexto, los correos muy
        # cortos (nb08, 18 palabras) se confunden con un saludo: pendiente para la Fase 12.5.
        r = responder(texto_del_caso(caso), Estado(esperando_correo=True), rng)
        assert r.analisis is not None, caso["id"]
        assert responder("¿por qué?", Estado(ultimo_analisis=r.analisis, idioma=caso["idioma"]), rng).texto
