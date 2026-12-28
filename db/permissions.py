"""Políticas puras de permisos del ribbon.

No dependen de Qt ni de la base de datos para poder probarlas de forma aislada.
El estado de cada elemento es (visible, enabled); la ausencia de una fila en
``rol_permisos_menu`` significa denegado (fail-closed).
"""
from __future__ import annotations

from typing import Any, Iterator, Optional

# Acciones privilegiadas que nunca se delegan a un rol que no sea superadmin.
SUPERADMIN_ONLY_ITEMS = frozenset({"btn_gestion_usuarios"})

# Pestañas visibles por defecto para los roles integrados.
# None significa acceso total (rol Administrador).
DEFAULT_VISIBLE_TABS: dict[str, Optional[frozenset[str]]] = {
    "Administrador": None,
    "Operador": frozenset({
        "tab_firma_clientes",
        "tab_contabilidad",
        "tab_impuestos",
        "tab_informes_utilidades",
    }),
    "Consulta": frozenset({
        "tab_firma_clientes",
        "tab_informes_utilidades",
    }),
}


def iter_permission_nodes(structure: dict[str, Any]) -> Iterator[tuple[str, str]]:
    """Devuelve (item_id, tipo) de los elementos que realmente se permissionan.

    Los separadores visuales no son elementos de menú controlables y se omiten.
    """
    for tab in structure.get("tabs", []):
        yield tab["id"], "tab"
        for group in tab.get("panels", []):
            yield group["id"], "group"
            for widget in group.get("widgets", []):
                tag = widget.get("tag")
                if tag not in ("button", "menu"):
                    continue
                yield widget["id"], tag
                if tag == "menu":
                    for subitem in widget.get("items", []):
                        if subitem.get("tag", "button") == "button":
                            yield subitem["id"], "button"


def permission_ids(structure: dict[str, Any]) -> list[str]:
    """Lista ordenada de item_id válidos según el XML actual."""
    return [item_id for item_id, _ in iter_permission_nodes(structure)]


# Un estado agregado es True (todo marcado), False (nada marcado) o None
# (parcial). El diálogo guarda un estado parcial como False en la fila padre;
# el runtime obtiene la visibilidad efectiva de los controles hoja.
_TriState = Optional[bool]


def _aggregate(states: list[_TriState]) -> _TriState:
    if not states:
        return False
    if all(state is True for state in states):
        return True
    if all(state is False for state in states):
        return False
    return None


def _leaf_state(tab_id: str, item_id: str, visible_tabs: Optional[frozenset[str]]) -> tuple[bool, bool]:
    es_acceso_total = visible_tabs is None
    es_solo_superadmin = (not es_acceso_total) and item_id in SUPERADMIN_ONLY_ITEMS
    visible = (not es_solo_superadmin) and (es_acceso_total or tab_id in visible_tabs)
    enabled = not es_solo_superadmin
    return visible, enabled


def build_default_permission_rows(structure: dict[str, Any], role_name: str) -> list[tuple[str, bool, bool]]:
    """Matriz explícita por defecto para un rol integrado.

    Genera una fila para cada tab, grupo, control y subítem real del XML, con
    estados padre-hijo coherentes (Checked/Unchecked/PartiallyChecked) tal como
    los persistiría ``RolesPermisosDialog.save_permissions``.
    """
    if role_name not in DEFAULT_VISIBLE_TABS:
        raise ValueError(f"Rol sin matriz por defecto: {role_name}")
    visible_tabs = DEFAULT_VISIBLE_TABS[role_name]

    # Plan en memoria: (item_id, visible_tri, enabled_tri, hijos)
    def widget_plan(widget: dict[str, Any], tab_id: str) -> tuple[str, _TriState, _TriState, list]:
        tag = widget.get("tag")
        if tag == "menu":
            subplans = []
            for subitem in widget.get("items", []):
                if subitem.get("tag", "button") != "button":
                    continue
                visible, enabled = _leaf_state(tab_id, subitem["id"], visible_tabs)
                subplans.append((subitem["id"], visible, enabled, []))
            visible = _aggregate([plan[1] for plan in subplans])
            enabled = _aggregate([plan[2] for plan in subplans])
            return widget["id"], visible, enabled, subplans
        visible, enabled = _leaf_state(tab_id, widget["id"], visible_tabs)
        return widget["id"], visible, enabled, []

    plans = []
    for tab in structure.get("tabs", []):
        tab_id = tab["id"]
        group_plans = []
        for group in tab.get("panels", []):
            widget_plans = [
                widget_plan(widget, tab_id)
                for widget in group.get("widgets", [])
                if widget.get("tag") in ("button", "menu")
            ]
            visible = _aggregate([plan[1] for plan in widget_plans])
            enabled = _aggregate([plan[2] for plan in widget_plans])
            group_plans.append((group["id"], visible, enabled, widget_plans))
        visible = _aggregate([plan[1] for plan in group_plans])
        enabled = _aggregate([plan[2] for plan in group_plans])
        plans.append((tab_id, visible, enabled, group_plans))

    rows: list[tuple[str, bool, bool]] = []

    def emit(plan: tuple[str, _TriState, _TriState, list]) -> None:
        item_id, visible, enabled, children = plan
        # Un padre parcial se persiste como no marcado (False); los hijos
        # conservan su estado real y son los que gobiernan el runtime.
        rows.append((item_id, visible is True, enabled is True))
        for child in children:
            emit(child)

    for plan in plans:
        emit(plan)
    return rows
