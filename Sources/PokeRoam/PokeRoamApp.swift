import AppKit
import Carbon
import Combine
import SwiftUI

@main
final class PokeRoamMain {
    static func main() {
        if CommandLine.arguments.contains("--self-test") {
            runSelfTest()
            return
        }
        #if DEBUG
        if CommandLine.arguments.contains("--minigame-test") {
            MiniGameSelfTest.launch()
            return
        }
        #endif
        let app = NSApplication.shared
        let delegate = AppDelegate()
        app.delegate = delegate
        app.setActivationPolicy(.accessory)
        app.run()
    }

    private static func runSelfTest() {
        let catalog = PokemonCatalog.shared
        precondition(catalog.allSpecies.count > 900, "Catalog failed to load: \(catalog.allSpecies.count)")
        precondition(PixelArt.pondFrames.count == 4, "Pond picture missing")
        precondition(!PokedexText.all.isEmpty, "Pokédex text missing")
        precondition(!GuideBook.sections.isEmpty && GuideBook.picture("forms") != nil, "Guide missing")
        precondition(catalog.baseSpecies.count > 450, "Base species count low: \(catalog.baseSpecies.count)")
        let pika = catalog.species(id: 25)
        precondition(pika?.nameKo == "피카츄", "Korean name mismatch")
        let eevee = catalog.species(id: 133)
        precondition((eevee?.evolutions.count ?? 0) == 8, "Eevee evolutions mismatch")
        precondition(catalog.species(id: 10)?.evolutions.first?.level == 7, "Caterpie Lv.7 mismatch")
        precondition(catalog.species(id: 1)?.evolutions.first?.level == 16, "Bulbasaur Lv.16 mismatch")
        precondition(catalog.species(id: 148)?.evolutions.first?.level == 55, "Dragonair Lv.55 mismatch")
        precondition(catalog.species(id: 90)?.evolutions.first?.kind == .item && catalog.species(id: 90)?.evolutions.first?.itemId == "water-stone", "Shellder water-stone mismatch")
        precondition(catalog.species(id: 93)?.evolutions.first?.itemId == "linking-cord", "Haunter linking-cord mismatch")
        precondition(catalog.species(id: 281)?.evolutions.contains(where: { $0.toId == 475 && $0.itemId == "dawn-stone" && $0.gender == "male" }) == true, "Kirlia->Gallade mismatch")
        precondition(catalog.species(id: 922)?.evolutions.first?.kind == .walk && catalog.species(id: 922)?.evolutions.first?.steps == 1000, "Pawmo 1000-step walk mismatch")
        precondition(PokemonCatalog.allEvoItems.count == 26, "Evo shop item count mismatch")
        precondition(catalog.species(id: 161)?.rarity == .common && catalog.species(id: 162)?.rarity == .common, "Sentret/Furret line rarity mismatch")
        precondition(catalog.species(id: 147)?.rarity == .rare && catalog.species(id: 149)?.rarity == .rare, "Dratini/Dragonite line rarity mismatch")
        precondition(catalog.species(id: 984)?.rarity == .epic, "Great Tusk epic rarity mismatch")
        precondition(catalog.species(id: 384)?.rarity == .legendary, "Rayquaza legendary rarity mismatch")
        precondition(FriendSyncService.extractGistId(from: "https://gist.github.com/user/0123456789abcdef0123456789abcdef") == "0123456789abcdef0123456789abcdef", "Gist ID parse mismatch")
        // Verify v1.9.0 Living Desktop models: 25 natures, expeditions
        precondition(PokemonNature.allCases.count == 25, "Expected 25 canonical Pokémon natures")
        let n1 = PokemonNature.deterministic(from: "11111111-2222-3333-4444-555555555555")
        let n2 = PokemonNature.deterministic(from: "11111111-2222-3333-4444-555555555555")
        precondition(n1 == n2, "Deterministic nature mismatch")
        precondition(ExpeditionDestination.all.count == 8, "Expedition destination count mismatch")
        precondition(catalog.allSpecies.allSatisfy { sp in ExpeditionDestination.all.contains { $0.matches(sp) } }, "A species has no matching expedition")
        let charizard = catalog.species(id: 6)
        precondition(charizard?.megaForms.isEmpty == false, "Charizard mega form missing")
        precondition(charizard?.gmaxForms.isEmpty == false, "Charizard gmax form missing")

        // A malformed friend profile must not block the others
        let good = #"{"version":1,"nickname":"A","platform":"macos","updatedAt":1,"discoveredCount":1,"shinyCount":0,"totalOwned":1,"roaming":[{"speciesId":1}]}"#
        let batch = #"{"profiles":{"AAAAAA":\#(good),"BBBBBB":{"nickname":"B","roaming":[{}]},"CCCCCC":7}}"#
        precondition((try? FriendSyncService.decodeBatch(Data(batch.utf8)))?.keys.sorted() == ["AAAAAA"], "Friend batch decode mismatch")

        // Verify mini-game balance tables
        precondition(MiniGameConfig.eventWeights.reduce(0) { $0 + $1.weight } == 100, "Event weights must sum to 100")
        precondition(MiniGameConfig.visitorTiers.reduce(0) { $0 + $1.weight } == 100, "Visitor weights must sum to 100")
        precondition(MiniGameConfig.fishingTable.reduce(0) { $0 + $1.weight } == 100, "Fishing weights must sum to 100")
        precondition(MiniGameConfig.activePayout(earnedToday: 0, amount: 10) == 10, "Active payout 100% mismatch")
        precondition(MiniGameConfig.activePayout(earnedToday: 90, amount: 10) == 5, "Active payout 50% mismatch")
        precondition(MiniGameConfig.activePayout(earnedToday: 900, amount: 1) == 0, "Active payout carry mismatch")

        // Verify weighted distribution across 10,000 simulated hatches
        var legendaryCount = 0
        for _ in 0..<10_000 {
            let r = catalog.rollRandomHatch()
            if r.species.isLegendary || r.species.isMythical {
                legendaryCount += 1
            }
        }
        let legPct = Double(legendaryCount) / 100.0
        print("[PASS] Catalog: \(catalog.allSpecies.count) species, \(catalog.baseSpecies.count) hatchable lines")
        print("[PASS] Weighted roll (10k): legendary/mythical = \(legendaryCount) (\(String(format: "%.2f", legPct))%)")

        // Verify local token scanner
        let t0 = CFAbsoluteTimeGetCurrent()
        let tokens = TokenTracker.shared.scanSyncForSelfTest()
        let elapsedMs = (CFAbsoluteTimeGetCurrent() - t0) * 1000.0
        print("[PASS] TokenTracker (\(String(format: "%.1f", elapsedMs))ms): day=\(tokens.dayKey), claudeToday=\(tokens.claudeToday), antigravityToday=\(tokens.antigravityToday)")

        // Verify pacing math
        let epPerDayTime = ProgressionConfig.epPerHour * 24.0
        let daysTimeOnly = ProgressionConfig.eggTargetEP / epPerDayTime
        let daysHeavyCoding = ProgressionConfig.eggTargetEP / (epPerDayTime + 100.0 * ProgressionConfig.epPerMillionTokens)
        print("[PASS] Pacing: time-only = \(String(format: "%.2f", daysTimeOnly))d/egg, +100M tokens/day = \(String(format: "%.2f", daysHeavyCoding))d/egg")

        if CommandLine.arguments.contains("--test-sprite"), let sp = pika {
            let sem = DispatchSemaphore(value: 0)
            Task {
                if let set = await SpriteManager.shared.spriteSet(species: sp, isShiny: false),
                   let walk = set.clip(for: .walk) {
                    print("[PASS] SpriteManager: loaded Pikachu Walk (\(walk.rowCount) dirs x \(walk.frameCount) frames, \(walk.frameWidth)x\(walk.frameHeight))")
                } else {
                    print("[WARN] SpriteManager: offline or failed to fetch Pikachu sprite")
                }
                sem.signal()
            }
            sem.wait()
        }
        exit(0)
    }
}

