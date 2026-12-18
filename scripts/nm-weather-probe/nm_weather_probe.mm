// nm-weather-probe: isolate the exact A740 GPU/NativeMetal primitive behind the Weather.app <500 ms freeze.
//
// Each case runs a minimal standalone Metal render pass (no Weather.app, no TAL relaunch), flushing
// F_FULLFSYNC to --log BEFORE committing GPU work so any freeze/reboot pinpoints the exact case.
//
// Safe (legal Metal API) cases:
//   t1_tier2_valid       : Tier-2 argbuf dynamic texture + sampler (sam.s2en.uniform.base2 ... a1.x)
//   t2_tier2_null_tex    : Tier-2 argbuf nil texture (slot 0 A6XX_TEX_BUFFER null desc) sampled via 2D sam
//   t4_ldg_valid         : Tier-2 64-bit device pointer ldg + bounded loop + discard_fragment()
//   t7_tiled_d32s8_kill  : 252x96 SYSMEM + TILE6_3 D32F_S8 + Late-Z kill + 16 sequential Tier-2+ldg quads
//   t8_vs_resinfo_isam   : VS reading constant/device buffers + dynamic indexing (particle_quad_vert pattern)
//
// Fault-injection cases (require --allow-fault):
//   t3_tier2_oob_slot    : Tier-2 base2 sam with out-of-bounds slot (0x1000000) -> TPL1 unmapped SMMU fetch
//   t5_ldg_null          : Raw 64-bit ldg from NULL (0x0) -> SP unmapped SMMU fetch
//   t6_ldg_unmapped      : Raw 64-bit ldg from unmapped 48-bit VA (0x0000ffffdead0000)
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <fcntl.h>
#include <mach/mach_time.h>
#include <sys/stat.h>
#include <sys/sysctl.h>
#include <unistd.h>

#include <algorithm>
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

namespace {

constexpr NSUInteger kW = 252;
constexpr NSUInteger kH = 96;
constexpr double kWaitGraceS = 15.0;

NSString *const kSource = @R"(
#include <metal_stdlib>
using namespace metal;

struct VSOut {
    float4 pos [[position]];
    float2 uv;
    float4 color [[flat]];
};

vertex VSOut quad_vs(uint vid [[vertex_id]]) {
    const float2 p[4] = { float2(-1, -1), float2(1, -1), float2(-1, 1), float2(1, 1) };
    const float2 u[4] = { float2(0, 0),   float2(1, 0),  float2(0, 1),  float2(1, 1) };
    VSOut o;
    o.pos = float4(p[vid & 3u], 0.5, 1.0);
    o.uv = u[vid & 3u];
    o.color = float4(1.0, 1.0, 1.0, 1.0);
    return o;
}

struct VsParams {
    uint count;
    uint stride;
    uint offset;
    uint mode;
};

vertex VSOut isam_vs(uint vid [[vertex_id]],
                     constant VsParams &vp [[buffer(1)]],
                     device const uint *vdata [[buffer(5)]]) {
    const float2 p[4] = { float2(-1, -1), float2(1, -1), float2(-1, 1), float2(1, 1) };
    const float2 u[4] = { float2(0, 0),   float2(1, 0),  float2(0, 1),  float2(1, 1) };
    uint idx = vp.offset + (vid % max(vp.count, 1u)) * vp.stride;
    uint raw = vdata[idx];
    VSOut o;
    o.pos = float4(p[vid & 3u], 0.5, 1.0);
    o.uv = u[vid & 3u];
    o.color = float4(float(raw & 255u) / 255.0, float((raw >> 8) & 255u) / 255.0, 0.25, 1.0);
    return o;
}

struct Tier2Args {
    sampler smp [[id(0)]];
    array<texture2d<half>, 2> tex [[id(1)]];
    uint pick [[id(3)]];
    uint force_kill [[id(4)]];
};

fragment half4 fs_tier2_sam(VSOut in [[stage_in]],
                            constant Tier2Args &args [[buffer(2)]]) {
    half4 c = args.tex[args.pick & 1u].sample(args.smp, in.uv);
    if (args.force_kill != 0u && c.a < 0.001h) {
        discard_fragment();
    }
    return c;
}

struct LdgArgs {
    device const uint *data [[id(0)]];
    uint force_kill [[id(1)]];
    uint pad [[id(2)]];
};

fragment half4 fs_ldg(VSOut in [[stage_in]],
                      constant LdgArgs &args [[buffer(0)]]) {
    if (args.force_kill != 0u && in.pos.x < 10.0f) {
        discard_fragment();
    }
    uint count = args.data[0];
    uint acc = count;
    uint n = min(count, 64u);
    for (uint i = 0; i < n; ++i) {
        acc += args.data[i + 1u];
    }
    return half4(half(acc & 255u) / 255.0h, half((acc >> 8) & 255u) / 255.0h, 0.5h, 1.0h);
}

fragment half4 fs_particle_clone(VSOut in [[stage_in]],
                                 constant LdgArgs &largs [[buffer(0)]],
                                 constant Tier2Args &targs [[buffer(2)]]) {
    half a = targs.tex[targs.pick & 1u].sample(targs.smp, in.uv).a;
    if (targs.force_kill != 0u && (a < 0.001h || in.pos.x < 4.0f)) {
        discard_fragment();
    }
    half3 rgb = targs.tex[(targs.pick + 1u) & 1u].sample(targs.smp, in.uv).rgb;
    uint count = largs.data[0];
    uint acc = 0;
    uint n = min(count, 32u);
    for (uint i = 0; i < n; ++i) {
        acc += largs.data[i + 1u];
    }
    half g = half(acc & 255u) / 255.0h;
    return half4(rgb.r, g, rgb.b, a);
}

fragment half4 fs_passthru(VSOut in [[stage_in]]) {
    return half4(in.color);
}
)";

