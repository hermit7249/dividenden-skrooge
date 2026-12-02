import os
from PySide6.QtGui import QGuiApplication, QPalette
from PySide6.QtWidgets import QStyleFactory


def detect_theme_info(app: QGuiApplication) -> dict:
    style_name = app.style().objectName().lower() if app.style() else "unknown"
    available_styles = [s.lower() for s in QStyleFactory.keys()]
    qt_style_override = os.environ.get("QT_STYLE_OVERRIDE", "").strip()
    platform_theme = os.environ.get("QT_QPA_PLATFORMTHEME", "").strip()
    kvantum_theme = os.environ.get("KVANTUM_THEME", "").strip()
    is_kvantum = "kvantum" in style_name or "kvantum" in qt_style_override.lower()

    pal = app.palette()
    is_dark = pal.color(QPalette.ColorRole.Window).lightness() < 128

    return {
        "style_name": style_name,
        "available_styles": available_styles,
        "is_kvantum": is_kvantum,
        "is_dark": is_dark,
        "qt_style_override": qt_style_override or "(nicht gesetzt)",
        "platform_theme": platform_theme or "(nicht gesetzt)",
        "kvantum_theme": kvantum_theme or "(KDE/Kvantum-Standard)",
    }
