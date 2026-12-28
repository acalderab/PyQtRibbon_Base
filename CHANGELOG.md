# Changelog

Todos los cambios notables de este proyecto se documentan en este archivo.

El formato está basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.0.0/),
y este proyecto usa versionado **CalVer Híbrido** (`vAÑO.MES.PATCH`).

> **Nota sobre el año (CalVer):** las etiquetas históricas `v2024.12.0` y `v2024.12.1`
> se publicaron con el año equivocado; el año correcto es **2026**. Se conservan sin
> reescribir el historial de Git. La primera versión publicada con el año corregido es
> **`v2026.12.2`**.

---

## [v2026.12.2] - 2026-12-28

Primera versión con el año CalVer corregido (**2026**). Sustituye el hotfix `v2024.12.1`.

### Added
- **Pruebas automatizadas** (`tests/test_permissions.py`, `tests/test_version.py`) con
  `unittest`: política de permisos, siembra/migración/idempotencia de SQLite, runtime
  real del ribbon en Qt offscreen (Administrador, Operador, Consulta y roles sin permisos),
  diálogo de matriz de permisos y consistencia de versión.
- **Matriz de permisos explícita por defecto** para los roles integrados, generada desde
  `config/app_ribbon.xml` (95 elementos reales): Administrador todo; Operador
  Firma y Clientes, Contabilidad, Impuestos e Informes; Consulta Firma y Clientes e Informes.

### Security
- **Eliminado el fallback fail-open** que añadía `"*"` cuando un rol no tenía permisos
  explícitos; antes, un rol nuevo o con todo desmarcado obtenía acceso total.
- **Acceso total solo por `roles.es_superadmin == 1` consultado en la base de datos**.
  Se eliminó el bypass hardcodeado `rol_id == 1` y ya no se depende de filas comodín `*`.
- La gestión de usuarios, roles y permisos quedó reservada a superadministradores:
  el botón se oculta siempre a otros roles y la acción vuelve a validar el privilegio.
- Las matrices por defecto ya no conceden `btn_gestion_usuarios` a Operador ni a Consulta.
- Política fail-closed: ausencia de fila para un rol no superadmin significa denegado.

### Fixed
- `init_db()` ya no inserta denegaciones con IDs obsoletos (`tab_admin`, `btn_guardar`):
  crea la matriz vigente de los roles integrados y migra bases antiguas con solo esa semilla.
- Las configuraciones existentes con IDs válidos se preservan, incluido un
  "todo denegado" intencional; los roles personalizados no reciben permisos automáticos.
- **`visible` y `enabled` se aplican de forma independiente**: un control visible pero
  deshabilitado se muestra y no se puede accionar (antes se ocultaba).
- Los menús desplegables evalúan correctamente a sus subítems cuando el padre quedó
  en estado parcial; antes podía desaparecer un menú con opciones concedidas.
- El diálogo de permisos muestra lo ausente como denegado para roles normales, recalcula
  estados `Checked`/`PartiallyChecked`/`Unchecked` y marca la acción reservada como
  `(solo SuperAdmin)`.
- Los separadores del XML ya no se tratan como permisos controlables.
- `ui/__version__.py`, `pyproject.toml` y este changelog sincronizados en `2026.12.2`.

---

## [v2024.12.1] - 2026-12-15

> Etiqueta histórica con año erróneo (2024 en lugar de 2026). Hotfix reemplazado por
> `v2026.12.2`.

### Fixed
- Hotfix que añadió un fallback a permisos totales para roles sin permisos explícitos.
  El fallback resultó inseguro y se sustituyó por la siembra completa y la política
  fail-closed de `v2026.12.2`.

---

## [v2024.12.0] - 2026-12-12

> Etiqueta histórica con año erróneo (2024 en lugar de 2026).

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
- CI/CD con GitHub Actions
