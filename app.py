"""Interfaz de Streamlit. Solo muestra cosas: toda la lógica vive en src/."""

import streamlit as st

from src.clasificador import analizar_correo, version_modelo

TITULOS = {
    "phishing": "🚨 **Probable phishing**",
    "dudoso": "⚠️ **Dudoso: no estoy seguro**",
    "legitimo": "✅ **Parece legítimo**",
}


def responder(texto):
    resultado = analizar_correo(texto)
    if not resultado["texto_suficiente"]:
        return "El texto es muy corto para analizarlo. Pega el correo completo, con asunto y cuerpo."
    prob = resultado["probabilidad_phishing"]
    partes = [f"{TITULOS[resultado['veredicto']]} ({prob:.0%} de probabilidad de phishing)"]
    indicadores = resultado["indicadores"]
    if indicadores:
        partes.append("**Señales que encontré:**\n" + "\n".join(
            f"- {'🟢' if i['tipo'] == 'confianza' else '🔴'} {i['mensaje']['es']}" for i in indicadores))
    else:
        partes.append("No encontré señales concretas como enlaces, urgencia o pedidos de datos.")
    if resultado["ajuste"]:
        partes.append(f"_El modelo decía «{resultado['veredicto_modelo']}», pero estas señales "
                      "justifican marcarlo como dudoso._")
    if resultado["palabras_hacia_phishing"]:
        partes.append("Palabras que empujaron hacia phishing: "
                      + ", ".join(f"`{p}`" for p, _ in resultado["palabras_hacia_phishing"]))
    if resultado["palabras_hacia_legitimo"]:
        partes.append("Palabras que empujaron hacia legítimo: "
                      + ", ".join(f"`{p}`" for p, _ in resultado["palabras_hacia_legitimo"]))
    partes.append(
        "_Este es un prototipo y puede equivocarse. Si tienes dudas, no hagas clic en enlaces "
        "ni entregues datos, y confirma con la entidad por otro medio._"
    )
    return "\n\n".join(partes)


st.set_page_config(page_title="Detector de phishing", page_icon="🛡️")
st.title("Detector de phishing")
st.caption("Pega el texto de un correo, en español o inglés, y el modelo estimará si es phishing. "
           f"Modelo {version_modelo()}.")

if "mensajes" not in st.session_state:
    st.session_state.mensajes = [
        {"rol": "assistant", "texto": "Hola. Pega aquí el texto del correo que quieres revisar."}
    ]

for m in st.session_state.mensajes:
    with st.chat_message(m["rol"]):
        st.markdown(m["texto"])

entrada = st.chat_input("Pega el texto del correo...")
if entrada:
    st.session_state.mensajes.append({"rol": "user", "texto": entrada})
    with st.chat_message("user"):
        st.text(entrada[:1000])
    respuesta = responder(entrada)
    st.session_state.mensajes.append({"rol": "assistant", "texto": respuesta})
    with st.chat_message("assistant"):
        st.markdown(respuesta)
