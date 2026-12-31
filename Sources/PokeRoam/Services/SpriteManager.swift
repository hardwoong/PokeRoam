import AppKit
import CoreGraphics
import Foundation
import ImageIO

enum ItemSpriteKind: String, CaseIterable {
    case gimmighoulCoin = "gimmighoul-coin"
    case megaStone = "mega-stone"
    case maxSoup = "max-soup"
    case rareCandy = "rare-candy"
    case everstone = "everstone"
    case shinyCharm = "shiny-charm"
    case pokemonEgg = "pokemon-egg"
    case rotoHatch = "roto-hatch"
    case explorerKit = "explorer-kit"

    var remoteRelativePath: String {
        switch self {
        case .gimmighoulCoin: return "items/gimmighoul-coin.png"
        case .megaStone: return "items/charizardite-x.png"
        case .maxSoup: return "items/max-mushrooms.png"
        case .rareCandy: return "items/rare-candy.png"
        case .everstone: return "items/everstone.png"
        case .shinyCharm: return "items/shiny-charm.png"
        case .pokemonEgg: return "pokemon/egg.png"
        case .rotoHatch: return "items/roto-hatch.png"
        case .explorerKit: return "items/explorer-kit.png"
        }
    }
}

enum SpriteAction: String, CaseIterable {
    case walk = "Walk"
    case idle = "Idle"
    case sleep = "Sleep"
    case hop = "Hop"
}

struct ParsedAnimClip {
    let name: String
    let frameWidth: Int
    let frameHeight: Int
    /// Frame durations in 60Hz ticks (PMD standard)
    let durations: [Int]
    /// frames[directionRow][frameIndex]
    let frames: [[CGImage]]

    var rowCount: Int { frames.count }
    var frameCount: Int { frames.first?.count ?? 0 }

    func frame(direction: Int, index: Int) -> CGImage? {
        guard !frames.isEmpty else { return nil }
        let row = direction < frames.count ? direction : 0
        let rowFrames = frames[row]
        guard !rowFrames.isEmpty else { return nil }
        return rowFrames[index % rowFrames.count]
    }

    func durationSeconds(at index: Int) -> Double {
        guard !durations.isEmpty else { return 0.14 }
        let ticks = max(durations[index % durations.count], 2)
        // PMD runs at 60 ticks/sec; slightly relaxed multiplier feels smooth on desktop
        return Double(ticks) / 55.0
    }
}

struct AnimatedThumbnail {
    let frames: [NSImage]
    let durations: [Double]
    let totalDuration: Double

    /// Cuts the empty border shared by all frames, so the motion stays in place.
    func trimmed() -> AnimatedThumbnail {
        let images = frames.compactMap { $0.cgImage(forProposedRect: nil, context: nil, hints: nil) }
        let rect = images.compactMap(\.opaqueRect).reduce(CGRect.null) { $0.union($1) }
        guard images.count == frames.count, !rect.isEmpty else { return self }
        let cut = images.compactMap { $0.cropping(to: rect) }.map { NSImage(cgImage: $0, size: rect.size) }
        guard cut.count == frames.count else { return self }
        return AnimatedThumbnail(frames: cut, durations: durations, totalDuration: totalDuration)
    }

    func frame(at time: TimeInterval) -> NSImage? {
        guard !frames.isEmpty else { return nil }
        if frames.count == 1 || totalDuration <= 0 { return frames[0] }
        let t = time.truncatingRemainder(dividingBy: totalDuration)
        let pos = t < 0 ? t + totalDuration : t
        var acc = 0.0
        for (i, d) in durations.enumerated() {
            acc += d
            if pos < acc {
                return frames[i]
            }
        }
        return frames.last
    }
}

struct PokemonSpriteSet {
    let speciesId: Int
    let isShiny: Bool
    let clips: [SpriteAction: ParsedAnimClip]
    /// Put together by `FrontArt`, already at its final size.
    var isFrontArt = false
    /// The frames of fused Pokémon and of changed looks are mostly empty, so they would look tiny in a list.
    var hasWideFrames = false
    /// 0, 1 or 2 for a small, medium or large ground shadow, as set in AnimData.xml.
    var shadowSize = 1

    /// The ground shadow of a frame drawn at this size: its size and how far below the middle of the frame it lies.
    /// Walking sprites stand on the same spot of every frame, no matter how much empty space the frame has.
    func groundShadow(of clip: ParsedAnimClip, width: CGFloat, height: CGFloat) -> (size: CGSize, drop: CGFloat) {
        if isFrontArt {
            let w = max(width * 0.44, 18)
            return (CGSize(width: w, height: max(w * 0.34, 6)), height * 0.33)
        }
        let pixel = height / CGFloat(max(clip.frameHeight, 1))
        let sizes = [CGSize(width: 11, height: 5.5), CGSize(width: 20, height: 8.5), CGSize(width: 31, height: 11)]
        let size = sizes[min(max(shadowSize, 0), 2)]
        return (CGSize(width: size.width * pixel, height: size.height * pixel), 5 * pixel)
    }

