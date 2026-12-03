"""Small, centralized visual rules for the desktop shell."""

from __future__ import annotations

from typing import overload

from shiboken6 import Shiboken

from PySide6.QtCore import (
    QEvent,
    QModelIndex,
    QObject,
    QPersistentModelIndex,
    QPointF,
    QRect,
    QRectF,
    QSize,
    Qt,
)
from PySide6.QtGui import QColor, QFont, QPainter, QPalette, QPen, QPolygonF
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QApplication,
    QComboBox,
    QProxyStyle,
    QPushButton,
    QStyle,
    QStyledItemDelegate,
    QStyleOption,
    QStyleOptionComboBox,
    QStyleOptionComplex,
    QStyleOptionSpinBox,
    QStyleOptionViewItem,
    QToolButton,
    QWidget,
)


# Design tokens (layered light-gray precision instrument):
#   window #F3F3F3 · chrome #F8F8F8 (border #E0E0E0) · card #FFFFFF (border #D4D4D4)
#   recessed field #FFFFFF (border #C4C4C4, hover #999999, focus #0F4C81)
#   ink #1F1F1F · secondary #555555 · muted #767676 · disabled #A6A6A6
#   accent (selection, focus, active indicators) deep blue #0F4C81
#   primary actions and the active workflow step use a deep navy bevel.
# Combo-box popup colors stay on the contrast-tested light-blue family.
INK = "#1F1F1F"
INK_SECONDARY = "#555555"
INK_MUTED = "#767676"
INK_DISABLED = "#A6A6A6"
HAIRLINE = "#E0E0E0"
CONTROL_BORDER = "#C4C4C4"
CONTROL_BORDER_HOVER = "#999999"
ACCENT = "#0F4C81"
ACCENT_PRESSED = "#0B3E6B"
NAVY = "#0F4C81"
SURFACE_WINDOW = "#F3F3F3"
SURFACE_CHROME = "#F8F8F8"
SURFACE_CARD = "#FFFFFF"
CARD_BORDER = "#D4D4D4"
FIELD_HEIGHT = 24

