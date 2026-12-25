using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Net;

namespace IronSkies.FlightModel.Tests;

public sealed class BombingSpecLoaderTests
{
    [Fact]
    public void Parse_FullBombingJson_ReadsAllSectionsAndColors()
    {
        const string json = """
        {
          "sight": "NordenM9",
          "secondarySight": "ReflectorDive",
          "sightVariantId": "n-3b",
          "optics": { "magnification": 2.0, "fovDeg": 20.0, "maxForwardDeg": 70.0, "trailMaxMrad": 230.0 },
          "station": {
            "eyeBody": [7.5, 0.0, 0.25],
            "lookDirBody": [1.0, 0.0, 0.6],
            "freeLookFovDeg": 62.0,
            "opticalFlatBody": [7.8, 0.0, 0.45],
            "isGlazedNose": true,
            "hasExteriorCutout": true,
            "posture": "prone"
          },
          "autopilot": "C1",
          "bombBay": {
            "style": "Clamshell",
            "zMin": -1.55,
            "zMax": 2.55,
            "halfWidth": 0.72,
            "bottomY": -2.18,
            "topY": -0.60,
            "hasCenterCatwalk": true,
            "interiorColor": "#405633",
            "exteriorColor": "#707068",
            "transitSeconds": 10.0,
            "openDragAreaM2": 1.45,
            "pitchMomentCue": -0.005,
            "cameraPosLocal": [0.12, -1.28, -1.32],
            "cameraLookLocal": [0.0, -3.50, 0.90],
            "cameraFovDeg": 64.0,
            "wingCells": [
              { "xLocal": -1.80, "yLocal": -0.80, "zLocal": -0.20, "width": 0.50, "length": 1.50 }
            ]
          },
          "diveBrakes": {
            "cd0Increment": 0.065,
            "transitSeconds": 1.5,
            "hasAutoPullout": true,
            "pulloutG": 4.2,
            "defaultReleaseAglM": 600.0
          },
          "defaultApproach": "level",
          "defaultFuze": "LowLevel",
          "rackProfile": "internal-only"
        }
        """;

        BombingSpec spec = BombingSpecLoader.Parse(json);
        Assert.Equal(BombsightKind.NordenM9, spec.Sight);
        Assert.Equal(BombsightKind.ReflectorDive, spec.SecondarySight);
        Assert.Equal("n-3b", spec.SightVariantId);
        Assert.Equal(BombingAutopilotMode.C1, spec.Autopilot);
        Assert.Equal(BombFuzeMode.LowLevel, spec.DefaultFuze);
        Assert.True(spec.HasBombBay);
        Assert.True(spec.HasDiveBrakes);
        Assert.Equal("#707068", spec.BombBay!.ExteriorColorHex);
        Assert.Equal(0x70 / 255.0, spec.BombBay.ExteriorColor.R, 6);
        Assert.Single(spec.BombBay.WingCells);
        Assert.Equal(-1.80, spec.BombBay.WingCells[0].XLocal, 6);
        Assert.Equal(4.2, spec.DiveBrakes!.PulloutG, 6);
        Assert.True(spec.Station!.IsGlazedNose);
        Assert.Equal("prone", spec.Station.Posture);
        Assert.False(spec.HasDiveSiren);
    }

    [Fact]
    public void Parse_DiveSirenFlag_DefaultsFalseAndConfiguresDiveBrakeState()
    {
        const string json = """
        {
          "sight": "ReflectorDive",
          "diveBrakes": {
            "cd0Increment": 0.075,
            "transitSeconds": 1.2,
            "hasAutoPullout": true,
            "hasDiveSiren": true,
            "pulloutG": 4.5,
            "defaultReleaseAglM": 450.0
          }
        }
        """;
        BombingSpec spec = BombingSpecLoader.Parse(json);
        Assert.True(spec.HasDiveBrakes);
        Assert.True(spec.HasDiveSiren);
        Assert.True(spec.DiveBrakes!.HasDiveSiren);

        var state = new DiveBrakeState();
        state.Configure(spec.DiveBrakes);
        Assert.True(state.HasDiveSiren);

        state.Configure(null);
        Assert.False(state.HasDiveSiren);
    }

    [Fact]
    public void Parse_MinimalUnarmedSpec_AndMissingFile_WorkCleanly()
    {
        BombingSpec spec = BombingSpecLoader.Parse("""{ "sight": "None", "autopilot": "None" }""");
        Assert.Equal(BombsightKind.None, spec.Sight);
        Assert.False(spec.HasBombBay);
        Assert.False(spec.HasDiveBrakes);

        string tempDir = Path.Combine(Path.GetTempPath(), "iron-skies-missing-" + Guid.NewGuid().ToString("N"));
        Assert.Null(BombingSpecLoader.LoadFromDirectory(tempDir));
    }

