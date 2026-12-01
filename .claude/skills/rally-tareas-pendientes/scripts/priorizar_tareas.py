#!/usr/bin/env python3
"""Prioriza las tareas pendientes de Rally según su fecha tope de entrega.

Lee un JSON con la forma de la respuesta de Rally (QueryResult.Results con
objetos Task) y devuelve un JSON con las tareas pendientes del usuario
agrupadas por prioridad.

Uso:
    python3 priorizar_tareas.py                       # usa data/mock-rally-tasks.json
    python3 priorizar_tareas.py --file otro.json
    python3 priorizar_tareas.py --today 2026-10-05     # fija la fecha de referencia
    python3 priorizar_tareas.py --owner "Jesús F."     # usuario a filtrar
    cat respuesta.json | python3 priorizar_tareas.py --file -

Solo usa la librería estándar de Python.
"""

import argparse
import json
import sys
from datetime import date
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
MOCK_FILE = SKILL_DIR / "data" / "mock-rally-tasks.json"

# Orden de prioridad (de más a menos urgente)
PRIORIDADES = [
    ("vencida", "🔴 Vencida"),
    ("urgente", "🟠 Urgente (hoy o en 2 días)"),
    ("esta_semana", "🟡 Próximos 7 días"),
    ("mas_adelante", "🟢 Más adelante"),
    ("sin_fecha", "⚪ Sin fecha"),
]


def cargar(ruta: str) -> dict:
    if ruta == "-":
        return json.load(sys.stdin)
    with open(ruta, encoding="utf-8") as f:
        return json.load(f)


def nombre(obj) -> str | None:
    return obj.get("_refObjectName") if isinstance(obj, dict) else None


def fecha_tope(tarea: dict) -> tuple[date | None, str | None]:
    """Devuelve (fecha, origen). Usa DueDate y, si falta, el fin de la iteración."""
    if tarea.get("DueDate"):
        return date.fromisoformat(tarea["DueDate"][:10]), "DueDate"
    iteracion = tarea.get("Iteration") or {}
    if iteracion.get("EndDate"):
        return date.fromisoformat(iteracion["EndDate"][:10]), "fin de iteración"
    return None, None


def clasificar(dias: int | None) -> str:
    if dias is None:
        return "sin_fecha"
    if dias < 0:
        return "vencida"
    if dias <= 2:
        return "urgente"
    if dias <= 7:
        return "esta_semana"
    return "mas_adelante"


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--file", default=str(MOCK_FILE), help="JSON de Rally ('-' para stdin)")
    p.add_argument("--today", help="Fecha de referencia YYYY-MM-DD (por defecto, hoy)")
    p.add_argument("--owner", help="Propietario a filtrar (por defecto, CurrentUser del JSON)")
    args = p.parse_args()

    datos = cargar(args.file)
    hoy = date.fromisoformat(args.today) if args.today else date.today()
    owner = args.owner or nombre(datos.get("CurrentUser"))
    tareas = datos.get("QueryResult", {}).get("Results", [])

    grupos = {clave: [] for clave, _ in PRIORIDADES}
    for t in tareas:
        if owner and nombre(t.get("Owner")) != owner:
            continue
        if t.get("State") == "Completed":
            continue
        fecha, origen = fecha_tope(t)
        dias = (fecha - hoy).days if fecha else None
        grupos[clasificar(dias)].append({
            "id": t.get("FormattedID"),
            "nombre": t.get("Name"),
            "estado": t.get("State"),
            "bloqueada": bool(t.get("Blocked")),
            "motivo_bloqueo": t.get("BlockedReason"),
            "fecha_tope": fecha.isoformat() if fecha else None,
            "origen_fecha": origen,
            "dias_restantes": dias,
            "horas_pendientes": t.get("ToDo"),
            "historia": f'{(t.get("WorkProduct") or {}).get("FormattedID", "")} {nombre(t.get("WorkProduct")) or ""}'.strip(),
            "iteracion": nombre(t.get("Iteration")),
        })

    for lista in grupos.values():
        # Primero la fecha más cercana; a igualdad, las bloqueadas primero
        lista.sort(key=lambda x: (x["dias_restantes"] if x["dias_restantes"] is not None else 10**6,
                                  not x["bloqueada"]))

    pendientes = [t for lista in grupos.values() for t in lista]
    resultado = {
        "fecha_referencia": hoy.isoformat(),
        "usuario": owner,
        "resumen": {
            "total_pendientes": len(pendientes),
            "horas_pendientes": round(sum(t["horas_pendientes"] or 0 for t in pendientes), 1),
            "bloqueadas": sum(t["bloqueada"] for t in pendientes),
            **{clave: len(grupos[clave]) for clave, _ in PRIORIDADES},
        },
        "grupos": [
            {"prioridad": clave, "etiqueta": etiqueta, "tareas": grupos[clave]}
            for clave, etiqueta in PRIORIDADES if grupos[clave]
        ],
    }
    json.dump(resultado, sys.stdout, ensure_ascii=False, indent=2)
    print()


if __name__ == "__main__":
    main()
