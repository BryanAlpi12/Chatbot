"""Interfaz de chat en Streamlit. Solo muestra cosas: la lógica vive en src/.

Ejecutar con:  streamlit run app.py
"""

import streamlit as st

from src.clasificador import version_modelo
from src.conversacion import Estado, lineas_indicadores, lineas_palabras, porcentaje, responder

# Correos inventados para probar el bot desde la barra lateral
EJEMPLOS = {
    "🚨 Ejemplo de phishing": (
        "Asunto: Aviso de seguridad de su cuenta\n\nEstimado cliente:\n\nDetectamos un acceso inusual a su "
        "Banca Digital. Para evitar el bloqueo de su cuenta, ingrese en las próximas 24 horas a "
        "http://banca-segura-verificacion.xyz/login y confirme su usuario, contraseña y número de tarjeta.\n\n"
        "Atentamente,\nDepartamento de Seguridad"),
    "✅ Ejemplo legítimo": (
        "Asunto: Recordatorio de entrega del proyecto\n\nHola Daniela:\n\nTe recuerdo que el avance del proyecto "
        "se entrega el viernes en la plataforma del curso. Si tienes dudas, escríbeme o pasa por la oficina en el "
        "horario de consulta.\n\nSaludos,\nProf. Ramírez"),
}

BIENVENIDA = ("¡Hola! 👋 Soy tu asistente contra el phishing. Pégame el texto de un correo sospechoso "
              "(asunto y cuerpo) y te digo si parece fraude y por qué. También puedes escribirme en inglés.")


def nueva_conversacion():
    st.session_state.estado = Estado()
    st.session_state.mensajes = [{"rol": "assistant", "texto": BIENVENIDA}]


def mostrar_respuesta(respuesta, idioma):
    """Dibuja una respuesta del bot. Si trae un análisis, usa barra y desplegables."""
    if respuesta.analisis is None:
        st.markdown(respuesta.texto)
        return
    es = idioma == "es"
    st.markdown(respuesta.encabezado)
    prob = respuesta.analisis["probabilidad_phishing"]
    st.progress(prob, text=f"{'Probabilidad de phishing' if es else 'Phishing probability'}: {porcentaje(prob)}")
    with st.expander("🔎 Señales que encontré" if es else "🔎 Signals I found"):
        st.markdown("\n".join(f"- {l}" for l in lineas_indicadores(respuesta.analisis, idioma)))
    with st.expander("⚖️ Palabras que más pesaron" if es else "⚖️ Words that weighed most"):
        st.markdown("\n\n".join(lineas_palabras(respuesta.analisis, idioma)))
    st.markdown(respuesta.cierre)


def procesar(mensaje):
    st.session_state.mensajes.append({"rol": "user", "texto": mensaje})
    estado = st.session_state.estado
    respuesta = responder(mensaje, estado)
    # Se guarda el idioma con el que se respondió, para volver a dibujarla igual
    st.session_state.mensajes.append({"rol": "assistant", "respuesta": respuesta, "idioma": estado.idioma})


# ------------------------------------------------------------------ página

st.set_page_config(page_title="Asistente antiphishing", page_icon="🛡️")
if "estado" not in st.session_state:
    nueva_conversacion()

with st.sidebar:
    st.header("🛡️ Asistente antiphishing")
    if st.button("🔄 Nueva conversación", use_container_width=True):
        nueva_conversacion()
    st.subheader("Prueba con un ejemplo")
    for nombre, texto in EJEMPLOS.items():
        if st.button(nombre, use_container_width=True):
            st.session_state.pendiente = texto
    st.divider()
    st.warning("**Aviso:** esta es una herramienta de apoyo y puede equivocarse. Ante la duda, verifica con la "
               "entidad por un canal oficial (su app, su página o su número oficial), nunca con los datos del correo.")
    st.caption(f"Modelo {version_modelo()} · TF-IDF + regresión logística · funciona sin internet")

st.title("¿Es phishing?")
st.caption("Conversa con el asistente o pega un correo, en español o inglés.")

for m in st.session_state.mensajes:
    with st.chat_message(m["rol"]):
        if m["rol"] == "user":
            st.text(m["texto"][:3000])     # como texto plano: un correo pegado no debe interpretarse como markdown
        elif "respuesta" in m:
            mostrar_respuesta(m["respuesta"], m["idioma"])
        else:
            st.markdown(m["texto"])

entrada = st.chat_input("Escribe un mensaje o pega un correo…")
mensaje = entrada or st.session_state.pop("pendiente", None)
if mensaje:
    procesar(mensaje)
    st.rerun()   # vuelve a dibujar la página con el nuevo intercambio