int gLog = -1;
__attribute__((format(printf, 1, 2))) void say(const char *fmt, ...) {
    char line[1400];
    const time_t now = time(nullptr);
    struct tm tm{};
    localtime_r(&now, &tm);
    size_t n = strftime(line, sizeof line, "%Y-%m-%d %H:%M:%S ", &tm);
    va_list ap;
    va_start(ap, fmt);
    const int w = vsnprintf(line + n, sizeof line - n - 1, fmt, ap);
    va_end(ap);
    n = std::min(n + size_t(std::max(w, 0)), sizeof line - 2);
    line[n++] = '\n';
    (void)!write(STDOUT_FILENO, line, n);
    if (gLog >= 0) {
        (void)!write(gLog, line, n);
        if (fcntl(gLog, F_FULLFSYNC) != 0) (void)fsync(gLog);
    }
}

double msSince(uint64_t t0) {
    static const mach_timebase_info_data_t tb = [] {
        mach_timebase_info_data_t t;
        mach_timebase_info(&t);
        return t;
    }();
    return double(mach_absolute_time() - t0) * tb.numer / tb.denom / 1e6;
}

std::string bootArgs() {
    size_t len = 0;
    if (sysctlbyname("kern.bootargs", nullptr, &len, nullptr, 0) != 0 || !len) return {};
    std::string s(len, '\0');
    if (sysctlbyname("kern.bootargs", s.data(), &len, nullptr, 0) != 0) return {};
    s.resize(strnlen(s.c_str(), s.size()));
    return s;
}

std::string bootArg(const std::string &args, const std::string &name) {
    const std::string hay = " " + args + " ";
    const std::string key = " " + name + "=";
    const size_t at = hay.find(key);
    if (at == std::string::npos) return {};
    const size_t from = at + key.size();
    return hay.substr(from, hay.find(' ', from) - from);
}

constexpr const char *kFaultConfirmToken = "I_ACCEPT_FREEZE_OR_REBOOT";

bool isSafeCase(const std::string &name) {
    return name == "t1_tier2_valid" || name == "t2_tier2_null_tex" ||
           name == "t4_ldg_valid" || name == "t7_tiled_d32s8_kill" ||
           name == "t8_vs_resinfo_isam";
}

bool isFaultCase(const std::string &name) {
    return name == "t3_tier2_oob_slot" || name == "t5_ldg_null" || name == "t6_ldg_unmapped";
}

bool isKnownCase(const std::string &name) {
    return isSafeCase(name) || isFaultCase(name);
}

