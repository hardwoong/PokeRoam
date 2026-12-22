import AppKit
import QuartzCore

/// One click per jump. The hurdle crossing, not the click itself, awards a speed burst.
struct RaceSimulation {
    struct Runner {
        let speed: Double
        var distance = 0.0
        var jumpStart = -10.0
        var nextHurdle = 0
        var stumbleUntil = 0.0
        var boostUntil = 0.0
        var streak = 0
        var finishTime: Double?

        func height(_ t: Double) -> Double {
            let p = (t - jumpStart) / MiniGameConfig.raceJumpSeconds
            return (0...1).contains(p) ? sin(p * .pi) : 0
        }
    }

    private(set) var runners: [Runner]
    private(set) var time = 0.0
    private(set) var actions = 0
    private let skill: Double
    private var attempted = -1
    let hurdles = (0..<5).map { 300.0 + Double($0) * 300 + Double.random(in: -46...46) }

    init(playerBonus: Double, difficulty: MiniGameDifficulty) {
        let ai = MiniGameConfig.raceAISkill(difficulty)
        skill = ai.jump
        runners = [Runner(speed: MiniGameConfig.raceBaseSpeed * (1 + playerBonus)),
                   Runner(speed: MiniGameConfig.raceBaseSpeed * Double.random(in: ai.speed))]
    }

    var player: Runner { runners[0] }
    var playerRank: Int {
        let rival = runners[1]
        if let finish = rival.finishTime { return finish < (player.finishTime ?? .infinity) ? 2 : 1 }
        return rival.distance > player.distance ? 2 : 1
    }

    @discardableResult
    mutating func jump() -> Bool {
        guard player.finishTime == nil, time >= player.stumbleUntil,
              time >= player.jumpStart + MiniGameConfig.raceJumpSeconds + MiniGameConfig.raceJumpRecovery else { return false }
        actions += 1
        runners[0].jumpStart = time
        return true
    }

    mutating func step(dt: Double) {
        time += dt
        for i in runners.indices where runners[i].finishTime == nil {
            var r = runners[i]
            let next = r.nextHurdle < hurdles.count ? hurdles[r.nextHurdle] : Double.infinity
            if i == 1, attempted != r.nextHurdle, next - r.distance < 49 {
                attempted = r.nextHurdle
                if Double.random(in: 0..<1) < skill { r.jumpStart = time - Double.random(in: -0.06...0.05) }
            }
            let boost = 1.24 + 0.06 * Double(min(3, r.streak))
            let scale = time < r.stumbleUntil ? MiniGameConfig.raceStumbleSpeed : time < r.boostUntil ? boost : 1
            r.distance += dt * r.speed * scale
            if r.distance >= next {
                r.nextHurdle += 1
                let height = r.height(time)
                if height < 0.32 { r.stumbleUntil = time + MiniGameConfig.raceStumbleSeconds }
                if height >= 0.85 && i == 0 {
                    r.streak += 1
                    r.boostUntil = time + 0.6
                } else { r.streak = 0 }
            }
            if r.distance >= MiniGameConfig.raceDistance { r.finishTime = time }
            runners[i] = r
        }
    }
}

@MainActor
private final class RaceInputPanel: NSPanel {
    override var canBecomeKey: Bool { true }
    override var canBecomeMain: Bool { false }
}

@MainActor
private final class RunnerHitView: NSView {
    var handleKey: ((UInt16) -> Bool)?
    override var acceptsFirstResponder: Bool { true }

    override func keyDown(with event: NSEvent) {
        if event.modifierFlags.intersection([.command, .control, .option]).isEmpty,
           event.keyCode == 49 || event.keyCode == 53 {
            if !event.isARepeat { _ = handleKey?(event.keyCode) }
            return
        }
        super.keyDown(with: event)
    }

    var click: ((Bool) -> Void)?
    override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }
    override func mouseDown(with event: NSEvent) { click?(false) }
    override func rightMouseDown(with event: NSEvent) { click?(true) }
}

/// The artwork is entirely click-through. Only the runner panel takes focus during a race.
@MainActor
final class RaceGame: OverlaySession {
    private unowned let stage: RoamingOverlayController
    private let pet: RoamingActor
    private let art: [PokemonSpriteSet]
    private let ticket: RewardTicket
    private let start: TimeInterval
    private let strip = CALayer()
    private let marker = CAShapeLayer()
    private let pill = OverlayPill(fontSize: 11)
    private var panels: [NSPanel] = []
    private var frames: [ObjectIdentifier: CGImage] = [:]
    private var icons: [CALayer] = []
    private var obstacles: [CALayer] = []
    private var closeAt: TimeInterval?
    private(set) var simulation: RaceSimulation
    private(set) var isFinished = false
    private(set) var isRunning = false
    private(set) var runnerX: CGFloat = 32
    let track: CGRect

