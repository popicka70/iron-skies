using System;
using Godot;
using IronSkies.FlightModel.Combat;

namespace IronSkies.Game;

public sealed partial class BombsightOverlay
{
    private static readonly Color MaskBlack = new(0.010f, 0.012f, 0.013f, 1.0f);
    private static readonly Color MaskDeep = new(0.008f, 0.010f, 0.011f, 1.0f);
    private static readonly Color BezelSteel = new(0.14f, 0.15f, 0.14f, 0.98f);
    private static readonly Color BezelRim = new(0.36f, 0.35f, 0.30f, 0.92f);
    private static readonly Color BezelBrass = new(0.62f, 0.52f, 0.30f, 0.92f);
    private static readonly Color HoverBg = new(0.11f, 0.13f, 0.11f, 0.96f);
    private static readonly Color ActiveBg = new(0.18f, 0.20f, 0.14f, 0.98f);
    private static readonly Color HoverRim = new(0.95f, 0.80f, 0.34f, 0.98f);
    private static readonly Color DropBtnBg = new(0.42f, 0.12f, 0.08f, 0.92f);
    private static readonly Color DropBtnReadyBg = new(0.62f, 0.16f, 0.10f, 0.96f);
    private static readonly Color ActivePillBg = new(0.12f, 0.28f, 0.16f, 0.92f);
    private static readonly Color DialBg = new(0.045f, 0.052f, 0.048f, 0.90f);
    private static readonly Color DialLabel = new(0.76f, 0.78f, 0.72f, 0.88f);
    private static readonly Color DialValue = new(0.95f, 0.94f, 0.84f, 0.96f);
    private static readonly Color AmberGlass = new(0.96f, 0.86f, 0.60f, 0.055f);
    private static readonly Color ZeissGlass = new(0.74f, 0.92f, 0.86f, 0.045f);
    private static readonly Color ReticleAmber = new(0.98f, 0.82f, 0.36f, 0.88f);
    private static readonly Color ReticleFine = new(0.10f, 0.11f, 0.10f, 0.86f);
    private static readonly Color ReticleLight = new(0.94f, 0.92f, 0.76f, 0.88f);
    private static readonly Color ReticleGreen = new(0.38f, 0.95f, 0.50f, 0.92f);
    private static readonly Color LampAmber = new(0.98f, 0.72f, 0.18f, 0.96f);
    private static readonly Color LampGreen = new(0.28f, 0.94f, 0.42f, 0.96f);
    private static readonly Color LampRed = new(0.98f, 0.24f, 0.20f, 0.96f);
    private static readonly Color LampOff = new(0.18f, 0.20f, 0.18f, 0.85f);
    private static readonly Color RafBlueDial = new(0.12f, 0.26f, 0.44f, 0.92f);
    private static readonly Color RafGreenDial = new(0.12f, 0.30f, 0.20f, 0.92f);
    private static readonly string[] DiveMarks = { "30", "40°", "50°", "60°", "70" };
    private static readonly string[] DepressionTickLabels = { "25", "50", "75", "100", "125", "150", "175", "200" };

    // -------------------------------------------------------------------------
    // Norden M-9 (b17g, b24j, b25j, b26b) — circular folded-prism telescope hood
    // -------------------------------------------------------------------------
    private void DrawNordenM9(Control c, Vector2 size, Vector2 center, float minDim)
    {
        float r = minDim * 0.41f;
        _hitTable.Clear(fullScreenMask: true);
        _hitTable.SetAperture(new BombsightApertureRegion(true, true, center.X, center.Y, r, r));
        DrawCircularMask(c, size, center, r, MaskBlack);
        c.DrawCircle(center, r, AmberGlass);
        DrawLensVignette(c, center, r, 6);
        DrawTargetLockMarker(c, center, r, r, isCircular: true);

        // Gimbal-stabilized reticle bank tilt + course offset.
        float bankRad = Mathf.Clamp((float)-_state.BankRad, -(float)MaxGimbalRad, (float)MaxGimbalRad);
        Vector2 upAxis = new(Mathf.Sin(bankRad), -Mathf.Cos(bankRad));
        Vector2 rightAxis = new(Mathf.Cos(bankRad), Mathf.Sin(bankRad));
        float courseShift = Mathf.Clamp((float)_state.CourseOffsetDeg / 25.0f, -0.45f, 0.45f) * r;
        float dropShift = ComputeIndexShift(r * 0.70f, 0.0, 75.0);

        Vector2 lineOrigin = center + rightAxis * courseShift;
        // Fine etched vertical course line + horizontal drop/rate hairline (subtle dark + amber highlight).
        c.DrawLine(lineOrigin - upAxis * r, lineOrigin + upAxis * r, ReticleFine, 2.2f, true);
        c.DrawLine(lineOrigin - upAxis * r, lineOrigin + upAxis * r, ReticleAmber, 1.0f, true);

        Vector2 horizOrigin = center + upAxis * (dropShift * 0.15f);
        c.DrawLine(horizOrigin - rightAxis * r, horizOrigin + rightAxis * r, ReticleFine, 2.2f, true);
        c.DrawLine(horizOrigin - rightAxis * r, horizOrigin + rightAxis * r, ReticleAmber, 1.0f, true);

        // Subtle center reticle open cross + acquisition ring.
        c.DrawArc(center, r * 0.06f, 0.0f, Mathf.Tau, 32, ReticleAmber, 1.1f, true);
        c.DrawCircle(center, 2.2f, ReticleAmber);

        // Moving sighting-index vs dropping-index pointers along right internal rail.
        float railX = center.X + r * 0.74f;
        float railTop = center.Y - r * 0.52f;
        float railBot = center.Y + r * 0.52f;
        c.DrawLine(new Vector2(railX, railTop), new Vector2(railX, railBot), ReticleLight, 1.5f, true);
        for (int deg = 0; deg <= 75; deg += 15)
        {
            float t = deg / 75.0f;
            float ty = Mathf.Lerp(railBot, railTop, t);
            c.DrawLine(new Vector2(railX - 7.0f, ty), new Vector2(railX + 5.0f, ty), ReticleLight, 1.2f, true);
        }

        float dropDeg = Mathf.Clamp((float)(_state.Solution.DropAngleRad * RadToDeg), 0.0f, 75.0f);
        float sightDeg = Mathf.Clamp((float)(_state.Solution.CurrentSightAngleRad * RadToDeg), 0.0f, 75.0f);
        float dropY = Mathf.Lerp(railBot, railTop, dropDeg / 75.0f);
        float sightY = Mathf.Lerp(railBot, railTop, sightDeg / 75.0f);

        // Drop index triangle (amber, points right from inner side).
        DrawPointerTriangle(c, new Vector2(railX - 18.0f, dropY - 6.0f), new Vector2(railX - 18.0f, dropY + 6.0f), new Vector2(railX - 3.0f, dropY), ReticleAmber);
        // Sighting index triangle (bright green when converged, light otherwise).
        Color sightCol = _state.Solution.AutoReleaseReady ? LampGreen : ReticleLight;
        DrawPointerTriangle(c, new Vector2(railX + 18.0f, sightY - 6.0f), new Vector2(railX + 18.0f, sightY + 6.0f), new Vector2(railX + 3.0f, sightY), sightCol);

        // Moving release index horizontal convergence bar across upper reticle.
        float errDeg = Mathf.Clamp(sightDeg - dropDeg, -20.0f, 20.0f);
        float barY = center.Y - (errDeg / 20.0f) * (r * 0.42f);
        c.DrawLine(new Vector2(center.X - r * 0.18f, barY), new Vector2(center.X + r * 0.18f, barY), sightCol, 1.8f, true);

        // Tachometric rate-sync chevron arrows on left side driven by RateBiasMs.
        float rateBiasNorm = Mathf.Clamp((float)_state.RateBiasMs / 15.0f, -1.0f, 1.0f);
        float chevX = center.X - r * 0.72f;
        float chevY = center.Y - rateBiasNorm * r * 0.25f;
        c.DrawLine(new Vector2(chevX - 12.0f, center.Y), new Vector2(chevX + 12.0f, center.Y), DialLabel, 1.0f, true);
        DrawPointerTriangle(c, new Vector2(chevX - 9.0f, chevY + 7.0f), new Vector2(chevX + 9.0f, chevY + 7.0f), new Vector2(chevX, chevY - 6.0f), Mathf.Abs(rateBiasNorm) < 0.08f ? LampGreen : ReticleAmber);

        // C-1 steering deviation bug (PDI L/0/R) in lower bezel.
        DrawPdiBar(c, new Vector2(center.X, center.Y + r * 0.72f), r * 0.56f, (float)_state.Solution.PdiDeflectionNorm, "C-1  L", "R", useRafColors: false);

        // Outer metallic telescope bezel rings.
        c.DrawArc(center, r + 2.0f, 0.0f, Mathf.Tau, VignetteSegments, BezelSteel, 6.0f, true);
        c.DrawArc(center, r + 5.0f, 0.0f, Mathf.Tau, VignetteSegments, BezelRim, 1.8f, true);

        // Period English dial bezels flanking telescope tube.
        float sideXLeft = Mathf.Max(22.0f, center.X - r - 178.0f);
        float sideXRight = Mathf.Min(size.X - 172.0f, center.X + r + 24.0f);
        float dialW = 152.0f;
        DrawStepperDialBox(c, new Rect2(sideXLeft, center.Y - 124.0f, dialW, 46.0f), DialBg, BezelRim, "TARGET ALT", _txtAltFt,
            BombsightUiCommand.TargetAltDecrease, BombsightUiCommand.TargetAltIncrease, BombsightUiCommand.TargetAltReset);
        DrawDialBox(c, new Rect2(sideXLeft, center.Y - 68.0f, dialW, 46.0f), DialBg, BezelRim, "TRAIL", _txtTrail);
        DrawStepperDialBox(c, new Rect2(sideXLeft, center.Y - 12.0f, dialW, 46.0f), DialBg, BezelRim, "DRIFT", _txtDrift,
            BombsightUiCommand.CourseDecrease, BombsightUiCommand.CourseIncrease, BombsightUiCommand.CourseReset);
        DrawStepperDialBox(c, new Rect2(sideXLeft, center.Y + 44.0f, dialW, 46.0f), DialBg, BezelRim, "RATE", _txtRate,
            BombsightUiCommand.RateBiasDecrease, BombsightUiCommand.RateBiasIncrease, BombsightUiCommand.RateBiasReset);

        DrawDialBox(c, new Rect2(sideXRight, center.Y - 124.0f, dialW, 46.0f), DialBg, BezelRim, "DROP / SIGHT", _txtDropSightPair);
        DrawStepperDialBox(c, new Rect2(sideXRight, center.Y - 68.0f, dialW, 46.0f), DialBg, BezelRim, "COURSE", _txtCourse,
            BombsightUiCommand.CourseDecrease, BombsightUiCommand.CourseIncrease, BombsightUiCommand.CourseReset);
        DrawClickableDialBox(c, new Rect2(sideXRight, center.Y - 12.0f, dialW, 46.0f), _state.AutopilotEngaged ? ActivePillBg : DialBg, BezelRim, "C-1", _txtApBadge,
            BombsightUiCommand.ToggleAutopilot);
        Color autoCol = _state.AutoReleaseArmed ? (_state.Solution.AutoReleaseReady ? LampGreen : LampAmber) : LampOff;
        DrawClickableLampBox(c, new Rect2(sideXRight, center.Y + 44.0f, dialW, 38.0f), autoCol, "AUTO REL", _state.AutoReleaseArmed ? _txtAutoRelOn : _txtAutoRelOff,
            BombsightUiCommand.ToggleAutoRelease);

        // Top eyepiece title plaque.
        DrawCenteredBadge(c, new Vector2(center.X, center.Y - r - 24.0f), _txtVariantLabel, DialValue, DialBg, BezelBrass);

        DrawStatusLampsAndNotes(c, center, r, inFrameY: center.Y + r - 38.0f);
        DrawBottomControlBar(c, size, includeDiveBrakes: false);
    }

