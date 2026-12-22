import AppKit
import QuartzCore

/// Runs the random desktop events: waits for the scheduler, checks that the user could actually see and enjoy an
/// event, loads the sprites and then lets exactly one event session live at a time.
@MainActor
final class EventManager {
    private unowned let stage: RoamingOverlayController
    private let effects: OverlayEffects
    /// Supplied by MiniGameManager: true while a game, fishing bite and so on must not be disturbed.
    var isBusy: () -> Bool = { false }
    /// Called with true when an event appears on the desktop and with false when it is over.
    var onVisibleChange: ((Bool) -> Void)?

    private var scheduler: EventScheduler
    private(set) var current: OverlaySession?
    private var preparation: Task<Void, Never>?
    private var kindInFlight: DesktopEventKind?
    private var globalClickMonitor: Any?

    init(stage: RoamingOverlayController, effects: OverlayEffects) {
        self.stage = stage
        self.effects = effects
        self.scheduler = EventScheduler(now: stage.clock(), frequency: GameStore.shared.state.settings.miniGames.frequency)
    }

    var isActive: Bool { current != nil || preparation != nil }
    var nextFireAt: TimeInterval { scheduler.nextFireAt }

    // MARK: Loop

    func step(now: TimeInterval, dt: TimeInterval, mouse: CGPoint) {
        if let session = current {
            session.step(now: now, dt: dt, mouse: mouse)
            if session.isFinished { finish() }
            return
        }
        guard preparation == nil else { return }
        let settings = GameStore.shared.state.settings.miniGames
        guard settings.eventsEnabled else { return }
        if scheduler.poll(now: now, frequency: settings.frequency, readiness: readiness) {
            startRandomEvent(mouse: mouse)
        }
    }

    func holdOff() {
        scheduler.holdOff(now: stage.clock())
    }

    func settingsChanged() {
        if let kindInFlight, !GameStore.shared.state.settings.miniGames.isEnabled(kindInFlight) {
            cancel()
            holdOff()
        }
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
        if let globalClickMonitor { NSEvent.removeMonitor(globalClickMonitor) }
        globalClickMonitor = nil
        onVisibleChange?(false)
    }

    private func begin(_ session: OverlaySession) {
        preparation = nil
        current = session
        onVisibleChange?(true)
        #if DEBUG
        if stage.isHeadless { return }
        #endif
        // Clicks pass through the overlay until the 30 fps loop notices the cursor. A quick flick and click can be
        // faster than that, so desktop clicks are also observed while an event is running (mouse only, no permission).
        globalClickMonitor = NSEvent.addGlobalMonitorForEvents(matching: .leftMouseDown) { [weak self] _ in
            let location = NSEvent.mouseLocation
            Task { @MainActor in
                guard let self, let session = self.current else { return }
                let point = self.stage.canvasPoint(fromGlobal: location)
                guard session.wantsMouse(at: point), !self.stage.desktopCover().contains(point) else { return }
                _ = session.mouseDown(at: point, now: self.stage.clock())
            }
        }
    }

    // MARK: Readiness

    private func readiness() -> EventScheduler.Readiness {
        if isUserAway { return .away }
        if isBusy() || stage.isDraggingPet || GameStore.shared.activeCeremony != nil { return .blocked }
        return feasibleKinds(cover: stage.desktopCover()).isEmpty ? .blocked : .ready
    }

    private var isUserAway: Bool {
        #if DEBUG
        if stage.isHeadless { return false }
        #endif
        let session = CGSessionCopyCurrentDictionary() as? [String: Any]
        if session?["CGSSessionScreenIsLocked"] as? Bool == true { return true }
        guard let anyInput = CGEventType(rawValue: ~0) else { return false }
        let idle = CGEventSource.secondsSinceLastEventType(.combinedSessionState, eventType: anyInput)
        return idle > MiniGameConfig.userAwaySeconds
    }

    /// Enabled events that have a visible place on the desktop right now.
    private func feasibleKinds(cover: DesktopCover) -> [DesktopEventKind] {
        guard !cover.isFullScreen else { return [] }
        let settings = GameStore.shared.state.settings.miniGames
        return DesktopEventKind.allCases.filter { kind in
            guard settings.isEnabled(kind) else { return false }
            switch kind {
            case .visitor, .snorlax:
                return stage.randomVisiblePoint(cover: cover, size: spotSize(for: kind)) != nil
            case .ditto:
                return dittoTarget(cover: cover) != nil
            case .balloon:
                return balloonTarget(cover: cover) != nil
            }
        }
    }

    private func spotSize(for kind: DesktopEventKind) -> CGSize {
        let scale = CGFloat(GameStore.shared.state.settings.spriteScale) / 2
        let side: CGFloat = kind == .snorlax ? 150 : 84
        return CGSize(width: side * scale, height: side * scale)
    }

    private func isVisible(_ actor: RoamingActor, cover: DesktopCover, above: CGFloat = 0) -> Bool {
        let p = actor.position
        let rect = CGRect(x: p.x - 36, y: p.y - 36, width: 72, height: 72 + above)
        return stage.screenRects().contains(where: { $0.contains(CGPoint(x: p.x, y: rect.maxY)) }) && cover.isFree(rect)
    }

