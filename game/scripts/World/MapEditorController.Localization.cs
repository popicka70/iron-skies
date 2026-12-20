using System.Globalization;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

public sealed partial class MapEditorController
{
    private void SyncToolbarLocalizedLabels()
    {
        if (_placeBtn is not null) _placeBtn.Text = LocalizationService.Tr("map_editor.tool.place");
        if (_removeBtn is not null) _removeBtn.Text = LocalizationService.Tr("map_editor.tool.remove");
        if (_paintBtn is not null) _paintBtn.Text = LocalizationService.Tr("map_editor.tool.paint");
        if (_undoBtn is not null) _undoBtn.Text = LocalizationService.Tr("map_editor.undo");
        if (_redoBtn is not null) _redoBtn.Text = LocalizationService.Tr("map_editor.redo");
        if (_clearBtn is not null) _clearBtn.Text = LocalizationService.Tr("map_editor.clear");
    }

    private string FormatLocalizedStatusBar()
    {
        string activeItem = _model.ActiveTool == MapEditorTool.PaintGround
            ? LocalizedBrushName(_model.SelectedBrush)
            : LocalizedPlaceableName(_model.SelectedKind);
        string dirtyStr = _model.IsDirty
            ? LocalizationService.Tr("map_editor.status.unsaved")
            : LocalizationService.Tr("map_editor.status.saved");
        string title = LocalizationService.Tr("map_editor.title");
        string toolName = LocalizedToolName(_model.ActiveTool);
        string hint = LocalizationService.Tr("map_editor.hint");
        string coords = LocalizationService.TrFormat(
            "map_editor.status.coords",
            _hoverEast.ToString("F0", CultureInfo.InvariantCulture),
            _hoverNorth.ToString("F0", CultureInfo.InvariantCulture),
            _hoverElev.ToString("F1", CultureInfo.InvariantCulture));
        string counts = LocalizationService.Tr(
            "map_editor.status.counts",
            _model.ObjectCount,
            _model.GroundPatchCount);
        return $"{title}  |  {toolName}: {activeItem}  |  {coords}  |  {counts}  |  {dirtyStr}  |  {_statusMessage}  |  {hint}";
    }

    private static string LocalizedToolName(MapEditorTool tool) => tool switch
    {
        MapEditorTool.PlaceObject => LocalizationService.Tr("map_editor.tool_name.place"),
        MapEditorTool.RemoveObject => LocalizationService.Tr("map_editor.tool_name.remove"),
        MapEditorTool.PaintGround => LocalizationService.Tr("map_editor.tool_name.paint"),
        _ => MapEditorModel.DisplayName(tool),
    };

    private static string LocalizedPlaceableName(EditorPlaceableKind kind) => kind switch
    {
        EditorPlaceableKind.Revetment => LocalizationService.Tr("map_editor.obj.revetment"),
        EditorPlaceableKind.FuelDrums => LocalizationService.Tr("map_editor.obj.fuel_drums"),
        EditorPlaceableKind.Bowser => LocalizationService.Tr("map_editor.obj.bowser"),
        EditorPlaceableKind.SandbagPit => LocalizationService.Tr("map_editor.obj.sandbag_pit"),
        EditorPlaceableKind.CrateStack => LocalizationService.Tr("map_editor.obj.crate_stack"),
        EditorPlaceableKind.MarkerPost => LocalizationService.Tr("map_editor.obj.marker_post"),
        EditorPlaceableKind.TreeCluster => LocalizationService.Tr("map_editor.obj.tree_cluster"),
        EditorPlaceableKind.Barricade => LocalizationService.Tr("map_editor.obj.barricade"),
        _ => MapEditorModel.DisplayName(kind),
    };

    private static string LocalizedBrushName(GroundBrushKind brush) => brush switch
    {
        GroundBrushKind.Dirt => LocalizationService.Tr("map_editor.brush.dirt"),
        GroundBrushKind.Gravel => LocalizationService.Tr("map_editor.brush.gravel"),
        GroundBrushKind.Concrete => LocalizationService.Tr("map_editor.brush.concrete"),
        GroundBrushKind.Scorch => LocalizationService.Tr("map_editor.brush.scorch"),
        GroundBrushKind.Crater => LocalizationService.Tr("map_editor.brush.crater"),
        GroundBrushKind.Grass => LocalizationService.Tr("map_editor.brush.grass"),
        _ => MapEditorModel.DisplayName(brush),
    };
}