    // -------------------------------------------------------------------------
    // RAF Mk XIV / SABS (lancaster-b1, halifax-b3) — sword graticule & blue/green dials
    // -------------------------------------------------------------------------
    private void DrawRafMk14(Control c, Vector2 size, Vector2 center, float minDim, bool isSabs)
    {
        float halfW = isSabs ? minDim * 0.39f : minDim * 0.46f;
        float halfH = isSabs ? minDim * 0.39f : minDim * 0.37f;
        _hitTable.Clear(fullScreenMask: true);
        _hitTable.SetAperture(new BombsightApertureRegion(true, isSabs, center.X, center.Y, halfW, halfH));

        if (isSabs)
        {
            DrawCircularMask(c, size, center, halfW, MaskBlack);
            c.DrawCircle(center, halfW, AmberGlass);
            DrawLensVignette(c, center, halfW, 5);
            c.DrawArc(center, halfW + 2.0f, 0.0f, Mathf.Tau, VignetteSegments, BezelSteel, 6.0f, true);
            c.DrawArc(center, halfW + 5.0f, 0.0f, Mathf.Tau, VignetteSegments, BezelBrass, 1.8f, true);
        }
        else
        {
            var frame = new Rect2(center.X - halfW, center.Y - halfH, halfW * 2.0f, halfH * 2.0f);
            DrawRectMask(c, size, frame, MaskBlack);
            c.DrawRect(frame, new Color(0.95f, 0.84f, 0.56f, 0.04f), filled: true);
            c.DrawRect(frame, BezelSteel, filled: false, width: 6.0f);
            c.DrawRect(frame.Grow(3.0f), BezelRim, filled: false, width: 1.6f);
        }

        DrawTargetLockMarker(c, center, halfW, halfH, isCircular: isSabs);

        // Horizon-stabilized "Sword" graticule.
        float bankRad = Mathf.Clamp((float)-_state.BankRad, -(float)MaxGimbalRad, (float)MaxGimbalRad);
        Vector2 upAxis = new(Mathf.Sin(bankRad), -Mathf.Cos(bankRad));
        Vector2 rightAxis = new(Mathf.Cos(bankRad), Mathf.Sin(bankRad));
        float driftShift = Mathf.Clamp((float)(_state.Solution.DriftAngleRad * RadToDeg) / 25.0f, -0.35f, 0.35f) * halfW;
        float dropNorm = Mathf.Clamp((float)(_state.Solution.DropAngleRad * RadToDeg) / 65.0f, 0.0f, 1.0f);
        float sightNorm = Mathf.Clamp((float)(_state.Solution.CurrentSightAngleRad * RadToDeg) / 65.0f, 0.0f, 1.0f);

        Vector2 datum = center + rightAxis * driftShift;
        // Blade (vertical wind/track datum wire).
        c.DrawLine(datum - upAxis * (halfH * 0.82f), datum + upAxis * (halfH * 0.82f), ReticleAmber, 1.8f, true);
        // Short upper crossguard.
        Vector2 upperGuard = datum + upAxis * (halfH * 0.30f);
        c.DrawLine(upperGuard - rightAxis * (halfW * 0.14f), upperGuard + rightAxis * (halfW * 0.14f), ReticleAmber, 1.8f, true);
        // Main crossguard ("sword" hilt).
        Vector2 mainGuard = datum;
        c.DrawLine(mainGuard - rightAxis * (halfW * 0.30f), mainGuard + rightAxis * (halfW * 0.30f), ReticleAmber, 2.0f, true);

        // [X] impact/release pip sliding along vertical datum.
        float errShift = Mathf.Clamp((sightNorm - dropNorm) * 2.2f, -0.68f, 0.68f) * halfH;
        Vector2 pip = datum - upAxis * errShift;
        Color pipCol = _state.Solution.AutoReleaseReady ? ReticleGreen : ReticleAmber;
        c.DrawLine(pip + new Vector2(-10.0f, -10.0f), pip + new Vector2(10.0f, 10.0f), pipCol, 2.0f, true);
        c.DrawLine(pip + new Vector2(-10.0f, 10.0f), pip + new Vector2(10.0f, -10.0f), pipCol, 2.0f, true);
        c.DrawArc(pip, 14.0f, 0.0f, Mathf.Tau, 24, pipCol, 1.3f, true);

        // Crisp red (PORT) / green (STBD) PDI bar along lower reflector edge.
        DrawPdiBar(c, new Vector2(center.X, center.Y + halfH - 28.0f), halfW * 0.62f, (float)_state.Solution.PdiDeflectionNorm, "PORT", "STBD", useRafColors: true);

        // Authentic RAF vector-computor colour-coded bezels: BLUE (wind) & GREEN (height/TV).
        float dialW = 148.0f;
        float leftX = Mathf.Max(18.0f, center.X - halfW - dialW - 18.0f);
        float rightX = Mathf.Min(size.X - dialW - 18.0f, center.X + halfW + 18.0f);
        DrawDialBox(c, new Rect2(leftX, center.Y - 120.0f, dialW, 46.0f), RafBlueDial, BezelRim, "WIND", _txtWindPair);
        DrawStepperDialBox(c, new Rect2(leftX, center.Y - 64.0f, dialW, 46.0f), RafGreenDial, BezelRim, "HEIGHT", _txtAltFt,
            BombsightUiCommand.TargetAltDecrease, BombsightUiCommand.TargetAltIncrease, BombsightUiCommand.TargetAltReset);
        DrawDialBox(c, new Rect2(leftX, center.Y - 8.0f, dialW, 46.0f), DialBg, BezelRim, "A/S", _txtGspdKt);
        DrawDialBox(c, new Rect2(leftX, center.Y + 48.0f, dialW, 46.0f), RafGreenDial, BezelRim, "T.V.", _txtTvFts);

        DrawClickableDialBox(c, new Rect2(rightX, center.Y - 120.0f, dialW, 46.0f), DialBg, BezelRim, "BOMB SELECT", _txtModeBombsPair,
            BombsightUiCommand.CycleReleaseMode);
        DrawStepperDialBox(c, new Rect2(rightX, center.Y - 64.0f, dialW, 46.0f), DialBg, BezelRim, "STICK", _txtInterval,
            BombsightUiCommand.TrainIntervalDecrease, BombsightUiCommand.TrainIntervalIncrease);
        DrawClickableDialBox(c, new Rect2(rightX, center.Y - 8.0f, dialW, 46.0f), DialBg, BezelRim, "FUZE", _txtFuze,
            BombsightUiCommand.CycleFuzeMode);
        if (isSabs)
        {
            Color autoCol = _state.AutoReleaseArmed ? (_state.Solution.AutoReleaseReady ? LampGreen : LampAmber) : LampOff;
            DrawClickableLampBox(c, new Rect2(rightX, center.Y + 48.0f, dialW, 38.0f), autoCol, "AUTO", _state.AutoReleaseArmed ? _txtAutoRelOn : _txtAutoRelOff,
                BombsightUiCommand.ToggleAutoRelease);
        }
        else
        {
            DrawClickableDialBox(c, new Rect2(rightX, center.Y + 48.0f, dialW, 46.0f), _state.AutopilotEngaged ? ActivePillBg : DialBg, BezelRim, "PDI", _txtApBadge,
                BombsightUiCommand.ToggleAutopilot);
        }

        DrawCenteredBadge(c, new Vector2(center.X, center.Y - halfH - 22.0f), _txtVariantLabel, DialValue, DialBg, BezelBrass);
        DrawStatusLampsAndNotes(c, center, halfH, inFrameY: center.Y + halfH - 64.0f);
        DrawBottomControlBar(c, size, includeDiveBrakes: false);
    }

