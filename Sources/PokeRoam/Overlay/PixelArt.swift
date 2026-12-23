import AppKit

/// Original placeholder pixel art for things PMDCollab / PokéAPI do not provide.
/// Every image is a small bitmap drawn with nearest-neighbour scaling, so each one can be replaced by a PNG later.
enum PixelArt {
    static let pixel: CGFloat = 3

    static func image(_ rows: [String], _ palette: [Character: UInt32]) -> CGImage? {
        let width = rows.map(\.count).max() ?? 0
        var canvas = PixelCanvas(width: width, height: rows.count)
        for (y, row) in rows.enumerated() {
            for (x, ch) in row.enumerated() {
                if let color = palette[ch] { canvas.set(x, y, color) }
            }
        }
        return canvas.makeImage()
    }

    // MARK: Particles

    static let star = image([
        "...w...",
        "...w...",
        "..wyw..",
        "wwyyyww",
        "..wyw..",
        "...w...",
        "...w...",
    ], ["w": 0xFFF6C8FF, "y": 0xFFD84AFF])

    static let crumb = image(["oo", "oo"], ["o": 0xFFFFFFFF])

    static let puff = image([
        ".www.",
        "wwwww",
        "wwwww",
        ".www.",
    ], ["w": 0xF2F2F2D8])

    // MARK: Berry fallback (used only when the PokéAPI item sprites are unavailable)

    static func berry(_ fill: UInt32, shade: UInt32) -> CGImage? {
        image([
            "....gg....",
            "...gkkg...",
            "..kffffk..",
            ".kfwffffk.",
            ".kwfffffk.",
            ".kffffssk.",
            ".kfffsssk.",
            "..kfsssk..",
            "...kkkk...",
        ], ["g": 0x4E9A4AFF, "k": 0x3A2616FF, "f": fill, "s": shade, "w": 0xFFFFFFFF])
    }

    // MARK: Race

    static let hurdle = image([
        "kkkkkkkkkkkk",
        "krrwwrrwwrrk",
        "krrwwrrwwrrk",
        "kkkkkkkkkkkk",
        ".kbk....kbk.",
        ".kbk....kbk.",
        "kkkkkkkkkkkk",
        "krrwwrrwwrrk",
        "kkkkkkkkkkkk",
        ".kbk....kbk.",
        ".kbk....kbk.",
        ".kkk....kkk.",
    ], ["k": 0x3A2616FF, "r": 0xD8483CFF, "w": 0xFFF4E0FF, "b": 0x9A6A3AFF])

    /// Dirt track tile with grass edges and a dashed line between lanes.
    static func trackTile(lanes: Int, laneHeight: Int) -> CGImage? {
        let width = 48
        let grass = 5
        let height = lanes * laneHeight + grass * 2
        var c = PixelCanvas(width: width, height: height)
        for y in 0..<height {
            for x in 0..<width {
                let isGrass = y < grass || y >= height - grass
                let noise = (x * 7 + y * 13 + (x * y) % 11) % 17
                if isGrass {
                    c.set(x, y, noise == 0 ? 0x7CC46AFF : (noise < 4 ? 0x3F8440FF : 0x4E9A4AFF))
                } else {
                    c.set(x, y, noise == 0 ? 0xB98A54FF : (noise == 5 ? 0x9C6E3EFF : 0xAA7C48FF))
                }
            }
        }
        for lane in 1..<max(lanes, 1) {
            let y = grass + lane * laneHeight
            for x in 0..<width where (x / 8) % 2 == 0 { c.set(x, y, 0xF2DDB0FF) }
        }
        for x in 0..<width {
            c.set(x, grass, 0x6E4A28FF)
            c.set(x, height - grass - 1, 0x6E4A28FF)
        }
        return c.makeImage()
    }

    static func finishLine(height: Int) -> CGImage? {
        var c = PixelCanvas(width: 9, height: height)
        for y in 0..<height {
            for x in 0..<9 { c.set(x, y, ((x / 3) + (y / 3)) % 2 == 0 ? 0xFFFFFFFF : 0x2A2A30FF) }
        }
        return c.makeImage()
    }

    // MARK: Gigantamax