void printUsage(const char *argv0) {
    fprintf(stderr,
            "usage: %s [--log PATH] [--case NAME] [--dry-run-preflight]\n"
            "          [--allow-fault --confirm-fault %s [--allow-non-adreno-fault]]\n"
            "  safe cases : t1_tier2_valid, t2_tier2_null_tex, t4_ldg_valid,\n"
            "               t7_tiled_d32s8_kill, t8_vs_resinfo_isam\n"
            "  fault cases: t3_tier2_oob_slot, t5_ldg_null, t6_ldg_unmapped\n"
            "               (require single --case, --allow-fault, --confirm-fault token,\n"
            "                kern.bootargs gpu-ifpc=0 gpu-acd=0, and Adreno Metal device)\n",
            argv0, kFaultConfirmToken);
}

struct Env {
    id<MTLDevice> dev;
    id<MTLCommandQueue> queue;
    id<MTLLibrary> lib;
    id<MTLTexture> colorRT;
    id<MTLTexture> depthRT;
    id<MTLTexture> srcTex;
    id<MTLSamplerState> smp;
    id<MTLDepthStencilState> dss;
    id<MTLRenderPipelineState> psoTier2;
    id<MTLRenderPipelineState> psoLdg;
    id<MTLRenderPipelineState> psoClone;
    id<MTLRenderPipelineState> psoIsam;
    id<MTLArgumentEncoder> tier2Enc;
    id<MTLArgumentEncoder> ldgEnc;
    id<MTLBuffer> validDataBuf;
    id<MTLBuffer> vdataBuf;
};

bool waitCommit(id<MTLCommandBuffer> cb, double *outMs, std::string *outErr) {
    dispatch_semaphore_t sem = dispatch_semaphore_create(0);
    const uint64_t t0 = mach_absolute_time();
    [cb addCompletedHandler:^(id<MTLCommandBuffer> _Nonnull) {
        dispatch_semaphore_signal(sem);
    }];
    [cb commit];
    const long timedOut = dispatch_semaphore_wait(
        sem, dispatch_time(DISPATCH_TIME_NOW, int64_t(kWaitGraceS * 1e9)));
    *outMs = msSince(t0);
    if (timedOut != 0) {
        *outErr = "timeout";
        return false;
    }
    if (cb.status != MTLCommandBufferStatusCompleted) {
        *outErr = cb.error ? cb.error.localizedDescription.UTF8String : "not-completed";
        return false;
    }
    return true;
}

uint32_t readCenterPixel(const Env &e) {
    uint32_t px = 0;
    [e.colorRT getBytes:&px bytesPerRow:kW * 4 fromRegion:MTLRegionMake2D(kW / 2, kH / 2, 1, 1) mipmapLevel:0];
    return px;
}

bool runTier2SamCase(const Env &e, const char *name, int mode) {
    // mode: 0 = valid, 1 = nil tex (slot 0), 2 = OOB slot (0x1000000)
    id<MTLBuffer> argBuf = [e.dev newBufferWithLength:e.tier2Enc.encodedLength options:MTLResourceStorageModeShared];
    memset(argBuf.contents, 0, argBuf.length);
    [e.tier2Enc setArgumentBuffer:argBuf offset:0];
    [e.tier2Enc setSamplerState:e.smp atIndex:0];
    if (mode == 0) {
        [e.tier2Enc setTexture:e.srcTex atIndex:1];
        [e.tier2Enc setTexture:e.srcTex atIndex:2];
    } else if (mode == 1) {
        [e.tier2Enc setTexture:nil atIndex:1];
        [e.tier2Enc setTexture:nil atIndex:2];
    } else {
        [e.tier2Enc setTexture:e.srcTex atIndex:1];
        [e.tier2Enc setTexture:e.srcTex atIndex:2];
        // Locate exact 64-bit slot holding srcTex.gpuResourceID and overwrite with an OOB slot.
        const uint64_t wantRid = e.srcTex.gpuResourceID._impl;
        uint64_t *slots = reinterpret_cast<uint64_t *>(argBuf.contents);
        const size_t nSlots = argBuf.length / sizeof(uint64_t);
        size_t patched = 0;
        for (size_t i = 0; i < nSlots; ++i) {
            if (slots[i] == wantRid) {
                slots[i] = 0x1000000ULL;
                ++patched;
            }
        }
        say("INFO  case=%s patched_oob_slots=%zu (wantRid=%llu)", name, patched, (unsigned long long)wantRid);
    }
    if (uint32_t *pick = reinterpret_cast<uint32_t *>([e.tier2Enc constantDataAtIndex:3])) *pick = 0u;
    if (uint32_t *fk = reinterpret_cast<uint32_t *>([e.tier2Enc constantDataAtIndex:4])) *fk = 0u;

    say("BEGIN case=%s mode=%d argBufLen=%lu texRid=%llu smpRid=%llu",
        name, mode, (unsigned long)argBuf.length,
        (unsigned long long)e.srcTex.gpuResourceID._impl,
        (unsigned long long)e.smp.gpuResourceID._impl);

    id<MTLCommandBuffer> cb = [e.queue commandBuffer];
    MTLRenderPassDescriptor *rp = [MTLRenderPassDescriptor renderPassDescriptor];
    rp.colorAttachments[0].texture = e.colorRT;
    rp.colorAttachments[0].loadAction = MTLLoadActionClear;
    rp.colorAttachments[0].clearColor = MTLClearColorMake(0.1, 0.2, 0.3, 1.0);
    rp.colorAttachments[0].storeAction = MTLStoreActionStore;
    id<MTLRenderCommandEncoder> enc = [cb renderCommandEncoderWithDescriptor:rp];
    [enc setRenderPipelineState:e.psoTier2];
    if (mode == 0) [enc useResource:e.srcTex usage:MTLResourceUsageRead stages:MTLRenderStageFragment];
    [enc setFragmentBuffer:argBuf offset:0 atIndex:2];
    [enc drawPrimitives:MTLPrimitiveTypeTriangleStrip vertexStart:0 vertexCount:4];
    [enc endEncoding];

    double ms = 0;
    std::string err;
    const bool ok = waitCommit(cb, &ms, &err);
    const uint32_t px = ok ? readCenterPixel(e) : 0u;
    say("END   case=%s ok=%d ms=%.2f px=0x%08x err=%s", name, ok ? 1 : 0, ms, px, err.empty() ? "none" : err.c_str());
    return ok;
}

