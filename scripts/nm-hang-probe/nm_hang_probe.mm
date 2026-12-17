// nm-hang-probe: keep the GPU busy with ONE draw for a chosen time and see how the kernel copes.
//
// The fragment shader runs a bounded loop, so the GPU is healthy and always finishes by itself. While the draw
// runs, the command processor makes no visible progress, which is exactly what the driver's hang check looks for.
// A draw shorter than the check's limit is the control; a longer one takes the whole hang path (capture, reset, replay).
//
// Every step is appended to a log file and flushed to the medium BEFORE the GPU work is committed, so after a freeze
// and a restart the last line tells which step was running.
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <fcntl.h>
#include <mach/mach_time.h>
#include <sys/sysctl.h>
#include <unistd.h>

#include <algorithm>
#include <cmath>
#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>

namespace {

constexpr NSUInteger kSize = 256;         // small enough for a single tile on every GPU this runs on
constexpr double kHangMs = 400.0;         // draws longer than this may reach the driver's hang check
constexpr double kMaxMs = 10000.0;
constexpr double kCalibrateMs = 8.0;
constexpr double kWaitGraceS = 30.0;

NSString *const kSource = @R"(
#include <metal_stdlib>
using namespace metal;
struct Params { uint iters; };
vertex float4 probe_vs(uint vid [[vertex_id]]) {
    return float4(vid == 1 ? 3.0 : -1.0, vid == 2 ? 3.0 : -1.0, 0.0, 1.0);
}
fragment uint probe_fs(float4 pos [[position]], constant Params &p [[buffer(0)]]) {
    uint x = (uint(pos.x) + uint(pos.y)) & 7u;
    for (uint i = 0; i < p.iters; ++i) x = (x ^ (x >> 13)) * 1664525u + 1013904223u;
    return x;
}
)";

uint32_t expected(uint32_t seed, uint32_t iters) {
    uint32_t x = seed;
    for (uint32_t i = 0; i < iters; ++i) x = (x ^ (x >> 13)) * 1664525u + 1013904223u;
    return x;
}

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

std::string bootArgs() {
    size_t len = 0;
    if (sysctlbyname("kern.bootargs", nullptr, &len, nullptr, 0) != 0 || !len) return {};
    std::string s(len, '\0');
    if (sysctlbyname("kern.bootargs", s.data(), &len, nullptr, 0) != 0) return {};
    s.resize(strnlen(s.c_str(), s.size()));
    return s;
}
// The value of a whole `name=value` argument, or "" when absent.
std::string bootArg(const std::string &args, const std::string &name) {
    const std::string hay = " " + args + " ", key = " " + name + "=";
    const size_t at = hay.find(key);
    if (at == std::string::npos) return {};
    const size_t from = at + key.size();
    return hay.substr(from, hay.find(' ', from) - from);
}

double msSince(uint64_t t0) {
    static const mach_timebase_info_data_t tb = [] { mach_timebase_info_data_t t; mach_timebase_info(&t); return t; }();
    return double(mach_absolute_time() - t0) * tb.numer / tb.denom / 1e6;
}

struct Gpu {
    id<MTLDevice> dev;
    id<MTLCommandQueue> queue;
    id<MTLRenderPipelineState> pso;
    id<MTLTexture> target;
    id<MTLBuffer> readback;
};

enum class End { Done, GpuError, NoAnswer };
struct Run { End end; double ms; bool correct; std::string error; };

