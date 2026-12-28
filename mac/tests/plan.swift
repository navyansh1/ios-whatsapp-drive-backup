// Draws the made-up travel plan as a PDF. Every script joins its letters correctly, because macOS sets the text.
//   plan <result.pdf> <pages as JSON: [{"day": "Friday", "plan": [["6:10", "Train"], …]}, …]>
import AppKit

struct Page: Decodable { let day: String, plan: [[String]] }
let pages = try! JSONDecoder().decode([Page].self, from: Data(CommandLine.arguments[2].utf8))
var sheet = CGRect(x: 0, y: 0, width: 420, height: 594)
let pdf = CGContext(URL(filePath: CommandLine.arguments[1]) as CFURL, mediaBox: &sheet, nil)!
let ink = NSColor(srgbRed: 0.063, green: 0.16, blue: 0.36, alpha: 1), blue = NSColor(srgbRed: 0.12, green: 0.34, blue: 0.81, alpha: 1)
for page in pages {
    pdf.beginPDFPage(nil)
    NSGraphicsContext.current = NSGraphicsContext(cgContext: pdf, flipped: false)
    func write(_ text: String, _ x: Double, _ top: Double, _ font: NSFont, _ colour: NSColor) { NSAttributedString(string: text, attributes: [.font: font, .foregroundColor: colour]).draw(at: CGPoint(x: x, y: 594 - top - font.pointSize)) }
    write(page.day, 38, 44, .systemFont(ofSize: 34, weight: .heavy), ink)
    blue.setFill(); NSBezierPath(roundedRect: CGRect(x: 38, y: 594 - 101, width: 46, height: 3.5), xRadius: 1.7, yRadius: 1.7).fill()
    for (n, line) in page.plan.enumerated() {
        write(line[0], 38, 132 + Double(n) * 44, .monospacedDigitSystemFont(ofSize: 17, weight: .bold), blue)
        write(line[1], 108, 132 + Double(n) * 44, .systemFont(ofSize: 17), NSColor(srgbRed: 0.1, green: 0.16, blue: 0.27, alpha: 1))
    }
    pdf.endPDFPage()
}
pdf.closePDF()
