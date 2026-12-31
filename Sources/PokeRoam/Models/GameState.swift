import Combine
import Foundation

struct ItemInventory: Codable, Equatable {
    var megaStones: Int = 0
    var maxSoups: Int = 0
    var rareCandies: Int = 0
    var everstones: Int = 0
    /// Permanent passive Shiny Charms (PokéRogue style, max 4: 1/256 -> 1/128 -> 1/64 -> 1/32 -> 1/16)
    var shinyCharms: Int = 0
    /// Counts of Evolution Shop items keyed by PokéAPI item slug (e.g. "water-stone", "linking-cord")
    var evoItems: [String: Int] = [:]

    init() {}

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        megaStones = try c.decodeIfPresent(Int.self, forKey: .megaStones) ?? 0
        maxSoups = try c.decodeIfPresent(Int.self, forKey: .maxSoups) ?? 0
        rareCandies = try c.decodeIfPresent(Int.self, forKey: .rareCandies) ?? 0
        everstones = try c.decodeIfPresent(Int.self, forKey: .everstones) ?? 0
        shinyCharms = min(max(try c.decodeIfPresent(Int.self, forKey: .shinyCharms) ?? 0, 0), 4)
        evoItems = try c.decodeIfPresent([String: Int].self, forKey: .evoItems) ?? [:]
    }

    func count(of evoItemId: String) -> Int {
        evoItems[evoItemId] ?? 0
    }
}

enum ShopItem: String, CaseIterable, Identifiable {
    case megaStone
    case maxSoup
    case rareCandy
    case everstone
    case shinyCharm
    case rareEggCharm
    case rotoHatch
    case explorerKit

    var id: String { rawValue }

    var nameKo: String {
        switch self {
        case .megaStone: return "메가스톤"
        case .maxSoup: return "다이수프"
        case .rareCandy: return "이상한사탕"
        case .everstone: return "변함없는돌"
        case .shinyCharm: return "빛나는 부적"
        case .rareEggCharm: return "레어 알 부스터"
        case .rotoHatch: return "알부화캡슐토이"
        case .explorerKit: return "탐험세트"
        }
    }

    var nameEn: String {
        switch self {
        case .megaStone: return "Mega Stone"
        case .maxSoup: return "Max Soup"
        case .rareCandy: return "Rare Candy"
        case .everstone: return "Everstone"
        case .shinyCharm: return "Shiny Charm"
        case .rareEggCharm: return "Rare Egg Booster"
        case .rotoHatch: return "Roto Hatch"
        case .explorerKit: return "Explorer Kit"
        }
    }

    var displayName: String { L(nameKo, nameEn) }

    var icon: String {
        switch self {
        case .megaStone: return "💎"
        case .maxSoup: return "🍲"
        case .rareCandy: return "🍬"
        case .everstone: return "🪨"
        case .shinyCharm: return "✨"
        case .rareEggCharm: return "🥚"
        case .rotoHatch: return "🥚"
        case .explorerKit: return "🎒"
        }
    }

    var descriptionKo: String {
        switch self {
        case .megaStone: return "메가진화 가능한 포켓몬의 원하는 갈래(X/Y/Z 등) 1개 영구 해금"
        case .maxSoup: return "거다이맥스 가능한 포켓몬의 거다이맥스 폼을 영구 해금"
        case .rareCandy: return "선택한 포켓몬에게 +5레벨 분량 경험치 즉시 지급"
        case .everstone: return "지니게 하면 진화 레벨을 넘겨도 현재 모습 유지 (해제 시 회수)"
        case .shinyCharm: return "영구 패시브 (최대 4중첩): 모든 알의 이로치 확률 상승 (1/256 → 1/128 → 1/64 → 1/32 → 1/16)"
        case .rareEggCharm: return "다음 알 1개에서 레어 이상 확정 (전설/환상 확률 4배)"
        case .rotoHatch: return "알 경험치 +10%, 하루 3개까지"
        case .explorerKit: return "영구: 탐험을 동시에 1팀 더 (최대 3팀)"
        }
    }

    var descriptionEn: String {
        switch self {
        case .megaStone: return "Permanently unlocks 1 Mega Evolution branch (X/Y/Z, etc.)"
        case .maxSoup: return "Permanently unlocks Gigantamax form for eligible Pokémon"
        case .rareCandy: return "Instantly grants +5 levels of XP & +15 Friendship"
        case .everstone: return "Prevents evolution while held (reusable when removed)"
        case .shinyCharm: return "Permanent passive (up to 4x): boosts Shiny odds for all Eggs (1/256 → 1/16)"
        case .rareEggCharm: return "Guarantees Rare+ from your next Egg (4x Legendary odds)"
        case .rotoHatch: return "+10% Egg progress, up to 3 a day"
        case .explorerKit: return "Permanent: 1 more expedition at a time (up to 3)"
        }
    }

    var displayDescription: String { L(descriptionKo, descriptionEn) }

    var price: Int {
        switch self {
        case .megaStone: return 700
        case .maxSoup: return 800
        case .rareCandy: return 250
        case .everstone: return 300
        case .shinyCharm: return 1_200
        case .rareEggCharm: return 500
        case .rotoHatch: return 100
        case .explorerKit: return ProgressionConfig.explorerKitPrices[0]
        }
    }
}

struct OwnedPokemon: Codable, Identifiable, Equatable {
    let id: UUID
    var speciesId: Int
    let isShiny: Bool
    let hatchedAt: Date
    var growthEP: Double
    var isRoaming: Bool
    var unlockedFormIds: [String] = []
    var activeFormId: String? = nil
    var isHoldingEverstone: Bool = false
    var gender: PokemonGender = .genderless
    var nature: PokemonNature = .hardy
    var friendship: Double = 0.0
    var stepsWalked: Int = 0
    var masteryRewardClaimed: Bool = false
    /// The Pokémon it is fused with, which stays in `owned` too.
    var fusedPartnerId: UUID? = nil

    init(
        id: UUID,
        speciesId: Int,
        isShiny: Bool,
        hatchedAt: Date,
        growthEP: Double,
        isRoaming: Bool,
        unlockedFormIds: [String] = [],
        activeFormId: String? = nil,
        isHoldingEverstone: Bool = false,
        gender: PokemonGender? = nil,
        nature: PokemonNature? = nil,
        friendship: Double = 0.0,
        stepsWalked: Int = 0,
        masteryRewardClaimed: Bool = false
    ) {
        self.id = id
        self.speciesId = speciesId
        self.isShiny = isShiny
        self.hatchedAt = hatchedAt
        self.growthEP = growthEP
        self.isRoaming = isRoaming
        self.unlockedFormIds = unlockedFormIds
        self.activeFormId = activeFormId
        self.isHoldingEverstone = isHoldingEverstone
        self.gender = gender ?? PokemonCatalog.shared.species(id: speciesId)?.rollGender() ?? .genderless
        self.nature = nature ?? PokemonNature.randomNature()
        self.friendship = friendship
        self.stepsWalked = stepsWalked
        self.masteryRewardClaimed = masteryRewardClaimed
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        id = try c.decode(UUID.self, forKey: .id)
        speciesId = try c.decode(Int.self, forKey: .speciesId)
        isShiny = try c.decodeIfPresent(Bool.self, forKey: .isShiny) ?? false
        hatchedAt = try c.decodeIfPresent(Date.self, forKey: .hatchedAt) ?? Date()
        growthEP = try c.decodeIfPresent(Double.self, forKey: .growthEP) ?? 0
        isRoaming = try c.decodeIfPresent(Bool.self, forKey: .isRoaming) ?? true
        unlockedFormIds = try c.decodeIfPresent([String].self, forKey: .unlockedFormIds) ?? []
        activeFormId = try c.decodeIfPresent(String.self, forKey: .activeFormId)
        isHoldingEverstone = try c.decodeIfPresent(Bool.self, forKey: .isHoldingEverstone) ?? false
        if let decodedGender = try c.decodeIfPresent(PokemonGender.self, forKey: .gender) {
            gender = decodedGender
        } else {
            gender = PokemonCatalog.shared.species(id: speciesId)?.rollGender() ?? .genderless
        }
        if let decodedNature = try c.decodeIfPresent(PokemonNature.self, forKey: .nature) {
            nature = decodedNature
        } else {
            nature = PokemonNature.deterministic(from: id.uuidString)
        }
        friendship = try c.decodeIfPresent(Double.self, forKey: .friendship) ?? 0.0
        stepsWalked = try c.decodeIfPresent(Int.self, forKey: .stepsWalked) ?? 0
        masteryRewardClaimed = try c.decodeIfPresent(Bool.self, forKey: .masteryRewardClaimed) ?? false
        fusedPartnerId = (try? c.decodeIfPresent(UUID.self, forKey: .fusedPartnerId)) ?? nil
    }

    var activeSpecialForm: PokemonSpecialForm? {
        guard let activeFormId,
              let sp = PokemonCatalog.shared.species(id: speciesId) else {
            return nil
        }
        return sp.specialForm(id: activeFormId)
    }

    var displayNameKo: String {
        if let form = activeSpecialForm {
            return form.nameKo
        }
        return PokemonCatalog.shared.species(id: speciesId)?.nameKo ?? "포켓몬"
    }

    var displayName: String {
        if let sp = PokemonCatalog.shared.species(id: speciesId) {
            if let form = activeSpecialForm {
                return form.displayName(for: sp)
            }
            return sp.displayName
        }
        return L("포켓몬", "Pokémon")
    }

    var maxGrowthEP: Double {
        PokemonCatalog.shared.lineMaxGrowthEP(for: speciesId)
    }

    var level: Int {
        let ratio = min(max(growthEP / maxGrowthEP, 0), 1.0)
        return max(1, min(100, 1 + Int((ratio * 99.0).rounded(.down))))
    }

    /// Progress (0.0 ..< 1.0) within the current level toward the next level (1.0 at Lv.100).
    var levelProgress: Double {
        if level >= 100 { return 1.0 }
        let exact = min(max(growthEP / maxGrowthEP, 0), 1.0) * 99.0
        return min(max(exact - floor(exact), 0.0), 1.0)
    }

    /// Primary auto-evolution progress for display in the progress bar (level, friendship, or walk steps).
    var autoEvolutionDisplay: (progress: Double, label: String, tintKind: EvolutionKind)? {
        guard let sp = PokemonCatalog.shared.species(id: speciesId) else { return nil }
        let autos = sp.eligibleAutoEvolutions(for: gender)
        guard !autos.isEmpty else { return nil }

        // Prefer level -> walk -> friendship
        if let lvlEvo = autos.first(where: { $0.kind == .level }), let reqLvl = lvlEvo.level {
            let threshold = PokemonCatalog.shared.epThreshold(for: speciesId, level: reqLvl)
            let prog = threshold > 0 ? min(max(growthEP / threshold, 0), 1.0) : 1.0
            let todPrefix = lvlEvo.timeOfDay == "day" ? L("낮 ", "Day ") : (lvlEvo.timeOfDay == "night" ? L("밤 ", "Night ") : "")
            return (prog, L("\(todPrefix)Lv.\(reqLvl) 진화", "\(todPrefix)Lv.\(reqLvl) Evo"), .level)
        }
        if let walkEvo = autos.first(where: { $0.kind == .walk }), let target = walkEvo.steps {
            let prog = target > 0 ? min(max(Double(stepsWalked) / Double(target), 0), 1.0) : 1.0
            return (prog, L("산책 \(min(stepsWalked, target))/\(target)", "Walk \(min(stepsWalked, target))/\(target)"), .walk)
        }
        if let frEvo = autos.first(where: { $0.kind == .friendship }) {
            let prog = min(max(friendship / 100.0, 0), 1.0)
            let todPrefix = frEvo.timeOfDay == "day" ? L("낮 ", "Day ") : (frEvo.timeOfDay == "night" ? L("밤 ", "Night ") : "")
            return (prog, L("\(todPrefix)친밀 \(Int(friendship))%", "\(todPrefix)Bond \(Int(friendship))%"), .friendship)
        }
        return nil
    }

    var isMastered: Bool {
        guard let species = PokemonCatalog.shared.species(id: speciesId) else { return false }
        return !species.hasAnyEvolution(for: gender) && growthEP >= maxGrowthEP
    }
}

struct EggState: Codable, Equatable {
    var currentEP: Double
    var targetEP: Double
    var timeContributedEP: Double
    var tokenContributedEP: Double
    var startedAt: Date

    var progress: Double {
        guard targetEP > 0 else { return 0 }
        return min(max(currentEP / targetEP, 0), 1.0)
    }

