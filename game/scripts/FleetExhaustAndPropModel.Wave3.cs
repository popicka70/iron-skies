using System;

namespace IronSkies.Game;

public static partial class FleetExhaustAndPropModel
{
    private static bool TryResolveWave3PropBlurProfile(string aircraftId, out PropBlurProfile profile)
    {
        switch (aircraftId)
        {
            case "spitfire-mk2a":
                profile = new(true, 1, 3, 1.640f, 0.120f, 0.0f, 0.477f, 3000.0f, SpitfireBladeColor, SpitfireTipColor, 1.0f, false);
                return true;
            case "hurricane-mk2b":
                profile = new(true, 1, 3, 1.640f, 0.122f, 0.0f, 0.477f, 3000.0f, SpitfireBladeColor, SpitfireTipColor, 1.0f, false);
                return true;
            case "yak1":
                profile = new(true, 1, 3, 1.500f, 0.125f, 0.0f, 0.666f, 2700.0f, SpitfireBladeColor, new(0.86f, 0.86f, 0.82f), 0.55f, false);
                return true;
            case "yak9":
                profile = new(true, 1, 3, 1.500f, 0.125f, 0.0f, 0.666f, 2700.0f, SpitfireBladeColor, new(0.86f, 0.86f, 0.82f), 0.55f, false);
                return true;
            case "il2m3":
                profile = new(true, 1, 3, 1.800f, 0.145f, 0.0f, 0.732f, 2350.0f, SpitfireBladeColor, SpitfireTipColor, 1.0f, false);
                return true;
            case "wellington-bx":
                profile = new(true, 2, 3, 1.780f, 0.125f, 0.0f, 0.444f, 2900.0f, SpitfireBladeColor, SpitfireTipColor, 1.0f, false);
                return true;
            case "pe2":
                profile = new(true, 2, 3, 1.564f, 0.118f, 0.0f, 0.666f, 2700.0f, SpitfireBladeColor, SpitfireTipColor, 1.0f, false);
                return true;
            case "il4":
                profile = new(true, 2, 3, 1.700f, 0.122f, 0.0f, 0.666f, 2375.0f, SpitfireBladeColor, SpitfireTipColor, 1.0f, false);
                return true;
            case "ho229-v3":
                profile = new(false, 2, 0, 0.0f, 0.0f, 0.0f, 0.0f, 8700.0f, SpitfireBladeColor, SpitfireTipColor, 0.0f, false);
                return true;
            case "me163-b1a":
                profile = new(false, 1, 0, 0.0f, 0.0f, 0.0f, 0.0f, 100.0f, SpitfireBladeColor, SpitfireTipColor, 0.0f, false);
                return true;
            case "la5fn":
                profile = new(true, 1, 3, 1.550f, 0.118f, 0.0f, 0.6875f, 2500.0f, SpitfireBladeColor, SpitfireTipColor, 1.0f, false);
                return true;
            case "la7":
                profile = new(true, 1, 3, 1.550f, 0.118f, 0.0f, 0.6875f, 2500.0f, SpitfireBladeColor, SpitfireTipColor, 1.0f, false);
                return true;
            case "p39q":
                profile = new(true, 1, 3, 1.771f, 0.125f, 0.0f, 0.448f, 3000.0f, SpitfireBladeColor, UsaafTipColor, 1.0f, false);
                return true;
            case "yak3":
                profile = new(true, 1, 3, 1.500f, 0.120f, 0.0f, 0.590f, 2700.0f, SpitfireBladeColor, SpitfireTipColor, 0.55f, false);
                return true;
            case "i16":
                profile = new(true, 1, 2, 1.150f, 0.115f, 0.0f, 1.000f, 2300.0f, SpitfireBladeColor, SpitfireTipColor, 0.55f, false);
                return true;
            case "ju87d":
                profile = new(true, 1, 3, 1.703f, 0.178f, 0.0f, 0.645f, 2600.0f, LuftwaffeRlm70BladeColor, LuftwaffeWornTipColor, 0.18f, false);
                return true;
            case "hs129":
                profile = new(true, 2, 3, 1.286f, 0.135f, 0.0f, 0.710f, 3030.0f, LuftwaffeRlm70BladeColor, LuftwaffeWornTipColor, 0.20f, false);
                return true;
            case "po2":
                profile = new(true, 1, 2, 1.177f, 0.105f, 0.0f, 1.000f, 1760.0f, new(0.16f, 0.085f, 0.045f), new(0.68f, 0.56f, 0.24f), 0.35f, false);
                return true;
            case "fokker-dr1":
                profile = new(true, 1, 2, 1.180f, 0.110f, 0.0f, 1.000f, 1200.0f, new(0.19f, 0.105f, 0.052f), new(0.68f, 0.56f, 0.24f), 0.26f, false);
                return true;
            case "albatros-dva":
                profile = new(true, 1, 2, 1.148f, 0.125f, 0.0f, 1.000f, 1400.0f, new(0.18f, 0.095f, 0.048f), new(0.68f, 0.56f, 0.24f), 0.24f, false);
                return true;
            case "nieuport-17":
                profile = new(true, 1, 2, 1.187f, 0.105f, 0.0f, 1.000f, 1250.0f, new(0.20f, 0.110f, 0.052f), new(0.70f, 0.58f, 0.26f), 0.26f, false);
                return true;
            case "sopwith-triplane":
                profile = new(true, 1, 2, 1.282f, 0.115f, 0.0f, 1.000f, 1250.0f, new(0.19f, 0.100f, 0.046f), new(0.68f, 0.56f, 0.24f), 0.26f, false);
                return true;
            case "sopwith-camel":
                profile = new(true, 1, 2, 1.302f, 0.115f, 0.0f, 1.000f, 1250.0f, new(0.19f, 0.098f, 0.045f), new(0.68f, 0.56f, 0.24f), 0.26f, false);
                return true;
            case "tu2":
                profile = new(true, 2, 3, 1.900f, 0.130f, 0.0f, 0.6875f, 2500.0f, SpitfireBladeColor, SpitfireTipColor, 1.0f, false);
                return true;
            case "a6m2":
                profile = new(true, 1, 3, 1.450f, 0.118f, 0.0f, 0.6875f, 2550.0f, new(0.68f, 0.70f, 0.72f), new(0.82f, 0.18f, 0.16f), 0.72f, false);
                return true;
            case "a6m5":
                profile = new(true, 1, 3, 1.525f, 0.116f, 0.0f, 0.6875f, 2750.0f, new(0.24f, 0.17f, 0.13f), SpitfireTipColor, 0.70f, false);
                return true;
            case "d3a1":
                profile = new(true, 1, 3, 1.550f, 0.118f, 0.0f, 0.7000f, 2500.0f, new(0.68f, 0.70f, 0.72f), new(0.82f, 0.18f, 0.16f), 0.72f, false);
                return true;
            case "g4m1":
                profile = new(true, 2, 3, 1.700f, 0.128f, 0.0f, 0.5000f, 2450.0f, new(0.68f, 0.70f, 0.72f), new(0.82f, 0.18f, 0.16f), 0.70f, false);
                return true;
            case "cr42":
                profile = new(true, 1, 3, 1.450f, 0.140f, 0.0f, 0.655f, 2520.0f, new(0.68f, 0.70f, 0.72f), SpitfireTipColor, 0.45f, false);
                return true;
            case "ki43":
                profile = new(true, 1, 3, 1.450f, 0.118f, 0.0f, 0.6875f, 2700.0f, new(0.28f, 0.22f, 0.18f), new(0.82f, 0.66f, 0.16f), 0.65f, false);
                return true;
            case "mc202":
                profile = new(true, 1, 3, 1.525f, 0.125f, 0.0f, 0.645f, 2500.0f, LuftwaffeRlm70BladeColor, SpitfireTipColor, 0.45f, false);
                return true;
            case "sm79":
                profile = new(true, 3, 3, 1.600f, 0.155f, 0.0f, 0.655f, 2300.0f, LuftwaffeRlm70BladeColor, SpitfireTipColor, 0.48f, false);
                return true;
            case "he177":
                profile = new(true, 2, 4, 2.250f, 0.175f, 0.0f, 0.417f, 2800.0f, LuftwaffeRlm70BladeColor, LuftwaffeWornTipColor, 0.20f, false);
                return true;
            default:
                profile = default;
                return false;
        }
    }

