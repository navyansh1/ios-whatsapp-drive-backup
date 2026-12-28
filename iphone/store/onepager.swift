// The one-page PDF for App Review: what My Attic is and how it works.   swift onepager.swift <result.pdf> <folder with English screenshots>
import AppKit

let out = URL(filePath: CommandLine.arguments[1]), shots = CommandLine.arguments[2], project = URL(filePath: #filePath).deletingLastPathComponent().appending(path: "../..").standardizedFileURL
CTFontManagerRegisterFontsForURL(project.appending(path: "mac/app/MyAtticDisplay.ttf") as CFURL, .process, nil)
var sheet = CGRect(x: 0, y: 0, width: 595, height: 842)
let pdf = CGContext(out as CFURL, mediaBox: &sheet, [kCGPDFContextTitle: "My Attic: how it works"] as CFDictionary)!
pdf.beginPDFPage(nil)
NSGraphicsContext.current = NSGraphicsContext(cgContext: pdf, flipped: false)
NSColor.white.setFill(); sheet.fill()
/// A picture as a small JPEG, so the PDF stays light.
func light(_ image: NSImage, _ w: Int, _ h: Int) -> CGImage {
    let map = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: w, pixelsHigh: h, bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
    NSGraphicsContext.saveGraphicsState(); NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: map)
    image.draw(in: CGRect(x: 0, y: 0, width: w, height: h), from: .zero, operation: .copy, fraction: 1, respectFlipped: false, hints: [.interpolation: NSImageInterpolation.high.rawValue]); NSGraphicsContext.restoreGraphicsState()
    let data = map.representation(using: .jpeg, properties: [.compressionFactor: 0.85])!
    return CGImage(jpegDataProviderSource: CGDataProvider(data: data as CFData)!, decode: nil, shouldInterpolate: true, intent: .defaultIntent)!
}
let ink = NSColor(srgbRed: 0.063, green: 0.16, blue: 0.36, alpha: 1), body = NSColor(srgbRed: 0.16, green: 0.22, blue: 0.34, alpha: 1), blue = NSColor(srgbRed: 0.1, green: 0.4, blue: 0.94, alpha: 1), pale = NSColor(srgbRed: 0.925, green: 0.955, blue: 1, alpha: 1), green = NSColor(srgbRed: 0.05, green: 0.52, blue: 0.36, alpha: 1)
let L = 40.0, W = 515.0

@discardableResult func text(_ s: String, _ x: Double, _ top: Double, _ size: Double, _ weight: NSFont.Weight = .regular, _ colour: NSColor = body, width: Double = 515, align: NSTextAlignment = .left, display: Bool = false) -> Double {
    let style = NSMutableParagraphStyle(); style.alignment = align; style.lineSpacing = display ? 0 : 1.4
    let all = NSMutableAttributedString()
    for (i, piece) in s.components(separatedBy: "**").enumerated() { all.append(NSAttributedString(string: piece, attributes: [.font: display ? NSFont(name: "MyAtticDisplay", size: size)! : NSFont.systemFont(ofSize: size, weight: i % 2 == 1 ? .bold : weight), .foregroundColor: i % 2 == 1 && !display ? ink : colour, .paragraphStyle: style])) }
    let box = all.boundingRect(with: CGSize(width: width, height: 800), options: [.usesLineFragmentOrigin])
    all.draw(with: CGRect(x: x, y: 842 - top - box.height, width: width, height: box.height), options: [.usesLineFragmentOrigin])
    return top + box.height
}
func bullets(_ items: [String], _ x: Double, _ top: Double, width: Double, mark: String = "•", colour: NSColor = blue) -> Double {
    var y = top
    for item in items { text(mark, x, y, 9.4, .bold, colour); y = text(item, x + 12, y, 9.4, width: width - 12) + 3.4 }
    return y
}
func heading(_ s: String, _ x: Double, _ top: Double) -> Double { text(s, x, top, 15, colour(ink), display: true) + 4 }
func colour(_ c: NSColor) -> NSFont.Weight { .bold }
func card(_ x: Double, _ top: Double, _ w: Double, _ h: Double, _ fill: NSColor) { fill.setFill(); NSBezierPath(roundedRect: CGRect(x: x, y: 842 - top - h, width: w, height: h), xRadius: 12, yRadius: 12).fill() }
func symbol(_ name: String, _ x: Double, _ top: Double, _ size: Double, _ c: NSColor) {
    let image = NSImage(systemSymbolName: name, accessibilityDescription: nil)!.withSymbolConfiguration(.init(pointSize: size, weight: .medium).applying(.init(paletteColors: [c])))!
    let w = image.size.width, h = image.size.height, map = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: Int(w * 6), pixelsHigh: Int(h * 6), bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
    NSGraphicsContext.saveGraphicsState(); NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: map); image.draw(in: CGRect(x: 0, y: 0, width: w * 6, height: h * 6)); NSGraphicsContext.restoreGraphicsState()
    pdf.draw(map.cgImage!, in: CGRect(x: x - w / 2, y: 842 - top - h, width: w, height: h))
}

