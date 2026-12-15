import Foundation

enum PokemonRarity: String, Codable, CaseIterable {
    case common
    case uncommon
    case rare
    case legendary

    var labelKo: String {
        switch self {
        case .common: return "일반"
        case .uncommon: return "언커먼"
        case .rare: return "레어"
        case .legendary: return "전설/환상"
        }
    }

    var badgeColorHex: UInt32 {
        switch self {
        case .common: return 0x8E9AAF
        case .uncommon: return 0x38B000
        case .rare: return 0x3A86FF
        case .legendary: return 0xF59E0B
        }
    }

    /// Total EP needed to reach max evolution / Lv.100 mastery (heavy long-term pacing)
    var maxGrowthEP: Double {
        switch self {
        case .common: return 220_000
        case .uncommon: return 360_000
        case .rare: return 520_000
        case .legendary: return 850_000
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

struct PokemonEvolution: Codable, Hashable {
    let toId: Int
    let level: Int
    let method: String
}

struct PokemonSpecies: Codable, Identifiable, Hashable {
    let id: Int
    let dex: String
    let nameKo: String
    let nameEn: String
    let generation: Int
    let captureRate: Int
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

    /// 0 for base, 1 for stage 1, 2 for stage 2
    func evolutionStage(in catalog: PokemonCatalog) -> Int {
        var stage = 0
        var curr = evolvesFrom
        var guardCount = 0
        while let parentId = curr, guardCount < 4 {
            stage += 1
            curr = catalog.species(id: parentId)?.evolvesFrom
            guardCount += 1
        }
        return stage
    }

    /// Total remaining stages including self (e.g. Bulbasaur -> 3, Ivysaur -> 2, Venusaur -> 1)
    func maxChainLengthFromHere(in catalog: PokemonCatalog) -> Int {
        if evolvesTo.isEmpty { return 1 }
        let childMax = evolvesTo.compactMap { catalog.species(id: $0)?.maxChainLengthFromHere(in: catalog) }.max() ?? 0
        return 1 + childMax
    }
}

final class PokemonCatalog {
    static let shared = PokemonCatalog()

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
        // Only touch SwiftPM's Bundle.module if running via `swift run` outside an .app bundle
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

    /// Weighted random hatch across all Gen 1-9 base lines.
    /// Non-legendary/mythical lines use official PokéAPI captureRate as weight,
    /// while legendary/mythical lines are scaled so total legendary/mythical chance is ~0.85% (~1 in 118).
    /// `rareBoost` restricts non-legendaries to rare+ and increases legendary/mythical odds 4x.
    func rollRandomHatch(shinyOdds: Int = 256, rareBoost: Bool = false) -> (species: PokemonSpecies, isShiny: Bool) {
        let nonLegendariesAll = baseSpecies.filter { !$0.isLegendary && !$0.isMythical }
        let nonLegendaries = rareBoost
            ? nonLegendariesAll.filter { $0.rarity == .rare || $0.rarity == .legendary }
            : nonLegendariesAll
        let legendaries = baseSpecies.filter { $0.isLegendary || $0.isMythical }

        let legChance = rareBoost ? 0.034 : 0.0085
        let pickLegendary = !legendaries.isEmpty && Double.random(in: 0..<1) < legChance
        let pool = pickLegendary ? legendaries : (nonLegendaries.isEmpty ? nonLegendariesAll : nonLegendaries)
        guard !pool.isEmpty else {
            let fallback = allSpecies.first ?? PokemonSpecies(
                id: 25, dex: "0025", nameKo: "피카츄", nameEn: "Pikachu",
                generation: 1, captureRate: 190, isLegendary: false, isMythical: false,
                rarity: .common, evolvesFrom: nil, evolvesTo: [], evolutions: [],
                shinyPath: "0025/0000/0001", specialForms: []
            )
            return (fallback, false)
        }

        let weights = pool.map { Double(max($0.captureRate, 3)) }
        let totalWeight = weights.reduce(0, +)
        var roll = Double.random(in: 0..<totalWeight)
        var chosen = pool[0]
        for (idx, w) in weights.enumerated() {
            roll -= w
            if roll <= 0 {
                chosen = pool[idx]
                break
            }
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

    /// Deterministically picks a fair evolution branch for a given pet UUID
    /// so branching species (e.g. Eevee) have an equal chance for every branch.
    func targetEvolution(for species: PokemonSpecies, petId: UUID) -> PokemonEvolution? {
        guard !species.evolutions.isEmpty else { return nil }
        if species.evolutions.count == 1 { return species.evolutions[0] }
        let bytes = withUnsafeBytes(of: petId.uuid) { Array($0) }
        var hash: UInt64 = 14695981039346656037
        for b in bytes {
            hash ^= UInt64(b)
            hash &*= 1099511628211
        }
        let idx = Int(hash % UInt64(species.evolutions.count))
        return species.evolutions[idx]
    }

    /// Computes the exact EP threshold matching the official (or mapped) evolution level.
    func nextEvolution(for species: PokemonSpecies, petId: UUID) -> (ep: Double, evo: PokemonEvolution)? {
        guard let evo = targetEvolution(for: species, petId: petId) else { return nil }
        let maxEP = lineMaxGrowthEP(for: species.id)
        let lvl = max(2, min(100, evo.level))
        let thresholdEP = maxEP * Double(lvl - 1) / 99.0
        return (thresholdEP, evo)
    }
}
