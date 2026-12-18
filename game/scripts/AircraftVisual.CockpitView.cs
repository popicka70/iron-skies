using System;
using System.Collections.Generic;
using System.Diagnostics;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.Game.World;

namespace IronSkies.Game;

public sealed partial class AircraftVisual : Node3D
{
    /// <summary>
    /// Pre-loads the hero or fighter 3D cockpit during spawn/loading while keeping it
    /// hidden, so activating cockpit view on the first frame is a cheap visibility toggle
    /// instead of a mid-flight GLB load and JIT spike (spec 0042).
    /// </summary>
    public void PrewarmCockpit(bool useHeroCockpit = true)
    {
        _isPlayerAircraft = true;
        if (!useHeroCockpit
            || _fallbackPlane is not null
            || _fallbackBomber is not null
            || _heroCockpitTried)
        {
            return;
        }

        EnsureHeroCockpitLoaded(useHeroCockpit);
        if (_heroCockpit is not null)
        {
            _heroCockpit.Root.Visible = false;
            if (_heroCockpit is IShowcaseHeroCockpit showcaseCockpit)
            {
                showcaseCockpit.SetActive(false);
            }
            else
            {
                _heroCockpit.Root.Position = Vector3.Zero;
            }
        }
        if (_fighterCockpit is not null)
        {
            _fighterCockpit.Root.Visible = false;
            _fighterCockpit.Root.Position = Vector3.Zero;
        }
    }

    private void EnsureHeroCockpitLoaded(bool useHeroCockpit)
    {
        if (!useHeroCockpit || _heroCockpitTried)
        {
            return;
        }

        _heroCockpitTried = true;
        if (_aircraftId == "spitfire-mk9")
        {
            _heroCockpit = SpitfireCockpit.Load(
                this, "res://assets/aircraft/spitfire-mk9/model/spitfire-mk9_cockpit.glb");
        }
        else if (_aircraftId == "tempest-v")
        {
            _heroCockpit = TempestCockpit.Load(
                this, "res://assets/aircraft/tempest-v/model/tempest-v_cockpit.glb");
        }
        else if (_aircraftId == "spitfire-mk14")
        {
            _heroCockpit = SpitfireMk14Cockpit.Load(
                this, "res://assets/aircraft/spitfire-mk14/model/spitfire-mk14_cockpit.glb");
        }
        else if (_aircraftId is "bf109-g6" or "bf109-k4" or "fw190-a8" or "fw190-d9"
                 or "p51d-25" or "p47d-25" or "typhoon-1b" or "me262-a1a" or "p38j" or "mosquito-fb6" or "bf110-g4" or "ar234-b2" or "a20g" or "ju88-a4" or "b25j" or "b26b" or "he111-h16" or "c47" or "b17g" or "b24j" or "lancaster-b1" or "halifax-b3" or "ju52-3m")
        {
            _fighterCockpit = FighterCockpit.Load(this, _aircraftId);
        }
    }

