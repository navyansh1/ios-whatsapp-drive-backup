// Makes the App Store pictures: a headline and an iPhone on the app's own sky, 1320 x 2868 for the 6.9-inch size.
//   swiftc -O -o pictures pictures.swift && ./pictures <folder with screenshots> <folder for the results> [language …]
// With "banners" as the first language it makes the wide pictures for the top of the store page (3840 x 1646) and for search results (3840 x 2560).
// With "links" as the first language it makes the 1200 x 630 pictures that show when a page of the website is shared.
import AppKit

let here = URL(filePath: #filePath).deletingLastPathComponent(), project = here.appending(path: "../..").standardizedFileURL
let raw = URL(filePath: CommandLine.arguments[1]), out = URL(filePath: CommandLine.arguments[2]), only = Array(CommandLine.arguments.dropFirst(3))
let W = 1320.0
var H = 2868.0
CTFontManagerRegisterFontsForURL(project.appending(path: "mac/app/MyAtticDisplay.ttf") as CFURL, .process, nil)
let ink: [String: NSColor] = ["sky": NSColor(srgbRed: 0x10 / 255, green: 0x29 / 255, blue: 0x5c / 255, alpha: 1), "water": NSColor(srgbRed: 7 / 255, green: 0x38 / 255, blue: 0x4f / 255, alpha: 1), "cloud": NSColor(srgbRed: 0x2b / 255, green: 0x22 / 255, blue: 0x30 / 255, alpha: 1)]
let bright: [String: NSColor] = ["sky": NSColor(srgbRed: 0.1, green: 0.44, blue: 1, alpha: 1), "water": NSColor(srgbRed: 0, green: 0.36, blue: 0.9, alpha: 1), "cloud": NSColor(srgbRed: 0.87, green: 0.27, blue: 0.4, alpha: 1)]
let paper: [String: NSColor] = ["sky": NSColor(srgbRed: 0.965, green: 0.98, blue: 1, alpha: 1), "water": NSColor(srgbRed: 0.953, green: 0.984, blue: 0.992, alpha: 1), "cloud": NSColor(srgbRed: 0.965, green: 0.953, blue: 0.973, alpha: 1)]
let grain = NSImage(contentsOf: project.appending(path: "app/public/grain.png"))!

func phone(_ shot: NSImage, center x: Double, top y: Double, width: Double, tilt: Double = 0) {
    let k = width / 1206, height = 2622 * k, edge = 30 * k, r = 190 * k, g = NSGraphicsContext.current!.cgContext
    g.saveGState()
    g.translateBy(x: x, y: H - y - height / 2)
    g.rotate(by: tilt * .pi / 180)
    let screen = CGRect(x: -width / 2, y: -height / 2, width: width, height: height), body = screen.insetBy(dx: -edge, dy: -edge)
    g.saveGState()
    g.setShadow(offset: CGSize(width: 0, height: -46 * k), blur: 110 * k, color: CGColor(srgbRed: 0.03, green: 0.1, blue: 0.3, alpha: 0.42))
    NSColor(srgbRed: 0.02, green: 0.03, blue: 0.05, alpha: 1).setFill()
    NSBezierPath(roundedRect: body, xRadius: r + edge, yRadius: r + edge).fill()
    g.restoreGState()
    let rim = NSBezierPath(roundedRect: body.insetBy(dx: 3 * k, dy: 3 * k), xRadius: r + edge, yRadius: r + edge)
    NSColor(srgbRed: 0.67, green: 0.71, blue: 0.77, alpha: 1).setStroke(); rim.lineWidth = 7 * k; rim.stroke()
    NSBezierPath(roundedRect: screen, xRadius: r, yRadius: r).addClip()
    shot.draw(in: screen, from: .zero, operation: .sourceOver, fraction: 1, respectFlipped: false, hints: [.interpolation: NSImageInterpolation.high.rawValue])
    let island = CGRect(x: -188 * k, y: height / 2 - 152 * k, width: 376 * k, height: 110 * k)
    NSColor.black.setFill(); NSBezierPath(roundedRect: island, xRadius: 55 * k, yRadius: 55 * k).fill()
    g.restoreGState()
}

func picture(_ name: String, _ theme: String, _ words: String, _ language: String) -> Bool {
    let shots = (name == "themes" ? ["water-list", "cloud-list", "sky-list"] : [name]).compactMap { NSImage(contentsOf: raw.appending(path: "\(language)-\($0).png")) }
    guard shots.count == (name == "themes" ? 3 : 1), let sky = NSImage(contentsOf: project.appending(path: "app/public/look-\(theme)-light.webp")) else { print("missing", language, name); return false }
    let sheet = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: Int(W), pixelsHigh: Int(H), bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
    NSGraphicsContext.saveGraphicsState(); defer { NSGraphicsContext.restoreGraphicsState() }
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: sheet)
    let all = CGRect(x: 0, y: 0, width: W, height: H)
    paper[theme]!.setFill(); all.fill()
    let tall = W * 1.7 * 900 / 780
    sky.draw(in: CGRect(x: -W * 0.35, y: H - tall + 40, width: W * 1.7, height: tall))
    NSColor(patternImage: grain).setFill(); all.fill(using: .sourceOver)
    // the headline: a few words on one line, with the *important* one in its own colour
    let pieces = words.components(separatedBy: "*"), text = NSMutableAttributedString()
    var size = 150.0
    // Google allows its unchanged logo to show that files are kept in Google Drive, as long as it is smaller than the app's own.
    let logo = name == "storage" ? 128.0 + 30 : 0.0
    while size > 60 {
        let font = language == "hi" ? NSFont.systemFont(ofSize: size * 0.8, weight: .heavy) : NSFont(name: "MyAtticDisplay", size: size)!
        text.setAttributedString(NSAttributedString())
        for (i, piece) in pieces.enumerated() { text.append(NSAttributedString(string: piece, attributes: [.font: font, .foregroundColor: i % 2 == 1 ? bright[theme]! : ink[theme]!])) }
        if text.size().width + logo < W - 170 { break }
        size -= 3
    }
    let box = text.size()
    text.draw(at: CGPoint(x: (W - box.width + logo) / 2, y: H - 262 - box.height / 2))
    if logo > 0 { NSImage(contentsOf: here.appending(path: "google-drive.png"))!.draw(in: CGRect(x: (W - box.width - logo) / 2, y: H - 262 - 64 - 4, width: 128, height: 128)) }
    if shots.count == 3 {
        phone(shots[0], center: 290, top: 640, width: 760, tilt: 7); phone(shots[1], center: W - 290, top: 640, width: 760, tilt: -7); phone(shots[2], center: W / 2, top: 500, width: 940)
    } else { phone(shots[0], center: W / 2, top: 462, width: 1068) }
    // App Store Connect refuses pictures with transparency, so this is saved as JPEG
    let folder = out.appending(path: language)
    try? FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
    return (try? sheet.representation(using: .jpeg, properties: [.compressionFactor: 0.86])!.write(to: folder.appending(path: "\(number)-\(name).jpg"))) != nil
}

