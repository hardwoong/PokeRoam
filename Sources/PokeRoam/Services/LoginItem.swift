import Security
import ServiceManagement

/// Opens the app when the user logs in. macOS keeps the list of these apps and the user can change it in System Settings
/// too, so the checkbox shows what macOS says and not a saved value.
@MainActor
final class LoginItem: ObservableObject {
    static let shared = LoginItem()

    enum Status: Equatable {
        case off, on
        /// Switched off in System Settings, where only the user can switch it on again.
        case blocked
        /// Not opened from an app that stays where it is, for example straight out of the Downloads folder.
        case wrongPlace
        case failed
    }

    /// The parts that belong to macOS. Tests use their own.
    struct System {
        var status: () -> SMAppService.Status = { SMAppService.mainApp.status }
        var register: () throws -> Void = { try SMAppService.mainApp.register() }
        var unregister: () throws -> Void = { try SMAppService.mainApp.unregister() }
        var openSettings: () -> Void = { SMAppService.openSystemSettingsLoginItems() }
        var app: () -> URL = { Bundle.main.bundleURL }
        var build: () -> String = { LoginItem.signature() ?? "unsigned" }
    }

    @Published private(set) var status: Status = .off
    var system = System()

    private init() {}

    func refresh() {
        let app = system.app()
        guard app.pathExtension == "app", !app.path.contains("/AppTranslocation/") else {
            status = .wrongPlace
            return
        }
        switch system.status() {
        case .enabled: status = .on
        case .requiresApproval: status = .blocked
        default: status = .off  // An app that was never on the list is "not found"
        }
    }

    func set(_ on: Bool) {
        refresh()
        guard status != .wrongPlace else { return }
        do {
            try on ? system.register() : system.unregister()
        } catch {
            NSLog("PokeRoam login item failed: \(error)")
        }
        refresh()
        remember()
        if on && status == .off { status = .failed }
        if on && status == .blocked { system.openSettings() }
    }

    /// At launch. macOS can lose an app whose code changed, which every update does. Then it goes back on the list.
    /// If it is gone although nothing changed, the user took it off.
    func keepAfterUpdate() {
        let build = GameStore.shared.state.settings.loginItemBuild
        guard !build.isEmpty else { return }
        refresh()
        if status == .off && build != system.build() {
            set(true)
        } else if status != .wrongPlace {
            remember()
        }
    }

    private func remember() {
        let build = status == .on ? system.build() : ""
        guard GameStore.shared.state.settings.loginItemBuild != build else { return }
        GameStore.shared.state.settings.loginItemBuild = build
        GameStore.shared.saveNow()
    }

    /// The hash macOS tells one build of the app from another by.
    private nonisolated static func signature() -> String? {
        var code: SecCode?, file: SecStaticCode?, info: CFDictionary?
        guard SecCodeCopySelf([], &code) == errSecSuccess, let code,
              SecCodeCopyStaticCode(code, [], &file) == errSecSuccess, let file,
              SecCodeCopySigningInformation(file, [], &info) == errSecSuccess,
              let hash = (info as? [String: Any])?[kSecCodeInfoUnique as String] as? Data else { return nil }
        return hash.map { String(format: "%02x", $0) }.joined()
    }
}
