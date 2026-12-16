import Foundation

enum PokemonGender: String, Codable, Hashable {
    case male
    case female
    case genderless

    var symbol: String {
        switch self {
        case .male: return "♂"
        case .female: return "♀"
        case .genderless: return ""
        }
    }
}

enum PokemonRarity: String, Codable, CaseIterable {
    case common
    case rare
    case epic
    case legendary

    var labelKo: String {
        switch self {
        case .common: return "일반"
        case .rare: return "레어"
        case .epic: return "에픽"
        case .legendary: return "전설"
        }
    }

    var badgeColorHex: UInt32 {
        switch self {
        case .common: return 0x8E9AAF
        case .rare: return 0x3A86FF
        case .epic: return 0xA855F7
        case .legendary: return 0xF59E0B
        }
    }

    /// Total EP needed to reach Lv.100 mastery (scales sharply with PokéRogue tier)
    var maxGrowthEP: Double {
        switch self {
        case .common: return 220_000
        case .rare: return 380_000
        case .epic: return 580_000
        case .legendary: return 900_000
        }
    }

    /// One-time Gimmighoul Coin reward upon reaching Lv.100
    var masteryCoinBonus: Int {
        switch self {
        case .common: return 80
        case .rare: return 160
        case .epic: return 300
        case .legendary: return 500
        }
    }
}

enum SpecialFormKind: String, Codable, Hashable {
    case mega
    case gmax

    var labelKo: String {
        switch self {
        case .mega: return "메가진화"
        case .gmax: return "거다이맥스"
        }
    }
}

struct PokemonSpecialForm: Codable, Hashable, Identifiable {
    let formId: String
    let kind: SpecialFormKind
    let nameKo: String
    let spritePath: String?
    let shinyPath: String?
    let hasCustomSprite: Bool

    var id: String { formId }
}

enum EvolutionKind: String, Codable, Hashable {
    case level
    case item
    case friendship
    case walk
}

struct PokemonEvolution: Codable, Hashable, Identifiable {
    let toId: Int
    let kind: EvolutionKind
    let level: Int?
    let itemId: String?
    let timeOfDay: String? // "day" | "night" | nil
    let gender: String?    // "male" | "female" | nil
    let steps: Int?
    let method: String

    var id: String { "\(toId)-\(kind.rawValue)-\(itemId ?? "")" }

    func matchesGender(_ g: PokemonGender) -> Bool {
        guard let req = gender else { return true }
        return req == g.rawValue
    }

    func matchesTimeOfDay(_ date: Date = Date()) -> Bool {
        guard let req = timeOfDay else { return true }
        let hour = Calendar.current.component(.hour, from: date)
        let isDay = (6..<19).contains(hour)
        if req == "day" { return isDay }
        if req == "night" { return !isDay }
        return true
    }
}

enum EvoItemCategory: String, CaseIterable {
    case stone
    case trade
    case special

    var titleKo: String {
        switch self {
        case .stone: return "진화의 돌"
        case .trade: return "통신교환"
        case .special: return "전용 진화 도구"
        }
    }
}

struct EvoShopItemDef: Identifiable, Hashable {
    let id: String       // PokéAPI item slug (e.g. "fire-stone", "linking-cord")
    let nameKo: String
    let descriptionKo: String
    let category: EvoItemCategory
    let price: Int
}

struct PokemonSpecies: Codable, Identifiable, Hashable {
    let id: Int
    let dex: String
    let nameKo: String
    let nameEn: String
    let generation: Int
    let captureRate: Int
    let genderRate: Int
    let isLegendary: Bool
    let isMythical: Bool
    let rarity: PokemonRarity
    let evolvesFrom: Int?
    let evolvesTo: [Int]
    let evolutions: [PokemonEvolution]
    let shinyPath: String?
    let specialForms: [PokemonSpecialForm]

