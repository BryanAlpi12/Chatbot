"""La batería local está bien formada y el evaluador funciona (sin escribir archivos)."""

from src.evaluar_bateria import (VEREDICTOS, aciertos_por_categoria, cargar_bateria, evaluar, matriz_confusion,
                                 metricas, texto_del_caso)

CATEGORIAS = {"credenciales", "bec", "cambio_cuenta", "paquete", "premio", "verificacion_identidad",
              "transaccional", "institucional", "comercial", "otro"}


def test_la_bateria_esta_bien_formada():
    b = cargar_bateria()
    assert list(b.columns) == ["id", "asunto", "cuerpo", "etiqueta", "categoria", "idioma", "fuente", "notas"]
    assert b["id"].is_unique
    assert set(b["etiqueta"]) <= {"phishing", "legitimo"}
    assert set(b["categoria"]) <= CATEGORIAS
    assert set(b["idioma"]) <= {"es", "en"}
    assert set(b["fuente"]) <= {"real_anonimizado", "ejemplo_publico", "redactado_equipo"}
    assert not b["cuerpo"].str.contains("�").any()       # sin caracteres dañados por la codificación


def test_el_texto_lleva_el_asunto_en_su_idioma():
    assert texto_del_caso({"asunto": "Hola", "cuerpo": "x", "idioma": "es"}).startswith("Asunto: Hola")
    assert texto_del_caso({"asunto": "Hi", "cuerpo": "x", "idioma": "en"}).startswith("Subject: Hi")
    assert texto_del_caso({"asunto": "", "cuerpo": "solo cuerpo", "idioma": "es"}) == "solo cuerpo"


def test_el_evaluador_cuadra():
    r = evaluar(cargar_bateria())
    m = metricas(r)
    matriz = matriz_confusion(r)
    assert list(matriz.columns) == VEREDICTOS
    assert matriz.to_numpy().sum() == m["casos"] == len(r)
    assert aciertos_por_categoria(r)["casos"].sum() == len(r)
    assert m["falsos_negativos"] == matriz.loc["phishing", "legitimo"]
