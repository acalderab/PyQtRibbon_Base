"""Pruebas de la política de permisos, semilla/migración SQLite y runtime Qt.

Se ejecutan sin pantalla real (Qt offscreen) y sin tocar la ``abacus.db`` del
proyecto: cada prueba usa una base temporal propia.
"""
from __future__ import annotations

import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_API"] = "pyside6"

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6 import QtCore, QtWidgets  # noqa: E402

import db.database as db_module  # noqa: E402
from db.permissions import (  # noqa: E402
    build_default_permission_rows,
    iter_permission_nodes,
    permission_ids,
)
from ui.config_loader import load_ribbon_structure  # noqa: E402
from ui.main_window import MainWindow  # noqa: E402
from ui.roles_permisos_dialog import RolesPermisosDialog  # noqa: E402

EXPECTED_TABS = {
    "Administrador": [
        "Firma y Clientes",
        "Contabilidad (VEN-NIF)",
        "Impuestos (SENIAT)",
        "Operaciones y Tesorería",
        "Nómina (LOTTT)",
        "Informes y Utilidades",
    ],
    "Operador": [
        "Firma y Clientes",
        "Contabilidad (VEN-NIF)",
        "Impuestos (SENIAT)",
        "Informes y Utilidades",
    ],
    "Consulta": [
        "Firma y Clientes",
        "Informes y Utilidades",
    ],
}
# Total de controles de primer nivel construidos por MainWindow (botones+menús).
TOTAL_CONTROLS = 61
SHOWN_CONTROLS = {"Administrador": 61, "Operador": 42, "Consulta": 19}


def _structure():
    return load_ribbon_structure()


class PermissionPolicyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.structure = _structure()

    def _rows(self, role_name):
        rows = build_default_permission_rows(self.structure, role_name)
        return {item_id: (visible, enabled) for item_id, visible, enabled in rows}

    def test_catalogo_actual_solo_elementos_reales(self):
        ids = permission_ids(self.structure)
        self.assertEqual(len(ids), 95)  # 6 tabs + 22 grupos + 61 widgets + 6 subítems
        self.assertEqual(len(ids), len(set(ids)))
        for obsoleto in ("tab_admin", "btn_guardar", "sep_1", ""):
            self.assertNotIn(obsoleto, ids)
        self.assertIn("btn_gestion_usuarios", ids)
        tipos = dict(iter_permission_nodes(self.structure))
        self.assertEqual(tipos["tab_firma_clientes"], "tab")
        self.assertEqual(tipos["pnl_seguridad"], "group")
        self.assertEqual(tipos["btn_gestion_usuarios"], "button")
        self.assertEqual(tipos["dd_estados_financieros"], "menu")
        self.assertEqual(tipos["itm_estado_situacion"], "button")

    def test_matriz_por_defecto_completa_para_cada_rol(self):
        esperados = permission_ids(self.structure)
        for role_name in EXPECTED_TABS:
            with self.subTest(role=role_name):
                rows = build_default_permission_rows(self.structure, role_name)
                self.assertEqual([r[0] for r in rows], esperados)
                self.assertEqual(len({r[0] for r in rows}), len(rows))

    def test_administrador_acceso_total(self):
        perms = self._rows("Administrador")
        self.assertTrue(all(perms[item_id] == (True, True) for item_id in perms))

    def test_operador_por_defecto_respeta_pestanas_y_accion_reservada(self):
        perms = self._rows("Operador")
        # Botones hoja de pestañas visibles: activos salvo la gestión reservada.
        self.assertEqual(perms["btn_selector_empresa"], (True, True))
        self.assertEqual(perms["btn_gestion_usuarios"], (False, False))
        self.assertEqual(perms["itm_estado_situacion"], (True, True))
        # Pestañas ocultas: ocultas pero con "enabled" marcado, como en la matriz guardada.
        self.assertEqual(perms["tab_operaciones"], (False, True))
        self.assertEqual(perms["btn_proveedores"], (False, True))
        self.assertEqual(perms["btn_dashboard_cliente"], (True, True))
        # El padre queda parcial (se persiste como False); los hijos gobiernan.
        self.assertEqual(perms["pnl_seguridad"], (False, False))
        self.assertEqual(perms["tab_firma_clientes"], (False, False))

    def test_consulta_por_defecto_respeta_pestanas_y_accion_reservada(self):
        perms = self._rows("Consulta")
        self.assertEqual(perms["btn_selector_empresa"], (True, True))
        self.assertEqual(perms["btn_gestion_usuarios"], (False, False))
        self.assertEqual(perms["btn_dashboard_cliente"], (True, True))
        self.assertEqual(perms["tab_contabilidad"], (False, True))
        self.assertEqual(perms["btn_catalogo_cuentas"], (False, True))
        self.assertEqual(perms["tab_impuestos"], (False, True))
        self.assertEqual(perms["tab_operaciones"], (False, True))

    def test_rol_desconocido_no_tiene_matriz_automatica(self):
        with self.assertRaises(ValueError):
            build_default_permission_rows(self.structure, "Invitado")


class DatabaseTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="ribbon_test_db_")
        self._old_db_path = db_module.DB_PATH
        db_module.DB_PATH = os.path.join(self.tmp.name, "abacus.db")
        self.db_path = db_module.DB_PATH

    def tearDown(self):
        db_module.DB_PATH = self._old_db_path
        self.tmp.cleanup()

    def execute(self, sql, params=()):
        conn = sqlite3.connect(self.db_path)
        try:
            conn.execute("PRAGMA foreign_keys = ON;")
            conn.execute(sql, params)
            conn.commit()
        finally:
            conn.close()

    def execute_script(self, script):
        conn = sqlite3.connect(self.db_path)
        try:
            conn.executescript(script)
            conn.commit()
        finally:
            conn.close()

    def scalar(self, sql, params=()):
        conn = sqlite3.connect(self.db_path)
        try:
            return conn.execute(sql, params).fetchone()[0]
        finally:
            conn.close()

    def role_id(self, name):
        return self.scalar("SELECT id FROM roles WHERE nombre = ?", (name,))

    def load_user(self, username):
        conn = db_module.get_connection()
        try:
            row = conn.execute(
                """
                SELECT u.*, r.nombre AS rol_nombre, r.es_superadmin
                FROM usuarios u JOIN roles r ON u.rol_id = r.id
                WHERE u.username = ?
                """,
                (username,),
            ).fetchone()
        finally:
            conn.close()
        self.assertIsNotNone(row, f"Usuario de prueba inexistente: {username}")
        return dict(row)


