// The first start in three small pictures, the same ones as in the iPhone app, and the privacy policy.
import SwiftUI

struct Guide: View {
    let look: Look, theme: String, end: String, done: () -> Void
    @State private var at = 0
    @Environment(\.accessibilityReduceMotion) private var still
    static let steps = [("Connect", "Plug your iPhone into this Mac."), ("Back up", "One click sends everything new to your own Google Drive."),
                        ("Read", "Sign in to My Attic on your iPhone with the same Google account.")]

    var body: some View {
        VStack(spacing: 0) {
            HStack { Spacer(); Button(t("Skip"), action: done).buttonStyle(.plain).font(.system(size: 14, weight: .semibold)).foregroundStyle(look.muted) }.padding(.top, 2)
            Spacer(minLength: 10)
            VStack(spacing: 0) {
                TimelineView(.animation(paused: still)) { clock in
                    Canvas { pen, size in Drawing(look: look, theme: theme, t: still ? 1 : clock.date.timeIntervalSinceReferenceDate).draw(at, &pen, size) }
                }
                .frame(width: 340, height: 278).accessibilityHidden(true)
                Text(t(Self.steps[at].0)).font(.display(40)).padding(.top, 22)
                Text(t(Self.steps[at].1)).font(.system(size: 16)).foregroundStyle(look.muted).multilineTextAlignment(.center).lineSpacing(4).frame(maxWidth: 310, minHeight: 48, alignment: .top).padding(.top, 12)
            }
            .id(at).transition(.asymmetric(insertion: .move(edge: .trailing), removal: .move(edge: .leading)).combined(with: .opacity))
            Spacer(minLength: 10)
            HStack(spacing: 8) { ForEach(Self.steps.indices, id: \.self) { i in Capsule().fill(i == at ? look.accent : look.ink.opacity(0.2)).frame(width: i == at ? 24 : 8, height: 8) } }.accessibilityHidden(true)
            Button { if at == Self.steps.count - 1 { done() } else { withAnimation(.spring(duration: 0.45, bounce: 0.12)) { at += 1 } } } label: { Text(at == Self.steps.count - 1 ? end : t("Next")).frame(width: 190) }
                .buttonStyle(Pill(look: look)).keyboardShortcut(.defaultAction).padding(.top, 24)
        }
        .padding(.horizontal, 30).padding(.bottom, 30).foregroundStyle(look.ink)
        #if SNAPSHOT
        .onAppear { at = Int(ProcessInfo.processInfo.environment["STEP"] ?? "0") ?? 0 }
        #endif
    }
}

/// Draws the devices, 320 × 262 units large, and the dots that travel between them.
private struct Drawing {
    let look: Look, theme: String, t: Double
    private let dark = Color(red: 0.086, green: 0.129, blue: 0.227), blue = Color(red: 0.122, green: 0.341, blue: 0.812)

