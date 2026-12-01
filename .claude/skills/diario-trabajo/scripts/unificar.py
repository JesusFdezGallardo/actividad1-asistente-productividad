#!/usr/bin/env python3
"""Unifica la actividad de los días de trabajo para la daily.

Lee los JSON de cada fuente (GitHub, Gmail, Rally), se queda con lo ocurrido desde
el último día laborable hasta ayer, normaliza cada hecho en una "actividad" con
clave única y construye el guion de la daily (una viñeta por rama de GitHub).

Uso:
    python unificar.py --today 2026-10-05 --github github.json \
        --rally data/mock-rally-completadas.json --gmail correos.json \
        --dominios empresa.com --existentes existentes.json --notas notas.json
    python unificar.py --clave-nota "pedí las claves a seguridad" [--today 2026-10-05]

Solo usa la librería estándar de Python.
"""

import argparse
import hashlib
import json
import re
import sys
from datetime import date, datetime, timedelta

MAX_VINETAS = 6
MAX_TITULOS = 3
RAMAS_PRINCIPALES = {"main", "master"}
FUENTE_GITHUB = "Github"  # tal cual está la opción de Fuente en la base de Notion
PATRON_TAREA = re.compile(r"(?<![A-Za-z0-9])(US|TA|DE|F)\d+(?![0-9])", re.IGNORECASE)


# --- Utilidades ---------------------------------------------------------------

def ultimo_laborable(hoy: date) -> date:
    """El último día de lunes a viernes anterior a `hoy` (sin festivos)."""
    dia = hoy - timedelta(days=1)
    while dia.weekday() >= 5:
        dia -= timedelta(days=1)
    return dia


def rango_objetivo(hoy: date) -> tuple[date, date]:
    """Del último día laborable hasta ayer (un lunes: de viernes a domingo)."""
    return ultimo_laborable(hoy), hoy - timedelta(days=1)


def fecha_local(marca: str | None) -> date | None:
    """Fecha local de una marca ISO 8601 ('2026-10-02T10:05:00+02:00', '...Z')."""
    if not marca:
        return None
    momento = datetime.fromisoformat(marca)
    if momento.tzinfo is not None:
        momento = momento.astimezone()
    return momento.date()


def en_rango(marca: str | None, desde: date, hasta: date) -> date | None:
    """La fecha local de `marca` si cae en [desde, hasta]; si no, None."""
    dia = fecha_local(marca)
    return dia if dia and desde <= dia <= hasta else None


def extraer_tarea(*textos: str | None) -> str | None:
    """Primer ID de Rally (US, TA, DE, F + dígitos) en los textos, en mayúsculas."""
    for texto in textos:
        if texto:
            encontrado = PATRON_TAREA.search(texto)
            if encontrado:
                return encontrado.group(0).upper()
    return None


def clave_nota(texto: str, dia: date) -> str:
    normalizado = " ".join(texto.lower().split())
    resumen = hashlib.sha256(normalizado.encode("utf-8")).hexdigest()[:12]
    return f"nota:{dia.isoformat()}:{resumen}"


def actividad(dia, tipo, fuente, descripcion, enlace, tarea, clave, **internos) -> dict:
    """Actividad normalizada. Los campos `internos` solo sirven para el guion."""
    return {"fecha": dia.isoformat(), "tipo": tipo, "fuente": fuente,
            "descripcion": descripcion, "enlace": enlace, "tarea": tarea,
            "clave": clave, **internos}


# --- Fuentes ------------------------------------------------------------------

ERRORES_DE_FORMATO = (KeyError, TypeError, ValueError, AttributeError)


def por_registro(registros, fuente: str, campo_id: str, avisos: list[str] | None, procesar):
    """Aplica `procesar` a cada registro. Uno con formato inesperado se salta con un aviso
    (si no se pasa `avisos`, el error se propaga)."""
    for registro in registros:
        try:
            procesar(registro)
        except ERRORES_DE_FORMATO as error:
            if avisos is None:
                raise
            ident = registro.get(campo_id) if isinstance(registro, dict) else None
            avisos.append(f"{fuente}: se ignora el registro {ident} ({error!r})")