    static func fresh(targetEP: Double = ProgressionConfig.eggTargetEP) -> EggState {
        EggState(
            currentEP: 0,
            targetEP: targetEP,
            timeContributedEP: 0,
            tokenContributedEP: 0,
            startedAt: Date()
        )
    }
}

struct AppSettings: Codable, Equatable {
    var spriteScale: Double = 2.0
    var walkSpeed: Double = 1.0
    var maxRoamingCount: Int = 6
    var mouseReactionEnabled: Bool = true
    /// Saved as `paceMultiplier` up to 2.0.0, when everyone could change it. The old value is not read, so all start at 1x.
    var growthPace: Double = 1.0
    var isHiddenByBossKey: Bool = false
    var showAcrossAllScreens: Bool = false
    var showNameLabelsOnHover: Bool = true
    var alwaysOnTop: Bool = false
    var language: AppLanguage = .system
    var manualHatchAndEvo: Bool = true
    var miniGames: MiniGameSettings = MiniGameSettings()
    var autoUpdate: Bool = false
    /// The version the app last restarted for on its own. Empty once that version runs.
    var autoUpdatedTo: String = ""
    /// The build of the app that opens at login. Empty while it does not.
    var loginItemBuild: String = ""
    var ownedSort: OwnedSort = .generation

    init() {}

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        spriteScale = try c.decodeIfPresent(Double.self, forKey: .spriteScale) ?? 2.0
        walkSpeed = try c.decodeIfPresent(Double.self, forKey: .walkSpeed) ?? 1.0
        maxRoamingCount = try c.decodeIfPresent(Int.self, forKey: .maxRoamingCount) ?? 6
        mouseReactionEnabled = try c.decodeIfPresent(Bool.self, forKey: .mouseReactionEnabled) ?? true
        growthPace = try c.decodeIfPresent(Double.self, forKey: .growthPace) ?? 1.0
        isHiddenByBossKey = try c.decodeIfPresent(Bool.self, forKey: .isHiddenByBossKey) ?? false
        showAcrossAllScreens = try c.decodeIfPresent(Bool.self, forKey: .showAcrossAllScreens) ?? false
        showNameLabelsOnHover = try c.decodeIfPresent(Bool.self, forKey: .showNameLabelsOnHover) ?? true
        alwaysOnTop = try c.decodeIfPresent(Bool.self, forKey: .alwaysOnTop) ?? false
        language = try c.decodeIfPresent(AppLanguage.self, forKey: .language) ?? .system
        manualHatchAndEvo = try c.decodeIfPresent(Bool.self, forKey: .manualHatchAndEvo) ?? true
        miniGames = try c.decodeIfPresent(MiniGameSettings.self, forKey: .miniGames) ?? MiniGameSettings()
        autoUpdate = try c.decodeIfPresent(Bool.self, forKey: .autoUpdate) ?? false
        autoUpdatedTo = try c.decodeIfPresent(String.self, forKey: .autoUpdatedTo) ?? ""
        loginItemBuild = try c.decodeIfPresent(String.self, forKey: .loginItemBuild) ?? ""
        ownedSort = (try? c.decodeIfPresent(OwnedSort.self, forKey: .ownedSort)) ?? .generation
    }
}

struct TokenBaseline: Codable, Equatable {
    /// Day-keyed snapshot of today's observed tokens per provider for fast, exact delta tracking.
    var dayKey: String = ""
    var claudeCodeToday: Int64 = 0
    var antigravityToday: Int64 = 0
    var codexToday: Int64 = 0
    var geminiCliToday: Int64 = 0
    var openCodeToday: Int64 = 0
    var cursorToday: Int64 = 0
    var initialized: Bool = false

    init(
        dayKey: String = "",
        claudeCodeToday: Int64 = 0,
        antigravityToday: Int64 = 0,
        codexToday: Int64 = 0,
        geminiCliToday: Int64 = 0,
        openCodeToday: Int64 = 0,
        cursorToday: Int64 = 0,
        initialized: Bool = false
    ) {
        self.dayKey = dayKey
        self.claudeCodeToday = claudeCodeToday
        self.antigravityToday = antigravityToday
        self.codexToday = codexToday
        self.geminiCliToday = geminiCliToday
        self.openCodeToday = openCodeToday
        self.cursorToday = cursorToday
        self.initialized = initialized
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        dayKey = try c.decodeIfPresent(String.self, forKey: .dayKey) ?? ""
        claudeCodeToday = try c.decodeIfPresent(Int64.self, forKey: .claudeCodeToday) ?? 0
        antigravityToday = try c.decodeIfPresent(Int64.self, forKey: .antigravityToday) ?? 0
        codexToday = try c.decodeIfPresent(Int64.self, forKey: .codexToday) ?? 0
        geminiCliToday = try c.decodeIfPresent(Int64.self, forKey: .geminiCliToday) ?? 0
        openCodeToday = try c.decodeIfPresent(Int64.self, forKey: .openCodeToday) ?? 0
        cursorToday = try c.decodeIfPresent(Int64.self, forKey: .cursorToday) ?? 0
        initialized = try c.decodeIfPresent(Bool.self, forKey: .initialized) ?? false
    }
}

struct PersistedState: Codable {
    var version: Int = 1
    var owned: [OwnedPokemon] = []
    var discoveredSpeciesIds: Set<Int> = []
    var seenSpeciesIds: Set<Int> = []
    var discoveredShinyIds: Set<Int> = []
    var egg: EggState = .fresh()
    var settings: AppSettings = AppSettings()
    var tokenBaseline: TokenBaseline = TokenBaseline()
    var totalTimeSeconds: Double = 0
    var totalTokensTracked: Int64 = 0
    var lastTickDate: Date = Date()
    // Gimmighoul Coin (모으령의 코인) economy
    var coins: Int = 0
    var totalCoinsEarned: Int = 0
    var coinRemainder: Double = 0
    var inventory: ItemInventory = ItemInventory()
    var nextEggShinyBoost: Bool = false
    var nextEggRareBoost: Bool = false
    /// How many were used on this day.
    var rotoHatchDay: String = ""
    var rotoHatchCount: Int = 0
    // Cross-platform Friends & Guest Visiting (Cloudflare Workers + legacy Gist)
    var friendShare: FriendShareConfig = FriendShareConfig()
    var friends: [FriendEntry] = []
    // v1.9.0 Living Desktop: adventure diary & box expeditions
    var diary: [DiaryEntry] = []
    var activeExpedition: ActiveExpedition? = nil
    /// The teams after the first. An older version still knows the first one.
    var moreExpeditions: [ActiveExpedition] = []
    var pendingEggs: [PendingEgg] = []
    /// Desktop events & mini-games: local success statistics and the daily bracket counter
    var miniGameStats: MiniGameStats = MiniGameStats()
    var trades: [PokemonTrade] = []

    init() {}

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        version = try c.decodeIfPresent(Int.self, forKey: .version) ?? 1
        owned = try c.decodeIfPresent([OwnedPokemon].self, forKey: .owned) ?? []
        discoveredSpeciesIds = try c.decodeIfPresent(Set<Int>.self, forKey: .discoveredSpeciesIds) ?? []
        seenSpeciesIds = try c.decodeIfPresent(Set<Int>.self, forKey: .seenSpeciesIds) ?? []
        discoveredShinyIds = try c.decodeIfPresent(Set<Int>.self, forKey: .discoveredShinyIds) ?? []
        egg = try c.decodeIfPresent(EggState.self, forKey: .egg) ?? .fresh()
        settings = try c.decodeIfPresent(AppSettings.self, forKey: .settings) ?? AppSettings()
        tokenBaseline = try c.decodeIfPresent(TokenBaseline.self, forKey: .tokenBaseline) ?? TokenBaseline()
        totalTimeSeconds = try c.decodeIfPresent(Double.self, forKey: .totalTimeSeconds) ?? 0
        totalTokensTracked = try c.decodeIfPresent(Int64.self, forKey: .totalTokensTracked) ?? 0
        lastTickDate = try c.decodeIfPresent(Date.self, forKey: .lastTickDate) ?? Date()
        coins = try c.decodeIfPresent(Int.self, forKey: .coins) ?? 0
        totalCoinsEarned = try c.decodeIfPresent(Int.self, forKey: .totalCoinsEarned) ?? 0
        coinRemainder = try c.decodeIfPresent(Double.self, forKey: .coinRemainder) ?? 0
        inventory = try c.decodeIfPresent(ItemInventory.self, forKey: .inventory) ?? ItemInventory()
        nextEggShinyBoost = try c.decodeIfPresent(Bool.self, forKey: .nextEggShinyBoost) ?? false
        nextEggRareBoost = try c.decodeIfPresent(Bool.self, forKey: .nextEggRareBoost) ?? false
        rotoHatchDay = try c.decodeIfPresent(String.self, forKey: .rotoHatchDay) ?? ""
        rotoHatchCount = try c.decodeIfPresent(Int.self, forKey: .rotoHatchCount) ?? 0
        friendShare = try c.decodeIfPresent(FriendShareConfig.self, forKey: .friendShare) ?? FriendShareConfig()
        friends = try c.decodeIfPresent([FriendEntry].self, forKey: .friends) ?? []
        diary = try c.decodeIfPresent([DiaryEntry].self, forKey: .diary) ?? []
        activeExpedition = try c.decodeIfPresent(ActiveExpedition.self, forKey: .activeExpedition)
        moreExpeditions = (try? c.decodeIfPresent([ActiveExpedition].self, forKey: .moreExpeditions)) ?? []  // Never costs the whole save
        pendingEggs = try c.decodeIfPresent([PendingEgg].self, forKey: .pendingEggs) ?? []
        miniGameStats = try c.decodeIfPresent(MiniGameStats.self, forKey: .miniGameStats) ?? MiniGameStats()
        trades = (try? c.decodeIfPresent([PokemonTrade].self, forKey: .trades)) ?? []  // Never costs the whole save
    }
}

struct VisitingGuest: Identifiable, Equatable {
    var id: UUID { friendId }
    let friendId: UUID
    let friendNickname: String
    let pet: FriendRoamingPet
}

enum ProgressionConfig {
    static let eggTargetEP: Double = 120_000.0
    static let epPerHour: Double = 1_200.0
    static let epPerMillionTokens: Double = 450.0
    static let coinsPerHour: Double = 0.5
    static let coinsPerMillionTokens: Double = 0.35
    static let hatchCoinBonus: Int = 15
    static let shinyHatchCoinBonus: Int = 60
    static let evolutionCoinBonus: Int = 25
    /// A whole Egg bought like this costs 1,000 coins, more than any Pokémon from it brings back.
    static let rotoHatchShare: Double = 0.1
    static let rotoHatchesPerDay: Int = 3
    /// The second and the third expedition team.
    static let explorerKitPrices: [Int] = [3_000, 8_000]
    /// Friendship pacing (relaxed ~2-day pace): +2/hr roaming, +2/petting (60s cooldown), +15/rare candy
    static let friendshipPerHour: Double = 2.0
    static let friendshipPerPetting: Double = 2.0
    static let friendshipPerRareCandy: Double = 15.0
    /// Offline catch-up cap per wake/relaunch so leaving Mac off for a month doesn't dump 20 eggs at once
    static let maxOfflineCatchupHours: Double = 16.0
}

struct RecentEvent: Identifiable {
    let id = UUID()
    let message: String
    let date: Date
}

@MainActor
final class GameStore: ObservableObject {
    static let shared = GameStore()

    @Published var state: PersistedState
    @Published var todayClaudeTokens: Int64 = 0
    @Published var todayAntigravityTokens: Int64 = 0
    @Published var todayCodexTokens: Int64 = 0
    @Published var todayGeminiCliTokens: Int64 = 0
    @Published var todayOpenCodeTokens: Int64 = 0
    @Published var todayCursorTokens: Int64 = 0
    @Published var recentEvents: [RecentEvent] = []
    @Published var lastTokenScanDate: Date?
    @Published var isPublishingProfile: Bool = false
    @Published var isRefreshingFriends: Bool = false
    @Published var friendStatusMessage: String? = nil
    /// What friends ask me for right now. Not saved, the server keeps it.
    @Published var tradeOffers: [TradeOffer] = []
    @Published var hasNewTradeOffer = false
    @Published var isTrading = false
    var tradesQueued = false
    var lastTradeSync: Date = .distantPast
    var seenOfferIds: Set<String> = []
    @Published var isCloudSyncing: Bool = false
    @Published var cloudSyncMessage: String? = nil
    @Published var availableUpdate: AppVersionInfo? = nil
    @Published var lastExpeditionReward: ExpeditionClaimResult? = nil
    @Published var activeCeremony: CeremonyPayload? = nil
    @Published var ceremonyStartedAt: Date = Date()
    let localAppVersion: String = FriendSyncService.loadLocalVersion().version

