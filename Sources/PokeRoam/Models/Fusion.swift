import Foundation

// Kyurem, Necrozma and Calyrex become one with another Pokémon through a key item, as in the original games.
// Both stay in `owned`. The one that changes its look remembers the other, so nobody is lost when an older version of
// the app opens the save.

extension PokemonSpecies {
    /// The looks it gets by fusing with another Pokémon.
    var fusions: [PokemonSpecialForm] { specialForms.filter { $0.kind == .fusion && $0.partnerId != nil } }

    /// Ultra Necrozma: a further change, open to both fusions.
    var ultraForm: PokemonSpecialForm? { specialForms.first { $0.kind == .fusion && $0.partnerId == nil } }
}

extension PokemonCatalog {
    static let fusionItems: [EvoShopItemDef] = [
        EvoShopItemDef(id: "dna-splicers", nameKo: "유전자쐐기", nameEn: "DNA Splicers", descriptionKo: "원래는 하나였다고 전해지는 큐레무와 어떤 포켓몬을 합체시키는 한 쌍의 쐐기.", descriptionEn: "A splicer that fuses Kyurem and a certain Pokémon. They are said to have originally been one.", category: .fusion, price: 1_000),
        EvoShopItemDef(id: "n-solarizer", nameKo: "네크로플러스솔", nameEn: "N-Solarizer", descriptionKo: "빛을 필요로 하는 네크로즈마와 솔가레오를 합체시키기 위한 머신.", descriptionEn: "A machine to fuse Necrozma, which needs light, and Solgaleo.", category: .fusion, price: 1_000),
        EvoShopItemDef(id: "n-lunarizer", nameKo: "네크로플러스루나", nameEn: "N-Lunarizer", descriptionKo: "빛을 필요로 하는 네크로즈마와 루나아라를 합체시키기 위한 머신.", descriptionEn: "A machine to fuse Necrozma, which needs light, and Lunala.", category: .fusion, price: 1_000),
        EvoShopItemDef(id: "ultranecrozium-z", nameKo: "울트라네크로Z", nameEn: "Ultranecrozium Z", descriptionKo: "솔가레오나 루나아라와 합체한 네크로즈마를 새로운 모습으로 만드는 결정.", descriptionEn: "It's a crystal that turns Necrozma fused with Solgaleo or Lunala into a new form.", category: .fusion, price: 1_000),
        EvoShopItemDef(id: "reins-of-unity", nameKo: "유대의고삐", nameEn: "Reins of Unity", descriptionKo: "인간들이 왕에게 바친 고삐. 풍요의 힘을 증폭시켜서 버드렉스와 애마를 합체시킨다.", descriptionEn: "Reins that people presented to the king. They enhance Calyrex's power over bountiful harvests and unite Calyrex with its beloved steed.", category: .fusion, price: 1_000),
    ]

    /// What an item does, one line for each look: "Kyurem + Zekrom → Black Kyurem".
    func fusionRecipes(_ itemId: String) -> [String] {
        allSpecies.flatMap { species in
            species.specialForms.filter { $0.kind == .fusion && $0.itemId == itemId }.map { form in
                let from = form.partnerId.flatMap { self.species(id: $0) }.map { "\(species.displayName) + \($0.displayName)" }
                    ?? species.fusions.map { $0.displayName(for: species) }.joined(separator: ", ")
                return "\(from) → \(form.displayName(for: species))"
            }
        }
    }
}

extension PersistedState {
    /// Undoes fusions that cannot be, after an older version of the app or another computer changed the save.
    mutating func repairFusions() {
        let promised = Set(trades.filter { $0.step != .done }.map(\.pet.id))
        var partners: Set<UUID> = []
        for i in owned.indices {
            let form = owned[i].activeSpecialForm, isFused = form?.kind == .fusion
            guard isFused || owned[i].fusedPartnerId != nil else { continue }
            let look = PokemonCatalog.shared.species(id: owned[i].speciesId)?.fusions.first { fusion in
                owned.contains { $0.id == owned[i].fusedPartnerId && $0.speciesId == fusion.partnerId }
            }
            if isFused, let look, form == look || form?.partnerId == nil, let partner = owned[i].fusedPartnerId,
               promised.isDisjoint(with: [owned[i].id, partner]), partners.insert(partner).inserted { continue }
            if isFused { owned[i].activeFormId = nil }
            owned[i].fusedPartnerId = nil
        }
        for i in owned.indices where partners.contains(owned[i].id) { owned[i].isRoaming = false }
    }
}

extension GameStore {
    /// The Pokémon this one is part of right now.
    func fusedHost(of petId: UUID) -> OwnedPokemon? { state.owned.first { $0.fusedPartnerId == petId } }

    /// Not here to roam or to be sent anywhere: on an expedition, or part of another Pokémon.
    func isAway(_ petId: UUID) -> Bool { isOnExpedition(petId) || fusedHost(of: petId) != nil }