    var hasEvolution: Bool { !evolutions.isEmpty }
    var isBaseForm: Bool { evolvesFrom == nil }
    var megaForms: [PokemonSpecialForm] { specialForms.filter { $0.kind == .mega } }
    var gmaxForms: [PokemonSpecialForm] { specialForms.filter { $0.kind == .gmax } }

    func specialForm(id formId: String) -> PokemonSpecialForm? {
        specialForms.first { $0.formId == formId }
    }

    /// Rolls canonical gender from PokéAPI gender_rate (-1: genderless, 0: 100% M, 8: 100% F, 1..7: N/8 F).
    func rollGender() -> PokemonGender {
        if genderRate < 0 { return .genderless }
        if genderRate == 0 { return .male }
        if genderRate >= 8 { return .female }
        return Double.random(in: 0..<8.0) < Double(genderRate) ? .female : .male
    }

    func eligibleAutoEvolutions(for gender: PokemonGender) -> [PokemonEvolution] {
        evolutions.filter { $0.kind != .item && $0.matchesGender(gender) }
    }

    func eligibleItemEvolutions(for gender: PokemonGender) -> [PokemonEvolution] {
        evolutions.filter { $0.kind == .item && $0.matchesGender(gender) }
    }

    func hasAnyEvolution(for gender: PokemonGender) -> Bool {
        evolutions.contains { $0.matchesGender(gender) }
    }
}

final class PokemonCatalog {
    static let shared = PokemonCatalog()