    func draw(_ step: Int, _ pen: inout GraphicsContext, _ size: CGSize) {
        pen.scaleBy(x: size.width / 320, y: size.width / 320)
        switch step {
        case 0:
            dots([CGPoint(x: 64, y: 150), CGPoint(x: 98, y: 150)], &pen); dots([CGPoint(x: 220, y: 150), CGPoint(x: 254, y: 150)], &pen)
            phone(14, 88, 50, &pen); mac(103, 110, 114, &pen); disk(254, 114, &pen)
            bubbles([(21, 108, 21, false), (34, 121, 24, true), (21, 134, 28, false), (40, 147, 18, true), (21, 160, 20, false)], 9, &pen)
            name("iPhone", 39, 206, &pen); name("Mac", 160, 206, &pen); name(Words.say("Hard drive", []), 281, 206, &pen); name(Words.say("optional", []), 281, 221, &pen, small: true)
        case 1:
            dots([CGPoint(x: 160, y: 124), CGPoint(x: 160, y: 98)], &pen)
            drive(140, 14, 40, &pen); name("Google Drive", 160, 80, &pen); mac(88, 130, 144, &pen); name("Mac", 160, 247, &pen)
            let beat = t.truncatingRemainder(dividingBy: 2.1) / 2.1, squeeze = beat > 0.55 && beat < 0.8 ? 1 - 0.12 * sin((beat - 0.55) / 0.25 * .pi) : 1
            var button = pen
            button.translateBy(x: 160, y: 176); button.scaleBy(x: squeeze, y: squeeze)
            badge(Path(roundedRect: CGRect(x: -40, y: -15, width: 80, height: 30), cornerRadius: 15), &button)
            sign([CGPoint(x: 0, y: 7), CGPoint(x: 0, y: -7)], &button); sign([CGPoint(x: -6, y: -1), CGPoint(x: 0, y: -7), CGPoint(x: 6, y: -1)], &button)
        default:
            dots([CGPoint(x: 88, y: 114), CGPoint(x: 126, y: 114)], &pen)
            drive(28, 92, 44, &pen); name("Google Drive", 50, 164, &pen); phone(130, 6, 106, &pen); name("iPhone", 183, 240, &pen)
            bubbles([(144, 50, 52, false), (170, 78, 54, true), (144, 106, 66, false), (188, 134, 36, true), (144, 162, 46, false)], 20, &pen)
        }
    }
    /// What a thing is called, right below it.
    private func name(_ text: String, _ x: CGFloat, _ y: CGFloat, _ pen: inout GraphicsContext, small: Bool = false) {
        pen.draw(Text(text).font(.system(size: small ? 11 : 12.4, weight: small ? .medium : .semibold)).foregroundStyle(small ? look.muted : look.ink), at: CGPoint(x: x, y: y))
    }
    private func bubbles(_ all: [(Double, Double, Double, Bool)], _ height: Double, _ pen: inout GraphicsContext) {
        for (x, y, w, mine) in all { pen.fill(Path(roundedRect: CGRect(x: x, y: y, width: w, height: height), cornerRadius: height / 2), with: .color(mine ? blue : Color(red: 0.85, green: 0.9, blue: 0.98))) }
    }
    private func dots(_ way: [CGPoint], _ pen: inout GraphicsContext) {
        pen.stroke(line(way), with: .color(look.accent), style: StrokeStyle(lineWidth: 4.5, lineCap: .round, dash: [0.1, 10.4], dashPhase: -t.truncatingRemainder(dividingBy: 0.7) / 0.7 * 10.5))
    }
    private func line(_ way: [CGPoint]) -> Path { Path { $0.addLines(way) } }
    private func sign(_ way: [CGPoint], _ pen: inout GraphicsContext) { pen.stroke(line(way), with: .color(.white), style: StrokeStyle(lineWidth: 2.8, lineCap: .round, lineJoin: .round)) }
    private func badge(_ shape: Path, _ pen: inout GraphicsContext) { pen.fill(shape, with: .color(blue)); pen.stroke(shape, with: .color(.white), lineWidth: 2.5) }
    private func shell(_ box: CGRect, _ radius: CGFloat, _ pen: inout GraphicsContext) {
        pen.fill(Path(roundedRect: box, cornerRadius: radius, style: .continuous), with: .color(dark))
        pen.stroke(Path(roundedRect: box, cornerRadius: radius, style: .continuous), with: .color(.white.opacity(0.22)), lineWidth: 1)
    }
    private func phone(_ x: CGFloat, _ y: CGFloat, _ w: CGFloat, _ pen: inout GraphicsContext) {
        let h = w * 2.05, e = w * 0.05
        shell(CGRect(x: x, y: y, width: w, height: h), w * 0.2, &pen)
        pen.fill(Path(roundedRect: CGRect(x: x + e, y: y + e, width: w - 2 * e, height: h - 2 * e), cornerRadius: w * 0.15, style: .continuous), with: .color(Color(red: 0.957, green: 0.973, blue: 1)))
        pen.fill(Path(roundedRect: CGRect(x: x + w * 0.36, y: y + w * 0.11, width: w * 0.28, height: w * 0.075), cornerRadius: w * 0.04), with: .color(dark))
    }
    private func mac(_ x: CGFloat, _ y: CGFloat, _ w: CGFloat, _ pen: inout GraphicsContext) {
        let h = w * 0.64, e = w * 0.03
        shell(CGRect(x: x, y: y, width: w, height: h), w * 0.06, &pen)
        var glass = pen
        glass.clip(to: Path(roundedRect: CGRect(x: x + e, y: y + e, width: w - 2 * e, height: h - 2 * e), cornerRadius: w * 0.035, style: .continuous))
        glass.draw(picture("look-\(theme)-light", "webp"), in: CGRect(x: x, y: y - w * 0.1, width: w, height: w * 1.16))
        pen.fill(Path { p in
            p.move(to: CGPoint(x: x - w * 0.1, y: y + h)); p.addLine(to: CGPoint(x: x + w * 1.1, y: y + h))
            p.addQuadCurve(to: CGPoint(x: x + w * 1.05, y: y + h + w * 0.065), control: CGPoint(x: x + w * 1.1, y: y + h + w * 0.065))
            p.addLine(to: CGPoint(x: x - w * 0.05, y: y + h + w * 0.065)); p.addQuadCurve(to: CGPoint(x: x - w * 0.1, y: y + h), control: CGPoint(x: x - w * 0.1, y: y + h + w * 0.065))
        }, with: .color(look.dark ? Color(red: 0.52, green: 0.573, blue: 0.678) : Color(red: 0.776, green: 0.816, blue: 0.886)))
    }
    /// A hard disk with its lid off: the round platter, and the arm that reads it.
    private func disk(_ x: CGFloat, _ y: CGFloat, _ pen: inout GraphicsContext) {
        var pen = pen
        pen.translateBy(x: x, y: y)
        let metal = Color(red: 0.706, green: 0.753, blue: 0.839), edge = Color(red: 0.51, green: 0.576, blue: 0.702), inside = Color(red: 0.106, green: 0.153, blue: 0.25), light = Color(red: 0.933, green: 0.953, blue: 0.984)
        func box(_ rect: CGRect, _ r: CGFloat) -> Path { Path(roundedRect: rect, cornerRadius: r, style: .continuous) }
        func round(_ x: CGFloat, _ y: CGFloat, _ r: CGFloat) -> Path { Path(ellipseIn: CGRect(x: x - r, y: y - r, width: 2 * r, height: 2 * r)) }
        pen.fill(box(CGRect(x: 0, y: 0, width: 54, height: 77), 8), with: .color(metal)); pen.stroke(box(CGRect(x: 0, y: 0, width: 54, height: 77), 8), with: .color(edge), lineWidth: 0.8)
        pen.fill(box(CGRect(x: 3.5, y: 3.5, width: 47, height: 70), 5.5), with: .color(inside))
        for (cx, cy) in [(8.0, 8.0), (46, 8), (8, 69), (46, 69)] { pen.fill(round(cx, cy, 1.7), with: .color(metal)) }
        pen.fill(round(27, 30, 20.5), with: .color(light))
        for r in [14.5, 9.5] { pen.stroke(round(27, 30, r), with: .color(Color(red: 0.718, green: 0.769, blue: 0.863)), lineWidth: 1) }
        pen.fill(round(27, 30, 5.5), with: .color(inside)); pen.fill(round(27, 30, 2), with: .color(light))
        pen.stroke(line([CGPoint(x: 39.5, y: 60), CGPoint(x: 28.5, y: 40.5)]), with: .color(Color(red: 0.561, green: 0.635, blue: 0.776)), style: StrokeStyle(lineWidth: 4.2, lineCap: .round))
        pen.fill(round(40, 61, 6), with: .color(metal)); pen.fill(round(40, 61, 2.2), with: .color(inside))
    }
    private func drive(_ x: CGFloat, _ y: CGFloat, _ s: CGFloat, _ pen: inout GraphicsContext) {
        var soft = pen
        soft.addFilter(.shadow(color: .black.opacity(0.18), radius: 7, y: 5))
        soft.fill(Path(roundedRect: CGRect(x: x - s * 0.3, y: y - s * 0.3, width: s * 1.6, height: s * 1.6), cornerRadius: s * 0.46, style: .continuous), with: .color(.white))
        pen.draw(picture("google-drive", "png"), in: CGRect(x: x, y: y, width: s, height: s))
    }
}

