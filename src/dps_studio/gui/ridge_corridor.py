"""PyQtGraph editing for a channel-local manual frequency search region.

Interaction model
-----------------
* Idle: confirmed upper/lower boundaries are open polylines. Vertices can be
  dragged any number of times, a click on a segment inserts a vertex, and a
  right click (or Shift/Ctrl+click) on a vertex removes it while two remain.
* Draw mode (no boundary yet, or an explicit redraw): left clicks append
  vertices from left to right with a live rubber-band preview. A double click,
  Enter or the panel button finishes once two vertices exist.
* Adjust mode (the boundary already exists): the existing polyline stays
  visible and emphasized and every vertex edit is applied until the user
  explicitly finishes.

Every edit is validated in SI units by the core models before it is published.
ROI items are never torn down inside their own mouse handlers; structural
refreshes are queued to the next event-loop turn.
"""

from __future__ import annotations

import math
from typing import Any, Literal

import numpy as np
import pyqtgraph as pg  # type: ignore[import-untyped]
from pyqtgraph.graphicsItems.ROI import Handle  # type: ignore[import-untyped]
from PySide6.QtCore import QMetaObject, QObject, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor

from dps_studio.core.ridge import (
    ManualFrequencyBoundary,
    ManualFrequencyRegion,
    RidgeConfigurationError,
    RidgeCorridorConstraint,
    RidgeSearchConstraint,
    evaluate_manual_frequency_region_bounds,
)
from dps_studio.core.time_frequency import STFTResult


BoundaryKind = Literal["upper", "lower"]
EditMode = Literal["draw", "adjust"]
_BOUNDARY_KINDS: tuple[BoundaryKind, BoundaryKind] = ("upper", "lower")

# Both editable and result views use this compact, theme-safe overlay palette.
# The fill intentionally remains very transparent so the spectrum stays legible.
_UPPER_COLOR = "#D55E00"
_LOWER_COLOR = "#0072B2"
_INVALID_COLOR = "#D62728"
_ALLOWED_FILL_RGBA = (0, 114, 178, 50)
_HANDLE_RADIUS = 5.0
_ACTIVE_HANDLE_RADIUS = 7.5
_HANDLE_HOVER_COLOR = "#FFFFFF"


def _boundary_view_points(boundary: ManualFrequencyBoundary) -> list[tuple[float, float]]:
    """Return display coordinates (μs, GHz) for one SI boundary."""
    return [
        (float(time_s) * 1.0e6, float(frequency_hz) * 1.0e-9)
        for time_s, frequency_hz in zip(
            boundary.control_times_s,
            boundary.control_frequencies_hz,
            strict=True,
        )
    ]


def _boundary_si_points(boundary: ManualFrequencyBoundary) -> list[tuple[float, float]]:
    return [
        (float(time_s), float(frequency_hz))
        for time_s, frequency_hz in zip(
            boundary.control_times_s,
            boundary.control_frequencies_hz,
            strict=True,
        )
    ]


def _boundary_from_points(points: list[tuple[float, float]]) -> ManualFrequencyBoundary:
    """Build a core boundary; the core model rejects unordered times."""
    return ManualFrequencyBoundary(
        control_times_s=np.array([point[0] for point in points], dtype=np.float64),
        control_frequencies_hz=np.array([point[1] for point in points], dtype=np.float64),
    )


def _same_boundary(
    first: ManualFrequencyBoundary | None,
    second: ManualFrequencyBoundary | None,
) -> bool:
    if first is None or second is None:
        return first is second
    return bool(
        np.array_equal(first.control_times_s, second.control_times_s)
        and np.array_equal(first.control_frequencies_hz, second.control_frequencies_hz)
    )


class _VertexHandle(Handle):  # type: ignore[misc]
    """Free polyline vertex that clamps every drag before any ROI moves it.

    PyQtGraph shares one handle between the polyline and its two segments and
    forwards the same scene position to each owner, so the clamp must happen at
    the handle rather than in one ROI.
    """

    def movePoint(  # noqa: N802 - PyQtGraph virtual API
        self,
        pos: Any,
        modifiers: Any = None,
        finish: bool = True,
    ) -> None:
        owner = self.parentItem()
        if isinstance(owner, _BoundaryPolyLineROI):
            pos = owner.constrained_scene_position(self, QPointF(pos))
        super().movePoint(pos, modifiers, finish)

    def set_radius(self, radius: float) -> None:
        """Resize the vertex marker in place without rebuilding the ROI."""
        if math.isclose(float(getattr(self, "radius", radius)), radius):
            return
        self.prepareGeometryChange()
        self.radius = radius
        self.buildPath()
        self._shape = None
        self.update()


