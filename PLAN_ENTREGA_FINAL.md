# Plan de trabajo para Claude Code: entrega final del chatbot antiphishing

> **Para Claude Code:** este archivo es tu guía de trabajo. Léelo completo antes de tocar código.
> Trabaja por fases, en orden, y no pases a la siguiente sin cumplir los criterios de aceptación de la actual.

---

## 0. Contexto del proyecto

- **Curso:** Inteligencia Artificial (16-0584), ULACIT, Costa Rica. Proyecto final grupal.
- **Objetivo:** un chatbot que recibe el texto de un correo, dice si es phishing o legítimo y **explica por qué**, en una conversación natural en español (y también en inglés).
- **Quién te da instrucciones:** Bryan. Es su primer proyecto de Python y ML y tiene que **defender el código ante el profesor**. Por eso:
  - Antes de cada fase, explícale en 3 a 5 líneas qué vas a hacer y por qué.
  - Al terminar cada fase, explícale en palabras simples qué cambió, qué archivos tocaste y cómo comprobarlo él mismo.
  - Comenta el código en español, con comentarios que expliquen la intención, no lo obvio.
  - Si algo es ambiguo (rutas, nombres de archivos, decisiones que cambian resultados), **pregunta antes de asumir**.
- **Equipo:** MacBook Pro (macOS, zsh) y VS Code. La app también debe correr en **Windows con Python 3.12.10** (allí se instala con `py install 3.12`).

### Estado actual (lo que ya existe y funciona)

| Elemento | Detalle |
|---|---|
| Dataset inglés | Kaggle `phishing_email.csv`: 82.486 correos, columnas `text_combined` y `label`. Limpio: 82.077. División 70/15/15 → 57.453 / 12.312 / 12.312 |
| Dataset español | `data/SpaPhish.csv`: 1.391 correos sin duplicados (727 phishing, 664 legítimos), columnas `subject`, `body`, `Label`. División → 973 / 209 / 209 |
| Notebook 01 | Limpieza y división de datos |
| Notebook 02 | TF-IDF y comparación de modelos. F1 en validación: NB 0,9744, LR 0,9901, SVM lineal 0,9935 |
| Modelo actual | Regresión logística bilingüe, TF-IDF con 150.000 términos, peso 20 a las muestras en español |
| Resultados en prueba | Español: accuracy 0,97. Inglés: accuracy 0,98. 12 correos costarricenses escritos por Bryan: 12 de 12 |
| Modelos guardados | `models/tfidf_bilingue.joblib`, `models/modelo_bilingue.joblib` |
| App | `app.py` en Streamlit: pegar el correo, ver veredicto, probabilidad y palabras influyentes. Rechaza textos muy cortos |

### Problemas conocidos que hay que resolver

1. **Artefactos de fuente.** Entre las palabras de mayor peso aparecen `enron`, `vince`, `louise`, `713`, `0300` y años (`2004`, `2016`). El modelo aprendió en parte *de qué base viene el correo*, no solo si es phishing. Es una forma de sobreajuste o fuga de información.
2. **Casos difíciles mal clasificados:**
   - Un aviso legítimo de un banco salió como phishing (80 %).
   - Un phishing de "Recursos Humanos" **sin enlaces** salió como legítimo (71 %).
3. **Pendiente:** el notebook 03 de prueba por fuente con los CSV individuales.
4. **La app no es conversacional todavía.** Es un formulario de pegar y analizar.

---

## 1. Reglas de trabajo para Claude Code

1. **Fase 0 primero.** Explora el repo y confirma rutas reales antes de escribir nada.
2. **No sobrescribas los modelos actuales.** Guárdalos como versión 1 (`models/v1/…`) antes de reentrenar, para poder comparar.
3. **Fija semillas** (`random_state=42`) en todo lo que tenga aleatoriedad.
4. **Haz un commit de git al final de cada fase**, con un mensaje claro en español (ej. `fase 2: limpieza de artefactos y reentrenamiento`). Avisa antes de hacer push.
5. **No subas a git** datasets pesados, `.venv/`, `__pycache__/` ni el log de monitoreo. Usa `.gitignore`.
6. **Nada de API externas ni claves.** La solución debe correr **100 % local y gratis**, sin internet para usar la app.
7. **Ejecuta y verifica.** No des una fase por terminada sin correr el código y mostrar la salida (métricas, tests en verde, app levantando).
8. **Toda figura** (matrices, curvas) se guarda en `reports/figures/` como PNG, porque va al documento final.
9. **Si una métrica empeora**, no lo escondas: repórtalo y explica por qué puede ser aceptable o no.

---

## Fase 0: reconocimiento del repo

**Tareas**
- Listar la estructura completa del repo y la versión de Python del entorno virtual.
- Abrir los notebooks 01 y 02 y `app.py`, y resumirle a Bryan cómo está armado todo.
- Ubicar los CSV individuales por fuente (Enron, Nazario, SpamAssassin, CEAS, Ling, etc.). Si no están, **preguntar** de dónde descargarlos.
- Revisar si existe `requirements.txt`, `README.md` y `.gitignore`.

**Criterio de aceptación:** Bryan recibe un resumen del estado del repo y una lista de lo que falta, y confirma antes de seguir.

---

## Fase 1: notebook 03, prueba por fuente

**Objetivo:** medir si el modelo depende de la fuente del correo.

