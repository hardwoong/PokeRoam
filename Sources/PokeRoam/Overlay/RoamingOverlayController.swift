import AppKit
import QuartzCore

enum PetBehaviorState {
    case walking(target: CGPoint)
    case walkingToNap(target: CGPoint, companionId: UUID)
    case chasing(targetId: UUID, until: TimeInterval)
    case idle(until: TimeInterval)
    case sleeping(until: TimeInterval)
    case hopping(until: TimeInterval)
    case dragging
    /// Controlled by a desktop event or mini-game; the roaming AI leaves the actor alone.
    case scripted
}

final class RoamingActor {
    let petId: UUID
    let isGuest: Bool
    var guestOwnerNickname: String?
    var guestLevel: Int?
    var guestGender: PokemonGender?
    var nature: PokemonNature
    var speciesId: Int
    var activeFormId: String?
    var activeForm: PokemonSpecialForm?
    var isShiny: Bool
    var species: PokemonSpecies
    var spriteSet: PokemonSpriteSet?

    let rootLayer: CALayer
    let shadowLayer: CAShapeLayer
    let spriteLayer: CALayer
    let cloudLayers: [CALayer]
    let bubbleLayer: CATextLayer
    let nameLayer: CATextLayer

    var position: CGPoint
    /// SpriteCollab direction 0..7 (0:S, 1:SE, 2:E, 3:NE, 4:N, 5:NW, 6:W, 7:SW)
    var direction: Int = 0
    var behavior: PetBehaviorState
    var currentAction: SpriteAction = .idle
    var frameIndex: Int = 0
    var frameElapsed: TimeInterval = 0
    var lastMouseReactTime: TimeInterval = 0
    var lastPettingFriendshipTime: TimeInterval = 0
    var walkDistanceAccumulator: CGFloat = 0
    var pendingWalkSteps: Int = 0
    var bubbleHideTime: TimeInterval = 0
    var zzzPhase: Int = 0
    var lastZzzUpdate: TimeInterval = 0
    /// Event actors only: whose name label to show on hover, reversed facing and extra size.
    var mimicPetId: UUID?
    var facesBackwards = false
    var sizeBoost: CGFloat = 1.0

    var isScripted: Bool {
        if case .scripted = behavior { return true }
        return false
    }

    init(pet: OwnedPokemon, species: PokemonSpecies, initialPosition: CGPoint) {
        self.petId = pet.id
        self.isGuest = false
        self.guestOwnerNickname = nil
        self.guestLevel = nil
        self.guestGender = nil
        self.nature = pet.nature
        self.speciesId = pet.speciesId
        self.activeFormId = pet.activeFormId
        self.activeForm = pet.activeSpecialForm
        self.isShiny = pet.isShiny
        self.species = species
        self.position = initialPosition
        self.behavior = .idle(until: CACurrentMediaTime() + Double.random(in: 0.5...2.0))

        let root = CALayer()
        root.actions = Self.disabledActions

        let shadow = CAShapeLayer()
        shadow.contentsScale = NSScreen.main?.backingScaleFactor ?? 2.0
        shadow.fillColor = NSColor.black.withAlphaComponent(0.22).cgColor
        shadow.actions = Self.disabledActions

        let sprite = CALayer()
        sprite.magnificationFilter = .nearest
        sprite.minificationFilter = .nearest
        sprite.contentsGravity = .resizeAspect
        sprite.actions = Self.disabledActions

        let clouds = Self.makeDynamaxClouds()

        let bubble = CATextLayer()
        bubble.contentsScale = NSScreen.main?.backingScaleFactor ?? 2.0
        bubble.font = NSFont.systemFont(ofSize: 12, weight: .bold)
        bubble.fontSize = 12
        bubble.alignmentMode = .center
        bubble.foregroundColor = NSColor.white.cgColor
        bubble.backgroundColor = NSColor.black.withAlphaComponent(0.68).cgColor
        bubble.cornerRadius = 7
        bubble.isHidden = true
        bubble.actions = Self.disabledActions

        let nameTag = CATextLayer()
        nameTag.contentsScale = NSScreen.main?.backingScaleFactor ?? 2.0
        nameTag.font = NSFont.systemFont(ofSize: 10.5, weight: .semibold)
        nameTag.fontSize = 10.5
        nameTag.alignmentMode = .center
        nameTag.foregroundColor = NSColor.white.cgColor
        nameTag.backgroundColor = NSColor.black.withAlphaComponent(0.58).cgColor
        nameTag.cornerRadius = 5
        nameTag.isHidden = true
        nameTag.actions = Self.disabledActions

        root.addSublayer(shadow)
        root.addSublayer(sprite)
        for c in clouds {
            root.addSublayer(c)
        }
        root.addSublayer(bubble)
        root.addSublayer(nameTag)

        self.rootLayer = root
        self.shadowLayer = shadow
        self.spriteLayer = sprite
        self.cloudLayers = clouds
        self.bubbleLayer = bubble
        self.nameLayer = nameTag
    }

    init(guest: VisitingGuest, species: PokemonSpecies, initialPosition: CGPoint) {
        self.petId = guest.friendId
        self.isGuest = true
        self.guestOwnerNickname = guest.friendNickname
        self.guestLevel = guest.pet.level
        self.guestGender = guest.pet.gender
        self.nature = PokemonNature.deterministic(from: guest.friendId.uuidString)
        self.speciesId = guest.pet.speciesId
        self.activeFormId = guest.pet.activeFormId
        self.activeForm = guest.pet.activeFormId.flatMap { species.specialForm(id: $0) }
        self.isShiny = guest.pet.isShiny
        self.species = species
        self.position = initialPosition
        self.behavior = .idle(until: CACurrentMediaTime() + Double.random(in: 0.5...2.0))

        let root = CALayer()
        root.actions = Self.disabledActions

        let shadow = CAShapeLayer()
        shadow.contentsScale = NSScreen.main?.backingScaleFactor ?? 2.0
        shadow.fillColor = NSColor.black.withAlphaComponent(0.22).cgColor
        shadow.actions = Self.disabledActions

        let sprite = CALayer()
        sprite.magnificationFilter = .nearest
        sprite.minificationFilter = .nearest
        sprite.contentsGravity = .resizeAspect
        sprite.actions = Self.disabledActions

        let clouds = Self.makeDynamaxClouds()

        let bubble = CATextLayer()
        bubble.contentsScale = NSScreen.main?.backingScaleFactor ?? 2.0
        bubble.font = NSFont.systemFont(ofSize: 12, weight: .bold)
        bubble.fontSize = 12
        bubble.alignmentMode = .center
        bubble.foregroundColor = NSColor.white.cgColor
        bubble.backgroundColor = NSColor(red: 0.08, green: 0.42, blue: 0.52, alpha: 0.78).cgColor
        bubble.cornerRadius = 7
        bubble.isHidden = true
        bubble.actions = Self.disabledActions

        let nameTag = CATextLayer()
        nameTag.contentsScale = NSScreen.main?.backingScaleFactor ?? 2.0
        nameTag.font = NSFont.systemFont(ofSize: 10.5, weight: .semibold)
        nameTag.fontSize = 10.5
        nameTag.alignmentMode = .center
        nameTag.foregroundColor = NSColor.white.cgColor
        nameTag.backgroundColor = NSColor(red: 0.08, green: 0.42, blue: 0.52, alpha: 0.74).cgColor
        nameTag.cornerRadius = 5
        nameTag.isHidden = true
        nameTag.actions = Self.disabledActions

        root.addSublayer(shadow)
        root.addSublayer(sprite)
        for c in clouds { root.addSublayer(c) }
        root.addSublayer(bubble)
        root.addSublayer(nameTag)

        self.rootLayer = root
        self.shadowLayer = shadow
        self.spriteLayer = sprite
        self.cloudLayers = clouds
        self.bubbleLayer = bubble
        self.nameLayer = nameTag
    }