    // -------------------------------------------------------------------------
    // Luftwaffe Lotfe 7 (7C/7D/7H) & Lotfe 7K periscope (ar234-b2)
    // -------------------------------------------------------------------------
    private void DrawLotfe7(Control c, Vector2 size, Vector2 center, float minDim, bool isPeriscope7K)
    {
        // Lotfe 7 has wide 35° Zeiss FOV; Lotfe 7K uses tighter hooded periscope vignette.
        float r = isPeriscope7K ? minDim * 0.34f : minDim * 0.44f;
        _hitTable.Clear(fullScreenMask: true);
        _hitTable.SetAperture(new BombsightApertureRegion(true, true, center.X, center.Y, r, r));
        DrawCircularMask(c, size, center, r, isPeriscope7K ? MaskDeep : MaskBlack);
        c.DrawCircle(center, r, ZeissGlass);
        DrawLensVignette(c, center, r, isPeriscope7K ? 8 : 5);
        DrawTargetLockMarker(c, center, r, r, isCircular: true);

        float bankRad = Mathf.Clamp((float)-_state.BankRad, -(float)MaxGimbalRad, (float)MaxGimbalRad);
        Vector2 upAxis = new(Mathf.Sin(bankRad), -Mathf.Cos(bankRad));
        Vector2 rightAxis = new(Mathf.Cos(bankRad), Mathf.Sin(bankRad));
        float driftShift = Mathf.Clamp((float)_state.CourseOffsetDeg / 30.0f, -0.40f, 0.40f) * r;

        Vector2 kurs = center + rightAxis * driftShift;
        // Central Kurslinie.
        c.DrawLine(kurs - upAxis * r, kurs + upAxis * r, ReticleFine, 2.4f, true);
        c.DrawLine(kurs - upAxis * r, kurs + upAxis * r, ReticleLight, 1.1f, true);

        // Twin parallel Zeiss prism drift guide bars flanking center.
        float prismGap = r * 0.17f;
        c.DrawLine(kurs - rightAxis * prismGap - upAxis * (r * 0.72f), kurs - rightAxis * prismGap + upAxis * (r * 0.72f), ReticleLight, 1.0f, true);
        c.DrawLine(kurs + rightAxis * prismGap - upAxis * (r * 0.72f), kurs + rightAxis * prismGap + upAxis * (r * 0.72f), ReticleLight, 1.0f, true);

        // Vorhalt horizontal dashed drop wire + convergence offset.
        float dropDeg = Mathf.Clamp((float)(_state.Solution.DropAngleRad * RadToDeg), 0.0f, 70.0f);
        float sightDeg = Mathf.Clamp((float)(_state.Solution.CurrentSightAngleRad * RadToDeg), 0.0f, 70.0f);
        float dropOffset = Mathf.Clamp((sightDeg - dropDeg) / 22.0f, -0.52f, 0.52f) * r;
        Vector2 dropCenter = center - upAxis * dropOffset;
        DrawDashedLine(c, dropCenter - rightAxis * (r * 0.85f), dropCenter + rightAxis * (r * 0.85f), _state.Solution.AutoReleaseReady ? ReticleGreen : ReticleLight, 1.6f, 14.0f, 10.0f);

        // Stationary horizon datum ticks.
        c.DrawLine(center - rightAxis * (r * 0.25f), center - rightAxis * (r * 0.05f), ReticleAmber, 1.4f, true);
        c.DrawLine(center + rightAxis * (r * 0.05f), center + rightAxis * (r * 0.25f), ReticleAmber, 1.4f, true);
        c.DrawCircle(center, 2.5f, ReticleAmber);

        // Lotfe 7K periscope brow ring ticks & downward/forward scale markers.
        if (isPeriscope7K)
        {
            for (int deg = -30; deg <= 30; deg += 15)
            {
                if (deg == 0)
                {
                    continue;
                }

                float ty = center.Y + (deg / 35.0f) * r * 0.72f;
                c.DrawLine(new Vector2(center.X - 10.0f, ty), new Vector2(center.X + 10.0f, ty), DialLabel, 1.0f, true);
            }

            c.DrawArc(center, r * 0.90f, 0.0f, Mathf.Tau, VignetteSegments, new Color(0.05f, 0.06f, 0.06f, 0.75f), 14.0f, true);
        }

        // Patin / K 4ü steering bar along lower interior rim.
        string apLabel = isPeriscope7K ? "PATIN" : "K 4ü / PATIN";
        DrawPdiBar(c, new Vector2(center.X, center.Y + r * 0.72f), r * 0.56f, (float)_state.Solution.PdiDeflectionNorm, "L", "R", useRafColors: false);

        c.DrawArc(center, r + 2.0f, 0.0f, Mathf.Tau, VignetteSegments, BezelSteel, isPeriscope7K ? 10.0f : 6.0f, true);
        c.DrawArc(center, r + (isPeriscope7K ? 7.0f : 5.0f), 0.0f, Mathf.Tau, VignetteSegments, BezelBrass, 1.8f, true);

        float dialW = 152.0f;
        float leftX = Mathf.Max(18.0f, center.X - r - dialW - 22.0f);
        float rightX = Mathf.Min(size.X - dialW - 18.0f, center.X + r + 22.0f);

        DrawStepperDialBox(c, new Rect2(leftX, center.Y - 124.0f, dialW, 46.0f), DialBg, BezelRim, "HÖHE", _txtAlt,
            BombsightUiCommand.TargetAltDecrease, BombsightUiCommand.TargetAltIncrease, BombsightUiCommand.TargetAltReset);
        DrawDialBox(c, new Rect2(leftX, center.Y - 68.0f, dialW, 46.0f), DialBg, BezelRim, "FAHRT", _txtGspdKmh);
        DrawStepperDialBox(c, new Rect2(leftX, center.Y - 12.0f, dialW, 46.0f), DialBg, BezelRim, "ABDRIFT", _txtDrift,
            BombsightUiCommand.CourseDecrease, BombsightUiCommand.CourseIncrease, BombsightUiCommand.CourseReset);
        DrawDialBox(c, new Rect2(leftX, center.Y + 44.0f, dialW, 46.0f), DialBg, BezelRim, "NACHLAUF", _txtTrailPairDe);

        DrawDialBox(c, new Rect2(rightX, center.Y - 124.0f, dialW, 46.0f), DialBg, BezelRim, "VORHALT", _txtDropSightPair);
        DrawClickableDialBox(c, new Rect2(rightX, center.Y - 68.0f, dialW, 46.0f), _state.AutopilotEngaged ? ActivePillBg : DialBg, BezelRim, apLabel, _txtApBadge,
            BombsightUiCommand.ToggleAutopilot);
        Color autoCol = _state.AutoReleaseArmed ? (_state.Solution.AutoReleaseReady ? LampGreen : LampAmber) : LampOff;
        DrawClickableLampBox(c, new Rect2(rightX, center.Y - 12.0f, dialW, 38.0f), autoCol, "AUSLÖSUNG", _state.AutoReleaseArmed ? "AUTO" : "HAND",
            BombsightUiCommand.ToggleAutoRelease);
        DrawClickableDialBox(c, new Rect2(rightX, center.Y + 36.0f, dialW, 46.0f), DialBg, BezelRim, "RAB", _txtModeBombsPair,
            BombsightUiCommand.CycleReleaseMode);

        DrawCenteredBadge(c, new Vector2(center.X, center.Y - r - 24.0f), _txtVariantLabel, DialValue, DialBg, BezelBrass);
        DrawStatusLampsAndNotes(c, center, r, inFrameY: center.Y + r - 38.0f);
        DrawBottomControlBar(c, size, includeDiveBrakes: false);
    }

