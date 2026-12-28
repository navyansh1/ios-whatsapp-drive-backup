// Google Drive, reached directly from this iPhone. The app may only see files made by My Attic, and the key stays in the Keychain.
import AuthenticationServices
import CryptoKit
import Foundation
import Security

actor Drive {
    static let shared = Drive()
    enum Part { case started, data(Data) }
    private static let client = Bundle.main.object(forInfoDictionaryKey: "GoogleClient") as! String       // public by design; there is no secret
    private static let back = client.split(separator: ".").reversed().joined(separator: ".") + ":/signed-in"
    private static let scopes = "openid email https://www.googleapis.com/auth/drive.file"
    private var pass: (token: String, until: Date)?
    private var asking: Task<String, Error>?

    nonisolated var connected: Bool { Key.read() != nil }

    // --- signing in ------------------------------------------------------------------------------
    @MainActor static func signIn(_ anchor: ASWebAuthenticationPresentationContextProviding) async throws {
        func random() -> String { Data((0..<48).map { _ in UInt8.random(in: 0...255) }).web }
        let verifier = random(), state = random()
        var link = URLComponents(string: "https://accounts.google.com/o/oauth2/v2/auth")!
        link.queryItems = ["client_id": client, "redirect_uri": back, "response_type": "code", "scope": scopes, "state": state, "prompt": "consent select_account",
                           "code_challenge": Data(SHA256.hash(data: Data(verifier.utf8))).web, "code_challenge_method": "S256"].map { URLQueryItem(name: $0, value: $1) }
        let answer: URL = try await withCheckedThrowingContinuation { done in
            let session = ASWebAuthenticationSession(url: link.url!, callback: .customScheme(back.components(separatedBy: ":")[0])) { url, error in
                if let url { done.resume(returning: url) } else { done.resume(throwing: error ?? Problem(0, "Sign-in was closed.")) }
            }
            session.presentationContextProvider = anchor
            session.start()
        }
        let facts = Dictionary(uniqueKeysWithValues: (URLComponents(url: answer, resolvingAgainstBaseURL: false)?.queryItems ?? []).map { ($0.name, $0.value ?? "") })
        guard facts["state"] == state, let code = facts["code"] else { throw Problem(0, "Google did not finish the sign-in. Please try again.") }
        let reply = try await form("https://oauth2.googleapis.com/token", ["client_id": client, "code": code, "code_verifier": verifier, "grant_type": "authorization_code", "redirect_uri": back])
        guard (reply["scope"] as? String ?? "").contains("drive.file") else { throw Problem(0, "Please tick the Google Drive box, so My Attic can open its own files.") }
        guard let lasting = reply["refresh_token"] as? String else { throw Problem(0, "Google did not finish the sign-in. Please try again.") }
        Key.save(lasting)
        await shared.start(with: reply)
    }
    private func start(with reply: [String: Any]) { pass = (reply["access_token"] as? String ?? "", Date().addingTimeInterval((reply["expires_in"] as? Double ?? 3600) - 300)) }

    /// Ends the app's access at Google and forgets the key.
    func disconnect() async {
        if let key = Key.read() { _ = try? await Self.form("https://oauth2.googleapis.com/revoke", ["token": key]) }
        Key.save(nil)
        pass = nil
    }

    func token(fresh: Bool = false) async throws -> String {
        if !fresh, let pass, pass.until > Date() { return pass.token }
        if let asking { return try await asking.value }
        let job = Task { () throws -> String in
            guard let key = Key.read() else { throw Problem(401, "Please sign in.") }
            let reply = try await Self.form("https://oauth2.googleapis.com/token", ["client_id": Self.client, "refresh_token": key, "grant_type": "refresh_token"])
            start(with: reply)
            return pass!.token
        }
        asking = job
        defer { asking = nil }
        do { return try await job.value } catch let problem as Problem where problem.status == 400 {
            Key.save(nil)
            throw Problem(401, "You were signed out of Google Drive. Please sign in again.")
        }
    }
    private static func form(_ address: String, _ fields: [String: String]) async throws -> [String: Any] {
        var request = URLRequest(url: URL(string: address)!)
        request.httpMethod = "POST"
        request.setValue("application/x-www-form-urlencoded", forHTTPHeaderField: "Content-Type")
        var letters = CharacterSet.alphanumerics; letters.insert(charactersIn: "-._~")
        request.httpBody = Data(fields.map { "\($0)=\($1.addingPercentEncoding(withAllowedCharacters: letters)!)" }.joined(separator: "&").utf8)
        let (data, response) = try await URLSession.shared.data(for: request)
        let status = (response as? HTTPURLResponse)?.statusCode ?? 0
        guard status == 200 else { throw Problem(status, "Google could not be reached.") }
        return (try? JSONSerialization.jsonObject(with: data)) as? [String: Any] ?? [:]
    }

    // --- files -----------------------------------------------------------------------------------
    private func ask(_ address: String, _ range: ClosedRange<Int>? = nil, fresh: Bool = false) async throws -> URLRequest {
        var request = URLRequest(url: URL(string: "https://www.googleapis.com/drive/v3/files" + address)!)
        request.setValue("Bearer \(try await token(fresh: fresh))", forHTTPHeaderField: "Authorization")
        if let range { request.setValue("bytes=\(range.lowerBound)-\(range.upperBound)", forHTTPHeaderField: "Range") }
        return request
    }
    private func data(_ address: String) async throws -> Data {
        for fresh in [false, true] {
            let (data, response) = try await URLSession.shared.data(for: try await ask(address, fresh: fresh)), status = (response as? HTTPURLResponse)?.statusCode ?? 0
            if status == 200 { return data }
            if status != 401 { throw Problem(status, "Google Drive could not be reached.") }
        }
        throw Problem(401, "You were signed out of Google Drive. Please sign in again.")
    }
    /// The newest list of what the Mac app has put in this person's Drive.
    func index() async throws -> Data {
        let query = "?q=" + "name = 'index.json' and trashed = false".addingPercentEncoding(withAllowedCharacters: .alphanumerics)! + "&orderBy=modifiedTime%20desc&pageSize=1&fields=files(id)"
        let found = (try? JSONSerialization.jsonObject(with: try await data(query))) as? [String: Any], files = found?["files"] as? [[String: Any]]
        guard let id = files?.first?["id"] as? String else { throw Problem(404, "There is no backup in this Google Drive yet. Make one with the free My Attic app for Mac, then come back.") }
        return try await data("/\(id)?alt=media")
    }
    func download(_ id: String, progress: (@Sendable (Double) -> Void)? = nil) async throws -> URL {
        for fresh in [false, true] {
            let watcher = progress.map(Watcher.init), (file, response) = try await URLSession.shared.download(for: try await ask("/\(id)?alt=media", fresh: fresh), delegate: watcher)
            let status = (response as? HTTPURLResponse)?.statusCode ?? 0
            if status == 200 {
                let safe = FileManager.default.temporaryDirectory.appending(path: UUID().uuidString)
                try FileManager.default.moveItem(at: file, to: safe)
                return safe
            }
            if status != 401 { throw Problem(status, "This file could not be loaded. Check your connection.") }
        }
        throw Problem(401, "You were signed out of Google Drive. Please sign in again.")
    }
    func pieces(_ id: String, _ range: ClosedRange<Int>?) async throws -> AsyncThrowingStream<Part, Error> {
        #if DEBUG
        if let slow = Self.slow(id, range) { return slow }
        #endif
        let request = try await ask("/\(id)?alt=media", range)
        return AsyncThrowingStream { flow in
            let job = URLSession.shared.dataTask(with: request), pipe = Pipe(flow)
            job.delegate = pipe
            flow.onTermination = { _ in job.cancel() }
            job.resume()
        }
    }
    #if DEBUG
    /// For tests: "slow-<file>" is one of the sample videos, sent the way Drive sends it on a weak connection.
    private static func slow(_ id: String, _ range: ClosedRange<Int>?) -> AsyncThrowingStream<Part, Error>? {
        guard id.hasPrefix("slow-"), let all = try? Data(contentsOf: Updates.own.appending(path: "sample/media/" + id.dropFirst(5))) else { return nil }
        let speed = max(20, UserDefaults.standard.integer(forKey: "speed"))      // kilobytes a second
        NSLog("SCREENS drive asked for %@", range.map { "\($0.lowerBound)-\($0.upperBound)" } ?? "all")
        return AsyncThrowingStream { flow in
            let job = Task {
                try? await Task.sleep(for: .milliseconds(900))
                flow.yield(.started)
                var at = range?.lowerBound ?? 0
                let end = min(range?.upperBound ?? all.count - 1, all.count - 1)
                while at <= end, !Task.isCancelled {
                    let next = min(end + 1, at + 16_000)
                    flow.yield(.data(all.subdata(in: at..<next)))
                    at = next
                    try? await Task.sleep(for: .milliseconds(16_000 / speed))
                }
                flow.finish()
            }
            flow.onTermination = { _ in job.cancel() }
        }
    }
    #endif
    private final class Pipe: NSObject, URLSessionDataDelegate {
        let flow: AsyncThrowingStream<Part, Error>.Continuation
        init(_ flow: AsyncThrowingStream<Part, Error>.Continuation) { self.flow = flow }
        func urlSession(_ session: URLSession, dataTask: URLSessionDataTask, didReceive response: URLResponse, completionHandler: @escaping (URLSession.ResponseDisposition) -> Void) {
            let status = (response as? HTTPURLResponse)?.statusCode ?? 0
            guard (200...206).contains(status) else { flow.finish(throwing: Problem(status, "Not loaded")); return completionHandler(.cancel) }
            flow.yield(.started)
            completionHandler(.allow)
        }
        func urlSession(_ session: URLSession, dataTask: URLSessionDataTask, didReceive data: Data) { flow.yield(.data(data)) }
        func urlSession(_ session: URLSession, task: URLSessionTask, didCompleteWithError error: Error?) { if let error { flow.finish(throwing: error) } else { flow.finish() } }
    }
    private final class Watcher: NSObject, URLSessionTaskDelegate, @unchecked Sendable {
        let tell: @Sendable (Double) -> Void
        private var watching: NSKeyValueObservation?
        init(_ tell: @escaping @Sendable (Double) -> Void) { self.tell = tell }
        func urlSession(_ session: URLSession, didCreateTask task: URLSessionTask) { watching = task.progress.observe(\.fractionCompleted) { [tell] now, _ in tell(now.fractionCompleted) } }
    }
}

/// The lasting Google key, in the Keychain of this iPhone only.
enum Key {
    private static let place: [CFString: Any] = [kSecClass: kSecClassGenericPassword, kSecAttrService: "Google Drive", kSecAttrAccount: "my-attic"]
    static func read() -> String? {
        var found: CFTypeRef?
        guard SecItemCopyMatching(place.merging([kSecReturnData: true]) { $1 } as CFDictionary, &found) == errSecSuccess, let data = found as? Data else { return nil }
        return String(decoding: data, as: UTF8.self)
    }
    static func save(_ value: String?) {
        SecItemDelete(place as CFDictionary)
        guard let value else { return }
        SecItemAdd(place.merging([kSecValueData: Data(value.utf8), kSecAttrAccessible: kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly]) { $1 } as CFDictionary, nil)
    }
}
extension Data {
    var web: String { base64EncodedString().replacingOccurrences(of: "+", with: "-").replacingOccurrences(of: "/", with: "_").replacingOccurrences(of: "=", with: "") }
}
