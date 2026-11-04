import re
import unicodedata
from pathlib import Path

import joblib
import numpy as np
import streamlit as st

BASE = Path(__file__).parent


@st.cache_resource
def cargar():
    vec = joblib.load(BASE / "models" / "tfidf_bilingue.joblib")
    modelo = joblib.load(BASE / "models" / "modelo_bilingue.joblib")
    return vec, modelo, vec.get_feature_names_out()


vectorizer, modelo, NOMBRES = cargar()


def normalizar(t):
    t = unicodedata.normalize("NFKD", str(t).lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = re.sub(r"[^a-z0-9\s]", " ", t)
    return " ".join(t.split())

IGNORAR = {"el", "la", "los", "las", "de", "del", "al", "que", "en", "y", "a",
           "un", "una", "por", "con", "para", "se", "lo", "este", "esta",
           "the", "of", "to", "and", "in", "is"}


def es_relleno(t):
    return all(p in IGNORAR for p in t.split())

def analizar(texto):
    limpio = normalizar(texto)
    x = vectorizer.transform([limpio])
    prob = float(modelo.predict_proba(x)[0][1])
    fila = x.tocoo()
    contrib = fila.data * modelo.coef_[0][fila.col]
    terminos = NOMBRES[fila.col]
    orden = np.argsort(contrib)
    a_legitimo = [terminos[i] for i in orden
                  if contrib[i] < 0 and not es_relleno(terminos[i])][:5]
    a_phishing = [terminos[i] for i in orden[::-1]
                  if contrib[i] > 0 and not es_relleno(terminos[i])][:5]
    return limpio, prob, a_phishing, a_legitimo


def responder(texto):
    limpio, prob, a_phishing, a_legitimo = analizar(texto)
    if len(limpio.split()) < 5:
        return "El texto es muy corto para analizarlo. Pega el correo completo, con asunto y cuerpo."
    if prob >= 0.5:
        veredicto = f"⚠️ **Probable phishing** ({prob:.0%} de probabilidad)"
    else:
        veredicto = f"✅ **Parece legítimo** ({1 - prob:.0%} de confianza)"
    partes = [veredicto]
    if a_phishing:
        partes.append("Palabras que empujaron hacia phishing: " + ", ".join(f"`{p}`" for p in a_phishing))
    if a_legitimo:
        partes.append("Palabras que empujaron hacia legítimo: " + ", ".join(f"`{p}`" for p in a_legitimo))
    partes.append(
        "_Este es un prototipo y puede equivocarse. Si tienes dudas, no hagas clic en enlaces "
        "ni entregues datos, y confirma con la entidad por otro medio._"
    )
    return "\n\n".join(partes)


st.set_page_config(page_title="Detector de phishing", page_icon="🛡️")
st.title("Detector de phishing")
st.caption("Pega el texto de un correo, en español o inglés, y el modelo estimará si es phishing.")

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