    func clip(for action: SpriteAction) -> ParsedAnimClip? {
        if let exact = clips[action] { return exact }
        if action == .idle, let walk = clips[.walk] { return walk }
        if action == .hop, let walk = clips[.walk] { return walk }
        if action == .sleep, let idle = clips[.idle] ?? clips[.walk] { return idle }
        return clips.values.first
    }

    var previewImage: NSImage? {
        guard let clip = clip(for: .idle) ?? clip(for: .walk),
              let cg = clip.frame(direction: 0, index: 0) else {
            return nil
        }
        if isFrontArt || hasWideFrames {
            let art = cg.trimmed()
            return NSImage(cgImage: art, size: NSSize(width: art.width, height: art.height))
        }
        return NSImage(cgImage: cg, size: NSSize(width: clip.frameWidth, height: clip.frameHeight))
    }
}

private struct RawAnimMeta {
    var name: String = ""
    var frameWidth: Int = 0
    var frameHeight: Int = 0
    var durations: [Int] = []
    var copyOf: String?
}

private final class AnimDataXMLParser: NSObject, XMLParserDelegate {
    private var anims: [String: RawAnimMeta] = [:]
    private var current: RawAnimMeta?
    private var currentElement: String = ""
    private var buffer: String = ""
    private(set) var shadowSize = 1

    func parse(data: Data) -> [String: RawAnimMeta] {
        anims = [:]
        let parser = XMLParser(data: data)
        parser.delegate = self
        parser.parse()

        // Resolve <CopyOf> chains (up to 4 hops)
        var resolved: [String: RawAnimMeta] = [:]
        for (name, meta) in anims {
            var target = meta
            var hops = 0
            while let copyTarget = target.copyOf, let next = anims[copyTarget], hops < 4 {
                target = next
                hops += 1
            }
            if target.frameWidth > 0 && target.frameHeight > 0 {
                var merged = target
                merged.name = name
                merged.copyOf = (target.name != name) ? target.name : nil
                resolved[name] = merged
            }
        }
        return resolved
    }

    func parser(_ parser: XMLParser, didStartElement elementName: String, namespaceURI: String?, qualifiedName qName: String?, attributes attributeDict: [String: String] = [:]) {
        currentElement = elementName
        buffer = ""
        if elementName == "Anim" {
            current = RawAnimMeta()
        }
    }

    func parser(_ parser: XMLParser, foundCharacters string: String) {
        buffer += string
    }

    func parser(_ parser: XMLParser, didEndElement elementName: String, namespaceURI: String?, qualifiedName qName: String?) {
        let trimmed = buffer.trimmingCharacters(in: .whitespacesAndNewlines)
        switch elementName {
        case "Name":
            current?.name = trimmed
        case "FrameWidth":
            if let v = Int(trimmed) { current?.frameWidth = v }
        case "FrameHeight":
            if let v = Int(trimmed) { current?.frameHeight = v }
        case "Duration":
            if let v = Int(trimmed) { current?.durations.append(v) }
        case "ShadowSize":
            if let v = Int(trimmed) { shadowSize = v }
        case "CopyOf":
            if !trimmed.isEmpty { current?.copyOf = trimmed }
        case "Anim":
            if let c = current, !c.name.isEmpty {
                anims[c.name] = c
            }
            current = nil
        default:
            break
        }
        currentElement = ""
        buffer = ""
    }
}