/// The same words as on the website. privacy.txt has one line per part: language|title|text, with the website's links.
struct Privacy: View {
    let look: Look, done: () -> Void
    private static let parts: [(String, String, AttributedString)] = (Bundle.main.url(forResource: "privacy", withExtension: "txt").flatMap { try? String(contentsOf: $0, encoding: .utf8) } ?? "")
        .split(separator: "\n").compactMap { line in
            let cut = line.split(separator: "|", maxSplits: 2).map(String.init)
            guard cut.count == 3 else { return nil }
            let text = cut[2].replacingOccurrences(of: #"<a href="([^"]*)">([^<]*)</a>"#, with: "[$2]($1)", options: .regularExpression)
            return (cut[0], cut[1], (try? AttributedString(markdown: text)) ?? AttributedString(cut[2]))
        }
    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            Text(t("Privacy policy")).font(.display(30))
            ScrollView {
                VStack(alignment: .leading, spacing: 18) {
                    ForEach(Self.parts.filter { $0.0 == Words.current }, id: \.1) { _, title, text in
                        VStack(alignment: .leading, spacing: 5) {
                            Text(title).font(.system(size: 14, weight: .semibold))
                            Text(text).font(.system(size: 13)).foregroundStyle(look.muted).lineSpacing(3).fixedSize(horizontal: false, vertical: true)
                        }
                    }
                }
                .padding(20).frame(maxWidth: .infinity, alignment: .leading)
            }
            .frame(height: 340).modifier(Glass(look: look))
            HStack {
                Button(t("Open on the website")) { NSWorkspace.shared.open(URL(string: "https://myattic.navygeeks.in/\(Words.current == "en" ? "" : Words.current + "/")privacy/")!) }.buttonStyle(Small(look: look))
                Spacer()
                Button(t("Done"), action: done).buttonStyle(Pill(look: look)).keyboardShortcut(.defaultAction)
            }
        }
        .padding(26).frame(width: 440).foregroundStyle(look.ink).tint(look.accent).background(look.paper)
    }
}
