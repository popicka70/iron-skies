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
        PrewarmCrewStations();
    }

    private void EnsureHeroCockpitLoaded(bool useHeroCockpit)
    {
        if (!useHeroCockpit || _heroCockpitTried)
        {
            return;
        }

        _heroCockpitTried = true;
        if (_aircraftId is "spitfire-mk9" or "spitfire-mk2a")
        {
            _heroCockpit = SpitfireCockpit.Load(
                this, $"res://assets/aircraft/{_aircraftId}/model/{_aircraftId}_cockpit.glb");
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
        else if (_aircraftId is "bf109-f2" or "bf109-g6" or "bf109-k4" or "fw190-a8" or "fw190-d9"
                 or "hurricane-mk2b" or "il2m3" or "il4" or "ki43" or "la5fn" or "la7" or "yak1" or "yak9" or "yak3" or "i16" or "a6m2" or "a6m5" or "d3a1" or "g4m1" or "cr42" or "mc202" or "sm79" or "pe2" or "po2" or "tu2" or "p51d-25" or "p47b" or "p47d-25" or "typhoon-1b" or "me262-a1a" or "ho229-v3" or "me163-b1a" or "p38j" or "p39q" or "mosquito-fb6" or "bf110-g4" or "hs129" or "ar234-b2" or "a20g" or "ju87d" or "ju88-a4" or "b25j" or "b26b" or "he111-h16" or "he177" or "c47" or "b17g" or "b24j" or "lancaster-b1" or "halifax-b3" or "ju52-3m" or "wellington-bx"
                 or "fokker-dr1" or "albatros-dva" or "nieuport-17" or "sopwith-triplane" or "sopwith-camel")
        {
            _fighterCockpit = FighterCockpit.Load(this, _aircraftId);
            if (_fighterCockpit is not null
                && AircraftGunsightModel.TryResolve(_aircraftId, _activeGunsightId, out GunsightOption sightOpt))
            {
                _fighterCockpit.ApplyWw1Gunsight(sightOpt);
            }
        }
    }

    public void SetCockpitView(bool active, bool useHeroCockpit = true)
    {
        _isPlayerAircraft = true;
        if (active && _crewStationFirstPersonActive && !_crewStationUsesSharedCockpit)
        {
            ClearActiveCrewStationState(restoreExteriorForChase: false);
        }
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
        if (_aircraftId == "b26b")
        {
            bool heroB26b = HasActiveHeroCockpit;
            foreach (Node3D fitting in _b26bHiddenFittings)
            {
                fitting.Visible = !heroB26b;
            }
        }
        if (_aircraftId == "ju88-a4")
        {
            bool heroJu88 = HasActiveHeroCockpit;
            foreach (Node3D fitting in _ju88HiddenFittings)
            {
                fitting.Visible = !heroJu88;
            }
        }
        if (_aircraftId is "p38j" or "mosquito-fb6" or "bf110-g4" or "ar234-b2" or "a20g" or "b25j" or "he111-h16")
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
        bool hideExteriorCanopy = HasActiveHeroCockpit;
        for (int i = 0; i < _exteriorCanopyNodes.Count; i++)
        {
            _exteriorCanopyNodes[i].Visible = !hideExteriorCanopy;
        }
        if (_fuselageCentre is not null)
        {
            // The hero interiors sit inside this section, so it stays: without it the pilot looks
            // past the sill into an open fuselage. The legacy dark box still needs it gone.
            _fuselageCentre.Visible = !active || (HasActiveHeroCockpit && !HullLinerDisabledForDiagnostics);
        }
        SetCentreSectionTrim(HasActiveHeroCockpit);
        SetHullLiner(HasActiveHeroCockpit);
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
                string matName = (_twinSkin.GetActiveMaterial(surface) ?? source.SurfaceGetMaterial(surface))?.ResourceName.ToString() ?? string.Empty;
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
                            dropBf110 = mid.Z >= -2.04f && mid.Z <= -0.40f;
                        }
                        else if (matName.Equals("frame", StringComparison.OrdinalIgnoreCase))
                        {
                            dropBf110 = mid.Z >= -2.04f && mid.Z <= -0.40f;
                        }
                        else if (matName.Equals("airframe", StringComparison.OrdinalIgnoreCase))
                        {
                            // Cut open upper cockpit crown inside the slab-sided sills (|x| < 0.408 m)
                            // and the +/-0.480 m wing carry-through bay below the pilot floor/consoles.
                            bool roofCut = mid.Z >= -1.96f && mid.Z <= -0.42f && mid.Y > 0.65f && span < 0.408f;
                            bool wingCut = mid.Z >= -1.85f && mid.Z <= -0.42f
                                && mid.Y > -0.05f && mid.Y < 0.58f && span < 0.485f;
                            // The wing upper skin rises to y 0.655 across the bay; the hull sides at that
                            // height are steep and stay.
                            Vector3 faceNormal = (c - a).Cross(b - a).Normalized();
                            bool wingTopCut = mid.Z >= -1.85f && mid.Z <= -0.32f
                                && mid.Y >= 0.45f && mid.Y < 0.68f && span < 0.485f && Mathf.Abs(faceNormal.Y) > 0.95f;
                            dropBf110 = roofCut || wingCut || wingTopCut;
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
                            dropA20g = mid.Z <= -1.18f && mid.Z >= -2.76f;
                        }
                        else if (matName.Equals("frame", StringComparison.OrdinalIgnoreCase))
                        {
                            dropA20g = mid.Z <= -1.18f && mid.Z >= -2.76f;
                        }
                        else if (matName.Equals("airframe", StringComparison.OrdinalIgnoreCase))
                        {
                            // ExteriorStatic has a +0.2104 m world-Y shift (COG_Z_SHIFT), so mesh-local
                            // mid.Y = worldY - 0.2104. Cut only the upper fuselage crown inside the slab-sided
                            // A-20G pilot canopy sill (Z = -2.75..-1.34, span < 0.515), keeping NoseCowlFairing,
                            // exterior olive-drab side walls, and aft Martin 250CE dorsal turret intact.
                            dropA20g = mid.Z >= -2.75f && mid.Z <= -1.34f
                                && mid.Y > 0.680f && mid.Y < 0.860f && span < 0.515f;
                        }
                        if (dropA20g)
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
                            float minY = Mathf.Min(a.Y, Mathf.Min(b.Y, c.Y));
                            dropB25j = minZ >= -3.455f && maxZ <= -2.065f && minY >= 1.055f;
                        }
                        if (dropB25j)
                        {
                            continue;
                        }
                    }
                    else if (_aircraftId == "ar234-b2")
                    {
                        // ExteriorSkin starts at s = 1.45 (Y = 3.600, Godot Z = -3.600); cut only the aft
                        // cabin roof/upper side triangles above the 18-deg glazing sill (Godot Z in [-3.62, -2.62]).
                        float minZ = Mathf.Min(a.Z, Mathf.Min(b.Z, c.Z));
                        float maxZ = Mathf.Max(a.Z, Mathf.Max(b.Z, c.Z));
                        float minY = Mathf.Min(a.Y, Mathf.Min(b.Y, c.Y));
                        if ((minZ >= -3.62f && maxZ <= -2.62f
                                && minY > Ar234NoseSillY(0.5f * (minZ + maxZ)) - 0.045f)
                            || maxZ < -3.60f)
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
                cutaway.SurfaceSetMaterial(outSurface, _twinSkin.GetActiveMaterial(surface) ?? source.SurfaceGetMaterial(surface));
            }
            _twinCockpitSkin = cutaway;
        }
        if (_twinExteriorSkin is not null)
        {
            SwapMeshPreservingOverrides(_twinSkin, active ? _twinCockpitSkin! : _twinExteriorSkin, active);
        }
    }

    /// <summary>Piecewise-linear lower glazing sill height (Godot Y) along the Ar 234 B-2 nose (Godot Z).</summary>
    private static float Ar234NoseSillY(float zGodot)
    {
        // Matches smooth 18-deg aft cabin side-window sill (Y in [2.63, 3.60]); forward of Y=3.60
        // ExteriorSkin is absent (100% clear lower & upper blown nose bowl).
        float y = -zGodot;
        if (y <= 2.63f) return -0.041f;
        if (y <= 3.25f) return Mathf.Lerp(-0.041f, -0.050f, (y - 2.63f) / 0.62f);
        if (y <= 3.60f) return Mathf.Lerp(-0.050f, -0.066f, (y - 3.25f) / 0.35f);
        return -1.200f;
    }
}