    init?(stage: RoamingOverlayController, petId: UUID, now: TimeInterval) {
        guard let actor = stage.actor(petId), let image = actor.spriteSet,
              let layer = stage.stageLayer, let pet = stage.reserveActor(petId) else { return nil }
        self.stage = stage
        self.pet = pet
        let rival = stage.availablePartyActors.shuffled().compactMap(\.spriteSet).first ?? image
        art = [image, rival]
        start = now + 1.35
        ticket = RewardTicket(key: "race")
        let owned = GameStore.shared.roamingPokemon.first { $0.id == petId }
        let bonus = MiniGameConfig.raceFriendshipBonus * (owned?.friendship ?? 0) / 100
            + MiniGameConfig.raceLevelBonus * Double(owned?.level ?? 1) / 100
        simulation = RaceSimulation(playerBonus: bonus, difficulty: GameStore.shared.state.settings.miniGames.difficulty)
        var area = NSScreen.screens.first { $0.frame.contains(NSEvent.mouseLocation) }?.visibleFrame ?? stage.gameArea()
        #if DEBUG
        if stage.isHeadless { area = stage.stageBounds }
        #endif
        track = CGRect(x: area.minX, y: area.maxY - 48, width: area.width, height: 48)
        pet.rootLayer.isHidden = true
        strip.frame = CGRect(origin: .zero, size: track.size)
        strip.masksToBounds = true
        strip.actions = OverlayPill.noActions
        #if DEBUG
        if stage.isHeadless {
            strip.frame = track
            layer.addSublayer(strip)
        } else { installPanels() }
        #else
        installPanels()
        #endif
        for h in simulation.hurdles {
            let pole = makePixelLayer(PixelArt.hurdle, size: CGSize(width: 12, height: 12))
            pole.position = CGPoint(x: x(h), y: 8)
            shade(pole)
            obstacles.append(pole)
            strip.addSublayer(pole)
        }
        let flag = makePixelLayer(PixelArt.finishLine(height: 12), size: CGSize(width: 10, height: 24))
        flag.position = CGPoint(x: x(MiniGameConfig.raceDistance), y: 14)
        shade(flag)
        strip.addSublayer(flag)
        icons = [24, 20].map { makePixelLayer(nil, size: CGSize(width: $0, height: $0)) }
        for icon in icons.reversed() { shade(icon); strip.addSublayer(icon) }
        icons[1].opacity = 0.78
        let triangle = CGMutablePath()
        triangle.move(to: CGPoint(x: -4, y: 5))
        triangle.addLine(to: CGPoint(x: 4, y: 5))
        triangle.addLine(to: .zero)
        triangle.closeSubpath()
        marker.path = triangle
        marker.strokeColor = NSColor.black.withAlphaComponent(0.8).cgColor
        marker.lineWidth = 1
        marker.actions = OverlayPill.noActions
        strip.addSublayer(marker)
        strip.addSublayer(pill.layer)
        draw(now)
    }

    private func installPanels() {
        for input in [false, true] {
            let target = CGRect(x: track.minX, y: track.minY, width: 56, height: 46)
            let window: NSPanel = input
                ? RaceInputPanel(contentRect: target, styleMask: [.borderless], backing: .buffered, defer: false)
                : NSPanel(contentRect: track, styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
            window.isOpaque = false
            window.backgroundColor = input ? NSColor.black.withAlphaComponent(0.01) : .clear
            window.hasShadow = false
            window.hidesOnDeactivate = false
            window.level = .floating
            window.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .ignoresCycle, .stationary]
            window.ignoresMouseEvents = !input
            if input {
                let view = RunnerHitView(frame: CGRect(origin: .zero, size: window.frame.size))
                view.click = { [weak self] quit in self?.press(quit: quit) }
                view.handleKey = { [weak self] code in
                    guard let self else { return false }
                    return self.keyDown(code, now: self.stage.clock())
                }
                window.contentView = view
                window.initialFirstResponder = view
            } else {
                window.contentView?.wantsLayer = true
                window.contentView?.layer?.addSublayer(strip)
            }
            panels.append(window)
            if input {
                window.makeKeyAndOrderFront(nil)
                window.makeFirstResponder(window.contentView)
            } else {
                window.orderFrontRegardless()
            }
        }
    }