    private static bool TryResolveWave3ExhaustProfile(string aircraftId, out ExhaustProfile profile)
    {
        switch (aircraftId)
        {
            case "spitfire-mk2a":
                profile = new(true, ExhaustTopology.InlineEjectorBanks, 1, 180.0f, 450.0f, 3000.0f,
                    SpitfireFlameCore, SpitfireFlameTip, 1.0f, 1.0f, false, 1.0f, PistonSmokeDark, PistonSmokeLight, 3.5f);
                return true;
            case "hurricane-mk2b":
                profile = new(true, ExhaustTopology.InlineEjectorBanks, 1, 180.0f, 450.0f, 3000.0f,
                    SpitfireFlameCore, SpitfireFlameTip, 1.0f, 1.0f, false, 1.0f, PistonSmokeDark, PistonSmokeLight, 3.5f);
                return true;
            case "yak1":
                profile = new(true, ExhaustTopology.InlineEjectorBanks, 1, 180.0f, 450.0f, 2700.0f,
                    SpitfireFlameCore, SpitfireFlameTip, 1.0f, 1.0f, false, 1.0f, PistonSmokeDark, PistonSmokeLight, 3.5f);
                return true;
            case "yak9":
                profile = new(true, ExhaustTopology.InlineEjectorBanks, 1, 180.0f, 450.0f, 2700.0f,
                    SpitfireFlameCore, SpitfireFlameTip, 1.0f, 1.0f, false, 1.0f, PistonSmokeDark, PistonSmokeLight, 3.5f);
                return true;
            case "il2m3":
                profile = new(true, ExhaustTopology.InlineEjectorBanks, 1, 180.0f, 450.0f, 2350.0f,
                    SpitfireFlameCore, SpitfireFlameTip, 1.05f, 1.05f, false, 1.10f, PistonSmokeDark, PistonSmokeLight, 3.6f);
                return true;
            case "wellington-bx":
                profile = new(true, ExhaustTopology.RadialCollectorRing, 2, 180.0f, 450.0f, 2900.0f,
                    RadialFlameCore, RadialFlameTip, 0.85f, 1.15f, false, 0.85f, PistonSmokeDark, PistonSmokeLight, 3.7f);
                return true;
            case "pe2":
                profile = new(true, ExhaustTopology.InlineEjectorBanks, 2, 180.0f, 450.0f, 2700.0f,
                    SpitfireFlameCore, SpitfireFlameTip, 0.95f, 1.00f, false, 0.95f, PistonSmokeDark, PistonSmokeLight, 3.6f);
                return true;
            case "il4":
                profile = new(true, ExhaustTopology.RadialCollectorRing, 2, 180.0f, 450.0f, 2375.0f,
                    RadialFlameCore, RadialFlameTip, 0.88f, 1.12f, false, 0.88f, PistonSmokeDark, PistonSmokeLight, 3.8f);
                return true;
            case "ho229-v3":
                profile = new(true, ExhaustTopology.AxialTurbojet, 2, 1200.0f, 2800.0f, 8700.0f,
                    JetTurbineCore, JetTurbineTip, 1.15f, 1.60f, true, 0.14f, JetHazeDark, JetHazeLight, 4.0f);
                return true;
            case "me163-b1a":
                profile = new(true, ExhaustTopology.RocketPlume, 1, 10.0f, 100.0f, 100.0f,
                    new(1.0f, 0.94f, 0.72f), new(1.0f, 0.48f, 0.14f), 2.40f, 2.10f, true, 0.85f,
                    new(0.88f, 0.90f, 0.94f), new(0.96f, 0.97f, 1.0f), 2.5f);
                return true;
            case "la5fn":
                profile = new(true, ExhaustTopology.InlineEjectorBanks, 1, 180.0f, 450.0f, 2500.0f,
                    RadialFlameCore, RadialFlameTip, 0.95f, 1.05f, false, 0.95f, PistonSmokeDark, PistonSmokeLight, 3.6f);
                return true;
            case "la7":
                profile = new(true, ExhaustTopology.InlineEjectorBanks, 1, 180.0f, 450.0f, 2500.0f,
                    RadialFlameCore, RadialFlameTip, 0.95f, 1.05f, false, 0.95f, PistonSmokeDark, PistonSmokeLight, 3.6f);
                return true;
            case "p39q":
                profile = new(true, ExhaustTopology.InlineEjectorBanks, 1, 180.0f, 450.0f, 3000.0f,
                    MerlinBlueOrangeCore, MerlinBlueOrangeTip, 1.15f, 1.05f, false, 1.0f,
                    PistonSmokeDark, PistonSmokeLight, 3.5f);
                return true;
            case "yak3":
                profile = new(true, ExhaustTopology.InlineEjectorBanks, 1, 180.0f, 450.0f, 2700.0f,
                    SpitfireFlameCore, SpitfireFlameTip, 0.95f, 0.95f, false, 0.95f, PistonSmokeDark, PistonSmokeLight, 3.4f);
                return true;
            case "i16":
                profile = new(true, ExhaustTopology.InlineEjectorBanks, 1, 180.0f, 450.0f, 2300.0f,
                    RadialFlameCore, RadialFlameTip, 0.90f, 0.95f, false, 0.95f, PistonSmokeDark, PistonSmokeLight, 3.4f);
                return true;
            case "ju87d":
                profile = new(true, ExhaustTopology.InlineEjectorBanks, 1, 180.0f, 500.0f, 2600.0f,
                    InlineAmberCore, InlineAmberTip, 1.05f, 1.05f, false, 1.0f, PistonSmokeDark, PistonSmokeLight, 3.6f);
                return true;
            case "hs129":
                profile = new(true, ExhaustTopology.RadialCollectorRing, 2, 180.0f, 500.0f, 3030.0f,
                    RadialFlameCore, RadialFlameTip, 0.85f, 1.05f, false, 0.85f, PistonSmokeDark, PistonSmokeLight, 3.6f);
                return true;
            case "po2":
                profile = new(true, ExhaustTopology.RadialCollectorRing, 1, 180.0f, 450.0f, 1760.0f,
                    RadialFlameCore, RadialFlameTip, 0.55f, 0.72f, false, 0.70f, PistonSmokeDark, PistonSmokeLight, 3.2f);
                return true;
            case "fokker-dr1":
                profile = new(true, ExhaustTopology.RadialCollectorRing, 1, 160.0f, 380.0f, 1200.0f,
                    RadialFlameCore, RadialFlameTip, 0.45f, 0.65f, false, 0.85f, new(0.55f, 0.56f, 0.58f), new(0.76f, 0.78f, 0.80f), 3.4f);
                return true;
            case "albatros-dva":
                profile = new(true, ExhaustTopology.InlineCollector, 1, 180.0f, 420.0f, 1400.0f,
                    InlineAmberCore, InlineAmberTip, 0.62f, 0.78f, false, 0.74f, PistonSmokeDark, PistonSmokeLight, 3.2f);
                return true;
            case "nieuport-17":
                profile = new(true, ExhaustTopology.RadialCollectorRing, 1, 160.0f, 380.0f, 1250.0f,
                    RadialFlameCore, RadialFlameTip, 0.44f, 0.64f, false, 0.85f, new(0.55f, 0.56f, 0.58f), new(0.76f, 0.78f, 0.80f), 3.4f);
                return true;
            case "sopwith-triplane":
                profile = new(true, ExhaustTopology.RadialCollectorRing, 1, 160.0f, 380.0f, 1250.0f,
                    RadialFlameCore, RadialFlameTip, 0.46f, 0.66f, false, 0.86f, new(0.55f, 0.56f, 0.58f), new(0.76f, 0.78f, 0.80f), 3.4f);
                return true;
            case "sopwith-camel":
                profile = new(true, ExhaustTopology.RadialCollectorRing, 1, 160.0f, 380.0f, 1250.0f,
                    RadialFlameCore, RadialFlameTip, 0.46f, 0.66f, false, 0.86f, new(0.55f, 0.56f, 0.58f), new(0.76f, 0.78f, 0.80f), 3.4f);
                return true;
            case "tu2":
                profile = new(true, ExhaustTopology.RadialCollectorRing, 2, 180.0f, 450.0f, 2500.0f,
                    RadialFlameCore, RadialFlameTip, 0.90f, 1.10f, false, 0.90f, PistonSmokeDark, PistonSmokeLight, 3.7f);
                return true;
            case "a6m2":
                profile = new(true, ExhaustTopology.RadialCollectorRing, 1, 180.0f, 450.0f, 2550.0f,
                    RadialFlameCore, RadialFlameTip, 0.88f, 1.05f, false, 0.90f, PistonSmokeDark, PistonSmokeLight, 3.5f);
                return true;
            case "a6m5":
                profile = new(true, ExhaustTopology.RadialSideStubs, 1, 180.0f, 460.0f, 2750.0f,
                    RadialFlameCore, RadialFlameTip, 0.94f, 1.06f, false, 0.94f, PistonSmokeDark, PistonSmokeLight, 3.5f);
                return true;
            case "d3a1":
                profile = new(true, ExhaustTopology.RadialCollectorRing, 1, 180.0f, 450.0f, 2500.0f,
                    RadialFlameCore, RadialFlameTip, 0.90f, 1.08f, false, 0.92f, PistonSmokeDark, PistonSmokeLight, 3.6f);
                return true;
            case "g4m1":
                profile = new(true, ExhaustTopology.RadialCollectorRing, 2, 180.0f, 460.0f, 2450.0f,
                    RadialFlameCore, RadialFlameTip, 0.98f, 1.12f, false, 1.04f, PistonSmokeDark, PistonSmokeLight, 3.8f);
                return true;
            case "cr42":
                profile = new(true, ExhaustTopology.RadialCollectorRing, 1, 180.0f, 450.0f, 2520.0f,
                    RadialFlameCore, RadialFlameTip, 0.88f, 1.05f, false, 0.90f, PistonSmokeDark, PistonSmokeLight, 3.5f);
                return true;
            case "ki43":
                profile = new(true, ExhaustTopology.RadialCollectorRing, 1, 180.0f, 460.0f, 2700.0f,
                    RadialFlameCore, RadialFlameTip, 0.90f, 1.06f, false, 0.92f, PistonSmokeDark, PistonSmokeLight, 3.5f);
                return true;
            case "mc202":
                profile = new(true, ExhaustTopology.InlineEjectorBanks, 1, 180.0f, 480.0f, 2500.0f,
                    InlineAmberCore, InlineAmberTip, 1.05f, 1.02f, false, 1.0f, PistonSmokeDark, PistonSmokeLight, 3.5f);
                return true;
            case "sm79":
                profile = new(true, ExhaustTopology.RadialCollectorRing, 3, 180.0f, 450.0f, 2300.0f,
                    RadialFlameCore, RadialFlameTip, 0.88f, 1.06f, false, 0.94f, PistonSmokeDark, PistonSmokeLight, 3.6f);
                return true;
            case "he177":
                profile = new(true, ExhaustTopology.InlineEjectorBanks, 2, 180.0f, 500.0f, 2800.0f,
                    InlineAmberCore, InlineAmberTip, 1.15f, 1.15f, false, 1.15f, PistonSmokeDark, PistonSmokeLight, 3.8f);
                return true;
            default:
                profile = default;
                return false;
        }
    }