class DatabasePermissionsTests(DatabaseTestCase):
    def test_base_nueva_siembra_matrices_explicitadas_vigentes(self):
        db_module.init_db()

        self.assertEqual(self.scalar("SELECT COUNT(*) FROM roles"), 3)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM usuarios"), 3)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM rol_permisos_menu"), 285)

        for role_name in EXPECTED_TABS:
            rid = self.role_id(role_name)
            self.assertEqual(
                self.scalar("SELECT COUNT(*) FROM rol_permisos_menu WHERE rol_id=?", (rid,)),
                95,
            )

        self.assertEqual(
            self.scalar(
                "SELECT COUNT(*) FROM rol_permisos_menu WHERE item_id IN ('tab_admin','btn_guardar','sep_1','')"
            ),
            0,
        )
        # Todos los item_id almacenados pertenecen al XML actual.
        vigentes = set(permission_ids(_structure()))
        conn = sqlite3.connect(self.db_path)
        try:
            almacenados = {row[0] for row in conn.execute("SELECT DISTINCT item_id FROM rol_permisos_menu")}
        finally:
            conn.close()
        self.assertEqual(almacenados, vigentes)

        admin_id = self.role_id("Administrador")
        self.assertEqual(
            self.scalar(
                "SELECT COUNT(*) FROM rol_permisos_menu WHERE rol_id=? AND visible=1 AND enabled=1",
                (admin_id,),
            ),
            95,
        )
        operador_id = self.role_id("Operador")
        self.assertEqual(
            self.scalar(
                "SELECT COUNT(*) FROM rol_permisos_menu WHERE rol_id=? AND visible=1 AND enabled=1",
                (operador_id,),
            ),
            # 66 filas (hojas activas + padres completamente marcados);
            # los padres parciales se persisten como False.
            66,
        )
        self.assertEqual(
            self.scalar(
                "SELECT visible || ',' || enabled FROM rol_permisos_menu WHERE rol_id=? AND item_id='btn_gestion_usuarios'",
                (operador_id,),
            ),
            "0,0",
        )
        consulta_id = self.role_id("Consulta")
        self.assertEqual(
            self.scalar(
                "SELECT COUNT(*) FROM rol_permisos_menu WHERE rol_id=? AND visible=1 AND enabled=1",
                (consulta_id,),
            ),
            # 26 filas completamente marcadas; el resto son hojas ocultas,
            # padres parciales o la acción reservada.
            26,
        )

    def test_init_db_es_idempotente_y_respeta_denegacion_total_intencional(self):
        db_module.init_db()
        operador_id = self.role_id("Operador")
        # El administrador desmarca todo para Operador y guarda: 95 filas válidas en 0.
        self.execute(
            "UPDATE rol_permisos_menu SET visible=0, enabled=0 WHERE rol_id=?",
            (operador_id,),
        )
        db_module.init_db()
        db_module.init_db()

        self.assertEqual(
            self.scalar(
                "SELECT COUNT(*) FROM rol_permisos_menu WHERE rol_id=? AND visible=0 AND enabled=0",
                (operador_id,),
            ),
            95,
        )
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM rol_permisos_menu"), 285)

    def test_init_db_migra_semilla_antigua_con_ids_obsoletos(self):
        db_module.init_db()
        # Simular exactamente la BD creada por v2024.12.0/v2024.12.1.
        self.execute_script(
            """
            DELETE FROM rol_permisos_menu;
            INSERT INTO rol_permisos_menu (rol_id,item_id,visible,enabled)
                VALUES (2,'tab_admin',0,0);
            INSERT INTO rol_permisos_menu (rol_id,item_id,visible,enabled)
                VALUES (3,'tab_admin',0,0);
            INSERT INTO rol_permisos_menu (rol_id,item_id,visible,enabled)
                VALUES (3,'btn_guardar',1,0);
            """
        )
        db_module.init_db()

        self.assertEqual(self.scalar("SELECT COUNT(*) FROM rol_permisos_menu"), 285)
        self.assertEqual(
            self.scalar(
                "SELECT COUNT(*) FROM rol_permisos_menu WHERE item_id IN ('tab_admin','btn_guardar')"
            ),
            0,
        )
        for role_name in EXPECTED_TABS:
            rid = self.role_id(role_name)
            self.assertEqual(
                self.scalar("SELECT COUNT(*) FROM rol_permisos_menu WHERE rol_id=?", (rid,)),
                95,
            )

    def test_rol_personalizado_no_se_autoconcede_permisos(self):
        db_module.init_db()
        self.execute(
            "INSERT INTO roles (nombre, descripcion, es_superadmin) VALUES ('Invitado','Solo lectura',0)"
        )
        invitado_id = self.role_id("Invitado")
        db_module.init_db()
        self.assertEqual(
            self.scalar("SELECT COUNT(*) FROM rol_permisos_menu WHERE rol_id=?", (invitado_id,)),
            0,
        )