**Tareas**
- Crear `notebooks/03_prueba_por_fuente.ipynb`.
- Evaluar el modelo v1 sobre cada fuente por separado: accuracy, precisión, recall y F1, más la cantidad de correos por fuente.
- **Prueba de dejar una fuente fuera** (leave-one-source-out): entrenar sin una fuente y evaluar solo en ella. Si el rendimiento cae mucho, confirma que hay dependencia de la fuente.
- Listar las 30 palabras de mayor peso hacia phishing y hacia legítimo, y marcar cuáles son artefactos (nombres, números, fechas, encabezados).
- Guardar la tabla en `reports/metricas_por_fuente.csv` y el gráfico en `reports/figures/`.

**Criterio de aceptación:** existe una tabla por fuente y una conclusión escrita en el notebook que diga si hay dependencia de la fuente y cuánta.

---

## Fase 2: limpieza de artefactos y reentrenamiento (modelo v2)

**Objetivo:** que el modelo aprenda señales de phishing reales.

**Tareas**
- Crear `src/preprocesamiento.py` con una función `limpiar_texto(texto)` reutilizable que:
  - pase a minúsculas y normalice espacios;
  - reemplace URLs por el token `__url__`, correos por `__email__`, números por `__num__` y teléfonos por `__tel__`;
  - elimine encabezados técnicos (`From:`, `To:`, `Message-ID`, `X-…`, `Received:`, etc.);
  - elimine años y fechas;
  - elimine una lista de nombres y términos propios de las bases (`enron`, `vince`, `kaminski`, `louise`, `hou`, `ect`, etc.). Construye la lista a partir de lo encontrado en la Fase 1 y documéntala.
  - **conserve los tokens `__url__` y `__email__`**, porque la presencia de enlaces sí es una señal legítima.
- Usar **la misma función** en entrenamiento y en la app, para que no haya diferencias.
- Crear `notebooks/02b_reentrenamiento_v2.ipynb`, o un script `src/entrenar.py`, que:
  - aplique la limpieza nueva;
  - reentrene la regresión logística bilingüe con los mismos hiperparámetros base;
  - ajuste el hiperparámetro `C` con validación (prueba al menos 0.1, 1, 10) y el peso del español (1, 5, 10, 20), y elija según el F1 en español y en inglés en validación;
  - guarde `models/v2/tfidf.joblib`, `models/v2/modelo.joblib` y un `models/v2/metadata.json` con fecha, hiperparámetros, versiones de librerías y métricas.
- Comparar v1 contra v2 en una tabla: métricas en prueba (español e inglés), los 12 correos costarricenses, los 2 casos difíciles y el top de palabras influyentes.

**Criterio de aceptación:** el top 30 de palabras de v2 ya no tiene artefactos de fuente, y la tabla comparativa v1 contra v2 está guardada en `reports/`. Si las métricas bajan algo, debe quedar explicado que es a cambio de un modelo más honesto y generalizable.

---

## Fase 3: notebook 04, evaluación completa y comparación de enfoques

**Objetivo:** cubrir el criterio "Validación y análisis de resultados" de la rúbrica.

**Tareas** (en `notebooks/04_evaluacion_final.ipynb`)
- **Matriz de confusión** del modelo final en prueba: una para español, una para inglés y una global.
- **Curvas ROC y precisión-recall**, con el AUC de cada una.
- **Elección justificada del umbral.** En phishing conviene priorizar el recall de phishing. Mostrar cómo cambian la precisión y el recall con umbrales 0.3, 0.4, 0.5, 0.6 y 0.7, y recomendar uno.
- **Validación cruzada estratificada de 5 pliegues**, con la media y la desviación estándar del F1.
- **Comparación de enfoques** con los datos bilingües ya limpios, en una sola tabla con F1, tiempo de entrenamiento y tiempo de predicción:
  1. Naive Bayes + TF-IDF.
  2. Regresión logística + TF-IDF (modelo elegido).
  3. SVM lineal + TF-IDF.
  4. **Embeddings multilingües + regresión logística**, usando `sentence-transformers` con `paraphrase-multilingual-MiniLM-L12-v2`. Si es muy lento en el Mac, usa una muestra estratificada (por ejemplo 10.000 correos en inglés más todo el español) y deja la muestra documentada. Esto conecta el proyecto con los temas de Deep Learning y PLN del curso.
- **Robustez ante ruido:** evaluar el modelo con versiones alteradas del conjunto de prueba en español (errores de tipeo aleatorios, todo en mayúsculas, texto recortado al 50 %) y reportar cuánto baja el F1.
- **Análisis de errores:** listar los falsos positivos y falsos negativos en español, con su probabilidad, y escribir hipótesis de por qué fallan.
- **Calibración:** curva de calibración de la regresión logística, para justificar que la probabilidad mostrada en la app es confiable.
- Guardar todas las figuras en `reports/figures/` y la tabla comparativa en `reports/comparacion_modelos.csv`.

**Criterio de aceptación:** el notebook corre de principio a fin sin errores (Restart & Run All) y deja figuras y tablas listas para el documento.

---

## Fase 4: refactorizar a módulos reutilizables

**Objetivo:** que el código esté ordenado y que la app no dependa de los notebooks.

**Estructura objetivo:**

