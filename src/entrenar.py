"""Entrenamiento reproducible del modelo v2.

Uso (desde la carpeta del proyecto):
    python -m src.entrenar

Qué hace:
  1. Carga los datos con las MISMAS divisiones que v1 (notebook 01 para inglés y
     notebook 02 para español), así las métricas de v1 y v2 son comparables.
  2. Aplica `limpiar_texto` a todo.
  3. Prueba combinaciones de C y de peso del español, y elige con el conjunto de validación.
  4. Evalúa una sola vez en prueba y guarda modelo, vectorizador y metadata.json en models/v2/.
"""

import json
import platform
import re
import time
import unicodedata
from datetime import datetime
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import scipy
import sklearn
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score
from sklearn.model_selection import train_test_split

from src.preprocesamiento import limpiar_texto

SEMILLA = 42
RAIZ = Path(__file__).resolve().parents[1]
DATA = RAIZ / "data"
CARPETA_V2 = RAIZ / "models" / "v2"
REPORTES = RAIZ / "reports"

# Misma configuración de TF-IDF que v1, para que la única diferencia sea la limpieza y el ajuste.
PARAMS_TFIDF = {"max_features": 150000, "ngram_range": (1, 2), "min_df": 3, "sublinear_tf": True}
VALORES_C = [0.1, 1, 10]
PESOS_ESPANOL = [1, 5, 10, 20]

# Orden en que los seis CSV están pegados dentro de phishing_email.csv (verificado en el notebook 03).
ORDEN_BLOQUES = ["Enron", "Ling", "CEAS_08", "SpamAssasin", "Nigerian_Fraud", "Nazario"]


# ---------------------------------------------------------------- datos