/// The picture of a shared link: the website's headline beside two phones.
func link(_ words: String, _ below: String, _ language: String) {
    guard let list = NSImage(contentsOf: raw.appending(path: "\(language)-sky-list.png")), let media = NSImage(contentsOf: raw.appending(path: "\(language)-sky-media.png")), let sky = NSImage(contentsOf: project.appending(path: "app/public/look-sky-light.webp")) else { return print("missing", language) }
    H = 630
    let sheet = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: 1200, pixelsHigh: 630, bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
    NSGraphicsContext.saveGraphicsState(); defer { NSGraphicsContext.restoreGraphicsState() }
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: sheet)
    let all = CGRect(x: 0, y: 0, width: 1200, height: 630)
    NSColor(srgbRed: 0.17, green: 0.4, blue: 0.86, alpha: 1).setFill(); all.fill()
    sky.draw(in: all, from: CGRect(x: 0, y: sky.size.height * 0.45, width: sky.size.width, height: sky.size.height * 0.5), operation: .sourceOver, fraction: 1)
    NSColor(patternImage: grain).setFill(); all.fill(using: .sourceOver)
    phone(media, center: 1040, top: 110, width: 300, tilt: -7); phone(list, center: 815, top: 80, width: 310, tilt: 4)
    let style = NSMutableParagraphStyle(); style.lineHeightMultiple = language == "hi" ? 1.0 : 0.94
    var size = 104.0, text = NSAttributedString()
    while size > 40 {
        let font = language == "hi" ? NSFont.systemFont(ofSize: size * 0.8, weight: .heavy) : NSFont(name: "MyAtticDisplay", size: size)!
        text = NSAttributedString(string: words.replacingOccurrences(of: "|", with: "\n"), attributes: [.font: font, .foregroundColor: ink["sky"]!, .paragraphStyle: style])
        if words.split(separator: "|").allSatisfy({ NSAttributedString(string: String($0), attributes: [.font: font]).size().width < 530 }) { break }
        size -= 2
    }
    let box = text.boundingRect(with: CGSize(width: 560, height: 500), options: [.usesLineFragmentOrigin])
    text.draw(with: CGRect(x: 78, y: 345 - box.height / 2, width: 560, height: box.height), options: [.usesLineFragmentOrigin])
    NSAttributedString(string: below, attributes: [.font: NSFont.systemFont(ofSize: 29, weight: .medium), .foregroundColor: ink["sky"]!]).draw(at: CGPoint(x: 80, y: 345 - box.height / 2 - 74))
    try? sheet.representation(using: .jpeg, properties: [.compressionFactor: 0.88])!.write(to: out.appending(path: language == "en" ? "og.jpg" : "og-\(language).jpg"))
}

