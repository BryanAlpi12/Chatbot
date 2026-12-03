"""Indicadores explicables de phishing, detectados con reglas sobre el texto original.

Para qué sirven:
  1. Explicar el veredicto con señales concretas que una persona entiende
     ("te pide tu contraseña"), no solo con palabras sueltas del modelo.
  2. Aplicar un ajuste leve y documentado al veredicto del modelo (ver `ajustar_veredicto`).

Cada indicador es un diccionario:
    id          nombre corto ("urgencia", "solicita_datos"...)
    tipo        "riesgo" (apunta a phishing) o "confianza" (apunta a legítimo)
    mensaje     {"es": ..., "en": ...} texto para el usuario
    evidencia   fragmentos del correo que activaron la regla
"""

import re
import unicodedata
from urllib.parse import urlparse


def _normalizar(texto):
    """Minúsculas y sin tildes, conservando la puntuación (las URLs la necesitan)."""
    t = unicodedata.normalize("NFKD", str(texto or "").lower())
    return "".join(c for c in t if not unicodedata.combining(c))


def _buscar(patron, texto):
    """Devuelve las coincidencias únicas de un patrón, en orden de aparición."""
    vistos = []
    for m in re.finditer(patron, texto):
        frase = m.group(0).strip()
        if frase not in vistos:
            vistos.append(frase)
    return vistos


# Una negación justo antes anula la señal: "ninguna acción inmediata", "no será suspendida".
_RE_NEGACION_PREVIA = re.compile(r"\b(?:no|ninguna|ningun|ninguno|sin|nunca|not|no need|never|without)\b(?:\W+\w+){0,3}\W*$")


def _buscar_sin_negar(patron, texto):
    """Como _buscar, pero descarta las coincidencias precedidas por una negación cercana."""
    vistos = []
    for m in re.finditer(patron, texto):
        frase = m.group(0).strip()
        if _RE_NEGACION_PREVIA.search(texto[max(0, m.start() - 40): m.start()]):
            continue
        if frase not in vistos:
            vistos.append(frase)
    return vistos


# Una posibilidad justo antes no es un pedido: "para que puedas hacer transferencias", "podrá realizar pagos".
_RE_POSIBILIDAD_PREVIA = re.compile(
    r"\b(?:puedas|puedes|puede|pueden|podra|podras|podran|podes|permite|permitira|para que|you can|you may|allows? you to)"
    r"\b(?:\W+\w+){0,2}\W*$")


def _buscar_pedido(patron, texto):
    """Como _buscar, pero descarta lo que se describe como posibilidad y no como pedido."""
    vistos = []
    for m in re.finditer(patron, texto):
        frase = m.group(0).strip()
        if _RE_POSIBILIDAD_PREVIA.search(texto[max(0, m.start() - 40): m.start()]):
            continue
        if frase not in vistos:
            vistos.append(frase)
    return vistos


def _indicador(id_, tipo, es, en, evidencia):
    return {"id": id_, "tipo": tipo, "mensaje": {"es": es, "en": en}, "evidencia": evidencia}


# ------------------------------------------------------------------ enlaces

_RE_URL = re.compile(
    r"https?://[^\s<>\"')\]]+"
    r"|www\.[^\s<>\"')\]]+"
    r"|\b[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:com|net|org|info|biz|xyz|top|click|link|live|icu|buzz|tk|ml|ga|cf|gq|ly|io|co|cr)"
    r"(?:/[^\s<>\"')\]]*)?"
)
# Enlaces que no aparecen como URL: marcadores de correos copiados o anonimizados ("[enlace]")
# y frases que remiten a un enlace que el texto pegado ya no muestra ("ingrese a este enlace").
_RE_ENLACE_OCULTO = re.compile(
    r"\[[^\]\n]{0,30}\b(?:enlace|link|url|vinculo|aqui|here)\b[^\]\n]{0,30}\]"
    r"|\b(?:este|el siguiente|siguiente) (?:enlace|link|vinculo)\b|\b(?:verification|following|this) link\b"
    r"|\b(?:haga|haz|de|da) clic (?:aqui|en el enlace|en este enlace)\b|\bclick (?:here|the link|this link)\b"
)

ACORTADORES = {"bit.ly", "tinyurl.com", "goo.gl", "t.co", "ow.ly", "is.gd", "cutt.ly", "rebrand.ly",
               "shorturl.at", "rb.gy", "tiny.cc", "s.id"}
DOMINIOS_RAROS = {"xyz", "top", "click", "link", "live", "icu", "buzz", "tk", "ml", "ga", "cf", "gq",
                  "zip", "mov", "rest", "cam"}


def extraer_urls(texto):
    return _buscar(_RE_URL, _normalizar(texto))


def _dominio(url):
    if not url.startswith(("http://", "https://")):
        url = "http://" + url
    return (urlparse(url).hostname or "").removeprefix("www.")


def _base_dominio(host):
    """Parte "registrable" aproximada: banco.fi.cr -> banco.fi.cr; login.banco.com -> banco.com."""
    partes = host.split(".")
    if len(partes) >= 3 and len(partes[-1]) == 2 and partes[-2] in {"co", "com", "fi", "go", "ac", "or", "ed"}:
        return ".".join(partes[-3:])
    return ".".join(partes[-2:])


