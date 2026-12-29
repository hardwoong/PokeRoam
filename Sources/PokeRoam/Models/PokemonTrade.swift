import Foundation

/// A trade I am part of, from my request or my yes until both sides have it. Saved, so a closed app or a lost
/// connection only delays it: my Pokémon stays here, locked, until the server says how the trade ended.
struct PokemonTrade: Codable, Identifiable, Equatable {
    enum Step: String, Codable {
        /// My request is on its way.
        case sending
        /// The friend decides.
        case waiting
        /// I take my request back. The friend may have been faster.
        case cancelling
        /// My yes is on its way.
        case accepting
        /// Over. The server still has to hear that I know.
        case done
    }

    let id: String
    let friendCode: String
    let friendName: String
    /// The profile the trade was made under. A cloud save may bring another one meanwhile.
    let code: String
    let secret: String
    /// Mine, as the friend gets it.
    let pet: OwnedPokemon
    let wanted: FriendRoamingPet
    var step: Step
}

/// A friend asks for one of my Pokémon.
struct TradeOffer: Identifiable, Equatable {
    let id: String
    let friendCode: String
    let give: OwnedPokemon
    let want: FriendRoamingPet
}

/// A Pokémon with everything the friend's app needs to keep raising it. `level` is what the server checks.
struct TradedPokemon: Codable {
    let pet: OwnedPokemon

    private enum CodingKeys: String, CodingKey { case level }

    init(_ pet: OwnedPokemon) { self.pet = pet }

    init(from decoder: Decoder) throws { pet = try OwnedPokemon(from: decoder) }

    func encode(to encoder: Encoder) throws {
        try pet.encode(to: encoder)
        var c = encoder.container(keyedBy: CodingKeys.self)
        try c.encode(pet.level, forKey: .level)
    }
}

extension OwnedPokemon {
    var looks: FriendRoamingPet {
        FriendRoamingPet(speciesId: speciesId, level: level, gender: gender, isShiny: isShiny, activeFormId: activeFormId)
    }

    /// Whether this is what a friend asked for. It may have grown since they saw it.
    func fits(_ want: FriendRoamingPet) -> Bool {
        speciesId == want.speciesId && isShiny == want.isShiny && gender == want.gender && level >= want.level
            && (want.activeFormId.map(unlockedFormIds.contains) ?? true)
    }
}

extension GameStore {
    /// These evolve in the original games just by being traded: Kadabra, Machoke, Graveler, Haunter, Boldore, Gurdurr,
    /// Phantump, Pumpkaboo. Those that also have to hold an item still need the Linking Cord.
    static let evolvesWhenTraded: Set<Int> = [64, 67, 75, 93, 525, 533, 708, 710]

    /// A Pokémon promised to a friend stays as it is until the trade is over.
    func isInTrade(_ petId: UUID) -> Bool {
        state.trades.contains { $0.step != .done && $0.pet.id == petId }
    }

    var openTrades: [PokemonTrade] { state.trades.filter { $0.step != .done } }

    var tradablePokemon: [OwnedPokemon] {
        state.owned.filter { !isInTrade($0.id) && !isOnExpedition($0.id) && !isFused($0.id) }
    }

    /// The one I would give: the lowest level that fits.
    func petFor(_ offer: TradeOffer) -> OwnedPokemon? {
        tradablePokemon.filter { $0.fits(offer.want) }.min { $0.level < $1.level }
    }

    func friend(withCode code: String) -> FriendEntry? { state.friends.first { $0.friendCode == code } }

    // MARK: What the user presses

    func offerTrade(_ petId: UUID, for wanted: FriendRoamingPet, to friendId: UUID) {
        guard state.friendShare.sharingEnabled,
              let friend = state.friends.first(where: { $0.id == friendId }), let code = friend.friendCode else { return }
        begin(petId, with: code, id: UUID().uuidString.lowercased(), wanted: wanted, step: .sending)
        friendStatusMessage = L("교환을 신청하는 중…", "Sending your trade offer…")
    }

    func acceptTrade(_ offer: TradeOffer) {
        guard let pet = petFor(offer) else { return }
        tradeOffers.removeAll { $0.id == offer.id }
        begin(pet.id, with: offer.friendCode, id: offer.id, wanted: offer.give.looks, step: .accepting)
        friendStatusMessage = L("교환하는 중…", "Trading…")
    }

    func declineTrade(_ offer: TradeOffer) {
        tradeOffers.removeAll { $0.id == offer.id }
        let (code, secret) = (state.friendShare.friendCode, state.friendShare.deviceSecret)
        Task {
            _ = try? await FriendSyncService.shared.changeTrade(offer.id, "decline", code: code, secret: secret)
            self.syncTrades()
        }
    }

