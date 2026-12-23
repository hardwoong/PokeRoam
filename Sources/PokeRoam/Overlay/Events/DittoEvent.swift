import AppKit
import QuartzCore

/// Ditto sneaks in as a copy of one party Pokémon. Click the fake one before it leaves.
@MainActor
final class DittoEvent: DesktopEvent {
    private enum Phase {
        case entering(since: TimeInterval)
        case hiding(until: TimeInterval)
        case revealed(until: TimeInterval)
        case done
    }

    private unowned let stage: RoamingOverlayController
    private let effects: OverlayEffects
    private let originalId: UUID
    private let clone: RoamingActor
    private let disguise: PokemonSpriteSet
    private let dittoSprites: PokemonSpriteSet
    let tell: DittoTell
    private let ticket: RewardTicket
    private let limitSeconds: Double
    private let home: CGPoint
    private var phase: Phase
    private var visibleSince: TimeInterval = 0
    private var nextGlitchAt: TimeInterval = 0

    init(
        stage: RoamingOverlayController, effects: OverlayEffects, original: RoamingActor, disguise: PokemonSpriteSet,
        dittoSprites: PokemonSpriteSet, tell: DittoTell, position: CGPoint, now: TimeInterval
    ) {
        self.stage = stage
        self.effects = effects
        self.originalId = original.petId
        self.disguise = disguise
        self.dittoSprites = dittoSprites
        self.tell = tell
        self.home = position
        self.limitSeconds = Double.random(in: MiniGameConfig.dittoSeconds)
            * MiniGameConfig.timeScale(GameStore.shared.state.settings.miniGames.difficulty)
        self.ticket = RewardTicket(key: "ditto.\(tell.rawValue)")
        self.clone = stage.makeEventActor(
            species: original.species, isShiny: original.isShiny, sprites: disguise, at: position
        )
        clone.nature = original.nature
        clone.activeForm = original.activeForm
        clone.activeFormId = original.activeFormId
        clone.mimicPetId = original.petId
        clone.rootLayer.opacity = 0
        clone.lastMouseReactTime = now
        self.phase = .entering(since: now)
    }

    var position: CGPoint { clone.position }

    var target: CGPoint? { isHiding ? position : nil }

    var isFinished: Bool {
        if case .done = phase { return true }
        return false
    }

    private var isHiding: Bool {
        switch phase {
        case .entering, .hiding: return true
        default: return false
        }
    }

    func step(now: TimeInterval, dt: TimeInterval, mouse: CGPoint) {
        switch phase {
        case .entering(let since):
            let t = (now - since) / 0.25
            clone.rootLayer.opacity = Float(easeOut(t))
            stage.renderActor(clone, now: now, dt: dt)
            if t >= 1 {
                visibleSince = now
                nextGlitchAt = now + 0.9
                phase = .hiding(until: now + limitSeconds)
                clone.behavior = tell == .face ? .scripted : .idle(until: now + 0.4)
            }
        case .hiding(let until):
            if now >= until {
                RewardManager.forfeit(ticket)
                reveal(L("메롱~", "Nyah~"), now: now, seconds: 1.1)
                return
            }
            pretend(now: now, dt: dt, mouse: mouse)
        case .revealed(let until):
            clone.rootLayer.opacity = Float(min(1, max(0, (until - now) / 0.3)))
            if now >= until { phase = .done }
            clone.bubbleLayer.isHidden = now >= clone.bubbleHideTime
            stage.renderActor(clone, now: now, dt: dt)
        case .done:
            return
        }
    }

    /// Same AI as a real Pokémon, plus the give-away.
    private func pretend(now: TimeInterval, dt: TimeInterval, mouse: CGPoint) {
        if tell == .face {
            // Stays put and looks at the user so the wrong face is always visible
            clone.direction = 0
            let hops = (now - visibleSince).truncatingRemainder(dividingBy: 2.4) > 1.7
            clone.currentAction = hops ? .hop : .idle
            clone.bubbleLayer.isHidden = now >= clone.bubbleHideTime
            stage.renderActor(clone, now: now, dt: dt)
            return
        }
        if tell == .glitch {
            if now >= nextGlitchAt + MiniGameConfig.dittoGlitchSeconds {
                nextGlitchAt = now + MiniGameConfig.dittoGlitchEvery
            }
            clone.spriteSet = now >= nextGlitchAt ? dittoSprites : disguise
        }
        // Keep it wandering near its spot; a napping copy would hide every movement clue.
        switch clone.behavior {
        case .walking, .hopping: break
        case .idle(let until) where now < until && tell != .movement: break
        default:
            let area = stage.stageBounds.insetBy(dx: 60, dy: 60)
            clone.behavior = .walking(target: CGPoint(
                x: min(max(home.x + .random(in: -120...120), area.minX), area.maxX),
                y: min(max(home.y + .random(in: -80...80), area.minY), area.maxY)
            ))
        }
        clone.facesBackwards = tell == .movement
        stage.stepActor(
            clone, now: now, dt: dt, settings: GameStore.shared.state.settings,
            safeRect: stage.stageBounds.insetBy(dx: 46, dy: 46), localMouse: mouse
        )
    }

    func wantsMouse(at point: CGPoint) -> Bool {
        isHiding && stage.hitRect(of: clone, padding: 6).contains(point)
    }

    func mouseDown(at point: CGPoint, now: TimeInterval) -> CanvasMouseResult {
        guard isHiding else { return .ignored }
        if wantsMouse(at: point) && !isOriginalCloser(to: point) {
            let coins = MiniGameConfig.eventReward(
                MiniGameConfig.dittoBaseReward, multiplier: MiniGameConfig.dittoRewardMultiplier(tell),
                difficulty: GameStore.shared.state.settings.miniGames.difficulty
            )
            if let paid = RewardManager.pay(ticket, coins: coins, reactionSeconds: max(0, now - visibleSince)) {
                effects.reward(coins: paid, at: clone.position, now: now)
            }
            reveal(L("들켰다!", "Busted!"), now: now, seconds: 1.5)
            return .consumed
        }
        if let original = stage.actor(originalId), stage.hitRect(of: original, padding: 0).contains(point) {
            RewardManager.forfeit(ticket)
            OverlaySound.play(.miss)
            reveal(L("속았지?", "Fooled you!"), now: now, seconds: 1.3)
        }
        // The real Pokémon can still be picked up as usual.
        return .ignored
    }

    private func isOriginalCloser(to point: CGPoint) -> Bool {
        guard let original = stage.actor(originalId),
              stage.hitRect(of: original, padding: 0).contains(point) else { return false }
        return hypot(original.position.x - point.x, original.position.y - point.y)
            < hypot(clone.position.x - point.x, clone.position.y - point.y)
    }

    private func reveal(_ text: String, now: TimeInterval, seconds: Double) {
        phase = .revealed(until: now + seconds)
        clone.behavior = .scripted
        clone.spriteSet = dittoSprites
        clone.activeForm = nil
        clone.facesBackwards = false
        clone.direction = 0
        clone.currentAction = .hop
        clone.frameIndex = 0
        clone.nameLayer.isHidden = true
        clone.rootLayer.opacity = 1
        clone.showBubble(text, duration: seconds, now: now)
        effects.puff(at: clone.position, now: now)
    }

    func tearDown() {
        phase = .done
        RewardManager.forfeit(ticket)
        clone.rootLayer.removeFromSuperlayer()
        EventSprites.unload([dittoSprites], stage: stage)
    }
}
