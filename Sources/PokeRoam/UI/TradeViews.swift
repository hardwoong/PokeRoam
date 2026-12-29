import SwiftUI

/// Choosing the Pokémon to give for one of a friend's.
struct TradeDraft: Equatable {
    let friendId: UUID
    let want: FriendRoamingPet
    var petId: UUID? = nil
}

private let tradeTint = Color.indigo

/// Two Pokémon and the arrows between them.
private struct SwapRow: View {
    let give: FriendRoamingPet
    let get: FriendRoamingPet

    var body: some View {
        HStack(spacing: 10) {
            side(L("보내는 포켓몬", "You give"), give)
            Image(systemName: "arrow.left.arrow.right")
                .font(.callout.weight(.bold))
                .foregroundStyle(tradeTint)
            side(L("받는 포켓몬", "You get"), get)
        }
        .frame(maxWidth: .infinity)
    }

    private func side(_ title: String, _ pet: FriendRoamingPet) -> some View {
        VStack(spacing: 3) {
            Text(title).font(.caption2).foregroundStyle(.secondary)
            FriendPetCell(pet: pet, still: true)
                .frame(width: 118)
                .background(Color.primary.opacity(0.05))
                .clipShape(RoundedRectangle(cornerRadius: 8))
        }
    }
}

/// On top of the Friends tab: what friends ask for, and what I am waiting for.
struct TradeCardsView: View {
    @ObservedObject var store: GameStore
    @ObservedObject var uiState: PopoverUIState

    var body: some View {
        ForEach(store.tradeOffers) { offerCard($0) }
        ForEach(store.openTrades) { openCard($0) }
    }

    private func offerCard(_ offer: TradeOffer) -> some View {
        let name = store.friend(withCode: offer.friendCode)?.cachedProfile?.nickname ?? offer.friendCode
        let mine = store.petFor(offer)
        let isAsking = uiState.confirmTradeId == offer.id
        return card(L("🔁 \(name)님의 교환 신청", "🔁 \(name) wants to trade")) {
            SwapRow(give: mine?.looks ?? offer.want, get: offer.give.looks)
            if mine == nil {
                note(L("이 포켓몬이 지금은 없거나, 탐험이나 다른 교환 중이에요.", "You don't have this Pokémon right now, or it is exploring or in another trade."))
            } else if isAsking {
                note(L("교환하면 되돌릴 수 없어요.", "A trade cannot be undone.") + (mine?.isHoldingEverstone == true ? " " + everstoneNote : ""))
            }
            HStack(spacing: 8) {
                button(isAsking ? L("취소", "Back") : L("거절", "Decline"), .secondary) {
                    if isAsking { uiState.confirmTradeId = nil } else { store.declineTrade(offer) }
                }
                if mine != nil {
                    button(isAsking ? L("네, 교환할게요", "Yes, trade") : L("교환하기", "Trade"), tradeTint) {
                        if isAsking { store.acceptTrade(offer) }
                        uiState.confirmTradeId = isAsking ? nil : offer.id
                    }
                }
            }
        }
    }

    private func openCard(_ trade: PokemonTrade) -> some View {
        let title: String
        switch trade.step {
        case .sending: title = L("🔁 \(trade.friendName)님에게 신청하는 중", "🔁 Asking \(trade.friendName)")
        case .cancelling: title = L("🔁 신청을 취소하는 중", "🔁 Cancelling your offer")
        case .accepting: title = L("🔁 \(trade.friendName)님과 교환하는 중", "🔁 Trading with \(trade.friendName)")
        default: title = L("🔁 \(trade.friendName)님의 답을 기다려요", "🔁 Waiting for \(trade.friendName)")
        }
        return card(title) {
            SwapRow(give: trade.pet.looks, get: trade.wanted)
            if trade.step == .waiting {
                note(L("\(trade.friendName)님도 나를 친구로 등록해야 신청이 보여요. 7일 동안 답이 없으면 끝나요.",
                       "\(trade.friendName) sees it if you are on their friends list too. It ends after 7 days without an answer."))
            } else {
                note(L("서버의 답을 기다려요. 연결이 끊겨도 자동으로 이어져요.", "Waiting for the server. It goes on by itself after a lost connection."))
            }
            if trade.step == .waiting || trade.step == .sending {
                button(L("신청 취소", "Cancel offer"), .secondary) { store.cancelTrade(trade.id) }
            }
        }
    }

    private func card<Content: View>(_ title: String, @ViewBuilder content: () -> Content) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(title).font(.subheadline.weight(.semibold)).lineLimit(1)
            content()
        }
        .padding(10)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(tradeTint.opacity(0.12))
        .clipShape(RoundedRectangle(cornerRadius: 10))
    }
}

private var everstoneNote: String { L("지니고 있는 변함없는돌도 함께 가요.", "The Everstone it holds goes with it.") }

private func note(_ text: String) -> some View {
    Text(text)
        .font(.caption2)
        .foregroundStyle(.secondary)
        .fixedSize(horizontal: false, vertical: true)
}

