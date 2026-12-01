"""Tests de unificar.py. Ejecutar: python test_unificar.py (solo librería estándar)."""

import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path

DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(DIR))
import unificar  # noqa: E402

DATA = DIR.parent / "data"
HOY = date(2026, 10, 5)      # lunes
DESDE = date(2026, 10, 2)    # viernes: último laborable
HASTA = date(2026, 10, 4)    # domingo: ayer


def mock(nombre):
    return json.loads((DATA / nombre).read_text(encoding="utf-8"))


def commit(sha, repo, rama, titulo, fecha):
    return {"sha": sha, "repo": repo, "rama": rama, "titulo": titulo, "fecha": fecha,
            "url": f"https://github.com/jesus/{repo}/commit/{sha}"}


GITHUB = {"usuario": "jesus", "commits": [
    commit("a1b2c3d4e5", "devmate-claude", "feature/TA1010-ci", "Añadir job de release",
           "2026-10-02T10:05:00+02:00"),
    commit("b2c3d4e5f6", "devmate-claude", "feature/TA1010-ci", "Corregir caché",
           "2026-10-03T11:00:00+02:00"),                                    # sábado
    commit("c3d4e5f6a7", "devmate-claude", "feature/github", "Fuente GitHub",
           "2026-10-04T18:00:00+02:00"),                                    # domingo
    commit("d4e5f6a7b8", "web-personal", "main", "Corregir CSS", "2026-10-02T20:00:00+02:00"),
    commit("e5f6a7b8c9", "devmate-claude", "feature/github", "Viejo",
           "2026-10-01T18:00:00+02:00"),                                    # antes del rango
    commit("c3d4e5f6a7", "devmate-claude", "main", "Fuente GitHub",
           "2026-10-04T18:00:00+02:00"),                                    # mismo commit en main
    commit("f6a7b8c9d0", "devmate-claude", "main", "De hoy", "2026-10-05T09:00:00+02:00"),
]}

GMAIL = {"correos": [
    {"messageId": "m1", "destinatario_nombre": "Equipo de Seguridad",
     "destinatario_dominio": "empresa.com", "asunto": "Solicitud de claves de preproducción",
     "fecha": "2026-10-02T09:30:00+02:00",
     "destinatario": "seguridad@empresa.com", "cuerpo": "Hola, necesito las claves..."},
    {"messageId": "m2", "destinatario_nombre": "Marta López",
     "destinatario_dominio": "Pagos.Empresa.com", "asunto": "Revisión del MR de pagos",
     "fecha": "2026-10-02T12:15:00+02:00"},
    {"messageId": "m3", "destinatario_nombre": "Mamá", "destinatario_dominio": "gmail.com",
     "asunto": "Cena del domingo", "fecha": "2026-10-02T20:00:00+02:00"},
    {"messageId": "m4", "destinatario_nombre": "Equipo de Seguridad",
     "destinatario_dominio": "empresa.com", "asunto": "Otro día",
     "fecha": "2026-10-01T09:00:00+02:00"},
]}


class TestUtilidades(unittest.TestCase):
    def test_ultimo_laborable(self):
        self.assertEqual(unificar.ultimo_laborable(date(2026, 10, 5)), date(2026, 10, 2))  # lun
        self.assertEqual(unificar.ultimo_laborable(date(2026, 10, 6)), date(2026, 10, 5))  # mar
        self.assertEqual(unificar.ultimo_laborable(date(2026, 10, 4)), date(2026, 10, 2))  # dom
        self.assertEqual(unificar.ultimo_laborable(date(2026, 10, 3)), date(2026, 10, 2))  # sáb

    def test_rango_objetivo(self):
        self.assertEqual(unificar.rango_objetivo(date(2026, 10, 5)), (DESDE, HASTA))  # lun
        self.assertEqual(unificar.rango_objetivo(date(2026, 10, 6)),
                         (date(2026, 10, 5), date(2026, 10, 5)))                     # mar
        self.assertEqual(unificar.rango_objetivo(date(2026, 10, 4)),
                         (date(2026, 10, 2), date(2026, 10, 3)))                     # dom

    def test_fecha_local(self):
        self.assertEqual(unificar.fecha_local("2026-10-02T10:05:00+02:00"), DESDE)
        self.assertEqual(unificar.fecha_local("2026-10-02T09:45:00.000Z"), DESDE)
        self.assertIsNone(unificar.fecha_local(None))

    def test_extraer_tarea(self):
        self.assertEqual(unificar.extraer_tarea("TA1010 corregir caché"), "TA1010")
        self.assertEqual(unificar.extraer_tarea("sin id", "feature/TA1010-ci"), "TA1010")
        self.assertEqual(unificar.extraer_tarea("fix/ta1001-iban"), "TA1001")
        self.assertEqual(unificar.extraer_tarea("feature/US2101_alta"), "US2101")
        self.assertEqual(unificar.extraer_tarea("DE12 y TA34"), "DE12")
        self.assertIsNone(unificar.extraer_tarea("Actualizar dependencias", "chore/deps"))
        self.assertIsNone(unificar.extraer_tarea("PREF123 no es una tarea"))
        self.assertIsNone(unificar.extraer_tarea(None, ""))

    def test_clave_nota(self):
        a = unificar.clave_nota("Pedí las claves  a Seguridad", HOY)
        b = unificar.clave_nota("pedí las claves a seguridad", HOY)
        self.assertEqual(a, b)
        self.assertRegex(a, r"^nota:2026-10-05:[0-9a-f]{12}$")
        self.assertNotEqual(a, unificar.clave_nota("pedí las claves a seguridad", DESDE))


