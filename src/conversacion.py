"""Motor de conversación del chatbot: intenciones por reglas, estado y respuestas.

Por qué reglas y no un modelo de lenguaje (LLM): el proyecto debe funcionar 100 % local,
gratis y sin internet, y cada respuesta debe poder explicarse. Las intenciones se detectan
con palabras clave normalizadas (minúsculas y sin tildes), y el análisis del correo lo hace
el clasificador (src/clasificador.py).

Este módulo no sabe nada de Streamlit: recibe texto y devuelve una `Respuesta`. Así se
puede probar con pytest sin abrir la app.
"""

import random
import re
import unicodedata
from dataclasses import dataclass, field

from src.clasificador import analizar_correo
from src.indicadores import NOMBRES_INDICADOR, SENALES_FUERTES, detectar_indicadores, extraer_urls
from src.preprocesamiento import detectar_idioma

# Un mensaje con al menos estas palabras se trata como correo aunque no tenga otras señales.
PALABRAS_CORREO_LARGO = 25
# Con señales de correo (saludo formal, URL, "Asunto:"...) basta con este mínimo.
PALABRAS_CORREO_CON_SENALES = 8


@dataclass
class Estado:
    """Lo que el bot recuerda de la conversación (vive en st.session_state)."""
    esperando_correo: bool = False
    ultimo_analisis: dict | None = None
    idioma: str = "es"
    oferta: str | None = None      # qué ofreció el bot al final, para entender un "sí"


@dataclass
class Respuesta:
    intencion: str
    texto: str                     # respuesta completa en markdown
    analisis: dict | None = None   # presente si se analizó un correo
    encabezado: str = ""           # para la UI: evaluación final, SIN número (va antes de la barra del modelo)
    cierre: str = ""               # para la UI: recomendación y oferta (va al final)
    introduccion: str | None = None  # frase del usuario separada del correo (mensaje mixto)
    correo: str | None = None        # texto exacto que se analizó (solo en memoria: el registro guarda su huella)
    capa_modelo: str = ""            # para la UI: lo que dijo el modelo de lenguaje, con su porcentaje


# ------------------------------------------------------------------ utilidades de texto

