# PyQtRibbon_Base

![PyQtRibbon_Base Screenshot](assets/pyqtribbon_base.png)

**PyQtRibbon_Base** es una aplicación de escritorio estilo **Microsoft Office** construida con **PySide6** y **pyqtribbon**. La interfaz de cinta de opciones (Ribbon) ha sido diseñada y generada utilizando la aplicación **PyQtRibbon_creator**, cargando su estructura desde un archivo XML en formato **customUI** de Microsoft Office.

**Versión actual:** `v2026.12.2` (CalVer `AÑO.MES.PATCH`).

---

## 🎯 Características Principales

| Funcionalidad | Descripción |
|---------------|-------------|
| **Ribbon UI** | Cinta de opciones estilo MS Office con 6 pestañas, grupos, botones y menús |
| **Iconos SVG** | 62 iconos vectoriales cargados desde `config/assets/icons/` (rutas relativas al XML) |
| **Tema Office Claro** | Fondos blancos (`#fff`), texto `#323130`, bordes sutiles, hover effects |
| **Comportamiento Nativo** | Colapsar/expandir con botón nativo de pyqtribbon (sin botones duplicados) |
| **Registro de Eventos** | Log en tiempo real: `ID \| Método (Label)` al clickear cualquier botón |
| **Autenticación** | Login con selector rápido de usuarios de prueba (3 roles predefinidos) |
| **Gestión U/R/P** | CRUD Roles, Matriz Permisos (Visible/Habilitado), CRUD Usuarios |
| **Permisos Granulares** | Matriz explícita Visible/Habilitado por rol + SQLite, fail-closed, propagación padre-hijo (Checked/Unchecked/PartiallyChecked) |
| **Cambio de Usuario** | Botón en statusbar + menú "Cerrar Sesión" → vuelve al login sin reiniciar |
| **Arquitectura .ui** | 3 archivos Qt Designer compatibles: `mainwindow.ui`, `login_dialog.ui`, `roles_permisos_dialog.ui` |

---

## 📁 Estructura del Proyecto

```
pyqtribbon_base/
├── abacus.db                    # SQLite local generado por init_db() (ignorado por Git)
├── main.py                      # Entry point (login → main window)
├── assets/
│   └── pyqtribbon_base.png      # Captura de pantalla para documentación
├── config/
│   ├── app_ribbon.xml           # 6 pestañas en formato Microsoft customUI
│   └── assets/icons/            # 62 archivos SVG
├── db/
│   ├── database.py              # SQLite + SHA-256 + semilla/migración de permisos
│   └── permissions.py           # Política pura: catálogo XML, defaults, acción reservada
├── tests/
│   ├── test_permissions.py      # Política, SQLite, runtime Qt y diálogo (offscreen)
│   └── test_version.py          # Consistencia de versión/año CalVer
└── ui/
    ├── mainwindow.ui            # Ventana principal (RibbonBar + txtLog)
    ├── login_dialog.ui          # Login + selector rápido usuarios
    ├── roles_permisos_dialog.ui # 3 pestañas: Roles | Matriz Permisos | Usuarios
    ├── __version__.py           # Versión única de la aplicación
    ├── config_loader.py         # Parser XML customUI
    ├── login_dialog.py          # Carga .ui, autenticación
    ├── main_window.py           # Carga .ui, RibbonBar nativo, permisos
    └── roles_permisos_dialog.py # CRUD roles/usuarios + QTreeWidget permisos
```

---

## 🚀 Instalación y Ejecución

### Requisitos
- Python 3.10+
- PySide6
- pyqtribbon

```bash
pip install PySide6 pyqtribbon
```

### Ejecutar
```bash
python main.py
```

La base `abacus.db` es estado local generado automáticamente en el primer arranque;
está ignorada por Git y no se distribuye con el repositorio. `init_db()` crea las tablas,
los usuarios de prueba y una matriz de permisos explícita para cada rol integrado. Si la
base ya tiene permisos vigentes, no se sobrescribe.

### Usuarios de Prueba (semilla local de `abacus.db`)

| Usuario | Contraseña | Rol | Menú por defecto |
|---------|-----------|-----|------------------|
| `admin` | `admin123` | Administrador (`es_superadmin=1`) | Acceso total: 6 pestañas y 61 controles |
| `operador` | `1234` | Operador | Firma y Clientes, Contabilidad, Impuestos, Informes y Utilidades (42 controles) |
| `consulta` | `1234` | Consulta | Firma y Clientes, Informes y Utilidades (19 controles) |

