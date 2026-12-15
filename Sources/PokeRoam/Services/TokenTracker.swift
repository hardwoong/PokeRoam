import Foundation
import SQLite3

struct TokenScanResult {
    let dayKey: String
    let claudeToday: Int64
    let antigravityToday: Int64
}

/// Fast, read-only local scanner for today's Claude Code (~/.claude/projects/**/*.jsonl)
/// and Antigravity (~/.gemini/antigravity*/conversations/*.db) token usage.
/// Only inspects files modified since start-of-today and caches by (mtime, size),
/// keeping scan time under ~50ms and memory footprint tiny even with GBs of old logs.
final class TokenTracker {
    static let shared = TokenTracker()

    private struct FileCacheEntry {
        let mtime: TimeInterval
        let size: UInt64
        let walMtime: TimeInterval
        let walSize: UInt64
        let todayTokens: Int64
        let dayKey: String
    }

    private let queue = DispatchQueue(label: "com.pokeroam.tokentracker", qos: .utility)
    private var cache: [String: FileCacheEntry] = [:]
    private var timer: Timer?

    private static let usageNeedle = Data("\"usage\"".utf8)

    private init() {}

    func startPolling(interval: TimeInterval = 25.0) {
        stopPolling()
        scanNow()
        timer = Timer.scheduledTimer(withTimeInterval: interval, repeats: true) { [weak self] _ in
            self?.scanNow()
        }
    }

    func stopPolling() {
        timer?.invalidate()
        timer = nil
    }

    func scanNow() {
        queue.async { [weak self] in
            guard let self else { return }
            let result = self.performScan()
            Task { @MainActor in
                GameStore.shared.applyTokenSnapshot(
                    dayKey: result.dayKey,
                    claudeToday: result.claudeToday,
                    antigravityToday: result.antigravityToday
                )
            }
        }
    }

    func scanSyncForSelfTest() -> TokenScanResult {
        performScan()
    }

    private func performScan() -> TokenScanResult {
        let now = Date()
        let startOfToday = Calendar.current.startOfDay(for: now)
        let dayKey = Self.dayKeyFormatter.string(from: now)

        let claudeToday = scanClaudeCodeToday(startOfToday: startOfToday, dayKey: dayKey)
        let agyToday = scanAntigravityToday(startOfToday: startOfToday, dayKey: dayKey)

        return TokenScanResult(
            dayKey: dayKey,
            claudeToday: claudeToday,
            antigravityToday: agyToday
        )
    }

    // MARK: - Claude Code JSONL Scanner (Today Only, Raw UTF-8 Byte Slicing)

    private func scanClaudeCodeToday(startOfToday: Date, dayKey: String) -> Int64 {
        let fm = FileManager.default
        let projectsRoot = fm.homeDirectoryForCurrentUser
            .appendingPathComponent(".claude/projects", isDirectory: true)
        guard fm.fileExists(atPath: projectsRoot.path) else { return 0 }

        var todaySum: Int64 = 0
        let todayEpoch = startOfToday.timeIntervalSince1970

        guard let enumerator = fm.enumerator(
            at: projectsRoot,
            includingPropertiesForKeys: [.isRegularFileKey, .contentModificationDateKey, .fileSizeKey],
            options: [.skipsHiddenFiles]
        ) else {
            return 0
        }

        for case let fileURL as URL in enumerator {
            guard fileURL.pathExtension == "jsonl" else { continue }
            guard let values = try? fileURL.resourceValues(
                forKeys: [.isRegularFileKey, .contentModificationDateKey, .fileSizeKey]
            ), values.isRegularFile == true else { continue }

            let mtime = values.contentModificationDate?.timeIntervalSince1970 ?? 0
            // Skip files not touched today — avoids reading GBs of historical logs
            guard mtime >= todayEpoch else { continue }

            let size = UInt64(values.fileSize ?? 0)
            let path = fileURL.path

            if let cached = cache[path],
               cached.mtime == mtime,
               cached.size == size,
               cached.dayKey == dayKey {
                todaySum += cached.todayTokens
                continue
            }

            let parsed = parseClaudeJSONLToday(url: fileURL, startOfToday: startOfToday)
            cache[path] = FileCacheEntry(
                mtime: mtime,
                size: size,
                walMtime: 0,
                walSize: 0,
                todayTokens: parsed,
                dayKey: dayKey
            )
            todaySum += parsed
        }

        return todaySum
    }

