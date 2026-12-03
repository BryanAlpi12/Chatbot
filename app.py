"""Interfaz de chat en Streamlit. Solo muestra cosas: la lógica vive en src/.

Ejecutar con:  streamlit run app.py
"""

import time

import altair as alt
import pandas as pd
import streamlit as st

from src.clasificador import cargar_modelo, version_modelo
from src.conversacion import Estado, lineas_indicadores, lineas_palabras, responder
from src.monitoreo import (ACERTO, SE_EQUIVOCO, cargar_registro, consultas_por_dia, nuevo_id_sesion,
                           registrar_consulta, registrar_retroalimentacion, resumen)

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

# Colores de estado (reservados para estado, siempre acompañados de emoji y etiqueta)
ETIQUETAS = {"phishing": "🚨 Phishing", "dudoso": "⚠️ Dudoso", "legitimo": "✅ Legítimo"}
COLORES = {"phishing": "#d03b3b", "dudoso": "#fab219", "legitimo": "#0ca30c"}


@st.cache_resource(show_spinner="Cargando el modelo…")
def modelo_en_memoria():
    """Carga el modelo una sola vez por servidor y lo comparten todas las conversaciones.

    cargar_modelo() ya guarda el resultado con lru_cache dentro de src/ (que no depende de Streamlit);
    st.cache_resource lo deja explícito para Streamlit y muestra un aviso mientras carga la primera vez.
    """
    return cargar_modelo()


def nueva_conversacion():
    st.session_state.estado = Estado()
    st.session_state.id_sesion = nuevo_id_sesion()
    st.session_state.mensajes = [{"rol": "assistant", "texto": BIENVENIDA}]


def guardar_opinion(mensaje, valor):
    """Callback de los botones 👍/👎: actualiza el registro y recuerda la opinión en el chat."""
    registrar_retroalimentacion(mensaje["id_consulta"], valor)
    mensaje["opinion"] = valor


def mostrar_respuesta(mensaje):
    """Dibuja una respuesta del bot. Si trae un análisis, usa barra, desplegables y botones de opinión."""
    respuesta, idioma = mensaje["respuesta"], mensaje["idioma"]
    if respuesta.analisis is None:
        st.markdown(respuesta.texto)
        return
    es = idioma == "es"
    # Capa 2 (evaluación final, sin número) arriba; capa 1 (modelo de lenguaje, con su porcentaje) en la barra
    st.markdown(respuesta.encabezado)
    st.progress(respuesta.analisis["probabilidad_phishing"], text=respuesta.capa_modelo)
    with st.expander("🔎 Señales que encontré" if es else "🔎 Signals I found"):
        st.markdown("\n".join(f"- {l}" for l in lineas_indicadores(respuesta.analisis, idioma)))
    with st.expander("⚖️ Palabras que más pesaron" if es else "⚖️ Words that weighed most"):
        st.markdown("\n\n".join(lineas_palabras(respuesta.analisis, idioma)))
    st.markdown(respuesta.cierre)

    if "id_consulta" not in mensaje:
        return
    if mensaje.get("opinion"):
        st.caption("¡Gracias por tu opinión! 🙌" if es else "Thanks for your feedback! 🙌")
        return
    st.caption("¿Acerté?" if es else "Did I get it right?")
    c1, c2, _ = st.columns([1, 1, 3])
    c1.button("👍 Acertó" if es else "👍 Right", key=f"ok_{mensaje['id_consulta']}",
              on_click=guardar_opinion, args=(mensaje, ACERTO))
    c2.button("👎 Se equivocó" if es else "👎 Wrong", key=f"mal_{mensaje['id_consulta']}",
              on_click=guardar_opinion, args=(mensaje, SE_EQUIVOCO))


def procesar(mensaje):
    st.session_state.mensajes.append({"rol": "user", "texto": mensaje})
    estado = st.session_state.estado
    inicio = time.perf_counter()
    respuesta = responder(mensaje, estado)
    tiempo_ms = (time.perf_counter() - inicio) * 1000
    entrada = {"rol": "assistant", "respuesta": respuesta, "idioma": estado.idioma}
    if respuesta.analisis is not None:
        # Solo se registran los análisis de correos, y sin su texto (ver src/monitoreo.py).
        # Si el registro falla (disco de la nube), no hay id y simplemente no se ofrecen los botones 👍/👎.
        id_consulta = registrar_consulta(respuesta.correo, respuesta.analisis,
                                         st.session_state.id_sesion, tiempo_ms, version_modelo())
        if id_consulta:
            entrada["id_consulta"] = id_consulta
    st.session_state.mensajes.append(entrada)


