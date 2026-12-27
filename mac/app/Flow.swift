// The slowly flowing sky or water behind the window: the same drawing as flow-core.ts in the phone app, on the Mac's graphics chip.
import MetalKit
import SwiftUI

private let drawing = """
#include <metal_stdlib>
using namespace metal;
struct Corner { float4 at [[position]]; };
struct Facts { float2 size; float t, mixing; float3 paper; };
vertex Corner corner(uint i [[vertex_id]]) { float2 p[3] = { {-1, -1}, {3, -1}, {-1, 3} }; Corner c; c.at = float4(p[i], 0, 1); return c; }
static float dots(float2 p) { p = fract(p * float2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
static float noise(float2 p) { float2 i = floor(p), f = fract(p); f = f * f * f * (f * (f * 6 - 15) + 10);
  return mix(mix(dots(i), dots(i + float2(1, 0)), f.x), mix(dots(i + float2(0, 1)), dots(i + float2(1, 1)), f.x), f.y); }
static float hills(float2 p, float t) { return .62 * noise(p + float2(t * .044, t * .026)) + .38 * noise(p * 1.9 - float2(t * .034, -t * .05) + 7.3); }
static float2 stream(float2 p, float t) { const float e = .05; return float2(hills(p + float2(0, e), t) - hills(p - float2(0, e), t), hills(p - float2(e, 0), t) - hills(p + float2(e, 0), t)) / (2 * e); }
fragment float4 flow(Corner in [[stage_in]], constant Facts& f [[buffer(0)]], texture2d<float> now [[texture(0)]], texture2d<float> next [[texture(1)]]) {
  constexpr sampler soft(filter::linear, address::mirrored_repeat);
  float2 u = in.at.xy / f.size, p = u * float2(1.7, 1.9);
  float calm = 1 - smoothstep(.62, 1., u.y);
  float2 way = (stream(p, f.t) + float2(.16, .05)) * calm, seat = float2(.5 + (u.x - .5) * .8, .03 + u.y * .95);
  float beat = f.t * .062 + noise(p * .9 + 3.1) * .6, a = fract(beat), b = fract(beat + .5), w = abs(1 - 2 * a);
  float2 one = seat + way * (a - .5) * .42, two = seat + way * (b - .5) * .42 + float2(.07, 0);
  float3 c = mix(mix(now.sample(soft, one).rgb, next.sample(soft, one).rgb, f.mixing), mix(now.sample(soft, two).rgb, next.sample(soft, two).rgb, f.mixing), w);
  return float4(mix(c, f.paper, smoothstep(.72, 1., u.y)), 1);
}
"""

struct Flow: NSViewRepresentable {
    let name: String, paper: SIMD3<Float>, still: Bool

    static let chip = MTLCreateSystemDefaultDevice()
    func makeCoordinator() -> Painter { Painter() }
    func makeNSView(context: Context) -> MTKView {
        let view = MTKView(frame: .zero, device: Self.chip)
        view.colorPixelFormat = .bgra8Unorm
        view.preferredFramesPerSecond = 60
        (view.layer as? CAMetalLayer)?.colorspace = CGColorSpace(name: CGColorSpace.sRGB)
        view.delegate = context.coordinator
        context.coordinator.prepare(view)
        return view
    }
    func updateNSView(_ view: MTKView, context: Context) {
        context.coordinator.show(name, paper)
        view.enableSetNeedsDisplay = still
        view.isPaused = still
        if still { view.needsDisplay = true }
    }

    final class Painter: NSObject, MTKViewDelegate {
        private struct Facts { var size = SIMD2<Float>(), t: Float = 0, mixing: Float = 0, paper = SIMD3<Float>() }
        private typealias Dress = (name: String, picture: MTLTexture, paper: SIMD3<Float>)
        private var queue: MTLCommandQueue?, pipeline: MTLRenderPipelineState?, loader: MTKTextureLoader?
        private var shown: Dress?, coming: Dress?, since = 0.0
        private let began = CACurrentMediaTime() - Double.random(in: 0...400)

