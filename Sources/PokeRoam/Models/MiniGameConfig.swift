import Foundation

// MARK: - User-facing enums

enum DesktopEventKind: String, Codable, CaseIterable, Identifiable {
    case visitor
    case ditto
    case snorlax
    case balloon

    var id: String { rawValue }

    var label: String {
        switch self {
        case .visitor: return L("수상한 방문객", "Mysterious Visitor")
        case .ditto: return L("메타몽을 찾아라", "Find the Ditto")
        case .snorlax: return L("잠만보 깨우기", "Wake Up Snorlax")
        case .balloon: return L("로켓단 습격", "Rocket Balloon")
        }
    }
}

enum VisitorTier: String, Codable, CaseIterable, Identifiable {
    case common
    case rare
    case shiny
    case legendary

    var id: String { rawValue }

    var label: String {
        switch self {
        case .common: return L("일반", "Common")
        case .rare: return L("희귀", "Rare")
        case .shiny: return L("이로치", "Shiny")
        case .legendary: return L("전설", "Legendary")
        }
    }
}

/// What gives the fake Pokémon away in "Find the Ditto".
enum DittoTell: String, Codable, CaseIterable {
    case face      // easy: Ditto's dot eyes and flat mouth
    case tint      // normal: slightly purple coat
    case movement  // hard: walks backwards
    case glitch    // hard: flickers back into Ditto for an instant
}

enum FishingCatch: String, Codable, CaseIterable {
    case trash
    case commonFish
    case rareFish
    case bigFish
    case treasure
    case rareItem
}

enum MiniGameDifficulty: String, Codable, CaseIterable, Identifiable {
    case easy
    case normal
    case hard

    var id: String { rawValue }

    var label: String {
        switch self {
        case .easy: return L("쉬움", "Easy")
        case .normal: return L("보통", "Normal")
        case .hard: return L("어려움", "Hard")
        }
    }
}

enum EventFrequency: String, Codable, CaseIterable, Identifiable {
    case low
    case normal
    case high

    var id: String { rawValue }

    var label: String {
        switch self {
        case .low: return L("가끔", "Rare")
        case .normal: return L("보통", "Normal")
        case .high: return L("자주", "Often")
        }
    }
}

// MARK: - Central balance table

/// Every probability, time limit, reward and cooldown of the desktop events and mini-games.
///
/// Reward basis (measured on a real save, 2026-12-22): 2,711 coins in 191 hours = 14.2 coins/hour from
/// time, tokens, hatching, evolution and expeditions. Shop prices are 250 to 1,200 coins, a full 1-hour
/// expedition paid about 60 at that time and pays about 35 since 2.0. Targets derived from that:
/// - desktop events: about 2.6 coins each, 5 to 13 coins/hour (below the existing income)
/// - fishing: about 2.1 coins per catch, 12 to 25 coins/hour while a pond is open
/// - active games: 5 to 10 coins per 15 to 30 second round, with soft daily diminishing returns
enum MiniGameConfig {
    // MARK: Scheduling

    static func eventInterval(_ frequency: EventFrequency) -> ClosedRange<Double> {
        switch frequency {
        case .low: return 600...1_200
        case .normal: return 300...600
        case .high: return 180...360
        }
    }

    static let eventWeights: [(kind: DesktopEventKind, weight: Double)] = [
        (.visitor, 45), (.ditto, 25), (.snorlax, 15), (.balloon, 15),
    ]
    /// Retry delay when an event is due but the desktop is covered or another activity is running.
    static let blockedRetry: ClosedRange<Double> = 8...16
    /// Fresh delay after wake, unlock, boss key or a long absence, so nothing fires the moment the user returns.
    static let returnGrace: ClosedRange<Double> = 60...150
    /// No input for this long counts as "away": events wait instead of piling up.
    static let userAwaySeconds: Double = 120

    // MARK: Difficulty