    // -------------------------------------------------------------------------
    // Luftwaffe Stuvi 5B (ju88-a4) — transparent reflector dive combiner
    // -------------------------------------------------------------------------
    private void DrawStuvi5B(Control c, Vector2 size, Vector2 center, float minDim)
    {
        _hitTable.Clear(fullScreenMask: false);
        // Shift compactly upward so the 2D pane aligns cleanly with the Ju 88 3D combiner glass
        // instead of overlapping the armored brow pad and placard below.
        Vector2 glassCenter = new(center.X, center.Y - minDim * 0.07f);
        float halfW = minDim * 0.22f;
        float halfH = minDim * 0.21f;
        var pane = new Rect2(glassCenter.X - halfW, glassCenter.Y - halfH, halfW * 2.0f, halfH * 2.0f);

        // Transparent angled Zeiss-Ikon reflector glass outline (NO full-screen blackout).
        c.DrawRect(pane, new Color(0.76f, 0.94f, 0.88f, 0.045f), filled: true);
        c.DrawRect(pane, new Color(0.28f, 0.34f, 0.32f, 0.72f), filled: false, width: 2.6f);
        c.DrawRect(new Rect2(pane.Position.X - 8.0f, pane.End.Y, pane.Size.X + 16.0f, 8.0f), BezelSteel, filled: true);

        // Fixed boresight wings & central cross aligned on glass center.
        c.DrawLine(new Vector2(glassCenter.X - 64.0f, glassCenter.Y), new Vector2(glassCenter.X - 18.0f, glassCenter.Y), ReticleAmber, 1.8f, true);
        c.DrawLine(new Vector2(glassCenter.X + 18.0f, glassCenter.Y), new Vector2(glassCenter.X + 64.0f, glassCenter.Y), ReticleAmber, 1.8f, true);
        c.DrawArc(glassCenter, 13.0f, 0.0f, Mathf.Tau, 28, ReticleAmber, 1.4f, true);
        c.DrawCircle(glassCenter, 2.0f, ReticleAmber);

        // Vertical axis rail & dynamic mil/Strich depression pip driven by Solution.MilDepression.
        c.DrawLine(new Vector2(glassCenter.X, pane.Position.Y + 14.0f), new Vector2(glassCenter.X, pane.End.Y - 14.0f), new Color(0.98f, 0.84f, 0.36f, 0.42f), 1.1f, true);
        float pxPerRad = (size.Y * 0.5f) / Mathf.Tan(Mathf.DegToRad(24.0f));
        float depRad = (float)(_state.Solution.MilDepression * (Mathf.Tau / 6400.0));
        float pipOffsetY = Mathf.Clamp(depRad * pxPerRad, -halfH * 0.76f, halfH * 0.76f);
        Vector2 pipPos = new(glassCenter.X, glassCenter.Y + pipOffsetY);

        Color pipCol = _state.Solution.PulloutWarning ? LampRed : ReticleGreen;
        c.DrawLine(pipPos + new Vector2(-22.0f, 0.0f), pipPos + new Vector2(-7.0f, 0.0f), pipCol, 2.2f, true);
        c.DrawLine(pipPos + new Vector2(7.0f, 0.0f), pipPos + new Vector2(22.0f, 0.0f), pipCol, 2.2f, true);
        c.DrawArc(pipPos, 6.0f, 0.0f, Mathf.Tau, 20, pipCol, 1.9f, true);

        // Angular pitch/dive scale (40°/50°/60°) along left rail.
        float diveDeg = Mathf.Clamp((float)(-_state.PitchRad * RadToDeg), 0.0f, 85.0f);
        float scaleX = pane.Position.X + 24.0f;
        c.DrawLine(new Vector2(scaleX, glassCenter.Y - halfH * 0.72f), new Vector2(scaleX, glassCenter.Y + halfH * 0.72f), DialLabel, 1.3f, true);
        for (int i = 0; i < DiveMarks.Length; i++)
        {
            int mark = 30 + i * 10;
            float my = glassCenter.Y + ((mark - 50.0f) / 25.0f) * (halfH * 0.62f);
            c.DrawLine(new Vector2(scaleX - 5.0f, my), new Vector2(scaleX + 7.0f, my), ReticleLight, 1.2f, true);
            if (i >= 1 && i <= 3)
            {
                c.DrawString(_font, new Vector2(scaleX + 10.0f, my + 4.0f), DiveMarks[i], HorizontalAlignment.Left, -1.0f, 11, DialValue);
            }
        }

        float markerY = glassCenter.Y + ((Mathf.Clamp(diveDeg, 25.0f, 75.0f) - 50.0f) / 25.0f) * (halfH * 0.62f);
        DrawPointerTriangle(c, new Vector2(scaleX - 16.0f, markerY - 5.0f), new Vector2(scaleX - 16.0f, markerY + 5.0f), new Vector2(scaleX - 4.0f, markerY), ReticleAmber);

        // Dive-brake slatted icon & wide readout boxes (>= 196f so "DIVE BRAKES: OUT" never truncates).
        Vector2 brakePos = new(pane.End.X - 38.0f, pane.Position.Y + 28.0f);
        DrawDiveBrakeIcon(c, brakePos, _state.DiveBrakeFraction, _state.DiveBrakesDeployed);
        float dialW = 196.0f;
        float dialX = Mathf.Min(size.X - dialW - 18.0f, pane.End.X + 14.0f);
        DrawStepperDialBox(c, new Rect2(dialX, glassCenter.Y - 94.0f, dialW, 44.0f), DialBg, BezelRim, "ZIELHÖHE", _txtAlt,
            BombsightUiCommand.TargetAltDecrease, BombsightUiCommand.TargetAltIncrease, BombsightUiCommand.TargetAltReset);
        DrawDialBox(c, new Rect2(dialX, glassCenter.Y - 42.0f, dialW, 44.0f), DialBg, BezelRim, "STURZWINKEL", _txtDiveDeg);
        DrawDialBox(c, new Rect2(dialX, glassCenter.Y + 10.0f, dialW, 44.0f), DialBg, BezelRim, "STRICH", _txtStrich);
        DrawClickableDialBox(c, new Rect2(dialX, glassCenter.Y + 62.0f, dialW, 40.0f), _state.DiveBrakesDeployed ? ActivePillBg : DialBg, BezelRim, "BREMSE", _state.DiveBrakesDeployed ? _txtDiveBrakeOn : _txtDiveBrakeOff,
            BombsightUiCommand.ToggleDiveBrakes);

        DrawCenteredBadge(c, new Vector2(glassCenter.X, pane.Position.Y - 18.0f), "STUVI 5B", DialValue, DialBg, BezelBrass);

        if (_state.Solution.PulloutWarning && _flashOn)
        {
            DrawCenteredBadge(c, new Vector2(glassCenter.X, pane.End.Y + 28.0f), _txtPulloutWarn, new Color(1.0f, 0.96f, 0.94f), new Color(0.72f, 0.08f, 0.06f, 0.94f), LampRed);
        }

        if (!_state.BayReady && _state.StationGroup != StationGroupFilter.ExternalRacks)
        {
            DrawClickableBadge(c, new Vector2(glassCenter.X, pane.End.Y + 58.0f), _txtBayInterlock, LampAmber, DialBg, LampAmber, BombsightUiCommand.ToggleBombBay);
        }

        DrawBottomControlBar(c, size, includeDiveBrakes: true);
    }