class RibbonRuntimeTests(DatabaseTestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def setUp(self):
        super().setUp()
        db_module.init_db()

    def _window(self, user_data):
        window = MainWindow(user_data=user_data)
        window.show()
        self.app.processEvents()
        self.addCleanup(window.close)
        return window

    def _snapshot(self, window):
        tab_bar = window.ribbon.tabBar()
        tabs = [tab_bar.tabText(i) for i in range(tab_bar.count()) if tab_bar.isTabVisible(i)]
        controls = {}
        actions = {}
        for tab in window.estructura_menu:
            for group in tab["grupos"]:
                for ctrl in group["controles"]:
                    controls[ctrl["id"]] = {
                        "shown": not ctrl["widget"].isHidden(),
                        "enabled": ctrl["widget"].isEnabled(),
                        "tab": tab["id"],
                    }
                    for sub in ctrl["subitems"]:
                        actions[sub["id"]] = {
                            "shown": sub["action"].isVisible(),
                            "enabled": sub["action"].isEnabled(),
                        }
        return {"tabs": tabs, "controls": controls, "actions": actions}

    def test_admin_ve_todo_en_base_nueva(self):
        snap = self._snapshot(self._window(self.load_user("admin")))
        self.assertEqual(snap["tabs"], EXPECTED_TABS["Administrador"])
        self.assertEqual(len(snap["controls"]), TOTAL_CONTROLS)
        self.assertEqual(sum(c["shown"] for c in snap["controls"].values()), TOTAL_CONTROLS)
        self.assertTrue(all(c["enabled"] for c in snap["controls"].values()))
        self.assertEqual(len(snap["actions"]), 6)
        self.assertTrue(all(a["shown"] and a["enabled"] for a in snap["actions"].values()))
        self.assertTrue(snap["controls"]["btn_gestion_usuarios"]["shown"])
        self.assertTrue(snap["controls"]["btn_gestion_usuarios"]["enabled"])

    def test_roles_por_defecto_ven_solo_su_menu(self):
        for username, role_name in (("operador", "Operador"), ("consulta", "Consulta")):
            with self.subTest(user=username):
                snap = self._snapshot(self._window(self.load_user(username)))
                self.assertEqual(snap["tabs"], EXPECTED_TABS[role_name])
                shown = [cid for cid, c in snap["controls"].items() if c["shown"]]
                self.assertEqual(len(shown), SHOWN_CONTROLS[role_name])
                self.assertNotIn("btn_gestion_usuarios", shown)
                self.assertTrue(all(snap["controls"][cid]["enabled"] for cid in shown))
                if username == "operador":
                    self.assertEqual(snap["actions"]["itm_estado_situacion"], {"shown": True, "enabled": True})
                else:
                    self.assertFalse(snap["controls"]["dd_estados_financieros"]["shown"])
                    self.assertFalse(snap["controls"]["btn_catalogo_cuentas"]["shown"])

    def test_rol_sin_permisos_queda_denegado_no_acceso_total(self):
        self.execute(
            "INSERT INTO roles (nombre, descripcion, es_superadmin) VALUES ('Invitado','Solo lectura',0)"
        )
        invitado_id = self.role_id("Invitado")
        # Aunque se reinicie la app, un rol personalizado sin filas sigue sin permisos.
        db_module.init_db()
        user = {
            "id": 99,
            "username": "invitado",
            "nombre_completo": "Usuario Invitado",
            "rol_id": invitado_id,
            "rol_nombre": "Invitado",
            "es_superadmin": 0,
            "activo": 1,
        }
        snap = self._snapshot(self._window(user))
        self.assertEqual(snap["tabs"], [])
        self.assertEqual(len(snap["controls"]), TOTAL_CONTROLS)
        self.assertEqual(sum(c["shown"] for c in snap["controls"].values()), 0)

    def test_denegacion_total_intencional_no_se_convierte_en_acceso_total(self):
        operador_id = self.role_id("Operador")
        self.execute(
            "UPDATE rol_permisos_menu SET visible=0, enabled=0 WHERE rol_id=?",
            (operador_id,),
        )
        # Antes el fallback "if not ids_permitidos: '*'" concedía todo aquí.
        db_module.init_db()
        snap = self._snapshot(self._window(self.load_user("operador")))
        self.assertEqual(snap["tabs"], [])
        self.assertEqual(sum(c["shown"] for c in snap["controls"].values()), 0)

    def test_superadmin_depende_del_flag_en_bd_no_del_id_1(self):
        # Un rol con id=1 pero sin flag ni filas NO debe tener bypass.
        self.execute("UPDATE roles SET es_superadmin=0 WHERE id=1")
        self.execute("DELETE FROM rol_permisos_menu WHERE rol_id=1")
        snap = self._snapshot(self._window(self.load_user("admin")))
        self.assertEqual(snap["tabs"], [])
        self.assertEqual(sum(c["shown"] for c in snap["controls"].values()), 0)

        # Un rol con id distinto de 1 y es_superadmin=1 en BD sí tiene acceso total,
        # aunque user_data traiga un flag obsoleto en 0.
        self.execute(
            "INSERT INTO roles (nombre, descripcion, es_superadmin) VALUES ('Auditor','Auditoría',1)"
        )
        auditor_id = self.role_id("Auditor")
        user = {
            "id": 98,
            "username": "auditor",
            "nombre_completo": "Usuario Auditor",
            "rol_id": auditor_id,
            "rol_nombre": "Auditor",
            "es_superadmin": 0,
            "activo": 1,
        }
        snap = self._snapshot(self._window(user))
        self.assertEqual(snap["tabs"], EXPECTED_TABS["Administrador"])
        self.assertEqual(sum(c["shown"] for c in snap["controls"].values()), TOTAL_CONTROLS)
        self.assertTrue(snap["controls"]["btn_gestion_usuarios"]["shown"])

    def test_visible_deshabilitado_se_muestra_pero_no_se_acciona(self):
        operador_id = self.role_id("Operador")
        self.execute(
            "UPDATE rol_permisos_menu SET visible=1, enabled=0 WHERE rol_id=? AND item_id='btn_selector_empresa'",
            (operador_id,),
        )
        snap = self._snapshot(self._window(self.load_user("operador")))
        self.assertTrue(snap["controls"]["btn_selector_empresa"]["shown"])
        self.assertFalse(snap["controls"]["btn_selector_empresa"]["enabled"])
        self.assertEqual(snap["tabs"], EXPECTED_TABS["Operador"])
        self.assertTrue(snap["controls"]["btn_ficha_clientes"]["enabled"])

    def test_menu_con_hijos_parciales_sigue_visible_y_habilita_solo_permitidos(self):
        operador_id = self.role_id("Operador")
        # Simular lo que guarda el diálogo cuando el padre queda parcial:
        # estado del menú padre en False y estados reales en sus subítems.
        self.execute(
            "UPDATE rol_permisos_menu SET visible=0, enabled=0 WHERE rol_id=? AND item_id='dd_estados_financieros'",
            (operador_id,),
        )
        self.execute(
            "UPDATE rol_permisos_menu SET visible=0, enabled=0 WHERE rol_id=? AND item_id IN "
            "('itm_flujo_efectivo','itm_movimiento_patrimonio','itm_notas_eeff','itm_consolidacion_eeff')",
            (operador_id,),
        )
        self.execute(
            "UPDATE rol_permisos_menu SET visible=1, enabled=0 WHERE rol_id=? AND item_id='itm_estado_resultados'",
            (operador_id,),
        )
        # itm_estado_situacion permanece visible=1, enabled=1.
        snap = self._snapshot(self._window(self.load_user("operador")))
        menu = snap["controls"]["dd_estados_financieros"]
        self.assertTrue(menu["shown"])
        self.assertTrue(menu["enabled"])
        self.assertEqual(snap["actions"]["itm_estado_situacion"], {"shown": True, "enabled": True})
        self.assertEqual(snap["actions"]["itm_estado_resultados"], {"shown": True, "enabled": False})
        for hidden in ("itm_flujo_efectivo", "itm_movimiento_patrimonio", "itm_notas_eeff", "itm_consolidacion_eeff"):
            self.assertEqual(snap["actions"][hidden], {"shown": False, "enabled": False})

    def test_gestion_usuarios_reservada_a_superadmin_aunque_la_matriz_antigua_la_conceda(self):
        operador_id = self.role_id("Operador")
        # La BD local heredada puede tener el botón concedido explícitamente.
        self.execute(
            "UPDATE rol_permisos_menu SET visible=1, enabled=1 WHERE rol_id=? AND item_id='btn_gestion_usuarios'",
            (operador_id,),
        )
        window = self._window(self.load_user("operador"))
        snap = self._snapshot(window)
        self.assertFalse(snap["controls"]["btn_gestion_usuarios"]["shown"])
        self.assertFalse(snap["controls"]["btn_gestion_usuarios"]["enabled"])
        self.assertFalse(window._es_superadmin_actual())

        with patch("ui.main_window.RolesPermisosDialog") as dialog_cls, patch(
            "ui.main_window.QtWidgets.QMessageBox.warning"
        ) as warning:
            window.abrir_gestion_roles_permisos()
        warning.assert_called_once()
        dialog_cls.assert_not_called()

        admin_window = self._window(self.load_user("admin"))
        self.assertTrue(admin_window._es_superadmin_actual())


class RolesPermissionsDialogTests(DatabaseTestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def setUp(self):
        super().setUp()
        db_module.init_db()

    def _dialog_for(self, role_name):
        role_id = self.role_id(role_name)
        dialog = RolesPermisosDialog()
        self.addCleanup(dialog.close)
        index = dialog.ui.comboPermRole.findData(role_id)
        self.assertGreaterEqual(index, 0)
        dialog.ui.comboPermRole.setCurrentIndex(index)
        self.app.processEvents()
        return dialog

    def _items_by_id(self, tree):
        result = {}
        stack = [tree.invisibleRootItem().child(i) for i in range(tree.invisibleRootItem().childCount())]
        while stack:
            item = stack.pop()
            data = item.data(0, QtCore.Qt.ItemDataRole.UserRole)
            if isinstance(data, dict) and "id" in data:
                result[data["id"]] = item
            stack.extend(item.child(i) for i in range(item.childCount()))
        return result

    def test_dialogo_muestra_todo_marcado_para_administrador(self):
        dialog = self._dialog_for("Administrador")
        items = self._items_by_id(dialog.ui.treePermissions)
        self.assertEqual(len(items), 95)
        self.assertEqual(len(dialog.ribbon_structure["tabs"]), 6)
        for item_id, item in items.items():
            with self.subTest(item=item_id):
                self.assertEqual(item.checkState(1), QtCore.Qt.CheckState.Checked)
                self.assertEqual(item.checkState(2), QtCore.Qt.CheckState.Checked)

    def test_dialogo_operador_refleja_reserva_y_estados_parciales(self):
        operador_id = self.role_id("Operador")
        # Simular una BD heredada donde todo el grupo figura marcado, incluido el botón reservado.
        self.execute(
            "UPDATE rol_permisos_menu SET visible=1, enabled=1 WHERE rol_id=? AND item_id IN "
            "('btn_gestion_usuarios','pnl_seguridad','tab_firma_clientes')",
            (operador_id,),
        )
        dialog = self._dialog_for("Operador")
        items = self._items_by_id(dialog.ui.treePermissions)
        self.assertEqual(len(items), 95)
        self.assertNotIn("sep_1", items)

        reserved = items["btn_gestion_usuarios"]
        self.assertEqual(reserved.checkState(1), QtCore.Qt.CheckState.Unchecked)
        self.assertEqual(reserved.checkState(2), QtCore.Qt.CheckState.Unchecked)
        self.assertIn("solo SuperAdmin", reserved.text(0))
        self.assertEqual(items["pnl_seguridad"].checkState(1), QtCore.Qt.CheckState.PartiallyChecked)
        self.assertEqual(items["pnl_seguridad"].checkState(2), QtCore.Qt.CheckState.PartiallyChecked)
        self.assertEqual(items["tab_firma_clientes"].checkState(1), QtCore.Qt.CheckState.PartiallyChecked)
        self.assertEqual(items["tab_firma_clientes"].checkState(2), QtCore.Qt.CheckState.PartiallyChecked)
        self.assertEqual(items["tab_operaciones"].checkState(1), QtCore.Qt.CheckState.Unchecked)
        self.assertEqual(items["tab_operaciones"].checkState(2), QtCore.Qt.CheckState.Checked)
        self.assertEqual(items["btn_selector_empresa"].checkState(1), QtCore.Qt.CheckState.Checked)
        self.assertEqual(items["btn_proveedores"].checkState(1), QtCore.Qt.CheckState.Unchecked)
        self.assertEqual(items["btn_proveedores"].checkState(2), QtCore.Qt.CheckState.Checked)
        self.assertEqual(items["dd_estados_financieros"].checkState(1), QtCore.Qt.CheckState.Checked)
        # Los 6 subítems reales del menú están presentes; el separador no.
        menu_item = items["dd_estados_financieros"]
        self.assertEqual(menu_item.childCount(), 6)

        permissions_list = []
        dialog.collect_permissions_from_tree(
            dialog.ui.treePermissions.invisibleRootItem(), permissions_list
        )
        collected = {}
        for item_id, visible, enabled in permissions_list:
            collected[item_id] = (visible, enabled)
        self.assertEqual(len(collected), 95)
        self.assertEqual(collected["btn_gestion_usuarios"], (False, False))
        self.assertEqual(collected["pnl_seguridad"], (False, False))
        self.assertEqual(collected["tab_operaciones"], (False, True))
        self.assertEqual(collected["btn_selector_empresa"], (True, True))

    def test_dialogo_valores_por_defecto_para_roles_nuevos(self):
        self.execute(
            "INSERT INTO roles (nombre, descripcion, es_superadmin) VALUES ('Invitado','Solo lectura',0)"
        )
        self.execute(
            "INSERT INTO roles (nombre, descripcion, es_superadmin) VALUES ('Auditor','Auditoría',1)"
        )
        invitado = self._dialog_for("Invitado")
        for item_id, item in self._items_by_id(invitado.ui.treePermissions).items():
            with self.subTest(role="Invitado", item=item_id):
                self.assertEqual(item.checkState(1), QtCore.Qt.CheckState.Unchecked)
                self.assertEqual(item.checkState(2), QtCore.Qt.CheckState.Unchecked)

        auditor = self._dialog_for("Auditor")
        for item_id, item in self._items_by_id(auditor.ui.treePermissions).items():
            with self.subTest(role="Auditor", item=item_id):
                self.assertEqual(item.checkState(1), QtCore.Qt.CheckState.Checked)
                self.assertEqual(item.checkState(2), QtCore.Qt.CheckState.Checked)


if __name__ == "__main__":
    unittest.main(verbosity=2)
