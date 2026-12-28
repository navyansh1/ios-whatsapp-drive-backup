// Answers every address the screens ask for: files inside the app, the sample chats, and media from the user's own Google Drive.
//   /app/…                              a file inside the app
//   /app/m/<Drive file>/<size>/<type>   a photo, video or document, kept on the iPhone after the first time when it is small
//   /app/pack/<Drive file>/<size>       many small previews in one file, always kept
import Foundation
import UniformTypeIdentifiers
import WebKit

@MainActor final class Files: NSObject, WKURLSchemeHandler {
    static let shared = Files()
    nonisolated static let keep = 12_000_000, keepClip = 1_500_000, limit = 400_000_000
    /// The screens in use: the ones the app came with, or a newer edition of them. The sample chats always come with the app.
    nonisolated(unsafe) static var web = Updates.choose()
    nonisolated static func place(_ path: String) -> URL { (path.hasPrefix("sample/") ? Updates.own : web).appending(path: path) }
    nonisolated static let cache = FileManager.default.urls(for: .cachesDirectory, in: .userDomainMask)[0].appending(path: "media")
    nonisolated static let packs = Archive.folder.appending(path: "previews")
    private var running: [ObjectIdentifier: Task<Void, Never>] = [:]
    private var loading: [String: Task<URL, Error>] = [:]
    private var arriving: [String: Arriving] = [:]

    private var begun: Set<ObjectIdentifier> = []

    func webView(_ webView: WKWebView, stop task: any WKURLSchemeTask) { running.removeValue(forKey: ObjectIdentifier(task))?.cancel() }
    func webView(_ webView: WKWebView, start task: any WKURLSchemeTask) {
        running[ObjectIdentifier(task)] = Task {
            do { try await answer(task) } catch { if !Task.isCancelled { fail(task, error) } }
            running.removeValue(forKey: ObjectIdentifier(task))
            begun.remove(ObjectIdentifier(task))
        }
    }

    private func answer(_ task: any WKURLSchemeTask) async throws {
        let url = task.request.url!, parts = url.path(percentEncoded: true).split(separator: "/").map(String.init)
        let range = task.request.value(forHTTPHeaderField: "Range")
        if parts.count >= 5, parts[1] == "m" {
            let id = parts[2], size = Int(parts[3]) ?? 0, type = parts[4].removingPercentEncoding ?? "application/octet-stream"
            let clip = type.hasPrefix("video/") || type.hasPrefix("audio/"), kept = Self.cache.appending(path: id)
            if FileManager.default.fileExists(atPath: kept.path) || size <= (clip ? Self.keepClip : Self.keep) {
                try await send(task, try await fetched(id, into: Self.cache), type, range)
            } else { try await stream(task, id, size, type, range) }
        } else if parts.count >= 3, parts[1] == "pack" {
            try await send(task, try await fetched(parts[2], into: Self.packs), "application/octet-stream", range)
        } else {
            let path = parts.dropFirst().joined(separator: "/").removingPercentEncoding ?? "", file = Self.place(path.isEmpty ? "index.html" : path)
            guard [Self.web, Updates.own].contains(where: { file.standardizedFileURL.path.hasPrefix($0.standardizedFileURL.path + "/") }), FileManager.default.fileExists(atPath: file.path) else { throw Problem(404, "Not found") }
            try await send(task, file, Self.type(of: file.pathExtension), range)
        }
    }
    static func type(of ending: String) -> String {
        switch ending.lowercased() {
        case "js", "mjs": "text/javascript"
        case "webmanifest": "application/json"
        case "opus": "audio/ogg"
        default: UTType(filenameExtension: ending)?.preferredMIMEType ?? "application/octet-stream"
        }
    }

