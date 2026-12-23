import AppKit
import QuartzCore

/// Runs the random desktop events. When one is ready the menu bar shows a mark, and a click there starts it above
/// the other windows. Exactly one event session lives at a time.
@MainActor
final class EventManager {
    /// The next event, loaded before the mark goes up so that it appears right after the click.
    private struct Plan {
        let kind: DesktopEventKind
        var visitor: Visitor?
    }

    private struct Visitor {
        let species: PokemonSpecies
        let rule: MiniGameConfig.VisitorTierRule
        let sprites: PokemonSpriteSet
    }

    private unowned let stage: RoamingOverlayController
    private let effects: OverlayEffects
    /// Supplied by MiniGameManager: true while a game, fishing bite and so on must not be disturbed.
    var isBusy: () -> Bool = { false }
    /// Called when an event starts or stops waiting for the user.
    var onWaitingChange: ((Bool) -> Void)?

    private(set) var isWaiting = false {
        didSet { if isWaiting != oldValue { onWaitingChange?(isWaiting) } }
    }

    private var scheduler: EventScheduler
    private var plan: Plan?
    private var planning: Task<Void, Never>?
    private(set) var current: DesktopEvent?
    private var preparation: Task<Void, Never>?
    private var kindInFlight: DesktopEventKind?
    /// Where the running event may appear, in canvas coordinates.
    private var areas: [CGRect] = []

    init(stage: RoamingOverlayController, effects: OverlayEffects) {
        self.stage = stage
        self.effects = effects
        self.scheduler = EventScheduler(now: stage.clock(), frequency: GameStore.shared.state.settings.miniGames.frequency)
    }

    var isActive: Bool { current != nil || preparation != nil }
    #if DEBUG
    var isPlanning: Bool { planning != nil }
    #endif

    // MARK: Loop

    func step(now: TimeInterval, dt: TimeInterval, mouse: CGPoint) {
        if let session = current {
            session.step(now: now, dt: dt, mouse: mouse)
            if session.isFinished { finish() }
            return
        }
        guard preparation == nil else { return }
        let settings = GameStore.shared.state.settings.miniGames
        let kinds = settings.eventsEnabled && scheduler.isDue(now: now, frequency: settings.frequency) ? enabledKinds : []
        if let plan, !kinds.contains(plan.kind) { drop(plan) }
        isWaiting = plan != nil
        if plan == nil, !kinds.isEmpty { makePlan(kinds) }
    }

    func settingsChanged() {
        if let kindInFlight, !GameStore.shared.state.settings.miniGames.isEnabled(kindInFlight) { cancel() }
    }

    func cancel() {
        kindInFlight = nil
        preparation?.cancel()
        preparation = nil
        if current != nil { finish() }
    }

    private func finish() {
        kindInFlight = nil
        current?.tearDown()
        current = nil
    }

    private func begin(_ session: DesktopEvent) {
        preparation = nil
        current = session
        scheduler.scheduleNext(now: stage.clock())
    }

    // MARK: Waiting for the user

    /// Events that are switched on. Two of them need a Pokémon on the desktop.
    private var enabledKinds: [DesktopEventKind] {
        let store = GameStore.shared
        return DesktopEventKind.allCases.filter { kind in
            store.state.settings.miniGames.isEnabled(kind)
                && (kind == .visitor || kind == .snorlax || !store.roamingPokemon.isEmpty)
        }
    }

    private func makePlan(_ kinds: [DesktopEventKind]) {
        let table = MiniGameConfig.eventWeights.filter { kinds.contains($0.kind) }.map { ($0.kind, $0.weight) }
        guard planning == nil, let kind = MiniGameConfig.pick(table) else { return }
        planning = Task { [weak self] in
            guard let self else { return }
            let visitor = kind == .visitor ? await self.pickVisitor(tier: nil) : nil
            self.planning = nil
            if kind == .visitor && visitor == nil {
                self.scheduler.retry(now: self.stage.clock())
            } else {
                self.plan = Plan(kind: kind, visitor: visitor)
            }
        }
    }

    private func drop(_ plan: Plan) {
        self.plan = nil
        if let visitor = plan.visitor { EventSprites.unload([visitor.sprites], stage: stage) }
    }