    static func timeScale(_ d: MiniGameDifficulty) -> Double {
        switch d {
        case .easy: return 1.35
        case .normal: return 1.0
        case .hard: return 0.8
        }
    }

    static func rewardScale(_ d: MiniGameDifficulty) -> Double {
        switch d {
        case .easy: return 0.8
        case .normal: return 1.0
        case .hard: return 1.25
        }
    }

    // MARK: Mysterious visitor

    struct VisitorTierRule {
        let tier: VisitorTier
        let weight: Double
        let seconds: Double
        let rewardMultiplier: Double
    }

    static let visitorTiers: [VisitorTierRule] = [
        VisitorTierRule(tier: .common, weight: 70, seconds: 1.8, rewardMultiplier: 1),
        VisitorTierRule(tier: .rare, weight: 20, seconds: 1.2, rewardMultiplier: 2.5),
        VisitorTierRule(tier: .shiny, weight: 9, seconds: 0.9, rewardMultiplier: 5),
        VisitorTierRule(tier: .legendary, weight: 1, seconds: 0.7, rewardMultiplier: 15),
    ]
    static let visitorBaseReward: Double = 3
    /// The visitor appears this far from the cursor when possible.
    static let visitorCursorDistance: ClosedRange<Double> = 180...760
    /// Extra time for long mouse travel: seconds per 1,000pt beyond the reference distance.
    static let visitorReferenceDistance: Double = 420
    static let visitorSecondsPerThousandPoints: Double = 0.45
    static let visitorMaxExtraSeconds: Double = 0.4
    /// Click latency allowance after the time limit.
    static let clickGraceSeconds: Double = 0.05
    /// Padding added around the sprite for click detection (pt).
    static let clickPadding: Double = 16

    // MARK: Find the Ditto

    static let dittoSeconds: ClosedRange<Double> = 5...8
    static let dittoBaseReward: Double = 3

    static func dittoRewardMultiplier(_ tell: DittoTell) -> Double {
        switch tell {
        case .face: return 1.0
        case .tint: return 1.4
        case .movement, .glitch: return 2.0
        }
    }

    static func dittoTellWeights(_ d: MiniGameDifficulty) -> [(tell: DittoTell, weight: Double)] {
        switch d {
        case .easy: return [(.face, 75), (.tint, 25)]
        case .normal: return [(.face, 40), (.tint, 40), (.movement, 10), (.glitch, 10)]
        case .hard: return [(.face, 10), (.tint, 40), (.movement, 25), (.glitch, 25)]
        }
    }

    static let dittoTintAlpha: Double = 0.30
    static let dittoGlitchEvery: Double = 1.7
    static let dittoGlitchSeconds: Double = 0.18

    // MARK: Wake up Snorlax

    static let snorlaxSeconds: Double = 5
    static let snorlaxClicks: Double = 8
    static let snorlaxFriendshipBonus: Double = 0.25
    static let snorlaxReward: Double = 4
    static let snorlaxSizeBoost: Double = 1.7

    // MARK: Rocket balloon

    static let balloonArriveSeconds: Double = 0.9
    static let balloonClawSeconds: Double = 2.6
    static let balloonReward: Double = 5

    // MARK: Active games, shared

    /// Later coins of the same day are worth less.
    static let activeDailyBrackets: [(limit: Double, rate: Double)] = [
        (60, 1.0), (120, 0.5), (.infinity, 0.1),
    ]
    static let countdownSeconds: Double = 2.4

    // MARK: Berry catch

    static let berrySeconds: Double = 13
    static let berryArenaWidth: Double = 620
    static let berrySpawnInterval: ClosedRange<Double> = 0.30...0.52
    static let berryFallSpeed: Double = 230
    static let berryFallSpeedEnd: Double = 520
    static let berryGoldenChance: Double = 0.08
    static let berryRottenChance: Double = 0.18
    static let berryBaseScore: Int = 10
    static let berryGoldenMultiplier: Int = 5
    static let berryComboStep: Int = 5
    static let berryComboBonus: Double = 0.40
    static let berryComboMaxMultiplier: Double = 2.6
    static let berryCatchRadius: Double = 32
    static let berryScorePerCoin: Double = 80
    static let berryMaxCoins: Int = 12

