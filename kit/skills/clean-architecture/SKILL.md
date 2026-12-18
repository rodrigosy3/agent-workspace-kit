---
name: clean-architecture
description: Separación de responsabilidades, contratos explícitos y diseño modular verificable para proyectos de software.
---

# Clean Architecture

## Principios
1. Separa la lógica de dominio de las capas de infraestructura, UI y E/S.
2. Prefiere funciones pequeñas con tipado explícito y efectos secundarios acotados.
3. Evita acoplamientos circulares entre módulos; haz fluir las dependencias en una sola dirección.
4. Diseña los módulos para poder probarse en aislamiento sin red ni servicios externos.