def _motivo_url_rara(host):
    if re.fullmatch(r"\d{1,3}(?:\.\d{1,3}){3}", host):
        return "usa una dirección IP en lugar de un nombre"
    if host in ACORTADORES:
        return "usa un acortador que oculta el destino real"
    if host.startswith("xn--") or ".xn--" in host:
        return "usa caracteres que imitan a otro dominio (punycode)"
    if host.rsplit(".", 1)[-1] in DOMINIOS_RAROS:
        return f"usa un dominio poco común (.{host.rsplit('.', 1)[-1]})"
    if host.count("-") >= 3:
        return "tiene demasiados guiones, típico de dominios falsos"
    if host.count(".") >= 4:
        return "tiene demasiados subdominios, típico de dominios falsos"
    return None


def _indicadores_enlaces(texto):
    urls = extraer_urls(texto)
    ocultos = _buscar(_RE_ENLACE_OCULTO, _normalizar(texto))
    total = len(urls) + len(ocultos)
    resultado = []
    if total:
        resultado.append(_indicador(
            "enlaces", "riesgo",
            f"El correo trae {total} enlace{'s' if total > 1 else ''}. Nunca entres a tu banco ni a una cuenta "
            "desde un enlace de correo: escribe tú la dirección o usa la aplicación oficial.",
            f"The email contains {total} link{'s' if total > 1 else ''}. Never log in to your bank or an account "
            "from an email link: type the address yourself or use the official app.",
            urls + ocultos))
    raros = [(u, m) for u in urls if (m := _motivo_url_rara(_dominio(u)))]
    if raros:
        url, motivo = raros[0]
        resultado.append(_indicador(
            "enlace_sospechoso", "riesgo",
            f"Un enlace {motivo}: {url}",
            f"A link looks suspicious ({motivo}): {url}",
            [u for u, _ in raros]))
    return resultado


_RE_ANCLA = re.compile(r"<a\b[^>]*href\s*=\s*[\"']([^\"']+)[\"'][^>]*>(.*?)</a>", re.IGNORECASE | re.DOTALL)


def _indicador_texto_vs_destino(texto):
    """En correos HTML: el texto visible del enlace muestra un sitio y el href apunta a otro."""
    engaños = []
    for href, visible in _RE_ANCLA.findall(_normalizar(texto)):
        visible = re.sub(r"<[^>]+>", "", visible)
        dominios_visibles = extraer_urls(visible)
        if not dominios_visibles:
            continue
        real, mostrado = _dominio(href), _dominio(dominios_visibles[0])
        if real and mostrado and _base_dominio(real) != _base_dominio(mostrado):
            engaños.append(f"muestra {mostrado} pero lleva a {real}")
    if not engaños:
        return []
    return [_indicador(
        "enlace_enganoso", "riesgo",
        f"Un enlace dice ser de un sitio pero apunta a otro ({engaños[0]}).",
        f"A link pretends to go to one site but points to another ({engaños[0]}).",
        engaños)]


# ------------------------------------------------------------------ texto

_URGENCIA = (
    r"\burgente\b|\burgencia\b|\binmediat[oa]?(?:mente)?\b|\b(?:24|48|72) ?(?:horas|hrs|h)\b|\bhoy mismo\b"
    r"|\bsuspend(?:ida|ido|era|eremos|er)\b|\bbloque(?:ada|ado|o|ara|aremos|ar)\b|\bcancelad[ao]\b|\bexpir(?:a|ara|o|ado)\b"
    r"|\bvence hoy\b|\bultimo aviso\b|\bde lo contrario\b|\bevitar (?:el|la|su) (?:bloqueo|suspension|cierre|cancelacion)\b"
    r"|\bdejara de (?:recibir|funcionar)\b|\bse eliminara\b"
    r"|\burgent\b|\bimmediately\b|\bwithin (?:24|48|72) hours\b|\bsuspended\b|\blocked\b|\bexpires?\b"
    r"|\bfinal notice\b|\bact now\b|\bpermanently (?:closed|suspended|deleted)\b"
    # amenazas de consecuencia y apuro (agregadas tras las pruebas con correos bien redactados)
    r"|\bsuspension\b|\brestringid[oa]\b|\brestricted\b|\binaccesibles?\b|\binaccessible\b"
    r"|\bperder(?:a|an)? (?:el )?acceso\b|\blos(?:e|ing) (?:your )?access\b|\bpodria afectar\b"
    r"|\bmay result in\b|\bcould result in\b|\bfailure to\b|\blo (?:antes|mas pronto) posible\b"
    r"|\bas soon as possible\b|\bantes del cierre\b|\bwithin \d+ (?:hours|days)\b"
    # Fase 12: plazos del mismo día (fraude del CEO) y amenazas veladas. "hoy" y "today" sueltos NO están:
    # aparecen en el 9 % de los legítimos en español y "today" es igual de común en legítimos que en phishing
    # (validación y entrenamiento), así que se exige una expresión de plazo.
    r"|\bantes de (?:finalizar|terminar|que (?:finalice|termine)|el final de|el cierre de) (?:la|el) (?:jornada|dia)\b"
    r"|\bal (?:final|cierre) (?:de la jornada|del dia)\b|\ba la brevedad\b|\ben las proximas \d+ (?:horas|minutos)\b"
    r"|\bpara (?:mantener|conservar)(?:\W+\w+){0,3}?\W+(?:habilitad[oa]s?|activ[oa]s?)\b"
    r"|\bend of (?:the )?(?:business )?day\b|\bby today\b|\bbefore today\b|\basap\b|\bright away\b"
    r"|\bto (?:keep|maintain)(?:\W+\w+){0,3}?\W+(?:active|enabled)\b"
)

