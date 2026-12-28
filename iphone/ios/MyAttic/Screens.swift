// Shows the app's own screens, which are files on this iPhone: the ones inside the app, or a newer signed edition of them (see Updates.swift).
import SwiftUI
import WebKit

struct Screens: UIViewRepresentable {
    static let scheme = "attic"
    static var now: Date {
        #if DEBUG
        if let clock = UserDefaults.standard.string(forKey: "clock").flatMap({ ISO8601DateFormatter().date(from: $0) }) { return clock }    // for pictures
        #endif
        return Date()
    }

    func makeCoordinator() -> Bridge { Bridge() }
    func makeUIView(context: Context) -> Stage {
        let setup = WKWebViewConfiguration()
        setup.setURLSchemeHandler(Files.shared, forURLScheme: Self.scheme)
        setup.allowsInlineMediaPlayback = true
        setup.mediaTypesRequiringUserActionForPlayback = []
        setup.userContentController.addScriptMessageHandler(context.coordinator, contentWorld: .page, name: "attic")
        let languages = String(decoding: (try? JSONSerialization.data(withJSONObject: Locale.preferredLanguages)) ?? Data("[]".utf8), as: UTF8.self)
        setup.userContentController.addUserScript(WKUserScript(source: "window.atticLanguages = \(languages)", injectionTime: .atDocumentStart, forMainFrameOnly: true))
        if Stage.glass { setup.userContentController.addUserScript(WKUserScript(source: "window.atticBar = true", injectionTime: .atDocumentStart, forMainFrameOnly: true)) }
        let view = WKWebView(frame: .zero, configuration: setup)
        view.scrollView.contentInsetAdjustmentBehavior = .never
        view.scrollView.isScrollEnabled = false
        view.scrollView.bounces = false
        view.isOpaque = false
        view.backgroundColor = UIColor(named: "Paper")
        view.scrollView.backgroundColor = UIColor(named: "Paper")
        view.allowsBackForwardNavigationGestures = true
        view.allowsLinkPreview = false
        view.navigationDelegate = context.coordinator
        view.uiDelegate = context.coordinator
        #if DEBUG
        if UserDefaults.standard.string(forKey: "clock") != nil {
            view.configuration.userContentController.addUserScript(WKUserScript(source: "{ const D = Date, gap = \(Self.now.timeIntervalSince1970 * 1000) - D.now(); window.Date = class extends D { constructor(...a) { a.length ? super(...a) : super(D.now() + gap); } static now() { return D.now() + gap; } }; }", injectionTime: .atDocumentStart, forMainFrameOnly: true))
        }
        if UserDefaults.standard.bool(forKey: "frames") {
            view.configuration.userContentController.addUserScript(WKUserScript(source: "let atticFrames = 0, atticLate = 0, atticAt = performance.now(); (function tick(now) { atticFrames++; atticLate = Math.max(atticLate, now - atticAt); atticAt = now; requestAnimationFrame(tick); })(atticAt); setInterval(() => { webkit.messageHandlers.attic.postMessage({ op: 'log', text: atticFrames / 2 + ' frames a second, longest wait ' + Math.round(atticLate) + ' ms' }); atticFrames = atticLate = 0; }, 2000)", injectionTime: .atDocumentStart, forMainFrameOnly: true))
        }
        view.isInspectable = true
        view.configuration.userContentController.addUserScript(WKUserScript(source: "webkit.messageHandlers.attic.postMessage({ op: 'log', text: 'page started' }); addEventListener('load', () => webkit.messageHandlers.attic.postMessage({ op: 'log', text: 'page loaded, ' + document.body.innerText.slice(0, 60) })); for (const kind of ['error', 'unhandledrejection']) addEventListener(kind, e => webkit.messageHandlers.attic.postMessage({ op: 'log', text: kind + ': ' + (e.message ?? e.reason?.stack ?? e.reason ?? e.target?.src) + ' ' + (e.reason ?? e.error)?.message + ' ' + ((e.reason ?? e.error)?.stack ?? '').slice(0, 400) }), true)", injectionTime: .atDocumentStart, forMainFrameOnly: true))
        #endif
        context.coordinator.view = view
        var start = "\(Self.scheme)://app/app/index.html"
        #if DEBUG
        if let script = UserDefaults.standard.string(forKey: "run") { view.configuration.userContentController.addUserScript(WKUserScript(source: "addEventListener('load', () => setTimeout(() => { \(script) }, 1500))", injectionTime: .atDocumentEnd, forMainFrameOnly: true)) }
        if let screen = UserDefaults.standard.string(forKey: "screen") { start += "#" + screen }        // for tests and pictures
        #endif
        view.load(URLRequest(url: URL(string: start)!))
        let stage = Stage(view), bridge = context.coordinator
        stage.picked = { [weak bridge] at in bridge?.tell(["tab": at]) }
        bridge.stage = stage
        bridge.watch()
        return stage
    }
    func updateUIView(_ view: Stage, context: Context) {}
    func sizeThatFits(_ size: ProposedViewSize, uiView: Stage, context: Context) -> CGSize? { size.replacingUnspecifiedDimensions() }
}