    /// One of the red storm clouds circling above a Gigantamax Pokémon.
    static let dynamaxCloud = image([
        "...........mm....mmmm.........",
        ".........mmwpmm.mwwppm........",
        "........mwpppppmwpppppm.......",
        ".......mppppprrpppprrrm.......",
        "....mmmpppprrrppprrrrrpmmmm...",
        "...mwpppprrrpwwpppprrpwppppm..",
        "..mpppppppppwppppprppppppprm..",
        "..mppprpwppppppprrpwpppprrrm..",
        "..mrrrrpppprrprrrrpppprrrrrm..",
        "..drrrrprrrrrrrrrrprrrrrrrmm..",
        "...ddddddddddddddddddddddddd..",
    ], ["d": 0x5E0F2AFF, "m": 0x96183CFF, "r": 0xCE2652FF, "p": 0xF26082FF, "w": 0xFFBECCFF])

    // MARK: Fishing

    /// `Resources/pond.png`: four frames side by side, built from EpicDay's HGSS-style public tiles.
    static let pondPixels = CGSize(width: 104, height: 68)
    /// Drawn at two points per pixel, like the DS games next to the Pokémon.
    static let pondSize = CGSize(width: pondPixels.width * 2, height: pondPixels.height * 2)

    static let pondFrames: [CGImage] = {
        let spm = Bundle.main.resourceURL.flatMap { Bundle(url: $0.appendingPathComponent("PokeRoam_PokeRoam.bundle")) }
        for bundle in [Bundle.main, spm].compactMap({ $0 }) {
            guard let url = bundle.url(forResource: "pond", withExtension: "png"),
                  let source = CGImageSourceCreateWithURL(url as CFURL, nil),
                  let strip = CGImageSourceCreateImageAtIndex(source, 0, nil) else { continue }
            return (0..<strip.width / Int(pondPixels.width)).compactMap {
                strip.cropping(to: CGRect(origin: CGPoint(x: CGFloat($0) * pondPixels.width, y: 0), size: pondPixels))
            }
        }
        return []
    }()
    static let pond: CGImage? = pondFrames.first

    static let bobber = image([
        "..k..",
        ".krk.",
        "krrrk",
        "krwrk",
        "kwwwk",
        ".kkk.",
    ], ["k": 0x3A2616FF, "r": 0xE0483CFF, "w": 0xFFFFFFFF])

    static let boot = image([
        ".kkkkk....",
        ".kbbbk....",
        ".kbbbk....",
        ".kbhbk....",
        ".kbbbkkkk.",
        ".kbbbbbbbk",
        ".kbbbbbbbk",
        ".kdddddddk",
        ".kkkkkkkkk",
    ], ["k": 0x3A2616FF, "b": 0x8A6A4AFF, "h": 0xB89470FF, "d": 0x5A4028FF])

    static let chest = image([
        "..kkkkkkkkkk..",
        ".kbbbbbbbbbbk.",
        "kbbhbbbbbbhbbk",
        "kbbhbbbbbbhbbk",
        "kkkkkkyykkkkkk",
        "kyyyykyykyyyyk",
        "kbbhbkkkkbhbbk",
        "kbbhbbbbbbhbbk",
        "kbbhbbbbbbhbbk",
        "kkkkkkkkkkkkkk",
    ], ["k": 0x3A2616FF, "b": 0xA8642CFF, "h": 0xD08A44FF, "y": 0xFFD84AFF])

    // MARK: Rocket balloon

    static let balloonSize = CGSize(width: 44, height: 58)

    static let balloon: CGImage? = {
        var c = PixelCanvas(width: 44, height: 58)
        c.fillEllipse(cx: 22, cy: 20, rx: 21.5, ry: 19.8, 0x1E1826FF)
        for y in 0..<42 {
            for x in 0..<44 {
                let dx = (Double(x) + 0.5 - 22) / 20.4
                let dy = (Double(y) + 0.5 - 20) / 18.7
                guard dx * dx + dy * dy <= 1 else { continue }
                // Stripes follow the curvature of the envelope
                let band = Int(((dx / max(0.2, (1 - dy * dy).squareRoot())) + 1) * 2.5)
                var color: UInt32 = band % 2 == 0 ? 0x4A4058FF : 0xC8324AFF
                if dx * dx + dy * dy > 0.80 { color = band % 2 == 0 ? 0x352C42FF : 0x962338FF }
                if dx < -0.35 && dx > -0.6 && dy < -0.2 && dy > -0.65 { color = band % 2 == 0 ? 0x7A6E8CFF : 0xF0808FFF }
                c.set(x, y, color)
            }
        }
        // Emblem plate
        c.fillEllipse(cx: 22, cy: 20, rx: 8.5, ry: 8.5, 0x1E1826FF)
        c.fillEllipse(cx: 22, cy: 20, rx: 7.4, ry: 7.4, 0xFFF4E0FF)
        let letter = ["rrrr.", "rr.rr", "rr.rr", "rrrr.", "rrrr.", "rr.rr", "rr.rr"]
        for (y, row) in letter.enumerated() {
            for (x, ch) in row.enumerated() where ch == "r" { c.set(20 + x, 17 + y, 0xC8324AFF) }
        }
        // Ropes and basket
        for y in 39..<48 {
            c.set(15 + (y - 39) / 5, y, 0x3A2616FF)
            c.set(28 - (y - 39) / 5, y, 0x3A2616FF)
        }
        for y in 48..<58 {
            for x in 14..<30 {
                let edge = x == 14 || x == 29 || y == 48 || y == 57
                c.set(x, y, edge ? 0x3A2616FF : ((x + y) % 3 == 0 ? 0x8A5A2CFF : 0xB07A40FF))
            }
        }
        return c.makeImage()
    }()

