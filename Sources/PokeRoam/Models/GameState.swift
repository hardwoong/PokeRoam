import Foundation

struct OwnedPokemon: Codable, Identifiable, Equatable {
    let id: UUID
    var speciesId: Int
    let isShiny: Bool
    let hatchedAt: Date
    var growthEP: Double
    var isRoaming: Bool

    var maxGrowthEP: Double {
        PokemonCatalog.shared.lineMaxGrowthEP(for: speciesId)
    }

    var level: Int {
        let ratio = min(max(growthEP / maxGrowthEP, 0), 1.0)
        return max(1, min(100, 1 + Int((ratio * 99.0).rounded(.down))))
    }

    var nextEvolutionInfo: (progress: Double, level: Int, method: String)? {
        guard let species = PokemonCatalog.shared.species(id: speciesId),
              let next = PokemonCatalog.shared.nextEvolution(for: species, petId: id) else {
            return nil
        }
        let prog = next.ep > 0 ? min(max(growthEP / next.ep, 0), 1.0) : 1.0
        return (prog, next.evo.level, next.evo.method)
    }

    var isMastered: Bool {
        guard let species = PokemonCatalog.shared.species(id: speciesId) else { return false }
        return !species.hasEvolution && growthEP >= maxGrowthEP
    }
}

struct EggState: Codable, Equatable {
    var currentEP: Double
    var targetEP: Double
    var timeContributedEP: Double
    var tokenContributedEP: Double
    var startedAt: Date

    var progress: Double {
        guard targetEP > 0 else { return 0 }
        return min(max(currentEP / targetEP, 0), 1.0)
    }

    static func fresh(targetEP: Double = ProgressionConfig.eggTargetEP) -> EggState {
        EggState(
            currentEP: 0,
            targetEP: targetEP,
            timeContributedEP: 0,
            tokenContributedEP: 0,
            startedAt: Date()
        )
    }
}

struct AppSettings: Codable, Equatable {
    var spriteScale: Double = 2.0
    var walkSpeed: Double = 1.0
    var maxRoamingCount: Int = 12
    var mouseReactionEnabled: Bool = true
    var paceMultiplier: Double = 1.0
    var isHiddenByBossKey: Bool = false
    var showAcrossAllScreens: Bool = false
    var showNameLabelsOnHover: Bool = true
    var alwaysOnTop: Bool = false

    init() {}

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        spriteScale = try c.decodeIfPresent(Double.self, forKey: .spriteScale) ?? 2.0
        walkSpeed = try c.decodeIfPresent(Double.self, forKey: .walkSpeed) ?? 1.0
        maxRoamingCount = try c.decodeIfPresent(Int.self, forKey: .maxRoamingCount) ?? 12
        mouseReactionEnabled = try c.decodeIfPresent(Bool.self, forKey: .mouseReactionEnabled) ?? true
        paceMultiplier = try c.decodeIfPresent(Double.self, forKey: .paceMultiplier) ?? 1.0
        isHiddenByBossKey = try c.decodeIfPresent(Bool.self, forKey: .isHiddenByBossKey) ?? false
        showAcrossAllScreens = try c.decodeIfPresent(Bool.self, forKey: .showAcrossAllScreens) ?? false
        showNameLabelsOnHover = try c.decodeIfPresent(Bool.self, forKey: .showNameLabelsOnHover) ?? true
        alwaysOnTop = try c.decodeIfPresent(Bool.self, forKey: .alwaysOnTop) ?? false
    }
}

struct TokenBaseline: Codable, Equatable {
    /// Day-keyed snapshot of today's observed tokens per provider for fast, exact delta tracking.
    var dayKey: String = ""
    var claudeCodeToday: Int64 = 0
    var antigravityToday: Int64 = 0
    var initialized: Bool = false
}

struct PersistedState: Codable {
    var version: Int = 1
    var owned: [OwnedPokemon] = []
    var discoveredSpeciesIds: Set<Int> = []
    var discoveredShinyIds: Set<Int> = []
    var egg: EggState = .fresh()
    var settings: AppSettings = AppSettings()
    var tokenBaseline: TokenBaseline = TokenBaseline()
    var totalTimeSeconds: Double = 0
    var totalTokensTracked: Int64 = 0
    var lastTickDate: Date = Date()
}

/// Heavy long-term pacing tuned so:
/// - Pure wall-clock time alone: 1,200 EP/hour = 28,800 EP/day -> ~3.47 days per egg (100,000 EP)
/// - Heavy AI coding (~100M tokens/day): +45,000 EP/day + 28,800 time = 73,800 EP/day -> ~1.35 days per egg!
/// - Moderate AI coding (~50M tokens/day): +22,500 EP/day + 28,800 time = 51,300 EP/day -> ~1.95 days per egg!
enum ProgressionConfig {
    static let eggTargetEP: Double = 100_000.0
    static let epPerHour: Double = 1_200.0
    static let epPerMillionTokens: Double = 450.0
    /// Offline catch-up cap per wake/relaunch so leaving Mac off for a month doesn't dump 20 eggs at once
    static let maxOfflineCatchupHours: Double = 16.0
}