bool runLdgCase(const Env &e, const char *name, int mode) {
    // mode: 0 = valid, 1 = NULL (0x0), 2 = unmapped 48-bit VA
    id<MTLBuffer> argBuf = [e.dev newBufferWithLength:e.ldgEnc.encodedLength options:MTLResourceStorageModeShared];
    memset(argBuf.contents, 0, argBuf.length);
    [e.ldgEnc setArgumentBuffer:argBuf offset:0];
    if (mode == 0) {
        [e.ldgEnc setBuffer:e.validDataBuf offset:0 atIndex:0];
    } else {
        uint64_t *p = reinterpret_cast<uint64_t *>(argBuf.contents);
        p[0] = (mode == 1) ? 0ULL : 0x0000ffffdead0000ULL;
    }
    if (uint32_t *fk = reinterpret_cast<uint32_t *>([e.ldgEnc constantDataAtIndex:1])) *fk = 1u;

    const uint64_t writtenVa = *reinterpret_cast<const uint64_t *>(argBuf.contents);
    say("BEGIN case=%s mode=%d ptrVa=0x%llx", name, mode, (unsigned long long)writtenVa);

    id<MTLCommandBuffer> cb = [e.queue commandBuffer];
    MTLRenderPassDescriptor *rp = [MTLRenderPassDescriptor renderPassDescriptor];
    rp.colorAttachments[0].texture = e.colorRT;
    rp.colorAttachments[0].loadAction = MTLLoadActionClear;
    rp.colorAttachments[0].clearColor = MTLClearColorMake(0, 0, 0, 1);
    rp.colorAttachments[0].storeAction = MTLStoreActionStore;
    id<MTLRenderCommandEncoder> enc = [cb renderCommandEncoderWithDescriptor:rp];
    [enc setRenderPipelineState:e.psoLdg];
    if (mode == 0) [enc useResource:e.validDataBuf usage:MTLResourceUsageRead stages:MTLRenderStageFragment];
    [enc setFragmentBuffer:argBuf offset:0 atIndex:0];
    [enc drawPrimitives:MTLPrimitiveTypeTriangleStrip vertexStart:0 vertexCount:4];
    [enc endEncoding];

    double ms = 0;
    std::string err;
    const bool ok = waitCommit(cb, &ms, &err);
    const uint32_t px = ok ? readCenterPixel(e) : 0u;
    say("END   case=%s ok=%d ms=%.2f px=0x%08x err=%s", name, ok ? 1 : 0, ms, px, err.empty() ? "none" : err.c_str());
    return ok;
}