```
Chatbot/
├── README.md
├── requirements.txt
├── .gitignore
├── PLAN_ENTREGA_FINAL.md
├── app.py                    # solo interfaz (Streamlit)
├── data/                     # o README con enlaces de descarga
├── models/
│   ├── v1/
│   └── v2/                   # modelo final + metadata.json
├── notebooks/
│   ├── 01_datos.ipynb
│   ├── 02_modelo_base.ipynb
│   ├── 02b_reentrenamiento_v2.ipynb
│   ├── 03_prueba_por_fuente.ipynb
│   └── 04_evaluacion_final.ipynb
├── src/
│   ├── __init__.py
│   ├── preprocesamiento.py   # limpiar_texto()
│   ├── clasificador.py       # cargar modelo, predecir, palabras influyentes
│   ├── indicadores.py        # reglas: enlaces, urgencia, credenciales…
│   ├── conversacion.py       # intenciones y respuestas del chatbot
│   ├── monitoreo.py          # registro de consultas y retroalimentación
│   └── entrenar.py           # reentrenamiento reproducible por script
├── tests/
│   ├── test_preprocesamiento.py
│   ├── test_clasificador.py
│   ├── test_indicadores.py
│   └── test_conversacion.py
├── reports/
│   ├── figures/
│   └── *.csv
└── logs/                     # en .gitignore
```

**`src/clasificador.py`** debe exponer algo como:

```python
resultado = analizar_correo(texto)
# → {
#   "veredicto": "phishing" | "legitimo" | "dudoso",
#   "probabilidad_phishing": 0.93,
#   "palabras_influyentes": [("verifique", 0.41), ("contraseña", 0.37), ...],
#   "indicadores": [ {...}, ... ],   # viene de indicadores.py
#   "idioma": "es" | "en",
# }
```

**Criterio de aceptación:** `app.py` solo importa de `src/`, y las predicciones son idénticas a las del notebook para los mismos textos.

---

## Fase 5: indicadores explicables y zona de duda

**Objetivo:** mejorar las explicaciones y los casos difíciles sin depender solo del TF-IDF.

**Tareas** (en `src/indicadores.py`)

Detectar señales concretas en el texto original, cada una con un mensaje en español claro para el usuario:

| Indicador | Ejemplo de mensaje para el usuario |
|---|---|
| Enlaces presentes y cuántos | "El correo trae 3 enlaces. Nunca entres a tu banco desde un enlace de correo." |
| Enlace con IP o dominio raro (acortadores, `.xyz`, `.top`, guiones excesivos) | "Uno de los enlaces usa un acortador, lo que oculta el destino real." |
| Texto del enlace distinto al dominio real (si viene en HTML) | "El enlace dice ser de tu banco pero apunta a otro sitio." |
| Urgencia o amenaza ("urgente", "24 horas", "suspendida", "bloqueada") | "Usa presión de tiempo, una táctica clásica de phishing." |
| Solicitud de credenciales o datos (contraseña, PIN, clave, tarjeta, código de verificación) | "Te pide datos que ninguna entidad seria pide por correo." |
| Premios o dinero inesperado | "Promete un premio o un reembolso que no esperabas." |
| Saludo genérico ("Estimado cliente", "Dear user") | "No te llama por tu nombre." |
| Adjuntos sospechosos mencionados (.zip, .exe, .html, "factura adjunta") | "Menciona un adjunto, que es un medio común para distribuir malware." |

- Las reglas **no reemplazan al modelo**. Sirven para explicar y para un ajuste leve y documentado. Opciones (elige una, justifícala y documéntala en el notebook 04 con el impacto en métricas):
  - **A (recomendada):** las reglas solo explican; el veredicto lo da el modelo.
  - **B:** si el modelo da "legítimo" con poca confianza pero hay solicitud de credenciales y urgencia, se marca como "dudoso" (cubre el caso de RR. HH. sin enlaces).
- **Zona de duda:** si la probabilidad cae en un rango intermedio (definirlo con el análisis de umbrales de la Fase 3, por ejemplo de 0,40 a 0,60), el veredicto es "dudoso" y el bot recomienda verificar por otro canal.
- Volver a probar los 2 casos difíciles y los 12 correos costarricenses, y documentar el resultado.

**Criterio de aceptación:** cada análisis muestra al menos los indicadores encontrados (o dice que no encontró ninguno), y los 2 casos difíciles quedan correctos o como "dudoso" con una explicación razonable.

---

## Fase 6: chatbot conversacional (la parte principal)

**Objetivo:** que el usuario converse con el bot de forma natural. Ejemplo:

> **Usuario:** hola, me llegó este correo, ¿será real o es phishing?
> **Bot:** ¡Hola! Claro, pégame el texto completo del correo (asunto y cuerpo) y lo reviso.
> **Usuario:** *[pega el correo]*
> **Bot:** 🚨 **Muy probablemente es phishing (94 %).** Esto es lo que me hizo sospechar: … ¿Quieres saber qué hacer ahora?
> **Usuario:** ¿por qué dices que es falso?
> **Bot:** *[explica con más detalle las palabras influyentes y los indicadores]*
> **Usuario:** ya le di clic al enlace 😟
> **Bot:** *[pasos concretos: cambiar contraseña, llamar al banco, etc.]*

### Diseño técnico

- Interfaz con `st.chat_message` y `st.chat_input`, con el historial en `st.session_state`.
- **Sin LLM externo.** El bot funciona con detección de intenciones por reglas (palabras clave normalizadas, sin tildes y en minúsculas) más el clasificador. Así es gratis, local, explicable y defendible ante el profesor.
- **Estado de la conversación** en `st.session_state`: `esperando_correo`, `ultimo_analisis`, `idioma`.

### Intenciones mínimas (en `src/conversacion.py`)

