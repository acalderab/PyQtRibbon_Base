import sys
import os

# Ensure PySide6 is used for pyqtribbon
os.environ["QT_API"] = "pyside6"

from PySide6 import QtWidgets, QtCore, QtGui

# Add project root to sys.path
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from db.database import init_db
from ui.login_dialog import LoginDialog
from ui.main_window import MainWindow


def main():
    app = QtWidgets.QApplication(sys.argv)
    
    # Set application style and palette
    app.setStyle("Fusion")

    # Initialize SQLite database and seed data
    try:
        init_db()
    except Exception as e:
        QtWidgets.QMessageBox.critical(None, "Error de Inicialización", f"No se pudo inicializar la base de datos:\n{e}")
        sys.exit(1)

    # Authentication loop (supports user switching)
    current_user = None

    while True:
        # Show Login Dialog
        login = LoginDialog()
        if login.exec() == QtWidgets.QDialog.DialogCode.Accepted:
            current_user = login.authenticated_user
        else:
            # User cancelled login
            sys.exit(0)

        # Show Main Window
        main_window = MainWindow(user_data=current_user)
        main_window.show()

        # Run event loop for main window
        app.exec()

        # Check if user requested to switch user
        if getattr(main_window, "user_change_requested", False):
            continue
        else:
            break

    sys.exit(0)


if __name__ == "__main__":
    main()
