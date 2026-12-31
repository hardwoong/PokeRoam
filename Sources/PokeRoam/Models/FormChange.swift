import Foundation

// Looks that change with a key item, as in the original games. Deoxys has four meteorites, one for each look: the usual
// one has its own, too. All others have a single item for there and back.

extension PokemonCatalog {
    private static let formes = [
        (id: "normal", ko: "노말폼", en: "Normal Forme"), (id: "attack", ko: "어택폼", en: "Attack Forme"),
        (id: "defense", ko: "디펜스폼", en: "Defense Forme"), (id: "speed", ko: "스피드폼", en: "Speed Forme"),
    ]

    static let meteorites: [EvoShopItemDef] = formes.map { forme in
        EvoShopItemDef(
            id: "meteorite-\(forme.id)", nameKo: "운석 (\(forme.ko))", nameEn: "Meteorite (\(forme.en))",
            descriptionKo: "테오키스를 \(forme.ko)으로 바꾸는 운석.", descriptionEn: "A meteorite that turns Deoxys into its \(forme.en).",
            category: .meteorite, price: 500
        )
    }

    static let formItems: [EvoShopItemDef] = [
        EvoShopItemDef(
            id: "prison-bottle", nameKo: "굴레의항아리", nameEn: "Prison Bottle",
            descriptionKo: "먼 옛날 후파의 힘을 봉인했다고 여겨지는 항아리.",
            descriptionEn: "A bottle believed to have been used to seal away Hoopa's power long, long ago.", category: .form, price: 1_000
        ),
        EvoShopItemDef(
            id: "griseous-core", nameKo: "큰백금옥", nameEn: "Griseous Core",
            descriptionKo: "눈부시게 빛나는 큰 구슬. 기라티나에게 사용하면 힘이 넘쳐서 모습이 바뀐다.",
            descriptionEn: "This large, glowing gem wells with power and allows Giratina to change form.", category: .form, price: 1_000
        ),
        EvoShopItemDef(
            id: "adamant-crystal", nameKo: "큰금강옥", nameEn: "Adamant Crystal",
            descriptionKo: "눈부시게 빛나는 큰 구슬. 디아루가에게 사용하면 힘이 넘쳐서 모습이 바뀐다.",
            descriptionEn: "This large, glowing gem wells with power and allows Dialga to change form.", category: .form, price: 1_000
        ),
        EvoShopItemDef(
            id: "lustrous-globe", nameKo: "큰백옥", nameEn: "Lustrous Globe",
            descriptionKo: "눈부시게 빛나는 큰 구슬. 펄기아에게 사용하면 힘이 넘쳐서 모습이 바뀐다.",
            descriptionEn: "This large, glowing orb wells with power and allows Palkia to change form.", category: .form, price: 1_000
        ),
        EvoShopItemDef(
            id: "reveal-glass", nameKo: "비추는거울", nameEn: "Reveal Glass",
            descriptionKo: "토네로스, 볼트로스, 랜드로스, 러브로스를 본래의 모습으로 바꾸는 이상한 거울.",
            descriptionEn: "A mysterious glass that returns Tornadus, Thundurus, Landorus, and Enamorus to their original shape.",
            category: .form, price: 1_000
        ),
        EvoShopItemDef(
            id: "rusted-sword", nameKo: "녹슨검", nameEn: "Rusted Sword",
            descriptionKo: "먼 옛날의 영웅이 재앙을 막는 데 사용했다고 전해지는 검. 자시안을 검왕의 모습으로 바꾼다.",
            descriptionEn: "A hero is said to have used this sword to halt a terrible disaster in ancient times. It changes the form of Zacian.", category: .form, price: 1_000
        ),
        EvoShopItemDef(
            id: "rusted-shield", nameKo: "녹슨방패", nameEn: "Rusted Shield",
            descriptionKo: "먼 옛날의 영웅이 재앙을 막는 데 사용했다고 전해지는 방패. 자마젠타를 방패왕의 모습으로 바꾼다.",
            descriptionEn: "A hero is said to have used this shield to halt a terrible disaster in ancient times. It changes the form of Zamazenta.", category: .form, price: 1_000
        ),
    ]

    /// Bought once, never used up and not sold again.
    static let keyItems = fusionItems + meteorites + formItems

