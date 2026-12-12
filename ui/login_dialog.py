"""
Diálogo de inicio de sesión - Carga desde login_dialog.ui
"""
import os
os.environ["QT_API"] = "pyside6"

from pathlib import Path
from typing import Optional, Dict, Any

from PySide6 import QtCore, QtWidgets
from PySide6.QtUiTools import QUiLoader
from PySide6.QtCore import QFile

from db.database import get_connection, hash_password


class LoginDialog(QtWidgets.QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.authenticated_user: Optional[Dict[str, Any]] = None
        self.users_data = []

        # Cargar UI
        self.cargar_ui()
        self.load_quick_users()

        # Conexiones
        self.ui.comboQuick.currentIndexChanged.connect(self.on_quick_user_selected)
        self.ui.btnLogin.clicked.connect(self.handle_login)
        self.ui.btnCancel.clicked.connect(self.reject)

    def cargar_ui(self):
        ruta_ui = Path(__file__).resolve().parent / "login_dialog.ui"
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
        self.setFixedSize(self.ui.size())
        self.setLayout(self.ui.layout())

    def load_quick_users(self):
        try:
            conn = get_connection()
            cursor = conn.cursor()
            cursor.execute("""
                SELECT u.username, u.nombre_completo, r.nombre as rol_name
                FROM usuarios u
                JOIN roles r ON u.rol_id = r.id
                WHERE u.activo = 1
            """)
            self.users_data = cursor.fetchall()
            conn.close()

            self.ui.comboQuick.clear()
            self.ui.comboQuick.addItem("-- Seleccione usuario de prueba --", None)
            for row in self.users_data:
                display_text = f"{row['username']} ({row['rol_name']})"
                self.ui.comboQuick.addItem(display_text, row["username"])
        except Exception as e:
            print(f"Error cargando usuarios rápidos: {e}")

    def on_quick_user_selected(self, index):
        if index <= 0:
            return
        username = self.ui.comboQuick.currentData()
        if username:
            self.ui.txtUsername.setText(username)
            # Auto-fill sensible default password for testing convenience
            if username == "admin":
                self.ui.txtPassword.setText("admin123")
            elif username == "operador":
                self.ui.txtPassword.setText("1234")
            elif username == "consulta":
                self.ui.txtPassword.setText("1234")

    def handle_login(self):
        username = self.ui.txtUsername.text().strip()
        password = self.ui.txtPassword.text().strip()

        if not username or not password:
            QtWidgets.QMessageBox.warning(self, "Advertencia", "Por favor ingrese usuario y contraseña.")
            return

        try:
            conn = get_connection()
            cursor = conn.cursor()
            cursor.execute("""
                SELECT u.*, r.nombre as rol_nombre, r.es_superadmin
                FROM usuarios u
                JOIN roles r ON u.rol_id = r.id
                WHERE u.username = ? AND u.activo = 1
            """, (username,))
            user = cursor.fetchone()
            conn.close()

            if not user:
                QtWidgets.QMessageBox.critical(self, "Error", "Usuario no encontrado o inactivo.")
                return

            hashed = hash_password(password)
            if user["password_hash"] != hashed:
                QtWidgets.QMessageBox.critical(self, "Error", "Contraseña incorrecta.")
                return

            self.authenticated_user = dict(user)
            self.accept()
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Error de Base de Datos", str(e))

    def get_user_data(self) -> Optional[Dict[str, Any]]:
        return self.authenticated_user


if __name__ == "__main__":
    import sys
    app = QtWidgets.QApplication(sys.argv)
    dlg = LoginDialog()
    if dlg.exec() == QtWidgets.QDialog.DialogCode.Accepted:
        print(dlg.get_user_data())
    sys.exit(0)