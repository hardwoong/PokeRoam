import Foundation

/// Publicly shareable, privacy-safe summary of a trainer's roaming party & Pokédex progress.
/// Identical JSON schema across macOS and Windows (`pokeroam_profile.json`).
struct FriendRoamingPet: Codable, Equatable, Hashable {
    let speciesId: Int
    let level: Int
    let gender: PokemonGender
    let isShiny: Bool
    let activeFormId: String?

    init(
        speciesId: Int,
        level: Int,
        gender: PokemonGender = .genderless,
        isShiny: Bool = false,
        activeFormId: String? = nil
    ) {
        self.speciesId = speciesId
        self.level = level
        self.gender = gender
        self.isShiny = isShiny
        self.activeFormId = activeFormId
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        speciesId = try c.decode(Int.self, forKey: .speciesId)
        level = try c.decodeIfPresent(Int.self, forKey: .level) ?? 1
        gender = try c.decodeIfPresent(PokemonGender.self, forKey: .gender) ?? .genderless
        isShiny = try c.decodeIfPresent(Bool.self, forKey: .isShiny) ?? false
        activeFormId = try c.decodeIfPresent(String.self, forKey: .activeFormId)
    }
}

struct FriendProfile: Codable, Equatable {
    var version: Int = 1
    var nickname: String
    var platform: String
    var updatedAt: Double
    var discoveredCount: Int
    var shinyCount: Int
    var totalOwned: Int
    var roaming: [FriendRoamingPet]
    var todayTokens: Int64? = nil
    var totalTokens: Int64? = nil
    /// Everything owned besides `roaming`, written by `FriendBoxCode`. Missing if the friend does not show it.
    var box: String? = nil
    /// The friend's app is new enough to answer a trade offer.
    var canTrade: Bool? = nil

    /// The server keeps no more than this in `roaming`. The rest of a larger party goes into `box`.
    static let maxRoaming = 12

    var boxPets: [FriendRoamingPet] { box.map(FriendBoxCode.decode) ?? [] }
    var hiddenCount: Int { max(0, totalOwned - roaming.count - boxPets.count) }

    static func hiddenNote(_ count: Int, isShared: Bool) -> String {
        isShared
            ? L("목록이 길어서 \(count)마리는 빠졌어요.", "The list is too long, so \(count) are left out.")
            : L("나머지 \(count)마리는 친구가 새 버전에서 '모두 보여주기'를 켜면 보여요.",
                "You can see the other \(count) once your friend turns on \"Show All\" in the new version.")
    }
}

/// Many Pokémon in little text, as the server takes 6 KB per profile: species, gender (m, f, n), "s" if shiny, level,
/// and "~" with the form, like "25m12,6fs50~mega_0001". windows/pokeroam/friend_sync.py reads and writes the same.
enum FriendBoxCode {
    static let maxLength = 4_000
    private static let genders: [Character: PokemonGender] = ["m": .male, "f": .female, "n": .genderless]

    static func encode(_ pets: [FriendRoamingPet]) -> String {
        var text = ""
        for pet in pets {
            let gender = genders.first { $0.value == pet.gender }?.key ?? "n"
            let form = pet.activeFormId.map { "~\($0)" } ?? ""
            let entry = "\(text.isEmpty ? "" : ",")\(pet.speciesId)\(gender)\(pet.isShiny ? "s" : "")\(pet.level)\(form)"
            guard text.utf8.count + entry.utf8.count <= maxLength else { break }
            text += entry
        }
        return text
    }