def normalizar(texto):
    t = unicodedata.normalize("NFKD", str(texto or "").lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = re.sub(r"[^a-z0-9\s]", " ", t)
    return " ".join(t.split())


def _contiene(patron, texto_normalizado):
    return re.search(patron, texto_normalizado) is not None


# ------------------------------------------------------------------ ¿es un correo?

_RE_SENALES_CORREO = re.compile(
    r"^\s*(?:asunto|de|para|fecha|from|to|subject|date)\s*:"                     # encabezados
    r"|\b(?:estimad[oa]s?|querid[oa]s?|apreciad[oa]s?|dear)\b"                     # saludo formal
    r"|\b(?:atentamente|cordialmente|saludos cordiales|best regards|kind regards|sincerely)\b"  # firma
    r"|\[[^\]\n]{0,30}\b(?:enlace|link|url)\b[^\]\n]{0,30}\]",
    re.IGNORECASE | re.MULTILINE,
)


# Solo el saludo ignora mayúsculas; el nombre debe empezar con mayúscula ("Hola Laura," sí; "hola amigo," no)
_RE_SALUDO_CON_NOMBRE = re.compile(
    r"(?i:hola|buenos d[ií]as|buenas tardes|buen d[ií]a|hi|hello|dear|good morning)\s+[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+\s*[,:]")


# Mensaje dirigido a otra persona: empieza con un saludo y coma ("Buenos días, les recuerdo...", "Hola mamá,")
# o usa verbos típicos de quien escribe un correo ("adjunto el acta", "les comparto", "les informamos").
_RE_SALUDO_COMA = re.compile(
    r"^(?:hola|buenos dias|buenas tardes|buenas noches|buen dia|buenas|saludos|hi|hello|hey|good morning)"
    r"(?:\s+\w+)?\s*[,:]", re.IGNORECASE)
_RE_VERBOS_DE_CORREO = re.compile(
    r"\b(?:les|te|le) (?:recuerdo|recordamos|comparto|compartimos|informo|informamos|escribo|envio|enviamos|adjunto)\b"
    r"|^\s*(?:adjunto|adjuntamos|les comparto|te comparto)\b|\bavisenme\b"
    r"|\b(?:please find|i m sharing|just a reminder|this is a reminder|attached (?:is|are))\b",
    re.IGNORECASE | re.MULTILINE)
# Si le habla al bot (pide ayuda, cuenta lo que le pasó) no es un correo pegado, aunque empiece con "Hola,"
_INTENCIONES_HACIA_EL_BOT = {"ya_hice_clic", "reportar", "por_que", "que_hago", "otro_correo", "quiere_analizar", "ayuda"}


def _es_mensaje_dirigido(texto):
    sin_tildes = "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))
    if "?" in texto or not (_RE_SALUDO_COMA.match(sin_tildes.strip()) or _RE_VERBOS_DE_CORREO.search(sin_tildes)):
        return False
    normal = normalizar(texto)
    return not _contiene(_RE_INTRO, normal) and detectar_intencion(normal, Estado()) not in _INTENCIONES_HACIA_EL_BOT


def _tiene_senales_correo(texto):
    sin_tildes = unicodedata.normalize("NFKD", texto)
    sin_tildes = "".join(c for c in sin_tildes if not unicodedata.combining(c))
    lineas = [l for l in texto.splitlines() if l.strip()]
    # Varias líneas (saludo, cuerpo, firma) es la forma típica de un correo pegado
    estructura = len(lineas) >= 3 and len(texto.split()) >= 12
    # Empieza como una carta: saludo + nombre propio + coma ("Hola Laura,", "Hi Mark,")
    carta = _RE_SALUDO_CON_NOMBRE.match(texto.strip()) is not None
    # Trae señales de riesgo (premio, pedido de datos, urgencia...): nadie le escribe así a un chatbot
    riesgo = bool({i["id"] for i in detectar_indicadores(texto)} & SENALES_FUERTES)
    return bool(_RE_SENALES_CORREO.search(sin_tildes) or extraer_urls(texto) or estructura or carta or riesgo
                or _es_mensaje_dirigido(texto))


def parece_correo(texto, esperando=False):
    """Heurística: ¿este texto es un correo pegado?

    Es correo si es largo (25+ palabras), o si tiene 8+ palabras y alguna señal de correo
    (saludo formal, firma, URL, "Asunto:"). Si el bot acaba de pedir un correo, basta con
    8 palabras, porque muchos correos cortos no tienen esas señales.
    """
    n = len(texto.split())
    if n >= PALABRAS_CORREO_LARGO:
        return True
    if n >= PALABRAS_CORREO_CON_SENALES and (esperando or _tiene_senales_correo(texto)):
        return True
    return False


# La introducción debe pedir un análisis. Un saludo solo ("Hello,", "Buenos días:") NO cuenta:
# casi todos los correos empiezan así, y separarlo sería cortar el propio correo.
_RE_INTRO = (
    r"\b(?:me llego|me lleg|recibi|me mandaron|me enviaron|mira esto|revisa|revisame|analiza|"
    r"este correo|este mensaje|es phishing|es real|sera real|es falso|es estafa|"
    r"i got|i received|got this|check this|is this|look at this|this email)\b"
)


def separar_correo(mensaje, esperando=False):
    """Separa una frase introductoria del correo ("hola, me llegó esto: <correo>").

    Busca el primer ":" o salto de línea en los primeros 200 caracteres. Si lo que está antes
    parece una introducción y lo que está después parece un correo, los separa.
    Devuelve (introduccion, correo); cualquiera de los dos puede ser None.
    """
    m = re.search(r"[:\n]", mensaje[:200])
    if m:
        intro, resto = mensaje[: m.start()].strip(), mensaje[m.end():].strip()
        if (intro and len(intro.split()) <= 20 and _contiene(_RE_INTRO, normalizar(intro))
                and parece_correo(resto, esperando=True)):
            return intro, resto
    return None, (mensaje.strip() if parece_correo(mensaje, esperando) else None)


# ------------------------------------------------------------------ intenciones

# Orden = prioridad: la primera que coincide gana.
INTENCIONES = [
    ("ya_hice_clic",
     r"\b(?:le di|di|hice|ya di|ya hice|ya le di) (?:clic|click)\b|\b(?:clique|clickee|cliquee)\b"
     r"|\b(?:puse|ingrese|meti|di|escribi|envie|mande) (?:mi|mis|la|el|los) (?:contrasena|clave|datos|tarjeta|pin|usuario|cedula|numero)"
     r"|\bya (?:respondi|conteste|le respondi|pague)\b|\b(?:abri|descargue) (?:el|un) (?:adjunto|archivo)\b"
     r"|\bi (?:clicked|already clicked|entered|typed|gave|replied|opened|downloaded|paid)\b"),
    ("reportar",
     r"\b(?:report\w*|denunci\w*|donde lo (?:reporto|denuncio)|a quien (?:aviso|le aviso)|who do i (?:tell|report))\b"),
    ("por_que",
     r"\bpor ?que\b|\bexplica\w*|\bcomo (?:sabes|lo sabes|llegaste)\b|\ben que te basas\b|\bmas detalle\w*"
     r"|\bwhy\b|\bexplain\w*|\bhow do you know\b"),
    ("que_hago",
     r"\bque (?:hago|debo hacer|hacer|me recomiendas|recomiendas)\b|\bcomo me protejo\b|\bahora que\b"
     r"|\bwhat (?:should|do|can) i do\b|\bhow (?:do|can) i protect\b|\bwhat now\b"),
    ("otro_correo",
     r"\botro(?: correo| mensaje| mas)?\b|\banaliza(?:r)? otro\b|\btengo (?:mas|otro)\b"
     r"|\banother\b|\bone more\b|\bnext one\b"),
    ("quiere_analizar",
     r"\bme (?:llego|lleg|mandaron|enviaron|escribieron)\b|\brecibi\b|\bes (?:phishing|real|falso|verdad|estafa|seguro|legitimo)\b"
     r"|\bsera (?:real|phishing|falso|verdad|estafa)\b|\brevis\w*|\banaliz\w*|\btengo un (?:correo|mensaje)\b"
     r"|\bphishing\b|\bestafa\b|\bfraude\b"
     r"|\bis (?:this|it) (?:phishing|real|a scam|fake|legit|safe)\b|\bi got\b|\bi received\b|\bcheck\b|\bscam\b"),
    ("ayuda",
     r"\bayuda\b|\bque (?:puedes|sabes) hacer\b|\bcomo funciona\w*\b|\bque haces\b|\bpara que sirves\b"
     r"|\bhelp\b|\bwhat can you do\b|\bhow does (?:it|this) work\b"),
    ("agradecimiento", r"\b(?:gracias|muchas gracias|genial|excelente|perfecto|thanks|thank you|great|awesome)\b"),
    ("despedida", r"\b(?:adios|chao|chau|bye|hasta luego|hasta pronto|nos vemos|goodbye|see you)\b"),
    ("saludo", r"\b(?:hola|buenas|buenos dias|buenas tardes|buenas noches|que tal|hey|hi|hello|good morning)\b"),
]
_AFIRMACION = r"^(?:si|claro|dale|ok|okay|va|por favor|bueno|yes|sure|yeah|yep|please)(?: por favor| please| claro)?$"
_NEGACION = r"^(?:no|no gracias|nop|nel|no por ahora|no thanks|nope)$"


def detectar_intencion(mensaje_normalizado, estado):
    if estado.oferta and _contiene(_AFIRMACION, mensaje_normalizado):
        return estado.oferta
    if _contiene(_NEGACION, mensaje_normalizado):
        return "negacion"
    for nombre, patron in INTENCIONES:
        if _contiene(patron, mensaje_normalizado):
            return nombre
    return "fuera_de_tema"


# ------------------------------------------------------------------ textos

# 2-3 variantes por intención e idioma, elegidas al azar para que no suene robótico.
TEXTOS = {
    "saludo": {
        "es": ["¡Hola! 👋 Soy un asistente que revisa correos sospechosos. Pégame el texto de un correo "
               "(asunto y cuerpo) y te digo si parece phishing y por qué.",
               "¡Hola! Puedo ayudarte a saber si un correo es phishing. Copia y pega aquí el correo completo "
               "y lo reviso.",
               "¡Buenas! Si te llegó un correo raro, pégalo aquí y te explico si es confiable o no."],
        "en": ["Hi! 👋 I'm an assistant that checks suspicious emails. Paste the text of an email "
               "(subject and body) and I'll tell you whether it looks like phishing and why.",
               "Hello! I can help you tell whether an email is phishing. Paste the full email here and I'll check it."],
    },
    "quiere_analizar": {
        "es": ["¡Claro! Pégame el texto completo del correo (asunto y cuerpo) y lo reviso.",
               "Con gusto. Copia el correo completo, con asunto y cuerpo, y pégalo aquí.",
               "Va, pégame el correo tal como te llegó y te digo qué veo."],
        "en": ["Sure! Paste the full text of the email (subject and body) and I'll check it.",
               "Happy to help. Copy the whole email, subject and body, and paste it here."],
    },
    "otro_correo": {
        "es": ["Perfecto, pégame el siguiente correo.", "Listo. ¿Cuál es el otro correo? Pégalo aquí."],
        "en": ["Great, paste the next email.", "Sure. What's the other email? Paste it here."],
    },
    "correo_corto": {
        "es": ["El texto es muy corto para analizarlo con confianza. ¿Me pegas el correo completo, con asunto y cuerpo?",
               "Necesito un poco más de texto. Pega el correo entero, por favor."],
        "en": ["That's too short to analyze reliably. Could you paste the full email, subject and body?",
               "I need a bit more text. Please paste the whole email."],
    },
    "ayuda": {
        "es": ["Esto es lo que puedo hacer:\n"
               "- **Revisar un correo**: pégalo y te digo si parece phishing, legítimo o dudoso, con la probabilidad.\n"
               "- **Explicarte por qué**: pregúntame «¿por qué?» después del análisis.\n"
               "- **Decirte qué hacer**: si es sospechoso o si ya le diste clic.\n\n"
               "Mis límites: solo veo el texto. No reviso remitentes reales, enlaces en vivo ni adjuntos, y puedo "
               "equivocarme. Ante la duda, verifica con la entidad por un canal oficial."],
        "en": ["Here's what I can do:\n"
               "- **Check an email**: paste it and I'll tell you whether it looks like phishing, legitimate or "
               "doubtful, with a probability.\n"
               "- **Explain why**: ask me “why?” after the analysis.\n"
               "- **Tell you what to do**: if it's suspicious or if you already clicked.\n\n"
               "My limits: I only see the text. I don't check real senders, live links or attachments, and I can "
               "be wrong. When in doubt, verify with the organization through an official channel."],
    },
    "agradecimiento": {
        "es": ["¡Con gusto! Si te llega otro correo sospechoso, pégalo aquí.", "¡Para eso estoy! 🙂",
               "De nada. Recuerda: ante la duda, no hagas clic."],
        "en": ["You're welcome! If you get another suspicious email, paste it here.", "Happy to help! 🙂"],
    },
    "despedida": {
        "es": ["¡Hasta luego! Cuídate de los correos raros. 👋", "¡Chao! Aquí estaré si necesitas revisar otro correo."],
        "en": ["Bye! Stay safe from shady emails. 👋", "See you! I'm here if you need to check another email."],
    },
    "negacion": {
        "es": ["Está bien. Si te llega otro correo sospechoso, pégalo aquí.", "Perfecto. Aquí estaré si me necesitas."],
        "en": ["Okay. If you get another suspicious email, paste it here.", "Alright. I'm here if you need me."],
    },
    "fuera_de_tema": {
        "es": ["No te entendí del todo 😅. Solo puedo ayudarte con correos sospechosos: pégame uno y lo reviso, "
               "o escribe «ayuda» para ver qué puedo hacer.",
               "Eso se sale de lo que sé hacer. Mi especialidad es detectar phishing en correos. ¿Tienes alguno para revisar?",
               "Mmm, no estoy seguro de qué me pides. Si tienes un correo sospechoso, pégalo aquí y lo analizo."],
        "en": ["I didn't quite get that 😅. I can only help with suspicious emails: paste one and I'll check it, "
               "or type “help” to see what I can do.",
               "That's outside what I can do. I specialize in spotting phishing emails. Do you have one to check?"],
    },
    "fuera_de_tema_esperando": {
        "es": ["Si eso es el correo, es muy corto para analizarlo: pégalo completo, con asunto y cuerpo. Si era otra "
               "pregunta, solo puedo ayudarte con correos sospechosos."],
        "en": ["If that's the email, it's too short to analyze: paste it in full, subject and body. If it was a "
               "different question, I can only help with suspicious emails."],
    },
    "vacio": {
        "es": ["Parece que el mensaje llegó vacío. Escribe algo o pega el correo que quieres revisar."],
        "en": ["Looks like the message was empty. Type something or paste the email you want to check."],
    },
    "sin_analisis": {
        "es": ["Todavía no he revisado ningún correo en esta conversación. Pégame uno y te explico lo que encuentre."],
        "en": ["I haven't checked any email in this conversation yet. Paste one and I'll explain what I find."],
    },
}

RECOMENDACION = {
    "phishing": {
        "es": "**Mi recomendación:** no hagas clic en los enlaces, no respondas y no abras adjuntos. Si dice venir "
              "de tu banco u otra entidad, contáctala tú por su aplicación o número oficial.",
        "en": "**My advice:** don't click the links, don't reply and don't open attachments. If it claims to come "
              "from your bank or another organization, contact them yourself through their official app or number.",
    },
    "dudoso": {
        "es": "**Mi recomendación:** antes de hacer nada, verifica por otro canal. Entra tú a la aplicación o página "
              "oficial, o llama al número oficial. No uses los enlaces ni los contactos que vienen en el correo.",
        "en": "**My advice:** before doing anything, verify through another channel. Open the official app or "
              "website yourself, or call the official number. Don't use the links or contacts in the email.",
    },
    "legitimo": {
        "es": "**Mi recomendación:** no veo señales de fraude, pero si te pide algo inusual (pagos, datos o "
              "contraseñas), confírmalo por otro medio.",
        "en": "**My advice:** I don't see signs of fraud, but if it asks for anything unusual (payments, data or "
              "passwords), confirm it another way.",
    },
}

OFERTA = {
    "phishing": {"es": "¿Quieres saber qué hacer ahora? También puedo explicarte **por qué** llegué a esta conclusión.",
                 "en": "Want to know what to do now? I can also explain **why** I reached this conclusion."},
    "dudoso": {"es": "¿Quieres saber qué hacer ahora? También puedo explicarte **por qué** tengo dudas.",
               "en": "Want to know what to do now? I can also explain **why** I'm unsure."},
    "legitimo": {"es": "¿Quieres revisar otro correo? Si quieres saber **por qué** lo veo legítimo, pregúntame.",
                 "en": "Want to check another email? Ask me **why** if you want to know my reasoning."},
}

MOTIVO_AJUSTE = {
    "R1": {"es": "El modelo por sí solo lo veía legítimo, pero **te pide que envíes datos sensibles por correo**, "
                 "y eso es suficiente para desconfiar.",
           "en": "The model alone saw it as legitimate, but **it asks you to send sensitive data by email**, which "
                 "is enough to be suspicious."},
    # R2 no enumera señales: la lista de lo que se revisó y no apareció la arma senales_ausentes()
    "R2": {"es": "El vocabulario se parece al de correos de phishing, pero **no encontré ninguna señal fuerte de "
                 "riesgo** que lo confirme. Por eso no lo afirmo: verifica con el remitente por un canal que tú conozcas.",
           "en": "The wording resembles phishing emails, but **I found no strong risk signal** to confirm it. So I "
                 "won't claim it is: verify with the sender through a channel you already know."},
    "R4": {"es": "El texto se parece en parte a correos de phishing, pero **no tiene enlaces, no pide datos ni ninguna "
                 "acción, y dice expresamente que no tienes que hacer nada**. Un correo así no tiene cómo robarte nada.",
           "en": "The wording partly resembles phishing, but **it has no links, asks for no data or action, and "
                 "explicitly says you don't need to do anything**. An email like that has no way to steal from you."},
    "R5": {"es": "El texto no se parece al phishing típico, pero **pide mover dinero con presión** (apuro, secreto o "
                 "evitar que lo confirmes). Es el patrón del fraude del CEO: confirma siempre por teléfono o en persona "
                 "con quien supuestamente lo pide.",
           "en": "The wording doesn't look like typical phishing, but **it asks you to move money under pressure** "
                 "(a rush, secrecy or avoiding confirmation). That's the CEO-fraud pattern: always confirm by phone or "
                 "in person with whoever supposedly asked."},
    "R6": {"es": "El modelo por sí solo lo veía legítimo, pero **anuncia un cambio de cuenta bancaria para pagos**. "
                 "Antes de pagar a una cuenta nueva, confírmalo por teléfono con un contacto que ya conocías.",
           "en": "The model alone saw it as legitimate, but **it announces a change of bank account for payments**. "
                 "Before paying into a new account, confirm by phone with a contact you already knew."},
    "R7": {"es": "**Te pide verificar tu identidad o tu acceso.** Si crees que el aviso es real, entra tú a la "
                 "aplicación o página oficial; nunca lo hagas desde el correo.",
           "en": "**It asks you to verify your identity or access.** If you think the notice is real, open the "
                 "official app or website yourself; never do it from the email."},
    "R3": {"es": "El modelo por sí solo lo veía legítimo, pero **junta varias señales de riesgo a la vez**, y eso "
                 "es motivo suficiente para verificar antes de actuar.",
           "en": "The model alone saw it as legitimate, but **it combines several risk signals at once**, which is "
                 "reason enough to verify before acting."},
}

PASOS_INCIDENTE = {
    "es": "No te preocupes, actuar rápido ayuda mucho. Haz esto en orden:\n\n"
          "1. **No ingreses nada más.** Cierra la página que se abrió.\n"
          "2. **Cambia la contraseña** de esa cuenta, entrando tú a la app o página oficial (no desde el correo). "
          "Si usas la misma contraseña en otros sitios, cámbiala también allí.\n"
          "3. **Si diste datos de tarjeta o del banco:** llama de inmediato a tu banco, al número que aparece al "
          "reverso de tu tarjeta, y pide bloquearla.\n"
          "4. **Activa la verificación en dos pasos** en tus cuentas importantes.\n"
          "5. **Revisa tus movimientos** y las sesiones abiertas de la cuenta por unos días.\n"
          "6. **Si descargaste o abriste un adjunto:** desconecta el equipo de internet y pásale un antivirus.\n"
          "7. **Repórtalo** (escribe «¿dónde lo reporto?» y te digo cómo).",
    "en": "Don't worry, acting fast helps a lot. Do this in order:\n\n"
          "1. **Don't enter anything else.** Close the page that opened.\n"
          "2. **Change the password** of that account by opening the official app or website yourself (not from "
          "the email). If you reuse that password elsewhere, change it there too.\n"
          "3. **If you gave card or bank details:** call your bank right away, using the number on the back of "
          "your card, and ask them to block it.\n"
          "4. **Turn on two-step verification** on your important accounts.\n"
          "5. **Watch your transactions** and the account's active sessions for a few days.\n"
          "6. **If you downloaded or opened an attachment:** disconnect from the internet and run an antivirus scan.\n"
          "7. **Report it** (type “where do I report it?” and I'll tell you how).",
}

# TODO(Bryan): si quieren dar un contacto concreto (OIJ, CSIRT-CR, SUGEF), agréguenlo aquí
# solo después de verificarlo en el sitio oficial. No se incluyen números ni URLs inventados.
REPORTAR = {
    "es": "Puedes reportarlo así:\n\n"
          "- **A la entidad que suplantan** (tu banco, la empresa, la institución), usando los canales de su "
          "aplicación o página oficial, **no** los que vienen en el correo.\n"
          "- **En tu servicio de correo:** Gmail y Outlook tienen la opción «Denunciar phishing». Así ayudas a "
          "bloquearlo para otras personas.\n"
          "- **Al OIJ**, si perdiste dinero o entregaste datos. Busca sus canales de denuncia en su sitio oficial.\n\n"
          "Guarda el correo como evidencia antes de borrarlo.",
    "en": "You can report it like this:\n\n"
          "- **To the organization being impersonated** (your bank, the company), using the channels in their "
          "official app or website, **not** the ones in the email.\n"
          "- **In your email service:** Gmail and Outlook have a “Report phishing” option, which helps block it "
          "for other people.\n"
          "- **To the police or cybercrime unit** in your country, if you lost money or gave away data.\n\n"
          "Keep the email as evidence before deleting it.",
}

QUE_HAGO = {
    "phishing": {
        "es": "Con un correo así:\n\n"
              "1. **No hagas clic** en enlaces ni abras adjuntos.\n"
              "2. **No respondas** ni envíes datos.\n"
              "3. **Márcalo como phishing** en tu correo y bórralo.\n"
              "4. Si menciona tu banco u otra entidad, **contáctala tú** por su app o número oficial para confirmar.\n\n"
              "Si ya le diste clic o pusiste datos, dime «ya le di clic» y te guío.",
        "en": "With an email like this:\n\n"
              "1. **Don't click** links or open attachments.\n"
              "2. **Don't reply** or send any data.\n"
              "3. **Mark it as phishing** in your email and delete it.\n"
              "4. If it mentions your bank or another organization, **contact them yourself** through their "
              "official app or number.\n\n"
              "If you already clicked or entered data, tell me “I clicked” and I'll guide you.",
    },
    "dudoso": {
        "es": "Como no estoy seguro:\n\n"
              "1. **No uses los enlaces ni los teléfonos del correo.**\n"
              "2. **Verifica por tu cuenta:** abre tú la app o la página oficial, o llama al número oficial, y "
              "pregunta si ese aviso es real.\n"
              "3. Si te piden datos o dinero, **no los envíes** hasta confirmarlo.\n"
              "4. Si resulta falso, márcalo como phishing.",
        "en": "Since I'm not sure:\n\n"
              "1. **Don't use the links or phone numbers in the email.**\n"
              "2. **Verify on your own:** open the official app or website yourself, or call the official number, "
              "and ask whether the notice is real.\n"
              "3. If they ask for data or money, **don't send it** until you've confirmed.\n"
              "4. If it turns out to be fake, mark it as phishing.",
    },
    "legitimo": {
        "es": "Puedes atenderlo con normalidad. Aun así, mantén buenas prácticas: si en algún "
              "momento te pide pagos, contraseñas o datos personales, confírmalo por otro canal antes.",
        "en": "You can handle it normally. Still, keep good habits: if at any point it asks "
              "for payments, passwords or personal data, confirm through another channel first.",
    },
    "general": {
        "es": "Algunas reglas que siempre sirven:\n\n"
              "- Desconfía de la **urgencia** («24 horas», «su cuenta será bloqueada»).\n"
              "- Ninguna entidad seria te pide **contraseñas, PIN o datos de tarjeta** por correo.\n"
              "- Entra a tu banco **escribiendo tú la dirección** o desde la app, nunca desde un enlace.\n"
              "- Activa la **verificación en dos pasos**.\n\n"
              "Si tienes un correo concreto, pégalo y lo reviso.",
        "en": "Some rules that always help:\n\n"
              "- Be wary of **urgency** (“24 hours”, “your account will be locked”).\n"
              "- No legitimate organization asks for **passwords, PINs or card details** by email.\n"
              "- Go to your bank by **typing the address yourself** or using the app, never from a link.\n"
              "- Turn on **two-step verification**.\n\n"
              "If you have a specific email, paste it and I'll check it.",
    },
}


# ------------------------------------------------------------------ formato del análisis

def porcentaje(p):
    """Formato honesto: ningún modelo está 100 % seguro, así que los extremos se muestran como rango."""
    if p >= 0.995:
        return ">99 %"
    if p < 0.005:
        return "<1 %"
    return f"{p:.0%}".replace("%", " %")


def _parecido(p, idioma):
    """"en un 77 %", "en más del 99 %", "en menos del 1 %"."""
    texto = porcentaje(p)
    if idioma == "es":
        if texto.startswith(">"):
            return f"en más del {texto[1:]}"
        return f"en menos del {texto[1:]}" if texto.startswith("<") else f"en un {texto}"
    return f"({texto})"


def titulo_veredicto(analisis, idioma):
    """Evaluación FINAL (modelo + reglas), sin número: el porcentaje es del modelo y va en capa_modelo().

    "Bajo riesgo" cuando lo decidió una regla (R4) y no el modelo: las reglas no saben si un correo es
    legítimo, solo que no tiene cómo hacerte daño.
    """
    v, ajuste = analisis["veredicto"], analisis["ajuste"]
    if v == "phishing":
        return "🚨 **Phishing: no lo atiendas.**" if idioma == "es" else "🚨 **Phishing: don't act on it.**"
    if v == "dudoso":
        return ("⚠️ **Dudoso: trátalo con cuidado.**" if idioma == "es" else "⚠️ **Doubtful: handle it with care.**")
    if ajuste:
        return "✅ **Bajo riesgo.**" if idioma == "es" else "✅ **Low risk.**"
    return "✅ **Parece legítimo.**" if idioma == "es" else "✅ **Looks legitimate.**"


def capa_modelo(analisis, idioma):
    """La primera capa por separado: qué tanto se parece el texto a phishing según el modelo de lenguaje."""
    p = analisis["probabilidad_phishing"]
    if idioma == "es":
        return f"Modelo de lenguaje: el texto se parece a phishing {_parecido(p, 'es')}."
    return f"Language model: the text resembles phishing {_parecido(p, 'en')}."


def relacion_con_modelo(analisis, idioma):
    """Una frase: por qué la evaluación final coincide con el modelo o en qué difiere."""
    es = idioma == "es"
    if analisis["ajuste"]:
        return (("**La evaluación final difiere del modelo.** " if es else "**The final assessment differs from "
                 "the model.** ") + MOTIVO_AJUSTE[analisis["ajuste"]][idioma])
    if analisis["veredicto"] == "dudoso":
        return ("La evaluación final coincide con el modelo: su resultado quedó en la zona de duda (entre 40 % y "
                "60 %), donde se equivoca mucho más." if es else
                "The final assessment matches the model: its result fell in the doubt zone (40% to 60%), where it "
                "makes far more mistakes.")
    return ("La evaluación final coincide con el modelo, y las señales que encontré no lo contradicen." if es else
            "The final assessment matches the model, and the signals I found don't contradict it.")


def _lista_natural(elementos, idioma):
    if len(elementos) <= 1:
        return "".join(elementos)
    y = " y " if idioma == "es" else " and "
    return ", ".join(elementos[:-1]) + y + elementos[-1]


def _con_cita(indicador, idioma):
    """"pide mover dinero («realice una transferencia»)": el nombre de la señal y la frase exacta que la activó."""
    nombre = indicador["nombre"][idioma]
    if not indicador.get("fragmento") or indicador["id"] == "enlaces":
        return nombre
    return f"{nombre} («{indicador['fragmento']}»)" if idioma == "es" else f"{nombre} (“{indicador['fragmento']}”)"


# Cómo se nombra cada señal fuerte cuando NO apareció ("Revisé y no encontré enlaces, urgencia ni premios")
_NOMBRES_AUSENTES = {
    "solicita_datos": {"es": "pedidos de datos", "en": "data requests"},
    "solicitud_financiera": {"es": "pedidos de dinero", "en": "money requests"},
    "verificacion_identidad": {"es": "pedidos de verificar tu identidad", "en": "identity checks"},
    "cambio_bancario": {"es": "cambios de cuenta bancaria", "en": "bank account changes"},
    "enlaces": {"es": "enlaces", "en": "links"},
    "urgencia": {"es": "urgencia", "en": "urgency"},
    "premio_dinero": {"es": "premios", "en": "prizes"},
    "secretismo": {"es": "pedidos de confidencialidad", "en": "requests for secrecy"},
    "evasion_verificacion": {"es": "excusas para que no lo confirmes", "en": "excuses to keep you from confirming"},
}


def senales_ausentes(analisis, idioma):
    """Frase con las señales fuertes que SÍ se revisaron y no aparecieron (en vez de una frase fija).

    Todas las reglas se evalúan siempre; esta frase solo nombra las que no se activaron, así que nunca
    afirma "no hay urgencia" en un correo que la tiene.
    """
    encontrados = {i["id"] for i in analisis["indicadores"]}
    ausentes = [nombres[idioma] for id_, nombres in _NOMBRES_AUSENTES.items()
                if id_ in SENALES_FUERTES and id_ not in encontrados]
    if not ausentes:
        return ""
    if len(ausentes) == 1:
        return f"Revisé y no encontré {ausentes[0]}." if idioma == "es" else f"I checked and found no {ausentes[0]}."
    return (f"Revisé y no encontré {', '.join(ausentes[:-1])} ni {ausentes[-1]}." if idioma == "es" else
            f"I checked and found no {', '.join(ausentes[:-1])} or {ausentes[-1]}.")


def resumen_senales(analisis, idioma):
    ordenados = sorted(analisis["indicadores"], key=lambda i: -i["peso"])
    riesgo = [_con_cita(i, idioma) for i in ordenados if i["tipo"] == "riesgo"]
    confianza = [_con_cita(i, idioma) for i in ordenados if i["tipo"] == "confianza"]
    partes = []
    if riesgo:
        partes.append(("Lo que me hizo sospechar: " if idioma == "es" else "What made me suspicious: ")
                      + _lista_natural(riesgo, idioma) + ".")
    if confianza:
        partes.append(("A su favor: " if idioma == "es" else "In its favor: ") + _lista_natural(confianza, idioma) + ".")
    if not any(i["id"] in SENALES_FUERTES for i in analisis["indicadores"]):
        partes.append(senales_ausentes(analisis, idioma))
    return " ".join(p for p in partes if p)


def lineas_indicadores(analisis, idioma):
    """Para el expander "Señales que encontré". Nunca queda vacío."""
    if not analisis["indicadores"]:
        return [("No encontré señales de reglas en este correo. " if idioma == "es"
                 else "I didn't find any rule-based signals in this email. ") + senales_ausentes(analisis, idioma)]
    ordenados = sorted(analisis["indicadores"], key=lambda i: -i["peso"])
    return [f"{'🟢' if i['tipo'] == 'confianza' else '🔴'} {i['mensaje'][idioma]}" for i in ordenados]


def _palabra_legible(termino, idioma):
    marcadores = {"__url__": ("un enlace", "a link"), "__email__": ("una dirección de correo", "an email address"),
                  "__num__": ("un número", "a number"), "__tel__": ("un teléfono", "a phone number")}
    for marca, (es, en) in marcadores.items():
        termino = termino.replace(marca, f"[{es if idioma == 'es' else en}]")
    return termino


def lineas_palabras(analisis, idioma, n=5):
    """Para el expander "Palabras que más pesaron"."""
    lineas = []
    for clave, etiqueta in [("palabras_hacia_phishing", ("Hacia phishing", "Toward phishing")),
                            ("palabras_hacia_legitimo", ("Hacia legítimo", "Toward legitimate"))]:
        formas = analisis.get("como_aparece", {})
        palabras = [f"`{_palabra_legible(formas.get(p, p), idioma)}`" for p, _ in analisis[clave][:n]]
        if palabras:
            lineas.append(f"**{etiqueta[0] if idioma == 'es' else etiqueta[1]}:** " + ", ".join(palabras))
    return lineas or ["El modelo no destacó palabras de este correo: es muy corto o casi todas sus palabras son comunes."
                      if idioma == "es" else
                      "The model didn't single out any words: the email is very short or its words are all common."]


def _respuesta_analisis(analisis, idioma, introduccion=None, correo=None):
    v = analisis["veredicto"]
    encabezado = titulo_veredicto(analisis, idioma)
    if introduccion:
        aviso = ("Separé tu mensaje del correo y analicé solo el correo." if idioma == "es"
                 else "I separated your message from the email and analyzed only the email.")
        encabezado = f"_{aviso}_\n\n{encabezado}"
    modelo = capa_modelo(analisis, idioma)
    partes_cierre = [resumen_senales(analisis, idioma), relacion_con_modelo(analisis, idioma),
                     RECOMENDACION[v][idioma], OFERTA[v][idioma]]
    cierre = "\n\n".join(partes_cierre)
    return Respuesta("correo_pegado" if not introduccion else "mensaje_mixto",
                     f"{encabezado}\n\n_{modelo}_\n\n{cierre}", analisis, encabezado, cierre, introduccion, correo,
                     capa_modelo=modelo)


def explicacion_detallada(analisis, idioma):
    """Respuesta a "¿por qué?": primero la capa del modelo, luego la de reglas, y cómo se combinaron."""
    p = analisis["probabilidad_phishing"]
    es = idioma == "es"
    partes = [("Te explico cómo llegué a esa conclusión. Uso **dos capas**: un modelo de lenguaje y reglas que "
               "buscan señales concretas." if es else
               "Here's how I reached that conclusion. I use **two layers**: a language model and rules that look "
               "for concrete signals.")]
    partes.append(
        (f"**1. Modelo de lenguaje.** Es una regresión logística entrenada con más de 58.000 correos en inglés y "
         f"español. Según el vocabulario, este texto se parece a phishing {_parecido(p, 'es')}. Entre 40 % y 60 % lo "
         f"considero dudoso, porque ahí el modelo se equivoca mucho más.")
        if es else
        (f"**1. Language model.** A logistic regression trained on over 58,000 emails in English and Spanish. "
         f"Based on the wording, this text resembles phishing {_parecido(p, 'en')}. Between 40% and 60% I treat it "
         f"as doubtful, because that's where the model makes far more mistakes."))
    partes.append(("Las palabras que más pesaron (cada una suma o resta según lo que aprendió el modelo):"
                   if es else "The words that weighed most (each one pushes up or down based on what the model learned):")
                  + "\n" + "\n".join(f"- {l}" for l in lineas_palabras(analisis, idioma)))
    partes.append(("**2. Reglas: señales concretas.**" if es else "**2. Rules: concrete signals.**")
                  + "\n" + "\n".join(f"- {l}" for l in lineas_indicadores(analisis, idioma)))
    partes.append(("**3. Evaluación final:** " if es else "**3. Final assessment:** ")
                  + titulo_veredicto(analisis, idioma).split(" ", 1)[1].replace("**", "") + " "
                  + relacion_con_modelo(analisis, idioma))
    partes.append("_Recuerda que puedo equivocarme: solo veo el texto, no el remitente real ni a dónde llevan los "
                  "enlaces._" if es else "_Keep in mind I can be wrong: I only see the text, not the real sender "
                  "or where links lead._")
    return "\n\n".join(partes)


# ------------------------------------------------------------------ motor

def _texto(clave, idioma, rng):
    return rng.choice(TEXTOS[clave][idioma])


def responder(mensaje, estado, rng=None):
    """Procesa un mensaje del usuario, actualiza `estado` y devuelve una `Respuesta`."""
    rng = rng or random.Random()
    mensaje = str(mensaje or "")
    if not mensaje.strip():
        return Respuesta("vacio", _texto("vacio", estado.idioma, rng))

    normal = normalizar(mensaje)

    # 1. Prioridad: si el mensaje contiene un correo, se analiza aunque traiga saludo o preguntas.
    introduccion, correo = separar_correo(mensaje, estado.esperando_correo)
    if correo and not introduccion:
        # Un mensaje largo sin señales de correo puede ser alguien contando lo que le pasó
        # ("ya le di clic y puse mi contraseña..."): en ese caso manda la intención.
        intencion_previa = detectar_intencion(normal, Estado())
        if (not _tiene_senales_correo(mensaje)
                and intencion_previa in {"ya_hice_clic", "por_que", "que_hago", "reportar"}):
            correo = None
    if correo:
        if introduccion:
            estado.idioma = detectar_idioma(introduccion, por_defecto=estado.idioma)
        elif estado.ultimo_analisis is None and not estado.esperando_correo:
            estado.idioma = detectar_idioma(correo, por_defecto=estado.idioma)  # primer mensaje: idioma del correo
        analisis = analizar_correo(correo)
        if not analisis["texto_suficiente"]:
            estado.esperando_correo = True
            return Respuesta("correo_corto", _texto("correo_corto", estado.idioma, rng))
        estado.ultimo_analisis, estado.esperando_correo = analisis, False
        estado.oferta = "que_hago" if analisis["veredicto"] != "legitimo" else "otro_correo"
        return _respuesta_analisis(analisis, estado.idioma, introduccion, correo)

    # 2. Si no hay correo, se busca la intención.
    estado.idioma = detectar_idioma(mensaje, por_defecto=estado.idioma)
    idioma = estado.idioma
    intencion = detectar_intencion(normal, estado)
    estado.oferta = None

    if intencion in {"quiere_analizar", "otro_correo"}:
        estado.esperando_correo = True
        if intencion == "otro_correo":
            estado.ultimo_analisis = None
        return Respuesta(intencion, _texto(intencion, idioma, rng))

    if intencion == "por_que":
        if not estado.ultimo_analisis:
            return Respuesta("por_que", _texto("sin_analisis", idioma, rng))
        estado.oferta = "que_hago" if estado.ultimo_analisis["veredicto"] != "legitimo" else None
        return Respuesta("por_que", explicacion_detallada(estado.ultimo_analisis, idioma))

    if intencion == "que_hago":
        clave = estado.ultimo_analisis["veredicto"] if estado.ultimo_analisis else "general"
        return Respuesta("que_hago", QUE_HAGO[clave][idioma])

    if intencion == "ya_hice_clic":
        return Respuesta("ya_hice_clic", PASOS_INCIDENTE[idioma])

    if intencion == "reportar":
        return Respuesta("reportar", REPORTAR[idioma])

    if intencion == "saludo" and estado.esperando_correo:
        return Respuesta("saludo", _texto("quiere_analizar", idioma, rng))

    if intencion == "fuera_de_tema" and estado.esperando_correo:
        # Esperábamos un correo y llegó un texto corto que no es una intención: puede ser un
        # correo incompleto o una pregunta fuera de tema, así que la respuesta cubre ambos casos.
        return Respuesta("fuera_de_tema", _texto("fuera_de_tema_esperando", idioma, rng))

    return Respuesta(intencion, _texto(intencion, idioma, rng))