    // MARK: Race

    static let raceDistance: Double = 1_800
    static let raceBaseSpeed: Double = 158
    static let raceTimeout: Double = 14
    static let raceJumpSeconds: Double = 0.62
    static let raceJumpRecovery: Double = 0.28
    static let raceStumbleSeconds: Double = 0.60
    static let raceStumbleSpeed: Double = 0.40
    static let raceFriendshipBonus: Double = 0.03
    static let raceLevelBonus: Double = 0.03
    static let raceRewards = [10, 6]

    static func raceAISkill(_ d: MiniGameDifficulty) -> (speed: ClosedRange<Double>, jump: Double) {
        switch d {
        case .easy: return (0.98...1.01, 0.62)
        case .normal: return (1.01...1.04, 0.82)
        case .hard: return (1.04...1.07, 0.96)
        }
    }

    // MARK: Fishing

    struct FishingRule {
        let result: FishingCatch
        let weight: Double
        let coins: Double
    }

    static let fishingTable: [FishingRule] = [
        FishingRule(result: .trash, weight: 15, coins: 0),
        FishingRule(result: .commonFish, weight: 55, coins: 1),
        FishingRule(result: .rareFish, weight: 20, coins: 3),
        FishingRule(result: .bigFish, weight: 7, coins: 6),
        FishingRule(result: .treasure, weight: 2.5, coins: 20),
        // Pays out through the existing inventory (Rare Candy or an evolution stone).
        FishingRule(result: .rareItem, weight: 0.5, coins: 0),
    ]
    static let fishingBiteDelay: ClosedRange<Double> = 120...300
    static let fishingBiteSeconds: Double = 5
    static let fishingRareCandyShare: Double = 0.5
    static let fishingRareItems = [
        "fire-stone", "water-stone", "thunder-stone", "leaf-stone", "moon-stone", "sun-stone", "ice-stone",
    ]
    static let commonFishSpecies = [129, 118, 72, 60]
    static let rareFishSpecies = [116, 120, 170, 222]
    static let bigFishSpecies = [130, 131, 320]

    // MARK: Helpers

    static func pick<T>(_ table: [(T, Double)]) -> T? {
        let total = table.reduce(0) { $0 + max($1.1, 0) }
        guard total > 0 else { return nil }
        var roll = Double.random(in: 0..<total)
        for (value, weight) in table where weight > 0 {
            if roll < weight { return value }
            roll -= weight
        }
        return table.last(where: { $0.1 > 0 })?.0
    }

    static func rollVisitorTier() -> VisitorTierRule {
        pick(visitorTiers.map { ($0, $0.weight) }) ?? visitorTiers[0]
    }

    static func visitorSeconds(rule: VisitorTierRule, distance: Double, difficulty: MiniGameDifficulty) -> Double {
        let travel = max(0, distance - visitorReferenceDistance) / 1_000 * visitorSecondsPerThousandPoints
        return rule.seconds * timeScale(difficulty) + min(travel, visitorMaxExtraSeconds)
    }

    static func eventReward(_ base: Double, multiplier: Double = 1, difficulty: MiniGameDifficulty) -> Int {
        max(1, Int((base * multiplier * rewardScale(difficulty)).rounded()))
    }

    /// Round cumulative earnings, so splitting a payout into small rounds gives no advantage.
    static func activePayout(earnedToday: Double, amount: Int) -> Int {
        guard amount > 0 else { return 0 }
        var remaining = max(0, earnedToday) + Double(amount)
        var cursor = 0.0
        var before = 0.0
        var paid = 0.0
        for b in activeDailyBrackets where remaining > 0 && cursor < b.limit {
            let take = min(remaining, b.limit - cursor)
            before += min(take, max(0, earnedToday - cursor)) * b.rate
            paid += take * b.rate
            cursor += take
            remaining -= take
        }
        return Int(paid.rounded(.down) - before.rounded(.down))
    }

