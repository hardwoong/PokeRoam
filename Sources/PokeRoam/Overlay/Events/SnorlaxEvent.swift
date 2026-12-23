import AppKit
import QuartzCore

/// A huge sleeping Snorlax blocks the desktop. A few relaxed clicks within five seconds wake it up.
@MainActor
final class SnorlaxEvent: DesktopEvent {
    static let speciesId = 143

    private enum Phase {
        case entering(since: TimeInterval)
        case asleep(until: TimeInterval)
        case awake(until: TimeInterval)
        case leaving(since: TimeInterval)
        case done
    }

    private unowned let stage: RoamingOverlayController
    private let effects: OverlayEffects
    private let actor: RoamingActor
    private let sprites: PokemonSpriteSet
    private let ticket: RewardTicket
    private let gaugeBack = CALayer()
    private let gaugeFill = CALayer()
    private let gainPerClick: Double
    private var gauge: Double = 0
    private var shakeUntil: TimeInterval = 0
    private var nextSnoreAt: TimeInterval = 0
    private var visibleSince: TimeInterval = 0
    private var phase: Phase

    init(
        stage: RoamingOverlayController, effects: OverlayEffects, species: PokemonSpecies,
        sprites: PokemonSpriteSet, position: CGPoint, now: TimeInterval
    ) {
        self.stage = stage
        self.effects = effects
        self.sprites = sprites
        self.ticket = RewardTicket(key: "snorlax")
        self.actor = stage.makeEventActor(species: species, isShiny: sprites.isShiny, sprites: sprites, at: position)
        actor.sizeBoost = CGFloat(MiniGameConfig.snorlaxSizeBoost)
        actor.currentAction = .sleep
        actor.rootLayer.opacity = 0
        self.phase = .entering(since: now)

        // Close party members make it a little easier
        let party = GameStore.shared.roamingPokemon
        let bond = party.isEmpty ? 0 : party.map(\.friendship).reduce(0, +) / Double(party.count) / 100
        self.gainPerClick = (1 + MiniGameConfig.snorlaxFriendshipBonus * bond) / MiniGameConfig.snorlaxClicks

        gaugeBack.backgroundColor = NSColor.black.withAlphaComponent(0.58).cgColor
        gaugeBack.cornerRadius = 4
        gaugeBack.bounds = CGRect(x: 0, y: 0, width: 84, height: 9)
        gaugeBack.isHidden = true
        gaugeBack.actions = OverlayPill.noActions
        gaugeFill.backgroundColor = NSColor.systemOrange.cgColor
        gaugeFill.cornerRadius = 2.5
        gaugeFill.anchorPoint = CGPoint(x: 0, y: 0.5)
        gaugeFill.position = CGPoint(x: 2, y: 4.5)
        gaugeFill.actions = OverlayPill.noActions
        gaugeBack.addSublayer(gaugeFill)
        actor.rootLayer.addSublayer(gaugeBack)
    }

    var position: CGPoint { actor.position }

    var target: CGPoint? { isAsleep ? position : nil }

    var isFinished: Bool {
        if case .done = phase { return true }
        return false
    }

    private var isAsleep: Bool {
        switch phase {
        case .entering, .asleep: return true
        default: return false
        }
    }

    func step(now: TimeInterval, dt: TimeInterval, mouse: CGPoint) {
        switch phase {
        case .entering(let since):
            let t = (now - since) / 0.3
            actor.rootLayer.opacity = Float(easeOut(t))
            if t >= 1 {
                visibleSince = now
                let scale = MiniGameConfig.timeScale(GameStore.shared.state.settings.miniGames.difficulty)
                phase = .asleep(until: now + MiniGameConfig.snorlaxSeconds * scale)
            }
        case .asleep(let until):
            if now >= nextSnoreAt {
                nextSnoreAt = now + 0.9
                actor.showBubble(gauge < 0.35 ? "zZz" : (gauge < 0.7 ? "zZ" : "z..?"), duration: 1.0, now: now)
            }
            if now >= until {
                RewardManager.forfeit(ticket)
                gaugeBack.isHidden = true
                phase = .leaving(since: now)
            }
        case .awake(let until):
            if now >= until { phase = .leaving(since: now) }
        case .leaving(let since):
            let t = (now - since) / 0.5
            actor.rootLayer.opacity = Float(max(0, 1 - t))
            if t >= 1 { phase = .done }
        case .done:
            return
        }

        let wobble = now < shakeUntil ? sin(now * 55) * 0.07 * (shakeUntil - now) / 0.22 : 0
        actor.rootLayer.transform = CATransform3DMakeRotation(CGFloat(wobble), 0, 0, 1)
        actor.bubbleLayer.isHidden = now >= actor.bubbleHideTime
        gaugeBack.position = CGPoint(x: 0, y: -stage.spriteSize(of: actor).height * 0.42 - 6)
        gaugeFill.bounds = CGRect(x: 0, y: 0, width: 80 * min(gauge, 1), height: 5)
        stage.renderActor(actor, now: now, dt: dt)
    }

    func wantsMouse(at point: CGPoint) -> Bool {
        isAsleep && stage.hitRect(of: actor, padding: 4).contains(point)
    }

    func mouseDown(at point: CGPoint, now: TimeInterval) -> CanvasMouseResult {
        guard wantsMouse(at: point) else { return .ignored }
        gauge += gainPerClick
        shakeUntil = now + 0.22
        gaugeBack.isHidden = false
        effects.puff(at: CGPoint(x: point.x, y: point.y), now: now, count: 2)
        OverlaySound.play(.hit)
        if gauge >= 0.999 { wakeUp(now: now) }
        return .consumed
    }

    private func wakeUp(now: TimeInterval) {
        phase = .awake(until: now + 1.5)
        gaugeBack.isHidden = true
        actor.currentAction = .hop
        actor.frameIndex = 0
        actor.showBubble(L("하아암~", "Yaaawn~"), duration: 1.5, now: now)
        let coins = MiniGameConfig.eventReward(
            MiniGameConfig.snorlaxReward, difficulty: GameStore.shared.state.settings.miniGames.difficulty
        )
        if let paid = RewardManager.pay(ticket, coins: coins, reactionSeconds: max(0, now - visibleSince)) {
            effects.reward(coins: paid, at: actor.position, now: now)
        }
    }

    func tearDown() {
        phase = .done
        RewardManager.forfeit(ticket)
        actor.rootLayer.removeFromSuperlayer()
        EventSprites.unload([sprites], stage: stage)
    }
}
