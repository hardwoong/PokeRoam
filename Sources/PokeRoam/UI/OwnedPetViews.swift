import SwiftUI

/// One Pokémon on the Party tab, which is laid out like the Pokédex. A click opens its page with all the buttons.
struct OwnedPetCell: View {
    @ObservedObject var store: GameStore
    @ObservedObject var uiState: PopoverUIState
    let pet: OwnedPokemon
    let species: PokemonSpecies

    var body: some View {
        VStack(spacing: 3) {
            Button {
                uiState.openDetail(PokemonDetail(speciesId: pet.speciesId, petId: pet.id))
            } label: {
                VStack(spacing: 2) {
                    PokemonThumbnailView(
                        species: species, isShiny: pet.isShiny, specialForm: pet.activeSpecialForm, size: 44, animated: true, still: !pet.isRoaming
                    )
                    .frame(maxWidth: .infinity)
                    .overlay(alignment: .topLeading) {
                        if store.roamingPokemon.first?.id == pet.id {
                            Image(systemName: "crown.fill").font(.system(size: 9)).foregroundStyle(.orange)
                        }
                    }
                    .overlay(alignment: .topTrailing) { mark }
                    Text("\(pet.isShiny ? "✨" : "")\(pet.displayName)")
                        .font(.system(size: 10, weight: .semibold))
                        .lineLimit(1)
                    HStack(spacing: 2) {
                        if pet.gender != .genderless {
                            Text(pet.gender.symbol).foregroundStyle(pet.gender == .male ? .blue : .pink)
                        }
                        Text("Lv.\(pet.level)").foregroundStyle(.secondary)
                    }
                    .font(.system(size: 9.5).monospacedDigit())
                }
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .help(pet.displayName)
            RoamButton(store: store, pet: pet)
        }
        .padding(.vertical, 6)
        .padding(.horizontal, 4)
        .background(pet.isRoaming ? Color.accentColor.opacity(0.12) : Color.secondary.opacity(0.07))
        .clipShape(RoundedRectangle(cornerRadius: 8))
        .contextMenu { PetMenu(store: store, uiState: uiState, pet: pet, species: species) }
    }

    @ViewBuilder private var mark: some View {
        if store.isInTrade(pet.id) {
            Text("🔁").font(.system(size: 9))
        } else if PetActions(store: store, pet: pet, species: species).canEvolveNow {
            Image(systemName: "arrow.up.circle.fill")
                .font(.system(size: 11))
                .foregroundStyle(.yellow)
                .help(L("지금 진화할 수 있어요", "Ready to evolve"))
        }
    }
}

struct ChoiceChip: View {
    let title: String
    let isOn: Bool
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            Text(title)
                .font(.caption2.weight(.semibold))
                .padding(.horizontal, 8)
                .padding(.vertical, 4)
                .background(isOn ? Color.accentColor : Color.secondary.opacity(0.14))
                .foregroundStyle(isOn ? .white : .primary)
                .clipShape(Capsule())
        }
        .buttonStyle(.plain)
    }
}

/// Everyone I own, with the order to choose on top.
struct OwnedList: View {
    @ObservedObject var store: GameStore
    @ObservedObject var uiState: PopoverUIState

    var body: some View {
        VStack(spacing: 8) {
            HStack(spacing: 5) {
                ForEach(OwnedSort.allCases, id: \.self) { sort in
                    ChoiceChip(title: sort.title, isOn: store.state.settings.ownedSort == sort) {
                        store.updateSettings { $0.ownedSort = sort }
                    }
                }
                Spacer()
            }
            // One grid each: with headers in between, a single one guesses its own height wrong
            ForEach(store.state.settings.ownedSort.groups(store.state.owned)) { group in
                VStack(spacing: 6) {
                    if let generation = group.generation {
                        OwnedGroupHeader(generation: generation, count: group.members.count)
                    }
                    LazyVGrid(columns: Array(repeating: GridItem(.flexible(), spacing: 6), count: 4), spacing: 6) {
                        ForEach(group.members, id: \.pet.id) { pet, species in
                            OwnedPetCell(store: store, uiState: uiState, pet: pet, species: species)
                        }
                    }
                }
            }
        }
    }
}

/// Starts the Pokémon of one generation on the Party tab.
struct OwnedGroupHeader: View {
    let generation: Int
    let count: Int