    // -------------------------------------------------------------------------
    // Goerz GV 219d (ju52-3m) — vintage mechanical frame, spirit level & timing wires
    // -------------------------------------------------------------------------
    private void DrawGoerzGv219(Control c, Vector2 size, Vector2 center, float minDim)
    {
        float halfW = minDim * 0.36f;
        float halfH = minDim * 0.36f;
        _hitTable.Clear(fullScreenMask: true);
        _hitTable.SetAperture(new BombsightApertureRegion(true, false, center.X, center.Y, halfW, halfH));
        var frame = new Rect2(center.X - halfW, center.Y - halfH, halfW * 2.0f, halfH * 2.0f);
        DrawRectMask(c, size, frame, MaskBlack);
        c.DrawRect(frame, new Color(0.92f, 0.88f, 0.72f, 0.03f), filled: true);
        c.DrawRect(frame, BezelSteel, filled: false, width: 7.0f);
        c.DrawRect(frame.Grow(3.0f), BezelBrass, filled: false, width: 1.6f);
        DrawTargetLockMarker(c, center, halfW, halfH, isCircular: false);

        // Converging drift-grid perspective wires (ABDRIFT).
        c.DrawLine(new Vector2(center.X, frame.Position.Y), new Vector2(center.X, frame.End.Y), ReticleLight, 1.5f, true);
        for (int i = -2; i <= 2; i++)
        {
            if (i == 0)
            {
                continue;
            }

            float topX = center.X + i * halfW * 0.24f;
            float botX = center.X + i * halfW * 0.40f;
            c.DrawLine(new Vector2(topX, frame.Position.Y + 34.0f), new Vector2(botX, frame.End.Y - 20.0f), DialLabel, 1.0f, true);
        }

        // Upper alpha_1 timing wire, lower alpha_2 nadir ref wire, and computed drop wire.
        float alpha1Y = center.Y - halfH * 0.45f;
        float alpha2Y = center.Y + halfH * 0.50f;
        c.DrawLine(new Vector2(frame.Position.X + 18.0f, alpha1Y), new Vector2(frame.End.X - 18.0f, alpha1Y), ReticleLight, 1.3f, true);
        c.DrawLine(new Vector2(frame.Position.X + 18.0f, alpha2Y), new Vector2(frame.End.X - 18.0f, alpha2Y), DialLabel, 1.3f, true);

        float dropNorm = Mathf.Clamp((float)(_state.Solution.DropAngleRad * RadToDeg) / 60.0f, 0.0f, 1.0f);
        float dropY = Mathf.Lerp(alpha2Y, alpha1Y, dropNorm);
        c.DrawLine(new Vector2(frame.Position.X + 10.0f, dropY), new Vector2(frame.End.X - 10.0f, dropY), ReticleAmber, 2.2f, true);

        // Spirit level bubble (LIBELLE) at top inside frame driven by aircraft BankRad.
        Vector2 bubbleCenter = new(center.X, frame.Position.Y + 22.0f);
        var tube = new Rect2(bubbleCenter.X - 58.0f, bubbleCenter.Y - 9.0f, 116.0f, 18.0f);
        c.DrawRect(tube, new Color(0.18f, 0.28f, 0.16f, 0.90f), filled: true);
        c.DrawRect(tube, BezelBrass, filled: false, width: 1.4f);
        float bubbleOff = Mathf.Clamp((float)_state.BankRad / 0.35f, -1.0f, 1.0f) * 42.0f;
        c.DrawCircle(new Vector2(bubbleCenter.X + bubbleOff, bubbleCenter.Y), 6.0f, new Color(0.84f, 0.96f, 0.62f, 0.90f));
        c.DrawLine(new Vector2(bubbleCenter.X - 8.0f, tube.Position.Y), new Vector2(bubbleCenter.X - 8.0f, tube.End.Y), ReticleFine, 1.4f, true);
        c.DrawLine(new Vector2(bubbleCenter.X + 8.0f, tube.Position.Y), new Vector2(bubbleCenter.X + 8.0f, tube.End.Y), ReticleFine, 1.4f, true);

        // Side mechanical degree scales & German labels.
        float dialW = 148.0f;
        float leftX = Mathf.Max(18.0f, frame.Position.X - dialW - 18.0f);
        float rightX = Mathf.Min(size.X - dialW - 18.0f, frame.End.X + 18.0f);
        DrawStepperDialBox(c, new Rect2(leftX, center.Y - 90.0f, dialW, 46.0f), DialBg, BezelBrass, "FLUGHÖHE", _txtAlt,
            BombsightUiCommand.TargetAltDecrease, BombsightUiCommand.TargetAltIncrease, BombsightUiCommand.TargetAltReset);
        DrawDialBox(c, new Rect2(leftX, center.Y - 34.0f, dialW, 46.0f), DialBg, BezelBrass, "FAHRT", _txtGspdKmh);
        DrawStepperDialBox(c, new Rect2(leftX, center.Y + 22.0f, dialW, 46.0f), DialBg, BezelBrass, "ABDRIFT", _txtDrift,
            BombsightUiCommand.CourseDecrease, BombsightUiCommand.CourseIncrease, BombsightUiCommand.CourseReset);

        DrawDialBox(c, new Rect2(rightX, center.Y - 90.0f, dialW, 46.0f), DialBg, BezelBrass, "VORHALT", _txtDropAng);
        DrawDialBox(c, new Rect2(rightX, center.Y - 34.0f, dialW, 46.0f), DialBg, BezelBrass, "LIBELLE", "OK");
        DrawClickableDialBox(c, new Rect2(rightX, center.Y + 22.0f, dialW, 46.0f), DialBg, BezelBrass, "RAB", _txtModeBombsPair,
            BombsightUiCommand.CycleReleaseMode);

        DrawCenteredBadge(c, new Vector2(center.X, frame.Position.Y - 22.0f), "GV 219d", DialValue, DialBg, BezelBrass);
        DrawStatusLampsAndNotes(c, center, halfH, inFrameY: frame.End.Y - 34.0f);
        DrawBottomControlBar(c, size, includeDiveBrakes: false);
    }

    // -------------------------------------------------------------------------
    // Fighter-bomber / solid-nose reflector depression ticks (NO blackout, NO 3D diamond)
    // -------------------------------------------------------------------------
    private void DrawReflectorDive(Control c, Vector2 size, Vector2 center, float minDim)
    {
        _hitTable.Clear(fullScreenMask: false);
        float pxPerRad = (size.Y * 0.5f) / Mathf.Tan(Mathf.DegToRad(24.0f));
        bool isGerman = _qVariant is "revi-16b" or "ez42" or "bza-1";
        bool isUs = _qVariant is "k14a" or "n-3b";

        float ringMrad = _qVariant switch
        {
            "n-3b" => 35.0f,
            "ggs-mk2d" => 59.0f,
            _ => 50.0f,
        };
        float ringPx = ringMrad * 0.001f * pxPerRad;
        c.DrawArc(center, ringPx, 0.0f, Mathf.Tau, 48, new Color(0.98f, 0.80f, 0.28f, 0.42f), 1.2f, true);

        // Clean vertical mil/Strich depression scale downward from boresight.
        float maxScalePx = minDim * 0.34f;
        float topY = center.Y;
        float botY = center.Y + maxScalePx;
        c.DrawLine(new Vector2(center.X, topY + 6.0f), new Vector2(center.X, botY), new Color(0.98f, 0.82f, 0.32f, 0.52f), 1.1f, true);

        double unitPerRad = isGerman ? (6000.0 / (System.Math.PI * 2.0)) : (isUs ? (6400.0 / (System.Math.PI * 2.0)) : 1000.0);
        for (int i = 0; i < DepressionTickLabels.Length; i++)
        {
            int u = (i + 1) * 25;
            float y = center.Y + (float)(u / unitPerRad) * pxPerRad;
            if (y > botY)
            {
                break;
            }

            bool major = (u % 50) == 0;
            float halfTick = major ? 12.0f : 6.0f;
            c.DrawLine(new Vector2(center.X - halfTick, y), new Vector2(center.X + halfTick, y), new Color(0.98f, 0.82f, 0.32f, major ? 0.72f : 0.46f), 1.2f, true);
            if (major)
            {
                c.DrawString(_font, new Vector2(center.X + halfTick + 6.0f, y + 4.0f), DepressionTickLabels[i], HorizontalAlignment.Left, -1.0f, 11, new Color(0.98f, 0.86f, 0.44f, 0.78f));
            }
        }

        // Dynamic depression pip driven by Solution.MilDepression.
        if (_state.Solution.Valid)
        {
            float depRad = (float)(_state.Solution.MilDepression * (Mathf.Tau / 6400.0));
            float rawY = center.Y + depRad * pxPerRad;
            float pipY = Mathf.Clamp(rawY, center.Y - minDim * 0.22f, botY);
            Color pipCol = _state.Solution.PulloutWarning ? LampRed : new Color(0.98f, 0.88f, 0.36f, 0.90f);
            c.DrawLine(new Vector2(center.X - 20.0f, pipY), new Vector2(center.X - 6.0f, pipY), pipCol, 1.8f, true);
            c.DrawLine(new Vector2(center.X + 6.0f, pipY), new Vector2(center.X + 20.0f, pipY), pipCol, 1.8f, true);
            c.DrawArc(new Vector2(center.X, pipY), 4.5f, 0.0f, Mathf.Tau, 16, pipCol, 1.5f, true);
        }

        // Subtle variant tag & mil readout placed well above the 3D combiner glass.
        float pillY = center.Y - Mathf.Max(ringPx + 84.0f, minDim * 0.22f);
        DrawCenteredBadge(c, new Vector2(center.X, pillY), _txtVariantDep, ReticleAmber, new Color(0.03f, 0.04f, 0.04f, 0.64f), new Color(0.76f, 0.64f, 0.28f, 0.62f));

        if (_state.Solution.PulloutWarning && _flashOn)
        {
            DrawCenteredBadge(c, new Vector2(center.X, botY + 26.0f), _txtPulloutWarn, new Color(1.0f, 0.96f, 0.94f), new Color(0.72f, 0.08f, 0.06f, 0.92f), LampRed);
        }

        if (!_state.HasInteriorCutout)
        {
            DrawCenteredBadge(c, new Vector2(center.X, size.Y - 56.0f), _txtSolidNoseNote, DialLabel, new Color(0.03f, 0.04f, 0.04f, 0.62f), new Color(0.42f, 0.44f, 0.40f, 0.52f));
        }

        if (!_state.BayReady && _state.StationGroup != StationGroupFilter.ExternalRacks)
        {
            DrawClickableBadge(c, new Vector2(center.X, botY + 56.0f), _txtBayInterlock, LampAmber, DialBg, LampAmber, BombsightUiCommand.ToggleBombBay);
        }

        DrawBottomControlBar(c, size, includeDiveBrakes: false);
    }

