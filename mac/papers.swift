// A small helper for office.py. It never goes online and runs no scripts from the documents.
//   papers pdf   <preview folder> <out.pdf>     the Mac's own preview of a Word or PowerPoint file, as a PDF
//   papers thumb                                reads "file<TAB>out.jpg" lines, draws first pages, pictures and video stills,
//                                               and answers each with "width height", or "0 0" when it cannot
import AppKit
import AVFoundation
import ImageIO
import PDFKit
import UniformTypeIdentifiers
import WebKit

let SIDE = 480

@MainActor final class Printer: NSObject, WKNavigationDelegate {
    private var view: WKWebView!
    private let window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 960, height: 800), styleMask: .borderless, backing: .buffered, defer: false)
    private var waiting: CheckedContinuation<Bool, Never>?

    func make(_ folder: URL, _ out: URL) async -> Bool {
        let setup = WKWebViewConfiguration()
        setup.defaultWebpagePreferences.allowsContentJavaScript = false
        setup.websiteDataStore = .nonPersistent()
        let offline = "[" + ["http", "ws", "ftp"].map { #"{"trigger":{"url-filter":"^\#($0)s?:"},"action":{"type":"block"}}"# }.joined(separator: ",") + "]"
        guard let rules = try? await WKContentRuleListStore.default().compileContentRuleList(forIdentifier: "offline", encodedContentRuleList: offline) else { return false }
        setup.userContentController.add(rules)
        view = WKWebView(frame: window.contentLayoutRect, configuration: setup)
        view.navigationDelegate = self
        window.contentView = view
        let loaded = await withCheckedContinuation { waiting = $0; view.loadFileURL(folder.appending(path: "Preview.html"), allowingReadAccessTo: folder) }
        guard loaded else { return false }
        // How wide one page or slide is, and whether these are slides.
        let look = """
        (() => { const s = document.querySelector('div.slide'), page = s || document.body.firstElementChild;
          const width = s ? s.offsetWidth : Number((document.querySelector('meta[name=viewport]')?.content.match(/width=(\\d+)/) || [])[1]) || 612;
          const css = document.createElement('style');
          css.textContent = '*{-webkit-print-color-adjust:exact!important;print-color-adjust:exact!important}' + (s ? 'html,body{margin:0!important;background:#fff!important}div.loading-slide{display:none!important}div.slide{margin:0!important;box-shadow:none!important;-webkit-box-shadow:none!important;break-after:page}div.slide:last-of-type{break-after:auto}'
            : 'html,body{margin:0!important;background:#fff!important}body>div{padding-top:0!important;padding-bottom:0!important;min-height:0!important}');
          document.head.append(css); return [width, s ? s.offsetHeight : Math.round(width * 1.294), s ? 1 : 0]; })()
        """
        guard let size = try? await view.evaluateJavaScript(look) as? [Double], size.count == 3, size[0] > 50, size[1] > 50 else { return false }
        let info = NSPrintInfo()
        // On paper, WebKit makes 96 dots of a web page as wide as 72 points.
        info.paperSize = NSSize(width: size[0] * 0.75, height: size[1] * 0.75)
        let edge: CGFloat = size[2] == 1 ? 0 : 36
        (info.topMargin, info.bottomMargin, info.leftMargin, info.rightMargin) = (edge, edge, 0, 0)
        info.isHorizontallyCentered = false
        info.isVerticallyCentered = false
        info.jobDisposition = .save
        info.dictionary()[NSPrintInfo.AttributeKey.jobSavingURL] = out
        let job = view.printOperation(with: info)
        job.showsPrintPanel = false
        job.showsProgressPanel = false
        job.view?.frame = NSRect(origin: .zero, size: info.paperSize)
        let printed = await withCheckedContinuation { waiting = $0; job.runModal(for: window, delegate: self, didRun: #selector(ended), contextInfo: nil) }
        return printed && (PDFDocument(url: out)?.pageCount ?? 0) > 0
    }
    @objc func ended(_ job: NSPrintOperation, success: Bool, contextInfo: UnsafeMutableRawPointer?) { waiting?.resume(returning: success); waiting = nil }
    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) { waiting?.resume(returning: true); waiting = nil }
    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) { waiting?.resume(returning: false); waiting = nil }
    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) { waiting?.resume(returning: false); waiting = nil }
}