    /// Either half of a fusion. Neither can be given away before they are separated.
    func isFused(_ petId: UUID) -> Bool {
        state.owned.contains { $0.fusedPartnerId != nil && ($0.id == petId || $0.fusedPartnerId == petId) }
    }

    private func canChange(_ petId: UUID) -> Bool { !isOnExpedition(petId) && !isInTrade(petId) }

    /// The looks it can take right now, and with whom: the highest level, and rather one that is resting.
    func fusions(for pet: OwnedPokemon) -> [(form: PokemonSpecialForm, partner: OwnedPokemon)] {
        guard pet.fusedPartnerId == nil, let species = PokemonCatalog.shared.species(id: pet.speciesId), canChange(pet.id) else { return [] }
        return species.fusions.compactMap { form in
            guard let item = form.itemId, state.inventory.count(of: item) > 0 else { return nil }
            let partner = state.owned.filter { $0.speciesId == form.partnerId && canChange($0.id) && !isFused($0.id) }
                .max { ($0.isRoaming ? 0 : 1, $0.level) < ($1.isRoaming ? 0 : 1, $1.level) }
            return partner.map { (form, $0) }
        }
    }

    @discardableResult
    func fuse(_ petId: UUID, into formId: String) -> Bool {
        guard let idx = state.owned.firstIndex(where: { $0.id == petId }),
              let fusion = fusions(for: state.owned[idx]).first(where: { $0.form.formId == formId }),
              let other = state.owned.firstIndex(where: { $0.id == fusion.partner.id }) else { return false }
        let before = state.owned[idx]
        // One of them on the desktop is enough for the two of them to stay there.
        state.owned[idx].isRoaming = before.isRoaming || fusion.partner.isRoaming
        state.owned[other].isRoaming = false
        state.owned[idx].fusedPartnerId = fusion.partner.id
        state.owned[idx].activeFormId = formId
        pushEvent(L("🧬 \(before.displayName)와 \(fusion.partner.displayName)가 합체했어요!", "🧬 \(before.displayName) and \(fusion.partner.displayName) fused!"))
        changedLook(state.owned[idx])
        return true
    }

    /// What the item for Ultra Necrozma would turn it into: the ultra form, or back.
    func ultraChange(for pet: OwnedPokemon) -> PokemonSpecialForm? {
        guard let partner = state.owned.first(where: { $0.id == pet.fusedPartnerId }), canChange(pet.id),
              let species = PokemonCatalog.shared.species(id: pet.speciesId), let ultra = species.ultraForm,
              let item = ultra.itemId, state.inventory.count(of: item) > 0 else { return nil }
        return pet.activeFormId == ultra.formId ? species.fusions.first { $0.partnerId == partner.speciesId } : ultra
    }

    func changeUltra(_ petId: UUID) {
        guard let idx = state.owned.firstIndex(where: { $0.id == petId }), let form = ultraChange(for: state.owned[idx]) else { return }
        state.owned[idx].activeFormId = form.formId
        changedLook(state.owned[idx])
    }

    func canSeparate(_ pet: OwnedPokemon) -> Bool { pet.fusedPartnerId != nil && canChange(pet.id) }

    /// The partner is back as it was, and rests.
    func separate(_ petId: UUID) {
        guard let idx = state.owned.firstIndex(where: { $0.id == petId }), canSeparate(state.owned[idx]) else { return }
        let partner = state.owned.first { $0.id == state.owned[idx].fusedPartnerId }
        state.owned[idx].fusedPartnerId = nil
        state.owned[idx].activeFormId = nil
        if let partner {
            let name = state.owned[idx].displayName
            pushEvent(L("🧬 \(name)와 \(partner.displayName)가 다시 둘이 됐어요!", "🧬 \(name) and \(partner.displayName) are two again!"))
        }
        onOverlayConfigChanged?()
        saveNow()
    }

    private func changedLook(_ pet: OwnedPokemon) {
        if let form = pet.activeSpecialForm { onPokemonTransformed?(pet, form) }
        onOverlayConfigChanged?()
        saveNow()
    }

    /// Items I do not have although both Pokémon are here, with their names.
    func recommendedFusionItems() -> [(item: EvoShopItemDef, use: String)] {
        PokemonCatalog.fusionItems.compactMap { item in
            guard state.inventory.count(of: item.id) == 0 else { return nil }
            for pet in state.owned {
                guard let species = PokemonCatalog.shared.species(id: pet.speciesId) else { continue }
                if species.ultraForm?.itemId == item.id, pet.fusedPartnerId != nil { return (item, pet.displayName) }
                for form in species.fusions where form.itemId == item.id {
                    if let partner = state.owned.first(where: { $0.speciesId == form.partnerId }) {
                        return (item, "\(species.displayName) + \(partner.displayName)")
                    }
                }
            }
            return nil
        }
    }
}
