"""Pruebas de limpiar_texto: se eliminan los artefactos de fuente y se conservan los marcadores útiles."""

import pytest

from src.preprocesamiento import EMAIL, NUM, TEL, URL, detectar_idioma, limpiar_texto


# ---------------------------------------------------------------- marcadores que se conservan

@pytest.mark.parametrize("texto", [
    "Ingrese a https://bcr-seguro.xyz/login ahora",
    "Visite www.banco-falso.com para continuar",
    "Pague en bit.ly/abc123",
    "visit http www site com",            # URL "aplastada" del dataset en inglés
    "httpwwwcnncomfeedback",              # URL pegada sin separadores
])
def test_urls_se_convierten_en_marcador(texto):
    limpio = limpiar_texto(texto)
    assert URL in limpio
    assert "http" not in limpio.replace(URL, "") and "www" not in limpio


def test_un_enlace_aplastado_cuenta_una_sola_vez():
    assert limpiar_texto("visit http www hagpub com").split().count(URL) == 1


@pytest.mark.parametrize("texto", ["Escríbanos a soporte@banco.com", "contacto radishjmasonorg"])
def test_correos_se_convierten_en_marcador(texto):
    assert EMAIL in limpiar_texto(texto)


@pytest.mark.parametrize("texto", ["Llame al 8888-8888", "call 713 853 3989", "Llame al (713) 853-3989"])
def test_telefonos_se_convierten_en_marcador(texto):
    limpio = limpiar_texto(texto)
    assert TEL in limpio and not any(c.isdigit() for c in limpio)


def test_numeros_se_generalizan_y_los_miles_se_unen():
    assert limpiar_texto("Pague ¢1.200 de impuestos") == f"pague {NUM} de impuestos"


# ---------------------------------------------------------------- artefactos que se eliminan

@pytest.mark.parametrize("artefacto", ["enron", "vince", "kaminski", "louise", "hou", "ect", "opensuse", "houston", "daren"])
def test_nombres_propios_de_las_bases_se_eliminan(artefacto):
    assert artefacto not in limpiar_texto(f"Mensaje de {artefacto} sobre la reunión").split()


@pytest.mark.parametrize("texto", ["reunión el 25/10/2024 a las 10:30", "sent wed 21 aug 2002 105446 -0500",
                                   "informe de octubre de 2001", "meeting on monday may 3 2004"])
def test_fechas_anios_y_meses_se_eliminan(texto):
    limpio = limpiar_texto(texto).split()
    for prohibido in ["2024", "2002", "2001", "2004", "octubre", "aug", "wed", "monday", "1030"]:
        assert prohibido not in limpio


def test_encabezados_tecnicos_se_eliminan():
    texto = ("From: Juan <juan@empresa.com>\nTo: ana@empresa.com\nMessage-ID: <123@mail>\n"
             "X-Mailer: Outlook\nReceived: from mail.empresa.com\nAsunto: Reunión\nHola Ana, nos vemos mañana.")
    limpio = limpiar_texto(texto)
    for palabra in ["juan", "mailer", "outlook", "received", "message"]:
        assert palabra not in limpio.split()
    assert "nos vemos manana" in limpio


def test_separadores_de_listas_y_palabra_wrote_se_eliminan():
    limpio = limpiar_texto("John wrote: ____________ thanks for the list").split()
    assert "wrote" not in limpio and not any(set(t) == {"_"} for t in limpio)


# ---------------------------------------------------------------- normalización e idioma

def test_minusculas_sin_tildes_y_espacios_normalizados():
    assert limpiar_texto("  ¡Atención!   Su   CUENTA  será  bloqueada  ") == "atencion su cuenta sera bloqueada"


def test_palabras_vacias_en_ingles_se_quitan_solo_en_ingles():
    # Así venía el inglés de entrenamiento (sin "your", "the", "is"...)
    assert limpiar_texto("Your password will expire today, please confirm your account.") == \
        "password expire today please confirm account"
    # El español conserva sus palabras ("a", "no", "me" también son palabras vacías en inglés)
    assert limpiar_texto("No me llegó el paquete a tiempo") == "no me llego el paquete a tiempo"


@pytest.mark.parametrize("valor", [None, "", "   ", 12345])
def test_entradas_raras_no_rompen(valor):
    assert isinstance(limpiar_texto(valor), str)


def test_la_limpieza_es_estable_si_se_aplica_dos_veces():
    texto = "Estimado cliente, ingrese a https://x.xyz o llame al 8888-8888 antes del 25/10/2024."
    assert limpiar_texto(limpiar_texto(texto)) == limpiar_texto(texto)


@pytest.mark.parametrize("texto, esperado", [
    ("Hola, me llegó este correo", "es"),
    ("Your PayPal account has been limited", "en"),
    ("Estimado cliente, su cuenta será suspendida", "es"),
])
def test_detectar_idioma(texto, esperado):
    assert detectar_idioma(texto) == esperado


def test_detectar_idioma_sin_pistas_usa_el_valor_por_defecto():
    assert detectar_idioma("ok", por_defecto="en") == "en"
    assert detectar_idioma("asdf") == "es"
