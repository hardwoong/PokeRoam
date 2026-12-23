import CoreGraphics
import Foundation

/// Gigantamax and many Mega Pokémon come as one still battle picture (PokéAPI, 96x96, Black/White style).
/// This turns that picture into the small idle, walk, hop and sleep loops the desktop needs.
enum FrontArt {
    /// Battle art is finer than the walking sprites, so one art pixel is drawn smaller than a sprite pixel.
    /// Gigantamax Pokémon tower over the party; Mega Pokémon are about as big as a fully evolved one.
    private static func density(_ kind: SpecialFormKind) -> Double { kind == .gmax ? 0.75 : 0.5 }

    /// Top to bottom: the rainbow of the Mega Evolution symbol.
    private static let rainbow: [(Double, Double, Double)] = [
        (244, 98, 160), (250, 190, 74), (110, 214, 122), (74, 176, 246), (164, 112, 246),
    ]

    /// One entry per frame: pixels off the ground and rows squashed out of the body.
    private static let motions: [(action: SpriteAction, ticks: Int, steps: [(lift: Int, squash: Int)])] = [
        (.idle, 16, [(0, 0), (0, 1), (0, 2), (0, 1)]),
        (.walk, 9, [(0, 2), (2, 0), (4, 0), (2, 0)]),
        (.hop, 7, [(0, 4), (5, 0), (9, 0), (5, 0)]),
        (.sleep, 34, [(0, 4), (0, 5), (0, 6), (0, 5)]),
    ]

    static func clips(from picture: CGImage, kind: SpecialFormKind) -> [SpriteAction: ParsedAnimClip] {
        let art = outlined(picture.trimmed(), kind: kind, growing: 2)
        let density = density(kind)
        // The overlay puts the ground shadow a third of the frame below the middle.
        let height = roundUp(Double(art.height + 10) / 0.83)
        let width = roundUp(Double(art.width + 2))
        let ground = Int((Double(height) * 0.17).rounded())

        var clips: [SpriteAction: ParsedAnimClip] = [:]
        for motion in motions {
            func row(mirrored: Bool) -> [CGImage] {
                motion.steps.compactMap { step in
                    draw(width, height) { ctx in
                        if mirrored {
                            ctx.translateBy(x: CGFloat(width), y: 0)
                            ctx.scaleBy(x: -1, y: 1)
                        }
                        ctx.draw(art, in: CGRect(
                            x: (width - art.width) / 2, y: ground + step.lift,
                            width: art.width, height: art.height - step.squash
                        ))
                    }
                }
            }
            // The pictures look to the left, so the three rows facing right are mirrored.
            let left = row(mirrored: false), right = row(mirrored: true)
            clips[motion.action] = ParsedAnimClip(
                name: motion.action.rawValue,
                frameWidth: Int(Double(width) * density), frameHeight: Int(Double(height) * density),
                durations: motion.steps.map { _ in motion.ticks },
                frames: (0..<8).map { (1...3).contains($0) ? right : left }
            )
        }
        return clips
    }

    /// A glow as a pixel outline around the body: crimson for Gigantamax, rainbow for Mega Evolution.
    static func outlined(_ image: CGImage, kind: SpecialFormKind, growing pad: Int = 0) -> CGImage {
        let w = image.width + pad * 2, h = image.height + pad * 2
        var result: CGImage?
        _ = draw(w, h) { ctx in
            ctx.draw(image, in: CGRect(x: pad, y: pad, width: image.width, height: image.height))
            guard let data = ctx.data?.assumingMemoryBound(to: UInt8.self) else { return }
            let stride = ctx.bytesPerRow
            // 1 = body, then two rings grown outwards one pixel at a time (2 = solid, 3 = faint)
            var level = [UInt8](repeating: 0, count: w * h)
            level.withUnsafeMutableBufferPointer { level in
                for y in 0..<h {
                    for x in 0..<w where data[y * stride + x * 4 + 3] > 100 { level[y * w + x] = 1 }
                }
                for ring in UInt8(2)...3 {
                    for y in 0..<h {
                        for x in 0..<w where level[y * w + x] == 0 {
                            let i = y * w + x
                            func inside(_ value: UInt8) -> Bool { value != 0 && value < ring }
                            if (x > 0 && inside(level[i - 1])) || (x + 1 < w && inside(level[i + 1]))
                                || (y > 0 && inside(level[i - w])) || (y + 1 < h && inside(level[i + w])) {
                                level[i] = ring
                            }
                        }
                    }
                }
                for y in 0..<h {
                    let tint = kind == .gmax ? (214, 28, 78) : rainbowColor(Double(y) / Double(h))
                    func premultiplied(_ alpha: Double) -> (UInt8, UInt8, UInt8, UInt8) {
                        (UInt8(tint.0 * alpha), UInt8(tint.1 * alpha), UInt8(tint.2 * alpha), UInt8(255 * alpha))
                    }
                    let solid = premultiplied(0.92), faint = premultiplied(0.35)
                    for x in 0..<w where level[y * w + x] > 1 {
                        let pixel = data + y * stride + x * 4
                        (pixel[0], pixel[1], pixel[2], pixel[3]) = level[y * w + x] == 2 ? solid : faint
                    }
                }
            }
            result = ctx.makeImage()
        }
        return result ?? image
    }

    private static func rainbowColor(_ position: Double) -> (Double, Double, Double) {
        let at = min(max(position, 0), 0.999) * Double(rainbow.count - 1)
        let a = rainbow[Int(at)], b = rainbow[Int(at) + 1], t = at - at.rounded(.down)
        return (a.0 + (b.0 - a.0) * t, a.1 + (b.1 - a.1) * t, a.2 + (b.2 - a.2) * t)
    }

    private static func roundUp(_ value: Double) -> Int { Int((value / 4).rounded(.up)) * 4 }

    private static func draw(_ width: Int, _ height: Int, _ body: (CGContext) -> Void) -> CGImage? {
        guard let ctx = CGContext(
            data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0,
            space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue
        ) else { return nil }
        ctx.interpolationQuality = .none
        body(ctx)
        return ctx.makeImage()
    }
}

extension PokemonSpriteSet {
    /// Gives walking sprites of a special form the same glow as the battle pictures.
    func glowing(_ kind: SpecialFormKind) -> PokemonSpriteSet {
        PokemonSpriteSet(speciesId: speciesId, isShiny: isShiny, clips: clips.mapValues { clip in
            ParsedAnimClip(
                name: clip.name, frameWidth: clip.frameWidth, frameHeight: clip.frameHeight, durations: clip.durations,
                frames: clip.frames.map { row in row.map { FrontArt.outlined($0, kind: kind) } }
            )
        }, shadowSize: shadowSize)
    }
}
