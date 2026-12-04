# Asistente antiphishing

Chatbot que recibe el texto de un correo, dice si es **phishing, legítimo o dudoso**, y **explica por qué**, en una
conversación natural en español o en inglés. Funciona **100 % local, gratis y sin internet**: no usa API externas ni
modelos de lenguaje de terceros.

El veredicto combina dos piezas. Un **modelo de aprendizaje automático** (TF-IDF + regresión logística bilingüe,
entrenado con más de 58.000 correos) calcula la probabilidad de phishing. Un conjunto de **indicadores explicables**
detecta señales concretas (enlaces sospechosos, urgencia, pedidos de datos, cambios de cuenta bancaria…) y ajusta el
veredicto cuando el modelo no tiene evidencia suficiente. Proyecto final del curso Inteligencia Artificial (16-0584),
ULACIT, Costa Rica.

![El asistente analizando un correo de phishing](reports/figures/app_conversacion.png)

## Demo en línea

**<!-- TODO(Bryan): pegar aquí el enlace de Streamlit Community Cloud cuando esté publicado -->**

Funciona desde cualquier navegador, también desde el celular, sin instalar nada. La app gratuita **se duerme después
de unas 12 horas sin uso**: si ves el botón "Yes, get this app back up!", haz clic y espera alrededor de un minuto a
que despierte. Antes de una presentación conviene abrirla unos 10 minutos antes.

## Arquitectura

```mermaid
flowchart TD
    U([Usuario]) -->|escribe o pega un correo| UI[Interfaz de chat<br/>app.py · Streamlit]
    UI --> CONV[Motor de conversación<br/>src/conversacion.py<br/>intenciones por reglas y estado]
    CONV -->|mensaje sin correo| RESP
    CONV -->|contiene un correo| PRE[Preprocesamiento<br/>src/preprocesamiento.py<br/>limpiar_texto]
    PRE --> TFIDF[TF-IDF<br/>150.000 términos, palabras y pares]
    TFIDF --> LR[Regresión logística bilingüe<br/>models/v2]
    CONV -->|texto original| IND[Indicadores explicables<br/>src/indicadores.py]
    LR -->|probabilidad| AJ{Ajuste por reglas<br/>R1 a R7}
    IND -->|señales| AJ
    AJ -->|phishing · dudoso · legítimo| RESP[Respuesta con explicación<br/>y recomendación]
    RESP --> UI
    AJ -.->|huella SHA-256, veredicto, tiempo<br/>nunca el texto| MON[(Monitoreo<br/>logs/consultas.csv)]
    UI -.->|👍 / 👎| MON
```

| Carpeta o archivo | Contenido |
|---|---|
| `app.py` | Interfaz (solo muestra; no tiene lógica) |
| `src/preprocesamiento.py` | `limpiar_texto()`: la misma limpieza al entrenar y al usar la app |
| `src/clasificador.py` | `analizar_correo()`: carga el modelo, predice y explica |
| `src/indicadores.py` | Señales por reglas y ajuste del veredicto (R1 a R7, incluido el fraude BEC) |
| `src/conversacion.py` | Intenciones, estado y respuestas del chatbot |
| `src/monitoreo.py` | Registro de consultas y retroalimentación |
| `src/entrenar.py` | Reentrenamiento reproducible |
| `models/` | `v0` (solo inglés), `v1` (bilingüe inicial) y `v2` (modelo final, versión 2.1, con `metadata.json`) |
| `notebooks/` | 01 datos · 02 modelo base · 02b reentrenamiento · 03 prueba por fuente · 04 evaluación final · 05 calibración y zona de duda |
| `reports/` | Tablas (`.csv`) y figuras (`figures/`) para el informe |
| `tests/` | 403 pruebas automáticas |
| `data/` | Ver [data/README.md](data/README.md): los datasets se descargan aparte |

## Requisitos

- **Python 3.12 o superior.** Se desarrolló con Python 3.15 en macOS, y se verificó que las versiones de
  `requirements.txt` también existen para Python 3.12 en Windows.