    private func shade(_ layer: CALayer) {
        layer.shadowOpacity = 0.65
        layer.shadowOffset = CGSize(width: 0, height: -1)
        layer.shadowRadius = 1
    }

    private func x(_ distance: Double) -> CGFloat {
        32 + (track.width - 64) * min(1, distance / MiniGameConfig.raceDistance)
    }

    func keyDown(_ keyCode: UInt16, now: TimeInterval) -> Bool {
        guard !isFinished, closeAt == nil, keyCode == 49 || keyCode == 53 else { return false }
        press(quit: keyCode == 53)
        return true
    }

    // Stop accepting keys immediately on finish, without waiting for the result to fade.
    private func releaseInput() {
        guard let panel = panels.last, panel.isVisible else { return }
        if panel.isKeyWindow { MiniGameManager.shared.restorePreviousApp?() }
        panel.orderOut(nil)
    }

    func press(quit: Bool) {
        guard !isFinished else { return }
        if quit { isFinished = true }
        else if isRunning { simulation.jump() }
    }

    func step(now: TimeInterval, dt: TimeInterval, mouse: CGPoint) {
        guard !isFinished, stage.actor(pet.petId) === pet else { isFinished = true; return }
        if let closeAt {
            if now >= closeAt { isFinished = true }
            return
        }
        if now >= start {
            isRunning = true
            simulation.step(dt: dt)
            if simulation.player.finishTime != nil || simulation.time >= MiniGameConfig.raceTimeout {
                isRunning = false
                closeAt = now + 1.45
                let rank = simulation.playerRank
                var paid = 0
                if simulation.actions >= 2 && simulation.player.finishTime != nil {
                    paid = RewardManager.pay(ticket, coins: MiniGameConfig.raceRewards[rank-1],
                                             isActiveGame: true, score: 5-rank) ?? 0
                }
                pill.text = L("\(rank)등  +\(paid)", "#\(rank)  +\(paid)")
                releaseInput()
            }
        }
        draw(now)
    }

    private func draw(_ now: TimeInterval) {
        runnerX = x(simulation.player.distance)
        for (i, runner) in simulation.runners.enumerated() {
            let height = runner.height(simulation.time)
            let clip = art[i].clip(for: height > 0 ? .hop : isRunning ? .walk : .idle)
            if let image = clip?.frame(direction: 2, index: Int(simulation.time * 10)) {
                let key = ObjectIdentifier(image)
                if frames[key] == nil { frames[key] = PokemonSpriteSet.raceFrame(image) }
                icons[i].contents = frames[key]
            }
            let dx = x(runner.distance) - runnerX
            let proximity: CGFloat = i == 0 ? 0 : min(1, max(0, (34 - abs(dx)) / 16))
            icons[i].position = CGPoint(x: x(runner.distance) - proximity * 14,
                                        y: 14 + proximity * 11 + (14 - 4 * proximity) * height)
        }
        let boosted = simulation.time < simulation.player.boostUntil
        marker.position = CGPoint(x: runnerX, y: icons[0].position.y + 12)
        marker.fillColor = (boosted ? NSColor.systemYellow : NSColor.systemMint).cgColor
        panels.last?.setFrameOrigin(CGPoint(x: (track.minX + runnerX - 28).rounded(), y: track.minY))
        if closeAt == nil {
            if now < start { pill.text = L("Space 점프 · Esc 종료", "Space jump · Esc quit") }
            else if boosted { pill.text = "✦ ×\(simulation.player.streak)" }
            else { pill.text = nil }
        }
        pill.layer.isHidden = pill.text == nil
        pill.layer.position = CGPoint(x: closeAt == nil ? runnerX + 19 + pill.layer.bounds.width/2 : track.width-86, y: 22)
        for (i, pole) in obstacles.enumerated() { pole.opacity = i < simulation.player.nextHurdle ? 0.3 : 1 }
    }

    // The desktop overlay stays click-through. The runner has its own local input panel.
    func wantsMouse(at point: CGPoint) -> Bool { false }
    func mouseDown(at point: CGPoint, now: TimeInterval) -> CanvasMouseResult { .ignored }

    func tearDown() {
        releaseInput()
        RewardManager.forfeit(ticket)
        strip.removeFromSuperlayer()
        for panel in panels { panel.orderOut(nil) }
        panels.removeAll()
        pet.rootLayer.isHidden = false
        if stage.actor(pet.petId) === pet { stage.releaseActor(pet.petId) }
    }
}