    private func parseClaudeJSONLToday(url: URL, startOfToday: Date) -> Int64 {
        guard let data = try? Data(contentsOf: url, options: .mappedIfSafe), !data.isEmpty else {
            return 0
        }

        var perRequest: [String: Int64] = [:]
        var fallbackCounter = 0
        let newline: UInt8 = 0x0A
        let needle = Self.usageNeedle

        var lineStart = data.startIndex
        let end = data.endIndex

        while lineStart < end {
            let lineEnd = data[lineStart..<end].firstIndex(of: newline) ?? end
            if lineEnd > lineStart {
                let slice = data[lineStart..<lineEnd]
                // Fast byte check before touching JSONSerialization
                if slice.range(of: needle) != nil,
                   let obj = try? JSONSerialization.jsonObject(with: slice) as? [String: Any],
                   let tsStr = obj["timestamp"] as? String,
                   let date = Self.parseISO8601(tsStr),
                   date >= startOfToday,
                   let message = obj["message"] as? [String: Any],
                   let usage = message["usage"] as? [String: Any] {

                    let inputTok = (usage["input_tokens"] as? NSNumber)?.int64Value ?? 0
                    let outputTok = (usage["output_tokens"] as? NSNumber)?.int64Value ?? 0
                    let cacheCreate = (usage["cache_creation_input_tokens"] as? NSNumber)?.int64Value ?? 0
                    let cacheRead = (usage["cache_read_input_tokens"] as? NSNumber)?.int64Value ?? 0
                    let sum = inputTok + outputTok + cacheCreate + cacheRead

                    if sum > 0 {
                        let key: String
                        if let reqId = obj["requestId"] as? String, !reqId.isEmpty {
                            key = reqId
                        } else if let msgId = message["id"] as? String, !msgId.isEmpty {
                            key = msgId
                        } else if let uuid = obj["uuid"] as? String, !uuid.isEmpty {
                            key = uuid
                        } else {
                            fallbackCounter += 1
                            key = "line-\(fallbackCounter)"
                        }
                        if let existing = perRequest[key] {
                            if sum > existing { perRequest[key] = sum }
                        } else {
                            perRequest[key] = sum
                        }
                    }
                }
            }
            lineStart = (lineEnd < end) ? data.index(after: lineEnd) : end
        }

        return perRequest.values.reduce(0, +)
    }

    // MARK: - Antigravity SQLite + Protobuf Scanner (Today Only)

    private func scanAntigravityToday(startOfToday: Date, dayKey: String) -> Int64 {
        let fm = FileManager.default
        let home = fm.homeDirectoryForCurrentUser
        let roots = [
            home.appendingPathComponent(".gemini/antigravity/conversations", isDirectory: true),
            home.appendingPathComponent(".gemini/antigravity-cli/conversations", isDirectory: true),
            home.appendingPathComponent(".gemini/antigravity-ide/conversations", isDirectory: true)
        ]

        var todaySum: Int64 = 0
        let todayEpoch = startOfToday.timeIntervalSince1970

        for dir in roots {
            guard let files = try? fm.contentsOfDirectory(
                at: dir,
                includingPropertiesForKeys: [.isRegularFileKey, .contentModificationDateKey, .fileSizeKey],
                options: [.skipsHiddenFiles]
            ) else { continue }

            for fileURL in files where fileURL.pathExtension == "db" {
                guard let values = try? fileURL.resourceValues(
                    forKeys: [.isRegularFileKey, .contentModificationDateKey, .fileSizeKey]
                ), values.isRegularFile == true else { continue }

                let mtime = values.contentModificationDate?.timeIntervalSince1970 ?? 0
                let size = UInt64(values.fileSize ?? 0)

                let walURL = URL(fileURLWithPath: fileURL.path + "-wal")
                let walValues = try? walURL.resourceValues(forKeys: [.contentModificationDateKey, .fileSizeKey])
                let walMtime = walValues?.contentModificationDate?.timeIntervalSince1970 ?? 0
                let walSize = UInt64(walValues?.fileSize ?? 0)

                guard max(mtime, walMtime) >= todayEpoch else { continue }

                let path = fileURL.path
                if let cached = cache[path],
                   cached.mtime == mtime,
                   cached.size == size,
                   cached.walMtime == walMtime,
                   cached.walSize == walSize,
                   cached.dayKey == dayKey {
                    todaySum += cached.todayTokens
                    continue
                }

                let dbTokens = readAntigravityDBTokens(path: path)
                cache[path] = FileCacheEntry(
                    mtime: mtime,
                    size: size,
                    walMtime: walMtime,
                    walSize: walSize,
                    todayTokens: dbTokens,
                    dayKey: dayKey
                )
                todaySum += dbTokens
            }
        }

        return todaySum
    }