def _normalizar_v1(t):
    """Normalización de v1 (notebook 02). Solo se usa para reproducir la división del español."""
    t = unicodedata.normalize("NFKD", str(t).lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = re.sub(r"[^a-z0-9\s]", " ", t)
    return " ".join(t.split())


def _fuentes_ingles():
    """Devuelve un diccionario texto -> fuente para los correos en inglés."""
    completo = pd.read_csv(DATA / "phishing_email.csv")
    fuentes = []
    for nombre in ORDEN_BLOQUES:
        fuentes += [nombre] * len(pd.read_csv(DATA / f"{nombre}.csv", usecols=["label"]))
    completo["fuente"] = fuentes
    completo["text_combined"] = completo["text_combined"].astype(str).str.strip()
    completo = completo[completo["text_combined"] != ""].drop_duplicates(subset="text_combined")
    return dict(zip(completo["text_combined"], completo["fuente"]))


def cargar_datos():
    """Devuelve {"train", "val", "test"}, cada uno con columnas texto, label, idioma y fuente.

    `texto` es el texto sin limpiar: en inglés, el de phishing_email.csv; en español,
    el asunto y el cuerpo originales de SpaPhish.
    """
    texto_a_fuente = _fuentes_ingles()
    divisiones = {}
    for nombre in ["train", "val", "test"]:
        d = pd.read_csv(DATA / "processed" / f"{nombre}.csv")
        divisiones[nombre] = pd.DataFrame({
            "texto": d["text"].astype(str),
            "label": d["label"].astype(int),
            "idioma": "en",
            "fuente": d["text"].astype(str).str.strip().map(texto_a_fuente),
        })

    # Español: se repite paso a paso la división del notebook 02 (misma deduplicación y semilla)
    # para que el conjunto de prueba en español sea exactamente el mismo que el de v1.
    spa = pd.read_csv(DATA / "SpaPhish.csv", encoding="utf-8-sig")
    spa["texto"] = spa["subject"].fillna("") + "\n" + spa["body"].fillna("")
    spa["clave_v1"] = (spa["subject"].fillna("") + " " + spa["body"].fillna("")).map(_normalizar_v1)
    spa = spa[spa["clave_v1"] != ""].drop_duplicates(subset="clave_v1").reset_index(drop=True)
    sp_train, sp_temp = train_test_split(spa, test_size=0.30, stratify=spa["Label"], random_state=SEMILLA)
    sp_val, sp_test = train_test_split(sp_temp, test_size=0.50, stratify=sp_temp["Label"], random_state=SEMILLA)

    for nombre, d in [("train", sp_train), ("val", sp_val), ("test", sp_test)]:
        es = pd.DataFrame({"texto": d["texto"], "label": d["Label"].astype(int),
                           "idioma": "es", "fuente": "SpaPhish"})
        divisiones[nombre] = pd.concat([divisiones[nombre], es], ignore_index=True)
    return divisiones


def agregar_texto_limpio(divisiones):
    for d in divisiones.values():
        d["limpio"] = d["texto"].map(limpiar_texto)
    return divisiones


# ---------------------------------------------------------------- modelo

def crear_vectorizador():
    return TfidfVectorizer(**PARAMS_TFIDF)


def pesos_por_idioma(idiomas, peso_es):
    # Hay ~59 veces más correos en inglés que en español: el peso hace que cada error en
    # español cuente `peso_es` veces al entrenar, para que el modelo no lo ignore.
    return np.where(np.asarray(idiomas) == "es", float(peso_es), 1.0)


def ajustar_modelo(X, etiquetas, idiomas, peso_es, C):
    modelo = LogisticRegression(C=C, max_iter=1000, random_state=SEMILLA)
    return modelo.fit(X, etiquetas, sample_weight=pesos_por_idioma(idiomas, peso_es))


def entrenar(df, peso_es, C):
    """Entrena vectorizador + modelo con la columna `limpio` de `df`."""
    vec = crear_vectorizador()
    X = vec.fit_transform(df["limpio"])
    return vec, ajustar_modelo(X, df["label"], df["idioma"], peso_es, C)


def metricas(y, pred):
    return {
        "accuracy": accuracy_score(y, pred),
        "precision": precision_score(y, pred, zero_division=0),
        "recall": recall_score(y, pred, zero_division=0),
        "f1": f1_score(y, pred, zero_division=0),
    }


def evaluar_por_idioma(y, pred, idiomas):
    idiomas = np.asarray(idiomas)
    y, pred = np.asarray(y), np.asarray(pred)
    return {idioma: metricas(y[idiomas == idioma], pred[idiomas == idioma]) for idioma in ["es", "en"]}


def buscar_hiperparametros(train, val):
    """Prueba todas las combinaciones de C y peso del español.

    El vectorizador se ajusta una sola vez: no depende de C ni del peso.
    Criterio: promedio del F1 en español y en inglés en validación, para no sacrificar
    un idioma por el otro.
    """
    vec = crear_vectorizador()
    X_train = vec.fit_transform(train["limpio"])
    X_val = vec.transform(val["limpio"])
    filas = []
    for C in VALORES_C:
        for peso in PESOS_ESPANOL:
            t0 = time.time()
            modelo = ajustar_modelo(X_train, train["label"], train["idioma"], peso, C)
            m = evaluar_por_idioma(val["label"], modelo.predict(X_val), val["idioma"])
            filas.append({"C": C, "peso_espanol": peso,
                          "f1_es_val": m["es"]["f1"], "f1_en_val": m["en"]["f1"],
                          "criterio": (m["es"]["f1"] + m["en"]["f1"]) / 2,
                          "segundos": round(time.time() - t0, 1)})
            print(f"  C={C:<4} peso={peso:<3} F1 es={m['es']['f1']:.4f} en={m['en']['f1']:.4f}")
    return pd.DataFrame(filas)


# ---------------------------------------------------------------- main

def main():
    t_inicio = time.time()
    print("Cargando y limpiando datos...")
    divisiones = agregar_texto_limpio(cargar_datos())
    train, val, test = divisiones["train"], divisiones["val"], divisiones["test"]

    print("Buscando hiperparámetros (12 combinaciones)...")
    busqueda = buscar_hiperparametros(train, val)
    REPORTES.mkdir(exist_ok=True)
    busqueda.to_csv(REPORTES / "busqueda_hiperparametros_v2.csv", index=False)
    mejor = busqueda.loc[busqueda["criterio"].idxmax()]
    C, peso = float(mejor["C"]), int(mejor["peso_espanol"])
    print(f"Elegido: C={C}, peso del español={peso}")

    vec, modelo = entrenar(train, peso, C)
    m_val = evaluar_por_idioma(val["label"], modelo.predict(vec.transform(val["limpio"])), val["idioma"])
    m_test = evaluar_por_idioma(test["label"], modelo.predict(vec.transform(test["limpio"])), test["idioma"])

    CARPETA_V2.mkdir(parents=True, exist_ok=True)
    joblib.dump(vec, CARPETA_V2 / "tfidf.joblib")
    joblib.dump(modelo, CARPETA_V2 / "modelo.joblib")
    metadata = {
        "version": "v2.1",
        "cambios": [
            "v2: limpieza de artefactos de fuente (años, nombres de las bases, encabezados) y ajuste de C y peso del español",
            "v2.1: en textos en inglés se quitan las palabras vacías, igual que venía el inglés de entrenamiento "
            "(corrige un desajuste entre entrenamiento y uso)",
        ],
        "fecha": datetime.now().isoformat(timespec="seconds"),
        "descripcion": "Regresión logística bilingüe con TF-IDF y limpieza de artefactos de fuente",
        "preprocesamiento": "src.preprocesamiento.limpiar_texto",
        "hiperparametros": {
            "tfidf": {**PARAMS_TFIDF, "ngram_range": list(PARAMS_TFIDF["ngram_range"])},
            "C": C, "peso_espanol": peso, "max_iter": 1000, "random_state": SEMILLA,
            "criterio_seleccion": "promedio del F1 en español y en inglés en validación",
            "valores_probados": {"C": VALORES_C, "peso_espanol": PESOS_ESPANOL},
        },
        "datos": {"entrenamiento": {"en": int((train["idioma"] == "en").sum()), "es": int((train["idioma"] == "es").sum())},
                  "validacion": {"en": int((val["idioma"] == "en").sum()), "es": int((val["idioma"] == "es").sum())},
                  "prueba": {"en": int((test["idioma"] == "en").sum()), "es": int((test["idioma"] == "es").sum())}},
        "metricas": {"validacion": m_val, "prueba": m_test},
        "umbral": 0.5,
        "versiones": {"python": platform.python_version(), "scikit-learn": sklearn.__version__,
                      "numpy": np.__version__, "pandas": pd.__version__, "scipy": scipy.__version__,
                      "joblib": joblib.__version__},
    }
    with open(CARPETA_V2 / "metadata.json", "w", encoding="utf-8") as f:
        json.dump(metadata, f, ensure_ascii=False, indent=2)

    print(f"Prueba español: {m_test['es']}")
    print(f"Prueba inglés:  {m_test['en']}")
    print(f"Guardado en {CARPETA_V2} ({time.time() - t_inicio:.0f} s en total)")


if __name__ == "__main__":
    main()