    static let allEvoItems: [EvoShopItemDef] = [
        // 10 Evolution Stones (300 coins)
        EvoShopItemDef(id: "fire-stone", nameKo: "불꽃의돌", descriptionKo: "어느 특정 포켓몬을 진화시키는 이상한 돌. 주황색을 띠고 있다.", category: .stone, price: 300),
        EvoShopItemDef(id: "water-stone", nameKo: "물의돌", descriptionKo: "어느 특정 포켓몬을 진화시키는 이상한 돌. 투명한 푸른색을 띠고 있다.", category: .stone, price: 300),
        EvoShopItemDef(id: "thunder-stone", nameKo: "천둥의돌", descriptionKo: "어느 특정 포켓몬을 진화시키는 이상한 돌. 번개 무늬가 새겨져 있다.", category: .stone, price: 300),
        EvoShopItemDef(id: "leaf-stone", nameKo: "리프의돌", descriptionKo: "어느 특정 포켓몬을 진화시키는 이상한 돌. 잎사귀 무늬가 새겨져 있다.", category: .stone, price: 300),
        EvoShopItemDef(id: "moon-stone", nameKo: "달의돌", descriptionKo: "어느 특정 포켓몬을 진화시키는 이상한 돌. 밤하늘처럼 까맣다.", category: .stone, price: 300),
        EvoShopItemDef(id: "sun-stone", nameKo: "태양의돌", descriptionKo: "어느 특정 포켓몬을 진화시키는 이상한 돌. 태양처럼 붉게 빛난다.", category: .stone, price: 300),
        EvoShopItemDef(id: "shiny-stone", nameKo: "빛의돌", descriptionKo: "어느 특정 포켓몬을 진화시키는 이상한 돌. 눈부시게 빛나고 있다.", category: .stone, price: 300),
        EvoShopItemDef(id: "dusk-stone", nameKo: "어둠의돌", descriptionKo: "어느 특정 포켓몬을 진화시키는 이상한 돌. 칠흑같이 어둡다.", category: .stone, price: 300),
        EvoShopItemDef(id: "dawn-stone", nameKo: "각성의돌", descriptionKo: "어느 특정 포켓몬을 진화시키는 이상한 돌. 눈동자처럼 아름답다.", category: .stone, price: 300),
        EvoShopItemDef(id: "ice-stone", nameKo: "얼음의돌", descriptionKo: "어느 특정 포켓몬을 진화시키는 이상한 돌. 눈송이 무늬가 새겨져 있다.", category: .stone, price: 300),
        // Trade Evolution (400 coins)
        EvoShopItemDef(id: "linking-cord", nameKo: "연결의 끈", descriptionKo: "신비한 에너지를 띠는 끈. 어딘가 이어져 있는 듯한 기분이 든다.", category: .trade, price: 400),
        // Dedicated Evolution Items (350 coins)
        EvoShopItemDef(id: "prism-scale", nameKo: "고운비늘", descriptionKo: "어느 특정 포켓몬을 진화시키는 이상한 비늘. 무지갯빛으로 빛난다.", category: .special, price: 350),
        EvoShopItemDef(id: "razor-claw", nameKo: "예리한손톱", descriptionKo: "날카롭고 뾰족한 손톱. 어느 특정 포켓몬의 진화에 쓰인다.", category: .special, price: 350),
        EvoShopItemDef(id: "razor-fang", nameKo: "예리한이빨", descriptionKo: "날카롭고 뾰족한 이빨. 어느 특정 포켓몬의 진화에 쓰인다.", category: .special, price: 350),
        EvoShopItemDef(id: "oval-stone", nameKo: "동글동글돌", descriptionKo: "어느 특정 포켓몬을 진화시키는 이상한 돌. 알처럼 동그랗다.", category: .special, price: 350),
        EvoShopItemDef(id: "strawberry-sweet", nameKo: "딸기사탕공예", descriptionKo: "딸기 모양의 달콤한 사탕공예. 어느 특정 포켓몬이 좋아한다.", category: .special, price: 350),
        EvoShopItemDef(id: "tart-apple", nameKo: "새콤한사과", descriptionKo: "어느 특정 포켓몬을 진화시키는 이상한 사과. 매우 새콤하다.", category: .special, price: 350),
        EvoShopItemDef(id: "sweet-apple", nameKo: "달콤한사과", descriptionKo: "어느 특정 포켓몬을 진화시키는 이상한 사과. 매우 달콤하다.", category: .special, price: 350),
        EvoShopItemDef(id: "syrupy-apple", nameKo: "꿀맛사과", descriptionKo: "어느 특정 포켓몬을 진화시키는 이상한 사과. 꿀처럼 달다.", category: .special, price: 350),
        EvoShopItemDef(id: "auspicious-armor", nameKo: "축복받은갑옷", descriptionKo: "축복의 마음이 깃든 갑옷. 어느 특정 포켓몬을 진화시킨다.", category: .special, price: 350),
        EvoShopItemDef(id: "malicious-armor", nameKo: "저주받은갑옷", descriptionKo: "원념이 깃든 갑옷. 어느 특정 포켓몬을 진화시킨다.", category: .special, price: 350),
        EvoShopItemDef(id: "black-augurite", nameKo: "검은휘석", descriptionKo: "유리처럼 매끈하게 빛나는 검은 광석. 어느 특정 포켓몬이 좋아한다.", category: .special, price: 350),
        EvoShopItemDef(id: "peat-block", nameKo: "피트블록", descriptionKo: "진흙이 굳어 만들어진 덩어리. 어느 특정 포켓몬이 아주 좋아한다.", category: .special, price: 350),
        EvoShopItemDef(id: "cracked-pot", nameKo: "깨진포트", descriptionKo: "어느 특정 포켓몬을 진화시키는 금이 간 포트. 차가 맛있게 우러난다.", category: .special, price: 350),
        EvoShopItemDef(id: "unremarkable-teacup", nameKo: "범작찻잔", descriptionKo: "어느 특정 포켓몬을 진화시키는 평범한 찻잔. 고풍스러운 멋이 있다.", category: .special, price: 350),
        EvoShopItemDef(id: "metal-alloy", nameKo: "복합금속", descriptionKo: "어느 특정 포켓몬을 진화시키는 신비한 금속. 겹겹이 쌓여 있다.", category: .special, price: 350),
    ]

    static let evoItemById: [String: EvoShopItemDef] = Dictionary(
        uniqueKeysWithValues: allEvoItems.map { ($0.id, $0) }
    )