struct RecentEvent: Identifiable {
    let id = UUID()
    let message: String
    let date: Date
}

@MainActor
final class GameStore: ObservableObject {
    static let shared = GameStore()

    @Published var state: PersistedState
    @Published var todayClaudeTokens: Int64 = 0
    @Published var todayAntigravityTokens: Int64 = 0
    @Published var recentEvents: [RecentEvent] = []
    @Published var lastTokenScanDate: Date?

    /// Callbacks for overlay animations
    var onPokemonHatched: ((OwnedPokemon, PokemonSpecies) -> Void)?
    var onPokemonEvolved: ((OwnedPokemon, PokemonSpecies, PokemonSpecies) -> Void)?
    var onTokensGained: ((Int64) -> Void)?
    var onOverlayConfigChanged: (() -> Void)?

    private let saveURL: URL
    private var saveWorkItem: DispatchWorkItem?

    private init() {
        let appSupport = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask).first!
        let dir = appSupport.appendingPathComponent("PokeRoam", isDirectory: true)
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        self.saveURL = dir.appendingPathComponent("state.json")

        if let data = try? Data(contentsOf: saveURL),
           let decoded = try? JSONDecoder().decode(PersistedState.self, from: data) {
            self.state = decoded
        } else {
            var initial = PersistedState()
            // Welcome starter hatch so the desktop immediately has 1 adorable companion on first launch!
            let roll = PokemonCatalog.shared.rollRandomHatch()
            let starter = OwnedPokemon(
                id: UUID(),
                speciesId: roll.species.id,
                isShiny: roll.isShiny,
                hatchedAt: Date(),
                growthEP: 0,
                isRoaming: true
            )
            initial.owned = [starter]
            initial.discoveredSpeciesIds.insert(roll.species.id)
            if roll.isShiny {
                initial.discoveredShinyIds.insert(roll.species.id)
            }
            initial.egg = .fresh()
            initial.lastTickDate = Date()
            self.state = initial
            saveNow()
            pushEvent("첫 파트너 \(roll.species.nameKo)\(roll.isShiny ? " ✨(이로치!)" : "")가 합류했어요!")
        }
    }

    var roamingPokemon: [OwnedPokemon] {
        state.owned.filter { $0.isRoaming }
    }

    var todayTotalTokens: Int64 {
        todayClaudeTokens + todayAntigravityTokens
    }

    func applyTimeTick(now: Date = Date()) {
        let elapsed = now.timeIntervalSince(state.lastTickDate)
        guard elapsed > 0 else { return }
        state.lastTickDate = now

        let cappedSeconds = min(elapsed, ProgressionConfig.maxOfflineCatchupHours * 3600.0)
        state.totalTimeSeconds += cappedSeconds

        let hours = cappedSeconds / 3600.0
        let ep = hours * ProgressionConfig.epPerHour * state.settings.paceMultiplier
        guard ep > 0 else { return }

        addProgressEP(timeEP: ep, tokenEP: 0)
    }

    func applyTokenSnapshot(
        dayKey: String,
        claudeToday: Int64,
        antigravityToday: Int64
    ) {
        self.todayClaudeTokens = claudeToday
        self.todayAntigravityTokens = antigravityToday
        self.lastTokenScanDate = Date()

        if !state.tokenBaseline.initialized {
            state.tokenBaseline = TokenBaseline(
                dayKey: dayKey,
                claudeCodeToday: claudeToday,
                antigravityToday: antigravityToday,
                initialized: true
            )
            scheduleSave()
            return
        }

        let deltaClaude: Int64
        let deltaAgy: Int64
        if state.tokenBaseline.dayKey == dayKey {
            deltaClaude = max(0, claudeToday - state.tokenBaseline.claudeCodeToday)
            deltaAgy = max(0, antigravityToday - state.tokenBaseline.antigravityToday)
        } else {
            // New calendar day: count tokens burned since midnight (capped sensibly per catch-up tick)
            deltaClaude = min(max(0, claudeToday), 150_000_000)
            deltaAgy = min(max(0, antigravityToday), 150_000_000)
        }

        state.tokenBaseline.dayKey = dayKey
        state.tokenBaseline.claudeCodeToday = claudeToday
        state.tokenBaseline.antigravityToday = antigravityToday

        let totalDelta = deltaClaude + deltaAgy
        guard totalDelta > 0 else {
            scheduleSave()
            return
        }
        state.totalTokensTracked += totalDelta

        let tokenEP = (Double(totalDelta) / 1_000_000.0) * ProgressionConfig.epPerMillionTokens * state.settings.paceMultiplier
        addProgressEP(timeEP: 0, tokenEP: tokenEP)
        onTokensGained?(totalDelta)
    }

    private func addProgressEP(timeEP: Double, tokenEP: Double) {
        let totalEP = timeEP + tokenEP
        guard totalEP > 0 else { return }

        // 1. Advance active egg
        state.egg.currentEP += totalEP
        state.egg.timeContributedEP += timeEP
        state.egg.tokenContributedEP += tokenEP

        // Hatch if reached target (cap to max 1 hatch per tick to preserve excitement)
        if state.egg.currentEP >= state.egg.targetEP {
            let overflow = min(state.egg.currentEP - state.egg.targetEP, state.egg.targetEP * 0.25)
            hatchEgg(overflowEP: overflow)
        }

        // 2. Grow roaming non-mastered Pokémon (shared XP with slight diminishing factor so raising a squad feels rewarding!)
        let activeIndices = state.owned.indices.filter { idx in
            state.owned[idx].isRoaming && !state.owned[idx].isMastered
        }
        if !activeIndices.isEmpty {
            let shareFactor = 1.0 / sqrt(Double(activeIndices.count))
            let perPetEP = totalEP * shareFactor

            for idx in activeIndices {
                state.owned[idx].growthEP += perPetEP
                checkEvolution(at: idx)
            }
        }

        scheduleSave()
    }

    private func hatchEgg(overflowEP: Double) {
        let roll = PokemonCatalog.shared.rollRandomHatch()
        let shouldRoam = roamingPokemon.count < state.settings.maxRoamingCount

        let pet = OwnedPokemon(
            id: UUID(),
            speciesId: roll.species.id,
            isShiny: roll.isShiny,
            hatchedAt: Date(),
            growthEP: 0,
            isRoaming: shouldRoam
        )
        state.owned.insert(pet, at: 0)
        state.discoveredSpeciesIds.insert(roll.species.id)
        if roll.isShiny {
            state.discoveredShinyIds.insert(roll.species.id)
        }

        var nextEgg = EggState.fresh()
        nextEgg.currentEP = overflowEP
        state.egg = nextEgg

        let shinyTag = roll.isShiny ? " ✨이로치" : ""
        let rarityTag = roll.species.rarity == .legendary ? " 🌟전설/환상!" : ""
        pushEvent("알에서 \(roll.species.nameKo)\(shinyTag) 부화!\(rarityTag)")
        onPokemonHatched?(pet, roll.species)
        onOverlayConfigChanged?()
        saveNow()
    }

    private func checkEvolution(at idx: Int) {
        guard state.owned.indices.contains(idx) else { return }
        var hops = 0
        while hops < 3 {
            let pet = state.owned[idx]
            guard let oldSpecies = PokemonCatalog.shared.species(id: pet.speciesId),
                  let next = PokemonCatalog.shared.nextEvolution(for: oldSpecies, petId: pet.id),
                  pet.growthEP >= next.ep,
                  let newSpecies = PokemonCatalog.shared.species(id: next.evo.toId) else {
                break
            }

            state.owned[idx].speciesId = newSpecies.id
            state.discoveredSpeciesIds.insert(newSpecies.id)
            if pet.isShiny {
                state.discoveredShinyIds.insert(newSpecies.id)
            }

            pushEvent("✨ Lv.\(next.evo.level) \(oldSpecies.nameKo) → \(newSpecies.nameKo)(으)로 진화!")
            onPokemonEvolved?(state.owned[idx], oldSpecies, newSpecies)
            onOverlayConfigChanged?()
            saveNow()
            hops += 1
        }
    }

    func toggleRoaming(for petId: UUID) {
        guard let idx = state.owned.firstIndex(where: { $0.id == petId }) else { return }
        if state.owned[idx].isRoaming {
            state.owned[idx].isRoaming = false
        } else {
            if roamingPokemon.count >= state.settings.maxRoamingCount {
                // Rest the oldest roaming Pokémon to make room
                if let oldestIdx = state.owned.indices.reversed().first(where: { state.owned[$0].isRoaming }) {
                    state.owned[oldestIdx].isRoaming = false
                }
            }
            state.owned[idx].isRoaming = true
        }
        onOverlayConfigChanged?()
        saveNow()
    }

    func toggleBossKey() {
        state.settings.isHiddenByBossKey.toggle()
        onOverlayConfigChanged?()
        saveNow()
    }

    func updateSettings(_ mutate: (inout AppSettings) -> Void) {
        mutate(&state.settings)
        // Enforce max roaming count if lowered
        var roamingCount = 0
        for idx in state.owned.indices {
            if state.owned[idx].isRoaming {
                roamingCount += 1
                if roamingCount > state.settings.maxRoamingCount {
                    state.owned[idx].isRoaming = false
                }
            }
        }
        onOverlayConfigChanged?()
        scheduleSave()
    }

    func pushEvent(_ message: String) {
        recentEvents.insert(RecentEvent(message: message, date: Date()), at: 0)
        if recentEvents.count > 12 {
            recentEvents = Array(recentEvents.prefix(12))
        }
    }

    func scheduleSave() {
        saveWorkItem?.cancel()
        let item = DispatchWorkItem { [weak self] in
            self?.saveNow()
        }
        saveWorkItem = item
        DispatchQueue.main.asyncAfter(deadline: .now() + 2.0, execute: item)
    }

    func saveNow() {
        saveWorkItem?.cancel()
        guard let data = try? JSONEncoder().encode(state) else { return }
        try? data.write(to: saveURL, options: .atomic)
    }
}