    func cancelTrade(_ id: String) {
        guard let i = state.trades.firstIndex(where: { $0.id == id }), [.sending, .waiting].contains(state.trades[i].step) else { return }
        state.trades[i].step = .cancelling
        saveNow()
        syncTrades()
    }

    private func begin(_ petId: UUID, with friendCode: String, id: String, wanted: FriendRoamingPet, step: PokemonTrade.Step) {
        guard let pet = tradablePokemon.first(where: { $0.id == petId }) else { return }
        state.trades.append(PokemonTrade(
            id: id, friendCode: friendCode, friendName: friend(withCode: friendCode)?.cachedProfile?.nickname ?? friendCode,
            code: state.friendShare.friendCode, secret: state.friendShare.deviceSecret, pet: pet, wanted: wanted, step: step
        ))
        saveNow()  // Before the server hears of it
        syncTrades()
    }

    // MARK: Server

    func refreshTradesIfStale() {
        if Date().timeIntervalSince(lastTradeSync) >= 15 { syncTrades() }
    }

    /// Runs at launch, every 10 minutes, on the open Friends tab and after every choice. One round at a time.
    func syncTrades() {
        guard mayUseFriendServer else { return }
        guard !isTrading else {
            tradesQueued = true
            return
        }
        guard state.friendShare.sharingEnabled || !state.trades.isEmpty else {
            tradeOffers = []
            return
        }
        isTrading = true
        lastTradeSync = Date()
        Task {
            repeat {
                self.tradesQueued = false
                await self.runTrades()
            } while self.tradesQueued
            self.isTrading = false
        }
    }

    private func runTrades() async {
        for id in state.trades.map(\.id) { await advance(id) }
        var profiles = state.trades.filter { $0.step == .waiting }.map { AbandonedProfile(code: $0.code, secret: $0.secret) }
        if state.friendShare.sharingEnabled {
            profiles.append(AbandonedProfile(code: state.friendShare.friendCode, secret: state.friendShare.deviceSecret))
        } else {
            tradeOffers = []
        }
        var asked: Set<String> = []
        for profile in profiles where asked.insert(profile.code).inserted {
            guard let list = try? await FriendSyncService.shared.fetchTrades(code: profile.code, secret: profile.secret) else { continue }
            for sent in list.sent { settle(sent) }
            if profile.code == state.friendShare.friendCode, state.friendShare.sharingEnabled { show(list.received) }
        }
        for trade in state.trades where trade.step == .done { await advance(trade.id) }
    }

    /// Sends what the trade is waiting to say. Without an answer it stays as it is and is sent again next time.
    private func advance(_ id: String) async {
        guard let trade = state.trades.first(where: { $0.id == id }) else { return }
        let action: String
        switch trade.step {
        case .waiting: return
        case .sending: action = "offer"
        case .cancelling: action = "cancel"
        case .accepting: action = "accept"
        case .done: action = "done"
        }
        guard let answer = try? await FriendSyncService.shared.changeTrade(
            id, action, code: trade.code, secret: trade.secret,
            to: trade.friendCode, give: trade.pet, want: trade.wanted
        ) else { return }

        if trade.step == .done {
            state.trades.removeAll { $0.id == id }
            saveNow()
        } else if let reason = answer.reason {
            release(trade, why: Self.refusal(reason, wasAccepting: trade.step == .accepting), isKnownToServer: false)
        } else if answer.status == "accepted" {
            finish(id, received: answer.pet)
        } else if answer.status == "offered" {
            // Not if I took it back while it was on its way
            guard let i = state.trades.firstIndex(where: { $0.id == id }), state.trades[i].step == .sending else { return }
            state.trades[i].step = .waiting
            friendStatusMessage = L("\(trade.friendName)님에게 교환을 신청했어요.", "You asked \(trade.friendName) for a trade.")
            saveNow()
        } else {
            release(trade, why: L("교환 신청을 취소했어요.", "Your trade offer is cancelled."))
        }
    }

    /// What became of a request I am waiting for.
    private func settle(_ sent: SentTrade) {
        guard let trade = state.trades.first(where: { $0.id == sent.id }), trade.step == .waiting || trade.step == .cancelling else { return }
        switch sent.status {
        case "accepted":
            finish(trade.id, received: sent.pet)
        case "declined":
            release(trade, why: L("\(trade.friendName)님이 교환을 거절했어요.", "\(trade.friendName) declined the trade."))
        case "expired":
            release(trade, why: L("\(trade.friendName)님이 7일 동안 답하지 않아 교환 신청이 끝났어요.", "\(trade.friendName) did not answer for 7 days, so your trade offer has ended."))
        default:
            break
        }
    }