| Intención | Cómo detectarla | Respuesta |
|---|---|---|
| `saludo` | hola, buenas, hey, hi, hello | Saludo y explicación breve de qué hace el bot |
| `quiere_analizar` | "me llegó un correo", "es phishing?", "es real?", "revisa esto" **sin** texto largo | Pedir que pegue el correo y pasar a `esperando_correo` |
| `correo_pegado` | Texto largo (más de ~25 palabras) o con señales de correo (Asunto:, De:, Estimado, URLs, firma) | Analizar y responder con veredicto, probabilidad, indicadores y una oferta de ayuda |
| `mensaje_mixto` | Frase introductoria **más** correo en el mismo mensaje ("hola me llegó esto: …") | **Separar** la introducción del correo y analizar solo el correo |
| `por_que` | por qué, explícame, cómo sabes | Explicación detallada del `ultimo_analisis` |
| `que_hago` | qué hago, cómo me protejo, qué recomiendas | Recomendaciones según el veredicto |
| `ya_hice_clic` | le di clic, puse mi contraseña, ya respondí, di mis datos | Pasos de respuesta a incidentes: cambiar contraseñas, contactar al banco, activar 2FA, reportar |
| `reportar` | dónde lo reporto, denunciar | Indicar que puede reportarlo a su banco o a la entidad suplantada y al OIJ (sin inventar números ni URLs: que Claude Code no ponga datos de contacto que no se puedan verificar, o deje un marcador `TODO` para que Bryan lo complete) |
| `otro_correo` | otro, analizar otro, tengo más | Reiniciar a `esperando_correo` |
| `ayuda` | ayuda, qué puedes hacer, cómo funciona | Explicar capacidades y limitaciones |
| `agradecimiento` / `despedida` | gracias, adiós, bye | Respuesta corta y amable |
| `fuera_de_tema` | Todo lo demás corto | Redirigir amablemente al tema |

- **Prioridad:** si el mensaje contiene un correo, analízalo aunque también tenga saludo o preguntas.
- **Idioma:** detectar si el usuario escribe en inglés y responder en inglés. Basta con una heurística simple por palabras frecuentes.
- **Respuestas variadas:** 2 o 3 variantes por intención, elegidas al azar, para que no suene robótico.
- **Formato del veredicto:**
  - Emoji y frase clara: 🚨 phishing / ✅ legítimo / ⚠️ dudoso.
  - Probabilidad en porcentaje, con una barra (`st.progress`).
  - "Señales que encontré" (indicadores) y "Palabras que más pesaron" (top 5), dentro de un `st.expander` para no saturar.
  - Siempre cerrar con una recomendación práctica.
- **Aviso fijo** en la barra lateral: es una herramienta de apoyo, puede equivocarse, y ante la duda hay que verificar con la entidad por un canal oficial.
- **Barra lateral:** botón "Nueva conversación", ejemplos de correo para probar (uno phishing y uno legítimo, inventados) y la versión del modelo.

### Casos de prueba obligatorios (también como tests)

1. "hola" → saludo.
2. "hola me llegó este correo, será real o es phishing?" (sin correo) → pide el correo.
3. Luego, pegar un phishing → veredicto de phishing.
4. "¿por qué?" → explicación del análisis anterior.
5. "ya le di clic 😟" → pasos de respuesta.
6. "hola, me llegó esto: Estimado cliente, su cuenta será suspendida en 24 horas, ingrese aquí http://… " → separa la introducción y analiza.
7. Un correo legítimo de la universidad → legítimo.
8. Los 2 casos difíciles conocidos.
9. Un mensaje en inglés → responde en inglés.
10. "cuál es la capital de Francia" → fuera de tema.
11. Texto vacío o "asdf" → manejo amable sin error.

**Criterio de aceptación:** los 11 casos funcionan en la app y en `tests/test_conversacion.py`.

---

## Fase 7: monitoreo y retroalimentación

**Objetivo:** cubrir "evidencias del funcionamiento y monitoreo" de la rúbrica.

**Tareas** (en `src/monitoreo.py`)
- Registrar cada análisis en `logs/consultas.csv` con: fecha y hora, id de sesión anónimo, **hash SHA-256 del texto** (nunca el texto completo, por privacidad), longitud, idioma, probabilidad, veredicto, versión del modelo y tiempo de respuesta en ms.
- Debajo de cada veredicto, botones 👍 "Acertó" / 👎 "Se equivocó", que actualicen la columna `retroalimentacion` del registro.
- Página o pestaña "📊 Monitoreo" en la app (`st.tabs` o páginas de Streamlit) con: total de consultas, porcentaje de phishing, legítimos y dudosos, tiempo promedio de respuesta, tasa de acierto según la retroalimentación y un gráfico por día.
- Documentar en el README cómo esos datos servirían para reentrenar en el futuro (ciclo de mejora continua).

**Criterio de aceptación:** después de 5 consultas de prueba, el CSV tiene 5 filas sin texto de correos y el panel de monitoreo las muestra.

---

## Fase 8: pruebas automáticas

**Tareas**
- `pytest` con tests para: limpieza de texto (que los artefactos se eliminen y `__url__` se conserve), carga del modelo y predicción, indicadores (cada regla con un ejemplo positivo y uno negativo), conversación (los 11 casos de la Fase 6) y monitoreo (que no guarde el texto).
- Un test de humo que verifique que los 12 correos costarricenses siguen clasificados correctamente con el modelo final. Si Bryan los tiene en un archivo, úsalo; si no, pídeselos.

