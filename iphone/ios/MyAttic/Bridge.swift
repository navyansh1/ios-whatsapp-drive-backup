// What the screens can ask the iPhone to do. Each request has a name and gets one answer.
import AuthenticationServices
import QuickLook
import UIKit
import WebKit

@MainActor final class Bridge: NSObject, WKScriptMessageHandlerWithReply, WKNavigationDelegate, WKUIDelegate, ASWebAuthenticationPresentationContextProviding, QLPreviewControllerDataSource {
    weak var view: WKWebView?
    weak var stage: Stage?
    private var previewed: URL?
    private var sharing: Task<Void, Never>?
    private var awake = false, looked = false

    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) async -> (Any?, String?) {
        guard message.frameInfo.isMainFrame, let ask = message.body as? [String: Any], let name = ask["op"] as? String else { return (nil, "Unknown request") }
        #if DEBUG
        let began = Date(), trace = UserDefaults.standard.bool(forKey: "trace") && !["log", "query"].contains(name)
        if trace { NSLog("SCREENS %@ …", name) }
        defer { if trace { NSLog("SCREENS %@ took %.2f s, showing %@", name, -began.timeIntervalSinceNow, String(describing: top.map { type(of: $0) })) } }
        #endif
        do { return (try await answer(name, ask), nil) } catch let error as ASWebAuthenticationSessionError where error.code == .canceledLogin { return (nil, "cancelled") }
        catch let error as URLError where [.notConnectedToInternet, .networkConnectionLost, .timedOut].contains(error.code) { return (nil, "You seem to be offline.") }
        catch { return (nil, error.localizedDescription) }
    }

    private func answer(_ name: String, _ ask: [String: Any]) async throws -> Any? {
        let text = { (key: String) in ask[key] as? String ?? "" }
        switch name {
        // chats
        case "open": return try await Archive.shared.open()
        case "query": return try await Archive.shared.query(text("sql"), ask["bind"] as? [Any] ?? [])
        case "index": return String(decoding: try await Drive.shared.index(), as: UTF8.self)
        case "install":
            let packed: URL
            if ask["sample"] as? Bool == true { packed = Files.place("sample/" + text("file")) } else {
                packed = try await Drive.shared.download(text("id"), progress: { part in Task { @MainActor in self.tell(["progress": part]) } })
            }
            let sample = ask["sample"] as? Bool == true
            let edition = try await Archive.shared.install(packed, asIfToday: sample ? Screens.now : nil)
            if !sample { try? FileManager.default.removeItem(at: packed) }
            return edition
        // Google
        case "connected": return Drive.shared.connected
        case "signin": try await Drive.signIn(self); return true
        case "signout":
            await Drive.shared.disconnect()
            await Archive.shared.wipe()
            UserDefaults.standard.set(false, forKey: "lock")
            return true
        // the iPhone
        case "share": try await share(ask); return true
        case "sendlink":
            guard let url = URL(string: text("url")), url.scheme == "https" else { return false }
            let sheet = UIActivityViewController(activityItems: [url], applicationActivities: nil)
            sheet.popoverPresentationController?.sourceView = view
            top?.present(sheet, animated: true)
            return true
        case "stop": sharing?.cancel(); return true
        case "preview":
            previewed = try await copy(ask)
            let look = QLPreviewController()
            look.dataSource = self
            top?.present(look, animated: true)
            return true
        case "copy": UIPasteboard.general.string = text("text"); return true
        case "openurl":
            guard let url = URL(string: text("url")), ["https", "http", "mailto"].contains(url.scheme) else { return false }
            return await UIApplication.shared.open(url)
        case "usage": return await Task.detached { Archive.size(of: Archive.folder) + Archive.size(of: Files.cache) }.value
        case "icon":
            let wanted = text("name") == "pool" ? nil : text("name")
            if UIApplication.shared.alternateIconName != wanted { try await UIApplication.shared.setAlternateIconName(wanted) }
            return true
        case "facts":
            return ["lock": Lock.shared.isOn, "icon": UIApplication.shared.alternateIconName ?? "pool", "version": Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? ""]
        case "lock": return await Lock.shared.set(ask["on"] as? Bool ?? false)
        #if DEBUG
        case "log": NSLog("SCREENS %@", text("text")); return true
        #endif
        case "bar":
            stage?.set(names: ask["names"] as? [String] ?? [], at: ask["at"] as? Int ?? 0, shown: ask["shown"] as? Bool ?? false, accent: UIColor(hex: text("accent")))
            return true
        case "language":
            // The iPhone's own messages in this app follow the language picked in Settings.
            if text("code").isEmpty { UserDefaults.standard.removeObject(forKey: "AppleLanguages") } else { UserDefaults.standard.set([text("code")], forKey: "AppleLanguages") }
            return true
        case "look":
            UserDefaults.standard.set(text("theme"), forKey: "theme")          // for the unlock page, which is not one of the screens
            view?.window?.overrideUserInterfaceStyle = text("mode") == "dark" ? .dark : text("mode") == "light" ? .light : .unspecified
            return true
        case "ready":
            awake = true
            Updates.work()
            if !looked { looked = true; Task { try? await Task.sleep(for: .seconds(4)); _ = try? await Updates.look(now: Files.web) } }
            return true
        case "touch": UISelectionFeedbackGenerator().selectionChanged(); return true
        default: throw Problem(0, "Unknown request")
        }
    }
    /// Newer screens that do not come up are dropped, and the ones that came with the app take over.
    func watch() {
        guard Files.web != Updates.own else { return }
        Task {
            try? await Task.sleep(for: .seconds(12))
            guard !awake, UIApplication.shared.applicationState == .active else { return }
            Updates.drop(Updates.number(in: Files.web))
            Files.web = Updates.own
            view?.reload()
        }
    }
    /// Sends news to the screens, such as how far a download is.
    func tell(_ news: [String: Any]) {
        guard let data = try? JSONSerialization.data(withJSONObject: news) else { return }
        view?.evaluateJavaScript("window.atticNews?.(\(String(decoding: data, as: UTF8.self)))")
    }

    // --- sharing ---------------------------------------------------------------------------------
    private var top: UIViewController? {
        var now = view?.window?.rootViewController
        while let next = now?.presentedViewController { now = next }
        return now
    }
    /// The file under its real name, fetched first when it is not on this iPhone yet.
    private func copy(_ ask: [String: Any]) async throws -> URL {
        let from: URL
        if let id = ask["drive"] as? String {
            from = try await Files.shared.fetched(id, into: Files.cache, progress: { part in Task { @MainActor in self.tell(["share": part]) } })
        } else if let data = (ask["data"] as? String).flatMap({ Data(base64Encoded: $0) }) {
            from = FileManager.default.temporaryDirectory.appending(path: UUID().uuidString)
            try data.write(to: from)
        } else {
            from = Files.place(ask["path"] as? String ?? "")
            guard [Files.web, Updates.own].contains(where: { from.standardizedFileURL.path.hasPrefix($0.standardizedFileURL.path + "/") }) else { throw Problem(404, "Not found") }
        }
        try Task.checkCancellation()
        let place = FileManager.default.temporaryDirectory.appending(path: "shared"), name = (ask["name"] as? String ?? "File").replacingOccurrences(of: "/", with: " ")
        try? FileManager.default.removeItem(at: place)
        try FileManager.default.createDirectory(at: place, withIntermediateDirectories: true)
        let to = place.appending(path: name)
        try FileManager.default.copyItem(at: from, to: to)
        return to
    }
    private func share(_ ask: [String: Any]) async throws {
        let job = Task { try await copy(ask) }
        sharing = Task { await withTaskCancellationHandler { _ = try? await job.value } onCancel: { job.cancel() } }
        let file = try await job.value
        let sheet = UIActivityViewController(activityItems: [file], applicationActivities: nil)
        sheet.popoverPresentationController?.sourceView = view
        top?.present(sheet, animated: true)
    }
    func numberOfPreviewItems(in controller: QLPreviewController) -> Int { previewed == nil ? 0 : 1 }
    func previewController(_ controller: QLPreviewController, previewItemAt index: Int) -> any QLPreviewItem { previewed! as NSURL }
    func presentationAnchor(for session: ASWebAuthenticationSession) -> ASPresentationAnchor { view?.window ?? ASPresentationAnchor() }

    /// The screens start over, so the bar waits until they ask for it again.
    func webView(_ webView: WKWebView, didCommit navigation: WKNavigation!) { stage?.show(false) }

    // --- links -----------------------------------------------------------------------------------
    /// Only the app's own files are shown here. Links from chats open in the browser.
    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction) async -> WKNavigationActionPolicy {
        guard let url = action.request.url else { return .cancel }
        if [Screens.scheme, "about", "blob"].contains(url.scheme ?? "") { return .allow }
        if action.navigationType == .linkActivated, ["https", "http", "mailto", "tel"].contains(url.scheme ?? "") { await UIApplication.shared.open(url) }
        return .cancel
    }
    func webView(_ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration, for action: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
        if let url = action.request.url, ["https", "http", "mailto"].contains(url.scheme ?? "") { UIApplication.shared.open(url) }
        return nil
    }
    func webView(_ webView: WKWebView, runJavaScriptConfirmPanelWithMessage message: String, initiatedByFrame frame: WKFrameInfo) async -> Bool {
        await withCheckedContinuation { done in
            let box = UIAlertController(title: nil, message: message, preferredStyle: .alert)
            box.addAction(UIAlertAction(title: String(localized: "Cancel"), style: .cancel) { _ in done.resume(returning: false) })
            box.addAction(UIAlertAction(title: String(localized: "Continue"), style: .destructive) { _ in done.resume(returning: true) })
            if let top { top.present(box, animated: true) } else { done.resume(returning: false) }
        }
    }
    /// iOS may close the screens to save memory while the app is in the background.
    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) { webView.reload() }
}