# Datos que una entidad seria no pide por correo
_DATOS_SENSIBLES = (
    r"contrasena|clave(?: de acceso| dinamica)?|\bpin\b|usuario y contrasena|credenciales"
    r"|(?:numero de )?tarjeta(?: de credito| de debito)?|\bcvv\b|\bcvc\b|codigo de (?:verificacion|seguridad)"
    r"|\btoken\b|\bcedula\b|\biban\b|numero de cuenta|datos bancarios|datos personales|datos de (?:su|tu) tarjeta"
    r"|password|credit card|card number|verification code|security code|social security|\bssn\b"
    r"|bank account|account number|login credentials|banking details"
    r"|informacion (?:personal|bancaria)|(?:su|tu) identidad|personal (?:information|details|data)"
    r"|bank(?:ing)? (?:information|details)|your identity"
)
_VERBOS_PEDIDO = (
    r"envie|envia|enviar|responda|responde|responder|proporcione|proporciona|confirme|confirma|confirmar"
    r"|ingrese|ingresa|ingresar|actualice|actualiza|actualizar|verifique|verifica|verificar|digite|digita"
    r"|indique|indica|comparta|comparte|complete|completa|valide|valida|validar|introduzca|facilite|necesitamos"
    r"|send|reply|provide|confirm|enter|update|verify|submit|fill|share|validate"
)
# Verbo de pedido y dato sensible a menos de ~8 palabras, en cualquier orden.
_RE_PEDIDO = re.compile(
    rf"\b(?:{_VERBOS_PEDIDO})\b(?:\W+\w+){{0,8}}?\W+(?:{_DATOS_SENSIBLES})"
    rf"|(?:{_DATOS_SENSIBLES})(?:\W+\w+){{0,4}}?\W+(?:{_VERBOS_PEDIDO})\b"
)
# Variante estricta: pide que le ENVÍES los datos (respondiendo o mandándolos). Es lo que hace el
# phishing "sin enlaces" (como el de RR. HH.) y lo que ningún aviso legítimo hace. Se excluyen
# "envía" (puede ser "el banco te envía un código") e "ingrese" (puede ser una instrucción de la app).
_VERBOS_ENVIO = (
    r"envie|envienos|enviarnos|mande|mandenos|remita|responda|responde|respondanos|responder"
    r"|facilite|facilitenos|proporcionenos|indiquenos"
    r"|reply(?: to this (?:e-?mail|message))? with|send us|email us|provide us(?: with)?|send (?:it|them) back"
)
_RE_PEDIDO_ENVIO = re.compile(rf"\b(?:{_VERBOS_ENVIO})\b(?:\W+\w+){{0,8}}?\W+(?:{_DATOS_SENSIBLES})")

# Frases de advertencia legítimas que mencionan datos sin pedirlos
_RE_NEGACION = re.compile(
    r"\b(?:nunca|jamas|no)\b(?:\W+\w+){0,4}?\W+(?:solicitaremos|pediremos|pedimos|solicitamos|comparta|compartas"
    r"|envie|envies|revele|reveles|proporcione)\b|\bnever\b(?:\W+\w+){0,4}?\W+(?:ask|share|request)|\bdo not share\b"
)

_PREMIOS = (
    r"\bpremio\b|\bganador[a]?\b|\bgano\b|\bha ganado\b|\bfelicidades\b|\bfelicitaciones\b|\bsorteo\b"
    r"|\breembolso\b|\bdevolucion de impuestos\b|\bsaldo a su favor\b|\bherencia\b|\bloteria\b"
    r"|tarjeta de regalo|\brecompensa\b|\bbeneficiario\b"
    r"|\bprize\b|\bwinner\b|\bcongratulations\b|\breward\b|\brefund\b|\blottery\b|\binheritance\b|gift card"
)

_SALUDO_GENERICO = (
    r"\b(?:estimad[oa]s?|querid[oa]s?|apreciad[oa]s?) (?:cliente|usuari[oa]|client[ea]|miembro|titular|senor\(?a?\)?)\b"
    r"|\bhola (?:cliente|usuari[oa])\b"
    r"|\bdear (?:customer|user|client|member|account holder|valued customer|sir/madam|sir or madam)\b"
)

_ADJUNTOS = (
    r"\b[\w-]+\.(?:zip|rar|7z|exe|scr|bat|js|vbs|iso|html?|docm|xlsm|pptm)\b"
    r"|\b(?:archivo|documento|factura|comprobante) adjunt[oa]\b|\b(?:ver|abra|abrir|descargue|descargar) (?:el )?adjunto\b"
    r"|\badjunto (?:encontrara|encontraras|le enviamos|te enviamos)\b"
    r"|\battached (?:invoice|file|document|receipt)\b|\bopen the attachment\b|\b(?:please )?(?:find|see) (?:the )?attached\b"
    r"|\b(?:le |les |te )?adjuntamos\b|\bse adjunta\b|\bencontrara adjunt[oa]\b"
)

# Señal de confianza: remite a canales oficiales en vez de dar un enlace
_CANAL_OFICIAL = (
    r"(?:pagina|sitio|portal|aplicacion|app) (?:web )?oficial|aplicacion movil|banca en linea"
    r"|numero que aparece (?:en|al reverso de) (?:su|tu) tarjeta|(?:sucursal|oficina)(?:es)? mas cercana"
    r"|escribiendo (?:usted|tu) mism[oa] la direccion|official (?:website|app|application|telephone|phone)"
    r"|number on the back of your card|canales? oficiales?|directamente (?:a|en|desde) (?:nuestra|la|su) (?:aplicacion|app|pagina)"
    r"|ingresando directamente|official channels?|(?:opening|open) our (?:app|application) directly"
)

