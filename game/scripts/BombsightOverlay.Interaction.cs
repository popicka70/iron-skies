using System;
using Godot;
using IronSkies.FlightModel.Combat;

namespace IronSkies.Game;

public sealed partial class BombsightOverlay
{
    private const float ApertureDragThresholdPx = 5.0f;

    private readonly BombsightUiHitTable _hitTable = new();
    private int _hoveredControl = -1;
    private int _pressedControl = -1;
    private bool _hoverInAperture;
    private bool _apertureDragDown;
    private bool _apertureDragMoved;
    private Vector2 _apertureDragStartPos;
    private bool _rmbPanning;

    /// <summary>Fired when the player clicks, right-clicks, or scrolls a bombsight dial or switch.</summary>
    public event Action<BombsightUiCommand>? CommandTriggered;

    /// <summary>Fired on a short left-click inside the optical sight aperture to designate a ground target.</summary>
    public event Action<Vector2>? ApertureTargetClicked;

    /// <summary>Fired while left-dragging inside the sight aperture to slew course &amp; rate/elevation.</summary>
    public event Action<Vector2>? ApertureCourseRateDragged;

    /// <summary>Fired while right-dragging on the sight to pan the stabilized eyepiece optics.</summary>
    public event Action<Vector2>? ApertureOpticsPanned;

    /// <summary>Fired on mouse-wheel scroll inside the sight aperture to adjust optical FOV zoom.</summary>
    public event Action<float>? ApertureZoomStepped;

    /// <summary>True whenever the bombsight overlay is visible and accepts mouse interaction.</summary>
    public bool IsInteractiveActive => Visible && _state.Active && _state.Sight != BombsightKind.None;

    /// <summary>True for hooded full-screen optical bombsights that should keep the desktop cursor visible.</summary>
    public bool IsFullScreenInteractive =>
        IsInteractiveActive && _state.Sight is not (BombsightKind.Stuvi5B or BombsightKind.ReflectorDive);

    /// <summary>True while right-dragging to pan optics (so outer mouse-mode sync keeps cursor captured).</summary>
    public bool IsRmbPanning => _rmbPanning;

    /// <summary>True when the cursor is over a bombsight button/dial, aperture, or active drag.</summary>
    public bool IsPointerOverInteractiveUi =>
        IsInteractiveActive && (_hoveredControl >= 0 || _hoverInAperture || _apertureDragDown || _rmbPanning);

    private bool HitTableCapturesPoint(Vector2 point)
    {
        if (!IsInteractiveActive)
        {
            return false;
        }

        if (_apertureDragDown || _rmbPanning)
        {
            return true;
        }

        return _hitTable.CapturesPoint(point.X, point.Y);
    }

    private void ResetInteractionState()
    {
        _hoveredControl = -1;
        _pressedControl = -1;
        _hoverInAperture = false;
        _apertureDragDown = false;
        _apertureDragMoved = false;
        _rmbPanning = false;
        _hitTable.Clear(fullScreenMask: false);
        if (_canvas is not null)
        {
            _canvas.MouseDefaultCursorShape = Control.CursorShape.Arrow;
        }
    }