**Criterio de aceptación:** `pytest` termina todo en verde, y se muestra la salida a Bryan.

---

## Fase 9: reproducibilidad y README

**Tareas**
- `requirements.txt` con **versiones fijas** (generado del entorno que funciona y depurado de paquetes innecesarios). Verificar compatibilidad con Python 3.12.
- `.gitignore` con `.venv/`, `__pycache__/`, `.ipynb_checkpoints/`, `logs/`, `.DS_Store` y los datasets pesados.
- `data/README.md` con el enlace de descarga de cada dataset y dónde colocar cada archivo.
- `README.md` principal en español con:
  1. Qué es el proyecto (2 párrafos).
  2. Captura de la app conversando (guardar en `reports/figures/`).
  3. Arquitectura en un diagrama Mermaid: usuario → interfaz de chat → motor de conversación → preprocesamiento → TF-IDF → regresión logística + indicadores → respuesta, más el registro de monitoreo.
  4. Requisitos (Python 3.12).
  5. Instalación paso a paso **para macOS y para Windows** por separado (crear el entorno virtual, activarlo, instalar dependencias).
  6. Cómo correr la app: `streamlit run app.py`.
  7. Cómo reentrenar: `python -m src.entrenar`.
  8. Cómo correr los tests: `pytest`.
  9. Resultados principales (tabla de métricas finales).
  10. Limitaciones conocidas y trabajo futuro.
  11. Créditos del equipo y del curso.

**Criterio de aceptación:** clonar el repo en una carpeta nueva y seguir el README al pie de la letra levanta la app sin errores. Haz esa prueba real en una carpeta temporal.

---

## Fase 10: verificación final

Checklist antes de declarar el proyecto terminado. Muestra a Bryan la evidencia de cada punto:

- [ ] Los notebooks 01, 02, 02b, 03 y 04 corren completos con Restart & Run All.
- [ ] El modelo v2 está guardado con su `metadata.json`.
- [ ] El top de palabras influyentes ya no tiene artefactos de fuente.
- [ ] Las figuras están en `reports/figures/`: matrices de confusión, ROC, PR, calibración, comparación de modelos, por fuente y robustez.
- [ ] La tabla comparativa v1 contra v2 y la tabla de enfoques están en `reports/`.
- [ ] La app conversa bien en los 11 casos de prueba.
- [ ] El monitoreo funciona y no guarda texto de correos.
- [ ] `pytest` está todo en verde.
- [ ] El README es reproducible en Mac (y con instrucciones para Windows).
- [ ] Todo está en git, con un commit por fase.
- [ ] Hay un archivo `reports/RESUMEN_TECNICO.md` con todas las decisiones y números finales, para que el equipo redacte el documento. Debe incluir: hiperparámetros elegidos y por qué, métricas finales, comparación de enfoques, umbral elegido, limitaciones y respuestas a las preguntas de defensa (¿por qué regresión logística y no SVM o BERT?, ¿qué es TF-IDF?, ¿por qué ese peso al español?, ¿cómo evitaron el sobreajuste?, ¿qué pasa con un correo sin enlaces?, ¿qué sesgos tiene el modelo?, ¿cómo se llevaría a producción?).

---

## Fase 11: despliegue en Streamlit Community Cloud

**Objetivo:** publicar el chatbot en un enlace público y gratuito que cualquiera pueda usar, incluido el profesor el día de la defensa.

> Netlify no sirve para este proyecto: solo ejecuta funciones en JavaScript, TypeScript o Go, y no corre Python después del build. Se usa **Streamlit Community Cloud** (gratis, se conecta a GitHub). Alternativa si falla: **Hugging Face Spaces**.

**Tareas de preparación (Claude Code)**
- Verificar el tamaño de todos los archivos de `models/`. GitHub rechaza archivos de más de 100 MB.
  - Si alguno se pasa, volver a guardarlo comprimido (`joblib.dump(obj, ruta, compress=3)`) y comprobar que las predicciones sean idénticas.
  - Si aún se pasa, proponer a Bryan reducir `max_features` del TF-IDF y medir el impacto en las métricas antes de decidir.
- Asegurarse de que los modelos finales (`models/v2/`) **sí estén en git**. Los datasets pesados no deben estarlo.
- Separar las dependencias:
  - `requirements.txt`: **solo lo que necesita la app** (streamlit, scikit-learn, joblib, pandas, numpy, etc.), con versiones fijas. Sin `sentence-transformers`, `jupyter`, `matplotlib` ni librerías de los notebooks.
  - `requirements-dev.txt`: todo lo demás (notebooks, tests, embeddings), con `-r requirements.txt` en la primera línea.
- Revisar que todas las rutas de `app.py` y `src/` sean **relativas a la raíz del repo** (usar `pathlib.Path(__file__).parent` para construirlas), porque Community Cloud ejecuta desde la raíz.
- Cargar el modelo con `@st.cache_resource` para que no se recargue en cada mensaje y la app respete el límite de ~1 GB de RAM.
- Crear `.streamlit/config.toml` en la raíz con el tema visual de la app (colores y fuente) y `[server] maxUploadSize` bajo, si hay subida de archivos.
- Monitoreo en la nube: el disco es temporal y `logs/consultas.csv` se borra al reiniciar o dormir la app.
  - Hacer que `monitoreo.py` cree la carpeta `logs/` si no existe y nunca falle si no puede escribir (try/except con aviso en consola).
  - Documentar esto en el README como limitación, y como mejora futura una base de datos externa.