    /// The whole file on this iPhone, fetched once even when several places ask for it at the same moment.
    func fetched(_ id: String, into folder: URL, progress: (@Sendable (Double) -> Void)? = nil) async throws -> URL {
        let file = folder.appending(path: id)
        if FileManager.default.fileExists(atPath: file.path) {
            try? FileManager.default.setAttributes([.modificationDate: Date()], ofItemAtPath: file.path)
            return file
        }
        if let job = loading[id], progress == nil { return try await job.value }
        let job = Task {
            let temporary = try await Drive.shared.download(id, progress: progress)
            try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
            if !FileManager.default.fileExists(atPath: file.path) { try FileManager.default.moveItem(at: temporary, to: file) }
            if folder == Self.cache { Self.trim() }
            return file
        }
        loading[id] = job
        defer { loading[id] = nil }
        return try await job.value
    }
    /// Lets go of what was opened longest ago once the kept media passes the limit.
    nonisolated static func trim() {
        let keys: [URLResourceKey] = [.fileSizeKey, .contentModificationDateKey]
        var all = ((try? FileManager.default.contentsOfDirectory(at: cache, includingPropertiesForKeys: keys)) ?? []).compactMap { url -> (URL, Int, Date)? in
            guard let v = try? url.resourceValues(forKeys: Set(keys)) else { return nil }
            return (url, v.fileSize ?? 0, v.contentModificationDate ?? .distantPast)
        }.sorted { $0.2 > $1.2 }
        var total = all.reduce(0) { $0 + $1.1 }
        while total > limit, let oldest = all.popLast() { try? FileManager.default.removeItem(at: oldest.0); total -= oldest.1 }
    }

    // --- sending ---------------------------------------------------------------------------------
    private func parse(_ range: String?, _ size: Int) -> ClosedRange<Int>? {
        guard let range, range.hasPrefix("bytes="), size > 0 else { return nil }
        let ends = range.dropFirst(6).split(separator: "-", omittingEmptySubsequences: false)
        guard ends.count == 2 else { return nil }
        if ends[0].isEmpty { guard let n = Int(ends[1]) else { return nil }; return max(0, size - n)...(size - 1) }
        guard let from = Int(ends[0]), from < size else { return nil }
        return from...min(Int(ends[1]) ?? size - 1, size - 1)
    }
    private func begin(_ task: any WKURLSchemeTask, _ type: String, _ size: Int, _ range: ClosedRange<Int>?) {
        var headers = ["Content-Type": type, "Accept-Ranges": "bytes", "Content-Length": String(range?.count ?? size), "Cache-Control": "no-cache"]
        if let range { headers["Content-Range"] = "bytes \(range.lowerBound)-\(range.upperBound)/\(size)" }
        begun.insert(ObjectIdentifier(task))
        task.didReceive(HTTPURLResponse(url: task.request.url!, statusCode: range == nil ? 200 : 206, httpVersion: "HTTP/1.1", headerFields: headers)!)
    }
    private func send(_ task: any WKURLSchemeTask, _ file: URL, _ type: String, _ asked: String?) async throws {
        let handle = try FileHandle(forReadingFrom: file)
        defer { try? handle.close() }
        let size = Int(try handle.seekToEnd()), range = parse(asked, size)
        try handle.seek(toOffset: UInt64(range?.lowerBound ?? 0))
        try Task.checkCancellation()
        begin(task, type, size, range)
        var left = range?.count ?? size
        while left > 0, let piece = try handle.read(upToCount: min(left, 1 << 19)), !piece.isEmpty {
            try Task.checkCancellation()
            task.didReceive(piece)
            left -= piece.count
            await Task.yield()
        }
        try Task.checkCancellation()
        task.didFinish()
    }
    /// Large videos play while they arrive. A player asks for the same video in many pieces, and a new request to Drive takes about a second.
    /// So one download fills a file from the start, and every piece is answered from that file as it grows. Only a jump far ahead is asked separately.
    private func stream(_ task: any WKURLSchemeTask, _ id: String, _ size: Int, _ type: String, _ asked: String?) async throws {
        let range = parse(asked, size)
        var together = size <= Self.whole
        #if DEBUG
        if UserDefaults.standard.bool(forKey: "direct") { together = false }        // to compare both ways
        #endif
        guard together else { return try await direct(task, id, size, type, range) }
        let clip = arriving[id] ?? Arriving(id, size)
        arriving[id] = clip
        await clip.enter()
        defer { Task { if await clip.leave() { arriving[id] = nil } } }
        var at = range?.lowerBound ?? 0
        let end = range?.upperBound ?? size - 1
        guard at <= (await clip.have) + Self.near else { return try await direct(task, id, size, type, range) }
        while at <= end {
            let piece = try await clip.read(from: at, upTo: min(end, at + (1 << 19) - 1))
            try Task.checkCancellation()
            if at == range?.lowerBound ?? 0 { begin(task, type, size, range) }
            task.didReceive(piece)
            at += piece.count
        }
        task.didFinish()
    }
    nonisolated static let whole = 200_000_000, near = 700_000
    private func direct(_ task: any WKURLSchemeTask, _ id: String, _ size: Int, _ type: String, _ range: ClosedRange<Int>?) async throws {
        for try await part in try await Drive.shared.pieces(id, range) {
            try Task.checkCancellation()
            switch part {
            case .started: begin(task, type, size, range)
            case .data(let data): task.didReceive(data)
            }
        }
        try Task.checkCancellation()
        task.didFinish()
    }
    private func fail(_ task: any WKURLSchemeTask, _ error: Error) {
        // Once the answer has begun it cannot be replaced by another one, only ended.
        if begun.contains(ObjectIdentifier(task)) { return task.didFailWithError(error) }
        let status = (error as? Problem).map(\.status) ?? 503
        task.didReceive(HTTPURLResponse(url: task.request.url!, statusCode: status == 0 ? 503 : status, httpVersion: "HTTP/1.1", headerFields: ["Content-Length": "0"])!)
        task.didFinish()
    }
}

