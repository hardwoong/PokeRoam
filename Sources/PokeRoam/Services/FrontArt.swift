import CoreGraphics
import Foundation
import ImageIO

/// Special forms without 8-direction sprites. Gigantamax forms come as one still battle picture (PokéAPI, 96x96,
/// Black/White style). Mega forms and fusions are in `Resources/forms`, drawn as coarsely as the walking sprites:
/// `_walk` has four steps (columns) facing down, left, right and up (rows), `_still` is one small picture facing left.
/// All of them become the idle, walk, hop and sleep loops the desktop needs.
enum FrontArt {
    /// One entry per frame: pixels off the ground, rows squashed out of the body, and the step of the walk shown.
    private typealias Motions = [(action: SpriteAction, ticks: Int, steps: [(lift: Int, squash: Int, pose: Int)])]

    /// Top to bottom: the rainbow of the Mega Evolution symbol.
    private static let rainbow: [(Double, Double, Double)] = [
        (244, 98, 160), (250, 190, 74), (110, 214, 122), (74, 176, 246), (164, 112, 246),
    ]

    private static let battleMotions: Motions = [
        (.idle, 16, [(0, 0, 0), (0, 1, 0), (0, 2, 0), (0, 1, 0)]),
        (.walk, 9, [(0, 2, 0), (2, 0, 0), (4, 0, 0), (2, 0, 0)]),
        (.hop, 7, [(0, 4, 0), (5, 0, 0), (9, 0, 0), (5, 0, 0)]),
        (.sleep, 34, [(0, 4, 0), (0, 5, 0), (0, 6, 0), (0, 5, 0)]),
    ]

    private static let stillMotions: Motions = [
        (.idle, 32, [(0, 0, 0), (0, 1, 0)]),
        (.walk, 9, [(0, 1, 0), (1, 0, 0), (2, 0, 0), (1, 0, 0)]),
        (.hop, 7, [(0, 2, 0), (3, 0, 0), (5, 0, 0), (3, 0, 0)]),
        (.sleep, 68, [(0, 2, 0), (0, 3, 0)]),
    ]

    private static let walkMotions: Motions = [
        (.idle, 32, [(0, 0, 0), (0, 1, 0)]),
        (.walk, 9, [(0, 0, 0), (0, 0, 1), (0, 0, 2), (0, 0, 3)]),
        (.hop, 7, [(0, 2, 0), (3, 0, 1), (5, 0, 1), (3, 0, 1)]),
        (.sleep, 68, [(0, 2, 0), (0, 3, 0)]),
    ]

    /// Battle art is finer than the walking sprites, so one art pixel is drawn smaller than a sprite pixel.
    /// Gigantamax Pokémon tower over the party; Mega Pokémon are about as big as a fully evolved one.
    static func clips(from picture: CGImage, kind: SpecialFormKind) -> [SpriteAction: ParsedAnimClip] {
        let art = outlined(picture.trimmed(), kind: kind, growing: 2)
        return loops(of: directions(left: [art]), battleMotions, density: kind == .gmax ? 0.75 : 0.5)
    }

    /// The loops of a form in `Resources/forms`, or nil if there is no art for it.
    static func bundledClips(speciesId: Int, form: PokemonSpecialForm, shiny: Bool) -> [SpriteAction: ParsedAnimClip]? {
        let tail = shiny ? "_shiny" : ""
        if let sheet = bundled("\(speciesId)_\(form.formId)_walk\(tail)") {
            let w = sheet.width / 4, h = sheet.height / 4
            func row(_ y: Int) -> [CGImage] {
                (0..<4).compactMap { sheet.cropping(to: CGRect(x: $0 * w, y: y * h, width: w, height: h)) }
                    .map { outlined($0, kind: form.kind, growing: 2) }
            }
            let down = row(0), left = row(1), right = row(2), up = row(3)
            return loops(of: [down, right, right, right, up, left, left, left], walkMotions, density: 1)
        }
        guard let picture = bundled("\(speciesId)_\(form.formId)_still\(tail)") else { return nil }
        return loops(of: directions(left: [outlined(picture, kind: form.kind, growing: 2)]), stillMotions, density: 1)
    }

    private static func bundled(_ name: String) -> CGImage? {
        let spm = Bundle.main.resourceURL.flatMap { Bundle(url: $0.appendingPathComponent("PokeRoam_PokeRoam.bundle")) }
        guard let url = [spm, Bundle.main].compactMap({ $0?.url(forResource: name, withExtension: "png", subdirectory: "forms") }).first,
              let source = CGImageSourceCreateWithURL(url as CFURL, nil) else { return nil }
        return CGImageSourceCreateImageAtIndex(source, 0, nil)
    }

    /// The still pictures look to the left, so the three directions facing right are mirrored.
    private static func directions(left: [CGImage]) -> [[CGImage]] {
        let right = left.map { art in
            draw(art.width, art.height) { ctx in
                ctx.translateBy(x: CGFloat(art.width), y: 0)
                ctx.scaleBy(x: -1, y: 1)
                ctx.draw(art, in: CGRect(x: 0, y: 0, width: art.width, height: art.height))
            } ?? art
        }
        return (0..<8).map { (1...3).contains($0) ? right : left }
    }

    /// `poses` has the steps of the walk for each of the 8 directions, all of the same size.
    private static func loops(of poses: [[CGImage]], _ motions: Motions, density: Double) -> [SpriteAction: ParsedAnimClip] {
        let art = poses[0][0]
        // The overlay puts the ground shadow a third of the frame below the middle.
        let height = roundUp(Double(art.height + 10) / 0.83)
        let width = roundUp(Double(art.width + 2))
        let ground = Int((Double(height) * 0.17).rounded())

        var clips: [SpriteAction: ParsedAnimClip] = [:]
        for motion in motions {
            clips[motion.action] = ParsedAnimClip(
                name: motion.action.rawValue,
                frameWidth: Int(Double(width) * density), frameHeight: Int(Double(height) * density),
                durations: motion.steps.map { _ in motion.ticks },
                frames: poses.map { row in
                    motion.steps.compactMap { step in
                        draw(width, height) { ctx in
                            ctx.draw(row[step.pose], in: CGRect(
                                x: (width - art.width) / 2, y: ground + step.lift,
                                width: art.width, height: art.height - step.squash
                            ))
                        }
                    }
                }
            )
        }
        return clips
    }

    /// A glow as a pixel outline around the body: crimson for Gigantamax, rainbow for Mega Evolution, none for the others.
    static func outlined(_ image: CGImage, kind: SpecialFormKind, growing pad: Int = 0) -> CGImage {
        guard kind.isPowerUp else { return image }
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
        guard kind.isPowerUp else { return self }
        return PokemonSpriteSet(speciesId: speciesId, isShiny: isShiny, clips: clips.mapValues { clip in
            ParsedAnimClip(
                name: clip.name, frameWidth: clip.frameWidth, frameHeight: clip.frameHeight, durations: clip.durations,
                frames: clip.frames.map { row in row.map { FrontArt.outlined($0, kind: kind) } }
            )
        }, shadowSize: shadowSize)
    }
}
