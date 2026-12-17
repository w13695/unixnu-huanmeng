// nm-gpubench: native Metal GPU benchmark with Obs5Bench-style scenarios.
//
// Reimplemented from a written description of the scenarios only; numbers are
// comparable between driver stacks running this binary, not with Obs5Bench.
//
// Rules this file keeps:
//   * all shaders are compiled once at startup from kShaderSource;
//   * every pipeline, depth state, texture and buffer is created in the setup
//     phase, before the first timed loop of any scenario;
//   * a timed iteration is: create command buffer, encode, commit, wait;
//   * correctness readback happens outside the timed region.
//
// Build: scripts/nm-gpubench/build.sh    Usage: nm-gpubench --help

#import <Foundation/Foundation.h>
#import <Metal/Metal.h>

#include <mach/mach_time.h>

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <functional>
#include <memory>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

namespace {

// ============================================================================
// Shaders
// ============================================================================

const char *kShaderSource = R"MSL(
#include <metal_stdlib>
using namespace metal;

struct FsTri { float4 pos [[position]]; };

// Full-screen triangle (-1,-1) (3,-1) (-1,3); clipping trims it to the viewport.
vertex FsTri fs_tri_vs(uint vid [[vertex_id]]) {
    float2 uv = float2(float((vid << 1) & 2u), float(vid & 2u));
    FsTri o;
    o.pos = float4(uv * 2.0 - 1.0, 0.5, 1.0);
    return o;
}

// Constant colour; used with fixed-function blending (src alpha 0.5) or opaque.
fragment float4 const_fs(constant float4 &c [[buffer(0)]]) { return c; }

// Programmable blending: per-channel affine map modulo 256 of the framebuffer
// value. Bijective and non-commutative across draws, so a skipped, repeated or
// reordered draw changes every pixel.
struct FetchParams { uint4 mul; uint4 add; };
fragment float4 fetch_affine_fs(float4 fb [[color(0)]], constant FetchParams &p [[buffer(0)]]) {
    uint4 v = uint4(rint(saturate(fb) * 255.0));
    v = (v * p.mul + p.add) & 255u;
    return float4(v) * (1.0 / 255.0);
}

// Separable box blur, one direction per pass, nearest + clamp-to-edge taps.
struct BlurParams { float2 step; float2 inv_size; int radius; float inv_count; };
fragment float4 blur_fs(FsTri in [[stage_in]], texture2d<float> src [[texture(0)]],
                        constant BlurParams &p [[buffer(0)]]) {
    constexpr sampler s(coord::normalized, filter::nearest, address::clamp_to_edge);
    float4 acc = float4(0.0);
    for (int i = -p.radius; i <= p.radius; ++i)
        acc += src.sample(s, (in.pos.xy + p.step * float(i)) * p.inv_size);
    return acc * p.inv_count;
}

// Many overlapping triangles in one draw, flat colour per triangle,
// non-commutative programmable blend.
struct OrderV { float4 pos [[position]]; float4 color [[flat]]; };
vertex OrderV order_vs(uint vid [[vertex_id]],
                       const device float2 *pos [[buffer(0)]],
                       const device float4 *col [[buffer(1)]],
                       constant float2 &inv_half [[buffer(2)]]) {
    float2 p = pos[vid];
    OrderV o;
    o.pos = float4(p.x * inv_half.x - 1.0, 1.0 - p.y * inv_half.y, 0.5, 1.0);
    o.color = col[vid / 3];
    return o;
}
fragment float4 order_fs(OrderV in [[stage_in]], float4 fb [[color(0)]]) {
    return fb * 0.5 + in.color * 0.5;
}

// Cross-CB UBO sync: GPU updates UboChain in compute, then fragment reads it as constant UBO.
struct UboChain {
    uint4 state;
    float4 color;
};
kernel void ubo_step_cs(constant UboChain &in_u [[buffer(0)]],
                        device UboChain &out_u [[buffer(1)]],
                        constant uint4 &step_cfg [[buffer(2)]],
                        uint gid [[thread_position_in_grid]]) {
    if (gid > 0u) return;
    uint s0 = (in_u.state.x * 1664525u + 1013904223u) ^ step_cfg.x;
    uint s1 = (in_u.state.y * 22695477u + 1u) ^ step_cfg.y;
    uint s2 = (in_u.state.z ^ (s0 >> 7)) + step_cfg.z;
    uint s3 = in_u.state.w + 1u;
    out_u.state = uint4(s0, s1, s2, s3);
    // Keep colour at mid-code (k + 0.5) / 255 so 50% fixed-function blend stays tie-free.
    float r = (float(s0 & 254u) + 0.5f) * (1.0f / 255.0f);
    float g = (float(s1 & 254u) + 0.5f) * (1.0f / 255.0f);
    float b = (float(s2 & 254u) + 0.5f) * (1.0f / 255.0f);
    out_u.color = float4(r, g, b, 0.5f);
}
fragment float4 ubo_color_fs(constant UboChain &u [[buffer(0)]],
                             constant float4 &bias [[buffer(1)]]) {
    // bias.a selects u.color directly (bias = 0) while exercising staged constant bytes.
    return float4(u.color.rgb + bias.rgb, u.color.a);
}

// CS_IND + Tier-2 Argument Buffer compute kernels (64x1x1 and 8x8x1).
struct CsArgBuf {
    const device uint *src [[id(0)]];
    device uint *dst [[id(1)]];
    constant uint4 *params [[id(2)]];
};
inline uint cs_mix(uint v, uint k0, uint k1) {
    v ^= v >> 16;
    v *= 0x7feb352du;
    v ^= k0;
    v ^= v >> 15;
    v *= 0x846ca68bu;
    v += k1;
    v ^= v >> 16;
    return v;
}
kernel void cs_ind_argbuf_64x1(constant CsArgBuf &args [[buffer(0)]],
                               uint gid [[thread_position_in_grid]]) {
    uint4 p = args.params[0];
    if (gid >= p.x) return;
    uint v = args.src[gid];
    v = cs_mix(v, p.y ^ gid, p.z);
    v = cs_mix(v, p.w, p.y + gid);
    args.dst[gid] = v;
}
kernel void cs_ind_argbuf_8x8(constant CsArgBuf &args [[buffer(0)]],
                              uint2 gid [[thread_position_in_grid]]) {
    uint4 p = args.params[0];
    if (gid.x >= p.x || gid.y >= p.y) return;
    uint idx = gid.y * p.x + gid.x;
    uint v = args.src[idx];
    v = cs_mix(v, p.z ^ idx, p.w);
    v = cs_mix(v, p.w ^ (gid.x * 131u + gid.y * 17u), p.z);
    args.dst[idx] = v;
}
)MSL";

// ============================================================================
// Small utilities
// ============================================================================

double g_tick_ms = 0;  // mach_absolute_time tick -> milliseconds

void initClock() {
    mach_timebase_info_data_t tb;
    mach_timebase_info(&tb);
    g_tick_ms = (double)tb.numer / (double)tb.denom / 1e6;
}

std::string nsstr(NSString *s) { return s ? std::string(s.UTF8String) : std::string("?"); }

[[noreturn]] void fail(const std::string &what, NSError *err = nil) {
    throw std::runtime_error(err ? what + ": " + nsstr(err.localizedDescription) : what);
}

uint32_t hash32(uint32_t x) {
    x ^= x >> 16; x *= 0x7feb352dU;
    x ^= x >> 15; x *= 0x846ca68bU;
    x ^= x >> 16;
    return x;
}

size_t alignUp(size_t v, size_t a) { return (v + a - 1) / a * a; }

// Logical colour (r, g, b, a) as passed to shaders.
struct RGBA { float r, g, b, a; };

// A value strictly between two 8-bit codes: blends with weight 1/2 or 1/8 of
// such a value never land on a rounding tie, so the CPU reference is exact.
float mid8(int k) { return ((float)k + 0.5f) / 255.0f; }

// float -> unorm8 as the GPU does it (round to nearest; ties never occur here).
int q8(double x) {
    if (!(x > 0.0)) return 0;
    if (x >= 1.0) return 255;
    return (int)std::floor(x * 255.0 + 0.5);
}

// dst = 0.5 * dst + 0.5 * src (fixed-function SourceAlpha/OneMinusSourceAlpha
// with src.a = 0.5, or order_fs).
int blendHalf(int dst, double src) { return q8(0.5 * (dst / 255.0) + 0.5 * src); }

void clearToBytes(const RGBA &c, int out[4]) {
    out[0] = q8(c.r); out[1] = q8(c.g); out[2] = q8(c.b); out[3] = q8(c.a);
}

// Memory byte order <-> logical channel order.
void loadBGRA(const uint8_t *p, int out[4]) { out[0] = p[2]; out[1] = p[1]; out[2] = p[0]; out[3] = p[3]; }
void loadRGBA(const uint8_t *p, int out[4]) { for (int i = 0; i < 4; ++i) out[i] = p[i]; }
void storeBGRA(const int in[4], uint8_t *p) {
    p[0] = (uint8_t)in[2]; p[1] = (uint8_t)in[1]; p[2] = (uint8_t)in[0]; p[3] = (uint8_t)in[3];
}

struct FetchParams { uint32_t mul[4]; uint32_t add[4]; };

FetchParams fetchParams(uint32_t seed) {
    FetchParams p;
    for (uint32_t ch = 0; ch < 4; ++ch) {
        uint32_t h = hash32(seed * 4u + ch + 0x9e3779b9U);
        p.mul[ch] = (h & 0xfeU) | 1U;  // odd multiplier: bijective mod 256
        p.add[ch] = (h >> 8) & 0xffU;
    }
    return p;
}

int applyFetch(int v, const FetchParams &p, int ch) {
    return (int)(((uint32_t)v * p.mul[ch] + p.add[ch]) & 255U);
}

// Pixel comparison accumulator.
struct Cmp {
    long long checked = 0, wrong = 0, exactMismatch = 0;
    int maxErr = 0;
    void add(const int got[4], const int exp[4], int tol) {
        int e = 0;
        for (int i = 0; i < 4; ++i) e = std::max(e, std::abs(got[i] - exp[i]));
        ++checked;
        if (e > 0) ++exactMismatch;
        if (e > tol) ++wrong;
        maxErr = std::max(maxErr, e);
    }
};

// ============================================================================
// Minimal ordered JSON tree
// ============================================================================

struct JV {
    enum Kind { Null, Bool, Num, Int, Str, Arr, Obj };
    Kind k = Null;
    bool b = false;
    double d = 0;
    long long i = 0;
    std::string s;
    std::vector<JV> a;
    std::vector<std::pair<std::string, JV>> o;

    static JV null() { return JV(); }
    static JV boolean(bool v) { JV j; j.k = Bool; j.b = v; return j; }
    static JV num(double v) { JV j; if (std::isfinite(v)) { j.k = Num; j.d = v; } return j; }
    static JV integer(long long v) { JV j; j.k = Int; j.i = v; return j; }
    static JV str(const std::string &v) { JV j; j.k = Str; j.s = v; return j; }
    static JV array() { JV j; j.k = Arr; return j; }
    static JV object() { JV j; j.k = Obj; return j; }
    JV &set(const std::string &key, JV v) { o.emplace_back(key, std::move(v)); return *this; }
    JV &push(JV v) { a.push_back(std::move(v)); return *this; }
    bool scalar() const { return k != Arr && k != Obj; }

    static void escape(std::string &out, const std::string &str) {
        out += '"';
        for (unsigned char c : str) {
            if (c == '"' || c == '\\') { out += '\\'; out += (char)c; }
            else if (c == '\n') out += "\\n";
            else if (c < 0x20) { char buf[8]; snprintf(buf, sizeof buf, "\\u%04x", c); out += buf; }
            else out += (char)c;
        }
        out += '"';
    }

    void write(std::string &out, int ind) const {
        switch (k) {
        case Null: out += "null"; break;
        case Bool: out += b ? "true" : "false"; break;
        case Int: out += std::to_string(i); break;
        case Num: { char buf[40]; snprintf(buf, sizeof buf, "%.6g", d); out += buf; } break;
        case Str: escape(out, s); break;
        case Arr: {
            bool flat = std::all_of(a.begin(), a.end(), [](const JV &e) { return e.scalar(); });
            if (a.empty()) { out += "[]"; break; }
            if (flat) {
                out += '[';
                for (size_t n = 0; n < a.size(); ++n) { if (n) out += ", "; a[n].write(out, ind); }
                out += ']';
                break;
            }
            out += "[\n";
            for (size_t n = 0; n < a.size(); ++n) {
                out.append((size_t)ind + 2, ' ');
                a[n].write(out, ind + 2);
                out += n + 1 < a.size() ? ",\n" : "\n";
            }
            out.append((size_t)ind, ' ');
            out += ']';
        } break;
        case Obj: {
            if (o.empty()) { out += "{}"; break; }
            out += "{\n";
            for (size_t n = 0; n < o.size(); ++n) {
                out.append((size_t)ind + 2, ' ');
                escape(out, o[n].first);
                out += ": ";
                o[n].second.write(out, ind + 2);
                out += n + 1 < o.size() ? ",\n" : "\n";
            }
            out.append((size_t)ind, ' ');
            out += '}';
        } break;
        }
    }
};

