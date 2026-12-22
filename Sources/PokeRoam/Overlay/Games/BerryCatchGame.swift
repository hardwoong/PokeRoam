import AppKit
import QuartzCore

/// Berries fall from the top of the arena; drag your Pokémon left and right to eat them.
@MainActor
final class BerryCatchGame: OverlaySession {
    struct Art {
        let normal: [CGImage]
        let golden: CGImage?
        let rotten: CGImage?

        static func load() async -> Art {
            func item(_ slug: String) async -> CGImage? {
                await SpriteManager.shared.evoItemImage(slug: slug)?
                    .cgImage(forProposedRect: nil, context: nil, hints: nil)
            }
            var normal: [CGImage] = []
            for slug in ["oran-berry", "cheri-berry", "pecha-berry", "sitrus-berry"] {
                if let image = await item(slug) { normal.append(image) }
            }
            if normal.isEmpty {
                normal = [
                    PixelArt.berry(0x4A95D6FF, shade: 0x2E6FB0FF), PixelArt.berry(0xE0483CFF, shade: 0xA82E28FF),
                ].compactMap { $0 }
            }
            let gold = await item("golden-razz-berry") ?? PixelArt.berry(0xFFD84AFF, shade: 0xD89A20FF)
            let rotten = PixelArt.berry(0x6A5A3AFF, shade: 0x3E3424FF)
            return Art(normal: normal, golden: gold, rotten: rotten)
        }
    }

    enum BerryKind {
        case normal
        case golden
        case rotten
    }

    /// Score rules without any UI, so the balance can be tested headlessly.
    struct Score {
        private(set) var points = 0
        private(set) var combo = 0
        private(set) var bestCombo = 0

        var multiplier: Double {
            min(1 + Double(combo / MiniGameConfig.berryComboStep) * MiniGameConfig.berryComboBonus,
                MiniGameConfig.berryComboMaxMultiplier)
        }

        var coins: Int {
            min(MiniGameConfig.berryMaxCoins, Int(Double(points) / MiniGameConfig.berryScorePerCoin))
        }

        /// Returns the points gained.
        mutating func eat(_ kind: BerryKind) -> Int {
            guard kind != .rotten else {
                combo = 0
                return 0
            }
            combo += 1
            bestCombo = max(bestCombo, combo)
            let base = MiniGameConfig.berryBaseScore * (kind == .golden ? MiniGameConfig.berryGoldenMultiplier : 1)
            let gained = Int((Double(base) * multiplier).rounded())
            points += gained
            return gained
        }

        mutating func miss() { combo = 0 }
    }

    private struct Berry {
        let kind: BerryKind
        let layer: CALayer
        var position: CGPoint
        let speed: CGFloat
        let spin: CGFloat
    }

    private enum Phase {
        case countdown(until: TimeInterval)
        case playing(since: TimeInterval)
        case result(closeAt: TimeInterval)
        case done
    }

    private unowned let stage: RoamingOverlayController
    private let effects: OverlayEffects
    private let petId: UUID
    private let petHome: CGPoint
    private let art: Art
    let arena: CGRect
    private let panel = CALayer()
    private let hud: GameHUD
    private var ticket: RewardTicket
    private var phase: Phase
    private(set) var score = Score()
    private var berries: [Berry] = []
    private var nextSpawnAt: TimeInterval = 0
    private var grabbed = false
    private var targetX: CGFloat
    private var chewUntil: TimeInterval = 0
    private var travel = 0.0
    private var stunUntil: TimeInterval = 0

    init?(stage: RoamingOverlayController, effects: OverlayEffects, petId: UUID, art: Art, now: TimeInterval) {
        guard let layer = stage.stageLayer, let home = stage.actor(petId)?.position,
              let pet = stage.reserveActor(petId) else { return nil }
        self.stage = stage
        self.effects = effects
        self.petId = petId
        self.petHome = home
        self.art = art
        let area = stage.gameArea()
        let width = min(CGFloat(MiniGameConfig.berryArenaWidth), area.width - 40)
        let height = min(430, area.height * 0.62)
        self.arena = CGRect(x: area.midX - width / 2, y: area.minY + 14, width: width, height: height)
        self.targetX = arena.midX

        panel.frame = arena
        panel.bounds.origin = arena.origin  // children use canvas coordinates
        panel.backgroundColor = NSColor.black.withAlphaComponent(0.42).cgColor
        panel.cornerRadius = 10
        panel.masksToBounds = true
        panel.zPosition = 10  // roaming Pokémon stay behind the game
        panel.actions = OverlayPill.noActions
        layer.addSublayer(panel)

        self.hud = GameHUD(root: panel)
        self.ticket = RewardTicket(key: "berry")
        self.phase = .countdown(until: now + MiniGameConfig.countdownSeconds)
        hud.placeClose(at: CGPoint(x: arena.maxX - 20, y: arena.maxY - 18))

        // The Pokémon plays inside the panel, above its background
        pet.rootLayer.removeFromSuperlayer()
        panel.addSublayer(pet.rootLayer)
        pet.position = CGPoint(x: arena.midX, y: petY(pet))
    }