APPLICATION_STYLE_SHEET = """
QMainWindow, QDialog {
    background: #F3F3F3;
    color: #1F1F1F;
}
QToolTip {
    background: #1F1F1F; color: #FFFFFF; border: 1px solid #1F1F1F; padding: 4px 7px;
}
QMenuBar {
    background: #F8F8F8;
    color: #1F1F1F;
    border: none;
    border-bottom: 1px solid #E0E0E0;
}
QMenuBar::item {
    padding: 4px 10px;
    background: transparent;
    border-radius: 2px;
}
QMenuBar::item:selected {
    background: #E8E8E8;
    color: #1F1F1F;
}
QMenuBar::item:pressed {
    background: #DCDCDC;
    color: #1F1F1F;
}
QMenu {
    background: #FFFFFF;
    color: #1F1F1F;
    border: 1px solid #E0E0E0;
    padding: 4px;
}
QMenu::item {
    padding: 5px 26px 5px 22px;
    border: 1px solid transparent;
    border-radius: 2px;
    color: #1F1F1F;
}
QMenu::item:selected {
    background: #EFEFEF;
    color: #1F1F1F;
    border-color: #E0E0E0;
}
QMenu::item:disabled {
    color: #A6A6A6;
    background: transparent;
    border-color: transparent;
}
QMenu::separator {
    height: 1px;
    background: #E0E0E0;
    margin: 4px 8px;
}
QToolBar { background: #F8F8F8; border: none; spacing: 2px; }
QToolBar#mainToolbar {
    background: #F8F8F8; border: none; border-bottom: 1px solid #E0E0E0;
    padding: 2px 10px; spacing: 2px;
}
QToolBar::separator { width: 1px; background: #E0E0E0; margin: 4px; }
QToolButton {
    padding: 4px 8px; border-radius: 2px; border: 1px solid transparent; color: #1F1F1F;
}
QToolButton:hover:enabled { background: #E8E8E8; }
QToolButton:pressed:enabled { background: #E0E0E0; }
QToolButton:disabled { color: #A6A6A6; }
QToolBar#mainToolbar QToolButton {
    background: transparent; border: 1px solid transparent; color: #2B2B2B;
    font-size: 12px; padding: 3px 9px; border-radius: 2px;
}
QToolBar#mainToolbar QToolButton:hover:enabled {
    background: #E4E4E4; border: 1px solid #D4D4D4; color: #111111;
}
QToolBar#mainToolbar QToolButton:pressed:enabled,
QToolBar#mainToolbar QToolButton:checked:enabled {
    background: #D8D8D8; border-color: #C4C4C4;
}
QToolBar#mainToolbar QToolButton:disabled { color: #A6A6A6; }
QStatusBar, QStatusBar#mainStatusBar {
    background: #F8F8F8; color: #555555; border-top: 1px solid #E0E0E0;
}
QStatusBar::item { border: none; }
QStatusBar QLabel { padding: 1px 6px; color: #555555; }
QListWidget#workflowNavigation {
    background: transparent; border: none; padding: 5px 0px 4px; outline: none;
}
QListWidget#workflowNavigation::item {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #FAFAFA, stop:1 #EFEFEF);
    border: 1px solid #CCCCCC; border-radius: 0px;
    color: #333333; min-height: 34px; padding: 7px 18px; margin: 0px;
}
QListWidget#workflowNavigation::item:disabled {
    color: #A6A6A6; background: #F3F3F3; border-color: #DCDCDC;
}
QListWidget#workflowNavigation::item:hover:enabled {
    background: #FFFFFF; color: #111111;
}
QListWidget#workflowNavigation::item:selected,
QListWidget#workflowNavigation::item:selected:hover {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #145B98, stop:1 #0B3E6B);
    border-color: #09345B; color: #FFFFFF; font-weight: 700;
}
QListWidget#workflowNavigation::item:!first { border-left: 0px; }
QSplitter::handle { background: transparent; }
QSplitter::handle:hover, QMainWindow::separator:hover { background: #C4C4C4; }
QMainWindow::separator { background: #F3F3F3; width: 5px; height: 5px; }
QDockWidget { color: #555555; }
QDockWidget::title {
    background: #F8F8F8; padding: 5px 8px; border-top: 1px solid #E0E0E0;
    border-bottom: 1px solid #E0E0E0;
}
QTabWidget::pane {
    border: 1px solid #D4D4D4; background: #FFFFFF; border-radius: 2px; top: -1px;
}
QTabWidget#scienceTabs > QStackedWidget {
    background: #FFFFFF; border: 1px solid #D4D4D4;
    border-bottom-left-radius: 2px; border-bottom-right-radius: 2px;
    border-top-right-radius: 2px;
}
QTableWidget, QTableView, QPlainTextEdit {
    border: 1px solid #E0E0E0;
    background: #FFFFFF;
    color: #1F1F1F;
}
QScrollArea { border: none; background: transparent; }
QTableWidget, QTableView {
    border: none; gridline-color: #E8E8E8; alternate-background-color: #FFFFFF;
    selection-background-color: #E3E7EE; selection-color: #1F1F1F;
}
QHeaderView::section {
    padding: 5px 8px; background: #F8F8F8; color: #555555; font-weight: 600;
    border: none; border-bottom: 1px solid #E0E0E0; border-right: 1px solid #E4E4E4;
}
QWidget#analysisParameterPanel { background: #F3F3F3; border: none; }
QStackedWidget#parameterStack, QWidget[inspectorPage="true"] { background: #F3F3F3; }
QScrollArea[inspectorScroll="true"] { border: none; background: transparent; }
QFrame[inspectorCard="true"] {
    background: #FFFFFF; border: 1px solid #D4D4D4; border-radius: 2px;
}
QFrame[inspectorCard="true"] QLabel { color: #333333; }
QLabel[role="cardTitle"] { color: #1F1F1F; font-weight: 600; }
QToolButton[accordionToggle="true"] {
    text-align: left; background: transparent; border: none; color: #1F1F1F;
    font-weight: 600; padding: 4px 2px;
}
QToolButton[accordionToggle="true"]:hover { background: #EFEFEF; }
QFrame[banner="info"], QLabel[role="badge"] {
    background: #F5F5F5; color: #333333; border: 1px solid #D6D6D6; border-radius: 2px;
}
QFrame[banner="info"] QLabel { color: #333333; }
QFrame[banner="success"] { background: #EEF8F1; border: 1px solid #B5DDC2; border-radius: 2px; }
QFrame[banner="success"] QLabel { color: #166534; }
QFrame[banner="warning"] { background: #FFF8E6; border: 1px solid #F0D58A; border-radius: 2px; }
QFrame[banner="warning"] QLabel { color: #8A4B0C; }
QFrame[banner="error"] { background: #FDF0F0; border: 1px solid #F0C2C2; border-radius: 2px; }
QFrame[banner="error"] QLabel { color: #B91C1C; }
QLabel[role="badge"] { padding: 3px 8px; }
QFrame[eventCandidate="true"] {
    background: #FFFFFF; border: 1px solid #D4D4D4; border-radius: 2px;
}
QRadioButton[ridgeMode="true"] { padding: 4px 8px; border-radius: 2px; }
QRadioButton[ridgeMode="true"]:hover:enabled { background: #EFEFEF; }
QRadioButton[ridgeMode="true"]:checked { background: #E3E7EE; color: #0B3E6B; }
QWidget[plotToolbar="true"] { background: transparent; }
QWidget[plotToolbar="true"] QLabel { color: #555555; }
QWidget[plotToolbar="true"] QPushButton { min-height: 20px; padding: 2px 8px; }
QWidget[plotToolbar="true"] QToolButton { padding: 2px 4px; min-height: 20px; }
QWidget[plotToolbar="true"] QToolButton:checked { background: #E3E7EE; }
QWidget[plotToolbar="true"] QComboBox { font-size: 11px; }
QToolButton[plotAction="true"],
QWidget[plotToolbar="true"] QToolButton[plotAction="true"] {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #FFFFFF, stop:0.6 #F5F5F5, stop:1 #E8E8E8);
    border: 1px solid #C2C2C2; border-bottom: 1.5px solid #A6A6A6; border-radius: 2px;
    color: #1F1F1F; font-size: 11px; padding: 2px 8px; min-height: 20px;
}
QToolButton[plotAction="true"]:hover:enabled,
QWidget[plotToolbar="true"] QToolButton[plotAction="true"]:hover:enabled {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #FFFFFF, stop:0.6 #EFEFEF, stop:1 #E0E0E0);
    border-color: #9E9E9E;
}
QToolButton[plotAction="true"]:checked:enabled,
QToolButton[plotAction="true"]:pressed:enabled,
QWidget[plotToolbar="true"] QToolButton[plotAction="true"]:checked:enabled,
QWidget[plotToolbar="true"] QToolButton[plotAction="true"]:pressed:enabled {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #DCDCDC, stop:1 #EBEBEB);
    border-color: #8C8C8C; border-top-color: #7A7A7A; color: #1F1F1F;
}
QToolButton[plotAction="true"]:disabled,
QWidget[plotToolbar="true"] QToolButton[plotAction="true"]:disabled {
    background: #F8F8F8; color: #A6A6A6; border: 1px solid #DCDCDC;
}
QScrollArea#comparisonSeriesScroll { border: none; background: transparent; }
QLabel[role="hudReadout"] {
    background: #F8F8F8; color: #333333; padding: 3px 6px; border-radius: 2px;
    border: 1px solid #DCDCDC;
    font-family: Consolas, "Cascadia Mono", monospace; font-size: 11px;
}
QLabel[role="plotFooter"], QLabel[role="workflowChip"] {
    background: transparent; color: #767676; padding: 2px 4px; font-size: 11px;
}
QLabel[role="plotNotice"] {
    background: #F5F5F5; color: #333333; padding: 4px 8px; font-size: 11px;
    border: 1px solid #D6D6D6; border-radius: 2px;
}
QWidget#rawWelcomeOverlay { background: #FFFFFF; }
QFrame[welcomeCard="true"] { background: #FFFFFF; border: 1px solid #D4D4D4; border-radius: 2px; }
QLabel#rawWelcomeTitle { color: #1F1F1F; font-size: 20px; font-weight: 600; }
QFrame[settingsStrip="true"] { background: #FFFFFF; border: 1px solid #D4D4D4; border-radius: 2px; }
QTabBar::tab {
    color: #555555;
    background: transparent;
    padding: 5px 12px;
    border: none;
    border-bottom: 2px solid transparent;
}
QTabBar::tab:hover:enabled { color: #1F1F1F; }
QTabBar::tab:selected {
    color: #1F1F1F;
    border-bottom-color: #0F4C81;
}
QTabBar::tab:disabled { color: #A6A6A6; }
QTabWidget#scienceTabs > QTabBar { qproperty-drawBase: 0; }
QTabWidget#scienceTabs > QTabBar::tab {
    background: #F6F6F6; border: 1px solid #D6D6D6; color: #555555;
    padding: 5px 14px; border-radius: 0px; margin-right: 2px;
}
QTabWidget#scienceTabs > QTabBar::tab:hover:enabled {
    background: #ECECEC; border-color: #C2C2C2; color: #1F1F1F;
}
QTabWidget#scienceTabs > QTabBar::tab:selected {
    background: #E3E7EE; border: 1px solid #B2BCCB; border-bottom: 2px solid #0F4C81;
    color: #111111; font-weight: 600;
}
QTabWidget#scienceTabs > QTabBar::tab:disabled {
    background: #F5F5F5; border: 1px solid #E4E4E4; color: #A8A8A8;
}
QPushButton, QPushButton[variant="secondary"] {
    min-height: 22px; padding: 2px 8px;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #FFFFFF, stop:0.6 #F5F5F5, stop:1 #E8E8E8);
    border: 1px solid #C2C2C2; border-bottom: 1.5px solid #A6A6A6; border-radius: 2px;
    color: #1F1F1F;
}
QPushButton:hover:enabled, QPushButton[variant="secondary"]:hover:enabled {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #FFFFFF, stop:0.6 #EFEFEF, stop:1 #E0E0E0);
    border-color: #9E9E9E;
}
QPushButton:pressed:enabled, QPushButton:checked,
QPushButton[variant="secondary"]:pressed:enabled, QPushButton[variant="secondary"]:checked {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #DCDCDC, stop:1 #EBEBEB);
    border-color: #8C8C8C; border-top-color: #7A7A7A;
}
QPushButton[variant="ghost"] { background: transparent; border: 1px solid transparent; color: #333333; }
QPushButton[variant="ghost"]:hover:enabled { background: #E8E8E8; border-color: #D4D4D4; }
QPushButton[variant="ghost"]:pressed:enabled { background: #E0E0E0; }
QPushButton[editing="true"] {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #EAF1FA, stop:1 #D6E3F3);
    border: 1px solid #0F4C81; color: #0B3E6B; font-weight: 600;
}
QPushButton[editing="true"]:hover:enabled { background: #D6E3F3; border-color: #0B3E6B; }
QPushButton[variant="primary"], QPushButton:default:enabled {
    min-height: 30px; border-radius: 2px;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #145B98, stop:0.55 #0F4C81, stop:1 #0B3E6B);
    border: 1px solid #09345B; border-bottom: 1.5px solid #072847;
    color: #FFFFFF; font-weight: 600;
}
QPushButton[variant="primary"]:hover:enabled, QPushButton:default:hover:enabled {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #1969AD, stop:0.55 #135894, stop:1 #0E4678);
    border-color: #09345B;
}
QPushButton[variant="primary"]:pressed:enabled, QPushButton:default:pressed:enabled {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #0B3A64, stop:1 #0F4A7D);
    border-color: #072847;
}
QPushButton:disabled, QPushButton[variant="primary"]:disabled {
    background: #F3F3F3; color: #A6A6A6; border: 1px solid #DCDCDC;
}
QPushButton[variant="ghost"]:disabled { background: transparent; border-color: transparent; }
QLineEdit {
    min-height: 20px;
    padding: 1px 6px;
    border: 1px solid #C4C4C4;
    border-radius: 2px;
    background: #FFFFFF;
    color: #1F1F1F;
    selection-background-color: #CFE0F5;
    selection-color: #1F1F1F;
}
QAbstractSpinBox, QLineEdit { font-family: Consolas, "Cascadia Mono", "Microsoft YaHei UI"; }
QLineEdit:hover:enabled { border-color: #999999; }
QPushButton:focus:enabled { border-color: #0F4C81; }
QPushButton[variant="primary"]:focus:enabled, QPushButton:default:focus:enabled {
    border-color: #072847;
}
QLineEdit:focus { border: 1px solid #0F4C81; }
QLineEdit:disabled {
    background: #F8F8F8;
    color: #A6A6A6;
    border-color: #DCDCDC;
}
QLineEdit[readOnly="true"] { background: #F6F6F6; }
QLineEdit[fieldState="error"] { border-color: #c62828; }
QLineEdit[fieldState="warning"] { border-color: #B45309; }
QLineEdit[fieldState="accent"] { border-color: #0F4C81; }
QComboBox QAbstractItemView {
    background: #ffffff;
    color: #1F1F1F;
    border: 1px solid #E0E0E0;
    padding: 3px;
    outline: none;
    selection-background-color: #ECECEC;
    selection-color: #1F1F1F;
}
QComboBox QAbstractItemView::item {
    min-height: 22px;
    padding: 2px 6px;
    color: #1F1F1F;
    background: transparent;
    border: 1px solid transparent;
    border-radius: 2px;
}
QComboBox QAbstractItemView::item:selected {
    background: #ECECEC;
    color: #1F1F1F;
    border-color: #D4D4D4;
}
QComboBox QAbstractItemView::item:hover:enabled,
QComboBox QAbstractItemView::item:selected:hover:enabled {
    background: #E4E4E4;
    color: #111111;
    border-color: #C2C2C2;
}
QComboBox QAbstractItemView::item:pressed:enabled,
QComboBox QAbstractItemView::item:selected:pressed:enabled {
    background: #DCDCDC;
    color: #111111;
    border-color: #A6A6A6;
}
QComboBox QAbstractItemView::item:disabled,
QComboBox QAbstractItemView::item:disabled:hover {
    color: #A6A6A6;
    background: transparent;
    border-color: transparent;
}
QRadioButton, QCheckBox { spacing: 7px; padding: 2px; color: #1F1F1F; }
QRadioButton:disabled, QCheckBox:disabled { color: #A6A6A6; }
QRadioButton:checked { color: #1F1F1F; font-weight: 600; }
QLabel#sectionTitle { color: #1F1F1F; font-weight: 600; padding: 2px 0; }
QLabel#plannedNotice { color: #767676; }
QLabel[role="fieldLabel"] { color: #555555; }
QProgressBar { background: #DCDCDC; border: none; border-radius: 2px; min-height: 4px; max-height: 4px; }
QProgressBar::chunk { background: #0F4C81; border-radius: 2px; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px 1px; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 1px 2px; }
QScrollBar::handle:vertical { background: #BFBFBF; border-radius: 2px; min-height: 28px; }
QScrollBar::handle:horizontal { background: #BFBFBF; border-radius: 2px; min-width: 28px; }
QScrollBar::handle:hover { background: #999999; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0px; height: 0px; border: none; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
"""