class _BoundaryPolyLineROI(pg.PolyLineROI):  # type: ignore[misc]
    """Open polyline with ordered vertices and explicit insert/remove gestures.

    PyQtGraph's own segment insertion and context-menu removal mutate the ROI
    before any validation. Both are replaced by requests that the controller
    validates in SI units before it rebuilds the polyline.
    """

    sigVertexInsertRequested = Signal(int, object)
    sigVertexRemoveRequested = Signal(int)

    def __init__(
        self,
        positions: list[tuple[float, float]],
        *,
        handle_radius: float = _HANDLE_RADIUS,
        **kwargs: Any,
    ) -> None:
        self._interactive = True
        super().__init__([], closed=False, **kwargs)
        self.handleSize = handle_radius
        self.setPoints(positions)

    @property
    def interactive(self) -> bool:
        return self._interactive

    def set_interactive(self, interactive: bool) -> None:
        """Expose vertex gestures only for the boundary that may be edited."""
        self._interactive = bool(interactive)
        self._apply_interaction()

    def addHandle(  # noqa: N802 - PyQtGraph virtual API
        self,
        info: dict[str, Any],
        index: int | None = None,
    ) -> Any:
        if info.get("item") is None:
            info["item"] = _VertexHandle(
                self.handleSize,
                typ=info["type"],
                pen=self.handlePen,
                hoverPen=self.handleHoverPen,
                parent=self,
                antialias=self._antialias,
            )
        handle = super().addHandle(info, index=index)
        handle.sigClicked.connect(self._vertex_clicked)
        handle.setCursor(Qt.CursorShape.SizeAllCursor)
        return handle

    def addSegment(  # noqa: N802 - PyQtGraph virtual API
        self,
        h1: Any,
        h2: Any,
        index: int | None = None,
    ) -> None:
        super().addSegment(h1, h2, index=index)
        for handle in (h1, h2):
            # Removal is an explicit validated request, never PyQtGraph's menu.
            handle.setDeletable(False)
        self._apply_interaction()

    def segmentClicked(  # noqa: N802 - PyQtGraph slot API
        self,
        segment: Any,
        ev: Any = None,
        pos: Any = None,
    ) -> None:
        if ev is not None:
            if ev.button() != Qt.MouseButton.LeftButton:
                return
            pos = segment.mapToParent(ev.pos())
        elif pos is None:
            raise ValueError("A click event or a position is required.")
        if not self._interactive or segment not in self.segments:
            return
        index = self.segments.index(segment) + 1
        self.sigVertexInsertRequested.emit(index, QPointF(self.mapToParent(QPointF(pos))))

    def checkRemoveHandle(self, handle: Any) -> bool:  # noqa: N802 - PyQtGraph API
        return bool(self._interactive and len(self.handles) > 2)

    def constrained_scene_position(self, handle: Any, scene_position: QPointF) -> QPointF:
        """Clamp a dragged vertex to the analysis box and between its neighbors."""
        local = self.mapFromScene(scene_position)
        x = float(local.x())
        y = float(local.y())
        width = 0.0
        bounds = self.maxBounds
        if isinstance(bounds, QRectF) and bounds.isValid():
            local_bounds = self.mapRectFromParent(bounds)
            width = abs(float(local_bounds.width()))
            x = min(max(x, float(local_bounds.left())), float(local_bounds.right()))
            y = min(max(y, float(local_bounds.top())), float(local_bounds.bottom()))
        handles = self.getHandles()
        try:
            index = self.indexOfHandle(handle)
        except Exception:  # noqa: BLE001 - PyQtGraph raises a bare Exception.
            index = -1
        if index >= 0:
            epsilon = max(width * 1.0e-6, 1.0e-9)
            lower = (
                float(handles[index - 1].pos().x()) + epsilon if index > 0 else -math.inf
            )
            upper = (
                float(handles[index + 1].pos().x()) - epsilon
                if index + 1 < len(handles)
                else math.inf
            )
            if lower <= upper:
                x = min(max(x, lower), upper)
            else:
                x = 0.5 * (lower + upper)
        return QPointF(self.mapToScene(QPointF(x, y)))

    def _apply_interaction(self) -> None:
        vertex_buttons = (
            Qt.MouseButton.LeftButton | Qt.MouseButton.RightButton
            if self._interactive
            else Qt.MouseButton.NoButton
        )
        segment_buttons = (
            Qt.MouseButton.LeftButton if self._interactive else Qt.MouseButton.NoButton
        )
        for handle in self.getHandles():
            handle.setAcceptedMouseButtons(vertex_buttons)
            handle.setVisible(self._interactive)
        for segment in self.segments:
            segment.setAcceptedMouseButtons(segment_buttons)
            if self._interactive:
                segment.setCursor(Qt.CursorShape.PointingHandCursor)
            else:
                segment.unsetCursor()

    def _vertex_clicked(self, handle: Any, event: Any) -> None:
        if not self._interactive:
            return
        button = event.button()
        modifier_click = bool(
            event.modifiers()
            & (Qt.KeyboardModifier.ShiftModifier | Qt.KeyboardModifier.ControlModifier)
        )
        if button == Qt.MouseButton.RightButton or (
            button == Qt.MouseButton.LeftButton and modifier_click
        ):
            event.accept()
            self.sigVertexRemoveRequested.emit(self.indexOfHandle(handle))


