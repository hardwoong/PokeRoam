import Foundation

// MARK: - Canonical 25 Pokémon Natures & 8 Behavior Archetypes

enum NatureArchetype: String, Codable, CaseIterable {
    case timid      // Dodges cursor briefly, cautious movement
    case lonely     // Prefers staying near other Pokémon & co-napping
    case jolly      // Faster & bouncy, loves hopping and cursor pets
    case playful    // Initiates playful chases with other Pokémon
    case relaxed    // Slower strolls, longer & more frequent naps
    case hasty      // Quick short darts across the desktop
    case cautious   // Longer idle pauses looking around
    case carefree   // Unbothered, marches to its own beat

    var speedMultiplier: Double {
        switch self {
        case .timid: return 1.08
        case .lonely: return 0.96
        case .jolly: return 1.18
        case .playful: return 1.12
        case .relaxed: return 0.78
        case .hasty: return 1.28
        case .cautious: return 0.92
        case .carefree: return 0.95
        }
    }

    /// (walkChance, idleChance) — remainder is sleepChance
    var behaviorWeights: (walk: Double, idle: Double) {
        switch self {
        case .timid: return (0.58, 0.30)
        case .lonely: return (0.56, 0.24)
        case .jolly: return (0.72, 0.20)
        case .playful: return (0.70, 0.20)
        case .relaxed: return (0.44, 0.24)
        case .hasty: return (0.76, 0.16)
        case .cautious: return (0.50, 0.38)
        case .carefree: return (0.58, 0.24)
        }
    }
}

enum PokemonNature: String, Codable, CaseIterable, Hashable {
    case hardy, lonely, brave, adamant, naughty
    case bold, docile, relaxed, impish, lax
    case timid, hasty, serious, jolly, naive
    case modest, mild, quiet, bashful, rash
    case calm, gentle, sassy, careful, quirky

    var nameKo: String {
        switch self {
        case .hardy: return "노력"
        case .lonely: return "외로움"
        case .brave: return "용감"
        case .adamant: return "고집"
        case .naughty: return "개구쟁이"
        case .bold: return "대담"
        case .docile: return "온순"
        case .relaxed: return "무사태평"
        case .impish: return "장난꾸러기"
        case .lax: return "촐랑"
        case .timid: return "겁쟁이"
        case .hasty: return "성급"
        case .serious: return "성실"
        case .jolly: return "명랑"
        case .naive: return "천진난만"
        case .modest: return "조심"
        case .mild: return "의젓"
        case .quiet: return "냉정"
        case .bashful: return "수줍음"
        case .rash: return "덜렁"
        case .calm: return "차분"
        case .gentle: return "얌전"
        case .sassy: return "건방"
        case .careful: return "신중"
        case .quirky: return "변덕"
        }
    }

    var nameEn: String {
        rawValue.prefix(1).uppercased() + rawValue.dropFirst()
    }

    var displayName: String { L(nameKo, nameEn) }

    var archetype: NatureArchetype {
        switch self {
        case .timid, .bashful:
            return .timid
        case .lonely, .gentle, .docile:
            return .lonely
        case .jolly, .naive, .brave:
            return .jolly
        case .impish, .naughty, .quirky, .rash:
            return .playful
        case .relaxed, .calm, .quiet, .mild:
            return .relaxed
        case .hasty, .adamant, .lax:
            return .hasty
        case .modest, .careful, .serious, .hardy:
            return .cautious
        case .bold, .sassy:
            return .carefree
        }
    }

    /// Deterministic fallback for existing saves without a stored nature (consistent across macOS & Windows).
    static func deterministic(from idString: String) -> PokemonNature {
        var hash: UInt64 = 5381
        for byte in idString.utf8 {
            hash = ((hash &<< 5) &+ hash) &+ UInt64(byte)
        }
        let all = Self.allCases
        return all[Int(hash % UInt64(all.count))]
    }

    static func randomNature() -> PokemonNature {
        Self.allCases.randomElement() ?? .hardy
    }
}

// MARK: - Persistent Adventure Diary

struct DiaryEntry: Codable, Identifiable, Equatable {
    let id: String
    let icon: String
    let messageKo: String
    let messageEn: String
    let timestamp: Double // Unix epoch seconds

    var displayMessage: String { L(messageKo, messageEn) }
    var date: Date { Date(timeIntervalSince1970: timestamp) }

    init(
        id: String = UUID().uuidString,
        icon: String,
        messageKo: String,
        messageEn: String,
        timestamp: Double = Date().timeIntervalSince1970
    ) {
        self.id = id
        self.icon = icon
        self.messageKo = messageKo
        self.messageEn = messageEn
        self.timestamp = timestamp
    }
}

// MARK: - Boxed Pokémon Expeditions

struct ExpeditionDestination: Identifiable, Hashable {
    let id: String
    let icon: String
    let spriteSlug: String
    let nameKo: String
    let nameEn: String
    let descKo: String
    let descEn: String
    /// Pokémon of these types bring back a little more.
    let types: [PokemonType]
    let durationSeconds: Double
    let minCoins: Int
    let maxCoins: Int
    let eggEPBonus: Double
    let itemDropChance: Double
    let possibleEvoItems: [String]
    let rareCandyChance: Double