    /// Callbacks for overlay animations
    var onPokemonHatched: ((OwnedPokemon, PokemonSpecies) -> Void)?
    var onPokemonEvolved: ((OwnedPokemon, PokemonSpecies, PokemonSpecies) -> Void)?
    var onPokemonTransformed: ((OwnedPokemon, PokemonSpecialForm) -> Void)?
    var onGuestVisited: ((VisitingGuest) -> Void)?
    var onTokensGained: ((Int64) -> Void)?
    var onOverlayConfigChanged: (() -> Void)?

    static let maxVisitingGuests: Int = 3
    private let saveURL: URL
    private var saveWorkItem: DispatchWorkItem?
    private var uploading: FriendProfile?  // Both without the time, to tell whether anything changed
    private var lastPublished: FriendProfile?
    private var publishItem: DispatchWorkItem?
    private var partyWatch: AnyCancellable?
    private var lastFriendsRefresh: Date = .distantPast
    private var profileSyncQueued = false
    private var abandonedLeft: [AbandonedProfile] = []  // Still to try in this round
    private var lastSocialDiaryTime: Date = .distantPast

    private init() {
        let appSupport = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask).first!
        let dir = appSupport.appendingPathComponent("PokeRoam", isDirectory: true)
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        self.saveURL = dir.appendingPathComponent("state.json")