    static let clawSize = CGSize(width: 15, height: 13)
    private static let clawPalette: [Character: UInt32] = ["k": 0x2A2A30FF, "g": 0xB8BEC8FF, "w": 0xEEF2F6FF]

    static let clawOpen = image([
        "......kkk......",
        "......kgk......",
        "....kkkgkkk....",
        "...kwggggggk...",
        "..kwgkkkkkggk..",
        ".kwgk.....kggk.",
        ".kgk.......kgk.",
        "kwgk.......kggk",
        "kgk.........kgk",
        "kgk.........kgk",
        "kggk.......kggk",
        ".kgk.......kgk.",
        "..k.........k..",
    ], clawPalette)

    static let clawClosed = image([
        "......kkk......",
        "......kgk......",
        "....kkkgkkk....",
        "...kwggggggk...",
        "..kwgkkkkkggk..",
        "..kgk.....kgk..",
        "..kgk.....kgk..",
        "..kwgk...kggk..",
        "...kgk...kgk...",
        "...kwgk.kggk...",
        "....kggkggk....",
        ".....kgkgk.....",
        "......k.k......",
    ], clawPalette)
}

/// Tiny RGBA bitmap builder (top-left origin).
struct PixelCanvas {
    let width: Int
    let height: Int
    private var pixels: [UInt8]

    init(width: Int, height: Int) {
        self.width = width
        self.height = height
        pixels = [UInt8](repeating: 0, count: max(width * height, 0) * 4)
    }

    /// Color is 0xRRGGBBAA.
    mutating func set(_ x: Int, _ y: Int, _ color: UInt32) {
        guard x >= 0, y >= 0, x < width, y < height else { return }
        let a = Double(color & 0xFF) / 255
        let i = (y * width + x) * 4
        pixels[i] = UInt8(Double((color >> 24) & 0xFF) * a)
        pixels[i + 1] = UInt8(Double((color >> 16) & 0xFF) * a)
        pixels[i + 2] = UInt8(Double((color >> 8) & 0xFF) * a)
        pixels[i + 3] = UInt8(color & 0xFF)
    }

    mutating func fillEllipse(cx: Double, cy: Double, rx: Double, ry: Double, _ color: UInt32) {
        for y in 0..<height {
            for x in 0..<width {
                let dx = (Double(x) + 0.5 - cx) / rx
                let dy = (Double(y) + 0.5 - cy) / ry
                if dx * dx + dy * dy <= 1 { set(x, y, color) }
            }
        }
    }

    func makeImage() -> CGImage? {
        guard width > 0, height > 0, let provider = CGDataProvider(data: Data(pixels) as CFData) else { return nil }
        return CGImage(
            width: width, height: height, bitsPerComponent: 8, bitsPerPixel: 32, bytesPerRow: width * 4,
            space: CGColorSpaceCreateDeviceRGB(),
            bitmapInfo: CGBitmapInfo(rawValue: CGImageAlphaInfo.premultipliedLast.rawValue),
            provider: provider, decode: nil, shouldInterpolate: false, intent: .defaultIntent
        )
    }
}

// MARK: - Sprite variants for "Find the Ditto"

