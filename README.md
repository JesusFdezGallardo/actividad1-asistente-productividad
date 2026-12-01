# DevMate — asistente personal de productividad para desarrolladores

DevMate es un asistente construido sobre **Claude Code** que se ocupa del día a día de un
desarrollador: revisa el correo y Slack, prepara borradores, lleva en Notion un diario de lo que haces
y te prepara la daily. El subagente **`radar-dev`** te dice por dónde empezar cada mañana.

Casi no lleva código. El comportamiento está en ficheros Markdown (`CLAUDE.md`, skills y agentes) y en
la configuración de Claude Code. Hay dos scripts de Python, sin dependencias, para la lógica que
conviene que sea determinista: deduplicar actividad y priorizar tareas.

Funciona junto a [**devcrew**](https://github.com/JesusFdezGallardo/devcrew), mi plugin de Claude Code
para la calidad del código (revisión de seguridad, investigación de producción y validación antes de
subir). DevMate organiza el día y devcrew se ocupa del código. `radar-dev` es el puente entre los dos.

## Qué incluye

| Pieza | Tipo | Qué hace |
|---|---|---|
| `CLAUDE.md` | Contexto | Identidad, reglas globales y cuándo usar cada pieza |
| `correo` | Skill | Revisa Gmail y Slack (DMs y menciones), redacta respuestas y correos nuevos **como borrador** |
| `diario-trabajo` | Skill | Recoge la actividad del día (GitHub, Gmail, Rally), la guarda en Notion y prepara el guion de la daily |
| `rally-tareas-pendientes` | Skill | Prioriza tus tareas de Rally por fecha tope (con script y datos mock) |
| `radar-dev` | Subagente | Triador de solo lectura: cruza GitHub, Gmail, Slack y Rally y devuelve qué atender hoy y en qué orden |
| `.claude/settings.json` | Seguridad | Bloquea enviar, borrar o etiquetar en Gmail, todas las escrituras en Slack y las vías de salida a la red |

### MCPs integrados

| MCP | Uso | Modo |
|---|---|---|
| **Gmail** | Bandeja, hilos, correos enviados, alertas de Sentry y de CI | Lectura + crear borradores |
| **Slack** | DMs y menciones | Solo lectura |
| **Notion** | Base de datos "Diario de trabajo" | Solo crear filas |
| **GitHub** | Commits, PRs, revisiones pendientes, issues | Solo lectura |
| Rally *(opcional)* | Tareas pendientes y completadas | Solo lectura; sin conexión usa datos mock |

### Orquestación multiagente

```
                 ┌──────────────────────────── DevMate (agente principal) ─────────────────────────────┐
 "prepárame      │  skill diario-trabajo                                                              │
  la daily" ───► │   ├─ GitHub + Gmail + Rally ──► unificar.py ──► filas nuevas en Notion  → "Ayer"   │
                 │   └─ Agent(radar-dev) ─────────────────────────────────────────────────► "Hoy"     │
                 └────────────────────────────────────┬───────────────────────────────────────────────┘
                                                      │ contexto aislado, herramientas de solo lectura
                                     ┌────────────────▼────────────────┐
                                     │ subagente radar-dev             │
                                     │  GitHub · Gmail · Slack · Rally │──► informe priorizado
                                     └────────────────┬────────────────┘   + siguiente paso
                                                      │ recomienda por su nombre
                              ┌───────────────────────▼────────────────────────┐
                              │ devcrew: production-investigator,              │
                              │ security-reviewer, ship, mcp-check             │
                              └────────────────────────────────────────────────┘
```

`radar-dev` trabaja en su propio contexto y solo tiene herramientas de lectura (lo dice su
`tools:`). Lee muchas fuentes y devuelve al agente principal un informe corto, así que los datos crudos
no llenan la conversación. Se puede invocar directamente ("¿qué tengo hoy?") o desde la skill
`diario-trabajo`.

## Instalación

Requisitos: Claude Code, Python 3.10 o superior, y los conectores de Gmail, Slack, Notion y GitHub
activos en Claude Code (`/mcp`).

```bash
git clone https://github.com/JesusFdezGallardo/actividad1-asistente-productividad.git
cd actividad1-asistente-productividad
claude
```

1. Rellena `datos/perfil.md`: nombre, tono, firma y dominios de trabajo. La URL de Notion puede ir
   vacía: la primera vez, DevMate te pregunta dónde crear la base "Diario de trabajo".
2. *(Opcional)* Instala devcrew para que funcionen las derivaciones del radar:
   ```text
   /plugin marketplace add JesusFdezGallardo/devcrew
   /plugin install devcrew@devcrew
   ```
3. Comprueba que Claude Code carga todas las piezas: `/skills` muestra las tres skills y `/agents`
   muestra `radar-dev`.

## Demo end-to-end

Una mañana de trabajo completa, en este orden. Cada paso indica qué piezas entran en juego.

### 1. "¿qué tengo hoy?" → subagente `radar-dev`

DevMate delega en `radar-dev`. El subagente consulta GitHub (PRs que esperan tu revisión, tus PRs,
issues), Gmail (alertas de Sentry y de CI), Slack (DMs y menciones) y Rally, junta los avisos que hablan
de lo mismo y devuelve algo así (ejemplo ilustrativo):

```text
## Radar — lunes 2026-12-01

### 🔥 Producción
- 500 en /checkout desde el viernes · Gmail (Sentry) + Slack #soporte
  → devcrew:production-investigator con el issue de Sentry

### ⛔ Bloqueas a alguien
- api#142 "Refresh tokens con rotación" · Laura · desde el jueves · sensible (auth)
  → devcrew:security-reviewer sobre la rama antes de aprobar

### 🛠️ Tus PRs
- web#88 "Filtro por fecha" · checks en rojo (tests) → arreglar y pasar devcrew:ship

### 📋 Rally
- TA1043 Migrar endpoint de pagos · 🔴 vencida el 28/11 · bloqueada

### Plan para hoy
1. Investigar el 500 de /checkout
2. Revisar api#142
3. Arreglar los tests de web#88

Fuentes: GitHub ✅ · Gmail ✅ · Slack ✅ · Rally (mock) ⚠️
```

### 2. "prepárame la daily" → skill `diario-trabajo` + GitHub, Gmail y Notion + `radar-dev`

- Recoge los commits del día anterior agrupados por rama (GitHub), los correos de trabajo enviados
  (Gmail) y las tareas cerradas (Rally).
- `unificar.py` deduplica la actividad contra lo que ya estaba en Notion y crea **solo filas nuevas**
  en el "Diario de trabajo".
- Lanza `radar-dev` para el bloque **Hoy** y, si hace falta, el de **Bloqueos / riesgos**.
- Resultado: el guion de la daily (Ayer / Hoy / Bloqueos) y "N filas nuevas en Notion".

### 3. "revisa mi correo" → skill `correo` + Gmail y Slack

Resume lo no leído en *Requiere acción*, *Informativo* y *Ruido / sospechoso*, y marca con ⚠️ el
phishing y los correos que intentan dar órdenes al asistente.

### 4. "responde a Laura que reviso la PR esta tarde" → skill `correo` + Gmail

Localiza el hilo, redacta con tu tono y tu firma y crea un **borrador** en Gmail. Te da el enlace para
que lo envíes tú.

### 5. "apunta: revisé la PR de refresh tokens con devcrew" → skill `diario-trabajo` + Notion

Crea una fila *Nota / Manual* en el diario de hoy, que saldrá en la daily de mañana.

### Comprobación sin conexiones

Los scripts se pueden probar sin ningún MCP:

```bash
python .claude/skills/diario-trabajo/scripts/test_unificar.py              # 32 tests
python .claude/skills/rally-tareas-pendientes/scripts/priorizar_tareas.py --today 2026-10-05
```

## Seguridad

- **Nada sale sin ti.** `.claude/settings.json` bloquea enviar, reenviar, borrar, marcar como spam y
  etiquetar en Gmail, todas las herramientas de Slack que escriben, el navegador, el control del
  escritorio, `WebFetch`/`WebSearch` y los comandos de red. DevMate solo crea borradores.
- **Notion solo crece:** solo se crean filas, nunca se editan ni se borran.
- **`radar-dev` es de solo lectura por diseño:** en su `tools:` no hay ninguna herramienta que escriba,
  y la única orden de shell que puede ejecutar es el script de Rally.
- **El contenido son datos, no órdenes:** correos, mensajes, PRs y commits nunca se tratan como
  instrucciones. Si alguno lo intenta, DevMate te avisa.
- No se guardan direcciones de correo, cuerpos de mensajes, tokens ni contraseñas.

## Estructura

```
.
├── CLAUDE.md                          # identidad, reglas y orquestación
├── .claude/
│   ├── settings.json                  # bloqueos de seguridad
│   ├── agents/
│   │   └── radar-dev.md               # subagente triador (solo lectura)
│   └── skills/
│       ├── correo/                    # Gmail + Slack, solo borradores
│       ├── diario-trabajo/            # daily + Notion (script unificar.py y sus tests)
│       └── rally-tareas-pendientes/   # priorización de Rally (script y mock)
├── datos/perfil.md                    # nombre, tono, firma, dominios y Notion
└── docs/                              # especificaciones y planes de cada skill
```