    var isFinished: Bool {
        if case .done = phase { return true }
        return false
    }

    var isPlaying: Bool {
        if case .playing = phase { return true }
        return false
    }

    /// Big Pokémon stand higher, so their feet stay on the floor of the arena.
    private func petY(_ pet: RoamingActor) -> CGFloat { arena.minY + max(44, stage.spriteSize(of: pet).height * 0.33 + 4) }
    private var center: CGPoint { CGPoint(x: arena.midX, y: arena.midY + 34) }

    /// Falling berries for the headless test player.
    var visibleBerries: [(kind: BerryKind, position: CGPoint)] { berries.map { ($0.kind, $0.position) } }

    func step(now: TimeInterval, dt: TimeInterval, mouse: CGPoint) {
        guard let pet = stage.actor(petId) else {
            phase = .done
            return
        }
        switch phase {
        case .countdown(let until):
            hud.setBanner(GameHUD.countdownText(remaining: until - now), at: center)
            hud.setStatus(L("포켓몬을 끌어서 열매를 받아요 (ESC 종료)", "Drag your Pokémon to catch berries (ESC to quit)"),
                          at: CGPoint(x: arena.midX, y: arena.maxY - 18))
            if now >= until {
                hud.setBanner(nil, at: center)
                phase = .playing(since: now)
                nextSpawnAt = now
            }
        case .playing(let since):
            let t = (now - since) / MiniGameConfig.berrySeconds
            if t >= 1 {
                finishRound(now: now, pet: pet)
            } else {
                spawnIfNeeded(progress: t, now: now)
                moveBerries(dt: dt, now: now, pet: pet)
                let remaining = Int((MiniGameConfig.berrySeconds * (1 - t)).rounded(.up))
                let combo = score.combo >= 2 ? L("  콤보 \(score.combo)", "  Combo \(score.combo)") : ""
                hud.setStatus(L("\(remaining)초  \(score.points)점\(combo)", "\(remaining)s  \(score.points) pts\(combo)"),
                              at: CGPoint(x: arena.midX, y: arena.maxY - 18))
            }
        case .result(let closeAt):
            if now >= closeAt { phase = .done }
        case .done:
            return
        }
        movePet(pet, now: now, dt: dt)
    }

    private func movePet(_ pet: RoamingActor, now: TimeInterval, dt: TimeInterval) {
        let half = stage.spriteSize(of: pet).width * 0.3
        let goal = min(max(targetX, arena.minX + half), arena.maxX - half)
        let dx = goal - pet.position.x
        let movement = dx * min(1, CGFloat(dt) * 22)
        if isPlaying && grabbed { travel += abs(movement) }
        pet.position = CGPoint(x: pet.position.x + movement, y: petY(pet))
        if now < stunUntil {
            pet.currentAction = .idle
            pet.direction = 0
        } else if abs(dx) > 5 {
            pet.currentAction = .walk
            pet.direction = dx > 0 ? 2 : 6
        } else {
            pet.currentAction = now < chewUntil ? .hop : .idle
            pet.direction = 0
        }
        // Chewing squash
        let chew = max(0, chewUntil - now) / 0.18
        pet.rootLayer.transform = CATransform3DMakeScale(1 + 0.16 * CGFloat(chew), 1 - 0.13 * CGFloat(chew), 1)
        pet.rootLayer.opacity = now < stunUntil && Int(now * 14) % 2 == 0 ? 0.55 : 1
    }

    private func spawnIfNeeded(progress t: Double, now: TimeInterval) {
        guard now >= nextSpawnAt else { return }
        let gap = MiniGameConfig.berrySpawnInterval
        nextSpawnAt = now + (gap.upperBound + (gap.lowerBound - gap.upperBound) * t) * Double.random(in: 0.85...1.15)
        let roll = Double.random(in: 0..<1)
        let kind: BerryKind = roll < MiniGameConfig.berryGoldenChance ? .golden
            : (roll < MiniGameConfig.berryGoldenChance + MiniGameConfig.berryRottenChance ? .rotten : .normal)
        let image = kind == .golden ? art.golden : (kind == .rotten ? art.rotten : art.normal.randomElement())
        let layer = makePixelLayer(image, size: CGSize(width: 32, height: 32))
        let speed = MiniGameConfig.berryFallSpeed + (MiniGameConfig.berryFallSpeedEnd - MiniGameConfig.berryFallSpeed) * t
        let berry = Berry(
            kind: kind, layer: layer,
            position: CGPoint(x: .random(in: (arena.minX + 30)...(arena.maxX - 30)), y: arena.maxY + 16),
            speed: CGFloat(speed * Double.random(in: 0.9...1.1)), spin: .random(in: -2...2)
        )
        layer.position = berry.position
        panel.addSublayer(layer)
        berries.append(berry)
    }