    var displayName: String { L(nameKo, nameEn) }
    var displayDesc: String { L(descKo, descEn) }
    var durationLabel: String {
        let hrs = Int(durationSeconds / 3600.0)
        return L("\(hrs)시간", "\(hrs)h")
    }

    /// Bonus per matching Pokémon (up to 3): +10% of the base coins, evolution item chance +5%p.
    static let typeCoinBonus = 0.10
    static let typeItemBonus = 0.05

    /// The bonuses add up instead of multiplying, so the best team earns 2.1 times the base coins.
    static func coinMultiplier(rarities: [PokemonRarity], averageLevel: Double, typeMatches: Int) -> Double {
        let team = rarities.count >= 3 ? 0.40 : (rarities.count == 2 ? 0.20 : 0)
        let rarity = rarities.reduce(0.0) { sum, rarity in
            switch rarity {
            case .common: return sum
            case .rare: return sum + 0.03
            case .epic: return sum + 0.06
            case .legendary: return sum + 0.10
            }
        }
        return 1 + team + rarity + averageLevel * 0.001 + typeCoinBonus * Double(typeMatches)
    }

    func matches(_ species: PokemonSpecies) -> Bool { species.types.contains(where: types.contains) }

    static let all: [ExpeditionDestination] = [
        ExpeditionDestination(
            id: "viridian_forest",
            icon: "🌲",
            spriteSlug: "miracle-seed",
            nameKo: "상록숲",
            nameEn: "Viridian Forest",
            descKo: "가볍게 다녀오는 숲속 산책 · 코인 & 리프/태양의돌",
            descEn: "Quick forest stroll · Coins & Leaf/Sun Stone chance",
            types: [.grass, .bug, .poison],
            durationSeconds: 3600,
            minCoins: 18,
            maxCoins: 32,
            eggEPBonus: 1_500,
            itemDropChance: 0.16,
            possibleEvoItems: ["leaf-stone", "sun-stone", "sweet-apple", "tart-apple"],
            rareCandyChance: 0.09
        ),
        ExpeditionDestination(
            id: "poni_plains",
            icon: "🌾",
            spriteSlug: "sharp-beak",
            nameKo: "포니광야",
            nameEn: "Poni Plains",
            descKo: "알로라의 탁 트인 들판: 코인 & 동글동글돌/빛의돌",
            descEn: "Alola's wide-open plains: Coins & Oval/Shiny Stone",
            types: [.normal, .flying],
            durationSeconds: 3600,
            minCoins: 18,
            maxCoins: 32,
            eggEPBonus: 1_500,
            itemDropChance: 0.16,
            possibleEvoItems: ["oval-stone", "shiny-stone", "moon-stone", "razor-fang"],
            rareCandyChance: 0.09
        ),
        ExpeditionDestination(
            id: "mt_moon",
            icon: "🌙",
            spriteSlug: "moon-stone",
            nameKo: "달맞이산",
            nameEn: "Mt. Moon",
            descKo: "신비한 돌이 잠든 동굴 · 코인 & 달/빛의돌",
            descEn: "Mysterious moonlit cave · Coins & Moon/Shiny Stone",
            types: [.rock, .ground, .fairy],
            durationSeconds: 7200,
            minCoins: 38,
            maxCoins: 62,
            eggEPBonus: 3_500,
            itemDropChance: 0.26,
            possibleEvoItems: ["moon-stone", "shiny-stone", "oval-stone", "water-stone"],
            rareCandyChance: 0.13
        ),
        ExpeditionDestination(
            id: "shoal_cave",
            icon: "🐚",
            spriteSlug: "shoal-shell",
            nameKo: "여울의 동굴",
            nameEn: "Shoal Cave",
            descKo: "밀물과 썰물이 드나드는 얼음 동굴: 코인 & 물/얼음의돌",
            descEn: "Tidal cave with a frozen depth: Coins & Water/Ice Stone",
            types: [.water, .ice],
            durationSeconds: 7200,
            minCoins: 38,
            maxCoins: 62,
            eggEPBonus: 3_500,
            itemDropChance: 0.26,
            possibleEvoItems: ["water-stone", "ice-stone", "prism-scale", "razor-claw"],
            rareCandyChance: 0.13
        ),
        ExpeditionDestination(
            id: "power_plant",
            icon: "⚡",
            spriteSlug: "magnet",
            nameKo: "무인발전소",
            nameEn: "Power Plant",
            descKo: "전기가 흐르는 폐발전소 · 코인 & 천둥의돌/연결의 끈",
            descEn: "Abandoned power plant · Coins & Thunder Stone / Linking Cord",
            types: [.electric, .steel],
            durationSeconds: 10800,
            minCoins: 60,
            maxCoins: 95,
            eggEPBonus: 5_500,
            itemDropChance: 0.33,
            possibleEvoItems: ["thunder-stone", "fire-stone", "linking-cord", "metal-alloy"],
            rareCandyChance: 0.19
        ),
        ExpeditionDestination(
            id: "mt_chimney",
            icon: "🌋",
            spriteSlug: "lava-cookie",
            nameKo: "굴뚝산",
            nameEn: "Mt. Chimney",
            descKo: "호연지방의 활화산 등반: 코인 & 불꽃의돌/연결의 끈",
            descEn: "Climb Hoenn's active volcano: Coins & Fire Stone / Linking Cord",
            types: [.fire],
            durationSeconds: 10800,
            minCoins: 60,
            maxCoins: 95,
            eggEPBonus: 5_500,
            itemDropChance: 0.33,
            possibleEvoItems: ["fire-stone", "dusk-stone", "linking-cord", "auspicious-armor"],
            rareCandyChance: 0.19
        ),
        ExpeditionDestination(
            id: "cerulean_cave",
            icon: "💎",
            spriteSlug: "star-piece",
            nameKo: "블루시티 동굴",
            nameEn: "Cerulean Cave",
            descKo: "강한 포켓몬의 비경 · 높은 코인 & 진화 도구/이상한사탕",
            descEn: "Deep hidden cavern · Big coins & Evo Item / Rare Candy",
            types: [.psychic, .fighting],
            durationSeconds: 14400,
            minCoins: 90,
            maxCoins: 135,
            eggEPBonus: 8_500,
            itemDropChance: 0.45,
            possibleEvoItems: ["dawn-stone", "dusk-stone", "ice-stone", "linking-cord", "prism-scale"],
            rareCandyChance: 0.26
        ),
        ExpeditionDestination(
            id: "distortion_world",
            icon: "🌌",
            spriteSlug: "griseous-orb",
            nameKo: "깨어진 세계",
            nameEn: "Distortion World",
            descKo: "시공이 뒤틀린 원정 · 대량 코인 & 희귀 진화 도구",
            descEn: "Long rift expedition · Huge coins & rare Evo Items",
            types: [.ghost, .dragon, .dark],
            durationSeconds: 21600,
            minCoins: 140,
            maxCoins: 200,
            eggEPBonus: 13_000,
            itemDropChance: 0.60,
            possibleEvoItems: ["auspicious-armor", "malicious-armor", "black-augurite", "peat-block", "cracked-pot", "unremarkable-teacup", "linking-cord"],
            rareCandyChance: 0.33
        ),
    ]

