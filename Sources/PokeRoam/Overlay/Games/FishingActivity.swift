import AppKit
import QuartzCore

/// A small pond in a corner of the desktop. Drop a party Pokémon on it to fish in the background; click when it bites.
@MainActor
final class FishingActivity: OverlaySession {
    private enum Phase {
        /// Pond is open but nobody is fishing.
        case empty
        case waiting(biteAt: TimeInterval)
        case biting(until: TimeInterval, ticket: RewardTicket)
        case showing(until: TimeInterval)
        case done
    }

    private unowned let stage: RoamingOverlayController
    private let effects: OverlayEffects
    let frame: CGRect
    private let root = CALayer()
    private let pond: CALayer
    private let bobber: CALayer
    private let rod = CAShapeLayer()
    private let line = CAShapeLayer()
    private let prize = makePixelLayer(nil, size: CGSize(width: 48, height: 48))
    private let hint = OverlayPill(fontSize: 11)
    private let closePill = OverlayPill(fontSize: 11)
    private(set) var fisherId: UUID?
    private var phase: Phase = .empty
    private var hintUntil: TimeInterval
    private var isBobberDown = false
    private var pondFrameIndex = 0
    private var isCaughtFromMenuBar = false
    /// Forces the next result (debug panel only).
    var forcedCatch: FishingCatch?

    init?(stage: RoamingOverlayController, effects: OverlayEffects, now: TimeInterval) {
        guard let layer = stage.stageLayer else { return nil }
        self.stage = stage
        self.effects = effects
        let size = PixelArt.pondSize
        self.frame = Self.pickCorner(stage: stage, size: size)
        self.pond = makePixelLayer(PixelArt.pond, size: size)
        self.bobber = makePixelLayer(PixelArt.bobber, size: CGSize(width: 12.5, height: 15))
        self.hintUntil = now + 9

        root.actions = OverlayPill.noActions
        root.zPosition = -1  // Pokémon walk in front of the pond
        pond.position = CGPoint(x: frame.midX, y: frame.midY)
        bobber.isHidden = true
        for shape in [rod, line] {
            shape.fillColor = nil
            shape.isHidden = true
            shape.actions = OverlayPill.noActions
            shape.allowsEdgeAntialiasing = false
        }
        rod.strokeColor = NSColor(red: 0.54, green: 0.35, blue: 0.17, alpha: 1).cgColor
        rod.lineWidth = 3
        line.strokeColor = NSColor.white.withAlphaComponent(0.85).cgColor
        line.lineWidth = 1
        prize.isHidden = true
        prize.zPosition = 30
        hint.text = L("포켓몬을 끌어다 놓으면 낚시를 시작해요", "Drop a Pokémon here to start fishing")
        hint.layer.position = CGPoint(x: min(max(frame.midX, 120), stage.stageBounds.maxX - 120), y: frame.maxY + 14)
        closePill.text = "✕"
        closePill.layer.position = CGPoint(x: frame.maxX - 8, y: frame.maxY - 6)
        closePill.layer.isHidden = true
        for l in [pond, line, rod, bobber, prize, hint.layer, closePill.layer] { root.addSublayer(l) }
        layer.addSublayer(root)
    }

    /// Bottom corner that is least hidden behind windows.
    private static func pickCorner(stage: RoamingOverlayController, size: CGSize) -> CGRect {
        let area = stage.gameArea()
        let cover = stage.desktopCover()
        let left = CGRect(x: area.minX + 90, y: area.minY + 26, width: size.width, height: size.height)
        let right = CGRect(x: area.maxX - size.width - 30, y: area.minY + 26, width: size.width, height: size.height)
        return !cover.isFree(right) && cover.isFree(left) ? left : right
    }

    var isFinished: Bool {
        if case .done = phase { return true }
        return false
    }

    var isBiting: Bool {
        if case .biting = phase { return true }
        return false
    }

    var isWaiting: Bool {
        if case .waiting = phase { return true }
        return false
    }

    /// A catch made from the menu bar is shown above app windows, which may cover the pond.
    var isShowingCatchAbove: Bool {
        if case .showing = phase { return isCaughtFromMenuBar }
        return false
    }

    /// The Pokémon sits on the wooden pier on the left shore and looks at the water.
    private var seat: CGPoint { CGPoint(x: frame.minX + 40, y: frame.midY + 4) }
    private var floatPoint: CGPoint { CGPoint(x: frame.midX + 28, y: frame.midY - 4) }

    // MARK: Fisher

    func accepts(_ point: CGPoint) -> Bool { frame.insetBy(dx: -30, dy: -26).contains(point) }

