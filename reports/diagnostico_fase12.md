# Fase 12.1: diagnóstico de los fallos de las pruebas manuales

Se hizo antes de tocar código. Los textos completos de M01 a M06 todavía no están en el repositorio. Este informe
usa los fragmentos citados en el plan y el código actual. El veredicto de cada caso se puede deducir del código sin
ambigüedad, como se explica en cada punto. Cuando lleguen los textos, se confirma con `analizar_correo()`.

## Las secciones "vacías": no es un error

Se analizó un correo en la app real (con `streamlit.testing`) y se revisó lo que dibuja cada desplegable:

| Desplegable | Contenido real (aproximación de M03) |
|---|---|
| 🔎 Señales que encontré | "🔴 Pide discreción o evitar los canales habituales («mantenga esto confidencial»)…" |
| ⚖️ Palabras que más pesaron | "**Hacia phishing:** `antes`, `esto`, `dias`, `necesito`, `confidencial` / **Hacia legítimo:** `no`, `medio`…" |

`analizar_correo()` devuelve las listas llenas, y `app.py` las muestra dentro de `st.expander`. Al copiar el texto de
la página con los desplegables cerrados, su contenido no se copia, y por eso parecían vacíos.

Sí hay un problema real de presentación: los desplegables cerrados no dejan ver que tienen contenido, y en
"Palabras que más pesaron" aparecen palabras vacías ("esto", "no", "medio") que no explican nada. Se trata en 12.4.

## M03 (fraude BEC): "legítimo, 28 %"

El modelo da una probabilidad baja: el texto no se parece al phishing de los datasets, que casi siempre trae
enlaces o pide contraseñas. Las reglas tampoco lo corrigen, por tres huecos:

1. **La urgencia no detecta "antes de finalizar la jornada".** El patrón está en `src/indicadores.py`, líneas
   161 a 172 (`_URGENCIA`). Tiene "antes del cierre", "lo antes posible", "24 horas" y "urgente", pero ninguna
   variante de "finalizar la jornada", "final del día", "hoy" o "end of day".
2. **No existe un detector de solicitud financiera.** Ninguna regla busca "transferencia", "realice el pago" ni
   "wire transfer". El fraude BEC no pide contraseñas, pide dinero.
3. **No existe un detector de evasión de la verificación** ("estoy en reunión", "no puedo atender llamadas").

Lo único que se detectó fue `secretismo` («mantenga esto confidencial»). La regla R3, que es la que podía escalarlo
(`src/indicadores.py`, líneas 466 a 468), exige además una señal de **presión** del conjunto `SENALES_PRESION`
(urgencia, premio o enlace sospechoso). Como la urgencia no se detectó, R3 no se activó y quedó el veredicto del
modelo.

El mensaje "no había urgencia" sale de `resumen_senales()` (`src/conversacion.py`, línea 462), que, cuando no hay
señales, escribe una frase fija: "No encontré señales concretas como enlaces, urgencia o pedidos de datos". La frase
afirma cosas que nadie revisó con cuidado.

## M02 (compra con tarjeta): "✅ Parece legítimo (77 %)"

Es la regla **R4**. Es la única que puede producir "legítimo" con una probabilidad mayor a 0,60. Se activa cuando el
modelo no está muy seguro (menos de 0,97), no hay señales fuertes de riesgo y el correo dice que no hay que hacer
nada (`src/indicadores.py`, líneas 462 y 463). El veredicto final es razonable. El problema es de presentación:
`titulo_veredicto()` (`src/conversacion.py`, línea 441) pone siempre la probabilidad del **modelo** al lado del
veredicto **final**, y cuando las reglas lo cambiaron, se contradicen. Se resuelve en 12.5 separando las dos capas.

## M05 (verificación de identidad): "dudoso, 84 %" y "no encontré señales concretas"

El modelo dijo phishing (84 %). Como no encontró ninguna señal fuerte, **R2** lo bajó a dudoso (`src/indicadores.py`, líneas 464 y 465). La
petición de verificar la identidad no se detectó:

- `solicita_datos` necesita un verbo de pedido seguido de un dato sensible (`_DATOS_SENSIBLES` y `_RE_PEDIDO`, líneas 176 a 195). Entre los datos
  sensibles está "su identidad", pero el correo dice "complete la confirmación **de** identidad", y "su sesión
  requiere verificación" no tiene ningún dato.
- No existe un detector específico de verificación de identidad.

Con el fragmento de M05, el único indicador que se activa es `saludo_generico` («Estimado usuario»).

## M06 (directorio de proveedores): "dudoso, 88 %"

El modelo dijo phishing por vocabulario. Es el sesgo ya documentado: palabras administrativas como "actualizar",
"proveedores" o "datos" abundan en el phishing de SpaPhish. **R2** lo bajó a dudoso porque no hay ninguna señal
concreta: la capa de reglas ya está amortiguando el error del modelo. Que llegue a "bajo riesgo" depende de la regla
de "correo inofensivo" de 12.3 y del tope que se defina con la batería.

## Otro hallazgo

Un correo corto como "Hola equipo, les comparto el directorio actualizado de proveedores para el trimestre.
Cualquier corrección me avisan por este medio. Saludos." (22 palabras) **no se reconoce como correo**: el bot
responde al saludo. `parece_correo()` exige 25 palabras, o 8 palabras más una pista de correo, y "Hola equipo,"
no cuenta como saludo de carta porque "equipo" va en minúscula. Hay que revisarlo con los textos reales de M06.

## Resumen

| Problema | Causa | Tipo | Subfase |
|---|---|---|---|
| M03 legítimo | Faltan los detectores de solicitud financiera y de evasión, la urgencia no cubre "finalizar la jornada", y R3 exige presión | Cobertura de reglas | 12.3 |
| M03 "no había urgencia" | Frase fija en `resumen_senales()` | Explicación | 12.4 |
| M02 "legítimo 77 %" | R4 cambia el veredicto y el título muestra la probabilidad del modelo | Presentación | 12.5 |
| M05 sin señales | No existe un detector de verificación de identidad | Cobertura de reglas | 12.3 |
| M06 dudoso 88 % | Sesgo de vocabulario del modelo, ya amortiguado por R2 | Modelo (calibración) y reglas | 12.3 y 12.6 |
| Secciones vacías | No es un error: es el desplegable cerrado. Sí sobran palabras vacías en la lista | Presentación | 12.4 |