// ============================================================================
// Statistics (nearest-rank percentiles on the full sample)
// ============================================================================

struct Stats {
    size_t n = 0;
    double p50 = NAN, p95 = NAN, p99 = NAN, mean = NAN, min = NAN, max = NAN;
};

Stats computeStats(std::vector<double> v) {
    Stats s;
    v.erase(std::remove_if(v.begin(), v.end(), [](double x) { return !std::isfinite(x); }), v.end());
    s.n = v.size();
    if (v.empty()) return s;
    std::sort(v.begin(), v.end());
    auto rank = [&](double p) {
        size_t r = (size_t)std::ceil(p / 100.0 * (double)v.size());
        return v[std::min(std::max<size_t>(r, 1), v.size()) - 1];
    };
    double sum = 0;
    for (double x : v) sum += x;
    s.p50 = rank(50); s.p95 = rank(95); s.p99 = rank(99);
    s.mean = sum / (double)v.size();
    s.min = v.front(); s.max = v.back();
    return s;
}

JV statsJson(const Stats &s) {
    if (s.n == 0) return JV::null();
    JV j = JV::object();
    j.set("n", JV::integer((long long)s.n)).set("p50", JV::num(s.p50)).set("p95", JV::num(s.p95))
     .set("p99", JV::num(s.p99)).set("mean", JV::num(s.mean)).set("min", JV::num(s.min))
     .set("max", JV::num(s.max));
    return j;
}

// ============================================================================
// Metal context and helpers
// ============================================================================

struct Config {
    int iters = 60;
    int warmup = 5;
    std::vector<std::string> only;
    std::string jsonPath;
};

struct Ctx {
    id<MTLDevice> dev;
    id<MTLCommandQueue> q;
    id<MTLLibrary> lib;
    id<MTLRenderPipelineState> pBlend;        // BGRA8, fixed-function 50% blend
    id<MTLRenderPipelineState> pBlendDepth;   // same + Depth32Float attachment
    id<MTLRenderPipelineState> pOpaque;       // BGRA8, no blending
    id<MTLRenderPipelineState> pFetch;        // BGRA8, [[color(0)]] affine blend
    id<MTLRenderPipelineState> pBlur;         // RGBA8, box blur
    id<MTLRenderPipelineState> pOrder;        // BGRA8, single-draw order test
    id<MTLRenderPipelineState> pUboBlend;     // BGRA8, fixed-function 50% blend reading UboChain UBO
    id<MTLComputePipelineState> cpUboStep;    // Compute kernel updating UboChain across CBs
    id<MTLComputePipelineState> cpCsInd64;    // CS_IND 64x1x1 + Tier-2 ArgBuf
    id<MTLComputePipelineState> cpCsInd8x8;   // CS_IND 8x8x1 + Tier-2 ArgBuf
    id<MTLFunction> fnCsInd64;
    id<MTLFunction> fnCsInd8x8;
    id<MTLDepthStencilState> dsLessEqual;
};

enum class BlendMode { None, HalfSrcAlpha };

id<MTLFunction> function(Ctx &c, const char *name) {
    id<MTLFunction> f = [c.lib newFunctionWithName:@(name)];
    if (!f) fail(std::string("missing shader function ") + name);
    return f;
}

id<MTLRenderPipelineState> makePipeline(Ctx &c, const char *vs, const char *fs, MTLPixelFormat color,
                                        BlendMode blend, MTLPixelFormat depth = MTLPixelFormatInvalid) {
    MTLRenderPipelineDescriptor *d = [MTLRenderPipelineDescriptor new];
    d.label = @(fs);
    d.vertexFunction = function(c, vs);
    d.fragmentFunction = function(c, fs);
    d.colorAttachments[0].pixelFormat = color;
    if (blend == BlendMode::HalfSrcAlpha) {
        MTLRenderPipelineColorAttachmentDescriptor *ca = d.colorAttachments[0];
        ca.blendingEnabled = YES;
        ca.rgbBlendOperation = MTLBlendOperationAdd;
        ca.alphaBlendOperation = MTLBlendOperationAdd;
        ca.sourceRGBBlendFactor = MTLBlendFactorSourceAlpha;
        ca.destinationRGBBlendFactor = MTLBlendFactorOneMinusSourceAlpha;
        ca.sourceAlphaBlendFactor = MTLBlendFactorZero;   // keep destination alpha
        ca.destinationAlphaBlendFactor = MTLBlendFactorOne;
    }
    d.depthAttachmentPixelFormat = depth;
    NSError *err = nil;
    id<MTLRenderPipelineState> p = [c.dev newRenderPipelineStateWithDescriptor:d error:&err];
    if (!p) fail(std::string("pipeline ") + fs, err);
    return p;
}

void initContext(Ctx &c) {
    c.dev = MTLCreateSystemDefaultDevice();
    if (!c.dev) fail("MTLCreateSystemDefaultDevice returned nil");
    c.q = [c.dev newCommandQueue];
    if (!c.q) fail("newCommandQueue returned nil");
    MTLCompileOptions *opt = [MTLCompileOptions new];
    opt.mathMode = MTLMathModeSafe;  // IEEE behaviour so CPU references stay exact
    NSError *err = nil;
    c.lib = [c.dev newLibraryWithSource:@(kShaderSource) options:opt error:&err];
    if (!c.lib) fail("shader compile", err);
    const MTLPixelFormat bgra = MTLPixelFormatBGRA8Unorm;
    c.pBlend = makePipeline(c, "fs_tri_vs", "const_fs", bgra, BlendMode::HalfSrcAlpha);
    c.pBlendDepth = makePipeline(c, "fs_tri_vs", "const_fs", bgra, BlendMode::HalfSrcAlpha,
                                 MTLPixelFormatDepth32Float);
    c.pOpaque = makePipeline(c, "fs_tri_vs", "const_fs", bgra, BlendMode::None);
    c.pFetch = makePipeline(c, "fs_tri_vs", "fetch_affine_fs", bgra, BlendMode::None);
    c.pBlur = makePipeline(c, "fs_tri_vs", "blur_fs", MTLPixelFormatRGBA8Unorm, BlendMode::None);
    c.pOrder = makePipeline(c, "order_vs", "order_fs", bgra, BlendMode::None);
    c.pUboBlend = makePipeline(c, "fs_tri_vs", "ubo_color_fs", bgra, BlendMode::HalfSrcAlpha);
    auto makeCompute = [&](id<MTLFunction> fn, const char *name) -> id<MTLComputePipelineState> {
        NSError *ce = nil;
        id<MTLComputePipelineState> p = [c.dev newComputePipelineStateWithFunction:fn error:&ce];
        if (!p) fail(std::string("compute pipeline ") + name, ce);
        return p;
    };
    c.cpUboStep = makeCompute(function(c, "ubo_step_cs"), "ubo_step_cs");
    c.fnCsInd64 = function(c, "cs_ind_argbuf_64x1");
    c.fnCsInd8x8 = function(c, "cs_ind_argbuf_8x8");
    c.cpCsInd64 = makeCompute(c.fnCsInd64, "cs_ind_argbuf_64x1");
    c.cpCsInd8x8 = makeCompute(c.fnCsInd8x8, "cs_ind_argbuf_8x8");
    MTLDepthStencilDescriptor *dd = [MTLDepthStencilDescriptor new];
    dd.depthCompareFunction = MTLCompareFunctionLessEqual;
    dd.depthWriteEnabled = YES;
    c.dsLessEqual = [c.dev newDepthStencilStateWithDescriptor:dd];
    if (!c.dsLessEqual) fail("depth stencil state");
}

id<MTLTexture> makeTexture(Ctx &c, MTLPixelFormat fmt, NSUInteger w, NSUInteger h, MTLTextureUsage usage) {
    MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:fmt width:w height:h
                                                                              mipmapped:NO];
    td.storageMode = MTLStorageModePrivate;
    td.usage = usage;
    id<MTLTexture> t = [c.dev newTextureWithDescriptor:td];
    if (!t) fail("newTextureWithDescriptor " + std::to_string(w) + "x" + std::to_string(h));
    return t;
}

id<MTLBuffer> makeBuffer(Ctx &c, size_t len) {
    id<MTLBuffer> b = [c.dev newBufferWithLength:len options:MTLResourceStorageModeShared];
    if (!b) fail("newBufferWithLength " + std::to_string(len));
    return b;
}

// Linear (buffer-backed) BGRA8 texture usable as a render target.
id<MTLTexture> makeLinearTexture(id<MTLBuffer> buf, NSUInteger w, NSUInteger h, size_t offset, size_t bpr) {
    MTLTextureDescriptor *td =
        [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm width:w height:h
                                                       mipmapped:NO];
    td.storageMode = MTLStorageModeShared;
    td.usage = MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead;
    id<MTLTexture> t = [buf newTextureWithDescriptor:td offset:offset bytesPerRow:bpr];
    if (!t) fail("MTLBuffer newTextureWithDescriptor:offset:bytesPerRow: returned nil");
    return t;
}

size_t linearAlignment(Ctx &c) {
    return std::max<size_t>([c.dev minimumLinearTextureAlignmentForPixelFormat:MTLPixelFormatBGRA8Unorm], 16);
}

MTLRenderPassDescriptor *colorPass(id<MTLTexture> t, MTLLoadAction load, MTLStoreAction store,
                                   RGBA clear = RGBA{0, 0, 0, 1}) {
    MTLRenderPassDescriptor *rp = [MTLRenderPassDescriptor renderPassDescriptor];
    rp.colorAttachments[0].texture = t;
    rp.colorAttachments[0].loadAction = load;
    rp.colorAttachments[0].storeAction = store;
    rp.colorAttachments[0].clearColor = MTLClearColorMake(clear.r, clear.g, clear.b, clear.a);
    return rp;
}

void blitBufferToTexture(id<MTLCommandBuffer> cb, id<MTLBuffer> b, size_t bpr, id<MTLTexture> t, MTLOrigin o,
                         MTLSize s) {
    id<MTLBlitCommandEncoder> bl = [cb blitCommandEncoder];
    [bl copyFromBuffer:b sourceOffset:0 sourceBytesPerRow:bpr sourceBytesPerImage:bpr * s.height sourceSize:s
             toTexture:t destinationSlice:0 destinationLevel:0 destinationOrigin:o];
    [bl endEncoding];
}

void blitTextureToBuffer(id<MTLCommandBuffer> cb, id<MTLTexture> t, MTLOrigin o, MTLSize s, id<MTLBuffer> b,
                         size_t offset, size_t bpr) {
    id<MTLBlitCommandEncoder> bl = [cb blitCommandEncoder];
    [bl copyFromTexture:t sourceSlice:0 sourceLevel:0 sourceOrigin:o sourceSize:s toBuffer:b
        destinationOffset:offset destinationBytesPerRow:bpr destinationBytesPerImage:bpr * s.height];
    [bl endEncoding];
}

void checkCompleted(id<MTLCommandBuffer> cb, const char *what) {
    if (cb.status != MTLCommandBufferStatusCompleted)
        fail(std::string("command buffer failed (") + what + ", status " + std::to_string((long)cb.status) + ")",
             cb.error);
}

void submitWait(id<MTLCommandBuffer> cb, const char *what) {
    [cb commit];
    [cb waitUntilCompleted];
    checkCompleted(cb, what);
}

// ============================================================================
// Timed loop
// ============================================================================

struct Sample {
    double encodeMs = 0, wallMs = 0;
    double gpuMs = NAN;  // NAN -> null (GPUStartTime or GPUEndTime was 0)
};

using EncodeFn = std::function<void(id<MTLCommandBuffer>)>;

std::vector<Sample> runTimed(Ctx &c, const Config &cfg, const EncodeFn &encode) {
    for (int i = 0; i < cfg.warmup; ++i) {
        @autoreleasepool {
            id<MTLCommandBuffer> cb = [c.q commandBuffer];
            encode(cb);
            submitWait(cb, "warmup");
        }
    }
    std::vector<Sample> out;
    out.reserve((size_t)cfg.iters);
    for (int i = 0; i < cfg.iters; ++i) {
        @autoreleasepool {
            uint64_t t0 = mach_absolute_time();
            id<MTLCommandBuffer> cb = [c.q commandBuffer];
            encode(cb);
            uint64_t t1 = mach_absolute_time();
            [cb commit];
            [cb waitUntilCompleted];
            uint64_t t2 = mach_absolute_time();
            checkCompleted(cb, "timed iteration");
            Sample s;
            s.encodeMs = (double)(t1 - t0) * g_tick_ms;
            s.wallMs = (double)(t2 - t1) * g_tick_ms;
            CFTimeInterval gs = cb.GPUStartTime, ge = cb.GPUEndTime;
            if (gs != 0 && ge != 0) s.gpuMs = (ge - gs) * 1000.0;
            out.push_back(s);
        }
    }
    return out;
}

