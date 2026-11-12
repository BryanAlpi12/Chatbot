"""Limpieza de texto compartida por el entrenamiento y la app.

Por qué existe: el notebook 03 mostró que el modelo v1 reconocía *de qué base venía*
un correo (nombres como `enron` o `vince`, años, prefijos telefónicos, firmas de listas)
en lugar de reconocer phishing. `limpiar_texto` borra o generaliza esas marcas para que
el modelo solo pueda apoyarse en el contenido.

Debe usarse la MISMA función al entrenar y al predecir. Si la app limpiara distinto,
el modelo vería en producción textos con otra "forma" de la que aprendió.

El texto llega en dos formatos y la función los deja iguales:
  * crudo (SpaPhish y lo que pega el usuario): "Visite https://bit.ly/x o llame al 8888-8888"
  * ya aplastado (inglés de phishing_email.csv, sin puntuación): "visit http www site com"
"""

import re
import unicodedata

# Marcadores que reemplazan datos concretos. Se conservan porque la *presencia* de un
# enlace o de un correo sí es una señal útil, aunque el enlace exacto no lo sea.
URL, EMAIL, NUM, TEL = "__url__", "__email__", "__num__", "__tel__"

# --- Listas de palabras que se eliminan (documentadas en el notebook 03) ---

# Fechas: meses y días en inglés y español, y am/pm. La época del correo no dice si es phishing.
MESES_DIAS = {
    "jan", "january", "feb", "february", "mar", "march", "apr", "april", "may", "jun", "june",
    "jul", "july", "aug", "august", "sep", "sept", "september", "oct", "october", "nov",
    "november", "dec", "december", "mon", "monday", "tue", "tues", "tuesday", "wed",
    "wednesday", "thu", "thur", "thurs", "thursday", "fri", "friday", "sat", "saturday",
    "sun", "sunday", "am", "pm", "edt", "est", "pdt", "pst", "cdt", "cst", "gmt", "utc",
    "enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
    "setiembre", "octubre", "noviembre", "diciembre", "lunes", "martes", "miercoles",
    "jueves", "viernes", "sabado", "domingo",
}
# Restos de encabezados y formato de listas de correo (aparecen en el notebook 03 como artefactos).
ENCABEZADOS = {"wrote", "url", "date", "subject", "asunto", "cc", "bcc", "forwarded", "received", "fw", "fwd"}
# Nombres de personas, empresas, ciudades y software que solo existen por la base de origen.
# Ronda 1 (notebook 03, top 30 de v1) y ronda 2 (top 40 de v2: nombres propios con >= 90 %
# de sus correos en una sola base). Los nombres de pila comunes (tom, john...) NO se quitan:
# no son de una sola base y en español el nombre del destinatario es una señal legítima.
NOMBRES_BASE = {
    # ronda 1
    "enron", "vince", "kaminski", "louise", "hou", "ect", "hpl", "hplno", "opensuse",
    "ierant", "monkeyorg", "josemonkeyorg", "sabrae", "zajac",
    # ronda 2
    "houston", "daren", "corp", "postfix",
}
# Fragmentos sueltos de una URL ya aplastada ("http www sitio com"): el "http" se vuelve
# __url__ y estas piezas se descartan para no contar el mismo enlace varias veces.
PIEZAS_URL = {"www", "com", "org", "net", "html", "htm", "php", "asp", "aspx"}

PALABRAS_ELIMINADAS = MESES_DIAS | ENCABEZADOS | NOMBRES_BASE | PIEZAS_URL