extension PokemonSpriteSet {
    /// Returns a copy with every frame redrawn. `draw` gets the frame context after the original was painted.
    private func mapFrames(_ draw: (CGContext, CGImage, _ row: Int) -> Void) -> PokemonSpriteSet {
        var result: [SpriteAction: ParsedAnimClip] = [:]
        for (action, clip) in clips {
            let frames = clip.frames.enumerated().map { row, rowFrames in
                rowFrames.map { frame -> CGImage in
                    guard let ctx = CGContext(
                        data: nil, width: frame.width, height: frame.height, bitsPerComponent: 8, bytesPerRow: 0,
                        space: CGColorSpaceCreateDeviceRGB(),
                        bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue
                    ) else { return frame }
                    ctx.interpolationQuality = .none
                    ctx.draw(frame, in: CGRect(x: 0, y: 0, width: frame.width, height: frame.height))
                    draw(ctx, frame, row)
                    return ctx.makeImage() ?? frame
                }
            }
            result[action] = ParsedAnimClip(
                name: clip.name, frameWidth: clip.frameWidth, frameHeight: clip.frameHeight,
                durations: clip.durations, frames: frames
            )
        }
        return PokemonSpriteSet(speciesId: speciesId, isShiny: isShiny, clips: result, isFrontArt: isFrontArt, shadowSize: shadowSize)
    }

    /// Ditto's purple shining through the copied coat.
    func dittoTinted(alpha: CGFloat) -> PokemonSpriteSet {
        mapFrames { ctx, frame, _ in
            ctx.setBlendMode(.sourceAtop)
            ctx.setFillColor(red: 0.70, green: 0.36, blue: 0.86, alpha: alpha)
            ctx.fill(CGRect(x: 0, y: 0, width: frame.width, height: frame.height))
        }
    }

    /// Ditto's famous failed face: two dot eyes and a flat mouth on a pale patch, on the front-facing rows.
    func dittoFaced() -> PokemonSpriteSet {
        mapFrames { ctx, frame, row in
            guard row == 0 || row == 1 || row == 7, let body = Self.opaqueBounds(of: ctx) else { return }
            let side: CGFloat = row == 0 ? 0 : (row == 1 ? 1 : -1)
            let w = max(9, (body.width * 0.46).rounded())
            let h = max(6, (body.height * 0.27).rounded())
            let cx = (body.midX + side * body.width * 0.12).rounded()
            let cy = (body.maxY - body.height * 0.40).rounded()
            let patch = CGRect(x: (cx - w / 2).rounded(), y: (cy - h / 2).rounded(), width: w, height: h)
            ctx.setShouldAntialias(false)
            ctx.setBlendMode(.sourceAtop)
            ctx.setFillColor(red: 0.86, green: 0.70, blue: 0.94, alpha: 1)
            ctx.fillEllipse(in: patch.insetBy(dx: -1, dy: -1))
            ctx.setFillColor(red: 0.13, green: 0.08, blue: 0.18, alpha: 1)
            let eyeY = (patch.midY + h * 0.12).rounded()
            ctx.fill(CGRect(x: patch.minX + 1, y: eyeY, width: 1, height: 1))
            ctx.fill(CGRect(x: patch.maxX - 2, y: eyeY, width: 1, height: 1))
            ctx.fill(CGRect(x: patch.minX + 2, y: eyeY - 2, width: w - 4, height: 1))
        }
    }

    /// Sprite sheets leave very different margins around small and large species.
    static func raceFrame(_ frame: CGImage) -> CGImage {
        guard let ctx = CGContext(data: nil, width: frame.width, height: frame.height, bitsPerComponent: 8,
                                  bytesPerRow: 0, space: CGColorSpaceCreateDeviceRGB(),
                                  bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue) else { return frame }
        ctx.draw(frame, in: CGRect(x: 0, y: 0, width: frame.width, height: frame.height))
        guard var box = opaqueBounds(of: ctx) else { return frame }
        box.origin.y = CGFloat(frame.height) - box.maxY
        return frame.cropping(to: box) ?? frame
    }

    /// Bounding box of visible pixels in context coordinates (bottom-left origin).
    private static func opaqueBounds(of ctx: CGContext) -> CGRect? {
        guard let data = ctx.data?.assumingMemoryBound(to: UInt8.self) else { return nil }
        var minX = ctx.width, maxX = -1, minY = ctx.height, maxY = -1
        for y in 0..<ctx.height {
            for x in 0..<ctx.width where data[y * ctx.bytesPerRow + x * 4 + 3] > 40 {
                minX = min(minX, x); maxX = max(maxX, x)
                minY = min(minY, y); maxY = max(maxY, y)
            }
        }
        guard maxX >= minX, maxY >= minY else { return nil }
        return CGRect(x: minX, y: ctx.height - 1 - maxY, width: maxX - minX + 1, height: maxY - minY + 1)
    }
}