    public void SetCockpitView(bool active, bool useHeroCockpit = true)
    {
        _isPlayerAircraft = true;
        if (_cockpitView == active)
        {
            return;
        }

        _cockpitView = active;
        if (active && _bombBayCutawayActive)
        {
            ApplyBombBayCutaways(false);
            _bombBayCutawayActive = false;
            if (_bombBayVisual is not null)
            {
                _bombBayVisual.Visible = false;
            }
        }
        if (_useShowcasePropBlur)
        {
            foreach (ShaderMaterial mat in _propBlurMaterials)
            {
                mat.SetShaderParameter(PropBlurCockpitView, active ? 1.0f : 0.0f);
            }
        }
        if (_fallbackPlane is not null)
        {
            _fallbackPlane.SetCockpitView(active);
            return;
        }
        if (_fallbackBomber is not null)
        {
            return;
        }

        if (_fuselageCentre is not null)
        {
            _fuselageCentre.Visible = !active;
        }
        if (_canopy is not null)
        {
            _canopy.Visible = !active || _aircraftId == "mosquito-fb6";
        }
        if (_useShowcaseExterior && _spitfireExteriorRigs.Count > 0 && _spitfireExteriorRigs[0].CanopyHood is { } lod0Hood)
        {
            lod0Hood.Visible = !active;
        }
        if (active && useHeroCockpit)
        {
            EnsureHeroCockpitLoaded(useHeroCockpit);
        }
        if (_heroCockpit is not null)
        {
            bool heroVisible = active && useHeroCockpit;
            _heroCockpit.Root.Visible = heroVisible;
            if (_heroCockpit is IShowcaseHeroCockpit showcaseCockpit)
            {
                showcaseCockpit.SetActive(heroVisible);
            }
            else if (!heroVisible)
            {
                _heroCockpit.Root.Position = Vector3.Zero;
            }
        }
        if (_fighterCockpit is not null)
        {
            bool fighterVisible = active && useHeroCockpit;
            _fighterCockpit.Root.Visible = fighterVisible;
            if (!fighterVisible)
            {
                _fighterCockpit.Root.Position = Vector3.Zero;
            }
        }
        if (_aircraftId == "p38j")
        {
            foreach (Node3D fitting in _lightningCanopyFittings)
            {
                fitting.Visible = !HasActiveHeroCockpit;
            }
        }
        if (_aircraftId == "ar234-b2")
        {
            foreach (Node3D fitting in _ar234NoseFittings)
            {
                fitting.Visible = !HasActiveHeroCockpit;
            }
        }
        if (_aircraftId == "he111-h16")
        {
            bool heroHe111 = HasActiveHeroCockpit;
            foreach (Node3D fitting in _he111HiddenFittings)
            {
                fitting.Visible = !heroHe111;
            }
            SetHe111Cutaways(heroHe111);
        }
        if (_aircraftId == "c47")
        {
            bool heroC47 = HasActiveHeroCockpit;
            foreach (Node3D fitting in _c47HiddenFittings)
            {
                fitting.Visible = !heroC47;
            }
            SetC47Cutaways(heroC47);
        }
        if (_aircraftId == "b17g")
        {
            bool heroB17g = HasActiveHeroCockpit;
            foreach (Node3D fitting in _b17gHiddenFittings)
            {
                fitting.Visible = !heroB17g;
            }
            SetB17gCutaways(heroB17g);
        }
        if (_aircraftId == "b24j")
        {
            bool heroB24j = HasActiveHeroCockpit;
            foreach (Node3D fitting in _b24jHiddenFittings)
            {
                fitting.Visible = !heroB24j;
            }
            SetB24jCutaways(heroB24j);
        }
        if (_aircraftId == "lancaster-b1")
        {
            bool heroLancaster = HasActiveHeroCockpit;
            foreach (Node3D fitting in _lancasterHiddenFittings)
            {
                fitting.Visible = !heroLancaster;
            }
            SetLancasterCutaways(heroLancaster);
        }
        if (_aircraftId == "halifax-b3")
        {
            bool heroHalifax = HasActiveHeroCockpit;
            foreach (Node3D fitting in _halifaxHiddenFittings)
            {
                fitting.Visible = !heroHalifax;
            }
            SetHalifaxCutaways(heroHalifax);
        }
        if (_aircraftId == "ju52-3m")
        {
            bool heroJu52 = HasActiveHeroCockpit;
            foreach (Node3D fitting in _ju52HiddenFittings)
            {
                fitting.Visible = !heroJu52;
            }
            SetJu52Cutaways(heroJu52);
        }
        if (_aircraftId is "p38j" or "mosquito-fb6" or "bf110-g4" or "ar234-b2" or "a20g" or "ju88-a4" or "b25j" or "b26b" or "he111-h16" or "c47")
        {
            bool hero = HasActiveHeroCockpit;
            if (_aircraftId == "mosquito-fb6" && _canopy is not null)
            {
                _canopy.Visible = !hero;
            }
            SetTwinCockpitSkin(hero);
        }
        if (_legacyCanopyFrame is not null)
        {
            _legacyCanopyFrame.Visible = !HasActiveHeroCockpit;
        }
        if (_cockpitInterior is not null)
        {
            _cockpitInterior.Visible = active && !HasActiveHeroCockpit;
        }
        if (_damageDecals is not null)
        {
            _damageDecals.Visible = !active;
        }
        _spitfireCombatFx?.SetCockpitView(active);
        if (_pilotLod0 is not null)
        {
            _pilotLod0.Visible = !active;
        }
        if (_pilotLod1 is not null)
        {
            _pilotLod1.Visible = !active;
        }
        foreach (Node3D lod in _lods)
        {
            lod.Visible = !active;
        }
        if (_imposter is not null)
        {
            _imposter.Visible = !active && !_visibilityFxActive;
        }
    }

