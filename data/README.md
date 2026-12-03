# Datos

Los datasets **no se suben a git** porque pesan unos 270 MB. Para usar la app y correr los tests **no hacen falta**:
el modelo entrenado ya está en `models/v2/`. Solo se necesitan para **reentrenar** (`python -m src.entrenar`) o para
**ejecutar los notebooks**.

## Qué descargar y dónde ponerlo

Todos los archivos van directamente en esta carpeta (`data/`), con estos nombres exactos:

| Archivo | Contenido | Fuente |
|---|---|---|
| `phishing_email.csv` | 82.486 correos en inglés (`text_combined`, `label`). Es la unión de los seis CSV de abajo, ya preprocesada. | Kaggle (1) |
| `CEAS_08.csv` | 39.154 correos | Kaggle (1) |
| `Enron.csv` | 29.767 correos | Kaggle (1) |
| `Ling.csv` | 2.859 correos | Kaggle (1) |
| `Nazario.csv` | 1.565 correos, todos phishing | Kaggle (1) |
| `Nigerian_Fraud.csv` | 3.332 correos, todos fraude | Kaggle (1) |
| `SpamAssasin.csv` | 5.809 correos | Kaggle (1) |
| `SpaPhish.csv` | 1.395 correos en español (`subject`, `body`, `Label` y anotaciones de persuasión) | Mendeley Data (2) |

**(1) Kaggle:** dataset *"Phish No More: The Enron, Ling, CEAS, Nazario, Nigerian & SpamAssassin Datasets"*, de Naser
Abdullah Alam: <https://www.kaggle.com/datasets/naserabdullahalam/phishing-email-dataset>. Se necesita una cuenta gratuita
de Kaggle. Si el enlace cambia, búscalo por ese título. Descomprime el ZIP y copia los siete CSV aquí.

**(2) SpaPhish:** *"SpaPhish: A Spanish Dataset for Phishing and Psychological Pattern Detection"*, Mendeley Data:
<https://data.mendeley.com/datasets/hz2d6gz7pc>. Descarga el CSV y renómbralo `SpaPhish.csv`. El proyecto usó el archivo
de 1.395 filas y 47 columnas; Mendeley tiene varias versiones, así que comprueba que coincida.

## Archivos que genera el proyecto

| Archivo | Lo genera | Para qué |
|---|---|---|
| `processed/train.csv`, `processed/val.csv`, `processed/test.csv` | `notebooks/01_datos.ipynb` | División 70/15/15 del inglés, con `random_state=42` |

Ejecuta el notebook 01 una vez, después de descargar los datos y antes de reentrenar o de abrir los demás notebooks.

## Archivos que sí están en git

Son pequeños y los usan los tests:

| Archivo | Contenido |
|---|---|
| `casos_prueba.csv` | 26 casos propios: los 12 correos costarricenses del notebook 02 y los 14 de `Correos.md` |
| `casos_pruebas2.csv` | 34 correos modernos y bien redactados (prueba de regresión) |
| `casos_pruebas3.csv` | 6 casos de facturas, proveedores y comunicados internos (T01-T06) |
| `bateria_cr/` | Batería local de la Fase 12 (28 casos) y plantilla de 40 casos para el equipo. Ver [bateria_cr/README.md](bateria_cr/README.md) |

Estos casos se usan **solo para evaluar**, nunca para entrenar.

## Advertencias sobre los datos (ver notebooks 03 y 04)

- El inglés viene de bases de los años 2000 a 2008, y el spam está etiquetado como phishing.
- `phishing_email.csv` ya viene sin palabras vacías en inglés; por eso la limpieza de la app también las quita.
- A casi todos los phishing de SpaPhish les quitaron las URLs del cuerpo (están en la columna `urls`), y los dominios de los
  legítimos están anonimizados.
