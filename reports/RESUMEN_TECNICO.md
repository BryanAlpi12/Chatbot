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
   pedidos de contraseñas o datos bancarios, premios, cambios de cuenta para pagos, pedidos de transferencias. Con esas
   señales el sistema explica el resultado y, en situaciones definidas (reglas R1 a R7), corrige el veredicto del
   modelo. La sección 9 explica por qué hace falta esta segunda pieza.

La respuesta muestra las dos piezas por separado. Primero va la evaluación final, sin número ("Phishing: no lo
atiendas", "Dudoso", "Bajo riesgo" o "Parece legítimo"). Debajo aparece lo que opinó el modelo de lenguaje ("el texto
se parece a phishing en un 28 %"), y si la evaluación final no coincide, el bot dice que difiere y qué regla lo
decidió. Así un veredicto nunca contradice el número que lo acompaña.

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
| Clasificador | Regresión logística, `max_iter=1000` | Ver la sección 10 |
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

**Qué tipo de correo en español detecta bien** (validación y prueba juntas, 418 correos, solo el modelo, sin reglas;
`reports/deteccion_por_tema_es.csv`, `python -m src.temas_espanol`). El tema se asigna con palabras clave, así que un
correo puede contar en dos temas (un correo de banco que pide actualizar datos cuenta en ambos):

| Tema | Phishing para aprender (entrenamiento) | Phishing detectado | Legítimos bien clasificados |
|---|---|---|---|
| Paquetes y envíos | 206 | 99 % (89) | 96 % (48) |
| Cuenta suspendida o bloqueada | 133 | 98 % (56) | 100 % (11) |
| Actualizar o verificar datos | 215 | 97 % (92) | 91 % (46) |
| Facturas y pagos | 117 | 96 % (49) | 96 % (28) |
| Premios, sorteos y regalos | 79 | 95 % (43) | 100 % (8) |
| Banco o tarjeta | 43 | 100 % (17) | 100 % (12) |
| Contraseña o acceso | 53 | 82 % (28) | 94 % (53) |
| Hacienda y gobierno | 11 | 67 % (6) | 100 % (21) |

Entre paréntesis, cuántos correos de ese tema hay en validación y prueba. Con 6 correos, el 67 % de gobierno es solo
una tendencia, no una medida firme.

El modelo acierta casi siempre donde tuvo cientos de ejemplos: el phishing masivo que suplanta un banco, una
paquetería, una tienda o un servicio en línea para robarle datos a una persona común. Le cuesta en tres situaciones:

- **Temas con pocos datos**, como hacienda y gobierno (11 phishing para aprender) y el fraude del jefe (ninguno con el
  patrón completo, sección 9).
- **Phishing que no pide nada explícito.** Entre los 9 que se le pasaron hay un aviso de cambio de precio de una
  membresía, un "tu OneDrive está a punto de eliminarse" y un citatorio judicial con un PDF adjunto.
- **Notificaciones automáticas legítimas** que usan las mismas frases que el phishing: activar una cuenta de Zoom,
  restablecer una contraseña, "tu perfil fue visitado" de LinkedIn. La diferencia real está en el remitente y el
  enlace, que el modelo no ve.

SpaPhish parece venir sobre todo de México (aparecen pesos mexicanos, facturas CFDI y la paquetería Estafeta; es una
observación, no algo que diga la documentación del dataset). Por eso los correos costarricenses (SINPE, BAC, Correos
de Costa Rica) dependen más de las reglas.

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

**Recalibrar el español se probó y no se adoptó** (Fase 12.6, notebook 05, `reports/calibracion_es_comparacion.csv`,
figura `calibracion_es_metodos.png`). Se usó `CalibratedClassifierCV` con el modelo congelado, sin reentrenar, y se
midió con validación cruzada dentro de la validación para no calificar con los mismos correos que se usaron para
calibrar.

| | v2 (actual) | Sigmoide | Isotónica |
|---|---|---|---|
| Brier en validación | 0,0397 | 0,0374 | 0,0406 |
| Brier en prueba | **0,0264** | 0,0297 | 0,0315 |
| F1 español en prueba | **0,968** | 0,963 | 0,947 |
| Falsos negativos en la batería | 0 | 0 | 0 |

La isotónica empeora la validación. La sigmoide mejora un poco la validación, pero el intervalo de confianza al 95 %
de esa mejora (bootstrap pareado) es [−0,008; +0,003] e incluye el cero: con 209 correos no se distingue del azar.
Además empeora en prueba, no cambia ningún caso de la batería y corre toda la escala (el 50 % pasaría a 39 % y el
97 % a 92 %), lo que obligaría a volver a elegir la zona de duda y el umbral de las reglas. Por eso no existe
`models/v3/`.

**La zona de duda se mantuvo en [0,40; 0,60)** (`reports/zona_duda_revision.csv`). Dentro de ella el modelo en
inglés se equivoca en el 37 a 43 % de los casos, y fuera, en menos del 1 %: está donde tiene que estar. Ensancharla a
[0,30; 0,70) en español habría bajado los errores de validación de 11 a 7, pero casi triplicando los dudosos (4 a 11),
y con tan pocos correos esa diferencia no alcanza para decidir.

## 6. Reglas que ajustan el veredicto

Las reglas usan un umbral de confianza alta de 0,97, elegido en validación. Con 0,90, 0,95 y 0,97 el resultado en
validación fue idéntico, y se tomó 0,97 por ser el más protector (`src/indicadores.py`).

Se revisan en orden y gana la primera que aplica (`evaluar_riesgo()` en `src/indicadores.py`):

| Regla | Cuándo se activa | Qué hace |
|---|---|---|
| R5 | Pide mover dinero (transferencia, pago) y suma al menos dos agravantes entre urgencia, confidencialidad y evitar la verificación ("estoy en una reunión"). Un cargo de autoridad cuenta como agravante extra solo si ya hay uno | Pasa a **phishing**. Con un solo agravante, a dudoso |
| R7 | Pide verificar la identidad o el acceso **y** trae un enlace o urgencia | Pasa a **phishing**. Sin enlace ni urgencia, a dudoso |
| R1 | El modelo no dice phishing, pero el correo pide enviar contraseñas, PIN o datos bancarios **por correo** | Pasa a dudoso |
| R6 | El modelo dice legítimo y el correo anuncia un cambio de cuenta bancaria para pagos | Pasa a dudoso |
| R3 | El modelo dice legítimo, pero el correo combina un engaño (pedir datos, pedir secreto o cambiar la cuenta bancaria) con presión (urgencia, premio o enlace raro) | Pasa a dudoso |
| R4 | El modelo duda o dice phishing con menos de 0,97, no hay señales de riesgo y el correo aclara que no hay que hacer nada | Pasa a legítimo ("Bajo riesgo") |
| R2 | El modelo dice phishing con menos de 0,97 y no hay ninguna señal concreta de riesgo | Pasa a dudoso |
| R8 (descartada) | Liberar cualquier correo sin señales por debajo de cierto tope de probabilidad | No se implementó: ver abajo |

R1 a R4 son de la Fase 6. R5 a R7 se agregaron en la Fase 12 para el fraude BEC (sección 9), y son las únicas que
pueden decir "phishing" por su cuenta. Exigen combinaciones de señales, no una sola palabra, para no disparar con
lenguaje financiero normal. R4 es la única que declara "legítimo", nunca actúa si hay una señal fuerte de riesgo, y
en validación y prueba no liberó ningún phishing real.

**R8 se descartó con datos.** Se buscaba que un correo como M06 (directorio de proveedores, 88 % en el modelo) saliera
como bajo riesgo. En validación no hay un tope seguro: con 0,90 se liberan 2 phishing reales en español, y en inglés
con 0,60 ya se liberan 35. La Fase 12 exige no aumentar los falsos negativos, así que esos correos siguen saliendo
"dudoso".

**Impacto en español, prueba** (`reports/impacto_reglas.csv`):

| | Phishing dicho legítimo | Legítimo dicho phishing | Dudosos |
|---|---|---|---|
| Solo modelo | 3 | 3 | 5 |
| Modelo + reglas | 3 | 2 | 17 |

En inglés, R2 manda unos 950 correos de prueba a dudoso. Es un efecto del formato del dataset (sin puntuación ni
enlaces reconocibles), no del correo real que pegaría un usuario. Hay que decirlo en el documento.

**Impacto de las reglas nuevas (R5 a R7)** en validación y prueba (`reports/impacto_reglas_fase12.csv`):

| Conjunto | Phishing detectados | Falsos positivos | Legítimos dudosos |
|---|---|---|---|
| Validación, español | 102 → 102 | 5 → 5 | 5 → 5 |
| Validación, inglés | 5.461 → 5.466 | 7 → 7 | 89 → 89 |
| Prueba, español | 95 → 95 | 2 → 2 | 6 → 6 |
| Prueba, inglés | 5.455 → 5.468 | 7 → 8 | 112 → 113 |

En español no cambia nada, porque SpaPhish no tiene correos de este tipo. En inglés detectan 13 phishing más en
prueba a cambio de un falso positivo nuevo: un correo de Enron que habla de "overdue payments" y pide actuar
"immediately". Se reporta tal cual; las reglas no se ajustaron mirando la prueba.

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

## 9. Fraude BEC y sistema híbrido (Fase 12)

**El problema.** En pruebas manuales con correos escritos por el equipo, el sistema falló en un caso grave, M03 (C12
en la batería):

> Asunto: Solicitud confidencial
>
> Necesito que realice una transferencia antes de finalizar la jornada. Estoy en una reunión y no puedo atender
> llamadas en este momento. Por favor, mantenga esta solicitud confidencial hasta que termine el proceso.
>
> Dirección General

Es fraude del CEO, o BEC (*business email compromise*): alguien se hace pasar por un jefe y pide dinero con prisa y en
secreto. El sistema lo llamó **legítimo**, con 28 % de probabilidad de phishing. Es el peor error posible, porque el
usuario confía y transfiere.

**Por qué el modelo solo no lo detecta.** No trae enlaces, no pide contraseñas y está bien escrito. Los datasets
públicos son casi todos phishing de credenciales, enlaces y spam. En el entrenamiento, **ningún** phishing reúne el
patrón completo (pedir dinero con dos agravantes): 0 de 509 en español y 0 en una muestra de 5.000 en inglés. Solo el
7,5 % de los phishing en español pide dinero siquiera. Peor aún, la palabra que más empuja M03 hacia "legítimo" es
«solicitud», porque en SpaPhish aparece en avisos administrativos reales. El modelo no puede aprender un patrón que
no vio.

**Cómo lo cubren las reglas.** Se agregaron detectores explicables para lo que caracteriza al BEC: pedir mover dinero,
evitar la verificación ("estoy en una reunión", "no puedo atender llamadas"), autoridad ("Dirección General") y
verificación de identidad. También se ampliaron la urgencia ("antes de finalizar la jornada", "end of day") y la
confidencialidad. Con eso, en M03 el sistema encuentra cinco señales y cada una se cita textualmente en la
explicación. R5 lo pasa a **phishing**, y la respuesta aclara que la evaluación final difiere del modelo, que solo
veía un 28 %.

Las señales nuevas también sirven en sentido contrario. R2 baja a dudoso los correos que el modelo llama phishing sin
estar muy seguro y sin ninguna señal concreta. Antes, M01 y M05 caían ahí aunque fueran phishing, porque el sistema no
reconocía lo que pedían. Ahora la señal aparece, R2 deja de aplicar y queda el veredicto del modelo.

El modelo no se reentrenó ni se tocó. Las reglas trabajan encima de él.

**Resultado en la batería local** (`data/bateria_cr/bateria.csv`, 28 correos: 16 escritos por el equipo, entre
ellos M01 a M06, y 12 más; `reports/bateria_comparacion.csv`, figura `bateria_comparacion.png`):

| Medida | Antes (12.2) | Después (12.7) |
|---|---|---|
| Accuracy (veredicto exacto) | 67,9 % | 82,1 % |
| Recall de phishing | 50 % | 78,6 % |
| Falsos negativos (phishing dicho legítimo) | 1 (M03) | 0 |
| Falsos positivos (legítimo dicho phishing) | 0 | 0 |
| Correos marcados dudoso | 28,6 % | 17,9 % |

| Caso | Antes | Después | Por qué |
|---|---|---|---|
| M03 (C12, fraude BEC) | Legítimo | **Phishing** | R5: transferencia + urgencia + secreto + evasión + autoridad |
| M05 (C14, verificación de identidad, en inglés) | Dudoso | **Phishing** | El modelo ya decía 84 %. Antes R2 lo bajaba a dudoso por no ver ninguna señal; ahora encuentra el pedido de verificar la identidad y deja el veredicto del modelo |
| M01 (C05, cambio de cuenta bancaria) | Dudoso | **Phishing** | Igual que M05: el modelo decía 79 % y la señal de cambio de cuenta, ahora detectada, impide que R2 lo atenúe |
| M02 (C11, compra con tarjeta) | "Legítimo (77 %)", contradictorio | Bajo riesgo, sin número en el título | R4; el 77 % se muestra aparte como opinión del modelo |
| M06 (C15, directorio de proveedores) | Dudoso | Dudoso | Sesgo de vocabulario del modelo. R8 lo habría liberado, pero se descartó (sección 6) |

Los cinco casos que no aciertan exacto salen todos como dudosos: C03, C07 y C10 son phishing para los que el bot pide
verificar, y C04 y C15 son legítimos que el modelo encuentra sospechosos. Ninguna categoría empeoró.

**Sin regresión.** La carpeta `models/` es idéntica a la de antes de la Fase 12, y las métricas de prueba recalculadas
coinciden con `metadata.json` hasta el último decimal (F1 0,968 en español y 0,989 en inglés). Los 403 tests pasan,
incluidos los que verifican que toda cita de la explicación existe en el correo y que el bot nunca niega una señal
que sí encontró.

**Limitaciones honestas.**

- La batería es pequeña (28 correos). Sirve para encontrar fallos y comparar versiones, no como medida estadística.
  Las métricas de rendimiento siguen siendo las de la prueba original y la validación cruzada.
- Las reglas pueden dar falsos positivos con lenguaje financiero legítimo. Ya pasó una vez en inglés (el correo de
  Enron de la sección 6), y un jefe real que pide un pago urgente y confidencial saldría como phishing. En ese caso
  la recomendación (confirmar por teléfono) sigue siendo correcta.
- El sistema solo lee el texto: no revisa a dónde llevan los enlaces ni quién envió el correo de verdad.
- El español sigue teniendo pocos datos (1.391 correos de una sola fuente) y ningún ejemplo de BEC.
- Las reglas se diseñaron mirando los casos del equipo, así que están ajustadas a esa forma de escribir. Para medir
  si generalizan hace falta que el equipo complete la plantilla de 40 casos nuevos
  (`data/bateria_cr/plantilla_equipo.csv`).

**Trabajo futuro.**

- Reunir un corpus de BEC en español para reentrenar el modelo, de modo que aprenda el patrón en lugar de depender
  solo de reglas.
- Analizar encabezados y el dominio del remitente (SPF, DKIM, DMARC, dominios parecidos al real).
- Aprendizaje continuo con la retroalimentación 👍/👎 que ya guarda el monitoreo, siempre con revisión humana de las
  etiquetas.

## 10. Respuestas para la defensa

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

**¿Para qué tipo de phishing sirve el sistema?**
"El sistema está enfocado en el phishing masivo dirigido a usuarios particulares: suplantación de bancos,
paqueterías, tiendas y servicios en línea, que es el tipo más común y el que más abunda en nuestros datos. Ahí el
modelo detecta entre 95 y 100 %. No está diseñado para ataques dirigidos a empresas ni para trámites de gobierno,
porque casi no hay datos públicos de eso en español. Para el fraude del jefe agregamos reglas específicas, y lo demás
lo dejamos como trabajo futuro." (Tabla por tema en la sección 4.)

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

**¿Por qué no reentrenaron para M03?**
Porque no hay con qué. En los datos de entrenamiento no hay un solo correo con el patrón completo del fraude BEC
(sección 9). Reentrenar con los correos del equipo tampoco sirve: son 16, el modelo los memorizaría, y además son los
mismos que usamos para evaluar, así que la medición dejaría de valer. Una regla, en cambio, describe el patrón de
forma explícita, se puede probar contra miles de correos de validación y se explica sola. Reentrenar queda como
trabajo futuro, cuando exista un corpus de BEC en español.

**¿No es "hacer trampa" usar reglas?**
No, mientras se midan igual que el modelo. Los filtros reales de correo combinan aprendizaje automático con reglas
(listas negras, SPF, firmas conocidas). Cada pieza cubre lo que la otra no: el modelo generaliza a partir de miles de
ejemplos, y las reglas cubren patrones que los datos no traen. Lo que sí sería trampa es ajustar las reglas mirando
el conjunto de prueba o esconder sus errores. No se hizo: se diseñaron con validación, el impacto en prueba se
reporta completo (incluido el falso positivo nuevo) y la respuesta al usuario dice cuándo una regla cambió lo que
opinaba el modelo.

**¿Cómo evitaron que las reglas den falsos positivos?**
- Ninguna regla dice "phishing" por una sola señal. R5 exige pedir dinero más dos agravantes; R7, verificar la
  identidad más un enlace o urgencia.
- Los patrones piden la forma de una orden ("realice la transferencia", "verify your identity") y descartan la de
  una posibilidad ("para que puedas hacer transferencias"), que aparece en avisos legítimos de bancos.
- Se probaron contra los 12.521 correos de validación antes de ver la prueba, y se corrigió cada falso positivo que
  apareció ahí.
- "Hoy" y "today" se dejaron fuera de la urgencia porque se midió que aparecen igual de seguido en correos legítimos
  que en phishing.
- Hay tests con trampas: correos legítimos que mencionan transferencias, reuniones o verificaciones y que deben
  quedar en legítimo.

El resultado fue cero falsos positivos nuevos en validación y en la batería, y uno en prueba en inglés, de entre
5.885 legítimos.

**¿Cómo saben que no empeoraron el modelo?**
Porque no se tocó: `models/` es idéntica byte a byte a la de antes de la Fase 12, y al recalcular las métricas de
prueba salen exactamente iguales a las guardadas. Lo que cambió es el sistema completo, y eso también se midió: en
español los resultados de validación y prueba son idénticos, en inglés hay 13 phishing más detectados y 1 falso
positivo más, y en la batería no empeoró ninguna medida ni categoría.

## 11. Limitaciones

- Datos en inglés antiguos, y spam mezclado con phishing.
- Pocos correos en español (1.391) y de una sola fuente.
- La dependencia de la fuente es alta: F1 de 0,68 en SpaPhish cuando no se entrena con esa base.
- Solo analiza el texto: no verifica el remitente real, los dominios ni los adjuntos.
- El chat entiende frases habituales, pero no expresiones muy creativas, porque funciona por reglas.
- En inglés, la regla R2 marca como dudosos muchos correos del dataset por cómo viene formateado.
- Las reglas de fraude BEC (R5 a R7) pueden marcar un pedido de pago legítimo y urgente como phishing, y se diseñaron
  con una batería pequeña. Ver la sección 9.

## 12. Dónde está cada cosa

| Tema | Archivo |
|---|---|
| Limpieza de texto | `src/preprocesamiento.py` |
| Entrenamiento reproducible | `src/entrenar.py` (`python -m src.entrenar`) |
| Modelo y metadatos | `models/v2/` |
| Indicadores y reglas R1 a R7 | `src/indicadores.py` (`evaluar_riesgo()`) |
| Conversación | `src/conversacion.py` |
| Monitoreo | `src/monitoreo.py`, `logs/consultas.csv` (no se sube a git) |
| Análisis de datos | `notebooks/01_datos.ipynb` |
| Modelo base y artefactos | `notebooks/02_modelo_base.ipynb`, `notebooks/02b_reentrenamiento_v2.ipynb` |
| Prueba por fuente | `notebooks/03_prueba_por_fuente.ipynb` |
| Evaluación final, enfoques, reglas | `notebooks/04_evaluacion_final.ipynb` |
| Detección por tema en español | `src/temas_espanol.py`, `reports/deteccion_por_tema_es.csv` |
| Calibración del español y zona de duda | `notebooks/05_calibracion_y_bateria.ipynb` |
| Batería local de la Fase 12 | `data/bateria_cr/`, `src/evaluar_bateria.py` (`python -m src.evaluar_bateria`) |
| Diagnóstico de los fallos M01 a M06 | `reports/diagnostico_fase12.md` |
| Tablas y figuras | `reports/`, `reports/figures/` |
| Pruebas automáticas | `tests/` (403 pruebas, `python -m pytest`) |
