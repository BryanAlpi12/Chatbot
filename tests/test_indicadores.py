"""Cada indicador con un ejemplo que debe activarlo y uno que no, más las reglas R1 y R2."""

from pathlib import Path

import pandas as pd
import pytest

from src.clasificador import analizar_correo
from src.indicadores import ajustar_veredicto, detectar_indicadores, ids

RAIZ = Path(__file__).resolve().parents[1]

# (indicador, texto que lo activa, texto que no)
CASOS = [
    ("enlaces",
     "Revise su factura en https://www.ice.go.cr/facturas",
     "Te espero mañana en la oficina para revisar la factura."),
    ("enlaces",                                  # enlace mencionado sin URL visible
     "Ingrese a este enlace para validar sus datos.",
     "Ingrese a la oficina por la puerta principal."),
    ("enlace_sospechoso",
     "Verifique en http://bit.ly/3xYz9 su cuenta",
     "Verifique en https://www.bncr.fi.cr su cuenta"),
    ("enlace_sospechoso",
     "Ingrese a http://192.168.10.5/login",
     "Ingrese a https://www.ucr.ac.cr"),
    ("enlace_enganoso",
     '<a href="http://robo-datos.xyz/bcr">https://www.bancobcr.com</a>',
     '<a href="https://www.bancobcr.com/login">https://www.bancobcr.com</a>'),
    ("urgencia",
     "Su cuenta será suspendida en 24 horas si no actúa.",
     "Le recordamos que la reunión es el jueves."),
    ("urgencia",
     "URGENT: your account has been locked.",
     "Thanks for the update, see you on Monday."),
    ("solicita_datos",
     "Por favor confirme su usuario y contraseña en el formulario.",
     "Nunca le solicitaremos su contraseña por correo."),
    ("solicita_datos",
     "Please verify your identity and enter your credit card number.",
     "Your credit card statement is available in the app."),
    ("premio_dinero",
     "¡Felicidades! Usted ganó un premio de $5.000.",
     "Adjunto el informe del trimestre."),
    ("saludo_generico",
     "Estimado cliente, le informamos que...",
     "Hola Laura, te envío la presentación."),
    ("saludo_generico",
     "Dear customer, we noticed unusual activity.",
     "Dear Mark, thanks for the report."),
    ("adjunto",
     "Descargue el archivo factura_octubre.zip y ábralo.",
     "La factura llegará por correo postal."),
    ("canal_oficial",
     "Ingrese desde la aplicación móvil o la página oficial del banco.",
     "Ingrese desde el siguiente formulario."),
    ("canal_oficial",
     "Si no reconoce esta actividad, comuníquese mediante los canales oficiales.",
     "Si no reconoce esta actividad, responda a este mensaje."),
    ("enlaces",                                  # marcadores de enlace con otro texto
     "Please review your account using the link below:\n[FICTIONAL-LINK]",
     "Please review your account in the app."),
    ("secretismo",
     "I need your help with a confidential business matter. I cannot discuss the details by phone.",
     "This email and any attachments are confidential and intended solely for the addressee."),
    ("cambio_bancario",
     "Le informamos que tenemos nuevos datos bancarios. Use la cuenta adjunta para los próximos pagos.",
     "Le recordamos que su pago fue acreditado en la cuenta de siempre."),
    ("cambio_bancario",
     "Please note our new bank account details for all future payments.",
     "Your payment was received in our usual account."),
    ("sin_accion",
     "No additional action is required if your payment has already been completed.",
     "Additional action is required to complete your payment."),
    ("adjunto",
     "Please find attached your invoice for November.",
     "Your invoice for November is available in the app."),
    ("sin_accion",
     "No action is required from your side.",
     "Action is required: confirm your account."),
]


@pytest.mark.parametrize("indicador, positivo, negativo", CASOS)
def test_indicador_positivo_y_negativo(indicador, positivo, negativo):
    assert indicador in ids(detectar_indicadores(positivo)), positivo
    assert indicador not in ids(detectar_indicadores(negativo)), negativo


def test_cada_indicador_trae_mensaje_en_ambos_idiomas_y_evidencia():
    for ind in detectar_indicadores("Estimado cliente, su cuenta será bloqueada hoy. Ingrese a http://bit.ly/x "
                                    "y confirme su contraseña para reclamar su premio. Ver adjunto factura.zip"):
        assert ind["mensaje"]["es"] and ind["mensaje"]["en"] and ind["evidencia"]
        assert ind["tipo"] in {"riesgo", "confianza"}