def desde_github(datos: dict, desde: date, hasta: date,
                 avisos: list[str] | None = None) -> list[dict]:
    """Un commit subido en el rango = una actividad; su tarea es la rama. Si el mismo commit
    está en varias ramas, se queda en la que no es la principal del repo."""
    declaradas = datos.get("ramas_principales") or {}
    por_clave: dict[str, dict] = {}

    def es_principal(repo, rama):
        return rama == declaradas[repo] if repo in declaradas else rama in RAMAS_PRINCIPALES

    def commit(c):
        dia = en_rango(c.get("fecha"), desde, hasta)
        if not dia:
            return
        sha, repo, rama = c["sha"], c["repo"], c["rama"]
        clave = f"github-commit:{repo}@{sha}"
        previa = por_clave.get(clave)
        if previa and not (es_principal(repo, previa["rama"]) and not es_principal(repo, rama)):
            return
        por_clave[clave] = actividad(
            dia, "Commit", FUENTE_GITHUB, f"Commit {sha[:7]} en {repo} ({rama}): {c['titulo']}",
            c.get("url"), rama, clave,
            repo=repo, rama=rama, titulo=c["titulo"], rally=extraer_tarea(rama))

    por_registro(datos["commits"], "GitHub", "sha", avisos, commit)
    return list(por_clave.values())


def desde_rally(datos: dict, desde: date, hasta: date, avisos: list[str] | None = None,
                ya_cerradas=()) -> list[dict]:
    """Tareas Completed del usuario con última modificación en el rango. Se omiten las de
    `ya_cerradas` (anotadas como cerradas otro día; editarlas cambia LastUpdateDate)."""
    usuario = (datos.get("CurrentUser") or {}).get("_refObjectName")
    ya_cerradas = set(ya_cerradas)
    actividades = []

    def tarea(t):
        dueno = (t.get("Owner") or {}).get("_refObjectName")
        if t.get("State") != "Completed" or (usuario and dueno != usuario):
            return
        dia = en_rango(t.get("LastUpdateDate"), desde, hasta)
        if not dia:
            return
        ident = t["FormattedID"]
        if ident in ya_cerradas:
            return
        actividades.append(actividad(
            dia, "Tarea", "Rally", f"Cerré {ident}: {t['Name']}", None, ident,
            f"rally:{ident}:completed"))

    por_registro(datos["QueryResult"]["Results"], "Rally", "FormattedID", avisos, tarea)
    return actividades


def es_de_trabajo(dominio: str | None, dominios: list[str]) -> bool:
    dominio = (dominio or "").lower().strip()
    return any(dominio == d or dominio.endswith("." + d) for d in dominios)


def desde_gmail(datos: dict, desde: date, hasta: date, dominios: list[str], incluir: set[str],
                avisos: list[str] | None = None) -> tuple[list[dict], list[dict]]:
    """Devuelve (actividades, correos_sin_filtrar). Nunca copia direcciones ni cuerpos."""
    actividades, sin_filtrar = [], []

    def correo(c):
        dia = en_rango(c.get("fecha"), desde, hasta)
        if not dia:
            return
        ident, asunto = c["messageId"], c.get("asunto") or "(sin asunto)"
        dominio = c.get("destinatario_dominio") or ""
        nombre = c.get("destinatario_nombre") or ""
        if not nombre or "@" in nombre:  # sin nombre visible Gmail muestra la dirección
            nombre = f"equipo de {dominio}"
        if dominios:
            incluido = es_de_trabajo(dominio, dominios)
        else:
            incluido = ident in incluir
            if not incluir:
                sin_filtrar.append({"messageId": ident, "destinatario_nombre": nombre,
                                    "asunto": asunto})
        if incluido:
            actividades.append(actividad(
                dia, "Correo", "Gmail", f"Escribí a {nombre}: {asunto}",
                f"https://mail.google.com/mail/u/0/#all/{ident}", None, f"gmail:{ident}",
                destinatario=nombre, asunto=asunto))

    por_registro(datos["correos"], "Gmail", "messageId", avisos, correo)
    return actividades, sin_filtrar


# --- Guion --------------------------------------------------------------------

def contar_commits(n: int) -> str:
    return "1 commit" if n == 1 else f"{n} commits"


def resumen_rama(nombre: str, commits: list[dict]) -> str:
    titulos = [c["titulo"] for c in sorted(commits, key=lambda c: c["fecha"])]
    if len(titulos) > MAX_TITULOS:
        titulos = titulos[:MAX_TITULOS] + ["…"]
    return f"{nombre}: {contar_commits(len(commits))} — {'; '.join(titulos)}"


