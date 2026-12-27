// Connects Google Drive in the browser. My Attic can only see files it made itself. No password ever passes through the app.
import AuthenticationServices
import CryptoKit

@MainActor final class Google: NSObject, ASWebAuthenticationPresentationContextProviding {
    /// Empty when somebody builds the app without a Google client; then the guided setup in Terminal is used.
    static let client = (Bundle.main.object(forInfoDictionaryKey: "GoogleClient") as? String).flatMap { $0.hasSuffix(".apps.googleusercontent.com") && !$0.hasPrefix("missing") ? $0 : nil }
    private var session: ASWebAuthenticationSession?

    /// Returns what the engine needs to finish the sign-in, as one line of JSON; nil when the window was closed.
    func signIn() async throws -> String? {
        guard let client = Self.client else { return nil }
        let scheme = client.split(separator: ".").reversed().joined(separator: "."), redirect = "\(scheme):/signed-in"
        let state = Self.random(), verifier = Self.random()
        let challenge = Data(SHA256.hash(data: Data(verifier.utf8))).base64url
        var page = URLComponents(string: "https://accounts.google.com/o/oauth2/v2/auth")!
        page.queryItems = ["client_id": client, "redirect_uri": redirect, "response_type": "code", "scope": "openid email https://www.googleapis.com/auth/drive.file",
                           "state": state, "code_challenge": challenge, "code_challenge_method": "S256", "prompt": "consent select_account", "hl": Words.current].map { URLQueryItem(name: $0, value: $1) }
        let back: URL
        do {
            back = try await withCheckedThrowingContinuation { done in
                let session = ASWebAuthenticationSession(url: page.url!, callbackURLScheme: scheme) { url, error in
                    if let url { done.resume(returning: url) } else { done.resume(throwing: error ?? CancellationError()) }
                }
                session.presentationContextProvider = self
                self.session = session
                session.start()
            }
        } catch let error as ASWebAuthenticationSessionError where error.code == .canceledLogin { return nil }
        let facts = Dictionary((URLComponents(url: back, resolvingAgainstBaseURL: false)?.queryItems ?? []).map { ($0.name, $0.value ?? "") }, uniquingKeysWith: { first, _ in first })
        guard facts["state"] == state, let code = facts["code"] else { return nil }
        return String(decoding: try JSONSerialization.data(withJSONObject: ["client": client, "code": code, "verifier": verifier, "redirect": redirect]), as: UTF8.self)
    }
    func presentationAnchor(for session: ASWebAuthenticationSession) -> ASPresentationAnchor { NSApp.keyWindow ?? NSApp.windows.first ?? ASPresentationAnchor() }
    private static func random() -> String { Data((0..<48).map { _ in UInt8.random(in: 0...255) }).base64url }
}
private extension Data {
    var base64url: String { base64EncodedString().replacingOccurrences(of: "+", with: "-").replacingOccurrences(of: "/", with: "_").replacingOccurrences(of: "=", with: "") }
}
