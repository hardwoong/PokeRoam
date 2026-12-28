import SwiftUI

/// Every Pokémon of one friend, opened from the friend's card.
struct FriendBoxView: View {
    let friend: FriendEntry
    @ObservedObject var uiState: PopoverUIState

    var body: some View {
        let profile = friend.cachedProfile
        let party = profile?.roaming ?? [], box = profile?.boxPets ?? []
        VStack(spacing: 0) {
            HStack {
                PageBackButton { uiState.friendBoxId = nil }
                Spacer()
            }
            .overlay {
                Text(L("\(profile?.nickname ?? "")님의 포켓몬", "\(profile?.nickname ?? "")'s Pokémon"))
                    .font(.subheadline.weight(.semibold))
                    .lineLimit(1)
                    .padding(.horizontal, 70)
            }
            .padding(.horizontal, 14)
            .padding(.vertical, 8)

            ScrollView {
                VStack(alignment: .leading, spacing: 12) {
                    section(L("활동 중 \(party.count)마리", "Roaming: \(party.count)"), party)
                    section(L("보유함 \(box.count)마리", "In the box: \(box.count)"), box, still: true)
                    if let hidden = profile?.hiddenCount, hidden > 0 {
                        Text(FriendProfile.hiddenNote(hidden, isShared: profile?.box != nil))
                            .font(.caption)
                            .foregroundStyle(.secondary)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(.horizontal, 12)
                .padding(.bottom, 12)
            }
        }
    }

    @ViewBuilder private func section(_ title: String, _ pets: [FriendRoamingPet], still: Bool = false) -> some View {
        if !pets.isEmpty {
            VStack(alignment: .leading, spacing: 6) {
                Text(title)
                    .font(.caption.weight(.semibold))
                    .foregroundStyle(.secondary)
                LazyVGrid(columns: Array(repeating: GridItem(.flexible(), spacing: 6), count: 4), spacing: 6) {
                    ForEach(Array(pets.enumerated()), id: \.offset) { _, pet in
                        Button {
                            uiState.openDetail(PokemonDetail(speciesId: pet.speciesId, friendPet: pet, friendId: friend.id))
                        } label: {
                            FriendPetCell(pet: pet, still: still)
                                .frame(maxWidth: .infinity)
                                .background(Color.primary.opacity(0.05))
                                .clipShape(RoundedRectangle(cornerRadius: 8))
                                .contentShape(Rectangle())
                        }
                        .buttonStyle(.plain)
                    }
                }
            }
        }
    }
}

struct FriendPetCell: View {
    let pet: FriendRoamingPet
    var still: Bool = false

    var body: some View {
        if let species = PokemonCatalog.shared.species(id: pet.speciesId) {
            let form = pet.activeFormId.flatMap { species.specialForm(id: $0) }
            VStack(spacing: 2) {
                PokemonThumbnailView(species: species, isShiny: pet.isShiny, specialForm: form, size: 38, animated: true, still: still)
                Text("\(pet.isShiny ? "✨" : "")\(form?.displayName(for: species) ?? species.displayName)")
                    .font(.system(size: 9.5, weight: .semibold))
                    .lineLimit(1)
                Text("\(pet.gender.symbol) Lv.\(pet.level)")
                    .font(.system(size: 9))
                    .foregroundStyle(.secondary)
            }
            .padding(.vertical, 5)
            .padding(.horizontal, 3)
        }
    }
}

/// Top left of every page that covers the tabs. Esc does the same.
struct PageBackButton: View {
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            HStack(spacing: 3) {
                Image(systemName: "chevron.left")
                Text(L("뒤로", "Back"))
            }
            .font(.caption.weight(.semibold))
            .padding(.vertical, 4)
            .padding(.trailing, 8)
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .foregroundStyle(Color.accentColor)
        .keyboardShortcut(.cancelAction)
    }
}