    /// Skips what it cannot read. The text comes from other people's computers.
    static func decode(_ text: String) -> [FriendRoamingPet] {
        text.prefix(maxLength).split(separator: ",").compactMap { entry in
            let parts = entry.split(separator: "~", maxSplits: 1)
            guard let head = parts.first, let mark = head.firstIndex(where: { genders[$0] != nil }),
                  let speciesId = Int(head[..<mark]), PokemonCatalog.shared.species(id: speciesId) != nil else { return nil }
            var rest = head[head.index(after: mark)...]
            let isShiny = rest.first == "s"
            if isShiny { rest.removeFirst() }
            guard let level = Int(rest), (1...100).contains(level) else { return nil }
            return FriendRoamingPet(
                speciesId: speciesId, level: level, gender: genders[head[mark]] ?? .genderless,
                isShiny: isShiny, activeFormId: parts.count > 1 ? String(parts[1]) : nil
            )
        }
    }
}

/// A code this save no longer uses, with the secret needed to empty its profile.
struct AbandonedProfile: Codable, Equatable {
    let code: String
    let secret: String
}

struct FriendShareConfig: Codable, Equatable {
    var nickname: String = "트레이너"
    var friendCode: String = FriendSyncService.generateFriendCode()
    var deviceSecret: String = FriendSyncService.generateDeviceSecret()
    var gistId: String? = nil
    var shareUrl: String? = nil
    /// Off until the user presses the start button on the Friends tab.
    var sharingEnabled: Bool = false {
        didSet { autoPublish = sharingEnabled }
    }
    /// What versions before 2.0 read, where it was on without asking. Kept equal so they stay quiet too.
    private(set) var autoPublish: Bool = false
    var shareTokens: Bool = false
    /// Whether friends see everything I own. Nil until it was asked: sharing from 2.1.0 or older covered the roaming party only.
    var shareBox: Bool? = nil
    /// Set while the server may hold my profile, and removed once it has been cleared.
    var lastPublishedAt: Double? = nil
    var cloudSaveGistId: String? = nil
    var lastCloudSyncAt: Double? = nil
    /// Profiles that may still be on the server under earlier codes. Each stays here until it has been emptied.
    var abandonedProfiles: [AbandonedProfile] = []

    init() {}

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        nickname = try c.decodeIfPresent(String.self, forKey: .nickname) ?? "트레이너"
        let rawCode = try c.decodeIfPresent(String.self, forKey: .friendCode) ?? ""
        friendCode = rawCode.count == 6 ? rawCode : FriendSyncService.generateFriendCode()
        let rawSecret = try c.decodeIfPresent(String.self, forKey: .deviceSecret) ?? ""
        deviceSecret = rawSecret.count >= 16 ? rawSecret : FriendSyncService.generateDeviceSecret()
        gistId = try c.decodeIfPresent(String.self, forKey: .gistId)
        shareUrl = try c.decodeIfPresent(String.self, forKey: .shareUrl)
        // An old autoPublish value says nothing about consent, so it is ignored.
        sharingEnabled = try c.decodeIfPresent(Bool.self, forKey: .sharingEnabled) ?? false
        autoPublish = sharingEnabled
        shareTokens = try c.decodeIfPresent(Bool.self, forKey: .shareTokens) ?? false
        shareBox = try c.decodeIfPresent(Bool.self, forKey: .shareBox)
        lastPublishedAt = try c.decodeIfPresent(Double.self, forKey: .lastPublishedAt)
        cloudSaveGistId = try c.decodeIfPresent(String.self, forKey: .cloudSaveGistId)
        lastCloudSyncAt = try c.decodeIfPresent(Double.self, forKey: .lastCloudSyncAt)
        abandonedProfiles = (try? c.decodeIfPresent([AbandonedProfile].self, forKey: .abandonedProfiles)) ?? []
    }
}

struct FriendEntry: Codable, Identifiable, Equatable {
    let id: UUID
    var sourceUrl: String
    var gistId: String?
    var friendCode: String? = nil
    var isVisiting: Bool = false
    var cachedProfile: FriendProfile? = nil
    var lastFetchedAt: Double? = nil
    var lastError: String? = nil