    private void HandleCanvasGuiInput(Control canvas, InputEvent @event)
    {
        if (!IsInteractiveActive)
        {
            return;
        }

        if (@event is InputEventMouseMotion motion)
        {
            if (_rmbPanning)
            {
                ApertureOpticsPanned?.Invoke(motion.Relative);
                canvas.AcceptEvent();
                return;
            }

            if (_apertureDragDown)
            {
                if (!_apertureDragMoved
                    && motion.Position.DistanceTo(_apertureDragStartPos) >= ApertureDragThresholdPx)
                {
                    _apertureDragMoved = true;
                }

                if (_apertureDragMoved)
                {
                    ApertureCourseRateDragged?.Invoke(motion.Relative);
                }

                canvas.AcceptEvent();
                return;
            }

            UpdateHover(canvas, motion.Position);
            if (_hitTable.FullScreenMask || _hoveredControl >= 0 || _hoverInAperture)
            {
                canvas.AcceptEvent();
            }

            return;
        }

        if (@event is InputEventMouseButton button)
        {
            Vector2 pos = button.Position;
            UpdateHover(canvas, pos);

            if (button.ButtonIndex == MouseButton.Right)
            {
                if (button.Pressed)
                {
                    int hit = _hitTable.HitTestControl(pos.X, pos.Y);
                    if (hit >= 0)
                    {
                        BombsightUiCommand resetCmd = _hitTable.ResolveRightClick(hit);
                        if (resetCmd != BombsightUiCommand.None)
                        {
                            CommandTriggered?.Invoke(resetCmd);
                            canvas.AcceptEvent();
                            return;
                        }
                    }

                    if (_hitTable.FullScreenMask || _hitTable.Aperture.Contains(pos.X, pos.Y))
                    {
                        _rmbPanning = true;
                        Input.MouseMode = Input.MouseModeEnum.Captured;
                        canvas.AcceptEvent();
                    }
                }
                else if (_rmbPanning)
                {
                    _rmbPanning = false;
                    Input.MouseMode = Input.MouseModeEnum.Visible;
                    canvas.AcceptEvent();
                }

                return;
            }

            if (button.ButtonIndex is MouseButton.WheelUp or MouseButton.WheelDown)
            {
                if (!button.Pressed)
                {
                    return;
                }

                bool wheelUp = button.ButtonIndex == MouseButton.WheelUp;
                int hit = _hitTable.HitTestControl(pos.X, pos.Y);
                if (hit >= 0)
                {
                    BombsightUiCommand wheelCmd = _hitTable.ResolveWheel(hit, wheelUp);
                    if (wheelCmd != BombsightUiCommand.None)
                    {
                        CommandTriggered?.Invoke(wheelCmd);
                        canvas.AcceptEvent();
                        return;
                    }
                }

                if (_hitTable.Aperture.Contains(pos.X, pos.Y))
                {
                    ApertureZoomStepped?.Invoke(wheelUp ? -3.0f : 3.0f);
                    canvas.AcceptEvent();
                }

                return;
            }

            if (button.ButtonIndex == MouseButton.Left)
            {
                if (button.Pressed)
                {
                    int hit = _hitTable.HitTestControl(pos.X, pos.Y);
                    if (hit >= 0)
                    {
                        _pressedControl = hit;
                        BombsightUiCommand cmd = _hitTable.ResolveLeftClick(hit, pos.X);
                        if (cmd != BombsightUiCommand.None)
                        {
                            CommandTriggered?.Invoke(cmd);
                        }

                        canvas.QueueRedraw();
                        canvas.AcceptEvent();
                        return;
                    }

                    if (_hitTable.Aperture.Contains(pos.X, pos.Y))
                    {
                        _apertureDragDown = true;
                        _apertureDragMoved = false;
                        _apertureDragStartPos = pos;
                        canvas.AcceptEvent();
                        return;
                    }

                    if (_hitTable.FullScreenMask)
                    {
                        canvas.AcceptEvent();
                    }
                }
                else
                {
                    if (_pressedControl >= 0)
                    {
                        _pressedControl = -1;
                        canvas.QueueRedraw();
                        canvas.AcceptEvent();
                        return;
                    }

                    if (_apertureDragDown)
                    {
                        bool wasShortClick = !_apertureDragMoved;
                        _apertureDragDown = false;
                        _apertureDragMoved = false;
                        if (wasShortClick)
                        {
                            ApertureTargetClicked?.Invoke(pos);
                        }

                        canvas.AcceptEvent();
                    }
                }
            }
        }
    }

    private void UpdateHover(Control canvas, Vector2 pos)
    {
        int nextHover = _hitTable.HitTestControl(pos.X, pos.Y);
        bool nextAperture = nextHover < 0 && _hitTable.Aperture.Contains(pos.X, pos.Y);
        if (nextHover != _hoveredControl || nextAperture != _hoverInAperture)
        {
            _hoveredControl = nextHover;
            _hoverInAperture = nextAperture;
            canvas.MouseDefaultCursorShape = nextHover >= 0
                ? Control.CursorShape.PointingHand
                : (nextAperture ? Control.CursorShape.Cross : Control.CursorShape.Arrow);
            canvas.QueueRedraw();
        }
    }
}
