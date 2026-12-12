"""
Cargador de la estructura del Ribbon desde XML (formato Microsoft customUI).
Devuelve un diccionario con tabs, grupos y controles indexados por su id.
Utilizado por el gestor de Roles y Permisos para construir el QTreeWidget.
"""

import xml.etree.ElementTree as ET
import os


def load_ribbon_structure(xml_path=None):
    if not xml_path:
        xml_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "config", "app_ribbon.xml")

    if not os.path.exists(xml_path):
        raise FileNotFoundError(f"No se encontró el archivo de configuración en: {xml_path}")

    NS = "http://schemas.microsoft.com/office/2006/01/customui"

    tree = ET.parse(xml_path)
    root = tree.getroot()

    ribbon_title = root.get("title", "Abacus ERP")

    tabs_data = []

    tab_counter = 1
    group_counter = 1
    ctrl_counter = 1
    item_counter = 1

    tabs = root.findall(f".//{{{NS}}}tabs/{{{NS}}}tab")
    if not tabs:
        tabs = root.findall(".//tabs/tab")

    for tab_elem in tabs:
        tab_id = tab_elem.get("id")
        if not tab_id:
            tab_id = f"tab_{tab_counter}"
            tab_counter += 1
        tab_label = tab_elem.get("label", f"Tab {tab_counter}")

        grupos_data = []
        for group_elem in tab_elem:
            if _tag_local(group_elem) != "group":
                continue

            group_id = group_elem.get("id")
            if not group_id:
                group_id = f"group_{group_counter}"
                group_counter += 1
            group_label = group_elem.get("label", f"Grupo {group_counter}")

            widgets_data = []
            for ctrl_elem in group_elem:
                tag = _tag_local(ctrl_elem)
                if tag not in ("button", "menu", "separator"):
                    continue

                ctrl_id = ctrl_elem.get("id")
                if not ctrl_id:
                    ctrl_id = f"{tag}_{ctrl_counter}"
                    ctrl_counter += 1
                ctrl_label = ctrl_elem.get("label", ctrl_id)
                ctrl_size = ctrl_elem.get("size", "small")
                ctrl_on_action = ctrl_elem.get("onAction", "")
                ctrl_image_path = ctrl_elem.get("imagePath", "")

                sub_items = []
                # Los menús tienen botones hijos (<button> dentro de <menu>)
                for sub_elem in ctrl_elem:
                    sub_tag = _tag_local(sub_elem)
                    if sub_tag == "button":
                        s_id = sub_elem.get("id")
                        if not s_id:
                            s_id = f"item_{item_counter}"
                            item_counter += 1
                        s_label = sub_elem.get("text", s_id)
                        sub_items.append({"id": s_id, "text": s_label, "tag": "button"})
                    elif sub_tag == "separator":
                        s_id = sub_elem.get("id")
                        if not s_id:
                            s_id = f"sep_{item_counter}"
                            item_counter += 1
                        sub_items.append({"id": s_id, "text": "—", "tag": "separator"})

                widgets_data.append({
                    "id": ctrl_id,
                    "tag": tag,
                    "size": ctrl_size,
                    "text": ctrl_label,
                    "onAction": ctrl_on_action,
                    "imagePath": ctrl_image_path,
                    "items": sub_items,
                })

            grupos_data.append({
                "id": group_id,
                "title": group_label,
                "widgets": widgets_data,
            })

        tabs_data.append({
            "id": tab_id,
            "title": tab_label,
            "panels": grupos_data,  # usamos 'panels' para compatibilidad con el diálogo
        })

    return {
        "title": ribbon_title,
        "tabs": tabs_data,
    }


def _tag_local(elem: ET.Element) -> str:
    return elem.tag.split("}", 1)[-1] if "}" in elem.tag else elem.tag


if __name__ == "__main__":
    import pprint
    pprint.pprint(load_ribbon_structure())
