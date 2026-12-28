// Small fixes to the app's own screens between two versions in the App Store.
//
// The screens are web files that live inside the app. When it has been open for a moment, the app asks our website whether there is a newer
// edition of them, and shows it at the next start. Nothing about the person or the chats is sent, and native code is never replaced.
//   - An edition only counts when its list of files is signed with a key that exists on the maker's Mac alone.
//   - Every file has to match the fingerprint in that signed list.
//   - An edition that does not start is dropped at once, and the app goes back to the screens it came with.
import CryptoKit
import Foundation

struct Edition: Codable { let number: Int, shell: Int, files: [String: String] }        // each file and its SHA-256

enum Updates {
    /// What the screens may expect from the native side. Raise it whenever Bridge.swift changes, so old and new never meet.
    static let shell = 1
    private static let maker = "stTr3sCD69had6cV2u7T3cuxd3cPd7C/x93UBVHIeg4="
    private static let most = 30_000_000
    static let own = Bundle.main.bundleURL.appending(path: "web")
    static let folder = URL.applicationSupportDirectory.appending(path: "screens")
    private static var memory: UserDefaults { .standard }
    private static var place: URL {
        #if DEBUG
        if let test = UserDefaults.standard.string(forKey: "updates").flatMap(URL.init(string:)) { return test }
        #endif
        return URL(string: "https://myattic.navygeeks.in/screens/")!
    }

    static func number(in web: URL) -> Int {
        guard let data = try? Data(contentsOf: web.appending(path: "edition.json")), let facts = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else { return 0 }
        return facts["number"] as? Int ?? 0
    }

    /// Asked once at the start: which screens to show.
    static func choose() -> URL {
        let number = memory.integer(forKey: "screens"), place = folder.appending(path: String(number))
        guard number > 0 else { return own }
        guard number > self.number(in: own), memory.integer(forKey: "screens-shell") == shell, self.number(in: place) == number, FileManager.default.fileExists(atPath: place.appending(path: "index.html").path) else { forget(); return own }
        let tries = memory.integer(forKey: "screens-tries")
        if tries >= 2 { drop(number); return own }
        memory.set(tries + 1, forKey: "screens-tries")
        return place
    }
    /// The screens said they are up.
    static func work() { memory.set(0, forKey: "screens-tries") }
    /// They never did, so this edition is not tried again.
    static func drop(_ number: Int) { memory.set(number, forKey: "screens-bad"); forget() }
    private static func forget() {
        for key in ["screens", "screens-shell", "screens-tries"] { memory.removeObject(forKey: key) }
        try? FileManager.default.removeItem(at: folder)
    }

    /// Gets a newer edition ready for the next start. Returns its number, or nil when there is nothing new.
    @discardableResult static func look(now web: URL) async throws -> Int? {
        let settings = URLSessionConfiguration.ephemeral
        settings.httpCookieStorage = nil; settings.allowsConstrainedNetworkAccess = false; settings.timeoutIntervalForRequest = 20
        let line = URLSession(configuration: settings)
        defer { line.finishTasksAndInvalidate() }
        func get(_ path: String, _ limit: Int) async throws -> Data {
            let (data, answer) = try await line.data(from: place.appending(path: path))
            if let answer = answer as? HTTPURLResponse, answer.statusCode != 200 { throw Problem(answer.statusCode, "Not there") }
            guard data.count <= limit else { throw Problem(0, "Too large") }
            return data
        }
        struct Letter: Codable { let edition: Data, signature: Data }
        let letter = try JSONDecoder().decode(Letter.self, from: try await get("current.json", 400_000))
        let key = try Curve25519.Signing.PublicKey(rawRepresentation: Data(base64Encoded: maker) ?? Data())
        guard key.isValidSignature(letter.signature, for: letter.edition) else { throw Problem(0, "Not signed by the maker") }
        let edition = try JSONDecoder().decode(Edition.self, from: letter.edition)
        guard edition.shell == shell, edition.number > max(number(in: own), number(in: web), memory.integer(forKey: "screens")), edition.number != memory.integer(forKey: "screens-bad"), edition.files["index.html"] != nil, edition.files["edition.json"] != nil else { return nil }

        let files = FileManager.default, draft = folder.appending(path: "draft"), done = folder.appending(path: String(edition.number))
        try? files.removeItem(at: draft); try? files.removeItem(at: done)
        try files.createDirectory(at: draft, withIntermediateDirectories: true)
        var hidden = URLResourceValues(); hidden.isExcludedFromBackup = true
        var top = folder; try? top.setResourceValues(hidden)
        var size = 0
        for (path, print) in edition.files {
            guard safe(path), print.count == 64, print.allSatisfy(\.isHexDigit) else { throw Problem(0, "Unexpected file") }
            let here = web.appending(path: path), to = draft.appending(path: path)
            let data: Data
            if let same = try? Data(contentsOf: here), fingerprint(same) == print { data = same } else { data = try await get("files/" + print, most) }        // most files stay as they are
            size += data.count
            guard fingerprint(data) == print, size <= most else { throw Problem(0, "A file does not match") }
            try files.createDirectory(at: to.deletingLastPathComponent(), withIntermediateDirectories: true)
            try data.write(to: to)
        }
        guard number(in: draft) == edition.number else { throw Problem(0, "Wrong number") }
        try files.moveItem(at: draft, to: done)
        memory.set(edition.number, forKey: "screens"); memory.set(shell, forKey: "screens-shell"); memory.set(0, forKey: "screens-tries")
        // Older editions go, except the one that is on screen right now.
        for old in (try? files.contentsOfDirectory(at: folder, includingPropertiesForKeys: nil)) ?? [] where ![done.lastPathComponent, web.lastPathComponent].contains(old.lastPathComponent) { try? files.removeItem(at: old) }
        return edition.number
    }
    static func safe(_ path: String) -> Bool {
        !path.isEmpty && !path.hasPrefix("sample/") && path.allSatisfy { $0.isASCII && ($0.isLetter || $0.isNumber || "._-/".contains($0)) }
            && path.split(separator: "/", omittingEmptySubsequences: false).allSatisfy { !$0.isEmpty && !$0.hasPrefix(".") }
    }
    static func fingerprint(_ data: Data) -> String { SHA256.hash(data: data).map { String(format: "%02x", $0) }.joined() }
}
