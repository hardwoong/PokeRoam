import Foundation

/// Decides when the next desktop event is ready. A ready event waits until the user starts it, so time spent
/// away from the computer or in other apps neither loses an event nor piles several up.
struct EventScheduler {
    private(set) var dueAt: TimeInterval
    private var frequency: EventFrequency

    init(now: TimeInterval, frequency: EventFrequency) {
        self.frequency = frequency
        self.dueAt = now + Double.random(in: MiniGameConfig.eventInterval(frequency))
    }

    mutating func scheduleNext(now: TimeInterval) {
        dueAt = now + Double.random(in: MiniGameConfig.eventInterval(frequency))
    }

    /// Nothing could be shown, for example without a connection.
    mutating func retry(now: TimeInterval) {
        dueAt = now + Double.random(in: 30...60)
    }

    /// A new frequency starts a new wait, unless an event is ready already.
    mutating func isDue(now: TimeInterval, frequency: EventFrequency) -> Bool {
        if frequency != self.frequency {
            self.frequency = frequency
            if now < dueAt { scheduleNext(now: now) }
        }
        return now >= dueAt
    }
}