    let allSpecies: [PokemonSpecies]
    let baseSpecies: [PokemonSpecies]
    private let byId: [Int: PokemonSpecies]

    private init() {
        var loaded: [PokemonSpecies] = []
        let mainCandidates: [URL?] = [
            Bundle.main.url(forResource: "pokemon_catalog", withExtension: "json"),
            Bundle.main.url(forResource: "pokemon_catalog", withExtension: "json", subdirectory: "Resources")
        ]
        for case let url? in mainCandidates {
            if let data = try? Data(contentsOf: url),
               let decoded = try? JSONDecoder().decode([PokemonSpecies].self, from: data) {
                loaded = decoded
                break
            }
        }
        if loaded.isEmpty {
            let spmBundleURL = Bundle.main.resourceURL?.appendingPathComponent("PokeRoam_PokeRoam.bundle")
            if let spmBundleURL,
               let spmBundle = Bundle(url: spmBundleURL),
               let url = spmBundle.url(forResource: "pokemon_catalog", withExtension: "json"),
               let data = try? Data(contentsOf: url),
               let decoded = try? JSONDecoder().decode([PokemonSpecies].self, from: data) {
                loaded = decoded
            }
        }
        self.allSpecies = loaded
        self.byId = Dictionary(uniqueKeysWithValues: loaded.map { ($0.id, $0) })
        self.baseSpecies = loaded.filter { $0.isBaseForm }
    }

    func species(id: Int) -> PokemonSpecies? {
        byId[id]
    }

    func rollRandomHatch(shinyOdds: Int = 256, rareBoost: Bool = false) -> (species: PokemonSpecies, isShiny: Bool) {
        let roll = Double.random(in: 0..<1)
        let targetRarity: PokemonRarity
        if rareBoost {
            // Rare Egg Booster: 0% common, 68% rare, 27% epic, 5% legendary
            if roll < 0.05 {
                targetRarity = .legendary
            } else if roll < 0.32 {
                targetRarity = .epic
            } else {
                targetRarity = .rare
            }
        } else {
            // Standard Egg (PokéRogue tiers): 67% common, 25% rare, 6.8% epic, 1.2% legendary
            if roll < 0.012 {
                targetRarity = .legendary
            } else if roll < 0.080 {
                targetRarity = .epic
            } else if roll < 0.330 {
                targetRarity = .rare
            } else {
                targetRarity = .common
            }
        }

        var pool = baseSpecies.filter { $0.rarity == targetRarity }
        if pool.isEmpty {
            pool = baseSpecies.isEmpty ? allSpecies : baseSpecies
        }
        guard let chosen = pool.randomElement() else {
            let fallback = PokemonSpecies(
                id: 25, dex: "0025", nameKo: "피카츄", nameEn: "Pikachu",
                generation: 1, captureRate: 190, genderRate: 4, isLegendary: false, isMythical: false,
                rarity: .common, evolvesFrom: nil, evolvesTo: [], evolutions: [],
                shinyPath: "0025/0000/0001", specialForms: []
            )
            return (fallback, false)
        }

        let canBeShiny = chosen.shinyPath != nil
        let isShiny = canBeShiny && Int.random(in: 0..<max(shinyOdds, 1)) == 0
        return (chosen, isShiny)
    }

    /// Walks up `evolvesFrom` to the base form so every stage in an evolution line
    /// shares one consistent EP curve and levels never drop upon evolving.
    func lineMaxGrowthEP(for speciesId: Int) -> Double {
        var current = species(id: speciesId)
        var guardCount = 0
        while let parentId = current?.evolvesFrom, let parent = species(id: parentId), guardCount < 4 {
            current = parent
            guardCount += 1
        }
        return current?.rarity.maxGrowthEP ?? PokemonRarity.common.maxGrowthEP
    }

    func epThreshold(for speciesId: Int, level: Int) -> Double {
        let maxEP = lineMaxGrowthEP(for: speciesId)
        let lvl = max(2, min(100, level))
        return maxEP * Double(lvl - 1) / 99.0
    }
}
