import AppKit

/// Which parts of the overlay are hidden behind app windows right now.
///
/// The overlay normally sits on the desktop layer, so an event behind a window could never be seen. Reading
/// window bounds needs no screen recording permission; titles and contents are never requested.
struct DesktopCover {
    /// Window rectangles in canvas coordinates (bottom-left origin).
    let rects: [CGRect]
    /// A full-screen app occupies a monitor under the overlay.
    let isFullScreen: Bool

    func isFree(_ rect: CGRect) -> Bool {
        !isFullScreen && !rects.contains(where: { $0.intersects(rect) })
    }

    func contains(_ point: CGPoint) -> Bool {
        rects.contains(where: { $0.contains(point) })
    }

    static func current(canvasOrigin: CGPoint, overlayFrame: CGRect, isAboveWindows: Bool) -> DesktopCover {
        guard let primaryHeight = NSScreen.screens.first?.frame.height,
              let list = CGWindowListCopyWindowInfo(
                [.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID
              ) as? [[String: Any]] else {
            return DesktopCover(rects: [], isFullScreen: false)
        }
        let ownPid = Int(ProcessInfo.processInfo.processIdentifier)
        let menuBarLevel = Int(CGWindowLevelForKey(.mainMenuWindow))
        var appRects: [CGRect] = []
        var menuBars: [CGRect] = []

        for info in list {
            guard let layer = info[kCGWindowLayer as String] as? Int,
                  let pid = info[kCGWindowOwnerPID as String] as? Int, pid != ownPid,
                  let boundsDict = info[kCGWindowBounds as String] as? NSDictionary,
                  let bounds = CGRect(dictionaryRepresentation: boundsDict) else { continue }
            // Window list coordinates start at the top-left corner of the primary monitor.
            let flipped = CGRect(
                x: bounds.minX, y: primaryHeight - bounds.maxY, width: bounds.width, height: bounds.height
            )
            if layer == menuBarLevel {
                menuBars.append(flipped)
            } else if (0..<20).contains(layer),
                      (info[kCGWindowAlpha as String] as? Double ?? 1) > 0.05,
                      bounds.width > 40, bounds.height > 40 {
                appRects.append(flipped)
            }
        }

        // Full-screen Space: a window fills the monitor and that monitor shows no menu bar.
        let isFullScreen = NSScreen.screens.contains { screen in
            guard screen.frame.intersects(overlayFrame) else { return false }
            let visible = screen.visibleFrame
            let hasMenuBar = menuBars.contains { $0.intersects(screen.frame) }
            return !hasMenuBar && appRects.contains { $0.contains(visible) }
        }
        let rects = isAboveWindows ? [] : appRects.map { $0.offsetBy(dx: -canvasOrigin.x, dy: -canvasOrigin.y) }
        return DesktopCover(rects: rects, isFullScreen: isFullScreen)
    }
}