    private static bool TryGetWave3PropHubs(string aircraftId, Span<Vec3F> hubs, out int count)
    {
        switch (aircraftId)
        {
            case "spitfire-mk2a":
                hubs[0] = new(0.0f, 0.120f, -3.920f);
                count = 1;
                return true;
            case "hurricane-mk2b":
                hubs[0] = new(0.0f, 0.100f, -4.150f);
                count = 1;
                return true;
            case "yak1":
                hubs[0] = new(0.0f, 0.100f, -2.773f);
                count = 1;
                return true;
            case "yak9":
                hubs[0] = new(0.0f, 0.120f, -2.868f);
                count = 1;
                return true;
            case "il2m3":
                hubs[0] = new(0.0f, 0.000f, -2.975f);
                count = 1;
                return true;
            case "wellington-bx":
                hubs[0] = new(-2.930f, -0.378f, -5.751f);
                hubs[1] = new(2.930f, -0.378f, -5.751f);
                count = 2;
                return true;
            case "pe2":
                hubs[0] = new(-2.280f, -0.245f, -3.355f);
                hubs[1] = new(2.280f, -0.245f, -3.355f);
                count = 2;
                return true;
            case "il4":
                hubs[0] = new(-2.600f, -0.300f, -2.820f);
                hubs[1] = new(2.600f, -0.300f, -2.820f);
                count = 2;
                return true;
            case "ho229-v3":
                hubs[0] = new(-0.740f, 0.420f, -1.800f);
                hubs[1] = new(0.740f, 0.420f, -1.800f);
                count = 2;
                return true;
            case "me163-b1a":
                hubs[0] = new(0.0f, 0.088f, -2.965f);
                count = 1;
                return true;
            case "la5fn":
                hubs[0] = new(0.0f, 0.000f, -2.440f);
                count = 1;
                return true;
            case "la7":
                hubs[0] = new(0.0f, 0.000f, -2.318f);
                count = 1;
                return true;
            case "p39q":
                hubs[0] = new(0.0f, 0.0f, -3.065f);
                count = 1;
                return true;
            case "yak3":
                hubs[0] = new(0.0f, 0.095f, -2.934f);
                count = 1;
                return true;
            case "i16":
                hubs[0] = new(0.0f, 0.000f, -1.505f);
                count = 1;
                return true;
            case "ju87d":
                hubs[0] = new(0.0f, 0.105f, -3.428f);
                count = 1;
                return true;
            case "hs129":
                hubs[0] = new(-1.855f, -0.0953f, -2.2306f);
                hubs[1] = new(1.855f, -0.0953f, -2.2306f);
                count = 2;
                return true;
            case "po2":
                hubs[0] = new(0.0f, 0.004f, -2.327f);
                count = 1;
                return true;
            case "fokker-dr1":
                hubs[0] = new(0.0f, 0.000f, -1.350f);
                count = 1;
                return true;
            case "albatros-dva":
                hubs[0] = new(0.0f, 0.000f, -1.890f);
                count = 1;
                return true;
            case "nieuport-17":
                hubs[0] = new(0.0f, 0.000f, -1.333f);
                count = 1;
                return true;
            case "sopwith-triplane":
                hubs[0] = new(0.0f, 0.000f, -1.435f);
                count = 1;
                return true;
            case "sopwith-camel":
                hubs[0] = new(0.0f, 0.000f, -1.271f);
                count = 1;
                return true;
            case "tu2":
                hubs[0] = new(-2.615f, -0.108f, -3.005f);
                hubs[1] = new(2.615f, -0.108f, -3.005f);
                count = 2;
                return true;
            case "a6m2":
                hubs[0] = new(0.0f, 0.0f, -2.5404f);
                count = 1;
                return true;
            case "a6m5":
                hubs[0] = new(0.0f, 0.0f, -2.1283f);
                count = 1;
                return true;
            case "d3a1":
                hubs[0] = new(0.0f, 0.0f, -2.5244f);
                count = 1;
                return true;
            case "g4m1":
                hubs[0] = new(-2.937f, 0.0f, -4.008f);
                hubs[1] = new(2.937f, 0.0f, -4.008f);
                count = 2;
                return true;
            case "cr42":
                hubs[0] = new(0.0f, 0.0f, -1.811f);
                count = 1;
                return true;
            case "ki43":
                hubs[0] = new(0.0f, 0.0f, -1.9499f);
                count = 1;
                return true;
            case "mc202":
                hubs[0] = new(0.0f, 0.0f, -3.0589f);
                count = 1;
                return true;
            case "sm79":
                // Tri-motor order matches ADR-0012 / ju52-3m: centre, left, right.
                hubs[0] = new(0.0f, 0.0f, -4.843f);
                hubs[1] = new(-2.651f, -0.560f, -3.113f);
                hubs[2] = new(2.651f, -0.560f, -3.113f);
                count = 3;
                return true;
            case "he177":
                hubs[0] = new(-3.620f, 0.0f, -3.550f);
                hubs[1] = new(3.620f, 0.0f, -3.550f);
                count = 2;
                return true;
            default:
                count = 0;
                return false;
        }
    }

