import AppKit
import CryptoKit
import Security

/// Replaces the app with a newer release from GitHub and opens it again.
///
/// The download has to match the checksum GitHub lists for the file, and the app inside it has to be this app, intact
/// and in the promised version. Only then the two trade places. Until that moment nothing is changed, so a failed
/// update leaves the running app as it was.
@MainActor
final class AppUpdater: ObservableObject {
    static let shared = AppUpdater()
    static let releasePage = URL(string: "https://github.com/hardwoong/PokeRoam/releases/latest")!

    /// `ready`: the automatic update is downloaded and waits until nobody uses the app.
    enum Step: Equatable { case idle, working, ready, failed(Failure) }

    enum Failure: Error, Equatable {
        /// The app runs from a place where it cannot be replaced, for example straight out of the Downloads folder.
        case wrongPlace
        case noRelease
        case badDownload
        case badApp
        case notReplaced
    }

    #if DEBUG
    @Published var step: Step = .idle
    /// Where the tests keep their releases instead of GitHub, and the app they replace.
    static var testAPI: URL?
    static var testApp: URL?
    static var calmCheck: TimeInterval = 5
    #else
    @Published private(set) var step: Step = .idle
    private static let calmCheck: TimeInterval = 5
    #endif

    /// Set by the app: true while the menu is open, a game runs and so on. A restart would interrupt the user then.
    var isBusy: () -> Bool = { false }
    private var restartsNow = false
    private var retryAt = Date.distantPast

    private init() {}

    private static var app: URL {
        #if DEBUG
        if let testApp { return testApp }
        #endif
        return Bundle.main.bundleURL
    }

    /// The button: updates and restarts. After a failure it opens the download page, and the next click tries again.
    func update(to version: String) {
        switch step {
        case .working:
            return
        case .ready:
            restartsNow = true
        case .failed:
            step = .idle
            NSWorkspace.shared.open(Self.releasePage)
        case .idle:
            start(version, automatic: false)
        }
    }

    /// The checkbox in the settings: does the same alone, at a moment when nobody uses the app. It restarts only once
    /// for a version. If the old app comes back because the new one cannot open, the rest is up to the button.
    func updateIfAutomatic(to version: String) {
        let settings = GameStore.shared.state.settings
        guard settings.autoUpdate, settings.autoUpdatedTo != version, step == .idle, Date() >= retryAt else { return }
        #if DEBUG
        guard Self.testAPI != nil || !GameStore.isIsolatedDevRun else { return }
        #endif
        start(version, automatic: true)
    }

    private func start(_ version: String, automatic: Bool) {
        step = .working
        restartsNow = false
        Task {
            do {
                let app = try Self.replaceableApp(Self.app)
                let fresh = try await Self.prepare(version, nextTo: app)
                if automatic {
                    guard await waitForCalm(version) else {
                        try? FileManager.default.removeItem(at: fresh.deletingLastPathComponent())
                        step = .idle
                        return
                    }
                }
                try Self.swap(fresh, app)
                if automatic {
                    GameStore.shared.state.settings.autoUpdatedTo = version
                    GameStore.shared.saveNow()
                }
                try Self.reopen(app, old: fresh)
                NSApp.terminate(nil)
            } catch {
                NSLog("PokeRoam update failed: \(error)")
                let failure = error as? Failure ?? .badDownload
                if automatic && !restartsNow && failure != .wrongPlace {
                    // Nobody asked for it right now, so there is nothing to report. The button is still there.
                    retryAt = Date().addingTimeInterval(3_600)
                    step = .idle
                } else {
                    step = .failed(failure)
                }
            }
        }
    }

    /// Returns false when the update is off the table: switched off, or an even newer version came out.
    private func waitForCalm(_ version: String) async -> Bool {
        step = .ready
        var wasCalm = false
        while !restartsNow {
            guard GameStore.shared.state.settings.autoUpdate,
                  GameStore.shared.availableUpdate?.version == version else { return false }
            let isCalm = !isBusy()
            if isCalm && wasCalm { return true }
            wasCalm = isCalm
            try? await Task.sleep(nanoseconds: UInt64(Self.calmCheck * 1_000_000_000))
        }
        return true
    }

    // MARK: Steps

    /// macOS runs an app that was never moved out of Downloads from a hidden read-only copy.
    nonisolated static func replaceableApp(_ app: URL) throws -> URL {
        let files = FileManager.default
        guard app.pathExtension == "app", !app.path.contains("/AppTranslocation/"),
              files.isWritableFile(atPath: app.path),
              files.isWritableFile(atPath: app.deletingLastPathComponent().path) else { throw Failure.wrongPlace }
        return app
    }

    /// Downloads the release and checks it. Returns the new app, in a folder of its own.
    nonisolated static func prepare(_ version: String, nextTo app: URL) async throws -> URL {
        let zip = try await download(version)
        defer { try? FileManager.default.removeItem(at: zip) }
        // A folder on the same disk, so that the apps can trade places in one step
        let folder = try FileManager.default.url(
            for: .itemReplacementDirectory, in: .userDomainMask, appropriateFor: app, create: true
        )
        do {
            let fresh = folder.appendingPathComponent("PokeRoam.app")
            try unpack(zip, into: folder)
            try verify(fresh, version: version)
            return fresh
        } catch {
            try? FileManager.default.removeItem(at: folder)
            throw error
        }
    }