class _ComboBoxItemDelegate(QStyledItemDelegate):
    """Styled item delegate so QComboBox popup items honor QSS hover and selection."""

    def sizeHint(
        self,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> QSize:
        size = super().sizeHint(option, index)
        return QSize(size.width() + 4, max(size.height(), 24))


class _ComboBoxPopupSizer(QObject):
    """Ensure QComboBox popups stay wide enough for option labels without clipping."""

    def __init__(self, combo: QComboBox) -> None:
        super().__init__(combo)
        self._combo = combo

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() is QEvent.Type.Show:
            view = self._combo.view()
            content_width = max(0, view.sizeHintForColumn(0))
            scrollbar_width = (
                view.verticalScrollBar().sizeHint().width()
                if self._combo.count() > self._combo.maxVisibleItems()
                else 0
            )
            needed_width = max(self._combo.width(), content_width + scrollbar_width + 12)
            screen = self._combo.screen()
            available = screen.availableGeometry() if screen is not None else None
            if available is not None and available.isValid():
                needed_width = min(needed_width, int(available.width() * 0.9))
            view.setMinimumWidth(needed_width)
            container = view.window()
            if container is not view and container.width() < needed_width:
                container.resize(needed_width, container.height())
            if (
                available is not None
                and available.isValid()
                and container.x() + container.width() > available.right()
            ):
                clamped_x = max(
                    available.left(),
                    available.right() - container.width() + 1,
                )
                container.move(clamped_x, container.y())
        return super().eventFilter(watched, event)


def configure_combo_box_popup(combo: QComboBox) -> None:
    """Install styled popup rendering and contrast-safe palette on a QComboBox."""
    if bool(combo.property("comboBoxPopupConfigured")):
        return
    combo.setProperty("comboBoxPopupConfigured", True)
    if not isinstance(combo.itemDelegate(), QStyledItemDelegate):
        combo.setItemDelegate(_ComboBoxItemDelegate(combo))
    view = combo.view()
    view.setTextElideMode(Qt.TextElideMode.ElideRight)
    palette = view.palette()
    palette.setColor(QPalette.ColorRole.Base, QColor("#ffffff"))
    palette.setColor(QPalette.ColorRole.Text, QColor("#1F1F1F"))
    palette.setColor(QPalette.ColorRole.Highlight, QColor("#ECECEC"))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#1F1F1F"))
    view.setPalette(palette)
    view.window().installEventFilter(_ComboBoxPopupSizer(combo))


_ARROW_ELEMENTS = {
    QStyle.PrimitiveElement.PE_IndicatorArrowDown: "down",
    QStyle.PrimitiveElement.PE_IndicatorArrowUp: "up",
    QStyle.PrimitiveElement.PE_IndicatorArrowLeft: "left",
    QStyle.PrimitiveElement.PE_IndicatorArrowRight: "right",
}


def _state(option: QStyleOption, flag: QStyle.StateFlag) -> bool:
    return bool(option.state & flag)


def _indicator_square(option: QStyleOption) -> QRectF:
    """Return a pixel-aligned square inside the style-provided indicator rect."""
    rect = QRectF(option.rect)
    side = max(0.0, min(rect.width(), rect.height()) - 1.0)
    center = rect.center()
    return QRectF(
        round(center.x() - side / 2.0) + 0.5,
        round(center.y() - side / 2.0) + 0.5,
        side,
        side,
    )


def paint_check_indicator(option: QStyleOption, painter: QPainter) -> None:
    """Draw one crisp rounded check box: no native bevel, no second frame."""
    square = _indicator_square(option)
    side = square.width()
    if side <= 0.0:
        return
    enabled = _state(option, QStyle.StateFlag.State_Enabled)
    hover = enabled and _state(option, QStyle.StateFlag.State_MouseOver)
    checked = _state(option, QStyle.StateFlag.State_On)
    partial = _state(option, QStyle.StateFlag.State_NoChange)
    if checked or partial:
        fill = QColor((ACCENT_PRESSED if hover else ACCENT) if enabled else INK_DISABLED)
        border = fill
    else:
        fill = QColor("#FFFFFF" if enabled else SURFACE_CHROME)
        border = QColor(
            ACCENT if hover else (CONTROL_BORDER_HOVER if enabled else "#DCDCDC")
        )
    radius = 2.0
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setPen(QPen(border, 1.0))
    painter.setBrush(fill)
    painter.drawRoundedRect(square, radius, radius)
    if checked or partial:
        mark = QPen(QColor("#FFFFFF"), max(1.4, side * 0.13))
        mark.setCapStyle(Qt.PenCapStyle.RoundCap)
        mark.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(mark)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        left, top = square.left(), square.top()
        if checked:
            painter.drawPolyline(
                QPolygonF(
                    [
                        QPointF(left + side * 0.26, top + side * 0.53),
                        QPointF(left + side * 0.43, top + side * 0.70),
                        QPointF(left + side * 0.75, top + side * 0.33),
                    ]
                )
            )
        else:
            painter.drawLine(
                QPointF(left + side * 0.28, top + side * 0.5),
                QPointF(left + side * 0.72, top + side * 0.5),
            )
    painter.restore()


def paint_radio_indicator(option: QStyleOption, painter: QPainter) -> None:
    """Draw one crisp radio circle with a centered accent dot."""
    square = _indicator_square(option)
    side = square.width()
    if side <= 0.0:
        return
    enabled = _state(option, QStyle.StateFlag.State_Enabled)
    hover = enabled and _state(option, QStyle.StateFlag.State_MouseOver)
    checked = _state(option, QStyle.StateFlag.State_On)
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    if checked:
        color = QColor((ACCENT_PRESSED if hover else ACCENT) if enabled else INK_DISABLED)
        painter.setPen(QPen(color, 1.0))
        painter.setBrush(color)
        painter.drawEllipse(square)
        dot = side * 0.19
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#FFFFFF"))
        painter.drawEllipse(square.center(), dot, dot)
    else:
        border = QColor(
            ACCENT if hover else (CONTROL_BORDER_HOVER if enabled else "#DCDCDC")
        )
        painter.setPen(QPen(border, 1.0))
        painter.setBrush(QColor("#FFFFFF" if enabled else SURFACE_CHROME))
        painter.drawEllipse(square)
    painter.restore()


def paint_chevron(direction: str, option: QStyleOption, painter: QPainter) -> None:
    """Draw a thin chevron in place of Fusion's filled arrow triangles."""
    rect = QRectF(option.rect)
    size = min(rect.width(), rect.height())
    if size <= 0.0:
        return
    half = max(2.5, min(size * 0.28, 4.0))
    center = rect.center()
    x, y = center.x(), center.y()
    if direction == "down":
        points = ((x - half, y - half / 2), (x, y + half / 2), (x + half, y - half / 2))
    elif direction == "up":
        points = ((x - half, y + half / 2), (x, y - half / 2), (x + half, y + half / 2))
    elif direction == "left":
        points = ((x + half / 2, y - half), (x - half / 2, y), (x + half / 2, y + half))
    else:
        points = ((x - half / 2, y - half), (x + half / 2, y), (x - half / 2, y + half))
    enabled = _state(option, QStyle.StateFlag.State_Enabled)
    pen = QPen(QColor(INK_SECONDARY if enabled else INK_DISABLED), 1.4)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPolyline(QPolygonF([QPointF(px, py) for px, py in points]))
    painter.restore()


FIELD_STATE_PROPERTY = "fieldState"
_FIELD_STATE_COLORS = {"error": "#c62828", "warning": "#B45309", "accent": ACCENT}


def set_field_state(widget: QWidget, state: str | None) -> None:
    """Mark an input with an error/warning/accent border drawn by the app style."""
    if state is not None and state not in _FIELD_STATE_COLORS:
        raise ValueError(f"Unknown field state: {state}")
    value = state or ""
    if widget.property(FIELD_STATE_PROPERTY) == value:
        return
    widget.setProperty(FIELD_STATE_PROPERTY, value)
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)
    widget.update()


