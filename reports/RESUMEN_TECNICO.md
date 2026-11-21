# Resumen técnico del asistente antiphishing

Este archivo reúne las decisiones y los números finales del proyecto para que el equipo redacte el documento. Cada
cifra sale de un archivo del repositorio, indicado entre paréntesis, así que se puede comprobar o regenerar.

**Demo en línea:** <!-- TODO(Bryan): enlace de Streamlit Community Cloud --> (para el documento y las diapositivas)

## 1. Qué hace el sistema

El usuario conversa con un chatbot y le pega el texto de un correo. El sistema responde **phishing**, **legítimo** o
**dudoso**, explica por qué y recomienda qué hacer. Todo corre en la computadora del usuario, sin internet y sin
servicios de terceros.

El veredicto sale de dos piezas que trabajan juntas:

1. **Un modelo de aprendizaje automático** (TF-IDF + regresión logística) calcula la probabilidad de phishing a partir
   de las palabras del correo.
2. **Indicadores explicables** (reglas escritas a mano) buscan señales concretas: enlaces sospechosos, urgencia,
   pedidos de contraseñas o datos bancarios, premios, cambios de cuenta para pagos. Con esas señales el sistema explica
   el resultado y, en cuatro situaciones definidas (reglas R1 a R4), corrige el veredicto del modelo.