    /// The new app takes the place of `app`, which is then where the new one was.
    nonisolated static func swap(_ fresh: URL, _ app: URL) throws {
        guard renamex_np(fresh.path, app.path, UInt32(RENAME_SWAP)) == 0 else {
            try? FileManager.default.removeItem(at: fresh.deletingLastPathComponent())
            throw Failure.notReplaced
        }
    }

    private struct Release: Decodable {
        struct Asset: Decodable {
            let name: String
            let digest: String?
            let browser_download_url: URL
        }
        let assets: [Asset]
    }

    private nonisolated static func download(_ version: String) async throws -> URL {
        var api = URL(string: "https://api.github.com/repos/hardwoong/PokeRoam/releases/tags")!
        var host = "github.com", scheme = "https"
        #if DEBUG
        if let test = await testAPI { (api, host, scheme) = (test, "127.0.0.1", "http") }
        #endif
        var request = URLRequest(url: api.appendingPathComponent("v\(version)"), timeoutInterval: 20)
        request.setValue("PokeRoam-macOS/1.0", forHTTPHeaderField: "User-Agent")
        let (json, answer) = try await URLSession.shared.data(for: request)
        guard (answer as? HTTPURLResponse)?.statusCode == 200,
              let asset = try JSONDecoder().decode(Release.self, from: json).assets
                .first(where: { $0.name.hasSuffix("-macOS-arm64.zip") }),
              let digest = asset.digest, digest.hasPrefix("sha256:"),
              asset.browser_download_url.scheme == scheme, asset.browser_download_url.host == host
        else { throw Failure.noRelease }

        let (file, response) = try await URLSession.shared.download(from: asset.browser_download_url)
        guard (response as? HTTPURLResponse)?.statusCode == 200,
              let data = try? Data(contentsOf: file, options: .mappedIfSafe),
              "sha256:" + SHA256.hash(data: data).map({ String(format: "%02x", $0) }).joined() == digest.lowercased()
        else {
            try? FileManager.default.removeItem(at: file)
            throw Failure.badDownload
        }
        return file
    }

    private nonisolated static func unpack(_ zip: URL, into folder: URL) throws {
        let ditto = Process()
        ditto.executableURL = URL(fileURLWithPath: "/usr/bin/ditto")
        ditto.arguments = ["-x", "-k", zip.path, folder.path]
        ditto.standardError = FileHandle.nullDevice
        try ditto.run()
        ditto.waitUntilExit()
        guard ditto.terminationStatus == 0 else { throw Failure.badApp }
    }

    private nonisolated static func verify(_ app: URL, version: String) throws {
        let contents = app.appendingPathComponent("Contents")
        guard let info = NSDictionary(contentsOf: contents.appendingPathComponent("Info.plist")),
              info["CFBundleIdentifier"] as? String == "com.pokeroam.app",
              let json = try? Data(contentsOf: contents.appendingPathComponent("Resources/version.json")),
              (try? JSONDecoder().decode(AppVersionInfo.self, from: json))?.version == version
        else { throw Failure.badApp }
        var code: SecStaticCode?
        let flags = SecCSFlags(rawValue: kSecCSCheckAllArchitectures | kSecCSCheckNestedCode | kSecCSStrictValidate)
        guard SecStaticCodeCreateWithPath(app as CFURL, [], &code) == errSecSuccess, let code,
              SecStaticCodeCheckValidity(code, flags, nil) == errSecSuccess else { throw Failure.badApp }
    }

    /// Waits for this process to end and opens the new app. If macOS refuses it, the old one comes back.
    /// Arguments: process id, app, old app.
    nonisolated static let reopenScript = """
    for i in $(seq 1 120); do kill -0 "$1" 2>/dev/null || break; sleep 0.25; done
    kill -0 "$1" 2>/dev/null && exit 0
    for i in 1 2 3 4 5 6; do
      if open -n -g "$2" 2>/dev/null; then rm -rf "$(dirname "$3")"; exit 0; fi
      sleep 1
    done
    mv "$2" "$3.new" && mv "$3" "$2" && open -n -g "$2" && rm -rf "$(dirname "$3")"
    """

    nonisolated static func reopen(
        _ app: URL, old: URL, after pid: Int32 = ProcessInfo.processInfo.processIdentifier
    ) throws {
        let shell = Process()
        shell.executableURL = URL(fileURLWithPath: "/bin/sh")
        shell.arguments = ["-c", reopenScript, "sh", String(pid), app.path, old.path]
        shell.standardOutput = FileHandle.nullDevice
        shell.standardError = FileHandle.nullDevice
        do {
            try shell.run()
        } catch {
            _ = renamex_np(old.path, app.path, UInt32(RENAME_SWAP))
            throw error
        }
    }
}