# Cambio de cuenta bancaria para pagos: la base del fraude de facturas y proveedores (BEC).
# Un proveedor real casi nunca cambia su cuenta por correo, y si lo hace se confirma por teléfono.
_CAMBIO_BANCARIO = (
    r"\b(?:nueva|nuevas|nuevo|nuevos) (?:cuenta|cuentas|datos|numero de cuenta|informacion) (?:bancari[oa]s?|de (?:pago|deposito))"
    r"|\bcambio (?:de|en) (?:la |los |nuestra |nuestros )?(?:cuenta|datos|informacion) (?:bancari[oa]s?|de pago)"
    r"|\b(?:actualizamos|hemos actualizado|cambiamos|hemos cambiado) (?:nuestra|nuestros|la|los) (?:cuenta|datos) bancari"
    r"|\bnew (?:bank|banking|payment) (?:account|details|information)|\b(?:updated|changed?) (?:our )?bank(?:ing)? (?:account|details|information)"
    r"|\bchange (?:of|in|to) (?:our )?bank(?:ing)? (?:account|details|information)"
    # Fase 12: la empresa "ha actualizado sus datos bancarios" y pide pagar "a la nueva cuenta"
    r"|\b(?:ha|han|hemos) (?:actualizado|cambiado) (?:sus|nuestros|los|su|nuestra|la) (?:datos|cuenta|informacion) bancari"
    r"|\b(?:a|en) la nueva cuenta\b|\bnueva cuenta iban\b|\bto (?:the|our) new (?:bank )?account\b"
)

# ---- Fase 12: fraude financiero y BEC (Business Email Compromise, "fraude del CEO")
# Los datasets casi no traen este fraude: "transferencia" aparece en el 1 % de SpaPhish. Por eso el modelo
# no lo reconoce y se cubre con reglas.

# Pedido de mover dinero. Se exige un PEDIDO (verbo + transferencia/pago) o algo pendiente de pagar: la
# palabra suelta "transferencia" o "pago" aparece en muchos correos normales ("transferencia de
# conocimiento", "el pago de la beca ya está disponible").
_SOLICITUD_FINANCIERA = (
    r"\b(?:realice|realicen|realizar|haga|hagan|hacer|efectue|efectuar|tramite|tramitar|proceda con|procesar|procese"
    r"|envie|enviar|deposite|depositar|transfiera|transferir|gire|girar)(?:\W+\w+){0,2}?\W+"
    r"(?:transferencia|transferencias|pago|pagos|deposito|giro|sinpe)\b"
    r"|\btransferencias? (?:pendientes?|bancarias? (?:urgentes?|pendientes?))\b|\b(?:pagos?|facturas?) pendientes?\b"
    r"|\b(?:compre|comprar|adquiera) (?:\w+ )?tarjetas? de regalo\b"
    r"|\bwire (?:transfer|the (?:funds|money|payment))\b|\b(?:make|process|send|complete) (?:a|the) (?:wire|payment|transfer)\b"
    r"|\b(?:outstanding|pending|overdue) (?:invoice|payment)s?\b|\bbuy (?:\w+ )?gift cards?\b"
)

# Evitar que la víctima confirme por otro canal: "estoy en reunión", "no me llame".
# "por este medio" suelto NO cuenta: es una despedida común ("me avisan por este medio").
_EVASION = (
    r"\b(?:estoy|me encuentro|estare) en (?:una )?(?:reunion|junta|conferencia|viaje|vuelo)\b"
    r"|\bno (?:puedo|podre|voy a poder) (?:atender|contestar|recibir|tomar) (?:llamadas|el telefono|su llamada)\b"
    r"|\bno (?:me )?(?:llame|llames|llamen)\b|\b(?:responda|respondame|comuniquese) (?:solo|unicamente) por (?:correo|este medio)\b"
    r"|\b(?:i[\'’ ]?m|i am) (?:in a meeting|traveling|on a flight)\b"
    r"|\b(?:can[\'’ ]?t|cannot|unable to) (?:take|answer) (?:calls|the phone|your call)\b"
    r"|\b(?:do not|don[\'’ ]?t) call\b|\b(?:reply|respond|communicate) only (?:by|via) email\b"
)

# Cargo de autoridad. Solo, no significa nada (casi todo correo institucional lo trae);
# es un agravante cuando acompaña a un pedido de dinero con presión.
_AUTORIDAD = (
    r"\b(?:direccion|gerencia) general\b|\bgerente(?: general| financier[oa])?\b|\bdirector(?:a)?(?: general| ejecutiv[oa]| financier[oa])?\b"
    r"|\bpresidente\b|\bpresidencia\b|\bjunta directiva\b|\bceo\b|\bcfo\b|\bchief (?:executive|financial) officer\b"
    r"|\bmanaging director\b"
)