/// On-demand downloader & disk+memory cache for PMDCollab/SpriteCollab 8-directional sprites.
actor SpriteManager {
    static let shared = SpriteManager()

    private let baseURL = "https://raw.githubusercontent.com/PMDCollab/SpriteCollab/master/sprite"
    private let pokeAPISpriteBase = "https://raw.githubusercontent.com/PokeAPI/sprites/master/sprites"
    private let cacheDir: URL
    private let itemCacheDir: URL
    private let animatedCacheDir: URL
    private let artworkCacheDir: URL
    private var memoryCache: [String: PokemonSpriteSet] = [:]
    private var itemMemoryCache: [ItemSpriteKind: NSImage] = [:]
    private var evoItemMemoryCache: [String: NSImage] = [:]
    private var animatedMemoryCache: [String: AnimatedThumbnail] = [:]
    private var inFlight: [String: Task<PokemonSpriteSet?, Never>] = [:]
    private let session: URLSession

    private init() {
        let appSupport = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask).first!
        let dir = appSupport.appendingPathComponent("PokeRoam/sprites", isDirectory: true)
        let itemDir = appSupport.appendingPathComponent("PokeRoam/items", isDirectory: true)
        let animDir = appSupport.appendingPathComponent("PokeRoam/animated", isDirectory: true)
        let artworkDir = appSupport.appendingPathComponent("PokeRoam/artwork", isDirectory: true)
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        try? FileManager.default.createDirectory(at: itemDir, withIntermediateDirectories: true)
        try? FileManager.default.createDirectory(at: animDir, withIntermediateDirectories: true)
        try? FileManager.default.createDirectory(at: artworkDir, withIntermediateDirectories: true)
        self.cacheDir = dir
        self.itemCacheDir = itemDir
        self.animatedCacheDir = animDir
        self.artworkCacheDir = artworkDir

        let cfg = URLSessionConfiguration.default
        cfg.timeoutIntervalForRequest = 20
        cfg.timeoutIntervalForResource = 45
        cfg.requestCachePolicy = .returnCacheDataElseLoad
        #if DEBUG
        if ProcessInfo.processInfo.environment["MINIGAME_TEST_PART"] == "offline",
           CommandLine.arguments.contains("--minigame-test") {
            cfg.requestCachePolicy = .returnCacheDataDontLoad
        }
        #endif
        self.session = URLSession(configuration: cfg)
    }

    func spriteSet(
        species: PokemonSpecies,
        isShiny: Bool,
        specialForm: PokemonSpecialForm? = nil
    ) async -> PokemonSpriteSet? {
        let customForm = (specialForm?.hasOwnArt == true) ? specialForm : nil
        let useShiny: Bool
        if let customForm {
            useShiny = isShiny && (customForm.shinyPath != nil || customForm.usesFrontArt)
        } else {
            useShiny = isShiny && species.shinyPath != nil
        }
        let formTag = customForm?.formId ?? "base"
        let key = "\(species.dex)-\(formTag)-\(useShiny ? "shiny" : "normal")"

        if let cached = memoryCache[key] {
            return cached
        }
        if let task = inFlight[key] {
            return await task.value
        }

        let task = Task<PokemonSpriteSet?, Never> {
            await self.loadOrDownload(species: species, useShiny: useShiny, customForm: customForm)
        }
        inFlight[key] = task
        let result = await task.value
        inFlight[key] = nil
        // The plain sprite standing in for a missing picture is not kept, so the next load tries again.
        if let result, customForm?.usesFrontArt != true || result.isFrontArt {
            memoryCache[key] = result
        }
        return result
    }

    // Normal party rendering allows a fallback skin. A shiny visitor must have actual shiny frames.
    func hasShinyFrames(_ species: PokemonSpecies) -> Bool {
        guard let path = species.shinyPath else { return false }
        let files = (try? FileManager.default.contentsOfDirectory(atPath: cacheDir.appendingPathComponent(path).path)) ?? []
        return files.contains { $0.hasSuffix("-Anim.png") }
    }

    /// Candidate IDs only. The loader still validates each cached sprite.
    func cachedSpeciesIds() -> Set<Int> {
        let names = (try? FileManager.default.contentsOfDirectory(atPath: cacheDir.path)) ?? []
        return Set(names.compactMap { Int($0) })
    }

    /// Frees a temporary sprite set from memory (desktop event visitors). The disk cache is kept.
    func evict(species: PokemonSpecies, isShiny: Bool) {
        let tag = isShiny && species.shinyPath != nil ? "shiny" : "normal"
        memoryCache["\(species.dex)-base-\(tag)"] = nil
    }

    func previewImage(
        species: PokemonSpecies,
        isShiny: Bool,
        specialForm: PokemonSpecialForm? = nil
    ) async -> NSImage? {
        let set = await spriteSet(species: species, isShiny: isShiny, specialForm: specialForm)
        return set?.previewImage
    }

    /// Loads Gen 5 (BW) animated battle GIF for Gen 1-5 base forms (matching PokeTokenBar),
    /// and seamlessly falls back to PMDCollab multi-frame Idle/Walk sprites for Gen 6-9 & Mega/Gmax.
    func animatedThumbnail(
        species: PokemonSpecies,
        isShiny: Bool,
        specialForm: PokemonSpecialForm? = nil
    ) async -> AnimatedThumbnail? {
        let formTag = (specialForm?.hasOwnArt == true) ? (specialForm?.formId ?? "base") : "base"
        let key = "\(species.id)-\(formTag)-\(isShiny ? "shiny" : "normal")"
        if let cached = animatedMemoryCache[key] {
            return cached
        }

        // 1. Gen 1-5 base forms: fetch official Gen 5 Black/White animated pixel GIF
        if specialForm == nil && species.id <= 649 {
            if let gifAnim = await loadBWAnimatedGIF(speciesId: species.id, isShiny: isShiny) {
                animatedMemoryCache[key] = gifAnim
                return gifAnim
            }
        }

        // 2. Fallback (Gen 6-9, Mega/Gmax, or offline): build animated thumbnail from PMDCollab Idle/Walk frames
        if let set = await spriteSet(species: species, isShiny: isShiny, specialForm: specialForm),
           let clip = set.clip(for: .idle) ?? set.clip(for: .walk),
           clip.frameCount > 0 {
            var imgs: [NSImage] = []
            var durs: [Double] = []
            for i in 0..<clip.frameCount {
                if let cg = clip.frame(direction: 0, index: i) {
                    imgs.append(NSImage(cgImage: cg, size: NSSize(width: clip.frameWidth, height: clip.frameHeight)))
                    durs.append(clip.durationSeconds(at: i))
                }
            }
            if !imgs.isEmpty {
                let anim = AnimatedThumbnail(frames: imgs, durations: durs, totalDuration: durs.reduce(0, +))
                if set.isFrontArt || set.hasWideFrames {
                    animatedMemoryCache[key] = anim.trimmed()
                    return animatedMemoryCache[key]
                }
                if specialForm?.usesFrontArt != true { animatedMemoryCache[key] = anim }
                return anim
            }
        }
        return nil
    }

    private func loadBWAnimatedGIF(speciesId: Int, isShiny: Bool) async -> AnimatedThumbnail? {
        let tag = isShiny ? "shiny" : "normal"
        let local = animatedCacheDir.appendingPathComponent("\(speciesId)_\(tag).gif")
        let fm = FileManager.default
        var gifData: Data?

        if fm.fileExists(atPath: local.path), let d = try? Data(contentsOf: local), !d.isEmpty {
            gifData = d
        } else {
            let subpath = isShiny
                ? "pokemon/versions/generation-v/black-white/animated/shiny/\(speciesId).gif"
                : "pokemon/versions/generation-v/black-white/animated/\(speciesId).gif"
            if let url = URL(string: "\(pokeAPISpriteBase)/\(subpath)") {
                do {
                    let (data, response) = try await session.data(from: url)
                    if let http = response as? HTTPURLResponse, http.statusCode == 200, !data.isEmpty {
                        try? data.write(to: local, options: .atomic)
                        gifData = data
                    }
                } catch {
                    gifData = nil
                }
            }
        }

        guard let gifData,
              let source = CGImageSourceCreateWithData(gifData as CFData, nil) else {
            return nil
        }
        let count = CGImageSourceGetCount(source)
        guard count > 0 else { return nil }

        var imgs: [NSImage] = []
        var durs: [Double] = []
        imgs.reserveCapacity(count)
        durs.reserveCapacity(count)

        for i in 0..<count {
            guard let cg = CGImageSourceCreateImageAtIndex(source, i, nil) else { continue }
            var delay = 0.08
            if let props = CGImageSourceCopyPropertiesAtIndex(source, i, nil) as? [CFString: Any],
               let gifDict = props[kCGImagePropertyGIFDictionary] as? [CFString: Any] {
                if let unclamped = gifDict[kCGImagePropertyGIFUnclampedDelayTime] as? Double, unclamped > 0 {
                    delay = unclamped
                } else if let clamped = gifDict[kCGImagePropertyGIFDelayTime] as? Double, clamped > 0 {
                    delay = clamped
                }
            }
            imgs.append(NSImage(cgImage: cg, size: NSSize(width: cg.width, height: cg.height)))
            durs.append(max(delay, 0.05))
        }
        guard !imgs.isEmpty else { return nil }
        return AnimatedThumbnail(frames: imgs, durations: durs, totalDuration: durs.reduce(0, +))
    }

    func itemImage(kind: ItemSpriteKind) async -> NSImage? {
        if let cached = itemMemoryCache[kind] {
            return cached
        }
        if kind == .gimmighoulCoin {
            if let bundled = Self.loadBundledGimmighoulCoin() ?? Self.makeGimmighoulCoinImage() {
                itemMemoryCache[kind] = bundled
                return bundled
            }
        }
        let local = itemCacheDir.appendingPathComponent("\(kind.rawValue).png")
        let fm = FileManager.default
        var imgData: Data?
        if fm.fileExists(atPath: local.path), let d = try? Data(contentsOf: local), !d.isEmpty {
            imgData = d
        } else if let url = URL(string: "\(pokeAPISpriteBase)/\(kind.remoteRelativePath)") {
            do {
                let (data, response) = try await session.data(from: url)
                if let http = response as? HTTPURLResponse, http.statusCode == 200, !data.isEmpty {
                    try? data.write(to: local, options: .atomic)
                    imgData = data
                }
            } catch {
                return nil
            }
        }
        guard let imgData,
              let source = CGImageSourceCreateWithData(imgData as CFData, nil),
              let rawCG = CGImageSourceCreateImageAtIndex(source, 0, nil) else {
            return nil
        }
        let processed = Self.processItemCGImage(rawCG, stripWhiteHalo: kind == .maxSoup)
        let nsImg = NSImage(cgImage: processed, size: NSSize(width: processed.width, height: processed.height))
        itemMemoryCache[kind] = nsImg
        return nsImg
    }

    /// The pictures of these items have another name.
    private static let itemPictures = [
        "n-solarizer": "n-solarizer--merge", "n-lunarizer": "n-lunarizer--merge", "ultranecrozium-z": "ultranecrozium-z--bag",
        "meteorite-normal": "meteorite", "meteorite-attack": "meteorite", "meteorite-defense": "meteorite", "meteorite-speed": "meteorite",
    ]

    func evoItemImage(slug: String) async -> NSImage? {
        if let cached = evoItemMemoryCache[slug] {
            return cached
        }
        let local = itemCacheDir.appendingPathComponent("evo_\(slug).png")
        let fm = FileManager.default
        var imgData: Data?
        if fm.fileExists(atPath: local.path), let d = try? Data(contentsOf: local), !d.isEmpty {
            imgData = d
        } else if let url = URL(string: "\(pokeAPISpriteBase)/items/\(Self.itemPictures[slug] ?? slug).png") {
            do {
                let (data, response) = try await session.data(from: url)
                if let http = response as? HTTPURLResponse, http.statusCode == 200, !data.isEmpty {
                    try? data.write(to: local, options: .atomic)
                    imgData = data
                }
            } catch {
                return nil
            }
        }
        guard let imgData,
              let source = CGImageSourceCreateWithData(imgData as CFData, nil),
              let rawCG = CGImageSourceCreateImageAtIndex(source, 0, nil) else {
            return nil
        }
        let gen8HaloSlugs: Set<String> = ["strawberry-sweet", "tart-apple", "sweet-apple", "cracked-pot", "reins-of-unity", "rusted-sword", "rusted-shield"]
        let processed = Self.processItemCGImage(rawCG, stripWhiteHalo: gen8HaloSlugs.contains(slug))
        let nsImg = NSImage(cgImage: processed, size: NSSize(width: processed.width, height: processed.height))
        evoItemMemoryCache[slug] = nsImg
        return nsImg
    }

    /// Strips outer 1px white sticker halo (e.g. Gen 8 max-mushrooms) and trims excess transparent padding
    /// so all item icons (including pokemon/egg.png) appear at a balanced, uniform visual size.
    private static func processItemCGImage(_ img: CGImage, stripWhiteHalo: Bool) -> CGImage {
        let w = img.width
        let h = img.height
        guard w > 2, h > 2 else { return img }

        var buf = [UInt8](repeating: 0, count: w * h * 4)
        let cs = CGColorSpaceCreateDeviceRGB()
        guard let ctx = CGContext(
            data: &buf,
            width: w,
            height: h,
            bitsPerComponent: 8,
            bytesPerRow: w * 4,
            space: cs,
            bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue
        ) else {
            return img
        }
        ctx.draw(img, in: CGRect(x: 0, y: 0, width: w, height: h))

        if stripWhiteHalo {
            var visited = [Bool](repeating: false, count: w * h)
            var queue: [Int] = []
            queue.reserveCapacity((w + h) * 2)
            for x in 0..<w {
                let top = x
                let bot = (h - 1) * w + x
                if !visited[top] { visited[top] = true; queue.append(top) }
                if !visited[bot] { visited[bot] = true; queue.append(bot) }
            }
            for y in 0..<h {
                let left = y * w
                let right = y * w + (w - 1)
                if !visited[left] { visited[left] = true; queue.append(left) }
                if !visited[right] { visited[right] = true; queue.append(right) }
            }
            var head = 0
            while head < queue.count {
                let cur = queue[head]
                head += 1
                let o = cur * 4
                let r = Int(buf[o]), g = Int(buf[o + 1]), b = Int(buf[o + 2]), a = Int(buf[o + 3])
                let removable = (a < 40) || (r >= 215 && g >= 190 && b >= 195)
                guard removable else { continue }
                buf[o] = 0; buf[o + 1] = 0; buf[o + 2] = 0; buf[o + 3] = 0
                let x = cur % w
                let y = cur / w
                // Around a corner only pure white belongs to the halo, the rest may be a highlight of the item
                let corners = [(x - 1, y - 1), (x + 1, y - 1), (x - 1, y + 1), (x + 1, y + 1)].filter { nx, ny in
                    guard nx >= 0, nx < w, ny >= 0, ny < h else { return false }
                    let n = (ny * w + nx) * 4
                    return min(buf[n], buf[n + 1], buf[n + 2]) >= 250
                }
                let neighbors = [(x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)] + corners
                for (nx, ny) in neighbors where nx >= 0 && nx < w && ny >= 0 && ny < h {
                    let ni = ny * w + nx
                    if !visited[ni] {
                        visited[ni] = true
                        queue.append(ni)
                    }
                }
            }
        }

        // Trim transparent padding down to tight bounding box (+1px breathing room)
        var minX = w, minY = h, maxX = -1, maxY = -1
        for y in 0..<h {
            for x in 0..<w {
                if buf[(y * w + x) * 4 + 3] > 16 {
                    if x < minX { minX = x }
                    if y < minY { minY = y }
                    if x > maxX { maxX = x }
                    if y > maxY { maxY = y }
                }
            }
        }
        guard maxX >= minX, maxY >= minY, let updated = ctx.makeImage() else {
            return img
        }
        let pad = 1
        let cx = max(0, minX - pad)
        let cy = max(0, minY - pad)
        let cw = min(w - cx, (maxX - minX + 1) + pad * 2)
        let ch = min(h - cy, (maxY - minY + 1) + pad * 2)
        return updated.cropping(to: CGRect(x: cx, y: cy, width: cw, height: ch)) ?? updated
    }

    private static func loadBundledGimmighoulCoin() -> NSImage? {
        let candidates: [URL?] = [
            Bundle.main.url(forResource: "gimmighoul_coin", withExtension: "png"),
            Bundle.main.url(forResource: "gimmighoul_coin", withExtension: "png", subdirectory: "Resources"),
            Bundle.main.resourceURL?.appendingPathComponent("PokeRoam_PokeRoam.bundle/gimmighoul_coin.png"),
        ]
        for case let url? in candidates {
            if let img = NSImage(contentsOf: url) {
                return img
            }
        }
        return nil
    }

    /// Hand-crafted 24x24 pixel-art Gimmighoul Coin (replaces PokéAPI's generic SV material bag icon).
    private static func makeGimmighoulCoinImage() -> NSImage? {
        let grid = [
            "........kkkkkkkk........",
            ".....kkkhhyyyyyggkk.....",
            "....khyyybybybyyggdk....",
            "...khyybbbbbbbbbbggdk...",
            "..khyybggggggggggbddgk..",
            ".khyybggggbbbbggggbddgk.",
            ".kyybgggbbggggbbgggbddk.",
            "khybgggbggggggggbgggbddk",
            "kyybgbggbbbbbbbbggbgbddk",
            "kyybbbbyybyyybyybbbbdddk",
            "kyybbyhhybhhhybyhybbdddk",
            "kyybbyhyybhhhybyyybbdddk",
            "kyybbyyyybyyyybyyybbdddk",
            "kyybbbbyybyyybyybbbbdddk",
            "kgybgbggbbbbbbbbggbgbddk",
            "kgybgggbggggggggbgggbddk",
            ".kgybgggbbggggbbgggbddk.",
            ".kggybggggbbbbggggbddgk.",
            "..kggybggggggggggbddgk..",
            "...kggdbbbbbbbbbbddgk...",
            "....kggdbdbdbdddddgk....",
            ".....kkkddddddddkkk.....",
            "........kkkkkkkk........",
            "........................",
        ]
        let palette: [Character: (UInt8, UInt8, UInt8, UInt8)] = [
            ".": (0, 0, 0, 0),
            "k": (58, 38, 22, 255),
            "b": (136, 94, 24, 255),
            "d": (188, 138, 22, 255),
            "g": (236, 194, 44, 255),
            "y": (252, 228, 88, 255),
            "h": (255, 250, 190, 255),
        ]
        let w = 24, h = 24
        var pixels = [UInt8](repeating: 0, count: w * h * 4)
        for (y, row) in grid.enumerated() {
            for (x, ch) in row.enumerated() {
                let c = palette[ch] ?? (0, 0, 0, 0)
                let offset = (y * w + x) * 4
                pixels[offset] = c.0
                pixels[offset + 1] = c.1
                pixels[offset + 2] = c.2
                pixels[offset + 3] = c.3
            }
        }
        let data = Data(pixels)
        guard let provider = CGDataProvider(data: data as CFData),
              let cg = CGImage(
                width: w,
                height: h,
                bitsPerComponent: 8,
                bitsPerPixel: 32,
                bytesPerRow: w * 4,
                space: CGColorSpaceCreateDeviceRGB(),
                bitmapInfo: CGBitmapInfo(rawValue: CGImageAlphaInfo.premultipliedLast.rawValue),
                provider: provider,
                decode: nil,
                shouldInterpolate: false,
                intent: .defaultIntent
              ) else {
            return nil
        }
        return NSImage(cgImage: cg, size: NSSize(width: w, height: h))
    }

    private func loadOrDownload(
        species: PokemonSpecies,
        useShiny: Bool,
        customForm: PokemonSpecialForm?
    ) async -> PokemonSpriteSet? {
        if let customForm, customForm.usesFrontArt, let artId = customForm.frontSpriteId {
            if let clips = FrontArt.bundledClips(speciesId: species.id, form: customForm, shiny: useShiny) {
                return PokemonSpriteSet(speciesId: species.id, isShiny: useShiny, clips: clips, isFrontArt: true)
            }
            if let picture = await loadFrontPicture(id: artId, shiny: useShiny) {
                return PokemonSpriteSet(
                    speciesId: species.id, isShiny: useShiny, clips: FrontArt.clips(from: picture, kind: customForm.kind),
                    isFrontArt: true
                )
            }
            let plain = await loadOrDownload(species: species, useShiny: useShiny && species.shinyPath != nil, customForm: nil)
            return plain?.glowing(customForm.kind)
        }
        let primaryPath: String
        let fallbackPath: String
        if let customForm, let formSpritePath = customForm.spritePath {
            primaryPath = (useShiny ? customForm.shinyPath : nil) ?? formSpritePath
            fallbackPath = formSpritePath
        } else {
            primaryPath = (useShiny ? species.shinyPath : nil) ?? species.dex
            fallbackPath = species.dex
        }

        var xmlData = await fetchCachedFile(remoteSubpath: "\(primaryPath)/AnimData.xml")
        if xmlData == nil && primaryPath != fallbackPath {
            xmlData = await fetchCachedFile(remoteSubpath: "\(fallbackPath)/AnimData.xml")
        }
        if xmlData == nil && fallbackPath != species.dex {
            xmlData = await fetchCachedFile(remoteSubpath: "\(species.dex)/AnimData.xml")
        }

        guard let xmlData else { return nil }
        let parser = AnimDataXMLParser()
        let animMetas = parser.parse(data: xmlData)
        guard !animMetas.isEmpty else { return nil }

        var clips: [SpriteAction: ParsedAnimClip] = [:]
        for action in SpriteAction.allCases {
            guard let meta = animMetas[action.rawValue] else { continue }
            let sourceName = meta.copyOf ?? meta.name
            let pngName = "\(sourceName)-Anim.png"

            var pngData = await fetchCachedFile(remoteSubpath: "\(primaryPath)/\(pngName)")
            if pngData == nil && primaryPath != fallbackPath {
                pngData = await fetchCachedFile(remoteSubpath: "\(fallbackPath)/\(pngName)")
            }
            if pngData == nil && fallbackPath != species.dex {
                pngData = await fetchCachedFile(remoteSubpath: "\(species.dex)/\(pngName)")
            }

            guard let pngData,
                  let clip = sliceSpriteSheet(pngData: pngData, meta: meta) else {
                continue
            }
            clips[action] = clip
        }

        // If Walk/Idle weren't found under exact names, try whatever first valid animation exists
        if clips.isEmpty {
            for (name, meta) in animMetas where meta.copyOf == nil {
                if let pngData = await fetchCachedFile(remoteSubpath: "\(primaryPath)/\(name)-Anim.png"),
                   let clip = sliceSpriteSheet(pngData: pngData, meta: meta) {
                    clips[.walk] = clip
                    break
                }
            }
        }

        guard !clips.isEmpty else { return nil }
        let set = PokemonSpriteSet(
            speciesId: species.id, isShiny: useShiny, clips: clips, hasWideFrames: customForm?.kind.isPowerUp == false, shadowSize: parser.shadowSize
        )
        return customForm.map { set.glowing($0.kind) } ?? set
    }

    private func loadFrontPicture(id: Int, shiny: Bool) async -> CGImage? {
        await picture(
            cached: animatedCacheDir.appendingPathComponent("front_\(id)_\(shiny ? "shiny" : "normal").png"),
            remotePath: "pokemon/\(shiny ? "shiny/" : "")\(id).png"
        )
    }

    /// Official artwork without its empty border, for the back of the card on a detail page.
    /// It is only downloaded when a page is opened, and kept on disk after that.
    func officialArtwork(species: PokemonSpecies, isShiny: Bool, specialForm: PokemonSpecialForm?) async -> NSImage? {
        guard let id = specialForm == nil ? species.id : specialForm?.artworkId else { return nil }
        let art = await picture(
            cached: artworkCacheDir.appendingPathComponent("\(id)_\(isShiny ? "shiny" : "normal").png"),
            remotePath: "pokemon/other/official-artwork/\(isShiny ? "shiny/" : "")\(id).png"
        )
        return art.map { $0.trimmed() }.map { NSImage(cgImage: $0, size: NSSize(width: $0.width, height: $0.height)) }
    }

    /// A PokéAPI picture from the disk, or downloaded and kept if it is a readable image.
    private func picture(cached local: URL, remotePath: String) async -> CGImage? {
        func decoded(_ data: Data) -> CGImage? {
            CGImageSourceCreateWithData(data as CFData, nil).flatMap { CGImageSourceCreateImageAtIndex($0, 0, nil) }
        }
        if let data = try? Data(contentsOf: local), let image = decoded(data) { return image }
        guard let url = URL(string: "\(pokeAPISpriteBase)/\(remotePath)"),
              let (body, response) = try? await session.data(from: url),
              (response as? HTTPURLResponse)?.statusCode == 200, let image = decoded(body) else { return nil }
        try? body.write(to: local, options: .atomic)
        return image
    }

    private func fetchCachedFile(remoteSubpath: String) async -> Data? {
        let safeLocal = cacheDir.appendingPathComponent(remoteSubpath)
        let fm = FileManager.default
        if fm.fileExists(atPath: safeLocal.path),
           let data = try? Data(contentsOf: safeLocal),
           !data.isEmpty {
            return data
        }

        // Avoid hammering GitHub for known 404 files in the same session
        let marker404 = cacheDir.appendingPathComponent(remoteSubpath + ".404")
        if fm.fileExists(atPath: marker404.path) {
            return nil
        }

        guard let url = URL(string: "\(baseURL)/\(remoteSubpath)") else { return nil }
        do {
            let (data, response) = try await session.data(from: url)
            guard let http = response as? HTTPURLResponse else { return nil }
            if http.statusCode == 404 {
                try? fm.createDirectory(at: marker404.deletingLastPathComponent(), withIntermediateDirectories: true)
                try? Data().write(to: marker404)
                return nil
            }
            guard http.statusCode == 200, !data.isEmpty else { return nil }
            try? fm.createDirectory(at: safeLocal.deletingLastPathComponent(), withIntermediateDirectories: true)
            try? data.write(to: safeLocal, options: .atomic)
            return data
        } catch {
            return nil
        }
    }

    private func sliceSpriteSheet(pngData: Data, meta: RawAnimMeta) -> ParsedAnimClip? {
        guard let source = CGImageSourceCreateWithData(pngData as CFData, nil),
              let sheet = CGImageSourceCreateImageAtIndex(source, 0, nil) else {
            return nil
        }

        let fw = meta.frameWidth
        let fh = meta.frameHeight
        guard fw > 0, fh > 0, sheet.width >= fw, sheet.height >= fh else { return nil }

        let cols = max(1, sheet.width / fw)
        let rows = max(1, sheet.height / fh)
        let expectedCols = meta.durations.isEmpty ? cols : min(cols, meta.durations.count)

        var frames: [[CGImage]] = []
        frames.reserveCapacity(rows)

        for r in 0..<rows {
            var rowFrames: [CGImage] = []
            rowFrames.reserveCapacity(expectedCols)
            for c in 0..<expectedCols {
                let rect = CGRect(x: c * fw, y: r * fh, width: fw, height: fh)
                if let cropped = sheet.cropping(to: rect) {
                    rowFrames.append(cropped)
                }
            }
            if !rowFrames.isEmpty {
                frames.append(rowFrames)
            }
        }

        guard !frames.isEmpty else { return nil }
        return ParsedAnimClip(
            name: meta.name,
            frameWidth: fw,
            frameHeight: fh,
            durations: meta.durations.isEmpty ? Array(repeating: 8, count: expectedCols) : meta.durations,
            frames: frames
        )
    }
}