    // -------------------------------------------------------------------------
    // Shared zero-allocation Canvas2D drawing helpers
    // -------------------------------------------------------------------------
    private void DrawCircularMask(Control c, Vector2 size, Vector2 center, float innerR, Color color)
    {
        float outerR = Mathf.Sqrt(size.X * size.X + size.Y * size.Y) * 0.65f;
        for (int i = 0; i < VignetteSegments; i++)
        {
            int next = (i + 1) % VignetteSegments;
            Vector2 u0 = UnitCircle[i];
            Vector2 u1 = UnitCircle[next];
            _quad[0] = center + u0 * innerR;
            _quad[1] = center + u1 * innerR;
            _quad[2] = center + u1 * outerR;
            _quad[3] = center + u0 * outerR;
            c.DrawColoredPolygon(_quad, color);
        }
    }

    private void DrawRectMask(Control c, Vector2 size, Rect2 hole, Color color)
    {
        // Top strip.
        if (hole.Position.Y > 0.0f)
        {
            c.DrawRect(new Rect2(0.0f, 0.0f, size.X, hole.Position.Y), color, filled: true);
        }

        // Bottom strip.
        if (hole.End.Y < size.Y)
        {
            c.DrawRect(new Rect2(0.0f, hole.End.Y, size.X, size.Y - hole.End.Y), color, filled: true);
        }

        // Left strip.
        if (hole.Position.X > 0.0f)
        {
            c.DrawRect(new Rect2(0.0f, hole.Position.Y, hole.Position.X, hole.Size.Y), color, filled: true);
        }

        // Right strip.
        if (hole.End.X < size.X)
        {
            c.DrawRect(new Rect2(hole.End.X, hole.Position.Y, size.X - hole.End.X, hole.Size.Y), color, filled: true);
        }
    }

    private void DrawLensVignette(Control c, Vector2 center, float radius, int rings)
    {
        for (int i = 0; i < rings; i++)
        {
            float t = (i + 1) / (float)rings;
            float ringR = radius * (0.99f - t * 0.055f);
            float alpha = 0.28f * (1.0f - t) * (1.0f - t);
            c.DrawArc(center, ringR, 0.0f, Mathf.Tau, VignetteSegments, new Color(0.01f, 0.01f, 0.01f, alpha), radius * 0.045f, true);
        }

        // Subtle curved objective lens glint near upper-left edge.
        c.DrawArc(center, radius * 0.92f, Mathf.DegToRad(210.0f), Mathf.DegToRad(252.0f), 20, new Color(1.0f, 0.98f, 0.90f, 0.14f), 2.2f, true);
    }

    private void DrawPdiBar(Control c, Vector2 center, float width, float pdiNorm, string leftLabel, string rightLabel, bool useRafColors)
    {
        float halfW = width * 0.5f;
        var bg = new Rect2(center.X - halfW, center.Y - 12.0f, width, 24.0f);
        int idx = _hitTable.AddStepper(bg.Position.X, bg.Position.Y, bg.Size.X, bg.Size.Y,
            BombsightUiCommand.CourseDecrease, BombsightUiCommand.CourseIncrease, BombsightUiCommand.CourseReset);
        bool hovered = idx >= 0 && idx == _hoveredControl;
        bool pressed = idx >= 0 && idx == _pressedControl;
        c.DrawRect(bg, pressed ? ActiveBg : (hovered ? HoverBg : DialBg), filled: true);
        c.DrawRect(bg, hovered ? HoverRim : BezelRim, filled: false, width: hovered ? 1.8f : 1.2f);
        c.DrawLine(new Vector2(center.X, bg.Position.Y + 2.0f), new Vector2(center.X, bg.End.Y - 2.0f), ReticleLight, 1.4f, true);

        float clamped = Mathf.Clamp(pdiNorm, -1.0f, 1.0f);
        float bugX = center.X + clamped * (halfW - 18.0f);
        Color barCol = useRafColors
            ? (clamped < -0.08f ? LampRed : (clamped > 0.08f ? LampGreen : DialValue))
            : (Mathf.Abs(clamped) < 0.08f ? LampGreen : ReticleAmber);

        c.DrawRect(new Rect2(bugX - 3.5f, bg.Position.Y + 3.0f, 7.0f, 18.0f), barCol, filled: true);

        if (useRafColors)
        {
            c.DrawCircle(new Vector2(bg.Position.X - 12.0f, center.Y), 5.0f, clamped < -0.08f ? LampRed : LampOff);
            c.DrawCircle(new Vector2(bg.End.X + 12.0f, center.Y), 5.0f, clamped > 0.08f ? LampGreen : LampOff);
        }

        c.DrawString(_font, new Vector2(bg.Position.X + 6.0f, center.Y + 4.0f), leftLabel, HorizontalAlignment.Left, bg.Size.X - 12.0f, 11, useRafColors ? LampRed : DialLabel);
        c.DrawString(_font, new Vector2(bg.Position.X + 6.0f, center.Y + 4.0f), rightLabel, HorizontalAlignment.Right, bg.Size.X - 12.0f, 11, useRafColors ? LampGreen : DialLabel);
    }

    private void DrawDialBox(Control c, Rect2 rect, Color bg, Color border, string title, string value)
    {
        c.DrawRect(rect, bg, filled: true);
        c.DrawRect(rect, border, filled: false, width: 1.3f);
        c.DrawString(_font, new Vector2(rect.Position.X + 8.0f, rect.Position.Y + 15.0f), title, HorizontalAlignment.Left, rect.Size.X - 16.0f, 10, DialLabel);
        c.DrawString(_font, new Vector2(rect.Position.X + 8.0f, rect.Position.Y + 36.0f), value, HorizontalAlignment.Left, rect.Size.X - 16.0f, 14, DialValue);
    }

    private void DrawClickableDialBox(Control c, Rect2 rect, Color bg, Color border, string title, string value, BombsightUiCommand command)
    {
        int idx = _hitTable.AddButton(rect.Position.X, rect.Position.Y, rect.Size.X, rect.Size.Y, command);
        bool hovered = idx >= 0 && idx == _hoveredControl;
        bool pressed = idx >= 0 && idx == _pressedControl;
        Color fill = pressed ? ActiveBg : (hovered ? HoverBg : bg);
        Color rim = hovered ? HoverRim : border;
        c.DrawRect(rect, fill, filled: true);
        c.DrawRect(rect, rim, filled: false, width: hovered ? 2.0f : 1.3f);
        c.DrawString(_font, new Vector2(rect.Position.X + 8.0f, rect.Position.Y + 15.0f), title, HorizontalAlignment.Left, rect.Size.X - 16.0f, 10, hovered ? HoverRim : DialLabel);
        c.DrawString(_font, new Vector2(rect.Position.X + 8.0f, rect.Position.Y + 36.0f), value, HorizontalAlignment.Left, rect.Size.X - 16.0f, 14, DialValue);
    }

