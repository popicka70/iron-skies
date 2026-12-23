#include "atmosphere.gdshaderinc"

uniform vec3 sun_direction = vec3(-0.426, 0.669, 0.609);
uniform vec3 sun_color : source_color = vec3(1.0, 0.94, 0.82);
uniform float sun_energy = 1.4;
uniform vec3 sky_top : source_color = vec3(0.16, 0.34, 0.66);
uniform vec3 sky_horizon : source_color = vec3(0.68, 0.76, 0.84);

float river_fresnel(float cosine) {
    float grazing = 1.0 - clamp(cosine, 0.0, 1.0);
    float squared = grazing * grazing;
    return 0.02 + 0.98 * squared * squared * grazing;
}

vec3 river_sky(vec3 reflected) {
    if (atmo_range.w > 0.75) {
        return atmo_mirrored(reflected);
    }
    return mix(sky_horizon, sky_top, pow(clamp(reflected.y, 0.0, 1.0), 0.45));
}