    private static bool TryAppendWave3Emitters(
        string aircraftId,
        int engineIndex,
        Vec3F hub,
        ref int emitterCounter,
        Span<ExhaustEmitter> dst,
        ref int count)
    {
        switch (aircraftId)
        {
            case "spitfire-mk2a":
                count = AppendSymmetricBank(hub, engineIndex, stubsPerSide: 3,
                    xFront: 0.440f, xAft: 0.445f, yFront: 0.095f, yAft: 0.095f,
                    zFront: 0.72f, zAft: 1.56f,
                    outwardDirX: 0.17f, dirY: -0.02f,
                    lengthM: 0.56f, startHalfW: 0.036f, endHalfW: 0.092f, smokeScale: 1.0f,
                    ref emitterCounter, dst, count);
                return true;
            case "hurricane-mk2b":
                count = AppendSymmetricBank(hub, engineIndex, stubsPerSide: 6,
                    xFront: 0.455f, xAft: 0.455f, yFront: 0.090f, yAft: 0.090f,
                    zFront: 0.76f, zAft: 1.72f,
                    outwardDirX: 0.17f, dirY: -0.02f,
                    lengthM: 0.54f, startHalfW: 0.030f, endHalfW: 0.086f, smokeScale: 1.0f,
                    ref emitterCounter, dst, count);
                return true;
            case "yak1":
                // Four separate M-105PA outlets per side: narrow, wide, wide, narrow (a wide one takes two cylinders).
                for (float side = -1.0f; side < 2.0f; side += 2.0f)
                {
                    for (int outlet = 0; outlet < 4; outlet++)
                    {
                        bool wide = outlet is 1 or 2;
                        float x = outlet switch { 0 => 0.440f, 1 => 0.467f, 2 => 0.474f, _ => 0.468f };
                        float aft = outlet switch { 0 => 0.721f, 1 => 1.099f, 2 => 1.442f, _ => 1.659f };
                        count = AppendSingleEmitter(
                            new(hub.X + side * x, hub.Y + 0.045f, hub.Z + aft),
                            Normalize(new(side * 0.18f, -0.02f, 1.0f)),
                            lengthM: 0.52f, startHalfW: wide ? 0.036f : 0.028f, endHalfW: wide ? 0.104f : 0.082f, smokeScale: wide ? 1.4f : 1.0f,
                            sideSign: side, engineIndex: engineIndex, ref emitterCounter, dst, count);
                    }
                }
                return true;
            case "yak9":
                // Four grouped M-105PF outlets per side in one slot: narrow, wide, wide, narrow (a wide one takes two cylinders).
                for (float side = -1.0f; side < 2.0f; side += 2.0f)
                {
                    for (int outlet = 0; outlet < 4; outlet++)
                    {
                        bool wide = outlet is 1 or 2;
                        float x = outlet switch { 0 => 0.420f, 1 => 0.468f, _ => 0.482f };
                        float aft = outlet switch { 0 => 0.783f, 1 => 1.132f, 2 => 1.480f, _ => 1.731f };
                        count = AppendSingleEmitter(
                            new(hub.X + side * x, hub.Y + 0.0855f, hub.Z + aft),
                            Normalize(new(side * 0.18f, -0.02f, 1.0f)),
                            lengthM: 0.52f, startHalfW: wide ? 0.036f : 0.028f, endHalfW: wide ? 0.104f : 0.082f, smokeScale: wide ? 1.4f : 1.0f,
                            sideSign: side, engineIndex: engineIndex, ref emitterCounter, dst, count);
                    }
                }
                return true;
            case "il2m3":
                count = AppendSymmetricBank(hub, engineIndex, stubsPerSide: 6,
                    xFront: 0.495f, xAft: 0.505f, yFront: 0.145f, yAft: 0.145f,
                    zFront: 0.56f, zAft: 1.66f,
                    outwardDirX: 0.18f, dirY: -0.02f,
                    lengthM: 0.60f, startHalfW: 0.034f, endHalfW: 0.096f, smokeScale: 1.08f,
                    ref emitterCounter, dst, count);
                return true;
            case "ju87d":
                // Measured Jumo 211J 6+6 ejector stubs along cowling flanks (Blender Y=+3.037..+1.762, Z=-0.072).
                count = AppendSymmetricBank(hub, engineIndex, stubsPerSide: 6,
                    xFront: 0.425f, xAft: 0.505f, yFront: -0.177f, yAft: -0.180f,
                    zFront: 0.39f, zAft: 1.67f,
                    outwardDirX: 0.18f, dirY: -0.04f,
                    lengthM: 0.56f, startHalfW: 0.032f, endHalfW: 0.088f, smokeScale: 1.05f,
                    ref emitterCounter, dst, count);
                return true;
            case "wellington-bx":
            {
                float outSign = hub.X < 0.0f ? -1.0f : 1.0f;
                count = AppendSingleEmitter(
                    new(hub.X + outSign * 0.62f, hub.Y - 0.16f, hub.Z + 1.38f),
                    Normalize(new(outSign * 0.12f, -0.04f, 1.0f)),
                    lengthM: 0.78f, startHalfW: 0.068f, endHalfW: 0.160f, smokeScale: 1.15f,
                    sideSign: outSign, engineIndex: engineIndex, ref emitterCounter, dst, count);
                return true;
            }
            case "ho229-v3":
                count = AppendSingleEmitter(
                    new(hub.X, hub.Y - 0.04f, hub.Z + 2.60f),
                    Normalize(new(0.0f, -0.01f, 1.0f)),
                    lengthM: 1.55f, startHalfW: 0.22f, endHalfW: 0.42f, smokeScale: 0.40f,
                    sideSign: hub.X < 0.0f ? -1.0f : 1.0f, engineIndex: engineIndex, ref emitterCounter, dst, count);
                return true;
            case "me163-b1a":
                count = AppendSingleEmitter(
                    new(0.0f, 0.02f, 3.02f),
                    Normalize(new(0.0f, -0.01f, 1.0f)),
                    lengthM: 3.10f, startHalfW: 0.18f, endHalfW: 0.48f, smokeScale: 1.25f,
                    sideSign: 0.0f, engineIndex: engineIndex, ref emitterCounter, dst, count);
                return true;
            case "la5fn":
                // Eight pipes per side under the exhaust flap (la5fn_refine.py), one plume per pair of pipe ends.
                count = AppendSymmetricBank(hub, engineIndex, stubsPerSide: 4,
                    xFront: 0.572f, xAft: 0.582f, yFront: 0.235f, yAft: -0.121f,
                    zFront: 1.690f, zAft: 1.690f,
                    outwardDirX: 0.18f, dirY: -0.03f,
                    lengthM: 0.56f, startHalfW: 0.032f, endHalfW: 0.088f, smokeScale: 1.0f,
                    ref emitterCounter, dst, count);
                return true;
            case "la7":
                count = AppendSymmetricBank(hub, engineIndex, stubsPerSide: 4,
                    xFront: 0.545f, xAft: 0.545f, yFront: -0.320f, yAft: -0.320f,
                    zFront: 1.60f, zAft: 1.84f,
                    outwardDirX: 0.18f, dirY: -0.03f,
                    lengthM: 0.56f, startHalfW: 0.032f, endHalfW: 0.088f, smokeScale: 1.0f,
                    ref emitterCounter, dst, count);
                return true;
            case "p39q":
                // Mid-engine Allison V-1710-85: 12 exhaust stacks aft of the car-door cabin.
                count = AppendSymmetricBank(hub, engineIndex, stubsPerSide: 6,
                    xFront: 0.445f, xAft: 0.425f, yFront: 0.010f, yAft: 0.010f,
                    zFront: 3.445f, zAft: 4.335f,
                    outwardDirX: 0.18f, dirY: -0.02f,
                    lengthM: 0.56f, startHalfW: 0.032f, endHalfW: 0.088f, smokeScale: 1.0f,
                    ref emitterCounter, dst, count);
                return true;
            case "yak3":
                count = AppendSymmetricBank(hub, engineIndex, stubsPerSide: 6,
                    xFront: 0.415f, xAft: 0.445f, yFront: 0.070f, yAft: 0.070f,
                    zFront: 0.554f, zAft: 1.514f,
                    outwardDirX: 0.17f, dirY: -0.02f,
                    lengthM: 0.50f, startHalfW: 0.028f, endHalfW: 0.080f, smokeScale: 0.95f,
                    ref emitterCounter, dst, count);
                return true;
            case "i16":
                // Shvetsov M-63 9-cyl barrel radial cowling with symmetric side/lower individual stub ports.
                count = AppendSymmetricBank(hub, engineIndex, stubsPerSide: 4,
                    xFront: 0.625f, xAft: 0.600f, yFront: 0.260f, yAft: -0.260f,
                    zFront: 0.620f, zAft: 0.660f,
                    outwardDirX: 0.22f, dirY: -0.03f,
                    lengthM: 0.48f, startHalfW: 0.028f, endHalfW: 0.080f, smokeScale: 0.95f,
                    ref emitterCounter, dst, count);
                return true;
            case "pe2":
                count = AppendSymmetricBank(hub, engineIndex, stubsPerSide: 6,
                    xFront: 0.450f, xAft: 0.500f, yFront: 0.170f, yAft: 0.170f,
                    zFront: 1.06f, zAft: 2.01f,
                    outwardDirX: 0.18f, dirY: -0.02f,
                    lengthM: 0.50f, startHalfW: 0.028f, endHalfW: 0.080f, smokeScale: 0.95f,
                    ref emitterCounter, dst, count);
                return true;
            case "hs129":
            {
                // Twin Gnome-Rhone 14M-4/5 radial collector dorsal nacelle exhaust pipes (Blender Y=+0.15..+0.95, Z=+0.26).
                float outSign = hub.X < 0.0f ? -1.0f : 1.0f;
                count = AppendSingleEmitter(
                    new(hub.X + outSign * 0.18f, hub.Y + 0.36f, hub.Z + 1.55f),
                    Normalize(new(outSign * 0.10f, 0.06f, 1.0f)),
                    lengthM: 0.62f, startHalfW: 0.052f, endHalfW: 0.125f, smokeScale: 1.05f,
                    sideSign: outSign, engineIndex: engineIndex, ref emitterCounter, dst, count);
                return true;
            }
            case "po2":
                // Shvetsov M-11D 5-cylinder exposed radial with port exhaust collector pipe.
                count = AppendSingleEmitter(
                    new(-0.420f, -0.300f, -0.750f),
                    Normalize(new(-0.12f, -0.04f, 1.0f)),
                    lengthM: 0.46f, startHalfW: 0.036f, endHalfW: 0.095f, smokeScale: 0.72f,
                    sideSign: -1.0f, engineIndex: engineIndex, ref emitterCounter, dst, count);
                return true;
            case "fokker-dr1":
                // Oberursel Ur.II 9-cylinder rotary venting burnt castor-oil exhaust through lower open horseshoe cowling.
                count = AppendSingleEmitter(
                    new(0.000f, -0.440f, -1.080f),
                    Normalize(new(0.00f, -0.10f, 1.0f)),
                    lengthM: 0.44f, startHalfW: 0.055f, endHalfW: 0.120f, smokeScale: 0.85f,
                    sideSign: 0.0f, engineIndex: engineIndex, ref emitterCounter, dst, count);
                return true;
            case "albatros-dva":
                // Mercedes D.IIIaü 6-cylinder inline starboard collector exhaust manifold.
                count = AppendSingleEmitter(
                    new(0.420f, 0.160f, -0.380f),
                    Normalize(new(0.14f, -0.02f, 1.0f)),
                    lengthM: 0.52f, startHalfW: 0.042f, endHalfW: 0.102f, smokeScale: 0.78f,
                    sideSign: 1.0f, engineIndex: engineIndex, ref emitterCounter, dst, count);
                return true;
            case "nieuport-17":
                // Le Rhône 9J 9-cylinder rotary venting burnt castor-oil exhaust through lower open cowling.
                count = AppendSingleEmitter(
                    new(0.000f, -0.450f, -0.960f),
                    Normalize(new(0.00f, -0.10f, 1.0f)),
                    lengthM: 0.44f, startHalfW: 0.055f, endHalfW: 0.118f, smokeScale: 0.85f,
                    sideSign: 0.0f, engineIndex: engineIndex, ref emitterCounter, dst, count);
                return true;
            case "sopwith-triplane":
                // Clerget 9B 9-cylinder rotary venting burnt castor-oil exhaust through lower open cowling.
                count = AppendSingleEmitter(
                    new(0.000f, -0.450f, -1.060f),
                    Normalize(new(0.00f, -0.10f, 1.0f)),
                    lengthM: 0.46f, startHalfW: 0.056f, endHalfW: 0.122f, smokeScale: 0.86f,
                    sideSign: 0.0f, engineIndex: engineIndex, ref emitterCounter, dst, count);
                return true;
            case "sopwith-camel":
                // Clerget 9B 9-cylinder rotary venting burnt castor-oil exhaust through lower open cowling.
                count = AppendSingleEmitter(
                    new(0.000f, -0.480f, -0.940f),
                    Normalize(new(0.00f, -0.10f, 1.0f)),
                    lengthM: 0.46f, startHalfW: 0.056f, endHalfW: 0.122f, smokeScale: 0.86f,
                    sideSign: 0.0f, engineIndex: engineIndex, ref emitterCounter, dst, count);
                return true;
            case "il4":
                // Dual side collector exhaust pipes on each Tumansky M-88B nacelle flank (Blender Y=+1.08..+1.75, Z=-0.64).
                count = AppendSymmetricBank(hub, engineIndex, stubsPerSide: 1,
                    xFront: 0.540f, xAft: 0.540f, yFront: -0.340f, yAft: -0.340f,
                    zFront: 1.42f, zAft: 1.42f,
                    outwardDirX: 0.15f, dirY: -0.04f,
                    lengthM: 0.72f, startHalfW: 0.062f, endHalfW: 0.145f, smokeScale: 1.10f,
                    ref emitterCounter, dst, count);
                return true;
            case "tu2":
                count = AppendSymmetricBank(hub, engineIndex, stubsPerSide: 4,
                    xFront: 0.640f, xAft: 0.640f, yFront: 0.100f, yAft: -0.080f,
                    zFront: 1.38f, zAft: 1.58f,
                    outwardDirX: 0.18f, dirY: -0.03f,
                    lengthM: 0.56f, startHalfW: 0.032f, endHalfW: 0.088f, smokeScale: 1.0f,
                    ref emitterCounter, dst, count);
                return true;
            case "a6m2":
                // Nakajima Sakae 12 14-cylinder twin-row radial lower-flank collector pipes.
                count = AppendSymmetricBank(hub, engineIndex, stubsPerSide: 1,
                    xFront: 0.440f, xAft: 0.440f, yFront: -0.440f, yAft: -0.440f,
                    zFront: 1.42f, zAft: 1.42f,
                    outwardDirX: 0.18f, dirY: -0.05f,
                    lengthM: 0.54f, startHalfW: 0.048f, endHalfW: 0.115f, smokeScale: 0.95f,
                    ref emitterCounter, dst, count);
                return true;
            case "a6m5":
                // Nakajima Sakae 21 14-cylinder twin-row radial with 8 individual rearward thrust exhaust stacks (4 per flank).
                count = AppendSymmetricBank(hub, engineIndex, stubsPerSide: 4,
                    xFront: 0.580f, xAft: 0.420f, yFront: 0.290f, yAft: -0.460f,
                    zFront: 1.03f, zAft: 1.18f,
                    outwardDirX: 0.18f, dirY: -0.04f,
                    lengthM: 0.50f, startHalfW: 0.030f, endHalfW: 0.084f, smokeScale: 0.94f,
                    ref emitterCounter, dst, count);
                return true;
            case "d3a1":
                // Mitsubishi Kinsei 44 14-cylinder twin-row radial twin-side collector exhaust stubs.
                count = AppendSymmetricBank(hub, engineIndex, stubsPerSide: 3,
                    xFront: 0.520f, xAft: 0.520f, yFront: -0.080f, yAft: -0.420f,
                    zFront: 1.15f, zAft: 1.32f,
                    outwardDirX: 0.18f, dirY: -0.05f,
                    lengthM: 0.52f, startHalfW: 0.036f, endHalfW: 0.095f, smokeScale: 0.96f,
                    ref emitterCounter, dst, count);
                return true;
            case "g4m1":
                // Twin Mitsubishi MK4A Kasei 11 14-cylinder twin-row radial lower-cowl collector stacks.
                count = AppendSymmetricBank(hub, engineIndex, stubsPerSide: 2,
                    xFront: 0.640f, xAft: 0.420f, yFront: -0.460f, yAft: -0.690f,
                    zFront: 1.85f, zAft: 2.08f,
                    outwardDirX: 0.18f, dirY: -0.08f,
                    lengthM: 0.62f, startHalfW: 0.044f, endHalfW: 0.115f, smokeScale: 1.05f,
                    ref emitterCounter, dst, count);
                return true;
            case "cr42":
                // Fiat A.74 RC.38 14-cylinder twin-row radial feeding twin lower-flank collector pipes.
                count = AppendSymmetricBank(hub, engineIndex, stubsPerSide: 1,
                    xFront: 0.692f, xAft: 0.692f, yFront: -0.551f, yAft: -0.551f,
                    zFront: 1.275f, zAft: 1.275f,
                    outwardDirX: 0.18f, dirY: -0.05f,
                    lengthM: 0.54f, startHalfW: 0.048f, endHalfW: 0.115f, smokeScale: 0.92f,
                    ref emitterCounter, dst, count);
                return true;
            case "ki43":
                // Nakajima Ha-115 14-cylinder twin-row radial recessed twin cowl-flank collector manifolds.
                count = AppendSymmetricBank(hub, engineIndex, stubsPerSide: 1,
                    xFront: 0.610f, xAft: 0.610f, yFront: 0.030f, yAft: 0.030f,
                    zFront: 1.08f, zAft: 1.08f,
                    outwardDirX: 0.18f, dirY: -0.03f,
                    lengthM: 0.54f, startHalfW: 0.046f, endHalfW: 0.112f, smokeScale: 0.94f,
                    ref emitterCounter, dst, count);
                return true;
            case "mc202":
                // Alfa Romeo RA.1000 RC.41-I Monsone (DB 601Aa) 12-cylinder inverted-V12 6+6 individual side ejector stubs.
                count = AppendSymmetricBank(hub, engineIndex, stubsPerSide: 6,
                    xFront: 0.365f, xAft: 0.405f, yFront: -0.150f, yAft: -0.150f,
                    zFront: 0.72f, zAft: 1.62f,
                    outwardDirX: 0.18f, dirY: -0.03f,
                    lengthM: 0.54f, startHalfW: 0.030f, endHalfW: 0.084f, smokeScale: 0.98f,
                    ref emitterCounter, dst, count);
                return true;
            case "sm79":
                // 3x Alfa Romeo 126 RC.34 9-cylinder radials with front NACA collector ring & lower-flank tailpipes.
                count = AppendSymmetricBank(hub, engineIndex, stubsPerSide: 2,
                    xFront: 0.460f, xAft: 0.480f, yFront: -0.520f, yAft: -0.580f,
                    zFront: 1.15f, zAft: 1.55f,
                    outwardDirX: 0.16f, dirY: -0.06f,
                    lengthM: 0.58f, startHalfW: 0.044f, endHalfW: 0.112f, smokeScale: 0.98f,
                    ref emitterCounter, dst, count);
                return true;
            case "he177":
                // Coupled 24-cylinder DB 610 twin-bank shrouded ejector rows on both nacelle flanks.
                count = AppendSymmetricBank(hub, engineIndex, stubsPerSide: 6,
                    xFront: 0.680f, xAft: 0.680f, yFront: -0.090f, yAft: -0.090f,
                    zFront: 1.10f, zAft: 2.30f,
                    outwardDirX: 0.18f, dirY: -0.04f,
                    lengthM: 0.68f, startHalfW: 0.036f, endHalfW: 0.105f, smokeScale: 1.12f,
                    ref emitterCounter, dst, count);
                return true;
            default:
                return false;
        }
    }