    private void DrawStepperDialBox(
        Control c, Rect2 rect, Color bg, Color border, string title, string value,
        BombsightUiCommand decCmd, BombsightUiCommand incCmd, BombsightUiCommand resetCmd = BombsightUiCommand.None)
    {
        int idx = _hitTable.AddStepper(rect.Position.X, rect.Position.Y, rect.Size.X, rect.Size.Y, decCmd, incCmd, resetCmd);
        bool hovered = idx >= 0 && idx == _hoveredControl;
        bool pressed = idx >= 0 && idx == _pressedControl;
        Color fill = pressed ? ActiveBg : (hovered ? HoverBg : bg);
        Color rim = hovered ? HoverRim : border;
        c.DrawRect(rect, fill, filled: true);
        c.DrawRect(rect, rim, filled: false, width: hovered ? 2.0f : 1.3f);
        c.DrawString(_font, new Vector2(rect.Position.X + 8.0f, rect.Position.Y + 15.0f), title, HorizontalAlignment.Left, rect.Size.X - 42.0f, 10, hovered ? HoverRim : DialLabel);
        Color hintCol = hovered ? HoverRim : new Color(DialLabel.R, DialLabel.G, DialLabel.B, 0.55f);
        c.DrawString(_font, new Vector2(rect.Position.X + 8.0f, rect.Position.Y + 15.0f), "- / +", HorizontalAlignment.Right, rect.Size.X - 14.0f, 10, hintCol);
        c.DrawString(_font, new Vector2(rect.Position.X + 8.0f, rect.Position.Y + 36.0f), value, HorizontalAlignment.Left, rect.Size.X - 16.0f, 14, DialValue);
    }

    private void DrawClickableLampBox(Control c, Rect2 rect, Color lampColor, string title, string value, BombsightUiCommand command)
    {
        int idx = _hitTable.AddButton(rect.Position.X, rect.Position.Y, rect.Size.X, rect.Size.Y, command);
        bool hovered = idx >= 0 && idx == _hoveredControl;
        bool pressed = idx >= 0 && idx == _pressedControl;
        c.DrawRect(rect, pressed ? ActiveBg : (hovered ? HoverBg : DialBg), filled: true);
        c.DrawRect(rect, hovered ? HoverRim : BezelRim, filled: false, width: hovered ? 2.0f : 1.3f);
        Vector2 lampCenter = new(rect.Position.X + 16.0f, rect.Position.Y + rect.Size.Y * 0.5f);
        c.DrawCircle(lampCenter, 6.5f, lampColor);
        c.DrawArc(lampCenter, 7.0f, 0.0f, Mathf.Tau, 16, hovered ? HoverRim : BezelRim, 1.0f, true);
        c.DrawString(_font, new Vector2(rect.Position.X + 30.0f, rect.Position.Y + 14.0f), title, HorizontalAlignment.Left, rect.Size.X - 36.0f, 10, hovered ? HoverRim : DialLabel);
        c.DrawString(_font, new Vector2(rect.Position.X + 30.0f, rect.Position.Y + 30.0f), value, HorizontalAlignment.Left, rect.Size.X - 36.0f, 11, DialValue);
    }

    private void DrawClickableBadge(Control c, Vector2 center, string text, Color fg, Color bg, Color border, BombsightUiCommand command)
    {
        if (string.IsNullOrEmpty(text))
        {
            return;
        }

        Vector2 txtSize = _font.GetStringSize(text, HorizontalAlignment.Left, -1.0f, 12);
        var rect = new Rect2(center.X - txtSize.X * 0.5f - 10.0f, center.Y - 11.0f, txtSize.X + 20.0f, 22.0f);
        int idx = _hitTable.AddButton(rect.Position.X, rect.Position.Y, rect.Size.X, rect.Size.Y, command);
        bool hovered = idx >= 0 && idx == _hoveredControl;
        bool pressed = idx >= 0 && idx == _pressedControl;
        c.DrawRect(rect, pressed ? ActiveBg : (hovered ? HoverBg : bg), filled: true);
        c.DrawRect(rect, hovered ? HoverRim : border, filled: false, width: hovered ? 1.8f : 1.2f);
        c.DrawString(_font, new Vector2(rect.Position.X + 10.0f, rect.Position.Y + 15.0f), text, HorizontalAlignment.Left, -1.0f, 12, fg);
    }

    private void DrawTargetLockMarker(Control c, Vector2 center, float halfW, float halfH, bool isCircular)
    {
        if (!_state.HasTarget || !_state.TargetOnScreen)
        {
            return;
        }

        Vector2 pt = new(_state.TargetScreenX, _state.TargetScreenY);
        bool inside = isCircular
            ? pt.DistanceSquaredTo(center) <= halfW * halfW
            : Mathf.Abs(pt.X - center.X) <= halfW && Mathf.Abs(pt.Y - center.Y) <= halfH;
        if (!inside)
        {
            return;
        }

        Color col = _state.Solution.AutoReleaseReady ? LampGreen : ReticleAmber;
        c.DrawArc(pt, 10.0f, 0.0f, Mathf.Tau, 24, col, 1.4f, true);
        c.DrawLine(pt + new Vector2(-15.0f, 0.0f), pt + new Vector2(-6.0f, 0.0f), col, 1.4f, true);
        c.DrawLine(pt + new Vector2(6.0f, 0.0f), pt + new Vector2(15.0f, 0.0f), col, 1.4f, true);
        c.DrawLine(pt + new Vector2(0.0f, -15.0f), pt + new Vector2(0.0f, -6.0f), col, 1.4f, true);
        c.DrawLine(pt + new Vector2(0.0f, 6.0f), pt + new Vector2(0.0f, 15.0f), col, 1.4f, true);
        c.DrawString(_font, pt + new Vector2(14.0f, 4.0f), _txtTargetLocked, HorizontalAlignment.Left, -1.0f, 10, col);
    }

    private void DrawBottomControlBar(Control c, Vector2 size, bool includeDiveBrakes)
    {
        bool hasBay = _state.BayOpenFraction >= 0.0;
        const float btnH = 26.0f;
        const float gap = 6.0f;
        float y = size.Y - btnH - 10.0f;

        float wBay = hasBay ? 94.0f : 0.0f;
        float wBrake = includeDiveBrakes ? 88.0f : 0.0f;
        const float wMode = 84.0f;
        const float wGroup = 64.0f;
        const float wFuze = 92.0f;
        const float wStick = 86.0f;
        const float wAp = 72.0f;
        const float wAuto = 82.0f;
        const float wDrop = 74.0f;
        const float wReset = 62.0f;
        const float wExit = 56.0f;

        float totalW = wMode + wGroup + wFuze + wStick + wAp + wAuto + wDrop + wReset + wExit + gap * 8.0f;
        if (hasBay)
        {
            totalW += wBay + gap;
        }
        if (includeDiveBrakes)
        {
            totalW += wBrake + gap;
        }

        float x = (size.X - totalW) * 0.5f;
        if (hasBay)
        {
            Color bayBg = _state.BayReady && _state.BayOpenFraction >= 0.90 ? ActivePillBg : DialBg;
            Color bayRim = !_state.BayReady ? LampAmber : BezelRim;
            DrawBarButton(c, new Rect2(x, y, wBay, btnH), bayBg, bayRim, _txtBayShort, DialValue, BombsightUiCommand.ToggleBombBay);
            x += wBay + gap;
        }
        if (includeDiveBrakes)
        {
            DrawBarButton(c, new Rect2(x, y, wBrake, btnH), _state.DiveBrakesDeployed ? ActivePillBg : DialBg, BezelRim,
                _state.DiveBrakesDeployed ? "BRAKE: ON" : "BRAKE: OFF", DialValue, BombsightUiCommand.ToggleDiveBrakes);
            x += wBrake + gap;
        }

        DrawBarButton(c, new Rect2(x, y, wMode, btnH), DialBg, BezelRim, _txtMode, DialValue, BombsightUiCommand.CycleReleaseMode);
        x += wMode + gap;
        DrawBarButton(c, new Rect2(x, y, wGroup, btnH), DialBg, BezelRim, _txtGroup, DialValue, BombsightUiCommand.CycleStationGroup);
        x += wGroup + gap;
        DrawBarButton(c, new Rect2(x, y, wFuze, btnH), DialBg, BezelRim, _txtFuze, DialValue, BombsightUiCommand.CycleFuzeMode);
        x += wFuze + gap;
        DrawBarStepper(c, new Rect2(x, y, wStick, btnH), DialBg, BezelRim, _txtInterval,
            BombsightUiCommand.TrainIntervalDecrease, BombsightUiCommand.TrainIntervalIncrease);
        x += wStick + gap;
        DrawBarButton(c, new Rect2(x, y, wAp, btnH), _state.AutopilotEngaged ? ActivePillBg : DialBg, BezelRim, _txtApBadge, DialValue, BombsightUiCommand.ToggleAutopilot);
        x += wAp + gap;
        Color autoBg = _state.AutoReleaseArmed ? ActivePillBg : DialBg;
        Color autoRim = _state.AutoReleaseArmed ? (_state.Solution.AutoReleaseReady ? LampGreen : LampAmber) : BezelRim;
        DrawBarButton(c, new Rect2(x, y, wAuto, btnH), autoBg, autoRim, _state.AutoReleaseArmed ? "AUTO: ON" : "AUTO: OFF", DialValue, BombsightUiCommand.ToggleAutoRelease);
        x += wAuto + gap;
        bool dropReady = _state.RemainingBombs > 0 && _state.BayReady;
        DrawBarButton(c, new Rect2(x, y, wDrop, btnH), dropReady ? DropBtnReadyBg : DropBtnBg, dropReady ? LampAmber : BezelRim,
            _txtBtnDrop, dropReady ? DialValue : DialLabel, BombsightUiCommand.ReleaseBomb);
        x += wDrop + gap;
        DrawBarButton(c, new Rect2(x, y, wReset, btnH), DialBg, BezelRim, _txtBtnReset, DialLabel, BombsightUiCommand.ResetSight);
        x += wReset + gap;
        DrawBarButton(c, new Rect2(x, y, wExit, btnH), DialBg, BezelBrass, _txtBtnExit, DialValue, BombsightUiCommand.CloseSight);
    }