        if let data = try? Data(contentsOf: saveURL),
           let decoded = try? JSONDecoder().decode(PersistedState.self, from: data) {
            var migrated = decoded
            // One-time retroactive coin credit for tokens already tracked before the Coin update
            if migrated.totalCoinsEarned == 0 && migrated.totalTokensTracked > 0 {
                let retro = Int(Double(migrated.totalTokensTracked) / 1_000_000.0 * ProgressionConfig.coinsPerMillionTokens)
                if retro > 0 {
                    migrated.coins += retro
                    migrated.totalCoinsEarned += retro
                }
            }
            // Backfill Seen Pokédex entries from already-cached friend parties
            for f in migrated.friends {
                if let prof = f.cachedProfile {
                    for rpet in prof.roaming {
                        migrated.seenSpeciesIds.insert(rpet.speciesId)
                    }
                }
            }
            // Migrate legacy 1-use nextEggShinyBoost into 1 permanent Shiny Charm
            if migrated.nextEggShinyBoost {
                migrated.inventory.shinyCharms = max(migrated.inventory.shinyCharms, 1)
                migrated.nextEggShinyBoost = false
            }
            migrated.repairFusions()
            self.state = migrated
            L10n.currentLanguage = migrated.settings.language
        } else {
            var initial = PersistedState()
            L10n.currentLanguage = initial.settings.language
            // Welcome starter hatch so the desktop immediately has 1 adorable companion on first launch!
            let roll = PokemonCatalog.shared.rollRandomHatch()
            let starter = OwnedPokemon(
                id: UUID(),
                speciesId: roll.species.id,
                isShiny: roll.isShiny,
                hatchedAt: Date(),
                growthEP: 0,
                isRoaming: true
            )
            initial.owned = [starter]
            initial.discoveredSpeciesIds.insert(roll.species.id)
            if roll.isShiny {
                initial.discoveredShinyIds.insert(roll.species.id)
            }
            initial.egg = .fresh()
            initial.lastTickDate = Date()
            self.state = initial
            saveNow()
            pushEvent(L(
                "첫 파트너 \(roll.species.nameKo)\(roll.isShiny ? " ✨(이로치!)" : "")가 합류했어요!",
                "Your starter \(roll.species.nameEn)\(roll.isShiny ? " ✨(Shiny!)" : "") joined!"
            ))
        }
        // Whatever changes the Pokémon, friends get to see it. `state` changes all the time, so it is looked at once a second.
        partyWatch = $state
            .throttle(for: .seconds(1), scheduler: DispatchQueue.main, latest: true)
            .map { $0.owned.map(PokemonLook.init) }
            .removeDuplicates()
            .dropFirst()
            .sink { [weak self] _ in MainActor.assumeIsolated { self?.publishLater(Self.publishDelay) } }
    }

    /// What friends notice at once. Levels follow with the next check.
    private struct PokemonLook: Equatable {
        let speciesId: Int, formId: String?, isShiny: Bool, isRoaming: Bool

        init(_ pet: OwnedPokemon) {
            (speciesId, formId, isShiny, isRoaming) = (pet.speciesId, pet.activeFormId, pet.isShiny, pet.isRoaming)
        }
    }

    private static let publishDelay = 2.0  // Several changes in a row go up together
    static var publishRetry = 60.0  // The tests do not wait that long

    private func publishLater(_ seconds: Double) {
        publishItem?.cancel()
        let item = DispatchWorkItem { [weak self] in MainActor.assumeIsolated { self?.publishMyProfile(force: false) } }
        publishItem = item
        DispatchQueue.main.asyncAfter(deadline: .now() + seconds, execute: item)
    }

    var roamingPokemon: [OwnedPokemon] {
        state.owned.filter { $0.isRoaming }
    }

    var todayTotalTokens: Int64 {
        todayClaudeTokens + todayAntigravityTokens + todayCodexTokens
            + todayGeminiCliTokens + todayOpenCodeTokens + todayCursorTokens
    }

    func applyTimeTick(now: Date = Date()) {
        let elapsed = now.timeIntervalSince(state.lastTickDate)
        guard elapsed > 0 else { return }
        state.lastTickDate = now

        let cappedSeconds = min(elapsed, ProgressionConfig.maxOfflineCatchupHours * 3600.0)
        state.totalTimeSeconds += cappedSeconds

        let hours = cappedSeconds / 3600.0
        let ep = hours * ProgressionConfig.epPerHour * state.settings.growthPace
        earnCoins(hours * ProgressionConfig.coinsPerHour * state.settings.growthPace)

        // Roaming Pokémon slowly build friendship over time (~2/hr -> ~2 days to 100)
        let friendGain = hours * ProgressionConfig.friendshipPerHour * state.settings.growthPace
        if friendGain > 0 {
            for idx in state.owned.indices where state.owned[idx].isRoaming {
                if state.owned[idx].friendship < 100.0 {
                    state.owned[idx].friendship = min(100.0, state.owned[idx].friendship + friendGain)
                }
                checkEvolution(at: idx)
            }
        }

        guard ep > 0 else { return }

        addProgressEP(ep)
    }

    /// Called when the user pets a roaming Pokémon with the mouse (+2 friendship, 60s cooldown handled by overlay).
    func recordPetting(petId: UUID) {
        guard let idx = state.owned.firstIndex(where: { $0.id == petId }) else { return }
        guard state.owned[idx].friendship < 100.0 else { return }
        state.owned[idx].friendship = min(100.0, state.owned[idx].friendship + ProgressionConfig.friendshipPerPetting)
        checkEvolution(at: idx)
        scheduleSave()
    }

    /// Called as a Pokémon walks across the desktop (~1 step per 48pt walked).
    func recordWalkSteps(petId: UUID, steps: Int) {
        guard steps > 0, let idx = state.owned.firstIndex(where: { $0.id == petId }) else { return }
        state.owned[idx].stepsWalked += steps
        checkEvolution(at: idx)
        scheduleSave()
    }

    func applyTokenSnapshot(_ result: TokenScanResult) {
        self.todayClaudeTokens = result.claudeToday
        self.todayAntigravityTokens = result.antigravityToday
        self.todayCodexTokens = result.codexToday
        self.todayGeminiCliTokens = result.geminiCliToday
        self.todayOpenCodeTokens = result.openCodeToday
        self.todayCursorTokens = result.cursorToday
        self.lastTokenScanDate = Date()

        if !state.tokenBaseline.initialized {
            state.tokenBaseline = TokenBaseline(
                dayKey: result.dayKey,
                claudeCodeToday: result.claudeToday,
                antigravityToday: result.antigravityToday,
                codexToday: result.codexToday,
                geminiCliToday: result.geminiCliToday,
                openCodeToday: result.openCodeToday,
                cursorToday: result.cursorToday,
                initialized: true
            )
            scheduleSave()
            return
        }

        let sameDay = (state.tokenBaseline.dayKey == result.dayKey)
        func calcDelta(_ cur: Int64, _ prev: Int64) -> Int64 {
            sameDay ? max(0, cur - prev) : max(0, cur)
        }

        let totalDelta =
            calcDelta(result.claudeToday, state.tokenBaseline.claudeCodeToday)
            + calcDelta(result.antigravityToday, state.tokenBaseline.antigravityToday)
            + calcDelta(result.codexToday, state.tokenBaseline.codexToday)
            + calcDelta(result.geminiCliToday, state.tokenBaseline.geminiCliToday)
            + calcDelta(result.openCodeToday, state.tokenBaseline.openCodeToday)
            + calcDelta(result.cursorToday, state.tokenBaseline.cursorToday)

        state.tokenBaseline.dayKey = result.dayKey
        state.tokenBaseline.claudeCodeToday = result.claudeToday
        state.tokenBaseline.antigravityToday = result.antigravityToday
        state.tokenBaseline.codexToday = result.codexToday
        state.tokenBaseline.geminiCliToday = result.geminiCliToday
        state.tokenBaseline.openCodeToday = result.openCodeToday
        state.tokenBaseline.cursorToday = result.cursorToday

        guard totalDelta > 0 else {
            scheduleSave()
            return
        }
        state.totalTokensTracked += totalDelta

        let tokenEP = Double(totalDelta) / 1_000_000 * ProgressionConfig.epPerMillionTokens * state.settings.growthPace
        let tokenCoins = (Double(totalDelta) / 1_000_000.0) * ProgressionConfig.coinsPerMillionTokens
        earnCoins(tokenCoins)
        addProgressEP(tokenEP, fromTokens: true)
        onTokensGained?(totalDelta)
    }

    private func earnCoins(_ amount: Double) {
        guard amount > 0 else { return }
        state.coinRemainder += amount
        let whole = Int(state.coinRemainder.rounded(.down))
        if whole > 0 {
            state.coinRemainder -= Double(whole)
            state.coins += whole
            state.totalCoinsEarned += whole
        }
    }

    private func addProgressEP(_ amount: Double, fromTokens: Bool = false, eggOnly: Bool = false) {
        guard amount.isFinite, amount > 0 else { return }
        var remaining = amount
        // Split at hatch boundaries so a new party member only shares subsequent EP.
        while remaining > 0 {
            let needed = max(0, state.egg.targetEP - state.egg.currentEP)
            let chunk = min(remaining, needed)
            state.egg.currentEP += chunk
            if fromTokens {
                state.egg.tokenContributedEP += chunk
            } else {
                state.egg.timeContributedEP += chunk
            }
            if !eggOnly { advanceParty(by: chunk) }
            remaining -= chunk
            if chunk < needed { break }
            if state.settings.manualHatchAndEvo {
                queuePendingEgg()
            } else {
                hatchEgg()
            }
        }
        scheduleSave()
    }

    private func advanceParty(by partyTotalEP: Double) {
        let activeIndices = state.owned.indices.filter { idx in
            state.owned[idx].isRoaming && !state.owned[idx].isMastered
        }
        let openSlots = max(0, state.settings.maxRoamingCount - roamingPokemon.count)
        let pendingBankCount = min(openSlots, state.pendingEggs.count)
        let totalSharers = activeIndices.count + pendingBankCount
        if totalSharers > 0 && partyTotalEP > 0 {
            let shareFactor = 1.0 / sqrt(Double(totalSharers))
            let perPetEP = partyTotalEP * shareFactor

            for idx in activeIndices {
                state.owned[idx].growthEP += perPetEP
                checkEvolution(at: idx)
                checkLv100MasteryReward(at: idx)
            }
            if pendingBankCount > 0 {
                for pIdx in 0..<pendingBankCount {
                    state.pendingEggs[pIdx].storedEP += perPetEP
                }
            }
        }
        // Grant retroactive Lv.100 coin reward once for any already-Lv.100 Pokémon
        for idx in state.owned.indices where !state.owned[idx].masteryRewardClaimed && state.owned[idx].level >= 100 {
            checkLv100MasteryReward(at: idx)
        }

    }

    private func queuePendingEgg() {
        let pending = PendingEgg(
            shinyBoosted: state.nextEggShinyBoost,
            rareBoosted: state.nextEggRareBoost,
            storedEP: 0
        )
        state.nextEggShinyBoost = false
        state.nextEggRareBoost = false
        state.pendingEggs.append(pending)

        state.egg = .fresh()

        pushEvent(L(
            "🥚 알 부화 준비 완료! 팝오버에서 직접 부화시켜 보세요! (대기 \(state.pendingEggs.count)개)",
            "🥚 An Egg is ready to hatch! Click to watch it hatch! (\(state.pendingEggs.count) ready)"
        ))
        onOverlayConfigChanged?()
        saveNow()
    }

    /// Current permanent Shiny denominator based on passive Shiny Charms (0..4 -> 256, 128, 64, 32, 16).
    var currentShinyOddsDenominator: Int {
        let stacks = min(max(state.inventory.shinyCharms, 0), 4)
        return max(16, 256 >> stacks)
    }

    /// Manually hatches the oldest pending egg, applying any banked EP earned while waiting, and opens the ceremony!
    @discardableResult
    func hatchPendingEgg() -> OwnedPokemon? {
        guard !state.pendingEggs.isEmpty else { return nil }
        let pending = state.pendingEggs.removeFirst()
        let shinyOdds = pending.shinyBoosted ? min(16, currentShinyOddsDenominator) : currentShinyOddsDenominator
        let rareBoost = pending.rareBoosted

        let roll = PokemonCatalog.shared.rollRandomHatch(
            shinyOdds: shinyOdds,
            rareBoost: rareBoost,
            discoveredIds: state.discoveredSpeciesIds
        )
        let shouldRoam = roamingPokemon.count < state.settings.maxRoamingCount

        let pet = OwnedPokemon(
            id: UUID(),
            speciesId: roll.species.id,
            isShiny: roll.isShiny,
            hatchedAt: Date(),
            growthEP: pending.storedEP,
            isRoaming: shouldRoam
        )
        let insertIndex = state.owned.isEmpty ? 0 : 1
        state.owned.insert(pet, at: insertIndex)
        state.discoveredSpeciesIds.insert(roll.species.id)
        if roll.isShiny {
            state.discoveredShinyIds.insert(roll.species.id)
        }

        let baseBonus = roll.isShiny ? ProgressionConfig.shinyHatchCoinBonus : ProgressionConfig.hatchCoinBonus
        let dupBonus = roll.isDuplicate ? roll.species.rarity.duplicateHatchCoinBonus : 0
        let bonus = baseBonus + dupBonus
        earnCoins(Double(bonus))

        let shinyTag = roll.isShiny ? L(" ✨이로치", " ✨Shiny") : ""
        let dupTag = roll.isDuplicate ? L(" (중복 보너스)", " (Dup Bonus)") : ""
        let rarityTag: String
        switch roll.species.rarity {
        case .legendary: rarityTag = L(" 🌟전설!", " 🌟Legendary!")
        case .epic: rarityTag = L(" 💜에픽!", " 💜Epic!")
        default: rarityTag = ""
        }
        pushEvent(L(
            "알에서 \(roll.species.nameKo)\(shinyTag) 부화!\(rarityTag)\(dupTag) (+🪙\(bonus))",
            "\(roll.species.nameEn)\(shinyTag) hatched!\(rarityTag)\(dupTag) (+🪙\(bonus))"
        ))
        addDiary(
            icon: "🥚",
            messageKo: "알에서 \(roll.species.nameKo)(\(pet.nature.nameKo))\(roll.isShiny ? " ✨이로치" : "")가 태어났어요!\(roll.isDuplicate ? " (중복 +🪙\(dupBonus))" : "")",
            messageEn: "\(roll.species.nameEn) (\(pet.nature.nameEn))\(roll.isShiny ? " ✨Shiny" : "") hatched!\(roll.isDuplicate ? " (Dup +🪙\(dupBonus))" : "")"
        )
        ceremonyStartedAt = Date()
        activeCeremony = .hatch(pet: pet, species: roll.species, coinBonus: bonus)
        onPokemonHatched?(pet, roll.species)
        onOverlayConfigChanged?()
        saveNow()
        return pet
    }

    private func hatchEgg() {
        let shinyOdds = currentShinyOddsDenominator
        let rareBoost = state.nextEggRareBoost
        state.nextEggShinyBoost = false
        state.nextEggRareBoost = false

        let roll = PokemonCatalog.shared.rollRandomHatch(
            shinyOdds: shinyOdds,
            rareBoost: rareBoost,
            discoveredIds: state.discoveredSpeciesIds
        )
        let shouldRoam = roamingPokemon.count < state.settings.maxRoamingCount

        let pet = OwnedPokemon(
            id: UUID(),
            speciesId: roll.species.id,
            isShiny: roll.isShiny,
            hatchedAt: Date(),
            growthEP: 0,
            isRoaming: shouldRoam
        )
        let insertIndex = state.owned.isEmpty ? 0 : 1
        state.owned.insert(pet, at: insertIndex)
        state.discoveredSpeciesIds.insert(roll.species.id)
        if roll.isShiny {
            state.discoveredShinyIds.insert(roll.species.id)
        }

        let baseBonus = roll.isShiny ? ProgressionConfig.shinyHatchCoinBonus : ProgressionConfig.hatchCoinBonus
        let dupBonus = roll.isDuplicate ? roll.species.rarity.duplicateHatchCoinBonus : 0
        let bonus = baseBonus + dupBonus
        earnCoins(Double(bonus))

        state.egg = .fresh()

        let shinyTag = roll.isShiny ? L(" ✨이로치", " ✨Shiny") : ""
        let rarityTag: String
        switch roll.species.rarity {
        case .legendary: rarityTag = L(" 🌟전설!", " 🌟Legendary!")
        case .epic: rarityTag = L(" 💜에픽!", " 💜Epic!")
        default: rarityTag = ""
        }
        pushEvent(L(
            "알에서 \(roll.species.nameKo)\(shinyTag) 부화!\(rarityTag) (+🪙\(bonus))",
            "\(roll.species.nameEn)\(shinyTag) hatched!\(rarityTag) (+🪙\(bonus))"
        ))
        addDiary(
            icon: "🥚",
            messageKo: "알에서 \(roll.species.nameKo)(\(pet.nature.nameKo))\(roll.isShiny ? " ✨이로치" : "")가 태어났어요!",
            messageEn: "\(roll.species.nameEn) (\(pet.nature.nameEn))\(roll.isShiny ? " ✨Shiny" : "") hatched from an Egg!"
        )
        onPokemonHatched?(pet, roll.species)
        onOverlayConfigChanged?()
        saveNow()
    }

    /// Returns the first eligible auto-evolution whose condition is currently satisfied (for manual ceremony button).
    func readyAutoEvolution(for pet: OwnedPokemon, now: Date = Date()) -> PokemonEvolution? {
        if pet.isHoldingEverstone || isInTrade(pet.id) { return nil }
        guard let sp = PokemonCatalog.shared.species(id: pet.speciesId) else { return nil }
        return sp.eligibleAutoEvolutions(for: pet.gender).first { evo in
            guard evo.matchesTimeOfDay(now) else { return false }
            switch evo.kind {
            case .level:
                guard let reqLvl = evo.level else { return false }
                return pet.growthEP >= PokemonCatalog.shared.epThreshold(for: sp.id, level: reqLvl)
            case .friendship:
                return pet.friendship >= 100.0
            case .walk:
                return pet.stepsWalked >= (evo.steps ?? 1000)
            case .item:
                return false
            }
        }
    }

    var hasAnyReadyEvolution: Bool {
        state.owned.contains { readyAutoEvolution(for: $0) != nil }
    }

    @discardableResult
    func triggerManualEvolution(for petId: UUID) -> Bool {
        guard let idx = state.owned.firstIndex(where: { $0.id == petId }),
              let oldSpecies = PokemonCatalog.shared.species(id: state.owned[idx].speciesId) else {
            return false
        }
        let pet = state.owned[idx]
        guard !pet.isHoldingEverstone, !isInTrade(petId) else { return false }
        let now = Date()
        let candidates = oldSpecies.eligibleAutoEvolutions(for: pet.gender).filter { evo in
            guard evo.matchesTimeOfDay(now) else { return false }
            switch evo.kind {
            case .level:
                guard let reqLvl = evo.level else { return false }
                return pet.growthEP >= PokemonCatalog.shared.epThreshold(for: oldSpecies.id, level: reqLvl)
            case .friendship:
                return pet.friendship >= 100.0
            case .walk:
                return pet.stepsWalked >= (evo.steps ?? 1000)
            case .item:
                return false
            }
        }
        guard let chosen = candidates.randomElement(),
              let newSpecies = PokemonCatalog.shared.species(id: chosen.toId) else {
            return false
        }
        performEvolution(at: idx, from: oldSpecies, to: newSpecies, reason: chosen.method, showCeremony: true)
        return true
    }

    private func checkEvolution(at idx: Int) {
        if state.settings.manualHatchAndEvo { return }
        guard state.owned.indices.contains(idx) else { return }
        let now = Date()
        var hops = 0
        while hops < 3 {
            let pet = state.owned[idx]
            if pet.isHoldingEverstone || isInTrade(pet.id) { break }
            guard let oldSpecies = PokemonCatalog.shared.species(id: pet.speciesId) else { break }

            let candidates = oldSpecies.eligibleAutoEvolutions(for: pet.gender).filter { evo in
                guard evo.matchesTimeOfDay(now) else { return false }
                switch evo.kind {
                case .level:
                    guard let reqLvl = evo.level else { return false }
                    let threshold = PokemonCatalog.shared.epThreshold(for: oldSpecies.id, level: reqLvl)
                    return pet.growthEP >= threshold
                case .friendship:
                    return pet.friendship >= 100.0
                case .walk:
                    return pet.stepsWalked >= (evo.steps ?? 1000)
                case .item:
                    return false
                }
            }

            guard let chosen = candidates.randomElement(),
                  let newSpecies = PokemonCatalog.shared.species(id: chosen.toId) else {
                break
            }

            performEvolution(at: idx, from: oldSpecies, to: newSpecies, reason: chosen.method, showCeremony: false)
            hops += 1
        }
    }

    func performEvolution(at idx: Int, from oldSpecies: PokemonSpecies, to newSpecies: PokemonSpecies, reason: String, showCeremony: Bool = false) {
        state.owned[idx].speciesId = newSpecies.id
        state.owned[idx].activeFormId = nil
        state.discoveredSpeciesIds.insert(newSpecies.id)
        if state.owned[idx].isShiny {
            state.discoveredShinyIds.insert(newSpecies.id)
        }
        earnCoins(Double(ProgressionConfig.evolutionCoinBonus))

        pushEvent(L(
            "✨ \(oldSpecies.nameKo) → \(newSpecies.nameKo) 진화! (\(reason), +🪙\(ProgressionConfig.evolutionCoinBonus))",
            "✨ \(oldSpecies.nameEn) → \(newSpecies.nameEn) evolved! (\(reason), +🪙\(ProgressionConfig.evolutionCoinBonus))"
        ))
        addDiary(
            icon: "✨",
            messageKo: "\(oldSpecies.nameKo)이(가) \(newSpecies.nameKo)(으)로 진화했어요!",
            messageEn: "\(oldSpecies.nameEn) evolved into \(newSpecies.nameEn)!"
        )
        if showCeremony {
            ceremonyStartedAt = Date()
            activeCeremony = .evolution(
                pet: state.owned[idx],
                oldSpecies: oldSpecies,
                newSpecies: newSpecies,
                coinBonus: ProgressionConfig.evolutionCoinBonus
            )
        }
        onPokemonEvolved?(state.owned[idx], oldSpecies, newSpecies)
        onOverlayConfigChanged?()
        saveNow()
    }

    // MARK: - Evolution Shop (Stones, Linking Cord, Dedicated Items)

    @discardableResult
    func buyEvoItem(_ itemId: String) -> Bool {
        let key = PokemonCatalog.keyItems.first { $0.id == itemId }
        guard let def = PokemonCatalog.evoItemById[itemId] ?? key,
              state.coins >= def.price, key == nil || state.inventory.count(of: itemId) == 0 else {
            return false
        }
        state.coins -= def.price
        state.inventory.evoItems[itemId, default: 0] += 1
        pushEvent(L("🪙 \(def.nameKo) 구매! (-\(def.price))", "🪙 Bought \(def.nameEn)! (-\(def.price))"))
        saveNow()
        return true
    }

    @discardableResult
    func sellEvoItem(_ itemId: String) -> Int? {
        guard let def = PokemonCatalog.evoItemById[itemId],
              state.inventory.count(of: itemId) > 0 else {
            return nil
        }
        let refund = max(1, def.price / 2)
        state.inventory.evoItems[itemId] = max(0, state.inventory.count(of: itemId) - 1)
        earnCoins(Double(refund))
        pushEvent(L("🪙 \(def.nameKo) 판매! (+\(refund))", "🪙 Sold \(def.nameEn)! (+\(refund))"))
        saveNow()
        return refund
    }

    @discardableResult
    func sellShopItem(_ item: ShopItem) -> Int? {
        let refund = max(1, item.price / 2)
        switch item {
        case .megaStone:
            guard state.inventory.megaStones > 0 else { return nil }
            state.inventory.megaStones -= 1
        case .maxSoup:
            guard state.inventory.maxSoups > 0 else { return nil }
            state.inventory.maxSoups -= 1
        case .rareCandy:
            guard state.inventory.rareCandies > 0 else { return nil }
            state.inventory.rareCandies -= 1
        case .everstone:
            guard state.inventory.everstones > 0 else { return nil }
            state.inventory.everstones -= 1
        case .shinyCharm, .rareEggCharm, .rotoHatch, .explorerKit:
            return nil
        }
        earnCoins(Double(refund))
        pushEvent(L("🪙 \(item.nameKo) 판매! (+\(refund))", "🪙 Sold \(item.nameEn)! (+\(refund))"))
        saveNow()
        return refund
    }

    @discardableResult
    func useEvoItem(on petId: UUID, evolution: PokemonEvolution) -> Bool {
        guard evolution.kind == .item,
              let itemId = evolution.itemId,
              state.inventory.count(of: itemId) > 0,
              let idx = state.owned.firstIndex(where: { $0.id == petId }),
              let oldSpecies = PokemonCatalog.shared.species(id: state.owned[idx].speciesId),
              let newSpecies = PokemonCatalog.shared.species(id: evolution.toId),
              evolution.matchesGender(state.owned[idx].gender), !isInTrade(petId) else {
            return false
        }

        state.inventory.evoItems[itemId] = max(0, state.inventory.count(of: itemId) - 1)
        // If holding Everstone, safely return it to inventory on explicit manual item evolution
        if state.owned[idx].isHoldingEverstone {
            state.owned[idx].isHoldingEverstone = false
            state.inventory.everstones += 1
        }
        let itemName = PokemonCatalog.evoItemById[itemId]?.displayName ?? evolution.method
        performEvolution(at: idx, from: oldSpecies, to: newSpecies, reason: itemName, showCeremony: state.settings.manualHatchAndEvo)
        return true
    }

    /// Returns Evolution Shop items currently usable by at least one owned Pokémon (matching species + gender).
    func recommendedEvoItemsForOwned() -> [EvoShopItemDef] {
        var neededIds: Set<String> = []
        for pet in state.owned {
            guard let sp = PokemonCatalog.shared.species(id: pet.speciesId) else { continue }
            for evo in sp.eligibleItemEvolutions(for: pet.gender) {
                if let itemId = evo.itemId {
                    neededIds.insert(itemId)
                }
            }
        }
        return PokemonCatalog.allEvoItems.filter { neededIds.contains($0.id) }
    }

    // MARK: - Gimmighoul Coin Shop & Special Forms

    var rotoHatchesLeft: Int {
        let isToday = state.rotoHatchDay == Self.miniGameDayFormatter.string(from: Date())
        return max(0, ProgressionConfig.rotoHatchesPerDay - (isToday ? max(0, state.rotoHatchCount) : 0))
    }

    /// The third team costs more than the second.
    func price(of item: ShopItem) -> Int {
        let prices = ProgressionConfig.explorerKitPrices
        return item == .explorerKit ? prices[min(expeditionSlots, prices.count) - 1] : item.price
    }

    @discardableResult
    func buyItem(_ item: ShopItem) -> Bool {
        let price = price(of: item)
        guard state.coins >= price else { return false }
        switch item {
        case .megaStone:
            state.coins -= price
            state.inventory.megaStones += 1
        case .maxSoup:
            state.coins -= price
            state.inventory.maxSoups += 1
        case .rareCandy:
            state.coins -= price
            state.inventory.rareCandies += 1
        case .everstone:
            state.coins -= price
            state.inventory.everstones += 1
        case .shinyCharm:
            guard state.inventory.shinyCharms < 4 else { return false }
            state.coins -= price
            state.inventory.shinyCharms += 1
        case .rareEggCharm:
            guard !state.nextEggRareBoost else { return false }
            state.coins -= price
            state.nextEggRareBoost = true
        case .rotoHatch:
            guard rotoHatchesLeft > 0 else { return false }
            state.coins -= price
            state.rotoHatchCount = ProgressionConfig.rotoHatchesPerDay - rotoHatchesLeft + 1
            state.rotoHatchDay = Self.miniGameDayFormatter.string(from: Date())
            addProgressEP(state.egg.targetEP * ProgressionConfig.rotoHatchShare, eggOnly: true)
        case .explorerKit:
            guard expeditionSlots <= ProgressionConfig.explorerKitPrices.count else { return false }
            state.coins -= price
            state.inventory.evoItems[ExpeditionDestination.kitId] = expeditionSlots
        }
        pushEvent(L("🪙 \(item.nameKo) 구매! (-\(price))", "🪙 Bought \(item.nameEn)! (-\(price))"))
        saveNow()
        return true
    }

    @discardableResult
    func unlockSpecialForm(petId: UUID, form: PokemonSpecialForm) -> Bool {
        guard let idx = state.owned.firstIndex(where: { $0.id == petId }) else { return false }
        guard !state.owned[idx].unlockedFormIds.contains(form.formId) else {
            setActiveForm(petId: petId, formId: form.formId)
            return true
        }
        guard !isInTrade(petId) else { return false }
        switch form.kind {
        case .mega:
            guard state.inventory.megaStones > 0 else { return false }
            state.inventory.megaStones -= 1
        case .gmax:
            guard state.inventory.maxSoups > 0 else { return false }
            state.inventory.maxSoups -= 1
        case .fusion, .change:
            return false  // They take a key item: see `fuse` and `changeForm`
        }
        state.owned[idx].unlockedFormIds.append(form.formId)
        state.owned[idx].activeFormId = form.formId
        let sp = PokemonCatalog.shared.species(id: state.owned[idx].speciesId)
        let formName = sp.map { form.displayName(for: $0) } ?? form.nameKo
        pushEvent(L(
            "\(form.kind.icon) \(form.nameKo) 해금!",
            "\(form.kind.icon) Unlocked \(formName)!"
        ))
        onPokemonTransformed?(state.owned[idx], form)
        onOverlayConfigChanged?()
        saveNow()
        return true
    }

    func setActiveForm(petId: UUID, formId: String?) {
        guard let idx = state.owned.firstIndex(where: { $0.id == petId }) else { return }
        if let formId {
            guard state.owned[idx].unlockedFormIds.contains(formId) else { return }
        }
        state.owned[idx].activeFormId = formId
        if formId != nil, let form = state.owned[idx].activeSpecialForm {
            onPokemonTransformed?(state.owned[idx], form)
        }
        onOverlayConfigChanged?()
        saveNow()
    }

    @discardableResult
    func useRareCandy(on petId: UUID) -> Bool {
        guard state.inventory.rareCandies > 0,
              let idx = state.owned.firstIndex(where: { $0.id == petId }) else {
            return false
        }
        guard !state.owned[idx].isMastered, !isInTrade(petId) else { return false }
        state.inventory.rareCandies -= 1
        let epJump = state.owned[idx].maxGrowthEP * (5.0 / 99.0)
        state.owned[idx].growthEP = min(state.owned[idx].growthEP + epJump, state.owned[idx].maxGrowthEP)
        state.owned[idx].friendship = min(100.0, state.owned[idx].friendship + ProgressionConfig.friendshipPerRareCandy)
        let name = state.owned[idx].displayName
        pushEvent(L(
            "🍬 \(name)에게 이상한사탕 사용! (Lv.\(state.owned[idx].level), 친밀도 +\(Int(ProgressionConfig.friendshipPerRareCandy)))",
            "🍬 Used Rare Candy on \(name)! (Lv.\(state.owned[idx].level), Bond +\(Int(ProgressionConfig.friendshipPerRareCandy)))"
        ))
        checkEvolution(at: idx)
        checkLv100MasteryReward(at: idx)
        onOverlayConfigChanged?()
        saveNow()
        return true
    }

    private func checkLv100MasteryReward(at idx: Int) {
        guard state.owned.indices.contains(idx),
              !state.owned[idx].masteryRewardClaimed,
              state.owned[idx].level >= 100,
              let sp = PokemonCatalog.shared.species(id: state.owned[idx].speciesId) else {
            return
        }
        state.owned[idx].masteryRewardClaimed = true
        let bonus = sp.rarity.masteryCoinBonus
        earnCoins(Double(bonus))
        pushEvent(L(
            "🏆 \(state.owned[idx].displayName) Lv.100 달성! [\(sp.rarity.label)] (+🪙\(bonus))",
            "🏆 \(state.owned[idx].displayName) reached Lv.100! [\(sp.rarity.label)] (+🪙\(bonus))"
        ))
        addDiary(
            icon: "🏆",
            messageKo: "\(sp.nameKo)이(가) Lv.100을 달성했어요! (+🪙\(bonus))",
            messageEn: "\(sp.nameEn) reached Lv.100! (+🪙\(bonus))"
        )
    }

    /// Equip or unequip an Everstone to prevent/resume evolution (unequipping returns it to inventory).
    @discardableResult
    func toggleEverstone(on petId: UUID) -> Bool {
        guard !isInTrade(petId), let idx = state.owned.firstIndex(where: { $0.id == petId }) else { return false }
        let name = state.owned[idx].displayName
        if state.owned[idx].isHoldingEverstone {
            state.owned[idx].isHoldingEverstone = false
            state.inventory.everstones += 1
            pushEvent(L("\(name)의 변함없는돌 해제 (회수)", "Removed Everstone from \(name)"))
            checkEvolution(at: idx)
        } else {
            guard state.inventory.everstones > 0 else { return false }
            state.inventory.everstones -= 1
            state.owned[idx].isHoldingEverstone = true
            pushEvent(L("\(name)에게 변함없는돌 장착 (진화 잠금)", "Equipped Everstone on \(name) (evo locked)"))
        }
        onOverlayConfigChanged?()
        saveNow()
        return true
    }

    /// Canon Easter Egg: evolve Gimmighoul (#999) into Gholdengo (#1000) with 999 Gimmighoul Coins!
    @discardableResult
    func evolveGimmighoulWith999Coins(petId: UUID) -> Bool {
        guard state.coins >= 999,
              let idx = state.owned.firstIndex(where: { $0.id == petId }),
              state.owned[idx].speciesId == 999, !isInTrade(petId),
              let oldSp = PokemonCatalog.shared.species(id: 999),
              let newSp = PokemonCatalog.shared.species(id: 1000) else {
            return false
        }
        state.coins -= 999
        state.owned[idx].speciesId = 1000
        state.owned[idx].activeFormId = nil
        state.discoveredSpeciesIds.insert(1000)
        if state.owned[idx].isShiny {
            state.discoveredShinyIds.insert(1000)
        }
        pushEvent(L("🪙999 모으령 → 타부자고 진화 달성!", "🪙999 Gimmighoul → Gholdengo evolved!"))
        onPokemonEvolved?(state.owned[idx], oldSp, newSp)
        onOverlayConfigChanged?()
        saveNow()
        return true
    }

    func toggleRoaming(for petId: UUID) {
        guard !isAway(petId) else { return }
        guard let idx = state.owned.firstIndex(where: { $0.id == petId }) else { return }
        if state.owned[idx].isRoaming {
            state.owned[idx].isRoaming = false
        } else {
            if roamingPokemon.count >= state.settings.maxRoamingCount {
                // Rest the oldest roaming Pokémon to make room
                if let oldestIdx = state.owned.indices.reversed().first(where: { state.owned[$0].isRoaming }) {
                    state.owned[oldestIdx].isRoaming = false
                }
            }
            state.owned[idx].isRoaming = true
        }
        onOverlayConfigChanged?()
        saveNow()
    }

    /// Promotes a Pokémon to the #1 lead slot (top of party + representative guest when visiting friends).
    func setLeadPokemon(_ petId: UUID) {
        guard !isAway(petId) else { return }
        guard let idx = state.owned.firstIndex(where: { $0.id == petId }) else { return }
        var pet = state.owned.remove(at: idx)
        if !pet.isRoaming {
            if roamingPokemon.count >= state.settings.maxRoamingCount {
                if let oldestIdx = state.owned.indices.reversed().first(where: { state.owned[$0].isRoaming }) {
                    state.owned[oldestIdx].isRoaming = false
                }
            }
            pet.isRoaming = true
        }
        state.owned.insert(pet, at: 0)
        pushEvent(L("⭐ \(pet.displayName)을(를) 대표 포켓몬으로 지정!", "⭐ Set \(pet.displayName) as Lead Pokémon!"))
        onOverlayConfigChanged?()
        saveNow()
    }

    /// Sends a Pokémon to the Professor in exchange for Gimmighoul Coins (returns held Everstone if any).
    /// Requires at least 2 owned Pokémon and that the target is not currently on an expedition.
    @discardableResult
    func sendToProfessor(petId: UUID) -> Int? {
        guard state.owned.count > 1,
              !isOnExpedition(petId), !isInTrade(petId), !isFused(petId),
              let idx = state.owned.firstIndex(where: { $0.id == petId }),
              let sp = PokemonCatalog.shared.species(id: state.owned[idx].speciesId) else {
            return nil
        }
        let pet = state.owned.remove(at: idx)
        if pet.isHoldingEverstone {
            state.inventory.everstones += 1
        }
        let refund = sp.rarity.releaseCoinRefund * (pet.isShiny ? 2 : 1)
        earnCoins(Double(refund))
        pushEvent(L(
            "🧪 \(pet.displayName)을(를) 박사님께 보냈어요! (+🪙\(refund))",
            "🧪 Sent \(pet.displayName) to the Professor! (+🪙\(refund))"
        ))
        addDiary(
            icon: "🧪",
            messageKo: "\(sp.nameKo)을(를) 박사님께 보냈어요. (+🪙\(refund))",
            messageEn: "Sent \(sp.nameEn) to the Professor. (+🪙\(refund))"
        )
        onOverlayConfigChanged?()
        saveNow()
        return refund
    }

    func toggleBossKey() {
        state.settings.isHiddenByBossKey.toggle()
        onOverlayConfigChanged?()
        saveNow()
    }

    func updateSettings(_ mutate: (inout AppSettings) -> Void) {
        mutate(&state.settings)
        L10n.currentLanguage = state.settings.language
        // Enforce max roaming count if lowered
        var roamingCount = 0
        for idx in state.owned.indices {
            if state.owned[idx].isRoaming {
                roamingCount += 1
                if roamingCount > state.settings.maxRoamingCount {
                    state.owned[idx].isRoaming = false
                }
            }
        }
        onOverlayConfigChanged?()
        scheduleSave()
    }

    func pushEvent(_ message: String) {
        recentEvents.insert(RecentEvent(message: message, date: Date()), at: 0)
        if recentEvents.count > 12 {
            recentEvents = Array(recentEvents.prefix(12))
        }
    }

    // MARK: - Adventure Diary

    func addDiary(icon: String, messageKo: String, messageEn: String) {
        let entry = DiaryEntry(icon: icon, messageKo: messageKo, messageEn: messageEn)
        state.diary.insert(entry, at: 0)
        if state.diary.count > 40 {
            state.diary = Array(state.diary.prefix(40))
        }
        scheduleSave()
    }

    /// Logs charming desktop social interactions (co-nap, playful chase) at most once every 15 minutes.
    func recordSocialInteractionDiary(icon: String, messageKo: String, messageEn: String) {
        let now = Date()
        guard now.timeIntervalSince(lastSocialDiaryTime) >= 900 else { return }
        lastSocialDiaryTime = now
        addDiary(icon: icon, messageKo: messageKo, messageEn: messageEn)
    }

    // MARK: - Boxed Pokémon Expeditions

    func isOnExpedition(_ petId: UUID) -> Bool {
        state.expeditions.contains { $0.pokemonIds.contains(petId) }
    }

    /// How many teams can be out at once. The kits are kept with the key items, which older versions leave alone.
    var expeditionSlots: Int {
        1 + min(max(state.inventory.count(of: ExpeditionDestination.kitId), 0), ProgressionConfig.explorerKitPrices.count)
    }

    func hasExpedition(to destinationId: String) -> Bool {
        state.expeditions.contains { $0.destinationId == destinationId }
    }

    var expeditionEligiblePokemon: [OwnedPokemon] {
        state.owned.filter { !$0.isRoaming && !isAway($0.id) && !isInTrade($0.id) }
    }

    /// How many of these Pokémon share a type with the destination.
    func expeditionTypeMatches(_ dest: ExpeditionDestination, petIds: [UUID]) -> Int {
        state.owned.filter { pet in
            petIds.contains(pet.id) && (PokemonCatalog.shared.species(id: pet.speciesId).map(dest.matches) ?? false)
        }.count
    }

    @discardableResult
    func startExpedition(destinationId: String, pokemonIds: [UUID]) -> Bool {
        guard state.expeditions.count < expeditionSlots, !hasExpedition(to: destinationId),
              let dest = ExpeditionDestination.byId[destinationId] else {
            return false
        }
        let validIds = pokemonIds.prefix(3).filter { id in
            state.owned.contains(where: { $0.id == id && !$0.isRoaming }) && !isInTrade(id) && !isAway(id)
        }
        guard !validIds.isEmpty else { return false }

        let now = Date().timeIntervalSince1970
        state.expeditions.append(ActiveExpedition(
            id: UUID().uuidString,
            destinationId: dest.id,
            pokemonIds: Array(validIds),
            startedAt: now,
            endsAt: now + dest.durationSeconds
        ))
        let namesKo = validIds.compactMap { id in
            state.owned.first(where: { $0.id == id }).flatMap { PokemonCatalog.shared.species(id: $0.speciesId)?.nameKo }
        }
        let namesEn = validIds.compactMap { id in
            state.owned.first(where: { $0.id == id }).flatMap { PokemonCatalog.shared.species(id: $0.speciesId)?.nameEn }
        }
        let partyKo = namesKo.joined(separator: ", ")
        let partyEn = namesEn.joined(separator: ", ")
        addDiary(
            icon: "🎒",
            messageKo: "\(partyKo)이(가) \(dest.nameKo) 탐험을 떠났어요! (\(dest.durationLabel))",
            messageEn: "\(partyEn) departed for \(dest.nameEn)! (\(dest.durationLabel))"
        )
        saveNow()
        return true
    }

    /// Without an id, everyone comes back.
    func cancelExpedition(_ id: String? = nil) {
        guard state.expeditions.contains(where: { id == nil || $0.id == id }) else { return }
        state.expeditions.removeAll { id == nil || $0.id == id }
        saveNow()
    }

    @discardableResult
    func claimExpeditionReward(_ id: String? = nil) -> ExpeditionClaimResult? {
        guard let exp = state.expeditions.first(where: { $0.isComplete() && (id == nil || $0.id == id) }),
              let dest = exp.destination else {
            return nil
        }

        let participants = exp.pokemonIds.compactMap { pid in
            state.owned.first(where: { $0.id == pid })
        }
        let partyCount = max(participants.count, 1)
        let typeMatches = expeditionTypeMatches(dest, petIds: exp.pokemonIds)
        let totalMult = ExpeditionDestination.coinMultiplier(
            rarities: participants.map { PokemonCatalog.shared.species(id: $0.speciesId)?.rarity ?? .common },
            averageLevel: Double(participants.reduce(0) { $0 + $1.level }) / Double(partyCount),
            typeMatches: typeMatches
        )

        let baseCoins = Double(Int.random(in: dest.minCoins...dest.maxCoins))
        let coinsEarned = max(10, Int((baseCoins * totalMult).rounded()))
        earnCoins(Double(coinsEarned))

        let eggBonus = (dest.eggEPBonus * (partyCount >= 3 ? 1.5 : (partyCount == 2 ? 1.35 : 1))).rounded()
        if eggBonus > 0 {
            addProgressEP(eggBonus)
        }

        let itemChance = dest.itemDropChance + ExpeditionDestination.typeItemBonus * Double(typeMatches)
        var evoItemEarned: String? = nil
        if Double.random(in: 0..<1) < itemChance, let picked = dest.possibleEvoItems.randomElement() {
            state.inventory.evoItems[picked, default: 0] += 1
            evoItemEarned = picked
        }

        let rareCandyEarned = Double.random(in: 0..<1) < dest.rareCandyChance
        if rareCandyEarned {
            state.inventory.rareCandies += 1
        }

        // Participants gain +10 friendship & +2,500 Growth EP for their adventure
        var namesDisplay: [String] = []
        var namesKo: [String] = []
        var namesEn: [String] = []
        for pid in exp.pokemonIds {
            if let idx = state.owned.firstIndex(where: { $0.id == pid }) {
                state.owned[idx].friendship = min(100.0, state.owned[idx].friendship + 10.0)
                if !state.owned[idx].isMastered {
                    state.owned[idx].growthEP += 2_500.0
                    checkEvolution(at: idx)
                    checkLv100MasteryReward(at: idx)
                }
                namesDisplay.append(state.owned[idx].displayName)
                if let sp = PokemonCatalog.shared.species(id: state.owned[idx].speciesId) {
                    namesKo.append(sp.nameKo)
                    namesEn.append(sp.nameEn)
                }
            }
        }
        state.expeditions.removeAll { $0.id == exp.id }

        var rewardPartsKo = ["🪙\(coinsEarned)"]
        var rewardPartsEn = ["🪙\(coinsEarned)"]
        if let itemId = evoItemEarned, let def = PokemonCatalog.evoItemById[itemId] {
            rewardPartsKo.append(def.nameKo)
            rewardPartsEn.append(def.nameEn)
        }
        if rareCandyEarned {
            rewardPartsKo.append("이상한사탕")
            rewardPartsEn.append("Rare Candy")
        }
        let partyKo = namesKo.isEmpty ? "포켓몬" : namesKo.joined(separator: ", ")
        let partyEn = namesEn.isEmpty ? "Pokémon" : namesEn.joined(separator: ", ")
        addDiary(
            icon: dest.icon,
            messageKo: "\(dest.nameKo) 탐험 완료! \(partyKo)이(가) \(rewardPartsKo.joined(separator: " · "))을(를) 가져왔어요!",
            messageEn: "\(dest.nameEn) complete! \(partyEn) brought back \(rewardPartsEn.joined(separator: " · "))!"
        )
        let result = ExpeditionClaimResult(
            destination: dest,
            coinsEarned: coinsEarned,
            eggEPBonus: eggBonus,
            rareCandyEarned: rareCandyEarned,
            evoItemIdEarned: evoItemEarned,
            participantNames: namesDisplay,
            typeMatches: typeMatches
        )
        lastExpeditionReward = result
        saveNow()
        return result
    }

    // MARK: - Mini-games & Desktop Events (rewards go through RewardManager)

    private static let miniGameDayFormatter: DateFormatter = {
        let df = DateFormatter()
        df.calendar = Calendar(identifier: .gregorian)
        df.locale = Locale(identifier: "en_US_POSIX")
        df.dateFormat = "yyyy-MM-dd"
        return df
    }()

    private var activeGameCoinsToday: Double {
        let today = Self.miniGameDayFormatter.string(from: Date())
        return state.miniGameStats.activeDayKey == today ? state.miniGameStats.activeCoinsToday : 0
    }

    /// Current payout rate of active mini-games (100 / 50 / 10) shown in the Home tab.
    var activeGameRatePercent: Int {
        MiniGameConfig.activeRatePercent(earnedToday: activeGameCoinsToday)
    }

    func recordMiniGameShown(_ key: String) {
        state.miniGameStats.records[key, default: MiniGameRecord()].shown += 1
        scheduleSave()
    }

    /// Pays a finished round and saves right away, so a crash can neither lose nor repeat the reward.
    /// Only `RewardManager` should call this (it guards against double payouts).
    func grantMiniGameReward(
        key: String,
        coins: Int,
        isActiveGame: Bool,
        reactionSeconds: Double?,
        score: Int
    ) -> Int {
        var stats = state.miniGameStats
        var paid = max(0, coins)
        if isActiveGame && paid > 0 {
            let before = activeGameCoinsToday
            stats.activeDayKey = Self.miniGameDayFormatter.string(from: Date())
            stats.activeCoinsToday = before + Double(paid)
            paid = MiniGameConfig.activePayout(earnedToday: before, amount: paid)
        }
        var record = stats.records[key] ?? MiniGameRecord()
        record.success += 1
        record.coins += paid
        record.best = max(record.best, score)
        if let reactionSeconds {
            record.reactionMsTotal += reactionSeconds * 1_000
        }
        stats.records[key] = record
        state.miniGameStats = stats
        earnCoins(Double(paid))
        saveNow()
        return paid
    }

    /// Rare fishing catch: a Rare Candy or an evolution stone goes into the existing inventory.
    func grantFishingItem() -> String {
        let name: String
        if Double.random(in: 0..<1) >= MiniGameConfig.fishingRareCandyShare,
           let slug = MiniGameConfig.fishingRareItems.randomElement(),
           let def = PokemonCatalog.evoItemById[slug] {
            state.inventory.evoItems[slug, default: 0] += 1
            name = def.displayName
        } else {
            state.inventory.rareCandies += 1
            name = ShopItem.rareCandy.displayName
        }
        saveNow()
        return name
    }

    func scheduleSave() {
        saveWorkItem?.cancel()
        let item = DispatchWorkItem { [weak self] in
            self?.saveNow()
        }
        saveWorkItem = item
        DispatchQueue.main.asyncAfter(deadline: .now() + 2.0, execute: item)
    }

    func saveNow() {
        saveWorkItem?.cancel()
        guard let data = try? JSONEncoder().encode(state) else { return }
        try? data.write(to: saveURL, options: .atomic)
    }

    // MARK: - Friends & Guest Visiting (Cross-Platform GitHub Secret Gist)

    /// Active guest visitors (max 3, 1 lead roaming Pokémon per visiting friend).
    var visitingGuests: [VisitingGuest] {
        var result: [VisitingGuest] = []
        for f in state.friends where f.isVisiting {
            guard let prof = f.cachedProfile, let lead = prof.roaming.first else { continue }
            result.append(VisitingGuest(friendId: f.id, friendNickname: prof.nickname, pet: lead))
            if result.count >= Self.maxVisitingGuests { break }
        }
        return result
    }

    func buildMyFriendProfile() -> FriendProfile {
        let nick = state.friendShare.nickname.trimmingCharacters(in: .whitespacesAndNewlines)
        let party = roamingPokemon.prefix(FriendProfile.maxRoaming)
        let partyIds = Set(party.map(\.id))
        let rest = state.owned.filter { !partyIds.contains($0.id) }.map(\.looks)
            .sorted { ($1.level, $0.speciesId) < ($0.level, $1.speciesId) }  // Highest level first
        return FriendProfile(
            version: 1,
            nickname: nick.isEmpty ? "트레이너" : nick,
            platform: "macos",
            updatedAt: Date().timeIntervalSince1970,
            discoveredCount: state.discoveredSpeciesIds.count,
            shinyCount: state.discoveredShinyIds.count,
            totalOwned: state.owned.count,
            roaming: party.map(\.looks),
            todayTokens: state.friendShare.shareTokens ? todayTotalTokens : nil,
            totalTokens: state.friendShare.shareTokens ? state.totalTokensTracked : nil,
            box: state.friendShare.shareBox == true ? FriendBoxCode.encode(rest) : nil,
            canTrade: true
        )
    }

    func updateFriendShareConfig(
        nickname: String,
        shareTokens: Bool? = nil,
        shareBox: Bool? = nil,
        token: String?
    ) {
        let cleanNick = nickname.trimmingCharacters(in: .whitespacesAndNewlines)
        state.friendShare.nickname = cleanNick.isEmpty ? "트레이너" : cleanNick
        if let shareTokens {
            state.friendShare.shareTokens = shareTokens
        }
        if let shareBox {
            state.friendShare.shareBox = shareBox
        }
        if let token {
            FriendSyncService.shared.saveToken(token)
        }
        saveNow()
    }

    #if DEBUG
    /// Set by scripts/run_dev.sh: a test save must never reach the friend server.
    static let isIsolatedDevRun = ProcessInfo.processInfo.environment["POKEROAM_DEV"] != nil
    #endif

    var mayUseFriendServer: Bool {
        #if DEBUG
        return !Self.isIsolatedDevRun || FriendSyncService.testServerURL != nil
        #else
        return true
        #endif
    }

    /// Runs at launch and every 10 minutes.
    func syncWithNetwork() {
        refreshAllFriends()
        publishMyProfile(force: false)
        syncTrades()
        emptyAbandonedProfiles()
        checkForAppUpdate()
    }

    /// The only way sharing turns on. Until then my profile never leaves this Mac.
    func startSharing() {
        state.friendShare.sharingEnabled = true
        state.friendShare.lastPublishedAt = nil  // The code is shown again once this upload has arrived
        saveNow()
        publishMyProfile()
    }

    func stopSharing() {
        state.friendShare.sharingEnabled = false
        // An upload that looked failed may still have arrived, so there is always something to clear
        if state.friendShare.lastPublishedAt == nil {
            state.friendShare.lastPublishedAt = Date().timeIntervalSince1970
        }
        saveNow()
        clearSharedProfile()
        openTrades.forEach { cancelTrade($0.id) }
        syncTrades()
    }

    /// Overwrites the server copy with an empty profile. Also for profiles that versions before 2.0 uploaded.
    func clearSharedProfile() {
        guard mayUseFriendServer, !state.friendShare.sharingEnabled else { return }
        guard !isPublishingProfile else {
            profileSyncQueued = true
            return
        }
        isPublishingProfile = true
        lastPublished = nil
        friendStatusMessage = L("서버의 프로필을 비우는 중…", "Clearing your profile on the server…")
        let code = state.friendShare.friendCode
        let secret = state.friendShare.deviceSecret
        Task {
            do {
                try await self.uploadEmptyProfile(code: code, secret: secret)
                if self.isMyProfile(code: code, secret: secret) { self.state.friendShare.lastPublishedAt = nil }
                self.friendStatusMessage = L("공유를 멈췄고 서버의 프로필도 비웠어요.", "Sharing is off, and your profile on the server is now empty.")
                self.saveNow()
            } catch {
                self.friendStatusMessage = L(
                    "공유는 멈췄지만 서버의 프로필을 비우지 못했어요. 인터넷 연결을 확인하고 다시 눌러 주세요.",
                    "Sharing is off, but your profile on the server could not be cleared. Check your connection and try again."
                )
            }
            self.profileSyncFinished()
        }
    }

    /// Empties the profiles left under earlier codes after a cloud save brought another one.
    /// Tried again at launch and every 10 minutes until the server has taken it.
    func emptyAbandonedProfiles() {
        abandonedLeft = state.friendShare.abandonedProfiles
        emptyNextAbandoned()
    }

    /// Sends one request and comes back here through `profileSyncFinished` for the next. The list is checked
    /// again before each one, because a cloud save may have brought a code back into use meanwhile.
    private func emptyNextAbandoned() {
        guard mayUseFriendServer, !isPublishingProfile else { return }
        abandonedLeft.removeAll { !state.friendShare.abandonedProfiles.contains($0) }
        guard !abandonedLeft.isEmpty else { return }
        let old = abandonedLeft.removeFirst()
        isPublishingProfile = true
        Task {
            if (try? await self.uploadEmptyProfile(code: old.code, secret: old.secret)) != nil {
                self.state.friendShare.abandonedProfiles.removeAll { $0 == old }
                self.saveNow()
            }
            self.friendStatusMessage = self.state.friendShare.abandonedProfiles.isEmpty
                ? L("전에 쓰던 코드의 프로필을 서버에서 비웠어요.", "The profile under your earlier code is now empty.")
                : L("전에 쓰던 코드의 프로필을 아직 비우지 못했어요.", "The profile under your earlier code could not be cleared yet.")
            self.profileSyncFinished()
        }
    }

    private func abandonProfile(code: String, secret: String) {
        let old = AbandonedProfile(code: code, secret: secret)
        guard code != state.friendShare.friendCode, !state.friendShare.abandonedProfiles.contains(old) else { return }
        state.friendShare.abandonedProfiles.append(old)
    }

    /// A cloud save restored while a request is running may have brought another code.
    private func isMyProfile(code: String, secret: String) -> Bool {
        state.friendShare.friendCode == code && state.friendShare.deviceSecret == secret
    }

    private func uploadEmptyProfile(code: String, secret: String) async throws {
        let empty = FriendProfile(
            version: 1, nickname: "트레이너", platform: "macos", updatedAt: Date().timeIntervalSince1970,
            discoveredCount: 0, shinyCount: 0, totalOwned: 0, roaming: []
        )
        _ = try await FriendSyncService.shared.publishToWorker(
            empty, code: code, secret: secret, mayTakeNewCode: false
        )
    }

    /// One request at a time. A choice made meanwhile is carried out right after it, so a late upload
    /// can never bring back a profile the user has just taken down.
    private func profileSyncFinished() {
        isPublishingProfile = false
        uploading = nil
        if profileSyncQueued {
            profileSyncQueued = false
            if state.friendShare.sharingEnabled { publishMyProfile() } else { clearSharedProfile() }
        }
        emptyNextAbandoned()
    }

    func publishMyProfile(force: Bool = true) {
        guard mayUseFriendServer, state.friendShare.sharingEnabled else { return }
        let profile = buildMyFriendProfile()
        var content = profile
        content.updatedAt = 0
        guard !isPublishingProfile else {
            if force {
                profileSyncQueued = true
            } else if content != uploading {
                publishLater(Self.publishDelay)
            }
            return
        }
        guard force || content != lastPublished else { return }
        uploading = content
        isPublishingProfile = true
        if force { friendStatusMessage = L("파티를 동기화하는 중…", "Syncing party…") }

        let code = state.friendShare.friendCode
        let secret = state.friendShare.deviceSecret
        let token = FriendSyncService.shared.loadToken()
        let existingGistId = state.friendShare.gistId

        Task {
            do {
                let finalCode = try await FriendSyncService.shared.publishToWorker(
                    profile,
                    code: code,
                    secret: secret
                )
                guard self.isMyProfile(code: code, secret: secret) else {
                    // This upload has just put my profile under a code I no longer use
                    self.abandonProfile(code: finalCode, secret: secret)
                    self.saveNow()
                    self.emptyAbandonedProfiles()
                    self.profileSyncFinished()
                    return
                }
                self.state.friendShare.friendCode = finalCode
                self.state.friendShare.lastPublishedAt = Date().timeIntervalSince1970
                self.lastPublished = content

                // Keep legacy Gist updated in background if user already configured a GitHub PAT + Gist
                if !token.isEmpty, existingGistId != nil, self.state.friendShare.sharingEnabled {
                    if let (gid, url) = try? await FriendSyncService.shared.publishProfile(
                        profile,
                        existingGistId: existingGistId,
                        token: token
                    ) {
                        self.state.friendShare.gistId = gid
                        self.state.friendShare.shareUrl = url
                    }
                }

                if force, self.state.friendShare.sharingEnabled {
                    self.friendStatusMessage = L("공유 중이에요. 친구에게 친구 코드(\(finalCode))를 알려 주세요.", "You're sharing. Give your friends your Friend Code (\(finalCode)).")
                }
                self.saveNow()
            } catch {
                if force, self.state.friendShare.sharingEnabled {
                    self.friendStatusMessage = L(
                        "프로필을 올리지 못했어요. 잠시 뒤 자동으로 다시 시도해요. (\(error.localizedDescription))",
                        "Your profile could not be uploaded. It will be tried again automatically. (\(error.localizedDescription))"
                    )
                }
                self.publishLater(Self.publishRetry)
            }
            self.profileSyncFinished()
        }
    }

    func addFriend(sourceInput: String) {
        guard let parsed = FriendSyncService.normalizedSource(sourceInput) else {
            friendStatusMessage = FriendSyncError.invalidSource.errorDescription
            return
        }
        // Prevent adding own Friend Code
        if let code = parsed.friendCode, code == state.friendShare.friendCode {
            friendStatusMessage = L("내 친구 코드는 추가할 수 없어요.", "You can't add your own Friend Code.")
            return
        }
        // Prevent duplicate entry
        if state.friends.contains(where: {
            ($0.friendCode != nil && $0.friendCode == parsed.friendCode)
                || ($0.gistId != nil && $0.gistId == parsed.gistId)
                || $0.sourceUrl == parsed.sourceUrl
        }) {
            friendStatusMessage = L("이미 등록된 친구입니다. 새로고침합니다.", "Friend already added. Refreshing…")
            refreshAllFriends()
            return
        }
        let entry = FriendEntry(
            id: UUID(),
            sourceUrl: parsed.sourceUrl,
            gistId: parsed.gistId,
            friendCode: parsed.friendCode,
            isVisiting: false,
            cachedProfile: nil,
            lastFetchedAt: nil,
            lastError: nil
        )
        state.friends.insert(entry, at: 0)
        friendStatusMessage = L("친구 파티 불러오는 중…", "Loading friend's party…")
        saveNow()
        refreshFriend(id: entry.id)
    }

    func removeFriend(_ id: UUID) {
        let wasVisiting = state.friends.first(where: { $0.id == id })?.isVisiting == true
        state.friends.removeAll { $0.id == id }
        saveNow()
        if wasVisiting {
            onOverlayConfigChanged?()
        }
    }

    func toggleFriendVisiting(_ id: UUID) {
        guard let idx = state.friends.firstIndex(where: { $0.id == id }) else { return }
        if state.friends[idx].isVisiting {
            state.friends[idx].isVisiting = false
            saveNow()
            onOverlayConfigChanged?()
            return
        }
        guard let prof = state.friends[idx].cachedProfile, let lead = prof.roaming.first else {
            friendStatusMessage = L("불러온 포켓몬이 없어 초대할 수 없습니다.", "No loaded Pokémon to invite.")
            return
        }
        // Enforce max 3 simultaneous guest visitors
        let activeCount = state.friends.filter { $0.isVisiting }.count
        if activeCount >= Self.maxVisitingGuests {
            if let oldestIdx = state.friends.indices.reversed().first(where: { state.friends[$0].isVisiting }) {
                state.friends[oldestIdx].isVisiting = false
            }
        }
        state.friends[idx].isVisiting = true
        saveNow()
        onOverlayConfigChanged?()
        onGuestVisited?(VisitingGuest(friendId: state.friends[idx].id, friendNickname: prof.nickname, pet: lead))
    }

    func refreshFriend(id: UUID) {
        guard let entry = state.friends.first(where: { $0.id == id }) else { return }
        Task {
            do {
                let prof = try await FriendSyncService.shared.fetchProfile(
                    sourceUrl: entry.sourceUrl,
                    gistId: entry.gistId,
                    friendCode: entry.friendCode
                )
                if let idx = self.state.friends.firstIndex(where: { $0.id == id }) {
                    self.state.friends[idx].cachedProfile = prof
                    self.state.friends[idx].lastFetchedAt = Date().timeIntervalSince1970
                    self.state.friends[idx].lastError = nil
                    self.recordSeenFromFriendProfile(prof)
                    self.friendStatusMessage = L("\(prof.nickname)님의 파티를 불러왔어요!", "Loaded \(prof.nickname)'s party!")
                    self.saveNow()
                    if self.state.friends[idx].isVisiting {
                        self.onOverlayConfigChanged?()
                    }
                }
            } catch {
                if let idx = self.state.friends.firstIndex(where: { $0.id == id }) {
                    self.state.friends[idx].lastError = error.localizedDescription
                    self.friendStatusMessage = error.localizedDescription
                    self.saveNow()
                }
            }
        }
    }

    func friendsCameIntoView() {
        markTradeOffersSeen()
        refreshFriendsIfStale()
        refreshTradesIfStale()
    }

    private func refreshFriendsIfStale() {
        if Date().timeIntervalSince(lastFriendsRefresh) >= 30 { refreshAllFriends() }
    }

    func refreshAllFriends() {
        #if DEBUG
        if Self.isIsolatedDevRun { return }
        #endif
        guard !state.friends.isEmpty, !isRefreshingFriends else { return }
        isRefreshingFriends = true
        lastFriendsRefresh = Date()
        let snapshot = state.friends
        Task {
            var anyVisitingChanged = false
            // 1. Batch-fetch all Cloudflare Worker friends in ONE single HTTP request!
            let codeEntries = snapshot.compactMap { e -> (UUID, String)? in
                if let c = e.friendCode ?? FriendSyncService.extractFriendCode(from: e.sourceUrl) {
                    return (e.id, c)
                }
                return nil
            }
            if !codeEntries.isEmpty {
                do {
                    let batch = try await FriendSyncService.shared.fetchBatchFromWorker(
                        codes: codeEntries.map { $0.1 }
                    )
                    for (fid, code) in codeEntries {
                        guard let idx = self.state.friends.firstIndex(where: { $0.id == fid }) else { continue }
                        if let prof = batch[code] {
                            self.state.friends[idx].cachedProfile = prof
                            self.state.friends[idx].lastFetchedAt = Date().timeIntervalSince1970
                            self.state.friends[idx].lastError = nil
                            self.recordSeenFromFriendProfile(prof)
                            if self.state.friends[idx].isVisiting {
                                anyVisitingChanged = true
                            }
                        }
                    }
                } catch {
                    for (fid, _) in codeEntries {
                        if let idx = self.state.friends.firstIndex(where: { $0.id == fid }) {
                            self.state.friends[idx].lastError = error.localizedDescription
                        }
                    }
                }
            }
            // 2. Fetch legacy Gist friends individually
            let codeIds = Set(codeEntries.map { $0.0 })
            for entry in snapshot where !codeIds.contains(entry.id) {
                do {
                    let prof = try await FriendSyncService.shared.fetchProfile(
                        sourceUrl: entry.sourceUrl,
                        gistId: entry.gistId,
                        friendCode: nil
                    )
                    if let idx = self.state.friends.firstIndex(where: { $0.id == entry.id }) {
                        self.state.friends[idx].cachedProfile = prof
                        self.state.friends[idx].lastFetchedAt = Date().timeIntervalSince1970
                        self.state.friends[idx].lastError = nil
                        self.recordSeenFromFriendProfile(prof)
                        if self.state.friends[idx].isVisiting {
                            anyVisitingChanged = true
                        }
                    }
                } catch {
                    if let idx = self.state.friends.firstIndex(where: { $0.id == entry.id }) {
                        self.state.friends[idx].lastError = error.localizedDescription
                    }
                }
            }
            self.isRefreshingFriends = false
            self.saveNow()
            if anyVisitingChanged {
                self.onOverlayConfigChanged?()
            }
        }
    }

    // MARK: - Cross-Device Cloud Save Sync (Dedicated Private Secret Gist)

    func cloudSaveData() -> Data? {
        var save = state
        save.friendShare.abandonedProfiles = []  // Only this computer cleans up after itself
        save.trades = []  // and finishes its trades
        return try? JSONEncoder().encode(save)
    }

    func pushCloudSave() {
        let token = FriendSyncService.shared.loadToken()
        guard !token.isEmpty else {
            cloudSyncMessage = L("먼저 [친구] 탭에서 GitHub 토큰(gist 권한)을 입력·저장해 주세요.", "Please save a GitHub token (gist scope) in the Friends tab first.")
            return
        }
        guard !isCloudSyncing else { return }
        applyTimeTick()
        isCloudSyncing = true
        cloudSyncMessage = L("클라우드에 백업하는 중…", "Backing up to cloud…")

        guard let encoded = cloudSaveData() else {
            isCloudSyncing = false
            cloudSyncMessage = L("세이브 인코딩 실패", "Failed to encode save data")
            return
        }
        let existingId = state.friendShare.cloudSaveGistId

        Task {
            do {
                let gid = try await FriendSyncService.shared.pushCloudSave(
                    stateData: encoded,
                    existingGistId: existingId,
                    token: token
                )
                self.state.friendShare.cloudSaveGistId = gid
                self.state.friendShare.lastCloudSyncAt = Date().timeIntervalSince1970
                self.isCloudSyncing = false
                self.cloudSyncMessage = L("백업 완료! 다른 기기에서 [불러오기]로 이어할 수 있어요.", "Backup complete! Use Pull on another device to continue.")
                self.saveNow()
            } catch {
                self.isCloudSyncing = false
                self.cloudSyncMessage = error.localizedDescription
            }
        }
    }

    func pullCloudSave() {
        let token = FriendSyncService.shared.loadToken()
        guard !token.isEmpty else {
            cloudSyncMessage = L("먼저 [친구] 탭에서 GitHub 토큰(gist 권한)을 입력·저장해 주세요.", "Please save a GitHub token (gist scope) in the Friends tab first.")
            return
        }
        guard !isCloudSyncing else { return }
        isCloudSyncing = true
        cloudSyncMessage = L("클라우드 백업을 찾는 중…", "Looking for cloud backup…")

        let existingId = state.friendShare.cloudSaveGistId

        Task {
            do {
                let (gid, data) = try await FriendSyncService.shared.pullCloudSave(
                    existingGistId: existingId,
                    token: token
                )
                guard let remote = try? JSONDecoder().decode(PersistedState.self, from: data) else {
                    self.isCloudSyncing = false
                    self.cloudSyncMessage = L("백업 파일 형식이 올바르지 않습니다.", "Invalid backup file format.")
                    return
                }
                self.restoreCloudSave(remote, gistId: gid)
                self.isCloudSyncing = false
                self.cloudSyncMessage = L("불러오기 완료! (\(remote.owned.count)마리 · \(remote.coins)코인)", "Pulled save! (\(remote.owned.count) Pokémon · \(remote.coins) coins)")
                self.pushEvent(L("☁️ 클라우드 세이브 동기화 완료 (\(remote.owned.count)마리)", "☁️ Cloud save synced (\(remote.owned.count) Pokémon)"))
                self.saveNow()
                self.onOverlayConfigChanged?()
            } catch {
                self.isCloudSyncing = false
                self.cloudSyncMessage = error.localizedDescription
            }
        }
    }

    func restoreCloudSave(_ save: PersistedState, gistId: String) {
        let mine = state.friendShare
        var remote = save
        // Keep THIS machine's local token baseline & display settings so tokens from both PCs add up cleanly!
        remote.tokenBaseline = state.tokenBaseline
        remote.settings = state.settings
        remote.lastTickDate = Date()
        remote.trades = state.trades  // A trade the friend has agreed to still has to arrive here
        remote.friendShare.cloudSaveGistId = gistId
        remote.friendShare.lastCloudSyncAt = Date().timeIntervalSince1970
        // What to share is chosen on each computer. A save from another one never changes it.
        remote.friendShare.sharingEnabled = mine.sharingEnabled
        remote.friendShare.shareTokens = mine.shareTokens
        remote.friendShare.shareBox = mine.shareBox

        // Earlier codes stay listed until their profiles are emptied, unless the save brings one of them back.
        // The list belongs to this computer: one in a backup may already be done, or in use elsewhere.
        let code = remote.friendShare.friendCode
        let earlier = mine.abandonedProfiles
        remote.friendShare.abandonedProfiles = []
        if mine.friendCode == code {
            remote.friendShare.lastPublishedAt = mine.lastPublishedAt ?? save.friendShare.lastPublishedAt
        } else if remote.friendShare.lastPublishedAt == nil, earlier.contains(where: { $0.code == code }) {
            remote.friendShare.lastPublishedAt = Date().timeIntervalSince1970
        }
        remote.repairFusions()
        state = remote
        earlier.forEach { abandonProfile(code: $0.code, secret: $0.secret) }
        if mine.friendCode != code {
            profileSyncQueued = false  // A waiting request was about the earlier code
            if mine.sharingEnabled || mine.lastPublishedAt != nil {
                abandonProfile(code: mine.friendCode, secret: mine.deviceSecret)
            }
        }
        lastPublished = nil
        saveNow()
        publishMyProfile()
        emptyAbandonedProfiles()
    }

    func checkForAppUpdate() {
        let current = localAppVersion
        Task {
            guard let remote = await FriendSyncService.shared.fetchRemoteVersion() else { return }
            if FriendSyncService.isRemoteNewer(remote: remote.version, local: current) {
                self.availableUpdate = remote
                AppUpdater.shared.updateIfAutomatic(to: remote.version)
            } else {
                self.availableUpdate = nil
            }
        }
    }

    /// At launch: says so when the app was updated while nobody was looking.
    func noteAutomaticUpdate() {
        guard state.settings.autoUpdatedTo == localAppVersion else { return }
        state.settings.autoUpdatedTo = ""
        pushEvent(L("⬆️ v\(localAppVersion)로 자동 업데이트했어요", "⬆️ Updated to v\(localAppVersion) automatically"))
        scheduleSave()
    }

    private func recordSeenFromFriendProfile(_ profile: FriendProfile) {
        var newlySeenNames: [String] = []
        for rpet in profile.roaming + profile.boxPets {
            let sid = rpet.speciesId
            if !state.discoveredSpeciesIds.contains(sid) && !state.seenSpeciesIds.contains(sid) {
                state.seenSpeciesIds.insert(sid)
                if let sp = PokemonCatalog.shared.species(id: sid) {
                    newlySeenNames.append(sp.displayName)
                }
            } else {
                state.seenSpeciesIds.insert(sid)
            }
        }
        if !newlySeenNames.isEmpty {
            let summary = newlySeenNames.count == 1
                ? newlySeenNames[0]
                : L("\(newlySeenNames[0]) 외 \(newlySeenNames.count - 1)종", "\(newlySeenNames[0]) +\(newlySeenNames.count - 1) more")
            pushEvent(L("👀 \(profile.nickname)의 \(summary) 도감에 '본 포켓몬' 등록!", "👀 Registered \(summary) from \(profile.nickname) as Seen in Pokédex!"))
        }
    }
}
