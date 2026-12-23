using System;

namespace IronSkies.FlightModel.Combat;

/// <summary>Actions emitted by clicking, right-clicking, or scrolling the bombsight UI.</summary>
public enum BombsightUiCommand : byte
{
    None = 0,
    TargetAltDecrease = 1,
    TargetAltIncrease = 2,
    TargetAltReset = 3,
    RateBiasDecrease = 4,
    RateBiasIncrease = 5,
    RateBiasReset = 6,
    CourseDecrease = 7,
    CourseIncrease = 8,
    CourseReset = 9,
    ToggleAutopilot = 10,
    ToggleAutoRelease = 11,
    ToggleBombBay = 12,
    ToggleDiveBrakes = 13,
    CycleReleaseMode = 14,
    CycleStationGroup = 15,
    CycleFuzeMode = 16,
    TrainIntervalDecrease = 17,
    TrainIntervalIncrease = 18,
    ReleaseBomb = 19,
    ResetSight = 20,
    CloseSight = 21,
}

/// <summary>Interaction style of a clickable bombsight UI region.</summary>
public enum BombsightControlKind : byte
{
    Button = 0,
    NumericStepper = 1,
}

/// <summary>Pre-allocated zero-GC hit region registered during bombsight overlay layout/draw.</summary>
public readonly record struct BombsightHitRegion(
    double X,
    double Y,
    double Width,
    double Height,
    BombsightControlKind Kind,
    BombsightUiCommand PrimaryCommand,
    BombsightUiCommand DecreaseCommand = BombsightUiCommand.None,
    BombsightUiCommand IncreaseCommand = BombsightUiCommand.None,
    BombsightUiCommand ResetCommand = BombsightUiCommand.None)
{
    public bool Contains(double px, double py) =>
        px >= X && px <= X + Width && py >= Y && py <= Y + Height;

    public bool IsInRightHalf(double px) => px >= X + Width * 0.5;
}

/// <summary>Optical aperture geometry for click-to-designate, drag-to-slew, and wheel-to-zoom.</summary>
public readonly record struct BombsightApertureRegion(
    bool Enabled,
    bool IsCircular,
    double CenterX,
    double CenterY,
    double HalfWidth,
    double HalfHeight)
{
    public bool Contains(double px, double py)
    {
        if (!Enabled)
        {
            return false;
        }

        if (IsCircular)
        {
            double dx = px - CenterX;
            double dy = py - CenterY;
            return dx * dx + dy * dy <= HalfWidth * HalfWidth;
        }

        return px >= CenterX - HalfWidth
            && px <= CenterX + HalfWidth
            && py >= CenterY - HalfHeight
            && py <= CenterY + HalfHeight;
    }
}

/// <summary>
/// Engine-free, zero-allocation hit-testing and mouse-command resolver for the interactive
/// WW2 bombsight UI. Shared by <c>BombsightOverlay</c> and unit tests.
/// </summary>
public sealed class BombsightUiHitTable
{
    public const int MaxRegions = 32;

    private readonly BombsightHitRegion[] _regions = new BombsightHitRegion[MaxRegions];
    private int _count;

    public int Count => _count;
    public BombsightApertureRegion Aperture { get; private set; }
    public bool FullScreenMask { get; private set; }

    public void Clear(bool fullScreenMask)
    {
        _count = 0;
        Aperture = default;
        FullScreenMask = fullScreenMask;
    }

    public void SetAperture(in BombsightApertureRegion aperture) => Aperture = aperture;

    public int AddButton(double x, double y, double width, double height, BombsightUiCommand command)
    {
        if (_count >= MaxRegions || command == BombsightUiCommand.None)
        {
            return -1;
        }

        int idx = _count++;
        _regions[idx] = new BombsightHitRegion(
            x, y, width, height, BombsightControlKind.Button, command);
        return idx;
    }

    public int AddStepper(
        double x,
        double y,
        double width,
        double height,
        BombsightUiCommand decreaseCommand,
        BombsightUiCommand increaseCommand,
        BombsightUiCommand resetCommand = BombsightUiCommand.None)
    {
        if (_count >= MaxRegions)
        {
            return -1;
        }

        int idx = _count++;
        _regions[idx] = new BombsightHitRegion(
            x,
            y,
            width,
            height,
            BombsightControlKind.NumericStepper,
            increaseCommand,
            decreaseCommand,
            increaseCommand,
            resetCommand);
        return idx;
    }

    public BombsightHitRegion GetRegion(int index) => _regions[index];

    /// <summary>Returns the topmost hit region index containing <paramref name="px"/>/<paramref name="py"/>, or -1.</summary>
    public int HitTestControl(double px, double py)
    {
        for (int i = _count - 1; i >= 0; i--)
        {
            if (_regions[i].Contains(px, py))
            {
                return i;
            }
        }

        return -1;
    }

    /// <summary>Returns true when the point belongs to the bombsight UI (controls, aperture, or full-screen hood).</summary>
    public bool CapturesPoint(double px, double py) =>
        FullScreenMask || HitTestControl(px, py) >= 0 || Aperture.Contains(px, py);

    /// <summary>Resolves a left-click on control <paramref name="index"/> at <paramref name="px"/>.</summary>
    public BombsightUiCommand ResolveLeftClick(int index, double px)
    {
        if (index < 0 || index >= _count)
        {
            return BombsightUiCommand.None;
        }

        BombsightHitRegion region = _regions[index];
        if (region.Kind == BombsightControlKind.NumericStepper)
        {
            return region.IsInRightHalf(px) ? region.IncreaseCommand : region.DecreaseCommand;
        }

        return region.PrimaryCommand;
    }

    /// <summary>Resolves a right-click on control <paramref name="index"/> (resets numeric steppers).</summary>
    public BombsightUiCommand ResolveRightClick(int index)
    {
        if (index < 0 || index >= _count)
        {
            return BombsightUiCommand.None;
        }

        BombsightHitRegion region = _regions[index];
        return region.Kind == BombsightControlKind.NumericStepper
            ? region.ResetCommand
            : BombsightUiCommand.None;
    }

    /// <summary>Resolves a mouse-wheel notch (<paramref name="wheelUp"/> = true for scroll up) on control <paramref name="index"/>.</summary>
    public BombsightUiCommand ResolveWheel(int index, bool wheelUp)
    {
        if (index < 0 || index >= _count)
        {
            return BombsightUiCommand.None;
        }

        BombsightHitRegion region = _regions[index];
        if (region.Kind == BombsightControlKind.NumericStepper)
        {
            return wheelUp ? region.IncreaseCommand : region.DecreaseCommand;
        }

        return BombsightUiCommand.None;
    }
}