    /// The user clicked the menu bar. Returns false when no event is waiting or none can be shown right now.
    func startWaiting() -> Bool {
        guard isWaiting, let plan, !isActive, canShowNow else { return false }
        // Prefer the monitor whose menu bar was clicked
        areas = [stage.gameArea()]
        if feasibleKinds.isEmpty { areas = stage.screenRects() }
        let kinds = feasibleKinds
        guard !kinds.isEmpty else { return false }
        self.plan = nil
        isWaiting = false
        let others = kinds.filter { $0 != plan.kind }.shuffled()
        run((kinds.contains(plan.kind) ? [plan.kind] : []) + others, visitor: plan.visitor)
        return true
    }

    /// Enabled events that have a place in the chosen areas right now.
    private var feasibleKinds: [DesktopEventKind] {
        enabledKinds.filter { kind in
            switch kind {
            case .visitor, .snorlax: return stage.randomPoint(in: areas, size: spotSize(for: kind)) != nil
            case .ditto: return dittoTarget() != nil
            case .balloon: return balloonTarget() != nil
            }
        }
    }

    private func spotSize(for kind: DesktopEventKind) -> CGSize {
        let scale = CGFloat(GameStore.shared.state.settings.spriteScale) / 2
        let side: CGFloat = kind == .snorlax ? 150 : 84
        return CGSize(width: side * scale, height: side * scale)
    }

    private func isInside(_ actor: RoamingActor, above: CGFloat = 0) -> Bool {
        let p = actor.position
        return areas.contains { $0.contains(p) && $0.contains(CGPoint(x: p.x, y: p.y + 36 + above)) }
    }

    private func dittoTarget() -> (RoamingActor, CGPoint)? {
        for actor in stage.availablePartyActors.shuffled() where isInside(actor) {
            if let spot = stage.randomPoint(
                in: areas, size: spotSize(for: .ditto), distanceFrom: actor.position, range: 90...320
            ) {
                return (actor, spot)
            }
        }
        return nil
    }

    private func balloonTarget() -> RoamingActor? {
        stage.availablePartyActors.shuffled().first { isInside($0, above: BalloonEvent.clearance - 60) }
    }

    // MARK: Starting

    /// Used by the debug panel to force a specific event and rarity.
    func start(_ kind: DesktopEventKind, tier: VisitorTier? = nil, tell: DittoTell? = nil) {
        guard !isActive, GameStore.shared.state.settings.miniGames.isEnabled(kind) else { return }
        areas = stage.screenRects()
        run([kind], tier: tier, tell: tell)
    }

    /// Shows the first of these events that works out.
    private func run(
        _ kinds: [DesktopEventKind], visitor: Visitor? = nil, tier: VisitorTier? = nil, tell: DittoTell? = nil
    ) {
        kindInFlight = kinds.first
        preparation = Task { [weak self] in
            for kind in kinds {
                guard let self, !Task.isCancelled else { return }
                self.kindInFlight = kind
                let session: DesktopEvent?
                switch kind {
                case .visitor: session = await self.makeVisitor(visitor, tier: tier)
                case .ditto: session = await self.makeDitto(tell: tell)
                case .snorlax: session = await self.makeSnorlax()
                case .balloon: session = await self.makeBalloon()
                }
                guard !Task.isCancelled else {
                    session?.tearDown()
                    return
                }
                if let session { return self.begin(session) }
            }
            guard let self else { return }
            self.preparation = nil
            self.kindInFlight = nil
            self.scheduler.retry(now: self.stage.clock())
        }
    }

    /// Conditions can change while sprites load, so they are checked again right before showing anything.
    private var canShowNow: Bool {
        let store = GameStore.shared
        if let kindInFlight, !store.state.settings.miniGames.isEnabled(kindInFlight) { return false }
        return !Task.isCancelled && !isBusy() && !stage.isDraggingPet && store.activeCeremony == nil
            && !store.state.settings.isHiddenByBossKey
    }

    private func pickVisitor(tier: VisitorTier?) async -> Visitor? {
        let selected = tier.flatMap { t in MiniGameConfig.visitorTiers.first { $0.tier == t } }
            ?? MiniGameConfig.rollVisitorTier()
        let pool = Self.visitorCandidates(tier: selected.tier, excluding: stage.roamingSpeciesIds)
        let cached = await SpriteManager.shared.cachedSpeciesIds()
        // Try a new face, then cached alternatives. Offline substitutions pay their real tier.
        var choices = pool.shuffled().prefix(1).map { ($0, selected) }
        choices += pool.filter { cached.contains($0.id) }.shuffled().prefix(3).map { ($0, selected) }
        if tier == nil {
            let common = MiniGameConfig.visitorTiers[0]
            choices += Self.visitorCandidates(tier: .common, excluding: stage.roamingSpeciesIds)
                .filter { cached.contains($0.id) }.shuffled().prefix(4).map { ($0, common) }
        }
        for (species, rule) in choices {
            guard !Task.isCancelled else { return nil }
            guard let (_, sprites) = await EventSprites.load(species.id, isShiny: rule.tier == .shiny) else { continue }
            if rule.tier == .shiny, !(await SpriteManager.shared.hasShinyFrames(species)) {
                EventSprites.unload([sprites], stage: stage)
                continue
            }
            return Visitor(species: species, rule: rule, sprites: sprites)
        }
        return nil
    }

