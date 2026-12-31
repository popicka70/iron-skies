using System;
using System.Security.Cryptography;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Net;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class AircraftLiveryTests
{
    private const string SampleMarkingsJson = """
    {
      "markings": [
        {
          "id": "slovak-snp-1944",
          "displayName": "Slovak National Uprising (1944)",
          "nation": "Slovakia (SNP)",
          "era": "1944",
          "atlas": "slovak-snp-1944.png",
          "wingUpper": true,
          "wingLower": true,
          "fuselage": true,
          "finRudder": true,
          "overpaintHex": "#4A524A",
          "overpaintStrength": 0.45
        },
        {
          "id": "luftwaffe-1944",
          "displayName": "Luftwaffe (1944)",
          "nation": "Germany",
          "era": "1944",
          "atlas": "luftwaffe-1944.png",
          "wingUpper": true,
          "wingLower": true,
          "fuselage": true,
          "finRudder": false
        },
        {
          "id": "none",
          "displayName": "Unmarked",
          "nation": "None",
          "era": "",
          "atlas": "",
          "wingUpper": false,
          "wingLower": false,
          "fuselage": false,
          "finRudder": false
        }
      ]
    }
    """;

    private const string SampleImmatJson = """
    {
      "immatriculations": [
        {
          "id": "snp-white-2-bozik",
          "displayName": "White 2 — R. Božík (W.Nr. 161742)",
          "era": "1944",
          "leadingText": "2",
          "trailingText": "",
          "finSerial": "161742",
          "textColorHex": "#D4D2C8",
          "outlineColorHex": "#18191A",
          "outlineWidthPx": 2,
          "fuselageBandStyle": "none",
          "noseAccentStyle": "none",
          "spinnerStyle": "tricolour-slovak"
        },
        {
          "id": "lw-yellow-7-ii",
          "displayName": "Yellow 7 + II. Gruppe",
          "era": "1944",
          "leadingText": "7",
          "trailingText": "-",
          "finSerial": "412358",
          "textColorHex": "#CCA024",
          "outlineColorHex": "#18191A",
          "outlineWidthPx": 3,
          "fuselageBandStyle": "none",
          "noseAccentStyle": "lower-cowl",
          "noseAccentHex": "#CCA024",
          "spinnerStyle": "white-spiral"
        },
        {
          "id": "custom",
          "displayName": "Custom Code...",
          "era": "",
          "isCustom": true
        },
        {
          "id": "none",
          "displayName": "None",
          "era": ""
        }
      ]
    }
    """;

    private const string SampleBf109Json = """
    {
      "aircraftId": "bf109-g6",
      "defaultCamouflage": "rlm-74-75-76-standard",
      "defaultMarkings": "luftwaffe-1944",
      "defaultImmatriculation": "lw-yellow-7-ii",
      "camouflages": [
        { "id": "rlm-74-75-76-standard", "displayName": "RLM 74/75/76 Standard", "era": "1943-44", "texture": "rlm-74-75-76-standard.png" },
        { "id": "winter-whitewash", "displayName": "Winter Whitewash", "era": "1943-44", "texture": "winter-whitewash.png" }
      ],
      "placement": {
        "wingAbsX": 3.25,
        "wingZ": -0.76,
        "fuseZ": 2.35,
        "fuseY": 0.09,
        "fuseSize": 0.72,
        "immatZMin": 0.75,
        "immatZMax": 4.15
      }
    }
    """;

    private static AircraftLiveryCatalog BuildSampleCatalog()
    {
        var cat = new AircraftLiveryCatalog();
        cat.LoadMarkingsJson(SampleMarkingsJson);
        cat.LoadImmatriculationsJson(SampleImmatJson);
        cat.LoadAircraftLiveryJson("bf109-g6", SampleBf109Json);
        return cat;
    }

    [Fact]
    public void SelectionConfigStringRoundTripsAndSanitizes()
    {
        var input = new AircraftLiverySelection(
            "RLM-74-75-76-Standard ",
            " slovak-snp-1944",
            "custom",
            " sk-44!! ",
            "YELLOW");
        string encoded = input.ToConfigString();
        Assert.Equal("rlm-74-75-76-standard|slovak-snp-1944|custom|SK-44|yellow", encoded);
        Assert.True(AircraftLiverySelection.TryParseConfigString(encoded, out AircraftLiverySelection parsed));
        Assert.Equal("rlm-74-75-76-standard", parsed.CamouflageId);
        Assert.Equal("slovak-snp-1944", parsed.MarkingsId);
        Assert.Equal("custom", parsed.ImmatriculationId);
        Assert.Equal("SK-44", parsed.CustomCode);
        Assert.Equal("yellow", parsed.CustomColor);
    }

    [Fact]
    public void CatalogResolvesIndependentLayersAndFallsBackOnUnknownIds()
    {
        AircraftLiveryCatalog cat = BuildSampleCatalog();
        Assert.True(cat.TryResolve("bf109-g6",
            new AircraftLiverySelection("winter-whitewash", "slovak-snp-1944", "snp-white-2-bozik"),
            out ResolvedAircraftLivery snp));
        Assert.Equal("winter-whitewash", snp.Camouflage.Id);
        Assert.Equal("slovak-snp-1944", snp.Markings.Id);
        Assert.Equal("2", snp.LeadingText);
        Assert.Equal("161742", snp.FinSerial);

        // Unknown IDs cleanly fall back to aircraft defaults without throwing.
        Assert.True(cat.TryResolve("bf109-g6",
            new AircraftLiverySelection("does-not-exist", "bogus", "nope"),
            out ResolvedAircraftLivery fallback));
        Assert.Equal("rlm-74-75-76-standard", fallback.Camouflage.Id);
        Assert.Equal("luftwaffe-1944", fallback.Markings.Id);
        Assert.Equal("lw-yellow-7-ii", fallback.Immatriculation.Id);

        // Custom code splits hyphenated squadron codes around the fuselage insignia.
        Assert.True(cat.TryResolve("bf109-g6",
            new AircraftLiverySelection("rlm-74-75-76-standard", "slovak-snp-1944", "custom", "B-530", "red"),
            out ResolvedAircraftLivery custom));
        Assert.Equal("B", custom.LeadingText);
        Assert.Equal("530", custom.TrailingText);
        Assert.Equal("", custom.FinSerial);
    }

    [Fact]
    public void GlyphRasterizerIsDeterministicAndNonMirroredAcrossPortAndStarboard()
    {
        AircraftLiveryCatalog cat = BuildSampleCatalog();
        Assert.True(cat.TryResolve("bf109-g6",
            new AircraftLiverySelection("rlm-74-75-76-standard", "luftwaffe-1944", "lw-yellow-7-ii"),
            out ResolvedAircraftLivery resolved));

        Assert.True(AircraftLiveryGlyphRasterizer.TryRasterize(resolved, out byte[] first));
        Assert.True(AircraftLiveryGlyphRasterizer.TryRasterize(resolved, out byte[] second));
        Assert.Equal(SHA256.HashData(first), SHA256.HashData(second));

        // Verify ink exists in all three bands (port, starboard, fin Werknummer).
        Assert.True(CountOpaquePixels(first, 0, 200) > 2000);
        Assert.True(CountOpaquePixels(first, 200, 400) > 2000);
        Assert.True(CountOpaquePixels(first, 400, 512) > 500);

        // Verify asymmetric digit '7' is NOT horizontally mirrored on the starboard side:
        // top bar of '7' sits across the glyph width while diagonal drops from top-right to bottom-left,
        // so the centroid X of the lower third of the leading '7' must sit LEFT of the top-third centroid
        // on BOTH the port band (left half of strip) and starboard band (right half of strip).
        double portTopX = AlphaCentroidX(first, 0, 512, 30, 80);
        double portBotX = AlphaCentroidX(first, 0, 512, 120, 175);
        double stbdTopX = AlphaCentroidX(first, 512, 1024, 230, 280);
        double stbdBotX = AlphaCentroidX(first, 512, 1024, 320, 375);
        Assert.True(portBotX < portTopX, $"Port '7' should lean left-to-right (top={portTopX:F1}, bot={portBotX:F1})");
        Assert.True(stbdBotX < stbdTopX, $"Starboard '7' must not be mirrored (top={stbdTopX:F1}, bot={stbdBotX:F1})");
    }

    [Fact]
    public void NetProtocolLiveryPacketRoundTripsAndRejectsMalformedInput()
    {
        var sel = new AircraftLiverySelection(
            "rlm-74-75-76-heavy-mottle", "slovak-snp-1944", "snp-white-2-bozik");
        byte[] packet = NetProtocol.EncodePlayerLivery(7, sel);
        Assert.Equal(NetProtocol.TypePlayerLivery, packet[0]);

        Assert.True(NetProtocol.TryDecodePlayerLivery(packet, out byte peerId, out AircraftLiverySelection decoded));
        Assert.Equal(7, peerId);
        Assert.Equal(sel.Normalized(), decoded);

        // Truncated or control-char payloads must be rejected.
        Assert.False(NetProtocol.TryDecodePlayerLivery(new byte[] { NetProtocol.TypePlayerLivery, 1, 5 }, out _, out _));
        byte[] bad = (byte[])packet.Clone();
        bad[4] = 0x0A; // newline control byte
        Assert.False(NetProtocol.TryDecodePlayerLivery(bad, out _, out _));
    }

    [Fact]
    public void ProceduralFleetCamoTwinFinAndOriginalBakedResolveCleanly()
    {
        const string lancasterJson = """
        {
          "aircraftId": "lancaster-b1",
          "defaultCamouflage": "raf-night-bomber",
          "defaultMarkings": "luftwaffe-1944",
          "defaultImmatriculation": "lw-yellow-7-ii",
          "camouflages": [
            {
              "id": "raf-night-bomber",
              "displayName": "Bomber Command Night",
              "era": "1941-1945",
              "pattern": "night_bomber",
              "colorAHex": "#3D4933",
              "colorBHex": "#64533C",
              "lowerHex": "#1A1B1E",
              "demarcationHeight": 0.38,
              "patternSoftness": 0.08,
              "extraTrim": "dday-lower"
            },
            {
              "id": "original-baked",
              "displayName": "Original Shipped 4K Paint",
              "pattern": "original",
              "useOriginalTexture": true
            }
          ],
          "placement": {
            "wingAbsX": 11.36,
            "wingZ": 0.64,
            "finAbsXCenter": 5.03,
            "fuseAbsXCenter": 0.0,
            "allowFuselageMarkings": true,
            "allowFinMarkings": true,
            "airframeHalfSpan": 15.55,
            "airframeNoseZ": -6.64,
            "airframeTailZ": 12.91,
            "airframeWingY": 0.45,
            "spinnerZTip": 0.0,
            "spinnerZBack": 0.0
          }
        }
        """;

        AircraftLiveryCatalog cat = BuildSampleCatalog();
        cat.LoadAircraftLiveryJson("lancaster-b1", lancasterJson);

        Assert.True(cat.TryResolve("lancaster-b1", AircraftLiverySelection.Empty, out ResolvedAircraftLivery night));
        Assert.Equal("raf-night-bomber", night.Camouflage.Id);
        Assert.Equal("night_bomber", night.Camouflage.Pattern);
        Assert.Equal("dday-lower", night.Camouflage.ExtraTrim);
        Assert.Equal("", night.Camouflage.TextureFile);
        Assert.False(night.Camouflage.UseOriginalTexture);
        Assert.Equal(5.03, night.Placement.FinAbsXCenter, 3);
        Assert.Equal(15.55, night.Placement.AirframeHalfSpan, 3);

        // Night bomber fin serial renders light ink (high luminance) instead of black-on-black.
        Assert.True(AircraftLiveryGlyphRasterizer.TryRasterize(night, out byte[] rgba));
        int brightFinPx = 0;
        for (int y = 400; y < 512; y++)
        {
            int row = y * AircraftLiveryGlyphRasterizer.StripWidth;
            for (int x = 0; x < AircraftLiveryGlyphRasterizer.StripWidth; x++)
            {
                int idx = (row + x) * 4;
                if (rgba[idx + 3] > 200 && rgba[idx] > 170)
                {
                    brightFinPx++;
                }
            }
        }
        Assert.True(brightFinPx > 300, $"Night-bomber fin serial should render bright ink (got {brightFinPx} px)");

        // Original baked resolves with UseOriginalTexture == true and empty texture file.
        Assert.True(cat.TryResolve("lancaster-b1",
            new AircraftLiverySelection("original-baked", "none", "none"),
            out ResolvedAircraftLivery orig));
        Assert.True(orig.Camouflage.UseOriginalTexture);
        Assert.Equal("", orig.Camouflage.TextureFile);
    }

    private static int CountOpaquePixels(byte[] rgba, int y0, int y1)
    {
        int count = 0;
        for (int y = y0; y < y1; y++)
        {
            int row = y * AircraftLiveryGlyphRasterizer.StripWidth;
            for (int x = 0; x < AircraftLiveryGlyphRasterizer.StripWidth; x++)
            {
                if (rgba[(row + x) * 4 + 3] > 64)
                {
                    count++;
                }
            }
        }

        return count;
    }

    private static double AlphaCentroidX(byte[] rgba, int x0, int x1, int y0, int y1)
    {
        double sumX = 0.0;
        double sumW = 0.0;
        for (int y = y0; y < y1; y++)
        {
            int row = y * AircraftLiveryGlyphRasterizer.StripWidth;
            for (int x = x0; x < x1; x++)
            {
                byte a = rgba[(row + x) * 4 + 3];
                if (a > 64)
                {
                    sumX += x * a;
                    sumW += a;
                }
            }
        }

        return sumW > 0.0 ? sumX / sumW : 0.0;
    }
}