        func prepare(_ view: MTKView) {
            guard let chip = view.device, let library = try? chip.makeLibrary(source: drawing, options: nil) else { return }
            let plan = MTLRenderPipelineDescriptor()
            plan.vertexFunction = library.makeFunction(name: "corner")
            plan.fragmentFunction = library.makeFunction(name: "flow")
            plan.colorAttachments[0].pixelFormat = view.colorPixelFormat
            pipeline = try? chip.makeRenderPipelineState(descriptor: plan)
            queue = chip.makeCommandQueue()
            loader = MTKTextureLoader(device: chip)
        }
        func show(_ name: String, _ paper: SIMD3<Float>) {
            guard name != (coming ?? shown)?.name, let url = Bundle.main.url(forResource: name, withExtension: "webp"),
                  let image = NSImage(contentsOf: url)?.cgImage(forProposedRect: nil, context: nil, hints: nil),
                  let picture = try? loader?.newTexture(cgImage: image, options: [.SRGB: false]) else { return }
            if shown == nil { shown = (name, picture, paper) } else { if let coming { shown = coming }; coming = (name, picture, paper); since = CACurrentMediaTime() }
        }
        func mtkView(_ view: MTKView, drawableSizeWillChange size: CGSize) {}
        #if SNAPSHOT
        /// Only in test builds: the flow at one moment, drawn into a picture instead of a window.
        func still(_ chip: MTLDevice, at time: Float, width: Int, height: Int) -> CGImage? {
            let plan = MTLTextureDescriptor.texture2DDescriptor(pixelFormat: .bgra8Unorm, width: width, height: height, mipmapped: false)
            plan.usage = [.renderTarget, .shaderRead]; plan.storageMode = .shared
            let pass = MTLRenderPassDescriptor()
            guard let paper = chip.makeTexture(descriptor: plan), let pipeline, let shown, let work = queue?.makeCommandBuffer() else { return nil }
            pass.colorAttachments[0].texture = paper; pass.colorAttachments[0].loadAction = .clear; pass.colorAttachments[0].storeAction = .store
            guard let pen = work.makeRenderCommandEncoder(descriptor: pass) else { return nil }
            var facts = Facts(size: SIMD2(Float(width), Float(height)), t: time, mixing: 0, paper: shown.paper)
            pen.setRenderPipelineState(pipeline); pen.setFragmentBytes(&facts, length: MemoryLayout<Facts>.stride, index: 0)
            pen.setFragmentTexture(shown.picture, index: 0); pen.setFragmentTexture(shown.picture, index: 1)
            pen.drawPrimitives(type: .triangle, vertexStart: 0, vertexCount: 3); pen.endEncoding(); work.commit(); work.waitUntilCompleted()
            return CIImage(mtlTexture: paper, options: [.colorSpace: CGColorSpace(name: CGColorSpace.sRGB)!]).flatMap { CIContext().createCGImage($0.oriented(.downMirrored), from: $0.extent) }
        }
        #endif
        func draw(in view: MTKView) {
            guard view.window?.occlusionState.contains(.visible) != false, let pipeline, let shown, let pass = view.currentRenderPassDescriptor,
                  let drawable = view.currentDrawable, let work = queue?.makeCommandBuffer(), let pen = work.makeRenderCommandEncoder(descriptor: pass) else { return }
            var part = coming == nil ? 0 : Float(min(1, (CACurrentMediaTime() - since) / 0.9))
            part = part * part * (3 - 2 * part)
            let next = coming ?? shown
            var facts = Facts(size: SIMD2(Float(view.drawableSize.width), Float(view.drawableSize.height)), t: Float(CACurrentMediaTime() - began),
                              mixing: part, paper: shown.paper + (next.paper - shown.paper) * part)
            pen.setRenderPipelineState(pipeline)
            pen.setFragmentBytes(&facts, length: MemoryLayout<Facts>.stride, index: 0)
            pen.setFragmentTexture(shown.picture, index: 0)
            pen.setFragmentTexture(next.picture, index: 1)
            pen.drawPrimitives(type: .triangle, vertexStart: 0, vertexCount: 3)
            pen.endEncoding()
            work.present(drawable)
            work.commit()
            if part == 1, let coming { self.shown = coming; self.coming = nil }
        }
    }
}
