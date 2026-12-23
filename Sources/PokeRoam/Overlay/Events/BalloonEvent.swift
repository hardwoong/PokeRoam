import AppKit
import QuartzCore

/// A shady balloon lowers a claw to grab a party Pokémon. Click the claw to chase it away.
/// Nothing is ever lost: if the claw wins, the Pokémon wriggles free and comes back by itself.
@MainActor
final class BalloonEvent: DesktopEvent {
    static let pilotSpeciesId = 52

    private enum Phase {
        case arriving(since: TimeInterval)
        case lowering(since: TimeInterval)
        case lifting(since: TimeInterval)
        case dropping(since: TimeInterval, from: CGFloat)
        case escaping(since: TimeInterval)
        case done
    }

    private unowned let stage: RoamingOverlayController
    private let effects: OverlayEffects
    private let petId: UUID
    private let petHome: CGPoint
    private let pilotSprites: PokemonSpriteSet?
    private let ticket: RewardTicket
    private let root = CALayer()
    private let balloon: CALayer
    private let pilot: CALayer
    private let rope = CALayer()
    private let claw: CALayer
    private let clawSeconds: Double
    private let hover: CGPoint
    private let topY: CGFloat
    private var balloonAt: CGPoint
    private var clawY: CGFloat = 0
    private var phase: Phase
    private var wasStopped = false
    private var loweringSince: TimeInterval = 0
    private var isPetReleased = false

    static var balloonPixels: CGSize {
        CGSize(width: PixelArt.balloonSize.width * PixelArt.pixel, height: PixelArt.balloonSize.height * PixelArt.pixel)
    }

    /// Room needed above a Pokémon for the balloon to hover over it.
    static let clearance: CGFloat = 230

    init?(
        stage: RoamingOverlayController, effects: OverlayEffects, target: RoamingActor,
        pilotSprites: PokemonSpriteSet?, now: TimeInterval
    ) {
        guard let layer = stage.stageLayer, let pet = stage.reserveActor(target.petId) else { return nil }
        self.stage = stage
        self.effects = effects
        self.petId = pet.petId
        self.petHome = pet.position
        self.pilotSprites = pilotSprites
        self.ticket = RewardTicket(key: "balloon")
        self.clawSeconds = MiniGameConfig.balloonClawSeconds
            * MiniGameConfig.timeScale(GameStore.shared.state.settings.miniGames.difficulty)
        let size = Self.balloonPixels
        self.topY = stage.stageBounds.maxY + size.height / 2
        self.hover = CGPoint(x: pet.position.x, y: min(pet.position.y + Self.clearance, stage.stageBounds.maxY - 60))
        self.balloonAt = CGPoint(x: pet.position.x, y: topY)
        self.balloon = makePixelLayer(PixelArt.balloon, size: size)
        let pilotImage = pilotSprites?.clip(for: .idle)?.frame(direction: 0, index: 0)
        let k: CGFloat = 1.7
        self.pilot = makePixelLayer(pilotImage, size: CGSize(
            width: CGFloat(pilotImage?.width ?? 24) * k, height: CGFloat(pilotImage?.height ?? 24) * k
        ))
        self.claw = makePixelLayer(PixelArt.clawOpen, size: CGSize(
            width: PixelArt.clawSize.width * PixelArt.pixel, height: PixelArt.clawSize.height * PixelArt.pixel
        ))
        self.phase = .arriving(since: now)

        root.actions = OverlayPill.noActions
        root.zPosition = 20
        rope.backgroundColor = NSColor(red: 0.23, green: 0.15, blue: 0.09, alpha: 1).cgColor
        rope.actions = OverlayPill.noActions
        // The pilot stands behind the basket rim
        root.addSublayer(rope)
        root.addSublayer(claw)
        root.addSublayer(pilot)
        root.addSublayer(balloon)
        layer.addSublayer(root)
        pet.showBubble("?!", duration: 1.6, now: now)
        clawY = clawTop
        layout(now: now)
    }

    var clawPosition: CGPoint { CGPoint(x: balloonAt.x, y: clawY) }

    var target: CGPoint? { isClawActive ? clawPosition : nil }

    var isFinished: Bool {
        if case .done = phase { return true }
        return false
    }

    private var clawTop: CGFloat { balloonAt.y - Self.balloonPixels.height / 2 - 16 }
    private var clawBottom: CGFloat {
        petHome.y + (stage.actor(petId).map { stage.spriteSize(of: $0).height * 0.22 } ?? 24)
    }

