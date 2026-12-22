import Foundation

/// Category, size and Pokédex entry of one species.
struct PokedexText: Decodable {
    let genusKo: String
    let genusEn: String
    let textKo: String
    let textEn: String
    let height: Int  // decimetres
    let weight: Int  // hectograms

    var genus: String { L(genusKo, genusEn) }
    var text: String { L(textKo, textEn) }
    var heightLabel: String { String(format: "%.1f m", Double(height) / 10) }
    var weightLabel: String { String(format: "%.1f kg", Double(weight) / 10) }

    /// Read the first time a detail page opens, not at launch.
    static let all: [String: PokedexText] = {
        let spm = Bundle.main.resourceURL.flatMap { Bundle(url: $0.appendingPathComponent("PokeRoam_PokeRoam.bundle")) }
        for bundle in [Bundle.main, spm].compactMap({ $0 }) {
            if let url = bundle.url(forResource: "pokedex_text", withExtension: "json"),
               let data = try? Data(contentsOf: url),
               let decoded = try? JSONDecoder().decode([String: PokedexText].self, from: data) {
                return decoded
            }
        }
        return [:]
    }()

    static func of(_ speciesId: Int) -> PokedexText? { all[String(speciesId)] }
}

extension PokemonEvolution {
    /// Short condition for the evolution chart, such as "밤 Lv.25" or "물의돌".
    var conditionLabel: String {
        let time = timeOfDay == "day" ? L("낮 ", "Day ") : (timeOfDay == "night" ? L("밤 ", "Night ") : "")
        let sex = gender == "male" ? " ♂" : (gender == "female" ? " ♀" : "")
        let need: String
        switch kind {
        case .level: need = "Lv.\(level ?? 1)"
        case .item: need = itemId.flatMap { PokemonCatalog.evoItemById[$0]?.displayName } ?? L("진화 도구", "Evo Item")
        case .friendship: need = L("친밀도 100%", "Bond 100%")
        case .walk: need = L("산책 \(steps ?? 0)걸음", "Walk \(steps ?? 0) steps")
        }
        return time + need + sex
    }
}

extension PokemonCatalog {
    /// First species of the evolution line.
    func lineRoot(of species: PokemonSpecies) -> PokemonSpecies {
        var current = species
        for _ in 0..<4 {
            guard let parentId = current.evolvesFrom, let parent = self.species(id: parentId) else { break }
            current = parent
        }
        return current
    }
}
