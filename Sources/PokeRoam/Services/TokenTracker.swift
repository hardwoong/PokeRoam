import Foundation
import SQLite3

struct TokenScanResult {
    let dayKey: String
    let claudeToday: Int64
    let antigravityToday: Int64
    let codexToday: Int64
    let geminiCliToday: Int64
    let openCodeToday: Int64
    let cursorToday: Int64
}

/// Fast, read-only local scanner for today's AI coding token usage:
/// Claude Code, Antigravity, OpenAI Codex CLI, Gemini CLI, OpenCode, and Cursor.
/// Only inspects files modified since start-of-today and caches by (mtime, size),
/// keeping scan time tiny and memory footprint minimal even with GBs of old logs.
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

    private struct ClaudeFile {
        let mtime: TimeInterval
        let size: UInt64
        let dayKey: String
        let requests: [String: Int64]
    }

    private let home: URL
    private let queue = DispatchQueue(label: "com.pokeroam.tokentracker", qos: .utility)
    private var cache: [String: FileCacheEntry] = [:]
    private var claudeFiles: [String: ClaudeFile] = [:]
    private var timer: Timer?

    private static let usageNeedle = Data("\"usage\"".utf8)
    private static let tokenCountNeedle = Data("\"token_count\"".utf8)

    /// Tests pass a folder of their own.
    init(home: URL = FileManager.default.homeDirectoryForCurrentUser) {
        self.home = home
    }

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
                GameStore.shared.applyTokenSnapshot(result)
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
        let codexToday = scanCodexToday(startOfToday: startOfToday, dayKey: dayKey)
        let geminiCliToday = scanGeminiCLIToday(startOfToday: startOfToday, dayKey: dayKey)
        let openCodeToday = scanOpenCodeToday(startOfToday: startOfToday, dayKey: dayKey)
        let cursorToday = scanCursorToday(startOfToday: startOfToday, dayKey: dayKey)

        return TokenScanResult(
            dayKey: dayKey,
            claudeToday: claudeToday,
            antigravityToday: agyToday,
            codexToday: codexToday,
            geminiCliToday: geminiCliToday,
            openCodeToday: openCodeToday,
            cursorToday: cursorToday
        )
    }

    // MARK: - Claude Code JSONL Scanner (Today Only, Raw UTF-8 Byte Slicing)

    private func scanClaudeCodeToday(startOfToday: Date, dayKey: String) -> Int64 {
        let fm = FileManager.default
        let projectsRoot = home
            .appendingPathComponent(".claude/projects", isDirectory: true)
        guard fm.fileExists(atPath: projectsRoot.path) else { return 0 }

        claudeFiles = claudeFiles.filter { $0.value.dayKey == dayKey }
        // A resumed session copies its earlier answers into a new file, so each request counts once over all files
        var requests: [String: Int64] = [:]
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

            let file: ClaudeFile
            if let cached = claudeFiles[path], cached.mtime == mtime, cached.size == size {
                file = cached
            } else {
                file = ClaudeFile(mtime: mtime, size: size, dayKey: dayKey,
                                  requests: parseClaudeJSONLToday(url: fileURL, startOfToday: startOfToday))
                claudeFiles[path] = file
            }
            requests.merge(file.requests, uniquingKeysWith: max)
        }

        return requests.values.reduce(0, +)
    }

    /// Today's tokens by request.
    private func parseClaudeJSONLToday(url: URL, startOfToday: Date) -> [String: Int64] {
        guard let data = try? Data(contentsOf: url, options: .mappedIfSafe), !data.isEmpty else {
            return [:]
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
                            key = "\(url.path)-\(fallbackCounter)"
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

        return perRequest
    }

    // MARK: - Antigravity SQLite + Protobuf Scanner (Today Only)

    private func scanAntigravityToday(startOfToday: Date, dayKey: String) -> Int64 {
        let fm = FileManager.default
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

                let dbTokens = readAntigravityDBTokens(path: path, since: Int64(todayEpoch))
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

    private func readAntigravityDBTokens(path: String, since: Int64) -> Int64 {
        let escaped = path.addingPercentEncoding(withAllowedCharacters: .urlPathAllowed) ?? path
        // First try standard read-only URI (sees live -wal writes); if -shm cannot be opened, fall back to immutable=1
        if let tokens = queryAntigravityURI("file:\(escaped)?mode=ro", since: since) {
            return tokens
        }
        return queryAntigravityURI("file:\(escaped)?mode=ro&immutable=1", since: since) ?? 0
    }

    /// One database holds a whole conversation, which may go on for weeks. An answer has no time of its own,
    /// but it names the steps it wrote, and those have one.
    private func queryAntigravityURI(_ uri: String, since: Int64) -> Int64? {
        var db: OpaquePointer?
        let flags = SQLITE_OPEN_READONLY | SQLITE_OPEN_URI | SQLITE_OPEN_NOMUTEX
        guard sqlite3_open_v2(uri, &db, flags, nil) == SQLITE_OK, let db else {
            if let db { sqlite3_close(db) }
            return nil
        }
        defer { sqlite3_close(db) }
        sqlite3_busy_timeout(db, 500)

        /// Calls `row` with the number and the blob of each row until it returns false.
        func read(_ sql: String, row: (Int64, UnsafeBufferPointer<UInt8>) -> Bool) -> Bool {
            var stmt: OpaquePointer?
            guard sqlite3_prepare_v2(db, sql, -1, &stmt, nil) == SQLITE_OK, let stmt else { return false }
            defer { sqlite3_finalize(stmt) }
            while sqlite3_step(stmt) == SQLITE_ROW {
                guard let ptr = sqlite3_column_blob(stmt, 1) else { continue }
                let bytes = UnsafeBufferPointer(start: ptr.assumingMemoryBound(to: UInt8.self),
                                                count: Int(sqlite3_column_bytes(stmt, 1)))
                if !row(sqlite3_column_int64(stmt, 0), bytes) { break }
            }
            return true
        }

        var firstToday: Int64?
        guard read("SELECT idx, metadata FROM steps ORDER BY idx DESC", row: { index, metadata in
            guard let time = Self.stepTime(metadata) else { return true }
            if time >= since { firstToday = index }
            return time >= since
        }) else { return nil }
        guard let firstToday else { return 0 }

        var sum: Int64 = 0
        guard read("SELECT idx, data FROM gen_metadata ORDER BY idx DESC", row: { _, data in
            guard let step = Self.firstStep(data) else { return true }
            if step >= firstToday { sum += parseGenMetadataUsage(data) }
            return step >= firstToday
        }) else { return nil }
        return sum
    }

    /// steps.metadata: field 1 (created at) -> varint field 1 (seconds since 1970).
    private static func stepTime(_ metadata: UnsafeBufferPointer<UInt8>) -> Int64? {
        var time: Int64?
        iterateProtobuf(metadata) { field, wire, _, created in
            guard field == 1, wire == 2, time == nil, let created else { return }
            iterateProtobuf(created) { field, wire, value, _ in
                if field == 1, wire == 0 { time = Int64(bitPattern: value) }
            }
        }
        return time
    }

    /// gen_metadata.data: field 2 is the packed list of the steps the answer wrote.
    private static func firstStep(_ data: UnsafeBufferPointer<UInt8>) -> Int64? {
        var step: Int64?
        iterateProtobuf(data) { field, wire, value, list in
            guard field == 2, step == nil else { return }
            var index = 0
            if wire == 0 {
                step = Int64(bitPattern: value)
            } else if let list, let first = readVarint(list, index: &index) {
                step = Int64(bitPattern: first)
            }
        }
        return step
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

    // MARK: - OpenAI Codex CLI (~/.codex/sessions/**/*.jsonl)

    private func scanCodexToday(startOfToday: Date, dayKey: String) -> Int64 {
        let fm = FileManager.default
        let root = home.appendingPathComponent(".codex/sessions", isDirectory: true)
        guard fm.fileExists(atPath: root.path) else { return 0 }

        var todaySum: Int64 = 0
        let todayEpoch = startOfToday.timeIntervalSince1970

        guard let enumerator = fm.enumerator(
            at: root,
            includingPropertiesForKeys: [.isRegularFileKey, .contentModificationDateKey, .fileSizeKey],
            options: [.skipsHiddenFiles]
        ) else { return 0 }

        for case let fileURL as URL in enumerator {
            guard fileURL.pathExtension == "jsonl",
                  let values = try? fileURL.resourceValues(forKeys: [.isRegularFileKey, .contentModificationDateKey, .fileSizeKey]),
                  values.isRegularFile == true else { continue }
            let mtime = values.contentModificationDate?.timeIntervalSince1970 ?? 0
            guard mtime >= todayEpoch else { continue }
            let size = UInt64(values.fileSize ?? 0)
            let path = fileURL.path
            if let cached = cache[path], cached.mtime == mtime, cached.size == size, cached.dayKey == dayKey {
                todaySum += cached.todayTokens
                continue
            }
            let parsed = parseCodexJSONLToday(url: fileURL, startOfToday: startOfToday)
            cache[path] = FileCacheEntry(mtime: mtime, size: size, walMtime: 0, walSize: 0, todayTokens: parsed, dayKey: dayKey)
            todaySum += parsed
        }
        return todaySum
    }

    private func parseCodexJSONLToday(url: URL, startOfToday: Date) -> Int64 {
        guard let data = try? Data(contentsOf: url, options: .mappedIfSafe), !data.isEmpty else { return 0 }
        let newline: UInt8 = 0x0A
        let needle = Self.tokenCountNeedle
        var lineStart = data.startIndex
        let end = data.endIndex
        var sum: Int64 = 0
        var prevTotalSeen: Int64 = -1

        while lineStart < end {
            let lineEnd = data[lineStart..<end].firstIndex(of: newline) ?? end
            if lineEnd > lineStart {
                let slice = data[lineStart..<lineEnd]
                if slice.range(of: needle) != nil,
                   let obj = try? JSONSerialization.jsonObject(with: slice) as? [String: Any],
                   let payload = obj["payload"] as? [String: Any],
                   (payload["type"] as? String) == "token_count",
                   let info = payload["info"] as? [String: Any] {
                    let tsOk: Bool = {
                        if let tsStr = obj["timestamp"] as? String, let d = Self.parseISO8601(tsStr) {
                            return d >= startOfToday
                        }
                        return true
                    }()
                    let totalObj = info["total_token_usage"] as? [String: Any]
                    let cumTotal = Self.extractCodexTokens(totalObj)
                    if tsOk {
                        if cumTotal > 0, cumTotal == prevTotalSeen {
                            // Duplicate snapshot emitted without new turn
                        } else if let lastObj = info["last_token_usage"] as? [String: Any] {
                            let turnTok = Self.extractCodexTokens(lastObj)
                            if turnTok > 0 { sum += turnTok }
                        } else if cumTotal > 0 {
                            let delta = prevTotalSeen >= 0 ? max(0, cumTotal - prevTotalSeen) : cumTotal
                            sum += delta
                        }
                    }
                    if cumTotal > 0 { prevTotalSeen = cumTotal }
                }
            }
            lineStart = (lineEnd < end) ? data.index(after: lineEnd) : end
        }
        return sum
    }

    private static func extractCodexTokens(_ dict: [String: Any]?) -> Int64 {
        guard let d = dict else { return 0 }
        if let tot = (d["total_tokens"] as? NSNumber)?.int64Value, tot > 0 { return tot }
        let inp = (d["input_tokens"] as? NSNumber)?.int64Value ?? 0
        let out = (d["output_tokens"] as? NSNumber)?.int64Value ?? 0
        let cached = (d["cached_input_tokens"] as? NSNumber)?.int64Value ?? 0
        return inp + out + cached
    }

    // MARK: - Gemini CLI (~/.gemini/tmp/**/chats/session-*.json)

    private func scanGeminiCLIToday(startOfToday: Date, dayKey: String) -> Int64 {
        let fm = FileManager.default
        let root = home.appendingPathComponent(".gemini/tmp", isDirectory: true)
        guard fm.fileExists(atPath: root.path) else { return 0 }

        var todaySum: Int64 = 0
        let todayEpoch = startOfToday.timeIntervalSince1970

        guard let enumerator = fm.enumerator(
            at: root,
            includingPropertiesForKeys: [.isRegularFileKey, .contentModificationDateKey, .fileSizeKey],
            options: [.skipsHiddenFiles]
        ) else { return 0 }

        for case let fileURL as URL in enumerator {
            guard fileURL.pathExtension == "json",
                  fileURL.lastPathComponent.hasPrefix("session-"),
                  fileURL.deletingLastPathComponent().lastPathComponent == "chats",
                  let values = try? fileURL.resourceValues(forKeys: [.isRegularFileKey, .contentModificationDateKey, .fileSizeKey]),
                  values.isRegularFile == true else { continue }
            let mtime = values.contentModificationDate?.timeIntervalSince1970 ?? 0
            guard mtime >= todayEpoch else { continue }
            let size = UInt64(values.fileSize ?? 0)
            let path = fileURL.path
            if let cached = cache[path], cached.mtime == mtime, cached.size == size, cached.dayKey == dayKey {
                todaySum += cached.todayTokens
                continue
            }
            var parsed: Int64 = 0
            if let data = try? Data(contentsOf: fileURL),
               let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
               let messages = obj["messages"] as? [[String: Any]] {
                for msg in messages {
                    if let tsStr = msg["timestamp"] as? String,
                       let d = Self.parseISO8601(tsStr),
                       d < startOfToday {
                        continue
                    }
                    if let tok = msg["tokens"] as? [String: Any] {
                        let tot = (tok["total"] as? NSNumber)?.int64Value ?? 0
                        if tot > 0 {
                            parsed += tot
                        } else {
                            let inp = (tok["input"] as? NSNumber)?.int64Value ?? 0
                            let out = (tok["output"] as? NSNumber)?.int64Value ?? 0
                            let cached = (tok["cached"] as? NSNumber)?.int64Value ?? 0
                            let thoughts = (tok["thoughts"] as? NSNumber)?.int64Value ?? 0
                            parsed += inp + out + cached + thoughts
                        }
                    }
                }
            }
            cache[path] = FileCacheEntry(mtime: mtime, size: size, walMtime: 0, walSize: 0, todayTokens: parsed, dayKey: dayKey)
            todaySum += parsed
        }
        return todaySum
    }

    // MARK: - OpenCode (~/.local/share/opencode/storage/message/**/*.json)

    private func scanOpenCodeToday(startOfToday: Date, dayKey: String) -> Int64 {
        let fm = FileManager.default
        let root = home.appendingPathComponent(".local/share/opencode/storage/message", isDirectory: true)
        guard fm.fileExists(atPath: root.path) else { return 0 }

        var todaySum: Int64 = 0
        let todayEpoch = startOfToday.timeIntervalSince1970

        guard let enumerator = fm.enumerator(
            at: root,
            includingPropertiesForKeys: [.isRegularFileKey, .contentModificationDateKey, .fileSizeKey],
            options: [.skipsHiddenFiles]
        ) else { return 0 }

        for case let fileURL as URL in enumerator {
            guard fileURL.pathExtension == "json",
                  let values = try? fileURL.resourceValues(forKeys: [.isRegularFileKey, .contentModificationDateKey, .fileSizeKey]),
                  values.isRegularFile == true else { continue }
            let mtime = values.contentModificationDate?.timeIntervalSince1970 ?? 0
            guard mtime >= todayEpoch else { continue }
            let size = UInt64(values.fileSize ?? 0)
            let path = fileURL.path
            if let cached = cache[path], cached.mtime == mtime, cached.size == size, cached.dayKey == dayKey {
                todaySum += cached.todayTokens
                continue
            }
            var parsed: Int64 = 0
            if let data = try? Data(contentsOf: fileURL),
               let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
               let tok = obj["tokens"] as? [String: Any] {
                let tsOk: Bool = {
                    if let t = obj["time"] as? [String: Any], let created = (t["created"] as? NSNumber)?.doubleValue {
                        let sec = created > 1_000_000_000_000 ? created / 1000.0 : created
                        return sec >= todayEpoch
                    }
                    return true
                }()
                if tsOk {
                    let inp = (tok["input"] as? NSNumber)?.int64Value ?? 0
                    let out = (tok["output"] as? NSNumber)?.int64Value ?? 0
                    let reas = (tok["reasoning"] as? NSNumber)?.int64Value ?? 0
                    let cacheObj = tok["cache"] as? [String: Any]
                    let cRead = (cacheObj?["read"] as? NSNumber)?.int64Value ?? 0
                    let cWrite = (cacheObj?["write"] as? NSNumber)?.int64Value ?? 0
                    parsed = inp + out + reas + cRead + cWrite
                }
            }
            cache[path] = FileCacheEntry(mtime: mtime, size: size, walMtime: 0, walSize: 0, todayTokens: parsed, dayKey: dayKey)
            todaySum += parsed
        }
        return todaySum
    }

    // MARK: - Cursor (~/Library/Application Support/Cursor/User/globalStorage/state.vscdb)

    private func scanCursorToday(startOfToday: Date, dayKey: String) -> Int64 {
        let fm = FileManager.default
        let dbURL = home
            .appendingPathComponent("Library/Application Support/Cursor/User/globalStorage/state.vscdb")
        guard fm.fileExists(atPath: dbURL.path),
              let values = try? dbURL.resourceValues(forKeys: [.contentModificationDateKey, .fileSizeKey]) else {
            return 0
        }
        let todayEpoch = startOfToday.timeIntervalSince1970
        let mtime = values.contentModificationDate?.timeIntervalSince1970 ?? 0
        let size = UInt64(values.fileSize ?? 0)
        let walURL = URL(fileURLWithPath: dbURL.path + "-wal")
        let walValues = try? walURL.resourceValues(forKeys: [.contentModificationDateKey, .fileSizeKey])
        let walMtime = walValues?.contentModificationDate?.timeIntervalSince1970 ?? 0
        let walSize = UInt64(walValues?.fileSize ?? 0)
        guard max(mtime, walMtime) >= todayEpoch else { return 0 }

        let path = dbURL.path
        if let cached = cache[path],
           cached.mtime == mtime, cached.size == size,
           cached.walMtime == walMtime, cached.walSize == walSize,
           cached.dayKey == dayKey {
            return cached.todayTokens
        }

        let escaped = path.addingPercentEncoding(withAllowedCharacters: .urlPathAllowed) ?? path
        let tokens = queryCursorURI("file:\(escaped)?mode=ro", startOfToday: startOfToday, todayEpoch: todayEpoch)
            ?? queryCursorURI("file:\(escaped)?mode=ro&immutable=1", startOfToday: startOfToday, todayEpoch: todayEpoch)
            ?? 0
        cache[path] = FileCacheEntry(mtime: mtime, size: size, walMtime: walMtime, walSize: walSize, todayTokens: tokens, dayKey: dayKey)
        return tokens
    }

    private func queryCursorURI(_ uri: String, startOfToday: Date, todayEpoch: TimeInterval) -> Int64? {
        var db: OpaquePointer?
        let flags = SQLITE_OPEN_READONLY | SQLITE_OPEN_URI | SQLITE_OPEN_NOMUTEX
        guard sqlite3_open_v2(uri, &db, flags, nil) == SQLITE_OK, let db else {
            if let db { sqlite3_close(db) }
            return nil
        }
        defer { sqlite3_close(db) }
        sqlite3_busy_timeout(db, 400)

        var stmt: OpaquePointer?
        guard sqlite3_prepare_v2(db, "SELECT value FROM cursorDiskKV WHERE key LIKE 'bubbleId:%'", -1, &stmt, nil) == SQLITE_OK,
              let stmt else {
            return nil
        }
        defer { sqlite3_finalize(stmt) }

        var sum: Int64 = 0
        while sqlite3_step(stmt) == SQLITE_ROW {
            guard let ptr = sqlite3_column_blob(stmt, 0) else { continue }
            let len = Int(sqlite3_column_bytes(stmt, 0))
            guard len > 20, len < 2_000_000 else { continue }
            let data = Data(bytesNoCopy: UnsafeMutableRawPointer(mutating: ptr), count: len, deallocator: .none)
            guard let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else { continue }

            // Verify bubble belongs to today
            var isToday = false
            if let createdStr = obj["createdAt"] as? String, let d = Self.parseISO8601(createdStr) {
                isToday = d >= startOfToday
            } else if let timing = obj["timingInfo"] as? [String: Any],
                      let startMs = (timing["clientStartTime"] as? NSNumber)?.doubleValue {
                let sec = startMs > 1_000_000_000_000 ? startMs / 1000.0 : startMs
                isToday = sec >= todayEpoch
            }
            guard isToday else { continue }

            if let tc = obj["tokenCount"] as? [String: Any] {
                let inp = (tc["inputTokens"] as? NSNumber)?.int64Value ?? 0
                let out = (tc["outputTokens"] as? NSNumber)?.int64Value ?? 0
                if inp + out > 0 {
                    sum += inp + out
                    continue
                }
            }
            if let text = obj["text"] as? String, !text.isEmpty {
                sum += Int64(max(1, text.utf8.count / 4))
            }
        }
        return sum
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