class TestGitHub(unittest.TestCase):
    def test_commits_del_rango_sin_duplicados(self):
        acts = unificar.desde_github(GITHUB, DESDE, HASTA)
        self.assertEqual([a["clave"] for a in acts], [
            "github-commit:devmate-claude@a1b2c3d4e5", "github-commit:devmate-claude@b2c3d4e5f6",
            "github-commit:devmate-claude@c3d4e5f6a7", "github-commit:web-personal@d4e5f6a7b8"])
        self.assertEqual([a["fecha"] for a in acts],
                         ["2026-10-02", "2026-10-03", "2026-10-04", "2026-10-02"])

    def test_campos_de_la_fila(self):
        a = unificar.desde_github(GITHUB, DESDE, HASTA)[0]
        self.assertEqual(a["tipo"], "Commit")
        self.assertEqual(a["fuente"], "Github")
        self.assertEqual(a["tarea"], "feature/TA1010-ci")  # la tarea es la rama
        self.assertEqual(a["descripcion"],
                         "Commit a1b2c3d en devmate-claude (feature/TA1010-ci): "
                         "Añadir job de release")
        self.assertEqual(a["enlace"], "https://github.com/jesus/devmate-claude/commit/a1b2c3d4e5")

    def test_commit_en_varias_ramas_va_a_la_que_no_es_principal(self):
        datos = {"commits": [GITHUB["commits"][5], GITHUB["commits"][2]]}  # main primero
        acts = unificar.desde_github(datos, DESDE, HASTA)
        self.assertEqual([a["tarea"] for a in acts], ["feature/github"])

    def test_rama_principal_declarada(self):
        datos = {"ramas_principales": {"devmate-claude": "develop"}, "commits": [
            commit("abc1234", "devmate-claude", "develop", "x", "2026-10-02T10:00:00+02:00"),
            commit("abc1234", "devmate-claude", "main", "x", "2026-10-02T10:00:00+02:00")]}
        acts = unificar.desde_github(datos, DESDE, HASTA)
        self.assertEqual([a["tarea"] for a in acts], ["main"])

    def test_commit_sin_repo_no_tumba_github(self):
        datos = json.loads(json.dumps(GITHUB))
        del datos["commits"][0]["repo"]
        avisos = []
        acts = unificar.desde_github(datos, DESDE, HASTA, avisos)
        self.assertEqual(len(acts), 3)
        self.assertIn("a1b2c3d4e5", avisos[0])