    private static bool TryGetWave3NavLightAnchors(string aircraftId, out NavLightAnchors anchors)
    {
        switch (aircraftId)
        {
            case "spitfire-mk2a":
                anchors = new(new(-5.550f, 0.195f, -0.680f), new(5.550f, 0.195f, -0.680f), new(0.0f, 0.480f, 5.100f),
                    new(-2.450f, -0.190f, -0.980f), 0.032f, 0.52f, -11.5f, 170.0f, 32.0f);
                return true;
            case "hurricane-mk2b":
                anchors = new(new(-6.050f, 0.140f, -0.820f), new(6.050f, 0.140f, -0.820f), new(0.0f, 0.520f, 5.450f),
                    new(-2.750f, -0.120f, -1.250f), 0.033f, 0.54f, -11.5f, 172.0f, 32.0f);
                return true;
            case "yak1":
                anchors = new(new(-4.985f, 0.080f, -0.150f), new(4.985f, 0.080f, -0.150f), new(0.0f, 0.340f, 5.375f),
                    new(-2.250f, -0.240f, -0.920f), 0.030f, 0.50f, -11.5f, 170.0f, 32.0f);
                return true;
            case "yak9":
                anchors = new(new(-4.830f, -0.115f, -0.460f), new(4.830f, -0.115f, -0.460f), new(0.0f, 0.265f, 5.330f),
                    new(-2.250f, -0.220f, -0.920f), 0.030f, 0.50f, -11.5f, 170.0f, 32.0f);
                return true;
            case "il2m3":
                anchors = new(new(-7.270f, 0.020f, 0.500f), new(7.270f, 0.020f, 0.500f), new(0.0f, 0.480f, 8.050f),
                    new(-3.200f, -0.180f, -0.950f), 0.036f, 0.58f, -10.5f, 175.0f, 32.0f);
                return true;
            case "wellington-bx":
                anchors = new(new(-13.050f, 0.550f, -0.250f), new(13.050f, 0.550f, -0.250f), new(0.0f, 0.650f, 10.650f),
                    new(-5.400f, 0.050f, -2.050f), 0.046f, 0.74f, -10.5f, 205.0f, 33.0f);
                return true;
            case "ho229-v3":
                anchors = new(new(-8.340f, -0.100f, 2.450f), new(8.340f, -0.100f, 2.450f), new(0.0f, -0.520f, 3.580f),
                    new(-2.400f, -0.180f, -1.100f), 0.035f, 0.58f, -6.5f, 185.0f, 31.0f);
                return true;
            case "me163-b1a":
                anchors = new(new(-4.620f, 0.050f, 1.350f), new(4.620f, 0.050f, 1.350f), new(0.0f, 0.420f, 2.950f),
                    new(-2.050f, -0.100f, -0.350f), 0.030f, 0.48f, -11.0f, 165.0f, 31.0f);
                return true;
            case "la5fn":
                anchors = new(new(-4.880f, 0.045f, 0.250f), new(4.880f, 0.045f, 0.250f), new(0.0f, 0.680f, 5.880f),
                    new(-1.820f, -0.360f, -0.580f), 0.031f, 0.50f, -11.5f, 170.0f, 32.0f);
                return true;
            case "la7":
                anchors = new(new(-4.878f, -0.090f, -0.080f), new(4.878f, -0.090f, -0.080f), new(0.0f, 0.489f, 5.896f),
                    new(-1.900f, -0.340f, -0.580f), 0.031f, 0.50f, -11.5f, 170.0f, 32.0f);
                return true;
            case "p39q":
                anchors = new(new(-5.120f, -0.170f, 0.220f), new(5.120f, -0.170f, 0.220f), new(0.0f, 0.295f, 5.835f),
                    new(-2.100f, -0.520f, -0.820f), 0.032f, 0.52f, -11.0f, 172.0f, 32.0f);
                return true;
            case "yak3":
                anchors = new(new(-4.585f, -0.005f, -0.360f), new(4.585f, -0.005f, -0.360f), new(0.0f, 0.300f, 5.140f),
                    new(-1.600f, -0.270f, -1.160f), 0.030f, 0.50f, -10.5f, 168.0f, 31.0f);
                return true;
            case "i16":
                anchors = new(new(-4.480f, -0.045f, 0.140f), new(4.480f, -0.045f, 0.140f), new(0.0f, 0.220f, 4.280f),
                    new(-1.650f, -0.440f, -0.350f), 0.028f, 0.48f, -11.0f, 160.0f, 31.0f);
                return true;
            case "pe2":
                anchors = new(new(-8.568f, 0.550f, 0.400f), new(8.568f, 0.550f, 0.400f), new(0.0f, 0.500f, 8.285f),
                    new(-3.800f, -0.193f, -0.950f), 0.038f, 0.64f, -11.0f, 190.0f, 32.0f);
                return true;
            case "il4":
                anchors = new(new(-10.680f, 0.160f, -0.050f), new(10.680f, 0.160f, -0.050f), new(0.0f, 0.360f, 9.670f),
                    new(-4.250f, -0.140f, -1.160f), 0.042f, 0.68f, -11.5f, 195.0f, 34.0f);
                return true;
            case "ju87d":
                anchors = new(new(-7.480f, 0.280f, 0.350f), new(7.480f, 0.280f, 0.350f), new(0.0f, 0.620f, 7.600f),
                    new(-3.200f, -0.180f, -0.480f), 0.034f, 0.56f, -11.0f, 175.0f, 32.0f);
                return true;
            case "hs129":
                anchors = new(new(-7.090f, 0.420f, -0.250f), new(7.090f, 0.420f, -0.250f), new(0.0f, 0.480f, 7.230f),
                    new(-3.350f, 0.020f, -0.460f), 0.032f, 0.56f, -11.0f, 175.0f, 32.0f);
                return true;
            case "po2":
                anchors = new(new(-5.620f, 1.360f, -0.250f), new(5.620f, 1.360f, -0.250f), new(0.0f, 0.580f, 5.730f),
                    new(-2.200f, -0.440f, -0.280f), 0.030f, 0.48f, -11.0f, 150.0f, 30.0f);
                return true;
            case "fokker-dr1":
                anchors = new(new(-3.550f, 1.240f, -0.200f), new(3.550f, 1.240f, -0.200f), new(0.0f, 0.520f, 4.280f),
                    new(-1.500f, -0.360f, -0.200f), 0.026f, 0.42f, -11.0f, 140.0f, 30.0f);
                return true;
            case "albatros-dva":
                anchors = new(new(-4.480f, 0.940f, -0.150f), new(4.480f, 0.940f, -0.150f), new(0.0f, 0.650f, 5.250f),
                    new(-1.800f, -0.460f, -0.200f), 0.028f, 0.44f, -11.0f, 145.0f, 30.0f);
                return true;
            case "nieuport-17":
                anchors = new(new(-4.040f, 0.860f, -0.200f), new(4.040f, 0.860f, -0.200f), new(0.0f, 0.550f, 4.420f),
                    new(-1.600f, -0.350f, -0.200f), 0.026f, 0.42f, -11.0f, 140.0f, 30.0f);
                return true;
            case "sopwith-triplane":
                anchors = new(new(-4.000f, 1.630f, -0.600f), new(4.000f, 1.630f, -0.600f), new(0.0f, 0.540f, 4.230f),
                    new(-1.600f, -0.220f, -0.150f), 0.026f, 0.42f, -11.0f, 142.0f, 30.0f);
                return true;
            case "sopwith-camel":
                anchors = new(new(-4.220f, 1.130f, -0.150f), new(4.220f, 1.130f, -0.150f), new(0.0f, 0.250f, 4.200f),
                    new(-1.650f, -0.280f, -0.150f), 0.026f, 0.42f, -11.0f, 142.0f, 30.0f);
                return true;
            case "tu2":
                anchors = new(new(-9.380f, 0.632f, 0.323f), new(9.380f, 0.632f, 0.323f), new(0.0f, 0.013f, 9.330f),
                    new(-4.100f, 0.120f, -1.050f), 0.038f, 0.64f, -11.0f, 195.0f, 32.0f);
                return true;
            case "a6m2":
                anchors = new(new(-5.980f, 0.400f, -0.350f), new(5.980f, 0.400f, -0.350f), new(0.0f, 0.300f, 5.800f),
                    new(-2.400f, -0.180f, -0.950f), 0.031f, 0.52f, -11.0f, 172.0f, 32.0f);
                return true;
            case "a6m5":
                anchors = new(new(-5.480f, 0.300f, -0.440f), new(5.480f, 0.300f, -0.440f), new(0.0f, 0.380f, 6.280f),
                    new(-3.300f, -0.210f, -0.720f), 0.031f, 0.52f, -11.0f, 178.0f, 32.0f);
                return true;
            case "d3a1":
                anchors = new(new(-7.150f, 0.190f, 0.250f), new(7.150f, 0.190f, 0.250f), new(0.0f, 0.240f, 7.300f),
                    new(-2.650f, -0.360f, -0.580f), 0.033f, 0.54f, -11.0f, 175.0f, 32.0f);
                return true;
            case "g4m1":
                anchors = new(new(-12.410f, 1.160f, 0.140f), new(12.410f, 1.160f, 0.140f), new(0.0f, 0.070f, 12.960f),
                    new(-4.800f, 0.240f, -1.550f), 0.044f, 0.72f, -10.0f, 200.0f, 32.0f);
                return true;
            case "cr42":
                // Upper sesquiplane wingtips (9.70 m span, z_godot ~ 0.12 m) + sternpost tail light.
                anchors = new(new(-4.846f, 1.245f, 0.120f), new(4.846f, 1.245f, 0.120f), new(0.0f, 0.250f, 6.000f),
                    new(-1.800f, -0.580f, -0.250f), 0.028f, 0.46f, -11.0f, 160.0f, 32.0f);
                return true;
            case "ki43":
                anchors = new(new(-5.292f, 0.160f, -0.317f), new(5.292f, 0.160f, -0.317f), new(0.0f, 0.399f, 6.470f),
                    new(-2.300f, -0.220f, -0.780f), 0.030f, 0.50f, -11.0f, 170.0f, 32.0f);
                return true;
            case "mc202":
                // Asymmetric Castoldi wingtips: port -5.389 m (+20 cm), starboard +5.189 m.
                anchors = new(new(-5.389f, -0.116f, -0.414f), new(5.189f, -0.123f, -0.407f), new(0.0f, 0.751f, 4.962f),
                    new(-2.350f, -0.340f, -1.160f), 0.030f, 0.50f, -11.0f, 170.0f, 32.0f);
                return true;
            case "sm79":
                anchors = new(new(-10.580f, -0.060f, -0.580f), new(10.580f, -0.060f, -0.580f), new(0.0f, 0.560f, 11.060f),
                    new(-4.200f, -0.250f, -1.550f), 0.042f, 0.68f, -10.5f, 195.0f, 34.0f);
                return true;
            case "he177":
                anchors = new(new(-15.680f, 0.650f, 0.080f), new(15.680f, 0.650f, 0.080f), new(0.0f, 0.610f, 14.040f),
                    new(-5.600f, -0.100f, -2.050f), 0.048f, 0.78f, -10.5f, 215.0f, 34.0f);
                return true;
            default:
                anchors = default;
                return false;
        }
    }