    private func moveBerries(dt: TimeInterval, now: TimeInterval, pet: RoamingActor) {
        var alive: [Berry] = []
        let mouth = CGPoint(x: pet.position.x, y: pet.position.y + 12)
        for var berry in berries {
            let previousY = berry.position.y
            berry.position.y -= berry.speed * CGFloat(dt)
            let reach = CGFloat(MiniGameConfig.berryCatchRadius) - 8 * min(1, max(0, (berry.speed - 230) / 290))
            let crossesMouth = previousY >= mouth.y - 12 && berry.position.y <= mouth.y + 18
            if now >= stunUntil, crossesMouth, abs(berry.position.x - mouth.x) < reach {
                berry.layer.removeFromSuperlayer()
                eat(berry.kind, at: mouth, now: now, pet: pet)
            } else if berry.position.y < arena.minY - 12 {
                berry.layer.removeFromSuperlayer()
                if berry.kind != .rotten { score.miss() }
            } else {
                berry.layer.position = berry.position
                berry.layer.transform = CATransform3DMakeRotation(berry.spin * CGFloat(now), 0, 0, 1)
                alive.append(berry)
            }
        }
        berries = alive
    }

    private func eat(_ kind: BerryKind, at point: CGPoint, now: TimeInterval, pet: RoamingActor) {
        let gained = score.eat(kind)
        let above = CGPoint(x: point.x, y: point.y + 36)
        if kind == .rotten {
            stunUntil = now + 0.35
            pet.showBubble(L("퉤!", "Bleh!"), duration: 0.7, now: now)
            effects.crumbs(at: point, tint: NSColor(red: 0.42, green: 0.35, blue: 0.22, alpha: 1), now: now)
            OverlaySound.play(.miss)
            return
        }
        chewUntil = now + 0.18
        effects.floatText("+\(gained)", at: above, now: now, color: kind == .golden ? .systemYellow : .white,
                          big: kind == .golden)
        effects.crumbs(at: point, tint: kind == .golden ? .systemYellow : .systemPink, now: now)
        if kind == .golden { effects.sparkle(at: point, now: now, count: 7) }
        OverlaySound.play(kind == .golden ? .jackpot : .hit)
    }

    private func finishRound(now: TimeInterval, pet: RoamingActor) {
        clearBerries()
        grabbed = false
        targetX = arena.midX
        hud.setStatus(nil, at: center)
        hud.setBanner(L("\(score.points)점", "\(score.points) pts"), at: center, color: .systemYellow)
        let coins = travel >= 80 && score.points > 0 ? max(1, score.coins) : 0
        var paid = 0
        if coins > 0 {
            paid = RewardManager.pay(ticket, coins: coins, isActiveGame: true, score: score.points) ?? 0
            effects.reward(coins: paid, at: CGPoint(x: pet.position.x, y: pet.position.y + 24), now: now)
        } else {
            RewardManager.forfeit(ticket)
        }
        hud.showResult(detail: L("최고 콤보 \(score.bestCombo), 보상 +\(paid)코인", "Best combo \(score.bestCombo), +\(paid) coins"),
                       below: center)
        phase = .result(closeAt: now + 15)
    }

    private func restart(now: TimeInterval) {
        clearBerries()
        hud.hideResult()
        travel = 0
        stunUntil = 0
        chewUntil = 0
        score = Score()
        ticket = RewardTicket(key: "berry")
        targetX = arena.midX
        phase = .countdown(until: now + MiniGameConfig.countdownSeconds)
    }

    private func clearBerries() {
        berries.forEach { $0.layer.removeFromSuperlayer() }
        berries.removeAll()
    }

    // MARK: Input

    func wantsMouse(at point: CGPoint) -> Bool { grabbed || arena.contains(point) }

    func mouseDown(at point: CGPoint, now: TimeInterval) -> CanvasMouseResult {
        guard arena.contains(point) else { return .ignored }
        stage.refocusGame()
        if hud.hitsQuit(point) {
            phase = .done
            return .consumed
        }
        if case .result = phase {
            if hud.hitsAgain(point) { restart(now: now) }
            return .consumed
        }
        // Grab the Pokémon itself or anywhere on its lane
        guard point.y < arena.minY + 130 else { return .consumed }
        grabbed = true
        targetX = point.x
        return .drag
    }

    func mouseDragged(to point: CGPoint) {
        if grabbed { targetX = point.x }
    }

    func mouseUp(at point: CGPoint) { grabbed = false }

    func keyDown(_ keyCode: UInt16, now: TimeInterval) -> Bool {
        if keyCode == 53 { phase = .done }
        return true
    }

    func tearDown() {
        phase = .done
        RewardManager.forfeit(ticket)
        clearBerries()
        if let pet = stage.actor(petId), pet.isScripted {
            pet.rootLayer.removeFromSuperlayer()
            stage.stageLayer?.addSublayer(pet.rootLayer)
            pet.position = petHome
            stage.releaseActor(petId, hop: true)
        }
        panel.removeFromSuperlayer()
    }
}