    private func show(_ received: [TradeOffer]) {
        let known = Set(state.friends.compactMap(\.friendCode))
        let offers = received.filter { offer in
            known.contains(offer.friendCode) && !state.trades.contains { $0.id == offer.id }
                && PokemonCatalog.shared.species(id: offer.give.speciesId) != nil && PokemonCatalog.shared.species(id: offer.want.speciesId) != nil
        }
        let isNew = offers.contains { offer in !seenOfferIds.contains(offer.id) }
        if tradeOffers != offers { tradeOffers = offers }
        if isNew { hasNewTradeOffer = true }
    }

    /// The Friends tab is open, so the sign in the menu bar has done its work.
    func markTradeOffersSeen() {
        seenOfferIds.formUnion(tradeOffers.map(\.id))
        if hasNewTradeOffer { hasNewTradeOffer = false }
    }

    /// My Pokémon is free again.
    private func release(_ trade: PokemonTrade, why: String, isKnownToServer: Bool = true) {
        guard let i = state.trades.firstIndex(where: { $0.id == trade.id }) else { return }
        if isKnownToServer { state.trades[i].step = .done } else { state.trades.remove(at: i) }
        friendStatusMessage = why
        pushEvent("🔁 \(why)")
        saveNow()
    }

    private static func refusal(_ reason: String, wasAccepting: Bool) -> String {
        switch reason {
        case "too_many":
            return L("교환 신청은 한 번에 5개까지예요. 기다리는 신청을 취소하고 다시 해 주세요.", "You can have 5 open trade offers. Cancel one and try again.")
        case "friend_busy":
            return L("친구에게 온 신청이 너무 많아요. 나중에 다시 해 주세요.", "Your friend has too many offers right now. Try again later.")
        case "auth":
            return L("내 프로필이 아직 서버에 없어요. '지금 갱신'을 누르고 다시 해 주세요.", "Your profile is not on the server yet. Press Sync Now and try again.")
        default:
            return wasAccepting
                ? L("친구가 신청을 취소했거나 기간이 지나서 교환하지 못했어요.", "Your friend cancelled the offer or it has expired.")
                : L("교환을 신청하지 못했어요.", "Your trade offer could not be sent.")
        }
    }

    /// The one place where Pokémon change hands. Both changes and the end of the trade are saved together.
    private func finish(_ id: String, received: OwnedPokemon?) {
        guard let i = state.trades.firstIndex(where: { $0.id == id }), state.trades[i].step != .done else { return }
        let trade = state.trades[i]
        let asker = trade.step != .accepting
        let mine = state.owned.firstIndex { $0.id == trade.pet.id }
        let new = arrived(received, wanted: trade.wanted, isRoaming: mine.map { state.owned[$0].isRoaming } ?? false)
        if let mine { state.owned[mine] = new } else { state.owned.append(new) }
        state.discoveredSpeciesIds.insert(new.speciesId)
        if new.isShiny { state.discoveredShinyIds.insert(new.speciesId) }
        if asker { state.trades[i].step = .done } else { state.trades.remove(at: i) }
        saveNow()

        let message = L(
            "\(trade.friendName)님과 교환했어요! \(trade.pet.displayName) → \(new.displayName)",
            "Traded with \(trade.friendName)! \(trade.pet.displayName) → \(new.displayName)"
        )
        friendStatusMessage = message
        pushEvent("🔁 \(message)")
        addDiary(
            icon: "🔁",
            messageKo: "\(trade.friendName)님에게 \(trade.pet.displayNameKo)을(를) 보내고 \(new.displayNameKo)을(를) 받았어요!",
            messageEn: "Sent \(trade.pet.displayName) to \(trade.friendName) and got \(new.displayName)!"
        )
        onOverlayConfigChanged?()
        if Self.evolvesWhenTraded.contains(new.speciesId), !new.isHoldingEverstone,
           let idx = state.owned.firstIndex(where: { $0.id == new.id }),
           let species = PokemonCatalog.shared.species(id: new.speciesId),
           let evolution = species.eligibleItemEvolutions(for: new.gender).first(where: { $0.itemId == "linking-cord" }),
           let evolved = PokemonCatalog.shared.species(id: evolution.toId) {
            performEvolution(at: idx, from: species, to: evolved, reason: L("통신교환", "Trade"), showCeremony: true)
        }
        saveNow()
    }