# Palabras vacías en inglés (lista de NLTK). El texto en inglés de phishing_email.csv ya venía SIN
# estas palabras: "your", "the" o "is" aparecen 0 veces en el entrenamiento. Si la app las dejara
# en lo que pega el usuario, el modelo las vería por primera vez, con pesos aprendidos de unos pocos
# fragmentos en inglés dentro de SpaPhish (por ejemplo "this": -3,7 hacia legítimo). Se quitan para
# que el texto tenga en la app la misma forma que tuvo al entrenar. Se escriben sin apóstrofo
# porque la limpieza ya los quitó ("don't" -> "don t").
PALABRAS_VACIAS_EN = set("""
i me my myself we our ours ourselves you your yours yourself yourselves he him his himself she her hers herself
it its itself they them their theirs themselves what which who whom this that these those am is are was were be
been being have has had having do does did doing a an the and but if or because as until while of at by for with
about against between into through during before after above below to from up down in out on off over under again
further then once here there when where why how all any both each few more most other some such no nor not only own
same so than too very s t can will just don should now d ll m o re ve y ain aren couldn didn doesn hadn hasn haven
isn ma mightn mustn needn shan shouldn wasn weren won wouldn
""".split())

# --- Expresiones regulares para el texto crudo ---
_RE_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_RE_URL = re.compile(
    r"(?:https?://|www\.)\S+"                                         # http://..., www....
    r"|\b[\w-]+(?:\.[\w-]+)*\.(?:com|net|org|edu|gov|info|biz|xyz|top|ly|cr|io|co)\b(?:/\S*)?"
)
# Líneas de encabezado técnico completas (De:, To:, Message-ID:, X-Mailer:, Received:, ...)
_RE_ENCABEZADO = re.compile(
    r"^\s*(?:from|to|cc|bcc|date|sent|message-id|received|return-path|reply-to|"
    r"x-[\w-]+|content-[\w-]+|mime-version|de|para|fecha|enviado)\s*:.*$",
    re.IGNORECASE | re.MULTILINE,
)
_RE_FECHA = re.compile(
    r"\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b"        # 25/10/2024, 25-10-24
    r"|\b\d{4}-\d{2}-\d{2}\b"                   # 2024-10-25
    r"|\b\d{1,2}:\d{2}(?::\d{2})?\b"            # 10:54 o 10:54:46
    r"|(?<!\w)[+-]\d{4}\b"                      # zona horaria -0500
)
# Teléfonos (se buscan después de quitar la puntuación, así "713-853-3989" ya es "713 853 3989"):
#   EE. UU.: 3-3-4 dígitos.   Costa Rica: 8 dígitos que empiezan por 2,4,5,6,7,8 (con o sin
#   separador), evitando confundir un par de años como "2001 2002" con un teléfono.
_RE_TELEFONO = re.compile(
    r"\b\d{3} \d{3} \d{4}\b"
    r"|\b(?!(?:19|20)\d{2}\b)[245678]\d{3} ?\d{4}\b"
)
# Dominio o correo aplastado: "cnncom", "radishjmasonorg", "uytankmfgmailcom".
# Para "net" se exigen más letras antes (muchas palabras terminan así: "planet", "cabinet").
_RE_DIRECCION_APLASTADA = re.compile(r"^(?:[a-z0-9_]{3,}(?:com|org|edu|gov)|[a-z0-9_]{6,}net)$")
# Palabras reales que la regla anterior confundiría con un dominio.
_NO_SON_DIRECCIONES = {"telecom", "sitcom", "intercom", "internet", "ethernet"}


def _quitar_tildes(texto):
    texto = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in texto if not unicodedata.combining(c))


def _es_anio(token):
    return len(token) == 4 and token.isdigit() and 1900 <= int(token) <= 2099


def _limpiar_token(token):
    """Decide qué pasa con cada palabra. Devuelve el token final o None si se elimina."""
    if token in (URL, EMAIL, NUM, TEL):
        return token
    if set(token) == {"_"}:                      # separadores "______" de listas de correo
        return None
    if token in PALABRAS_ELIMINADAS:             # va primero: "www" suelto se descarta
        return None
    if token.startswith(("http", "www")):        # URL aplastada: "httpwwwcnncomfeedback"
        return URL
    if _RE_DIRECCION_APLASTADA.match(token) and token not in _NO_SON_DIRECCIONES:
        return EMAIL                             # correo o dominio aplastado
    if token.isdigit():
        return None if _es_anio(token) else NUM  # años fuera, otros números generalizados
    return token