# Pedir que confirmes tu identidad o tu acceso, aunque no mencione la contraseña ni traiga un enlace
# (M05: "complete la confirmación de identidad"; C01: "confirmar que la información de acceso... sigue siendo válida").
# En español se exige un PEDIDO: un imperativo ("verifique su identidad") o una obligación ("necesitamos
# confirmar", "es necesario validar"). El infinitivo suelto describe ("mecanismos para verificar tu identidad"
# en unos términos y condiciones legítimos del conjunto de validación) y no cuenta.
_OBJETO_VERIFICACION = r"(?:identidad|cuenta|informacion de acceso|datos de acceso|acceso)\b"
_VERIFICACION_IDENTIDAD = (
    rf"\b(?:verifique|verifica|confirme|confirma|valide|valida|compruebe|acredite|verifiquen|confirmen|validen)"
    rf"(?:\W+\w+){{0,2}}?\W+{_OBJETO_VERIFICACION}"
    rf"|\b(?:necesitamos|necesita|necesitas|es necesario|es indispensable|debe|debera|debes|se requiere|requerimos"
    rf"|le solicitamos|solicitamos|le pedimos)(?:\W+\w+){{0,2}}?\W+(?:verificar|confirmar|validar|comprobar|acreditar)"
    rf"(?:\W+\w+){{0,3}}?\W+{_OBJETO_VERIFICACION}"
    r"|\b(?:complete|completa|realice|realiza|haga|finalice|inicie|efectue)(?:\W+\w+){0,3}?\W+(?:verificacion|confirmacion"
    r"|validacion) (?:de )?(?:su |tu |la )?(?:identidad|cuenta)\b|\bverificacion requerida\b"
    r"|\b(?:su|tu) (?:cuenta|sesion|acceso) (?:requiere|necesita) (?:una )?verificacion\b"
    # En inglés solo pedidos dirigidos al lector ("your"): "verification required" o "validate header identity"
    # aparecen en correos técnicos legítimos de Enron (medido en validación).
    r"|\b(?:verify|confirm|validate|re-?confirm) your (?:identity|account|access|login)\b"
    r"|\b(?:complete|finish) the identity (?:confirmation|verification)\b"
    r"|\byour (?:current )?(?:access )?(?:account|session|access|login) (?:requires?|needs?) (?:verification|to be verified)\b"
)

# Señal de confianza: el correo dice expresamente que no tienes que hacer nada
_SIN_ACCION = (
    r"no (?:necesita|necesitas|tiene que|tienes que|es necesario) (?:hacer|realizar) (?:nada|ninguna accion)"
    r"|no se requiere (?:ninguna )?accion|no (?:additional |further |other )?action (?:is )?(?:required|needed|necessary)"
    r"|no (?:necesita|es necesario) (?:realizar )?(?:ninguna )?accion adicional"
)

# Secretismo: pedir discreción o evitar los canales normales es típico del fraude del CEO
# Solo PEDIDOS de discreción: la palabra "confidencial" suelta aparece en los avisos legales
# al pie de muchos correos corporativos legítimos, así que no basta.
_SECRETISMO = (
    r"\bconfidential (?:business )?(?:matter|request|task|project)\b|\b(?:asunto|tema|encargo) confidencial\b"
    r"|\bkeep (?:this|it) (?:confidential|between us|private)\b|\b(?:mantenga|mantengalo|manten|mantenlo) (?:esto |en )?(?:confidencial|reserva|secreto)\b"
    r"|\bno (?:lo|se lo) (?:comente|comentes|digas|diga)\b|\bdo not (?:tell|mention this to)\b|\bdiscrecion\b|\bbe discreet\b"
    r"|\b(?:cannot|can t|no puedo|no podemos) (?:discuss|talk about|hablar|comentar|discutir)\b"
    # Fase 12: "mantenga esta solicitud confidencial", "keep this request private"
    r"|\b(?:mantenga|mantengan|manten|mantener) (?:esta|este|la|el|esa|ese) (?:solicitud|informacion|operacion|transaccion"
    r"|gestion|tema|asunto|pedido|correo) (?:en )?(?:confidencial|reserva|secreto|privad[oa])\b"
    r"|\bkeep (?:this|the) (?:request|matter|transaction|email) (?:confidential|private|between us)\b"
)


