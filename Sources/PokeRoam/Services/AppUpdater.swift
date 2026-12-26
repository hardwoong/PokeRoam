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

    enum Step: Equatable { case idle, working, failed(Failure) }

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
    /// Where the tests keep their releases instead of GitHub.
    static var testAPI: URL?
    #else
    @Published private(set) var step: Step = .idle
    #endif

    private init() {}

    /// The button: updates and restarts. After a failure it opens the download page, and the next click tries again.
    func update(to version: String) {
        switch step {
        case .working:
            return
        case .failed:
            step = .idle
            NSWorkspace.shared.open(Self.releasePage)
            return
        case .idle:
            step = .working
        }
        Task {
            do {
                let app = try Self.replaceableApp(Bundle.main.bundleURL)
                let old = try await Self.replace(app, with: version)
                try Self.reopen(app, old: old)
                NSApp.terminate(nil)
            } catch {
                NSLog("PokeRoam update failed: \(error)")
                step = .failed(error as? Failure ?? .badDownload)
            }
        }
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

    /// Puts the release in the place of `app`. Returns where the old app is now, in a folder of its own.
    nonisolated static func replace(_ app: URL, with version: String) async throws -> URL {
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
            guard renamex_np(fresh.path, app.path, UInt32(RENAME_SWAP)) == 0 else { throw Failure.notReplaced }
            return fresh
        } catch {
            try? FileManager.default.removeItem(at: folder)
            throw error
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