// ============================================================================
// Scenario plumbing
// ============================================================================

struct Result {
    std::string name, desc;
    bool timed = false;
    std::vector<Sample> samples;
    bool ran = false, pass = false;
    std::string error;
    JV correctness = JV::object();
    std::string verdict;  // one-line human summary of the correctness check
};

struct Scenario {
    virtual ~Scenario() = default;
    virtual const char *name() const = 0;
    virtual const char *desc() const = 0;
    virtual void setup(Ctx &c) = 0;  // create every GPU object used by run()
    virtual void run(Ctx &c, const Config &cfg, Result &r) = 0;
};

std::string fmtCount(long long bad, long long total) { return std::to_string(bad) + "/" + std::to_string(total); }

void drawFullScreen(id<MTLRenderCommandEncoder> e) {
    [e drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
}

// ----------------------------------------------------------------------------
// A. pass_fusion_plain_1k
// ----------------------------------------------------------------------------

struct PassFusionPlain1k : Scenario {
    static constexpr int W = 1024, H = 1024;
    id<MTLTexture> target;
    id<MTLBuffer> readback;
    MTLRenderPassDescriptor *rp[4];
    RGBA clear = {51 / 255.f, 102 / 255.f, 153 / 255.f, 1.f};
    RGBA col[4] = {{mid8(200), mid8(30), mid8(90), 0.5f},
                   {mid8(10), mid8(220), mid8(140), 0.5f},
                   {mid8(128), mid8(64), mid8(250), 0.5f},
                   {mid8(77), mid8(180), mid8(5), 0.5f}};

    const char *name() const override { return "pass_fusion_plain_1k"; }
    const char *desc() const override {
        return "1024x1024 BGRA8 private target, 4 render passes (Clear+Store, then Load+Store x3) in one "
               "command buffer, one full-screen fixed-function 50% blend draw per pass";
    }
    void setup(Ctx &c) override {
        target = makeTexture(c, MTLPixelFormatBGRA8Unorm, W, H, MTLTextureUsageRenderTarget);
        readback = makeBuffer(c, (size_t)W * H * 4);
        for (int k = 0; k < 4; ++k)
            rp[k] = colorPass(target, k == 0 ? MTLLoadActionClear : MTLLoadActionLoad, MTLStoreActionStore, clear);
    }
    void encode(Ctx &c, id<MTLCommandBuffer> cb) {
        for (int k = 0; k < 4; ++k) {
            id<MTLRenderCommandEncoder> e = [cb renderCommandEncoderWithDescriptor:rp[k]];
            [e setRenderPipelineState:c.pBlend];
            [e setFragmentBytes:&col[k] length:sizeof(RGBA) atIndex:0];
            drawFullScreen(e);
            [e endEncoding];
        }
    }
    void run(Ctx &c, const Config &cfg, Result &r) override {
        r.timed = true;
        r.samples = runTimed(c, cfg, [&](id<MTLCommandBuffer> cb) { encode(c, cb); });
        // The target still holds the last timed iteration's result.
        id<MTLCommandBuffer> cb = [c.q commandBuffer];
        blitTextureToBuffer(cb, target, MTLOriginMake(0, 0, 0), MTLSizeMake(W, H, 1), readback, 0, W * 4);
        submitWait(cb, "readback");
        int exp[4];
        clearToBytes(clear, exp);
        for (const RGBA &k : col) {
            exp[0] = blendHalf(exp[0], k.r); exp[1] = blendHalf(exp[1], k.g); exp[2] = blendHalf(exp[2], k.b);
        }
        Cmp cmp;
        const uint8_t *px = (const uint8_t *)readback.contents;
        for (int i = 0; i < W * H; ++i) { int got[4]; loadBGRA(px + i * 4, got); cmp.add(got, exp, 2); }
        r.pass = cmp.wrong == 0;
        r.correctness.set("checked_pixels", JV::integer(cmp.checked)).set("wrong_pixels", JV::integer(cmp.wrong))
            .set("max_abs_err", JV::integer(cmp.maxErr)).set("tolerance", JV::integer(2))
            .set("expected_rgba", JV::array().push(JV::integer(exp[0])).push(JV::integer(exp[1]))
                                      .push(JV::integer(exp[2])).push(JV::integer(exp[3])));
        r.verdict = "wrong " + fmtCount(cmp.wrong, cmp.checked) + " px, max_err " + std::to_string(cmp.maxErr);
    }
};

// ----------------------------------------------------------------------------
// B. fetch_blend_heavy
// ----------------------------------------------------------------------------

struct FetchBlendHeavy : Scenario {
    static constexpr int W = 1280, H = 720, DRAWS = 64;
    id<MTLTexture> target;
    id<MTLBuffer> seed, readback;
    MTLRenderPassDescriptor *rp;
    FetchParams params[DRAWS];

    const char *name() const override { return "fetch_blend_heavy"; }
    const char *desc() const override {
        return "1280x720 BGRA8 private target, one Load+Store pass with 64 full-screen draws whose fragment "
               "shader reads [[color(0)]] and writes a per-draw affine map (mod 256) of it";
    }
    static void seedPixel(int x, int y, int out[4]) {
        out[0] = (x * 5 + y * 3) & 255;
        out[1] = (((x >> 4) + (y >> 4)) & 1) ? 220 : 35;
        out[2] = (x ^ (y * 7)) & 255;
        out[3] = 128 + ((x + y) & 127);
    }
    void setup(Ctx &c) override {
        target = makeTexture(c, MTLPixelFormatBGRA8Unorm, W, H, MTLTextureUsageRenderTarget);
        seed = makeBuffer(c, (size_t)W * H * 4);
        readback = makeBuffer(c, (size_t)W * H * 4);
        uint8_t *p = (uint8_t *)seed.contents;
        for (int y = 0; y < H; ++y)
            for (int x = 0; x < W; ++x) { int v[4]; seedPixel(x, y, v); storeBGRA(v, p + ((size_t)y * W + x) * 4); }
        rp = colorPass(target, MTLLoadActionLoad, MTLStoreActionStore);
        for (int i = 0; i < DRAWS; ++i) params[i] = fetchParams((uint32_t)i + 1000);
    }
    void encodeSeed(id<MTLCommandBuffer> cb) {
        blitBufferToTexture(cb, seed, W * 4, target, MTLOriginMake(0, 0, 0), MTLSizeMake(W, H, 1));
    }
    void encode(Ctx &c, id<MTLCommandBuffer> cb) {
        id<MTLRenderCommandEncoder> e = [cb renderCommandEncoderWithDescriptor:rp];
        [e setRenderPipelineState:c.pFetch];
        for (int i = 0; i < DRAWS; ++i) {
            [e setFragmentBytes:&params[i] length:sizeof(FetchParams) atIndex:0];
            drawFullScreen(e);
        }
        [e endEncoding];
    }
    void run(Ctx &c, const Config &cfg, Result &r) override {
        id<MTLCommandBuffer> cb0 = [c.q commandBuffer];
        encodeSeed(cb0);
        submitWait(cb0, "seed");
        r.timed = true;
        r.samples = runTimed(c, cfg, [&](id<MTLCommandBuffer> cb) { encode(c, cb); });
        // Verification: fresh seed, one iteration, readback (one untimed command buffer).
        id<MTLCommandBuffer> cb = [c.q commandBuffer];
        encodeSeed(cb);
        encode(c, cb);
        blitTextureToBuffer(cb, target, MTLOriginMake(0, 0, 0), MTLSizeMake(W, H, 1), readback, 0, W * 4);
        submitWait(cb, "verification");
        // Each channel's result depends only on its seed value: precompute a LUT.
        int lut[4][256];
        for (int ch = 0; ch < 4; ++ch)
            for (int v = 0; v < 256; ++v) {
                int x = v;
                for (int i = 0; i < DRAWS; ++i) x = applyFetch(x, params[i], ch);
                lut[ch][v] = x;
            }
        Cmp cmp;
        const uint8_t *px = (const uint8_t *)readback.contents;
        for (int y = 0; y < H; ++y)
            for (int x = 0; x < W; ++x) {
                int s[4], exp[4], got[4];
                seedPixel(x, y, s);
                for (int ch = 0; ch < 4; ++ch) exp[ch] = lut[ch][s[ch]];
                loadBGRA(px + ((size_t)y * W + x) * 4, got);
                cmp.add(got, exp, 3);
            }
        r.pass = cmp.wrong == 0;
        r.correctness.set("checked_pixels", JV::integer(cmp.checked)).set("wrong_pixels", JV::integer(cmp.wrong))
            .set("exact_mismatch_pixels", JV::integer(cmp.exactMismatch))
            .set("max_abs_err", JV::integer(cmp.maxErr)).set("tolerance", JV::integer(3));
        r.verdict = "wrong " + fmtCount(cmp.wrong, cmp.checked) + " px (exact mismatch " +
                    std::to_string(cmp.exactMismatch) + "), max_err " + std::to_string(cmp.maxErr);
    }
};

// ----------------------------------------------------------------------------
// C. blur_chain_offscreen
// ----------------------------------------------------------------------------

struct BlurChainOffscreen : Scenario {
    static constexpr int W = 3048, H = 2032, PASSES = 7, CROP = 64;
    struct BlurParams { float step[2]; float invSize[2]; int32_t radius; float invCount; };
    id<MTLTexture> tex[2];
    id<MTLBuffer> seed, readback;
    MTLRenderPassDescriptor *rpTo[2];
    BlurParams params[PASSES];
    static int radius(int p) { return 1 + p / 2; }  // 1,1,2,2,3,3,4
    static int margin() {
        int m = 0;
        for (int p = 0; p < PASSES; ++p) m += radius(p);
        return m + 2;  // 18
    }
    // Crops checked: one in the interior (as described) and one in the
    // bottom-right corner (exercises clamp-to-edge).
    const int crops[2][2] = {{1500, 1000}, {W - CROP, H - CROP}};

    const char *name() const override { return "blur_chain_offscreen"; }
    const char *desc() const override {
        return "two 3048x2032 RGBA8 private textures ping-pong, 7 render passes per command buffer, separable "
               "box blur alternating H/V with radius 1,1,2,2,3,3,4 (nearest, clamp-to-edge)";
    }
    static void seedPixel(int x, int y, int out[4]) {
        uint32_t h = hash32((uint32_t)y * 4096u + (uint32_t)x);
        out[0] = (int)(h & 255);
        out[1] = (int)((h >> 8) & 255);
        out[2] = (x * 255) / (W - 1);
        out[3] = (((x >> 3) + (y >> 3)) & 1) ? 255 : 64;
    }
    void setup(Ctx &c) override {
        for (auto &t : tex)
            t = makeTexture(c, MTLPixelFormatRGBA8Unorm, W, H, MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead);
        seed = makeBuffer(c, (size_t)W * H * 4);
        readback = makeBuffer(c, (size_t)CROP * CROP * 4 * 2);
        uint8_t *p = (uint8_t *)seed.contents;
        for (int y = 0; y < H; ++y)
            for (int x = 0; x < W; ++x) {
                int v[4];
                seedPixel(x, y, v);
                for (int ch = 0; ch < 4; ++ch) p[((size_t)y * W + x) * 4 + ch] = (uint8_t)v[ch];
            }
        for (int i = 0; i < 2; ++i) rpTo[i] = colorPass(tex[i], MTLLoadActionDontCare, MTLStoreActionStore);
        for (int p = 0; p < PASSES; ++p) {
            int r = radius(p);
            params[p] = BlurParams{{p % 2 == 0 ? 1.f : 0.f, p % 2 == 0 ? 0.f : 1.f},
                                   {1.f / W, 1.f / H}, r, 1.f / (float)(2 * r + 1)};
        }
    }
    void encode(Ctx &c, id<MTLCommandBuffer> cb) {
        for (int p = 0; p < PASSES; ++p) {
            int src = p % 2, dst = 1 - src;  // pass 0 reads tex[0], the last pass writes tex[1]
            id<MTLRenderCommandEncoder> e = [cb renderCommandEncoderWithDescriptor:rpTo[dst]];
            [e setRenderPipelineState:c.pBlur];
            [e setFragmentTexture:tex[src] atIndex:0];
            [e setFragmentBytes:&params[p] length:sizeof(BlurParams) atIndex:0];
            drawFullScreen(e);
            [e endEncoding];
        }
    }
    void encodeSeed(id<MTLCommandBuffer> cb) {
        blitBufferToTexture(cb, seed, W * 4, tex[0], MTLOriginMake(0, 0, 0), MTLSizeMake(W, H, 1));
    }
    // CPU reference for one crop: run the 7 passes over the crop plus margin.
    // Indices clamp to the region; where the region meets the image edge this
    // is exactly clamp-to-edge, elsewhere the margin absorbs the error.
    std::vector<int> reference(int cx, int cy) const {
        const int m = margin();
        const int rx0 = std::max(0, cx - m), rx1 = std::min(W, cx + CROP + m);
        const int ry0 = std::max(0, cy - m), ry1 = std::min(H, cy + CROP + m);
        const int rw = rx1 - rx0, rh = ry1 - ry0;
        std::vector<int> cur((size_t)rw * rh * 4), nxt(cur.size());
        for (int y = 0; y < rh; ++y)
            for (int x = 0; x < rw; ++x) seedPixel(rx0 + x, ry0 + y, &cur[((size_t)y * rw + x) * 4]);
        for (int p = 0; p < PASSES; ++p) {
            const int r = radius(p), n = 2 * r + 1;
            const bool horiz = p % 2 == 0;
            for (int y = 0; y < rh; ++y)
                for (int x = 0; x < rw; ++x)
                    for (int ch = 0; ch < 4; ++ch) {
                        int sum = 0;
                        for (int i = -r; i <= r; ++i) {
                            int sx = horiz ? std::clamp(x + i, 0, rw - 1) : x;
                            int sy = horiz ? y : std::clamp(y + i, 0, rh - 1);
                            sum += cur[((size_t)sy * rw + sx) * 4 + ch];
                        }
                        nxt[((size_t)y * rw + x) * 4 + ch] = (2 * sum + n) / (2 * n);  // round(sum / n), no ties (n odd)
                    }
            std::swap(cur, nxt);
        }
        std::vector<int> out((size_t)CROP * CROP * 4);
        for (int y = 0; y < CROP; ++y)
            for (int x = 0; x < CROP; ++x)
                for (int ch = 0; ch < 4; ++ch)
                    out[((size_t)y * CROP + x) * 4 + ch] =
                        cur[((size_t)(cy - ry0 + y) * rw + (cx - rx0 + x)) * 4 + ch];
        return out;
    }
    void run(Ctx &c, const Config &cfg, Result &r) override {
        id<MTLCommandBuffer> cb0 = [c.q commandBuffer];
        encodeSeed(cb0);
        submitWait(cb0, "seed");
        r.timed = true;
        r.samples = runTimed(c, cfg, [&](id<MTLCommandBuffer> cb) { encode(c, cb); });
        // Verification chain from a fresh seed.
        id<MTLCommandBuffer> cb = [c.q commandBuffer];
        encodeSeed(cb);
        encode(c, cb);
        for (int i = 0; i < 2; ++i)
            blitTextureToBuffer(cb, tex[1], MTLOriginMake((NSUInteger)crops[i][0], (NSUInteger)crops[i][1], 0),
                                MTLSizeMake(CROP, CROP, 1), readback, (size_t)i * CROP * CROP * 4, CROP * 4);
        submitWait(cb, "verification");
        const uint8_t *px = (const uint8_t *)readback.contents;
        JV list = JV::array();
        long long wrong = 0, checked = 0;
        int maxErr = 0;
        for (int i = 0; i < 2; ++i) {
            std::vector<int> ref = reference(crops[i][0], crops[i][1]);
            Cmp cmp;
            for (int p = 0; p < CROP * CROP; ++p) {
                int got[4];
                loadRGBA(px + ((size_t)i * CROP * CROP + p) * 4, got);
                cmp.add(got, &ref[(size_t)p * 4], 3);
            }
            wrong += cmp.wrong; checked += cmp.checked; maxErr = std::max(maxErr, cmp.maxErr);
            list.push(JV::object().set("x", JV::integer(crops[i][0])).set("y", JV::integer(crops[i][1]))
                          .set("w", JV::integer(CROP)).set("h", JV::integer(CROP))
                          .set("kind", JV::str(i == 0 ? "interior" : "bottom_right_corner"))
                          .set("wrong_pixels", JV::integer(cmp.wrong))
                          .set("exact_mismatch_pixels", JV::integer(cmp.exactMismatch))
                          .set("max_abs_err", JV::integer(cmp.maxErr)));
        }
        r.pass = wrong == 0;
        r.correctness.set("checked_pixels", JV::integer(checked)).set("wrong_pixels", JV::integer(wrong))
            .set("max_abs_err", JV::integer(maxErr)).set("tolerance", JV::integer(3))
            .set("reference_margin", JV::integer(margin())).set("crops", list);
        r.verdict = "wrong " + fmtCount(wrong, checked) + " px in 2 crops, max_err " + std::to_string(maxErr);
    }
};

// ----------------------------------------------------------------------------
// D. pass_fusion_matrix
// ----------------------------------------------------------------------------

struct PassFusionMatrix : Scenario {
    static constexpr int S = 64, RW = 31, RH = 29;
    // Apple GPUs apply the Clear load action and the store to every whole
    // 32x32 tile the render area touches, so the 125 pixels between 31x29 and
    // 32x32 ("halo") legitimately end up with the clear colour. Halo pixels may
    // hold the sentinel or the clear colour exactly; pixels beyond the halo
    // must keep the sentinel exactly.
    static constexpr int HALO = 32;
    id<MTLTexture> privTarget, linTarget, depth;
    id<MTLBuffer> linBuf, sentinelBuf, readback;
    size_t linBpr = 0;
    const uint8_t sentinel[4] = {0x5A, 0xA5, 0x3C, 0xC3};  // memory bytes B,G,R,A
    RGBA clear = {20 / 255.f, 200 / 255.f, 120 / 255.f, 1.f};
    RGBA col[2] = {{mid8(240), mid8(16), mid8(99), 0.5f}, {mid8(33), mid8(170), mid8(201), 0.5f}};

    const char *name() const override { return "pass_fusion_matrix"; }
    const char *desc() const override {
        return "64x64 BGRA8, 8 combos of depth x separate command buffers x linear (buffer-backed) target; "
               "pass 1 Clear+Store, pass 2 Load+Store, render area 31x29 via renderTargetWidth/Height; pixels "
               "beyond the 32x32 tile halo must keep the sentinel exactly, halo pixels sentinel or clear colour";
    }
    void setup(Ctx &c) override {
        privTarget = makeTexture(c, MTLPixelFormatBGRA8Unorm, S, S, MTLTextureUsageRenderTarget);
        linBpr = alignUp(S * 4, linearAlignment(c));
        linBuf = makeBuffer(c, linBpr * S);
        linTarget = makeLinearTexture(linBuf, S, S, 0, linBpr);
        depth = makeTexture(c, MTLPixelFormatDepth32Float, S, S, MTLTextureUsageRenderTarget);
        sentinelBuf = makeBuffer(c, (size_t)S * S * 4);
        readback = makeBuffer(c, (size_t)S * S * 4);
        uint8_t *p = (uint8_t *)sentinelBuf.contents;
        for (int i = 0; i < S * S; ++i) memcpy(p + i * 4, sentinel, 4);
    }
    void encodePass(Ctx &c, id<MTLCommandBuffer> cb, id<MTLTexture> target, bool withDepth, int pass) {
        MTLRenderPassDescriptor *rp = colorPass(target, pass == 0 ? MTLLoadActionClear : MTLLoadActionLoad,
                                                MTLStoreActionStore, clear);
        rp.renderTargetWidth = RW;
        rp.renderTargetHeight = RH;
        if (withDepth) {
            rp.depthAttachment.texture = depth;
            rp.depthAttachment.loadAction = pass == 0 ? MTLLoadActionClear : MTLLoadActionLoad;
            rp.depthAttachment.storeAction = pass == 0 ? MTLStoreActionStore : MTLStoreActionDontCare;
            rp.depthAttachment.clearDepth = 1.0;
        }
        id<MTLRenderCommandEncoder> e = [cb renderCommandEncoderWithDescriptor:rp];
        const MTLViewport vp = {0, 0, RW, RH, 0, 1};
        const MTLScissorRect sc = {0, 0, RW, RH};
        [e setViewport:vp];
        [e setScissorRect:sc];
        [e setRenderPipelineState:withDepth ? c.pBlendDepth : c.pBlend];
        if (withDepth) [e setDepthStencilState:c.dsLessEqual];
        [e setFragmentBytes:&col[pass] length:sizeof(RGBA) atIndex:0];
        drawFullScreen(e);
        [e endEncoding];
    }
    void run(Ctx &c, const Config &, Result &r) override {
        int inside[4];
        clearToBytes(clear, inside);
        for (const RGBA &k : col) {
            inside[0] = blendHalf(inside[0], k.r); inside[1] = blendHalf(inside[1], k.g);
            inside[2] = blendHalf(inside[2], k.b);
        }
        int outside[4], clearPx[4];
        loadBGRA(sentinel, outside);
        clearToBytes(clear, clearPx);
        const int hx = (int)alignUp(RW, HALO), hy = (int)alignUp(RH, HALO);
        JV combos = JV::array();
        long long wrongTotal = 0, haloClearTotal = 0;
        int maxErrTotal = 0;
        for (int m = 0; m < 8; ++m) {
            const bool withDepth = m & 4, separate = m & 2, linear = m & 1;
            id<MTLTexture> target = linear ? linTarget : privTarget;
            // Sentinel fill (untimed).
            if (linear) {
                uint8_t *p = (uint8_t *)linBuf.contents;
                for (int y = 0; y < S; ++y)
                    for (int x = 0; x < S; ++x) memcpy(p + y * linBpr + x * 4, sentinel, 4);
            } else {
                id<MTLCommandBuffer> cb = [c.q commandBuffer];
                blitBufferToTexture(cb, sentinelBuf, S * 4, privTarget, MTLOriginMake(0, 0, 0), MTLSizeMake(S, S, 1));
                submitWait(cb, "sentinel fill");
            }
            if (!separate) {
                id<MTLCommandBuffer> cb = [c.q commandBuffer];
                encodePass(c, cb, target, withDepth, 0);
                encodePass(c, cb, target, withDepth, 1);
                submitWait(cb, "matrix");
            } else {
                id<MTLCommandBuffer> cb1 = [c.q commandBuffer];
                encodePass(c, cb1, target, withDepth, 0);
                [cb1 commit];
                id<MTLCommandBuffer> cb2 = [c.q commandBuffer];
                encodePass(c, cb2, target, withDepth, 1);
                [cb2 commit];
                [cb2 waitUntilCompleted];
                [cb1 waitUntilCompleted];
                checkCompleted(cb1, "matrix pass 1");
                checkCompleted(cb2, "matrix pass 2");
            }
            const uint8_t *base;
            size_t bpr;
            if (linear) {
                base = (const uint8_t *)linBuf.contents;  // the backing memory itself
                bpr = linBpr;
            } else {
                id<MTLCommandBuffer> cb = [c.q commandBuffer];
                blitTextureToBuffer(cb, privTarget, MTLOriginMake(0, 0, 0), MTLSizeMake(S, S, 1), readback, 0, S * 4);
                submitWait(cb, "readback");
                base = (const uint8_t *)readback.contents;
                bpr = S * 4;
            }
            Cmp in, far;
            long long haloSentinel = 0, haloClear = 0, haloOther = 0;
            for (int y = 0; y < S; ++y)
                for (int x = 0; x < S; ++x) {
                    int got[4];
                    loadBGRA(base + y * bpr + x * 4, got);
                    if (x < RW && y < RH) {
                        in.add(got, inside, 2);
                    } else if (x < hx && y < hy) {
                        if (std::equal(got, got + 4, outside)) ++haloSentinel;
                        else if (std::equal(got, got + 4, clearPx)) ++haloClear;
                        else ++haloOther;
                    } else {
                        far.add(got, outside, 0);
                    }
                }
            char nm[64];
            snprintf(nm, sizeof nm, "depth%d_sepcb%d_linear%d", (int)withDepth, (int)separate, (int)linear);
            combos.push(JV::object().set("name", JV::str(nm)).set("depth", JV::boolean(withDepth))
                            .set("separate_command_buffers", JV::boolean(separate)).set("linear", JV::boolean(linear))
                            .set("wrong_inside", JV::integer(in.wrong)).set("max_abs_err_inside", JV::integer(in.maxErr))
                            .set("wrong_outside_far", JV::integer(far.wrong))
                            .set("halo_sentinel", JV::integer(haloSentinel)).set("halo_clear", JV::integer(haloClear))
                            .set("halo_other", JV::integer(haloOther)));
            wrongTotal += in.wrong + far.wrong + haloOther;
            haloClearTotal += haloClear;
            maxErrTotal = std::max({maxErrTotal, in.maxErr, far.maxErr});
        }
        r.pass = wrongTotal == 0;
        r.correctness.set("render_area", JV::str("renderTargetWidth/Height 31x29 + viewport/scissor 31x29"))
            .set("halo_granularity", JV::integer(HALO))
            .set("linear_bytes_per_row", JV::integer((long long)linBpr))
            .set("wrong_pixels", JV::integer(wrongTotal)).set("max_abs_err", JV::integer(maxErrTotal))
            .set("halo_clear_pixels", JV::integer(haloClearTotal))
            .set("tolerance_inside", JV::integer(2)).set("tolerance_outside", JV::integer(0))
            .set("combos", combos);
        r.verdict = "wrong " + std::to_string(wrongTotal) + " px over 8 combos (halo clear-colour px " +
                    std::to_string(haloClearTotal) + "), max_err " + std::to_string(maxErrTotal);
    }
};

// ----------------------------------------------------------------------------
// E. optc_boundary_sentinel / optc_rt_sentinel
// ----------------------------------------------------------------------------

struct OptcSentinel : Scenario {
    static constexpr int W = 61, H = 57;
    enum class Op { None, Blend, Fetch, Opaque };
    struct Rect { int x, y, w, h; };
    struct Step {
        MTLLoadAction load;
        Rect scissor;   // w == 0: full target
        Rect viewport;  // w == 0: full target
        Op op;
        RGBA color;
        uint32_t fetchSeed;
    };
    const bool rtMode;
    id<MTLBuffer> buf, copySrcSeed;
    id<MTLTexture> target, copySrc;
    size_t align = 0, bpr = 0, offset = 0, tail = 256, total = 0;
    RGBA clear;
    std::vector<Step> steps;
    std::vector<MTLRenderPassDescriptor *> rps;
    const Rect copyRect = {50, 46, 11, 11};  // boundary mode: blit into the bottom-right corner

    explicit OptcSentinel(bool rt) : rtMode(rt) {}
    const char *name() const override { return rtMode ? "optc_rt_sentinel" : "optc_boundary_sentinel"; }
    const char *desc() const override {
        return rtMode ? "61x57 buffer-backed BGRA8 render target with padded rows and canaries: clear-only pass, "
                        "full blend, framebuffer-fetch draws and opaque edge row/column writes; checks image and "
                        "that nothing lands outside width*4 of each row"
                      : "61x57 buffer-backed BGRA8 target with padded rows and canaries: full pass then scissored "
                        "odd-size strips and a viewport touching the right/bottom edges, plus an 11x11 blit into "
                        "the bottom-right corner; checks image and canary bytes";
    }
    static uint8_t canary(size_t i) { return (uint8_t)((hash32((uint32_t)i) >> 24) ^ 0x5A); }
    bool isCanary(size_t i) const {
        if (i < offset || i >= offset + bpr * H) return true;
        return (i - offset) % bpr >= (size_t)W * 4;
    }
    static Rect full() { return Rect{0, 0, 0, 0}; }
    static void copyPixel(int x, int y, int out[4]) {
        out[0] = (x * 13 + y * 7) & 255; out[1] = (x * y) & 255; out[2] = 255 - x; out[3] = 100 + y;
    }

    void setup(Ctx &c) override {
        align = linearAlignment(c);
        bpr = alignUp((size_t)W * 4 + 40, align);  // >= 40 padding bytes per row
        offset = alignUp(256, align);
        total = offset + bpr * H + tail;
        buf = makeBuffer(c, total);
        target = makeLinearTexture(buf, W, H, offset, bpr);
        if (!rtMode) {
            clear = {20 / 255.f, 40 / 255.f, 60 / 255.f, 1.f};
            steps = {
                {MTLLoadActionClear, full(), full(), Op::Blend, {mid8(200), mid8(100), mid8(30), 0.5f}, 0},
                {MTLLoadActionLoad, {48, 0, 13, H}, full(), Op::Blend, {mid8(10), mid8(250), mid8(70), 0.5f}, 0},
                {MTLLoadActionLoad, {0, 50, W, 7}, full(), Op::Blend, {mid8(130), mid8(5), mid8(220), 0.5f}, 0},
                {MTLLoadActionLoad, {59, 55, 2, 2}, full(), Op::Blend, {mid8(255), mid8(255), mid8(0), 0.5f}, 0},
                {MTLLoadActionLoad, full(), {30, 28, W - 30, H - 28}, Op::Blend, {mid8(0), mid8(90), mid8(180), 0.5f}, 0},
            };
            copySrc = makeTexture(c, MTLPixelFormatBGRA8Unorm, W, H, MTLTextureUsageShaderRead);
            copySrcSeed = makeBuffer(c, 256 * H);
            uint8_t *p = (uint8_t *)copySrcSeed.contents;
            for (int y = 0; y < H; ++y)
                for (int x = 0; x < W; ++x) { int v[4]; copyPixel(x, y, v); storeBGRA(v, p + y * 256 + x * 4); }
        } else {
            clear = {200 / 255.f, 100 / 255.f, 50 / 255.f, 1.f};
            steps = {
                {MTLLoadActionClear, full(), full(), Op::None, {0, 0, 0, 0}, 0},
                {MTLLoadActionLoad, full(), full(), Op::Blend, {mid8(17), mid8(201), mid8(99), 0.5f}, 0},
                {MTLLoadActionLoad, full(), full(), Op::Fetch, {0, 0, 0, 0}, 7},
                {MTLLoadActionLoad, {0, 0, W, 1}, full(), Op::Opaque, {12 / 255.f, 34 / 255.f, 56 / 255.f, 78 / 255.f}, 0},
                {MTLLoadActionLoad, {W - 1, 0, 1, H}, full(), Op::Opaque, {250 / 255.f, 1 / 255.f, 128 / 255.f, 1.f}, 0},
                {MTLLoadActionLoad, full(), full(), Op::Fetch, {0, 0, 0, 0}, 8},
            };
        }
        for (const Step &s : steps) rps.push_back(colorPass(target, s.load, MTLStoreActionStore, clear));
    }

    void encode(Ctx &c, id<MTLCommandBuffer> cb) {
        for (size_t n = 0; n < steps.size(); ++n) {
            const Step &s = steps[n];
            id<MTLRenderCommandEncoder> e = [cb renderCommandEncoderWithDescriptor:rps[n]];
            if (s.op != Op::None) {
                Rect vp = s.viewport.w ? s.viewport : Rect{0, 0, W, H};
                Rect sc = s.scissor.w ? s.scissor : Rect{0, 0, W, H};
                const MTLViewport mv = {(double)vp.x, (double)vp.y, (double)vp.w, (double)vp.h, 0, 1};
                const MTLScissorRect ms = {(NSUInteger)sc.x, (NSUInteger)sc.y, (NSUInteger)sc.w, (NSUInteger)sc.h};
                [e setViewport:mv];
                [e setScissorRect:ms];
                if (s.op == Op::Fetch) {
                    FetchParams fp = fetchParams(s.fetchSeed);
                    [e setRenderPipelineState:c.pFetch];
                    [e setFragmentBytes:&fp length:sizeof fp atIndex:0];
                } else {
                    [e setRenderPipelineState:s.op == Op::Blend ? c.pBlend : c.pOpaque];
                    [e setFragmentBytes:&s.color length:sizeof(RGBA) atIndex:0];
                }
                drawFullScreen(e);
            }
            [e endEncoding];
        }
        if (!rtMode) {
            id<MTLBlitCommandEncoder> bl = [cb blitCommandEncoder];
            MTLOrigin o = MTLOriginMake((NSUInteger)copyRect.x, (NSUInteger)copyRect.y, 0);
            [bl copyFromTexture:copySrc sourceSlice:0 sourceLevel:0 sourceOrigin:o
                     sourceSize:MTLSizeMake((NSUInteger)copyRect.w, (NSUInteger)copyRect.h, 1)
                      toTexture:target destinationSlice:0 destinationLevel:0 destinationOrigin:o];
            [bl endEncoding];
        }
    }

    // CPU model of the same steps, logical RGBA per pixel.
    std::vector<int> reference() const {
        std::vector<int> img((size_t)W * H * 4, 0);
        for (const Step &s : steps) {
            if (s.load == MTLLoadActionClear) {
                int v[4];
                clearToBytes(clear, v);
                for (int i = 0; i < W * H; ++i) memcpy(&img[(size_t)i * 4], v, sizeof v);
            }
            if (s.op == Op::None) continue;
            Rect vp = s.viewport.w ? s.viewport : Rect{0, 0, W, H};
            Rect sc = s.scissor.w ? s.scissor : Rect{0, 0, W, H};
            int x0 = std::max(vp.x, sc.x), x1 = std::min(vp.x + vp.w, sc.x + sc.w);
            int y0 = std::max(vp.y, sc.y), y1 = std::min(vp.y + vp.h, sc.y + sc.h);
            FetchParams fp = fetchParams(s.fetchSeed);
            for (int y = y0; y < y1; ++y)
                for (int x = x0; x < x1; ++x) {
                    int *p = &img[((size_t)y * W + x) * 4];
                    if (s.op == Op::Blend) {
                        p[0] = blendHalf(p[0], s.color.r); p[1] = blendHalf(p[1], s.color.g);
                        p[2] = blendHalf(p[2], s.color.b);
                    } else if (s.op == Op::Opaque) {
                        clearToBytes(s.color, p);
                    } else {
                        for (int ch = 0; ch < 4; ++ch) p[ch] = applyFetch(p[ch], fp, ch);
                    }
                }
        }
        if (!rtMode)
            for (int y = copyRect.y; y < copyRect.y + copyRect.h; ++y)
                for (int x = copyRect.x; x < copyRect.x + copyRect.w; ++x) copyPixel(x, y, &img[((size_t)y * W + x) * 4]);
        return img;
    }

    void run(Ctx &c, const Config &, Result &r) override {
        if (!rtMode) {
            id<MTLCommandBuffer> cb = [c.q commandBuffer];
            blitBufferToTexture(cb, copySrcSeed, 256, copySrc, MTLOriginMake(0, 0, 0), MTLSizeMake(W, H, 1));
            submitWait(cb, "copy source seed");
        }
        // Canary + image fill (untimed; image bytes get a value no step produces by accident).
        uint8_t *p = (uint8_t *)buf.contents;
        for (size_t i = 0; i < total; ++i) p[i] = isCanary(i) ? canary(i) : 0xEE;
        id<MTLCommandBuffer> cb = [c.q commandBuffer];
        encode(c, cb);
        submitWait(cb, name());
        long long canaryTotal = 0, canaryBad = 0, firstBad = -1;
        for (size_t i = 0; i < total; ++i) {
            if (!isCanary(i)) continue;
            ++canaryTotal;
            if (p[i] != canary(i)) { ++canaryBad; if (firstBad < 0) firstBad = (long long)i; }
        }
        std::vector<int> ref = reference();
        Cmp cmp;
        for (int y = 0; y < H; ++y)
            for (int x = 0; x < W; ++x) {
                int got[4];
                loadBGRA(p + offset + y * bpr + x * 4, got);
                cmp.add(got, &ref[((size_t)y * W + x) * 4], 2);
            }
        r.pass = canaryBad == 0 && cmp.wrong == 0;
        r.correctness.set("width", JV::integer(W)).set("height", JV::integer(H))
            .set("bytes_per_row", JV::integer((long long)bpr)).set("texture_offset", JV::integer((long long)offset))
            .set("tail_bytes", JV::integer((long long)tail)).set("linear_alignment", JV::integer((long long)align))
            .set("canary", JV::str(fmtCount(canaryBad, canaryTotal)))
            .set("canary_corrupted", JV::integer(canaryBad)).set("canary_total", JV::integer(canaryTotal))
            .set("first_corrupted_offset", firstBad < 0 ? JV::null() : JV::integer(firstBad))
            .set("checked_pixels", JV::integer(cmp.checked)).set("wrong_pixels", JV::integer(cmp.wrong))
            .set("max_abs_err", JV::integer(cmp.maxErr)).set("tolerance", JV::integer(2))
            .set("render_passes", JV::integer((long long)steps.size()));
        r.verdict = "canary " + fmtCount(canaryBad, canaryTotal) + " corrupted, wrong " +
                    fmtCount(cmp.wrong, cmp.checked) + " px, max_err " + std::to_string(cmp.maxErr);
    }
};

// ----------------------------------------------------------------------------
// F. fetch_blend_order
// ----------------------------------------------------------------------------

struct FetchBlendOrder : Scenario {
    static constexpr int S = 512, TRIS = 256, REPS = 5;
    struct Tri { int x[3], y[3]; };
    std::vector<Tri> tris;
    id<MTLTexture> target;
    id<MTLBuffer> posBuf, colBuf, readback;
    MTLRenderPassDescriptor *rp;
    RGBA clear = {40 / 255.f, 80 / 255.f, 120 / 255.f, 1.f};
    std::vector<RGBA> cols;

    const char *name() const override { return "fetch_blend_order"; }
    const char *desc() const override {
        return "512x512 BGRA8, one pass, ONE draw of 256 large overlapping right triangles, programmable blend "
               "out = fb*0.5 + c_tri*0.5; must equal applying the triangles in submission order";
    }
    void setup(Ctx &c) override {
        // Right triangles with axis-aligned legs from a corner region; vertices on
        // integer (pixel-corner) coordinates, exactly one leg length odd. Then no
        // edge passes through a pixel centre, so coverage needs no tie rule.
        uint32_t rng = 0x1234567u;
        auto rnd = [&](int lo, int hi) {
            rng = rng * 1664525u + 1013904223u;
            return lo + (int)((rng >> 8) % (uint32_t)(hi - lo + 1));
        };
        for (int t = 0; t < TRIS; ++t) {
            int corner = t & 3;
            int ox = rnd(0, 24), oy = rnd(0, 24);
            int lx = rnd(300, S - ox), ly = rnd(300, S - oy);
            bool xOdd = ((t >> 2) & 1) != 0;
            if (((lx & 1) != 0) != xOdd) lx -= 1;
            if (((ly & 1) != 0) == xOdd) ly -= 1;
            int sx = (corner & 1) ? -1 : 1, sy = (corner & 2) ? -1 : 1;
            int cx = (corner & 1) ? S - ox : ox, cy = (corner & 2) ? S - oy : oy;
            tris.push_back(Tri{{cx, cx + sx * lx, cx}, {cy, cy, cy + sy * ly}});
            cols.push_back(RGBA{mid8(rnd(0, 254)), mid8(rnd(0, 254)), mid8(rnd(0, 254)), mid8(rnd(0, 254))});
        }
        target = makeTexture(c, MTLPixelFormatBGRA8Unorm, S, S, MTLTextureUsageRenderTarget);
        posBuf = makeBuffer(c, sizeof(float) * 2 * 3 * TRIS);
        colBuf = makeBuffer(c, sizeof(RGBA) * TRIS);
        readback = makeBuffer(c, (size_t)S * S * 4);
        float *pos = (float *)posBuf.contents;
        for (int t = 0; t < TRIS; ++t)
            for (int v = 0; v < 3; ++v) { pos[(t * 3 + v) * 2] = (float)tris[t].x[v]; pos[(t * 3 + v) * 2 + 1] = (float)tris[t].y[v]; }
        memcpy(colBuf.contents, cols.data(), sizeof(RGBA) * TRIS);
        rp = colorPass(target, MTLLoadActionClear, MTLStoreActionStore, clear);
    }
    // Returns the expected image; also fills overlap statistics.
    std::vector<int> reference(long long &covered, int &maxOverlap) const {
        std::vector<int> img((size_t)S * S * 4);
        int c0[4];
        clearToBytes(clear, c0);
        for (int i = 0; i < S * S; ++i) memcpy(&img[(size_t)i * 4], c0, sizeof c0);
        std::vector<int> count((size_t)S * S, 0);
        for (int t = 0; t < TRIS; ++t) {
            const Tri &tr = tris[(size_t)t];
            int minx = std::min({tr.x[0], tr.x[1], tr.x[2]}), maxx = std::max({tr.x[0], tr.x[1], tr.x[2]});
            int miny = std::min({tr.y[0], tr.y[1], tr.y[2]}), maxy = std::max({tr.y[0], tr.y[1], tr.y[2]});
            long long area = (long long)(tr.x[1] - tr.x[0]) * (tr.y[2] - tr.y[0]) -
                             (long long)(tr.y[1] - tr.y[0]) * (tr.x[2] - tr.x[0]);
            for (int py = std::max(miny, 0); py < std::min(maxy, S); ++py)
                for (int px = std::max(minx, 0); px < std::min(maxx, S); ++px) {
                    bool inside = true;
                    for (int e = 0; e < 3; ++e) {
                        int a = e, b = (e + 1) % 3;
                        // Edge function at the pixel centre, all coordinates doubled.
                        long long ev = (long long)(2 * tr.x[b] - 2 * tr.x[a]) * (2 * py + 1 - 2 * tr.y[a]) -
                                       (long long)(2 * tr.y[b] - 2 * tr.y[a]) * (2 * px + 1 - 2 * tr.x[a]);
                        if (ev == 0) fail("fetch_blend_order: triangle edge hits a pixel centre (test bug)");
                        if ((ev > 0) != (area > 0)) { inside = false; break; }
                    }
                    if (!inside) continue;
                    int *p = &img[((size_t)py * S + px) * 4];
                    const RGBA &k = cols[(size_t)t];
                    p[0] = blendHalf(p[0], k.r); p[1] = blendHalf(p[1], k.g);
                    p[2] = blendHalf(p[2], k.b); p[3] = blendHalf(p[3], k.a);
                    ++count[(size_t)py * S + px];
                }
        }
        covered = 0;
        maxOverlap = 0;
        for (int n : count) { if (n) ++covered; maxOverlap = std::max(maxOverlap, n); }
        return img;
    }
    void run(Ctx &c, const Config &, Result &r) override {
        long long covered = 0;
        int maxOverlap = 0;
        std::vector<int> ref = reference(covered, maxOverlap);
        const float invHalf[2] = {2.f / S, 2.f / S};
        JV perRep = JV::array();
        long long worst = 0;
        int maxErr = 0;
        for (int rep = 0; rep < REPS; ++rep) {
            id<MTLCommandBuffer> cb = [c.q commandBuffer];
            id<MTLRenderCommandEncoder> e = [cb renderCommandEncoderWithDescriptor:rp];
            [e setRenderPipelineState:c.pOrder];
            [e setVertexBuffer:posBuf offset:0 atIndex:0];
            [e setVertexBuffer:colBuf offset:0 atIndex:1];
            [e setVertexBytes:invHalf length:sizeof invHalf atIndex:2];
            [e drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3 * TRIS];
            [e endEncoding];
            blitTextureToBuffer(cb, target, MTLOriginMake(0, 0, 0), MTLSizeMake(S, S, 1), readback, 0, S * 4);
            submitWait(cb, "fetch_blend_order");
            Cmp cmp;
            const uint8_t *px = (const uint8_t *)readback.contents;
            for (int i = 0; i < S * S; ++i) { int got[4]; loadBGRA(px + i * 4, got); cmp.add(got, &ref[(size_t)i * 4], 2); }
            perRep.push(JV::integer(cmp.wrong));
            worst = std::max(worst, cmp.wrong);
            maxErr = std::max(maxErr, cmp.maxErr);
        }
        r.pass = worst == 0;
        r.correctness.set("triangles", JV::integer(TRIS)).set("width", JV::integer(S)).set("height", JV::integer(S))
            .set("checked_pixels", JV::integer((long long)S * S)).set("covered_pixels", JV::integer(covered))
            .set("max_overlap", JV::integer(maxOverlap)).set("reps", JV::integer(REPS))
            .set("wrong_pixels", JV::integer(worst)).set("wrong_pixels_per_rep", perRep)
            .set("max_abs_err", JV::integer(maxErr)).set("tolerance", JV::integer(2));
        r.verdict = "wrong " + fmtCount(worst, (long long)S * S) + " px (worst of " + std::to_string(REPS) +
                    " reps), max_err " + std::to_string(maxErr) + ", max overlap " + std::to_string(maxOverlap);
    }
};

// ----------------------------------------------------------------------------
// G. heap_small_rt_batch (<32K px MTLHeap RT batch — validates PR #75 TILE6_3)
// ----------------------------------------------------------------------------

struct HeapSmallRtBatch : Scenario {
    static constexpr int W = 128, H = 128, COUNT = 32;  // 16,384 px (< 32K px threshold)
    id<MTLHeap> heap;
    std::vector<id<MTLTexture>> targets;
    std::vector<MTLRenderPassDescriptor *> rpClear, rpLoad;
    id<MTLBuffer> readback;
    RGBA clearCols[COUNT], blend0[COUNT], blend1[COUNT];

    const char *name() const override { return "heap_small_rt_batch"; }
    const char *desc() const override {
        return "32 x 128x128 (16,384 px < 32K px) BGRA8 private render targets suballocated from one MTLHeap; "
               "each CB encodes Clear+Store then Load+Store 50% blend across all 32 small RTs (PR #75 TILE6_3 path)";
    }
    void setup(Ctx &c) override {
        MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                                                      width:W
                                                                                     height:H
                                                                                  mipmapped:NO];
        td.storageMode = MTLStorageModePrivate;
        td.usage = MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead;
        MTLSizeAndAlign sa = [c.dev heapTextureSizeAndAlignWithDescriptor:td];
        size_t stride = alignUp(sa.size, std::max<size_t>(sa.align, 4096));
        MTLHeapDescriptor *hd = [MTLHeapDescriptor new];
        hd.storageMode = MTLStorageModePrivate;
        hd.type = MTLHeapTypeAutomatic;
        hd.hazardTrackingMode = MTLHazardTrackingModeTracked;
        hd.size = stride * (size_t)COUNT + 65536;
        heap = [c.dev newHeapWithDescriptor:hd];
        if (!heap) fail("newHeapWithDescriptor failed for heap_small_rt_batch");
        targets.reserve(COUNT);
        rpClear.reserve(COUNT);
        rpLoad.reserve(COUNT);
        for (int i = 0; i < COUNT; ++i) {
            id<MTLTexture> t = [heap newTextureWithDescriptor:td];
            if (!t) fail("MTLHeap newTextureWithDescriptor failed at index " + std::to_string(i));
            targets.push_back(t);
            uint32_t h0 = hash32((uint32_t)i * 3u + 11u);
            uint32_t h1 = hash32((uint32_t)i * 3u + 12u);
            uint32_t h2 = hash32((uint32_t)i * 3u + 13u);
            clearCols[i] = RGBA{(float)(h0 & 255u) / 255.f, (float)((h0 >> 8) & 255u) / 255.f,
                                (float)((h0 >> 16) & 255u) / 255.f, 1.f};
            blend0[i] = RGBA{mid8((int)(h1 & 254u)), mid8((int)((h1 >> 8) & 254u)), mid8((int)((h1 >> 16) & 254u)), 0.5f};
            blend1[i] = RGBA{mid8((int)(h2 & 254u)), mid8((int)((h2 >> 8) & 254u)), mid8((int)((h2 >> 16) & 254u)), 0.5f};
            rpClear.push_back(colorPass(t, MTLLoadActionClear, MTLStoreActionStore, clearCols[i]));
            rpLoad.push_back(colorPass(t, MTLLoadActionLoad, MTLStoreActionStore, clearCols[i]));
        }
        readback = makeBuffer(c, (size_t)COUNT * W * H * 4);
    }
    void encode(Ctx &c, id<MTLCommandBuffer> cb) {
        for (int i = 0; i < COUNT; ++i) {
            id<MTLRenderCommandEncoder> e0 = [cb renderCommandEncoderWithDescriptor:rpClear[(size_t)i]];
            [e0 setRenderPipelineState:c.pBlend];
            [e0 setFragmentBytes:&blend0[i] length:sizeof(RGBA) atIndex:0];
            drawFullScreen(e0);
            [e0 endEncoding];

            id<MTLRenderCommandEncoder> e1 = [cb renderCommandEncoderWithDescriptor:rpLoad[(size_t)i]];
            [e1 setRenderPipelineState:c.pBlend];
            [e1 setFragmentBytes:&blend1[i] length:sizeof(RGBA) atIndex:0];
            drawFullScreen(e1);
            [e1 endEncoding];
        }
    }
    void run(Ctx &c, const Config &cfg, Result &r) override {
        r.timed = true;
        r.samples = runTimed(c, cfg, [&](id<MTLCommandBuffer> cb) { encode(c, cb); });
        // Read back all 32 small heap RTs and verify every pixel.
        id<MTLCommandBuffer> cb = [c.q commandBuffer];
        const size_t texBytes = (size_t)W * H * 4;
        for (int i = 0; i < COUNT; ++i) {
            blitTextureToBuffer(cb, targets[(size_t)i], MTLOriginMake(0, 0, 0), MTLSizeMake(W, H, 1),
                                readback, (size_t)i * texBytes, W * 4);
        }
        submitWait(cb, "heap_small_rt_batch readback");
        Cmp cmp;
        const uint8_t *base = (const uint8_t *)readback.contents;
        for (int i = 0; i < COUNT; ++i) {
            int exp[4];
            clearToBytes(clearCols[i], exp);
            exp[0] = blendHalf(blendHalf(exp[0], blend0[i].r), blend1[i].r);
            exp[1] = blendHalf(blendHalf(exp[1], blend0[i].g), blend1[i].g);
            exp[2] = blendHalf(blendHalf(exp[2], blend0[i].b), blend1[i].b);
            const uint8_t *px = base + (size_t)i * texBytes;
            for (int p = 0; p < W * H; ++p) {
                int got[4];
                loadBGRA(px + p * 4, got);
                cmp.add(got, exp, 2);
            }
        }
        r.pass = cmp.wrong == 0;
        r.correctness.set("targets", JV::integer(COUNT)).set("width", JV::integer(W)).set("height", JV::integer(H))
            .set("pixels_per_target", JV::integer(W * H))
            .set("checked_pixels", JV::integer(cmp.checked)).set("wrong_pixels", JV::integer(cmp.wrong))
            .set("max_abs_err", JV::integer(cmp.maxErr)).set("tolerance", JV::integer(2));
        r.verdict = "wrong " + fmtCount(cmp.wrong, cmp.checked) + " px across " + std::to_string(COUNT) +
                    " heap RTs, max_err " + std::to_string(cmp.maxErr);
    }
};