- Actualizar el aviso de privacidad de la barra lateral: "No guardamos el texto de los correos. Evita pegar correos con datos personales sensibles."
- Probar en local, en una carpeta limpia, con un entorno virtual nuevo instalado **solo** con `requirements.txt` (no el dev), y verificar que `streamlit run app.py` funciona y que los 11 casos de la Fase 6 responden bien.
- Hacer commit y push a la rama `main`. **Avisar a Bryan antes del push.** (Acordado: Claude Code hace el commit y Bryan hace el push.)

**Pasos que hace Bryan (Claude Code debe guiarlo uno por uno)**
1. Entrar a share.streamlit.io e iniciar sesión con la cuenta de GitHub del repo.
2. Autorizar el acceso de Streamlit al repositorio (si el repo es privado, aceptar el permiso adicional).
3. Clic en **Create app** → elegir el repo, la rama `main` y el archivo `app.py`.
4. En **Advanced settings**, elegir la versión de Python que coincida con la del proyecto (3.12).
5. Elegir un subdominio claro (ej. `detector-phishing-ulacit`) y clic en **Deploy**.
6. Esperar el build revisando los logs. Si falla, copiar el error completo y pegárselo a Claude Code.

**Verificación en el enlace público**
- [ ] La app carga desde el celular y desde otra computadora.
- [ ] Los 11 casos de prueba de la Fase 6 funcionan igual que en local.
- [ ] Los 2 casos difíciles y 3 de los correos costarricenses dan el mismo resultado que en local.
- [ ] El panel de monitoreo registra las consultas de la prueba.
- [ ] Tiempo de respuesta aceptable (menos de ~2 segundos por análisis tras la primera carga).

**Documentación**
- Agregar al `README.md` una sección "Demo en línea" con el enlace y una nota: la app se duerme tras unas 12 horas sin uso y tarda un poco en despertar la primera vez.
- Agregar el enlace a `reports/RESUMEN_TECNICO.md` para el documento final y las diapositivas.

**Criterio de aceptación:** el enlace público funciona desde un dispositivo que no es la Mac de Bryan y pasa la verificación completa.

**Recordatorio para la defensa:** abrir el enlace unos 10 minutos antes de presentar para que la app esté despierta. Tener también la app corriendo en local como respaldo por si falla internet.

---

## Fase 12: robustez frente a fraude BEC, explicaciones coherentes y batería de evaluación local

**Contexto:** en las pruebas manuales (16 correos), el bot falló en patrones que los datasets públicos casi no traen:

| Caso | Resultado | Problema |
|---|---|---|
| M03: "realice una transferencia antes de finalizar la jornada… estoy en reunión… mantenga esto confidencial" | Legítimo (28 %) | **Falso negativo grave** (fraude tipo BEC). Además, dijo que no había urgencia cuando sí la había |
| M02: compra con tarjeta | "✅ Parece legítimo (probabilidad de phishing: 77 %)" | Veredicto y número contradictorios |
| M05: "su sesión requiere verificación… complete la confirmación de identidad" | Dudoso (84 %) | Dice "no encontré señales concretas", pero la solicitud de verificar identidad es una señal |
| M06: directorio de proveedores | Dudoso (88 %) | Probabilidad excesiva sin evidencia: posible falso positivo por vocabulario |
| Todos | — | Las secciones "Señales que encontré" y "Palabras que más pesaron" aparecieron vacías |

**Decisión de diseño:** **NO reentrenar el modelo** en esta fase. El modelo de lenguaje ya tiene buenas métricas. Los fallos son de cobertura de patrones, explicaciones y presentación. La solución es reforzar la capa de reglas (sistema híbrido: modelo + reglas) y medir con una batería fija. Cualquier cambio al modelo (calibración) se hace solo si mejora la batería y no empeora las métricas de prueba.

---

### 12.1 Diagnóstico primero (no cambiar nada todavía)

- Reproducir los 6 casos (M01 a M06) en local y mostrar a Bryan, para cada uno: la probabilidad cruda del modelo, la probabilidad o el veredicto final tras las reglas, qué reglas se activaron y qué devuelve exactamente `analizar_correo()`.
- **Verificar si las secciones vacías son un bug o solo un expander cerrado** (al copiar el texto de la app no se copia el contenido de un `st.expander`). Revisar el dict que devuelve el clasificador y lo que renderiza `app.py`.
  - Si `palabras_influyentes` o `indicadores` vienen vacíos en el dict, es un bug de lógica: encontrar la causa.
  - Si vienen llenos y la UI no los muestra, es un bug de interfaz.
  - Si todo está bien, documentarlo y seguir.
- Explicar a Bryan, con la línea de código exacta, por qué en M03 el detector de urgencia no encontró "antes de finalizar la jornada".

**Criterio:** un informe corto de la causa de cada problema antes de tocar código.

---

### 12.2 Batería de evaluación local (dataset propio, solo para evaluar)