    private void DrawBarButton(Control c, Rect2 rect, Color bg, Color border, string text, Color fg, BombsightUiCommand command)
    {
        int idx = _hitTable.AddButton(rect.Position.X, rect.Position.Y, rect.Size.X, rect.Size.Y, command);
        bool hovered = idx >= 0 && idx == _hoveredControl;
        bool pressed = idx >= 0 && idx == _pressedControl;
        c.DrawRect(rect, pressed ? ActiveBg : (hovered ? HoverBg : bg), filled: true);
        c.DrawRect(rect, hovered ? HoverRim : border, filled: false, width: hovered ? 1.8f : 1.1f);
        c.DrawString(_font, new Vector2(rect.Position.X + 4.0f, rect.Position.Y + 17.0f), text, HorizontalAlignment.Center, rect.Size.X - 8.0f, 11, fg);
    }

    private void DrawBarStepper(Control c, Rect2 rect, Color bg, Color border, string value, BombsightUiCommand decCmd, BombsightUiCommand incCmd)
    {
        int idx = _hitTable.AddStepper(rect.Position.X, rect.Position.Y, rect.Size.X, rect.Size.Y, decCmd, incCmd);
        bool hovered = idx >= 0 && idx == _hoveredControl;
        bool pressed = idx >= 0 && idx == _pressedControl;
        c.DrawRect(rect, pressed ? ActiveBg : (hovered ? HoverBg : bg), filled: true);
        c.DrawRect(rect, hovered ? HoverRim : border, filled: false, width: hovered ? 1.8f : 1.1f);
        Color hintCol = hovered ? HoverRim : DialLabel;
        c.DrawString(_font, new Vector2(rect.Position.X + 5.0f, rect.Position.Y + 17.0f), "-", HorizontalAlignment.Left, 12.0f, 12, hintCol);
        c.DrawString(_font, new Vector2(rect.Position.X + 14.0f, rect.Position.Y + 17.0f), value, HorizontalAlignment.Center, rect.Size.X - 28.0f, 11, DialValue);
        c.DrawString(_font, new Vector2(rect.End.X - 16.0f, rect.Position.Y + 17.0f), "+", HorizontalAlignment.Right, 12.0f, 12, hintCol);
    }

    private void DrawLampBox(Control c, Rect2 rect, Color lampColor, string title, string value)
    {
        c.DrawRect(rect, DialBg, filled: true);
        c.DrawRect(rect, BezelRim, filled: false, width: 1.3f);
        Vector2 lampCenter = new(rect.Position.X + 16.0f, rect.Position.Y + rect.Size.Y * 0.5f);
        c.DrawCircle(lampCenter, 6.5f, lampColor);
        c.DrawArc(lampCenter, 7.0f, 0.0f, Mathf.Tau, 16, BezelRim, 1.0f, true);
        c.DrawString(_font, new Vector2(rect.Position.X + 30.0f, rect.Position.Y + 14.0f), title, HorizontalAlignment.Left, rect.Size.X - 36.0f, 10, DialLabel);
        c.DrawString(_font, new Vector2(rect.Position.X + 30.0f, rect.Position.Y + 30.0f), value, HorizontalAlignment.Left, rect.Size.X - 36.0f, 11, DialValue);
    }

    private void DrawCenteredBadge(Control c, Vector2 center, string text, Color fg, Color bg, Color border)
    {
        if (string.IsNullOrEmpty(text))
        {
            return;
        }

        Vector2 txtSize = _font.GetStringSize(text, HorizontalAlignment.Left, -1.0f, 12);
        var rect = new Rect2(center.X - txtSize.X * 0.5f - 10.0f, center.Y - 11.0f, txtSize.X + 20.0f, 22.0f);
        c.DrawRect(rect, bg, filled: true);
        c.DrawRect(rect, border, filled: false, width: 1.2f);
        c.DrawString(_font, new Vector2(rect.Position.X + 10.0f, rect.Position.Y + 15.0f), text, HorizontalAlignment.Left, -1.0f, 12, fg);
    }

    private void DrawStatusLampsAndNotes(Control c, Vector2 center, float radius, float inFrameY)
    {
        float y = inFrameY;
        if (!_state.Solution.Valid)
        {
            DrawCenteredBadge(c, new Vector2(center.X, y), _txtSolInvalid, LampAmber, DialBg, LampAmber);
            y -= 26.0f;
        }

        if (!_state.BayReady && _state.StationGroup != StationGroupFilter.ExternalRacks)
        {
            DrawClickableBadge(c, new Vector2(center.X, y), _txtBayInterlock, LampAmber, DialBg, LampAmber, BombsightUiCommand.ToggleBombBay);
            y -= 26.0f;
        }

        if (!_state.HasInteriorCutout)
        {
            DrawCenteredBadge(c, new Vector2(center.X, center.Y + radius - 12.0f), _txtOpaqueChinNote, DialLabel, DialBg, BezelRim);
        }
    }

    private void DrawDiveBrakeIcon(Control c, Vector2 pos, float fraction, bool deployed)
    {
        Color col = deployed ? LampAmber : DialLabel;
        float spread = Mathf.Clamp(fraction, 0.0f, 1.0f) * 8.0f;
        // Stylized Ju 88 slatted underwing dive brake bars.
        c.DrawLine(pos + new Vector2(-18.0f, 0.0f), pos + new Vector2(18.0f, 0.0f), col, 2.0f, true);
        for (int i = -12; i <= 12; i += 6)
        {
            c.DrawLine(pos + new Vector2(i, -2.0f), pos + new Vector2(i, -4.0f - spread), col, 1.6f, true);
            c.DrawLine(pos + new Vector2(i, 2.0f), pos + new Vector2(i, 4.0f + spread), col, 1.6f, true);
        }
    }

    private void DrawPointerTriangle(Control c, Vector2 p0, Vector2 p1, Vector2 p2, Color color)
    {
        _tri[0] = p0;
        _tri[1] = p1;
        _tri[2] = p2;
        c.DrawColoredPolygon(_tri, color);
    }

    private static void DrawDashedLine(Control c, Vector2 from, Vector2 to, Color color, float width, float dashLen, float gapLen)
    {
        Vector2 delta = to - from;
        float total = delta.Length();
        if (total < 1.0f)
        {
            return;
        }

        Vector2 dir = delta / total;
        float step = dashLen + gapLen;
        for (float d = 0.0f; d < total; d += step)
        {
            float end = Mathf.Min(d + dashLen, total);
            c.DrawLine(from + dir * d, from + dir * end, color, width, true);
        }
    }

    private float ComputeIndexShift(float halfSpan, double minDeg, double maxDeg)
    {
        double dropDeg = System.Math.Clamp(_state.Solution.DropAngleRad * RadToDeg, minDeg, maxDeg);
        double sightDeg = System.Math.Clamp(_state.Solution.CurrentSightAngleRad * RadToDeg, minDeg, maxDeg);
        return (float)((sightDeg - dropDeg) / System.Math.Max(1.0, maxDeg - minDeg)) * halfSpan;
    }
}