// ----------------------------------------------------------------------------
// H. cross_cb_ubo_sync (cross-CB UBO write-after-read / read-after-write sync)
// ----------------------------------------------------------------------------

struct CrossCbUboSync : Scenario {
    static constexpr int W = 256, H = 256, CHAIN = 16;
    struct UboChain {
        uint32_t state[4];
        float color[4];
    };
    static_assert(sizeof(UboChain) == 32, "UboChain layout");
    id<MTLTexture> target;
    id<MTLBuffer> uboBuf[CHAIN + 1];
    id<MTLBuffer> readback;
    MTLRenderPassDescriptor *rpClear, *rpLoad;
    RGBA clear = {32 / 255.f, 96 / 255.f, 160 / 255.f, 1.f};
    uint32_t stepCfg[CHAIN][4];

    const char *name() const override { return "cross_cb_ubo_sync"; }
    const char *desc() const override {
        return "16 chained command buffers per iteration: each CB computes a new 32B UBO from the previous CB's "
               "UBO output and immediately binds it as a fragment constant UBO on a 256x256 BGRA8 target (PR #74 _gpuUboStageBo)";
    }
    static void seedInitialUbo(UboChain &u) {
        u.state[0] = 0x13579bdfU; u.state[1] = 0x2468ace0U; u.state[2] = 0xdeadbeefU; u.state[3] = 0U;
        u.color[0] = mid8(100); u.color[1] = mid8(150); u.color[2] = mid8(200); u.color[3] = 0.5f;
    }
    void setup(Ctx &c) override {
        target = makeTexture(c, MTLPixelFormatBGRA8Unorm, W, H, MTLTextureUsageRenderTarget);
        for (int i = 0; i <= CHAIN; ++i) uboBuf[i] = makeBuffer(c, 256);
        readback = makeBuffer(c, (size_t)W * H * 4);
        rpClear = colorPass(target, MTLLoadActionClear, MTLStoreActionStore, clear);
        rpLoad = colorPass(target, MTLLoadActionLoad, MTLStoreActionStore, clear);
        for (int k = 0; k < CHAIN; ++k) {
            stepCfg[k][0] = hash32((uint32_t)k * 4u + 1u);
            stepCfg[k][1] = hash32((uint32_t)k * 4u + 2u);
            stepCfg[k][2] = hash32((uint32_t)k * 4u + 3u);
            stepCfg[k][3] = (uint32_t)k;
        }
        UboChain initU;
        seedInitialUbo(initU);
        memcpy(uboBuf[0].contents, &initU, sizeof(initU));
    }
    Sample runOneChain(Ctx &c) {
        const float zeroBias[4] = {0.f, 0.f, 0.f, 0.f};
        id<MTLCommandBuffer> cbs[CHAIN];
        uint64_t t0 = mach_absolute_time();
        for (int k = 0; k < CHAIN; ++k) {
            id<MTLCommandBuffer> cb = [c.q commandBuffer];
            id<MTLComputeCommandEncoder> ce = [cb computeCommandEncoder];
            [ce setComputePipelineState:c.cpUboStep];
            [ce setBuffer:uboBuf[k] offset:0 atIndex:0];
            [ce setBuffer:uboBuf[k + 1] offset:0 atIndex:1];
            [ce setBytes:stepCfg[k] length:sizeof(stepCfg[k]) atIndex:2];
            [ce dispatchThreadgroups:MTLSizeMake(1, 1, 1) threadsPerThreadgroup:MTLSizeMake(1, 1, 1)];
            [ce endEncoding];

            id<MTLRenderCommandEncoder> re = [cb renderCommandEncoderWithDescriptor:(k == 0 ? rpClear : rpLoad)];
            [re setRenderPipelineState:c.pUboBlend];
            [re setFragmentBuffer:uboBuf[k + 1] offset:0 atIndex:0];
            [re setFragmentBytes:zeroBias length:sizeof(zeroBias) atIndex:1];
            drawFullScreen(re);
            [re endEncoding];
            cbs[k] = cb;
        }
        uint64_t t1 = mach_absolute_time();
        for (int k = 0; k < CHAIN; ++k) [cbs[k] commit];
        [cbs[CHAIN - 1] waitUntilCompleted];
        uint64_t t2 = mach_absolute_time();
        double gpuSum = 0.0;
        bool allGpuValid = true;
        for (int k = 0; k < CHAIN; ++k) {
            [cbs[k] waitUntilCompleted];
            checkCompleted(cbs[k], "cross_cb_ubo_sync");
            CFTimeInterval gs = cbs[k].GPUStartTime, ge = cbs[k].GPUEndTime;
            if (gs != 0 && ge != 0) gpuSum += (ge - gs) * 1000.0;
            else allGpuValid = false;
        }
        Sample s;
        s.encodeMs = (double)(t1 - t0) * g_tick_ms;
        s.wallMs = (double)(t2 - t1) * g_tick_ms;
        if (allGpuValid) s.gpuMs = gpuSum;
        return s;
    }
    void run(Ctx &c, const Config &cfg, Result &r) override {
        for (int i = 0; i < cfg.warmup; ++i) {
            @autoreleasepool { (void)runOneChain(c); }
        }
        r.timed = true;
        r.samples.reserve((size_t)cfg.iters);
        for (int i = 0; i < cfg.iters; ++i) {
            @autoreleasepool { r.samples.push_back(runOneChain(c)); }
        }
        // Verification: fresh initial UBO, one 16-CB chain, read back final UBO + 256x256 RT.
        UboChain cur;
        seedInitialUbo(cur);
        memcpy(uboBuf[0].contents, &cur, sizeof(cur));
        (void)runOneChain(c);
        id<MTLCommandBuffer> cbRb = [c.q commandBuffer];
        blitTextureToBuffer(cbRb, target, MTLOriginMake(0, 0, 0), MTLSizeMake(W, H, 1), readback, 0, W * 4);
        submitWait(cbRb, "cross_cb_ubo_sync readback");

        // CPU reference matching ubo_step_cs + fixed-function 50% blend.
        int expPx[4];
        clearToBytes(clear, expPx);
        for (int k = 0; k < CHAIN; ++k) {
            uint32_t s0 = (cur.state[0] * 1664525U + 1013904223U) ^ stepCfg[k][0];
            uint32_t s1 = (cur.state[1] * 22695477U + 1U) ^ stepCfg[k][1];
            uint32_t s2 = (cur.state[2] ^ (s0 >> 7)) + stepCfg[k][2];
            uint32_t s3 = cur.state[3] + 1U;
            cur.state[0] = s0; cur.state[1] = s1; cur.state[2] = s2; cur.state[3] = s3;
            double cr = ((double)(s0 & 254U) + 0.5) / 255.0;
            double cg = ((double)(s1 & 254U) + 0.5) / 255.0;
            double cb = ((double)(s2 & 254U) + 0.5) / 255.0;
            expPx[0] = blendHalf(expPx[0], cr);
            expPx[1] = blendHalf(expPx[1], cg);
            expPx[2] = blendHalf(expPx[2], cb);
        }
        UboChain gotUbo;
        memcpy(&gotUbo, uboBuf[CHAIN].contents, sizeof(gotUbo));
        long long uboWrong = 0;
        for (int i = 0; i < 4; ++i) if (gotUbo.state[i] != cur.state[i]) ++uboWrong;
        Cmp cmp;
        const uint8_t *px = (const uint8_t *)readback.contents;
        for (int i = 0; i < W * H; ++i) {
            int got[4];
            loadBGRA(px + i * 4, got);
            cmp.add(got, expPx, 2);
        }
        r.pass = (uboWrong == 0 && cmp.wrong == 0);
        r.correctness.set("chain_length", JV::integer(CHAIN)).set("ubo_state_wrong_words", JV::integer(uboWrong))
            .set("checked_pixels", JV::integer(cmp.checked)).set("wrong_pixels", JV::integer(cmp.wrong))
            .set("max_abs_err", JV::integer(cmp.maxErr)).set("tolerance", JV::integer(2));
        r.verdict = "ubo_wrong " + std::to_string(uboWrong) + "/4 words, wrong " + fmtCount(cmp.wrong, cmp.checked) +
                    " px, max_err " + std::to_string(cmp.maxErr);
    }
};

