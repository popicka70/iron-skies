using System;
using IronSkies.FlightModel.Control;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class CrewStationControlModelTests
{
    [Fact]
    public void ClickingGunnerStationFromPilot_NeverFiresPilotOrGunnerWhileLmbHeld()
    {
        var model = new CrewStationControlModel();

        // Pilot has visible auto-flashing schematic and hovers over a gunner node.
        Assert.False(model.CanFirePilotMouseWeapons(
            CrewStationRole.Pilot, bombsightInteractive: false, pointerOverSchematic: true));

        // Player clicks gunner node on schematic: press latches LMB and enters Gunner in StationSelect.
        model.OnSchematicPointerPressed();
        model.OnStationEntered(CrewStationRole.Gunner, fromSchematicClick: true);

        Assert.Equal(CrewControlMode.StationSelect, model.Mode);
        Assert.True(model.IsMouseFireLatched);
        Assert.False(model.IsOperatingGunnerWeapon(CrewStationRole.Gunner));
        Assert.False(model.ShouldCaptureMouse(
            CrewStationRole.Gunner, uiModalOpen: false, fullScreenBombsightActive: false,
            bombsightRmbPanning: false, rmbHeld: false, mmbHeld: false));

        // Simulate 30 physics ticks (125 ms) while physical LMB is still held down.
        for (int tick = 0; tick < 30; tick++)
        {
            model.UpdatePointerButtonState(lmbCurrentlyDown: true);
            Assert.False(model.CanFireGunnerMouseWeapons(
                CrewStationRole.Gunner, pointerOverSchematic: false, mouseCaptured: false));
            Assert.False(model.CanFireGunnerMouseWeapons(
                CrewStationRole.Gunner, pointerOverSchematic: false, mouseCaptured: true));
            Assert.False(model.CanFireGunnerKeyboardWeapons(CrewStationRole.Gunner));
            Assert.False(model.CanAimGunnerWithMouse(CrewStationRole.Gunner, mouseCaptured: false));
            Assert.False(model.CanAdsGunner(CrewStationRole.Gunner));
        }

        // Releasing LMB clears the latch, while StationSelect keeps weapons safe.
        model.UpdatePointerButtonState(lmbCurrentlyDown: false);
        Assert.False(model.IsMouseFireLatched);
        Assert.False(model.CanFireGunnerMouseWeapons(
            CrewStationRole.Gunner, pointerOverSchematic: false, mouseCaptured: false));
    }

    [Fact]
    public void ClickingPilotStationFromGunner_NeverFiresPilotGunsWhileLmbHeld()
    {
        var model = new CrewStationControlModel();
        model.EnterStationSelect(CrewStationRole.Gunner);

        model.OnSchematicPointerPressed();
        model.OnStationEntered(CrewStationRole.Pilot, fromSchematicClick: true);

        Assert.False(model.IsSchematicPinned);
        Assert.True(model.IsMouseFireLatched);

        // Even if cursor moves off schematic before LMB is released, pilot forward guns MUST NOT fire.
        for (int tick = 0; tick < 25; tick++)
        {
            model.UpdatePointerButtonState(lmbCurrentlyDown: true);
            Assert.False(model.CanFirePilotMouseWeapons(
                CrewStationRole.Pilot, bombsightInteractive: false, pointerOverSchematic: false));
        }

        // Even after releasing LMB, pilot forward weapons NEVER fire on mouse click (ADR-0071 / Spec 0170);
        // LMB outside gunner positions is reserved exclusively for clickable UI.
        model.UpdatePointerButtonState(lmbCurrentlyDown: false);
        Assert.False(model.IsMouseFireLatched);
        Assert.False(model.CanFirePilotMouseWeapons(
            CrewStationRole.Pilot, bombsightInteractive: false, pointerOverSchematic: false));
        Assert.True(model.CanFirePilotKeyboardWeapons(CrewStationRole.Pilot));
    }

    [Fact]
    public void NonGunnerRoles_NeverFireWeaponsOnLeftClick_WhileKeyboardAndRmbCameraLookWork()
    {
        var model = new CrewStationControlModel();
        model.UpdatePointerButtonState(lmbCurrentlyDown: false);

        foreach (CrewStationRole role in Enum.GetValues<CrewStationRole>())
        {
            Assert.False(model.CanFirePilotMouseWeapons(
                role, bombsightInteractive: false, pointerOverSchematic: false));
            Assert.False(model.CanFirePilotMouseWeapons(
                role, bombsightInteractive: true, pointerOverSchematic: false));
            Assert.False(model.CanFirePilotMouseWeapons(
                role, bombsightInteractive: false, pointerOverSchematic: true));
        }

        // Pilot keeps visible cursor for UI until RMB is held for camera look/orbit.
        Assert.False(model.ShouldCaptureMouse(
            CrewStationRole.Pilot, uiModalOpen: false, fullScreenBombsightActive: false,
            bombsightRmbPanning: false, rmbHeld: false, mmbHeld: false));
        Assert.True(model.ShouldCaptureMouse(
            CrewStationRole.Pilot, uiModalOpen: false, fullScreenBombsightActive: false,
            bombsightRmbPanning: false, rmbHeld: true, mmbHeld: false));
        Assert.True(model.CanFirePilotKeyboardWeapons(CrewStationRole.Pilot));

        // Modal Large Map keeps cursor visible and inhibits gunner firing even in WeaponControl.
        model.OnStationEntered(CrewStationRole.Gunner, fromSchematicClick: false);
        Assert.False(model.ShouldCaptureMouse(
            CrewStationRole.Gunner, uiModalOpen: true, fullScreenBombsightActive: false,
            bombsightRmbPanning: false, rmbHeld: false, mmbHeld: false));
        Assert.False(model.CanFireGunnerMouseWeapons(
            CrewStationRole.Gunner, pointerOverSchematic: false, mouseCaptured: true, uiModalOpen: true));
        Assert.False(model.CanFireGunnerKeyboardWeapons(CrewStationRole.Gunner, uiModalOpen: true));
        Assert.False(model.CanAdsGunner(CrewStationRole.Gunner, uiModalOpen: true));

        // Closing Large Map while LMB is still held latches gunner fire until button release.
        model.OnUiOverlayClosed(lmbCurrentlyDown: true);
        Assert.True(model.IsMouseFireLatched);
        Assert.False(model.CanFireGunnerMouseWeapons(
            CrewStationRole.Gunner, pointerOverSchematic: false, mouseCaptured: true, uiModalOpen: false));
        model.UpdatePointerButtonState(lmbCurrentlyDown: false);
        Assert.True(model.CanFireGunnerMouseWeapons(
            CrewStationRole.Gunner, pointerOverSchematic: false, mouseCaptured: true, uiModalOpen: false));
    }

    [Fact]
    public void Clicking3DViewInStationSelect_EntersWeaponControlWithoutFiring()
    {
        var model = new CrewStationControlModel();
        model.OnStationEntered(CrewStationRole.Gunner, fromSchematicClick: true);
        model.UpdatePointerButtonState(lmbCurrentlyDown: false);

        // Player clicks outside the silhouette in the 3D turret view to grab the weapon.
        GunnerWorldClickResult grab = model.OnGunnerWorldLeftClick(
            pointerOverSchematic: false, mouseCaptured: false);

        Assert.Equal(GunnerWorldClickResult.EnteredWeaponControlWithoutFiring, grab);
        Assert.Equal(CrewControlMode.WeaponControl, model.Mode);
        Assert.True(model.IsMouseFireLatched);
        Assert.True(model.ShouldCaptureMouse(
            CrewStationRole.Gunner, uiModalOpen: false, fullScreenBombsightActive: false,
            bombsightRmbPanning: false, rmbHeld: false, mmbHeld: false));

        // While the grab click's LMB is still physically pressed, zero shots may fire.
        for (int tick = 0; tick < 20; tick++)
        {
            model.UpdatePointerButtonState(lmbCurrentlyDown: true);
            Assert.False(model.CanFireGunnerMouseWeapons(
                CrewStationRole.Gunner, pointerOverSchematic: false, mouseCaptured: true));
        }

        // Release LMB -> now a fresh click fires cleanly!
        model.UpdatePointerButtonState(lmbCurrentlyDown: false);
        Assert.True(model.CanFireGunnerMouseWeapons(
            CrewStationRole.Gunner, pointerOverSchematic: false, mouseCaptured: true));
        Assert.Equal(
            GunnerWorldClickResult.FireWeapon,
            model.OnGunnerWorldLeftClick(pointerOverSchematic: false, mouseCaptured: true));
    }

    [Fact]
    public void ClickingModeButtonInSchematic_EntersWeaponControlWithLmbLatch()
    {
        var model = new CrewStationControlModel();
        model.OnStationEntered(CrewStationRole.Gunner, fromSchematicClick: true);
        model.UpdatePointerButtonState(lmbCurrentlyDown: false);

        model.OnSchematicPointerPressed();
        bool toggled = model.ToggleControlMode(
            CrewStationRole.Gunner, hasNonPilotStations: true, fullScreenBombsightActive: false,
            latchLmbRelease: true);

        Assert.True(toggled);
        Assert.Equal(CrewControlMode.WeaponControl, model.Mode);
        Assert.True(model.IsMouseFireLatched);
        Assert.False(model.CanFireGunnerMouseWeapons(
            CrewStationRole.Gunner, pointerOverSchematic: false, mouseCaptured: true));

        model.UpdatePointerButtonState(lmbCurrentlyDown: false);
        Assert.True(model.CanFireGunnerMouseWeapons(
            CrewStationRole.Gunner, pointerOverSchematic: false, mouseCaptured: true));
    }

    [Fact]
    public void KeyboardGunnerEntry_StartsInWeaponControlImmediately()
    {
        var model = new CrewStationControlModel();
        model.OnStationEntered(CrewStationRole.Gunner, fromSchematicClick: false);

        Assert.Equal(CrewControlMode.WeaponControl, model.Mode);
        Assert.True(model.IsOperatingGunnerWeapon(CrewStationRole.Gunner));
        Assert.True(model.CanAimGunnerWithMouse(CrewStationRole.Gunner, mouseCaptured: true));
        Assert.True(model.CanAdsGunner(CrewStationRole.Gunner));
        Assert.True(model.CanFireGunnerKeyboardWeapons(CrewStationRole.Gunner));
        Assert.True(model.CanFireGunnerMouseWeapons(
            CrewStationRole.Gunner, pointerOverSchematic: false, mouseCaptured: true));
    }

    [Fact]
    public void NonPilotStations_KeepSchematicAlwaysVisibleExceptFullScreenBombsightEyepiece()
    {
        var model = new CrewStationControlModel();

        // Pilot: hidden by default, shown only while auto-flashing or pinned.
        Assert.False(model.ShouldShowSchematic(
            CrewStationRole.Pilot, hasNonPilotStations: true, hudVisible: true,
            uiModalOpen: false, fullScreenBombsightActive: false, autoFlashActive: false));
        Assert.True(model.ShouldShowSchematic(
            CrewStationRole.Pilot, hasNonPilotStations: true, hudVisible: true,
            uiModalOpen: false, fullScreenBombsightActive: false, autoFlashActive: true));

        // Gunner (both WeaponControl and StationSelect): ALWAYS visible when HUD is on.
        Assert.True(model.ShouldShowSchematic(
            CrewStationRole.Gunner, hasNonPilotStations: true, hudVisible: true,
            uiModalOpen: false, fullScreenBombsightActive: false, autoFlashActive: false));
        model.ToggleControlMode(CrewStationRole.Gunner, hasNonPilotStations: true, fullScreenBombsightActive: false);
        Assert.Equal(CrewControlMode.StationSelect, model.Mode);
        Assert.True(model.ShouldShowSchematic(
            CrewStationRole.Gunner, hasNonPilotStations: true, hudVisible: true,
            uiModalOpen: false, fullScreenBombsightActive: false, autoFlashActive: false));

        // Bombardier compartment and Observer: ALWAYS visible when HUD is on.
        Assert.True(model.ShouldShowSchematic(
            CrewStationRole.Bombardier, hasNonPilotStations: true, hudVisible: true,
            uiModalOpen: false, fullScreenBombsightActive: false, autoFlashActive: false));
        Assert.True(model.ShouldShowSchematic(
            CrewStationRole.Observer, hasNonPilotStations: true, hudVisible: true,
            uiModalOpen: false, fullScreenBombsightActive: false, autoFlashActive: false));

        // Full-screen hooded bombsight eyepiece: hidden by default to keep dials clear, summonable via toggle.
        Assert.False(model.ShouldShowSchematic(
            CrewStationRole.Bombardier, hasNonPilotStations: true, hudVisible: true,
            uiModalOpen: false, fullScreenBombsightActive: true, autoFlashActive: false));
        Assert.True(model.ToggleControlMode(
            CrewStationRole.Bombardier, hasNonPilotStations: true, fullScreenBombsightActive: true));
        Assert.True(model.ShouldShowSchematic(
            CrewStationRole.Bombardier, hasNonPilotStations: true, hudVisible: true,
            uiModalOpen: false, fullScreenBombsightActive: true, autoFlashActive: false));

        // Single-seat aircraft, HUD off, or menu open: ALWAYS hidden.
        Assert.False(model.ShouldShowSchematic(
            CrewStationRole.Gunner, hasNonPilotStations: false, hudVisible: true,
            uiModalOpen: false, fullScreenBombsightActive: false, autoFlashActive: true));
        Assert.False(model.ShouldShowSchematic(
            CrewStationRole.Gunner, hasNonPilotStations: true, hudVisible: false,
            uiModalOpen: false, fullScreenBombsightActive: false, autoFlashActive: true));
        Assert.False(model.ShouldShowSchematic(
            CrewStationRole.Gunner, hasNonPilotStations: true, hudVisible: true,
            uiModalOpen: true, fullScreenBombsightActive: false, autoFlashActive: true));
    }

    [Fact]
    public void FocusLossInWeaponControl_RecapturesWithoutFiring()
    {
        var model = new CrewStationControlModel();
        model.OnStationEntered(CrewStationRole.Gunner, fromSchematicClick: false);

        // OS alt-tab uncaptured mouse even though Mode == WeaponControl.
        Assert.False(model.CanFireGunnerMouseWeapons(
            CrewStationRole.Gunner, pointerOverSchematic: false, mouseCaptured: false));
        GunnerWorldClickResult result = model.OnGunnerWorldLeftClick(
            pointerOverSchematic: false, mouseCaptured: false);
        Assert.Equal(GunnerWorldClickResult.EnteredWeaponControlWithoutFiring, result);
        Assert.True(model.IsMouseFireLatched);
    }

    [Fact]
    public void MenuCloseWhileLmbDown_LatchesWeaponFireUntilReleased()
    {
        var model = new CrewStationControlModel();
        model.OnStationEntered(CrewStationRole.Gunner, fromSchematicClick: false);

        model.OnMenuClosed(lmbCurrentlyDown: true);
        Assert.True(model.IsMouseFireLatched);
        Assert.False(model.CanFireGunnerMouseWeapons(
            CrewStationRole.Gunner, pointerOverSchematic: false, mouseCaptured: true));

        model.UpdatePointerButtonState(lmbCurrentlyDown: false);
        Assert.True(model.CanFireGunnerMouseWeapons(
            CrewStationRole.Gunner, pointerOverSchematic: false, mouseCaptured: true));
    }

    [Fact]
    public void SteadyStateQueries_AllocateZeroBytes()
    {
        var model = new CrewStationControlModel();
        model.OnStationEntered(CrewStationRole.Gunner, fromSchematicClick: false);

        // Warm up JIT.
        for (int i = 0; i < 16; i++)
        {
            model.UpdatePointerButtonState(false);
            _ = model.ShouldShowSchematic(CrewStationRole.Gunner, true, true, false, false, false);
            _ = model.ShouldCaptureMouse(CrewStationRole.Gunner, false, false, false, false, false);
            _ = model.CanFireGunnerMouseWeapons(CrewStationRole.Gunner, false, true);
            _ = model.CanFirePilotMouseWeapons(CrewStationRole.Pilot, false, false);
        }

        long before = GC.GetAllocatedBytesForCurrentThread();
        for (int i = 0; i < 10_000; i++)
        {
            model.UpdatePointerButtonState(false);
            _ = model.ShouldShowSchematic(CrewStationRole.Gunner, true, true, false, false, false);
            _ = model.ShouldCaptureMouse(CrewStationRole.Gunner, false, false, false, false, false);
            _ = model.CanFireGunnerMouseWeapons(CrewStationRole.Gunner, false, true);
            _ = model.CanFireGunnerKeyboardWeapons(CrewStationRole.Gunner);
            _ = model.CanAimGunnerWithMouse(CrewStationRole.Gunner, true);
            _ = model.CanAdsGunner(CrewStationRole.Gunner);
            _ = model.CanFirePilotMouseWeapons(CrewStationRole.Pilot, false, false);
            _ = model.EffectiveControlMode(CrewStationRole.Gunner);
        }
        long allocated = GC.GetAllocatedBytesForCurrentThread() - before;

        Assert.Equal(0L, allocated);
    }
}
