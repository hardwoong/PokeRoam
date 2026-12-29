import AppKit
import Combine
import QuartzCore

/// Owns the active game, the fishing pond and the event manager, and routes overlay input to them.
@MainActor
final class MiniGameManager: ObservableObject {
    static let shared = MiniGameManager()

    @Published private(set) var activeGame: MiniGameKind?
    @Published private(set) var isPondOpen = false
    @Published private(set) var isStarting = false

    /// App hooks: close the popover before a game, hand focus back afterwards.
    var onGameWillStart: (() -> Void)?
    var restorePreviousApp: (() -> Void)?
    /// Called with true when a fish bites and with false when it is caught or gone.
    var onBiteChange: ((Bool) -> Void)?

    private weak var stage: RoamingOverlayController?
    private(set) var effects: OverlayEffects?
    private(set) var events: EventManager?
    private(set) var game: OverlaySession?
    private(set) var fishing: FishingActivity?
    private var isBiting = false {
        didSet { if isBiting != oldValue { onBiteChange?(isBiting) } }
    }
    private var startTask: Task<Void, Never>?
    private var workspaceObservers: [NSObjectProtocol] = []

    private init() {}

    func attach(to stage: RoamingOverlayController) {
        guard self.stage == nil else { return }
        self.stage = stage
        let effects = OverlayEffects(stage: stage)
        let events = EventManager(stage: stage, effects: effects)
        events.isBusy = { [weak self] in
            guard let self else { return true }
            return self.game != nil || self.isStarting || self.fishing?.isBiting == true
        }
        self.effects = effects
        self.events = events

        #if DEBUG
        if stage.isHeadless { return }
        #endif
        // Warm the three fixed event sprites without delaying launch or changing the party.
        Task(priority: .background) {
            for id in [SnorlaxEvent.speciesId, 132, BalloonEvent.pilotSpeciesId] {
                _ = await EventSprites.load(id)
            }
        }

        let center = NSWorkspace.shared.notificationCenter
        for name in [NSWorkspace.willSleepNotification, NSWorkspace.sessionDidResignActiveNotification] {
            workspaceObservers.append(center.addObserver(forName: name, object: nil, queue: .main) { [weak self] _ in
                Task { @MainActor in
                    self?.events?.cancel()
                    self?.endGame()
                }
            })
        }
    }

    // MARK: Loop

    func step(now: TimeInterval, dt: TimeInterval, mouse: CGPoint) {
        effects?.step(now: now, dt: dt)
        if let game {
            game.step(now: now, dt: dt, mouse: mouse)
            if game.isFinished { endGame() }
        }
        if let fishing {
            if game != nil || events?.isActive == true { fishing.postpone(now: now) }
            fishing.step(now: now, dt: dt, mouse: mouse)
            if fishing.isFinished { closePond() }
        }
        isBiting = fishing?.isBiting == true
        events?.step(now: now, dt: dt, mouse: mouse)
        // Coins still fly to the menu bar for a moment after an event is over
        let isShowing = events?.current != nil || fishing?.isShowingCatchAbove == true
            || (stage?.isRaisedForEvent == true && effects?.isIdle == false)
        if stage?.isRaisedForEvent != isShowing { stage?.isRaisedForEvent = isShowing }
    }

    /// True while a restart of the app would take something away from the user.
    var isInUse: Bool {
        game != nil || isStarting || fishing != nil || events?.isActive == true || events?.isWaiting == true
            || effects?.isIdle == false || stage?.isDraggingPet == true
    }

    /// Boss key, monitor change or quitting: everything goes back to normal without paying or charging anything.
    func cancelAll() {
        events?.cancel()
        endGame()
        closePond()
        effects?.clear()
    }

    // MARK: Active games

    func startGame(_ kind: MiniGameKind, petId: UUID) {
        guard let stage, let effects, game == nil, !isStarting,
              !GameStore.shared.state.settings.isHiddenByBossKey else { return }
        isStarting = true
        events?.cancel()
        onGameWillStart?()
        startTask = Task { [weak self] in
            let session: OverlaySession?
            switch kind {
            case .berry:
                let art = await BerryCatchGame.Art.load()
                guard let self, !Task.isCancelled else { return }
                self.freeForGame(petId)
                session = BerryCatchGame(stage: stage, effects: effects, petId: petId, art: art, now: stage.clock())
            case .race:
                guard let self, !Task.isCancelled else { return }
                self.freeForGame(petId)
                session = RaceGame(stage: stage, petId: petId, now: stage.clock())
            }
            guard let self else { return }
            self.isStarting = false
            guard let session else {
                stage.releaseActor(petId)
                self.restorePreviousApp?()
                return
            }
            self.game = session
            self.activeGame = kind
            if kind == .berry { stage.beginGameFocus() }
        }
    }