    init(
        id: UUID,
        sourceUrl: String,
        gistId: String?,
        friendCode: String? = nil,
        isVisiting: Bool = false,
        cachedProfile: FriendProfile? = nil,
        lastFetchedAt: Double? = nil,
        lastError: String? = nil
    ) {
        self.id = id
        self.sourceUrl = sourceUrl
        self.gistId = gistId
        self.friendCode = friendCode
        self.isVisiting = isVisiting
        self.cachedProfile = cachedProfile
        self.lastFetchedAt = lastFetchedAt
        self.lastError = lastError
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        id = try c.decode(UUID.self, forKey: .id)
        sourceUrl = try c.decode(String.self, forKey: .sourceUrl)
        gistId = try c.decodeIfPresent(String.self, forKey: .gistId)
        friendCode = try c.decodeIfPresent(String.self, forKey: .friendCode)
        isVisiting = try c.decodeIfPresent(Bool.self, forKey: .isVisiting) ?? false
        cachedProfile = try c.decodeIfPresent(FriendProfile.self, forKey: .cachedProfile)
        lastFetchedAt = try c.decodeIfPresent(Double.self, forKey: .lastFetchedAt)
        lastError = try c.decodeIfPresent(String.self, forKey: .lastError)
    }
}

enum FriendSyncError: LocalizedError {
    case missingToken
    case invalidSource
    case networkFailed(String)
    case invalidProfile

    var errorDescription: String? {
        switch self {
        case .missingToken:
            return L("GitHub 토큰(gist 권한)을 먼저 입력해 주세요.", "Please enter a GitHub token (gist scope) first.")
        case .invalidSource:
            return L("올바른 6자리 친구 코드 또는 Gist 주소를 입력해 주세요.", "Please enter a valid 6-char Friend Code or Gist URL.")
        case .networkFailed(let msg):
            return L("네트워크 오류: \(msg)", "Network error: \(msg)")
        case .invalidProfile:
            return L("PokeRoam 프로필 형식이 올바르지 않습니다.", "Invalid PokeRoam profile format.")
        }
    }
}

struct AppVersionInfo: Codable, Equatable {
    let version: String
    let notes: String
}

/// Handles GitHub Secret Gist publishing, friend profile fetching, and app update checks.
final class FriendSyncService {
    static let shared = FriendSyncService()

    #if DEBUG
    /// Tests send to a local server. Without it an isolated development run never uploads.
    static let testServerURL = ProcessInfo.processInfo.environment["POKEROAM_SYNC_URL"]
    static let workerBaseURL = testServerURL ?? "https://pokeroam-sync.swpark0430.workers.dev"
    #else
    static let workerBaseURL = "https://pokeroam-sync.swpark0430.workers.dev"
    #endif
    static let profileFileName = "pokeroam_profile.json"
    static let cloudSaveFileName = "pokeroam_save.json"
    static let remoteVersionURL = "https://raw.githubusercontent.com/hardwoong/PokeRoam/main/Sources/PokeRoam/Resources/version.json"

    static func generateFriendCode() -> String {
        let chars = Array("ABCDEFGHJKLMNPQRSTUVWXYZ23456789")
        return String((0..<6).map { _ in chars.randomElement()! })
    }

    static func generateDeviceSecret() -> String {
        UUID().uuidString.replacingOccurrences(of: "-", with: "").lowercased()
    }
    private let tokenURL: URL
    let session: URLSession

    private init() {
        let appSupport = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask).first!
        let dir = appSupport.appendingPathComponent("PokeRoam", isDirectory: true)
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        self.tokenURL = dir.appendingPathComponent("gist_token.txt")

