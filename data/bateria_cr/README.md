# Batería local de evaluación

Correos propios para **evaluar** el sistema completo (modelo + reglas). **Nunca se usan para entrenar ni para elegir
hiperparámetros o umbrales del modelo.**

| Archivo | Contenido |
|---|---|
| `bateria.csv` | Los casos que se evalúan hoy (28): los 16 correos de las pruebas manuales de la Fase 12 (C01 a C15, más C07b) y los 12 costarricenses del notebook 02 (nb01 a nb12) |
| `plantilla_equipo.csv` | 40 casos por redactar entre el equipo, en 20 pares parecidos (un phishing y un legítimo que se le parece) |

Para evaluar: `python -m src.evaluar_bateria`. Los resultados quedan en `reports/bateria_resultados_<fecha>.csv` y
la matriz de confusión en `reports/figures/`. La línea base (antes de los cambios de la Fase 12) está en
`reports/bateria_linea_base.csv`.

## Columnas

| Columna | Valores |
|---|---|
| `id` | Identificador único (C01, nb01, E01…) |
| `asunto` | Asunto del correo, sin la palabra "Asunto:" (puede ir vacío) |
| `cuerpo` | Texto del correo |
| `etiqueta` | `phishing` o `legitimo` |
| `categoria` | credenciales, bec, cambio_cuenta, paquete, premio, verificacion_identidad, transaccional, institucional, comercial, otro |
| `idioma` | `es` o `en` |
| `fuente` | real_anonimizado, ejemplo_publico o redactado_equipo |
| `notas` | Por qué tiene esa etiqueta o qué lo hace difícil |

## Cómo completar la plantilla

1. En `plantilla_equipo.csv`, la columna `notas` describe qué correo escribir. Redacten el `asunto` y el `cuerpo`
   como llegaría de verdad. El legítimo de cada par debe parecerse al phishing (mismo tema, mismo tono): así se
   comprueba que el sistema distingue y no solo reacciona a palabras como "banco" o "pago".
2. Revisen la `etiqueta` y la `categoria`, y cópienlos al final de `bateria.csv`.
3. Corran `python -m src.evaluar_bateria`.

## Reglas

- **Anonimizar** los correos reales: nombres → `[NOMBRE]`, cuentas → `[CUENTA]`, teléfonos → `[TELEFONO]`,
  enlaces → `[enlace]`.
- **No inventar** números de teléfono, URL reales ni nombres de personas reales.
- Un correo que ya está en la batería no se cambia después de ver el resultado. Si hace falta corregirlo, se anota
  en `notas` y se vuelve a correr la línea base.
