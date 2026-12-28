// The chats on this iPhone: the database the Mac app prepared, opened with the iPhone's own SQLite.
import Compression
import Foundation
import SQLite3

final class Archive: @unchecked Sendable {
    static let shared = Archive()
    /// Kept out of iCloud backups, and unreadable while the iPhone is locked.
    static let folder: URL = {
        var place = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0].appending(path: "archive")
        try? FileManager.default.createDirectory(at: place, withIntermediateDirectories: true, attributes: [.protectionKey: FileProtectionType.completeUnlessOpen])
        var facts = URLResourceValues(); facts.isExcludedFromBackup = true
        try? place.setResourceValues(facts)
        return place
    }()
    private static let file = folder.appending(path: "chats.db")
    private let queue = DispatchQueue(label: "chats", qos: .userInitiated)
    private var db: OpaquePointer?

    private func work<T>(_ job: @escaping () throws -> T) async throws -> T {
        try await withCheckedThrowingContinuation { done in queue.async { done.resume(with: Result { try job() }) } }
    }
    /// Opens the chats and says which backup they are from, or 0 when there are none yet.
    func open() async throws -> Int { try await work { self.reopen() } }
    private func reopen() -> Int {
        sqlite3_close(db)
        db = nil
        guard FileManager.default.fileExists(atPath: Self.file.path), sqlite3_open_v2(Self.file.path, &db, SQLITE_OPEN_READONLY, nil) == SQLITE_OK else { return 0 }
        sqlite3_exec(db, "PRAGMA cache_size = -16000; PRAGMA mmap_size = 268435456", nil, nil, nil)
        return Self.edition(db)
    }
    private static func edition(_ db: OpaquePointer?) -> Int {
        var row: OpaquePointer?
        defer { sqlite3_finalize(row) }
        guard sqlite3_prepare_v2(db, "SELECT value FROM meta WHERE key = 'rev'", -1, &row, nil) == SQLITE_OK, sqlite3_step(row) == SQLITE_ROW else { return 0 }
        return Int(sqlite3_column_int(row, 0))
    }

    /// The rows as JSON text, which is the quickest way across to the screens.
    func query(_ sql: String, _ values: [Any]) async throws -> String {
        try await work {
            var row: OpaquePointer?
            defer { sqlite3_finalize(row) }
            guard sqlite3_prepare_v2(self.db, sql, -1, &row, nil) == SQLITE_OK else { throw Problem(0, String(cString: sqlite3_errmsg(self.db))) }
            let copy = unsafeBitCast(-1, to: sqlite3_destructor_type.self)
            for (at, value) in values.enumerated() {
                let place = Int32(at + 1)
                if value is NSNull { sqlite3_bind_null(row, place) } else if let text = value as? String { sqlite3_bind_text(row, place, text, -1, copy) }
                else if let number = value as? NSNumber {
                    if number.doubleValue == number.doubleValue.rounded(), abs(number.doubleValue) < 9e15 { sqlite3_bind_int64(row, place, number.int64Value) } else { sqlite3_bind_double(row, place, number.doubleValue) }
                }
            }
            let names = (0..<sqlite3_column_count(row)).map { "\"\(String(cString: sqlite3_column_name(row, $0)))\":" }
            var out: [UInt8] = [91], first = true, state = sqlite3_step(row)
            while state == SQLITE_ROW {
                if !first { out.append(44) }
                first = false
                out.append(123)
                for (column, name) in names.enumerated() {
                    if column > 0 { out.append(44) }
                    out.append(contentsOf: name.utf8)
                    let at = Int32(column)
                    switch sqlite3_column_type(row, at) {
                    case SQLITE_INTEGER: out.append(contentsOf: String(sqlite3_column_int64(row, at)).utf8)
                    case SQLITE_FLOAT: let n = sqlite3_column_double(row, at); out.append(contentsOf: (n.isFinite ? "\(n)" : "null").utf8)
                    case SQLITE_TEXT: Self.quote(UnsafeBufferPointer(start: sqlite3_column_text(row, at), count: Int(sqlite3_column_bytes(row, at))), &out)
                    default: out.append(contentsOf: "null".utf8)
                    }
                }
                out.append(125)
                state = sqlite3_step(row)
            }
            guard state == SQLITE_DONE else { throw Problem(0, String(cString: sqlite3_errmsg(self.db))) }
            out.append(93)
            return String(decoding: out, as: UTF8.self)
        }
    }
    private static func quote(_ text: UnsafeBufferPointer<UInt8>, _ out: inout [UInt8]) {
        out.append(34)
        for letter in text {
            switch letter {
            case 34: out.append(contentsOf: [92, 34])
            case 92: out.append(contentsOf: [92, 92])
            case 10: out.append(contentsOf: [92, 110])
            case 13: out.append(contentsOf: [92, 114])
            case 9: out.append(contentsOf: [92, 116])
            case 0..<32: out.append(contentsOf: String(format: "\\u%04x", letter).utf8)
            default: out.append(letter)
            }
        }
        out.append(34)
    }

    /// Unpacks a newer set of chats and puts it in place only when it is whole.
    func install(_ packed: URL, asIfToday now: Date? = nil) async throws -> Int {
        try await work {
            let fresh = Self.folder.appending(path: "chats.new")
            try? FileManager.default.removeItem(at: fresh)
            try Self.unpack(packed, to: fresh)
            if let now { Self.move(fresh, to: now) }
            var check: OpaquePointer?
            let edition = sqlite3_open_v2(fresh.path, &check, SQLITE_OPEN_READONLY, nil) == SQLITE_OK ? Self.edition(check) : 0
            sqlite3_close(check)
            guard edition > 0 else { try? FileManager.default.removeItem(at: fresh); throw Problem(0, "The chats did not arrive complete. Please try again.") }
            sqlite3_close(self.db)
            self.db = nil
            _ = try FileManager.default.replaceItemAt(Self.file, withItemAt: fresh)
            return self.reopen()
        }
    }
    /// The sample chats were made once; this moves them so the newest message is a few minutes old.
    private static func move(_ file: URL, to now: Date) {
        var db: OpaquePointer?
        defer { sqlite3_close(db) }
        guard sqlite3_open_v2(file.path, &db, SQLITE_OPEN_READWRITE, nil) == SQLITE_OK else { return }
        sqlite3_exec(db, "CREATE TEMP TABLE gap AS SELECT \(now.timeIntervalSince1970 - 360) - max(last_ts) AS s FROM chats; UPDATE messages SET ts = ts + (SELECT s FROM gap); UPDATE chats SET last_ts = last_ts + (SELECT s FROM gap), first_ts = first_ts + (SELECT s FROM gap);", nil, nil, nil)
    }
    private static func unpack(_ packed: URL, to target: URL) throws {
        let source = try FileHandle(forReadingFrom: packed)
        defer { try? source.close() }
        guard let head = try source.read(upToCount: 10), head.count == 10, head[0] == 0x1f, head[1] == 0x8b else { throw Problem(0, "The chats did not arrive complete. Please try again.") }
        if head[3] & 4 != 0, let size = try source.read(upToCount: 2) { _ = try source.read(upToCount: Int(size[0]) | Int(size[1]) << 8) }
        for flag in [UInt8(8), 16] where head[3] & flag != 0 { while let letter = try source.read(upToCount: 1), letter[0] != 0 {} }
        if head[3] & 2 != 0 { _ = try source.read(upToCount: 2) }
        FileManager.default.createFile(atPath: target.path, contents: nil, attributes: [.protectionKey: FileProtectionType.completeUnlessOpen])
        let out = try FileHandle(forWritingTo: target)
        defer { try? out.close() }
        let filter = try OutputFilter(.decompress, using: .zlib) { if let data = $0 { try out.write(contentsOf: data) } }
        while let piece = try source.read(upToCount: 1 << 20), !piece.isEmpty { try filter.write(piece) }
        try filter.finalize()
    }
    /// Removes the chats, previews and opened media from this iPhone. Nothing in Google Drive changes.
    func wipe() async {
        _ = try? await work {
            sqlite3_close(self.db)
            self.db = nil
            for place in [Self.file, Files.packs, Files.cache] { try? FileManager.default.removeItem(at: place) }
        }
    }
    static func size(of folder: URL) -> Int {
        let all = FileManager.default.enumerator(at: folder, includingPropertiesForKeys: [.totalFileAllocatedSizeKey])
        return (all?.compactMap { try? ($0 as? URL)?.resourceValues(forKeys: [.totalFileAllocatedSizeKey]).totalFileAllocatedSize } ?? []).reduce(0, +)
    }
}