- Crear `data/bateria_cr/bateria.csv` con las columnas: `id`, `asunto`, `cuerpo`, `etiqueta` (phishing / legitimo), `categoria` (credenciales, bec, cambio_cuenta, paquete, premio, verificacion_identidad, transaccional, institucional, comercial, otro), `idioma`, `fuente` (real_anonimizado / ejemplo_publico / redactado_equipo) y `notas`.
- Incluir los 16 correos ya probados (los 12 costarricenses y M01 a M06). **Pedirle a Bryan los textos.** Las etiquetas esperadas de M01 a M06 son: M01 phishing (o al menos dudoso), M02 legítimo, M03 phishing, M04 legítimo, M05 phishing (o al menos dudoso), M06 legítimo.
- Proponer a Bryan una plantilla de unos 40 casos adicionales para completar entre el equipo (objetivo total: 50 a 60, mitad phishing y mitad legítimos), con **pares parecidos** para obligar al sistema a distinguir:
  - Transferencia urgente de "Gerencia" (phishing) ↔ solicitud de pago normal con número de orden de compra y canal habitual (legítimo).
  - Cambio de cuenta bancaria de un proveedor (phishing) ↔ aviso de cambio de horario de pagos sin datos bancarios (legítimo).
  - "Verifique su identidad para ver el documento" (phishing) ↔ notificación de documento compartido por un compañero conocido (legítimo).
  - Paquete retenido de Correos de CR con pago de arancel (phishing) ↔ notificación de entrega sin pagos (legítimo).
  - SINPE Móvil / banco pidiendo clave (phishing) ↔ comprobante de transferencia sin pedir nada (legítimo).
  - Hacienda/ATV o CCSS con enlace y amenaza (phishing) ↔ recordatorio institucional sin enlace (legítimo).
  - Versiones en inglés de algunos pares.
- **Reglas de la batería:**
  - Nunca se usa para entrenar ni para ajustar el modelo, solo para evaluar.
  - Se anonimizan nombres, números de cuenta y teléfonos reales (`[NOMBRE]`, `[CUENTA]`).
  - No inventar números de teléfono, URLs reales ni nombres de personas reales.
- Crear `src/evaluar_bateria.py` (ejecutable con `python -m src.evaluar_bateria`) que:
  - corra todos los casos;
  - guarde `reports/bateria_resultados_<fecha>.csv` con la probabilidad del modelo, el veredicto final, las reglas activadas y si acertó;
  - muestre accuracy, recall de phishing, tasa de falsos negativos, tasa de "dudosos" y aciertos por categoría;
  - genere una matriz de confusión de 3 columnas (phishing / dudoso / legítimo) en `reports/figures/`.
- Correr la batería **ANTES** de cualquier cambio y guardar ese resultado como línea base.

**Criterio:** existe la línea base guardada y reproducible.

---

### 12.3 Nuevas reglas: fraude financiero y BEC (`src/indicadores.py`)

Cada detector devuelve: `id`, `nombre`, `fragmento` (el texto exacto que la activó), `peso` y `mensaje` para el usuario. Usar expresiones regulares sobre el texto **normalizado** (minúsculas, sin tildes), con variantes en español e inglés.

| Detector | Ejemplos de patrones (ampliar y documentar) |
|---|---|
| `solicitud_financiera` | transferencia, transferir, realice el pago, depósito, pago pendiente, factura pendiente, sinpe, wire transfer, payment, invoice |
| `cambio_cuenta_bancaria` | nueva cuenta, cambio de cuenta, actualizar datos bancarios, cuenta iban, new bank account, updated banking details |
| `urgencia` (ampliado) | urgente, hoy, de inmediato, inmediatamente, a la brevedad, lo antes posible, antes de finalizar la jornada / el día, en las próximas X horas, último aviso, asap, today, end of day |
| `confidencialidad` | confidencial, discreción, no lo comente, mantenga esta solicitud en privado, keep this confidential |
| `evasion_verificacion` | estoy en una reunión, no puedo atender llamadas, no me llame, solo por correo, I'm in a meeting, can't take calls |
| `autoridad` | dirección general, gerencia general, gerente, director, ceo, presidente, junta directiva |
| `verificacion_identidad` | verifique su identidad, confirme su identidad, verificación requerida, valide su cuenta, confirm your identity, verify your account, identity confirmation |
| (los ya existentes) | enlaces, credenciales, premios, saludo genérico, adjuntos |

**Combinaciones (riesgo compuesto)**, en una función `evaluar_riesgo(prob_modelo, indicadores)` documentada:
- `solicitud_financiera` + (`urgencia` o `confidencialidad` o `evasion_verificacion`) → mínimo **dudoso**. Con 2 o más de esas tres → **phishing**, aunque el modelo diga legítimo. Así M03 queda como phishing.
- `cambio_cuenta_bancaria` → mínimo **dudoso**, siempre (M01).
- `verificacion_identidad` → mínimo **dudoso**. Combinada con enlaces o con urgencia → **phishing**.
- `autoridad` sola **no** cambia nada; solo suma como agravante en combinación.
- Una regla **nunca** convierte en legítimo un correo con probabilidad del modelo alta si hay una señal de riesgo. Las reglas solo pueden **bajar** el riesgo cuando se cumplen *todas* las condiciones de "correo inofensivo" (sin enlaces, sin solicitud de datos, sin solicitud financiera, sin adjuntos, sin verificación de identidad) **y** la probabilidad está por debajo de un tope que se define con la batería. Documentar ese tope.

**Tests:** en `tests/test_indicadores.py`, cada detector con al menos 2 ejemplos positivos y 2 negativos. Incluir trampas como "transferencia de conocimiento" o "el pago de la beca ya está disponible en su cuenta institucional", que no deben activar el riesgo compuesto por sí solas.

**Criterio:** M03 queda como phishing y M01 y M05 como dudoso o phishing, sin que M02, M04 ni los legítimos de la batería suban de nivel.

---

### 12.4 Explicaciones coherentes y verificables