    func step(now: TimeInterval, dt: TimeInterval, mouse: CGPoint) {
        let pet = stage.actor(petId)
        if pet == nil, !isFinished {
            // Sent back to the box in the middle of the event
            if case .escaping = phase {} else { startEscape(now: now) }
        }
        switch phase {
        case .arriving(let since):
            let t = (now - since) / MiniGameConfig.balloonArriveSeconds
            balloonAt.y = topY + (hover.y - topY) * easeOut(t)
            clawY = clawTop
            if t >= 1 {
                loweringSince = now
                phase = .lowering(since: now)
            }
        case .lowering(let since):
            let t = min((now - since) / clawSeconds, 1)
            clawY = clawTop + (clawBottom - clawTop) * CGFloat(t * t * 0.35 + t * 0.65)
            if t >= 1 {
                RewardManager.forfeit(ticket)
                claw.contents = PixelArt.clawClosed
                pet?.showBubble("!!", duration: 1.0, now: now)
                pet?.currentAction = .hop
                phase = .lifting(since: now)
            }
        case .lifting(let since):
            let t = (now - since) / 0.55
            let lift = 64 * easeOut(t)
            clawY = clawBottom + lift
            pet?.position = CGPoint(x: petHome.x + CGFloat(sin(now * 26)) * 4, y: petHome.y + lift)
            if t >= 1 {
                claw.contents = PixelArt.clawOpen
                pet?.showBubble(L("탈출!", "Free!"), duration: 1.3, now: now)
                phase = .dropping(since: now, from: lift)
            }
        case .dropping(let since, let from):
            let t = min((now - since) / 0.3, 1)
            pet?.position = CGPoint(x: petHome.x, y: petHome.y + from * CGFloat(1 - t * t))
            if t >= 1 { startEscape(now: now) }
        case .escaping(let since):
            let t = (now - since) / 0.9
            balloonAt.y = hover.y + (topY - hover.y) * CGFloat(t * t)
            balloonAt.x = hover.x + (wasStopped ? CGFloat(sin(now * 24)) * 7 : 0)
            clawY += (clawTop - clawY) * min(1, CGFloat(dt) * 12)
            if t >= 1 { phase = .done }
        case .done:
            return
        }
        layout(now: now)
    }

    private func layout(now: TimeInterval) {
        let size = Self.balloonPixels
        let sway = CGFloat(sin(now * 2.2)) * 3
        balloon.position = CGPoint(x: balloonAt.x + sway, y: balloonAt.y)
        pilot.position = CGPoint(x: balloonAt.x + sway, y: balloonAt.y - size.height / 2 + 40)
        claw.position = CGPoint(x: balloonAt.x, y: clawY)
        let ropeTop = balloonAt.y - size.height / 2 + 4
        let ropeBottom = clawY + claw.bounds.height / 2 - 3
        rope.bounds = CGRect(x: 0, y: 0, width: 3, height: max(0, ropeTop - ropeBottom))
        rope.position = CGPoint(x: balloonAt.x, y: (ropeTop + ropeBottom) / 2)
    }

    private var isClawActive: Bool {
        switch phase {
        case .arriving, .lowering: return true
        default: return false
        }
    }

    func wantsMouse(at point: CGPoint) -> Bool {
        isClawActive && claw.frame.insetBy(dx: -20, dy: -20).contains(point)
    }

    func mouseDown(at point: CGPoint, now: TimeInterval) -> CanvasMouseResult {
        guard wantsMouse(at: point) else { return .ignored }
        wasStopped = true
        let coins = MiniGameConfig.eventReward(
            MiniGameConfig.balloonReward, difficulty: GameStore.shared.state.settings.miniGames.difficulty
        )
        if let paid = RewardManager.pay(
            ticket, coins: coins, reactionSeconds: loweringSince > 0 ? now - loweringSince : 0
        ) {
            effects.reward(coins: paid, at: claw.position, now: now)
        }
        effects.sparkle(at: claw.position, now: now, count: 6)
        startEscape(now: now)
        return .consumed
    }

    private func startEscape(now: TimeInterval) {
        RewardManager.forfeit(ticket)
        phase = .escaping(since: now)
        releasePet(hop: true)
        if wasStopped { stage.actor(petId)?.showBubble("♥", duration: 1.4, now: now) }
    }

    private func releasePet(hop: Bool) {
        guard !isPetReleased else { return }
        isPetReleased = true
        stage.actor(petId)?.position = petHome
        stage.releaseActor(petId, hop: hop)
    }

    func tearDown() {
        phase = .done
        RewardManager.forfeit(ticket)
        releasePet(hop: false)
        root.removeFromSuperlayer()
        if let pilotSprites { EventSprites.unload([pilotSprites], stage: stage) }
    }
}
