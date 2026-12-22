import AppKit

/// The in-app guide. `Resources/guide/guide.json` is shared with the Windows version.
struct GuideSection: Decodable, Identifiable {
    struct Item: Decodable {
        var ko: String?
        var en: String?
        var valueKo: String?
        var valueEn: String?
        /// Picture next to the text, or across the page when there is no text.
        var image: String?
        /// "mac" or "windows"; without it the item is shown on both.
        var os: String?
        /// "expeditions" draws the current destinations instead of written text.
        var live: String?

        var text: String? { ko.map { L($0, en ?? $0) } }
        var value: String? { valueKo.map { L($0, valueEn ?? $0) } }
    }

    let id: String
    let icon: String
    let titleKo: String
    let titleEn: String
    let summaryKo: String
    let summaryEn: String
    private let items: [Item]

    var title: String { L(titleKo, titleEn) }
    var summary: String { L(summaryKo, summaryEn) }
    var macItems: [Item] { items.filter { $0.os != "windows" } }
}

enum GuideBook {
    static var webURL: URL {
        URL(string: "https://github.com/hardwoong/PokeRoam/blob/main/docs/" + L("GUIDE.md", "GUIDE.en.md"))!
    }

    /// Read the first time the guide opens, not at launch.
    static let sections: [GuideSection] = file("guide.json")
        .flatMap { try? Data(contentsOf: $0) }
        .flatMap { try? JSONDecoder().decode([GuideSection].self, from: $0) } ?? []

    private static var pictures: [String: NSImage] = [:]

    static func picture(_ name: String) -> NSImage? {
        if let known = pictures[name] { return known }
        let image = file("\(name).png").flatMap { NSImage(contentsOf: $0) }
        pictures[name] = image
        return image
    }

    private static func file(_ name: String) -> URL? {
        let spm = Bundle.main.resourceURL.flatMap { Bundle(url: $0.appendingPathComponent("PokeRoam_PokeRoam.bundle")) }
        return [spm, Bundle.main].compactMap { $0?.url(forResource: name, withExtension: nil, subdirectory: "guide") }.first
    }
}