    /// Three red clouds circling above a Gigantamax Pokémon, hidden for everyone else.
    private static func makeDynamaxClouds() -> [CALayer] {
        (0..<3).map { _ in
            let cloud = CALayer()
            cloud.contents = PixelArt.dynamaxCloud
            cloud.magnificationFilter = .nearest
            cloud.minificationFilter = .nearest
            cloud.isHidden = true
            cloud.actions = disabledActions
            return cloud
        }
    }

    func showBubble(_ text: String, duration: TimeInterval, now: TimeInterval) {
        bubbleLayer.string = text
        let attr: [NSAttributedString.Key: Any] = [.font: NSFont.systemFont(ofSize: 12, weight: .bold)]
        let measured = (text as NSString).size(withAttributes: attr)
        let w = ceil(measured.width) + 14
        let h = ceil(measured.height) + 6
        bubbleLayer.bounds = CGRect(x: 0, y: 0, width: w, height: h)
        bubbleLayer.isHidden = false
        bubbleHideTime = now + duration
    }

    private static let disabledActions: [String: CAAction] = [
        "position": NSNull(),
        "bounds": NSNull(),
        "frame": NSNull(),
        "contents": NSNull(),
        "hidden": NSNull(),
        "opacity": NSNull(),
        "transform": NSNull()
    ]
}

enum CanvasMouseResult {
    case ignored
    /// Handled as a plain click.
    case consumed
    /// Starts a drag: moves and mouse-up are forwarded.
    case drag
}

/// Borderless panels normally refuse key status. Only an active mini-game may take the keyboard.
private final class OverlayPanel: NSPanel {
    var allowsKey = false
    override var canBecomeKey: Bool { allowsKey }
}

private final class RoamingCanvasView: NSView {
    var onMouseDown: ((CGPoint) -> CanvasMouseResult)?
    var onKeyDown: ((UInt16) -> Bool)?
    var onMouseDragged: ((CGPoint) -> Void)?
    var onMouseUp: ((CGPoint) -> Void)?

    private var activeDrag = false

    override init(frame frameRect: NSRect) {
        super.init(frame: frameRect)
        wantsLayer = true
        layer?.backgroundColor = NSColor.clear.cgColor
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) not supported")
    }

    override func acceptsFirstMouse(for event: NSEvent?) -> Bool {
        true
    }

    override func mouseDown(with event: NSEvent) {
        let pt = convert(event.locationInWindow, from: nil)
        switch onMouseDown?(pt) ?? .ignored {
        case .drag:
            activeDrag = true
            NSCursor.closedHand.push()
        case .consumed:
            break
        case .ignored:
            super.mouseDown(with: event)
        }
    }

    override var acceptsFirstResponder: Bool { true }

    override func keyDown(with event: NSEvent) {
        // Holding a key must not jump or boost over and over
        if event.isARepeat || onKeyDown?(event.keyCode) == true { return }
        super.keyDown(with: event)
    }

    /// The game may end while the mouse button is still down.
    func cancelDrag() {
        guard activeDrag else { return }
        activeDrag = false
        NSCursor.pop()
    }

    override func mouseDragged(with event: NSEvent) {
        guard activeDrag else {
            super.mouseDragged(with: event)
            return
        }
        let pt = convert(event.locationInWindow, from: nil)
        onMouseDragged?(pt)
    }

    override func mouseUp(with event: NSEvent) {
        guard activeDrag else {
            super.mouseUp(with: event)
            return
        }
        activeDrag = false
        NSCursor.pop()
        let pt = convert(event.locationInWindow, from: nil)
        onMouseUp?(pt)
    }
}

@MainActor
final class RoamingOverlayController {
    static let shared = RoamingOverlayController()

    private var window: OverlayPanel?
    private var canvasView: RoamingCanvasView?
    private var actors: [UUID: RoamingActor] = [:]
    private var actorOrder: [UUID] = []
    private var draggedPetId: UUID?
    private var dragGrabOffset: CGPoint = .zero
    private var frameTimer: Timer?
    private var lastFrameTime: TimeInterval = CACurrentMediaTime()
    private var lastSocialCheckTime: TimeInterval = 0
    private var nextSocialAllowedTime: TimeInterval = CACurrentMediaTime() + 14.0
    /// True while an active mini-game keeps the overlay above app windows.
    private var isRaisedForGame = false
    /// True while an event is shown. It never takes the keyboard, so typing in another app goes on.
    var isRaisedForEvent = false {
        didSet {
            guard isRaisedForEvent != oldValue, let window else { return }
            applyWindowLevel(to: window)
            if isRaisedForEvent { showWindow() }
        }
    }

    #if DEBUG
    /// Headless mode for `--minigame-test`: never shows a window, uses a simulated clock.
    var isHeadless = false
    #endif
    var clock: () -> TimeInterval = { CACurrentMediaTime() }

    private init() {
        NotificationCenter.default.addObserver(
            forName: NSApplication.didChangeScreenParametersNotification,
            object: nil,
            queue: .main
        ) { [weak self] _ in
            Task { @MainActor in
                self?.rebuildWindowBounds()
            }
        }
    }

    func start() {
        setupWindowIfNeeded()
        MiniGameManager.shared.attach(to: self)
        syncActorsWithStore()
        startLoop()
    }

    #if DEBUG
    /// Builds the whole overlay without ever ordering its window onto the screen.
    func startHeadless(clock: @escaping () -> TimeInterval) {
        isHeadless = true
        self.clock = clock
        lastFrameTime = clock()
        setupWindowIfNeeded()
        MiniGameManager.shared.attach(to: self)
        syncActorsWithStore()
    }
    #endif