bool runTiledD32S8CloneCase(const Env &e, const char *name) {
    constexpr NSUInteger kDraws = 16;
    const NSUInteger stride = (e.tier2Enc.encodedLength + 255u) & ~255u;
    id<MTLBuffer> tRing = [e.dev newBufferWithLength:stride * kDraws options:MTLResourceStorageModeShared];
    memset(tRing.contents, 0, tRing.length);
    for (NSUInteger i = 0; i < kDraws; ++i) {
        [e.tier2Enc setArgumentBuffer:tRing offset:i * stride];
        [e.tier2Enc setSamplerState:e.smp atIndex:0];
        [e.tier2Enc setTexture:e.srcTex atIndex:1];
        [e.tier2Enc setTexture:e.srcTex atIndex:2];
        if (uint32_t *pick = reinterpret_cast<uint32_t *>([e.tier2Enc constantDataAtIndex:3])) *pick = uint32_t(i & 1u);
        if (uint32_t *fk = reinterpret_cast<uint32_t *>([e.tier2Enc constantDataAtIndex:4])) *fk = 1u;
    }
    id<MTLBuffer> lBuf = [e.dev newBufferWithLength:e.ldgEnc.encodedLength options:MTLResourceStorageModeShared];
    memset(lBuf.contents, 0, lBuf.length);
    [e.ldgEnc setArgumentBuffer:lBuf offset:0];
    [e.ldgEnc setBuffer:e.validDataBuf offset:0 atIndex:0];
    if (uint32_t *fk = reinterpret_cast<uint32_t *>([e.ldgEnc constantDataAtIndex:1])) *fk = 1u;

    say("BEGIN case=%s draws=%lu size=%lux%lu d32s8=TILE6_3", name, (unsigned long)kDraws, (unsigned long)kW, (unsigned long)kH);

    // Run 8 consecutive frames (batch_0480 froze on frame #6 in C1b)
    for (int f = 0; f < 8; ++f) {
        id<MTLCommandBuffer> cb = [e.queue commandBuffer];
        MTLRenderPassDescriptor *rp = [MTLRenderPassDescriptor renderPassDescriptor];
        rp.colorAttachments[0].texture = e.colorRT;
        rp.colorAttachments[0].loadAction = MTLLoadActionClear;
        rp.colorAttachments[0].clearColor = MTLClearColorMake(0, 0, 0, 1);
        rp.colorAttachments[0].storeAction = MTLStoreActionStore;
        rp.depthAttachment.texture = e.depthRT;
        rp.depthAttachment.loadAction = MTLLoadActionClear;
        rp.depthAttachment.clearDepth = 1.0;
        rp.depthAttachment.storeAction = MTLStoreActionDontCare;
        rp.stencilAttachment.texture = e.depthRT;
        rp.stencilAttachment.loadAction = MTLLoadActionClear;
        rp.stencilAttachment.clearStencil = 0;
        rp.stencilAttachment.storeAction = MTLStoreActionDontCare;

        id<MTLRenderCommandEncoder> enc = [cb renderCommandEncoderWithDescriptor:rp];
        [enc setRenderPipelineState:e.psoClone];
        [enc setDepthStencilState:e.dss];
        [enc setStencilReferenceValue:1];
        [enc useResource:e.srcTex usage:MTLResourceUsageRead stages:MTLRenderStageFragment];
        [enc useResource:e.validDataBuf usage:MTLResourceUsageRead stages:MTLRenderStageFragment];
        [enc setFragmentBuffer:lBuf offset:0 atIndex:0];
        for (NSUInteger i = 0; i < kDraws; ++i) {
            [enc setFragmentBuffer:tRing offset:i * stride atIndex:2];
            [enc drawPrimitives:MTLPrimitiveTypeTriangleStrip vertexStart:0 vertexCount:4];
        }
        [enc endEncoding];

        double ms = 0;
        std::string err;
        if (!waitCommit(cb, &ms, &err)) {
            say("END   case=%s frame=%d ok=0 ms=%.2f err=%s", name, f, ms, err.c_str());
            return false;
        }
    }
    const uint32_t px = readCenterPixel(e);
    say("END   case=%s frames=8 ok=1 px=0x%08x", name, px);
    return true;
}

