import AppKit
import QuartzCore

/// Text pill in the same style as the existing speech bubbles and name tags.
@MainActor
final class OverlayPill {
    let layer = CATextLayer()
    private let fontSize: CGFloat
    private var lastText: String?

    init(fontSize: CGFloat = 12, background: NSColor = NSColor.black.withAlphaComponent(0.68)) {
        self.fontSize = fontSize
        layer.contentsScale = NSScreen.main?.backingScaleFactor ?? 2.0
        layer.font = NSFont.systemFont(ofSize: fontSize, weight: .bold)
        layer.fontSize = fontSize
        layer.alignmentMode = .center
        layer.foregroundColor = NSColor.white.cgColor
        layer.backgroundColor = background.cgColor
        layer.cornerRadius = 7
        layer.actions = OverlayPill.noActions
    }

    var text: String? {
        get { lastText }
        set {
            guard newValue != lastText else { return }
            lastText = newValue
            layer.string = newValue
            let font = NSFont.systemFont(ofSize: fontSize, weight: .bold)
            let size = ((newValue ?? "") as NSString).size(withAttributes: [.font: font])
            layer.bounds = CGRect(x: 0, y: 0, width: ceil(size.width) + 14, height: ceil(size.height) + 6)
        }
    }

    var color: NSColor = .white {
        didSet { layer.foregroundColor = color.cgColor }
    }

    func contains(_ point: CGPoint, padding: CGFloat = 6) -> Bool {
        !layer.isHidden && layer.superlayer != nil && layer.frame.insetBy(dx: -padding, dy: -padding).contains(point)
    }

    static let noActions: [String: CAAction] = [
        "position": NSNull(), "bounds": NSNull(), "frame": NSNull(), "contents": NSNull(), "hidden": NSNull(),
        "opacity": NSNull(), "transform": NSNull(), "backgroundColor": NSNull(), "string": NSNull(),
        "zPosition": NSNull(), "sublayers": NSNull(),
    ]
}

/// Nearest-neighbour bitmap layer without implicit animations.
@MainActor
func makePixelLayer(_ image: CGImage?, size: CGSize) -> CALayer {
    let layer = CALayer()
    layer.contents = image
    layer.magnificationFilter = .nearest
    layer.minificationFilter = .nearest
    layer.contentsGravity = .resizeAspect
    layer.bounds = CGRect(origin: .zero, size: size)
    layer.actions = OverlayPill.noActions
    return layer
}

/// Coin drops, "+N" labels and sparkles. Stepped by the existing overlay loop; costs nothing when idle.
@MainActor
final class OverlayEffects {
    private struct Particle {
        let layer: CALayer
        var position: CGPoint
        var velocity: CGVector
        var gravity: CGFloat
        var floorY: CGFloat
        let bornAt: TimeInterval
        let life: TimeInterval
        /// Coins fly here during the last part of their life.
        var target: CGPoint?
        var liftOff: CGPoint?
        var payload: Int?
    }

    private static let flySeconds: TimeInterval = 0.55
    private static let maxParticles = 90

    private weak var stage: RoamingOverlayController?
    private var particles: [Particle] = []
    private var coinImage: CGImage?

    /// Screen position of the coin display (menu bar item) and a callback when the first coin lands there.
    var coinTarget: (() -> CGPoint?)?
    var onCoinsLanded: ((Int) -> Void)?

    init(stage: RoamingOverlayController) {
        self.stage = stage
        Task { [weak self] in
            let image = await SpriteManager.shared.itemImage(kind: .gimmighoulCoin)
            self?.coinImage = image?.cgImage(forProposedRect: nil, context: nil, hints: nil)
        }
    }

    var isIdle: Bool { particles.isEmpty }
    private var isEnabled: Bool { GameStore.shared.state.settings.miniGames.effectsEnabled }

    /// Coins pop out, bounce, then fly to the menu bar. `grand` is for shiny, legendary and treasure rewards.
    func reward(coins: Int, at point: CGPoint, now: TimeInterval, grand: Bool = false) {
        guard coins > 0 else { return }
        floatText("+\(coins)", at: CGPoint(x: point.x, y: point.y + 34), now: now, color: .systemYellow, big: grand)
        OverlaySound.play(grand ? .jackpot : .coin)
        guard isEnabled else {
            onCoinsLanded?(coins)
            return
        }
        let count = min(max(coins, 3), grand ? 18 : 10)
        let goal = targetPoint(from: point)
        for i in 0..<count {
            let layer = makePixelLayer(coinImage, size: CGSize(width: 18, height: 18))
            layer.magnificationFilter = .linear
            layer.minificationFilter = .trilinear
            let spread = CGFloat.random(in: -1...1)
            add(Particle(
                layer: layer,
                position: point,
                velocity: CGVector(dx: spread * 130, dy: CGFloat.random(in: 170...290)),
                gravity: -760,
                floorY: point.y - 26 + CGFloat.random(in: -8...8),
                bornAt: now,
                life: 1.25 + Double(i) * 0.045,
                target: goal,
                payload: i == 0 ? coins : nil
            ))
        }
        if grand { sparkle(at: point, now: now, count: 16) }
    }

    func sparkle(at point: CGPoint, now: TimeInterval, count: Int = 8) {
        guard isEnabled else { return }
        for i in 0..<count {
            let angle = Double(i) / Double(count) * 2 * .pi + Double.random(in: -0.2...0.2)
            let speed = CGFloat.random(in: 80...170)
            burst(PixelArt.star, size: 14, at: point, velocity: CGVector(dx: cos(angle) * speed, dy: sin(angle) * speed),
                  gravity: -60, life: 0.8, now: now)
        }
    }