def _field_state_color(widget: QWidget | None) -> str | None:
    if widget is None:
        return None
    value = widget.property(FIELD_STATE_PROPERTY)
    return _FIELD_STATE_COLORS.get(value) if isinstance(value, str) else None


def paint_input_frame(
    rect: QRect,
    option: QStyleOption,
    painter: QPainter,
    widget: QWidget | None,
    *,
    read_only: bool = False,
) -> None:
    """Draw the rounded field frame shared by combo boxes and spin boxes."""
    enabled = _state(option, QStyle.StateFlag.State_Enabled)
    hover = enabled and _state(option, QStyle.StateFlag.State_MouseOver)
    focus = enabled and (
        _state(option, QStyle.StateFlag.State_HasFocus)
        or _state(option, QStyle.StateFlag.State_On)
    )
    field_color = _field_state_color(widget)
    if not enabled:
        fill, border = SURFACE_CHROME, "#DCDCDC"
    else:
        fill = "#F6F6F6" if read_only else "#FFFFFF"
        if field_color is not None:
            border = field_color
        elif focus:
            border = ACCENT
        else:
            border = CONTROL_BORDER_HOVER if hover else CONTROL_BORDER
    frame = QRectF(rect).adjusted(0.5, 0.5, -0.5, -0.5)
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setPen(QPen(QColor(border), 1.0))
    painter.setBrush(QColor(fill))
    painter.drawRoundedRect(frame, 2.0, 2.0)
    painter.restore()


