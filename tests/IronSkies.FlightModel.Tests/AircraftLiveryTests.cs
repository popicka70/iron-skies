using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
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

    [Fact]
    public void HistoricalFilterRestrictsShippedFleetAndCoercesWithoutDeadEnds()
    {
        AircraftLiveryCatalog cat = LoadShippedCatalog(out List<string> aircraftIds);
        Assert.True(aircraftIds.Count >= 52, $"Expected >= 52 shipped aircraft, found {aircraftIds.Count}");

        // 1. Every shipped aircraft's default selection must satisfy the historical filter,
        //    and every allowed marking must have >= 1 valid camo and >= 1 valid immatriculation.
        foreach (string ac in aircraftIds)
        {
            Assert.True(cat.TryGetAircraft(ac, out AircraftLiveryConfig cfg));
            Assert.True(
                cat.IsSelectionHistoricallyValid(ac, cfg.DefaultSelection),
                $"{ac}: default selection {cfg.DefaultSelection} failed historical filter");
            Assert.Equal(cfg.DefaultSelection, cat.CoerceSelection(ac, AircraftLiverySelection.Empty, historicalOnly: true));

            IReadOnlyList<LiveryMarkingsEntry> allowedMarks = cat.GetAllowedMarkings(ac, historicalOnly: true);
            Assert.True(allowedMarks.Count >= 2, $"{ac} should allow at least primary nation + none");
            Assert.Contains(allowedMarks, m => m.Id == "none");

            foreach (LiveryMarkingsEntry mark in allowedMarks)
            {
                IReadOnlyList<LiveryCamouflageEntry> camos = cat.GetAllowedCamouflages(ac, mark.Id, historicalOnly: true);
                IReadOnlyList<LiveryImmatriculationEntry> immats = cat.GetAllowedImmatriculations(ac, mark.Id, historicalOnly: true);
                Assert.True(camos.Count >= 1, $"{ac}/{mark.Id} produced 0 allowed camouflages");
                Assert.True(immats.Count >= 1, $"{ac}/{mark.Id} produced 0 allowed immatriculations");
            }
        }

        // 2. Bf 109 G-6: allows Axis/Slovak/Export operators, hides RAF/USAAF/VVS/WW1;
        //    switching from Luftwaffe Desert Sand to Slovak SNP coerces both camo and immatriculation.
        IReadOnlyList<LiveryMarkingsEntry> g6Marks = cat.GetAllowedMarkings("bf109-g6", historicalOnly: true);
        Assert.Contains(g6Marks, m => m.Id == "luftwaffe-1944");
        Assert.Contains(g6Marks, m => m.Id == "slovak-snp-1944");
        Assert.Contains(g6Marks, m => m.Id == "swiss-1944");
        Assert.DoesNotContain(g6Marks, m => m.Id == "raf-1944");
        Assert.DoesNotContain(g6Marks, m => m.Id == "usaaf-1944");
        Assert.DoesNotContain(g6Marks, m => m.Id == "ww1-german-1917");

        IReadOnlyList<LiveryCamouflageEntry> g6SnpCamos = cat.GetAllowedCamouflages("bf109-g6", "slovak-snp-1944", historicalOnly: true);
        Assert.Contains(g6SnpCamos, c => c.Id == "rlm-74-75-76-heavy-mottle");
        Assert.Contains(g6SnpCamos, c => c.Id == "winter-whitewash");
        Assert.DoesNotContain(g6SnpCamos, c => c.Id == "rlm-79-78-sand");
        Assert.DoesNotContain(g6SnpCamos, c => c.Id == "rlm-02-71-65-bof");

        IReadOnlyList<LiveryImmatriculationEntry> g6SnpImmats = cat.GetAllowedImmatriculations("bf109-g6", "slovak-snp-1944", historicalOnly: true);
        Assert.Contains(g6SnpImmats, i => i.Id == "snp-white-2-bozik");
        Assert.Contains(g6SnpImmats, i => i.Id == "none");
        Assert.Contains(g6SnpImmats, i => i.Id == "custom");
        Assert.DoesNotContain(g6SnpImmats, i => i.Id == "lw-yellow-7-ii");
        Assert.DoesNotContain(g6SnpImmats, i => i.Id == "raf-du-n-cz312");

        AircraftLiverySelection coercedSnp = cat.CoerceSelection(
            "bf109-g6",
            new AircraftLiverySelection("rlm-79-78-sand", "slovak-snp-1944", "lw-yellow-7-ii"),
            historicalOnly: true);
        Assert.Equal("slovak-snp-1944", coercedSnp.MarkingsId);
        Assert.Equal("rlm-74-75-76-standard", coercedSnp.CamouflageId);
        Assert.Equal("snp-white-2-bozik", coercedSnp.ImmatriculationId);

        // Explicit "none" and "custom" immatriculations are preserved across valid marking switches.
        AircraftLiverySelection keptNone = cat.CoerceSelection(
            "bf109-g6",
            new AircraftLiverySelection("rlm-74-75-76-standard", "slovak-snp-1944", "none"),
            historicalOnly: true);
        Assert.Equal("none", keptNone.ImmatriculationId);

        AircraftLiverySelection keptCustom = cat.CoerceSelection(
            "bf109-g6",
            new AircraftLiverySelection("rlm-74-75-76-standard", "slovak-snp-1944", "custom", "SK-44", "white"),
            historicalOnly: true);
        Assert.Equal("custom", keptCustom.ImmatriculationId);
        Assert.Equal("SK-44", keptCustom.CustomCode);

        // 3. Spitfire Mk IX: excludes Luftwaffe/WW1, 1940 BoB camo, and bomber/Mosquito codes.
        Assert.DoesNotContain(cat.GetAllowedMarkings("spitfire-mk9", true), m => m.Id == "luftwaffe-1944");
        Assert.DoesNotContain(cat.GetAllowedCamouflages("spitfire-mk9", "raf-1944", true), c => c.Id == "raf-bob-temperate");
        IReadOnlyList<LiveryImmatriculationEntry> spitImmats = cat.GetAllowedImmatriculations("spitfire-mk9", "raf-1944", true);
        Assert.Contains(spitImmats, i => i.Id == "raf-du-n-cz312");
        Assert.DoesNotContain(spitImmats, i => i.Id == "raf-po-s-bomber");
        Assert.DoesNotContain(spitImmats, i => i.Id == "raf-eg-f");

        // 4. P-39Q Lend-Lease: VVS markings unlock VVS Lend-Lease camo + VVS codes; USAAF hides VVS Lend-Lease camo.
        Assert.DoesNotContain(cat.GetAllowedCamouflages("p39q", "usaaf-1944", true), c => c.Id == "usaaf-vvs-lend-lease");
        Assert.Contains(cat.GetAllowedCamouflages("p39q", "vvs-1943", true), c => c.Id == "usaaf-vvs-lend-lease");
        AircraftLiverySelection coercedVvsP39 = cat.CoerceSelection(
            "p39q",
            new AircraftLiverySelection("usaaf-olive-drab", "vvs-1943", "usaaf-vf-t"),
            historicalOnly: true);
        Assert.Equal("vvs-white-14", coercedVvsP39.ImmatriculationId);

        // 5. WW1 isolation, WW1/WW2 field-mod camos (Spec 0181) & Ho 229 flying-wing rule.
        IReadOnlyList<LiveryMarkingsEntry> dr1Marks = cat.GetAllowedMarkings("fokker-dr1", true);
        Assert.Equal(2, dr1Marks.Count);
        Assert.Contains(dr1Marks, m => m.Id == "ww1-german-1917");
        Assert.Contains(cat.GetAllowedImmatriculations("fokker-dr1", "ww1-german-1917", true), i => i.Id == "ww1-jasta11-425");
        Assert.Contains(cat.GetAllowedCamouflages("fokker-dr1", "ww1-german-1917", true), c => c.Id == "ww1-jasta4-udet-lo" && c.Pattern == "ww1_dazzle_stripes");
        Assert.Contains(cat.GetAllowedCamouflages("fokker-dr1", "ww1-german-1917", true), c => c.Id == "ww1-richthofen-crimson" && c.Pattern == "ww1_doped_linen");
        Assert.Contains(cat.GetAllowedCamouflages("albatros-dva", "ww1-german-1917", true), c => c.Id == "ww1-albatros-plywood-lozenge" && c.Pattern == "ww1_lozenge" && c.ExtraTrim == "plywood-hull");
        Assert.Contains(cat.GetAllowedCamouflages("nieuport-17", "ww1-french-1916", true), c => c.Id == "ww1-nieuport-aluminum-dope" && c.Pattern == "ww1_aluminum_dope" && !c.IsBareMetal);
        Assert.Contains(cat.GetAllowedCamouflages("sopwith-camel", "ww1-rfc-1917", true), c => c.Id == "ww1-rfc-pc10-linen" && c.Pattern == "ww1_doped_linen");
        Assert.DoesNotContain(cat.GetAllowedCamouflages("nieuport-17", "ww1-french-1916", true), c => c.Id == "ww1-camel-209sqn-brown");
        Assert.Contains(cat.GetAllowedCamouflages("fw190-d9", "luftwaffe-1944", true), c => c.Id == "lw-jv44-papagei-red-belly" && c.ExtraTrim == "jv44-belly");
        Assert.Contains(cat.GetAllowedCamouflages("spitfire-mk2a", "raf-1940", true), c => c.Id == "raf-bob-black-white-belly" && c.ExtraTrim == "bob-black-white-belly");
        Assert.True(cat.GetAllowedCamouflages("p47b", "usaaf-1942", true).Count >= 10);

        IReadOnlyList<LiveryImmatriculationEntry> ho229Immats = cat.GetAllowedImmatriculations("ho229-v3", "luftwaffe-1944", true);
        Assert.Single(ho229Immats);
        Assert.Equal("none", ho229Immats[0].Id);

        // 6. Unfiltered mode (historicalOnly: false) unlocks the complete catalog freely.
        Assert.Equal(cat.Markings.Count, cat.GetAllowedMarkings("bf109-g6", historicalOnly: false).Count);
        Assert.Equal(cat.Immatriculations.Count, cat.GetAllowedImmatriculations("ho229-v3", "luftwaffe-1944", historicalOnly: false).Count);
        Assert.True(cat.TryGetAircraft("bf109-g6", out AircraftLiveryConfig g6Cfg));
        Assert.Equal(g6Cfg.Camouflages.Count, cat.GetAllowedCamouflages("bf109-g6", "slovak-snp-1944", historicalOnly: false).Count);
        AircraftLiverySelection sandbox = cat.CoerceSelection(
            "spitfire-mk9",
            new AircraftLiverySelection("raf-bob-temperate", "luftwaffe-1944", "lw-yellow-7-ii"),
            historicalOnly: false);
        Assert.Equal("raf-bob-temperate", sandbox.CamouflageId);
        Assert.Equal("luftwaffe-1944", sandbox.MarkingsId);
        Assert.Equal("lw-yellow-7-ii", sandbox.ImmatriculationId);

        // 7. Spec 0194 IJA & Italian modular markings, immatriculations & zero-orphan fleet reachability.
        Assert.Contains(cat.Markings, m => m.Id == "ija-1942" && !m.HasFinRudder);
        Assert.Contains(cat.Markings, m => m.Id == "ra-1940" && m.HasFinRudder && !m.HasFuselage);
        Assert.Contains(cat.Markings, m => m.Id == "anr-1944" && !m.HasFinRudder && m.HasFuselage);
        Assert.Contains(cat.Markings, m => m.Id == "icbaf-1944" && m.HasFinRudder && m.HasFuselage);
        Assert.Contains(cat.Markings, m => m.Id == "italian-anr");

        Assert.Contains(g6Marks, m => m.Id == "ra-1940");
        Assert.Contains(g6Marks, m => m.Id == "anr-1944");
        Assert.Contains(cat.GetAllowedImmatriculations("bf109-g6", "ra-1940", true), i => i.Id == "ra-90-4");
        Assert.Contains(cat.GetAllowedImmatriculations("bf109-g6", "anr-1944", true), i => i.Id == "anr-1-12");
        Assert.Contains(cat.GetAllowedMarkings("bf109-k4", true), m => m.Id == "anr-1944");
        Assert.Contains(cat.GetAllowedImmatriculations("ju87d", "ra-1940", true), i => i.Id == "ra-278-1");
        Assert.Contains(cat.GetAllowedImmatriculations("ju88-a4", "ra-1940", true), i => i.Id == "ra-278-1");
        Assert.Contains(cat.GetAllowedImmatriculations("spitfire-mk9", "icbaf-1944", true), i => i.Id == "icbaf-51-4");
        Assert.Contains(cat.GetAllowedImmatriculations("p39q", "icbaf-1944", true), i => i.Id == "icbaf-51-4");
        Assert.Contains(cat.GetAllowedImmatriculations("a6m2", "ija-1942", true), i => i.Id == "ija-64-sentai-1");
        Assert.Contains(cat.GetAllowedImmatriculations("a6m2", "ija-1942", true), i => i.Id == "ija-50-sentai-24");
        Assert.Contains(cat.GetAllowedImmatriculations("a6m2", "ijn-1941", true), i => i.Id == "ijn-ai-208");
        Assert.Contains(cat.GetAllowedImmatriculations("a6m2", "ijn-1941", true), i => i.Id == "ijn-k-310");

        // Verify deterministic stencil rasterization on new Italian & Japanese immatriculation presets.
        Assert.True(cat.TryResolve("bf109-g6", new AircraftLiverySelection("rlm-74-75-76-standard", "ra-1940", "ra-90-4"), out ResolvedAircraftLivery ra90));
        Assert.True(AircraftLiveryGlyphRasterizer.TryRasterize(ra90, out byte[] raRgba));
        Assert.True(CountOpaquePixels(raRgba, 0, 200) > 1500);

        Assert.True(cat.TryResolve("a6m2", new AircraftLiverySelection("ijn-j3-ameiro", "ija-1942", "ija-64-sentai-1"), out ResolvedAircraftLivery ija64));
        Assert.True(AircraftLiveryGlyphRasterizer.TryRasterize(ija64, out byte[] ijaRgba));
        Assert.True(CountOpaquePixels(ijaRgba, 400, 512) > 400);
    }

    private static AircraftLiveryCatalog LoadShippedCatalog(out List<string> aircraftIds)
    {
        string? dir = AppContext.BaseDirectory;
        string? repoRoot = null;
        while (!string.IsNullOrEmpty(dir))
        {
            if (File.Exists(Path.Combine(dir, "game", "assets", "liveries", "markings.json")))
            {
                repoRoot = dir;
                break;
            }

            dir = Directory.GetParent(dir)?.FullName;
        }

        Assert.NotNull(repoRoot);
        string liveriesDir = Path.Combine(repoRoot!, "game", "assets", "liveries");
        var cat = new AircraftLiveryCatalog();
        cat.LoadMarkingsJson(File.ReadAllText(Path.Combine(liveriesDir, "markings.json")));
        cat.LoadImmatriculationsJson(File.ReadAllText(Path.Combine(liveriesDir, "immatriculations.json")));

        aircraftIds = new List<string>();
        string acRoot = Path.Combine(repoRoot!, "game", "assets", "aircraft");
        foreach (string acDir in Directory.GetDirectories(acRoot).OrderBy(p => p, StringComparer.Ordinal))
        {
            string liveryPath = Path.Combine(acDir, "livery.json");
            if (File.Exists(liveryPath))
            {
                string id = Path.GetFileName(acDir);
                cat.LoadAircraftLiveryJson(id, File.ReadAllText(liveryPath));
                aircraftIds.Add(id);
            }
        }

        return cat;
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