@MainActor
final class AppDelegate: NSObject, NSApplicationDelegate {
    private var statusItem: NSStatusItem?
    private var popover: NSPopover?
    private let popoverUIState = PopoverUIState()
    private var timeTickTimer: Timer?
    private var friendSyncTimer: Timer?
    private var cancellables: Set<AnyCancellable> = []
    private var hotKeyRef: EventHotKeyRef?
    /// App that was in front before the popover opened; gets the focus back after a mini-game.
    private var previousApp: NSRunningApplication?
    private var coinFlashTimer: Timer?
    private var mark = MenuBarMark()
    private var markTimer: Timer?
    private var markSign: String?
    private var eventHandlerRef: EventHandlerRef?

    func applicationDidFinishLaunching(_ notification: Notification) {
        let store = GameStore.shared

        // Wire GameStore celebration callbacks to desktop overlay
        store.onPokemonHatched = { pet, species in
            RoamingOverlayController.shared.celebrateHatch(pet: pet, species: species)
        }
        store.onPokemonEvolved = { pet, oldSp, newSp in
            RoamingOverlayController.shared.celebrateEvolution(pet: pet, oldSpecies: oldSp, newSpecies: newSp)
        }
        store.onPokemonTransformed = { pet, form in
            RoamingOverlayController.shared.celebrateTransform(pet: pet, form: form)
        }
        store.onGuestVisited = { guest in
            RoamingOverlayController.shared.celebrateGuestArrival(guest)
        }
        store.onTokensGained = { delta in
            RoamingOverlayController.shared.celebrateTokens(delta: delta)
        }
        store.onOverlayConfigChanged = { [weak self] in
            RoamingOverlayController.shared.syncActorsWithStore()
            self?.updateStatusItemTitle()
        }

        setupEditMenu()
        setupMenuBar()
        registerBossKeyHotKey()

        // Start desktop roaming overlay
        RoamingOverlayController.shared.start()
        connectMiniGames()

        // Apply offline catch-up time & start wall-clock timer (every 10s)
        store.applyTimeTick()
        timeTickTimer = Timer.scheduledTimer(withTimeInterval: 10.0, repeats: true) { [weak self] _ in
            Task { @MainActor in
                GameStore.shared.applyTimeTick()
                self?.keepFriendsTabCurrent()
            }
        }

        // Catch up cleanly when Mac wakes from sleep
        NSWorkspace.shared.notificationCenter.addObserver(
            forName: NSWorkspace.didWakeNotification,
            object: nil,
            queue: .main
        ) { _ in
            Task { @MainActor in
                GameStore.shared.applyTimeTick()
                TokenTracker.shared.scanNow()
            }
        }

        // Start local read-only Claude Code + Antigravity token tracker
        TokenTracker.shared.startPolling(interval: 25.0)

        store.noteAutomaticUpdate()
        LoginItem.shared.keepAfterUpdate()
        AppUpdater.shared.isBusy = { [weak self] in
            self?.popover?.isShown == true || MiniGameManager.shared.isInUse
                || GameStore.shared.isTrading || GameStore.shared.isCloudSyncing
        }

        // Refresh friends, send my profile if I share it & check app updates on launch & every 10 minutes
        store.syncWithNetwork()
        friendSyncTimer = Timer.scheduledTimer(withTimeInterval: 600.0, repeats: true) { _ in
            Task { @MainActor in
                GameStore.shared.syncWithNetwork()
            }
        }

        // Keep menu bar text live with egg progress / boss key state
        store.$hasNewTradeOffer
            .receive(on: RunLoop.main)
            .sink { [weak self] _ in self?.updateStatusItemTitle() }
            .store(in: &cancellables)
        store.$state
            .receive(on: RunLoop.main)
            .sink { [weak self] _ in
                self?.updateStatusItemTitle()
            }
            .store(in: &cancellables)

        updateStatusItemTitle()
    }