// top
NSGraphicsContext.saveGraphicsState()
let icon = CGRect(x: L, y: 842 - 32 - 64, width: 64, height: 64); NSBezierPath(roundedRect: icon, xRadius: 14.5, yRadius: 14.5).addClip()
pdf.draw(light(NSImage(contentsOf: project.appending(path: "app/public/icon-512.png"))!, 330, 330), in: icon)
NSGraphicsContext.restoreGraphicsState()
text("My Attic", L + 82, 30, 32, .bold, ink, display: true)
text("Read and search your own old chats.", L + 82, 71, 14, .regular, body)

// how it works: four pictures and a few words
var y = 118.0
card(L, y, W, 126, pale)
let boxes = [("iphone", "iPhone", "makes a backup"), ("laptopcomputer", "Mac", "our free app finds the chats"), ("externaldrive.badge.icloud", "Google Drive", "the person’s own"), ("magnifyingglass", "This app", "read and search")]
for (i, b) in boxes.enumerated() {
    let w = 111.0, x = L + 13 + Double(i) * (w + 15)
    card(x, y + 14, w, 104, .white)
    symbol(b.0, x + w / 2, y + 27, 25, blue)
    text(b.1, x + 4, y + 63, 12, .bold, ink, width: w - 8, align: .center)
    text(b.2, x + 8, y + 81, 9.4, width: w - 16, align: .center)
    if i < 3 { text("›", x + w + 1, y + 48, 21, .bold, blue, width: 14, align: .center) }
}
y += 142

// try it
card(L, y, W, 84, NSColor(srgbRed: 0.91, green: 0.97, blue: 0.94, alpha: 1))
text("Try it without an account", L + 20, y + 14, 16, .bold, green, display: true)
for (i, step) in ["Tap a language", "Tap Skip", "Tap “Look around with sample chats”"].enumerated() { text("**\(i + 1)**   \(step)", L + 20 + [0.0, 128, 214][i], y + 47, 12) }
y += 104

// the explanation: what a reviewer wants to know, in a few lines each
func part(_ mark: String, _ title: String, _ lines: [String], _ x: Double, _ top: Double) -> Double {
    symbol(mark, x + 13, top + 2, 18, blue)
    text(title, x + 36, top - 1, 16.5, .bold, ink, display: true)
    var at = top + 26
    for line in lines { text("•", x + 36, at, 11, .bold, blue, width: 10); at = text(line, x + 48, at, 11, width: 194) + 5 }
    return at
}
let left = L, right = L + 268
let rows: [[(String, String, [String])]] = [
    [("text.magnifyingglass", "What it does", ["Shows the person’s own chats, with photos, videos, voice messages and documents", "Searches years of messages in a second", "Messages can be read without internet after the first download"]),
     ("hand.raised", "What it does not do", ["Does not log in to WhatsApp or use its service", "Does not read other apps on the iPhone, and uses no private API", "Cannot send, change or restore messages"])],
    [("tray.and.arrow.down", "Where the chats come from", ["From Apple’s normal local iPhone backup, made with a cable on the person’s own Mac", "Our free, open-source Mac app copies the chats to that person’s own Google Drive"]),
     ("key", "Sign in with Google", ["There is no My Attic account", "It only opens the person’s own Drive, so guideline 4.8 needs no other sign-in", "Smallest permission, **drive.file**: only files My Attic made"])],
    [("lock", "Privacy and deleting", ["We have no server and collect nothing", "The privacy policy is in the app", "Settings, “**Sign out and delete everything here**” clears the iPhone and ends the Google access"]),
     ("textformat", "Names", ["The app name says what the app opens: the person’s own WhatsApp (WA) backup in their Google Drive", "Not made by or connected with WhatsApp, Meta or Google"])],
]
for row in rows { y = max(part(row[0].0, row[0].1, row[0].2, left, y), part(row[1].0, row[1].1, row[1].2, right, y)) + 12 }
text("Made by Navyansh Kothari, NavyGeeks. Not connected with WhatsApp, Meta or Google.", L, 817, 8.4, .regular, body, width: W, align: .center)
pdf.endPDFPage(); pdf.closePDF()
print("content ends at", y, "of 810")