def test_texto_vacio_no_rompe():
    assert detectar_indicadores("") == []
    assert detectar_indicadores(None) == []


# ---------------------------------------------------------------- reglas

def test_r1_pide_enviar_datos_por_correo_pasa_a_dudoso():
    ind = detectar_indicadores("Por favor responde este correo con tu número de cuenta IBAN y tu cédula.")
    assert ajustar_veredicto("legitimo", 0.06, ind) == ("dudoso", "R1")


def test_r1_no_se_activa_con_una_instruccion_de_ingreso():
    ind = detectar_indicadores("Ingresa a la aplicación con tu usuario y contraseña habituales.")
    assert ajustar_veredicto("legitimo", 0.10, ind) == ("legitimo", None)


def test_r1_nunca_baja_un_phishing():
    ind = detectar_indicadores("Responda con su contraseña.")
    assert ajustar_veredicto("phishing", 0.95, ind) == ("phishing", None)


def test_r2_canal_oficial_sin_enlaces_pasa_a_dudoso():
    ind = detectar_indicadores("Su estado de cuenta está disponible. Consúltelo desde la aplicación móvil.")
    assert ajustar_veredicto("phishing", 0.80, ind) == ("dudoso", "R2")


def test_r2_no_se_activa_si_hay_enlace_o_mucha_confianza():
    con_enlace = detectar_indicadores("Consúltelo desde la aplicación móvil o en http://bit.ly/abc")
    assert ajustar_veredicto("phishing", 0.80, con_enlace) == ("phishing", None)
    sin_enlace = detectar_indicadores("Consúltelo desde la aplicación móvil.")
    assert ajustar_veredicto("phishing", 0.99, sin_enlace) == ("phishing", None)


@pytest.mark.parametrize("caso", ["md12", "md13"])
def test_casos_dificiles_quedan_como_dudoso(caso):
    casos = pd.read_csv(RAIZ / "data" / "casos_prueba.csv").fillna("").set_index("id")
    resultado = analizar_correo(casos.loc[caso, "texto"])
    assert resultado["veredicto"] == "dudoso"
    assert resultado["indicadores"], "debe explicar con al menos un indicador"


def test_r3_nucleo_del_engano_mas_presion_pasa_a_dudoso():
    ind = detectar_indicadores("Congratulations! You have been selected. Provide your personal information "
                               "as soon as possible.")
    assert ajustar_veredicto("legitimo", 0.30, ind) == ("dudoso", "R3")


def test_r3_no_se_activa_sin_pedido_de_datos_ni_secreto():
    # urgencia + premio, pero no pide datos ni secreto: R3 no aplica
    ind = detectar_indicadores("Your refund was processed immediately.")
    assert ajustar_veredicto("legitimo", 0.20, ind) == ("legitimo", None)


def test_r2_no_atenua_si_hay_urgencia():
    ind = detectar_indicadores("Consulte desde la aplicación móvil. Su cuenta será bloqueada en 24 horas.")
    assert ajustar_veredicto("phishing", 0.80, ind) == ("phishing", None)


# ---------------------------------------------------------------- casos de la revisión del 11/11/2026

CORREO_ACTUALIZAR_PORTAL = ("Estimado colaborador, necesitamos actualizar los registros de nuestra empresa. Por favor, "
                            "ingrese al portal corporativo para verificar su información antes del viernes.")
CORREO_RRHH_LEGITIMO = ("Asunto: Recordatorio de actualización de datos\n\nEstimado colaborador:\n\nComo parte de nuestros "
                        "procesos administrativos, estaremos actualizando los registros de los empleados durante esta "
                        "semana.\n\nSi necesita modificar algún dato, puede comunicarse directamente con el departamento "
                        "de Recursos Humanos.\n\nNo es necesario realizar ninguna acción inmediata.\n\nSaludos cordiales,"
                        "\n\nDepartamento de Recursos Humanos")


def test_urgencia_negada_no_cuenta():
    assert "urgencia" not in ids(detectar_indicadores("No es necesario realizar ninguna acción inmediata."))
    assert "urgencia" not in ids(detectar_indicadores("Su cuenta no será suspendida."))
    assert "urgencia" in ids(detectar_indicadores("Su cuenta será suspendida."))