    /// "Attack Forme". Dialga and Palkia have no name for their usual look, so it is their own.
    static func lookName(_ item: EvoShopItemDef, _ form: PokemonSpecialForm?, of species: PokemonSpecies) -> String {
        switch (item.id, form == nil) {
        case ("prison-bottle", false): return L("굴레를 벗어난 후파", "Hoopa Unbound")
        case ("prison-bottle", true): return L("굴레에 빠진 후파", "Hoopa Confined")
        case ("griseous-core", true): return L("어나더폼", "Altered Forme")
        case ("reveal-glass", false): return L("영물폼", "Therian Forme")
        case ("reveal-glass", true): return L("화신폼", "Incarnate Forme")
        case ("rusted-sword", false): return L("검왕", "Crowned Sword")
        case ("rusted-shield", false): return L("방패왕", "Crowned Shield")
        case ("rusted-sword", true), ("rusted-shield", true): return L("역전의 용사", "Hero of Many Battles")
        case (_, let usual):
            if let forme = formes.first(where: { "meteorite-\($0.id)" == item.id }) { return L(forme.ko, forme.en) }
            return usual ? species.displayName : L("오리진폼", "Origin Forme")
        }
    }

    static func changeIcon(_ itemId: String?) -> String {
        switch itemId {
        case "prison-bottle": return "🏺"
        case "rusted-sword": return "🗡️"
        case "rusted-shield": return "🛡️"
        default: return itemId?.hasPrefix("meteorite") == true ? "☄️" : "🔮"
        }
    }

    /// The number of the final consonant of a Korean word, 0 for none.
    static func finalConsonant(_ word: String) -> UInt32 {
        guard let last = word.unicodeScalars.last?.value, (0xAC00...0xD7A3).contains(last) else { return 0 }
        return (last - 0xAC00) % 28
    }
}

extension PokemonSpecies {
    /// The looks that change back and forth.
    var formChanges: [PokemonSpecialForm] { specialForms.filter { $0.kind == .change } }
}

extension PokemonSpecialForm {
    var icon: String { kind == .change ? PokemonCatalog.changeIcon(itemId) : kind.icon }
}

extension GameStore {
    /// The items that would change it right now, with the look they give. That is nil for the usual one.
    func formChanges(for pet: OwnedPokemon) -> [(item: EvoShopItemDef, form: PokemonSpecialForm?)] {
        guard canChange(pet.id) else { return [] }
        return otherLooks(of: pet).filter { state.inventory.count(of: $0.item.id) > 0 }
    }

    private func otherLooks(of pet: OwnedPokemon) -> [(item: EvoShopItemDef, form: PokemonSpecialForm?)] {
        guard let looks = PokemonCatalog.shared.species(id: pet.speciesId)?.formChanges, !looks.isEmpty else { return [] }
        let now = pet.activeSpecialForm
        let single = PokemonCatalog.formItems.compactMap { item in
            looks.first { $0.itemId == item.id }.map { (item, $0 == now ? nil : $0) }
        }
        guard single.isEmpty else { return single }
        return PokemonCatalog.meteorites.map { item in (item, looks.first { $0.itemId == item.id }) }.filter { $0.1 != now }
    }

    @discardableResult
    func changeForm(_ petId: UUID, with itemId: String) -> Bool {
        guard let idx = state.owned.firstIndex(where: { $0.id == petId }),
              let species = PokemonCatalog.shared.species(id: state.owned[idx].speciesId),
              let change = formChanges(for: state.owned[idx]).first(where: { $0.item.id == itemId }) else { return false }
        // In a trade the server looks here for the look my friend asked for. None of them has other forms.
        state.owned[idx].unlockedFormIds = change.form.map { [$0.formId] } ?? []
        state.owned[idx].activeFormId = change.form?.formId
        let name = species.displayName, icon = PokemonCatalog.changeIcon(itemId)
        let who = name + (PokemonCatalog.finalConsonant(name) == 0 ? "가" : "이")
        if change.form == nil, change.item.category == .form {
            pushEvent(L("\(icon) \(who) 원래 모습으로 돌아왔어요!", "\(icon) \(name) went back to its usual look!"))
        } else {
            let look = PokemonCatalog.lookName(change.item, change.form, of: species)
            let to = PokemonCatalog.finalConsonant(look) == 0 ? "로" : "으로"
            let into = look.hasSuffix("Forme") ? "its \(look)" : change.form?.englishName ?? look
            pushEvent(L("\(icon) \(who) \(look)\(to) 변했어요!", "\(icon) \(name) changed into \(into)!"))
        }
        changedLook(state.owned[idx])
        return true
    }

    /// Items I do not have although they would work on one of my Pokémon, with its name.
    func recommendedKeyItems() -> [(item: EvoShopItemDef, use: String)] {
        recommendedFusionItems() + (PokemonCatalog.meteorites + PokemonCatalog.formItems).compactMap { item in
            guard state.inventory.count(of: item.id) == 0,
                  let pet = state.owned.first(where: { otherLooks(of: $0).contains { $0.item.id == item.id } }) else { return nil }
            return (item, pet.displayName)
        }
    }
}
