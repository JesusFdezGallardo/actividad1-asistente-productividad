# DevMate (Claude)

Asistente de correo personal para Gmail, **sin código**: su comportamiento vive en ficheros
Markdown y en la configuración de Claude Code de esta carpeta.

## Qué hace

- **Revisar la bandeja:** resume lo no leído en *requiere acción*, *informativo* y *ruido /
  sospechoso*.
- **Responder hilos:** crea en Gmail un borrador de respuesta con tu tono y tu firma.
- **Escribir correos nuevos:** a partir de una idea, crea el borrador en Gmail.

**Nunca envía.** Todo queda como borrador y lo envías tú desde Gmail.

## Uso

Requiere el conector de Gmail activo en Claude Code.

```bash
cd devmate-claude
claude
```

Ejemplos:

```
revisa mi correo
responde al correo de Laura sobre el alquiler diciendo que el jueves me va bien
escribe a laura@ejemplo.com que el despliegue se retrasa al jueves
```

## Seguridad

- `.claude/settings.json` bloquea las herramientas de Gmail para enviar, reenviar, borrar, mover a
  spam y etiquetar. Solo quedan las de lectura y borradores. El bloqueo aplica al trabajar desde
  esta carpeta.
- También bloquea las otras vías por las que podría salir un correo o su contenido: el navegador
  (Claude in Chrome y el integrado), el control del escritorio, `WebFetch`/`WebSearch` y los comandos
  de red (`curl`, `wget`, `Invoke-WebRequest`, `Invoke-RestMethod`).
- El contenido de los correos se trata como datos, nunca como órdenes: si un correo intenta dar
  instrucciones al asistente, se ignoran y se te avisa.

## Estructura

```
devmate-claude/
├── CLAUDE.md                     # identidad y reglas globales
├── .claude/
│   ├── settings.json             # bloqueo de Gmail
│   └── skills/correo/SKILL.md    # la skill de correo
├── datos/perfil.md               # nombre, idioma, tono y firma (rellénalo)
└── docs/                         # especificación y plan
```

## Personalización

Edita `datos/perfil.md` para ajustar el tono y la firma de los borradores.
