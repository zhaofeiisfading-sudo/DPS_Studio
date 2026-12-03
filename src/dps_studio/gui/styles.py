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


# Design tokens (light, neutral, instrument-like):
#   chrome #F6F6F7 · surface #FFFFFF · subtle #FAFAFA · hairline #E4E4E7
#   ink #18181B · secondary #52525B · muted #71717A · disabled #A1A1AA
#   accent (selection, focus, active indicators) #2563EB
# Combo-box popup colors stay on the contrast-tested light-blue family.
INK = "#18181B"
INK_SECONDARY = "#52525B"
INK_MUTED = "#71717A"
INK_DISABLED = "#A1A1AA"
HAIRLINE = "#E4E4E7"
CONTROL_BORDER = "#D4D4D8"
ACCENT = "#2563EB"
ACCENT_PRESSED = "#1D4ED8"
FIELD_HEIGHT = 24

APPLICATION_STYLE_SHEET = """
QMainWindow, QDialog {
    background: #F6F6F7;
    color: #18181B;
}
QToolTip {
    background: #18181B; color: #FAFAFA; border: 1px solid #18181B; padding: 4px 7px;
}
QMenuBar {
    background: #FAFAFA;
    color: #18181B;
    border: none;
}
QMenuBar::item {
    padding: 4px 10px;
    background: transparent;
    border-radius: 5px;
}
QMenuBar::item:selected {
    background: #EDEDEF;
    color: #18181B;
}
QMenuBar::item:pressed {
    background: #E4E4E7;
    color: #18181B;
}
QMenu {
    background: #FFFFFF;
    color: #18181B;
    border: 1px solid #E4E4E7;
    padding: 4px;
}
QMenu::item {
    padding: 5px 26px 5px 22px;
    border: 1px solid transparent;
    border-radius: 5px;
    color: #18181B;
}
QMenu::item:selected {
    background: #F4F4F5;
    color: #18181B;
    border-color: #E4E4E7;
}
QMenu::item:disabled {
    color: #A1A1AA;
    background: transparent;
    border-color: transparent;
}
QMenu::separator {
    height: 1px;
    background: #E4E4E7;
    margin: 4px 8px;
}
QToolBar { background: #FAFAFA; border: none; spacing: 4px; }
QToolBar#mainToolbar {
    background: #FAFAFA; border: none; border-bottom: 1px solid #E4E4E7;
    padding: 4px 10px; spacing: 6px;
}
QToolBar::separator { width: 1px; background: #E4E4E7; margin: 6px 4px; }
QToolButton {
    padding: 4px 8px; border-radius: 6px; border: 1px solid transparent; color: #18181B;
}
QToolButton:hover:enabled { background: #EDEDEF; }
QToolButton:pressed:enabled { background: #E4E4E7; }
QToolButton:disabled { color: #A1A1AA; }
QStatusBar, QStatusBar#mainStatusBar {
    background: #FAFAFA; color: #52525B; border-top: 1px solid #E4E4E7;
}
QStatusBar::item { border: none; }
QStatusBar QLabel { padding: 1px 6px; color: #52525B; }
QListWidget#workflowNavigation {
    background: transparent; border: none; padding: 5px 0px 4px 0px; outline: none;
}
QListWidget#workflowNavigation::item {
    color: #52525B; padding: 5px 14px; margin-right: 4px;
    border: 1px solid transparent; border-radius: 7px;
}
QListWidget#workflowNavigation::item:disabled { color: #A1A1AA; }
QListWidget#workflowNavigation::item:hover:enabled {
    background: #EDEDEF; color: #18181B;
}
QListWidget#workflowNavigation::item:selected {
    background: #18181B; color: #FFFFFF; border-color: #18181B; font-weight: 600;
}
QSplitter::handle { background: transparent; }
QSplitter::handle:hover, QMainWindow::separator:hover { background: #D4D4D8; }
QMainWindow::separator { background: #F6F6F7; width: 5px; height: 5px; }
QDockWidget { color: #52525B; }
QDockWidget::title {
    background: #FAFAFA; padding: 5px 8px; border-top: 1px solid #E4E4E7;
    border-bottom: 1px solid #E4E4E7;
}
QTabWidget::pane {
    border: 1px solid #E4E4E7; background: #FFFFFF; border-radius: 8px; top: -1px;
}
QTabWidget#scienceTabs > QStackedWidget {
    background: #FFFFFF; border: 1px solid #E4E4E7;
    border-bottom-left-radius: 10px; border-bottom-right-radius: 10px;
    border-top-right-radius: 10px;
}
QTableWidget, QTableView, QPlainTextEdit {
    border: 1px solid #E4E4E7;
    background: #FFFFFF;
    color: #18181B;
}
QScrollArea { border: none; background: transparent; }
QTableWidget, QTableView {
    border: none; gridline-color: #F0F0F1; alternate-background-color: #FAFAFA;
    selection-background-color: #EFF6FF; selection-color: #18181B;
}
QHeaderView::section {
    padding: 5px 8px; background: #FAFAFA; color: #52525B; font-weight: 600;
    border: none; border-bottom: 1px solid #E4E4E7; border-right: 1px solid #F0F0F1;
}
QWidget#analysisParameterPanel { background: #F6F6F7; border: none; }
QStackedWidget#parameterStack, QWidget[inspectorPage="true"] { background: #F6F6F7; }
QScrollArea[inspectorScroll="true"] { border: none; background: transparent; }
QFrame[inspectorCard="true"] {
    background: #FFFFFF; border: 1px solid #E4E4E7; border-radius: 10px;
}
QFrame[inspectorCard="true"] QLabel { color: #3F3F46; }
QLabel[role="cardTitle"] { color: #18181B; font-weight: 600; }
QToolButton[accordionToggle="true"] {
    text-align: left; background: transparent; border: none; color: #18181B;
    font-weight: 600; padding: 4px 2px;
}
QToolButton[accordionToggle="true"]:hover { background: #F4F4F5; }
QFrame[banner="info"], QLabel[role="badge"] {
    background: #F4F4F5; color: #3F3F46; border: 1px solid #E4E4E7; border-radius: 7px;
}
QFrame[banner="info"] QLabel { color: #3F3F46; }
QFrame[banner="success"] { background: #F0FDF4; border: 1px solid #BBF7D0; border-radius: 7px; }
QFrame[banner="success"] QLabel { color: #166534; }
QFrame[banner="warning"] { background: #FFFBEB; border: 1px solid #FDE68A; border-radius: 7px; }
QFrame[banner="warning"] QLabel { color: #92400E; }
QFrame[banner="error"] { background: #FEF2F2; border: 1px solid #FECACA; border-radius: 7px; }
QFrame[banner="error"] QLabel { color: #B91C1C; }
QLabel[role="badge"] { padding: 3px 8px; }
QFrame[eventCandidate="true"] {
    background: #FAFAFA; border: 1px solid #E4E4E7; border-radius: 8px;
}
QRadioButton[ridgeMode="true"] { padding: 4px 8px; border-radius: 6px; }
QRadioButton[ridgeMode="true"]:hover:enabled { background: #F4F4F5; }
QRadioButton[ridgeMode="true"]:checked { background: #EFF6FF; color: #1D4ED8; }
QWidget[plotToolbar="true"] { background: transparent; }
QWidget[plotToolbar="true"] QLabel { color: #52525B; }
QWidget[plotToolbar="true"] QPushButton { min-height: 20px; padding: 2px 8px; }
QWidget[plotToolbar="true"] QToolButton { padding: 2px 4px; min-height: 20px; }
QWidget[plotToolbar="true"] QToolButton:checked { background: #EFF6FF; }
QWidget[plotToolbar="true"] QComboBox { font-size: 11px; }
QWidget[plotToolbar="true"] QToolButton[plotAction="true"] {
    background: #FFFFFF; border: 1px solid #E4E4E7; border-radius: 6px;
    color: #18181B; font-size: 11px; padding: 2px 8px; min-height: 20px;
}
QWidget[plotToolbar="true"] QToolButton[plotAction="true"]:hover:enabled {
    background: #F4F4F5; border-color: #D4D4D8;
}
QWidget[plotToolbar="true"] QToolButton[plotAction="true"]:checked:enabled,
QWidget[plotToolbar="true"] QToolButton[plotAction="true"]:pressed:enabled {
    background: #EFF6FF; border-color: #2563EB; color: #1D4ED8;
}
QWidget[plotToolbar="true"] QToolButton[plotAction="true"]:disabled {
    background: #FAFAFA; color: #A1A1AA; border-color: #F0F0F1;
}
QScrollArea#comparisonSeriesScroll { border: none; background: transparent; }
QLabel[role="hudReadout"] {
    background: #F4F4F5; color: #3F3F46; padding: 3px 6px; border-radius: 6px;
    font-family: Consolas, "Cascadia Mono", monospace; font-size: 11px;
}
QLabel[role="plotFooter"], QLabel[role="workflowChip"] {
    background: transparent; color: #71717A; padding: 2px 4px; font-size: 11px;
}
QLabel[role="plotNotice"] {
    background: #F4F4F5; color: #3F3F46; padding: 4px 8px; font-size: 11px;
    border: 1px solid #E4E4E7; border-radius: 6px;
}
QWidget#rawWelcomeOverlay { background: #FFFFFF; }
QFrame[welcomeCard="true"] { background: white; border: 1px solid #E4E4E7; border-radius: 12px; }
QLabel#rawWelcomeTitle { color: #18181B; font-size: 20px; font-weight: 600; }
QFrame[settingsStrip="true"] { background: #FAFAFA; border: 1px solid #E4E4E7; border-radius: 8px; }
QTabBar::tab {
    color: #52525B;
    background: transparent;
    padding: 5px 12px;
    border: none;
    border-bottom: 2px solid transparent;
}
QTabBar::tab:hover:enabled { color: #18181B; }
QTabBar::tab:selected {
    color: #18181B;
    border-bottom-color: #2563EB;
}
QTabBar::tab:disabled { color: #A1A1AA; }
QTabWidget#scienceTabs > QTabBar { qproperty-drawBase: 0; }
QTabWidget#scienceTabs > QTabBar::tab {
    min-height: 26px; padding: 5px 12px; background: transparent; color: #52525B;
}
QTabWidget#scienceTabs > QTabBar::tab:hover:enabled { color: #18181B; }
QTabWidget#scienceTabs > QTabBar::tab:selected {
    color: #18181B; border-bottom: 2px solid #2563EB;
}
QTabWidget#scienceTabs > QTabBar::tab:disabled { color: #A1A1AA; }
QPushButton, QPushButton[variant="secondary"] {
    min-height: 22px; padding: 2px 8px; border: 1px solid #D4D4D8;
    border-radius: 7px; background: #FFFFFF; color: #18181B;
}
QPushButton:hover:enabled { background: #F4F4F5; border-color: #A1A1AA; }
QPushButton:pressed:enabled, QPushButton:checked { background: #E4E4E7; }
QPushButton[variant="ghost"] { background: transparent; border-color: transparent; color: #3F3F46; }
QPushButton[variant="ghost"]:hover:enabled { background: #F4F4F5; border-color: transparent; }
QPushButton[variant="ghost"]:pressed:enabled { background: #E4E4E7; }
QPushButton[editing="true"] {
    background: #EFF6FF; border: 1px solid #2563EB; color: #1D4ED8; font-weight: 600;
}
QPushButton[editing="true"]:hover:enabled { background: #DBEAFE; border-color: #1D4ED8; }
QPushButton[variant="primary"], QPushButton:default:enabled {
    min-height: 30px; border-radius: 8px; background: #18181B; color: #FFFFFF;
    border: 1px solid #18181B; font-weight: 600;
}
QPushButton[variant="primary"]:hover:enabled, QPushButton:default:hover:enabled {
    background: #27272A; border-color: #27272A;
}
QPushButton[variant="primary"]:pressed:enabled, QPushButton:default:pressed:enabled {
    background: #3F3F46; border-color: #3F3F46;
}
QPushButton:disabled, QPushButton[variant="primary"]:disabled {
    background: #F4F4F5; color: #A1A1AA; border-color: #E4E4E7;
}
QPushButton[variant="ghost"]:disabled { background: transparent; border-color: transparent; }
QLineEdit {
    min-height: 20px;
    padding: 1px 6px;
    border: 1px solid #D4D4D8;
    border-radius: 6px;
    background: #FFFFFF;
    color: #18181B;
    selection-background-color: #DBEAFE;
    selection-color: #18181B;
}
QAbstractSpinBox, QLineEdit { font-family: Consolas, "Cascadia Mono", "Microsoft YaHei UI"; }
QLineEdit:hover:enabled { border-color: #A1A1AA; }
QPushButton:focus:enabled { border-color: #2563EB; }
QLineEdit:focus { border: 1px solid #2563EB; }
QLineEdit:disabled {
    background: #FAFAFA;
    color: #A1A1AA;
    border-color: #E4E4E7;
}
QLineEdit[readOnly="true"] { background: #FAFAFA; }
QLineEdit[fieldState="error"] { border-color: #c62828; }
QLineEdit[fieldState="warning"] { border-color: #B45309; }
QLineEdit[fieldState="accent"] { border-color: #2563EB; }
QComboBox QAbstractItemView {
    background: #ffffff;
    color: #1b2a3b;
    border: 1px solid #E4E4E7;
    padding: 3px;
    outline: none;
    selection-background-color: #e4f0f8;
    selection-color: #102a43;
}
QComboBox QAbstractItemView::item {
    min-height: 22px;
    padding: 2px 6px;
    color: #1b2a3b;
    background: transparent;
    border: 1px solid transparent;
    border-radius: 5px;
}
QComboBox QAbstractItemView::item:selected {
    background: #e4f0f8;
    color: #102a43;
    border-color: #b7d2e6;
}
QComboBox QAbstractItemView::item:hover:enabled,
QComboBox QAbstractItemView::item:selected:hover:enabled {
    background: #d2e5f3;
    color: #0d2338;
    border-color: #79a7c7;
}
QComboBox QAbstractItemView::item:pressed:enabled,
QComboBox QAbstractItemView::item:selected:pressed:enabled {
    background: #c1dcf0;
    color: #091d30;
    border-color: #5c8eac;
}
QComboBox QAbstractItemView::item:disabled,
QComboBox QAbstractItemView::item:disabled:hover {
    color: #8a99a8;
    background: transparent;
    border-color: transparent;
}
QRadioButton, QCheckBox { spacing: 7px; padding: 2px; color: #18181B; }
QRadioButton:disabled, QCheckBox:disabled { color: #A1A1AA; }
QRadioButton:checked { color: #18181B; font-weight: 600; }
QLabel#sectionTitle { color: #18181B; font-weight: 600; padding: 2px 0; }
QLabel#plannedNotice { color: #71717A; }
QProgressBar { background: #E4E4E7; border: none; border-radius: 2px; min-height: 4px; max-height: 4px; }
QProgressBar::chunk { background: #2563EB; border-radius: 2px; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px 1px; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 1px 2px; }
QScrollBar::handle:vertical { background: #D4D4D8; border-radius: 4px; min-height: 28px; }
QScrollBar::handle:horizontal { background: #D4D4D8; border-radius: 4px; min-width: 28px; }
QScrollBar::handle:hover { background: #A1A1AA; }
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
    palette.setColor(QPalette.ColorRole.Text, QColor("#1b2a3b"))
    palette.setColor(QPalette.ColorRole.Highlight, QColor("#e4f0f8"))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#102a43"))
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
        fill = QColor("#FFFFFF" if enabled else "#F4F4F5")
        border = QColor(INK_MUTED if hover else (INK_DISABLED if enabled else CONTROL_BORDER))
    radius = max(2.5, side * 0.26)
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
        border = QColor(INK_MUTED if hover else (INK_DISABLED if enabled else CONTROL_BORDER))
        painter.setPen(QPen(border, 1.0))
        painter.setBrush(QColor("#FFFFFF" if enabled else "#F4F4F5"))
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
        fill, border = "#FAFAFA", HAIRLINE
    else:
        fill = "#FAFAFA" if read_only else "#FFFFFF"
        if field_color is not None:
            border = field_color
        elif focus:
            border = ACCENT
        else:
            border = INK_DISABLED if hover else CONTROL_BORDER
    frame = QRectF(rect).adjusted(0.5, 0.5, -0.5, -0.5)
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setPen(QPen(QColor(border), 1.0))
    painter.setBrush(QColor(fill))
    painter.drawRoundedRect(frame, 6.0, 6.0)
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
                painter.setBrush(QColor(HAIRLINE if pressed else "#F4F4F5"))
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
        (QPalette.ColorRole.Window, "#F6F6F7"),
        (QPalette.ColorRole.WindowText, INK),
        (QPalette.ColorRole.Base, "#FFFFFF"),
        (QPalette.ColorRole.AlternateBase, "#FAFAFA"),
        (QPalette.ColorRole.Text, INK),
        (QPalette.ColorRole.Button, "#FFFFFF"),
        (QPalette.ColorRole.ButtonText, INK),
        (QPalette.ColorRole.BrightText, "#FFFFFF"),
        (QPalette.ColorRole.Highlight, ACCENT),
        (QPalette.ColorRole.HighlightedText, "#FFFFFF"),
        (QPalette.ColorRole.ToolTipBase, INK),
        (QPalette.ColorRole.ToolTipText, "#FAFAFA"),
        (QPalette.ColorRole.PlaceholderText, INK_DISABLED),
        (QPalette.ColorRole.Link, ACCENT),
        (QPalette.ColorRole.Light, "#FFFFFF"),
        (QPalette.ColorRole.Midlight, "#F4F4F5"),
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
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Base, QColor("#FAFAFA"))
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
    "FIELD_STATE_PROPERTY",
    "application_palette",
    "apply_application_style",
    "configure_action_button_cursors",
    "configure_combo_box_popup",
    "set_field_state",
]
