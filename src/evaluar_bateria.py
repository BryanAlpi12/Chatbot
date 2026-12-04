"""Evalúa el sistema completo (modelo + reglas) con la batería local de correos propios.

Ejecutar desde la raíz del repo:
    python -m src.evaluar_bateria                 # guarda reports/bateria_resultados_<fecha>.csv
    python -m src.evaluar_bateria --linea-base    # además la guarda como reports/bateria_linea_base.csv

Si existe la línea base, cada corrida normal también escribe reports/bateria_comparacion.csv y
reports/figures/bateria_comparacion.png (antes contra ahora).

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


# Medidas globales que se comparan, en el orden en que se muestran. Todas son proporciones (0 a 1).
MEDIDAS_COMPARADAS = [
    ("accuracy", "Accuracy"),
    ("recall_phishing", "Recall de phishing"),
    ("tasa_falsos_negativos", "Falsos negativos (% del phishing)"),
    ("tasa_dudosos", "Dudosos (% del total)"),
]


def comparar(linea_base, actual):
    """Tabla larga antes/ahora: las medidas globales y los aciertos de cada categoría.

    Columnas: seccion, medida, linea_base, actual, cambio. En "categoria" los valores son la
    proporción de aciertos exactos y la columna `casos` dice cuántos correos tiene la categoría.
    """
    m0, m1 = metricas(linea_base), metricas(actual)
    filas = [{"seccion": "global", "medida": clave, "casos": m1["casos"],
              "linea_base": round(float(m0[clave]), 4), "actual": round(float(m1[clave]), 4)}
             for clave, _ in MEDIDAS_COMPARADAS]
    filas += [{"seccion": "global", "medida": clave, "casos": m1["casos"],
               "linea_base": m0[clave], "actual": m1[clave]}
              for clave in ("falsos_negativos", "falsos_positivos")]
    c0, c1 = aciertos_por_categoria(linea_base), aciertos_por_categoria(actual)
    for cat in c1.index:
        n = int(c1.loc[cat, "casos"])
        antes = c0.loc[cat, "aciertos"] / c0.loc[cat, "casos"] if cat in c0.index else float("nan")
        filas.append({"seccion": "categoria", "medida": cat, "casos": n,
                      "linea_base": round(float(antes), 4), "actual": round(c1.loc[cat, "aciertos"] / n, 4)})
    tabla = pd.DataFrame(filas)
    tabla["cambio"] = (tabla["actual"] - tabla["linea_base"]).round(4)
    return tabla


def guardar_figura_comparacion(tabla, ruta, titulo):
    """Dos paneles de barras horizontales (antes en gris, ahora en azul), los dos en %.

    Izquierda: medidas globales. Derecha: aciertos exactos por categoría, con n de cada una.
    Un solo tipo de eje (porcentaje 0-100) en ambos paneles, sin doble eje.
    """
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    gris, azul, tinta, tinta_suave = "#a3a3a3", "#2a78d6", "#1a1a1a", "#5c5c5c"
    globales = tabla[tabla["medida"].isin([c for c, _ in MEDIDAS_COMPARADAS])].set_index("medida")
    globales = globales.loc[[c for c, _ in MEDIDAS_COMPARADAS]]
    globales.index = [nombre for _, nombre in MEDIDAS_COMPARADAS]
    categorias = tabla[tabla["seccion"] == "categoria"].sort_values("casos", ascending=True)
    categorias.index = [f"{c.replace('_', ' ')} (n={n})" for c, n in zip(categorias["medida"], categorias["casos"])]

    fig, ejes = plt.subplots(1, 2, figsize=(11, 5.2), dpi=150,
                             gridspec_kw={"width_ratios": [1, 1.15], "wspace": 0.55})
    alto = 0.36
    for ax, datos, subtitulo in [(ejes[0], globales.iloc[::-1], "Medidas globales"),
                                 (ejes[1], categorias, "Aciertos exactos por categoría")]:
        y = range(len(datos))
        for desplazamiento, columna, color, etiqueta in [(alto / 2 + 0.01, "linea_base", gris, "Línea base (12.2)"),
                                                          (-alto / 2 - 0.01, "actual", azul, "Fase 12")]:
            valores = datos[columna].to_numpy() * 100
            ax.barh([i + desplazamiento for i in y], valores, height=alto, color=color, label=etiqueta)
            for i, v in zip(y, valores):
                ax.text(v + 1.5, i + desplazamiento, f"{v:.0f} %", va="center", fontsize=7.5, color=tinta_suave)
        ax.set_yticks(list(y), datos.index, fontsize=8.5, color=tinta)
        ax.set_xlim(0, 112)
        ax.set_xticks([0, 25, 50, 75, 100], ["0", "25", "50", "75", "100 %"], fontsize=8, color=tinta_suave)
        ax.grid(axis="x", color="#e6e6e6", linewidth=0.8)
        ax.set_axisbelow(True)
        ax.tick_params(length=0)
        for lado in ax.spines.values():
            lado.set_visible(False)
        ax.set_title(subtitulo, loc="left", fontsize=10, color=tinta)
    ejes[0].text(0, -0.13, "En falsos negativos y dudosos, menos es mejor.", transform=ejes[0].transAxes,
                 fontsize=8, color=tinta_suave)
    ejes[0].legend(loc="upper left", bbox_to_anchor=(0, 1.16), ncol=2, frameon=False, fontsize=8.5)
    fig.suptitle(titulo, x=0.02, ha="left", fontsize=11.5, color=tinta, y=1.02)
    fig.savefig(ruta, facecolor="white", bbox_inches="tight")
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

    ruta_base = CARPETA_REPORTES / "bateria_linea_base.csv"
    if not args.linea_base and ruta_base.exists():
        tabla = comparar(pd.read_csv(ruta_base, keep_default_na=False), resultados)
        tabla.to_csv(CARPETA_REPORTES / "bateria_comparacion.csv", index=False)
        guardar_figura_comparacion(tabla, CARPETA_REPORTES / "figures" / "bateria_comparacion.png",
                                   f"Batería local ({m['casos']} correos): antes y después de la Fase 12")
        print("\nComparación con la línea base")
        print(tabla.to_string(index=False))
        print("Guardado: reports/bateria_comparacion.csv y reports/figures/bateria_comparacion.png")


if __name__ == "__main__":
    main()