def panel_monitoreo():
    df = cargar_registro()
    r = resumen(df)
    if r["total"] == 0:
        st.info("Todavía no hay consultas registradas. Analiza un correo en la pestaña de chat.")
        return
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Consultas", r["total"])
    c2.metric("Conversaciones", r["sesiones"])
    c3.metric("Tiempo promedio", f"{r['tiempo_promedio_ms']:.0f} ms")
    c4.metric("Tasa de acierto", "—" if r["tasa_acierto"] is None else f"{r['tasa_acierto']:.0%}",
              help=f"Según {r['con_retroalimentacion']} respuestas con 👍 o 👎")
    d1, d2, d3 = st.columns(3)
    d1.metric(ETIQUETAS["phishing"], f"{r['pct_phishing']:.0%}")
    d2.metric(ETIQUETAS["dudoso"], f"{r['pct_dudoso']:.0%}")
    d3.metric(ETIQUETAS["legitimo"], f"{r['pct_legitimo']:.0%}")

    st.subheader("Consultas por día")
    por_dia = consultas_por_dia(df).reset_index().melt(id_vars="dia", var_name="veredicto", value_name="consultas")
    por_dia["dia"] = pd.to_datetime(por_dia["dia"])
    por_dia["Veredicto"] = por_dia["veredicto"].map(ETIQUETAS)
    grafico = (alt.Chart(por_dia).mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
               .encode(x=alt.X("yearmonthdate(dia):O", title="Día", axis=alt.Axis(labelAngle=0, format="%d/%m")),
                       y=alt.Y("consultas:Q", title="Consultas", stack=True),
                       color=alt.Color("Veredicto:N", title=None,
                                       scale=alt.Scale(domain=list(ETIQUETAS.values()), range=list(COLORES.values())),
                                       legend=alt.Legend(orient="top")),
                       tooltip=[alt.Tooltip("yearmonthdate(dia):T", title="Día", format="%d/%m/%Y"),
                                "Veredicto:N", "consultas:Q"])
               .properties(height=260))
    st.altair_chart(grafico, width="stretch")

    st.subheader("Últimas consultas")
    st.caption("🔒 El registro nunca guarda el texto de los correos: solo una huella SHA-256, el veredicto y datos técnicos.")
    tabla = df.sort_values("fecha_hora", ascending=False).head(20).assign(
        huella=lambda d: d["hash_sha256"].str[:12] + "…",
        veredicto=lambda d: d["veredicto"].map(ETIQUETAS),
        probabilidad=lambda d: (d["probabilidad"] * 100).round(1).astype(str) + " %",
        retroalimentacion=lambda d: d["retroalimentacion"].map({ACERTO: "👍", SE_EQUIVOCO: "👎"}).fillna(""))
    st.dataframe(tabla[["fecha_hora", "veredicto", "probabilidad", "idioma", "ajuste", "tiempo_ms",
                        "retroalimentacion", "huella", "version_modelo"]],
                 hide_index=True, width="stretch")


# ------------------------------------------------------------------ página

st.set_page_config(page_title="Asistente antiphishing", page_icon="🛡️")
modelo_en_memoria()
if "estado" not in st.session_state:
    nueva_conversacion()

with st.sidebar:
    st.header("🛡️ Asistente antiphishing")
    if st.button("🔄 Nueva conversación", width="stretch"):
        nueva_conversacion()
    st.subheader("Prueba con un ejemplo")
    for nombre, texto in EJEMPLOS.items():
        if st.button(nombre, width="stretch"):
            st.session_state.pendiente = texto
    st.divider()
    st.warning("**Aviso:** esta es una herramienta de apoyo y puede equivocarse. Ante la duda, verifica con la "
               "entidad por un canal oficial (su app, su página o su número oficial), nunca con los datos del correo.")
    st.info("🔒 **Privacidad:** no guardamos el texto de los correos. Evita pegar correos con datos personales "
            "sensibles.")
    st.caption(f"Modelo {version_modelo()} · TF-IDF + regresión logística · funciona sin internet")

st.title("¿Es phishing?")
pestana_chat, pestana_monitoreo = st.tabs(["💬 Chat", "📊 Monitoreo"])

with pestana_chat:
    st.caption("Conversa con el asistente o pega un correo, en español o inglés.")
    for m in st.session_state.mensajes:
        with st.chat_message(m["rol"]):
            if m["rol"] == "user":
                st.text(m["texto"][:3000])     # como texto plano: un correo pegado no debe interpretarse como markdown
            elif "respuesta" in m:
                mostrar_respuesta(m)
            else:
                st.markdown(m["texto"])

with pestana_monitoreo:
    panel_monitoreo()

entrada = st.chat_input("Escribe un mensaje o pega un correo…")
mensaje = entrada or st.session_state.pop("pendiente", None)
if mensaje:
    procesar(mensaje)
    st.rerun()   # vuelve a dibujar la página con el nuevo intercambio