    /// The friend's Pokémon as one of mine. It comes from another computer, so what this app cannot have is left out.
    private func arrived(_ pet: OwnedPokemon?, wanted: FriendRoamingPet, isRoaming: Bool) -> OwnedPokemon {
        let speciesId = pet?.speciesId ?? wanted.speciesId
        let species = PokemonCatalog.shared.species(id: speciesId)
        let forms = (pet?.unlockedFormIds ?? []).filter { ![nil, .fusion].contains(species?.specialForm(id: $0)?.kind) }
        let ep = pet?.growthEP ?? PokemonCatalog.shared.epThreshold(for: speciesId, level: wanted.level)
        return OwnedPokemon(
            id: UUID(), speciesId: speciesId, isShiny: pet?.isShiny ?? wanted.isShiny,
            hatchedAt: min(pet?.hatchedAt ?? Date(), Date()),
            growthEP: min(max(ep.isFinite ? ep : 0, 0), PokemonCatalog.shared.lineMaxGrowthEP(for: speciesId)),
            isRoaming: isRoaming, unlockedFormIds: forms,
            activeFormId: pet?.activeFormId.flatMap { forms.contains($0) ? $0 : nil },
            isHoldingEverstone: pet?.isHoldingEverstone ?? false,
            gender: pet?.gender ?? wanted.gender, nature: pet?.nature,
            friendship: 0,  // It has yet to get used to me
            stepsWalked: max(0, pet?.stepsWalked ?? 0), masteryRewardClaimed: pet?.masteryRewardClaimed ?? false
        )
    }
}

// MARK: - Requests

struct SentTrade: Decodable {
    let id: String
    let status: String
    let pet: OwnedPokemon?

    private enum CodingKeys: String, CodingKey { case id, status, pet }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        id = try c.decode(String.self, forKey: .id)
        status = try c.decode(String.self, forKey: .status)
        pet = (try? c.decodeIfPresent(TradedPokemon.self, forKey: .pet))?.pet
    }
}

struct TradeAnswer: Decodable {
    var status: String? = nil
    var pet: OwnedPokemon? = nil
    /// Set if the server has refused for good.
    var reason: String? = nil

    private enum CodingKeys: String, CodingKey { case status, pet, reason }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        status = try c.decodeIfPresent(String.self, forKey: .status)
        reason = try c.decodeIfPresent(String.self, forKey: .reason)
        pet = (try? c.decodeIfPresent(TradedPokemon.self, forKey: .pet))?.pet
    }
}

extension FriendSyncService {
    private struct Request: Encodable {
        let code: String
        var to: String? = nil
        var give: TradedPokemon? = nil
        var want: FriendRoamingPet? = nil
        var pet: TradedPokemon? = nil
    }

    private struct Received: Decodable {
        let id: String, from: String, give: TradedPokemon, want: FriendRoamingPet
    }

    /// One unreadable entry does not hide the others.
    private struct Lenient<T: Decodable>: Decodable {
        let value: T?
        init(from decoder: Decoder) throws { value = try? T(from: decoder) }
    }

    private struct List: Decodable {
        let sent: [Lenient<SentTrade>]
        let received: [Lenient<Received>]
    }

    func fetchTrades(code: String, secret: String) async throws -> (sent: [SentTrade], received: [TradeOffer]) {
        let list = try JSONDecoder().decode(List.self, from: try await tradeRequest("trades/\(code)", secret: secret, body: nil))
        return (list.sent.compactMap(\.value), list.received.compactMap(\.value).map {
            TradeOffer(id: $0.id, friendCode: $0.from, give: $0.give.pet, want: $0.want)
        })
    }

    /// Throws if there was no clear answer. The request may then have arrived or not.
    func changeTrade(
        _ id: String, _ action: String, code: String, secret: String,
        to: String? = nil, give: OwnedPokemon? = nil, want: FriendRoamingPet? = nil
    ) async throws -> TradeAnswer {
        var body = Request(code: code)
        if action == "offer" { (body.to, body.give, body.want) = (to, give.map(TradedPokemon.init), want) }
        if action == "accept" { body.pet = give.map(TradedPokemon.init) }
        let data = try await tradeRequest("trade/\(id)/\(action)", secret: secret, body: try JSONEncoder().encode(body))
        let answer = try JSONDecoder().decode(TradeAnswer.self, from: data)
        guard answer.status != nil || answer.reason != nil else { throw FriendSyncError.networkFailed("HTTP") }
        return answer
    }

    private func tradeRequest(_ path: String, secret: String, body: Data?) async throws -> Data {
        guard let url = URL(string: "\(Self.workerBaseURL)/api/\(path)") else { throw FriendSyncError.invalidSource }
        var req = URLRequest(url: url)
        req.httpMethod = body == nil ? "GET" : "POST"
        req.setValue("Bearer \(secret)", forHTTPHeaderField: "Authorization")
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        req.setValue("PokeRoam-macOS/1.8", forHTTPHeaderField: "User-Agent")
        req.httpBody = body
        return try await session.data(for: req).0
    }
}