def _chevron_option(option: QStyleOption, rect: QRect, *, enabled: bool) -> QStyleOption:
    arrow = QStyleOption(option)
    arrow.rect = rect
    arrow.state = (
        QStyle.StateFlag.State_Enabled if enabled else QStyle.StateFlag.State_None
    )
    return arrow


class _DesktopProxyStyle(QProxyStyle):
    """Fusion base with styled combo popups, crisp indicators and thin chevrons."""

    def __init__(self) -> None:
        super().__init__("Fusion")

    def drawPrimitive(  # noqa: N802 - Qt virtual API
        self,
        element: QStyle.PrimitiveElement,
        option: QStyleOption,
        painter: QPainter,
        widget: QWidget | None = None,
    ) -> None:
        if element == QStyle.PrimitiveElement.PE_IndicatorCheckBox:
            paint_check_indicator(option, painter)
            return
        if element == QStyle.PrimitiveElement.PE_IndicatorRadioButton:
            paint_radio_indicator(option, painter)
            return
        direction = _ARROW_ELEMENTS.get(element)
        if direction is not None:
            paint_chevron(direction, option, painter)
            return
        if (
            element == QStyle.PrimitiveElement.PE_PanelLineEdit
            and widget is not None
            and isinstance(widget.parentWidget(), (QAbstractSpinBox, QComboBox))
        ):
            return  # The owning field already painted its rounded background.
        super().drawPrimitive(element, option, painter, widget)

    def subControlRect(  # noqa: N802 - Qt virtual API
        self,
        control: QStyle.ComplexControl,
        option: QStyleOptionComplex,
        sub_control: QStyle.SubControl,
        widget: QWidget | None = None,
    ) -> QRect:
        # Qt accepts a null widget; the PySide6 stub declares it non-optional.
        rect = super().subControlRect(control, option, sub_control, widget)  # type: ignore[arg-type]
        inset_field = (
            control == QStyle.ComplexControl.CC_SpinBox
            and sub_control == QStyle.SubControl.SC_SpinBoxEditField
        ) or (
            control == QStyle.ComplexControl.CC_ComboBox
            and sub_control == QStyle.SubControl.SC_ComboBoxEditField
            and isinstance(option, QStyleOptionComboBox)
            and not option.editable
        )
        # Align field text with the 6 px inner padding used by line edits.
        return rect.adjusted(4, 0, 0, 0) if inset_field else rect

    def sizeFromContents(  # noqa: N802 - Qt virtual API
        self,
        contents: QStyle.ContentsType,
        option: QStyleOption,
        size: QSize,
        widget: QWidget | None = None,
    ) -> QSize:
        result = super().sizeFromContents(contents, option, size, widget)  # type: ignore[arg-type]
        if contents in (
            QStyle.ContentsType.CT_ComboBox,
            QStyle.ContentsType.CT_SpinBox,
        ):
            # One field height for combo boxes, spin boxes and line edits.
            result.setHeight(max(result.height(), FIELD_HEIGHT))
        return result

    def drawComplexControl(  # noqa: N802 - Qt virtual API
        self,
        control: QStyle.ComplexControl,
        option: QStyleOptionComplex,
        painter: QPainter,
        widget: QWidget | None = None,
    ) -> None:
        if (
            control == QStyle.ComplexControl.CC_ComboBox
            and isinstance(option, QStyleOptionComboBox)
            and not option.editable
        ):
            self._draw_combo_box(option, painter, widget)
            return
        if control == QStyle.ComplexControl.CC_SpinBox and isinstance(
            option, QStyleOptionSpinBox
        ):
            self._draw_spin_box(option, painter, widget)
            return
        super().drawComplexControl(control, option, painter, widget)

    def _draw_combo_box(
        self,
        option: QStyleOptionComboBox,
        painter: QPainter,
        widget: QWidget | None,
    ) -> None:
        paint_input_frame(option.rect, option, painter, widget)
        if option.subControls & QStyle.SubControl.SC_ComboBoxArrow:
            arrow = self.subControlRect(
                QStyle.ComplexControl.CC_ComboBox,
                option,
                QStyle.SubControl.SC_ComboBoxArrow,
                widget,
            )
            enabled = _state(option, QStyle.StateFlag.State_Enabled)
            paint_chevron("down", _chevron_option(option, arrow, enabled=enabled), painter)

    def _draw_spin_box(
        self,
        option: QStyleOptionSpinBox,
        painter: QPainter,
        widget: QWidget | None,
    ) -> None:
        steps = option.stepEnabled
        read_only = steps == QAbstractSpinBox.StepEnabledFlag.StepNone
        if option.frame:
            paint_input_frame(option.rect, option, painter, widget, read_only=read_only)
        if read_only or not _state(option, QStyle.StateFlag.State_Enabled):
            return  # Display-only values do not advertise stepping controls.
        for sub_control, step_flag, direction in (
            (
                QStyle.SubControl.SC_SpinBoxUp,
                QAbstractSpinBox.StepEnabledFlag.StepUpEnabled,
                "up",
            ),
            (
                QStyle.SubControl.SC_SpinBoxDown,
                QAbstractSpinBox.StepEnabledFlag.StepDownEnabled,
                "down",
            ),
        ):
            if not option.subControls & sub_control:
                continue
            rect = self.subControlRect(
                QStyle.ComplexControl.CC_SpinBox, option, sub_control, widget
            )
            active = bool(option.activeSubControls & sub_control)
            if active and _state(option, QStyle.StateFlag.State_MouseOver):
                pressed = _state(option, QStyle.StateFlag.State_Sunken)
                painter.save()
                painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor("#E0E0E0" if pressed else "#EFEFEF"))
                painter.drawRoundedRect(QRectF(rect).adjusted(1, 1, -2, -1), 3.0, 3.0)
                painter.restore()
            paint_chevron(
                direction,
                _chevron_option(option, rect, enabled=bool(steps & step_flag)),
                painter,
            )

    @overload
    def polish(self, application: QApplication, /) -> None: ...

    @overload
    def polish(self, widget: QWidget, /) -> None: ...

    @overload
    def polish(
        self,
        palette: QPalette | Qt.GlobalColor | QColor,
        /,
    ) -> None: ...

    def polish(
        self,
        target: QApplication | QWidget | QPalette | Qt.GlobalColor | QColor,
    ) -> None:
        if isinstance(target, QComboBox):
            configure_combo_box_popup(target)
        super().polish(target)