    func seatFisher(_ petId: UUID, now: TimeInterval) {
        if fisherId != petId { releaseFisher(hop: true) }
        guard let pet = stage.reserveActor(petId) else { return }
        fisherId = petId
        pet.position = seat
        pet.direction = 2
        pet.showBubble("♪", duration: 1.4, now: now)
        hintUntil = 0
        bobber.isHidden = false
        rod.isHidden = false
        line.isHidden = false
        placeBobber(down: false)
        wait(now: now)
    }

    /// Called when the user picks the Pokémon up or a game needs it. The pond stays open.
    func releaseFisher(hop: Bool) {
        guard let id = fisherId else { return }
        fisherId = nil
        if case .biting(_, let ticket) = phase { RewardManager.forfeit(ticket) }
        if case .done = phase {} else { phase = .empty }
        bobber.isHidden = true
        rod.isHidden = true
        line.isHidden = true
        prize.isHidden = true
        stage.releaseActor(id, hop: hop)
    }

    private func wait(now: TimeInterval) {
        phase = .waiting(biteAt: now + Double.random(in: MiniGameConfig.fishingBiteDelay))
    }

    /// Postpones bites while an active game or event needs the user's attention.
    func postpone(now: TimeInterval) {
        if case .waiting(let biteAt) = phase, biteAt < now + 5 {
            phase = .waiting(biteAt: now + Double.random(in: 5...15))
        }
    }

    func forceBite(now: TimeInterval, result: FishingCatch?) {
        guard fisherId != nil else { return }
        forcedCatch = result
        phase = .waiting(biteAt: now)
    }

    // MARK: Loop

    func step(now: TimeInterval, dt: TimeInterval, mouse: CGPoint) {
        hint.layer.isHidden = now >= hintUntil
        closePill.layer.isHidden = !frame.insetBy(dx: -10, dy: -14).contains(mouse)
        if PixelArt.pondFrames.count > 1 {
            let nextFrame = Int(now / 0.45) % PixelArt.pondFrames.count
            if nextFrame != pondFrameIndex {
                pondFrameIndex = nextFrame
                pond.contents = PixelArt.pondFrames[nextFrame]
            }
        }
        if let id = fisherId, stage.actor(id) == nil {
            // Sent back to the box while fishing
            fisherId = nil
            releaseGear()
        }
        // Waiting is only a time comparison; all drawing happens when something changes.
        switch phase {
        case .empty, .done:
            return
        case .waiting(let biteAt):
            guard now >= biteAt, let id = fisherId, let pet = stage.actor(id) else { return }
            let scale = MiniGameConfig.timeScale(GameStore.shared.state.settings.miniGames.difficulty)
            phase = .biting(until: now + MiniGameConfig.fishingBiteSeconds * scale, ticket: RewardTicket(key: "fishing.bite"))
            pet.showBubble("!", duration: MiniGameConfig.fishingBiteSeconds * scale, now: now)
            pet.currentAction = .hop
        case .biting(let until, let ticket):
            let down = Int(now * 5) % 2 == 0
            if down != isBobberDown { placeBobber(down: down) }
            if now >= until {
                RewardManager.forfeit(ticket)
                if let id = fisherId { stage.actor(id)?.currentAction = .idle }
                placeBobber(down: false)
                wait(now: now)
            }
        case .showing(let until):
            prize.position.y += CGFloat(dt) * 12
            if now >= until {
                prize.isHidden = true
                if let id = fisherId { stage.actor(id)?.currentAction = .idle }
                placeBobber(down: false)
                wait(now: now)
            }
        }
    }

    private func releaseGear() {
        for l in [bobber, rod, line, prize] as [CALayer] { l.isHidden = true }
        if case .biting(_, let ticket) = phase { RewardManager.forfeit(ticket) }
        if case .done = phase { return }
        phase = .empty
    }

    private func placeBobber(down: Bool) {
        isBobberDown = down
        let p = CGPoint(x: floatPoint.x, y: floatPoint.y - (down ? 6 : 0))
        bobber.position = p
        let hand = CGPoint(x: seat.x + 16, y: seat.y - 2)
        let tip = CGPoint(x: seat.x + 62, y: seat.y + 40)
        let rodPath = CGMutablePath()
        rodPath.move(to: hand)
        rodPath.addLine(to: tip)
        rod.path = rodPath
        let linePath = CGMutablePath()
        linePath.move(to: tip)
        linePath.addLine(to: CGPoint(x: p.x, y: p.y + 7))
        line.path = linePath
    }

    // MARK: Input

    func wantsMouse(at point: CGPoint) -> Bool {
        if closePill.contains(point) { return true }
        guard isBiting else { return false }
        if accepts(point) { return true }
        guard let id = fisherId, let pet = stage.actor(id) else { return false }
        return stage.hitRect(of: pet, padding: 10).contains(point)
    }

