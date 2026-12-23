import AppKit
import QuartzCore

/// A wild Pokémon that is not in the party shows up for a moment. No hint is given: spot it and click it.
@MainActor
final class VisitorEvent: DesktopEvent {
    private enum Phase {
        case entering(since: TimeInterval)
        /// `since` is nil until the first fully visible frame has reached the screen.
        case live(since: TimeInterval?)
        case caught(until: TimeInterval)
        case fleeing(since: TimeInterval)
        case done
    }

    private static let enterSeconds = 0.12
    private static let fleeSeconds = 0.45

    private unowned let stage: RoamingOverlayController
    private let effects: OverlayEffects
    private let actor: RoamingActor
    private let sprites: PokemonSpriteSet
    private let rule: MiniGameConfig.VisitorTierRule
    private let ticket: RewardTicket
    let limitSeconds: Double
    private var phase: Phase
    private var fleeVelocity = CGVector.zero

    init(
        stage: RoamingOverlayController, effects: OverlayEffects, species: PokemonSpecies, isShiny: Bool,
        sprites: PokemonSpriteSet, rule: MiniGameConfig.VisitorTierRule, position: CGPoint,
        cursorDistance: Double, now: TimeInterval
    ) {
        self.stage = stage
        self.effects = effects
        self.sprites = sprites
        self.rule = rule
        self.limitSeconds = MiniGameConfig.visitorSeconds(
            rule: rule, distance: cursorDistance, difficulty: GameStore.shared.state.settings.miniGames.difficulty
        )
        self.ticket = RewardTicket(key: "visitor.\(rule.tier.rawValue)")
        self.actor = stage.makeEventActor(species: species, isShiny: isShiny, sprites: sprites, at: position)
        self.phase = .entering(since: now)
        actor.rootLayer.opacity = 0
    }

    var position: CGPoint { actor.position }

    var target: CGPoint? { isCatchable ? position : nil }

    var isFinished: Bool {
        if case .done = phase { return true }
        return false
    }

    private var isCatchable: Bool {
        switch phase {
        case .entering, .live: return true
        default: return false
        }
    }

    func step(now: TimeInterval, dt: TimeInterval, mouse: CGPoint) {
        switch phase {
        case .entering(let since):
            let t = (now - since) / Self.enterSeconds
            let s = 0.6 + 0.4 * easeOut(t)
            actor.rootLayer.opacity = Float(easeOut(t))
            actor.rootLayer.transform = CATransform3DMakeScale(s, s, 1)
            if t >= 1 { phase = .live(since: nil) }
        case .live(let since):
            if let since {
                if now - since > limitSeconds + MiniGameConfig.clickGraceSeconds { flee(from: mouse, now: now) }
            } else {
                // The previous frame drew the finished sprite, so the time limit starts now.
                phase = .live(since: now)
            }
        case .caught(let until):
            actor.rootLayer.opacity = Float(min(1, max(0, (until - now) / 0.3)))
            if now >= until { phase = .done }
        case .fleeing(let since):
            let t = (now - since) / Self.fleeSeconds
            actor.position.x += fleeVelocity.dx * CGFloat(dt)
            actor.position.y += fleeVelocity.dy * CGFloat(dt)
            actor.rootLayer.opacity = Float(max(0, 1 - t))
            if t >= 1 { phase = .done }
        case .done:
            return
        }
        actor.bubbleLayer.isHidden = now >= actor.bubbleHideTime
        stage.renderActor(actor, now: now, dt: dt)
    }

    func wantsMouse(at point: CGPoint) -> Bool {
        isCatchable && stage.hitRect(of: actor, padding: CGFloat(MiniGameConfig.clickPadding)).contains(point)
    }

    func mouseDown(at point: CGPoint, now: TimeInterval) -> CanvasMouseResult {
        guard wantsMouse(at: point) else { return .ignored }
        var reaction = 0.0
        if case .live(let since) = phase, let since { reaction = now - since }
        phase = .caught(until: now + 1.2)
        actor.rootLayer.opacity = 1
        actor.rootLayer.transform = CATransform3DIdentity
        actor.currentAction = .hop
        actor.frameIndex = 0
        actor.showBubble(
            actor.isShiny ? "✨ \(actor.species.displayName)!" : "\(actor.species.displayName)!", duration: 1.2, now: now
        )
        let coins = MiniGameConfig.eventReward(
            MiniGameConfig.visitorBaseReward, multiplier: rule.rewardMultiplier,
            difficulty: GameStore.shared.state.settings.miniGames.difficulty
        )
        if let paid = RewardManager.pay(ticket, coins: coins, reactionSeconds: reaction) {
            let grand = rule.tier == .shiny || rule.tier == .legendary
            effects.reward(coins: paid, at: actor.position, now: now, grand: grand)
            if grand {
                let sp = actor.species
                let mark = actor.isShiny ? "✨ " : ""
                GameStore.shared.addDiary(
                    icon: rule.tier == .legendary ? "🌟" : "✨",
                    messageKo: "바탕화면에 나타난 \(mark)\(sp.nameKo)을(를) 발견했어요! (+🪙\(paid))",
                    messageEn: "Spotted a wild \(mark)\(sp.nameEn) on the desktop! (+🪙\(paid))"
                )
            }
        }
        return .consumed
    }

    private func flee(from mouse: CGPoint, now: TimeInterval) {
        RewardManager.forfeit(ticket)
        phase = .fleeing(since: now)
        let dx = actor.position.x - mouse.x
        let dy = actor.position.y - mouse.y
        let len = max(hypot(dx, dy), 1)
        fleeVelocity = CGVector(dx: dx / len * 300, dy: dy / len * 300)
        actor.direction = RoamingOverlayController.direction8(dx: fleeVelocity.dx, dy: fleeVelocity.dy)
        actor.currentAction = .walk
        effects.puff(at: CGPoint(x: actor.position.x, y: actor.position.y - 14), now: now, count: 3)
    }

    func tearDown() {
        phase = .done
        RewardManager.forfeit(ticket)
        actor.rootLayer.removeFromSuperlayer()
        EventSprites.unload([sprites], stage: stage)
    }
}