def application_palette() -> QPalette:
    """Neutral ink-on-white palette shared by natively painted controls."""
    palette = QPalette()
    roles = (
        (QPalette.ColorRole.Window, SURFACE_WINDOW),
        (QPalette.ColorRole.WindowText, INK),
        (QPalette.ColorRole.Base, "#FFFFFF"),
        (QPalette.ColorRole.AlternateBase, SURFACE_CARD),
        (QPalette.ColorRole.Text, INK),
        (QPalette.ColorRole.Button, SURFACE_CHROME),
        (QPalette.ColorRole.ButtonText, INK),
        (QPalette.ColorRole.BrightText, "#FFFFFF"),
        (QPalette.ColorRole.Highlight, ACCENT),
        (QPalette.ColorRole.HighlightedText, "#FFFFFF"),
        (QPalette.ColorRole.ToolTipBase, INK),
        (QPalette.ColorRole.ToolTipText, SURFACE_CARD),
        (QPalette.ColorRole.PlaceholderText, INK_DISABLED),
        (QPalette.ColorRole.Link, ACCENT),
        (QPalette.ColorRole.Light, "#FFFFFF"),
        (QPalette.ColorRole.Midlight, "#E8E8E8"),
        (QPalette.ColorRole.Mid, CONTROL_BORDER),
        (QPalette.ColorRole.Dark, INK_DISABLED),
        (QPalette.ColorRole.Shadow, INK_MUTED),
    )
    for role, color in roles:
        palette.setColor(role, QColor(color))
    for role in (
        QPalette.ColorRole.WindowText,
        QPalette.ColorRole.Text,
        QPalette.ColorRole.ButtonText,
    ):
        palette.setColor(QPalette.ColorGroup.Disabled, role, QColor(INK_DISABLED))
    palette.setColor(
        QPalette.ColorGroup.Disabled, QPalette.ColorRole.Base, QColor(SURFACE_CHROME)
    )
    return palette