def _indicadores_texto(texto):
    t = _normalizar(texto)
    resultado = []

    if (ev := _buscar_sin_negar(_URGENCIA, t)):
        resultado.append(_indicador(
            "urgencia", "riesgo",
            "Usa presión de tiempo o amenazas (" + ", ".join(f"«{e}»" for e in ev[:3]) + "), una táctica clásica "
            "para que actúes sin pensar.",
            "It uses time pressure or threats (" + ", ".join(f"“{e}”" for e in ev[:3]) + "), a classic trick "
            "to make you act without thinking.",
            ev))

    envios = [m.group(0) for m in _RE_PEDIDO_ENVIO.finditer(t)]
    pedidos = envios or [m.group(0) for m in _RE_PEDIDO.finditer(t)]
    negados = _buscar(_RE_NEGACION, t)
    if pedidos and not negados:
        if envios:
            es = (f"Te pide que le envíes datos sensibles («{envios[0]}»). Ninguna empresa, banco ni "
                  "departamento serio pide contraseñas, PIN, tarjeta, cuenta o cédula respondiendo un correo.")
            en = (f"It asks you to send sensitive data (“{envios[0]}”). No legitimate company, bank or "
                  "department asks for passwords, PINs, card or account details by email reply.")
        else:
            es = (f"Te pide datos sensibles («{pedidos[0]}»). Ingrésalos solo en la aplicación o el sitio "
                  "oficial que tú abras, nunca desde un enlace de correo.")
            en = (f"It asks for sensitive data (“{pedidos[0]}”). Only enter them in the official app or "
                  "website you open yourself, never from an email link.")
        ind = _indicador("solicita_datos", "riesgo", es, en, pedidos)
        ind["por_correo"] = bool(envios)   # True activa la regla R1
        resultado.append(ind)

    if (ev := _buscar(_PREMIOS, t)):
        resultado.append(_indicador(
            "premio_dinero", "riesgo",
            "Promete un premio, reembolso o dinero que no esperabas (" + f"«{ev[0]}»" + ").",
            "It promises a prize, refund or money you weren't expecting (" + f"“{ev[0]}”" + ").",
            ev))

    if (ev := _buscar(_SALUDO_GENERICO, t)):
        resultado.append(_indicador(
            "saludo_generico", "riesgo",
            f"Usa un saludo genérico («{ev[0]}») en lugar de tu nombre. Los avisos reales suelen "
            "personalizarse, aunque no siempre.",
            f"It uses a generic greeting (“{ev[0]}”) instead of your name. Real notices are usually "
            "personalized, though not always.",
            ev))

    if (ev := _buscar(_ADJUNTOS, t)):
        resultado.append(_indicador(
            "adjunto", "riesgo",
            f"Menciona un adjunto («{ev[0]}»), un medio común para distribuir programas maliciosos. "
            "No lo abras si no lo esperabas.",
            f"It mentions an attachment (“{ev[0]}”), a common way to spread malware. "
            "Don't open it if you weren't expecting it.",
            ev))

    if (ev := _buscar(_SECRETISMO, t)):
        resultado.append(_indicador(
            "secretismo", "riesgo",
            f"Pide discreción o evitar los canales habituales («{ev[0]}»). Es típico del fraude que suplanta a un "
            "jefe o directivo: confírmalo hablando directamente con esa persona.",
            f"It asks for secrecy or to avoid the usual channels (“{ev[0]}”). This is typical of CEO fraud: "
            "confirm by talking to that person directly.",
            ev))

    if (ev := _buscar(_CAMBIO_BANCARIO, t)):
        resultado.append(_indicador(
            "cambio_bancario", "riesgo",
            f"Anuncia un cambio de cuenta bancaria para pagos («{ev[0]}»). Es la base del fraude de facturas: "
            "antes de pagar, confirma por teléfono con un contacto que ya conocías, nunca con los datos del correo.",
            f"It announces a change of bank account for payments (“{ev[0]}”). This is the core of invoice fraud: "
            "before paying, confirm by phone with a contact you already knew, never with the details in the email.",
            ev))

    if (ev := _buscar_pedido(_SOLICITUD_FINANCIERA, t)):
        resultado.append(_indicador(
            "solicitud_financiera", "riesgo",
            f"Pide mover dinero («{ev[0]}»). Antes de pagar o transferir, confírmalo por teléfono o en persona con "
            "alguien que ya conocías, nunca respondiendo este correo.",
            f"It asks you to move money (“{ev[0]}”). Before paying or transferring, confirm by phone or in person "
            "with someone you already knew, never by replying to this email.",
            ev))

    if (ev := _buscar(_EVASION, t)):
        resultado.append(_indicador(
            "evasion_verificacion", "riesgo",
            f"Evita que lo confirmes por otro medio («{ev[0]}»). Los estafadores se dicen ocupados para que no "
            "llames a la persona real.",
            f"It keeps you from confirming another way (“{ev[0]}”). Scammers claim to be busy so you won't call "
            "the real person.",
            ev))

    if (ev := _buscar(_AUTORIDAD, t)):
        resultado.append(_indicador(
            "autoridad", "riesgo",
            f"Habla en nombre de un cargo de autoridad («{ev[0]}»). Por sí solo no es sospechoso, pero junto a "
            "un pedido de dinero urgente es el patrón del fraude del CEO.",
            f"It speaks on behalf of an authority figure (“{ev[0]}”). On its own that's not suspicious, but with an "
            "urgent money request it's the CEO-fraud pattern.",
            ev))

    if (ev := _buscar_sin_negar(_VERIFICACION_IDENTIDAD, t)):
        resultado.append(_indicador(
            "verificacion_identidad", "riesgo",
            f"Te pide verificar tu identidad o tu acceso («{ev[0]}»). Si crees que es real, entra tú a la "
            "aplicación o página oficial; nunca lo hagas desde el correo.",
            f"It asks you to verify your identity or access (“{ev[0]}”). If you think it's real, open the official "
            "app or website yourself; never do it from the email.",
            ev))

    if (ev := _buscar(_SIN_ACCION, t)):
        resultado.append(_indicador(
            "sin_accion", "confianza",
            f"Dice expresamente que no tienes que hacer nada («{ev[0]}»). El phishing casi siempre te pide actuar.",
            f"It explicitly says you don't need to do anything (“{ev[0]}”). Phishing almost always asks you to act.",
            ev))

    if (ev := _buscar(_CANAL_OFICIAL, t)):
        resultado.append(_indicador(
            "canal_oficial", "confianza",
            f"Te remite a un canal oficial («{ev[0]}») en lugar de darte un enlace. Eso es típico de "
            "los avisos legítimos.",
            f"It refers you to an official channel (“{ev[0]}”) instead of giving you a link, which is "
            "typical of legitimate notices.",
            ev))
    return resultado


# ------------------------------------------------------------------ API

def _fragmento_original(fragmento, texto):
    """Recupera cómo estaba escrito un fragmento en el correo ("envie su contrasena" -> "envíe su contraseña").

    Las reglas buscan sobre el texto normalizado (sin tildes ni mayúsculas) para no perderse variantes,
    pero al usuario se le muestra la frase tal como la escribió el remitente. Se arma el texto
    normalizado carácter por carácter recordando de qué posición del original viene cada uno.
    """
    normalizado, origen = [], []
    for i, c in enumerate(texto):
        for n in _normalizar(c):
            normalizado.append(n)
            origen.append(i)
    inicio = "".join(normalizado).find(fragmento)
    if inicio < 0 or not fragmento:
        return fragmento          # no debería pasar; si pasa, se deja la versión normalizada
    fin = origen[inicio + len(fragmento) - 1] + 1
    original = texto[origen[inicio]:fin]
    # Se respeta la tilde, pero no los gritos del remitente: «SUSPENDIDA» se muestra «suspendida»
    return original.lower() if original.isupper() else original