    [Fact]
    public void Parse_OptionalStoreAndLoadoutFields_PreserveLegacyCompatibility()
    {
        const string storeJson = """
        {
          "stores": [
            {
              "id": "sc-250-test",
              "displayName": "SC 250",
              "kind": "bomb",
              "massKg": 250,
              "referenceAreaM2": 0.1064,
              "lengthM": 1.64,
              "diameterM": 0.368,
              "explosiveMassKg": 130,
              "damageRadiusM": 20,
              "visualLengthM": 1.65,
              "visualBodyLengthM": 1.07,
              "visualDiameterM": 0.368,
              "visualFinSpanM": 0.51,
              "visualKopfringM": 0.37,
              "visualLugSpacingM": 0.25,
              "visualProfile": "luftwaffe-sc",
              "visualPaintScheme": "rlm70-yellow-stripes",
              "skipCapable": true,
              "armingVaneMinSeconds": 1.5
            },
            {
              "id": "legacy-bomb",
              "displayName": "Legacy",
              "kind": "bomb",
              "massKg": 227,
              "referenceAreaM2": 0.0995,
              "lengthM": 1.5,
              "diameterM": 0.35,
              "explosiveMassKg": 68,
              "damageRadiusM": 15
            }
          ]
        }
        """;
        StoreDefinition[] stores = StoreLoader.Parse(storeJson);
        Assert.Equal(2, stores.Length);
        Assert.Equal(1.65, stores[0].VisualLengthM);
        Assert.Equal("luftwaffe-sc", stores[0].VisualProfile);
        Assert.True(stores[0].EffectiveSkipCapable);
        Assert.Equal(1.5, stores[0].ArmingVaneMinSeconds);
        Assert.Null(stores[1].VisualLengthM);
        Assert.Equal(1.5, stores[1].EffectiveVisualLengthM);
        Assert.Equal(0.0, stores[1].ArmingVaneMinSeconds);
        Assert.True(stores[1].EffectiveSkipCapable);

        const string loadoutJson = """
        {
          "loadouts": [
            {
              "name": "he111-test",
              "stations": [
                {
                  "store": "sc-250-test",
                  "count": 8,
                  "position": [0.0, 0.0, 0.2],
                  "internal": true,
                  "rackStyle": "esac-250-ix",
                  "bayGroup": "vertical-cell",
                  "orientation": "vertical-nose-up"
                },
                {
                  "store": "legacy-bomb",
                  "count": 1,
                  "position": [0.0, 1.5, 0.5]
                }
              ]
            }
          ]
        }
        """;
        LoadoutDefinition[] loadouts = LoadoutLoader.Parse(loadoutJson);
        Assert.Equal("esac-250-ix", loadouts[0].Stations[0].RackStyle);
        Assert.Equal("vertical-cell", loadouts[0].Stations[0].BayGroup);
        Assert.Equal("vertical-nose-up", loadouts[0].Stations[0].Orientation);
        Assert.Null(loadouts[0].Stations[1].RackStyle);
    }

    [Fact]
    public void StoreValidation_VisualKopfringAndLugSpacing_AllowZeroAndRejectNegative()
    {
        const string zeroJson = """
        {
          "stores": [
            {
              "id": "zero-optional-visuals",
              "displayName": "US Bomb",
              "kind": "bomb",
              "massKg": 227,
              "referenceAreaM2": 0.0995,
              "lengthM": 1.5,
              "diameterM": 0.35,
              "explosiveMassKg": 68,
              "damageRadiusM": 15,
              "visualKopfringM": 0.0,
              "visualLugSpacingM": 0.0
            }
          ]
        }
        """;
        StoreDefinition[] parsed = StoreLoader.Parse(zeroJson);
        Assert.Equal(0.0, parsed[0].VisualKopfringM);
        Assert.Equal(0.0, parsed[0].VisualLugSpacingM);

        Assert.Throws<InvalidOperationException>(() =>
            StoreLoader.Parse(zeroJson.Replace("\"visualKopfringM\": 0.0", "\"visualKopfringM\": -0.1")));
        Assert.Throws<InvalidOperationException>(() =>
            StoreLoader.Parse(zeroJson.Replace("\"visualLugSpacingM\": 0.0", "\"visualLugSpacingM\": -0.1")));
    }

    [Fact]
    public void BombingNetProtocol_RoundTripsValidFramesAndRejectsInvalid()
    {
        var frame = new BombingInputFrame(
            Sequence: 4242,
            BayOpen: true,
            DiveBrake: true,
            ApCoupled: true,
            AutoRelease: false,
            FuzeMode: BombFuzeMode.Skip,
            ReleaseMode: ReleaseMode.Train,
            StationGroup: StationGroupFilter.ExternalRacks,
            TrainIntervalMs: 450,
            CourseAdjustCentideg: -1250,
            ContactAltM: 650,
            AutopilotMode: BombingAutopilotMode.PatinPds);

        Span<byte> buf = stackalloc byte[BombingNetProtocol.PacketSize];
        int written = BombingNetProtocol.Encode(in frame, buf);
        Assert.Equal(BombingNetProtocol.PacketSize, written);
        Assert.Equal(BombingNetProtocol.TypeInputBombing, buf[0]);

        Assert.True(BombingNetProtocol.TryDecode(buf, out BombingInputFrame decoded));
        Assert.Equal(frame, decoded);

        // Wrong type and wrong length fail cleanly.
        buf[0] = 15;
        Assert.False(BombingNetProtocol.TryDecode(buf, out _));
        buf[0] = BombingNetProtocol.TypeInputBombing;
        Assert.False(BombingNetProtocol.TryDecode(buf[..10], out _));

        // Out-of-range enum rejected.
        buf[6] = 0x07; // fuze = 7 invalid
        Assert.False(BombingNetProtocol.TryDecode(buf, out _));

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            Span<byte> span = stackalloc byte[BombingNetProtocol.PacketSize];
            for (int i = 0; i < 1000; i++)
            {
                BombingNetProtocol.Encode(in frame, span);
                BombingNetProtocol.TryDecode(span, out _);
            }
        });
        Assert.Equal(0, allocated);
    }
}