def limpiar_texto(texto):
    """Normaliza un correo para el modelo.

    Pasos, en orden:
      1. minúsculas y sin tildes;
      2. elimina líneas de encabezado técnico (From:, Received:, X-...);
      3. reemplaza correos por __email__ y URLs por __url__ (antes de tocar la puntuación,
         porque la necesitan para reconocerse);
      4. elimina fechas y horas con formato (25/10/2024, 10:54, -0500) y une los
         separadores de miles (¢1.200 -> 1200) para que cuenten como un solo número;
      5. quita la puntuación y busca teléfonos (__tel__);
      6. revisa palabra por palabra: años fuera, números a __num__, URLs y correos
         aplastados a sus marcadores, y elimina meses, encabezados y nombres de las bases;
      7. si el texto está en inglés, quita las palabras vacías ("the", "your", "is"...).
    """
    if not isinstance(texto, str):
        texto = "" if texto is None else str(texto)
    t = _quitar_tildes(texto.lower())
    t = _RE_ENCABEZADO.sub(" ", t)
    t = _RE_EMAIL.sub(f" {EMAIL} ", t)
    t = _RE_URL.sub(f" {URL} ", t)
    t = _RE_FECHA.sub(" ", t)
    t = re.sub(r"(?<=\d)[.,](?=\d)", "", t)
    t = re.sub(r"[^a-z0-9_\s]", " ", t)          # puntuación fuera; "_" se queda por los marcadores
    t = " ".join(t.split())
    t = _RE_TELEFONO.sub(TEL, t)
    tokens = [tok for tok in (_limpiar_token(x) for x in t.split()) if tok]
    # 7. En inglés, sin palabras vacías: así venía el inglés de entrenamiento (phishing_email.csv),
    #    y el texto que pega el usuario debe tener la misma forma (ver PALABRAS_VACIAS_EN).
    if detectar_idioma(texto) == "en":
        tokens = [tok for tok in tokens if tok not in PALABRAS_VACIAS_EN]
    return " ".join(tokens)


# --- Detección de idioma ---
# Heurística simple y suficiente para dos idiomas: se cuentan palabras muy frecuentes de cada uno.
# No necesita librerías externas ni internet, y es fácil de explicar.
_FRECUENTES_ES = {
    "de", "la", "que", "el", "en", "y", "los", "las", "del", "se", "su", "sus", "por", "para",
    "con", "una", "un", "es", "al", "lo", "como", "mas", "pero", "le", "ya", "este", "esta",
    "usted", "tu", "te", "mi", "hola", "gracias", "cuenta", "correo", "si", "no", "porque",
    "estimado", "buenos", "dias", "favor", "sera", "aqui",
}
_FRECUENTES_EN = {
    "the", "to", "and", "of", "you", "your", "is", "in", "for", "it", "this", "that", "on",
    "with", "be", "are", "please", "we", "have", "our", "hello", "hi", "thanks", "thank",
    "dear", "will", "was", "from", "my", "i", "can", "what", "how", "if", "not", "do", "here",
}


def detectar_idioma(texto, por_defecto="es"):
    """Devuelve "es" o "en" según qué idioma tiene más palabras frecuentes.

    Si hay empate o no hay pistas (por ejemplo "ok"), devuelve `por_defecto`. El chatbot
    pasa el idioma actual de la conversación, para no cambiar de idioma por un mensaje corto.
    """
    palabras = re.findall(r"[a-z]+", _quitar_tildes(str(texto).lower()))
    es = sum(p in _FRECUENTES_ES for p in palabras)
    en = sum(p in _FRECUENTES_EN for p in palabras)
    if es == en:
        return por_defecto
    return "en" if en > es else "es"
