"""Evalúa el sistema completo (modelo + reglas) con la batería local de correos propios.

Ejecutar desde la raíz del repo:
    python -m src.evaluar_bateria                 # guarda reports/bateria_resultados_<fecha>.csv
    python -m src.evaluar_bateria --linea-base    # además la guarda como reports/bateria_linea_base.csv

La batería (data/bateria_cr/bateria.csv) es SOLO para evaluar: nunca se usa para entrenar ni para elegir
hiperparámetros. Es pequeña, así que sirve para encontrar fallos y comparar versiones, no como medida
estadística del rendimiento (para eso están la prueba original y la validación cruzada).

Cómo se cuenta un acierto:
    acierto       el veredicto final es exactamente la etiqueta (phishing -> phishing, legítimo -> legítimo).
    falso negativo  un phishing que el sistema llamó "legítimo". Es el error grave: el usuario confía.
    dudoso        no es acierto ni error grave: el bot pide verificar. Se reporta aparte.
"""

import argparse
from datetime import date
from pathlib import Path

import pandas as pd

from src.clasificador import analizar_correo, version_modelo

RAIZ = Path(__file__).resolve().parents[1]
RUTA_BATERIA = RAIZ / "data" / "bateria_cr" / "bateria.csv"
CARPETA_REPORTES = RAIZ / "reports"
VEREDICTOS = ["phishing", "dudoso", "legitimo"]


def texto_del_caso(fila):
    """Arma el correo como lo pegaría un usuario: la línea de asunto (si tiene) y el cuerpo."""
    if not fila["asunto"]:
        return fila["cuerpo"]
    etiqueta = "Subject" if fila["idioma"] == "en" else "Asunto"
    return f"{etiqueta}: {fila['asunto']}\n\n{fila['cuerpo']}"


def cargar_bateria(ruta=RUTA_BATERIA):
    return pd.read_csv(ruta, keep_default_na=False)


def evaluar(bateria):
    """Corre analizar_correo() en cada caso y devuelve una fila de resultados por caso."""
    filas = []
    for _, caso in bateria.iterrows():
        a = analizar_correo(texto_del_caso(caso))
        filas.append({
            "id": caso["id"], "etiqueta": caso["etiqueta"], "categoria": caso["categoria"], "idioma": caso["idioma"],
            "prob_modelo": round(a["probabilidad_phishing"], 4),
            "veredicto_modelo": a["veredicto_modelo"],
            "veredicto_final": a["veredicto"],
            "regla": a["ajuste"] or "",
            "indicadores": ", ".join(i["id"] for i in a["indicadores"]),
            "acierto": a["veredicto"] == caso["etiqueta"],
            "falso_negativo": caso["etiqueta"] == "phishing" and a["veredicto"] == "legitimo",
            "falso_positivo": caso["etiqueta"] == "legitimo" and a["veredicto"] == "phishing",
        })
    return pd.DataFrame(filas)


def metricas(resultados):
    """Métricas globales. Las tasas de phishing se calculan sobre los casos etiquetados phishing."""
    phishing = resultados[resultados["etiqueta"] == "phishing"]
    legitimos = resultados[resultados["etiqueta"] == "legitimo"]
    return {
        "casos": len(resultados),
        "accuracy": resultados["acierto"].mean(),
        "recall_phishing": (phishing["veredicto_final"] == "phishing").mean(),
        "phishing_detectado_o_dudoso": (phishing["veredicto_final"] != "legitimo").mean(),
        "falsos_negativos": int(resultados["falso_negativo"].sum()),
        "tasa_falsos_negativos": phishing["falso_negativo"].mean(),
        "falsos_positivos": int(resultados["falso_positivo"].sum()),
        "legitimos_dudosos": int((legitimos["veredicto_final"] == "dudoso").sum()),
        "tasa_dudosos": (resultados["veredicto_final"] == "dudoso").mean(),
    }


def aciertos_por_categoria(resultados):
    return (resultados.groupby("categoria")
            .agg(casos=("acierto", "size"), aciertos=("acierto", "sum"),
                 dudosos=("veredicto_final", lambda v: int((v == "dudoso").sum())),
                 falsos_negativos=("falso_negativo", "sum"))
            .astype(int).sort_index())