    private func dittoTarget(cover: DesktopCover) -> (RoamingActor, CGPoint)? {
        for actor in stage.availablePartyActors.shuffled() where isVisible(actor, cover: cover) {
            if let spot = stage.randomVisiblePoint(
                cover: cover, size: spotSize(for: .ditto), distanceFrom: actor.position, range: 90...320
            ) {
                return (actor, spot)
            }
        }
        return nil
    }

    private func balloonTarget(cover: DesktopCover) -> RoamingActor? {
        stage.availablePartyActors.shuffled().first {
            isVisible($0, cover: cover, above: BalloonEvent.clearance - 60)
        }
    }

    // MARK: Starting

    private func startRandomEvent(mouse: CGPoint) {
        let kinds = feasibleKinds(cover: stage.desktopCover())
        let table = MiniGameConfig.eventWeights.filter { kinds.contains($0.kind) }.map { ($0.kind, $0.weight) }
        guard let kind = MiniGameConfig.pick(table) else { return }
        start(kind)
    }

    /// Also used by the debug panel to force a specific event and rarity.
    func start(_ kind: DesktopEventKind, tier: VisitorTier? = nil, tell: DittoTell? = nil) {
        guard !isActive, GameStore.shared.state.settings.miniGames.isEnabled(kind) else { return }
        kindInFlight = kind
        preparation = Task { [weak self] in
            guard let self else { return }
            let session: OverlaySession?
            switch kind {
            case .visitor: session = await self.makeVisitor(tier: tier)
            case .ditto: session = await self.makeDitto(tell: tell)
            case .snorlax: session = await self.makeSnorlax()
            case .balloon: session = await self.makeBalloon()
            }
            guard !Task.isCancelled else {
                session?.tearDown()
                return
            }
            if let session {
                self.begin(session)
            } else {
                self.preparation = nil
                self.kindInFlight = nil
                self.scheduler.retry(now: self.stage.clock())
            }
        }
    }

    /// Conditions can change while sprites load, so they are checked again right before showing anything.
    private var canShowNow: Bool {
        guard let kindInFlight, GameStore.shared.state.settings.miniGames.isEnabled(kindInFlight) else { return false }
        return !Task.isCancelled && !isBusy() && !stage.isDraggingPet
            && !GameStore.shared.state.settings.isHiddenByBossKey
    }

    private func makeVisitor(tier: VisitorTier?) async -> OverlaySession? {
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
            guard canShowNow else { return nil }
            guard let (_, sprites) = await EventSprites.load(species.id, isShiny: rule.tier == .shiny),
                  !stage.roamingSpeciesIds.contains(species.id) else { continue }
            if rule.tier == .shiny, !(await SpriteManager.shared.hasShinyFrames(species)) {
                EventSprites.unload([sprites], stage: stage)
                continue
            }
            guard canShowNow else { return nil }
            let mouse = stage.canvasPoint(fromGlobal: NSEvent.mouseLocation)
            guard let spot = stage.randomVisiblePoint(
                cover: stage.desktopCover(), size: spotSize(for: .visitor),
                distanceFrom: mouse, range: MiniGameConfig.visitorCursorDistance
            ) else { return nil }
            return VisitorEvent(
                stage: stage, effects: effects, species: species, isShiny: rule.tier == .shiny, sprites: sprites,
                rule: rule, position: spot, cursorDistance: hypot(spot.x - mouse.x, spot.y - mouse.y), now: stage.clock()
            )
        }
        return nil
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

    private func makeDitto(tell: DittoTell?) async -> OverlaySession? {
        let reveal = await EventSprites.load(132)?.1
        guard let (original, _) = dittoTarget(cover: stage.desktopCover()),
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
              let spot = stage.randomVisiblePoint(
                cover: stage.desktopCover(), size: spotSize(for: .ditto),
                distanceFrom: original.position, range: 90...320
              ) else { return nil }
        return DittoEvent(
            stage: stage, effects: effects, original: original, disguise: disguise, dittoSprites: dittoSprites,
            tell: chosen, position: spot, now: stage.clock()
        )
    }

    private func makeSnorlax() async -> OverlaySession? {
        var sleeper = await EventSprites.load(SnorlaxEvent.speciesId)
        // Keep the wake-up challenge available offline using a real local sleeper.
        if sleeper == nil, let actor = stage.availablePartyActors.randomElement(), let art = actor.spriteSet {
            sleeper = (actor.species, art)
        }
        guard let (species, sprites) = sleeper, canShowNow,
              let spot = stage.randomVisiblePoint(
                cover: stage.desktopCover(), size: spotSize(for: .snorlax), petClearance: 90
              ) else { return nil }
        return SnorlaxEvent(
            stage: stage, effects: effects, species: species, sprites: sprites, position: spot, now: stage.clock()
        )
    }

    private func makeBalloon() async -> OverlaySession? {
        let sprites = await EventSprites.load(BalloonEvent.pilotSpeciesId)?.1
        guard canShowNow,
              let target = balloonTarget(cover: stage.desktopCover()) else { return nil }
        return BalloonEvent(stage: stage, effects: effects, target: target, pilotSprites: sprites, now: stage.clock())
    }
}