    func mouseDown(at point: CGPoint, now: TimeInterval) -> CanvasMouseResult {
        if closePill.contains(point) {
            phase = .done
            return .consumed
        }
        return wantsMouse(at: point) && reelIn(fromMenuBar: false, now: now) ? .consumed : .ignored
    }

    /// Returns false when nothing is biting.
    func reelIn(fromMenuBar: Bool, now: TimeInterval) -> Bool {
        guard case .biting(let until, let ticket) = phase else { return false }
        let reaction = MiniGameConfig.fishingBiteSeconds
            * MiniGameConfig.timeScale(GameStore.shared.state.settings.miniGames.difficulty) - (until - now)
        isCaughtFromMenuBar = fromMenuBar
        reelIn(ticket: ticket, reaction: max(0, reaction), now: now)
        return true
    }

    private func reelIn(ticket: RewardTicket, reaction: Double, now: TimeInterval) {
        let table = MiniGameConfig.fishingTable
        let rolled = MiniGameConfig.pick(table.map { ($0, $0.weight) }) ?? table[0]
        let rule = forcedCatch.flatMap { f in table.first { $0.result == f } } ?? rolled
        forcedCatch = nil
        guard let paid = RewardManager.pay(ticket, coins: Int(rule.coins), reactionSeconds: reaction) else { return }
        GameStore.shared.recordMiniGameShown("fishing.\(rule.result.rawValue)")
        phase = .showing(until: now + 2.2)
        let point = CGPoint(x: floatPoint.x, y: floatPoint.y + 34)
        if let id = fisherId { stage.actor(id)?.currentAction = .hop }
        effects.puff(at: floatPoint, now: now, count: 4)

        let grand = rule.result == .treasure || rule.result == .rareItem || rule.result == .bigFish
        var label: String
        switch rule.result {
        case .trash:
            label = L("낡은 장화...", "An old boot...")
            showPrize(PixelArt.boot, at: point)
        case .commonFish, .rareFish, .bigFish:
            let pool = rule.result == .commonFish ? MiniGameConfig.commonFishSpecies
                : (rule.result == .rareFish ? MiniGameConfig.rareFishSpecies : MiniGameConfig.bigFishSpecies)
            let id = pool.randomElement() ?? 129
            label = PokemonCatalog.shared.species(id: id)?.displayName ?? L("물고기", "Fish")
            showFish(id, at: point)
        case .treasure:
            label = L("보물상자!", "Treasure chest!")
            showPrize(PixelArt.chest, at: point)
        case .rareItem:
            let name = GameStore.shared.grantFishingItem()
            label = "\(name)!"
            showPrize(PixelArt.chest, at: point)
            effects.sparkle(at: point, now: now, count: 14)
        }
        if let id = fisherId { stage.actor(id)?.showBubble(label, duration: 2.2, now: now) }
        effects.reward(coins: paid, at: point, now: now, grand: grand)
        if rule.result == .treasure || rule.result == .rareItem {
            let what = rule.result == .treasure ? ("보물상자", "a treasure chest") : (label, label)
            GameStore.shared.addDiary(
                icon: "🎣",
                messageKo: "연못에서 \(what.0)을(를) 낚았어요!\(paid > 0 ? " (+🪙\(paid))" : "")",
                messageEn: "Fished up \(what.1) from the pond!\(paid > 0 ? " (+🪙\(paid))" : "")"
            )
        }
    }

    private func showPrize(_ image: CGImage?, at point: CGPoint, scale: CGFloat = PixelArt.pixel) {
        prize.contents = image
        // Boot and chest are drawn at the pond's pixel size, fish at the usual sprite size
        let size = CGSize(width: image?.width ?? 16, height: image?.height ?? 16)
        prize.bounds = CGRect(x: 0, y: 0, width: size.width * scale, height: size.height * scale)
        prize.position = CGPoint(x: point.x, y: point.y + prize.bounds.height / 2 - 24)
        prize.isHidden = false
    }

    private func showFish(_ speciesId: Int, at point: CGPoint) {
        Task { [weak self] in
            guard let (_, sprites) = await EventSprites.load(speciesId), let self else { return }
            if case .showing = self.phase {
                self.showPrize(sprites.clip(for: .idle)?.frame(direction: 1, index: 0)?.trimmed(), at: point, scale: 2.2)
            }
            EventSprites.unload([sprites], stage: self.stage)
        }
    }

    func tearDown() {
        phase = .done
        releaseFisher(hop: true)
        root.removeFromSuperlayer()
    }
}