// ----------------------------------------------------------------------------
// I. cs_indirect_argbuf_t2 (CS_IND 64x1x1 + 8x8x1 + Tier-2 Argument Buffers)
// ----------------------------------------------------------------------------

struct CsIndirectArgbufT2 : Scenario {
    static constexpr uint32_t SIDE = 256;
    static constexpr uint32_t ELEMS = SIDE * SIDE;  // 65,536 elements
    static constexpr int PAIRS = 4;                 // 8 CS_IND dispatches per CB (4x 64x1x1 + 4x 8x8x1)
    id<MTLBuffer> bufA, bufB, indirectBuf;
    id<MTLBuffer> params64[PAIRS], params8x8[PAIRS];
    id<MTLBuffer> argBuf64[PAIRS], argBuf8x8[PAIRS];
    uint32_t cfg64[PAIRS][4], cfg8x8[PAIRS][4];

    const char *name() const override { return "cs_indirect_argbuf_t2"; }
    const char *desc() const override {
        return "8 indirect compute dispatches per CB (4x CS_IND 64x1x1 + 4x CS_IND 8x8x1 over 65,536 u32 elements) "
               "using Tier-2 MTLArgumentEncoder resource tables (validates PR #74 wave128 + ARGBUF_TP_PTR)";
    }
    static uint32_t csMix(uint32_t v, uint32_t k0, uint32_t k1) {
        v ^= v >> 16;
        v *= 0x7feb352du;
        v ^= k0;
        v ^= v >> 15;
        v *= 0x846ca68bu;
        v += k1;
        v ^= v >> 16;
        return v;
    }
    static uint32_t seedVal(uint32_t i) { return hash32(i ^ 0x5a5a1234u); }