class RidgeCorridorController(QObject):
    """Edit optional upper/lower search boundaries in physical coordinates.

    The historical class name is retained to avoid a broad internal rename of
    Guided session wiring. New constraints are always ``ManualFrequencyRegion``.
    ``drawing`` remains the compatibility flag for "an edit session is active";
    ``edit_mode`` distinguishes a fresh draw from adjusting existing vertices.
    """

    constraint_changed = Signal(str, object)
    constraint_cleared = Signal(str)
    drawing_state_changed = Signal(bool)
    message = Signal(str)

    def __init__(self, plot_widget: Any, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._plot_widget = plot_widget
        self._stft_result: STFTResult | None = None
        self._analysis_start_time_s: float | None = None
        self._analysis_end_time_s: float | None = None
        self._minimum_frequency_hz: float | None = None
        self._maximum_frequency_hz: float | None = None
        self._channel_name: str | None = None
        self._constraint: RidgeSearchConstraint | None = None
        self._constraint_before_drawing: RidgeSearchConstraint | None = None
        self._drawing = False
        self._edit_mode: EditMode | None = None
        self._active_boundary: BoundaryKind | None = None
        self._last_edited_boundary: BoundaryKind = "upper"
        self._draft_points: list[tuple[float, float]] = []
        self._adjust_history: list[RidgeSearchConstraint | None] = []
        self._invalid_draft = False
        self._draft_curve: Any | None = None
        self._rubber_band: Any | None = None
        self._ghost_curve: Any | None = None
        self._boundary_rois: dict[BoundaryKind, Any] = {}
        self._boundary_connections: dict[BoundaryKind, list[QMetaObject.Connection]] = {}
        self._roi: Any | None = None  # compatibility alias for earlier tests
        self._upper_curve: Any | None = None
        self._lower_curve: Any | None = None
        self._fill_item: Any | None = None
        self._manual_region_visible = True
        self._overlay_timer = QTimer(self)
        self._overlay_timer.setSingleShot(True)
        self._overlay_timer.timeout.connect(self._sync_overlay)
        scene = self._plot_widget.scene()
        scene.sigMouseClicked.connect(self._scene_clicked)
        scene.sigMouseMoved.connect(self._scene_mouse_moved)

    @property
    def drawing(self) -> bool:
        return self._drawing

    @property
    def edit_mode(self) -> EditMode | None:
        """``"draw"`` for a fresh polyline, ``"adjust"`` for existing vertices."""
        return self._edit_mode if self._drawing else None

    @property
    def active_boundary(self) -> BoundaryKind | None:
        return self._active_boundary

    @property
    def invalid_draft(self) -> bool:
        return self._invalid_draft

    @property
    def constraint(self) -> RidgeSearchConstraint | None:
        return self._constraint

    @property
    def channel_name(self) -> str | None:
        return self._channel_name

    @property
    def upper_point_count(self) -> int:
        boundary = self._manual_region().upper_boundary
        if self._drawing and self._active_boundary == "upper":
            return len(self._draft_points)
        return 0 if boundary is None else boundary.control_point_count

    @property
    def lower_point_count(self) -> int:
        boundary = self._manual_region().lower_boundary
        if self._drawing and self._active_boundary == "lower":
            return len(self._draft_points)
        return 0 if boundary is None else boundary.control_point_count

    def has_confirmed_boundary(self, boundary: BoundaryKind) -> bool:
        """Return whether a boundary existed before the current edit session."""
        constraint = self._constraint_before_drawing if self._drawing else self._constraint
        return (
            self._boundary_from_region(self._region_for(constraint), boundary) is not None
        )

    def instructions(self) -> str:
        """Return the concise interaction hint for the active edit session."""
        if not self._drawing or self._active_boundary is None:
            return ""
        if self._edit_mode == "adjust":
            return self.tr(
                "调整现有控制点：直接拖动端点，点击线段可插入新点，"
                "右键控制点可删除；完成后点击按钮。"
            )
        label = self.tr("上边界") if self._active_boundary == "upper" else self.tr("下边界")
        return self.tr(
            "绘制{boundary}：从左到右单击添加控制点；双击、Enter 或再次点击按钮完成。"
        ).format(boundary=label)

    def set_context(
        self,
        channel_name: str,
        stft_result: STFTResult,
        constraint: RidgeSearchConstraint | None,
        *,
        analysis_start_time_s: float | None,
        analysis_end_time_s: float | None,
        minimum_frequency_hz: float | None = None,
        maximum_frequency_hz: float | None = None,
    ) -> None:
        """Attach physical axes and reconstruct the selected channel overlay."""
        self.cancel_drawing(reinstall_overlay=False)
        self._remove_overlay()
        self._channel_name = channel_name
        self._stft_result = stft_result
        self._analysis_start_time_s = analysis_start_time_s
        self._analysis_end_time_s = analysis_end_time_s
        self._minimum_frequency_hz = (
            float(stft_result.frequency_hz[0])
            if minimum_frequency_hz is None
            else float(minimum_frequency_hz)
        )
        self._maximum_frequency_hz = (
            float(stft_result.frequency_hz[-1])
            if maximum_frequency_hz is None
            else float(maximum_frequency_hz)
        )
        self._constraint = constraint
        self._install_overlay()

    def detach_context(self) -> None:
        """Detach a cleared plot without emitting a scientific state change."""
        self.cancel_drawing(reinstall_overlay=False)
        self._remove_overlay()
        self._stft_result = None
        self._analysis_start_time_s = None
        self._analysis_end_time_s = None
        self._minimum_frequency_hz = None
        self._maximum_frequency_hz = None
        self._channel_name = None
        self._constraint = None

    def set_manual_region_visible(self, visible: bool) -> None:
        """Show the allowed-region overlay only while manual mode is selected."""
        self._manual_region_visible = bool(visible)
        for item in (
            self._fill_item,
            self._upper_curve,
            self._lower_curve,
            self._draft_curve,
            self._ghost_curve,
            *self._boundary_rois.values(),
        ):
            if item is not None:
                item.setVisible(self._manual_region_visible)
        if self._rubber_band is not None and not self._manual_region_visible:
            self._rubber_band.setVisible(False)

    def begin_boundary(self, boundary: BoundaryKind, *, redraw: bool = False) -> bool:
        """Edit one boundary.

        An existing boundary enters vertex-adjust mode and keeps its vertices;
        a missing boundary, or ``redraw=True``, starts a fresh left-to-right
        polyline. Calling again for the active boundary finishes the session.
        """
        if boundary not in ("upper", "lower"):
            raise ValueError("boundary must be 'upper' or 'lower'.")
        if self._stft_result is None or self._channel_name is None:
            self.message.emit(self.tr("当前通道没有可绘制的 STFT。"))
            return False
        if self._drawing:
            if self._active_boundary == boundary and (
                not redraw or self._edit_mode == "draw"
            ):
                return self.finish_drawing()
            self.cancel_drawing()
        existing = self._boundary_from_region(self._manual_region(), boundary)
        if existing is not None and not redraw:
            self._begin_adjust(boundary, existing)
        else:
            self._begin_draw(boundary, replacing=existing)
        return True

    def finish_drawing(self) -> bool:
        """Finish editing; a zero/one-point preview never becomes a boundary."""
        if not self._drawing:
            return False
        if self._edit_mode == "adjust":
            return self._finish_adjust()
        if self._invalid_draft:
            self.message.emit(
                self.tr("人工上下边界发生交叉，请调整后重新分析。")
            )
            return False
        if len(self._draft_points) < 2:
            self._restore_pre_edit_constraint()
            self._end_drawing_state()
            self.message.emit(self.tr("少于两个控制点：未形成正式人工边界。"))
            return True
        self._commit_live_draft()
        if self._invalid_draft:
            return False
        self._end_drawing_state()
        self.message.emit(self.tr("人工边界已保存。"))
        return True

    def cancel_drawing(self, *, reinstall_overlay: bool = True) -> None:
        """Exit edit mode.

        A fresh draw restores the last confirmed constraint. Vertex adjustments
        were validated and published one by one, so they are kept.
        """
        if not self._drawing:
            self._plot_widget.unsetCursor()
            return
        if self._edit_mode == "adjust":
            self._end_drawing_state(reinstall_overlay=reinstall_overlay)
            self.message.emit(self.tr("已退出控制点调整；已应用的修改保留。"))
            return
        self._restore_pre_edit_constraint()
        self._end_drawing_state(reinstall_overlay=reinstall_overlay)
        self.message.emit(self.tr("已退出编辑；此前确认的人工边界已保留。"))

    def undo_last_point(self) -> bool:
        """Undo the latest draft point, vertex adjustment, or confirmed point."""
        if self._drawing:
            if self._edit_mode == "adjust":
                return self._undo_adjustment()
            if not self._draft_points:
                return False
            self._draft_points.pop()
            self._invalid_draft = False
            self._refresh_draft()
            if len(self._draft_points) >= 2:
                self._commit_live_draft()
            else:
                self._restore_pre_edit_constraint()
                self._sync_overlay()
            return True
        region = self._manual_region()
        boundary = self._boundary_from_region(region, self._last_edited_boundary)
        if boundary is None:
            other: BoundaryKind = (
                "lower" if self._last_edited_boundary == "upper" else "upper"
            )
            boundary = self._boundary_from_region(region, other)
            if boundary is None:
                return False
            self._last_edited_boundary = other
        if boundary.control_point_count <= 2:
            return self._replace_manual_boundary(
                self._last_edited_boundary,
                None,
                emit_change=True,
            )
        shortened = ManualFrequencyBoundary(
            control_times_s=boundary.control_times_s[:-1],
            control_frequencies_hz=boundary.control_frequencies_hz[:-1],
        )
        return self._replace_manual_boundary(
            self._last_edited_boundary,
            shortened,
            emit_change=True,
        )

    def clear_constraint(self, *, emit_change: bool = True) -> bool:
        """Clear upper and lower boundaries without touching data or results."""
        had_constraint = self._constraint is not None
        channel_name = self._channel_name
        self._end_drawing_state(reinstall_overlay=False)
        self._constraint = None
        self._remove_overlay()
        self._install_overlay()
        if emit_change and channel_name is not None and had_constraint:
            self.constraint_cleared.emit(channel_name)
        self.message.emit(self.tr("人工范围已清除；当前使用完整搜索频带。"))
        return had_constraint

    # ------------------------------------------------------------------
    # Edit sessions

    def _start_session(self, boundary: BoundaryKind, mode: EditMode) -> None:
        self._constraint_before_drawing = self._constraint
        self._drawing = True
        self._edit_mode = mode
        self._active_boundary = boundary
        self._last_edited_boundary = boundary
        self._invalid_draft = False
        self._adjust_history = []

    def _begin_draw(
        self,
        boundary: BoundaryKind,
        *,
        replacing: ManualFrequencyBoundary | None,
    ) -> None:
        self._start_session(boundary, "draw")
        self._draft_points = []
        color = self._boundary_color(boundary)
        self._draft_curve = pg.PlotDataItem(
            pen=pg.mkPen(color, width=2.0),
            symbol="o",
            symbolSize=8,
            symbolBrush=color,
            symbolPen=pg.mkPen(_HANDLE_HOVER_COLOR, width=1.2),
        )
        self._draft_curve.setZValue(22)
        self._plot_widget.addItem(self._draft_curve)
        self._rubber_band = pg.PlotDataItem(
            pen=pg.mkPen(color, width=1.4, style=Qt.PenStyle.DashLine),
        )
        self._rubber_band.setZValue(21)
        self._rubber_band.setVisible(False)
        self._plot_widget.addItem(self._rubber_band, ignoreBounds=True)
        if replacing is not None:
            ghost_color = QColor(color)
            ghost_color.setAlpha(150)
            times_us, frequencies_ghz = zip(*_boundary_view_points(replacing), strict=True)
            self._ghost_curve = pg.PlotDataItem(
                list(times_us),
                list(frequencies_ghz),
                pen=pg.mkPen(ghost_color, width=1.2, style=Qt.PenStyle.DotLine),
            )
            self._ghost_curve.setZValue(17)
            self._plot_widget.addItem(self._ghost_curve, ignoreBounds=True)
        self._plot_widget.setCursor(Qt.CursorShape.CrossCursor)
        self._sync_overlay()
        self.drawing_state_changed.emit(True)
        self.message.emit(self.instructions())

    def _begin_adjust(self, boundary: BoundaryKind, existing: ManualFrequencyBoundary) -> None:
        self._start_session(boundary, "adjust")
        self._draft_points = _boundary_si_points(existing)
        self._plot_widget.setCursor(Qt.CursorShape.CrossCursor)
        self._sync_overlay()
        self.drawing_state_changed.emit(True)
        self.message.emit(self.instructions())

    def _finish_adjust(self) -> bool:
        active = self._active_boundary
        if active is not None and len(self._draft_points) >= 2:
            committed = self._boundary_from_region(self._manual_region(), active)
            draft = [(float(time), float(frequency)) for time, frequency in self._draft_points]
            if committed is None or _boundary_si_points(committed) != draft:
                self._commit_live_draft()
        if self._invalid_draft:
            self.message.emit(
                self.tr("人工上下边界发生交叉，请调整后重新分析。")
            )
            return False
        self._end_drawing_state()
        self.message.emit(self.tr("控制点调整已完成。"))
        return True

    def _undo_adjustment(self) -> bool:
        active = self._active_boundary
        if active is None:
            return False
        if self._invalid_draft:
            # The rejected draft was never published; return to the last valid vertices.
            self._invalid_draft = False
            self._reseed_adjust_draft()
            self._sync_overlay()
            return True
        if not self._adjust_history:
            self.message.emit(self.tr("没有可撤销的控制点调整。"))
            return False
        previous = self._adjust_history.pop()
        self._constraint = previous
        self._reseed_adjust_draft()
        self._sync_overlay()
        channel_name = self._channel_name
        if channel_name is not None:
            if previous is None:
                self.constraint_cleared.emit(channel_name)
            else:
                self.constraint_changed.emit(channel_name, previous)
        return True

    def _reseed_adjust_draft(self) -> None:
        active = self._active_boundary
        boundary = (
            None
            if active is None
            else self._boundary_from_region(self._manual_region(), active)
        )
        self._draft_points = [] if boundary is None else _boundary_si_points(boundary)

    def _is_adjusting(self, kind: BoundaryKind) -> bool:
        return self._drawing and self._edit_mode == "adjust" and self._active_boundary == kind

    def _vertex_edit_allowed(self, kind: BoundaryKind) -> bool:
        return not self._drawing or self._is_adjusting(kind)

    # ------------------------------------------------------------------
    # Scene interaction

    def _scene_clicked(self, event: Any) -> None:
        if not self._drawing or self._edit_mode != "draw" or self._stft_result is None:
            return
        if event.button() != Qt.MouseButton.LeftButton:
            return
        if event.double():
            # The first click of a double click already placed the vertex.
            self.finish_drawing()
            return
        scene_position = event.scenePos()
        view_box = self._plot_widget.plotItem.vb
        if not view_box.sceneBoundingRect().contains(scene_position):
            return
        point = self._clamped_si_point(view_box.mapSceneToView(scene_position))
        if self._draft_points and point[0] <= self._draft_points[-1][0]:
            self.message.emit(self.tr("控制点需要按时间从左到右添加。"))
            return
        self._draft_points.append(point)
        self._refresh_draft()
        if len(self._draft_points) >= 2:
            self._commit_live_draft()

    def _scene_mouse_moved(self, scene_position: Any) -> None:
        band = self._rubber_band
        if band is None:
            return
        if (
            not self._drawing
            or self._edit_mode != "draw"
            or not self._draft_points
            or not self._manual_region_visible
            or self._stft_result is None
        ):
            band.setVisible(False)
            return
        view_box = self._plot_widget.plotItem.vb
        if not view_box.sceneBoundingRect().contains(scene_position):
            band.setVisible(False)
            return
        point = self._clamped_si_point(view_box.mapSceneToView(scene_position))
        last = self._draft_points[-1]
        color = (
            self._boundary_color(self._active_boundary or "upper")
            if point[0] > last[0]
            else _INVALID_COLOR
        )
        band.setPen(pg.mkPen(color, width=1.4, style=Qt.PenStyle.DashLine))
        band.setData(
            [last[0] * 1.0e6, point[0] * 1.0e6],
            [last[1] * 1.0e-9, point[1] * 1.0e-9],
        )
        band.setVisible(True)

    def _commit_live_draft(self) -> None:
        if self._active_boundary is None or len(self._draft_points) < 2:
            return
        try:
            boundary = _boundary_from_points(
                [(float(time), float(frequency)) for time, frequency in self._draft_points]
            )
        except RidgeConfigurationError:
            self._invalid_draft = True
            self._refresh_draft()
            self.drawing_state_changed.emit(True)
            self.message.emit(self.tr("控制点需要按时间从左到右添加。"))
            return
        try:
            region = self._region_with_boundary(
                self._base_region_for_draft(),
                self._active_boundary,
                boundary,
            )
        except RidgeConfigurationError:
            self._invalid_draft = True
            self._refresh_draft()
            self.message.emit(
                self.tr("人工上下边界发生交叉，请调整后重新分析。")
            )
            self.drawing_state_changed.emit(True)
            return
        self._invalid_draft = False
        self._refresh_draft()
        if self._edit_mode == "adjust":
            self._adjust_history.append(self._constraint)
        self._replace_constraint(region, emit_change=True)

    # ------------------------------------------------------------------
    # Vertex edits on confirmed polylines

    def _roi_changed(self, kind: BoundaryKind) -> None:
        if self._channel_name is None or self._stft_result is None:
            return
        roi = self._boundary_rois.get(kind)
        if roi is None:
            return
        points = [
            self._clamped_si_point(roi.mapToParent(position))
            for _handle, position in roi.getLocalHandlePositions()
        ]
        self._apply_boundary_edit(
            kind,
            points,
            rejection=self.tr("移动被拒绝：请保持时间顺序且不要让上下边界交叉。"),
        )

    def _insert_vertex(self, kind: BoundaryKind, index: int, position: Any) -> None:
        if self._stft_result is None or not self._vertex_edit_allowed(kind):
            return
        boundary = self._boundary_from_region(self._manual_region(), kind)
        if boundary is None:
            return
        points = _boundary_si_points(boundary)
        if not 0 < index < len(points):
            return
        point = self._clamped_si_point(QPointF(position))
        if not points[index - 1][0] < point[0] < points[index][0]:
            self.message.emit(self.tr("插入被拒绝：新控制点必须位于相邻控制点之间。"))
            return
        points.insert(index, point)
        self._apply_boundary_edit(
            kind,
            points,
            rejection=self.tr("插入被拒绝：上下边界不能交叉。"),
        )

    def _remove_vertex(self, kind: BoundaryKind, index: int) -> None:
        if self._stft_result is None or not self._vertex_edit_allowed(kind):
            return
        boundary = self._boundary_from_region(self._manual_region(), kind)
        if boundary is None:
            return
        points = _boundary_si_points(boundary)
        if not 0 <= index < len(points):
            return
        if len(points) <= 2:
            self.message.emit(
                self.tr("每条边界至少保留两个控制点；如需整体替换，请使用“重绘”。")
            )
            return
        del points[index]
        self._apply_boundary_edit(
            kind,
            points,
            rejection=self.tr("删除被拒绝：上下边界不能交叉。"),
        )

    def _apply_boundary_edit(
        self,
        kind: BoundaryKind,
        points: list[tuple[float, float]],
        *,
        rejection: str,
    ) -> bool:
        """Validate and publish one vertex edit; never rebuild ROIs synchronously."""
        current_region = self._manual_region()
        try:
            boundary = _boundary_from_points(points)
            updated = self._region_with_boundary(current_region, kind, boundary)
        except RidgeConfigurationError:
            self.message.emit(rejection)
            self._schedule_overlay_sync()
            return False
        if _same_boundary(self._boundary_from_region(current_region, kind), boundary):
            self._schedule_overlay_sync()
            return True
        if self._is_adjusting(kind):
            self._adjust_history.append(self._constraint)
            self._draft_points = list(points)
            self._invalid_draft = False
        self._last_edited_boundary = kind
        self._constraint = updated
        self._update_allowed_region(updated)
        # The handle or segment may still be inside its Qt mouse handler.
        self._schedule_overlay_sync()
        if self._channel_name is not None:
            self.constraint_changed.emit(self._channel_name, updated)
        return True

    def _replace_manual_boundary(
        self,
        kind: BoundaryKind,
        boundary: ManualFrequencyBoundary | None,
        *,
        emit_change: bool,
    ) -> bool:
        try:
            updated = self._region_with_boundary(
                self._manual_region(),
                kind,
                boundary,
            )
        except RidgeConfigurationError as exc:
            self.message.emit(str(exc))
            return False
        if updated.is_empty:
            return self.clear_constraint(emit_change=emit_change)
        self._replace_constraint(updated, emit_change=emit_change)
        return True

    def _replace_constraint(
        self,
        constraint: RidgeSearchConstraint,
        *,
        emit_change: bool,
    ) -> None:
        channel_name = self._channel_name
        self._constraint = constraint
        self._sync_overlay()
        if emit_change and channel_name is not None:
            self.constraint_changed.emit(channel_name, constraint)

    def _restore_pre_edit_constraint(self) -> None:
        prior = self._constraint_before_drawing
        if prior is self._constraint:
            return
        self._constraint = prior
        channel_name = self._channel_name
        if channel_name is not None:
            if prior is None:
                self.constraint_cleared.emit(channel_name)
            else:
                self.constraint_changed.emit(channel_name, prior)

    def _end_drawing_state(self, *, reinstall_overlay: bool = True) -> None:
        for item in (self._draft_curve, self._rubber_band, self._ghost_curve):
            if item is not None:
                self._plot_widget.removeItem(item)
                item.deleteLater()
        was_drawing = self._drawing
        self._draft_curve = None
        self._rubber_band = None
        self._ghost_curve = None
        self._draft_points = []
        self._adjust_history = []
        self._invalid_draft = False
        self._drawing = False
        self._edit_mode = None
        self._active_boundary = None
        self._constraint_before_drawing = None
        self._plot_widget.unsetCursor()
        if reinstall_overlay:
            self._sync_overlay()
        if was_drawing:
            self.drawing_state_changed.emit(False)

    # ------------------------------------------------------------------
    # Overlay management

    def _schedule_overlay_sync(self) -> None:
        self._overlay_timer.start(0)

    def _install_overlay(self) -> None:
        self._sync_overlay()

    def _restore_constraint_overlay(self) -> None:
        """Compatibility entry point: fully rebuild the overlay items."""
        self._remove_overlay()
        self._install_overlay()

    def _sync_overlay(self) -> None:
        """Bring fill curves and polylines in line with the stored constraint.

        Fill curves are updated in place. A polyline is rebuilt only when its
        vertex geometry differs from the constraint (insertions, removals,
        clamped or rejected drags); otherwise it is restyled in place so an
        ongoing sequence of drags keeps the same handles.
        """
        self._overlay_timer.stop()
        if self._stft_result is None:
            return
        region = self._manual_region()
        if self._upper_curve is None or self._lower_curve is None or self._fill_item is None:
            self._install_allowed_region(region)
        else:
            self._update_allowed_region(region)
        for kind in _BOUNDARY_KINDS:
            boundary = self._boundary_from_region(region, kind)
            hidden_for_draw = (
                self._drawing and self._edit_mode == "draw" and self._active_boundary == kind
            )
            if boundary is None or hidden_for_draw:
                self._remove_boundary_roi(kind)
                continue
            roi = self._boundary_rois.get(kind)
            if roi is not None and not self._roi_matches(roi, boundary):
                self._remove_boundary_roi(kind)
                roi = None
            if roi is None:
                self._install_boundary_roi(kind, boundary)
            self._style_boundary_roi(kind)
        self.set_manual_region_visible(self._manual_region_visible)

    def _allowed_region_arrays(
        self,
        region: ManualFrequencyRegion,
    ) -> tuple[np.ndarray[Any, np.dtype[np.float64]], ...]:
        stft_result = self._require_stft_result()
        minimum, maximum = self._require_search_band()
        times_s = stft_result.time_s
        in_range = np.ones(times_s.shape, dtype=np.bool_)
        if self._analysis_start_time_s is not None:
            in_range &= times_s >= self._analysis_start_time_s
        if self._analysis_end_time_s is not None:
            in_range &= times_s <= self._analysis_end_time_s
        displayed_times_s = times_s[in_range]
        if displayed_times_s.size == 0:
            displayed_times_s = times_s
        lower_hz, upper_hz = evaluate_manual_frequency_region_bounds(
            region,
            displayed_times_s,
            minimum_frequency_hz=minimum,
            maximum_frequency_hz=maximum,
        )
        return displayed_times_s * 1.0e6, upper_hz * 1.0e-9, lower_hz * 1.0e-9

    def _install_allowed_region(self, region: ManualFrequencyRegion) -> None:
        times_us, upper_ghz, lower_ghz = self._allowed_region_arrays(region)
        self._upper_curve = pg.PlotDataItem(
            times_us,
            upper_ghz,
            pen=pg.mkPen(_UPPER_COLOR, width=0.8),
        )
        self._lower_curve = pg.PlotDataItem(
            times_us,
            lower_ghz,
            pen=pg.mkPen(_LOWER_COLOR, width=0.8),
        )
        self._upper_curve.setZValue(8)
        self._lower_curve.setZValue(8)
        self._fill_item = pg.FillBetweenItem(
            self._lower_curve,
            self._upper_curve,
            brush=pg.mkBrush(*_ALLOWED_FILL_RGBA),
        )
        self._fill_item.setZValue(7)
        self._fill_item.setToolTip(self.tr("人工范围模式的有效候选谱峰搜索区域"))
        self._plot_widget.addItem(self._upper_curve)
        self._plot_widget.addItem(self._lower_curve)
        self._plot_widget.addItem(self._fill_item)

    def _update_allowed_region(self, region: RidgeSearchConstraint | None) -> None:
        if self._upper_curve is None or self._lower_curve is None or self._stft_result is None:
            return
        times_us, upper_ghz, lower_ghz = self._allowed_region_arrays(self._region_for(region))
        # FillBetweenItem follows both curves through sigPlotChanged.
        self._upper_curve.setData(times_us, upper_ghz)
        self._lower_curve.setData(times_us, lower_ghz)

    def _install_boundary_roi(
        self,
        kind: BoundaryKind,
        boundary: ManualFrequencyBoundary,
    ) -> None:
        color = self._boundary_color(kind)
        roi = _BoundaryPolyLineROI(
            _boundary_view_points(boundary),
            handle_radius=_ACTIVE_HANDLE_RADIUS if self._is_adjusting(kind) else _HANDLE_RADIUS,
            movable=False,
            maxBounds=self._roi_bounds(),
            pen=pg.mkPen(color, width=1.8),
            hoverPen=pg.mkPen(color, width=2.8),
            handlePen=pg.mkPen(color, width=1.6),
            handleHoverPen=pg.mkPen(_HANDLE_HOVER_COLOR, width=2.2),
        )
        roi.setZValue(18)
        self._boundary_connections[kind] = [
            roi.sigRegionChangeFinished.connect(
                lambda *_args, kind=kind: self._roi_changed(kind)
            ),
            roi.sigVertexInsertRequested.connect(
                lambda *args, kind=kind: self._insert_vertex(kind, *args)
            ),
            roi.sigVertexRemoveRequested.connect(
                lambda *args, kind=kind: self._remove_vertex(kind, *args)
            ),
        ]
        self._boundary_rois[kind] = roi
        self._update_roi_alias()
        self._plot_widget.addItem(roi)

    def _style_boundary_roi(self, kind: BoundaryKind) -> None:
        """Emphasize the boundary being adjusted and lock the others in place."""
        roi = self._boundary_rois.get(kind)
        if roi is None:
            return
        active = self._is_adjusting(kind)
        interactive = active or not self._drawing
        color = self._boundary_color(kind)
        line_color = QColor(color)
        if not interactive:
            line_color.setAlpha(150)
        width = 2.6 if active else (1.8 if interactive else 1.3)
        roi.setPen(pg.mkPen(line_color, width=width))
        hover_pen = pg.mkPen(color, width=width + 1.0)
        roi.hoverPen = hover_pen
        for segment in roi.segments:
            segment.hoverPen = hover_pen
            segment.setToolTip(self.tr("单击线段插入控制点") if interactive else "")
        handle_pen = pg.mkPen(color, width=2.4 if active else 1.6)
        radius = _ACTIVE_HANDLE_RADIUS if active else _HANDLE_RADIUS
        vertex_tip = self.tr("拖动调整控制点；右键或 Shift+单击删除")
        for handle in roi.getHandles():
            handle.pen = handle_pen
            if not handle.isMoving:
                handle.currentPen = handle_pen
            if isinstance(handle, _VertexHandle):
                handle.set_radius(radius)
            handle.setToolTip(vertex_tip)
            handle.update()
        roi.set_interactive(interactive)

    def _roi_matches(self, roi: Any, boundary: ManualFrequencyBoundary) -> bool:
        expected = _boundary_view_points(boundary)
        actual = [roi.mapToParent(position) for _handle, position in roi.getLocalHandlePositions()]
        if len(actual) != len(expected):
            return False
        return all(
            math.isclose(float(point.x()), x, rel_tol=1.0e-12, abs_tol=1.0e-9)
            and math.isclose(float(point.y()), y, rel_tol=1.0e-12, abs_tol=1.0e-12)
            for point, (x, y) in zip(actual, expected, strict=True)
        )

    def _update_roi_alias(self) -> None:
        self._roi = self._boundary_rois.get("upper") or self._boundary_rois.get("lower")

    def _remove_boundary_roi(self, kind: BoundaryKind) -> None:
        for connection in self._boundary_connections.pop(kind, []):
            QObject.disconnect(connection)
        roi = self._boundary_rois.pop(kind, None)
        self._update_roi_alias()
        if roi is None:
            return
        scene = self._plot_widget.scene()
        # PyQtGraph keeps its own hover and drag targets outside Qt's scene registry.
        targets = {roi, *roi.childItems()}
        for target in targets:
            scene.hoverItems.pop(target, None)
        hover = scene.lastHoverEvent
        if hover is not None:
            for claims in (hover.clickItems(), hover.dragItems()):
                for button, target in list(claims.items()):
                    if target in targets:
                        claims.pop(button)
            if hover.currentItem in targets:
                hover.currentItem = None
        if scene.dragItem in targets:
            scene.dragItem = None
        self._plot_widget.removeItem(roi)
        roi.deleteLater()

    def _remove_overlay(self) -> None:
        self._overlay_timer.stop()
        for kind in _BOUNDARY_KINDS:
            self._remove_boundary_roi(kind)
        if self._fill_item is not None:
            for curve in self._fill_item.curves:
                curve.sigPlotChanged.disconnect(self._fill_item.curveChanged)
            self._plot_widget.removeItem(self._fill_item)
        for curve in (self._upper_curve, self._lower_curve):
            if curve is not None:
                self._plot_widget.removeItem(curve)
                curve.deleteLater()
        self._roi = None
        self._upper_curve = None
        self._lower_curve = None
        self._fill_item = None

    def _refresh_draft(self) -> None:
        if self._draft_curve is None:
            return
        self._draft_curve.setData(
            [point[0] * 1.0e6 for point in self._draft_points],
            [point[1] * 1.0e-9 for point in self._draft_points],
        )
        color = (
            _INVALID_COLOR
            if self._invalid_draft
            else self._boundary_color(self._active_boundary or "upper")
        )
        self._draft_curve.setPen(pg.mkPen(color, width=2.0))
        self._draft_curve.setSymbolBrush(color)
        if self._rubber_band is not None and not self._draft_points:
            self._rubber_band.setVisible(False)

    def _clamped_si_point(self, point: QPointF) -> tuple[float, float]:
        stft_result = self._require_stft_result()
        start_s = (
            float(stft_result.time_s[0])
            if self._analysis_start_time_s is None
            else self._analysis_start_time_s
        )
        end_s = (
            float(stft_result.time_s[-1])
            if self._analysis_end_time_s is None
            else self._analysis_end_time_s
        )
        time_s = float(np.clip(point.x() * 1.0e-6, start_s, end_s))
        frequency_hz = float(
            np.clip(
                point.y() * 1.0e9,
                float(stft_result.frequency_hz[0]),
                float(stft_result.frequency_hz[-1]),
            )
        )
        return time_s, frequency_hz

    def _roi_bounds(self) -> QRectF:
        stft_result = self._require_stft_result()
        start_s = (
            float(stft_result.time_s[0])
            if self._analysis_start_time_s is None
            else self._analysis_start_time_s
        )
        end_s = (
            float(stft_result.time_s[-1])
            if self._analysis_end_time_s is None
            else self._analysis_end_time_s
        )
        return QRectF(
            start_s * 1.0e6,
            float(stft_result.frequency_hz[0]) * 1.0e-9,
            (end_s - start_s) * 1.0e6,
            (
                float(stft_result.frequency_hz[-1])
                - float(stft_result.frequency_hz[0])
            )
            * 1.0e-9,
        )

    def _manual_region(self) -> ManualFrequencyRegion:
        return self._region_for(self._constraint)

    @staticmethod
    def _region_for(constraint: RidgeSearchConstraint | None) -> ManualFrequencyRegion:
        if isinstance(constraint, ManualFrequencyRegion):
            return constraint
        if isinstance(constraint, RidgeCorridorConstraint):
            return ManualFrequencyRegion(
                upper_boundary=ManualFrequencyBoundary(
                    constraint.control_times_s,
                    constraint.control_frequencies_hz + constraint.half_width_hz,
                ),
                lower_boundary=ManualFrequencyBoundary(
                    constraint.control_times_s,
                    np.maximum(
                        0.0,
                        constraint.control_frequencies_hz
                        - constraint.half_width_hz,
                    ),
                ),
            )
        return ManualFrequencyRegion()

    def _base_region_for_draft(self) -> ManualFrequencyRegion:
        if self._edit_mode == "adjust":
            # Adjust drafts replace the active boundary of the current region.
            return self._manual_region()
        return self._region_for(self._constraint_before_drawing)

    @staticmethod
    def _boundary_from_region(
        region: ManualFrequencyRegion,
        kind: BoundaryKind,
    ) -> ManualFrequencyBoundary | None:
        return region.upper_boundary if kind == "upper" else region.lower_boundary

    @staticmethod
    def _region_with_boundary(
        region: ManualFrequencyRegion,
        kind: BoundaryKind,
        boundary: ManualFrequencyBoundary | None,
    ) -> ManualFrequencyRegion:
        return ManualFrequencyRegion(
            upper_boundary=(
                boundary if kind == "upper" else region.upper_boundary
            ),
            lower_boundary=(
                boundary if kind == "lower" else region.lower_boundary
            ),
        )

    @staticmethod
    def _boundary_color(kind: BoundaryKind) -> str:
        return _UPPER_COLOR if kind == "upper" else _LOWER_COLOR

    def _require_stft_result(self) -> STFTResult:
        if self._stft_result is None:
            raise RuntimeError("No STFT result is attached to the manual editor.")
        return self._stft_result

    def _require_search_band(self) -> tuple[float, float]:
        if (
            self._minimum_frequency_hz is None
            or self._maximum_frequency_hz is None
        ):
            raise RuntimeError("No global search band is attached to the editor.")
        return self._minimum_frequency_hz, self._maximum_frequency_hz


def draw_static_corridor(
    plot_widget: Any,
    constraint: RidgeSearchConstraint,
    *,
    center_name: str,
    stft_result: STFTResult | None = None,
    minimum_frequency_hz: float | None = None,
    maximum_frequency_hz: float | None = None,
) -> tuple[Any, Any, Any]:
    """Draw a non-editable historical corridor or manual allowed region."""
    if isinstance(constraint, RidgeCorridorConstraint):
        time_us = constraint.control_times_s * 1.0e6
        center_ghz = constraint.control_frequencies_hz * 1.0e-9
        half_width_ghz = constraint.half_width_hz * 1.0e-9
        upper_values = center_ghz + half_width_ghz
        lower_values = center_ghz - half_width_ghz
        label_curve = plot_widget.plot(
            time_us,
            center_ghz,
            pen=pg.mkPen("#CC79A7", width=1.4),
            name=center_name,
        )
    else:
        if (
            stft_result is None
            or minimum_frequency_hz is None
            or maximum_frequency_hz is None
        ):
            raise ValueError(
                "Manual region rendering requires STFT and global search bounds."
            )
        time_s = stft_result.time_s
        lower_values, upper_values = evaluate_manual_frequency_region_bounds(
            constraint,
            time_s,
            minimum_frequency_hz=minimum_frequency_hz,
            maximum_frequency_hz=maximum_frequency_hz,
        )
        time_us = time_s * 1.0e6
        upper_values = upper_values * 1.0e-9
        lower_values = lower_values * 1.0e-9
        label_curve = plot_widget.plot(
            [],
            [],
            pen=pg.mkPen(_UPPER_COLOR, width=1.4),
            name=center_name,
        )
    upper = pg.PlotDataItem(
        time_us,
        upper_values,
        pen=pg.mkPen(_UPPER_COLOR, width=1.0),
    )
    lower = pg.PlotDataItem(
        time_us,
        lower_values,
        pen=pg.mkPen(_LOWER_COLOR, width=1.0),
    )
    fill = pg.FillBetweenItem(
        lower,
        upper,
        brush=pg.mkBrush(*_ALLOWED_FILL_RGBA),
    )
    plot_widget.addItem(upper)
    plot_widget.addItem(lower)
    plot_widget.addItem(fill)
    if isinstance(constraint, ManualFrequencyRegion):
        for boundary, color in (
            (constraint.upper_boundary, _UPPER_COLOR),
            (constraint.lower_boundary, _LOWER_COLOR),
        ):
            if boundary is not None:
                plot_widget.plot(
                    boundary.control_times_s * 1.0e6,
                    boundary.control_frequencies_hz * 1.0e-9,
                    pen=pg.mkPen(color, width=1.8),
                    symbol="o",
                    symbolSize=5,
                    symbolBrush=color,
                )
    return fill, label_curve, (upper, lower)


__all__ = ["RidgeCorridorController", "draw_static_corridor"]
