// World structures (spec 0009, ADR-0011). One shader body for instanced kit buildings
// (StructureKit unit meshes in a MultiMesh) and baked meshes (extruded footprints,
// L2 block prisms). Facades are procedural: palette colours, window grid by style,
// half-timbering; normals are flat from screen-space derivatives. LOD bands
// cross-fade per pixel by camera distance with a dither (no transparent pass).
//
// Instanced:  INSTANCE_CUSTOM.x = roof height (m); INSTANCE_CUSTOM.y = scorch [0..1];
//             COLOR = (wall, roof, style, seed)/15.
//             UV2 = (inset half-widths, rise) for roof vertices, 0 for intact walls,
//                   negative UV2.x = interior/ash char factor for damaged kit meshes.
// Baked:      UV = (metres along wall, metres above base); UV2 = (body top m, scorch [0..1]);
//             COLOR as above.
//
// Double-sided variant for extruded footprints, L2 block prisms, and open damaged shells.
shader_type spatial;
render_mode cull_disabled, diffuse_burley, specular_schlick_ggx;

#include "structure_common.gdshaderinc"