    void setup(Ctx &c) override {
        bufA = makeBuffer(c, (size_t)ELEMS * sizeof(uint32_t));
        bufB = makeBuffer(c, (size_t)ELEMS * sizeof(uint32_t));
        // Indirect args buffer: slot 0 = {1024, 1, 1} for 64x1x1, slot 1 = {32, 32, 1} for 8x8x1
        indirectBuf = makeBuffer(c, 2 * sizeof(MTLDispatchThreadgroupsIndirectArguments));
        auto *ind = (MTLDispatchThreadgroupsIndirectArguments *)indirectBuf.contents;
        ind[0] = MTLDispatchThreadgroupsIndirectArguments{{ELEMS / 64u, 1u, 1u}};
        ind[1] = MTLDispatchThreadgroupsIndirectArguments{{SIDE / 8u, SIDE / 8u, 1u}};

        id<MTLArgumentEncoder> enc64 = [c.fnCsInd64 newArgumentEncoderWithBufferIndex:0];
        id<MTLArgumentEncoder> enc8 = [c.fnCsInd8x8 newArgumentEncoderWithBufferIndex:0];
        if (!enc64 || !enc8) fail("newArgumentEncoderWithBufferIndex:0 returned nil");

        for (int p = 0; p < PAIRS; ++p) {
            cfg64[p][0] = ELEMS;
            cfg64[p][1] = hash32((uint32_t)p * 8u + 101u);
            cfg64[p][2] = hash32((uint32_t)p * 8u + 102u);
            cfg64[p][3] = hash32((uint32_t)p * 8u + 103u);
            params64[p] = makeBuffer(c, sizeof(cfg64[p]));
            memcpy(params64[p].contents, cfg64[p], sizeof(cfg64[p]));

            argBuf64[p] = makeBuffer(c, enc64.encodedLength);
            [enc64 setArgumentBuffer:argBuf64[p] offset:0];
            [enc64 setBuffer:bufA offset:0 atIndex:0];
            [enc64 setBuffer:bufB offset:0 atIndex:1];
            [enc64 setBuffer:params64[p] offset:0 atIndex:2];

            cfg8x8[p][0] = SIDE;
            cfg8x8[p][1] = SIDE;
            cfg8x8[p][2] = hash32((uint32_t)p * 8u + 201u);
            cfg8x8[p][3] = hash32((uint32_t)p * 8u + 202u);
            params8x8[p] = makeBuffer(c, sizeof(cfg8x8[p]));
            memcpy(params8x8[p].contents, cfg8x8[p], sizeof(cfg8x8[p]));

            argBuf8x8[p] = makeBuffer(c, enc8.encodedLength);
            [enc8 setArgumentBuffer:argBuf8x8[p] offset:0];
            [enc8 setBuffer:bufB offset:0 atIndex:0];
            [enc8 setBuffer:bufA offset:0 atIndex:1];
            [enc8 setBuffer:params8x8[p] offset:0 atIndex:2];
        }
        uint32_t *a = (uint32_t *)bufA.contents;
        for (uint32_t i = 0; i < ELEMS; ++i) a[i] = seedVal(i);
    }

