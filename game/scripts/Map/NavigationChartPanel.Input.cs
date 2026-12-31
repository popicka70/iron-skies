using System;
using Godot;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.Map;

public sealed partial class NavigationChartPanel
{
    private void UpdateMouseFilter()
    {
        if (!IsAnyOpen)
        {
            MouseFilter = MouseFilterEnum.Ignore;
            return;
        }

        // Large map owns pointer input across the screen; Compact map passes through outside its own frame
        // (and yields cleanly if gunner WeaponControl currently has the mouse captured).
        if (IsLargeOpen)
        {
            MouseFilter = MouseFilterEnum.Stop;
        }
        else if (_mouseCapturedByGunner || Input.MouseMode == Input.MouseModeEnum.Captured)
        {
            MouseFilter = MouseFilterEnum.Ignore;
        }
        else
        {
            Vector2 localMouse = GetLocalMousePosition();
            MouseFilter = IsPointInsideInteractiveBounds(localMouse)
                ? MouseFilterEnum.Stop
                : MouseFilterEnum.Ignore;
        }
    }

    private bool IsPointInsideInteractiveBounds(Vector2 p)
    {
        if (_panelRect.HasPoint(p)) return true;
        if (!IsLargeOpen && _compactLegendOpen && _popoverRect.HasPoint(p)) return true;
        return false;
    }

    public override void _Process(double delta)
    {
        if (!IsAnyOpen) return;

        Vector2 mouse = GetLocalMousePosition();
        bool over = IsLargeOpen || IsPointInsideInteractiveBounds(mouse);
        if (over != _pointerInside || (over && mouse.DistanceSquaredTo(_pointerLocal) > 1.0f))
        {
            _pointerInside = over;
            _pointerLocal = mouse;
            UpdateMouseFilter();
            QueueRedraw();
        }
        else
        {
            UpdateMouseFilter();
        }
    }

    public override void _GuiInput(InputEvent @event)
    {
        if (!IsAnyOpen) return;

        if (@event is InputEventMouseMotion mm)
        {
            _pointerLocal = mm.Position;
            _pointerInside = IsLargeOpen || IsPointInsideInteractiveBounds(mm.Position);

            if (_isPanning && IsLargeOpen && _chartRect.Size.X > 10.0f && _chartRect.Size.Y > 10.0f)
            {
                Vector2 delta = mm.Position - _panPrevLocal;
                _panPrevLocal = mm.Position;
                double du = delta.X / _chartRect.Size.X;
                double dv = delta.Y / _chartRect.Size.Y;
                double aspect = _chartRect.Size.X / _chartRect.Size.Y;
                _vp.PanByNormalizedDelta(du, dv, aspect);
                AcceptEvent();
                QueueRedraw();
                return;
            }

            if (_pointerInside)
            {
                QueueRedraw();
                if (IsLargeOpen || IsPointInsideInteractiveBounds(mm.Position))
                {
                    AcceptEvent();
                }
            }
            return;
        }

        if (@event is InputEventMouseButton mb)
        {
            _pointerLocal = mb.Position;
            bool insideInteractive = IsPointInsideInteractiveBounds(mb.Position);
            if (!IsLargeOpen && !insideInteractive)
            {
                return;
            }

            // Mouse wheel zoom (on chart) or scroll (on legend / radio drawer).
            if (mb.Pressed && (mb.ButtonIndex == MouseButton.WheelUp || mb.ButtonIndex == MouseButton.WheelDown))
            {
                float dir = mb.ButtonIndex == MouseButton.WheelUp ? -1.0f : 1.0f;
                if (_drawerBodyRect.Size.X > 10.0f && _drawerBodyRect.HasPoint(mb.Position))
                {
                    ScrollActiveDrawer(dir * 38.0f);
                    AcceptEvent();
                    QueueRedraw();
                    return;
                }

                if (_chartRect.HasPoint(mb.Position))
                {
                    double factor = dir < 0.0f ? 0.78 : 1.28;
                    double u = (mb.Position.X - _chartRect.Position.X) / Math.Max(1.0, _chartRect.Size.X);
                    double v = (mb.Position.Y - _chartRect.Position.Y) / Math.Max(1.0, _chartRect.Size.Y);
                    double aspect = _chartRect.Size.X / Math.Max(1.0, _chartRect.Size.Y);
                    _vp.ZoomByFactor(factor, u, v, aspect);
                    AcceptEvent();
                    QueueRedraw();
                    return;
                }

                if (IsLargeOpen) AcceptEvent();
                return;
            }

            // Right mouse button inside Large Map clears ruler (or closes Large Map outside panel? Keep RMB safe!).
            if (mb.ButtonIndex == MouseButton.Right && mb.Pressed)
            {
                if (IsLargeOpen && _vp.RulerModeActive)
                {
                    _vp.ClearRuler();
                    AcceptEvent();
                    QueueRedraw();
                }
                else if (IsLargeOpen)
                {
                    AcceptEvent();
                }
                return;
            }

            // Left mouse button release ends pan drag.
            if (mb.ButtonIndex == MouseButton.Left && !mb.Pressed)
            {
                if (_isPanning)
                {
                    _isPanning = false;
                    AcceptEvent();
                    QueueRedraw();
                }
                return;
            }

            // Left mouse button press.
            if (mb.ButtonIndex == MouseButton.Left && mb.Pressed)
            {
                PointerInteractionStarted?.Invoke();
                HandleLeftClick(mb.Position);
                AcceptEvent();
                QueueRedraw();
            }
        }
    }