    func syncActorsWithStore() {
        MiniGameManager.shared.events?.settingsChanged()
        let store = GameStore.shared
        let settings = store.state.settings

        if settings.isHiddenByBossKey {
            MiniGameManager.shared.cancelAll()
            window?.orderOut(nil)
            return
        } else {
            setupWindowIfNeeded()
            showWindow()
        }

        guard let canvas = canvasView, let root = canvas.layer else { return }
        let desiredPets = store.roamingPokemon
        let desiredGuests = store.visitingGuests
        var desiredIds = Set(desiredPets.map { $0.id })
        for g in desiredGuests { desiredIds.insert(g.friendId) }

        // Remove rested pets & departed guests
        for (id, actor) in actors where !desiredIds.contains(id) {
            if draggedPetId == id { draggedPetId = nil }
            actor.rootLayer.removeFromSuperlayer()
            actors.removeValue(forKey: id)
            actorOrder.removeAll { $0 == id }
        }

        let bounds = canvas.bounds
        let safeRect = bounds.insetBy(dx: 80, dy: 80)

        for pet in desiredPets {
            guard let species = PokemonCatalog.shared.species(id: pet.speciesId) else { continue }

            if let existing = actors[pet.id] {
                if existing.speciesId != pet.speciesId || existing.activeFormId != pet.activeFormId {
                    // Evolved or transformed! Reload sprite set
                    existing.speciesId = pet.speciesId
                    existing.species = species
                    existing.activeFormId = pet.activeFormId
                    existing.activeForm = pet.activeSpecialForm
                    existing.spriteSet = nil
                    loadSprites(for: existing)
                }
            } else {
                let startPos = CGPoint(
                    x: CGFloat.random(in: max(safeRect.minX, 60)...max(safeRect.maxX, 120)),
                    y: CGFloat.random(in: max(safeRect.minY, 60)...max(safeRect.maxY, 120))
                )
                let actor = RoamingActor(pet: pet, species: species, initialPosition: startPos)
                root.addSublayer(actor.rootLayer)
                actors[pet.id] = actor
                actorOrder.append(pet.id)
                loadSprites(for: actor)
            }
        }

        // Sync visiting friend guests (max 3)
        for guest in desiredGuests {
            guard let species = PokemonCatalog.shared.species(id: guest.pet.speciesId) else { continue }
            if let existing = actors[guest.friendId], existing.isGuest {
                existing.guestOwnerNickname = guest.friendNickname
                existing.guestLevel = guest.pet.level
                existing.guestGender = guest.pet.gender
                if existing.speciesId != guest.pet.speciesId
                    || existing.activeFormId != guest.pet.activeFormId
                    || existing.isShiny != guest.pet.isShiny {
                    existing.speciesId = guest.pet.speciesId
                    existing.species = species
                    existing.isShiny = guest.pet.isShiny
                    existing.activeFormId = guest.pet.activeFormId
                    existing.activeForm = guest.pet.activeFormId.flatMap { species.specialForm(id: $0) }
                    existing.spriteSet = nil
                    loadSprites(for: existing)
                }
            } else {
                let startPos = CGPoint(
                    x: CGFloat.random(in: max(safeRect.minX, 60)...max(safeRect.maxX, 120)),
                    y: CGFloat.random(in: max(safeRect.minY, 60)...max(safeRect.maxY, 120))
                )
                let actor = RoamingActor(guest: guest, species: species, initialPosition: startPos)
                root.addSublayer(actor.rootLayer)
                actors[guest.friendId] = actor
                actorOrder.append(guest.friendId)
                loadSprites(for: actor)
            }
        }
    }

    func celebrateHatch(pet: OwnedPokemon, species: PokemonSpecies) {
        syncActorsWithStore()
        let now = CACurrentMediaTime()
        guard let actor = actors[pet.id] else { return }
        if let bounds = canvasView?.bounds {
            actor.position = CGPoint(x: bounds.midX + CGFloat.random(in: -90...90), y: bounds.midY * 0.6)
        }
        actor.behavior = .hopping(until: now + 3.2)
        actor.currentAction = .hop
        let shiny = pet.isShiny ? " ✨" : ""
        actor.showBubble(L("🥚 \(species.nameKo)\(shiny) 합류!", "🥚 \(species.nameEn)\(shiny) joined!"), duration: 4.5, now: now)
    }

    func celebrateEvolution(pet: OwnedPokemon, oldSpecies: PokemonSpecies, newSpecies: PokemonSpecies) {
        syncActorsWithStore()
        let now = CACurrentMediaTime()
        guard let actor = actors[pet.id] else { return }
        if !actor.isScripted {
            actor.behavior = .hopping(until: now + 3.5)
            actor.currentAction = .hop
        }
        actor.showBubble(L("✨ \(newSpecies.nameKo)(으)로 진화!", "✨ Evolved into \(newSpecies.nameEn)!"), duration: 5.0, now: now)
    }

    func celebrateTransform(pet: OwnedPokemon, form: PokemonSpecialForm) {
        syncActorsWithStore()
        let now = CACurrentMediaTime()
        guard let actor = actors[pet.id] else { return }
        if !actor.isScripted {
            actor.behavior = .hopping(until: now + 3.2)
            actor.currentAction = .hop
        }
        let icon = form.kind == .mega ? "💎" : "🌋"
        let formName = form.displayName(for: actor.species)
        actor.showBubble("\(icon) \(formName)!", duration: 4.5, now: now)
    }

    func celebrateGuestArrival(_ guest: VisitingGuest) {
        syncActorsWithStore()
        let now = CACurrentMediaTime()
        guard let actor = actors[guest.friendId] else { return }
        actor.behavior = .hopping(until: now + 3.0)
        actor.currentAction = .hop
        actor.showBubble(L("🤝 \(guest.friendNickname) 놀러옴!", "🤝 \(guest.friendNickname) visited!"), duration: 4.0, now: now)
    }

    func celebrateTokens(delta: Int64) {
        guard !GameStore.shared.state.settings.isHiddenByBossKey else { return }
        guard !actors.isEmpty else { return }
        let now = CACurrentMediaTime()
        let picks = actors.values.shuffled().prefix(min(2, actors.count))
        let label = delta >= 1_000_000
            ? String(format: "⚡ +%.1fM", Double(delta) / 1_000_000.0)
            : "⚡ +\(delta / 1000)K"
        for (i, actor) in picks.enumerated() {
            if case .sleeping = actor.behavior { continue }
            if actor.isScripted { continue }
            actor.behavior = .hopping(until: now + 1.4)
            actor.currentAction = .hop
            if i == 0 {
                actor.showBubble(label, duration: 2.2, now: now)
            }
        }
    }

    // MARK: - Window Setup

    private func setupWindowIfNeeded() {
        let targetFrame = computeOverlayFrame()
        if let existing = window {
            applyWindowLevel(to: existing)
            if existing.frame != targetFrame {
                rebuildWindowBounds()
            }
            return
        }

        let win = OverlayPanel(
            contentRect: targetFrame,
            styleMask: [.borderless, .nonactivatingPanel],
            backing: .buffered,
            defer: false
        )
        win.isOpaque = false
        win.backgroundColor = .clear
        win.hasShadow = false
        win.ignoresMouseEvents = true
        win.hidesOnDeactivate = false
        win.becomesKeyOnlyIfNeeded = true
        applyWindowLevel(to: win)
        win.isReleasedWhenClosed = false

        let canvas = RoamingCanvasView(frame: NSRect(origin: .zero, size: targetFrame.size))
        canvas.onMouseDown = { [weak self] point in
            self?.handleMouseDown(at: point) ?? .ignored
        }
        canvas.onMouseDragged = { [weak self] point in
            guard let self else { return }
            if self.draggedPetId != nil {
                self.handleDragMove(to: point)
            } else {
                MiniGameManager.shared.mouseDragged(to: point)
            }
        }
        canvas.onMouseUp = { [weak self] point in
            guard let self else { return }
            if self.draggedPetId != nil {
                self.handleDragEnd(at: point)
            } else {
                MiniGameManager.shared.mouseUp(at: point)
            }
        }
        canvas.onKeyDown = { keyCode in
            MiniGameManager.shared.keyDown(keyCode)
        }
        win.contentView = canvas

        self.window = win
        self.canvasView = canvas

        if !GameStore.shared.state.settings.isHiddenByBossKey {
            showWindow()
        }
    }

    private func showWindow() {
        #if DEBUG
        if isHeadless { return }
        #endif
        window?.orderFrontRegardless()
    }