bool runVsIsamCase(const Env &e, const char *name) {
    struct { uint32_t count, stride, offset, mode; } vp{4, 1, 0, 0};
    say("BEGIN case=%s", name);
    id<MTLCommandBuffer> cb = [e.queue commandBuffer];
    MTLRenderPassDescriptor *rp = [MTLRenderPassDescriptor renderPassDescriptor];
    rp.colorAttachments[0].texture = e.colorRT;
    rp.colorAttachments[0].loadAction = MTLLoadActionClear;
    rp.colorAttachments[0].clearColor = MTLClearColorMake(0, 0, 0, 1);
    rp.colorAttachments[0].storeAction = MTLStoreActionStore;
    id<MTLRenderCommandEncoder> enc = [cb renderCommandEncoderWithDescriptor:rp];
    [enc setRenderPipelineState:e.psoIsam];
    [enc setVertexBytes:&vp length:sizeof vp atIndex:1];
    [enc setVertexBuffer:e.vdataBuf offset:0 atIndex:5];
    [enc drawPrimitives:MTLPrimitiveTypeTriangleStrip vertexStart:0 vertexCount:4];
    [enc endEncoding];

    double ms = 0;
    std::string err;
    const bool ok = waitCommit(cb, &ms, &err);
    const uint32_t px = ok ? readCenterPixel(e) : 0u;
    say("END   case=%s ok=%d ms=%.2f px=0x%08x err=%s", name, ok ? 1 : 0, ms, px, err.empty() ? "none" : err.c_str());
    return ok;
}

} // namespace