        let cfg = URLSessionConfiguration.default
        cfg.timeoutIntervalForRequest = 15
        cfg.timeoutIntervalForResource = 25
        cfg.requestCachePolicy = .reloadIgnoringLocalCacheData
        self.session = URLSession(configuration: cfg)
    }

    // MARK: - Local Token Storage (0600, kept outside state.json)

    func loadToken() -> String {
        guard let raw = try? String(contentsOf: tokenURL, encoding: .utf8) else { return "" }
        return raw.trimmingCharacters(in: .whitespacesAndNewlines)
    }

    func saveToken(_ token: String) {
        let trimmed = token.trimmingCharacters(in: .whitespacesAndNewlines)
        if trimmed.isEmpty {
            try? FileManager.default.removeItem(at: tokenURL)
            return
        }
        try? trimmed.write(to: tokenURL, atomically: true, encoding: .utf8)
        try? FileManager.default.setAttributes([.posixPermissions: 0o600], ofItemAtPath: tokenURL.path)
    }

    // MARK: - Source Parsing

    /// Extracts a GitHub Gist ID from a bare ID, gist.github.com URL, or gist.githubusercontent.com URL.
    static func extractGistId(from input: String) -> String? {
        let trimmed = input.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return nil }

        // Bare hex gist ID (20..40 hex chars)
        let hexSet = CharacterSet(charactersIn: "0123456789abcdefABCDEF")
        if trimmed.count >= 20, trimmed.count <= 40,
           trimmed.unicodeScalars.allSatisfy({ hexSet.contains($0) }) {
            return trimmed.lowercased()
        }

        guard let url = URL(string: trimmed), let host = url.host?.lowercased() else {
            return nil
        }
        let parts = url.pathComponents.filter { $0 != "/" && !$0.isEmpty }
        if host == "gist.github.com" || host == "gist.githubusercontent.com" {
            for comp in parts {
                if comp.count >= 20, comp.count <= 40,
                   comp.unicodeScalars.allSatisfy({ hexSet.contains($0) }) {
                    return comp.lowercased()
                }
            }
        }
        return nil
    }

    static func extractFriendCode(from input: String) -> String? {
        let trimmed = input.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return nil }
        // Direct 6-char code (optionally with "PK-" prefix or hyphen, e.g. "K7M-4P9")
        if !trimmed.contains("://") && !trimmed.contains("/") {
            var upper = trimmed.uppercased()
            if upper.hasPrefix("PK-") { upper = String(upper.dropFirst(3)) }
            let cleaned = upper.replacingOccurrences(of: "-", with: "").replacingOccurrences(of: " ", with: "")
            let valid = CharacterSet(charactersIn: "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789")
            if cleaned.count == 6, cleaned.unicodeScalars.allSatisfy({ valid.contains($0) }) {
                return cleaned
            }
        }
        // Worker URL: https://pokeroam-sync.../api/profile/XXXXXX
        if let url = URL(string: trimmed),
           let host = url.host?.lowercased(),
           host.contains("pokeroam-sync") {
            let parts = url.pathComponents.filter { $0 != "/" && !$0.isEmpty }
            if let last = parts.last {
                return extractFriendCode(from: last)
            }
        }
        return nil
    }

    static func normalizedSource(_ input: String) -> (sourceUrl: String, gistId: String?, friendCode: String?)? {
        let trimmed = input.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return nil }
        if let code = extractFriendCode(from: trimmed) {
            return ("\(workerBaseURL)/api/profile/\(code)", nil, code)
        }
        if let gid = extractGistId(from: trimmed) {
            return ("https://gist.github.com/\(gid)", gid, nil)
        }
        if let url = URL(string: trimmed),
           let scheme = url.scheme?.lowercased(),
           (scheme == "https" || scheme == "http"),
           url.host != nil {
            return (trimmed, nil, nil)
        }
        return nil
    }

    // MARK: - Cloudflare Worker Sync (Zero-Setup 6-Char Friend Code)

    func publishToWorker(
        _ profile: FriendProfile,
        code: String,
        secret: String,
        mayTakeNewCode: Bool = true
    ) async throws -> String {
        guard let url = URL(string: "\(Self.workerBaseURL)/api/profile/\(code)") else {
            throw FriendSyncError.invalidSource
        }
        var req = URLRequest(url: url)
        req.httpMethod = "PUT"
        req.setValue("Bearer \(secret)", forHTTPHeaderField: "Authorization")
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        req.setValue("PokeRoam-macOS/1.8", forHTTPHeaderField: "User-Agent")
        req.httpBody = try JSONEncoder().encode(profile)

        let (_, response) = try await session.data(for: req)
        guard let http = response as? HTTPURLResponse else {
            throw FriendSyncError.networkFailed(L("응답 없음", "No response"))
        }
        if http.statusCode == 403 {
            // The code belongs to someone else, so nothing of mine is stored under it
            guard mayTakeNewCode else { return code }
            // Ultra-rare 6-char code collision: mint a fresh code and retry once
            let freshCode = Self.generateFriendCode()
            return try await publishToWorker(profile, code: freshCode, secret: secret)
        }
        guard (200...299).contains(http.statusCode) else {
            throw FriendSyncError.networkFailed("HTTP \(http.statusCode)")
        }
        return code
    }

    func fetchBatchFromWorker(codes: [String]) async throws -> [String: FriendProfile] {
        let clean = Array(Set(codes.map { $0.uppercased() })).prefix(20)
        guard !clean.isEmpty else { return [:] }
        let query = clean.joined(separator: ",")
        guard let url = URL(string: "\(Self.workerBaseURL)/api/profiles?codes=\(query)") else {
            return [:]
        }
        var req = URLRequest(url: url)
        req.setValue("PokeRoam-macOS/1.8", forHTTPHeaderField: "User-Agent")
        let (data, response) = try await session.data(for: req)
        guard let http = response as? HTTPURLResponse, (200...299).contains(http.statusCode) else {
            throw FriendSyncError.networkFailed("HTTP \((response as? HTTPURLResponse)?.statusCode ?? 0)")
        }
        return try Self.decodeBatch(data)
    }

    /// One malformed profile is skipped, so it cannot stop the other friends from refreshing.
    static func decodeBatch(_ data: Data) throws -> [String: FriendProfile] {
        struct Entry: Decodable {
            let profile: FriendProfile?
            init(from decoder: Decoder) throws { profile = try? FriendProfile(from: decoder) }
        }
        struct BatchResp: Decodable {
            let profiles: [String: Entry]
        }
        return try JSONDecoder().decode(BatchResp.self, from: data).profiles.compactMapValues(\.profile)
    }

    // MARK: - Publish My Profile (Secret Gist)

    func publishProfile(
        _ profile: FriendProfile,
        existingGistId: String?,
        token: String
    ) async throws -> (gistId: String, shareUrl: String) {
        let cleanToken = token.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !cleanToken.isEmpty else { throw FriendSyncError.missingToken }

        let encoder = JSONEncoder()
        encoder.outputFormatting = [.prettyPrinted, .sortedKeys]
        let profileData = try encoder.encode(profile)
        guard let profileJSON = String(data: profileData, encoding: .utf8) else {
            throw FriendSyncError.invalidProfile
        }

        let isUpdate = (existingGistId != nil && !(existingGistId!.isEmpty))
        let endpoint = isUpdate
            ? "https://api.github.com/gists/\(existingGistId!)"
            : "https://api.github.com/gists"
        guard let url = URL(string: endpoint) else {
            throw FriendSyncError.invalidSource
        }

        var req = URLRequest(url: url)
        req.httpMethod = isUpdate ? "PATCH" : "POST"
        req.setValue("application/vnd.github+json", forHTTPHeaderField: "Accept")
        req.setValue("Bearer \(cleanToken)", forHTTPHeaderField: "Authorization")
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        req.setValue("PokeRoam-macOS/1.0", forHTTPHeaderField: "User-Agent")

        var body: [String: Any] = [
            "description": "PokeRoam Party Profile (\(profile.nickname))",
            "files": [
                Self.profileFileName: ["content": profileJSON]
            ]
        ]
        if !isUpdate {
            body["public"] = false
        }
        req.httpBody = try JSONSerialization.data(withJSONObject: body)

        let (data, response) = try await session.data(for: req)
        guard let http = response as? HTTPURLResponse else {
            throw FriendSyncError.networkFailed(L("응답 없음", "No response"))
        }
        if http.statusCode == 404 && isUpdate {
            // Existing gist was deleted on GitHub; create a fresh one automatically
            return try await publishProfile(profile, existingGistId: nil, token: cleanToken)
        }
        guard (200...299).contains(http.statusCode) else {
            throw FriendSyncError.networkFailed("HTTP \(http.statusCode)")
        }
        guard let obj = try JSONSerialization.jsonObject(with: data) as? [String: Any],
              let gid = obj["id"] as? String else {
            throw FriendSyncError.invalidProfile
        }
        let shareUrl = (obj["html_url"] as? String) ?? "https://gist.github.com/\(gid)"
        return (gid, shareUrl)
    }

    // MARK: - Fetch Friend Profile (No Token Required)

    func fetchProfile(sourceUrl: String, gistId: String?, friendCode: String? = nil) async throws -> FriendProfile {
        if let code = friendCode ?? Self.extractFriendCode(from: sourceUrl) {
            guard let url = URL(string: "\(Self.workerBaseURL)/api/profile/\(code)") else {
                throw FriendSyncError.invalidSource
            }
            var req = URLRequest(url: url)
            req.setValue("PokeRoam-macOS/1.8", forHTTPHeaderField: "User-Agent")
            let (data, response) = try await session.data(for: req)
            guard let http = response as? HTTPURLResponse else {
                throw FriendSyncError.networkFailed(L("응답 없음", "No response"))
            }
            if http.statusCode == 404 {
                throw FriendSyncError.networkFailed(L("친구 코드를 찾을 수 없습니다 (\(code))", "Friend code not found (\(code))"))
            }
            guard (200...299).contains(http.statusCode) else {
                throw FriendSyncError.networkFailed("HTTP \(http.statusCode)")
            }
            return try JSONDecoder().decode(FriendProfile.self, from: data)
        }
        if let gid = gistId ?? Self.extractGistId(from: sourceUrl) {
            guard let apiURL = URL(string: "https://api.github.com/gists/\(gid)") else {
                throw FriendSyncError.invalidSource
            }
            var req = URLRequest(url: apiURL)
            req.setValue("application/vnd.github+json", forHTTPHeaderField: "Accept")
            req.setValue("PokeRoam-macOS/1.0", forHTTPHeaderField: "User-Agent")
            let tok = loadToken()
            if !tok.isEmpty {
                // Optional auth increases GitHub API rate limit from 60/hr to 5,000/hr
                req.setValue("Bearer \(tok)", forHTTPHeaderField: "Authorization")
            }

            let (data, response) = try await session.data(for: req)
            guard let http = response as? HTTPURLResponse else {
                throw FriendSyncError.networkFailed(L("응답 없음", "No response"))
            }
            guard (200...299).contains(http.statusCode) else {
                throw FriendSyncError.networkFailed("HTTP \(http.statusCode)")
            }
            guard let obj = try JSONSerialization.jsonObject(with: data) as? [String: Any],
                  let files = obj["files"] as? [String: Any] else {
                throw FriendSyncError.invalidProfile
            }
            let fileObj = (files[Self.profileFileName] as? [String: Any])
                ?? files.values.compactMap({ $0 as? [String: Any] }).first(where: {
                    (($0["filename"] as? String) ?? "").hasSuffix(".json")
                })
            guard let fileObj else { throw FriendSyncError.invalidProfile }

            if let content = fileObj["content"] as? String,
               let contentData = content.data(using: .utf8),
               let profile = try? JSONDecoder().decode(FriendProfile.self, from: contentData) {
                return profile
            }
            if let rawStr = fileObj["raw_url"] as? String, let rawURL = URL(string: rawStr) {
                let (rawData, _) = try await session.data(from: rawURL)
                if let profile = try? JSONDecoder().decode(FriendProfile.self, from: rawData) {
                    return profile
                }
            }
            throw FriendSyncError.invalidProfile
        }

        // Direct JSON URL fallback
        guard let url = URL(string: sourceUrl) else { throw FriendSyncError.invalidSource }
        var req = URLRequest(url: url)
        req.setValue("PokeRoam-macOS/1.0", forHTTPHeaderField: "User-Agent")
        let (data, response) = try await session.data(for: req)
        guard let http = response as? HTTPURLResponse, (200...299).contains(http.statusCode) else {
            throw FriendSyncError.networkFailed(L("URL 로드 실패", "Failed to load URL"))
        }
        guard let profile = try? JSONDecoder().decode(FriendProfile.self, from: data) else {
            throw FriendSyncError.invalidProfile
        }
        return profile
    }

    // MARK: - Private Cloud Save Sync (Dedicated Secret Gist, separate from Friend Gist)

    func pushCloudSave(
        stateData: Data,
        existingGistId: String?,
        token: String
    ) async throws -> String {
        let cleanToken = token.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !cleanToken.isEmpty else { throw FriendSyncError.missingToken }
        guard let jsonStr = String(data: stateData, encoding: .utf8) else {
            throw FriendSyncError.invalidProfile
        }

        var targetGistId = (existingGistId?.isEmpty == false) ? existingGistId : nil
        if targetGistId == nil {
            targetGistId = try await findCloudSaveGistId(token: cleanToken)
        }

        let isUpdate = (targetGistId != nil)
        let endpoint = isUpdate
            ? "https://api.github.com/gists/\(targetGistId!)"
            : "https://api.github.com/gists"
        guard let url = URL(string: endpoint) else { throw FriendSyncError.invalidSource }

        var req = URLRequest(url: url)
        req.httpMethod = isUpdate ? "PATCH" : "POST"
        req.setValue("application/vnd.github+json", forHTTPHeaderField: "Accept")
        req.setValue("Bearer \(cleanToken)", forHTTPHeaderField: "Authorization")
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        req.setValue("PokeRoam-macOS/1.0", forHTTPHeaderField: "User-Agent")

        var body: [String: Any] = [
            "description": "PokeRoam Cloud Save (Private)",
            "files": [Self.cloudSaveFileName: ["content": jsonStr]]
        ]
        if !isUpdate {
            body["public"] = false
        }
        req.httpBody = try JSONSerialization.data(withJSONObject: body)

        let (data, response) = try await session.data(for: req)
        guard let http = response as? HTTPURLResponse else {
            throw FriendSyncError.networkFailed(L("응답 없음", "No response"))
        }
        if http.statusCode == 404 && isUpdate {
            return try await pushCloudSave(stateData: stateData, existingGistId: nil, token: cleanToken)
        }
        guard (200...299).contains(http.statusCode) else {
            throw FriendSyncError.networkFailed("HTTP \(http.statusCode)")
        }
        guard let obj = try JSONSerialization.jsonObject(with: data) as? [String: Any],
              let gid = obj["id"] as? String else {
            throw FriendSyncError.invalidProfile
        }
        return gid
    }

    func pullCloudSave(
        existingGistId: String?,
        token: String
    ) async throws -> (gistId: String, stateData: Data) {
        let cleanToken = token.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !cleanToken.isEmpty else { throw FriendSyncError.missingToken }

        var targetGistId = (existingGistId?.isEmpty == false) ? existingGistId : nil
        if targetGistId == nil {
            targetGistId = try await findCloudSaveGistId(token: cleanToken)
        }
        guard let gid = targetGistId else {
            throw FriendSyncError.networkFailed(L("클라우드에 저장된 백업(pokeroam_save.json)이 없습니다.", "No cloud backup (pokeroam_save.json) found."))
        }

        guard let url = URL(string: "https://api.github.com/gists/\(gid)") else {
            throw FriendSyncError.invalidSource
        }
        var req = URLRequest(url: url)
        req.setValue("application/vnd.github+json", forHTTPHeaderField: "Accept")
        req.setValue("Bearer \(cleanToken)", forHTTPHeaderField: "Authorization")
        req.setValue("PokeRoam-macOS/1.0", forHTTPHeaderField: "User-Agent")

        let (data, response) = try await session.data(for: req)
        guard let http = response as? HTTPURLResponse, (200...299).contains(http.statusCode) else {
            throw FriendSyncError.networkFailed(L("백업 다운로드 실패", "Failed to download backup"))
        }
        guard let obj = try JSONSerialization.jsonObject(with: data) as? [String: Any],
              let files = obj["files"] as? [String: Any],
              let fileObj = files[Self.cloudSaveFileName] as? [String: Any] else {
            throw FriendSyncError.invalidProfile
        }
        if let content = fileObj["content"] as? String,
           !(fileObj["truncated"] as? Bool ?? false),
           let contentData = content.data(using: .utf8) {
            return (gid, contentData)
        }
        if let rawStr = fileObj["raw_url"] as? String, let rawURL = URL(string: rawStr) {
            let (rawData, _) = try await session.data(from: rawURL)
            return (gid, rawData)
        }
        throw FriendSyncError.invalidProfile
    }

    private func findCloudSaveGistId(token: String) async throws -> String? {
        guard let url = URL(string: "https://api.github.com/gists?per_page=100") else { return nil }
        var req = URLRequest(url: url)
        req.setValue("application/vnd.github+json", forHTTPHeaderField: "Accept")
        req.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
        req.setValue("PokeRoam-macOS/1.0", forHTTPHeaderField: "User-Agent")

        let (data, response) = try await session.data(for: req)
        guard let http = response as? HTTPURLResponse, (200...299).contains(http.statusCode),
              let arr = try JSONSerialization.jsonObject(with: data) as? [[String: Any]] else {
            return nil
        }
        for item in arr {
            if let files = item["files"] as? [String: Any],
               files[Self.cloudSaveFileName] != nil,
               let gid = item["id"] as? String {
                return gid
            }
        }
        return nil
    }

    // MARK: - App Update Check (version.json on GitHub main)

    static func loadLocalVersion() -> AppVersionInfo {
        let candidates: [URL?] = [
            Bundle.main.url(forResource: "version", withExtension: "json"),
            Bundle.main.url(forResource: "version", withExtension: "json", subdirectory: "Resources"),
            Bundle.main.resourceURL?.appendingPathComponent("PokeRoam_PokeRoam.bundle/version.json"),
        ]
        for case let url? in candidates {
            if let data = try? Data(contentsOf: url),
               let info = try? JSONDecoder().decode(AppVersionInfo.self, from: data) {
                return info
            }
        }
        return AppVersionInfo(version: "1.5.0", notes: "")
    }

    static func isRemoteNewer(remote: String, local: String) -> Bool {
        let rParts = remote.split(separator: ".").compactMap { Int($0) }
        let lParts = local.split(separator: ".").compactMap { Int($0) }
        let n = max(rParts.count, lParts.count)
        for i in 0..<n {
            let rv = i < rParts.count ? rParts[i] : 0
            let lv = i < lParts.count ? lParts[i] : 0
            if rv != lv { return rv > lv }
        }
        return false
    }

    func fetchRemoteVersion() async -> AppVersionInfo? {
        guard let url = URL(string: Self.remoteVersionURL) else { return nil }
        var req = URLRequest(url: url)
        req.setValue("PokeRoam-macOS/1.0", forHTTPHeaderField: "User-Agent")
        do {
            let (data, response) = try await session.data(for: req)
            guard let http = response as? HTTPURLResponse, (200...299).contains(http.statusCode) else {
                return nil
            }
            return try? JSONDecoder().decode(AppVersionInfo.self, from: data)
        } catch {
            return nil
        }
    }
}