def test_sin_senales_concretas_no_se_afirma_phishing():
    r = analizar_correo(CORREO_ACTUALIZAR_PORTAL)
    assert r["veredicto"] == "dudoso" and r["ajuste"] == "R2"


def test_correo_que_no_pide_nada_es_legitimo():
    r = analizar_correo(CORREO_RRHH_LEGITIMO)
    assert r["veredicto"] == "legitimo" and r["ajuste"] == "R4"


def test_r4_no_libera_si_hay_alguna_senal_de_riesgo():
    ind = detectar_indicadores("No action is required. Review your account at http://bit.ly/x")
    assert ajustar_veredicto("phishing", 0.70, ind)[0] != "legitimo"


def test_adjunto_no_bloquea_r4():
    # Mencionar un adjunto no es señal fuerte: en el español de entrenamiento solo 22 % son phishing
    ind = detectar_indicadores("Please find attached your invoice. No additional action is required.")
    assert "adjunto" in ids(ind)
    assert ajustar_veredicto("phishing", 0.74, ind) == ("legitimo", "R4")


def test_bateria_t_sin_errores():
    """Batería T01-T06 (facturas, proveedores y comunicados internos): ningún error, como máximo dudoso."""
    casos = pd.read_csv(RAIZ / "data" / "casos_pruebas3.csv")
    errores = [c["id"] for _, c in casos.iterrows()
               if analizar_correo(c["texto"])["veredicto"] not in (c["esperado"], "dudoso")]
    assert errores == []


def test_la_evidencia_se_muestra_con_las_tildes_originales():
    texto = "Su cuenta será SUSPENDIDA. Envíe su contraseña y número de tarjeta. ¡Ganó un premio!"
    por_id = {i["id"]: i for i in detectar_indicadores(texto)}
    assert "Envíe su contraseña" in por_id["solicita_datos"]["evidencia"]
    assert "«Envíe su contraseña»" in por_id["solicita_datos"]["mensaje"]["es"]
    assert "Ganó" in por_id["premio_dinero"]["evidencia"]
    assert "suspendida" in por_id["urgencia"]["evidencia"]      # sin tilde que recuperar, y sin mayúsculas


# ================================================================ Fase 12: fraude financiero y BEC

from src.indicadores import evaluar_riesgo   # noqa: E402


def _ids(texto):
    return ids(detectar_indicadores(texto))


@pytest.mark.parametrize("detector, positivos, negativos", [
    ("solicitud_financiera",
     ["Necesito que realice una transferencia hoy.", "Favor tramitar el pago de las facturas pendientes.",
      "Please wire the funds to the account below.", "We have an outstanding invoice that must be paid."],
     ["La transferencia de conocimiento será el martes.", "El pago de la beca ya está disponible en su cuenta institucional.",
      "Con la app puedes hacer transferencias a cualquier banco.", "Thanks for the payment, see you next week."]),
    ("evasion_verificacion",
     ["Estoy en una reunión y no puedo atender llamadas.", "No me llame, respóndame solo por correo.",
      "I'm in a meeting and can't take calls right now.", "Please do not call, reply only by email."],
     ["La reunión de mañana se pasa a las 3 p. m.", "Me avisan por este medio si hay cambios.",
      "Call me if you have questions.", "The meeting notes are attached."]),
    ("autoridad",
     ["Saludos, Dirección General", "Mensaje del gerente general", "Sent on behalf of the CEO"],
     ["Saludos, Coordinación Académica", "El equipo de soporte", "The support team"]),
    ("verificacion_identidad",
     ["Es necesario validar tu identidad mediante el portal.", "Verifique su identidad para continuar.",
      "Necesitamos confirmar que la información de acceso a su cuenta sigue siendo válida.",
      "Please complete the identity confirmation process.", "Your current access session requires verification."],
     ["Explicamos los mecanismos para verificar tu identidad en los términos y condiciones.",
      "Header validation required for the build.", "Nunca le pediremos su contraseña.",
      "Revisa la plataforma para ver tus calificaciones."]),
])
def test_detectores_bec(detector, positivos, negativos):
    for texto in positivos:
        assert detector in _ids(texto), texto
    for texto in negativos:
        assert detector not in _ids(texto), texto


@pytest.mark.parametrize("texto", [
    "Por favor, mantenga esta solicitud confidencial.", "Keep this request confidential until Friday.",
])
def test_confidencialidad_ampliada(texto):
    assert "secretismo" in _ids(texto)