    private void HandleLeftClick(Vector2 pos)
    {
        // Clicking backdrop outside Large frame closes Large Map cleanly.
        if (IsLargeOpen && !_panelRect.HasPoint(pos))
        {
            CloseLarge();
            return;
        }

        // Common buttons.
        if (_btnZoomOutRect.HasPoint(pos)) { _vp.ZoomOutStep(); return; }
        if (_btnZoomInRect.HasPoint(pos)) { _vp.ZoomInStep(); return; }

        if (!IsLargeOpen)
        {
            if (_btnLegendRect.HasPoint(pos)) { _compactLegendOpen = !_compactLegendOpen; return; }
            if (_btnExpandOrCompactRect.HasPoint(pos)) { ToggleLarge(); return; }
            return;
        }

        // Large Map top-bar buttons.
        if (_btnCloseRect.HasPoint(pos)) { CloseLarge(); return; }
        if (_btnExpandOrCompactRect.HasPoint(pos)) { SetDisplayMode(NavMapDisplayMode.Compact); return; }
        if (_btnCenterRect.HasPoint(pos)) { _vp.RecenterOnOwnship(); return; }
        if (_btnAoFitRect.Size.X > 1.0f && _btnAoFitRect.HasPoint(pos)) { FitOnlineAo(); return; }
        if (_btnMeasureRect.HasPoint(pos))
        {
            _vp.RulerModeActive = !_vp.RulerModeActive;
            if (!_vp.RulerModeActive) _vp.ClearRuler();
            return;
        }
        if (_btnLegendRect.HasPoint(pos))
        {
            _largeDrawerTab = _largeDrawerTab == NavRightDrawerTab.Legend
                ? NavRightDrawerTab.Closed
                : NavRightDrawerTab.Legend;
            return;
        }
        if (_btnRadioTabRect.HasPoint(pos))
        {
            _largeDrawerTab = _largeDrawerTab == NavRightDrawerTab.RadioAndOps
                ? NavRightDrawerTab.Closed
                : NavRightDrawerTab.RadioAndOps;
            return;
        }

        // Layer toggle chips.
        for (int i = 0; i < LayerChipOrder.Length; i++)
        {
            if (_layerChipRects[i].HasPoint(pos))
            {
                _vp.ToggleLayer(LayerChipOrder[i]);
                return;
            }
        }

        // Clickable Radio & Ops focus rows.
        if (_largeDrawerTab == NavRightDrawerTab.RadioAndOps && _drawerBodyRect.HasPoint(pos))
        {
            if (_drawer.TryPickFocusRow(pos, out NavDrawerFocusRow row) && row.HasGeo)
            {
                _vp.FocusOnGeo(row.FocusLatDeg, row.FocusLonDeg, row.SuggestedHalfExtentM);
                return;
            }
        }

        // Large Map chart canvas interactions: Ruler click, Double-click recenter, or LMB pan drag.
        if (_chartRect.HasPoint(pos))
        {
            double aspect = _chartRect.Size.X / Math.Max(1.0, _chartRect.Size.Y);
            double u = (pos.X - _chartRect.Position.X) / Math.Max(1.0, _chartRect.Size.X);
            double v = (pos.Y - _chartRect.Position.Y) / Math.Max(1.0, _chartRect.Size.Y);

            if (_vp.RulerModeActive)
            {
                _vp.ClickRulerPoint(u, v, aspect);
                return;
            }

            double nowMs = Time.GetTicksMsec();
            if (nowMs - _lastClickMs < 320.0 && pos.DistanceTo(_lastClickPos) < 10.0f)
            {
                _lastClickMs = 0.0;
                _vp.RecenterOnOwnship();
                return;
            }

            _lastClickMs = nowMs;
            _lastClickPos = pos;
            _isPanning = true;
            _panPrevLocal = pos;
        }
    }

    private void ScrollActiveDrawer(float deltaPx)
    {
        bool isLegend = !IsLargeOpen || _largeDrawerTab == NavRightDrawerTab.Legend;
        float contentH = isLegend ? _drawer.LegendContentHeight : _drawer.RadioOpsContentHeight;
        float maxScroll = MathF.Max(0.0f, contentH - _drawerBodyRect.Size.Y);
        if (isLegend)
        {
            _legendScrollY = Math.Clamp(_legendScrollY + deltaPx, 0.0f, maxScroll);
        }
        else
        {
            _radioScrollY = Math.Clamp(_radioScrollY + deltaPx, 0.0f, maxScroll);
        }
    }
}