    void encode(Ctx &c, id<MTLCommandBuffer> cb) {
        id<MTLComputeCommandEncoder> ce = [cb computeCommandEncoder];
        [ce useResource:bufA usage:MTLResourceUsageRead | MTLResourceUsageWrite];
        [ce useResource:bufB usage:MTLResourceUsageRead | MTLResourceUsageWrite];
        for (int p = 0; p < PAIRS; ++p) {
            [ce useResource:params64[p] usage:MTLResourceUsageRead];
            [ce setComputePipelineState:c.cpCsInd64];
            [ce setBuffer:argBuf64[p] offset:0 atIndex:0];
            [ce dispatchThreadgroupsWithIndirectBuffer:indirectBuf
                                  indirectBufferOffset:0
                                 threadsPerThreadgroup:MTLSizeMake(64, 1, 1)];

            [ce useResource:params8x8[p] usage:MTLResourceUsageRead];
            [ce setComputePipelineState:c.cpCsInd8x8];
            [ce setBuffer:argBuf8x8[p] offset:0 atIndex:0];
            [ce dispatchThreadgroupsWithIndirectBuffer:indirectBuf
                                  indirectBufferOffset:sizeof(MTLDispatchThreadgroupsIndirectArguments)
                                 threadsPerThreadgroup:MTLSizeMake(8, 8, 1)];
        }
        [ce endEncoding];
    }

