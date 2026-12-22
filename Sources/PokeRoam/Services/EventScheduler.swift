import Foundation

/// Decides when the next desktop event may fire. Pure timing logic without UI, driven by the overlay loop.
///
/// At most one event is ever pending, so sleeping, locking the screen or leaving the Mac idle never piles
/// events up. The clock is `CACurrentMediaTime`, which does not advance while the Mac sleeps.
struct EventScheduler {
    enum Readiness {
        case ready
        /// Covered desktop, full-screen app, running mini-game, drag and so on: try again shortly.
        case blocked
        /// Locked screen or no input for a while: wait for the user, then add a fresh grace period.
        case away
    }

    private(set) var nextFireAt: TimeInterval
    private var frequency: EventFrequency
    private var wasAway = false

    init(now: TimeInterval, frequency: EventFrequency) {
        self.frequency = frequency
        self.nextFireAt = now + Double.random(in: MiniGameConfig.eventInterval(frequency))
    }

    mutating func scheduleNext(now: TimeInterval) {
        nextFireAt = now + Double.random(in: MiniGameConfig.eventInterval(frequency))
    }

    mutating func retry(now: TimeInterval) {
        nextFireAt = now + Double.random(in: 30...60)
    }

    /// Called after wake, unlock or boss key so nothing fires the moment the user returns.
    mutating func holdOff(now: TimeInterval) {
        nextFireAt = max(nextFireAt, now + Double.random(in: MiniGameConfig.returnGrace))
    }

    /// Returns true when an event should start now. `readiness` is only evaluated when an event is due.
    mutating func poll(now: TimeInterval, frequency: EventFrequency, readiness: () -> Readiness) -> Bool {
        if frequency != self.frequency {
            self.frequency = frequency
            scheduleNext(now: now)
        }
        guard now >= nextFireAt else { return false }
        switch readiness() {
        case .away:
            wasAway = true
            nextFireAt = now + Double.random(in: MiniGameConfig.blockedRetry)
            return false
        case .blocked:
            nextFireAt = now + Double.random(in: MiniGameConfig.blockedRetry)
            return false
        case .ready:
            if wasAway {
                wasAway = false
                nextFireAt = now + Double.random(in: MiniGameConfig.returnGrace)
                return false
            }
            scheduleNext(now: now)
            return true
        }
    }
}