    private void SetTwinCockpitSkin(bool active)
    {
        if (_twinSkin is null || _twinSkin.Mesh is not Mesh source)
        {
            if (active)
            {
                GD.PushError($"[cockpit] {_aircraftId} exterior is missing the cutaway skin mesh.");
            }
            return;
        }
        if (active && _twinCockpitSkin is null)
        {
            _twinExteriorSkin = source;
            var cutaway = new ArrayMesh();
            // Only open the roof inside the hero liner. Chase, other players,
            // and legacy views use the original mesh.
            Aabb roof = _aircraftId == "p38j"
                ? new(new(-0.39f, 0.14f, -0.75f), new(0.78f, 0.61f, 1.30f))
                : new(new(-0.46f, -0.27f, -1.69f), new(0.92f, 1.13f, 1.38f));
            for (int surface = 0; surface < source.GetSurfaceCount(); surface++)
            {
                var arrays = source.SurfaceGetArrays(surface);
                var vertices = arrays[(int)Mesh.ArrayType.Vertex].AsVector3Array();
                var indices = arrays[(int)Mesh.ArrayType.Index].AsInt32Array();
                var retained = new List<int>(indices.Length);
                string matName = source.SurfaceGetMaterial(surface)?.ResourceName.ToString() ?? string.Empty;
                for (int i = 0; i < indices.Length; i += 3)
                {
                    Vector3 a = vertices[indices[i]];
                    Vector3 b = vertices[indices[i + 1]];
                    Vector3 c = vertices[indices[i + 2]];
                    Vector3 mid = (a + b + c) / 3.0f;
                    // Do not drop long wing-root polygons that only cross the aperture.
                    float span = Mathf.Max(Mathf.Abs(a.X), Mathf.Max(Mathf.Abs(b.X), Mathf.Abs(c.X)));
                    if (_aircraftId == "bf110-g4")
                    {
                        bool dropBf110 = false;
                        if (matName.Equals("glass", StringComparison.OrdinalIgnoreCase))
                        {
                            dropBf110 = mid.Z >= -2.16f && mid.Z <= -0.42f;
                        }
                        else if (matName.Equals("frame", StringComparison.OrdinalIgnoreCase))
                        {
                            dropBf110 = mid.Z >= -2.14f && mid.Z <= -0.43f;
                        }
                        else if (matName.Equals("airframe", StringComparison.OrdinalIgnoreCase))
                        {
                            // Cut only the top crown strictly inside the canopy sill (Y > 0.66, span < 0.305)
                            // and the internal wing carry-through box aft of the instrument panel (Z >= -1.62, Y < 0.58),
                            // leaving the entire exterior fuselage shoulder 100% smooth and unbroken.
                            bool roofCut = mid.Z >= -1.78f && mid.Z <= -0.45f && mid.Y > 0.66f && span < 0.305f;
                            bool wingCut = mid.Z >= -1.62f && mid.Z <= -0.45f
                                && mid.Y > -0.05f && mid.Y < 0.58f && Mathf.Abs(mid.X) < 0.33f && span < 0.49f;
                            dropBf110 = roofCut || wingCut;
                        }
                        if (dropBf110)
                        {
                            continue;
                        }
                    }
                    else if (_aircraftId == "a20g")
                    {
                        bool dropA20g = false;
                        if (matName.Equals("glass", StringComparison.OrdinalIgnoreCase))
                        {
                            dropA20g = mid.Z <= -0.78f;
                        }
                        else if (matName.Equals("frame", StringComparison.OrdinalIgnoreCase))
                        {
                            dropA20g = mid.Z <= -0.78f;
                        }
                        else if (matName.Equals("airframe", StringComparison.OrdinalIgnoreCase))
                        {
                            // ExteriorStatic has a +0.2104 m world-Y shift (COG_Z_SHIFT), so mesh-local
                            // mid.Y = worldY - 0.2104. Cut only the upper fuselage crown strictly inside
                            // the A-20G pilot canopy sill (local mid.Y in (0.695, 0.850) -> world Y ~0.91..1.06,
                            // span < 0.365), leaving the entire exterior Olive Drab fuselage shoulder and
                            // aft Martin 250CE dorsal turret (local Y >= 1.00) 100% smooth and unbroken.
                            dropA20g = mid.Z >= -2.18f && mid.Z <= -1.03f
                                && mid.Y > 0.695f && mid.Y < 0.850f && span < 0.365f;
                        }
                        if (dropA20g)
                        {
                            continue;
                        }
                    }
                    else if (_aircraftId == "ju88-a4")
                    {
                        bool dropJu88 = false;
                        // Godot Z = -Blender Y, Godot Y = Blender Z.
                        // Cut only the stepped Kanzel greenhouse glazing/framing over the hero crew compartment
                        // (Blender Y in [1.16, 3.52]), keeping the beetle-eye NoseGlazing/NoseFrame, BolaGlass,
                        // rear dorsal gunner greenhouse (Blender Y < 1.16), and exterior fuselage shoulders 100% intact.
                        float noseCutoffY = mid.Z < -3.20f
                            ? 1.23f + Mathf.Max(0.0f, 3.50f + mid.Z) * 0.45f
                            : 1.18f;
                        if (matName.Equals("glass", StringComparison.OrdinalIgnoreCase))
                        {
                            dropJu88 = mid.Z >= -3.52f && mid.Z <= -1.16f && mid.Y > noseCutoffY;
                        }
                        else if (matName.Equals("dark", StringComparison.OrdinalIgnoreCase))
                        {
                            dropJu88 = mid.Z >= -3.52f && mid.Z <= -1.16f && span < 0.72f
                                && mid.Y > noseCutoffY - 0.02f;
                        }
                        else if (matName.Equals("airframe", StringComparison.OrdinalIgnoreCase))
                        {
                            // Cut only the top fuselage crown strictly inside the Kanzel sill (mid.Y > 1.33, span < 0.49)
                            // and the flat forward fuselage cap at Blender Y = 3.26 (Godot Z ~ -3.26) so the bombardier
                            // nose opens cleanly into the glazed beetle-eye nose while exterior shoulders stay 100% smooth.
                            float minY = Mathf.Min(a.Y, Mathf.Min(b.Y, c.Y));
                            bool roofCut = mid.Z >= -3.28f && mid.Z <= -1.17f && minY > 1.305f && span < 0.52f;
                            float minZ = Mathf.Min(a.Z, Mathf.Min(b.Z, c.Z));
                            float maxZ = Mathf.Max(a.Z, Mathf.Max(b.Z, c.Z));
                            bool noseCapCut = minZ >= -3.275f && maxZ <= -3.245f && mid.Y > 0.80f && span < 0.56f;
                            dropJu88 = roofCut || noseCapCut;
                        }
                        if (dropJu88)
                        {
                            continue;
                        }
                    }
                    else if (_aircraftId == "b25j")
                    {
                        bool dropB25j = false;
                        // Godot Z = -Blender Y, Godot Y = Blender Z.
                        // Cut only the flight-deck windscreen/canopy glazing, exterior frames,
                        // roof CockpitWindow dark boxes, and quad-aligned upper fuselage shell
                        // above the razor-straight sill meridian (Blender Y in [2.128, 3.513]),
                        // leaving the glazed bombardier nose, dorsal turret, and exterior fuselage
                        // shoulders 100% smooth and unbroken.
                        if (matName.Equals("glass", StringComparison.OrdinalIgnoreCase))
                        {
                            dropB25j = mid.Z >= -3.62f && mid.Z <= -2.00f && mid.Y > 0.72f;
                        }
                        else if (matName.Equals("frame", StringComparison.OrdinalIgnoreCase))
                        {
                            dropB25j = mid.Z >= -3.62f && mid.Z <= -1.99f && mid.Y > 0.72f;
                        }
                        else if (matName.Equals("dark", StringComparison.OrdinalIgnoreCase))
                        {
                            dropB25j = mid.Z >= -3.15f && mid.Z <= -2.02f && mid.Y > 1.45f && span < 0.05f;
                        }
                        else if (matName.Equals("airframe", StringComparison.OrdinalIgnoreCase))
                        {
                            float minZ = Mathf.Min(a.Z, Mathf.Min(b.Z, c.Z));
                            float maxZ = Mathf.Max(a.Z, Mathf.Max(b.Z, c.Z));
                            bool aboveSill = a.Y >= B25jCockpitSillY(a.Z) - 0.015f
                                && b.Y >= B25jCockpitSillY(b.Z) - 0.015f
                                && c.Y >= B25jCockpitSillY(c.Z) - 0.015f;
                            dropB25j = minZ >= -3.520f && maxZ <= -2.120f && aboveSill;
                        }
                        if (dropB25j)
                        {
                            continue;
                        }
                    }
                    else if (_aircraftId == "b26b")
                    {
                        bool dropB26b = false;
                        // Godot Z = -Blender Y, Godot Y = Blender Z.
                        // Cut only the flight-deck bulbous greenhouse glazing, exterior canopy/windscreen
                        // frames, painted CockpitWindow side boxes, and quad-aligned upper fuselage crown
                        // above the razor-straight meridian j=19/23 (Blender Y in [1.436, 2.310]),
                        // leaving the bombardier nose glazing, package guns, nacelles, and exterior
                        // Olive Drab fuselage shoulders 100% smooth and unbroken.
                        if (matName.Equals("glass", StringComparison.OrdinalIgnoreCase))
                        {
                            dropB26b = mid.Z >= -2.90f && mid.Z <= -1.30f && mid.Y > 0.90f;
                        }
                        else if (matName.Equals("frame", StringComparison.OrdinalIgnoreCase))
                        {
                            dropB26b = mid.Z >= -2.90f && mid.Z <= -1.30f && mid.Y > 0.90f;
                        }
                        else if (matName.Equals("dark", StringComparison.OrdinalIgnoreCase))
                        {
                            dropB26b = mid.Z >= -2.45f && mid.Z <= -1.20f && mid.Y > 0.65f && span < 1.05f;
                        }
                        else if (matName.Equals("airframe", StringComparison.OrdinalIgnoreCase))
                        {
                            float minZ = Mathf.Min(a.Z, Mathf.Min(b.Z, c.Z));
                            float maxZ = Mathf.Max(a.Z, Mathf.Max(b.Z, c.Z));
                            bool aboveSill = a.Y >= B26bCockpitSillY(a.Z) - 0.015f
                                && b.Y >= B26bCockpitSillY(b.Z) - 0.015f
                                && c.Y >= B26bCockpitSillY(c.Z) - 0.015f;
                            dropB26b = minZ >= -2.315f && maxZ <= -1.430f && aboveSill;
                        }
                        if (dropB26b)
                        {
                            continue;
                        }
                    }
                    else if (_aircraftId == "ar234-b2")
                    {
                        // Cut whole loft quads above the lower glazing sill meridian (Godot Z in
                        // [-4.94, -2.67]) using quad-invariant minY/minZ/maxZ bounds so the sill
                        // and aft bow cutaway seams stay razor-straight with zero sawtooth triangles.
                        float minZ = Mathf.Min(a.Z, Mathf.Min(b.Z, c.Z));
                        float maxZ = Mathf.Max(a.Z, Mathf.Max(b.Z, c.Z));
                        float minY = Mathf.Min(a.Y, Mathf.Min(b.Y, c.Y));
                        if (minZ >= -4.94f && maxZ <= -2.67f
                            && minY > Ar234NoseSillY(0.5f * (minZ + maxZ)) - 0.045f)
                        {
                            continue;
                        }
                    }
                    else if (_aircraftId == "he111-h16")
                    {
                        // ExteriorSkin already ships with a razor-clean upper flight-deck opening.
                        // Drop only the internal wing carry-through box triangles crossing inside
                        // the flight-deck cabin (Blender Y in [0.65, 1.85], Z in [-0.92, -0.18],
                        // span < 0.985), leaving the exterior fuselage shoulders & wings 100% smooth.
                        float minZ = Mathf.Min(a.Z, Mathf.Min(b.Z, c.Z));
                        float maxZ = Mathf.Max(a.Z, Mathf.Max(b.Z, c.Z));
                        float minAbsX = Mathf.Min(Mathf.Abs(a.X), Mathf.Min(Mathf.Abs(b.X), Mathf.Abs(c.X)));
                        if (minZ >= -1.85f && maxZ <= -0.65f
                            && mid.Y > -0.92f && mid.Y < -0.18f
                            && span < 0.985f && minAbsX < 0.85f)
                        {
                            continue;
                        }
                    }
                    else if (_aircraftId == "c47")
                    {
                        // ExteriorSkin already ships with a flight-deck cutout for s in [1.56, 2.90]
                        // (Blender Y in [4.10, 5.44]). Drop only the single nose strip right under
                        // the stepped V-pane windshield base (Blender Y in [5.35, 5.53], Z >= 0.96)
                        // so the lower windshield view is completely clear while the exterior nose,
                        // CockpitRoofCap, fuselage shoulders, wings & cabin stay 100% intact.
                        float minZ = Mathf.Min(a.Z, Mathf.Min(b.Z, c.Z));
                        float maxZ = Mathf.Max(a.Z, Mathf.Max(b.Z, c.Z));
                        if (minZ >= -5.535f && maxZ <= -5.345f && mid.Y >= 0.96f && span < 0.62f)
                        {
                            continue;
                        }
                    }
                    else
                    {
                        // The sliced exterior has coplanar closing faces down its centre.
                        bool centreCap = _aircraftId == "mosquito-fb6" && span < 0.001f
                            && Mathf.Max(a.Z, Mathf.Max(b.Z, c.Z)) > -1.69f
                            && Mathf.Min(a.Z, Mathf.Min(b.Z, c.Z)) < -0.31f;
                        if (centreCap || (roof.HasPoint(mid) && span < 0.62f))
                        {
                            continue;
                        }
                    }
                    retained.Add(indices[i]);
                    retained.Add(indices[i + 1]);
                    retained.Add(indices[i + 2]);
                }
                if (retained.Count == 0)
                {
                    continue;
                }
                arrays[(int)Mesh.ArrayType.Index] = retained.ToArray();
                int outSurface = cutaway.GetSurfaceCount();
                cutaway.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);
                cutaway.SurfaceSetMaterial(outSurface, source.SurfaceGetMaterial(surface));
            }
            _twinCockpitSkin = cutaway;
        }
        if (_twinExteriorSkin is not null)
        {
            _twinSkin.Mesh = active ? _twinCockpitSkin : _twinExteriorSkin;
        }
    }

    /// <summary>Piecewise-linear lower glazing sill height (Godot Y) along the Ar 234 B-2 nose (Godot Z).</summary>
    private static float Ar234NoseSillY(float zGodot)
    {
        // Matches ExteriorGlass lower edge (Blender Y = -zGodot -> Z_sill):
        // (-2.63, -0.036), (-3.09, -0.035), (-3.55, -0.059), (-4.01, -0.044), (-4.47, -0.171), (-4.93, -0.348)
        float y = -zGodot;
        if (y <= 2.63f) return -0.036f;
        if (y <= 3.09f) return Mathf.Lerp(-0.036f, -0.035f, (y - 2.63f) / 0.46f);
        if (y <= 3.55f) return Mathf.Lerp(-0.035f, -0.059f, (y - 3.09f) / 0.46f);
        if (y <= 4.01f) return Mathf.Lerp(-0.059f, -0.044f, (y - 3.55f) / 0.46f);
        if (y <= 4.47f) return Mathf.Lerp(-0.044f, -0.171f, (y - 4.01f) / 0.46f);
        if (y <= 4.93f) return Mathf.Lerp(-0.171f, -0.348f, (y - 4.47f) / 0.46f);
        return -0.348f;
    }

    /// <summary>Piecewise-linear side-window and windscreen sill height (Godot Y) along the B-25J flight deck (Godot Z).</summary>
    private static float B25jCockpitSillY(float zGodot)
    {
        // Matches exact ExteriorStatic fuselage ring meridian [j=0/8] (Blender Y = -zGodot -> Z_sill):
        // (2.128..2.919, ~0.994..1.004), (3.117, 0.968), (3.315, 0.882), (3.513, 0.778)
        float y = -zGodot;
        if (y <= 2.919f) return 0.994f;
        if (y <= 3.117f) return Mathf.Lerp(0.994f, 0.968f, (y - 2.919f) / 0.198f);
        if (y <= 3.315f) return Mathf.Lerp(0.968f, 0.882f, (y - 3.117f) / 0.198f);
        if (y <= 3.513f) return Mathf.Lerp(0.882f, 0.778f, (y - 3.315f) / 0.198f);
        return 0.778f;
    }

    /// <summary>Piecewise-linear upper fuselage shoulder sill height (Godot Y) along the B-26B flight deck (Godot Z).</summary>
    private static float B26bCockpitSillY(float zGodot)
    {
        // Matches exact ExteriorStatic fuselage ring meridian [j=18/24] (Blender Y = -zGodot -> Z_sill, |X| ~ 0.823):
        // (1.436, 0.902), (1.654, 0.898), (1.873, 0.891), (2.091, 0.886), (2.310, 0.874)
        float y = -zGodot;
        if (y <= 1.436f) return 0.902f;
        if (y <= 1.654f) return Mathf.Lerp(0.902f, 0.898f, (y - 1.436f) / 0.218f);
        if (y <= 1.873f) return Mathf.Lerp(0.898f, 0.891f, (y - 1.654f) / 0.219f);
        if (y <= 2.091f) return Mathf.Lerp(0.891f, 0.886f, (y - 1.873f) / 0.218f);
        if (y <= 2.310f) return Mathf.Lerp(0.886f, 0.874f, (y - 2.091f) / 0.219f);
        return 0.874f;
    }
}