    // MARK: - Drag & Drop Interaction

    private func hitTestActor(at point: CGPoint) -> RoamingActor? {
        let scale = CGFloat(GameStore.shared.state.settings.spriteScale)
        for id in actorOrder.reversed() {
            guard let actor = actors[id], !actor.rootLayer.isHidden else { continue }
            let clip = actor.spriteSet?.clip(for: actor.currentAction)
            let halfW = max(CGFloat(clip?.frameWidth ?? 32) * scale * 0.42, 24)
            let halfH = max(CGFloat(clip?.frameHeight ?? 32) * scale * 0.45, 24)
            if abs(point.x - actor.position.x) <= halfW && abs(point.y - actor.position.y) <= halfH {
                return actor
            }
        }
        return nil
    }

    /// Events and mini-games get the click first, then the normal pick-up of a Pokémon.
    func handleMouseDown(at point: CGPoint) -> CanvasMouseResult {
        let result = MiniGameManager.shared.mouseDown(at: point)
        if result != .ignored { return result }
        return handleDragStart(at: point) ? .drag : .ignored
    }

    private func handleDragStart(at point: CGPoint) -> Bool {
        guard let actor = hitTestActor(at: point) else { return false }
        if actor.isScripted && !MiniGameManager.shared.releaseForDrag(petId: actor.petId) { return false }
        let now = clock()
        draggedPetId = actor.petId
        dragGrabOffset = CGPoint(x: actor.position.x - point.x, y: actor.position.y - point.y)
        actor.behavior = .dragging
        actor.currentAction = .hop
        actor.direction = 0
        actor.frameIndex = 0
        actor.frameElapsed = 0
        actor.showBubble("!", duration: 1.0, now: now)

        // Bring dragged Pokémon to front
        if let root = canvasView?.layer {
            actor.rootLayer.removeFromSuperlayer()
            root.addSublayer(actor.rootLayer)
        }
        actorOrder.removeAll { $0 == actor.petId }
        actorOrder.append(actor.petId)
        window?.ignoresMouseEvents = false
        return true
    }

    private func handleDragMove(to point: CGPoint) {
        guard let id = draggedPetId, let actor = actors[id], let bounds = canvasView?.bounds else { return }
        let margin: CGFloat = 28
        let nx = min(max(point.x + dragGrabOffset.x, margin), max(margin, bounds.width - margin))
        let ny = min(max(point.y + dragGrabOffset.y, margin), max(margin, bounds.height - margin))
        actor.position = CGPoint(x: nx, y: ny)
    }

    private func handleDragEnd(at point: CGPoint) {
        guard let id = draggedPetId, let actor = actors[id] else {
            draggedPetId = nil
            return
        }
        handleDragMove(to: point)
        draggedPetId = nil
        let now = clock()
        actor.spriteLayer.transform = CATransform3DIdentity
        if MiniGameManager.shared.petDropped(actor) { return }
        actor.behavior = .hopping(until: now + 0.9)
        actor.currentAction = .hop
        actor.frameIndex = 0
        actor.frameElapsed = 0
        actor.lastMouseReactTime = now
        actor.showBubble(actor.isShiny ? "✨♥" : "♥", duration: 1.4, now: now)
    }