@pytest.mark.parametrize("texto", [
    "Necesito que lo haga antes de finalizar la jornada.", "Debe completarse para mantener habilitadas las funciones.",
    "Please send it by end of day.",
])
def test_urgencia_ampliada(texto):
    assert "urgencia" in _ids(texto)


@pytest.mark.parametrize("texto", ["Hoy tenemos reunión a las 3.", "Today is the team lunch."])
def test_hoy_y_today_sueltos_no_son_urgencia(texto):
    assert "urgencia" not in _ids(texto)


@pytest.mark.parametrize("texto", [
    "Le informamos que nuestra empresa ha actualizado sus datos bancarios.",
    "Las transferencias deberán realizarse a la nueva cuenta indicada.",
])
def test_cambio_de_cuenta_ampliado(texto):
    assert "cambio_bancario" in _ids(texto)


def test_cada_indicador_trae_nombre_fragmento_y_peso():
    texto = "Necesito que realice una transferencia antes de finalizar la jornada. Estoy en una reunión."
    for i in detectar_indicadores(texto):
        assert set(i["nombre"]) == {"es", "en"}
        assert i["fragmento"] and i["fragmento"] in texto       # la cita existe tal cual en el correo
        assert isinstance(i["peso"], int)


# ---------------------------------------------------------------- combinaciones (evaluar_riesgo)

def _decidir(texto, prob):
    return evaluar_riesgo(prob, detectar_indicadores(texto))


def test_r5_fraude_del_ceo_completo_es_phishing_aunque_el_modelo_diga_legitimo():
    texto = ("Necesito que realice una transferencia antes de finalizar la jornada. Estoy en una reunión y no "
             "puedo atender llamadas. Mantenga esta solicitud confidencial. Dirección General")
    assert _decidir(texto, 0.05) == ("phishing", "R5")


def test_r5_pedido_de_dinero_con_un_solo_agravante_es_dudoso():
    assert _decidir("Por favor realice la transferencia antes de finalizar la jornada.", 0.10) == ("dudoso", "R5")


def test_r5_la_autoridad_sola_no_agrava():
    assert _decidir("Favor realizar el pago del proveedor. Gerencia General", 0.10) == ("legitimo", None)


def test_r5_autoridad_suma_si_ya_hay_presion():
    assert _decidir("Realice el pago antes de finalizar la jornada. Gerencia General", 0.10) == ("phishing", "R5")


def test_r6_cambio_de_cuenta_siempre_es_al_menos_dudoso():
    assert _decidir("Utilizaremos una nueva cuenta bancaria para recibir los pagos.", 0.05) == ("dudoso", "R6")


def test_r7_verificacion_de_identidad():
    assert _decidir("Es necesario validar tu identidad mediante el portal de acceso.", 0.10) == ("dudoso", "R7")
    assert _decidir("Verifique su identidad en las próximas 24 horas.", 0.10) == ("phishing", "R7")


@pytest.mark.parametrize("texto", [
    "La transferencia de conocimiento entre equipos será el martes antes de finalizar la jornada.",
    "El pago de la beca ya está disponible en su cuenta institucional. Estoy en una reunión, hablamos luego.",
])
def test_trampas_no_activan_el_riesgo_compuesto(texto):
    assert _decidir(texto, 0.05) == ("legitimo", None)


def test_ninguna_regla_libera_un_correo_con_senal_de_riesgo():
    # Probabilidad baja del modelo, pero hay pedido de dinero con urgencia: nunca puede quedar legítimo
    veredicto, _ = _decidir("Realice el pago pendiente de inmediato.", 0.02)
    assert veredicto != "legitimo"


# ---------------------------------------------------------------- criterio de la Fase 12 con la batería

def test_criterio_fase12_en_la_bateria():
    from src.evaluar_bateria import cargar_bateria, evaluar
    r = evaluar(cargar_bateria()).set_index("id")
    assert r.loc["C12", "veredicto_final"] == "phishing"                         # M03, fraude del CEO
    for caso in ["C05", "C10", "C14", "C07", "C01"]:                              # M01, M05 y similares
        assert r.loc[caso, "veredicto_final"] in {"phishing", "dudoso"}, caso
    assert r.loc["C11", "veredicto_final"] == "legitimo"                         # M02 no sube
    assert r.loc["C15", "veredicto_final"] in {"legitimo", "dudoso"}             # M06 no sube a phishing
    assert not r["falso_negativo"].any() and not r["falso_positivo"].any()
