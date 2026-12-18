---
name: workspace-hygiene
description: Estándares base de organización, control de versiones, seguridad y verificación antes de cerrar cambios.
---

# Workspace Hygiene

## Reglas Base
1. Mantén el árbol de archivos limpio: evita archivos temporales, logs o artefactos de compilación rastreados por Git.
2. Verifica cada cambio con pruebas automatizadas o ejecución real antes de reportarlo como completo.
3. No incluyas claves, tokens ni rutas absolutas dependientes de una sola máquina dentro del código fuente.
4. Escribe mensajes de error claros que expliquen el problema y cómo resolverlo.
