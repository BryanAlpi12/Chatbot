# Chatbot antiphishing

> README provisional: la versión completa (instalación, arquitectura y resultados) se escribe en la Fase 9.

## Monitoreo y mejora continua

Cada vez que el asistente analiza un correo, `src/monitoreo.py` agrega una fila a `logs/consultas.csv`:

| Columna | Qué guarda |
|---|---|
| `fecha_hora`, `id_sesion` | Cuándo y en qué conversación (identificador anónimo, no ligado a una persona) |
| `hash_sha256` | Huella del texto del correo. **El texto nunca se guarda.** |
| `longitud`, `idioma` | Tamaño en caracteres e idioma detectado |
| `probabilidad`, `veredicto_modelo`, `ajuste`, `veredicto` | Lo que dijo el modelo, la regla que lo ajustó (si hubo) y el veredicto final |
| `version_modelo`, `tiempo_ms` | Versión del modelo y tiempo de respuesta |
| `retroalimentacion` | `acerto` o `se_equivoco`, según los botones 👍/👎 del usuario |

La pestaña **📊 Monitoreo** de la app resume ese registro: cantidad de consultas, porcentaje de cada veredicto,
tiempo promedio, tasa de acierto según la retroalimentación y un gráfico de consultas por día.

### Cómo servirían estos datos para reentrenar (ciclo de mejora continua)

1. **Detectar problemas.** Un aumento de 👎, de veredictos "dudoso" o del tiempo de respuesta indica que el modelo se
   está quedando atrás: por ejemplo, porque aparece un tipo nuevo de phishing.
2. **Encontrar los casos.** La huella y la fecha permiten ubicar las consultas marcadas con 👎. Como el registro no guarda
   el texto, para reentrenar haría falta que el usuario **acepte explícitamente** donar ese correo (por ejemplo, con un
   botón "Enviar este correo para mejorar el modelo"). Esa opción no está implementada, a propósito, para no guardar
   datos personales sin consentimiento.
3. **Etiquetar.** Una persona revisa los correos donados y confirma si son phishing o legítimos.
4. **Reentrenar y comparar.** Se agregan al entrenamiento y se ejecuta `python -m src.entrenar`. El modelo nuevo solo
   reemplaza al anterior si mejora en validación y en las baterías de prueba (`data/casos_prueba*.csv`), que funcionan
   como pruebas de regresión.
5. **Versionar.** Cada modelo se guarda con su `metadata.json` (fecha, hiperparámetros, métricas), y el registro anota
   qué versión respondió cada consulta. Así se puede comparar la tasa de acierto antes y después del cambio.
