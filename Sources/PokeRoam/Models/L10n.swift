import Foundation

enum AppLanguage: String, Codable, CaseIterable, Identifiable {
    case system
    case ko
    case en

    var id: String { rawValue }

    var displayLabel: String {
        switch self {
        case .system: return L("자동", "Auto")
        case .ko: return "한국어"
        case .en: return "English"
        }
    }
}

enum L10n {
    nonisolated(unsafe) static var currentLanguage: AppLanguage = .system

    static var isEnglish: Bool {
        switch currentLanguage {
        case .ko: return false
        case .en: return true
        case .system:
            let preferred = Locale.preferredLanguages.first?.lowercased() ?? "en"
            return !preferred.hasPrefix("ko")
        }
    }
}

@inline(__always)
func L(_ ko: String, _ en: String) -> String {
    L10n.isEnglish ? en : ko
}