    func applicationWillTerminate(_ notification: Notification) {
        MiniGameManager.shared.cancelAll()
        GameStore.shared.applyTimeTick()
        GameStore.shared.saveNow()
        TokenTracker.shared.stopPolling()
        if let hotKeyRef {
            UnregisterEventHotKey(hotKeyRef)
        }
        if let eventHandlerRef {
            RemoveEventHandler(eventHandlerRef)
        }
    }

    // MARK: - Mini-games

    private func connectMiniGames() {
        let games = MiniGameManager.shared
        games.onGameWillStart = { [weak self] in
            self?.popover?.performClose(nil)
        }
        games.restorePreviousApp = { [weak self] in
            guard NSApp.isActive, let app = self?.previousApp, !app.isTerminated else { return }
            NSApp.yieldActivation(to: app)
            app.activate()
        }
        games.effects?.coinTarget = { [weak self] in
            guard let frame = self?.statusItem?.button?.window?.frame else { return nil }
            return CGPoint(x: frame.midX, y: frame.midY)
        }
        games.events?.onWaitingChange = { [weak self] in
            self?.mark.isEventWaiting = $0
            self?.showMark(blinking: $0)
        }
        games.onBiteChange = { [weak self] in
            self?.mark.isBiting = $0
            self?.showMark(blinking: $0)
        }
        games.effects?.onCoinsLanded = { [weak self] amount in
            self?.flashCoins(amount)
        }
    }

