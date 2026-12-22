import Foundation

/// One-shot claim for a single event or game round. A ticket can only be paid once, so double clicks or
/// overlapping code paths never pay twice. Tickets live in memory only: a crash or quit simply drops them.
@MainActor
final class RewardTicket {
    let key: String
    fileprivate(set) var isSettled = false

    /// Counts the round as shown in the local statistics.
    init(key: String) {
        self.key = key
        GameStore.shared.recordMiniGameShown(key)
    }
}

/// Single entry point for every mini-game payout. Coins always go through `GameStore`.
@MainActor
enum RewardManager {
    /// Returns the coins actually paid, or nil when the ticket was already settled.
    @discardableResult
    static func pay(
        _ ticket: RewardTicket,
        coins: Int,
        isActiveGame: Bool = false,
        reactionSeconds: Double? = nil,
        score: Int = 0
    ) -> Int? {
        guard !ticket.isSettled else { return nil }
        ticket.isSettled = true
        return GameStore.shared.grantMiniGameReward(
            key: ticket.key,
            coins: coins,
            isActiveGame: isActiveGame,
            reactionSeconds: reactionSeconds,
            score: score
        )
    }

    /// Closes a failed round. Nothing is ever deducted.
    static func forfeit(_ ticket: RewardTicket) {
        ticket.isSettled = true
    }
}