private func button(_ title: String, _ tint: Color, action: @escaping () -> Void) -> some View {
    Button(action: action) {
        Text(title)
            .font(.caption.weight(.semibold))
            .frame(maxWidth: .infinity)
            .padding(.vertical, 6)
            .background(tint.opacity(0.18))
            .foregroundStyle(tint == .secondary ? .primary : tint)
            .clipShape(RoundedRectangle(cornerRadius: 8))
            .contentShape(Rectangle())
    }
    .buttonStyle(.plain)
}

/// On the page of a friend's Pokémon.
struct TradeRequestButton: View {
    @ObservedObject var store: GameStore
    @ObservedObject var uiState: PopoverUIState
    let friend: FriendEntry
    let want: FriendRoamingPet

    var body: some View {
        if !store.state.friendShare.sharingEnabled {
            hint(L("친구 탭에서 내 프로필 공유를 시작하면 교환할 수 있어요.", "Start sharing your profile on the Friends tab to trade."))
        } else if friend.friendCode == nil || friend.cachedProfile?.canTrade != true {
            hint(L("친구가 앱을 새 버전으로 업데이트하면 교환할 수 있어요.", "You can trade once your friend has the new version."))
        } else if let form = want.activeFormId, PokemonCatalog.shared.species(id: want.speciesId)?.specialForm(id: form)?.kind == .fusion {
            hint(L("합체한 포켓몬은 교환할 수 없어요.", "Fused Pokémon cannot be traded."))
        } else {
            button(L("🔁 내 포켓몬과 교환 신청", "🔁 Ask for a trade"), tradeTint) {
                uiState.tradeDraft = TradeDraft(friendId: friend.id, want: want)
            }
        }
    }

    private func hint(_ text: String) -> some View {
        note("🔁 " + text)
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(10)
            .background(Color.secondary.opacity(0.08))
            .clipShape(RoundedRectangle(cornerRadius: 10))
    }
}

/// A page over the tabs with everything I can give.
struct TradePickView: View {
    @ObservedObject var store: GameStore
    @ObservedObject var uiState: PopoverUIState
    let draft: TradeDraft

    var body: some View {
        let pets = store.tradablePokemon.sorted { ($1.level, $0.speciesId) < ($0.level, $1.speciesId) }
        let chosen = pets.first { $0.id == draft.petId }
        VStack(spacing: 0) {
            HStack {
                PageBackButton { uiState.tradeDraft = nil }
                Spacer()
            }
            .overlay { Text(L("누구를 보낼까요?", "Which one will you give?")).font(.subheadline.weight(.semibold)) }
            .padding(.horizontal, 14)
            .padding(.vertical, 8)

            ScrollView {
                LazyVGrid(columns: Array(repeating: GridItem(.flexible(), spacing: 6), count: 4), spacing: 6) {
                    ForEach(pets) { pet in
                        Button {
                            uiState.tradeDraft?.petId = pet.id
                        } label: {
                            FriendPetCell(pet: pet.looks, still: true)
                                .frame(maxWidth: .infinity)
                                .background(pet.id == draft.petId ? tradeTint.opacity(0.28) : Color.primary.opacity(0.05))
                                .clipShape(RoundedRectangle(cornerRadius: 8))
                                .contentShape(Rectangle())
                        }
                        .buttonStyle(.plain)
                    }
                }
                .padding(.horizontal, 12)
                .padding(.bottom, 8)
                if pets.isEmpty {
                    note(L("지금 보낼 수 있는 포켓몬이 없어요. 탐험이나 다른 교환이 끝나면 다시 와 주세요.", "None of your Pokémon is free. Come back after the exploration or the other trade."))
                        .padding(12)
                }
            }

            Divider()
            VStack(alignment: .leading, spacing: 8) {
                if let chosen {
                    SwapRow(give: chosen.looks, get: draft.want)
                    ForEach(notes(chosen), id: \.self) { note($0) }
                    button(L("이대로 교환 신청", "Send this offer"), tradeTint) {
                        store.offerTrade(chosen.id, for: draft.want, to: draft.friendId)
                        uiState.selectedTab = .friends  // closes the pages, the offer is on top there
                    }
                } else {
                    note(L("보낼 포켓몬을 골라 주세요. 친구가 수락하면 서로 바뀌어요.", "Pick the one to give. The two change places when your friend says yes."))
                }
            }
            .padding(12)
            .frame(maxWidth: .infinity, alignment: .leading)
        }
    }

    private func notes(_ pet: OwnedPokemon) -> [String] {
        var notes = [L("친구가 답할 때까지 이 포켓몬은 진화하거나 박사님께 보낼 수 없어요. 신청은 언제든 취소할 수 있어요.",
                       "Until your friend answers, it cannot evolve or be sent away. You can cancel at any time.")]
        if GameStore.evolvesWhenTraded.contains(draft.want.speciesId) {
            notes.append(L("받는 포켓몬은 교환되면 진화해요. 변함없는돌을 지니고 있으면 그대로예요.", "The one you get evolves when traded, unless it holds an Everstone."))
        }
        if pet.isHoldingEverstone { notes.append(everstoneNote) }
        return notes
    }
}
