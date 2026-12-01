---
name: rally-tareas-pendientes
description: Revisa las tareas pendientes del usuario en Rally y devuelve un breve resumen priorizado según la fecha tope de entrega. Úsala cuando el usuario pida revisar, resumir o priorizar sus tareas de Rally ("¿qué tengo pendiente?", "mis tareas de Rally", "qué entrego primero"). Funciona en modo mock con datos ficticios o con el MCP real de Rally.
---

# Tareas pendientes de Rally priorizadas por fecha de entrega

Objetivo: dar al usuario un resumen corto y accionable de **sus** tareas no completadas, ordenadas por urgencia según la fecha tope.

## 1. Obtener las tareas

Elige el modo:

- **Modo mock (por defecto).** Si no hay herramientas del MCP de Rally disponibles, o el usuario pide usar datos de prueba, usa `data/mock-rally-tasks.json`. Los datos son ficticios y sus fechas están pensadas para el **5 de octubre de 2026**, así que en este modo ejecuta el script con `--today 2026-10-05` salvo que el usuario indique otra fecha. Avisa en una línea de que el resumen usa datos de prueba.
- **Modo real.** Si hay herramientas del MCP de Rally (servidor `rally`, URL `https://mcp-eu.rallydev.com/mcp` en EMEA), úsalas para:
  1. Identificar al usuario actual (por ejemplo, la herramienta equivalente a `get-current-rally-user`).
  2. Consultar sus Tasks con `State != Completed` en el workspace por defecto.
  3. Guardar la respuesta en un JSON temporal con la misma forma que el mock: `CurrentUser._refObjectName` y `QueryResult.Results[]` con los campos `FormattedID`, `Name`, `State`, `Blocked`, `BlockedReason`, `ToDo`, `DueDate`, `Owner`, `WorkProduct`, `Iteration`.
  Las herramientas exactas del MCP pueden cambiar: consulta sus descripciones antes de llamarlas. Solo lectura: esta skill nunca modifica nada en Rally.

## 2. Priorizar

Ejecuta el script (solo librería estándar de Python):

```bash
python3 scripts/priorizar_tareas.py --today 2026-10-05              # modo mock
python3 scripts/priorizar_tareas.py --file /ruta/tareas_reales.json # modo real (fecha de hoy)
```

El script filtra las tareas del usuario actual que no estén completadas y las agrupa así:

| Prioridad | Regla |
|---|---|
| 🔴 Vencida | La fecha tope ya pasó |
| 🟠 Urgente | Vence hoy o en los próximos 2 días |
| 🟡 Próximos 7 días | Vence en 3 a 7 días |
| 🟢 Más adelante | Vence en más de 7 días |
| ⚪ Sin fecha | No tiene fecha tope ni iteración |

La fecha tope es `DueDate`; si falta, se usa el fin de la iteración (`Iteration.EndDate`) y el resultado lo indica en `origen_fecha`. Dentro de cada grupo, primero la fecha más cercana y, a igualdad, las bloqueadas.

No recalcules a mano: usa los números que devuelve el script.

## 3. Redactar el resumen

Escribe en español, breve (lo que se lee en menos de un minuto):

1. **Una línea de situación:** total de tareas pendientes, horas pendientes (`ToDo`) y cuántas están vencidas o bloqueadas.
2. **Un bloque por prioridad**, solo los que tengan tareas, en el orden de la tabla. Cada tarea en una línea:
   `TA1234 · Nombre de la tarea — vence dd/mm (en N días / hace N días) · Xh pendientes`
   Añade `⛔ bloqueada: motivo` si está bloqueada y `(fin de sprint)` si la fecha viene de la iteración.
3. **"Por dónde empezar":** 2 o 3 recomendaciones concretas. Primero lo vencido, luego lo urgente. Si una tarea urgente está bloqueada, la acción es desbloquearla (a quién pedir qué), no trabajar en ella. Si las horas urgentes superan lo razonable para los días que quedan, dilo.

No incluyas tareas completadas ni de otras personas, ni repitas el JSON.

## Ejemplo de salida (modo mock)

> *Datos de prueba, fecha simulada 05/10/2026.*
>
> Tienes **9 tareas pendientes (26 h)**: 1 vencida y 1 bloqueada.
>
> **🔴 Vencida**
> - TA1001 · Corregir validación del IBAN en el formulario de alta — venció el 02/10 (hace 3 días) · 2h
>
> **🟠 Urgente**
> - TA1002 · Revisar PR del endpoint de movimientos — vence hoy · 1h
> - TA1003 · Tests de integración del servicio de transferencias — vence 06/10 (mañana) · 5h · ⛔ bloqueada: pendiente de credenciales de preproducción
> - TA1004 · Documentar el contrato OpenAPI de /accounts — vence 07/10 (en 2 días) · 3h
>
> …
>
> **Por dónde empezar:** cierra TA1001 y revisa la PR de TA1002 hoy; pide ya las credenciales de preproducción para desbloquear TA1003.