def matriz_confusion(resultados):
    """Filas: etiqueta real (2). Columnas: veredicto final (3, incluye 'dudoso')."""
    return (pd.crosstab(resultados["etiqueta"], resultados["veredicto_final"])
            .reindex(index=["phishing", "legitimo"], columns=VEREDICTOS, fill_value=0))


def guardar_figura(matriz, ruta, titulo):
    """Matriz de confusión 2x3 en un solo tono (azul, de claro a oscuro: más casos, más oscuro)."""
    import matplotlib                           # solo para el reporte: la app no necesita matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap

    azul = LinearSegmentedColormap.from_list("azul", ["#f2f7fd", "#2a78d6", "#123f75"])
    fig, ax = plt.subplots(figsize=(6.2, 3.4), dpi=150)
    valores = matriz.to_numpy()
    ax.imshow(valores, cmap=azul, vmin=0, vmax=max(valores.max(), 1), aspect="auto")
    ax.set_xticks(range(3), ["Phishing", "Dudoso", "Legítimo"])
    ax.set_yticks(range(2), ["Phishing", "Legítimo"])
    ax.set_xlabel("Veredicto final del sistema", color="#3d3d3d")
    ax.set_ylabel("Etiqueta real", color="#3d3d3d")
    ax.tick_params(length=0, colors="#3d3d3d")
    for s in ax.spines.values():
        s.set_visible(False)
    # 2 px de separación entre celdas (líneas del color del fondo)
    ax.set_xticks([0.5, 1.5], minor=True)
    ax.set_yticks([0.5], minor=True)
    ax.grid(which="minor", color="white", linewidth=2)
    ax.tick_params(which="minor", length=0)
    for (f, c), n in pd.DataFrame(valores).stack().items():
        oscuro = n > 0.55 * valores.max()
        ax.text(c, f, str(n), ha="center", va="center", fontsize=13, fontweight="bold",
                color="white" if oscuro else "#1a1a1a")
    ax.set_title(titulo, loc="left", fontsize=11, color="#1a1a1a")
    fig.tight_layout()
    fig.savefig(ruta, facecolor="white")
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--linea-base", action="store_true", help="guardar también como línea base")
    args = parser.parse_args()

    resultados = evaluar(cargar_bateria())
    m = metricas(resultados)
    hoy = date.today().isoformat()

    CARPETA_REPORTES.joinpath("figures").mkdir(parents=True, exist_ok=True)
    ruta = CARPETA_REPORTES / f"bateria_resultados_{hoy}.csv"
    resultados.to_csv(ruta, index=False)
    sufijo = "linea_base" if args.linea_base else hoy
    if args.linea_base:
        resultados.to_csv(CARPETA_REPORTES / "bateria_linea_base.csv", index=False)
    matriz = matriz_confusion(resultados)
    ruta_figura = CARPETA_REPORTES / "figures" / f"bateria_confusion_{sufijo}.png"
    guardar_figura(matriz, ruta_figura, f"Batería local ({m['casos']} correos) · modelo {version_modelo()}"
                   + (" · línea base" if args.linea_base else ""))

    print(f"Modelo {version_modelo()} · {m['casos']} casos\n")
    print(f"  Accuracy (veredicto exacto)       {m['accuracy']:.1%}")
    print(f"  Recall de phishing                {m['recall_phishing']:.1%}")
    print(f"  Phishing detectado o dudoso       {m['phishing_detectado_o_dudoso']:.1%}")
    print(f"  Falsos negativos (phishing → legítimo)  {m['falsos_negativos']}  ({m['tasa_falsos_negativos']:.1%})")
    print(f"  Falsos positivos (legítimo → phishing)  {m['falsos_positivos']}")
    print(f"  Legítimos marcados dudoso         {m['legitimos_dudosos']}")
    print(f"  Tasa de dudosos                   {m['tasa_dudosos']:.1%}\n")
    print("Matriz de confusión (filas: etiqueta; columnas: veredicto final)")
    print(matriz.to_string(), "\n")
    print("Aciertos por categoría")
    print(aciertos_por_categoria(resultados).to_string(), "\n")
    errores = resultados[~resultados["acierto"]]
    print("Casos sin acierto exacto")
    print(errores[["id", "etiqueta", "prob_modelo", "veredicto_modelo", "veredicto_final", "regla", "indicadores"]]
          .to_string(index=False))
    print(f"\nGuardado: {ruta.relative_to(RAIZ)} y {ruta_figura.relative_to(RAIZ)}")


if __name__ == "__main__":
    main()