    void run(Ctx &c, const Config &cfg, Result &r) override {
        r.timed = true;
        r.samples = runTimed(c, cfg, [&](id<MTLCommandBuffer> cb) { encode(c, cb); });
        // Fresh seed -> one untimed verification CB -> exact per-element comparison.
        uint32_t *a = (uint32_t *)bufA.contents;
        for (uint32_t i = 0; i < ELEMS; ++i) a[i] = seedVal(i);
        id<MTLCommandBuffer> cb = [c.q commandBuffer];
        encode(c, cb);
        submitWait(cb, "cs_indirect_argbuf_t2 verification");

        long long wrong = 0;
        const uint32_t *got = (const uint32_t *)bufA.contents;
        for (uint32_t i = 0; i < ELEMS; ++i) {
            uint32_t v = seedVal(i);
            uint32_t gx = i % SIDE, gy = i / SIDE;
            for (int p = 0; p < PAIRS; ++p) {
                v = csMix(v, cfg64[p][1] ^ i, cfg64[p][2]);
                v = csMix(v, cfg64[p][3], cfg64[p][1] + i);
                v = csMix(v, cfg8x8[p][2] ^ i, cfg8x8[p][3]);
                v = csMix(v, cfg8x8[p][3] ^ (gx * 131u + gy * 17u), cfg8x8[p][2]);
            }
            if (got[i] != v) ++wrong;
        }
        r.pass = wrong == 0;
        r.correctness.set("elements", JV::integer(ELEMS)).set("dispatch_pairs", JV::integer(PAIRS))
            .set("argbuf_tier", JV::integer((long long)c.dev.argumentBuffersSupport + 1))
            .set("wrong_elements", JV::integer(wrong));
        r.verdict = "wrong " + fmtCount(wrong, ELEMS) + " u32 elements across " + std::to_string(PAIRS * 2) +
                    " CS_IND dispatches (tier " + std::to_string((long long)c.dev.argumentBuffersSupport + 1) + ")";
    }
};

// ============================================================================
// Output
// ============================================================================

JV resultJson(const Result &r) {
    JV j = JV::object();
    j.set("name", JV::str(r.name)).set("description", JV::str(r.desc)).set("timed", JV::boolean(r.timed));
    if (r.timed) {
        std::vector<double> g, w, e;
        size_t positive = 0, nulls = 0;
        JV sg = JV::array(), sw = JV::array(), se = JV::array();
        for (const Sample &s : r.samples) {
            g.push_back(s.gpuMs); w.push_back(s.wallMs); e.push_back(s.encodeMs);
            if (std::isnan(s.gpuMs)) ++nulls;
            else if (s.gpuMs > 0) ++positive;
            sg.push(JV::num(s.gpuMs)); sw.push(JV::num(s.wallMs)); se.push(JV::num(s.encodeMs));
        }
        size_t n = r.samples.size();
        j.set("n", JV::integer((long long)n)).set("gpu_ms", statsJson(computeStats(g)))
         .set("wall_ms", statsJson(computeStats(w))).set("encode_ms", statsJson(computeStats(e)))
         .set("gpu_ms_positive_fraction", n ? JV::num((double)positive / (double)n) : JV::null())
         .set("gpu_ms_null_samples", JV::integer((long long)nulls))
         .set("samples", JV::object().set("gpu_ms", sg).set("wall_ms", sw).set("encode_ms", se));
    }
    j.set("pass", JV::boolean(r.pass)).set("error", r.error.empty() ? JV::null() : JV::str(r.error))
     .set("correctness", r.correctness);
    return j;
}

std::string fmtMs(double v) {
    char b[32];
    if (!std::isfinite(v)) return "-";
    snprintf(b, sizeof b, "%.3f", v);
    return b;
}

void printSummary(const std::vector<Result> &results) {
    fprintf(stderr, "\n%-24s %-26s %-26s %-9s %s\n", "timed scenario", "gpu_ms p50/p95/p99", "wall_ms p50/p95/p99",
            "enc p50", "gpu>0");
    for (const Result &r : results) {
        if (!r.timed) continue;
        std::vector<double> g, w, e;
        size_t positive = 0;
        for (const Sample &s : r.samples) {
            g.push_back(s.gpuMs); w.push_back(s.wallMs); e.push_back(s.encodeMs);
            if (s.gpuMs > 0) ++positive;
        }
        Stats sg = computeStats(g), sw = computeStats(w), se = computeStats(e);
        std::string gs = fmtMs(sg.p50) + "/" + fmtMs(sg.p95) + "/" + fmtMs(sg.p99);
        std::string ws = fmtMs(sw.p50) + "/" + fmtMs(sw.p95) + "/" + fmtMs(sw.p99);
        fprintf(stderr, "%-24s %-26s %-26s %-9s %zu/%zu\n", r.name.c_str(), gs.c_str(), ws.c_str(),
                fmtMs(se.p50).c_str(), positive, r.samples.size());
    }
    fprintf(stderr, "\n%-24s %-6s %s\n", "correctness", "result", "detail");
    for (const Result &r : results) {
        const char *res = !r.error.empty() ? "ERROR" : (r.pass ? "PASS" : "FAIL");
        fprintf(stderr, "%-24s %-6s %s\n", r.name.c_str(), res, r.error.empty() ? r.verdict.c_str() : r.error.c_str());
    }
}

void usage(FILE *f) {
    fprintf(f,
            "usage: nm-gpubench [--iters N] [--warmup N] [--only name[,name...]] [--json out.json]\n"
            "  --iters N    timed iterations per timed scenario (default 60)\n"
            "  --warmup N   untimed warmup iterations (default 5)\n"
            "  --only LIST  comma-separated scenario names\n"
            "  --json PATH  write the JSON document to PATH instead of stdout\n"
            "scenarios: pass_fusion_plain_1k fetch_blend_heavy blur_chain_offscreen pass_fusion_matrix\n"
            "           optc_boundary_sentinel optc_rt_sentinel fetch_blend_order\n"
            "           heap_small_rt_batch cross_cb_ubo_sync cs_indirect_argbuf_t2\n"
            "Human summary goes to stderr. Exit status: 0 all pass, 1 a check failed/errored, 2 usage, 3 no device.\n");
}

bool parseInt(const char *s, int &out) {
    char *end = nullptr;
    long v = strtol(s, &end, 10);
    if (!s[0] || *end || v < 0 || v > 1000000) return false;
    out = (int)v;
    return true;
}

}  // namespace

int main(int argc, char **argv) {
    @autoreleasepool {
        initClock();
        Config cfg;
        for (int i = 1; i < argc; ++i) {
            std::string a = argv[i];
            auto next = [&]() -> const char * {
                if (i + 1 >= argc) { fprintf(stderr, "missing value for %s\n", a.c_str()); usage(stderr); exit(2); }
                return argv[++i];
            };
            if (a == "--iters") { if (!parseInt(next(), cfg.iters) || cfg.iters < 1) { usage(stderr); return 2; } }
            else if (a == "--warmup") { if (!parseInt(next(), cfg.warmup)) { usage(stderr); return 2; } }
            else if (a == "--only") {
                std::string list = next();
                size_t pos = 0;
                while (pos <= list.size()) {
                    size_t comma = list.find(',', pos);
                    if (comma == std::string::npos) comma = list.size();
                    if (comma > pos) cfg.only.push_back(list.substr(pos, comma - pos));
                    pos = comma + 1;
                }
            } else if (a == "--json") cfg.jsonPath = next();
            else if (a == "-h" || a == "--help") { usage(stdout); return 0; }
            else { fprintf(stderr, "unknown argument %s\n", a.c_str()); usage(stderr); return 2; }
        }

        std::vector<std::unique_ptr<Scenario>> all;
        all.emplace_back(new PassFusionPlain1k);
        all.emplace_back(new FetchBlendHeavy);
        all.emplace_back(new BlurChainOffscreen);
        all.emplace_back(new PassFusionMatrix);
        all.emplace_back(new OptcSentinel(false));
        all.emplace_back(new OptcSentinel(true));
        all.emplace_back(new FetchBlendOrder);
        all.emplace_back(new HeapSmallRtBatch);
        all.emplace_back(new CrossCbUboSync);
        all.emplace_back(new CsIndirectArgbufT2);
        for (const std::string &n : cfg.only) {
            bool known = std::any_of(all.begin(), all.end(), [&](const auto &s) { return n == s->name(); });
            if (!known) { fprintf(stderr, "unknown scenario %s\n", n.c_str()); usage(stderr); return 2; }
        }
        std::vector<Scenario *> selected;
        for (auto &s : all)
            if (cfg.only.empty() || std::find(cfg.only.begin(), cfg.only.end(), s->name()) != cfg.only.end())
                selected.push_back(s.get());

        Ctx ctx;
        try {
            initContext(ctx);
        } catch (const std::exception &e) {
            fprintf(stderr, "nm-gpubench: %s\n", e.what());
            return 3;
        }
        const char *ts = getenv("NM_GPU_TIMESTAMPS");
        std::string os = nsstr([[NSProcessInfo processInfo] operatingSystemVersionString]);
        std::string devName = nsstr(ctx.dev.name);
        fprintf(stderr, "nm-gpubench\n  device            : %s\n  os                : %s\n"
                        "  NM_GPU_TIMESTAMPS : %s\n  iters=%d warmup=%d\n",
                devName.c_str(), os.c_str(), ts ? ts : "<unset>", cfg.iters, cfg.warmup);

        // Setup phase: every GPU object of every selected scenario, before any timed loop.
        std::vector<Result> results(selected.size());
        for (size_t i = 0; i < selected.size(); ++i) {
            results[i].name = selected[i]->name();
            results[i].desc = selected[i]->desc();
            try {
                selected[i]->setup(ctx);
            } catch (const std::exception &e) {
                results[i].error = std::string("setup: ") + e.what();
            }
        }
        // Run phase.
        for (size_t i = 0; i < selected.size(); ++i) {
            Result &r = results[i];
            if (!r.error.empty()) continue;
            fprintf(stderr, "running %s ...\n", r.name.c_str());
            @autoreleasepool {
                try {
                    selected[i]->run(ctx, cfg, r);
                    r.ran = true;
                } catch (const std::exception &e) {
                    r.error = e.what();
                    r.pass = false;
                }
            }
        }
        printSummary(results);

        bool allPass = std::all_of(results.begin(), results.end(),
                                   [](const Result &r) { return r.error.empty() && r.pass; });
        JV doc = JV::object();
        JV only = JV::array();
        for (const std::string &n : cfg.only) only.push(JV::str(n));
        doc.set("tool", JV::str("nm-gpubench")).set("schema_version", JV::integer(1))
           .set("device", JV::object().set("name", JV::str(devName))
                              .set("has_unified_memory", JV::boolean(ctx.dev.hasUnifiedMemory))
                              .set("min_linear_texture_alignment_bgra8",
                                   JV::integer((long long)[ctx.dev minimumLinearTextureAlignmentForPixelFormat:
                                                                           MTLPixelFormatBGRA8Unorm])))
           .set("os", JV::str(os))
           .set("env", JV::object().set("NM_GPU_TIMESTAMPS", ts ? JV::str(ts) : JV::null()))
           .set("config", JV::object().set("iters", JV::integer(cfg.iters)).set("warmup", JV::integer(cfg.warmup))
                              .set("only", only).set("percentiles", JV::str("nearest-rank over all samples")))
           .set("all_pass", JV::boolean(allPass));
        JV list = JV::array();
        for (const Result &r : results) list.push(resultJson(r));
        doc.set("scenarios", list);
        std::string text;
        doc.write(text, 0);
        text += '\n';
        if (cfg.jsonPath.empty()) {
            fwrite(text.data(), 1, text.size(), stdout);
        } else {
            FILE *f = fopen(cfg.jsonPath.c_str(), "w");
            if (!f || fwrite(text.data(), 1, text.size(), f) != text.size() || fclose(f) != 0) {
                fprintf(stderr, "nm-gpubench: cannot write %s\n", cfg.jsonPath.c_str());
                return 1;
            }
            fprintf(stderr, "\nJSON written to %s\n", cfg.jsonPath.c_str());
        }
        fprintf(stderr, "\noverall: %s\n", allPass ? "PASS" : "FAIL");
        return allPass ? 0 : 1;
    }
}