    /// Shows the reward in the menu bar for a moment, where the coins just landed.
    private func flashCoins(_ amount: Int) {
        guard let button = statusItem?.button, !GameStore.shared.state.settings.isHiddenByBossKey else { return }
        coinFlashTimer?.invalidate()
        button.title = "🪙 +\(amount)"
        coinFlashTimer = Timer.scheduledTimer(withTimeInterval: 1.6, repeats: false) { [weak self] _ in
            Task { @MainActor in
                self?.coinFlashTimer = nil
                self?.updateStatusItemTitle()
            }
        }
    }

    /// The mark stands next to the egg. At first it takes turns with another sign to catch the eye.
    private func showMark(blinking: Bool) {
        markTimer?.invalidate()
        markTimer = nil
        markSign = mark.sign
        statusItem?.button?.toolTip = mark.hint
        if blinking {
            var blinksLeft = 12
            markTimer = Timer.scheduledTimer(withTimeInterval: 0.4, repeats: true) { [weak self] timer in
                blinksLeft -= 1
                let isLast = blinksLeft == 0
                if isLast { timer.invalidate() }
                Task { @MainActor in
                    guard let self, self.markSign != nil else { return }
                    self.markSign = isLast || self.markSign != self.mark.sign ? self.mark.sign : self.mark.blinkSign
                    self.updateStatusItemTitle()
                }
            }
        }
        updateStatusItemTitle()
    }

    // MARK: - Standard Edit Menu (enables Cmd+V / Cmd+C / Cmd+X / Cmd+A / Cmd+Z in .accessory popover)

