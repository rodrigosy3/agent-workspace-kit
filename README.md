# agent-workspace-kit

Repositorio autocontenido con dos capas: un kit portable de gobernanza y habilidades para agentes de IA (`kit/`) y una aplicación de escritorio para Windows 11 (`launcher/`) que sincroniza el kit vía Git y genera proyectos nuevos.

## Estructura

```text
agent-workspace-kit/
├── kit/
│   ├── AGENTS.md         # Constitución de ingeniería y auto-enrutamiento
│   ├── catalog.json      # Categorías y descripciones en español para vault/
│   ├── roles/            # Roles base (architect, backend, frontend-ui, devops, qa-auditor)
│   ├── skills/           # Skills siempre activas copiadas en todo proyecto nuevo
│   └── vault/            # Skills opcionales seleccionables desde el launcher
└── launcher/
    ├── pyproject.toml    # Dependencias (Python 3.12, pywebview, pyinstaller, pytest)
    ├── build.ps1         # Script reproducible para generar dist/AgentKitLauncher.exe
    ├── src/              # Backend Python, control de opacidad Win32 y UI SPA
    └── tests/            # Suite unitaria con pytest
```

## Desarrollo y Pruebas

Desde `launcher/`:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\pythonw.exe src\main.py
```

## Compilación del Ejecutable (`.exe`)

Para generar el ejecutable único sin consola en `launcher/dist/AgentKitLauncher.exe`:

```powershell
powershell -ExecutionPolicy Bypass -File launcher\build.ps1
```

El script crea o reutiliza `launcher/.venv`, ejecuta `pytest` como compuerta previa y compila `AgentKitLauncher.exe` mediante PyInstaller (`--onefile --noconsole`).