    /// An event or the pond may still hold the chosen Pokémon.
    private func freeForGame(_ petId: UUID) {
        events?.cancel()
        if fishing?.fisherId == petId { fishing?.releaseFisher(hop: false) }
    }

    func endGame() {
        startTask?.cancel()
        startTask = nil
        isStarting = false
        guard let game else { return }
        self.game = nil
        game.tearDown()
        let hadFocus = activeGame == .berry
        activeGame = nil
        if hadFocus {
            stage?.endGameFocus()
            restorePreviousApp?()
        }
    }

    // MARK: Fishing

    func openPond() {
        guard let stage, let effects, fishing == nil, !GameStore.shared.state.settings.isHiddenByBossKey else { return }
        fishing = FishingActivity(stage: stage, effects: effects, now: stage.clock())
        isPondOpen = fishing != nil
    }

    func closePond() {
        guard let fishing else { return }
        self.fishing = nil
        fishing.tearDown()
        isPondOpen = false
        isBiting = false
    }

    /// The user clicked the menu bar. Returns false when nothing is biting.
    func reelIn() -> Bool {
        guard let fishing, let stage, game == nil, !isStarting else { return false }
        return fishing.reelIn(fromMenuBar: true, now: stage.clock())
    }

    /// A dragged Pokémon was dropped. Returns true when the pond took it.
    func petDropped(_ actor: RoamingActor) -> Bool {
        guard let fishing, let stage, game == nil, !actor.isGuest, fishing.accepts(actor.position) else { return false }
        fishing.seatFisher(actor.petId, now: stage.clock())
        return fishing.fisherId == actor.petId
    }

    /// The user wants to pick up a Pokémon that is busy. Only the fishing one may be lifted out.
    func releaseForDrag(petId: UUID) -> Bool {
        guard game == nil, let fishing, fishing.fisherId == petId else { return false }
        fishing.releaseFisher(hop: false)
        return true
    }

    // MARK: Input

    private var sessions: [OverlaySession] {
        [game, events?.current, fishing].compactMap { $0 }
    }

    func wantsMouse(at point: CGPoint) -> Bool {
        sessions.contains { $0.wantsMouse(at: point) }
    }

    /// Around an event the overlay takes the mouse too, although nothing happens there.
    func shieldsMouse(at point: CGPoint) -> Bool {
        events?.current?.shields(point) == true
    }

    func mouseDown(at point: CGPoint) -> CanvasMouseResult {
        guard let stage else { return .ignored }
        let now = stage.clock()
        for session in sessions {
            let result = session.mouseDown(at: point, now: now)
            if result != .ignored { return result }
        }
        return .ignored
    }

    func mouseDragged(to point: CGPoint) { game?.mouseDragged(to: point) }
    func mouseUp(at point: CGPoint) { game?.mouseUp(at: point) }

    /// Keys only ever arrive while a game holds the keyboard.
    func keyDown(_ keyCode: UInt16) -> Bool {
        guard let stage, let game else { return false }
        return game.keyDown(keyCode, now: stage.clock())
    }
}

/// The sign next to the egg in the menu bar when a click there does something in the overlay.
struct MenuBarMark {
    var isEventWaiting = false
    /// Goes first: a fish is gone in a moment, an event waits.
    var isBiting = false

    var sign: String? { isBiting ? "🎣" : (isEventWaiting ? "❗" : nil) }
    /// Takes turns with the sign at first.
    var blinkSign: String { isBiting ? "❗" : "✨" }

    var hint: String? {
        if isBiting { return L("입질이 왔어요! 눌러서 낚아 올리세요", "A bite! Click to reel it in") }
        return isEventWaiting ? L("무언가 나타났어요. 눌러서 확인해 보세요", "Something showed up. Click to take a look") : nil
    }
}