    static func activeRatePercent(earnedToday: Double) -> Int {
        let rate = activeDailyBrackets.first(where: { earnedToday < $0.limit })?.rate ?? 0.1
        return Int((rate * 100).rounded())
    }
}

// MARK: - Saved settings

struct MiniGameSettings: Codable, Equatable {
    var eventsEnabled: Bool = true
    var disabledEvents: Set<String> = []
    var frequency: EventFrequency = .normal
    var difficulty: MiniGameDifficulty = .normal
    /// Off by default: the app has always been silent and usually runs next to work.
    var soundEnabled: Bool = false
    var effectsEnabled: Bool = true

    init() {}

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        eventsEnabled = (try? c.decodeIfPresent(Bool.self, forKey: .eventsEnabled)) ?? true
        disabledEvents = (try? c.decodeIfPresent(Set<String>.self, forKey: .disabledEvents)) ?? []
        frequency = (try? c.decodeIfPresent(EventFrequency.self, forKey: .frequency)) ?? .normal
        difficulty = (try? c.decodeIfPresent(MiniGameDifficulty.self, forKey: .difficulty)) ?? .normal
        soundEnabled = (try? c.decodeIfPresent(Bool.self, forKey: .soundEnabled)) ?? false
        effectsEnabled = (try? c.decodeIfPresent(Bool.self, forKey: .effectsEnabled)) ?? true
    }

    func isEnabled(_ kind: DesktopEventKind) -> Bool {
        eventsEnabled && !disabledEvents.contains(kind.rawValue)
    }

    mutating func setEnabled(_ kind: DesktopEventKind, _ on: Bool) {
        if on { disabledEvents.remove(kind.rawValue) } else { disabledEvents.insert(kind.rawValue) }
    }
}

// MARK: - Local statistics (success rate tuning, daily brackets)

struct MiniGameRecord: Codable, Equatable {
    var shown: Int = 0
    var success: Int = 0
    var coins: Int = 0
    /// Sum of reaction times of successful clicks, in milliseconds.
    var reactionMsTotal: Double = 0
    var best: Int = 0

    init() {}

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        shown = (try? c.decodeIfPresent(Int.self, forKey: .shown)) ?? 0
        success = (try? c.decodeIfPresent(Int.self, forKey: .success)) ?? 0
        coins = (try? c.decodeIfPresent(Int.self, forKey: .coins)) ?? 0
        reactionMsTotal = (try? c.decodeIfPresent(Double.self, forKey: .reactionMsTotal)) ?? 0
        best = (try? c.decodeIfPresent(Int.self, forKey: .best)) ?? 0
    }
}

struct MiniGameStats: Codable, Equatable {
    /// Keys: "visitor.common", "ditto.face", "snorlax", "balloon", "berry", "race", "fishing.trash" and so on.
    var records: [String: MiniGameRecord] = [:]
    var activeDayKey: String = ""
    /// Undiminished active-game coins of the day (input of the daily brackets).
    var activeCoinsToday: Double = 0

    init() {}

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        records = (try? c.decodeIfPresent([String: MiniGameRecord].self, forKey: .records)) ?? [:]
        activeDayKey = (try? c.decodeIfPresent(String.self, forKey: .activeDayKey)) ?? ""
        activeCoinsToday = (try? c.decodeIfPresent(Double.self, forKey: .activeCoinsToday)) ?? 0
    }

    func successRate(prefix: String) -> (shown: Int, success: Int) {
        records.filter { $0.key == prefix || $0.key.hasPrefix(prefix + ".") }
            .reduce(into: (shown: 0, success: 0)) { acc, r in
                acc.shown += r.value.shown
                acc.success += r.value.success
            }
    }
}