def construir_guion(actividades: list[dict], notas: list[str]) -> list[str]:
    """Tareas de Rally cerradas, una viñeta por rama, correos y notas. Solo se recortan
    correos y notas para no pasar de MAX_VINETAS; las tareas y las ramas siempre salen."""
    ramas: dict[str, list[dict]] = {}
    for a in actividades:
        if a["fuente"] == FUENTE_GITHUB:
            ramas.setdefault(f"{a['repo']} · {a['rama']}", []).append(a)

    tareas, unidas = [], set()
    for cerrada in (a for a in actividades if a["tipo"] == "Tarea"):
        suyas = [n for n, commits in ramas.items() if commits[0]["rally"] == cerrada["tarea"]]
        unidas.update(suyas)
        refs = [f"{n}: {contar_commits(len(ramas[n]))}" for n in suyas]
        tareas.append(cerrada["descripcion"] + (f" ({', '.join(refs)})" if refs else ""))
    codigo = [resumen_rama(n, ramas[n]) for n in sorted(ramas) if n not in unidas]

    por_destinatario: dict[str, list[str]] = {}
    for a in actividades:
        if a["tipo"] == "Correo":
            por_destinatario.setdefault(a["destinatario"], []).append(a["asunto"])
    correos = [f"Escribí a {d}: {'; '.join(asuntos)}" for d, asuntos in por_destinatario.items()]

    notas = list(notas)
    fijas = tareas + codigo
    total = lambda: len(fijas) + len(correos) + len(notas)
    if total() > MAX_VINETAS and len(correos) > 1:
        correos = [f"Escribí {len(correos)} correos (a {', '.join(por_destinatario)})"]

    exceso = total() - MAX_VINETAS
    if exceso > 0:
        exceso += 1  # hueco para la viñeta "…y N más"
        quitadas = 0
        for grupo in (correos, notas):
            while grupo and quitadas < exceso:
                grupo.pop()
                quitadas += 1
        return fijas + correos + notas + [f"…y {quitadas} más (ver Notion)"]
    return fijas + correos + notas


# --- Entrada / salida ---------------------------------------------------------

def cargar(ruta: str | None):
    if not ruta:
        return None
    with open(ruta, encoding="utf-8") as f:
        return json.load(f)


def unificar(hoy: date, github=None, rally=None, gmail=None, dominios=(),
             incluir=(), existentes=(), notas=(), ya_cerradas=()) -> dict:
    desde, hasta = rango_objetivo(hoy)
    dominios = [d.lower().strip() for d in dominios if d.strip()]
    actividades, avisos, sin_filtrar = [], [], []
    fuentes = (("GitHub", github, lambda d: desde_github(d, desde, hasta, avisos)),
               ("Rally", rally, lambda d: desde_rally(d, desde, hasta, avisos, ya_cerradas)),
               ("Gmail", gmail,
                lambda d: desde_gmail(d, desde, hasta, dominios, set(incluir), avisos)))
    for nombre, datos, leer in fuentes:
        if datos is None:
            continue
        try:
            resultado = leer(datos)
        except ERRORES_DE_FORMATO as error:
            avisos.append(f"{nombre}: formato inesperado ({error!r}); se ignora")
            continue
        if nombre == "Gmail":
            resultado, sin_filtrar = resultado
        actividades.extend(resultado)

    vistas, unicas = set(), []
    for a in actividades:  # el mismo hecho puede llegar dos veces (p. ej. en dos hilos)
        if a["clave"] not in vistas:
            vistas.add(a["clave"])
            unicas.append(a)
    actividades = unicas
    existentes = set(existentes)
    for a in actividades:
        a["nueva"] = a["clave"] not in existentes
    return {"desde": desde.isoformat(), "hasta": hasta.isoformat(), "avisos": avisos,
            "actividades": actividades, "guion": construir_guion(actividades, notas),
            "correos_sin_filtrar": sin_filtrar}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--today", type=date.fromisoformat, default=date.today())
    parser.add_argument("--github")
    parser.add_argument("--rally")
    parser.add_argument("--gmail")
    parser.add_argument("--dominios", default="", help="separados por comas")
    parser.add_argument("--incluir-correos", default="", help="messageId separados por comas")
    parser.add_argument("--existentes", help="JSON: lista de claves ya en Notion")
    parser.add_argument("--notas", help="JSON: lista de textos de notas del rango")
    parser.add_argument("--ya-cerradas",
                        help="JSON: IDs de Rally ya anotados como cerrados antes del rango")
    parser.add_argument("--clave-nota", help="imprime la clave de una nota de hoy y sale")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    if args.clave_nota is not None:
        print(clave_nota(args.clave_nota, args.today))
        return 0

    avisos = []
    datos = {}
    for nombre in ("github", "rally", "gmail", "existentes", "notas", "ya_cerradas"):
        try:
            datos[nombre] = cargar(getattr(args, nombre))
        except (OSError, json.JSONDecodeError) as error:
            avisos.append(f"{nombre}: no se pudo leer ({error}); se ignora")
            datos[nombre] = None

    resultado = unificar(
        args.today, datos["github"], datos["rally"], datos["gmail"],
        dominios=args.dominios.split(","),
        incluir=[i for i in args.incluir_correos.split(",") if i],
        existentes=datos["existentes"] or [], notas=datos["notas"] or [],
        ya_cerradas=datos["ya_cerradas"] or [])
    resultado["avisos"] = avisos + resultado["avisos"]
    print(json.dumps(resultado, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