class TestOtrasFuentes(unittest.TestCase):
    def test_rally_completadas_del_rango_y_del_usuario(self):
        acts = unificar.desde_rally(mock("mock-rally-completadas.json"), DESDE, HASTA)
        self.assertEqual([a["clave"] for a in acts],
                         ["rally:TA1010:completed", "rally:TA1012:completed"])
        self.assertEqual(acts[0]["descripcion"],
                         "Cerré TA1010: Configurar pipeline de CI para la rama release")

    def test_gmail_filtra_por_dominio_y_subdominio(self):
        acts, sin_filtrar = unificar.desde_gmail(GMAIL, DESDE, HASTA, ["empresa.com"], set())
        self.assertEqual([a["clave"] for a in acts], ["gmail:m1", "gmail:m2"])
        self.assertEqual(sin_filtrar, [])
        self.assertEqual(acts[0]["descripcion"],
                         "Escribí a Equipo de Seguridad: Solicitud de claves de preproducción")

    def test_gmail_varios_dias_con_su_fecha(self):
        datos = {"correos": [dict(GMAIL["correos"][0], messageId="m5",
                                  fecha="2026-10-03T10:00:00+02:00")]}
        acts, _ = unificar.desde_gmail(datos, DESDE, HASTA, ["empresa.com"], set())
        self.assertEqual(acts[0]["fecha"], "2026-10-03")

    def test_gmail_nunca_guarda_direcciones_ni_cuerpo(self):
        acts, _ = unificar.desde_gmail(GMAIL, DESDE, HASTA, ["empresa.com"], set())
        volcado = json.dumps(acts, ensure_ascii=False)
        self.assertNotIn("seguridad@empresa.com", volcado)
        self.assertNotIn("necesito las claves", volcado)
        self.assertNotIn("cuerpo", volcado)

    def test_gmail_sin_nombre_usa_dominio(self):
        datos = {"correos": [{"messageId": "m9", "destinatario_dominio": "empresa.com",
                              "asunto": "Hola", "fecha": "2026-10-02T09:00:00+02:00"}]}
        acts, _ = unificar.desde_gmail(datos, DESDE, HASTA, ["empresa.com"], set())
        self.assertEqual(acts[0]["descripcion"], "Escribí a equipo de empresa.com: Hola")

    def test_gmail_sin_dominios_pide_eleccion_y_luego_incluye(self):
        acts, sin_filtrar = unificar.desde_gmail(GMAIL, DESDE, HASTA, [], set())
        self.assertEqual(acts, [])
        self.assertEqual([c["messageId"] for c in sin_filtrar], ["m1", "m2", "m3"])
        acts, sin_filtrar = unificar.desde_gmail(GMAIL, DESDE, HASTA, [], {"m3"})
        self.assertEqual([a["clave"] for a in acts], ["gmail:m3"])
        self.assertEqual(sin_filtrar, [])

    def test_nombre_con_arroba_usa_dominio(self):
        datos = {"correos": [{"messageId": "m9", "destinatario_nombre": "ana@cliente.es",
                              "destinatario_dominio": "cliente.es", "asunto": "Hola",
                              "fecha": "2026-10-02T09:00:00+02:00"}]}
        acts, _ = unificar.desde_gmail(datos, DESDE, HASTA, ["cliente.es"], set())
        self.assertEqual(acts[0]["descripcion"], "Escribí a equipo de cliente.es: Hola")
        self.assertNotIn("@", json.dumps(acts))