    var body: some View {
        HStack(spacing: 5) {
            Text(L("\(generation)세대", "Gen \(generation)")).fontWeight(.semibold)
            Text(L("\(count)마리", "\(count)")).foregroundStyle(.secondary)
            Rectangle().fill(Color.secondary.opacity(0.2)).frame(height: 1)
        }
        .font(.caption)
        .padding(.top, 2)
        .padding(.horizontal, 2)
    }
}

/// Sends a Pokémon to the desktop or lets it rest.
struct RoamButton: View {
    @ObservedObject var store: GameStore
    let pet: OwnedPokemon

    var body: some View {
        if store.isAway(pet.id) {
            let item = store.fusedHost(of: pet.id)?.activeSpecialForm?.itemId
            HStack(spacing: 3) {
                EvoItemSpriteView(slug: item ?? "town-map", size: 12)
                Text(item == nil ? L("탐험 중", "Away") : L("합체 중", "Fused"))
            }
            .font(.caption2.weight(.semibold))
            .padding(.horizontal, 7)
            .padding(.vertical, 3)
            .background(Color.teal.opacity(0.18))
            .foregroundStyle(.teal)
            .clipShape(Capsule())
        } else {
            Button {
                store.toggleRoaming(for: pet.id)
            } label: {
                Text(pet.isRoaming ? L("쉬기", "Rest") : L("출동", "Roam"))
                    .font(.caption2.weight(.semibold))
                    .padding(.horizontal, 10)
                    .padding(.vertical, 4)
                    .background(pet.isRoaming ? Color.secondary.opacity(0.16) : Color.accentColor.opacity(0.2))
                    .foregroundStyle(pet.isRoaming ? .primary : Color.accentColor)
                    .clipShape(Capsule())
            }
            .buttonStyle(.plain)
        }
    }
}

/// Right-click menu of an owned Pokémon.
struct PetMenu: View {
    @ObservedObject var store: GameStore
    let uiState: PopoverUIState
    let pet: OwnedPokemon
    let species: PokemonSpecies

    var body: some View {
        if !store.isAway(pet.id) {
            if store.roamingPokemon.first?.id != pet.id {
                Button(L("👑 대표 포켓몬으로 지정", "👑 Set as Lead Pokémon")) { store.setLeadPokemon(pet.id) }
            }
            Button(pet.isRoaming ? L("바탕화면에서 쉬기", "Rest from Desktop") : L("바탕화면으로 출동", "Send to Desktop")) {
                store.toggleRoaming(for: pet.id)
            }
        }
        if store.canSendToProfessor(pet.id) {
            Divider()
            Button(role: .destructive) {
                // Its page asks once more
                uiState.openDetail(PokemonDetail(speciesId: pet.speciesId, petId: pet.id))
                uiState.confirmReleasePetId = pet.id
            } label: {
                Text(L("박사님께 보내기 (+\(species.releaseRefund(for: pet)) 코인)", "Send to Professor (+\(species.releaseRefund(for: pet)) Coins)"))
            }
        }
    }
}

extension GameStore {
    func canSendToProfessor(_ petId: UUID) -> Bool {
        state.owned.count > 1 && !isOnExpedition(petId) && !isInTrade(petId) && !isFused(petId)
    }
}

extension PokemonSpecies {
    func releaseRefund(for pet: OwnedPokemon) -> Int { rarity.releaseCoinRefund * (pet.isShiny ? 2 : 1) }
}

/// Everything I can do with an owned Pokémon, on top of its page.
struct PetCareCard: View {
    @ObservedObject var store: GameStore
    @ObservedObject var uiState: PopoverUIState
    let pet: OwnedPokemon
    let species: PokemonSpecies

