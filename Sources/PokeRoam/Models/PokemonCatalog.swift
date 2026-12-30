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

    var labelEn: String {
        switch self {
        case .common: return "Common"
        case .rare: return "Rare"
        case .epic: return "Epic"
        case .legendary: return "Legendary"
        }
    }

    var label: String { L(labelKo, labelEn) }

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

    /// Extra Gimmighoul Coins granted when hatching a duplicate species already in Pokédex
    var duplicateHatchCoinBonus: Int {
        switch self {
        case .common: return 20
        case .rare: return 40
        case .epic: return 75
        case .legendary: return 120
        }
    }

    /// Gimmighoul Coins refunded when sending a Pokémon to the Professor
    var releaseCoinRefund: Int {
        switch self {
        case .common: return 30
        case .rare: return 60
        case .epic: return 120
        case .legendary: return 250
        }
    }
}

enum SpecialFormKind: String, Codable, Hashable {
    case mega
    case gmax
    case fusion
    case change

    /// Unlocked on one Pokémon by an item that is used up, and drawn with a glow. The others need a key item.
    var isPowerUp: Bool { self == .mega || self == .gmax }

    var icon: String {
        switch self {
        case .mega: return "💎"
        case .gmax: return "🌋"
        case .fusion: return "🧬"
        case .change: return "🔮"
        }
    }

    var labelKo: String {
        switch self {
        case .mega: return "메가진화"
        case .gmax: return "거다이맥스"
        case .fusion: return "합체"
        case .change: return "폼체인지"
        }
    }