    private func applyWindowLevel(to win: NSWindow) {
        if GameStore.shared.state.settings.alwaysOnTop || isRaisedForGame || isRaisedForEvent {
            win.level = .floating
            win.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary, .ignoresCycle]
        } else {
            // Sit strictly on the desktop layer (just above wallpaper/desktop icons, below all app windows)
            let desktopOverlayLevel = Int(CGWindowLevelForKey(.desktopIconWindow)) + 1
            win.level = NSWindow.Level(rawValue: desktopOverlayLevel)
            win.collectionBehavior = [.canJoinAllSpaces, .stationary, .ignoresCycle]
        }
    }

    private func rebuildWindowBounds() {
        let targetFrame = computeOverlayFrame()
        if let window, window.frame != targetFrame {
            MiniGameManager.shared.cancelAll()
        }
        window?.setFrame(targetFrame, display: false)
        canvasView?.frame = NSRect(origin: .zero, size: targetFrame.size)
        // Clamp any out-of-bounds actors back inside the screen
        let bounds = CGRect(origin: .zero, size: targetFrame.size).insetBy(dx: 48, dy: 48)
        for actor in actors.values {
            actor.position.x = min(max(actor.position.x, bounds.minX), max(bounds.minX, bounds.maxX))
            actor.position.y = min(max(actor.position.y, bounds.minY), max(bounds.minY, bounds.maxY))
        }
    }

    private func computeOverlayFrame() -> NSRect {
        let allScreens = GameStore.shared.state.settings.showAcrossAllScreens
        if allScreens && !NSScreen.screens.isEmpty {
            return NSScreen.screens.reduce(NSRect.zero) { acc, screen in
                acc.isEmpty ? screen.visibleFrame : acc.union(screen.visibleFrame)
            }
        }
        return (NSScreen.main ?? NSScreen.screens.first)?.visibleFrame ?? NSRect(x: 0, y: 0, width: 1440, height: 900)
    }

    private func loadSprites(for actor: RoamingActor) {
        let species = actor.species
        let isShiny = actor.isShiny
        let form = actor.activeForm
        let formId = actor.activeFormId
        let petId = actor.petId
        Task {
            let set = await SpriteManager.shared.spriteSet(species: species, isShiny: isShiny, specialForm: form)
            await MainActor.run {
                guard let current = self.actors[petId],
                      current.speciesId == species.id,
                      current.activeFormId == formId else { return }
                current.spriteSet = set
                current.frameIndex = 0
                current.frameElapsed = 0
            }
        }
    }

    // MARK: - 30 FPS Animation & AI Loop

    private func startLoop() {
        frameTimer?.invalidate()
        lastFrameTime = CACurrentMediaTime()
        let timer = Timer(timeInterval: 1.0 / 30.0, repeats: true) { [weak self] _ in
            Task { @MainActor in
                self?.stepFrame()
            }
        }
        RunLoop.main.add(timer, forMode: .common)
        frameTimer = timer
    }

    func stepFrame(mouseOverride: CGPoint? = nil) {
        let now = clock()
        let dt = min(max(now - lastFrameTime, 0.001), 0.1)
        lastFrameTime = now

        let settings = GameStore.shared.state.settings
        guard !settings.isHiddenByBossKey, let window, let canvas = canvasView else { return }

        let bounds = canvas.bounds
        let margin: CGFloat = 46
        let safeRect = CGRect(
            x: margin,
            y: margin,
            width: max(bounds.width - margin * 2, 100),
            height: max(bounds.height - margin * 2, 100)
        )

        // Convert global mouse position into canvas coordinates
        let globalMouse = NSEvent.mouseLocation
        let localMouse = mouseOverride
            ?? CGPoint(x: globalMouse.x - window.frame.origin.x, y: globalMouse.y - window.frame.origin.y)

        // Enable mouse hits ONLY while dragging or hovering directly over a Pokémon sprite
        // (keeps the rest of the desktop 100% click-through for Finder icons & menus)
        let shouldAcceptMouse = (draggedPetId != nil)
            || MiniGameManager.shared.wantsMouse(at: localMouse)
            || MiniGameManager.shared.shieldsMouse(at: localMouse)
            || (hitTestActor(at: localMouse) != nil)
        if window.ignoresMouseEvents == shouldAcceptMouse {
            window.ignoresMouseEvents = !shouldAcceptMouse
        }

        CATransaction.begin()
        CATransaction.setDisableActions(true)

        for actor in actors.values {
            stepActor(actor, now: now, dt: dt, settings: settings, safeRect: safeRect, localMouse: localMouse)
        }
        MiniGameManager.shared.step(now: now, dt: dt, mouse: localMouse)

        CATransaction.commit()

        // Calm, throttled Pokémon-to-Pokémon social interactions (max 1 at a time across desktop)
        if now - lastSocialCheckTime >= 1.2 && now >= nextSocialAllowedTime && actors.count >= 2 && draggedPetId == nil {
            lastSocialCheckTime = now
            tryTriggerSocialInteraction(safeRect: safeRect, now: now)
        }
    }

    /// Hover label, cursor reaction, behavior AI and rendering of one roaming Pokémon.
    func stepActor(
        _ actor: RoamingActor,
        now: TimeInterval,
        dt: TimeInterval,
        settings: AppSettings,
        safeRect: CGRect,
        localMouse: CGPoint
    ) {
        let baseSpeed: CGFloat = 56.0 * CGFloat(settings.walkSpeed)
        let isDragged = (draggedPetId == actor.petId)
        let dxMouse = localMouse.x - actor.position.x
        let dyMouse = localMouse.y - actor.position.y
        let distMouse = hypot(dxMouse, dyMouse)

        // Hover name label
        if settings.showNameLabelsOnHover && (isDragged || distMouse < 46) {
            let shinyMark = actor.isShiny ? "✨ " : ""
            let formPrefix: String
            if let f = actor.activeForm {
                formPrefix = f.kind == .mega ? "💎 " : "🌋 "
            } else {
                formPrefix = ""
            }
            let displayName = actor.activeForm?.displayName(for: actor.species) ?? actor.species.displayName
            let labelText: String
            if actor.isGuest {
                let owner = actor.guestOwnerNickname ?? L("친구", "Friend")
                let gLvl = actor.guestLevel ?? 1
                let gSym = (actor.guestGender?.symbol.isEmpty == false) ? " \(actor.guestGender!.symbol)" : ""
                labelText = "🤝 [\(owner)] \(formPrefix)\(shinyMark)\(displayName)\(gSym) Lv.\(gLvl)"
            } else {
                let labelId = actor.mimicPetId ?? actor.petId
                let pet = GameStore.shared.state.owned.first(where: { $0.id == labelId })
                let petLevel = pet?.level ?? 1
                let genderSuffix = (pet?.gender.symbol.isEmpty == false) ? " \(pet!.gender.symbol)" : ""
                labelText = "\(formPrefix)\(shinyMark)\(displayName)\(genderSuffix) Lv.\(petLevel)"
            }
            actor.nameLayer.string = labelText
            let attr: [NSAttributedString.Key: Any] = [.font: NSFont.systemFont(ofSize: 10.5, weight: .semibold)]
            let sz = (labelText as NSString).size(withAttributes: attr)
            actor.nameLayer.bounds = CGRect(x: 0, y: 0, width: ceil(sz.width) + 10, height: ceil(sz.height) + 4)
            actor.nameLayer.isHidden = false
        } else {
            actor.nameLayer.isHidden = true
        }

        // Mouse proximity reaction (skip while dragging)
        if !isDragged && !actor.isScripted && settings.mouseReactionEnabled {
            if actor.nature.archetype == .timid && distMouse >= 34 && distMouse < 82 && (now - actor.lastMouseReactTime) > 12.0 {
                // Timid Pokémon briefly scurry away from an approaching cursor
                actor.lastMouseReactTime = now
                let awayX = actor.position.x - dxMouse
                let awayY = actor.position.y - dyMouse
                let len = max(hypot(awayX - actor.position.x, awayY - actor.position.y), 1.0)
                let target = CGPoint(
                    x: min(max(actor.position.x + ((awayX - actor.position.x) / len) * 115.0, safeRect.minX), safeRect.maxX),
                    y: min(max(actor.position.y + ((awayY - actor.position.y) / len) * 115.0, safeRect.minY), safeRect.maxY)
                )
                actor.behavior = .walking(target: target)
                actor.currentAction = .walk
                actor.showBubble("💦", duration: 1.3, now: now)
            } else if distMouse < 34 && (now - actor.lastMouseReactTime) > 7.5 {
                actor.lastMouseReactTime = now
                actor.behavior = .hopping(until: now + 1.15)
                actor.currentAction = .hop
                actor.frameIndex = 0
                actor.frameElapsed = 0
                let heart = actor.isShiny ? "✨♥" : (actor.nature.archetype == .jolly ? "♥♪" : "♥")
                actor.showBubble(heart, duration: 1.4, now: now)
                if !actor.isGuest && now - actor.lastPettingFriendshipTime >= 60.0 {
                    actor.lastPettingFriendshipTime = now
                    GameStore.shared.recordPetting(petId: actor.petId)
                }
            }
        }

        let actorSpeed = baseSpeed * CGFloat(actor.nature.archetype.speedMultiplier)

        // Update behavior state machine
        switch actor.behavior {
        case .dragging:
            actor.currentAction = .hop

        case .scripted:
            break

        case .walking(let target):
            let dx = target.x - actor.position.x
            let dy = target.y - actor.position.y
            let dist = hypot(dx, dy)
            if dist < 6.0 {
                actor.position = target
                pickNextBehavior(for: actor, safeRect: safeRect, now: now)
            } else {
                let step = min(dist, actorSpeed * CGFloat(dt))
                actor.position.x += (dx / dist) * step
                actor.position.y += (dy / dist) * step
                actor.direction = Self.direction8(dx: dx, dy: dy)
                actor.currentAction = .walk

                // Track real desktop walk steps (~1 step per 48pt, batched every 10 steps)
                if !actor.isGuest {
                    actor.walkDistanceAccumulator += step
                    if actor.walkDistanceAccumulator >= 48.0 {
                        let gained = Int(actor.walkDistanceAccumulator / 48.0)
                        actor.walkDistanceAccumulator -= CGFloat(gained) * 48.0
                        actor.pendingWalkSteps += gained
                        if actor.pendingWalkSteps >= 10 {
                            let flush = actor.pendingWalkSteps
                            actor.pendingWalkSteps = 0
                            GameStore.shared.recordWalkSteps(petId: actor.petId, steps: flush)
                        }
                    }
                }
            }

        case .walkingToNap(let target, _):
            let dx = target.x - actor.position.x
            let dy = target.y - actor.position.y
            let dist = hypot(dx, dy)
            if dist < 8.0 {
                actor.position = target
                actor.behavior = .sleeping(until: now + Double.random(in: 10.0...18.0))
                actor.currentAction = .sleep
                actor.frameIndex = 0
                actor.frameElapsed = 0
                actor.lastZzzUpdate = now
                actor.showBubble("💤♥", duration: 2.0, now: now)
            } else {
                let step = min(dist, actorSpeed * 0.9 * CGFloat(dt))
                actor.position.x += (dx / dist) * step
                actor.position.y += (dy / dist) * step
                actor.direction = Self.direction8(dx: dx, dy: dy)
                actor.currentAction = .walk
            }

        case .chasing(let targetId, let until):
            if now >= until || actors[targetId] == nil {
                actor.behavior = .hopping(until: now + 0.9)
                actor.currentAction = .hop
                actor.showBubble("♥", duration: 1.2, now: now)
            } else if let targetActor = actors[targetId] {
                let dx = targetActor.position.x - actor.position.x
                let dy = targetActor.position.y - actor.position.y
                let dist = hypot(dx, dy)
                if dist > 44.0 {
                    let step = min(dist - 36.0, actorSpeed * 1.28 * CGFloat(dt))
                    actor.position.x += (dx / dist) * step
                    actor.position.y += (dy / dist) * step
                    actor.direction = Self.direction8(dx: dx, dy: dy)
                    actor.currentAction = .walk
                } else {
                    actor.currentAction = .hop
                }
            }

        case .idle(let until):
            actor.currentAction = .idle
            if now >= until {
                pickNextBehavior(for: actor, safeRect: safeRect, now: now)
            }

        case .sleeping(let until):
            actor.currentAction = .sleep
            if now - actor.lastZzzUpdate > 1.3 {
                actor.lastZzzUpdate = now
                actor.zzzPhase = (actor.zzzPhase + 1) % 3
                let zText = ["z", "zZ", "zZz"][actor.zzzPhase]
                actor.showBubble(zText, duration: 1.4, now: now)
            }
            if now >= until {
                actor.bubbleLayer.isHidden = true
                pickNextBehavior(for: actor, safeRect: safeRect, now: now)
            }

        case .hopping(let until):
            actor.currentAction = .hop
            if now >= until {
                pickNextBehavior(for: actor, safeRect: safeRect, now: now)
            }
        }

        // Hide expired speech bubble
        if !actor.bubbleLayer.isHidden && now >= actor.bubbleHideTime {
            actor.bubbleLayer.isHidden = true
        }

        renderActor(actor, now: now, dt: dt)
    }

    /// Advances the sprite animation and places every layer of one actor.
    func renderActor(_ actor: RoamingActor, now: TimeInterval, dt: TimeInterval) {
        let scale = CGFloat(GameStore.shared.state.settings.spriteScale)
        let isDragged = (draggedPetId == actor.petId)

        // Advance animation frame
        if let clip = actor.spriteSet?.clip(for: actor.currentAction) {
            actor.frameElapsed += dt
            let frameDur = clip.durationSeconds(at: actor.frameIndex)
            if actor.frameElapsed >= frameDur {
                actor.frameElapsed -= frameDur
                actor.frameIndex = (actor.frameIndex + 1) % max(clip.frameCount, 1)
            }

            let formScaleBoost: CGFloat
            if actor.spriteSet?.isFrontArt == true {
                formScaleBoost = 1.0
            } else if let form = actor.activeForm {
                if form.kind == .gmax {
                    formScaleBoost = form.hasCustomSprite ? 1.28 : 1.55
                } else {
                    formScaleBoost = form.hasCustomSprite ? 1.06 : 1.22
                }
            } else {
                formScaleBoost = 1.0
            }
            let w = CGFloat(clip.frameWidth) * scale * formScaleBoost * actor.sizeBoost
            let h = CGFloat(clip.frameHeight) * scale * formScaleBoost * actor.sizeBoost

            actor.rootLayer.position = actor.position
            actor.spriteLayer.bounds = CGRect(x: 0, y: 0, width: w, height: h)
            if isDragged {
                // Lifted dangle animation while being carried
                actor.spriteLayer.position = CGPoint(x: 0, y: 12)
                let angle = CGFloat(sin(now * 14.0) * 0.11)
                var t = CATransform3DMakeScale(1.12, 1.12, 1.0)
                t = CATransform3DRotate(t, angle, 0, 0, 1)
                actor.spriteLayer.transform = t
            } else {
                actor.spriteLayer.position = CGPoint(x: 0, y: 0)
                actor.spriteLayer.transform = CATransform3DIdentity
            }
            if let frameImg = clip.frame(
                direction: actor.facesBackwards ? (actor.direction + 4) % 8 : actor.direction,
                index: actor.frameIndex
            ) {
                actor.spriteLayer.contents = frameImg
            }

            // Dynamax clouds. They pass behind the body on the far half of their circle.
            let hasClouds = actor.activeForm?.kind == .gmax
            for (ci, cloud) in actor.cloudLayers.enumerated() {
                cloud.isHidden = !hasClouds
                guard hasClouds else { continue }
                let pixel = scale * (ci == 1 ? 0.5 : 0.75)
                let phase = now * 1.1 + Double(ci) * (2.0 * .pi / 3.0)
                cloud.bounds = CGRect(x: 0, y: 0, width: 30 * pixel, height: 11 * pixel)
                cloud.position = CGPoint(
                    x: CGFloat(cos(phase)) * w * 0.36,
                    y: h * 0.46 + CGFloat(sin(phase)) * 6 + (isDragged ? 12 : 0)
                )
                cloud.zPosition = sin(phase) > 0 ? -1 : 0
            }

            if let shadow = actor.spriteSet?.groundShadow(of: clip, width: w, height: h) {
                let k: CGFloat = isDragged ? 0.72 : 1.0
                let oval = CGRect(x: 0, y: 0, width: shadow.size.width * k, height: shadow.size.height * k)
                if actor.shadowLayer.bounds != oval {
                    actor.shadowLayer.bounds = oval
                    actor.shadowLayer.path = CGPath(ellipseIn: oval, transform: nil)
                }
                actor.shadowLayer.opacity = isDragged ? 0.55 : 1.0
                actor.shadowLayer.position = CGPoint(x: 0, y: -shadow.drop - (isDragged ? 8 : 0))
            }

            actor.bubbleLayer.position = CGPoint(x: 0, y: h * 0.56 + (isDragged ? 22 : 10))
            actor.nameLayer.position = CGPoint(x: 0, y: -h * 0.45 - (isDragged ? 18 : 10))
        }
    }

    private func tryTriggerSocialInteraction(safeRect: CGRect, now: TimeInterval) {
        let allActors = Array(actors.values).shuffled()
        guard allActors.count >= 2 else { return }

        // 1. Co-Nap: an awake lonely/relaxed (or lucky) Pokémon curls up next to a sleeping friend
        if let sleeper = allActors.first(where: {
            if case .sleeping = $0.behavior { return true }
            return false
        }) {
            if let joiner = allActors.first(where: { a in
                guard a.petId != sleeper.petId else { return false }
                guard a.nature.archetype != .carefree else { return false }
                let dist = hypot(a.position.x - sleeper.position.x, a.position.y - sleeper.position.y)
                guard dist > 48 && dist < 340 else { return false }
                switch a.behavior {
                case .walking, .idle:
                    return a.nature.archetype == .lonely || a.nature.archetype == .relaxed || Double.random(in: 0..<1) < 0.25
                default:
                    return false
                }
            }) {
                let offsetX: CGFloat = joiner.position.x >= sleeper.position.x ? 38 : -38
                let napSpot = CGPoint(
                    x: min(max(sleeper.position.x + offsetX, safeRect.minX), safeRect.maxX),
                    y: min(max(sleeper.position.y, safeRect.minY), safeRect.maxY)
                )
                joiner.behavior = .walkingToNap(target: napSpot, companionId: sleeper.petId)
                joiner.currentAction = .walk
                nextSocialAllowedTime = now + Double.random(in: 28.0...45.0)
                GameStore.shared.recordSocialInteractionDiary(
                    icon: "🌙",
                    messageKo: "\(sleeper.species.nameKo) 옆에서 \(joiner.species.nameKo)이(가) 함께 낮잠을 잤어요.",
                    messageEn: "\(joiner.species.nameEn) curled up for a nap next to \(sleeper.species.nameEn)."
                )
                return
            }
        }

        // 2. Playful Chase: playful or jolly Pokémon initiates a brief 3.5s chase with a nearby friend
        for chaser in allActors {
            guard chaser.nature.archetype == .playful || chaser.nature.archetype == .jolly else { continue }
            guard case .walking = chaser.behavior else { continue }
            if let runner = allActors.first(where: { b in
                guard b.petId != chaser.petId, b.nature.archetype != .carefree else { return false }
                guard case .walking = b.behavior else { return false }
                return hypot(b.position.x - chaser.position.x, b.position.y - chaser.position.y) < 230
            }) {
                let chaseDur = Double.random(in: 3.2...4.5)
                let awayX = runner.position.x + (runner.position.x - chaser.position.x) * 0.9
                let awayY = runner.position.y + (runner.position.y - chaser.position.y) * 0.9
                let runTarget = CGPoint(
                    x: min(max(awayX, safeRect.minX), safeRect.maxX),
                    y: min(max(awayY, safeRect.minY), safeRect.maxY)
                )
                runner.behavior = .walking(target: runTarget)
                runner.currentAction = .walk
                chaser.behavior = .chasing(targetId: runner.petId, until: now + chaseDur)
                chaser.currentAction = .walk
                chaser.showBubble("♪", duration: 1.6, now: now)
                nextSocialAllowedTime = now + Double.random(in: 24.0...40.0)
                GameStore.shared.recordSocialInteractionDiary(
                    icon: "🎵",
                    messageKo: "\(chaser.species.nameKo)와(과) \(runner.species.nameKo)이(가) 바탕화면에서 술래잡기를 했어요!",
                    messageEn: "\(chaser.species.nameEn) and \(runner.species.nameEn) played tag across the desktop!"
                )
                return
            }
        }

        // 3. Friendly Greet: two walking Pokémon passing right next to each other pause and hop
        for i in 0..<allActors.count {
            let a = allActors[i]
            guard case .walking = a.behavior else { continue }
            for j in (i + 1)..<allActors.count {
                let b = allActors[j]
                guard case .walking = b.behavior else { continue }
                let dist = hypot(a.position.x - b.position.x, a.position.y - b.position.y)
                if dist < 68 {
                    a.direction = Self.direction8(dx: b.position.x - a.position.x, dy: b.position.y - a.position.y)
                    b.direction = Self.direction8(dx: a.position.x - b.position.x, dy: a.position.y - b.position.y)
                    a.behavior = .hopping(until: now + 1.2)
                    b.behavior = .hopping(until: now + 1.2)
                    a.currentAction = .hop
                    b.currentAction = .hop
                    a.showBubble("♪", duration: 1.3, now: now)
                    nextSocialAllowedTime = now + Double.random(in: 20.0...34.0)
                    return
                }
            }
        }
    }

    private func pickNextBehavior(for actor: RoamingActor, safeRect: CGRect, now: TimeInterval) {
        let arch = actor.nature.archetype
        let weights = arch.behaviorWeights
        let roll = Double.random(in: 0..<1)
        if roll < weights.walk {
            // Lonely Pokémon often prefer strolling near another friend
            if arch == .lonely && actors.count >= 2 && Double.random(in: 0..<1) < 0.55 {
                if let buddy = actors.values.filter({ $0.petId != actor.petId }).randomElement() {
                    let tx = buddy.position.x + CGFloat.random(in: -85...85)
                    let ty = buddy.position.y + CGFloat.random(in: -70...70)
                    let target = CGPoint(
                        x: min(max(tx, safeRect.minX), safeRect.maxX),
                        y: min(max(ty, safeRect.minY), safeRect.maxY)
                    )
                    actor.behavior = .walking(target: target)
                    actor.currentAction = .walk
                    return
                }
            }
            let maxRangeX: CGFloat = arch == .hasty ? 220 : (arch == .relaxed ? 260 : 420)
            let maxRangeY: CGFloat = arch == .hasty ? 180 : (arch == .relaxed ? 220 : 340)
            let rangeX: CGFloat = min(safeRect.width * 0.45, maxRangeX)
            let rangeY: CGFloat = min(safeRect.height * 0.45, maxRangeY)
            let rawX = actor.position.x + CGFloat.random(in: -rangeX...rangeX)
            let rawY = actor.position.y + CGFloat.random(in: -rangeY...rangeY)
            let target = CGPoint(
                x: min(max(rawX, safeRect.minX), safeRect.maxX),
                y: min(max(rawY, safeRect.minY), safeRect.maxY)
            )
            actor.behavior = .walking(target: target)
            actor.currentAction = .walk
        } else if roll < (weights.walk + weights.idle) {
            let idleRange: ClosedRange<Double> = arch == .cautious ? 3.5...7.5 : (arch == .hasty ? 1.0...2.5 : 2.0...5.5)
            actor.behavior = .idle(until: now + Double.random(in: idleRange))
            actor.currentAction = .idle
            actor.frameIndex = 0
            actor.frameElapsed = 0
        } else {
            let sleepRange: ClosedRange<Double> = arch == .relaxed ? 11.0...22.0 : 7.0...15.0
            actor.behavior = .sleeping(until: now + Double.random(in: sleepRange))
            actor.currentAction = .sleep
            actor.frameIndex = 0
            actor.frameElapsed = 0
            actor.lastZzzUpdate = 0
        }
    }

    /// Maps AppKit vector (dx, dy where +y is Up/North) to SpriteCollab 8-direction row index:
    /// 0:S, 1:SE, 2:E, 3:NE, 4:N, 5:NW, 6:W, 7:SW
    static func direction8(dx: CGFloat, dy: CGFloat) -> Int {
        let angleDeg = atan2(dy, dx) * 180.0 / .pi
        let shifted = angleDeg + 90.0
        let norm = ((shifted.truncatingRemainder(dividingBy: 360.0)) + 360.0).truncatingRemainder(dividingBy: 360.0)
        return Int((norm + 22.5) / 45.0) % 8
    }
}

