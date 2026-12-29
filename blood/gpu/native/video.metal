// Colours of video and HDR, ported from `crates/gpu/src/video.wgsl`, adapted from FilmCraft fed0f42,
// crates/gpu/composite.wgsl and crates/color/transform.rs (MIT OR Apache-2.0). See THIRD_PARTY_NOTICES.
#include <metal_stdlib>
using namespace metal;

// As `Frame.numbers` in `gpu.blood` writes it.
struct Numbers {
    float4 range; // of the brightness: from, how much; then of the colours
    float4 yuv;   // Kr, Kb, what 1 is as a number, transfer
    float4 color; // BT.2020 primaries, peak in cd/m²
    float4 crop;  // x, y, width, height
};

struct Corner { float4 at [[position]]; float2 uv; };

vertex Corner corner(uint i [[vertex_id]]) {
    const float2 corners[6] = { { 0, 0 }, { 1, 0 }, { 0, 1 }, { 0, 1 }, { 1, 0 }, { 1, 1 } };
    float2 uv = corners[i];
    return { float4(uv.x * 2.0 - 1.0, 1.0 - uv.y * 2.0, 0.0, 1.0), uv };
}

// `at` is in samples. Only those from `lo` to `hi` are read, so what isn't shown never gets in at the edges. The chip
// itself mixes with few bits, which shows once HDR is mapped.
static float4 sample(texture2d<float> plane, float2 at, int2 lo, int2 hi) {
    float2 p = at - 0.5;
    int2 i = int2(floor(p));
    float2 f = fract(p);
    float4 a = plane.read(uint2(clamp(i, lo, hi)));
    float4 b = plane.read(uint2(clamp(i + int2(1, 0), lo, hi)));
    float4 c = plane.read(uint2(clamp(i + int2(0, 1), lo, hi)));
    float4 d = plane.read(uint2(clamp(i + int2(1, 1), lo, hi)));
    return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}

static float3 srgb_to_linear(float3 v) { return select(pow((v + 0.055) / 1.055, float3(2.4)), v / 12.92, v <= float3(0.04045)); }

// SMPTE ST 2084, where 1 is 10,000 cd/m².
static float pq(float e) {
    float p = pow(max(e, 0.0), 1.0 / 78.84375);
    return pow(max(p - 0.8359375, 0.0) / (18.8515625 - 18.6875 * p), 1.0 / 0.1593017578125);
}

static float pq_inv(float y) {
    float p = pow(clamp(y, 0.0, 1.0), 0.1593017578125);
    return pow((0.8359375 + 18.8515625 * p) / (1.0 + 18.6875 * p), 78.84375);
}

static float3 hlg_inv(float3 e) { return select((exp((e - 0.55991073) / 0.17883277) + 0.28466892) / 12.0, e * e / 3.0, e <= float3(0.5)); }

// ITU-R BT.2390-11, 5.4.1, for a screen of 203 cd/m² whose black is 0.
static float eetf(float nits, float peak) {
    const float screen = 203.0;
    if (screen >= peak || nits <= 0.0) return clamp(nits, 0.0, max(peak, screen));
    float most = pq_inv(peak / 10000.0);
    float e1 = min(pq_inv(nits / 10000.0) / most, 1.0);
    float end = pq_inv(screen / 10000.0) / most;
    float knee = 1.5 * end - 0.5;
    float e2 = e1;
    if (e1 >= knee) {
        float t = (e1 - knee) / (1.0 - knee);
        float t2 = t * t, t3 = t2 * t;
        e2 = (2.0 * t3 - 3.0 * t2 + 1.0) * knee + (t3 - 2.0 * t2 + t) * (1.0 - knee) + (-2.0 * t3 + 3.0 * t2) * end;
    }
    return pq(e2 * most) * 10000.0;
}

static float3 display(float3 rgb, constant Numbers &n) {
    float3 v = clamp(rgb, float3(0.0), float3(1.0));
    uint curve = uint(n.yuv.w);
    bool wide = n.color.x > 0.5;
    float3 c = pow(v, float3(2.4)); // BT.1886
    if (curve == 1) c = srgb_to_linear(v);
    if (curve == 2) c = float3(pq(v.r), pq(v.g), pq(v.b)) * (10000.0 / 203.0);
    if (curve == 3) {
        c = hlg_inv(v);
        float3 weights = wide ? float3(0.2627, 0.6780, 0.0593) : float3(0.2126, 0.7152, 0.0722);
        c *= (1000.0 / 203.0) * pow(max(dot(weights, c), 0.0), 0.2);
    }
    if (wide) {
        // BT.2087: from BT.2020 to BT.709.
        c = float3(dot(float3(1.660491, -0.587641, -0.072850), c), dot(float3(-0.124550, 1.132900, -0.008349), c), dot(float3(-0.018151, -0.100579, 1.118730), c));
    }
    if (curve >= 2) {
        float m = max(max(c.r, c.g), c.b);
        if (m > 0.0) {
            float nits = m * 203.0;
            if (nits >= n.color.y) c /= m;
            else if (nits > 1e-6) c *= eetf(nits, n.color.y) / nits;
        }
    }
    // Colours this screen doesn't have lose saturation, and keep their brightness.
    float least = min(min(c.r, c.g), c.b);
    if (least < 0.0) {
        float y = dot(float3(0.2126, 0.7152, 0.0722), c);
        c = y <= 0.0 ? float3(0.0) : max(y + (c - y) * (y / (y - least)), float3(0.0));
    }
    return clamp(c, float3(0.0), float3(1.0));
}

// The picture that is drawn into turns the result into sRGB.
fragment float4 color(Corner in [[stage_in]], constant Numbers &n [[buffer(0)]], texture2d<float> brightness [[texture(0)]], texture2d<float> colors [[texture(1)]]) {
    float2 at = n.crop.xy + in.uv * n.crop.zw;
    int2 lo = int2(n.crop.xy);
    int2 hi = int2(n.crop.xy + n.crop.zw) - 1;
    float yc = sample(brightness, at, lo, hi).r * n.yuv.z;
    // Colour k belongs to the samples 2k and 2k + 1.
    float2 uv = sample(colors, at * 0.5, lo / 2, hi / 2).rg * n.yuv.z;
    float y = (yc - n.range.x) / n.range.y;
    float2 cbcr = (uv - n.range.z) / n.range.w;
    float r = y + 2.0 * (1.0 - n.yuv.x) * cbcr.y;
    float b = y + 2.0 * (1.0 - n.yuv.y) * cbcr.x;
    float g = (y - n.yuv.x * r - n.yuv.y * b) / (1.0 - n.yuv.x - n.yuv.y);
    return float4(display(float3(r, g, b), n), 1.0);
}