    private func readAntigravityDBTokens(path: String) -> Int64 {
        let escaped = path.addingPercentEncoding(withAllowedCharacters: .urlPathAllowed) ?? path
        // First try standard read-only URI (sees live -wal writes); if -shm cannot be opened, fall back to immutable=1
        if let tokens = queryAntigravityURI("file:\(escaped)?mode=ro") {
            return tokens
        }
        return queryAntigravityURI("file:\(escaped)?mode=ro&immutable=1") ?? 0
    }

    private func queryAntigravityURI(_ uri: String) -> Int64? {
        var db: OpaquePointer?
        let flags = SQLITE_OPEN_READONLY | SQLITE_OPEN_URI | SQLITE_OPEN_NOMUTEX
        guard sqlite3_open_v2(uri, &db, flags, nil) == SQLITE_OK, let db else {
            if let db { sqlite3_close(db) }
            return nil
        }
        defer { sqlite3_close(db) }
        sqlite3_busy_timeout(db, 500)

        var stmt: OpaquePointer?
        guard sqlite3_prepare_v2(db, "SELECT data FROM gen_metadata", -1, &stmt, nil) == SQLITE_OK,
              let stmt else {
            return nil
        }
        defer { sqlite3_finalize(stmt) }

        var sum: Int64 = 0
        while sqlite3_step(stmt) == SQLITE_ROW {
            guard let ptr = sqlite3_column_blob(stmt, 0) else { continue }
            let byteCount = Int(sqlite3_column_bytes(stmt, 0))
            guard byteCount > 0 else { continue }
            let buffer = UnsafeBufferPointer(
                start: ptr.assumingMemoryBound(to: UInt8.self),
                count: byteCount
            )
            sum += parseGenMetadataUsage(buffer)
        }
        return sum
    }

    /// Parses Antigravity gen_metadata protobuf blob:
    /// top-level field 1 (message) -> field 4 (usage message) -> varint fields 2 (input), 3 (output), 5 (cache_read).
    private func parseGenMetadataUsage(_ buf: UnsafeBufferPointer<UInt8>) -> Int64 {
        var total: Int64 = 0
        Self.iterateProtobuf(buf) { f1, w1, _, slice1 in
            guard f1 == 1, w1 == 2, let slice1 else { return }
            Self.iterateProtobuf(slice1) { f2, w2, _, slice2 in
                guard f2 == 4, w2 == 2, let slice2 else { return }
                Self.iterateProtobuf(slice2) { f3, w3, val3, _ in
                    if w3 == 0, (f3 == 2 || f3 == 3 || f3 == 5) {
                        total += Int64(bitPattern: val3)
                    }
                }
            }
        }
        return total
    }

    private static func iterateProtobuf(
        _ buf: UnsafeBufferPointer<UInt8>,
        handler: (_ field: UInt64, _ wire: UInt64, _ varint: UInt64, _ bytes: UnsafeBufferPointer<UInt8>?) -> Void
    ) {
        var i = 0
        let n = buf.count
        while i < n {
            guard let tag = readVarint(buf, index: &i) else { break }
            let field = tag >> 3
            let wire = tag & 7
            switch wire {
            case 0:
                guard let val = readVarint(buf, index: &i) else { return }
                handler(field, wire, val, nil)
            case 1:
                guard i + 8 <= n else { return }
                i += 8
            case 2:
                guard let lenU64 = readVarint(buf, index: &i) else { return }
                let len = Int(lenU64)
                guard len >= 0, i + len <= n else { return }
                let sub = UnsafeBufferPointer(start: buf.baseAddress?.advanced(by: i), count: len)
                i += len
                handler(field, wire, 0, sub)
            case 5:
                guard i + 4 <= n else { return }
                i += 4
            default:
                return
            }
        }
    }

    private static func readVarint(_ buf: UnsafeBufferPointer<UInt8>, index: inout Int) -> UInt64? {
        var result: UInt64 = 0
        var shift: UInt64 = 0
        while index < buf.count {
            let b = buf[index]
            index += 1
            result |= UInt64(b & 0x7F) << shift
            if (b & 0x80) == 0 {
                return result
            }
            shift += 7
            if shift >= 64 { return nil }
        }
        return nil
    }

    // MARK: - Date Helpers

    private static let dayKeyFormatter: DateFormatter = {
        let df = DateFormatter()
        df.dateFormat = "yyyy-MM-dd"
        df.locale = Locale(identifier: "en_US_POSIX")
        return df
    }()

    private static let isoFractional: ISO8601DateFormatter = {
        let f = ISO8601DateFormatter()
        f.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        return f
    }()

    private static let isoStandard: ISO8601DateFormatter = {
        let f = ISO8601DateFormatter()
        f.formatOptions = [.withInternetDateTime]
        return f
    }()

    private static func parseISO8601(_ str: String) -> Date? {
        isoFractional.date(from: str) ?? isoStandard.date(from: str)
    }
}