// MARK: - Stage for desktop events & mini-games

extension RoamingOverlayController {
    var stageLayer: CALayer? { canvasView?.layer }
    var stageBounds: CGRect { canvasView?.bounds ?? .zero }
    var isDraggingPet: Bool { draggedPetId != nil }

    /// True while the overlay receives key presses (only possible during an active mini-game).
    var hasKeyboard: Bool {
        #if DEBUG
        if isHeadless { return true }
        #endif
        return window?.isKeyWindow == true
    }

    func actor(_ petId: UUID) -> RoamingActor? { actors[petId] }

    /// The user's own Pokémon with loaded sprites that are free to take part in something.
    var availablePartyActors: [RoamingActor] {
        actorOrder.compactMap { actors[$0] }.filter { actor in
            guard !actor.isGuest, !actor.isScripted, actor.spriteSet != nil else { return false }
            if case .dragging = actor.behavior { return false }
            return true
        }
    }

    var roamingSpeciesIds: Set<Int> { Set(actors.values.map(\.speciesId)) }

    func spriteSize(of actor: RoamingActor) -> CGSize {
        let clip = actor.spriteSet?.clip(for: actor.currentAction)
        let k = CGFloat(GameStore.shared.state.settings.spriteScale) * actor.sizeBoost
        return CGSize(width: CGFloat(clip?.frameWidth ?? 32) * k, height: CGFloat(clip?.frameHeight ?? 32) * k)
    }