    var body: some View {
        let refund = species.releaseRefund(for: pet)
        VStack(alignment: .leading, spacing: 8) {
            HStack(spacing: 6) {
                RoamButton(store: store, pet: pet)
                if store.roamingPokemon.first?.id == pet.id {
                    Text(L("👑 대표", "👑 Lead"))
                        .font(.caption2.weight(.semibold))
                        .foregroundStyle(.orange)
                } else if !store.isAway(pet.id) {
                    small(L("👑 대표로 지정", "👑 Set as Lead"), .orange) { store.setLeadPokemon(pet.id) }
                }
                Spacer(minLength: 4)
                if store.canSendToProfessor(pet.id), uiState.confirmReleasePetId != pet.id {
                    Button(L("박사님께 보내기 (+\(refund) 코인)", "Send to Professor (+\(refund) Coins)")) {
                        uiState.confirmReleasePetId = pet.id
                    }
                    .buttonStyle(.plain)
                    .font(.caption2)
                    .foregroundStyle(.secondary)
                }
            }
            if store.canSendToProfessor(pet.id), uiState.confirmReleasePetId == pet.id {
                HStack(spacing: 6) {
                    Text(L("박사님께 보낼까요? 돌아오지 않아요. (+\(refund)코인)", "Send to Professor? It won't come back. (+\(refund) Coins)"))
                        .font(.caption2.weight(.medium))
                        .foregroundStyle(.orange)
                        .fixedSize(horizontal: false, vertical: true)
                    Spacer(minLength: 4)
                    small(L("취소", "Cancel"), .secondary) { uiState.confirmReleasePetId = nil }
                    small(L("보내기", "Confirm"), .red) {
                        if store.sendToProfessor(petId: pet.id) != nil { uiState.closeDetail() }
                    }
                }
            }
            PetActions(store: store, pet: pet, species: species, wraps: true)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(12)
        .background(Color.secondary.opacity(0.08))
        .clipShape(RoundedRectangle(cornerRadius: 10))
    }

    private func small(_ title: String, _ tint: Color, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            Text(title)
                .font(.caption2.weight(.semibold))
                .padding(.horizontal, 8)
                .padding(.vertical, 4)
                .background(tint.opacity(0.18))
                .foregroundStyle(tint)
                .clipShape(Capsule())
        }
        .buttonStyle(.plain)
    }
}

/// Evolutions, items and forms. Only what works right now is listed.
struct PetActions: View {
    @ObservedObject var store: GameStore
    let pet: OwnedPokemon
    let species: PokemonSpecies
    /// Goes on in the next line instead of scrolling sideways.
    var wraps = false

    private var usableItemEvos: [PokemonEvolution] {
        species.eligibleItemEvolutions(for: pet.gender).filter { evo in
            guard let itemId = evo.itemId else { return false }
            return store.state.inventory.count(of: itemId) > 0
        }
    }

    private var visibleSpecialForms: [PokemonSpecialForm] {
        species.specialForms.filter { form in
            form.kind.isPowerUp && (pet.unlockedFormIds.contains(form.formId)
                || (form.kind == .mega ? store.state.inventory.megaStones : store.state.inventory.maxSoups) > 0)
        }
    }

    private var canEvolveGimmighoul: Bool { species.id == 999 && store.state.coins >= 999 }
    private var readyAutoEvo: PokemonEvolution? {
        store.state.settings.manualHatchAndEvo ? store.readyAutoEvolution(for: pet) : nil
    }
    private var canEquipEverstone: Bool {
        species.hasAnyEvolution(for: pet.gender) && !pet.isHoldingEverstone && store.state.inventory.everstones > 0
    }

    var canEvolveNow: Bool { readyAutoEvo != nil || !usableItemEvos.isEmpty || canEvolveGimmighoul }

    private var hasActions: Bool {
        canEvolveNow
            || !visibleSpecialForms.isEmpty
            || (store.state.inventory.rareCandies > 0 && !pet.isMastered)
            || pet.isHoldingEverstone
            || canEquipEverstone
            || !store.fusions(for: pet).isEmpty
            || store.canSeparate(pet)
            || !store.formChanges(for: pet).isEmpty
    }

    var body: some View {
        if let trade = store.openTrades.first(where: { $0.pet.id == pet.id }) {
            Text(L("🔁 \(trade.friendName)님과 교환 중이에요. 끝날 때까지 이대로 있어요.", "🔁 In a trade with \(trade.friendName). It stays as it is until then."))
                .font(.caption2)
                .foregroundStyle(.indigo)
                .lineLimit(1)
        } else if let host = store.fusedHost(of: pet.id) {
            HStack(spacing: 6) {
                let name = PokemonCatalog.shared.species(id: host.speciesId)?.displayName ?? ""
                Text(L("🧬 \(name)와 합체 중이에요. 풀면 그대로 돌아와요.", "🧬 Fused with \(name). It comes back unchanged."))
                    .font(.caption2)
                    .foregroundStyle(.indigo)
                if store.canSeparate(host) { fusionButton(nil, L("합체 풀기", "Separate")) { store.separate(host.id) } }
            }
        } else if hasActions {
            if wraps {
                WrappingRow(spacing: 6) { buttons }
            } else {
                ScrollView(.horizontal, showsIndicators: false) {
                    HStack(spacing: 6) { buttons }
                }
            }
        }
    }