    /// <summary>Exterior LOD visibility distances shared across LOD0, LOD1, LOD2, and propeller discs.</summary>
    public const float Lod0VisibilityEndM = 160.0f;
    public const float Lod1VisibilityBeginM = 140.0f;
    public const float Lod1VisibilityEndM = 520.0f;
    public const float Lod2VisibilityBeginM = 500.0f;
    public const float Lod2VisibilityEndM = 1700.0f;
    public const float PropDiscVisibilityBeginM = 0.0f;
    public const float PropDiscVisibilityEndM = Lod2VisibilityEndM;

    /// <summary>Canonical contract node names for aircraft propellers in engine order.</summary>
    public static readonly string[] PropellerContractNames =
    {
        "Propeller", "PropellerL", "PropellerR",
        "PropellerL1", "PropellerR1", "PropellerL2", "PropellerR2",
    };

    /// <summary>
    /// Returns true when solid propeller blade child meshes under a <c>Propeller*</c> node
    /// are hidden separately from their spinner/hub parent at high RPM (all propeller aircraft
    /// except <c>spitfire-mk9</c>, whose <c>Propeller</c> node contains only <c>PropBlade0..3</c>).
    /// </summary>
    public static bool ShouldHidePropellerBladesSeparateFromHub(string aircraftId, bool isDirectThrust) =>
        !isDirectThrust && !string.Equals(aircraftId, "spitfire-mk9", StringComparison.Ordinal);

    /// <summary>
    /// Returns the far visibility range for a mesh parented under LOD0 (<c>_model</c>):
    /// runtime <c>PropDisc_*</c> motion-blur discs stay visible through LOD1 and LOD2 so distant
    /// aircraft keep spinning blurred propellers instead of vanishing at the 160 m LOD0 cutoff.
    /// </summary>
    public static float ResolveLod0MeshVisibilityEndM(string nodeName) =>
        !string.IsNullOrEmpty(nodeName) && nodeName.StartsWith("PropDisc_", StringComparison.Ordinal)
            ? PropDiscVisibilityEndM
            : Lod0VisibilityEndM;
}