La acción **Usuarios y Permisos** (`btn_gestion_usuarios`) está reservada al rol con
`es_superadmin=1`; no se delega a Operador ni a Consulta aunque una matriz antigua la
tuviera marcada. Las matrices de los roles integrados pueden personalizarse desde la
aplicación y esos cambios se conservan entre reinicios.

### Pruebas automatizadas

```bash
python -m unittest discover -s tests -v
```

Las pruebas usan bases SQLite temporales y Qt en modo `offscreen`: no abren ventanas ni
modifican la `abacus.db` del proyecto. Cubren, entre otros casos, base nueva, migración de
la semilla antigua, rol sin permisos (fail-closed), `visible` vs. `enabled`, subítems
parciales de menús y la reserva de la gestión de usuarios.

---

## ⚙️ Arquitectura Técnica

### Carga de UI (Qt Designer + QUiLoader)
```python
# main_window.py
loader = QUiLoader()
loader.registerCustomWidget(RibbonBar)
ui_file = QFile(str(ruta_ui))
ui_file.open(QFile.OpenModeFlag.ReadOnly)
self.ui = loader.load(ui_file)
ui_file.close()
self.setCentralWidget(self.ui.centralWidget())
self.setMenuBar(self.ui.ribbonBar)  # RibbonBar como menú nativo
```

### Ribbon desde XML (Microsoft customUI)
```xml
<!-- config/app_ribbon.xml -->
<customUI xmlns="http://schemas.microsoft.com/office/2006/01/customui">
  <ribbon>
    <tabs>
      <tab id="tab_firma_clientes" label="Firma y Clientes">
        <group id="pnl_empresas" label="Empresas Clientes">
          <button id="btn_selector_empresa" label="Selector&#10;Empresa" 
                  size="large" onAction="on_btn_selector_empresa" 
                  imagePath="assets/icons/domain.svg"/>
        </group>
      </tab>
    </tabs>
  </ribbon>
</customUI>
```

### Permisos Granulares (QTreeWidget 3 columnas)
```
Columna 0: Elemento del Menú  (Tab > Grupo > Botón/Menu > Subítem)
Columna 1: Visible              (Checkbox con propagación)
Columna 2: Habilitado           (Checkbox con propagación)
```

- **Fail-closed:** ausencia de fila para un rol no superadmin = denegado. Un rol nuevo
  aparece sin permisos hasta que un superadmin configure y guarde su matriz.
- **Acceso total:** únicamente `roles.es_superadmin == 1`, consultado en la base de datos.
  No se deduce del `id` del rol ni de filas comodín `*`.
- **Visible vs. Habilitado:** `visible=1, enabled=0` muestra el control deshabilitado;
  `visible=0` lo oculta. Ambos son independientes.
- **Menús:** la visibilidad/habilitación efectiva de un menú se obtiene de sus subítems
  reales; los separadores no son permisos. Los padres parciales se muestran como
  `PartiallyChecked` en el diálogo.
- **Semilla/migración:** `init_db()` genera matrices explícitas con los IDs vigentes del
  XML para Administrador, Operador y Consulta; migra bases que solo tengan la semilla
  obsoleta (`tab_admin`, `btn_guardar`) y preserva matrices ya configuradas.

### Base de Datos (SQLite)
```sql
-- Tablas principales
CREATE TABLE roles (..., es_superadmin INTEGER DEFAULT 0);
CREATE TABLE usuarios (...);
CREATE TABLE rol_permisos_menu (rol_id, item_id, visible, enabled);
```

---

## 🎨 Captura de Pantalla

![PyQtRibbon_Base](assets/pyqtribbon_base.png)

---

## 📝 Licencia

Este proyecto está bajo la Licencia MIT. Ver `LICENSE` para más detalles.

---

## 👨‍💻 Autor

**acalderab** - Desarrollador principal

---

## 🙏 Agradecimientos

- [pyqtribbon](https://github.com/mobarski/pyqtribbon) - Ribbon widget para Qt
- [PySide6](https://wiki.qt.io/Qt_for_Python) - Python bindings para Qt6
- Microsoft Office UI - Inspiración de diseño