    var label: String {
        switch self {
        case .mega: return L("메가진화", "Mega Evolution")
        case .gmax: return L("거다이맥스", "Gigantamax")
        case .fusion: return L("합체", "Fusion")
        case .change: return L("폼체인지", "Form Change")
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
    /// PokéAPI id of the battle picture: all Gigantamax forms, and the Mega forms without 8-direction sprites.
    /// Those Mega forms are drawn from `Resources/forms`, and the picture is only a reserve.
    var frontSpriteId: Int?
    /// PokéAPI id of the official artwork.
    var artworkId: Int?
    /// Only where the English name does not follow from the species.
    var englishName: String?
    /// Fusions: the species it fuses with.
    var partnerId: Int?
    /// Fusions and form changes: the key item for it.
    var itemId: String?

    var id: String { formId }
    var usesFrontArt: Bool { frontSpriteId != nil }
    /// False when only the ordinary sprite of the species is available.
    var hasOwnArt: Bool { hasCustomSprite || usesFrontArt }

    func nameEn(for species: PokemonSpecies) -> String {
        if let englishName { return englishName }
        if kind == .gmax { return "Gigantamax \(species.nameEn)" }
        if nameKo.hasPrefix("원시") { return "Primal \(species.nameEn)" }
        for suffix in [" X", " Y", " Z"] where nameKo.hasSuffix(suffix) {
            return "Mega \(species.nameEn)\(suffix)"
        }
        return "Mega \(species.nameEn)"
    }

    func displayName(for species: PokemonSpecies) -> String {
        L(nameKo, nameEn(for: species))
    }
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
    case fusion
    case meteorite
    case form

    /// The sections of the Evolution shop, and those of the shop for everything else.
    static let evolution: [EvoItemCategory] = [.stone, .trade, .special]
    static let other: [EvoItemCategory] = [.fusion, .meteorite, .form]

    var titleKo: String {
        switch self {
        case .stone: return "진화의 돌"
        case .trade: return "통신교환"
        case .special: return "전용 진화 도구"
        case .fusion: return "합체 도구 (영구)"
        case .meteorite: return "테오키스 운석 (영구)"
        case .form: return "폼체인지 도구 (영구)"
        }
    }

    var title: String {
        switch self {
        case .stone: return L("진화의 돌", "Evolution Stones")
        case .trade: return L("통신교환", "Trade Evolution")
        case .special: return L("전용 진화 도구", "Special Evolution Items")
        case .fusion: return L("합체 도구 (영구)", "Fusion Items (permanent)")
        case .meteorite: return L("테오키스 운석 (영구)", "Deoxys Meteorites (permanent)")
        case .form: return L("폼체인지 도구 (영구)", "Form Change Items (permanent)")
        }
    }
}

struct EvoShopItemDef: Identifiable, Hashable {
    let id: String       // PokéAPI item slug (e.g. "fire-stone", "linking-cord")
    let nameKo: String
    let nameEn: String
    let descriptionKo: String
    let descriptionEn: String
    let category: EvoItemCategory
    let price: Int

    var displayName: String { L(nameKo, nameEn) }
    var displayDescription: String { L(descriptionKo, descriptionEn) }
}

enum PokemonType: String, Codable, CaseIterable, Hashable {
    case normal, fire, water, grass, electric, ice, fighting, poison, ground, flying
    case psychic, bug, rock, ghost, dragon, dark, steel, fairy

    var label: String {
        switch self {
        case .normal: return L("노말", "Normal")
        case .fire: return L("불꽃", "Fire")
        case .water: return L("물", "Water")
        case .grass: return L("풀", "Grass")
        case .electric: return L("전기", "Electric")
        case .ice: return L("얼음", "Ice")
        case .fighting: return L("격투", "Fighting")
        case .poison: return L("독", "Poison")
        case .ground: return L("땅", "Ground")
        case .flying: return L("비행", "Flying")
        case .psychic: return L("에스퍼", "Psychic")
        case .bug: return L("벌레", "Bug")
        case .rock: return L("바위", "Rock")
        case .ghost: return L("고스트", "Ghost")
        case .dragon: return L("드래곤", "Dragon")
        case .dark: return L("악", "Dark")
        case .steel: return L("강철", "Steel")
        case .fairy: return L("페어리", "Fairy")
        }
    }

    var colorHex: UInt32 {
        switch self {
        case .normal: return 0x9FA19F
        case .fire: return 0xE8663C
        case .water: return 0x3F8CE8
        case .grass: return 0x4FA83D
        case .electric: return 0xD9A400
        case .ice: return 0x35AFC4
        case .fighting: return 0xE08327
        case .poison: return 0xA05BD0
        case .ground: return 0xB0763C
        case .flying: return 0x6FA3DC
        case .psychic: return 0xEC5C86
        case .bug: return 0x8E9C1E
        case .rock: return 0xA5986A
        case .ghost: return 0x8C5A8C
        case .dragon: return 0x6B78E6
        case .dark: return 0x84716B
        case .steel: return 0x6A9DB5
        case .fairy: return 0xE07BE0
        }
    }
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
    let types: [PokemonType]

    var displayName: String { L(nameKo, nameEn) }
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
        EvoShopItemDef(id: "fire-stone", nameKo: "불꽃의돌", nameEn: "Fire Stone", descriptionKo: "어느 특정 포켓몬을 진화시키는 이상한 돌. 주황색을 띠고 있다.", descriptionEn: "A peculiar stone that can make certain species of Pokémon evolve. It has a fiery orange heart.", category: .stone, price: 300),
        EvoShopItemDef(id: "water-stone", nameKo: "물의돌", nameEn: "Water Stone", descriptionKo: "어느 특정 포켓몬을 진화시키는 이상한 돌. 투명한 푸른색을 띠고 있다.", descriptionEn: "A peculiar stone that can make certain species of Pokémon evolve. It is the blue of a pool of clear water.", category: .stone, price: 300),
        EvoShopItemDef(id: "thunder-stone", nameKo: "천둥의돌", nameEn: "Thunder Stone", descriptionKo: "어느 특정 포켓몬을 진화시키는 이상한 돌. 번개 무늬가 새겨져 있다.", descriptionEn: "A peculiar stone that can make certain species of Pokémon evolve. It has a distinct thunderbolt pattern.", category: .stone, price: 300),
        EvoShopItemDef(id: "leaf-stone", nameKo: "리프의돌", nameEn: "Leaf Stone", descriptionKo: "어느 특정 포켓몬을 진화시키는 이상한 돌. 잎사귀 무늬가 새겨져 있다.", descriptionEn: "A peculiar stone that can make certain species of Pokémon evolve. It has an unmistakable leaf pattern.", category: .stone, price: 300),
        EvoShopItemDef(id: "moon-stone", nameKo: "달의돌", nameEn: "Moon Stone", descriptionKo: "어느 특정 포켓몬을 진화시키는 이상한 돌. 밤하늘처럼 까맣다.", descriptionEn: "A peculiar stone that can make certain species of Pokémon evolve. It is as black as the night sky.", category: .stone, price: 300),
        EvoShopItemDef(id: "sun-stone", nameKo: "태양의돌", nameEn: "Sun Stone", descriptionKo: "어느 특정 포켓몬을 진화시키는 이상한 돌. 태양처럼 붉게 빛난다.", descriptionEn: "A peculiar stone that can make certain species of Pokémon evolve. It burns as red as the evening sun.", category: .stone, price: 300),
        EvoShopItemDef(id: "shiny-stone", nameKo: "빛의돌", nameEn: "Shiny Stone", descriptionKo: "어느 특정 포켓몬을 진화시키는 이상한 돌. 눈부시게 빛나고 있다.", descriptionEn: "A peculiar stone that can make certain species of Pokémon evolve. It shines with a dazzling light.", category: .stone, price: 300),
        EvoShopItemDef(id: "dusk-stone", nameKo: "어둠의돌", nameEn: "Dusk Stone", descriptionKo: "어느 특정 포켓몬을 진화시키는 이상한 돌. 칠흑같이 어둡다.", descriptionEn: "A peculiar stone that can make certain species of Pokémon evolve. It holds shadows as dark as can be.", category: .stone, price: 300),
        EvoShopItemDef(id: "dawn-stone", nameKo: "각성의돌", nameEn: "Dawn Stone", descriptionKo: "어느 특정 포켓몬을 진화시키는 이상한 돌. 눈동자처럼 아름답다.", descriptionEn: "A peculiar stone that can make certain species of Pokémon evolve. It sparkles like a glittering eye.", category: .stone, price: 300),
        EvoShopItemDef(id: "ice-stone", nameKo: "얼음의돌", nameEn: "Ice Stone", descriptionKo: "어느 특정 포켓몬을 진화시키는 이상한 돌. 눈송이 무늬가 새겨져 있다.", descriptionEn: "A peculiar stone that can make certain species of Pokémon evolve. It has an unmistakable snowflake pattern.", category: .stone, price: 300),
        // Trade Evolution (400 coins)
        EvoShopItemDef(id: "linking-cord", nameKo: "연결의 끈", nameEn: "Linking Cord", descriptionKo: "신비한 에너지를 띠는 끈. 어딘가 이어져 있는 듯한 기분이 든다.", descriptionEn: "A string exuding a mysterious energy that makes you feel a strange sense of connection. Evolves trade Pokémon.", category: .trade, price: 400),
        // Dedicated Evolution Items (350 coins)
        EvoShopItemDef(id: "prism-scale", nameKo: "고운비늘", nameEn: "Prism Scale", descriptionKo: "어느 특정 포켓몬을 진화시키는 이상한 비늘. 무지갯빛으로 빛난다.", descriptionEn: "A mysterious scale that evolves a certain species of Pokémon. It shines in rainbow colors.", category: .special, price: 350),
        EvoShopItemDef(id: "razor-claw", nameKo: "예리한손톱", nameEn: "Razor Claw", descriptionKo: "날카롭고 뾰족한 손톱. 어느 특정 포켓몬의 진화에 쓰인다.", descriptionEn: "A sharply hooked claw used to evolve a certain species of Pokémon.", category: .special, price: 350),
        EvoShopItemDef(id: "razor-fang", nameKo: "예리한이빨", nameEn: "Razor Fang", descriptionKo: "날카롭고 뾰족한 이빨. 어느 특정 포켓몬의 진화에 쓰인다.", descriptionEn: "A sharply hooked fang used to evolve a certain species of Pokémon.", category: .special, price: 350),
        EvoShopItemDef(id: "oval-stone", nameKo: "동글동글돌", nameEn: "Oval Stone", descriptionKo: "어느 특정 포켓몬을 진화시키는 이상한 돌. 알처럼 동그랗다.", descriptionEn: "A peculiar stone that can make a certain species of Pokémon evolve. It's as round as a Pokémon Egg.", category: .special, price: 350),
        EvoShopItemDef(id: "strawberry-sweet", nameKo: "딸기사탕공예", nameEn: "Strawberry Sweet", descriptionKo: "딸기 모양의 달콤한 사탕공예. 어느 특정 포켓몬이 좋아한다.", descriptionEn: "A strawberry-shaped sweet. A certain species of Pokémon loves it.", category: .special, price: 350),
        EvoShopItemDef(id: "tart-apple", nameKo: "새콤한사과", nameEn: "Tart Apple", descriptionKo: "어느 특정 포켓몬을 진화시키는 이상한 사과. 매우 새콤하다.", descriptionEn: "A peculiar apple that can make a certain species of Pokémon evolve. It's exceptionally tart.", category: .special, price: 350),
        EvoShopItemDef(id: "sweet-apple", nameKo: "달콤한사과", nameEn: "Sweet Apple", descriptionKo: "어느 특정 포켓몬을 진화시키는 이상한 사과. 매우 달콤하다.", descriptionEn: "A peculiar apple that can make a certain species of Pokémon evolve. It's exceptionally sweet.", category: .special, price: 350),
        EvoShopItemDef(id: "syrupy-apple", nameKo: "꿀맛사과", nameEn: "Syrupy Apple", descriptionKo: "어느 특정 포켓몬을 진화시키는 이상한 사과. 꿀처럼 달다.", descriptionEn: "A peculiar apple that can make a certain species of Pokémon evolve. It's exceptionally syrupy.", category: .special, price: 350),
        EvoShopItemDef(id: "auspicious-armor", nameKo: "축복받은갑옷", nameEn: "Auspicious Armor", descriptionKo: "축복의 마음이 깃든 갑옷. 어느 특정 포켓몬을 진화시킨다.", descriptionEn: "A peculiar set of armor infused with auspicious wishes that evolves a certain species of Pokémon.", category: .special, price: 350),
        EvoShopItemDef(id: "malicious-armor", nameKo: "저주받은갑옷", nameEn: "Malicious Armor", descriptionKo: "원념이 깃든 갑옷. 어느 특정 포켓몬을 진화시킨다.", descriptionEn: "A peculiar set of armor infused with malicious will that evolves a certain species of Pokémon.", category: .special, price: 350),
        EvoShopItemDef(id: "black-augurite", nameKo: "검은휘석", nameEn: "Black Augurite", descriptionKo: "유리처럼 매끈하게 빛나는 검은 광석. 어느 특정 포켓몬이 좋아한다.", descriptionEn: "A glassy black stone that produces a sharp cutting edge when split. A certain Pokémon loves it.", category: .special, price: 350),
        EvoShopItemDef(id: "peat-block", nameKo: "피트블록", nameEn: "Peat Block", descriptionKo: "진흙이 굳어 만들어진 덩어리. 어느 특정 포켓몬이 아주 좋아한다.", descriptionEn: "A block of muddy material that can be used as fuel. A certain Pokémon loves it.", category: .special, price: 350),
        EvoShopItemDef(id: "cracked-pot", nameKo: "깨진포트", nameEn: "Cracked Pot", descriptionKo: "어느 특정 포켓몬을 진화시키는 금이 간 포트. 차가 맛있게 우러난다.", descriptionEn: "A peculiar teapot that can make a certain species of Pokémon evolve. It may be cracked, but tea poured from it is delicious.", category: .special, price: 350),
        EvoShopItemDef(id: "unremarkable-teacup", nameKo: "범작찻잔", nameEn: "Unremarkable Teacup", descriptionKo: "어느 특정 포켓몬을 진화시키는 평범한 찻잔. 고풍스러운 멋이 있다.", descriptionEn: "A peculiar teacup that can make a certain species of Pokémon evolve. It looks unremarkable, yet charming.", category: .special, price: 350),
        EvoShopItemDef(id: "metal-alloy", nameKo: "복합금속", nameEn: "Metal Alloy", descriptionKo: "어느 특정 포켓몬을 진화시키는 신비한 금속. 겹겹이 쌓여 있다.", descriptionEn: "A peculiar metal that can make a certain species of Pokémon evolve. It is composed of many layers.", category: .special, price: 350),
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

    func rollRandomHatch(
        shinyOdds: Int = 256,
        rareBoost: Bool = false,
        discoveredIds: Set<Int> = []
    ) -> (species: PokemonSpecies, isShiny: Bool, isDuplicate: Bool) {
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
                shinyPath: "0025/0000/0001", specialForms: [], types: [.electric]
            )
            return (fallback, false, false)
        }

        let isDuplicate = discoveredIds.contains(chosen.id)
        // Duplicate hatches get a 2x Shiny chance boost (min 1/8)!
        let effectiveShinyOdds = isDuplicate ? max(8, shinyOdds / 2) : max(shinyOdds, 1)
        let canBeShiny = chosen.shinyPath != nil
        let isShiny = canBeShiny && Int.random(in: 0..<effectiveShinyOdds) == 0
        return (chosen, isShiny, isDuplicate)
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
