"""
Gestor de Usuarios, Roles y Permisos granulares - Carga desde roles_permisos_dialog.ui

- CRUD de roles (nombre, descripción, es_superadmin).
- Matriz de permisos en QTreeWidget con 3 columnas:
    Col 0: Estructura del menú (tab > grupo > botón / menú > subítem)
    Col 1: Visible (casilla de verificación)
    Col 2: Habilitado / Enabled (casilla de verificación)
- Propagación padre-hijo en ambas columnas (Checked / Unchecked / PartiallyChecked).
- CRUD de usuarios (username, nombre_completo, rol, contraseña, activo).
- Persistencia en SQLite (abacus.db) tabla rol_permisos_menu.
"""
import os
os.environ["QT_API"] = "pyside6"

from pathlib import Path
from typing import Any, Dict, List, Optional

from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtUiTools import QUiLoader
from PySide6.QtCore import QFile

from db.database import get_connection, hash_password
from db.permissions import SUPERADMIN_ONLY_ITEMS


class RolesPermisosDialog(QtWidgets.QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.ribbon_structure = None
        self.current_user_data = None
        self._perm_role_es_superadmin = False

        # Cargar UI
        self.cargar_ui()

        # Cargar datos
        self.load_ribbon_structure()
        self.load_roles()
        self.load_users()
        self.load_perm_roles_combo()

    def cargar_ui(self):
        ruta_ui = Path(__file__).resolve().parent / "roles_permisos_dialog.ui"
        if not ruta_ui.exists():
            raise FileNotFoundError(f"No se encontró el archivo UI en: {ruta_ui}")

        loader = QUiLoader()
        ui_file = QFile(str(ruta_ui))
        if not ui_file.open(QFile.OpenModeFlag.ReadOnly):
            raise RuntimeError(f"No se pudo abrir {ruta_ui}: {ui_file.errorString()}")

        self.ui = loader.load(ui_file, self)
        ui_file.close()

        # Copiar propiedades
        self.setWindowTitle(self.ui.windowTitle())
        self.resize(self.ui.size())
        self.setLayout(self.ui.layout())

        # Conexiones
        self.ui.listRoles.currentItemChanged.connect(self.on_role_selected)
        self.ui.btnNewRole.clicked.connect(self.new_role)
        self.ui.btnEditRole.clicked.connect(self.edit_role)
        self.ui.btnDeleteRole.clicked.connect(self.delete_role)
        self.ui.btnSaveRole.clicked.connect(self.save_role)
        self.ui.btnCancelRole.clicked.connect(self.cancel_role_edit)

        self.ui.comboPermRole.currentIndexChanged.connect(self.on_perm_role_changed)
        self.ui.treePermissions.itemChanged.connect(self.on_tree_item_changed)
        self.ui.btnExpandAll.clicked.connect(self.ui.treePermissions.expandAll)
        self.ui.btnCollapseAll.clicked.connect(self.ui.treePermissions.collapseAll)
        self.ui.btnSavePermissions.clicked.connect(self.save_permissions)

        self.ui.tableUsers.currentItemChanged.connect(self.on_user_selected)
        self.ui.btnNewUser.clicked.connect(self.new_user)
        self.ui.btnEditUser.clicked.connect(self.edit_user)
        self.ui.btnDeleteUser.clicked.connect(self.delete_user)
        self.ui.btnSaveUser.clicked.connect(self.save_user)
        self.ui.btnCancelUser.clicked.connect(self.cancel_user_edit)

        self.ui.btnClose.clicked.connect(self.accept)

        # Configuración inicial
        self.ui.treePermissions.setColumnWidth(0, 520)
        self.ui.treePermissions.setColumnWidth(1, 90)
        self.ui.treePermissions.setColumnWidth(2, 100)

        self.ui.tableUsers.setColumnCount(5)
        self.ui.tableUsers.setHorizontalHeaderLabels(["ID", "Usuario", "Nombre Completo", "Rol", "Activo"])
        self.ui.tableUsers.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
        self.ui.tableUsers.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.SingleSelection)
        self.ui.tableUsers.horizontalHeader().setStretchLastSection(True)
        self.ui.tableUsers.setColumnHidden(0, True)

        self.role_edit_mode = False
        self.user_edit_mode = False
        self.set_role_form_enabled(False)
        self.set_user_form_enabled(False)

    def load_ribbon_structure(self):
        """Carga la estructura del ribbon desde config_loader."""
        from ui.config_loader import load_ribbon_structure
        self.ribbon_structure = load_ribbon_structure()

    # ==================== ROLES ====================
    def set_role_form_enabled(self, enabled: bool):
        self.ui.txtRoleNombre.setEnabled(enabled)
        self.ui.txtRoleDescripcion.setEnabled(enabled)
        self.ui.chkRoleSuperadmin.setEnabled(enabled)
        self.ui.btnSaveRole.setEnabled(enabled)
        self.ui.btnCancelRole.setEnabled(enabled)
        self.ui.btnNewRole.setEnabled(not enabled)
        self.ui.btnEditRole.setEnabled(not enabled and self.ui.listRoles.currentItem() is not None)
        self.ui.btnDeleteRole.setEnabled(not enabled and self.ui.listRoles.currentItem() is not None)
        self.ui.listRoles.setEnabled(not enabled)

    def load_roles(self):
        self.ui.listRoles.clear()
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT id, nombre, descripcion, es_superadmin FROM roles ORDER BY nombre")
        self.roles_data = cursor.fetchall()
        conn.close()

        for row in self.roles_data:
            item = QtWidgets.QListWidgetItem(
                f"{row['nombre']} {'👑' if row['es_superadmin'] else ''}"
            )
            item.setData(QtCore.Qt.ItemDataRole.UserRole, row["id"])
            self.ui.listRoles.addItem(item)

    def on_role_selected(self, current, previous):
        if current:
            role_id = current.data(QtCore.Qt.ItemDataRole.UserRole)
            self.load_role_details(role_id)
            self.ui.btnEditRole.setEnabled(True)
            self.ui.btnDeleteRole.setEnabled(True)
            if self.ui.tabWidget.currentIndex() == 1:
                self.load_permissions_tree()
        else:
            self.clear_role_form()
            self.ui.btnEditRole.setEnabled(False)
            self.ui.btnDeleteRole.setEnabled(False)

    def load_role_details(self, role_id):
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT id, nombre, descripcion, es_superadmin FROM roles WHERE id = ?", (role_id,))
        role = cursor.fetchone()
        conn.close()
        if role:
            self.ui.txtRoleId.setText(str(role["id"]))
            self.ui.txtRoleNombre.setText(role["nombre"])
            self.ui.txtRoleDescripcion.setText(role["descripcion"] or "")
            self.ui.chkRoleSuperadmin.setChecked(bool(role["es_superadmin"]))

    def clear_role_form(self):
        self.ui.txtRoleId.clear()
        self.ui.txtRoleNombre.clear()
        self.ui.txtRoleDescripcion.clear()
        self.ui.chkRoleSuperadmin.setChecked(False)

    def new_role(self):
        self.clear_role_form()
        self.role_edit_mode = False
        self.set_role_form_enabled(True)
        self.ui.txtRoleNombre.setFocus()

    def edit_role(self):
        if self.ui.listRoles.currentItem():
            self.role_edit_mode = True
            self.set_role_form_enabled(True)
            self.ui.txtRoleNombre.setFocus()

    def cancel_role_edit(self):
        self.set_role_form_enabled(False)
        if self.ui.listRoles.currentItem():
            role_id = self.ui.listRoles.currentItem().data(QtCore.Qt.ItemDataRole.UserRole)
            self.load_role_details(role_id)

    def save_role(self):
        nombre = self.ui.txtRoleNombre.text().strip()
        descripcion = self.ui.txtRoleDescripcion.toPlainText().strip()
        es_superadmin = 1 if self.ui.chkRoleSuperadmin.isChecked() else 0

        if not nombre:
            QtWidgets.QMessageBox.warning(self, "Validación", "El nombre del rol es obligatorio.")
            return

        conn = get_connection()
        cursor = conn.cursor()
        try:
            if self.role_edit_mode:
                role_id = int(self.ui.txtRoleId.text())
                cursor.execute(
                    "UPDATE roles SET nombre = ?, descripcion = ?, es_superadmin = ? WHERE id = ?",
                    (nombre, descripcion, es_superadmin, role_id),
                )
            else:
                cursor.execute(
                    "INSERT INTO roles (nombre, descripcion, es_superadmin) VALUES (?, ?, ?)",
                    (nombre, descripcion, es_superadmin),
                )
            conn.commit()
            QtWidgets.QMessageBox.information(self, "Éxito", "Rol guardado correctamente.")
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Error", f"Error al guardar: {e}")
        finally:
            conn.close()

        self.load_roles()
        self.set_role_form_enabled(False)

    def delete_role(self):
        if not self.ui.listRoles.currentItem():
            return
        role_id = self.ui.listRoles.currentItem().data(QtCore.Qt.ItemDataRole.UserRole)
        role_name = self.ui.listRoles.currentItem().text().replace("👑", "").strip()

        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) as cnt FROM usuarios WHERE rol_id = ?", (role_id,))
        user_count = cursor.fetchone()["cnt"]
        conn.close()

        if user_count > 0:
            QtWidgets.QMessageBox.warning(
                self, "No se puede eliminar",
                f"El rol '{role_name}' está asignado a {user_count} usuario(s).\nReasigne los usuarios antes de eliminar el rol."
            )
            return

        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) as cnt FROM roles WHERE es_superadmin = 1")
        superadmin_count = cursor.fetchone()["cnt"]
        cursor.execute("SELECT es_superadmin FROM roles WHERE id = ?", (role_id,))
        is_super = cursor.fetchone()["es_superadmin"]
        conn.close()

        if is_super and superadmin_count <= 1:
            QtWidgets.QMessageBox.warning(self, "No permitido", "No se puede eliminar el único rol de Super Administrador.")
            return

        reply = QtWidgets.QMessageBox.question(
            self, "Confirmar Eliminación",
            f"¿Eliminar el rol '{role_name}'?\nEsta acción no se puede deshacer.",
            QtWidgets.QMessageBox.StandardButton.Yes | QtWidgets.QMessageBox.StandardButton.No,
        )
        if reply == QtWidgets.QMessageBox.StandardButton.Yes:
            conn = get_connection()
            cursor = conn.cursor()
            cursor.execute("DELETE FROM roles WHERE id = ?", (role_id,))
            conn.commit()
            conn.close()
            self.load_roles()
            self.clear_role_form()

    # ==================== MATRIZ DE PERMISOS ====================
    def load_perm_roles_combo(self):
        self.ui.comboPermRole.clear()
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT id, nombre, es_superadmin FROM roles ORDER BY nombre")
        for role in cursor.fetchall():
            display = f"{role['nombre']} {' (SuperAdmin)' if role['es_superadmin'] else ''}"
            self.ui.comboPermRole.addItem(display, role["id"])
        conn.close()

    def on_perm_role_changed(self, index):
        if index >= 0:
            role_id = self.ui.comboPermRole.currentData()
            role_name = self.ui.comboPermRole.currentText()
            self.ui.lblPermInfo.setText(f"Configurando permisos para: {role_name}")
            self.load_permissions_tree()

    def load_permissions_tree(self):
        self.ui.treePermissions.blockSignals(True)
        self.ui.treePermissions.clear()

        role_id = self.ui.comboPermRole.currentData()
        if not role_id:
            self.ui.treePermissions.blockSignals(False)
            return

        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT es_superadmin FROM roles WHERE id = ?", (role_id,))
        role_row = cursor.fetchone()
        self._perm_role_es_superadmin = bool(
            role_row and role_row["es_superadmin"] == 1
        )
        cursor.execute("SELECT item_id, visible, enabled FROM rol_permisos_menu WHERE rol_id = ?", (role_id,))
        perms = {
            row["item_id"]: {"visible": bool(row["visible"]), "enabled": bool(row["enabled"])}
            for row in cursor.fetchall()
        }
        conn.close()

        if self.ribbon_structure and "tabs" in self.ribbon_structure:
            self.build_permissions_tree_recursive(self.ui.treePermissions.invisibleRootItem(),
                                                   self.ribbon_structure["tabs"], perms)

        # Reflejar estados parciales reales (Checked/PartiallyChecked/Unchecked)
        # en padres aunque la BD solo almacene booleanos.
        root = self.ui.treePermissions.invisibleRootItem()
        for column in (1, 2):
            for i in range(root.childCount()):
                self._refresh_item_state(root.child(i), column)

        self.ui.treePermissions.blockSignals(False)

    def build_permissions_tree_recursive(self, parent_item, tabs_data, perms):
        # Fail-closed: lo ausente solo se considera concedido para superadmin.
        # Para cualquier otro rol, un elemento no configurado aparece desmarcado.
        perm_por_defecto = {
            "visible": self._perm_role_es_superadmin,
            "enabled": self._perm_role_es_superadmin,
        }
        for tab in tabs_data:
            tab_id = tab["id"]
            tab_title = tab["title"]

            tab_item = QtWidgets.QTreeWidgetItem(parent_item)
            tab_item.setText(0, f"📑 {tab_title}")
            tab_item.setData(0, QtCore.Qt.ItemDataRole.UserRole, {"type": "tab", "id": tab_id})
            tab_item.setFlags(tab_item.flags() | QtCore.Qt.ItemFlag.ItemIsUserCheckable | QtCore.Qt.ItemFlag.ItemIsEnabled)

            perm = perms.get(tab_id, perm_por_defecto)
            tab_item.setCheckState(1, QtCore.Qt.CheckState.Checked if perm["visible"] else QtCore.Qt.CheckState.Unchecked)
            tab_item.setCheckState(2, QtCore.Qt.CheckState.Checked if perm["enabled"] else QtCore.Qt.CheckState.Unchecked)

            for grupo in tab["panels"]:
                group_id = grupo["id"]
                group_title = grupo["title"]

                group_item = QtWidgets.QTreeWidgetItem(tab_item)
                group_item.setText(0, f"📁 {group_title}")
                group_item.setData(0, QtCore.Qt.ItemDataRole.UserRole, {"type": "group", "id": group_id})
                group_item.setFlags(group_item.flags() | QtCore.Qt.ItemFlag.ItemIsUserCheckable | QtCore.Qt.ItemFlag.ItemIsEnabled)

                perm = perms.get(group_id, perm_por_defecto)
                group_item.setCheckState(1, QtCore.Qt.CheckState.Checked if perm["visible"] else QtCore.Qt.CheckState.Unchecked)
                group_item.setCheckState(2, QtCore.Qt.CheckState.Checked if perm["enabled"] else QtCore.Qt.CheckState.Unchecked)

                for widget in grupo["widgets"]:
                    w_id = widget["id"]
                    w_text = widget["text"]
                    w_tag = widget["tag"]

                    icon = self.get_widget_icon(w_tag)
                    widget_item = QtWidgets.QTreeWidgetItem(group_item)
                    widget_item.setText(0, f"{icon} {w_text}")
                    widget_item.setData(0, QtCore.Qt.ItemDataRole.UserRole, {"type": w_tag, "id": w_id})
                    widget_item.setFlags(widget_item.flags() | QtCore.Qt.ItemFlag.ItemIsUserCheckable | QtCore.Qt.ItemFlag.ItemIsEnabled)

                    perm = perms.get(w_id, perm_por_defecto)
                    if (not self._perm_role_es_superadmin
                            and w_id in SUPERADMIN_ONLY_ITEMS):
                        # Acción reservada: no puede delegarse a otros roles.
                        perm = {"visible": False, "enabled": False}
                        w_text = f"{w_text} (solo SuperAdmin)"
                        widget_item.setText(0, f"{icon} {w_text}")
                    widget_item.setCheckState(1, QtCore.Qt.CheckState.Checked if perm["visible"] else QtCore.Qt.CheckState.Unchecked)
                    widget_item.setCheckState(2, QtCore.Qt.CheckState.Checked if perm["enabled"] else QtCore.Qt.CheckState.Unchecked)

                    # Subítems (dentro de menús)
                    if w_tag == "menu" and widget.get("items"):
                        for sub_item in widget["items"]:
                            s_id = sub_item["id"]
                            s_text = sub_item["text"]
                            s_tag = sub_item.get("tag", "button")
                            sub_item_widget = QtWidgets.QTreeWidgetItem(widget_item)
                            sub_item_widget.setText(0, f"  📄 {s_text}")
                            sub_item_widget.setData(0, QtCore.Qt.ItemDataRole.UserRole, {"type": s_tag, "id": s_id})
                            sub_item_widget.setFlags(sub_item_widget.flags() | QtCore.Qt.ItemFlag.ItemIsUserCheckable | QtCore.Qt.ItemFlag.ItemIsEnabled)

                            perm = perms.get(s_id, perm_por_defecto)
                            sub_item_widget.setCheckState(1, QtCore.Qt.CheckState.Checked if perm["visible"] else QtCore.Qt.CheckState.Unchecked)
                            sub_item_widget.setCheckState(2, QtCore.Qt.CheckState.Checked if perm["enabled"] else QtCore.Qt.CheckState.Unchecked)

    def get_widget_icon(self, tag):
        icons = {"button": "🔘", "menu": "▼", "separator": "⋮", "item": "📄"}
        return icons.get(tag, "⬜")

    def on_tree_item_changed(self, item, column):
        if column not in (1, 2):
            return
        state = item.checkState(column)
        self.propagate_to_children(item, column, state)
        self.update_parent_state(item, column)

    def propagate_to_children(self, parent_item, column, state):
        for i in range(parent_item.childCount()):
            child = parent_item.child(i)
            child.setCheckState(column, state)
            self.propagate_to_children(child, column, state)

    def _compute_parent_state(self, parent_item, column):
        """Estado agregado de un padre a partir de sus hijos."""
        checked_count = 0
        unchecked_count = 0
        partial_count = 0
        for i in range(parent_item.childCount()):
            sibling = parent_item.child(i)
            state = sibling.checkState(column)
            if state == QtCore.Qt.CheckState.Checked:
                checked_count += 1
            elif state == QtCore.Qt.CheckState.Unchecked:
                unchecked_count += 1
            elif state == QtCore.Qt.CheckState.PartiallyChecked:
                partial_count += 1
        if partial_count > 0 or (checked_count > 0 and unchecked_count > 0):
            return QtCore.Qt.CheckState.PartiallyChecked
        if checked_count > 0:
            return QtCore.Qt.CheckState.Checked
        return QtCore.Qt.CheckState.Unchecked

    def _refresh_item_state(self, item, column):
        """Recalcula de abajo hacia arriba el estado de todos los padres."""
        for i in range(item.childCount()):
            self._refresh_item_state(item.child(i), column)
        if item.childCount() > 0:
            item.setCheckState(column, self._compute_parent_state(item, column))

    def update_parent_state(self, child_item, column):
        parent = child_item.parent()
        if not parent:
            return
        parent.setCheckState(column, self._compute_parent_state(parent, column))
        self.update_parent_state(parent, column)

    def save_permissions(self):
        role_id = self.ui.comboPermRole.currentData()
        if not role_id:
            QtWidgets.QMessageBox.warning(self, "Advertencia", "Seleccione un rol primero.")
            return

        permissions = []
        self.collect_permissions_from_tree(self.ui.treePermissions.invisibleRootItem(), permissions)

        conn = get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute("DELETE FROM rol_permisos_menu WHERE rol_id = ?", (role_id,))
            for item_id, visible, enabled in permissions:
                cursor.execute(
                    "INSERT INTO rol_permisos_menu (rol_id, item_id, visible, enabled) VALUES (?, ?, ?, ?)",
                    (role_id, item_id, 1 if visible else 0, 1 if enabled else 0),
                )
            conn.commit()
            QtWidgets.QMessageBox.information(self, "Éxito", "Permisos guardados correctamente.")
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Error", f"Error al guardar permisos: {e}")
        finally:
            conn.close()

    def collect_permissions_from_tree(self, parent_item, permissions_list):
        for i in range(parent_item.childCount()):
            item = parent_item.child(i)
            data = item.data(0, QtCore.Qt.ItemDataRole.UserRole)
            if data and "id" in data:
                item_id = data["id"]
                visible = item.checkState(1) == QtCore.Qt.CheckState.Checked
                enabled = item.checkState(2) == QtCore.Qt.CheckState.Checked
                permissions_list.append((item_id, visible, enabled))
            self.collect_permissions_from_tree(item, permissions_list)

    # ==================== USUARIOS ====================
    def load_user_roles_combo(self):
        self.ui.comboUserRole.clear()
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT id, nombre FROM roles ORDER BY nombre")
        for row in cursor.fetchall():
            self.ui.comboUserRole.addItem(row["nombre"], row["id"])
        conn.close()

    def load_users(self):
        self.ui.tableUsers.setRowCount(0)
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT u.id, u.username, u.nombre_completo, r.nombre as rol_nombre, u.activo
            FROM usuarios u
            JOIN roles r ON u.rol_id = r.id
            ORDER BY u.username
        """)
        users = cursor.fetchall()
        conn.close()

        self.ui.tableUsers.setRowCount(len(users))
        for row_idx, user in enumerate(users):
            self.ui.tableUsers.setItem(row_idx, 0, QtWidgets.QTableWidgetItem(str(user["id"])))
            self.ui.tableUsers.setItem(row_idx, 1, QtWidgets.QTableWidgetItem(user["username"]))
            self.ui.tableUsers.setItem(row_idx, 2, QtWidgets.QTableWidgetItem(user["nombre_completo"]))
            self.ui.tableUsers.setItem(row_idx, 3, QtWidgets.QTableWidgetItem(user["rol_nombre"]))
            activo_item = QtWidgets.QTableWidgetItem("✅ Sí" if user["activo"] else "❌ No")
            activo_item.setTextAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
            self.ui.tableUsers.setItem(row_idx, 4, activo_item)

    def on_user_selected(self, current, previous):
        if current:
            row = current.row()
            user_id = int(self.ui.tableUsers.item(row, 0).text())
            self.load_user_details(user_id)
            self.ui.btnEditUser.setEnabled(True)
            self.ui.btnDeleteUser.setEnabled(True)
        else:
            self.clear_user_form()
            self.ui.btnEditUser.setEnabled(False)
            self.ui.btnDeleteUser.setEnabled(False)

    def load_user_details(self, user_id):
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT id, username, nombre_completo, rol_id, activo FROM usuarios WHERE id = ?", (user_id,))
        user = cursor.fetchone()
        conn.close()
        if user:
            self.ui.txtUserId.setText(str(user["id"]))
            self.ui.txtUsername.setText(user["username"])
            self.ui.txtNombreCompleto.setText(user["nombre_completo"])
            self.ui.txtPassword.clear()
            self.ui.txtPasswordConfirm.clear()
            for i in range(self.ui.comboUserRole.count()):
                if self.ui.comboUserRole.itemData(i) == user["rol_id"]:
                    self.ui.comboUserRole.setCurrentIndex(i)
                    break
            self.ui.chkUserActivo.setChecked(bool(user["activo"]))

    def clear_user_form(self):
        self.ui.txtUserId.clear()
        self.ui.txtUsername.clear()
        self.ui.txtNombreCompleto.clear()
        self.ui.txtPassword.clear()
        self.ui.txtPasswordConfirm.clear()
        self.ui.comboUserRole.setCurrentIndex(0)
        self.ui.chkUserActivo.setChecked(True)

    def set_user_form_enabled(self, enabled: bool):
        self.ui.txtUsername.setEnabled(enabled)
        self.ui.txtNombreCompleto.setEnabled(enabled)
        self.ui.txtPassword.setEnabled(enabled)
        self.ui.txtPasswordConfirm.setEnabled(enabled)
        self.ui.comboUserRole.setEnabled(enabled)
        self.ui.chkUserActivo.setEnabled(enabled)
        self.ui.btnSaveUser.setEnabled(enabled)
        self.ui.btnCancelUser.setEnabled(enabled)
        self.ui.btnNewUser.setEnabled(not enabled)
        self.ui.btnEditUser.setEnabled(not enabled and self.ui.tableUsers.currentRow() >= 0)
        self.ui.btnDeleteUser.setEnabled(not enabled and self.ui.tableUsers.currentRow() >= 0)
        self.ui.tableUsers.setEnabled(not enabled)

    def new_user(self):
        self.clear_user_form()
        self.user_edit_mode = False
        self.set_user_form_enabled(True)
        self.ui.txtUsername.setFocus()

    def edit_user(self):
        if self.ui.tableUsers.currentRow() >= 0:
            self.user_edit_mode = True
            self.set_user_form_enabled(True)
            self.ui.txtNombreCompleto.setFocus()

    def cancel_user_edit(self):
        self.set_user_form_enabled(False)
        if self.ui.tableUsers.currentRow() >= 0:
            user_id = int(self.ui.tableUsers.item(self.ui.tableUsers.currentRow(), 0).text())
            self.load_user_details(user_id)

    def save_user(self):
        username = self.ui.txtUsername.text().strip()
        nombre_completo = self.ui.txtNombreCompleto.text().strip()
        password = self.ui.txtPassword.text()
        password_confirm = self.ui.txtPasswordConfirm.text()
        rol_id = self.ui.comboUserRole.currentData()
        activo = 1 if self.ui.chkUserActivo.isChecked() else 0

        if not username:
            QtWidgets.QMessageBox.warning(self, "Validación", "El nombre de usuario es obligatorio.")
            return
        if not nombre_completo:
            QtWidgets.QMessageBox.warning(self, "Validación", "El nombre completo es obligatorio.")
            return
        if not rol_id:
            QtWidgets.QMessageBox.warning(self, "Validación", "Debe asignar un rol al usuario.")
            return
        if password and password != password_confirm:
            QtWidgets.QMessageBox.warning(self, "Validación", "Las contraseñas no coinciden.")
            return

        conn = get_connection()
        cursor = conn.cursor()
        try:
            if self.user_edit_mode:
                user_id = int(self.ui.txtUserId.text())
                if password:
                    password_hash = hash_password(password)
                    cursor.execute(
                        "UPDATE usuarios SET username = ?, nombre_completo = ?, password_hash = ?, rol_id = ?, activo = ? WHERE id = ?",
                        (username, nombre_completo, password_hash, rol_id, activo, user_id),
                    )
                else:
                    cursor.execute(
                        "UPDATE usuarios SET username = ?, nombre_completo = ?, rol_id = ?, activo = ? WHERE id = ?",
                        (username, nombre_completo, rol_id, activo, user_id),
                    )
            else:
                if not password:
                    QtWidgets.QMessageBox.warning(self, "Validación", "La contraseña es obligatoria para usuarios nuevos.")
                    return
                password_hash = hash_password(password)
                cursor.execute(
                    "INSERT INTO usuarios (username, nombre_completo, password_hash, rol_id, activo) VALUES (?, ?, ?, ?, ?)",
                    (username, nombre_completo, password_hash, rol_id, activo),
                )
            conn.commit()
            QtWidgets.QMessageBox.information(self, "Éxito", "Usuario guardado correctamente.")
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Error", f"Error al guardar: {e}")
        finally:
            conn.close()

        self.load_users()
        self.set_user_form_enabled(False)

    def delete_user(self):
        if self.ui.tableUsers.currentRow() < 0:
            return
        row = self.ui.tableUsers.currentRow()
        user_id = int(self.ui.tableUsers.item(row, 0).text())
        username = self.ui.tableUsers.item(row, 1).text()

        if self.current_user_data and self.current_user_data.get("id") == user_id:
            QtWidgets.QMessageBox.warning(self, "No permitido", "No puede eliminar su propio usuario mientras está conectado.")
            return

        reply = QtWidgets.QMessageBox.question(
            self, "Confirmar Eliminación",
            f"¿Eliminar el usuario '{username}'?\nEsta acción no se puede deshacer.",
            QtWidgets.QMessageBox.StandardButton.Yes | QtWidgets.QMessageBox.StandardButton.No,
        )
        if reply == QtWidgets.QMessageBox.StandardButton.Yes:
            conn = get_connection()
            cursor = conn.cursor()
            cursor.execute("DELETE FROM usuarios WHERE id = ?", (user_id,))
            conn.commit()
            conn.close()
            self.load_users()
            self.clear_user_form()


if __name__ == "__main__":
    import sys
    app = QtWidgets.QApplication(sys.argv)

    from ui.config_loader import load_ribbon_structure
    structure = load_ribbon_structure()

    user_data = {"id": 1, "username": "admin", "nombre_completo": "Administrador", "rol_id": 1, "es_superadmin": 1}

    dialog = RolesPermisosDialog()
    dialog.show()
    sys.exit(app.exec())