Run draw(const Gpu &g, uint32_t iters) {
    id<MTLCommandBuffer> cb = [g.queue commandBuffer];
    MTLRenderPassDescriptor *rp = [MTLRenderPassDescriptor renderPassDescriptor];
    rp.colorAttachments[0].texture = g.target;
    rp.colorAttachments[0].loadAction = MTLLoadActionClear;
    rp.colorAttachments[0].storeAction = MTLStoreActionStore;
    id<MTLRenderCommandEncoder> enc = [cb renderCommandEncoderWithDescriptor:rp];
    [enc setRenderPipelineState:g.pso];
    [enc setFragmentBytes:&iters length:sizeof iters atIndex:0];
    [enc drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
    [enc endEncoding];
    dispatch_semaphore_t done = dispatch_semaphore_create(0);
    const uint64_t t0 = mach_absolute_time();
    [cb commit];
    // The wait runs on its own thread: a driver that gave up on the GPU may never end it.
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
        [cb waitUntilCompleted];
        dispatch_semaphore_signal(done);
    });
    if (dispatch_semaphore_wait(done, dispatch_time(DISPATCH_TIME_NOW, int64_t(kWaitGraceS * NSEC_PER_SEC))) != 0)
        return {End::NoAnswer, msSince(t0), false, "no completion"};
    const double wall = msSince(t0);
    if (cb.status != MTLCommandBufferStatusCompleted || cb.error)
        return {End::GpuError, wall, false, cb.error ? cb.error.localizedDescription.UTF8String : "not completed"};
    const double gpu = (cb.GPUEndTime - cb.GPUStartTime) * 1e3;

    id<MTLCommandBuffer> copy = [g.queue commandBuffer];
    id<MTLBlitCommandEncoder> blit = [copy blitCommandEncoder];
    [blit copyFromTexture:g.target sourceSlice:0 sourceLevel:0 sourceOrigin:MTLOriginMake(0, 0, 0)
               sourceSize:MTLSizeMake(kSize, kSize, 1) toBuffer:g.readback destinationOffset:0
   destinationBytesPerRow:kSize * 4 destinationBytesPerImage:kSize * kSize * 4];
    [blit endEncoding];
    [copy commit];
    [copy waitUntilCompleted];
    if (copy.status != MTLCommandBufferStatusCompleted) return {End::GpuError, wall, false, "readback failed"};
    uint32_t want[8];
    for (uint32_t s = 0; s < 8; ++s) want[s] = expected(s, iters);
    const uint32_t *px = static_cast<const uint32_t *>(g.readback.contents);
    bool ok = true;
    for (NSUInteger y = 0; y < kSize && ok; ++y)
        for (NSUInteger x = 0; x < kSize && ok; ++x) ok = px[y * kSize + x] == want[(x + y) & 7];
    return {End::Done, gpu > 0 ? gpu : wall, ok, {}};
}

bool setUp(Gpu &g) {
    g.dev = MTLCreateSystemDefaultDevice();
    if (!g.dev) { fprintf(stderr, "no Metal device (inside a sandbox?)\n"); return false; }
    NSError *err = nil;
    id<MTLLibrary> lib = [g.dev newLibraryWithSource:kSource options:nil error:&err];
    if (!lib) { fprintf(stderr, "shader: %s\n", err.localizedDescription.UTF8String); return false; }
    MTLRenderPipelineDescriptor *pd = [MTLRenderPipelineDescriptor new];
    pd.vertexFunction = [lib newFunctionWithName:@"probe_vs"];
    pd.fragmentFunction = [lib newFunctionWithName:@"probe_fs"];
    pd.colorAttachments[0].pixelFormat = MTLPixelFormatR32Uint;
    g.pso = [g.dev newRenderPipelineStateWithDescriptor:pd error:&err];
    if (!g.pso) { fprintf(stderr, "pipeline: %s\n", err.localizedDescription.UTF8String); return false; }
    MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatR32Uint
                                                                                  width:kSize height:kSize mipmapped:NO];
    td.usage = MTLTextureUsageRenderTarget;
    td.storageMode = MTLStorageModePrivate;
    g.target = [g.dev newTextureWithDescriptor:td];
    g.readback = [g.dev newBufferWithLength:kSize * kSize * 4 options:MTLResourceStorageModeShared];
    g.queue = [g.dev newCommandQueue];
    return g.target && g.readback && g.queue;
}

// Loop iterations per millisecond, measured with draws of a few milliseconds after the clocks have settled.
bool calibrate(const Gpu &g, double &perMs) {
    uint32_t iters = 256;
    double ms = 0;
    for (int step = 0; step < 24; ++step) {
        const Run r = draw(g, iters);
        if (r.end != End::Done || !r.correct) { say("calibration failed: %s", r.error.empty() ? "wrong pixels" : r.error.c_str()); return false; }
        ms = r.ms;
        if (ms >= kCalibrateMs) break;
        iters *= 2;
    }
    std::vector<double> rates;
    for (int i = 0; i < 24; ++i) {
        const Run r = draw(g, iters);
        if (r.end != End::Done || !r.correct) { say("calibration failed: %s", r.error.empty() ? "wrong pixels" : r.error.c_str()); return false; }
        if (i >= 16) rates.push_back(iters / r.ms);
    }
    std::sort(rates.begin(), rates.end());
    perMs = rates[rates.size() / 2];
    return std::isfinite(perMs) && perMs > 0;
}