def _con_evidencia_original(indicador, texto):
    """Cambia la evidencia normalizada por la original, también dentro de las comillas del mensaje."""
    # Las URL se muestran en minúsculas a propósito; las frases ("haga clic aquí") sí recuperan su forma original
    de_enlace = indicador["id"] in {"enlaces", "enlace_sospechoso", "enlace_enganoso"}
    es_url = lambda f: de_enlace and bool(re.search(r"[./]", f))   # noqa: E731
    originales = [f if es_url(f) else _fragmento_original(f, texto) for f in indicador["evidencia"]]
    for idioma, mensaje in indicador["mensaje"].items():
        for normal, original in zip(indicador["evidencia"], originales):
            mensaje = mensaje.replace(f"«{normal}»", f"«{original}»").replace(f"“{normal}”", f"“{original}”")
        indicador["mensaje"][idioma] = mensaje
    indicador["evidencia"] = originales
    return indicador


# Nombre corto de cada señal, para las explicaciones ("Lo que me hizo sospechar: ...")
NOMBRES_INDICADOR = {
    "enlaces": {"es": "enlaces", "en": "links"},
    "enlace_sospechoso": {"es": "un enlace sospechoso", "en": "a suspicious link"},
    "enlace_enganoso": {"es": "un enlace engañoso", "en": "a deceptive link"},
    "urgencia": {"es": "urgencia o amenazas", "en": "urgency or threats"},
    "solicita_datos": {"es": "pedido de datos sensibles", "en": "a request for sensitive data"},
    "premio_dinero": {"es": "promesa de dinero o premios", "en": "a promise of money or prizes"},
    "saludo_generico": {"es": "saludo genérico", "en": "a generic greeting"},
    "adjunto": {"es": "un adjunto", "en": "an attachment"},
    "secretismo": {"es": "pide confidencialidad", "en": "asks for confidentiality"},
    "cambio_bancario": {"es": "anuncia un cambio de cuenta bancaria", "en": "announces a change of bank account"},
    "solicitud_financiera": {"es": "pide mover dinero", "en": "asks you to move money"},
    "evasion_verificacion": {"es": "evita que lo confirmes por otro medio", "en": "keeps you from confirming another way"},
    "autoridad": {"es": "invoca un cargo de autoridad", "en": "invokes an authority figure"},
    "verificacion_identidad": {"es": "pide verificar tu identidad o acceso", "en": "asks you to verify your identity or access"},
    "canal_oficial": {"es": "remite a un canal oficial", "en": "refers to an official channel"},
    "sin_accion": {"es": "no te pide hacer nada", "en": "doesn't ask you to do anything"},
}

# Peso de cada señal. Es INFORMATIVO: ordena la explicación (lo más grave primero) y resume la evidencia.
# Las decisiones NO suman pesos: usan las combinaciones documentadas en evaluar_riesgo(), que se pueden
# explicar una por una en la defensa.
#   3 = el engaño en sí (pide datos, dinero, identidad, cambia la cuenta)   2 = presión o señal de enlace
#   1 = agravante débil (aparece también en muchos legítimos)              -1 = señal a favor del correo
PESOS = {
    "solicita_datos": 3, "solicitud_financiera": 3, "cambio_bancario": 3, "verificacion_identidad": 3,
    "enlace_enganoso": 3, "enlace_sospechoso": 2, "enlaces": 2, "urgencia": 2, "secretismo": 2,
    "evasion_verificacion": 2, "premio_dinero": 2, "saludo_generico": 1, "adjunto": 1, "autoridad": 1,
    "canal_oficial": -1, "sin_accion": -1,
}


def detectar_indicadores(texto):
    """Devuelve la lista de indicadores encontrados en el texto original del correo.

    Cada indicador trae: id, nombre {es, en}, tipo, mensaje {es, en}, evidencia (todas las frases que lo
    activaron, tal como están escritas en el correo), fragmento (la primera de ellas, la que se cita) y peso.
    """
    if not texto or not str(texto).strip():
        return []
    texto = str(texto)
    indicadores = _indicadores_enlaces(texto) + _indicador_texto_vs_destino(texto) + _indicadores_texto(texto)
    indicadores = [_con_evidencia_original(i, texto) for i in indicadores]
    for i in indicadores:
        i["nombre"] = NOMBRES_INDICADOR[i["id"]]
        i["fragmento"] = i["evidencia"][0] if i["evidencia"] else ""
        i["peso"] = PESOS[i["id"]]
    return indicadores


def ids(indicadores):
    return {i["id"] for i in indicadores}


# Por debajo de este umbral, un "phishing" del modelo sin ninguna señal concreta se considera
# apoyado solo en vocabulario (R2) y un correo que no pide nada puede liberarse (R4).
# Elegido en VALIDACIÓN (español): 0,90, 0,95 y 0,97 dan exactamente el mismo resultado; 0,99 ya
# baja más phishing reales a "dudoso". Se toma 0,97, el más protector sin costo en validación.
CONFIANZA_ALTA = 0.97
# Señales de riesgo que impiden atenuar (R2) o liberar (R4). El saludo genérico y la autoridad quedan
# fuera: son muy comunes en avisos reales. El adjunto tampoco está: en el español de entrenamiento solo el
# 22 % de los correos que mencionan un adjunto son phishing (la base es 52 %); se muestra como advertencia.
SENALES_FUERTES = {"enlaces", "enlace_sospechoso", "enlace_enganoso", "urgencia", "solicita_datos",
                   "premio_dinero", "secretismo", "cambio_bancario",
                   "solicitud_financiera", "evasion_verificacion", "verificacion_identidad"}