- Unos 500 MB libres para el entorno virtual (más de 2 GB si se instalan las dependencias de los notebooks).
- Internet solo para instalar. **La app funciona sin conexión.**

## Instalación

### macOS

```bash
git clone https://github.com/BryanAlpi12/Chatbot.git
cd Chatbot
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### Windows (PowerShell)

```powershell
py install 3.12                      # solo si todavía no tienes Python 3.12
git clone https://github.com/BryanAlpi12/Chatbot.git
cd Chatbot
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Si PowerShell no permite activar el entorno ("la ejecución de scripts está deshabilitada"), ejecuta una vez
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` y vuelve a activarlo. En la consola clásica (cmd) se activa con
`.venv\Scripts\activate.bat`.

## Cómo usar la app

Con el entorno virtual activado:

```bash
streamlit run app.py
```

Se abre en el navegador (<http://localhost:8501>). Puedes saludar, pegar un correo, preguntar "¿por qué?",
decir "ya le di clic" o probar con los ejemplos de la barra lateral. La pestaña **📊 Monitoreo** muestra las
estadísticas de uso.

## Cómo reentrenar

Primero descarga los datasets y ejecuta el notebook 01 (instrucciones en [data/README.md](data/README.md)). Después:

```bash
python -m src.entrenar
```

El script prueba 12 combinaciones de hiperparámetros, elige con el conjunto de validación, evalúa en prueba y guarda
`models/v2/` con su `metadata.json`. Tarda alrededor de 1,5 minutos.

`requirements.txt` trae solo lo que necesitan la app y el reentrenamiento (es lo que instala la nube). Para los tests y
los notebooks se instalan las dependencias de desarrollo (incluyen PyTorch, más de 1 GB):

```bash
pip install -r requirements-dev.txt
jupyter lab
```

## Cómo correr las pruebas

```bash
pip install -r requirements-dev.txt   # una sola vez: instala pytest
python -m pytest
```

Son 403 pruebas que corren en unos 4 segundos y **no necesitan los datasets**. Cubren la limpieza de texto, el
clasificador (incluida la equivalencia exacta con el notebook 02b), cada indicador, los 11 casos de conversación del
plan, el monitoreo (que nunca guarde el texto), que cada cita de las explicaciones exista en el correo, y cuatro
baterías de correos propios que funcionan como pruebas de regresión. La batería de la Fase 12 se evalúa aparte con
`python -m src.evaluar_bateria`.

## Resultados principales

Modelo final (v2.1), conjunto de prueba nunca usado para entrenar ni para elegir hiperparámetros:

| Métrica | Español (209 correos) | Inglés (12.312 correos) |
|---|---|---|
| F1 | **0,968** | **0,989** |
| Precisión / recall de phishing | 0,972 / 0,963 | 0,986 / 0,991 |
| AUC-ROC | 0,996 | 0,999 |
| Validación cruzada de 5 pliegues (F1) | 0,941 ± 0,009 | 0,988 ± 0,002 |
| Puntaje de Brier (calibración) | 0,026 | 0,010 |

| Comparación de enfoques (F1 en prueba) | Español | Inglés |
|---|---|---|
| Naive Bayes + TF-IDF | 0,907 | 0,969 |
| **Regresión logística + TF-IDF (elegido)** | **0,968** | **0,989** |
| SVM lineal + TF-IDF | 0,963 | 0,990 |
| Embeddings multilingües (MiniLM) + regresión logística, con muestra | 0,911 | 0,902 |

Con correos propios (sistema completo, modelo + reglas):

| Batería | Resultado |
|---|---|
| 12 correos costarricenses + 13 de `Correos.md` | 25 de 25 (los 2 casos difíciles, como "dudoso") |
| 34 correos modernos bien redactados (`casos_pruebas2.csv`) | 23 correctos, 9 dudosos y 2 errores |
| 6 casos de facturas y proveedores (`casos_pruebas3.csv`) | 5 correctos y 1 dudoso |

El detalle completo está en los notebooks 03 y 04, y en `reports/`.

## Limitaciones conocidas y trabajo futuro

- **Datos antiguos en inglés.** Las bases son de 2000 a 2008, y el spam está etiquetado como phishing. El modelo
  reconoce bien el fraude clásico, pero le cuesta el phishing moderno bien redactado que no pide datos de forma explícita.
- **Pocos avisos legítimos administrativos en español.** En SpaPhish, "actualizar" aparece 5 veces más en el phishing
  que en los legítimos. Las reglas R2 y R4 lo compensan, pero la solución de fondo es conseguir más correos legítimos de
  ese tipo.
- **Dependencia de la fuente.** Cuando una base no se ve al entrenar, el F1 en esa base cae en promedio 0,19 (notebook 03).
- **Solo ve el texto.** No verifica el remitente, el dominio real de los enlaces ni los adjuntos, que es lo que haría un
  filtro de correo real.
- **Registro temporal en la nube.** En Streamlit Community Cloud el disco se borra cada vez que la app se reinicia o se
  duerme, así que `logs/consultas.csv` y el panel de monitoreo solo muestran las consultas desde el último arranque. Si
  no se puede escribir, el chat sigue funcionando y la consulta simplemente no queda registrada. La mejora sería guardar
  el registro en una base de datos externa (por ejemplo, una base gratuita como Supabase o Google Sheets), sin
  guardar tampoco ahí el texto de los correos.
- **Reglas en lugar de un modelo de lenguaje.** El chat entiende frases habituales, pero no expresiones muy creativas.
- **Trabajo futuro:** ajustar un transformer multilingüe a la tarea (*fine-tuning*), recalibrar las probabilidades
  intermedias, agregar correos legítimos donados con consentimiento (ver la sección siguiente) y analizar el
  encabezado completo del correo.

## Monitoreo y mejora continua

Cada análisis agrega una fila a `logs/consultas.csv` con la fecha, un identificador anónimo de la conversación, la
**huella SHA-256 del texto (nunca el texto)**, la longitud, el idioma, la probabilidad, el veredicto, la regla que lo
ajustó, la versión del modelo, el tiempo de respuesta y la opinión del usuario (👍 / 👎). La pestaña 📊 Monitoreo resume
esos datos.

Cómo servirían para reentrenar:

1. **Detectar problemas:** un aumento de 👎, de "dudosos" o del tiempo de respuesta indica que el modelo se está quedando
   atrás (por ejemplo, porque aparece un tipo nuevo de phishing).
2. **Encontrar los casos:** la huella y la fecha permiten ubicar las consultas marcadas con 👎. Como el texto no se
   guarda, para reentrenar haría falta que el usuario **acepte donar** ese correo. Esa opción no está implementada, a
   propósito, para no guardar datos personales sin consentimiento.
3. **Etiquetar** los correos donados (revisión humana).
4. **Reentrenar y comparar** con `python -m src.entrenar`. El modelo nuevo solo reemplaza al anterior si mejora en
   validación y no empeora las baterías de prueba.
5. **Versionar:** cada modelo guarda su `metadata.json`, y el registro anota qué versión respondió cada consulta.

## Créditos

- **Equipo:** <!-- TODO(Bryan): nombres de los integrantes del equipo -->
- **Curso:** Inteligencia Artificial (16-0584), ULACIT, Costa Rica.
- **Datos:** *Phish No More* (Enron, Ling, CEAS, Nazario, Nigerian Fraud y SpamAssassin), de Naser Abdullah Alam, en
  Kaggle; y *SpaPhish: A Spanish Dataset for Phishing and Psychological Pattern Detection*, en Mendeley Data. Ver
  [data/README.md](data/README.md).
- **Embeddings (solo para la comparación):** `paraphrase-multilingual-MiniLM-L12-v2`, de sentence-transformers.