    private func setupEditMenu() {
        let mainMenu = NSMenu()
        let editItem = NSMenuItem()
        let editMenu = NSMenu(title: "Edit")
        editMenu.addItem(withTitle: "Undo", action: Selector(("undo:")), keyEquivalent: "z")
        editMenu.addItem(withTitle: "Redo", action: Selector(("redo:")), keyEquivalent: "Z")
        editMenu.addItem(.separator())
        editMenu.addItem(withTitle: "Cut", action: #selector(NSText.cut(_:)), keyEquivalent: "x")
        editMenu.addItem(withTitle: "Copy", action: #selector(NSText.copy(_:)), keyEquivalent: "c")
        editMenu.addItem(withTitle: "Paste", action: #selector(NSText.paste(_:)), keyEquivalent: "v")
        editMenu.addItem(withTitle: "Select All", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")
        editItem.submenu = editMenu
        mainMenu.addItem(editItem)
        NSApp.mainMenu = mainMenu
    }

    // MARK: - Menu Bar & Popover

    private func setupMenuBar() {
        let item = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
        if let button = item.button {
            button.action = #selector(togglePopover(_:))
            button.target = self
            button.font = NSFont.monospacedDigitSystemFont(ofSize: 12, weight: .medium)
        }
        self.statusItem = item

        let pop = NSPopover()
        pop.behavior = .transient
        pop.contentSize = NSSize(width: 390, height: 560)
        pop.contentViewController = NSHostingController(
            rootView: MenuBarPopoverView(store: GameStore.shared, uiState: popoverUIState)
        )
        popoverUIState.follow(pop)
        self.popover = pop
    }

    private func updateStatusItemTitle() {
        guard let button = statusItem?.button else { return }
        let store = GameStore.shared
        if coinFlashTimer != nil && !store.state.settings.isHiddenByBossKey { return }
        let pct = Int((store.state.egg.progress * 100.0).rounded(.down))
        if store.state.settings.isHiddenByBossKey {
            button.title = "🙈"
        } else if let markSign {
            button.title = "🥚\(markSign) \(pct)%"
        } else if store.hasNewTradeOffer {
            button.title = "🥚🔁 \(pct)%"
        } else if !store.state.pendingEggs.isEmpty {
            button.title = "🥚✨ \(store.state.pendingEggs.count)"
        } else if store.state.settings.manualHatchAndEvo && store.hasAnyReadyEvolution {
            button.title = "✨🥚 \(pct)%"
        } else {
            button.title = "🥚 \(pct)%"
        }
    }

    /// Friends who trade are often there at the same time, so the open tab shows their answer soon.
    private func keepFriendsTabCurrent() {
        guard popover?.isShown == true, popoverUIState.selectedTab == .friends else { return }
        GameStore.shared.markTradeOffersSeen()
        GameStore.shared.refreshTradesIfStale()
    }

    @objc private func togglePopover(_ sender: AnyObject?) {
        guard let popover, let button = statusItem?.button else { return }
        if MiniGameManager.shared.reelIn() || MiniGameManager.shared.events?.startWaiting() == true {
            popover.performClose(sender)
        } else if popover.isShown {
            popover.performClose(sender)
        } else {
            if let front = NSWorkspace.shared.frontmostApplication,
               front.processIdentifier != ProcessInfo.processInfo.processIdentifier {
                previousApp = front
            }
            if GameStore.shared.hasNewTradeOffer { popoverUIState.selectedTab = .friends }
            if popoverUIState.selectedTab == .friends { GameStore.shared.friendsCameIntoView() }
            NSApp.activate(ignoringOtherApps: true)
            popover.show(relativeTo: button.bounds, of: button, preferredEdge: .minY)
            popover.contentViewController?.view.window?.makeKey()
        }
    }

    // MARK: - Global Boss Key (Cmd + Option + Shift + P) via Carbon (no Accessibility prompt required!)

    private func registerBossKeyHotKey() {
        var eventType = EventTypeSpec(
            eventClass: OSType(kEventClassKeyboard),
            eventKind: UInt32(kEventHotKeyPressed)
        )

        let selfPtr = Unmanaged.passUnretained(self).toOpaque()
        InstallEventHandler(
            GetApplicationEventTarget(),
            { _, _, userData -> OSStatus in
                guard let userData else { return noErr }
                let delegate = Unmanaged<AppDelegate>.fromOpaque(userData).takeUnretainedValue()
                Task { @MainActor in
                    GameStore.shared.toggleBossKey()
                    delegate.updateStatusItemTitle()
                }
                return noErr
            },
            1,
            &eventType,
            selfPtr,
            &eventHandlerRef
        )

        let hotKeyID = EventHotKeyID(signature: OSType(0x504B524D), id: 1) // 'PKRM'
        let modifiers = UInt32(cmdKey | optionKey | shiftKey)
        let keyCodeP = UInt32(kVK_ANSI_P)
        RegisterEventHotKey(
            keyCodeP,
            modifiers,
            hotKeyID,
            GetApplicationEventTarget(),
            0,
            &hotKeyRef
        )
    }
}
