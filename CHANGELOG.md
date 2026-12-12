# Changelog

Todos los cambios notables de este proyecto se documentan en este archivo.

El formato está basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.0.0/),
y este proyecto usa versionado **CalVer Híbrido** (`vAÑO.MES.PATCH`).

---

## [v2024.12.0] - 2024-12-12

### Added
- **Ribbon UI** desde XML en formato Microsoft customUI (6 pestañas, grupos, botones, menús)
- **62 iconos SVG** vectoriales en `config/assets/icons/` (rutas relativas al XML)
- **Tema Office Claro** nativo: fondos blancos (`#fff`), texto `#323130`, bordes sutiles, hover effects
- **Comportamiento nativo pyqtribbon**: colapsar/expandir con botón nativo (sin botones duplicados)
- **Registro de eventos en tiempo real**: formato `ID | Método (Label)` al clickear cualquier botón
- **Login con selector rápido** de usuarios de prueba (3 roles predefinidos)
- **Gestión Usuarios/Roles/Permisos** con 3 pestañas:
  - Roles (CRUD completo)
  - Matriz de Permisos (QTreeWidget 3 columnas: Elemento | Visible | Habilitado)
  - Usuarios (CRUD completo con asignación de rol)
- **Permisos granulares** con propagación padre-hijo (Checked/Unchecked/PartiallyChecked) + SQLite
- **Cambio de usuario sin reiniciar**: botón en statusbar + menú "Cerrar Sesión" en ribbon
- **Arquitectura .ui** compatible con Qt Designer:
  - `mainwindow.ui` - Ventana principal
  - `login_dialog.ui` - Diálogo de login
  - `roles_permisos_dialog.ui` - Diálogo de gestión
- **Base de datos SQLite** (`abacus.db`) con tablas: roles, usuarios, rol_permisos_menu
- **Consola limpia**: sin warnings de deprecación (High DPI), sin RuntimeWarnings al cerrar
- **Versionado híbrido** (`v2024.12.0`) con `pyproject.toml`, `__version__.py`, `CHANGELOG.md`

### Fixed
- Eliminado botón extra de colapsar que duplicaba el nativo de pyqtribbon
- Corregido eventFilter para evitar `RuntimeError` al cerrar (objetos C++ eliminados)
- Removidos atributos deprecados `AA_EnableHighDpiScaling` / `AA_UseHighDpiPixmaps`
- Iconos faltantes del submenú "Estados Financieros" (6 SVGs creados)

---

## [Unreleased]

### Planned
- Exportar/Importar matriz de permisos (Excel/CSV)
- Temas adicionales (Dark, High Contrast)
- Atajos de teclado personalizables
- Sistema de plugins para extensiones de ribbon
- Tests unitarios e integración (pytest)
- CI/CD con GitHub Actions