int main(int argc, char **argv) {
    @autoreleasepool {
        std::string logPath = "/var/tmp/nm-weather-probe.log";
        std::string onlyCase;
        std::string confirmToken;
        bool allowFault = false;
        bool allowNonAdrenoFault = false;
        bool dryRunPreflight = false;
        for (int i = 1; i < argc; ++i) {
            std::string a = argv[i];
            if (a == "--log" && i + 1 < argc) logPath = argv[++i];
            else if (a == "--case" && i + 1 < argc) onlyCase = argv[++i];
            else if (a == "--confirm-fault" && i + 1 < argc) confirmToken = argv[++i];
            else if (a == "--allow-fault") allowFault = true;
            else if (a == "--allow-non-adreno-fault") allowNonAdrenoFault = true;
            else if (a == "--dry-run-preflight") dryRunPreflight = true;
            else if (a == "--help" || a == "-h") {
                printUsage(argv[0]);
                return 0;
            } else {
                printUsage(argv[0]);
                return 2;
            }
        }

        if (!onlyCase.empty() && !isKnownCase(onlyCase)) {
            fprintf(stderr, "error: unknown --case '%s'\n", onlyCase.c_str());
            printUsage(argv[0]);
            return 2;
        }

        const bool faultRequested = allowFault || !confirmToken.empty() || allowNonAdrenoFault || isFaultCase(onlyCase);
        const std::string args = bootArgs();
        const std::string ifpc = bootArg(args, "gpu-ifpc");
        const std::string acd = bootArg(args, "gpu-acd");
        if (faultRequested) {
            // Gate 1: Require explicit single fault --case (never run all fault cases in batch).
            if (onlyCase.empty() || !isFaultCase(onlyCase)) {
                fprintf(stderr,
                        "error: fault mode requires a single explicit fault --case "
                        "(t3_tier2_oob_slot | t5_ldg_null | t6_ldg_unmapped); refusing batch/non-fault run\n");
                return 2;
            }
            // Gate 2: Require both --allow-fault and exact secondary confirmation token.
            if (!allowFault || confirmToken != kFaultConfirmToken) {
                fprintf(stderr,
                        "error: fault case '%s' may freeze or reboot the system; "
                        "pass both --allow-fault and --confirm-fault %s\n",
                        onlyCase.c_str(), kFaultConfirmToken);
                return 2;
            }
            // Gate 3: Require kern.bootargs to explicitly set gpu-ifpc=0 and gpu-acd=0.
            if (ifpc != "0" || acd != "0") {
                fprintf(stderr,
                        "error: fault injection requires kern.bootargs gpu-ifpc=0 and gpu-acd=0 "
                        "(observed gpu-ifpc='%s' gpu-acd='%s'); refusing to fault under live GMU IFPC/ACD\n",
                        ifpc.c_str(), acd.c_str());
                return 2;
            }
        }

        Env e{};
        e.dev = MTLCreateSystemDefaultDevice();
        if (!e.dev) {
            fprintf(stderr, "error: no Metal device available\n");
            return 3;
        }
        const std::string devName = e.dev.name ? e.dev.name.UTF8String : "";
        if (faultRequested && !allowNonAdrenoFault && devName.find("Adreno") == std::string::npos) {
            fprintf(stderr,
                    "error: fault injection restricted to Adreno GPU devices (observed '%s'); "
                    "pass --allow-non-adreno-fault only if explicitly intended\n",
                    devName.c_str());
            return 2;
        }

        if (dryRunPreflight) {
            printf("PREFLIGHT OK case=%s fault=%d device=%s gpu-ifpc=%s gpu-acd=%s\n",
                   onlyCase.empty() ? "safe-all" : onlyCase.c_str(),
                   faultRequested ? 1 : 0, devName.c_str(), ifpc.c_str(), acd.c_str());
            return 0;
        }

        gLog = open(logPath.c_str(), O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC, 0600);
        if (gLog < 0) {
            perror(logPath.c_str());
            return 2;
        }
        (void)fchmod(gLog, 0600);

        say("START nm-weather-probe case=%s allow_fault=%d bootargs=%s",
            onlyCase.empty() ? "safe-all" : onlyCase.c_str(), faultRequested ? 1 : 0, args.c_str());
        say("DEVICE name=%s argbuf_tier=%lu", devName.c_str(), (unsigned long)e.dev.argumentBuffersSupport);
        e.queue = [e.dev newCommandQueue];
        NSError *err = nil;
        e.lib = [e.dev newLibraryWithSource:kSource options:nil error:&err];
        if (!e.lib) {
            say("ERROR compile: %s", err.localizedDescription.UTF8String);
            return 3;
        }

        MTLTextureDescriptor *cd = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                                                      width:kW height:kH mipmapped:NO];
        cd.usage = MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead;
        cd.storageMode = MTLStorageModeShared;
        e.colorRT = [e.dev newTextureWithDescriptor:cd];

        MTLTextureDescriptor *dd = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatDepth32Float_Stencil8
                                                                                      width:kW height:kH mipmapped:NO];
        dd.usage = MTLTextureUsageRenderTarget;
        dd.storageMode = MTLStorageModePrivate;
        e.depthRT = [e.dev newTextureWithDescriptor:dd];

        MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA8Unorm
                                                                                      width:32 height:32 mipmapped:NO];
        td.usage = MTLTextureUsageShaderRead;
        td.storageMode = MTLStorageModeShared;
        e.srcTex = [e.dev newTextureWithDescriptor:td];
        std::vector<uint32_t> texels(32 * 32, 0xff4080c0u);
        [e.srcTex replaceRegion:MTLRegionMake2D(0, 0, 32, 32) mipmapLevel:0 withBytes:texels.data() bytesPerRow:32 * 4];

        MTLSamplerDescriptor *sd = [MTLSamplerDescriptor new];
        sd.minFilter = MTLSamplerMinMagFilterLinear;
        sd.magFilter = MTLSamplerMinMagFilterLinear;
        sd.supportArgumentBuffers = YES;
        e.smp = [e.dev newSamplerStateWithDescriptor:sd];

        MTLDepthStencilDescriptor *dsd = [MTLDepthStencilDescriptor new];
        dsd.depthCompareFunction = MTLCompareFunctionLessEqual;
        dsd.depthWriteEnabled = YES;
        MTLStencilDescriptor *st = [MTLStencilDescriptor new];
        st.stencilCompareFunction = MTLCompareFunctionAlways;
        st.depthStencilPassOperation = MTLStencilOperationReplace;
        dsd.frontFaceStencil = st;
        dsd.backFaceStencil = st;
        e.dss = [e.dev newDepthStencilStateWithDescriptor:dsd];

        id<MTLFunction> fnQuadVs = [e.lib newFunctionWithName:@"quad_vs"];
        id<MTLFunction> fnIsamVs = [e.lib newFunctionWithName:@"isam_vs"];
        id<MTLFunction> fnTier2 = [e.lib newFunctionWithName:@"fs_tier2_sam"];
        id<MTLFunction> fnLdg = [e.lib newFunctionWithName:@"fs_ldg"];
        id<MTLFunction> fnClone = [e.lib newFunctionWithName:@"fs_particle_clone"];
        id<MTLFunction> fnPass = [e.lib newFunctionWithName:@"fs_passthru"];

        auto makePso = [&](id<MTLFunction> vs, id<MTLFunction> fs, BOOL withDS) -> id<MTLRenderPipelineState> {
            MTLRenderPipelineDescriptor *pd = [MTLRenderPipelineDescriptor new];
            pd.vertexFunction = vs;
            pd.fragmentFunction = fs;
            pd.colorAttachments[0].pixelFormat = MTLPixelFormatBGRA8Unorm;
            if (withDS) {
                pd.colorAttachments[0].blendingEnabled = YES;
                pd.colorAttachments[0].sourceRGBBlendFactor = MTLBlendFactorSourceAlpha;
                pd.colorAttachments[0].destinationRGBBlendFactor = MTLBlendFactorOneMinusSourceAlpha;
                pd.depthAttachmentPixelFormat = MTLPixelFormatDepth32Float_Stencil8;
                pd.stencilAttachmentPixelFormat = MTLPixelFormatDepth32Float_Stencil8;
            }
            NSError *pe = nil;
            id<MTLRenderPipelineState> pso = [e.dev newRenderPipelineStateWithDescriptor:pd error:&pe];
            if (!pso) say("ERROR pso(%s): %s", fs.name.UTF8String, pe.localizedDescription.UTF8String);
            return pso;
        };

        e.psoTier2 = makePso(fnQuadVs, fnTier2, NO);
        e.psoLdg = makePso(fnQuadVs, fnLdg, NO);
        e.psoClone = makePso(fnQuadVs, fnClone, YES);
        e.psoIsam = makePso(fnIsamVs, fnPass, NO);
        if (!e.psoTier2 || !e.psoLdg || !e.psoClone || !e.psoIsam) return 3;

        e.tier2Enc = [fnTier2 newArgumentEncoderWithBufferIndex:2];
        e.ldgEnc = [fnLdg newArgumentEncoderWithBufferIndex:0];
        if (!e.tier2Enc || !e.ldgEnc) {
            say("ERROR arg encoder nil tier2=%p ldg=%p", (__bridge void *)e.tier2Enc, (__bridge void *)e.ldgEnc);
            return 3;
        }

        e.validDataBuf = [e.dev newBufferWithLength:512 options:MTLResourceStorageModeShared];
        uint32_t *vd = reinterpret_cast<uint32_t *>(e.validDataBuf.contents);
        vd[0] = 4; vd[1] = 10; vd[2] = 20; vd[3] = 30; vd[4] = 40;

        e.vdataBuf = [e.dev newBufferWithLength:256 options:MTLResourceStorageModeShared];
        uint32_t *vv = reinterpret_cast<uint32_t *>(e.vdataBuf.contents);
        for (int i = 0; i < 64; ++i) vv[i] = 0x00804020u + uint32_t(i);

        auto wantSafe = [&](const char *n) { return onlyCase.empty() || onlyCase == n; };

        bool allOk = true;
        if (wantSafe("t1_tier2_valid"))      allOk &= runTier2SamCase(e, "t1_tier2_valid", 0);
        if (wantSafe("t2_tier2_null_tex"))   allOk &= runTier2SamCase(e, "t2_tier2_null_tex", 1);
        if (wantSafe("t4_ldg_valid"))        allOk &= runLdgCase(e, "t4_ldg_valid", 0);
        if (wantSafe("t7_tiled_d32s8_kill")) allOk &= runTiledD32S8CloneCase(e, "t7_tiled_d32s8_kill");
        if (wantSafe("t8_vs_resinfo_isam"))  allOk &= runVsIsamCase(e, "t8_vs_resinfo_isam");

        if (faultRequested) {
            if (onlyCase == "t3_tier2_oob_slot")    allOk &= runTier2SamCase(e, "t3_tier2_oob_slot", 2);
            else if (onlyCase == "t5_ldg_null")     allOk &= runLdgCase(e, "t5_ldg_null", 1);
            else if (onlyCase == "t6_ldg_unmapped") allOk &= runLdgCase(e, "t6_ldg_unmapped", 2);
        }

        say("DONE all_ok=%d", allOk ? 1 : 0);
        if (gLog >= 0) close(gLog);
        return allOk ? 0 : 1;
    }
}
