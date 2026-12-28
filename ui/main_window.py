"""
Ventana principal estilo MS Office con pyqtribbon.
Carga la cinta desde config/app_ribbon.xml (formato customUI).
Basado en la arquitectura de app_ribbon.py que usa .ui y RibbonBar nativo.
"""
import os
os.environ["QT_API"] = "pyside6"

import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Tuple

from PySide6 import QtCore, QtGui, QtWidgets, QtSvg
from PySide6.QtCore import QEvent, QSize, Qt, QTime
from PySide6.QtGui import QAction, QColor, QFont, QIcon, QPixmap
from PySide6.QtUiTools import QUiLoader
from PySide6.QtCore import QFile
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QStackedWidget,
    QStyle,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from pyqtribbon import RibbonBar

from db.database import get_connection, hash_password, init_db
from db.permissions import SUPERADMIN_ONLY_ITEMS
from ui.__version__ import __version__
from ui.config_loader import load_ribbon_structure
from ui.login_dialog import LoginDialog
from ui.roles_permisos_dialog import RolesPermisosDialog

NS = "http://schemas.microsoft.com/office/2006/01/customui"


class MainWindow(QMainWindow):
    def __init__(self, user_data: Optional[Dict[str, Any]] = None):
        super().__init__()
        self.base_dir = Path(__file__).resolve().parent.parent
        self.user_data = user_data
        self.estructura_menu: list[dict] = []
        self.user_change_requested = False

        # 1. Cargar UI principal
        self.cargar_ui()

        # 2. Configurar RibbonBar como MenuBar nativo de QMainWindow
        self.ribbon: RibbonBar = self.ui.ribbonBar
        self.setMenuBar(self.ribbon)
        self.ribbon.setFixedHeight(115)

        self.estructura_menu = []

        # 3. Construir pestañas y botones desde config/app_ribbon.xml
        ruta_xml = self.base_dir / "config" / "app_ribbon.xml"
        self.construir_ribbon_customui(ruta_xml)
        self.aplicar_estilo_office()

        # 4. Configurar comportamiento exacto de minimizado/flotante estilo MS Office
        self.configurar_comportamiento_office()

        # Aplicar permisos iniciales segun el rol del usuario
        self.aplicar_permisos_desde_usuario()
        self.ui.statusbar.showMessage(f"PyQtRibbon_Base v{__version__} | Listo | Modo Ribbon estilo MS Office activo")

    @staticmethod
    def obtener_ruta_base() -> Path:
        if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
            return Path(sys._MEIPASS)
        return Path(__file__).resolve().parent

    def cargar_ui(self):
        ruta_ui = self.base_dir / "ui" / "mainwindow.ui"
        if not ruta_ui.exists():
            raise FileNotFoundError(f"No se encontró el archivo UI en: {ruta_ui}")

        loader = QUiLoader()
        loader.registerCustomWidget(RibbonBar)

        ui_file = QFile(str(ruta_ui))
        if not ui_file.open(QFile.OpenModeFlag.ReadOnly):
            raise RuntimeError(f"No se pudo abrir {ruta_ui}: {ui_file.errorString()}")

        self.ui = loader.load(ui_file)
        ui_file.close()

        self.setWindowTitle(self.ui.windowTitle())
        self.resize(self.ui.size())
        self.setCentralWidget(self.ui.centralWidget())
        if self.ui.statusBar():
            self.setStatusBar(self.ui.statusBar())

        # Agregar botón cambiar usuario a la barra de estado
        self.btn_cambiar_usuario = QToolButton()
        self.btn_cambiar_usuario.setText("Cambiar Usuario")
        self.btn_cambiar_usuario.setStyleSheet("""
            QToolButton {
                padding: 3px 10px;
                font-weight: bold;
                color: #2b579a;
                background-color: #ffffff;
                border: 1px solid #c8c6c4;
                border-radius: 3px;
                margin: 2px;
            }
            QToolButton:hover {
                background-color: #e1dfdd;
                border: 1px solid #a6a4a0;
            }
        """)
        self.btn_cambiar_usuario.setToolTip("Cerrar sesión y cambiar de usuario")
        self.btn_cambiar_usuario.clicked.connect(self.cambiar_usuario)
        self.statusBar().addPermanentWidget(self.btn_cambiar_usuario)

        # Info de usuario
        self.lbl_user_info = QLabel()
        self.lbl_user_info.setStyleSheet("""
            QLabel {
                padding: 3px 12px;
                font-weight: bold;
                color: #2b579a;
                background-color: #ffffff;
                border: 1px solid #c8c6c4;
                border-radius: 3px;
                margin: 2px;
            }
        """)
        self.statusBar().addPermanentWidget(self.lbl_user_info)
        self.actualizar_info_usuario()

    # ------------------------------------------------------------------
    # Cargar ribbon desde XML customUI (copiado de app_ribbon.py)
    # ------------------------------------------------------------------
    @staticmethod
    def _tag_local(elem: QtCore.QXmlStreamReader) -> str:
        return elem.name().split("}", 1)[-1] if "}" in elem.name() else elem.name()

    def _tag_local_etree(self, elem) -> str:
        return elem.tag.split("}", 1)[-1] if "}" in elem.tag else elem.tag

    def construir_ribbon_customui(self, ruta_xml: Path):
        if not ruta_xml.exists():
            raise FileNotFoundError(f"No se encontró el archivo XML en: {ruta_xml}")

        tree = QtCore.QFile(str(ruta_xml))
        tree.open(QtCore.QFile.OpenModeFlag.ReadOnly)
        xml_content = tree.readAll().data().decode("utf-8")
        tree.close()

        # Usar ElementTree para parsing
        import xml.etree.ElementTree as ET
        root = ET.fromstring(xml_content)

        ns = {"ui": "http://schemas.microsoft.com/office/2006/01/customui"}
        tabs = root.findall(".//ui:tabs/ui:tab", ns)
        if not tabs:
            tabs = root.findall(".//tabs/tab")

        tab_bar = self.ribbon.tabBar()
        tab_bar.setFixedHeight(23)

        for tab_node in tabs:
            tab_id = tab_node.get("id", f"tab_{id(tab_node)}")
            tab_label = tab_node.get("label", "Pestaña")
            categoria = self.ribbon.addCategory(tab_label)
            idx_real_tab = tab_bar.count() - 1

            info_tab = {
                "id": tab_id,
                "tab_index": idx_real_tab,
                "grupos": [],
            }

            for group_node in tab_node:
                if self._tag_local_etree(group_node) != "group":
                    continue

                group_id = group_node.get("id", f"grp_{id(group_node)}")
                group_label = group_node.get("label", "")
                panel = categoria.addPanel(group_label)

                if panel.layout():
                    panel.layout().setContentsMargins(3, 1, 3, 1)
                    panel.layout().setSpacing(1)

                info_grupo = {
                    "id": group_id,
                    "panel": panel,
                    "controles": [],
                }

                for ctrl_node in group_node:
                    tag = self._tag_local_etree(ctrl_node)
                    ctrl_id = ctrl_node.get("id", f"ctrl_{id(ctrl_node)}")
                    label = ctrl_node.get("label", "")
                    size = ctrl_node.get("size", "small")
                    on_action = ctrl_node.get("onAction", "")
                    icono = self.resolver_icono(ctrl_node.get("imagePath", ""))

                    if tag == "button":
                        if size == "large":
                            btn = panel.addLargeButton(label, icono)
                            btn.setIconSize(QSize(48, 48))
                        else:
                            btn = panel.addSmallButton(label, icono)
                            btn.setIconSize(QSize(32, 32))

                        btn.clicked.connect(
                            lambda checked=False, cid=ctrl_id, act=on_action, lbl=label: self.ejecutar_accion(
                                cid, act, lbl
                            )
                        )
                        info_grupo["controles"].append({
                            "id": ctrl_id,
                            "widget": btn,
                            "subitems": [],
                        })

                    elif tag == "menu":
                        if size == "small":
                            btn = panel.addSmallButton(label, icono)
                            btn.setIconSize(QSize(32, 32))
                        else:
                            btn = panel.addLargeButton(label, icono)
                            btn.setIconSize(QSize(48, 48))

                        menu_qt = QMenu(btn)
                        subitems = []

                        for sub_node in ctrl_node:
                            sub_tag = self._tag_local_etree(sub_node)
                            if sub_tag == "separator":
                                menu_qt.addSeparator()
                            elif sub_tag == "button":
                                sub_id = sub_node.get("id", f"itm_{id(sub_node)}")
                                sub_label = sub_node.get("label", "")
                                sub_action = sub_node.get("onAction", "")
                                sub_icon = self.resolver_icono(sub_node.get("imagePath", ""))

                                act = QAction(sub_icon, sub_label, self)
                                act.triggered.connect(
                                    lambda checked=False, cid=sub_id, a=sub_action, lbl=sub_label: self.ejecutar_accion(
                                        cid, a, lbl
                                    )
                                )
                                menu_qt.addAction(act)
                                subitems.append({"id": sub_id, "action": act})

                        btn.setMenu(menu_qt)
                        btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
                        info_grupo["controles"].append({
                            "id": ctrl_id,
                            "widget": btn,
                            "subitems": subitems,
                        })

                info_tab["grupos"].append(info_grupo)
            self.estructura_menu.append(info_tab)

        if self.estructura_menu:
            tab_bar.setCurrentIndex(self.estructura_menu[0]["tab_index"])

    # ------------------------------------------------------------------
    # Iconos (resolver relativo al archivo XML y al directorio base)
    # ------------------------------------------------------------------
    def resolver_icono(self, image_path: str) -> QIcon:
        if image_path:
            limpio = image_path.replace("\\", "/")
            
            # 1. Probar relativo al directorio base del proyecto (ej. pyqtribbon_base/assets/...)
            ruta_candidata = self.base_dir / limpio
            if ruta_candidata.exists():
                return self._svg_a_icono(ruta_candidata)

            # 2. Probar relativo al directorio del archivo XML (config/ + limpio, resolviendo ../)
            ruta_xml_dir = self.base_dir / "config"
            ruta_candidata_xml = (ruta_xml_dir / limpio).resolve()
            if ruta_candidata_xml.exists():
                return self._svg_a_icono(ruta_candidata_xml)

            # 3. Limpiar prefijos ../ si los hubiera y buscar en base_dir
            limpito_sin_padre = limpio
            while limpito_sin_padre.startswith("../"):
                limpito_sin_padre = limpito_sin_padre[3:]
            ruta_candidata_2 = self.base_dir / limpito_sin_padre
            if ruta_candidata_2.exists():
                return self._svg_a_icono(ruta_candidata_2)

            # Debug: log if not found
            print(f"[ICON NOT FOUND] Tried: {ruta_candidata}, {ruta_candidata_xml}, {ruta_candidata_2}")

        return self.style().standardIcon(QStyle.StandardPixmap.SP_FileIcon)

    def _svg_a_icono(self, ruta_svg: Path) -> QIcon:
        renderer = QtSvg.QSvgRenderer(str(ruta_svg))
        if not renderer.isValid():
            return QIcon()

        pixmap = QPixmap(48, 48)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QtGui.QPainter(pixmap)
        renderer.render(painter)
        painter.end()
        return QIcon(pixmap)

    # ------------------------------------------------------------------
    # Comportamiento MS Office - usar botón nativo de pyqtribbon
    # ------------------------------------------------------------------
    def configurar_comportamiento_office(self):
        """Configurar comportamiento de la cinta estilo MS Office."""
        tab_bar = self.ribbon.tabBar()

        # Filtro de eventos global (solo para bloquear doble clic en tabs)
        QApplication.instance().installEventFilter(self)

    def closeEvent(self, event):
        try:
            QApplication.instance().removeEventFilter(self)
        except Exception:
            pass
        super().closeEvent(event)

    def _obtener_cuerpo_ribbon(self):
        if hasattr(self.ribbon, "stackedWidget"):
            return self.ribbon.stackedWidget()
        return self.ribbon.findChild(QStackedWidget)

    def eventFilter(self, obj, event):
        # Solo bloquear doble clic en la barra de pestañas
        if event.type() == QEvent.Type.MouseButtonDblClick:
            try:
                tab_bar = self.ribbon.tabBar()
                if obj is tab_bar or (isinstance(obj, QWidget) and tab_bar.isAncestorOf(obj)):
                    return True
            except RuntimeError:
                # Object already deleted
                pass
        return super().eventFilter(obj, event)

    # ------------------------------------------------------------------
    # Registro de acciones en el log
    # ------------------------------------------------------------------
    def ejecutar_accion(self, ctrl_id: str, on_action: str, label: str):
        nombre_limpio = label.replace("\n", " ")
        log_widget = getattr(self.ui, "txtLog", None)
        if log_widget:
            log_widget.append(
                f"• Acción disparada -> ID: <b>{ctrl_id}</b> | Método:"
                f" <code>{on_action}</code> ({nombre_limpio})"
            )
        # Mapear onAction a métodos internos
        if ctrl_id == "btn_gestion_usuarios" or on_action == "on_btn_gestion_usuarios":
            self.abrir_gestion_roles_permisos()
        elif ctrl_id == "btn_cerrar_sesion" or on_action == "on_btn_cerrar_sesion":
            self.cambiar_usuario()
        elif on_action and hasattr(self, on_action):
            getattr(self, on_action)()

    # ------------------------------------------------------------------
    # Permisos (copiado de app_ribbon.py con mejoras)
    # ------------------------------------------------------------------
    def _rol_es_superadmin(self, rol_id: Any) -> bool:
        """Consulta en la BD (fuente de verdad) si el rol es superadmin."""
        if not rol_id:
            return False
        conn = get_connection()
        try:
            fila = conn.execute(
                "SELECT es_superadmin FROM roles WHERE id = ?",
                (rol_id,),
            ).fetchone()
        finally:
            conn.close()
        return bool(fila and fila["es_superadmin"] == 1)

    def _es_superadmin_actual(self) -> bool:
        if not self.user_data:
            return False
        return self._rol_es_superadmin(self.user_data.get("rol_id"))

    def _cargar_permisos_rol(
        self, rol_id: Any
    ) -> Optional[Dict[str, Tuple[bool, bool]]]:
        """Devuelve {item_id: (visible, enabled)} o None para acceso total.

        Un rol sin filas (o con elementos ausentes) queda denegado por defecto.
        Solo ``roles.es_superadmin == 1`` concede acceso total; no se deduce del
        id numérico del rol ni de filas comodín.
        """
        conn = get_connection()
        try:
            rol = conn.execute(
                "SELECT es_superadmin FROM roles WHERE id = ?",
                (rol_id,),
            ).fetchone()
            if rol is None:
                return {}
            if rol["es_superadmin"] == 1:
                return None
            filas = conn.execute(
                """
                SELECT item_id, visible, enabled
                FROM rol_permisos_menu
                WHERE rol_id = ?
                """,
                (rol_id,),
            ).fetchall()
        finally:
            conn.close()

        return {
            fila["item_id"]: (bool(fila["visible"]), bool(fila["enabled"]))
            for fila in filas
        }

    def aplicar_permisos_desde_usuario(self):
        if not self.user_data:
            return

        rol_id = self.user_data.get("rol_id")
        if not rol_id:
            # Sin rol no hay privilegios: nunca conceder acceso total.
            self.aplicar_permisos({})
            return

        self.aplicar_permisos(self._cargar_permisos_rol(rol_id))

    def aplicar_permisos(
        self,
        permisos: Optional[Mapping[str, Tuple[bool, bool]]],
    ):
        """Aplica la matriz efectiva de permisos al ribbon.

        ``permisos=None`` significa acceso total (solo superadmin). Un mapping
        contiene (visible, enabled) por item_id; lo ausente queda denegado.
        ``visible`` y ``enabled`` son independientes: un control visible pero
        deshabilitado se muestra y no se puede accionar.
        """
        acceso_total = permisos is None
        tab_bar = self.ribbon.tabBar()
        primera_tab_visible = None

        def estado(item_id: str) -> Tuple[bool, bool]:
            if acceso_total:
                return True, True
            if not permisos or item_id in SUPERADMIN_ONLY_ITEMS:
                return False, False
            return permisos.get(item_id, (False, False))

        # Bloquear señales y repintado mientras se reconfiguran todas las pestañas
        tab_bar.blockSignals(True)
        self.ribbon.setUpdatesEnabled(False)

        try:
            for tab_info in self.estructura_menu:
                grupos_visibles = 0

                for grupo in tab_info["grupos"]:
                    controles_visibles = 0

                    for ctrl in grupo["controles"]:
                        if ctrl["subitems"]:
                            # El estado del menú padre es un agregado de sus
                            # subítems: puede estar parcialmente habilitado.
                            subitems_visibles = 0
                            subitems_habilitados = 0
                            for sub in ctrl["subitems"]:
                                visible_sub, habilitado_sub = estado(sub["id"])
                                sub["action"].setVisible(visible_sub)
                                sub["action"].setEnabled(
                                    visible_sub and habilitado_sub
                                )
                                if visible_sub:
                                    subitems_visibles += 1
                                    if habilitado_sub:
                                        subitems_habilitados += 1

                            visible = subitems_visibles > 0
                            habilitado = subitems_habilitados > 0
                        else:
                            visible, habilitado = estado(ctrl["id"])

                        w = ctrl["widget"]
                        w.setVisible(visible)
                        w.setEnabled(visible and habilitado)

                        if visible:
                            controles_visibles += 1

                    mostrar_grupo = controles_visibles > 0
                    grupo["panel"].setVisible(mostrar_grupo)

                    if mostrar_grupo:
                        grupos_visibles += 1

                idx = tab_info["tab_index"]
                tab_visible = grupos_visibles > 0
                tab_bar.setTabVisible(idx, tab_visible)

                if tab_visible and primera_tab_visible is None:
                    primera_tab_visible = idx

            # Asegurar que quede seleccionada una pestaña visible y sincronizada con el cuerpo
            idx_actual = tab_bar.currentIndex()
            if primera_tab_visible is not None and not tab_bar.isTabVisible(
                idx_actual
            ):
                tab_bar.setCurrentIndex(primera_tab_visible)
                cuerpo = self._obtener_cuerpo_ribbon()
                if cuerpo and hasattr(cuerpo, "setCurrentIndex"):
                    cuerpo.setCurrentIndex(primera_tab_visible)

        finally:
            tab_bar.blockSignals(False)
            self.ribbon.setUpdatesEnabled(True)

        # Forzar a QTabBar y su layout padre a expandir su ancho al restaurar pestañas ocultas
        tab_bar.setMinimumWidth(0)
        tab_bar.setMaximumWidth(16777215)
        tab_bar.adjustSize()
        tab_bar.updateGeometry()
        if tab_bar.parentWidget():
            tab_bar.parentWidget().adjustSize()
            tab_bar.parentWidget().updateGeometry()
        self.ribbon.updateGeometry()



    # ------------------------------------------------------------------
    # Estilo Office (copiado de app_ribbon.py)
    # ------------------------------------------------------------------
    def aplicar_estilo_office(self):
        self.ribbon.setStyleSheet("""
            RibbonBar {
                background-color: #f3f2f1;
                border-bottom: 1px solid #c8c6c4;
            }
            RibbonBar, RibbonBar * {
                font-family: "Segoe UI", Tahoma, sans-serif;
                font-size: 8.5pt;
                color: #323130;
                background-color: #ffffff;
            }
            QTabBar::tab {
                padding: 4px 14px;
                color: #323130;
                background-color: #f3f2f1;
                border: 1px solid transparent;
            }
            QTabBar::tab:selected {
                background-color: #ffffff;
                color: #0078d4;
                font-weight: 600;
                border-top: 2px solid #0078d4;
                border-left: 1px solid #d2d0ce;
                border-right: 1px solid #d2d0ce;
            }
            QTabBar::tab:hover:!selected {
                background-color: #e1dfdd;
            }
            RibbonPanel {
                background-color: #ffffff;
                border: 1px solid #e1dfdd;
            }
            RibbonPanel QLabel {
                font-size: 7.5pt;
                color: #605e5c;
                background-color: transparent;
                padding: 0px;
                margin: 0px;
            }
            QToolButton {
                padding: 2px 4px;
                color: #323130;
                border: 1px solid transparent;
                border-radius: 2px;
                background-color: transparent;
            }
            QToolButton:hover {
                background-color: #f3f2f1;
                border: 1px solid #c8c6c4;
            }
            QMenu {
                background-color: #ffffff;
                border: 1px solid #c8c6c4;
                color: #323130;
            }
            QMenu::item:selected {
                background-color: #e1dfdd;
            }
        """)
        # Asegurar estilo general de la ventana y componentes
        self.setStyleSheet("""
            QMainWindow, QWidget {
                background-color: #f3f2f1;
                color: #323130;
            }
            QTextEdit {
                background-color: #ffffff;
                color: #323130;
                border: 1px solid #c8c6c4;
            }
        """)

    # ------------------------------------------------------------------
    # Gestión usuarios / roles / permisos
    # ------------------------------------------------------------------
    def abrir_gestion_roles_permisos(self):
        # Defensa en profundidad: la acción es privilegiada aunque una matriz
        # antigua todavía tuviera marcado visible/habilitado el botón.
        if not self._es_superadmin_actual():
            QtWidgets.QMessageBox.warning(
                self,
                "Acceso denegado",
                "Solo un usuario con rol Super Administrador puede gestionar "
                "usuarios, roles y permisos.",
            )
            return

        dlg = RolesPermisosDialog(self)
        if dlg.exec() == QtWidgets.QDialog.DialogCode.Accepted:
            # Recargar permisos tras cambios
            self.aplicar_permisos_desde_usuario()

    # ------------------------------------------------------------------
    # Cambiar usuario
    # ------------------------------------------------------------------
    def cambiar_usuario(self):
        # Set flag for main.py loop and quit app to return to loop
        self.user_change_requested = True
        QtWidgets.QApplication.instance().quit()

    def actualizar_info_usuario(self):
        if self.user_data:
            rol = self.user_data.get("rol_nombre", "")
            nombre = self.user_data.get("nombre_completo", "")
            self.lbl_user_info.setText(f"Usuario: {nombre} | Rol: {rol}")


def main():
    QtWidgets.QApplication.setAttribute(QtCore.Qt.AA_EnableHighDpiScaling, True)
    QtWidgets.QApplication.setAttribute(QtCore.Qt.AA_UseHighDpiPixmaps, True)

    app = QtWidgets.QApplication(sys.argv)

    # Inicializar BD
    init_db()

    # Login
    login = LoginDialog()
    if login.exec() == QtWidgets.QDialog.DialogCode.Accepted:
        user_data = login.get_user_data()
        ventana = MainWindow(user_data)
        ventana.show()
        sys.exit(app.exec())
    else:
        sys.exit(0)


if __name__ == "__main__":
    main()