    func hitRect(of actor: RoamingActor, padding: CGFloat) -> CGRect {
        let size = spriteSize(of: actor)
        let halfW = max(size.width * 0.42, 24) + padding
        let halfH = max(size.height * 0.45, 24) + padding
        return CGRect(x: actor.position.x - halfW, y: actor.position.y - halfH, width: halfW * 2, height: halfH * 2)
    }

    /// Creates a temporary actor drawn exactly like a real Pokémon. It never enters the saved party.
    func makeEventActor(
        species: PokemonSpecies,
        isShiny: Bool,
        sprites: PokemonSpriteSet,
        at position: CGPoint
    ) -> RoamingActor {
        let pet = OwnedPokemon(
            id: UUID(), speciesId: species.id, isShiny: isShiny, hatchedAt: Date(), growthEP: 0, isRoaming: false
        )
        let actor = RoamingActor(pet: pet, species: species, initialPosition: position)
        actor.spriteSet = sprites
        actor.behavior = .scripted
        actor.rootLayer.position = position
        stageLayer?.addSublayer(actor.rootLayer)
        return actor
    }

    /// Hands a party Pokémon to an event or game. Call `releaseActor` afterwards.
    func reserveActor(_ petId: UUID) -> RoamingActor? {
        guard let actor = actors[petId], !actor.isGuest, draggedPetId != petId else { return nil }
        actor.behavior = .scripted
        actor.currentAction = .idle
        actor.frameIndex = 0
        actor.frameElapsed = 0
        actor.bubbleLayer.isHidden = true
        return actor
    }