La conversación también funciona por reglas: el bot reconoce intenciones ("¿por qué?", "ya le di clic", "¿cómo lo
reporto?") y recuerda el último análisis. No hay un modelo de lenguaje generativo.

## 2. Datos

| Conjunto | Idioma | Correos usados | Origen |
|---|---|---|---|
| Phish No More (CEAS 2008, Enron, Ling, Nazario, Nigerian Fraud, SpamAssassin) | Inglés | 82.077 | Kaggle |
| SpaPhish | Español | 1.391 (tras quitar duplicados) | Mendeley Data |

La división es 70 % entrenamiento, 15 % validación y 15 % prueba, estratificada y con `random_state=42`:

| | Inglés | Español |
|---|---|---|
| Entrenamiento | 57.453 | 973 |
| Validación | 12.312 | 209 |
| Prueba | 12.312 | 209 |

(`models/v2/metadata.json`)

Las baterías de correos propios (`data/casos_prueba*.csv`, 66 correos) se usan **solo para evaluar**, nunca para
entrenar.

**Problemas encontrados en los datos.** Hay que contarlos en el documento, porque explican varias decisiones:

- **Atajos de fuente.** El primer modelo (v1) aprendía a reconocer la base de origen más que el fraude. Entre sus 60
  palabras más influyentes había 22 artefactos: años (2001 → legítimo, 2004 → phishing), nombres de empleados de Enron
  ("vince", "kaminski", "louise") y piezas de encabezados ("wrote", "date"). La versión v2 elimina esos artefactos en
  la limpieza, y en su top 60 ya no queda ninguno (`reports/top_palabras_v1.csv`, `reports/top_palabras_v2.csv`,
  notebook 02b).
- **Desajuste entre entrenamiento y uso.** El inglés de Kaggle viene sin palabras vacías ("the", "your", "is"). Si la
  app no las quitaba también, el modelo veía textos distintos a los de entrenamiento. La v2.1 las quita en los textos
  en inglés.
- **SpaPhish sin URLs.** A casi todos los phishing de SpaPhish les quitaron los enlaces del cuerpo: el 96 % tenía URL
  según la columna `url_count`, pero solo el 11 % la conserva en el texto. En los legítimos la proporción es 50 %. Por
  eso la señal de enlace se evalúa con reglas y no con el modelo. Se intentó corregir (v2.2) y empeoró las métricas,
  así que se descartó y quedó documentado.
- **Datos antiguos.** El inglés es de 2000 a 2008, y en esas bases el spam está etiquetado como phishing.

## 3. Modelo final (v2.1) e hiperparámetros

| Parámetro | Valor | Por qué |
|---|---|---|
| Representación | TF-IDF de palabras y pares de palabras (`ngram_range=(1,2)`) | Los pares capturan frases como "verify account" o "haga clic" |
| `max_features` | 150.000 | Con 10.000 términos los falsos positivos en español se duplican (14 contra 7 en validación) (`reports/comparacion_tfidf_validacion.csv`) |
| `min_df` | 3 | Descarta términos que aparecen en menos de 3 correos: suelen ser ruido o nombres propios |
| `sublinear_tf` | `True` | Repetir una palabra 20 veces no la hace 20 veces más importante |
| Clasificador | Regresión logística, `max_iter=1000` | Ver la sección 9 |
| `C` | 10 | Elegido en validación entre 0,1, 1 y 10 |
| Peso del español (`sample_weight`) | 10 | Elegido en validación entre 1, 5, 10 y 20 |
| Umbral | 0,5 y zona de duda entre 0,40 y 0,60 | Ver la sección 5 |

**Cómo se eligieron.** Se probaron las 12 combinaciones de `C` y peso del español, y se escogió la de mayor promedio
entre el F1 en español y el F1 en inglés **en validación**. El promedio impide que el inglés, con 59 veces más correos,
decida solo. El conjunto de prueba no participó en la elección (`reports/busqueda_hiperparametros_v2.csv`,
`src/entrenar.py`).

| C | Peso español | F1 español (val.) | F1 inglés (val.) | Promedio |
|---|---|---|---|---|
| **10** | **10** | **0,945** | **0,991** | **0,968** |
| 1 | 5 | 0,945 | 0,987 | 0,966 |
| 10 | 5 | 0,941 | 0,991 | 0,966 |
| 1 | 10 | 0,945 | 0,986 | 0,966 |
| 10 | 1 | 0,933 | 0,991 | 0,962 |

Las primeras cuatro combinaciones quedan muy cerca, así que el resultado no depende de un valor exacto.

## 4. Métricas finales

Conjunto de prueba, evaluado una sola vez al final (`models/v2/metadata.json`, notebook 04):

| Métrica | Español (209) | Inglés (12.312) |
|---|---|---|
| Exactitud | 0,967 | 0,988 |
| Precisión (phishing) | 0,972 | 0,986 |
| Recall (phishing) | 0,963 | 0,991 |
| **F1** | **0,968** | **0,989** |
| AUC-ROC | 0,996 | 0,999 |
| Brier (calibración; 0 es perfecto) | 0,026 | 0,010 |

En español quedaron 4 phishing sin detectar y 3 legítimos marcados como phishing (`reports/umbrales_v2.csv`).

**Validación cruzada estratificada de 5 pliegues** (estratos: idioma y etiqueta), para ver si el resultado depende de
cómo cayó la división (`reports/validacion_cruzada_v2.csv`):

| | Español | Inglés |
|---|---|---|
| F1 promedio ± desviación | 0,941 ± 0,009 | 0,988 ± 0,002 |

La desviación es pequeña: el modelo es estable. El F1 en español de prueba (0,968) queda algo por encima del promedio
de la validación cruzada (0,941). Con 209 correos, la diferencia equivale a unos pocos errores.

**Comparación v1 contra v2** (prueba, `reports/comparacion_v1_v2.csv`):

| | F1 español | F1 inglés | Artefactos en el top 60 |
|---|---|---|---|
| v1 | 0,968 | 0,986 | 22 |
| v2.1 | 0,968 | 0,989 | 0 |

La métrica casi no cambia, pero la v2 acierta por mejores razones. La prueba por fuente (sección 7) muestra el costo
honesto de quitar los atajos.

**Robustez** (español, prueba, `reports/robustez_v2.csv`):

| Variante del correo | F1 | Caída |
|---|---|---|
| Original | 0,968 | — |
| Todo en mayúsculas | 0,968 | 0,000 |
| Errores de tipeo en el 15 % de las palabras | 0,950 | 0,018 |
| Solo la primera mitad del texto | 0,947 | 0,020 |

**Sistema completo con correos propios** (modelo + reglas, `tests/`, `reports/casos_prueba_final.csv`):

| Batería | Resultado |
|---|---|
| 12 correos costarricenses + 13 de `Correos.md` | 25 de 25 (los 2 casos difíciles salen "dudoso", como se esperaba) |
| 34 correos modernos bien redactados | 23 correctos, 9 dudosos y 2 errores (P07 y P10) |
| 6 casos de facturas y proveedores | 5 correctos y 1 dudoso (T01) |

## 5. Umbral y zona de duda

Se probaron umbrales de 0,3 a 0,7 en español (`reports/umbrales_v2.csv`, figura `umbrales_v2.png`):

| Umbral | F1 español | Phishing no detectados | Legítimos marcados |
|---|---|---|---|
| 0,3 | 0,969 | 1 | 6 |
| 0,4 | 0,959 | 3 | 6 |
| **0,5** | **0,968** | **4** | **3** |
| 0,6 | 0,963 | 5 | 3 |
| 0,7 | 0,958 | 7 | 2 |

Se dejó 0,5 porque da el mejor equilibrio entre ambos errores. En lugar de mover el umbral, se agregó una **zona de
duda**: si la probabilidad queda entre 0,40 y 0,60, el bot dice "dudoso" y recomienda verificar por un canal oficial.
Así el usuario sabe cuándo el modelo no está seguro, que es más útil que forzar un sí o un no.

La calibración (Brier de 0,026 en español) indica que una probabilidad de 90 % significa más o menos eso, por lo que
el porcentaje que se muestra al usuario es razonable (figura `calibracion_v2.png`).

## 6. Reglas que ajustan el veredicto

Las reglas usan un umbral de confianza alta de 0,97, elegido en validación. Con 0,90, 0,95 y 0,97 el resultado en
validación fue idéntico, y se tomó 0,97 por ser el más protector (`src/indicadores.py`).

| Regla | Cuándo se activa | Qué hace |
|---|---|---|
| R1 | El modelo no dice phishing, pero el correo pide enviar contraseñas, PIN o datos bancarios **por correo** | Pasa a dudoso |
| R2 | El modelo dice phishing con menos de 0,97 y no hay ninguna señal concreta de riesgo | Pasa a dudoso |
| R3 | El modelo dice legítimo, pero el correo combina un engaño (pedir datos, pedir secreto o cambiar la cuenta bancaria) con presión (urgencia, premio o enlace raro) | Pasa a dudoso |
| R4 | El modelo duda o dice phishing con menos de 0,97, no hay señales de riesgo y el correo aclara que no hay que hacer nada | Pasa a legítimo |

Las reglas nunca convierten un correo en "phishing": solo el modelo puede decir eso. R4 es la única que declara
"legítimo", y en validación y prueba no liberó ningún phishing real.

**Impacto en español, prueba** (`reports/impacto_reglas.csv`):

| | Phishing dicho legítimo | Legítimo dicho phishing | Dudosos |
|---|---|---|---|
| Solo modelo | 3 | 3 | 5 |
| Modelo + reglas | 3 | 2 | 17 |

En inglés, R2 manda unos 950 correos de prueba a dudoso. Es un efecto del formato del dataset (sin puntuación ni
enlaces reconocibles), no del correo real que pegaría un usuario. Hay que decirlo en el documento.

**Uso del conjunto de prueba.** Durante el diseño de R1 se miraron sus resultados en prueba y se corrigió la regla.
Quedó documentado en el notebook 04, y por eso también se reportan los números en validación.

## 7. Prueba por fuente (dejar una base fuera)

Se entrena con todas las bases menos una y se evalúa en la que quedó fuera. Simula un correo de un origen que el
modelo nunca vio (`reports/metricas_por_fuente_v1_v2.csv`, notebook 03):

| Base fuera | F1 con la base | F1 sin la base (v2) | Caída |
|---|---|---|---|
| Nigerian Fraud | 0,997 | 0,995 | 0,002 |
| CEAS 2008 | 0,994 | 0,852 | 0,143 |
| SpamAssassin | 0,963 | 0,817 | 0,146 |
| Ling | 0,940 | 0,767 | 0,174 |
| Enron | 0,984 | 0,771 | 0,212 |
| SpaPhish | 0,968 | 0,677 | 0,290 |
| Nazario | 0,982 | 0,649 | 0,333 |

La caída promedio es de 0,19. En CEAS y Enron, la v2 cae **más** que la v1. No es un retroceso: la v1 se apoyaba en
años y nombres que se repetían entre bases. Al quitarle esos atajos, la prueba refleja mejor lo que pasará con
correos nuevos. Conclusión para el documento: el modelo depende bastante del estilo de sus datos, y por eso existen
las reglas, la zona de duda y el plan de reentrenamiento.

## 8. Comparación de enfoques

Mismas divisiones y misma limpieza; F1 en prueba (`reports/comparacion_modelos.csv`, figura `comparacion_modelos.png`):

| Enfoque | F1 español | F1 inglés | Entrenar | Predecir 1.000 correos |
|---|---|---|---|---|
| Naive Bayes + TF-IDF | 0,907 | 0,969 | 14 s | 0,11 s |
| **Regresión logística + TF-IDF (elegido)** | **0,968** | **0,989** | 14 s | 0,11 s |
| SVM lineal + TF-IDF | 0,963 | 0,990 | 15 s | 0,11 s |
| Embeddings multilingües (MiniLM) + regresión logística* | 0,911 | 0,902 | 43 s | 3,8 s |
| Regresión logística + TF-IDF, misma muestra* | 0,949 | 0,977 | 3 s | 0,10 s |

\* Los embeddings se probaron con una muestra de 10.973 correos de entrenamiento, porque calcularlos para los 58.000
tarda mucho. La última fila entrena el modelo elegido con esa misma muestra, para que la comparación sea justa:
incluso así, TF-IDF gana.

## 9. Respuestas para la defensa

**¿Por qué regresión logística y no SVM o BERT?**
La SVM lineal da casi lo mismo (0,963 contra 0,968 en español y 0,990 contra 0,989 en inglés). La regresión
logística entrega una **probabilidad** directa y bien calibrada, que se usa para la zona de duda y para mostrar el
porcentaje. La SVM solo da una distancia al margen y habría que calibrarla aparte. Además, cada coeficiente de la
regresión dice cuánto empuja una palabra hacia phishing o hacia legítimo, y con eso el bot explica "las palabras que
más pesaron". BERT y modelos parecidos necesitan GPU o mucha más memoria y tardan más en responder. Los embeddings
multilingües probados rindieron peor (0,911 en español), y un ajuste fino de BERT con solo 973 correos en español
corre el riesgo de memorizarlos. Queda como trabajo futuro.

**¿Qué es TF-IDF?**
Una forma de convertir un texto en números. Cada palabra (o par de palabras) recibe un peso que crece cuanto más
aparece en **ese** correo (TF, frecuencia del término) y baja cuanto más común es en **todos** los correos (IDF,
frecuencia inversa en los documentos). "El" o "de" aparecen en todos lados y pesan poco; "contraseña" o "verify
account" son más raras y dicen más. Cada correo queda como un vector de 150.000 posiciones, casi todas en cero, y el
modelo aprende un coeficiente por posición.

**¿Por qué ese peso al español?**
Hay 973 correos en español contra 57.453 en inglés. Sin peso, el español sería menos del 2 % de lo que el modelo ve,
y el F1 en español de validación baja a 0,933. Con peso 10, cada correo en español cuenta como diez, y el español pasa
a ser cerca del 15 % del total. Con peso 20 no mejora: el modelo empieza a ajustarse demasiado a esos pocos correos.
El valor se eligió en validación.

**¿Cómo evitaron el sobreajuste?**
- Tres conjuntos separados: se entrena con uno, se eligen los hiperparámetros con otro y se mide con el tercero, que
  se usa una sola vez.
- Regularización (parámetro `C`), y `min_df=3` para descartar términos que casi no aparecen.
- Validación cruzada de 5 pliegues con desviación muy baja (± 0,009 en español).
- Se quitaron los atajos de fuente (años, nombres de Enron), que son una forma de sobreajuste a los datos.
- Pruebas que el modelo no conoce: dejar una base fuera, correos alterados (tipeo, mayúsculas, recortes) y 66 correos
  escritos por nosotros.
- Los correos propios nunca se usaron para entrenar.

**¿Qué pasa con un correo sin enlaces?**
Se analiza igual. El modelo mira todo el texto, y en español aprendió justamente con phishing sin enlaces (porque
SpaPhish los había quitado), así que reconoce el fraude por la redacción: urgencia, amenazas, pedidos de datos. Las
reglas también buscan frases que remiten a un enlace que ya no se ve ("haga clic aquí", "[enlace]") y pedidos de
responder con datos. Si el correo pide la contraseña por correo y el modelo no lo marcó, R1 lo pasa a dudoso.

**¿Qué sesgos tiene el modelo?**
- **Época.** Aprendió del spam y el fraude de 2000 a 2008. Reconoce bien la estafa clásica ("ganó un premio", "Nigerian
  prince"), pero le cuesta más el phishing moderno bien escrito que no pide nada explícito (P07 y P10 en las pruebas).
- **Spam igual a phishing.** Una oferta de relojes o medicamentos aparece como phishing ("watches" y "meds" están en
  su top de palabras).
- **Avisos administrativos en español.** En SpaPhish, "actualizar" aparece 5 veces más en phishing que en legítimos, y
  un aviso real de RR. HH. puede sonarle sospechoso. R2 y R4 lo compensan en parte.
- **Nombres propios en inglés.** En el lado legítimo todavía pesan nombres comunes de Enron ("tom", "john", "dave").
  No son de una sola persona, así que no se quitaron, pero un correo que los menciona tiende a parecer legítimo.
- **Más seguridad en inglés que en español.** Tiene 59 veces más datos en inglés.

**¿Cómo se llevaría a producción?**
1. **Integración.** Como complemento del cliente de correo o como servicio interno que recibe el mensaje completo, con
   encabezados y enlaces reales, no solo el texto pegado.
2. **Más señales.** Revisar el remitente (SPF, DKIM, DMARC), comprobar los dominios de los enlaces contra listas de
   reputación y analizar los adjuntos.
3. **Despliegue.** El modelo pesa poco y predice 1.000 correos en 0,1 s sin GPU, así que cabe en un contenedor pequeño.
   Cada versión guarda su `metadata.json`, y se puede volver a la anterior.
4. **Monitoreo.** Ya está implementado: se registra cada análisis (huella SHA-256, nunca el texto), el tiempo de
   respuesta y la opinión 👍/👎. Si suben los 👎 o los dudosos, es señal de que aparecieron tipos nuevos de phishing.
5. **Reentrenamiento.** Con correos que los usuarios acepten donar, etiquetados por una persona. El modelo nuevo
   reemplaza al anterior solo si mejora en validación y no empeora las baterías de prueba (`python -m src.entrenar`).
6. **Privacidad.** Pedir consentimiento antes de guardar cualquier correo, y cumplir la Ley 8968 de protección de
   datos personales de Costa Rica.

## 10. Limitaciones

- Datos en inglés antiguos, y spam mezclado con phishing.
- Pocos correos en español (1.391) y de una sola fuente.
- La dependencia de la fuente es alta: F1 de 0,68 en SpaPhish cuando no se entrena con esa base.
- Solo analiza el texto: no verifica el remitente real, los dominios ni los adjuntos.
- El chat entiende frases habituales, pero no expresiones muy creativas, porque funciona por reglas.
- En inglés, la regla R2 marca como dudosos muchos correos del dataset por cómo viene formateado.

## 11. Dónde está cada cosa

| Tema | Archivo |
|---|---|
| Limpieza de texto | `src/preprocesamiento.py` |
| Entrenamiento reproducible | `src/entrenar.py` (`python -m src.entrenar`) |
| Modelo y metadatos | `models/v2/` |
| Indicadores y reglas R1 a R4 | `src/indicadores.py` |
| Conversación | `src/conversacion.py` |
| Monitoreo | `src/monitoreo.py`, `logs/consultas.csv` (no se sube a git) |
| Análisis de datos | `notebooks/01_datos.ipynb` |
| Modelo base y artefactos | `notebooks/02_modelo_base.ipynb`, `notebooks/02b_reentrenamiento_v2.ipynb` |
| Prueba por fuente | `notebooks/03_prueba_por_fuente.ipynb` |
| Evaluación final, enfoques, reglas | `notebooks/04_evaluacion_final.ipynb` |
| Tablas y figuras | `reports/`, `reports/figures/` |
| Pruebas automáticas | `tests/` (150 pruebas, `python -m pytest`) |