/// The two wide pictures. Apple shows only the middle on some devices, so the words and the first phone stay inside the safe area.
/// No web address, no price and no logo of another app store: Apple's rules for these places.
/// Safe areas: 1646 x 661 at 1097, 493 for the header, 2168 x 1030 at 836, 765 for search. An iPhone shows the middle 3230 of the header, with its buttons over the top corners.
func banner(_ name: String, _ words: String, _ language: String, height: Double, words top: Double, size most: Double, room: Double, phones: [(String, Double, Double, Double, Double)], drawing: ((String) -> Void)? = nil) {
    H = height
    let wide = 3840.0
    // enlarged five times, the small picture would show the squares of its compression, so it is softened first
    guard let small = CIImage(contentsOf: project.appending(path: "app/public/look-sky-light.webp")),
          let soft = CIContext().createCGImage(small.clampedToExtent().applyingGaussianBlur(sigma: 3.2).cropped(to: small.extent), from: small.extent) else { return }
    let sky = NSImage(cgImage: soft, size: small.extent.size)
    let sheet = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: Int(wide), pixelsHigh: Int(H), bitsPerSample: 8, samplesPerPixel: 3, hasAlpha: false, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 32)!
    NSGraphicsContext.saveGraphicsState(); defer { NSGraphicsContext.restoreGraphicsState() }
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: sheet)
    let all = CGRect(x: 0, y: 0, width: wide, height: H)
    NSColor(srgbRed: 0.62, green: 0.76, blue: 0.97, alpha: 1).setFill(); all.fill()
    // the livelier half of the sky, without the plain part at its foot
    let piece = CGRect(x: 0, y: sky.size.height * 0.36, width: sky.size.width, height: sky.size.width * H / wide)
    sky.draw(in: all, from: piece, operation: .sourceOver, fraction: 1, respectFlipped: false, hints: [.interpolation: NSImageInterpolation.high.rawValue])
    for (shot, x, y, width, tilt) in phones { if let image = NSImage(contentsOf: raw.appending(path: "\(language)-\(shot).png")) { phone(image, center: x, top: y, width: width, tilt: tilt) } else { print("missing", language, shot) } }
    drawing?(language)
    // one or two lines, both in the same size
    let lines = words.components(separatedBy: "|").map { $0.components(separatedBy: "*") }
    var size = most, made: [NSMutableAttributedString] = []
    while size > 60 {
        let font = language == "hi" ? NSFont.systemFont(ofSize: size * 0.8, weight: .heavy) : NSFont(name: "MyAtticDisplay", size: size)!
        made = lines.map { pieces in
            let text = NSMutableAttributedString()
            for (i, piece) in pieces.enumerated() { text.append(NSAttributedString(string: piece, attributes: [.font: font, .foregroundColor: i % 2 == 1 ? bright["sky"]! : ink["sky"]!])) }
            return text
        }
        if made.allSatisfy({ $0.size().width < room }) { break }
        size -= 4
    }
    for (i, text) in made.enumerated() { let box = text.size(); text.draw(at: CGPoint(x: (wide - box.width) / 2, y: H - top - Double(i) * size * 1.08 - box.height / 2)) }
    let folder = out.appending(path: language)
    try? FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
    let png = name == "header"                 // the header has to be a PNG, the search picture may be a JPEG
    try? sheet.representation(using: png ? .png : .jpeg, properties: png ? [:] : [.compressionFactor: 0.9])!.write(to: folder.appending(path: name + (png ? ".png" : ".jpg")))
}
/// How a backup travels: from the iPhone, through the Mac, to Google Drive. The same picture as in both apps.
func journey(_ language: String) {
    let g = NSGraphicsContext.current!.cgContext, dark = NSColor(srgbRed: 0.05, green: 0.08, blue: 0.16, alpha: 1), middle = 1235.0
    func box(_ x: Double, _ y: Double, _ w: Double, _ h: Double) -> CGRect { CGRect(x: x, y: H - y - h, width: w, height: h) }
    func shade(_ body: () -> Void) { g.saveGState(); g.setShadow(offset: CGSize(width: 0, height: -26), blur: 60, color: CGColor(srgbRed: 0.03, green: 0.1, blue: 0.3, alpha: 0.38)); body(); g.restoreGState() }
    func dots(_ from: Double, _ to: Double) { let n = 4, gap = (to - from) / Double(n - 1); for i in 0..<n { NSColor.white.withAlphaComponent(0.55 + 0.15 * Double(i)).setFill(); NSBezierPath(ovalIn: box(from + gap * Double(i) - 15, middle - 15, 30, 30)).fill() } }
    if let list = NSImage(contentsOf: raw.appending(path: "\(language)-sky-list.png")) { phone(list, center: 1075, top: middle - 330, width: 303) }
    dots(1300, 1462)
    // the Mac, with this app on its screen
    let w = 760.0, h = 486.0, x = 1920 - w / 2, y = middle - 285
    shade { dark.setFill(); NSBezierPath(roundedRect: box(x, y, w, h), xRadius: 44, yRadius: 44).fill() }
    g.saveGState()
    NSBezierPath(roundedRect: box(x + 22, y + 22, w - 44, h - 44), xRadius: 26, yRadius: 26).addClip()
    NSImage(contentsOf: project.appending(path: "app/public/look-sky-light.webp"))!.draw(in: box(x, y - 40, w, w * 900 / 780))
    g.restoreGState()
    shade { NSGraphicsContext.current!.imageInterpolation = .high; let icon = box(1920 - 150, y + h / 2 - 150, 300, 300); NSBezierPath(roundedRect: icon, xRadius: 68, yRadius: 68).fill() }
    g.saveGState(); let icon = box(1920 - 150, y + h / 2 - 150, 300, 300); NSBezierPath(roundedRect: icon, xRadius: 68, yRadius: 68).addClip(); NSImage(contentsOf: project.appending(path: "app/public/icon-512.png"))!.draw(in: icon); g.restoreGState()
    shade { NSColor(srgbRed: 0.78, green: 0.82, blue: 0.88, alpha: 1).setFill(); NSBezierPath(roundedRect: box(x - 78, y + h, w + 156, 46), xRadius: 23, yRadius: 23).fill() }
    NSColor(srgbRed: 0.62, green: 0.67, blue: 0.75, alpha: 1).setFill(); NSBezierPath(roundedRect: box(1920 - 75, y + h, 150, 16), xRadius: 8, yRadius: 8).fill()
    dots(2378, 2540)
    // Google's logo, unchanged and smaller than our own, as Google asks
    shade { NSColor.white.setFill(); NSBezierPath(roundedRect: box(2765 - 165, middle - 165, 330, 330), xRadius: 78, yRadius: 78).fill() }
    NSImage(contentsOf: here.appending(path: "google-drive.png"))!.draw(in: box(2765 - 100, middle - 100, 200, 200), from: .zero, operation: .sourceOver, fraction: 1, respectFlipped: false, hints: [.interpolation: NSImageInterpolation.high.rawValue])
}
if only.first == "banners" {
    let table = try! String(contentsOf: here.appending(path: "captions.tsv"), encoding: .utf8).split(separator: "\n").map { $0.split(separator: "\t").map(String.init) }
    func caption(_ row: String, _ language: String) -> String { table.first { $0[0] == row }![table[0].firstIndex(of: language)!] }
    for language in only.count > 1 ? Array(only.dropFirst()) : Array(table[0].dropFirst(2)) { autoreleasepool {
        banner("header", caption("header", language), language, height: 1646, words: 505, size: 200, room: 1640, phones: [], drawing: journey)
        banner("search", caption("sky-list", language), language, height: 2560, words: 900, size: 300, room: 2050, phones: [("sky-chat", 1040, 1290, 800, -9), ("search", 2800, 1290, 800, 9), ("sky-list", 1920, 1120, 900, 0)])
        print("banners", language)
    } }
    exit(0)
}
if only.first == "links" {
    let below = ["en": "Free and open source.", "es": "Gratis y de código abierto.", "pt": "Grátis e de código aberto.", "de": "Kostenlos und Open Source.", "it": "Gratis e open source.", "fr": "Gratuit et open source.", "tr": "Ücretsiz ve açık kaynak.", "hi": "फ़्री और ओपन सोर्स।"]
    for language in only.count > 1 ? Array(only.dropFirst()) : below.keys.sorted() {
        let page = try! String(contentsOf: project.appending(path: "site/texts/\(language).txt"), encoding: .utf8)
        link(page.split(separator: "\n").first { $0.hasPrefix("h1: ") }!.dropFirst(4).description, "My Attic. " + below[language]!, language)
    }
    exit(0)
}

let rows = try! String(contentsOf: here.appending(path: "captions.tsv"), encoding: .utf8).split(separator: "\n").map { $0.split(separator: "\t").map(String.init) }
var number = 0, made = 0
for row in rows.dropFirst() where row[0] != "header" {
    number += 1
    for (column, language) in rows[0].enumerated().dropFirst(2) where only.isEmpty || only.contains(language) { autoreleasepool { if picture(row[0], row[1], row[column], language) { made += 1 } } }
}
print("made", made)