void usage(const char *argv0) {
    fprintf(stderr,
            "usage: %s --ms LIST [--repeat N] [--log PATH] [--allow-hang] [--force-live-gmu]\n"
            "  --ms LIST         draw lengths in ms, comma separated, run in this order (at most %.0f)\n"
            "  --repeat N        runs of every length (default 1)\n"
            "  --log PATH        flushed step log (default ./nm-hang-probe.log)\n"
            "  --allow-hang      required for lengths above %.0f ms: they may freeze or restart the machine\n"
            "  --force-live-gmu  allow those lengths with gpu-ifpc=1 or gpu-acd=1 too (the GPU then stays dead until a reboot)\n",
            argv0, kMaxMs, kHangMs);
}

bool parseList(const char *text, std::vector<double> &out) {
    const char *p = text;
    while (*p) {
        char *end = nullptr;
        const double v = strtod(p, &end);
        if (end == p || !(v > 0) || v > kMaxMs || (*end && *end != ',')) return false;
        out.push_back(v);
        p = *end ? end + 1 : end;
        if (*end == ',' && !*p) return false;
    }
    return !out.empty();
}

}  // namespace

int main(int argc, char **argv) {
    @autoreleasepool {
        std::vector<double> lengths;
        const char *logPath = "nm-hang-probe.log";
        long repeat = 1;
        bool allowHang = false, forceLive = false;
        for (int i = 1; i < argc; ++i) {
            const std::string a = argv[i];
            if (a == "--ms" && i + 1 < argc) { if (!parseList(argv[++i], lengths)) { usage(argv[0]); return 2; } }
            else if (a == "--repeat" && i + 1 < argc) { repeat = strtol(argv[++i], nullptr, 10); }
            else if (a == "--log" && i + 1 < argc) { logPath = argv[++i]; }
            else if (a == "--allow-hang") allowHang = true;
            else if (a == "--force-live-gmu") forceLive = true;
            else { usage(argv[0]); return 2; }
        }
        if (lengths.empty() || repeat < 1 || repeat > 100) { usage(argv[0]); return 2; }
        const double longest = *std::max_element(lengths.begin(), lengths.end());
        const std::string args = bootArgs(), ifpc = bootArg(args, "gpu-ifpc"), acd = bootArg(args, "gpu-acd");
        if (longest > kHangMs && !allowHang) {
            fprintf(stderr, "%.0f ms may reach the driver's hang check and freeze the machine; pass --allow-hang\n", longest);
            return 2;
        }
        if (longest > kHangMs && !forceLive && (ifpc == "1" || acd == "1")) {
            fprintf(stderr, "gpu-ifpc=%s gpu-acd=%s: the driver refuses to reset the GPU and it stays dead until a reboot; "
                            "boot with both 0, or pass --force-live-gmu\n", ifpc.c_str(), acd.c_str());
            return 2;
        }
        gLog = open(logPath, O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC, 0644);
        if (gLog < 0) { perror(logPath); return 2; }

        Gpu g{};
        if (!setUp(g)) return 3;
        say("=== nm-hang-probe start device=\"%s\" gpu-ifpc=%s gpu-acd=%s log-gpu=%s", g.dev.name.UTF8String,
            ifpc.empty() ? "-" : ifpc.c_str(), acd.empty() ? "-" : acd.c_str(),
            bootArg(args, "log-gpu").empty() ? "-" : bootArg(args, "log-gpu").c_str());
        double perMs = 0;
        if (!calibrate(g, perMs)) return 1;
        say("calibrated %.0f iterations/ms", perMs);

        int rc = 0;
        for (const double ms : lengths)
            for (long k = 1; k <= repeat; ++k) {
                const uint32_t iters = uint32_t(std::min(ms * perMs, 4.0e9));
                say("BEGIN target=%.0fms run=%ld/%ld iters=%u", ms, k, repeat, iters);
                const Run r = draw(g, iters);
                const char *end = r.end == End::Done ? "done" : r.end == End::GpuError ? "gpu-error" : "no-answer";
                say("END   target=%.0fms run=%ld/%ld result=%s measured=%.1fms pixels=%s%s%s", ms, k, repeat, end, r.ms,
                    r.correct ? "ok" : "bad", r.error.empty() ? "" : " error=", r.error.c_str());
                if (r.end == End::NoAnswer) { say("=== stopped: the GPU does not answer any more"); return 1; }
                if (r.end != End::Done || !r.correct) rc = 1;
                // A short draw afterwards tells whether the GPU still works for this process.
                const Run after = draw(g, uint32_t(perMs));
                say("AFTER target=%.0fms run=%ld/%ld short draw %s", ms, k, repeat,
                    after.end == End::Done && after.correct ? "ok" : "FAILED");
                if (after.end != End::Done || !after.correct) { say("=== stopped: the GPU no longer works"); return 1; }
            }
        say("=== nm-hang-probe end rc=%d", rc);
        return rc;
    }
}