- **Regla de oro:** el bot **solo menciona señales que un detector encontró**, y siempre puede citar el fragmento: *"Pide una transferencia («realice una transferencia antes de finalizar la jornada»)"*.
- Eliminar las frases genéricas del tipo "no encontré enlaces, urgencia ni pedidos de datos". Reemplazarlas por una frase construida a partir de los detectores que **sí** se evaluaron y no se activaron.
- "Palabras que más pesaron": verificar que se calculen sobre el texto **limpio** con el vocabulario del TF-IDF (coeficiente × valor TF-IDF del término en ese correo). Mostrar solo términos presentes en el correo, sin los tokens internos `__url__` ni `__num__`, o traducidos a "enlaces" y "números".
- Si una sección no tiene contenido, mostrar un texto explícito ("No encontré señales de reglas en este correo"), nunca una sección vacía.
- Test automático: para cada caso de la batería, toda señal mencionada en la respuesta debe tener su `fragmento` contenido en el texto del correo.

---

### 12.5 Presentación sin contradicciones (`app.py` / `conversacion.py`)

- Separar visualmente **dos capas**:
  1. **Modelo de lenguaje:** "El texto se parece a phishing en un 77 %."
  2. **Evaluación final** (modelo + reglas): 🚨 Phishing / ⚠️ Dudoso / ✅ Bajo riesgo, con una frase que explique por qué la decisión final coincide o difiere del modelo.
- El encabezado del mensaje **solo muestra el veredicto final**. Nunca "✅ Parece legítimo (probabilidad de phishing: 77 %)".
- Cambiar la etiqueta "Parece legítimo" por **"Bajo riesgo"** cuando la decisión venga de las reglas y no del modelo, porque es más honesto.
- Actualizar las respuestas a "¿por qué?" para que expliquen ambas capas.

---

### 12.6 Calibración en español (solo si mejora)

- En un notebook `notebooks/05_calibracion_y_bateria.ipynb`:
  - Curva de calibración del modelo actual **solo en la validación de español**.
  - Probar `CalibratedClassifierCV` (sigmoid e isotonic) ajustado sobre la validación (no sobre la prueba) y comparar Brier score y curva de calibración.
  - Revisar los límites de la zona "dudoso" con la batería y con la validación.
- **Adoptar la calibración solo si** mejora el Brier score en validación, no empeora el F1 en la prueba original (español e inglés) en más de 0,01 y no aumenta los falsos negativos de la batería. Si no cumple, se descarta y se documenta que se probó.
- Si se adopta, guardar como `models/v3/` con su `metadata.json` (no sobrescribir v2).

---

### 12.7 Medición final y comparación

- Volver a correr la batería y comparar contra la línea base en una tabla, en `reports/bateria_comparacion.csv` y en un gráfico: accuracy, recall de phishing, falsos negativos, % de dudosos, aciertos por categoría.
- Volver a correr la prueba original (español e inglés) para confirmar que no hubo regresión.
- Correr `pytest` completo.
- Volver a desplegar en Streamlit Community Cloud y probar M01 a M06 en el enlace público.

---

### 12.8 Insumos para la defensa (agregar a `reports/RESUMEN_TECNICO.md`)

- Explicar el **sistema híbrido**: por qué el modelo solo no detecta BEC (los datasets públicos son casi todos phishing de credenciales y enlaces) y cómo las reglas cubren ese hueco de forma explicable.
- Tabla de antes y después de la batería, con el caso M03 como ejemplo central.
- **Limitaciones honestas:**
  - la batería es pequeña: sirve para detectar fallos, no es una medida estadística;
  - las reglas pueden dar falsos positivos con lenguaje financiero legítimo;
  - el modelo no revisa los enlaces reales ni el remitente;
  - el español sigue teniendo pocos datos.
- **Trabajo futuro:**
  - corpus BEC en español para reentrenar;
  - análisis de encabezados y del dominio del remitente;
  - aprendizaje continuo con la retroalimentación 👍/👎 del monitoreo.
- Preguntas probables y respuestas:
  - ¿Por qué no reentrenaron para M03?
  - ¿No es "hacer trampa" usar reglas?
  - ¿Cómo evitaron que las reglas den falsos positivos?
  - ¿Cómo saben que no empeoraron el modelo?

---

**Criterio de aceptación de la Fase 12:**
- [x] M03 se clasifica como phishing, y M01 y M05 como dudoso o phishing.
- [ ] M02, M04 y M06 no suben de nivel (M06 idealmente baja a bajo riesgo o dudoso con una explicación razonable). *(M02 y M06 verificados; falta el texto de M04.)*
- [x] Ninguna respuesta muestra un veredicto que contradiga el número que lo acompaña.
- [x] Ninguna sección de explicación aparece vacía, y toda señal citada existe en el texto.
- [x] La batería es igual o mejor que la línea base en recall de phishing, sin aumentar los falsos negativos.
- [x] No hay regresión en las métricas de prueba originales.
- [ ] `pytest` está en verde y la app pública está actualizada. *(pytest: 403 en verde; falta el redespliegue tras el push de Bryan.)*
- [x] Commit por cada subfase (12.1 a 12.8), con aviso a Bryan antes del push.

---

## Fuera de alcance (no hacer sin que Bryan lo pida)

- Conectar con Gmail u Outlook, ni leer correos reales del usuario.
- Usar API de pago o modelos de lenguaje externos.
- Publicar la app en otro servicio que no sea el de la Fase 11.
- Redactar el documento final del proyecto. Eso lo hace el equipo, a partir de `RESUMEN_TECNICO.md`.