def apply_application_style(application: QApplication) -> None:
    """Apply a native-looking light theme without fixed widget geometry."""
    # Microsoft YaHei UI contains both Chinese and Latin glyphs on supported
    # Windows installations; Qt falls back to the native system font elsewhere.
    font = QFont("Microsoft YaHei UI", 9)
    font.setStyleHint(QFont.StyleHint.System)
    application.setStyle(_DesktopProxyStyle())
    application.setPalette(application_palette())
    application.setFont(font)
    application.setStyleSheet(APPLICATION_STYLE_SHEET)
    for widget in application.allWidgets():
        if isinstance(widget, QComboBox):
            configure_combo_box_popup(widget)


def _set_action_button_cursor(button: QPushButton | QToolButton) -> None:
    """Use a click cursor only while a discrete action is available."""
    cursor = (
        Qt.CursorShape.PointingHandCursor
        if button.isEnabled()
        else Qt.CursorShape.ArrowCursor
    )
    button.setCursor(cursor)


class _ActionButtonCursorFilter(QObject):
    """Keep action-button cursors synchronized with enabled state changes."""

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if isinstance(watched, (QPushButton, QToolButton)) and (
            event.type() is QEvent.Type.EnabledChange
        ):
            _set_action_button_cursor(watched)
        return super().eventFilter(watched, event)


