shader_type spatial;
render_mode diffuse_burley, specular_schlick_ggx, cull_disabled;

// Fleet-wide layered exterior airframe PBR + battle-damage fracture shader (Spec 0080 / Spec 0071).
// Protected project-original shader (ADR-0015). All rights reserved — never label CC BY.
//
// Shares airframe_pbr_core.gdshaderinc with airframe_exterior_pbr.gdshader for bit-identical
// paint, bare-metal, waviness, weathering, and rain response across intact LOD0, decimated
// LOD1/LOD2 (cull_disabled), and severed battle-damaged airframes with zero shader-compile hitch.
#define AIRFRAME_FRACTURE_CUTS
#include "res://assets/shaders/airframe_pbr_core.gdshaderinc"