class TestGuion(unittest.TestCase):
    def resultado(self, **extra):
        return unificar.unificar(HOY, GITHUB, mock("mock-rally-completadas.json"), GMAIL,
                                 dominios=["empresa.com"], **extra)

    def test_caso_completo(self):
        r = self.resultado()
        self.assertEqual((r["desde"], r["hasta"]), ("2026-10-02", "2026-10-04"))
        self.assertEqual(r["avisos"], [])
        self.assertEqual(r["guion"], [
            "Cerré TA1010: Configurar pipeline de CI para la rama release "
            "(devmate-claude · feature/TA1010-ci: 2 commits)",
            "Cerré TA1012: Revisar alertas de Sonar en ms-pagos",
            "devmate-claude · feature/github: 1 commit — Fuente GitHub",
            "web-personal · main: 1 commit — Corregir CSS",
            "Escribí a Equipo de Seguridad: Solicitud de claves de preproducción",
            "Escribí a Marta López: Revisión del MR de pagos",
        ])
        self.assertEqual(len(r["actividades"]), 8)
        self.assertTrue(all(a["nueva"] for a in r["actividades"]))

    def test_una_vineta_por_rama_con_sus_commits(self):
        r = unificar.unificar(HOY, GITHUB)
        self.assertEqual(r["guion"], [
            "devmate-claude · feature/TA1010-ci: 2 commits — Añadir job de release; "
            "Corregir caché",
            "devmate-claude · feature/github: 1 commit — Fuente GitHub",
            "web-personal · main: 1 commit — Corregir CSS",
        ])

    def test_mas_de_tres_commits_se_abrevian(self):
        datos = {"commits": [commit(f"s{i}", "r", "rama", f"c{i}", "2026-10-02T10:00:00+02:00")
                             for i in range(5)]}
        r = unificar.unificar(HOY, datos)
        self.assertEqual(r["guion"], ["r · rama: 5 commits — c0; c1; c2; …"])

    def test_claves_estables_y_existentes(self):
        primera = self.resultado()
        claves = [a["clave"] for a in primera["actividades"]]
        segunda = self.resultado(existentes=claves)
        self.assertEqual(claves, [a["clave"] for a in segunda["actividades"]])
        self.assertFalse(any(a["nueva"] for a in segunda["actividades"]))

    def test_con_notas_agrupa_correos(self):
        r = self.resultado(notas=["Llamada con el equipo de seguridad"])
        self.assertEqual(len(r["guion"]), 6)
        self.assertIn("Escribí 2 correos (a Equipo de Seguridad, Marta López)", r["guion"])
        self.assertEqual(r["guion"][-1], "Llamada con el equipo de seguridad")

    def test_limite_recorta_notas_y_correos(self):
        r = self.resultado(notas=[f"Nota {i}" for i in range(10)])
        self.assertEqual(len(r["guion"]), 6)
        self.assertTrue(r["guion"][-1].startswith("…y "))
        self.assertTrue(r["guion"][0].startswith("Cerré TA1010"))

    def test_las_ramas_nunca_se_recortan(self):
        datos = {"commits": [commit(f"s{i}", "r", f"rama{i}", "x", "2026-10-02T10:00:00+02:00")
                             for i in range(8)]}
        r = unificar.unificar(HOY, datos, gmail=GMAIL, dominios=["empresa.com"],
                              notas=["Nota"])
        self.assertEqual(len([v for v in r["guion"] if v.startswith("r · rama")]), 8)
        self.assertEqual(r["guion"][-1], "…y 2 más (ver Notion)")

    def test_rango_sin_actividad(self):
        r = unificar.unificar(date(2026, 10, 20), GITHUB)
        self.assertEqual(r["actividades"], [])
        self.assertEqual(r["guion"], [])

    def test_fuente_con_formato_inesperado(self):
        r = unificar.unificar(HOY, {"otra": "cosa"}, mock("mock-rally-completadas.json"))
        self.assertEqual(len(r["avisos"]), 1)
        self.assertTrue(r["avisos"][0].startswith("GitHub: formato inesperado"))
        self.assertEqual(len(r["actividades"]), 2)

    def test_clave_duplicada_no_se_repite(self):
        gmail = {"correos": [GMAIL["correos"][0], dict(GMAIL["correos"][0])]}
        r = unificar.unificar(HOY, gmail=gmail, dominios=["empresa.com"])
        self.assertEqual([a["clave"] for a in r["actividades"]], ["gmail:m1"])

    def test_un_registro_malo_no_tumba_la_fuente(self):
        malo = {"messageId": "m-malo", "destinatario_nombre": "X",
                "destinatario_dominio": "empresa.com", "asunto": "Fecha RFC",
                "fecha": "Fri, 2 Oct 2026 10:00:00 +0200"}
        gmail = {"correos": [malo, GMAIL["correos"][0]]}
        r = unificar.unificar(HOY, gmail=gmail, dominios=["empresa.com"])
        self.assertEqual([a["clave"] for a in r["actividades"]], ["gmail:m1"])
        self.assertEqual(len(r["avisos"]), 1)
        self.assertIn("m-malo", r["avisos"][0])

    def test_tarea_ya_cerrada_otro_dia_no_se_repite(self):
        r = unificar.unificar(HOY, GITHUB, mock("mock-rally-completadas.json"),
                              ya_cerradas=["TA1010"])
        self.assertNotIn("rally:TA1010:completed", [a["clave"] for a in r["actividades"]])
        self.assertFalse(any(v.startswith("Cerré TA1010") for v in r["guion"]))
        self.assertIn("devmate-claude · feature/TA1010-ci: 2 commits — Añadir job de release; "
                      "Corregir caché", r["guion"])


class TestCLI(unittest.TestCase):
    def ejecutar(self, *args):
        salida = io.StringIO()
        with redirect_stdout(salida):
            unificar.main(list(args))
        return salida.getvalue()

    def test_clave_nota(self):
        salida = self.ejecutar("--clave-nota", "Pedí las claves", "--today", "2026-10-05")
        self.assertEqual(salida.strip(), unificar.clave_nota("pedí las claves", HOY))

    def test_fichero_inexistente_es_aviso(self):
        r = json.loads(self.ejecutar("--today", "2026-10-05", "--github", "no-existe.json",
                                     "--rally", str(DATA / "mock-rally-completadas.json")))
        self.assertTrue(r["avisos"][0].startswith("github: no se pudo leer"))
        self.assertEqual(len(r["actividades"]), 2)

    def test_cli_github_y_ya_cerradas(self):
        rutas = {"gh": DIR / "_github_test.json", "yc": DIR / "_ya_cerradas_test.json"}
        rutas["gh"].write_text(json.dumps(GITHUB), encoding="utf-8")
        rutas["yc"].write_text('["TA1012"]', encoding="utf-8")
        try:
            r = json.loads(self.ejecutar(
                "--today", "2026-10-05", "--github", str(rutas["gh"]),
                "--rally", str(DATA / "mock-rally-completadas.json"),
                "--ya-cerradas", str(rutas["yc"])))
        finally:
            for ruta in rutas.values():
                ruta.unlink()
        claves = [a["clave"] for a in r["actividades"]]
        self.assertEqual(len(claves), 5)
        self.assertNotIn("rally:TA1012:completed", claves)


if __name__ == "__main__":
    unittest.main()
