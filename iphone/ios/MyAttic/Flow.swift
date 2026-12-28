// The slowly flowing sky or water of the unlock page: the same drawing as flow-core.ts in the screens, here on the iPhone's graphics chip.
import MetalKit
import SwiftUI

private let drawing = """
#include <metal_stdlib>
using namespace metal;
struct Corner { float4 at [[position]]; };
struct Facts { float2 size; float t, wide; };
vertex Corner corner(uint i [[vertex_id]]) { float2 p[3] = { {-1, -1}, {3, -1}, {-1, 3} }; Corner c; c.at = float4(p[i], 0, 1); return c; }
static float dots(float2 p) { p = fract(p * float2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
static float noise(float2 p) { float2 i = floor(p), f = fract(p); f = f * f * f * (f * (f * 6 - 15) + 10);
  return mix(mix(dots(i), dots(i + float2(1, 0)), f.x), mix(dots(i + float2(0, 1)), dots(i + float2(1, 1)), f.x), f.y); }
static float hills(float2 p, float t) { return .62 * noise(p + float2(t * .06, t * .035)) + .38 * noise(p * 1.9 - float2(t * .046, -t * .066) + 7.3); }
static float2 stream(float2 p, float t) { const float e = .05; return float2(hills(p + float2(0, e), t) - hills(p - float2(0, e), t), hills(p - float2(e, 0), t) - hills(p + float2(e, 0), t)) / (2 * e); }
fragment float4 flow(Corner in [[stage_in]], constant Facts& f [[buffer(0)]], texture2d<float> sky [[texture(0)]]) {
  constexpr sampler soft(filter::linear, address::mirrored_repeat);
  float2 u = in.at.xy / f.size, p = float2(u.x * 1.5, u.y * 2.6);
  // The whole picture is as tall as the screen and keeps its shape, so nothing is stretched. It passes by slowly from side to side.
  float2 way = stream(p, f.t) + float2(.18, .05), seat = float2(.5 + sin(f.t * .05) * .16 + (u.x - .5) * f.wide, .02 + u.y * .9);
  float beat = f.t * .08 + noise(p * .9 + 3.1) * .6, a = fract(beat), b = fract(beat + .5), w = abs(1 - 2 * a);
  float3 c = mix(sky.sample(soft, seat + way * (a - .5) * .34).rgb, sky.sample(soft, seat + way * (b - .5) * .34 + float2(.07, 0)).rgb, w);
  c = mix(c, c * c * (3 - 2 * c), .55);                                        // a little more depth
  float2 q = u - float2(.5, .42); c *= 1 - .16 * dot(q, q);
  return float4(c, 1);
}
"""

struct Flow: UIViewRepresentable {
    let picture: UIImage, still: Bool

    func makeCoordinator() -> Painter { Painter() }
    func makeUIView(context: Context) -> MTKView {
        let view = MTKView(frame: .zero, device: MTLCreateSystemDefaultDevice())
        view.colorPixelFormat = .bgra8Unorm
        view.isOpaque = false; view.alpha = 0                   // the still picture shows until this is ready
        view.preferredFramesPerSecond = 60
        view.delegate = context.coordinator
        context.coordinator.prepare(view, picture, still)
        return view
    }
    func updateUIView(_ view: MTKView, context: Context) {}

    @MainActor final class Painter: NSObject, @preconcurrency MTKViewDelegate {
        private struct Facts { var size = SIMD2<Float>(), t: Float = 0, wide: Float = 0 }
        private var queue: MTLCommandQueue?, pipeline: MTLRenderPipelineState?, sky: MTLTexture?, shape: Float = 1
        private let began = CACurrentMediaTime() - Double.random(in: 0...400)

        func prepare(_ view: MTKView, _ picture: UIImage, _ still: Bool) {
            guard let chip = view.device, let image = picture.cgImage else { return }
            shape = Float(image.width) / Float(image.height)
            Task {
                guard let library = try? await chip.makeLibrary(source: drawing, options: nil) else { return }
                let plan = MTLRenderPipelineDescriptor()
                plan.vertexFunction = library.makeFunction(name: "corner")
                plan.fragmentFunction = library.makeFunction(name: "flow")
                plan.colorAttachments[0].pixelFormat = .bgra8Unorm
                pipeline = try? await chip.makeRenderPipelineState(descriptor: plan)
                sky = try? await MTKTextureLoader(device: chip).newTexture(cgImage: image, options: [.SRGB: false])
                queue = chip.makeCommandQueue()
                guard pipeline != nil, sky != nil else { return }
                view.enableSetNeedsDisplay = still; view.isPaused = still
                if still { view.setNeedsDisplay() }
                UIView.animate(withDuration: 0.7) { view.alpha = 1 }
            }
        }
        func mtkView(_ view: MTKView, drawableSizeWillChange size: CGSize) {}
        func draw(in view: MTKView) {
            guard let pipeline, let sky, let pass = view.currentRenderPassDescriptor, let drawable = view.currentDrawable,
                  let work = queue?.makeCommandBuffer(), let pen = work.makeRenderCommandEncoder(descriptor: pass) else { return }
            let size = SIMD2(Float(view.drawableSize.width), Float(view.drawableSize.height))
            var facts = Facts(size: size, t: Float(CACurrentMediaTime() - began), wide: size.x / size.y / shape * 0.9)
            pen.setRenderPipelineState(pipeline)
            pen.setFragmentBytes(&facts, length: MemoryLayout<Facts>.stride, index: 0)
            pen.setFragmentTexture(sky, index: 0)
            pen.drawPrimitives(type: .triangle, vertexStart: 0, vertexCount: 3)
            pen.endEncoding()
            work.present(drawable)
            work.commit()
        }
    }
}