    /// Gives a reserved Pokémon back to its normal roaming life.
    func releaseActor(_ petId: UUID, hop: Bool = false) {
        guard let actor = actors[petId], actor.isScripted else { return }
        let now = clock()
        let area = stageBounds.insetBy(dx: 48, dy: 48)
        actor.position.x = min(max(actor.position.x, area.minX), max(area.minX, area.maxX))
        actor.position.y = min(max(actor.position.y, area.minY), max(area.minY, area.maxY))
        actor.rootLayer.transform = CATransform3DIdentity
        actor.rootLayer.opacity = 1
        actor.rootLayer.zPosition = 0
        actor.direction = 0
        actor.frameIndex = 0
        actor.frameElapsed = 0
        actor.currentAction = hop ? .hop : .idle
        actor.behavior = hop ? .hopping(until: now + 0.9) : .idle(until: now + Double.random(in: 1.0...2.5))
    }

    // MARK: Geometry

    func canvasPoint(fromGlobal p: CGPoint) -> CGPoint {
        guard let frame = window?.frame else { return p }
        return CGPoint(x: p.x - frame.origin.x, y: p.y - frame.origin.y)
    }

    /// Visible parts of every monitor covered by the overlay, in canvas coordinates. The union of several
    /// monitors has dead corners, so events must pick a point inside one of these.
    func screenRects() -> [CGRect] {
        guard let window else { return [] }
        #if DEBUG
        if isHeadless { return [stageBounds] }
        #endif
        // With separate Spaces a window is only drawn on one monitor.
        let screens = NSScreen.screensHaveSeparateSpaces ? [window.screen].compactMap { $0 } : NSScreen.screens
        return screens
            .map { $0.visibleFrame.intersection(window.frame) }
            .filter { $0.width > 200 && $0.height > 200 }
            .map { $0.offsetBy(dx: -window.frame.origin.x, dy: -window.frame.origin.y) }
    }

    /// The monitor a mini-game or event plays on: the one with the cursor, or the first one.
    func gameArea() -> CGRect {
        let rects = screenRects()
        let mouse = canvasPoint(fromGlobal: NSEvent.mouseLocation)
        return rects.first(where: { $0.contains(mouse) }) ?? rects.first ?? stageBounds
    }

    func desktopCover() -> DesktopCover {
        guard let window else { return DesktopCover(rects: [], isFullScreen: false) }
        #if DEBUG
        if isHeadless { return DesktopCover(rects: [], isFullScreen: false) }
        #endif
        return DesktopCover.current(
            canvasOrigin: window.frame.origin,
            overlayFrame: window.frame,
            isAboveWindows: window.level.rawValue >= NSWindow.Level.floating.rawValue
        )
    }

    /// A random spot in one of these areas, away from the user's Pokémon.
    func randomPoint(
        in areas: [CGRect],
        size: CGSize,
        distanceFrom origin: CGPoint? = nil,
        range: ClosedRange<Double>? = nil,
        petClearance: CGFloat = 70
    ) -> CGPoint? {
        let areas = areas.map { $0.insetBy(dx: size.width / 2 + 24, dy: size.height / 2 + 24) }
            .filter { !$0.isNull && $0.width > 0 && $0.height > 0 }
        guard !areas.isEmpty else { return nil }
        let pets = actors.values.map(\.position)
        var fallback: CGPoint?
        for _ in 0..<90 {
            guard let area = areas.randomElement() else { return nil }
            let p = CGPoint(
                x: CGFloat.random(in: area.minX...area.maxX),
                y: CGFloat.random(in: area.minY...area.maxY)
            )
            guard !pets.contains(where: { hypot($0.x - p.x, $0.y - p.y) < petClearance }) else { continue }
            guard let origin, let range else { return p }
            if range.contains(hypot(p.x - origin.x, p.y - origin.y)) { return p }
            fallback = p
        }
        return fallback
    }

    // MARK: Keyboard & window level

    /// Active games are started by the user: raise the overlay above app windows and take the keyboard.
    func beginGameFocus() {
        isRaisedForGame = true
        guard let window else { return }
        applyWindowLevel(to: window)
        #if DEBUG
        if isHeadless { return }
        #endif
        window.allowsKey = true
        window.makeKeyAndOrderFront(nil)
        window.makeFirstResponder(canvasView)
    }

    func refocusGame() {
        guard isRaisedForGame, let window, window.allowsKey, !window.isKeyWindow else { return }
        window.makeKeyAndOrderFront(nil)
    }

    func endGameFocus() {
        guard isRaisedForGame else { return }
        isRaisedForGame = false
        guard let window else { return }
        window.allowsKey = false
        canvasView?.cancelDrag()
        applyWindowLevel(to: window)
        #if DEBUG
        if isHeadless { return }
        #endif
        // Leaving and re-entering the screen list is what actually drops key status.
        window.orderOut(nil)
        if !GameStore.shared.state.settings.isHiddenByBossKey {
            window.orderFrontRegardless()
        }
    }
}

#if DEBUG
// MARK: - Hooks for MiniGameSelfTest

extension RoamingOverlayController {
    var scriptedPetIds: [UUID] { actors.values.filter { $0.isScripted }.map(\.petId) }
    var draggedId: UUID? { draggedPetId }
    var windowLevel: NSWindow.Level? { window?.level }

    func simulateDrop(at point: CGPoint) {
        dragGrabOffset = .zero
        handleDragEnd(at: point)
    }
}
#endif
