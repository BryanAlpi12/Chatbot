"""Pruebas del registro de consultas: privacidad, retroalimentación y resumen."""

import pandas as pd
import pytest

from src.clasificador import analizar_correo
from src.monitoreo import (ACERTO, SE_EQUIVOCO, cargar_registro, consultas_por_dia, huella,
                           registrar_consulta, registrar_retroalimentacion, resumen)

CORREOS = [
    "Estimado cliente, su cuenta del BCR será bloqueada. Ingrese a http://bcr-seguro.xyz y confirme su clave.",
    "Hola Laura, te envío la presentación del avance del proyecto para que la revises antes del jueves.",
    "Your PayPal account has been limited. Verify your identity at http://paypal-check.top within 24 hours.",
    "Estimados estudiantes, les recuerdo que el próximo lunes se cierra el foro de discusión en la plataforma.",
    "Felicidades, ganó un premio de $5.000. Haga clic aquí y envíe sus datos bancarios para reclamarlo.",
]


@pytest.fixture
def registro(tmp_path):
    """Registra los 5 correos en un CSV temporal (no toca logs/ del proyecto)."""
    ruta = tmp_path / "consultas.csv"
    ids = [registrar_consulta(t, analizar_correo(t), "sesion-prueba", 12.5, "v-test", ruta=ruta) for t in CORREOS]
    return ruta, ids


def test_cinco_consultas_dan_cinco_filas(registro):
    ruta, _ = registro
    df = cargar_registro(ruta)
    assert len(df) == 5
    assert set(df["veredicto"]) <= {"phishing", "dudoso", "legitimo"}


def test_no_se_guarda_el_texto_de_los_correos(registro):
    ruta, _ = registro
    contenido = ruta.read_text(encoding="utf-8").lower()
    for texto in CORREOS:
        # ni el texto completo ni fragmentos reconocibles
        assert texto.lower() not in contenido
        for fragmento in ["bcr-seguro", "laura", "paypal", "foro de discusión", "datos bancarios"]:
            assert fragmento not in contenido


def test_se_guarda_la_huella_sha256(registro):
    ruta, _ = registro
    df = cargar_registro(ruta)
    assert list(df["hash_sha256"]) == [huella(t) for t in CORREOS]
    assert all(len(h) == 64 for h in df["hash_sha256"])


def test_retroalimentacion_actualiza_la_fila_correcta(registro):
    ruta, ids = registro
    assert registrar_retroalimentacion(ids[0], ACERTO, ruta=ruta)
    assert registrar_retroalimentacion(ids[2], SE_EQUIVOCO, ruta=ruta)
    df = cargar_registro(ruta).set_index("id_consulta")
    assert df.loc[ids[0], "retroalimentacion"] == ACERTO
    assert df.loc[ids[2], "retroalimentacion"] == SE_EQUIVOCO
    assert df.loc[ids[1], "retroalimentacion"] == ""


def test_retroalimentacion_invalida_o_inexistente(registro):
    ruta, _ = registro
    assert not registrar_retroalimentacion("no-existe", ACERTO, ruta=ruta)
    with pytest.raises(ValueError):
        registrar_retroalimentacion("x", "tal vez", ruta=ruta)


def test_resumen_y_grafico(registro):
    ruta, ids = registro
    registrar_retroalimentacion(ids[0], ACERTO, ruta=ruta)
    registrar_retroalimentacion(ids[1], SE_EQUIVOCO, ruta=ruta)
    r = resumen(cargar_registro(ruta))
    assert r["total"] == 5 and r["sesiones"] == 1
    assert r["pct_phishing"] + r["pct_dudoso"] + r["pct_legitimo"] == pytest.approx(1.0)
    assert r["tiempo_promedio_ms"] == pytest.approx(12.5)
    assert r["con_retroalimentacion"] == 2 and r["tasa_acierto"] == pytest.approx(0.5)
    assert consultas_por_dia(cargar_registro(ruta)).to_numpy().sum() == 5


def test_registro_vacio_no_rompe(tmp_path):
    df = cargar_registro(tmp_path / "no_existe.csv")
    assert df.empty
    assert resumen(df)["total"] == 0 and resumen(df)["tasa_acierto"] is None


def test_crea_la_carpeta_logs_si_no_existe(tmp_path):
    ruta = tmp_path / "logs_nuevos" / "consultas.csv"          # como en la nube: la carpeta no existe
    assert registrar_consulta(CORREOS[0], analizar_correo(CORREOS[0]), "s", 1.0, "v", ruta=ruta)
    assert len(cargar_registro(ruta)) == 1


def test_si_no_puede_escribir_no_rompe(tmp_path):
    # Un archivo donde debería ir la carpeta: imposible crear logs/ (simula un disco de solo lectura)
    (tmp_path / "logs").write_text("no soy una carpeta")
    ruta = tmp_path / "logs" / "consultas.csv"
    assert registrar_consulta(CORREOS[0], analizar_correo(CORREOS[0]), "s", 1.0, "v", ruta=ruta) is None
    assert not registrar_retroalimentacion("x", ACERTO, ruta=ruta)
    assert cargar_registro(ruta).empty