    private func makeVisitor(_ planned: Visitor?, tier: VisitorTier?) async -> DesktopEvent? {
        var visitor = planned
        // The same species may have joined the party in the meantime
        if visitor.map({ stage.roamingSpeciesIds.contains($0.species.id) }) ?? true {
            visitor = await pickVisitor(tier: tier)
        }
        let mouse = stage.canvasPoint(fromGlobal: NSEvent.mouseLocation)
        guard let visitor, canShowNow, !stage.roamingSpeciesIds.contains(visitor.species.id),
              let spot = stage.randomPoint(
                in: areas, size: spotSize(for: .visitor),
                distanceFrom: mouse, range: MiniGameConfig.visitorCursorDistance
              ) else { return nil }
        return VisitorEvent(
            stage: stage, effects: effects, species: visitor.species, isShiny: visitor.rule.tier == .shiny,
            sprites: visitor.sprites, rule: visitor.rule, position: spot,
            cursorDistance: hypot(spot.x - mouse.x, spot.y - mouse.y), now: stage.clock()
        )
    }

    /// Uses the existing catalog rarity: common / rare + epic / any with a shiny sprite / legendary.
    static func visitorCandidates(tier: VisitorTier, excluding used: Set<Int>) -> [PokemonSpecies] {
        PokemonCatalog.shared.allSpecies.filter { sp in
            guard !used.contains(sp.id) else { return false }
            switch tier {
            case .common: return sp.rarity == .common
            case .rare: return sp.rarity == .rare || sp.rarity == .epic
            case .shiny: return sp.shinyPath != nil && sp.rarity != .legendary
            case .legendary: return sp.rarity == .legendary
            }
        }
    }

    private func makeDitto(tell: DittoTell?) async -> DesktopEvent? {
        let reveal = await EventSprites.load(132)?.1
        guard let (original, _) = dittoTarget(),
              let sprites = original.spriteSet else { return nil }
        let difficulty = GameStore.shared.state.settings.miniGames.difficulty
        let chosen = tell
            ?? MiniGameConfig.pick(MiniGameConfig.dittoTellWeights(difficulty).map { ($0.tell, $0.weight) }) ?? .face
        let dittoSprites = reveal ?? sprites.dittoTinted(alpha: 0.75)
        let disguise = await Task.detached { () -> PokemonSpriteSet in
            switch chosen {
            case .face: return sprites.dittoFaced()
            case .tint: return sprites.dittoTinted(alpha: CGFloat(MiniGameConfig.dittoTintAlpha))
            case .movement, .glitch: return sprites
            }
        }.value
        guard canShowNow, !original.isScripted, stage.actor(original.petId) != nil,
              let spot = stage.randomPoint(
                in: areas, size: spotSize(for: .ditto),
                distanceFrom: original.position, range: 90...320
              ) else { return nil }
        return DittoEvent(
            stage: stage, effects: effects, original: original, disguise: disguise, dittoSprites: dittoSprites,
            tell: chosen, position: spot, now: stage.clock()
        )
    }

    private func makeSnorlax() async -> DesktopEvent? {
        var sleeper = await EventSprites.load(SnorlaxEvent.speciesId)
        // Keep the wake-up challenge available offline using a real local sleeper.
        if sleeper == nil, let actor = stage.availablePartyActors.randomElement(), let art = actor.spriteSet {
            sleeper = (actor.species, art)
        }
        guard let (species, sprites) = sleeper, canShowNow,
              let spot = stage.randomPoint(
                in: areas, size: spotSize(for: .snorlax), petClearance: 90
              ) else { return nil }
        return SnorlaxEvent(
            stage: stage, effects: effects, species: species, sprites: sprites, position: spot, now: stage.clock()
        )
    }

    private func makeBalloon() async -> DesktopEvent? {
        let sprites = await EventSprites.load(BalloonEvent.pilotSpeciesId)?.1
        guard canShowNow, let target = balloonTarget() else { return nil }
        return BalloonEvent(stage: stage, effects: effects, target: target, pilotSprites: sprites, now: stage.clock())
    }
}