func picture(of file: URL) -> (CGImage, Int, Int)? {
    if ["mp4", "mov", "m4v", "3gp", "qt"].contains(file.pathExtension.lowercased()) {
        let film = AVURLAsset(url: file), frames = AVAssetImageGenerator(asset: film)
        frames.appliesPreferredTrackTransform = true
        guard let full = (try? frames.copyCGImage(at: CMTime(value: 1, timescale: 10), actualTime: nil)) ?? (try? frames.copyCGImage(at: .zero, actualTime: nil)) else { return nil }
        let scale = min(1, CGFloat(SIDE) / CGFloat(max(full.width, full.height))), W = max(1, Int(CGFloat(full.width) * scale)), H = max(1, Int(CGFloat(full.height) * scale))
        guard let small = CGContext(data: nil, width: W, height: H, bitsPerComponent: 8, bytesPerRow: 0, space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue) else { return nil }
        small.interpolationQuality = .high
        small.draw(full, in: CGRect(x: 0, y: 0, width: W, height: H))
        return small.makeImage().map { ($0, full.width, full.height) }
    }
    if let pdf = CGPDFDocument(file as CFURL) {
        guard let page = pdf.page(at: 1) else { return nil }
        let turned = page.rotationAngle % 180 != 0, box = page.getBoxRect(.cropBox)
        let (w, h) = turned ? (box.height, box.width) : (box.width, box.height)
        guard w > 1, h > 1 else { return nil }
        let scale = CGFloat(SIDE) / max(w, h), W = max(1, Int(w * scale)), H = max(1, Int(h * scale))
        guard let paper = CGContext(data: nil, width: W, height: H, bitsPerComponent: 8, bytesPerRow: 0, space: CGColorSpaceCreateDeviceRGB(),
                                    bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue) else { return nil }
        paper.setFillColor(.white)
        paper.fill(CGRect(x: 0, y: 0, width: W, height: H))
        paper.interpolationQuality = .high
        paper.scaleBy(x: CGFloat(W) / w, y: CGFloat(H) / h)
        paper.concatenate(page.getDrawingTransform(.cropBox, rect: CGRect(x: 0, y: 0, width: w, height: h), rotate: 0, preserveAspectRatio: true))
        paper.drawPDFPage(page)
        return paper.makeImage().map { ($0, Int(w), Int(h)) }
    }
    guard let source = CGImageSourceCreateWithURL(file as CFURL, nil), let facts = CGImageSourceCopyPropertiesAtIndex(source, 0, nil) as? [CFString: Any],
          let w = facts[kCGImagePropertyPixelWidth] as? Int, let h = facts[kCGImagePropertyPixelHeight] as? Int,
          let small = CGImageSourceCreateThumbnailAtIndex(source, 0, [kCGImageSourceCreateThumbnailFromImageAlways: true,
              kCGImageSourceCreateThumbnailWithTransform: true, kCGImageSourceThumbnailMaxPixelSize: SIDE] as CFDictionary) else { return nil }
    let turned = (facts[kCGImagePropertyOrientation] as? Int ?? 1) > 4
    return (small, turned ? h : w, turned ? w : h)
}

func thumbs() {
    while let line = readLine() {
        let parts = line.components(separatedBy: "\t")
        var answer = "0 0"
        autoreleasepool {
            if parts.count == 2, let (image, w, h) = picture(of: URL(filePath: parts[0])),
               let out = CGImageDestinationCreateWithURL(URL(filePath: parts[1]) as CFURL, UTType.jpeg.identifier as CFString, 1, nil) {
                CGImageDestinationAddImage(out, image, [kCGImageDestinationLossyCompressionQuality: 0.9] as CFDictionary)
                if CGImageDestinationFinalize(out) { answer = "\(w) \(h)" }
            }
        }
        print(answer)
        fflush(stdout)
    }
}

let words = CommandLine.arguments
if words.count == 2, words[1] == "thumb" {
    thumbs()
} else if words.count == 4, words[1] == "pdf" {
    let app = NSApplication.shared
    app.setActivationPolicy(.prohibited)
    Task { @MainActor in
        let printer = Printer()
        exit(await printer.make(URL(filePath: words[2]), URL(filePath: words[3])) ? 0 : 1)
    }
    app.run()
} else {
    print("papers pdf <preview folder> <out.pdf> | papers thumb")
    exit(2)
}
