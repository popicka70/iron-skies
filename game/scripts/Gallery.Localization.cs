using Godot;

namespace IronSkies.Game;

public sealed partial class Gallery : Node3D
{
    private static string LocalizedGalleryViewName(string viewName) => viewName switch
    {
        "Front" => LocalizationService.Tr("gallery.view.front"),
        "Rear" => LocalizationService.Tr("gallery.view.rear"),
        "Starboard side" => LocalizationService.Tr("gallery.view.starboard"),
        "Port side" => LocalizationService.Tr("gallery.view.port"),
        "Top" => LocalizationService.Tr("gallery.view.top"),
        "Front 3/4 high" => LocalizationService.Tr("gallery.view.front_34_high"),
        "Rear 3/4 high" => LocalizationService.Tr("gallery.view.rear_34_high"),
        "Front 3/4 low" => LocalizationService.Tr("gallery.view.front_34_low"),
        "Rear 3/4 low" => LocalizationService.Tr("gallery.view.rear_34_low"),
        _ => viewName,
    };

    private static string LocalizedGalleryNation(string nation) => nation switch
    {
        "RAF (United Kingdom)" => LocalizationService.Tr("gallery.nation.raf"),
        "USAAF (United States)" => LocalizationService.Tr("gallery.nation.usaaf"),
        "Luftwaffe (Germany)" => LocalizationService.Tr("gallery.nation.luftwaffe"),
        "Regia Aeronautica (Italy)" => LocalizationService.Tr("single.service.ww2_italy"),
        "Allied" => LocalizationService.Tr("gallery.nation.allied"),
        "Unknown" => LocalizationService.Tr("gallery.nation.unknown"),
        _ => nation,
    };

    private static string LocalizedGalleryPowerplant(GalleryAircraftSpecCard card)
    {
        string kind = card.IsJet
            ? LocalizationService.Tr("gallery.powerplant.turbojet")
            : LocalizationService.Tr("gallery.powerplant.piston");
        return $"{card.EngineCount}× {kind}";
    }

    private static string LocalizedGalleryArmament(string armament) =>
        armament == "None (fixed forward)"
            ? LocalizationService.Tr("gallery.armament.none")
            : armament;

    private string FormatLocalizedModeBadge()
    {
        GalleryLightingPresetInfo lighting = GalleryShowcaseModel.GetLightingPreset(_timePreset);
        string lightLabel = _timePreset switch
        {
            GalleryTimePreset.Dusk => LocalizationService.Tr("gallery.light.dusk"),
            GalleryTimePreset.Night => LocalizationService.Tr("gallery.light.night"),
            _ => LocalizationService.Tr("gallery.light.midday"),
        };
        string viewState = _cockpitMode
            ? LocalizationService.Tr("gallery.mode.cockpit")
            : LocalizationService.Tr("gallery.mode.exterior");
        string demoState = _demoMode
            ? LocalizationService.Tr("gallery.mode.demo")
            : LocalizationService.Tr("gallery.mode.static");
        string gearState = _gearRetracted
            ? LocalizationService.Tr("gallery.mode.gear_up")
            : LocalizationService.Tr("gallery.mode.gear_down");
        string flapState = _flapsExtended
            ? $" · {LocalizationService.Tr("gallery.mode.flaps_down")}"
            : "";
        return $"{lightLabel} ({lighting.ClockLabel}) · {viewState} · {demoState} · {gearState}{flapState}";
    }
}
