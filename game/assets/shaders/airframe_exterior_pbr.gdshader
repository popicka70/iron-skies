shader_type spatial;
render_mode diffuse_burley, specular_schlick_ggx, cull_back;

// Fleet-wide layered exterior airframe PBR shader — intact LOD0 variant (Spec 0080).
// Protected project-original shader (ADR-0015). All rights reserved — never label CC BY.
//
// Keeps cull_back and zero discard for full hardware Early-Z and clean compatibility with
// exterior_hull_inside.gdshader (NextPass) and double-sided skin twins (skin_closure.py),
// while supporting non-detaching battle scorching/oil wash with zero material swap.
#include "res://assets/shaders/airframe_pbr_core.gdshaderinc"
