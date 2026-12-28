import sqlite3
import hashlib
import os
import sys

# Permite ejecutar ``python db/database.py`` directamente.
if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from db.permissions import (
    DEFAULT_VISIBLE_TABS,
    build_default_permission_rows,
    permission_ids,
)
from ui.config_loader import load_ribbon_structure

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "abacus.db")

def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn

def hash_password(password: str) -> str:
    # Simple secure hashing with SHA-256 and salt
    salt = "abacus_secure_salt_2026"
    return hashlib.sha256((salt + password).encode("utf-8")).hexdigest()

def seed_default_permissions(cursor, roles_map, structure):
    """Garantiza una matriz explícita para los roles integrados.

    - Si el rol ya tiene filas con IDs vigentes del XML, se respeta su
      configuración (incluido un "todo denegado" intencional).
    - Si no tiene filas, o solo conserva los IDs obsoletos de la semilla
      antigua (``tab_admin``, ``btn_guardar``), se crea/migra su matriz por
      defecto completa y coherente con el XML actual.
    - Los roles personalizados nunca reciben permisos automáticamente.
    """
    valid_ids = set(permission_ids(structure))

    for role_name in DEFAULT_VISIBLE_TABS:
        role_id = roles_map.get(role_name)
        if role_id is None:
            continue

        cursor.execute(
            "SELECT item_id FROM rol_permisos_menu WHERE rol_id = ?",
            (role_id,),
        )
        existentes = [row["item_id"] for row in cursor.fetchall()]

        if any(item_id in valid_ids for item_id in existentes):
            # Matriz ya configurada: no sobrescribir personalizaciones.
            continue

        if existentes:
            # Semilla heredada con IDs que ya no existen en el ribbon actual.
            cursor.execute(
                "DELETE FROM rol_permisos_menu WHERE rol_id = ?",
                (role_id,),
            )

        rows = build_default_permission_rows(structure, role_name)
        cursor.executemany(
            """
            INSERT INTO rol_permisos_menu (rol_id, item_id, visible, enabled)
            VALUES (?, ?, ?, ?)
            """,
            [
                (role_id, item_id, 1 if visible else 0, 1 if enabled else 0)
                for item_id, visible, enabled in rows
            ],
        )


def init_db():
    conn = get_connection()
    cursor = conn.cursor()

    # 1. roles table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS roles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre TEXT UNIQUE NOT NULL,
            descripcion TEXT,
            es_superadmin INTEGER DEFAULT 0
        )
    """)

    # 2. usuarios table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS usuarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            nombre_completo TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            rol_id INTEGER NOT NULL REFERENCES roles(id),
            activo INTEGER DEFAULT 1
        )
    """)

    # 3. rol_permisos_menu table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS rol_permisos_menu (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            rol_id INTEGER NOT NULL REFERENCES roles(id) ON DELETE CASCADE,
            item_id TEXT NOT NULL,
            visible INTEGER DEFAULT 1,
            enabled INTEGER DEFAULT 1,
            UNIQUE(rol_id, item_id)
        )
    """)

    # Seed initial roles
    roles_data = [
        ("Administrador", "Acceso total a todas las funciones del sistema", 1),
        ("Operador", "Acceso operativo a facturación e inventarios", 0),
        ("Consulta", "Acceso exclusivo de lectura a reportes e inventario", 0)
    ]
    for r_name, r_desc, r_super in roles_data:
        cursor.execute("""
            INSERT OR IGNORE INTO roles (nombre, descripcion, es_superadmin)
            VALUES (?, ?, ?)
        """, (r_name, r_desc, r_super))

    conn.commit()

    # Get role IDs
    cursor.execute("SELECT id, nombre FROM roles")
    roles_map = {row["nombre"]: row["id"] for row in cursor.fetchall()}

    admin_role_id = roles_map.get("Administrador", 1)
    operador_role_id = roles_map.get("Operador", 2)
    consulta_role_id = roles_map.get("Consulta", 3)

    # Seed default users
    users_data = [
        ("admin", "Administrador del Sistema", hash_password("admin123"), admin_role_id, 1),
        ("operador", "Juan Pérez (Operador)", hash_password("1234"), operador_role_id, 1),
        ("consulta", "María Gómez (Consulta)", hash_password("1234"), consulta_role_id, 1)
    ]
    for uname, fname, phash, rid, act in users_data:
        cursor.execute("""
            INSERT OR IGNORE INTO usuarios (username, nombre_completo, password_hash, rol_id, activo)
            VALUES (?, ?, ?, ?, ?)
        """, (uname, fname, phash, rid, act))

    conn.commit()

    # Matriz explícita por defecto para los roles integrados. Solo se crea o
    # migra cuando el rol carece de una configuración vigente.
    structure = load_ribbon_structure()
    seed_default_permissions(cursor, roles_map, structure)

    conn.commit()
    conn.close()

if __name__ == "__main__":
    init_db()
    print("Base de datos inicializada correctamente.")
