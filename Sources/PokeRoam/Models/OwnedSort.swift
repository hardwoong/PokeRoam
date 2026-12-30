import Foundation

/// How the Party tab lists my Pokémon. `owned` itself keeps its order, since the first one that roams is the lead.
enum OwnedSort: String, Codable, CaseIterable {
    case generation, level, newest

    var title: String {
        switch self {
        case .generation: return L("세대별", "Generation")
        case .level: return L("레벨순", "Level")
        case .newest: return L("최근순", "Newest")
        }
    }

    struct Group: Identifiable {
        /// Only set when the list is split by generation.
        let generation: Int?
        let members: [(pet: OwnedPokemon, species: PokemonSpecies)]
        var id: Int { generation ?? 0 }
    }

    /// Equal ones stay in the order they have in `owned`.
    func groups(_ owned: [OwnedPokemon]) -> [Group] {
        let known = owned.enumerated().compactMap { place, pet in
            PokemonCatalog.shared.species(id: pet.speciesId).map { (pet: pet, species: $0, place: place) }
        }
        let sorted = known.sorted { a, b in
            if self == .newest {
                return a.pet.hatchedAt != b.pet.hatchedAt ? a.pet.hatchedAt > b.pet.hatchedAt : a.place < b.place
            }
            let level = (a.pet.level, b.pet.level), dex = (a.species.id, b.species.id)
            if self == .level, level.0 != level.1 { return level.0 > level.1 }
            if dex.0 != dex.1 { return dex.0 < dex.1 }
            return level.0 != level.1 ? level.0 > level.1 : a.place < b.place
        }.map { (pet: $0.pet, species: $0.species) }
        guard self == .generation else { return [Group(generation: nil, members: sorted)] }
        return Dictionary(grouping: sorted) { $0.species.generation }
            .map { Group(generation: $0.key, members: $0.value) }
            .sorted { $0.id < $1.id }
    }
}