# Para R3: lo que el estafador quiere (datos o silencio) y cómo presiona para conseguirlo
NUCLEO_ENGANO = {"solicita_datos", "secretismo", "cambio_bancario"}
SENALES_PRESION = {"urgencia", "premio_dinero", "enlace_sospechoso", "enlace_enganoso"}
# Para R5: cómo se presiona un pedido de dinero en el fraude del CEO
PRESION_FINANCIERA = {"urgencia", "secretismo", "evasion_verificacion"}


def evaluar_riesgo(prob_modelo, indicadores, veredicto_modelo=None):
    """Decisión final del sistema híbrido: combina la probabilidad del modelo con las señales de las reglas.

    El modelo reconoce el phishing que se parece a sus datos de entrenamiento (credenciales, enlaces, spam).
    Las reglas cubren lo que esos datos casi no traen, como el fraude del CEO, y frenan al modelo cuando
    solo reacciona al vocabulario. Las reglas se revisan en este orden; gana la primera que aplica.

    Escalan a PHISHING aunque el modelo diga otra cosa (Fase 12):
    R5  Pide mover dinero (solicitud_financiera) con al menos DOS agravantes entre urgencia, confidencialidad
        (secretismo) y evitar la verificación; un cargo de autoridad cuenta como agravante extra solo si ya
        hay uno de esos tres. Es el patrón completo del fraude del CEO (caso M03).
    R7  Pide verificar la identidad o el acceso Y trae un enlace o urgencia: es el phishing de credenciales
        sin la palabra "contraseña".

    Escalan a DUDOSO (como mínimo) si el modelo decía legítimo:
    R1  Pide que le ENVÍES datos sensibles por correo.
    R5  Pide mover dinero con UN agravante.
    R6  Anuncia un cambio de cuenta bancaria para pagos (M01). Siempre se verifica por teléfono.
    R7  Pide verificar la identidad o el acceso, sin enlace ni urgencia (M05).
    R3  Junta el núcleo del engaño (datos, secreto o cambio de cuenta) con presión (urgencia, premio, enlace raro).

    Libera a LEGÍTIMO ("bajo riesgo"), solo si NO hay ninguna señal fuerte de riesgo:
    R4  Dice expresamente que no hay que hacer nada y el modelo no está muy seguro (menos de CONFIANZA_ALTA).
    (R8, descartada) Se probó liberar cualquier correo "inofensivo" (sin ninguna señal fuerte ni adjunto)
        por debajo de un tope de probabilidad. En VALIDACIÓN no hay tope seguro: con 0,90 (el necesario para
        el caso M06, con 88 %) libera 2 phishing reales en español; en inglés, con 0,60 ya libera 35. Como la
        Fase 12 exige no aumentar los falsos negativos, no se implementó: esos correos quedan en "dudoso" (R2).

    Atenúa a DUDOSO:
    R2  El modelo dice phishing con menos de CONFIANZA_ALTA, pero no hay ninguna señal concreta.

    Una regla nunca declara legítimo un correo que tenga una señal fuerte de riesgo.
    Devuelve (veredicto_final, regla). La regla es None si el veredicto del modelo se mantuvo.
    """
    if veredicto_modelo is None:
        from src.clasificador import veredicto_desde_probabilidad   # import tardío: clasificador importa este módulo
        veredicto_modelo = veredicto_desde_probabilidad(prob_modelo)
    encontrados = ids(indicadores)
    fuertes = encontrados & SENALES_FUERTES

    def escalar(minimo, regla):
        """Sube el veredicto hasta `minimo` (nunca lo baja) y anota la regla solo si cambió algo."""
        orden = ["legitimo", "dudoso", "phishing"]
        if orden.index(veredicto_modelo) >= orden.index(minimo):
            return veredicto_modelo, None
        return minimo, regla

    # Escaladas a phishing
    presiones = encontrados & PRESION_FINANCIERA
    agravantes = len(presiones) + (1 if presiones and "autoridad" in encontrados else 0)
    if "solicitud_financiera" in encontrados and agravantes >= 2:
        return escalar("phishing", "R5")
    if "verificacion_identidad" in encontrados and encontrados & {"enlaces", "urgencia"}:
        return escalar("phishing", "R7")

    # Escaladas a dudoso
    pide_por_correo = any(i["id"] == "solicita_datos" and i.get("por_correo") for i in indicadores)
    if veredicto_modelo == "legitimo":
        if pide_por_correo:
            return "dudoso", "R1"
        if "solicitud_financiera" in encontrados and agravantes >= 1:
            return "dudoso", "R5"
        if "cambio_bancario" in encontrados:
            return "dudoso", "R6"
        if "verificacion_identidad" in encontrados:
            return "dudoso", "R7"
        if encontrados & NUCLEO_ENGANO and (encontrados - NUCLEO_ENGANO) & SENALES_PRESION:
            return "dudoso", "R3"
    elif veredicto_modelo == "dudoso" and pide_por_correo:
        return "dudoso", "R1"

    # Liberación (solo sin señales fuertes)
    if veredicto_modelo != "legitimo" and not fuertes:
        if prob_modelo < CONFIANZA_ALTA and "sin_accion" in encontrados:
            return "legitimo", "R4"

    # Atenuación
    if veredicto_modelo == "phishing" and prob_modelo < CONFIANZA_ALTA and not fuertes:
        return "dudoso", "R2"
    return veredicto_modelo, None


def ajustar_veredicto(veredicto_modelo, prob, indicadores):
    """Compatibilidad con el código anterior a la Fase 12: delega en evaluar_riesgo()."""
    return evaluar_riesgo(prob, indicadores, veredicto_modelo)