    private func fusionButton(_ item: String?, _ title: String, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            HStack(spacing: 3) {
                if let item { EvoItemSpriteView(slug: item, size: 12) }
                Text(title)
            }
            .font(.caption2.weight(.semibold))
            .padding(.horizontal, 7)
            .padding(.vertical, 3)
            .background(Color.indigo.opacity(0.2))
            .foregroundStyle(.indigo)
            .clipShape(Capsule())
        }
        .buttonStyle(.plain)
    }

    @ViewBuilder private var fusionButtons: some View {
        ForEach(store.fusions(for: pet), id: \.form) { form, partner in
            let look = form.displayName(for: species)
            fusionButton(form.itemId, L("합체: \(partner.displayName) Lv.\(partner.level) → \(look)", "Fuse: \(partner.displayName) Lv.\(partner.level) → \(look)")) {
                store.fuse(pet.id, into: form.formId)
            }
        }
        if let next = store.ultraChange(for: pet) {
            fusionButton(species.ultraForm?.itemId, "→ \(next.displayName(for: species))") { store.changeUltra(pet.id) }
        }
        if store.canSeparate(pet) {
            fusionButton(nil, L("합체 풀기", "Separate")) { store.separate(pet.id) }
        }
        ForEach(store.formChanges(for: pet), id: \.item) { item, form in
            fusionButton(item.id, "→ \(PokemonCatalog.lookName(item, form, of: species))") { store.changeForm(pet.id, with: item.id) }
        }
    }

    @ViewBuilder private var buttons: some View {
        if let readyEvo = readyAutoEvo,
           let targetSp = PokemonCatalog.shared.species(id: readyEvo.toId) {
            Button {
                _ = store.triggerManualEvolution(for: pet.id)
            } label: {
                Text(L("✨ 진화! (→ \(targetSp.nameKo))", "✨ Evolve! (→ \(targetSp.nameEn))"))
                    .font(.caption2.weight(.bold))
                    .padding(.horizontal, 9)
                    .padding(.vertical, 3.5)
                    .background(Color.yellow.opacity(0.26))
                    .foregroundStyle(.orange)
                    .clipShape(Capsule())
            }
            .buttonStyle(.plain)
        }
        ForEach(Array(usableItemEvos.enumerated()), id: \.offset) { _, evo in
            if let itemId = evo.itemId,
               let itemDef = PokemonCatalog.evoItemById[itemId],
               let targetSp = PokemonCatalog.shared.species(id: evo.toId) {
                let ownedQty = store.state.inventory.count(of: itemId)
                Button {
                    store.useEvoItem(on: pet.id, evolution: evo)
                } label: {
                    HStack(spacing: 3) {
                        EvoItemSpriteView(slug: itemId, size: 12)
                        Text("\(itemDef.displayName) → \(targetSp.displayName)")
                    }
                    .font(.caption2.weight(.semibold))
                    .padding(.horizontal, 7)
                    .padding(.vertical, 3)
                    .background(Color.mint.opacity(0.24))
                    .foregroundStyle(Color.teal)
                    .clipShape(Capsule())
                }
                .buttonStyle(.plain)
                .help(L("클릭해서 \(targetSp.nameKo)(으)로 진화 (보유 \(ownedQty)개)", "Click to evolve into \(targetSp.nameEn) (Owned: \(ownedQty))"))
            }
        }
        if pet.isHoldingEverstone || canEquipEverstone {
            Button {
                store.toggleEverstone(on: pet.id)
            } label: {
                HStack(spacing: 3) {
                    ItemSpriteView(kind: .everstone, size: 12)
                    Text(pet.isHoldingEverstone ? L("진화 잠금 해제", "Remove Everstone") : L("변함없는돌 장착", "Give Everstone"))
                }
                .font(.caption2.weight(.semibold))
                .padding(.horizontal, 7)
                .padding(.vertical, 3)
                .background(pet.isHoldingEverstone ? Color.orange.opacity(0.24) : Color.secondary.opacity(0.18))
                .foregroundStyle(pet.isHoldingEverstone ? .orange : .primary)
                .clipShape(Capsule())
            }
            .buttonStyle(.plain)
        }

        if store.state.inventory.rareCandies > 0 && !pet.isMastered {
            Button {
                store.useRareCandy(on: pet.id)
            } label: {
                HStack(spacing: 3) {
                    ItemSpriteView(kind: .rareCandy, size: 12)
                    Text(L("사탕 +5Lv", "Candy +5Lv"))
                }
                .font(.caption2.weight(.semibold))
                .padding(.horizontal, 7)
                .padding(.vertical, 3)
                .background(Color.blue.opacity(0.18))
                .foregroundStyle(.blue)
                .clipShape(Capsule())
            }
            .buttonStyle(.plain)
        }

        if canEvolveGimmighoul {
            Button {
                store.evolveGimmighoulWith999Coins(petId: pet.id)
            } label: {
                HStack(spacing: 3) {
                    ItemSpriteView(kind: .gimmighoulCoin, size: 12)
                    Text(L("999 타부자고 진화", "999 → Gholdengo"))
                }
                .font(.caption2.weight(.semibold))
                .padding(.horizontal, 7)
                .padding(.vertical, 3)
                .background(Color.yellow.opacity(0.25))
                .foregroundStyle(.orange)
                .clipShape(Capsule())
            }
            .buttonStyle(.plain)
        }

        fusionButtons

        if !pet.unlockedFormIds.isEmpty && pet.activeFormId != nil && pet.fusedPartnerId == nil && pet.activeSpecialForm?.kind != .change {
            Button {
                store.setActiveForm(petId: pet.id, formId: nil)
            } label: {
                Text(L("일반 폼", "Base Form"))
                    .font(.caption2.weight(.semibold))
                    .padding(.horizontal, 7)
                    .padding(.vertical, 3)
                    .background(Color.secondary.opacity(0.16))
                    .clipShape(Capsule())
            }
            .buttonStyle(.plain)
        }

        ForEach(visibleSpecialForms) { form in
            let unlocked = pet.unlockedFormIds.contains(form.formId)
            let isActive = pet.activeFormId == form.formId
            let tint: Color = form.kind == .mega ? .purple : .red
            let formLabel = form.displayName(for: species)

            Button {
                if unlocked {
                    store.setActiveForm(petId: pet.id, formId: isActive ? nil : form.formId)
                } else {
                    store.unlockSpecialForm(petId: pet.id, form: form)
                }
            } label: {
                let label = unlocked
                    ? (isActive ? L("\(formLabel) 적용중", "\(formLabel) Active") : formLabel)
                    : L("\(formLabel) 해금", "Unlock \(formLabel)")
                HStack(spacing: 3) {
                    FormIconView(form: form, size: 12)
                    Text(label)
                }
                .font(.caption2.weight(.semibold))
                .padding(.horizontal, 7)
                .padding(.vertical, 3)
                .background(isActive ? tint.opacity(0.32) : tint.opacity(0.16))
                .foregroundStyle(tint)
                .clipShape(Capsule())
            }
            .buttonStyle(.plain)
            .help(unlocked ? L("클릭해서 폼 전환", "Click to switch form") : L("클릭해서 \(formLabel) 해금", "Click to unlock \(formLabel)"))
        }
    }
}