    static let byId: [String: ExpeditionDestination] = Dictionary(
        uniqueKeysWithValues: all.map { ($0.id, $0) }
    )
}

struct ActiveExpedition: Codable, Equatable {
    let id: String
    let destinationId: String
    let pokemonIds: [UUID]
    let startedAt: Double  // Unix epoch seconds
    let endsAt: Double     // Unix epoch seconds

    var destination: ExpeditionDestination? {
        ExpeditionDestination.byId[destinationId]
    }

    func progress(now: Double = Date().timeIntervalSince1970) -> Double {
        let total = max(endsAt - startedAt, 1.0)
        return min(max((now - startedAt) / total, 0.0), 1.0)
    }

    func isComplete(now: Double = Date().timeIntervalSince1970) -> Bool {
        now >= endsAt
    }

    func remainingSeconds(now: Double = Date().timeIntervalSince1970) -> Double {
        max(0, endsAt - now)
    }
}

extension PersistedState {
    /// Every team that is out, the first one first.
    var expeditions: [ActiveExpedition] {
        get { [activeExpedition].compactMap { $0 } + moreExpeditions }
        set {
            activeExpedition = newValue.first
            moreExpeditions = Array(newValue.dropFirst())
        }
    }
}

extension ExpeditionDestination {
    /// The item that lets one more team go.
    static let kitId = "explorer-kit"
}

struct ExpeditionClaimResult: Equatable {
    let destination: ExpeditionDestination
    let coinsEarned: Int
    let eggEPBonus: Double
    let rareCandyEarned: Bool
    let evoItemIdEarned: String?
    let participantNames: [String]
    let typeMatches: Int
}

// MARK: - Zero-Loss Pending Eggs & Ceremony Payloads (v1.9.1)

struct PendingEgg: Codable, Identifiable, Equatable {
    let id: String
    let createdAt: Double
    let shinyBoosted: Bool
    let rareBoosted: Bool
    var storedEP: Double

    init(
        id: String = UUID().uuidString,
        createdAt: Double = Date().timeIntervalSince1970,
        shinyBoosted: Bool = false,
        rareBoosted: Bool = false,
        storedEP: Double = 0
    ) {
        self.id = id
        self.createdAt = createdAt
        self.shinyBoosted = shinyBoosted
        self.rareBoosted = rareBoosted
        self.storedEP = storedEP
    }
}

enum CeremonyPayload: Identifiable, Equatable {
    case hatch(pet: OwnedPokemon, species: PokemonSpecies, coinBonus: Int)
    case evolution(pet: OwnedPokemon, oldSpecies: PokemonSpecies, newSpecies: PokemonSpecies, coinBonus: Int)

    var id: String {
        switch self {
        case .hatch(let pet, _, _): return "hatch-\(pet.id.uuidString)"
        case .evolution(let pet, _, let newSp, _): return "evo-\(pet.id.uuidString)-\(newSp.id)"
        }
    }
}
