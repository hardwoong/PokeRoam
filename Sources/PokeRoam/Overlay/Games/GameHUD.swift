import AppKit
import QuartzCore

enum MiniGameKind: String, CaseIterable, Identifiable {
    case berry
    case race

    var id: String { rawValue }

    var label: String {
        switch self {
        case .berry: return L("나무열매 받기", "Berry Catch")
        case .race: return L("달리기 경주", "Race")
        }
    }
}

/// Countdown, status line and result buttons shared by the active games.
@MainActor
final class GameHUD {
    private let root: CALayer
    private let status = OverlayPill(fontSize: 12)
    private let banner = OverlayPill(fontSize: 26)
    private let detail = OverlayPill(fontSize: 13)
    private let again = OverlayPill(fontSize: 12, background: NSColor.systemOrange.withAlphaComponent(0.92))
    private let quit = OverlayPill(fontSize: 12)
    private let close = OverlayPill(fontSize: 11)

    init(root: CALayer) {
        self.root = root
        for pill in [status, banner, detail, again, quit, close] {
            pill.layer.isHidden = true
            pill.layer.zPosition = 40
            root.addSublayer(pill.layer)
        }
        again.text = L("다시 하기", "Play Again")
        quit.text = L("종료", "Quit")
        close.text = "✕"
        close.layer.isHidden = false
    }

    func placeClose(at point: CGPoint) { close.layer.position = point }

    func setStatus(_ text: String?, at point: CGPoint) {
        status.text = text
        status.layer.isHidden = text == nil
        status.layer.position = point
    }

    func setBanner(_ text: String?, at point: CGPoint, color: NSColor = .white) {
        banner.text = text
        banner.color = color
        banner.layer.isHidden = text == nil
        banner.layer.position = point
    }

    func showResult(detail text: String, below point: CGPoint) {
        detail.text = text
        detail.layer.isHidden = false
        detail.layer.position = CGPoint(x: point.x, y: point.y - 38)
        let gap: CGFloat = 8
        let total = again.layer.bounds.width + quit.layer.bounds.width + gap
        again.layer.isHidden = false
        quit.layer.isHidden = false
        again.layer.position = CGPoint(x: point.x - total / 2 + again.layer.bounds.width / 2, y: point.y - 70)
        quit.layer.position = CGPoint(x: point.x + total / 2 - quit.layer.bounds.width / 2, y: point.y - 70)
    }

    func hideResult() {
        for pill in [detail, again, quit, banner] { pill.layer.isHidden = true }
    }

    func hitsAgain(_ p: CGPoint) -> Bool { again.contains(p) }
    func hitsQuit(_ p: CGPoint) -> Bool { quit.contains(p) || close.contains(p) }

    static func countdownText(remaining: Double) -> String {
        let step = MiniGameConfig.countdownSeconds / 3
        return "\(min(3, max(1, Int((remaining / step).rounded(.up)))))"
    }
}

extension CGImage {
    /// The image without its transparent border.
    func trimmed() -> CGImage { opaqueRect.flatMap { cropping(to: $0) } ?? self }

    /// Bounds of the visible pixels, from the top left.
    var opaqueRect: CGRect? {
        var pixels = [UInt8](repeating: 0, count: width * height)
        guard let ctx = CGContext(
            data: &pixels, width: width, height: height, bitsPerComponent: 8, bytesPerRow: width,
            space: CGColorSpaceCreateDeviceGray(), bitmapInfo: CGImageAlphaInfo.alphaOnly.rawValue
        ) else { return nil }
        ctx.draw(self, in: CGRect(x: 0, y: 0, width: width, height: height))
        var minX = width, minY = height, maxX = -1, maxY = -1
        for y in 0..<height {
            for x in 0..<width where pixels[y * width + x] > 8 {
                minX = min(minX, x)
                maxX = max(maxX, x)
                minY = min(minY, y)
                maxY = max(maxY, y)
            }
        }
        guard maxX >= minX else { return nil }
        return CGRect(x: minX, y: minY, width: maxX - minX + 1, height: maxY - minY + 1)
    }

    /// Flat color over the visible pixels (used for the rotten berry).
    func tinted(_ color: NSColor, alpha: CGFloat) -> CGImage {
        guard let ctx = CGContext(
            data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0,
            space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue
        ) else { return self }
        let rect = CGRect(x: 0, y: 0, width: width, height: height)
        ctx.draw(self, in: rect)
        ctx.setBlendMode(.sourceAtop)
        ctx.setFillColor(color.withAlphaComponent(alpha).cgColor)
        ctx.fill(rect)
        return ctx.makeImage() ?? self
    }
}
