import AppKit
import QuartzCore

/// A desktop event or mini-game that lives on the overlay for a while.
/// It is stepped by the overlay loop, so there are no timers of its own to leak.
@MainActor
protocol OverlaySession: AnyObject {
    var isFinished: Bool { get }
    func step(now: TimeInterval, dt: TimeInterval, mouse: CGPoint)
    /// Whether the overlay should catch the mouse here instead of passing clicks to the desktop.
    func wantsMouse(at point: CGPoint) -> Bool
    func mouseDown(at point: CGPoint, now: TimeInterval) -> CanvasMouseResult
    func mouseDragged(to point: CGPoint)
    func mouseUp(at point: CGPoint)
    func keyDown(_ keyCode: UInt16, now: TimeInterval) -> Bool
    /// Removes every layer and gives reserved Pokémon back. Must be safe to call more than once.
    func tearDown()
}

extension OverlaySession {
    func mouseDragged(to point: CGPoint) {}
    func mouseUp(at point: CGPoint) {}
    func keyDown(_ keyCode: UInt16, now: TimeInterval) -> Bool { false }
}

/// A random event. It is shown above app windows, where a click that just misses it could press something else.
@MainActor
protocol DesktopEvent: OverlaySession {
    /// Where the Pokémon or thing to click is, or nil once it cannot be clicked any more.
    var target: CGPoint? { get }
}

extension DesktopEvent {
    /// The overlay keeps clicks around the target to itself.
    func shields(_ point: CGPoint) -> Bool {
        target.map { hypot($0.x - point.x, $0.y - point.y) < CGFloat(MiniGameConfig.eventShieldRadius) } ?? false
    }
}

/// Sprites needed by a session, loaded before anything becomes visible.
@MainActor
enum EventSprites {
    static func load(_ speciesId: Int, isShiny: Bool = false) async -> (PokemonSpecies, PokemonSpriteSet)? {
        guard let species = PokemonCatalog.shared.species(id: speciesId),
              let set = await SpriteManager.shared.spriteSet(species: species, isShiny: isShiny) else { return nil }
        return (species, set)
    }

    /// Drops temporary sprites from memory again (the disk cache stays), unless the party uses the species.
    static func unload(_ sets: [PokemonSpriteSet], stage: RoamingOverlayController) {
        let inUse = stage.roamingSpeciesIds
        for set in sets where !inUse.contains(set.speciesId) {
            guard let species = PokemonCatalog.shared.species(id: set.speciesId) else { continue }
            Task { await SpriteManager.shared.evict(species: species, isShiny: set.isShiny) }
        }
    }
}

func easeOut(_ t: Double) -> CGFloat {
    let c = min(max(t, 0), 1)
    return CGFloat(1 - (1 - c) * (1 - c))
}