_ACTION_BUTTON_CURSOR_FILTER: _ActionButtonCursorFilter | None = None


def _action_button_cursor_filter() -> _ActionButtonCursorFilter:
    global _ACTION_BUTTON_CURSOR_FILTER
    if _ACTION_BUTTON_CURSOR_FILTER is None or not Shiboken.isValid(
        _ACTION_BUTTON_CURSOR_FILTER
    ):
        _ACTION_BUTTON_CURSOR_FILTER = _ActionButtonCursorFilter()
    return _ACTION_BUTTON_CURSOR_FILTER


def configure_action_button_cursors(root: QWidget) -> None:
    """Apply enabled-state-aware click cursors to discrete action buttons."""
    cursor_filter = _action_button_cursor_filter()
    buttons: list[QPushButton | QToolButton] = [
        *root.findChildren(QPushButton),
        *root.findChildren(QToolButton),
    ]
    if isinstance(root, (QPushButton, QToolButton)):
        buttons.append(root)
    for button in buttons:
        if not bool(button.property("actionButtonCursorConfigured")):
            button.setProperty("actionButtonCursorConfigured", True)
            button.installEventFilter(cursor_filter)
        _set_action_button_cursor(button)


__all__ = [
    "ACCENT",
    "FIELD_STATE_PROPERTY",
    "NAVY",
    "application_palette",
    "apply_application_style",
    "configure_action_button_cursors",
    "configure_combo_box_popup",
    "set_field_state",
]