/// One video on its way from Drive to this iPhone. It carries on after a lost connection, and is kept once it is complete.
actor Arriving {
    private let id: String, size: Int, file: URL, pen: FileHandle?, eye: FileHandle?
    private(set) var have = 0
    private var failed: Error?, job: Task<Void, Never>?, waiting: [CheckedContinuation<Void, Never>] = [], users = 0, kept = false

    init(_ id: String, _ size: Int) {
        self.id = id; self.size = size
        file = FileManager.default.temporaryDirectory.appending(path: "arriving-" + UUID().uuidString)
        FileManager.default.createFile(atPath: file.path, contents: nil)
        pen = try? FileHandle(forWritingTo: file)
        eye = try? FileHandle(forReadingFrom: file)
    }
    func enter() {
        users += 1
        if job == nil { failed = nil; job = Task { await fill() } }
    }
    /// The player lets go and asks again all the time, so the download only ends when nobody has come back for a while. True when it is over.
    func leave() async -> Bool {
        users -= 1
        guard users == 0 else { return false }
        if !kept { try? await Task.sleep(for: .seconds(12)) }
        guard users == 0 else { return false }
        job?.cancel()
        wake()
        try? pen?.close(); try? eye?.close()
        if !kept { try? FileManager.default.removeItem(at: file) }
        return true
    }
    /// Waits until the first of these bytes is here, and gives as many of them as there are.
    func read(from: Int, upTo end: Int) async throws -> Data {
        while have <= from {
            try Task.checkCancellation()
            if let failed { throw failed }
            await withCheckedContinuation { waiting.append($0) }
        }
        try Task.checkCancellation()
        try eye?.seek(toOffset: UInt64(from))
        guard let piece = try eye?.read(upToCount: min(have, end + 1) - from), !piece.isEmpty else { throw Problem(503, "Not loaded") }
        return piece
    }
    private func wake() { let all = waiting; waiting = []; all.forEach { $0.resume() } }
    private func fill() async {
        var tries = 0
        while have < size, !Task.isCancelled {
            let before = have
            do {
                for try await part in try await Drive.shared.pieces(id, have...(size - 1)) {
                    guard !Task.isCancelled else { return }
                    if case .data(let data) = part { try pen?.write(contentsOf: data); have += data.count; wake() }
                }
                if have < size { throw Problem(503, "Not loaded") }
            } catch {
                tries = have > before ? 1 : tries + 1
                if tries > 5 || [403, 404].contains((error as? Problem)?.status ?? 0) { failed = error; job = nil; return wake() }
                if (error as? Problem)?.status == 401 { _ = try? await Drive.shared.token(fresh: true) }
                try? await Task.sleep(for: .milliseconds(400 << tries))
            }
        }
        guard have >= size, !Task.isCancelled else { return }
        try? pen?.synchronize()
        try? FileManager.default.createDirectory(at: Files.cache, withIntermediateDirectories: true)
        let place = Files.cache.appending(path: id)
        if FileManager.default.fileExists(atPath: place.path) || (try? FileManager.default.moveItem(at: file, to: place)) != nil { kept = true; Files.trim() }      // open readers stay valid
    }
}

struct Problem: LocalizedError {
    let status: Int, errorDescription: String?
    init(_ status: Int, _ text: String) { self.status = status; errorDescription = text }
}