/// The item behind a special form.
struct FormIconView: View {
    let form: PokemonSpecialForm
    let size: CGFloat

    var body: some View {
        if let item = form.itemId {
            EvoItemSpriteView(slug: item, size: size)
        } else {
            ItemSpriteView(kind: form.kind == .mega ? .megaStone : .maxSoup, size: size)
        }
    }
}

/// Puts views next to each other and starts a new line when there is no more room.
struct WrappingRow: Layout {
    var spacing: CGFloat

    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        place(subviews, width: proposal.width ?? .infinity).size
    }

    func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        for (view, spot) in zip(subviews, place(subviews, width: bounds.width).spots) {
            view.place(at: CGPoint(x: bounds.minX + spot.x, y: bounds.minY + spot.y), proposal: ProposedViewSize(width: bounds.width, height: nil))
        }
    }

    private func place(_ subviews: Subviews, width: CGFloat) -> (spots: [CGPoint], size: CGSize) {
        var spots: [CGPoint] = [], x: CGFloat = 0, y: CGFloat = 0, line: CGFloat = 0, widest: CGFloat = 0
        for view in subviews {
            let size = view.sizeThatFits(.unspecified)
            if x > 0, x + size.width > width {
                (x, y, line) = (0, y + line + spacing, 0)
            }
            spots.append(CGPoint(x: x, y: y))
            x += size.width + spacing
            line = max(line, size.height)
            widest = max(widest, x - spacing)
        }
        return (spots, CGSize(width: widest, height: y + line))
    }
}