    func puff(at point: CGPoint, now: TimeInterval, count: Int = 5) {
        guard isEnabled else { return }
        for _ in 0..<count {
            burst(PixelArt.puff, size: 14, at: point,
                  velocity: CGVector(dx: .random(in: -70...70), dy: .random(in: 10...70)), gravity: 0, life: 0.45, now: now)
        }
    }

    func crumbs(at point: CGPoint, tint: NSColor, now: TimeInterval) {
        guard isEnabled else { return }
        for _ in 0..<5 {
            let layer = CALayer()
            layer.backgroundColor = tint.cgColor
            layer.bounds = CGRect(x: 0, y: 0, width: 5, height: 5)
            layer.actions = OverlayPill.noActions
            add(Particle(
                layer: layer, position: point,
                velocity: CGVector(dx: .random(in: -110...110), dy: .random(in: 60...180)),
                gravity: -620, floorY: -.infinity, bornAt: now, life: 0.45
            ))
        }
    }

    func floatText(_ text: String, at point: CGPoint, now: TimeInterval, color: NSColor = .white, big: Bool = false) {
        let pill = OverlayPill(fontSize: big ? 17 : 13)
        pill.text = text
        pill.color = color
        pill.layer.zPosition = 60  // readable above the coins
        add(Particle(
            layer: pill.layer, position: point, velocity: CGVector(dx: 0, dy: big ? 26 : 34),
            gravity: 0, floorY: -.infinity, bornAt: now, life: big ? 1.8 : 1.1
        ))
    }

    func step(now: TimeInterval, dt: TimeInterval) {
        guard !particles.isEmpty else { return }
        var landed: Int?
        var alive: [Particle] = []
        alive.reserveCapacity(particles.count)
        for var p in particles {
            let age = now - p.bornAt
            if age >= p.life {
                p.layer.removeFromSuperlayer()
                if let payload = p.payload { landed = payload }
                continue
            }
            if let target = p.target, age > p.life - Self.flySeconds {
                let start = p.liftOff ?? p.position
                p.liftOff = start
                let t = CGFloat((age - (p.life - Self.flySeconds)) / Self.flySeconds)
                let ease = t * t
                p.position = CGPoint(x: start.x + (target.x - start.x) * ease, y: start.y + (target.y - start.y) * ease)
                p.layer.opacity = Float(1 - max(0, t - 0.7) / 0.3)
            } else {
                p.velocity.dy += p.gravity * CGFloat(dt)
                p.position.x += p.velocity.dx * CGFloat(dt)
                p.position.y += p.velocity.dy * CGFloat(dt)
                if p.position.y < p.floorY {
                    p.position.y = p.floorY
                    p.velocity.dy = abs(p.velocity.dy) * 0.35
                    p.velocity.dx *= 0.5
                }
                if p.target == nil {
                    p.layer.opacity = Float(min(1, (p.life - age) / (p.life * 0.4)))
                }
            }
            p.layer.position = p.position
            alive.append(p)
        }
        particles = alive
        if let landed { onCoinsLanded?(landed) }
    }

    func clear() {
        particles.forEach { $0.layer.removeFromSuperlayer() }
        particles.removeAll()
    }

    private func burst(
        _ image: CGImage?, size: CGFloat, at point: CGPoint, velocity: CGVector,
        gravity: CGFloat, life: TimeInterval, now: TimeInterval
    ) {
        add(Particle(
            layer: makePixelLayer(image, size: CGSize(width: size, height: size)), position: point,
            velocity: velocity, gravity: gravity, floorY: -.infinity, bornAt: now, life: life
        ))
    }

    private func add(_ particle: Particle) {
        guard let root = stage?.stageLayer else { return }
        if particles.count >= Self.maxParticles {
            particles.removeFirst().layer.removeFromSuperlayer()
        }
        particle.layer.position = particle.position
        particle.layer.zPosition = max(50, particle.layer.zPosition)
        root.addSublayer(particle.layer)
        particles.append(particle)
    }

    /// The menu bar is outside the overlay, so coins leave through the top edge right below the coin display.
    private func targetPoint(from origin: CGPoint) -> CGPoint {
        guard let stage else { return origin }
        let bounds = stage.stageBounds
        guard let global = coinTarget?() else { return CGPoint(x: origin.x, y: bounds.maxY) }
        let p = stage.canvasPoint(fromGlobal: global)
        return CGPoint(x: min(max(p.x, bounds.minX), bounds.maxX), y: min(max(p.y, bounds.minY), bounds.maxY))
    }
}

/// Short system sounds. Only ever played as the answer to something the user did, never to announce an event.
@MainActor
enum OverlaySound {
    case coin
    case jackpot
    case hit
    case miss

    private static var cache: [String: NSSound] = [:]

    private var systemName: String {
        switch self {
        case .coin: return "Pop"
        case .jackpot: return "Glass"
        case .hit: return "Tink"
        case .miss: return "Bottle"
        }
    }

    static func play(_ sound: OverlaySound) {
        guard GameStore.shared.state.settings.miniGames.soundEnabled else { return }
        let name = sound.systemName
        guard let player = cache[name] ?? NSSound(named: name) else { return }
        cache[name] = player
        player.stop()
        player.volume = 0.25
        player.play()
    }
}
