#if DEBUG
import AppKit
import QuartzCore
import ServiceManagement
import SQLite3
import SwiftUI

/// Headless check of events and mini-games: `PokeRoam --minigame-test [snapshot folder]`.
/// Uses a simulated clock and an overlay window that is never shown. Only runs on an isolated save
/// (POKEROAM_DEV and CFFIXED_USER_HOME set), because it earns coins and moves Pokémon around.
@MainActor
enum MiniGameSelfTest {
    private static var now: TimeInterval = CACurrentMediaTime()
    private static var failures: [String] = []
    private static var checks = 0
    private static var snapshotDir: URL?
    private static let cursorAway = CGPoint(x: 5, y: 5)

    private static var stage: RoamingOverlayController { .shared }
    private static var games: MiniGameManager { .shared }
    private static var store: GameStore { .shared }

    static func launch() {
        let env = ProcessInfo.processInfo.environment
        guard env["POKEROAM_DEV"] != nil, env["CFFIXED_USER_HOME"] != nil else {
            print("[FAIL] --minigame-test needs an isolated save: scripts/run_dev.sh --minigame-test")
            exit(2)
        }
        if let i = CommandLine.arguments.firstIndex(of: "--minigame-test"), i + 1 < CommandLine.arguments.count {
            snapshotDir = URL(fileURLWithPath: CommandLine.arguments[i + 1], isDirectory: true)
            try? FileManager.default.createDirectory(at: snapshotDir!, withIntermediateDirectories: true)
        }
        NSApplication.shared.setActivationPolicy(.prohibited)
        Task { @MainActor in
            await run()
            print(failures.isEmpty ? "[PASS] \(checks) checks" : "[FAIL] \(failures.count) of \(checks) checks")
            exit(failures.isEmpty ? 0 : 1)
        }
        RunLoop.main.run()
    }

    // MARK: Helpers

    private static func check(_ ok: Bool, _ what: String) {
        checks += 1
        if !ok {
            failures.append(what)
            print("[FAIL] \(what)")
        }
    }

    /// Advances the simulated clock frame by frame.
    private static func pump(_ seconds: Double, mouse: CGPoint? = nil, until stop: () -> Bool = { false }) {
        var left = seconds
        while left > 0, !stop() {
            now += 1.0 / 30.0
            left -= 1.0 / 30.0
            stage.stepFrame(mouseOverride: mouse ?? cursorAway)
        }
    }

    /// Lets real async work (sprite loading) finish while the simulated clock stands still.
    private static func waitFor(_ what: String, _ condition: () -> Bool) async -> Bool {
        for _ in 0..<400 {
            if condition() { return true }
            try? await Task.sleep(nanoseconds: 10_000_000)
        }
        check(false, "timed out waiting for \(what)")
        return false
    }

    private static func start(_ kind: DesktopEventKind, tier: VisitorTier? = nil, tell: DittoTell? = nil) async -> OverlaySession? {
        guard let events = games.events else { return nil }
        // A forced event quietly gives up when no spot or free Pokémon is available, so allow a few tries.
        for _ in 0..<5 {
            events.start(kind, tier: tier, tell: tell)
            _ = await waitFor("\(kind) to load") { !events.isActive || events.current != nil }
            if let current = events.current { return current }
            pump(3)
        }
        check(false, "\(kind) never started")
        return nil
    }

    private static func record(_ key: String) -> MiniGameRecord {
        store.state.miniGameStats.records[key] ?? MiniGameRecord()
    }

    private static var sublayerCount: Int { stage.stageLayer?.sublayers?.count ?? 0 }

    private static func snapshot(_ name: String, crop: CGRect? = nil) {
        guard let dir = snapshotDir, let layer = stage.stageLayer else { return }
        let area = (crop ?? stage.stageBounds).intersection(stage.stageBounds).integral
        let scale: CGFloat = crop == nil ? 1 : 2
        guard let ctx = CGContext(
            data: nil, width: Int(area.width * scale), height: Int(area.height * scale), bitsPerComponent: 8,
            bytesPerRow: 0, space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue
        ) else { return }
        ctx.setFillColor(red: 0.36, green: 0.55, blue: 0.62, alpha: 1)
        ctx.fill(CGRect(x: 0, y: 0, width: area.width * scale, height: area.height * scale))
        ctx.scaleBy(x: scale, y: scale)
        ctx.translateBy(x: -area.minX, y: -area.minY)
        sortByDepth(layer)
        layer.render(in: ctx)
        guard let image = ctx.makeImage(),
              let png = NSBitmapImageRep(cgImage: image).representation(using: .png, properties: [:]) else { return }
        try? png.write(to: dir.appendingPathComponent("\(name).png"))
    }

    /// `render(in:)` ignores zPosition, so put the layers in their on-screen order first.
    private static func sortByDepth(_ layer: CALayer) {
        guard let children = layer.sublayers else { return }
        children.forEach(sortByDepth)
        guard children.contains(where: { $0.zPosition != 0 }) else { return }
        layer.sublayers = children.enumerated()
            .sorted { ($0.element.zPosition, $0.offset) < ($1.element.zPosition, $1.offset) }.map(\.element)
    }

    private static func box(_ p: CGPoint, _ w: CGFloat = 420, _ h: CGFloat = 300) -> CGRect {
        CGRect(x: p.x - w / 2, y: p.y - h / 2, width: w, height: h)
    }

    // MARK: Run

    /// MINIGAME_TEST_PART=events|games|forms|fusion|soak|share|upload|trade|popover runs one part, so the parts can run side by side on separate saves.
    /// The part "update" is started by scripts/test_update.sh.
    private static func run() async {
        let part = ProcessInfo.processInfo.environment["MINIGAME_TEST_PART"] ?? "all"
        func includes(_ name: String) -> Bool { part == "all" || part == name }

        if part == "share" {
            testBoxCode()
            await testSharing()
            await testBox()
            await snapshotSharing()
            return
        }
        if part == "update" { return await testUpdater() }
        if part == "upload" { return await testAutoUpload() }
        if part == "popover" { return await testClosedPopover() }
        if part == "trade" {
            await testTrades()
            await testTradesWithBadConnection()
            await snapshotTrades()
            return
        }
        store.onOverlayConfigChanged = { stage.syncActorsWithStore() }
        stage.startHeadless(clock: { now })
        check(!store.roamingPokemon.isEmpty, "test save has roaming Pokémon")
        _ = await waitFor("party sprites") { stage.availablePartyActors.count == store.roamingPokemon.count }
        pump(2)
        store.state.settings.miniGames = MiniGameSettings()

        if includes("events") || part == "offline" {
            testBalanceTables()
            testScheduler()
            testSaveCompatibility()
            if part == "offline" {
                // The isolated machine may have no legendary or shiny image. Verify actual fallback play.
                if let visitor = await start(.visitor) as? VisitorEvent {
                    pump(0.3)
                    let before = store.state.coins
                    _ = games.mouseDown(at: visitor.position)
                    check(store.state.coins > before, "cached visitor awards coins")
                    pump(3)
                }
            } else {
                await testVisitors()
            }
            await testDitto()
            await testSnorlax()
            await testBalloon()
            await testFishing()
            await testWaitingEvents()
            testPersistence()
            testLevelPacing()
            testTokenCounts()
            testExpeditionTypes()
            testDetailPages()
        }
        if includes("games") || part == "offline" {
            testRaceBalance()
            await testRaceGame()
            await testBerryGame()
            await testConflicts()
        }
        if includes("forms") || part == "fusion" {
            testFusions()
            testFormChanges()
            testLoginItem()
            testOwnedSort()
            testRotoHatch()
            testExpeditionTeams()
            await snapshotFusions()
        }
        if part == "fusion" { return }
        if includes("forms") {
            await testGroundShadows()
            await testSpecialForms()
        }
        if includes("soak") || part == "offline" { await testSoak() }
        await snapshotUI()
    }

    /// The shadow stays at the feet, even in sprites with a lot of empty space in their frames.
    private static func testGroundShadows() async {
        let saved = store.state
        guard let slot = saved.owned.firstIndex(where: \.isRoaming) else { return check(false, "shadows need a pet") }
        for (speciesId, width) in [(12, 20.0), (162, 20.0), (143, 31.0), (781, 31.0), (312, 11.0)] {
            let pet = OwnedPokemon(id: UUID(), speciesId: speciesId, isShiny: false, hatchedAt: Date(), growthEP: 0, isRoaming: true)
            store.state = saved
            store.state.owned[slot] = pet
            stage.syncActorsWithStore()
            guard await waitFor("\(speciesId) sprites", { stage.actor(pet.id)?.spriteSet != nil }),
                  let actor = stage.actor(pet.id) else { continue }
            let scale = CGFloat(store.state.settings.spriteScale)
            actor.position = CGPoint(x: stage.stageBounds.midX, y: stage.stageBounds.midY)
            actor.behavior = .scripted
            for action in SpriteAction.allCases {
                actor.currentAction = action
                stage.renderActor(actor, now: now, dt: 0.01)
                let shadow = actor.shadowLayer
                check(abs(shadow.position.y + 5 * scale) < 0.01 && abs(shadow.bounds.width - CGFloat(width) * scale) < 0.01
                    && shadow.path?.boundingBox == shadow.bounds, "\(speciesId) \(action.rawValue) shadow")
                snapshot("shadow_\(speciesId)_\(action.rawValue)", crop: box(actor.position, 260, 260))
            }
            actor.behavior = .idle(until: now + 1)
        }
        store.state = saved
        stage.syncActorsWithStore()
        _ = await waitFor("party sprites") { stage.availablePartyActors.count == store.roamingPokemon.count }
    }

    /// Every Mega and Gigantamax form shows its own look on the desktop, never the ordinary sprite.
    private static func testSpecialForms() async {
        let forms = PokemonCatalog.shared.allSpecies.flatMap { s in s.specialForms.map { (s, $0) } }
        check(forms.count >= 124 && forms.allSatisfy { $0.1.hasOwnArt }, "all special forms have their own art")

        let saved = store.state
        guard let slot = saved.owned.firstIndex(where: \.isRoaming) else { return check(false, "special forms need a pet") }
        for (species, form) in forms {
            let name = "\(species.id)_\(form.formId)"
            var pet = OwnedPokemon(
                id: UUID(), speciesId: species.id, isShiny: [94, 130].contains(species.id), hatchedAt: Date(), growthEP: 0, isRoaming: true
            )
            pet.unlockedFormIds = [form.formId]
            pet.activeFormId = form.formId
            store.state = saved
            store.state.owned[slot] = pet
            stage.syncActorsWithStore()
            guard await waitFor("\(name) sprites", { stage.actor(pet.id)?.spriteSet != nil }),
                  let actor = stage.actor(pet.id), let set = actor.spriteSet else { continue }
            check(set.isFrontArt == form.usesFrontArt, "\(name) uses its own look")
            if form.usesFrontArt, form.kind != .gmax {
                for shiny in [false, true] {
                    let clips = FrontArt.bundledClips(speciesId: species.id, form: form, shiny: shiny)
                    check(clips?.count == 4 && clips?[.walk]?.frames.allSatisfy { $0.count == 4 } == true,
                          "\(name) is part of the app, shiny \(shiny)")
                    // As coarse as the other sprites: one art pixel is one sprite pixel
                    check(clips?[.idle].map { $0.frame(direction: 0, index: 0)?.width == $0.frameWidth } == true, "\(name) pixel size")
                }
            }
            check(SpriteAction.allCases.allSatisfy { set.clip(for: $0)?.frame(direction: 2, index: 1) != nil }, "\(name) can move")
            actor.position = CGPoint(x: stage.stageBounds.midX, y: stage.stageBounds.midY)
            actor.behavior = .scripted
            for (action, direction) in [(SpriteAction.idle, 0), (.walk, 2)] where direction == 0 || !form.kind.isPowerUp || [12, 6, 130].contains(species.id) {
                actor.currentAction = action
                actor.direction = direction
                stage.renderActor(actor, now: now + Double(direction), dt: 0.4)
                snapshot("form_\(name)_\(action.rawValue)", crop: box(actor.position, 300, 300))
            }
            actor.behavior = .idle(until: now + 1)
        }
        store.state = saved
        stage.syncActorsWithStore()
        _ = await waitFor("party sprites") { stage.availablePartyActors.count == store.roamingPokemon.count }
    }

    private static func fusionPet(_ id: Int, _ ep: Double = 0, roaming: Bool = false) -> OwnedPokemon {
        OwnedPokemon(id: UUID(), speciesId: id, isShiny: false, hatchedAt: Date(), growthEP: ep, isRoaming: roaming)
    }

    /// The Party tab goes by generation and Pokédex number at first.
    private static func testOwnedSort() {
        let pets = [(906, 0.0, 5.0), (25, 100, 1), (6, 100, 4), (25, 90_000, 3), (152, 100, 2), (1, 100, 0)].map { species, ep, born in
            OwnedPokemon(id: UUID(), speciesId: species, isShiny: false, hatchedAt: Date(timeIntervalSince1970: born), growthEP: ep, isRoaming: true)
        }
        func places(_ sort: OwnedSort) -> [[Int]] {
            sort.groups(pets).map { $0.members.map { member in pets.firstIndex { $0.id == member.pet.id }! } }
        }
        check(places(.generation) == [[5, 2, 3, 1], [4], [0]] && OwnedSort.generation.groups(pets).map(\.generation) == [1, 2, 9], "split by generation, then by Pokédex number")
        let levels = places(.level).flatMap { $0 }.map { pets[$0].level }
        check(places(.level).first?.first == 3 && levels.count == 6 && levels == levels.sorted(by: >), "highest level first")
        check(places(.newest) == [[0, 2, 3, 4, 1, 5]], "newest first")
        check(OwnedSort.generation.groups([]).isEmpty, "nobody, no groups")
        func settings(_ json: String) -> AppSettings? { try? JSONDecoder().decode(AppSettings.self, from: Data(json.utf8)) }
        check(settings("{}")?.ownedSort == .generation && settings(#"{"ownedSort":"by color","walkSpeed":2}"#).map { $0.ownedSort == .generation && $0.walkSpeed == 2 } == true,
              "an older or unknown setting falls back")
        check(settings(#"{"ownedSort":"level"}"#)?.ownedSort == .level, "the choice is kept")
    }

    /// Explorer Kits let two more teams go, each to a place of its own.
    private static func testExpeditionTeams() {
        let saved = store.state
        defer {
            store.state = saved
            store.lastExpeditionReward = nil
            stage.syncActorsWithStore()
        }
        let pets = (0..<8).map { _ in OwnedPokemon(id: UUID(), speciesId: 19, isShiny: false, hatchedAt: Date(), growthEP: 0, isRoaming: false) }
        let ids = pets.map(\.id)
        store.state = PersistedState()
        store.state.owned = pets
        store.state.coins = 2_999
        check(store.expeditionSlots == 1 && store.price(of: .explorerKit) == 3_000 && !store.buyItem(.explorerKit) && store.state.coins == 2_999, "too few coins for the second team")
        check(store.startExpedition(destinationId: "mt_moon", pokemonIds: [ids[0], ids[1]]) && !store.startExpedition(destinationId: "shoal_cave", pokemonIds: [ids[2]]), "one team without a kit")
        store.state.coins = 11_500
        check(store.buyItem(.explorerKit) && store.expeditionSlots == 2 && store.state.coins == 8_500 && store.price(of: .explorerKit) == 8_000, "the second team")
        check(!store.startExpedition(destinationId: "mt_moon", pokemonIds: [ids[2]]), "one team at each place")
        check(!store.startExpedition(destinationId: "shoal_cave", pokemonIds: [ids[0]]), "nobody goes twice")
        check(store.startExpedition(destinationId: "shoal_cave", pokemonIds: [ids[2], ids[3]]) && ids.prefix(4).allSatisfy(store.isOnExpedition) && store.expeditionEligiblePokemon.count == 4, "two teams are out")
        check(!store.startExpedition(destinationId: "power_plant", pokemonIds: [ids[4]]), "no room for a third")
        check(store.buyItem(.explorerKit) && store.expeditionSlots == 3 && store.state.coins == 500 && store.startExpedition(destinationId: "power_plant", pokemonIds: [ids[4]]), "the third team")
        store.state.coins = 50_000
        check(!store.buyItem(.explorerKit) && store.sellShopItem(.explorerKit) == nil && store.state.coins == 50_000 && store.expeditionSlots == 3, "no fourth team, nothing to sell back")

        let data = (try? JSONEncoder().encode(store.state)) ?? Data()
        let copy = try? JSONDecoder().decode(PersistedState.self, from: data)
        check(copy?.expeditions == store.state.expeditions && copy?.expeditions.count == 3 && copy?.inventory.count(of: "explorer-kit") == 2, "a restart keeps every team and the kits")
        var json = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any] ?? [:]
        json["moreExpeditions"] = "?"
        let broken = try? JSONDecoder().decode(PersistedState.self, from: JSONSerialization.data(withJSONObject: json))
        check(broken?.owned.count == 8 && broken?.expeditions.count == 1, "unreadable teams never cost the save")
        json["moreExpeditions"] = nil
        let old = try? JSONDecoder().decode(PersistedState.self, from: JSONSerialization.data(withJSONObject: json))
        check(old?.expeditions.map(\.destinationId) == ["mt_moon"], "a save from before has its one team")

        check(store.claimExpeditionReward() == nil && store.state.expeditions.count == 3, "nobody is back yet")
        let second = store.state.expeditions[1]
        store.state.expeditions[1] = ActiveExpedition(id: second.id, destinationId: second.destinationId, pokemonIds: second.pokemonIds, startedAt: 0, endsAt: 1)
        check(store.claimExpeditionReward(store.state.expeditions[0].id) == nil, "a team on its way brings nothing")
        let before = store.state.coins, paid = store.claimExpeditionReward(second.id)
        check(paid?.destination.id == "shoal_cave" && store.state.coins >= before + (paid?.coinsEarned ?? 0) && store.state.expeditions.map(\.destinationId) == ["mt_moon", "power_plant"], "only the team that is back is paid")
        check(store.claimExpeditionReward(second.id) == nil && store.expeditionEligiblePokemon.count == 5, "and only once")
        store.cancelExpedition(store.state.expeditions[0].id)
        check(store.state.activeExpedition?.destinationId == "power_plant" && store.state.moreExpeditions.isEmpty && !store.isOnExpedition(ids[0]), "calling one team back leaves the other")
        check(store.startExpedition(destinationId: "mt_moon", pokemonIds: [ids[0]]), "the place is free again")
        store.cancelExpedition()
        check(store.state.expeditions.isEmpty, "everyone is back")
    }

    /// Coins become Egg progress: only the Egg's, and three times a day.
    private static func testRotoHatch() {
        let saved = store.state
        defer {
            store.state = saved
            stage.syncActorsWithStore()
        }
        let pet = OwnedPokemon(id: UUID(), speciesId: 25, isShiny: false, hatchedAt: Date(), growthEP: 5_000, isRoaming: true)
        store.state = PersistedState()
        store.state.owned = [pet]
        store.state.settings.manualHatchAndEvo = true
        store.state.egg.currentEP = 90_000
        store.state.coins = 99
        check(!store.buyItem(.rotoHatch) && store.state.coins == 99 && store.state.egg.currentEP == 90_000 && store.rotoHatchesLeft == 3, "too few coins, nothing changes")
        store.state.coins = 1_000
        check(store.buyItem(.rotoHatch) && store.state.coins == 900 && store.state.egg.currentEP == 102_000 && store.rotoHatchesLeft == 2, "a tenth of the Egg for 100 coins")
        check(store.state.owned == [pet], "the party gains nothing")
        check(store.buyItem(.rotoHatch) && store.buyItem(.rotoHatch) && store.state.pendingEggs.count == 1 && store.state.egg.currentEP == 6_000, "the Egg is full, the rest goes to the next one")
        check(!store.buyItem(.rotoHatch) && store.rotoHatchesLeft == 0, "no fourth one today")
        check(store.sellShopItem(.rotoHatch) == nil && store.state.coins == 700 && store.state.egg.currentEP == 6_000, "nothing to sell back, nothing lost")
        let copy = try? JSONDecoder().decode(PersistedState.self, from: JSONEncoder().encode(store.state))
        check(copy?.rotoHatchCount == 3 && copy?.rotoHatchDay == store.state.rotoHatchDay, "a restart keeps the count")
        store.state.rotoHatchDay = "2020-01-01"
        check(store.rotoHatchesLeft == 3 && store.buyItem(.rotoHatch) && store.rotoHatchesLeft == 2 && store.state.coins == 600, "three more on another day")
        let old = try? JSONDecoder().decode(PersistedState.self, from: Data("{}".utf8))
        check(old?.rotoHatchCount == 0 && old?.rotoHatchDay == "", "a save from before has used none")
        let best = PokemonRarity.allCases.map { $0.duplicateHatchCoinBonus + $0.releaseCoinRefund }.max()!
        check(Double(ShopItem.rotoHatch.price) / ProgressionConfig.rotoHatchShare > Double(best + ProgressionConfig.hatchCoinBonus), "no profit in buying Eggs")
    }

    /// Two Pokémon become one and two again, and neither can get lost.
    private static func testFusions() {
        let saved = store.state
        defer {
            store.state = saved
            stage.syncActorsWithStore()
        }
        let catalog = PokemonCatalog.shared
        let forms = catalog.allSpecies.flatMap { s in s.specialForms.filter { $0.kind == .fusion }.map { (s.id, $0) } }
        check(forms.count == 7 && forms.allSatisfy { _, form in PokemonCatalog.fusionItems.contains { $0.id == form.itemId } }, "every fusion has its item")
        check(Set(catalog.species(id: 646)!.fusions.map(\.partnerId)) == [643, 644] && Set(catalog.species(id: 800)!.fusions.map(\.partnerId)) == [791, 792]
            && Set(catalog.species(id: 898)!.fusions.map(\.partnerId)) == [896, 897] && catalog.species(id: 800)!.ultraForm != nil, "who fuses with whom")
        check(PokemonCatalog.allEvoItems.count == 26 && PokemonCatalog.keyItems.allSatisfy { PokemonCatalog.evoItemById[$0.id] == nil }
            && PokemonCatalog.fusionItems.allSatisfy { !catalog.fusionRecipes($0.id).isEmpty }, "the items are kept apart from the evolution items")

        // The item is bought once and stays
        let kyurem = fusionPet(646, 5_000, roaming: true), weak = fusionPet(644), strong = fusionPet(644, 90_000), out = fusionPet(644, 200_000, roaming: true)
        store.state.trades = []
        store.state.activeExpedition = nil
        store.state.owned = [kyurem, weak, strong, out]
        store.state.inventory = ItemInventory()
        store.state.coins = 1_999
        check(store.fusions(for: kyurem).isEmpty && !store.fuse(kyurem.id, into: "fusion_0001"), "no fusion without the item")
        check(store.recommendedFusionItems().map(\.item.id) == ["dna-splicers"], "the shop points at the item I could use")
        check(store.buyEvoItem("dna-splicers") && !store.buyEvoItem("dna-splicers") && store.state.coins == 999, "a key item is bought once")
        check(!store.buyEvoItem("reins-of-unity") && store.state.coins == 999, "not without the coins")
        check(store.sellEvoItem("dna-splicers") == nil && store.recommendedFusionItems().isEmpty, "and is not sold again")

        // Fusing takes the strongest one that rests, and both stay
        func pet(_ id: UUID) -> OwnedPokemon { store.state.owned.first { $0.id == id }! }
        check(store.fusions(for: kyurem).map(\.partner.id) == [strong.id], "the strongest one at rest is taken, white needs Reshiram")
        check(!store.fuse(kyurem.id, into: "fusion_0002"), "no white Kyurem without Reshiram")
        check(store.fuse(kyurem.id, into: "fusion_0001") && pet(kyurem.id).displayNameKo == "블랙큐레무" && store.state.owned.count == 4, "Kyurem becomes Black Kyurem")
        check(store.state.inventory.count(of: "dna-splicers") == 1, "the item is not used up")
        check(pet(kyurem.id).level == kyurem.level && pet(strong.id).growthEP == strong.growthEP, "levels stay")
        check(store.fusions(for: pet(kyurem.id)).isEmpty && !store.fuse(kyurem.id, into: "fusion_0001"), "only once")
        let expedition = ExpeditionDestination.all[0].id
        store.toggleRoaming(for: strong.id)
        store.setLeadPokemon(strong.id)
        check(!pet(strong.id).isRoaming && store.state.owned[0].id == kyurem.id, "the partner cannot roam")
        check(!store.startExpedition(destinationId: expedition, pokemonIds: [strong.id]) && !store.expeditionEligiblePokemon.contains { $0.id == strong.id },
              "nor go on an expedition")
        check(store.sendToProfessor(petId: strong.id) == nil && store.sendToProfessor(petId: kyurem.id) == nil
            && !store.canSendToProfessor(strong.id) && !store.canSendToProfessor(kyurem.id), "neither half goes to the professor")
        check(Set(store.tradablePokemon.map(\.id)) == [weak.id, out.id], "neither half is traded")
        check(!store.unlockSpecialForm(petId: weak.id, form: catalog.species(id: 646)!.fusions[0]), "a fusion is not unlocked like a Mega form")

        // Saved and read again
        func reread(_ change: (inout [String: Any]) -> Void = { _ in }) -> PersistedState {
            var json = try! JSONSerialization.jsonObject(with: JSONEncoder().encode(store.state)) as! [String: Any]
            change(&json)
            var state = try! JSONDecoder().decode(PersistedState.self, from: JSONSerialization.data(withJSONObject: json))
            state.repairFusions()
            return state
        }
        func edited(_ id: UUID, _ change: @escaping (inout [String: Any]) -> Void) -> PersistedState {
            reread { json in
                var owned = json["owned"] as! [[String: Any]]
                let i = owned.firstIndex { $0["id"] as? String == id.uuidString }!
                change(&owned[i])
                json["owned"] = owned
            }
        }
        check(reread().owned == store.state.owned, "a fusion survives a restart")
        // An older version does not know the partner and drops it when it saves
        let older = edited(kyurem.id) { $0["fusedPartnerId"] = nil }
        check(older.owned.count == 4 && older.owned.allSatisfy { $0.fusedPartnerId == nil && $0.activeFormId == nil }, "an older version leaves two Pokémon")
        for (what, broken) in [
            ("missing partner", edited(kyurem.id) { $0["fusedPartnerId"] = UUID().uuidString }),
            ("wrong partner", edited(kyurem.id) { $0["fusedPartnerId"] = $0["id"] }),
            ("unreadable partner", edited(kyurem.id) { $0["fusedPartnerId"] = ["x"] }),
            ("wrong look", edited(kyurem.id) { $0["activeFormId"] = "fusion_0002" }),
            ("no look", edited(kyurem.id) { $0["activeFormId"] = nil }),
        ] {
            check(broken.owned.count == 4 && broken.owned.allSatisfy { $0.fusedPartnerId == nil && $0.activeSpecialForm == nil }, "\(what) is undone")
        }
        let twice = edited(weak.id) { $0["speciesId"] = 646; $0["activeFormId"] = "fusion_0001"; $0["fusedPartnerId"] = strong.id.uuidString }
        check(twice.owned.filter { $0.fusedPartnerId != nil }.count == 1, "one Pokémon is part of one fusion")
        check(edited(strong.id) { $0["isRoaming"] = true }.owned.first { $0.id == strong.id }?.isRoaming == false, "the partner rests after loading")

        // Two again
        store.separate(kyurem.id)
        check(pet(kyurem.id).displayNameKo == "큐레무" && pet(strong.id).growthEP == strong.growthEP && store.state.owned.count == 4, "separating gives both back")
        check(store.tradablePokemon.count == 4 && store.canSendToProfessor(strong.id), "and both are free")

        // A partner on the desktop: the two of them stay there
        store.state.owned = [fusionPet(133, roaming: true), fusionPet(646), out]
        let resting = store.state.owned[1].id
        check(store.fuse(resting, into: "fusion_0001") && pet(resting).isRoaming && !pet(out.id).isRoaming, "the fusion takes the place on the desktop")

        // Away or promised: nothing changes
        store.state.owned = [fusionPet(133, roaming: true), fusionPet(646), weak]
        let home = store.state.owned[1].id
        check(store.startExpedition(destinationId: expedition, pokemonIds: [weak.id]) && store.fusions(for: pet(home)).isEmpty, "no partner that is away")
        store.cancelExpedition()
        check(store.fuse(home, into: "fusion_0001") && store.startExpedition(destinationId: expedition, pokemonIds: [home]), "a fused Pokémon can go on an expedition")
        store.separate(home)
        check(pet(home).fusedPartnerId == weak.id, "and is separated when it is back")
        store.cancelExpedition()

        // Necrozma: two fusions, and one more change from both
        let necrozma = fusionPet(800), solgaleo = fusionPet(791), lunala = fusionPet(792)
        store.state.owned = [necrozma, solgaleo, lunala]
        store.state.inventory.evoItems = ["n-solarizer": 1, "n-lunarizer": 1]
        check(store.recommendedFusionItems().isEmpty && store.fusions(for: necrozma).count == 2, "both fusions are open")
        check(store.fuse(necrozma.id, into: "fusion_0002") && store.fusedHost(of: lunala.id)?.id == necrozma.id, "Dawn Wings with Lunala")
        check(store.recommendedFusionItems().map(\.item.id) == ["ultranecrozium-z"] && store.ultraChange(for: pet(necrozma.id)) == nil, "Ultra Necrozma needs its item")
        store.state.inventory.evoItems["ultranecrozium-z"] = 1
        store.changeUltra(necrozma.id)
        check(pet(necrozma.id).displayNameKo == "울트라네크로즈마" && reread().owned == store.state.owned, "Ultra Necrozma, also after a restart")
        store.changeUltra(necrozma.id)
        check(pet(necrozma.id).activeFormId == "fusion_0002", "and back to the same fusion")
        store.changeUltra(necrozma.id)
        store.separate(necrozma.id)
        check(pet(necrozma.id).activeFormId == nil && store.tradablePokemon.count == 3, "separated from the ultra form")
        store.changeUltra(necrozma.id)
        check(pet(necrozma.id).activeFormId == nil, "no ultra form alone")
        let steeds = [fusionPet(898), fusionPet(896), fusionPet(897)]
        store.state.owned = steeds
        store.state.inventory.evoItems = ["reins-of-unity": 1]
        check(Set(store.fusions(for: steeds[0]).map(\.partner.speciesId)) == [896, 897], "one item for both steeds")
    }

    /// Deoxys changes at a meteorite it does not use up, and back only at the one for its usual look.
    private static func testFormChanges() {
        let saved = store.state
        defer {
            store.state = saved
            stage.syncActorsWithStore()
        }
        let catalog = PokemonCatalog.shared
        let looks = catalog.species(id: 386)!.formChanges
        check(catalog.allSpecies.filter { !$0.formChanges.isEmpty }.map(\.id).sorted() == [386, 483, 484, 487, 641, 642, 645, 720, 888, 889, 905] && looks.map(\.itemId) == ["meteorite-attack", "meteorite-defense", "meteorite-speed"],
              "Deoxys has three more looks")
        check(looks.allSatisfy { $0.hasCustomSprite && $0.shinyPath != nil } && PokemonCatalog.meteorites.count == 4, "and four meteorites")
        let sections = EvoItemCategory.evolution + EvoItemCategory.other
        check(sections.count == EvoItemCategory.allCases.count && Set(sections) == Set(EvoItemCategory.allCases)
            && PokemonCatalog.allEvoItems.allSatisfy { EvoItemCategory.evolution.contains($0.category) }
            && PokemonCatalog.keyItems.allSatisfy { EvoItemCategory.other.contains($0.category) }, "every item is in one of the shops")

        let deoxys = fusionPet(386, 5_000, roaming: true), other = fusionPet(133)
        func now() -> OwnedPokemon { store.state.owned.first { $0.id == deoxys.id }! }
        func offered() -> [String] { store.formChanges(for: now()).map(\.item.id) }
        store.state.trades = []
        store.state.activeExpedition = nil
        store.state.owned = [deoxys, other]
        store.state.inventory = ItemInventory()
        store.state.coins = 1_100
        check(offered().isEmpty && !store.changeForm(deoxys.id, with: "meteorite-attack"), "no change without a meteorite")
        check(store.recommendedKeyItems().map(\.item.id) == ["meteorite-attack", "meteorite-defense", "meteorite-speed"], "the shop points at the other looks")
        check(store.buyEvoItem("meteorite-attack") && !store.buyEvoItem("meteorite-attack") && store.state.coins == 600
            && store.sellEvoItem("meteorite-attack") == nil, "a meteorite is bought once and stays")
        check(store.changeForm(deoxys.id, with: "meteorite-attack") && now().displayNameKo == "테오키스 어택폼", "Attack Forme")
        check(store.state.inventory.count(of: "meteorite-attack") == 1 && now().level == deoxys.level && now().isRoaming, "nothing is used up or lost")
        check(offered().isEmpty && store.recommendedKeyItems().map(\.item.id) == ["meteorite-normal", "meteorite-defense", "meteorite-speed"],
              "the way back has its own meteorite")
        check(!store.unlockSpecialForm(petId: deoxys.id, form: looks[1]), "a look is not unlocked like a Mega form")

        // Saved, and given to a friend who saw it like this
        var read = try! JSONDecoder().decode(PersistedState.self, from: JSONEncoder().encode(store.state))
        read.repairFusions()
        check(read.owned == store.state.owned, "the look survives a restart")
        check(now().fits(now().looks), "a friend can ask for this look")

        check(store.buyEvoItem("meteorite-normal") && offered() == ["meteorite-normal"], "the meteorite for the usual look")
        check(store.changeForm(deoxys.id, with: "meteorite-normal") && now().activeFormId == nil && now().unlockedFormIds.isEmpty, "and back")
        store.state.inventory.evoItems = Dictionary(uniqueKeysWithValues: PokemonCatalog.meteorites.map { ($0.id, 1) })
        for look in looks {
            check(store.changeForm(deoxys.id, with: look.itemId!) && now().activeSpecialForm == look && offered().count == 3, "\(look.nameKo)")
        }
        check(store.recommendedKeyItems().isEmpty && store.formChanges(for: other).isEmpty, "nothing for other Pokémon")
        let expedition = ExpeditionDestination.all[0].id
        store.state.owned[0].isRoaming = false
        check(store.startExpedition(destinationId: expedition, pokemonIds: [deoxys.id]) && offered().isEmpty
            && !store.changeForm(deoxys.id, with: "meteorite-normal"), "not while it is away")
        store.state.activeExpedition = nil

        // One item for there and back
        for (species, item, there, back) in [(720, "prison-bottle", "굴레를 벗어난 후파", "굴레에 빠진 후파"), (487, "griseous-core", "오리진폼", "어나더폼"),
                                             (483, "adamant-crystal", "오리진폼", "디아루가"), (484, "lustrous-globe", "오리진폼", "펄기아"),
                                             (641, "reveal-glass", "영물폼", "화신폼"), (642, "reveal-glass", "영물폼", "화신폼"),
                                             (645, "reveal-glass", "영물폼", "화신폼"), (905, "reveal-glass", "영물폼", "화신폼"),
                                             (888, "rusted-sword", "검왕", "역전의 용사"), (889, "rusted-shield", "방패왕", "역전의 용사")] {
            let pet = fusionPet(species, 5_000, roaming: true), kind = catalog.species(id: species)!, look = kind.formChanges[0]
            func now() -> OwnedPokemon { store.state.owned[0] }
            func buttons() -> [String] {
                store.formChanges(for: now()).map { change in
                    let spoken = L10n.currentLanguage
                    defer { L10n.currentLanguage = spoken }
                    L10n.currentLanguage = .ko
                    return PokemonCatalog.lookName(change.item, change.form, of: kind)
                }
            }
            store.state.owned = [pet, other]
            store.state.inventory = ItemInventory()
            store.state.coins = 1_000
            check(kind.formChanges.count == 1 && kind.specialForms.count == 1 && look.itemId == item && look.hasOwnArt && look.hasCustomSprite == (look.shinyPath != nil)
                && look.usesFrontArt == [641, 642].contains(species), "\(look.nameKo) has its art, Shiny too")
            check(buttons().isEmpty && !store.changeForm(pet.id, with: item) && store.recommendedKeyItems().map(\.item.id) == [item], "\(item) is missing")
            check(store.buyEvoItem(item) && !store.buyEvoItem(item) && store.state.coins == 0 && store.sellEvoItem(item) == nil, "\(item) is bought once")
            check(buttons() == [there] && store.recommendedKeyItems().isEmpty, "\(item) offers \(there)")
            check(store.changeForm(pet.id, with: item) && now().activeSpecialForm == look && now().displayNameKo == look.nameKo && now().fits(now().looks), look.nameKo)
            if species == 888 {
                let spoken = L10n.currentLanguage
                L10n.currentLanguage = .ko
                _ = store.changeForm(pet.id, with: item)
                check(store.recentEvents.first?.message.contains("자시안이 원래 모습으로") == true, "자시안이")
                _ = store.changeForm(pet.id, with: item)
                check(store.recentEvents.first?.message.contains("자시안이 검왕으로 변했어요") == true, "검왕으로")
                L10n.currentLanguage = spoken
            }
            check(buttons() == [back] && store.recommendedKeyItems().isEmpty && store.state.inventory.count(of: item) == 1, "and offers \(back)")
            check(store.changeForm(pet.id, with: item) && now() == pet, "exactly as before")
            check(!store.changeForm(pet.id, with: "meteorite-normal") && !store.changeForm(other.id, with: item), "only the right item")
        }
    }

    private static func snapshotFusions() async {
        guard snapshotDir != nil else { return }
        let saved = store.state
        for item in PokemonCatalog.keyItems {
            let picture = await SpriteManager.shared.evoItemImage(slug: item.id)
            check(picture != nil, "\(item.nameEn) has a picture")
        }
        store.state.trades = []
        store.state.activeExpedition = nil
        store.state.coins = 5_000
        store.state.inventory = ItemInventory()
        let kyurem = fusionPet(646, 90_000, roaming: true), zekrom = fusionPet(644, 40_000), reshiram = fusionPet(643, 60_000)
        let necrozma = fusionPet(800, 90_000, roaming: true), solgaleo = fusionPet(791), calyrex = fusionPet(898, 20_000, roaming: true), spectrier = fusionPet(897)
        store.state.owned = [kyurem, necrozma, calyrex, zekrom, reshiram, solgaleo, spectrier]
        store.state.discoveredSpeciesIds.formUnion(store.state.owned.map(\.speciesId))
        func pages(_ step: String, _ pets: [(String, OwnedPokemon)]) async {
            for lang in [AppLanguage.ko, .en] {
                store.updateSettings { $0.language = lang }
                let ui = PopoverUIState()
                ui.selectedTab = .box
                await draw("ui_fusion_\(step)_box_\(lang)", MenuBarPopoverView(store: store, uiState: ui))
                for (name, pet) in pets {
                    let ui = PopoverUIState()
                    ui.openDetail(PokemonDetail(speciesId: pet.speciesId, petId: pet.id))
                    await draw("ui_fusion_\(step)_\(name)_\(lang)", MenuBarPopoverView(store: store, uiState: ui))
                }
                let shop = PopoverUIState()
                shop.selectedTab = .shop
                shop.shopSubTab = .other
                await draw("ui_fusion_\(step)_shop_\(lang)", MenuBarPopoverView(store: store, uiState: shop))
                await draw("ui_fusion_\(step)_home_\(lang)", MenuBarPopoverView(store: store, uiState: PopoverUIState()))
            }
        }
        await pages("none", [])
        store.state.inventory.evoItems = ["dna-splicers": 1, "n-solarizer": 1, "ultranecrozium-z": 1, "reins-of-unity": 1]
        await pages("ready", [("kyurem", kyurem)])
        check(store.fuse(kyurem.id, into: "fusion_0001") && store.fuse(necrozma.id, into: "fusion_0001") && store.fuse(calyrex.id, into: "fusion_0002"), "three fusions")
        await pages("done", [("kyurem", kyurem), ("zekrom", zekrom), ("necrozma", necrozma), ("calyrex", calyrex)])
        // All four looks next to each other, one of them Shiny
        let team = [nil, "change_0001", "change_0002", "change_0003"].map { form in
            OwnedPokemon(id: UUID(), speciesId: 386, isShiny: form == "change_0003", hatchedAt: Date(), growthEP: 60_000, isRoaming: true,
                         unlockedFormIds: form.map { [$0] } ?? [], activeFormId: form)
        }
        store.state.owned = team
        store.state.discoveredSpeciesIds.insert(386)
        store.state.inventory.evoItems = ["meteorite-attack": 1, "meteorite-normal": 1]
        await pages("deoxys", [("normal", team[0]), ("attack", team[1])])
        store.state.inventory.evoItems = Dictionary(uniqueKeysWithValues: PokemonCatalog.meteorites.map { ($0.id, 1) })
        await pages("deoxys_all", [("speed", team[3])])
        let four = [(720, "change_0001"), (487, nil), (483, "change_0001"), (484, "change_0001")].map { species, form in
            OwnedPokemon(id: UUID(), speciesId: species, isShiny: species == 484, hatchedAt: Date(), growthEP: 60_000, isRoaming: true,
                         unlockedFormIds: form.map { [$0] } ?? [], activeFormId: form)
        }
        store.state.owned = four
        store.state.discoveredSpeciesIds.formUnion(four.map(\.speciesId))
        store.state.inventory.evoItems = [:]
        await pages("origin_none", [])
        store.state.inventory.evoItems = Dictionary(uniqueKeysWithValues: PokemonCatalog.formItems.map { ($0.id, 1) })
        await pages("origin", [("hoopa", four[0]), ("giratina", four[1]), ("dialga", four[2]), ("palkia", four[3])])
        let genies = [(641, 0.0), (642, 1), (645, 2), (905, 3)].map { species, born in
            OwnedPokemon(id: UUID(), speciesId: species, isShiny: species == 642, hatchedAt: Date(timeIntervalSince1970: born), growthEP: 60_000, isRoaming: true,
                         unlockedFormIds: species == 905 ? [] : ["change_0001"], activeFormId: species == 905 ? nil : "change_0001")
        }
        store.state.owned = genies
        store.state.discoveredSpeciesIds.formUnion(genies.map(\.speciesId))
        await pages("genies", [("tornadus", genies[0]), ("landorus", genies[2]), ("enamorus", genies[3])])
        let crowned = [(888, true), (889, false)].map { species, changed in
            OwnedPokemon(id: UUID(), speciesId: species, isShiny: false, hatchedAt: Date(), growthEP: 60_000, isRoaming: true,
                         unlockedFormIds: changed ? ["change_0001"] : [], activeFormId: changed ? "change_0001" : nil)
        }
        store.state.owned = crowned
        store.state.discoveredSpeciesIds.formUnion(crowned.map(\.speciesId))
        await pages("crowned", [("zacian", crowned[0]), ("zamazenta", crowned[1])])
        let evolution = PopoverUIState()
        evolution.selectedTab = .shop
        evolution.shopSubTab = .evolution
        await draw("ui_shop_evolution", MenuBarPopoverView(store: store, uiState: evolution))
        store.state = saved
        stage.syncActorsWithStore()
    }

    /// Only what was used today counts: not the older part of a long conversation, nor an answer copied by a resumed session.
    private static func testTokenCounts() {
        let fm = FileManager.default
        let home = fm.temporaryDirectory.appendingPathComponent("token-test-\(UUID().uuidString)")
        defer { try? fm.removeItem(at: home) }
        let claude = home.appendingPathComponent(".claude/projects/demo"), agy = home.appendingPathComponent(".gemini/antigravity/conversations")
        for folder in [claude, agy] { try? fm.createDirectory(at: folder, withIntermediateDirectories: true) }
        let today = Int64(Calendar.current.startOfDay(for: Date()).timeIntervalSince1970)

        func answer(_ request: String, _ tokens: Int, at time: Int64) -> String {
            let stamp = ISO8601DateFormatter().string(from: Date(timeIntervalSince1970: TimeInterval(time)))
            return #"{"timestamp":"\#(stamp)","requestId":"\#(request)","message":{"usage":{"input_tokens":\#(tokens)}}}"# + "\n"
        }
        func write(_ name: String, _ lines: [String]) {
            try? lines.joined().write(to: claude.appendingPathComponent(name), atomically: true, encoding: .utf8)
        }
        func varint(_ value: Int64) -> [UInt8] {
            value < 128 ? [UInt8(value)] : [UInt8(value & 127) | 128] + varint(value >> 7)
        }
        func message(_ field: Int64, _ body: [UInt8]) -> [UInt8] { varint(field << 3 | 2) + varint(Int64(body.count)) + body }
        func number(_ field: Int64, _ value: Int64) -> [UInt8] { varint(field << 3) + varint(value) }
        func hex(_ bytes: [UInt8]) -> String { bytes.map { String(format: "%02x", $0) }.joined() }
        func conversation(_ name: String, steps: [Int64], answers: [(steps: [Int64], tokens: Int64)]) {
            var db: OpaquePointer?
            sqlite3_open(agy.appendingPathComponent(name).path, &db)
            defer { sqlite3_close(db) }
            var sql = "CREATE TABLE steps(idx integer primary key, metadata blob); CREATE TABLE gen_metadata(idx integer primary key, data blob);"
            for (i, time) in steps.enumerated() { sql += "INSERT INTO steps VALUES(\(i), x'\(hex(message(1, number(1, time) + number(2, 5))))');" }
            for (i, answer) in answers.enumerated() {
                let usage = message(1, message(4, number(2, answer.tokens) + number(3, 10) + number(5, 1_000)))
                let list = answer.steps.isEmpty ? [] : message(2, answer.steps.flatMap(varint))
                sql += "INSERT INTO gen_metadata VALUES(\(i), x'\(hex(usage + list))');"
            }
            check(sqlite3_exec(db, sql, nil, nil, nil) == SQLITE_OK, "\(name) written")
        }

        let first = answer("a", 100, at: today + 60), second = answer("b", 20, at: today + 120)
        write("one.jsonl", [answer("old", 9_000, at: today - 60), first, answer("a", 150, at: today + 61), second])
        write("resumed.jsonl", [first, second, answer("c", 3, at: today + 180)])
        let old = [Int64](repeating: today - 86_400, count: 200)
        conversation("long.db", steps: old + [today - 1, today, today + 50, today + 90],
                     answers: [([1, 2], 50_000_000), ([198, 199], 70_000_000), ([200], 400), ([201, 202], 500), ([203], 600)])
        conversation("untouched.db", steps: old, answers: [([5], 30_000_000)])
        let tracker = TokenTracker(home: home)
        let result = tracker.scanSyncForSelfTest()
        check(result.claudeToday == 173, "a request copied by a resumed session counts once (got \(result.claudeToday))")
        check(result.antigravityToday == 3_120, "only today's part of a long conversation counts (got \(result.antigravityToday))")
        write("resumed.jsonl", [first, second, answer("c", 3, at: today + 180), answer("d", 1_000, at: today + 200)])
        check(tracker.scanSyncForSelfTest().claudeToday == 1_173, "new answers are added, unchanged files stay")
    }

    /// Hatching and leveling stay linear across large token snapshots.
    private static func testLevelPacing() {
        let saved = store.state
        defer { store.state = saved; store.saveNow() }
        func scan(_ claude: Int64, day: String = "pacing-test") -> TokenScanResult {
            TokenScanResult(dayKey: day, claudeToday: claude, antigravityToday: 0, codexToday: 0,
                            geminiCliToday: 0, openCodeToday: 0, cursorToday: 0)
        }
        store.state.tokenBaseline = TokenBaseline()
        store.state.pendingEggs = []
        store.state.egg = .fresh()
        store.state.settings.manualHatchAndEvo = true
        store.state.settings.growthPace = 1
        for i in store.state.owned.indices { store.state.owned[i].growthEP = 0 }
        let sharers = store.state.owned.filter(\.isRoaming).count
        guard let id = store.state.owned.first(where: \.isRoaming)?.id else { return check(false, "level pacing needs a roaming pet") }
        store.state.settings.maxRoamingCount = sharers
        store.applyTokenSnapshot(scan(0))
        let coins = store.state.totalCoinsEarned
        store.applyTokenSnapshot(scan(100_000_000))
        store.applyTokenSnapshot(scan(400_000_000))
        store.applyTokenSnapshot(scan(400_000_000))
        check(store.state.pendingEggs.count == 1 && store.state.egg.tokenContributedEP == 60_000, "linear egg EP and duplicate scan")
        let grown = store.state.owned.first { $0.id == id }?.growthEP ?? 0
        let expected = 400.0 * ProgressionConfig.epPerMillionTokens / Double(sharers).squareRoot()
        check(abs(grown - expected) < 1, "400M tokens give \(Int(expected)) EP per pet (got \(Int(grown)))")
        check(store.state.totalCoinsEarned - coins >= 139, "coins keep the full token rate")
        let before = store.state
        store.applyTokenSnapshot(scan(10_000_000))
        check(store.state.egg.currentEP == before.egg.currentEP && store.state.totalTokensTracked == before.totalTokensTracked,
              "a corrected, lower count takes nothing away")
        store.applyTokenSnapshot(scan(12_000_000))
        check(store.state.egg.currentEP == before.egg.currentEP + 900, "the egg goes on from the corrected count")
        store.state = before
        store.state.settings.growthPace = 2.5
        store.applyTokenSnapshot(scan(400_000_000, day: "next-day"))
        check(store.state.pendingEggs.count == 5 && store.state.egg.currentEP == 30_000, "2.5x multi-egg carry")
    }

    /// Three matching Pokémon bring back 30% more coins; others keep the plain reward.
    private static func testExpeditionTypes() {
        let saved = store.state
        defer {
            store.state = saved
            store.lastExpeditionReward = nil
        }
        // Three Lv.1 Rattata (normal)
        let team = (0..<3).map { _ in
            OwnedPokemon(id: UUID(), speciesId: 19, isShiny: false, hatchedAt: Date(), growthEP: 0, isRoaming: false)
        }
        func run(_ destId: String) -> (coins: [Int], matches: Set<Int>) {
            var coins: [Int] = [], matches: Set<Int> = []
            for _ in 0..<40 {
                store.state.owned = saved.owned + team
                store.state.activeExpedition = ActiveExpedition(
                    id: "test", destinationId: destId, pokemonIds: team.map(\.id), startedAt: 0, endsAt: 1)
                let before = store.state.totalCoinsEarned
                guard let r = store.claimExpeditionReward() else { continue }
                if store.state.totalCoinsEarned - before < r.coinsEarned { matches.insert(-1) }  // not paid out
                coins.append(r.coinsEarned)
                matches.insert(r.typeMatches)
            }
            return (coins, matches)
        }
        let plain = run("viridian_forest"), suited = run("poni_plains")  // same length and base reward
        check(plain.matches == [0] && plain.coins.allSatisfy { (25...45).contains($0) }, "plain expedition reward \(plain.coins.min() ?? 0)~\(plain.coins.max() ?? 0)")
        check(suited.matches == [3] && suited.coins.allSatisfy { (31...55).contains($0) } && (suited.coins.max() ?? 0) > 45,
              "three type matches pay more \(suited.coins.min() ?? 0)~\(suited.coins.max() ?? 0)")
        let best = ExpeditionDestination.coinMultiplier(rarities: [.legendary, .legendary, .legendary], averageLevel: 100, typeMatches: 3)
        check(abs(best - 2.1) < 1e-9, "the best team earns 2.1 times the base coins")
        check(abs(ExpeditionDestination.coinMultiplier(rarities: [.common], averageLevel: 0, typeMatches: 0) - 1) < 1e-9, "one common Pokémon earns the base coins")
        store.state.activeExpedition = ActiveExpedition(id: "old", destinationId: "mt_moon", pokemonIds: [team[0].id], startedAt: 0, endsAt: 1)
        check(store.claimExpeditionReward() != nil, "an expedition started before the update can still be claimed")
    }

    private static func testDetailPages() {
        let all = PokemonCatalog.shared.allSpecies
        check(all.allSatisfy { PokedexText.of($0.id).map { !$0.genus.isEmpty && !$0.text.isEmpty && $0.height > 0 && $0.weight > 0 } ?? false },
              "every species has a Pokédex entry")
        check(all.allSatisfy { sp in sp.evolutions.allSatisfy { !$0.conditionLabel.isEmpty } && PokemonCatalog.shared.lineRoot(of: sp).evolvesFrom == nil },
              "every evolution has a condition and a first stage")
        check(all.flatMap(\.specialForms).allSatisfy { $0.artworkId != nil }, "every special form has official artwork")
        let ui = PopoverUIState()
        ui.selectedTab = .dex
        ui.openDetail(PokemonDetail(speciesId: 133))
        for _ in 0..<5 {
            ui.openDetail(PokemonDetail(speciesId: 134))
            ui.openDetail(PokemonDetail(speciesId: 133))
        }
        check(ui.detailStack.map(\.speciesId) == [133], "going through evolutions does not pile up pages")
        ui.closeDetail()
        check(ui.detailStack.isEmpty, "one step back leaves the evolutions")
        let owned = PokemonDetail(speciesId: 133, petId: UUID())
        ui.openDetail(owned)
        for id in [134, 135, 134] { ui.openDetail(PokemonDetail(speciesId: id)) }
        ui.closeDetail()
        check(ui.detailStack == [owned], "one step back returns to the owned Pokémon")
        ui.confirmReleasePetId = owned.petId
        ui.closeDetail()
        check(ui.confirmReleasePetId == nil, "leaving the page takes back the question about sending it away")
        ui.openDetail(owned)
        ui.toggleSettings()
        check(ui.detailStack.isEmpty && ui.selectedTab == .settings, "changing tabs closes the pages")
        ui.toggleSettings()
        check(ui.selectedTab == .dex, "the gear still returns to the Pokédex")
        check(!ui.showsPace, "the growth pace stays hidden")
        ui.toggleSettings()
        ui.toggleSettings(showingPace: true)
        check(ui.selectedTab == .settings && ui.showsPace, "the Option key lists the growth pace")
        ui.toggleSettings()
        check(ui.selectedTab == .dex && !ui.showsPace, "leaving the settings hides the growth pace again")

        func settings(_ json: String) -> AppSettings? { try? JSONDecoder().decode(AppSettings.self, from: Data(json.utf8)) }
        check(settings(#"{"paceMultiplier":2.5,"walkSpeed":1.5}"#).map { $0.growthPace == 1 && $0.walkSpeed == 1.5 } == true,
              "a pace from 2.0.0 or older goes back to 1x")
        check(settings(#"{"growthPace":2.5}"#)?.growthPace == 2.5, "the new pace is kept")

        check(GuideBook.sections.count == 12 && GuideBook.sections.allSatisfy { !$0.macItems.isEmpty }, "the guide loads")
        let pictures = GuideBook.sections.flatMap(\.macItems).compactMap(\.image)
        check(pictures.count == 8 && pictures.allSatisfy { GuideBook.picture($0) != nil }, "every guide picture loads")
        ui.openDetail(PokemonDetail(speciesId: 133))
        ui.showsGuide = true
        ui.showsGuide = false
        check(ui.detailStack.map(\.speciesId) == [133], "closing the guide returns to the page under it")
        ui.showsGuide = true
        ui.toggleSettings()
        check(!ui.showsGuide, "changing tabs closes the guide")
    }

    /// Draws the new cards without showing a window.
    private static func draw<V: View>(_ name: String, _ view: V) async {
        guard let dir = snapshotDir else { return }
        let host = NSHostingView(rootView: view.padding(10).background(Color(nsColor: .windowBackgroundColor)))
        host.frame = CGRect(origin: .zero, size: host.fittingSize)
        host.layoutSubtreeIfNeeded()
        try? await Task.sleep(nanoseconds: 700_000_000)  // thumbnails load asynchronously
        host.layoutSubtreeIfNeeded()
        guard let rep = host.bitmapImageRepForCachingDisplay(in: host.bounds) else { return }
        host.cacheDisplay(in: host.bounds, to: rep)
        try? rep.representation(using: .png, properties: [:])?.write(to: dir.appendingPathComponent("\(name).png"))
    }

    /// A closed popover must not keep the processor busy with its moving pictures. Nothing shows on the screen.
    private static func testClosedPopover() async {
        let anchor = NSWindow(contentRect: CGRect(x: 0, y: 0, width: 40, height: 20), styleMask: .borderless, backing: .buffered, defer: false)
        anchor.alphaValue = 0
        anchor.ignoresMouseEvents = true
        anchor.orderFrontRegardless()
        let ui = PopoverUIState(), popover = NSPopover()
        popover.animates = false
        popover.behavior = .applicationDefined
        popover.contentViewController = NSHostingController(rootView: MenuBarPopoverView(store: store, uiState: ui))
        ui.follow(popover)
        func open() {
            popover.show(relativeTo: anchor.contentView!.bounds, of: anchor.contentView!, preferredEdge: .minY)
            popover.contentViewController?.view.window?.alphaValue = 0
            popover.contentViewController?.view.window?.ignoresMouseEvents = true
        }
        /// Share of one processor core used in the next two seconds.
        func load() async -> Double {
            try? await Task.sleep(nanoseconds: 500_000_000)
            let start = clock()
            try? await Task.sleep(nanoseconds: 2_000_000_000)
            return Double(clock() - start) / Double(CLOCKS_PER_SEC) / 2
        }
        for detail in [false, true] {
            if detail, let pet = store.roamingPokemon.first { ui.openDetail(PokemonDetail(speciesId: pet.speciesId, petId: pet.id)) }
            open()
            check(popover.isShown && ui.isOpen, "the popover opens")
            if !detail {
                _ = await waitFor("moving pictures") { ThumbnailCache.shared.animatedThumbs.count >= Set(store.roamingPokemon.map(\.speciesId)).count }
            }
            let opened = await load()
            popover.performClose(nil)
            if popover.isShown { popover.close() }
            _ = await waitFor("the popover to close") { !ui.isOpen }
            let closed = await load()
            print(String(format: "[INFO] %@: open %.1f%%, closed %.1f%%", detail ? "detail page" : "home", opened * 100, closed * 100))
            check(opened > 0.02, "pictures move while the popover is open")
            check(closed < opened / 5, "pictures stand still in the closed popover")
            open()
            check(ui.isOpen, "the popover opens again")
            let again = await load()
            check(again > opened / 3, "pictures move again")
            popover.close()
        }
        anchor.orderOut(nil)
    }

    private static func snapshotUI() async {
        guard snapshotDir != nil else { return }
        store.state.miniGameStats.activeCoinsToday = 130
        let ui = PopoverUIState()
        for tab in [MainTab.home, .friends, .games, .settings] {
            ui.selectedTab = tab
            await draw("ui_tab_\(tab.rawValue)", MenuBarPopoverView(store: store, uiState: ui))
        }
        let spoken = store.state.settings.language, coins = store.state.coins
        for lang in [AppLanguage.ko, .en] {
            store.updateSettings { $0.language = lang }
            store.state.coins = 12_345
            store.availableUpdate = AppVersionInfo(version: "2.10.0", notes: "")
            for step in [AppUpdater.Step.idle, .working, .ready, .failed(.badDownload), .failed(.wrongPlace)] {
                AppUpdater.shared.step = step
                let name = "\(step)".prefix { $0.isLetter } + (step == .failed(.wrongPlace) ? "_place" : "")
                await draw("ui_update_\(name)_\(lang)", MenuBarPopoverView(store: store, uiState: ui).frame(height: 200, alignment: .top))
            }
            AppUpdater.shared.step = .idle
        }
        store.updateSettings { $0.language = spoken }
        store.state.coins = coins
        store.availableUpdate = nil
        ui.toggleSettings()
        check(ui.selectedTab == .games, "gear button returns to the previous tab")
        ui.toggleSettings()
        check(ui.selectedTab == .settings, "gear button opens the settings")
        ui.toggleSettings(showingPace: true)
        await draw("ui_tab_settings_pace", MenuBarPopoverView(store: store, uiState: ui))
        ui.selectedTab = .box
        ui.selectedExpeditionDestId = "shoal_cave"
        store.state.activeExpedition = nil
        let rested = store.expeditionEligiblePokemon.map(\.id)
        ui.selectedExpeditionPetIds = Array(rested.suffix(2))
        await draw("ui_tab_box", MenuBarPopoverView(store: store, uiState: ui))
        for sort in OwnedSort.allCases {
            store.updateSettings { $0.ownedSort = sort }
            for lang in [AppLanguage.ko, .en] {
                store.updateSettings { $0.language = lang }
                await draw("ui_box_\(sort)_\(lang)", OwnedList(store: store, uiState: ui).frame(width: 366))
            }
        }
        store.updateSettings { $0.ownedSort = .generation; $0.language = spoken }
        let language = store.state.settings.language
        store.updateSettings { $0.language = .en }
        await draw("ui_tab_box_en", MenuBarPopoverView(store: store, uiState: ui))
        store.updateSettings { $0.language = language }
        if store.startExpedition(destinationId: "shoal_cave", pokemonIds: Array(rested.suffix(2))) {
            await draw("ui_tab_box_away", MenuBarPopoverView(store: store, uiState: ui))
            store.state.inventory.evoItems[ExpeditionDestination.kitId] = 1
            for lang in [AppLanguage.ko, .en] {
                store.updateSettings { $0.language = lang }
                ui.showsExpeditionPicker = false
                await draw("ui_teams_\(lang)", MenuBarPopoverView(store: store, uiState: ui))
                ui.showsExpeditionPicker = true
                await draw("ui_teams_picker_\(lang)", MenuBarPopoverView(store: store, uiState: ui))
            }
            ui.showsExpeditionPicker = false
            store.updateSettings { $0.language = language }
            store.state.inventory.evoItems[ExpeditionDestination.kitId] = nil
            store.cancelExpedition()
        }
        store.state.discoveredSpeciesIds.formUnion([133, 134, 136, 197, 281])
        store.state.discoveredShinyIds.insert(133)
        let away = store.state.owned.first { $0.speciesId == 984 } ?? store.state.owned[0]
        let pages: [(String, PokemonDetail, AppLanguage)] = [
            ("pet", PokemonDetail(speciesId: away.speciesId, petId: away.id), .ko),
            ("eevee", PokemonDetail(speciesId: 133), .ko),
            ("kirlia", PokemonDetail(speciesId: 281), .ko),
            ("unknown", PokemonDetail(speciesId: 6), .ko),
            ("eevee_en", PokemonDetail(speciesId: 133), .en),
            ("pet_en", PokemonDetail(speciesId: away.speciesId, petId: away.id), .en),
        ]
        for (name, page, lang) in pages {
            store.updateSettings { $0.language = lang }
            let ui = PopoverUIState()
            ui.openDetail(page)
            await draw("ui_detail_\(name)", MenuBarPopoverView(store: store, uiState: ui))
        }
        // Everything that can be done with one Pokémon, which goes on in a second line
        let saved = store.state
        if let i = store.state.owned.firstIndex(where: { $0.speciesId == 6 }) ?? store.state.owned.indices.first {
            store.state.owned[i].speciesId = 6
            store.state.owned[i].activeFormId = nil
            store.state.inventory.megaStones = 2
            store.state.inventory.maxSoups = 1
            store.state.inventory.rareCandies = 3
            for lang in [AppLanguage.ko, .en] {
                store.updateSettings { $0.language = lang }
                let ui = PopoverUIState()
                ui.openDetail(PokemonDetail(speciesId: 6, petId: store.state.owned[i].id))
                await draw("ui_detail_care_\(lang)", MenuBarPopoverView(store: store, uiState: ui))
                ui.confirmReleasePetId = store.state.owned[i].id
                await draw("ui_detail_send_\(lang)", MenuBarPopoverView(store: store, uiState: ui))
            }
        }
        store.state = saved
        await snapshotFlipCards()
        for lang in [AppLanguage.en, .ko] {
            store.updateSettings { $0.language = lang }
            let ui = PopoverUIState()
            await draw("ui_guide_home_\(lang)", MenuBarPopoverView(store: store, uiState: ui))
            ui.showsGuide = true
            await draw("ui_guide_list_\(lang)", MenuBarPopoverView(store: store, uiState: ui))
            for section in GuideBook.sections {
                ui.guideSection = section.id
                await draw("ui_guide_\(section.id)_\(lang)", GuideView(uiState: ui).frame(width: 390, height: 1_300))
            }
        }
        await draw("ui_settings", MiniGameSettingsCard(store: store).frame(width: 366))
        await draw("ui_debug", MiniGameDebugCard(store: store))
    }

    // MARK: Updating

    /// Works on throwaway apps next to the releases that scripts/test_update.sh serves.
    /// Opening at login, with a stand-in for the list macOS keeps. The real one is never touched.
    private static func testLoginItem() {
        let item = LoginItem.shared, real = item.system, settings = store.state.settings
        defer { item.system = real; store.state.settings = settings }
        var listed = SMAppService.Status.notFound, build = "one", opened = 0, refuses = false
        var app = URL(fileURLWithPath: "/Applications/PokeRoam.app")
        item.system = LoginItem.System(
            status: { listed },
            register: { if refuses || listed == .requiresApproval { throw CocoaError(.featureUnsupported) } else { listed = .enabled } },
            unregister: { listed = .notRegistered },
            openSettings: { opened += 1 }, app: { app }, build: { build }
        )
        func saved() -> String { store.state.settings.loginItemBuild }

        item.keepAfterUpdate()
        item.refresh()
        check(item.status == .off && listed == .notFound, "nobody is put on the list without asking")
        item.set(true)
        check(item.status == .on && saved() == "one", "the checkbox puts the app on the list")
        item.set(false)
        check(item.status == .off && saved().isEmpty, "and takes it off")

        item.set(true)
        (listed, build) = (.notFound, "two")
        item.keepAfterUpdate()
        check(item.status == .on && saved() == "two", "an update that drops the app from the list puts it back")
        build = "three"
        item.keepAfterUpdate()
        check(item.status == .on && saved() == "three", "an update that keeps it on the list changes nothing")
        listed = .notRegistered
        item.keepAfterUpdate()
        check(item.status == .off && saved().isEmpty, "taken off the list by the user, it stays off")
        build = "four"
        item.keepAfterUpdate()
        check(listed == .notRegistered, "also after the next update")

        item.set(true)
        (listed, build) = (.requiresApproval, "five")
        item.keepAfterUpdate()
        check(item.status == .blocked && saved().isEmpty && opened == 0, "switched off in System Settings, it stays off")
        item.set(true)
        check(item.status == .blocked && opened == 1, "the checkbox then leads to System Settings")
        (listed, refuses) = (.notFound, true)
        item.set(true)
        check(item.status == .failed && saved().isEmpty, "a refusal is shown")
        item.refresh()
        check(item.status == .off, "the hint goes away the next time")

        (refuses, app) = (false, URL(fileURLWithPath: "/private/var/folders/x/AppTranslocation/1/d/PokeRoam.app"))
        item.set(true)
        check(item.status == .wrongPlace && listed == .notFound, "a hidden copy of the app is not put on the list")
        store.state.settings.loginItemBuild = "five"
        item.keepAfterUpdate()
        check(saved() == "five", "and does not forget the choice")
        app = URL(fileURLWithPath: "/work/.build/debug")
        item.refresh()
        check(item.status == .wrongPlace, "neither is a build outside an app")
        let kept = try? JSONDecoder().decode(AppSettings.self, from: JSONEncoder().encode(store.state.settings))
        check(kept?.loginItemBuild == "five", "the choice is saved")
        check((try? JSONDecoder().decode(AppSettings.self, from: Data("{}".utf8)))?.loginItemBuild == "", "older saves start with it off")
        check(real.build().count == 40, "each build of the app can be told apart")
    }

    private static func testUpdater() async {
        let env = ProcessInfo.processInfo.environment, files = FileManager.default
        guard let api = env["UPDATE_TEST_API"].flatMap(URL.init(string:)), let folder = env["UPDATE_TEST_DIR"] else {
            return check(false, "run scripts/test_update.sh")
        }
        AppUpdater.testAPI = api
        let updater = AppUpdater.shared
        AppUpdater.calmCheck = 0.2
        if env["UPDATE_TEST_SELF"] == "automatic" {
            // The same, but alone and only after the user has stopped using the app
            let free = Date().addingTimeInterval(2)
            updater.isBusy = { Date() < free }
            store.state.settings.autoUpdate = true
            store.availableUpdate = AppVersionInfo(version: "9.9.9", notes: "")
            updater.updateIfAutomatic(to: "9.9.9")
            _ = await waitFor("the download") { updater.step == .ready }
            while Date() < free {
                if FriendSyncService.loadLocalVersion().version != "1.0.0" { return check(false, "the app was replaced while in use") }
                try? await Task.sleep(nanoseconds: 50_000_000)
            }
            _ = await waitFor("the app to end") { updater.step != .ready }
            return check(false, "the app could not replace itself")
        }
        if env["UPDATE_TEST_SELF"] != nil {
            // This app replaces itself, ends and opens the new one, which leaves a note for the script
            updater.update(to: "9.9.9")
            _ = await waitFor("the app to end") { updater.step != .working }
            return check(false, "the app could not replace itself")
        }
        func replace(_ app: URL, with version: String) async throws -> URL {
            let fresh = try await AppUpdater.prepare(version, nextTo: app)
            try AppUpdater.swap(fresh, app)
            return fresh
        }
        let dir = URL(fileURLWithPath: folder)
        let place = dir.appendingPathComponent("place"), app = place.appendingPathComponent("PokeRoam.app")
        func version(_ app: URL) -> String? {
            (try? Data(contentsOf: app.appendingPathComponent("Contents/Resources/version.json")))
                .flatMap { try? JSONDecoder().decode(AppVersionInfo.self, from: $0) }?.version
        }
        func reset() {
            try? files.removeItem(at: place)
            try? files.createDirectory(at: place, withIntermediateDirectories: true)
            try? files.copyItem(at: dir.appendingPathComponent("old/PokeRoam.app"), to: app)
        }
        let bad: [(version: String, why: String, failure: AppUpdater.Failure)] = [
            ("9.9.1", "wrong checksum", .badDownload), ("9.9.2", "another version inside", .badApp),
            ("9.9.3", "changed after signing", .badApp), ("9.9.4", "another app inside", .badApp),
            ("9.9.5", "no file for macOS", .noRelease), ("9.9.6", "no such release", .noRelease),
            ("9.9.7", "file on another server", .noRelease), ("9.9.8", "no checksum", .noRelease),
        ]
        reset()
        for (release, why, expected) in bad {
            do {
                _ = try await replace(app, with: release)
                check(false, "\(why) is refused")
            } catch {
                check(error as? AppUpdater.Failure == expected, "\(why): \(error)")
            }
            check(version(app) == "1.0.0", "\(why) leaves the app alone")
        }
        for release in ["9.9.9", "2.0.2"] where release == "9.9.9" || env["UPDATE_TEST_REAL"] != nil {
            reset()
            do {
                let old = try await replace(app, with: release)
                check(version(app) == release && version(old) == "1.0.0", "\(release) takes the place of the old app")
                check(getxattr(app.path, "com.apple.quarantine", nil, 0, 0, 0) < 0, "\(release) opens without the first launch warning")
                try? files.removeItem(at: old.deletingLastPathComponent())
            } catch {
                check(false, "\(release): \(error)")
            }
        }

        check((try? AppUpdater.replaceableApp(app)) == app, "an app in a normal folder can be replaced")
        for path in ["/private/var/folders/x/AppTranslocation/1/d/PokeRoam.app", "/usr/bin", "/System/Applications/Chess.app"] {
            check((try? AppUpdater.replaceableApp(URL(fileURLWithPath: path))) == nil, "\(path) cannot be replaced")
        }

        // The automatic update, up to the moment of the restart
        reset()
        AppUpdater.testApp = app
        updater.isBusy = { true }
        func offer(_ version: String) {
            store.availableUpdate = AppVersionInfo(version: version, notes: "")
            updater.updateIfAutomatic(to: version)
        }
        check(!store.state.settings.autoUpdate, "nobody is updated without asking")
        offer("9.9.9")
        check(updater.step == .idle, "switched off, nothing is downloaded")
        store.state.settings.autoUpdate = true
        store.state.settings.autoUpdatedTo = "9.9.9"
        offer("9.9.9")
        check(updater.step == .idle, "it restarts only once for a version")
        store.state.settings.autoUpdatedTo = "9.9.8"
        offer("9.9.9")
        check(updater.step == .working, "a version after that one is downloaded")
        _ = await waitFor("the download") { updater.step == .ready }
        try? await Task.sleep(nanoseconds: 1_000_000_000)
        check(updater.step == .ready && version(app) == "1.0.0", "it waits while the app is in use")
        store.state.settings.autoUpdate = false
        _ = await waitFor("the update to be called off") { updater.step == .idle }
        check(version(app) == "1.0.0", "switched off while it waits, the app stays")
        store.state.settings.autoUpdate = true
        offer("9.9.9")
        _ = await waitFor("the second download") { updater.step == .ready }
        store.availableUpdate = AppVersionInfo(version: "9.9.10", notes: "")
        _ = await waitFor("the older one to be dropped") { updater.step == .idle }
        check(version(app) == "1.0.0" && store.state.settings.autoUpdatedTo == "9.9.8", "an even newer version goes first")
        AppUpdater.testApp = URL(fileURLWithPath: "/private/var/folders/x/AppTranslocation/1/d/PokeRoam.app")
        offer("9.9.9")
        _ = await waitFor("the hint") { updater.step != .working }
        check(updater.step == .failed(.wrongPlace), "the user is told to move the app")
        AppUpdater.testApp = app
        updater.step = .idle
        offer("9.9.1")
        _ = await waitFor("the bad download") { updater.step != .working }
        check(updater.step == .idle && version(app) == "1.0.0", "a failure nobody waits for is not reported")
        offer("9.9.9")
        check(updater.step == .idle, "after a failure it waits before the next try")

        let events = store.recentEvents.count
        store.noteAutomaticUpdate()
        check(store.recentEvents.count == events && store.state.settings.autoUpdatedTo == "9.9.8", "no news while the old app still runs")
        store.state.settings.autoUpdatedTo = store.localAppVersion
        store.noteAutomaticUpdate()
        store.noteAutomaticUpdate()
        check(store.recentEvents.count == events + 1 && store.state.settings.autoUpdatedTo.isEmpty, "the new version is announced once")
        let kept = try? JSONDecoder().decode(AppSettings.self, from: JSONEncoder().encode(store.state.settings))
        check(kept?.autoUpdate == true, "the checkbox is saved")
        check((try? JSONDecoder().decode(AppSettings.self, from: Data("{}".utf8)))?.autoUpdate == false, "older saves start with it off")

        // An app that macOS cannot open: the old one comes back and opens
        reset()
        let old = dir.appendingPathComponent("aside/PokeRoam.app"), note = dir.appendingPathComponent("opened-1.0.0")
        try? files.createDirectory(at: old.deletingLastPathComponent(), withIntermediateDirectories: true)
        try? files.moveItem(at: app, to: old)
        try? files.copyItem(at: dir.appendingPathComponent("broken/PokeRoam.app"), to: app)
        try? AppUpdater.reopen(app, old: old, after: 99_999_999)
        for _ in 0..<150 where !files.fileExists(atPath: note.path) { try? await Task.sleep(nanoseconds: 100_000_000) }
        check(files.fileExists(atPath: note.path) && version(app) == "1.0.0", "the old app comes back when the new one cannot open")
    }

    /// Both sides of the picture on a detail page, and steps of the turn.
    private static func snapshotFlipCards() async {
        let catalog = PokemonCatalog.shared
        let cards: [(id: Int, shiny: Bool, form: SpecialFormKind?)] = [
            (25, false, nil), (133, true, nil), (700, false, nil), (937, false, nil), (6, false, .mega), (143, false, .gmax),
        ]
        let shown = cards.compactMap { card in catalog.species(id: card.id).map { ($0, card.shiny, $0.specialForms.first { $0.kind == card.form }) } }
        for (sp, shiny, form) in shown {
            let picture = await SpriteManager.shared.officialArtwork(species: sp, isShiny: shiny, specialForm: form)
            check(picture.map { $0.size.width > 100 && $0.size.height > 100 } ?? false, "\(form?.nameKo ?? sp.nameKo) has official artwork")
        }
        await draw("ui_flip_cards", VStack(spacing: 10) {
            ForEach([false, true], id: \.self) { back in
                HStack(spacing: 10) {
                    ForEach(shown, id: \.0.id) { sp, shiny, form in
                        PokemonFlipCard(species: sp, isShiny: shiny, specialForm: form, tint: .blue, state: FlipCardState(showsArtwork: back))
                    }
                }
            }
        })
        let turning = ImageRenderer(content: HStack(spacing: 10) {
            ForEach([0.0, 45, 80, 100, 135, 180], id: \.self) { angle in
                CardTurn(angle: angle, front: Text("앞면 F").frame(width: 112, height: 112).background(.blue),
                         back: Text("뒷면 F").frame(width: 112, height: 112).background(.orange))
            }
        }.padding(10))
        if let dir = snapshotDir, let picture = turning.cgImage {
            try? NSBitmapImageRep(cgImage: picture).representation(using: .png, properties: [:])?
                .write(to: dir.appendingPathComponent("ui_flip_turning.png"))
        }

        let state = FlipCardState()
        state.turn()
        check(state.showsArtwork && state.attempt == 0, "a click shows the artwork")
        await state.load(species: shown[0].0, isShiny: false, specialForm: nil)
        check(state.artwork != nil && !state.failed, "the artwork is on the back")
        let missing = PokemonSpecialForm(formId: "none", kind: .mega, nameKo: "", spritePath: nil, shinyPath: nil, hasCustomSprite: false)
        await state.load(species: shown[0].0, isShiny: false, specialForm: missing)
        check(state.artwork == nil && state.failed, "missing artwork is reported")
        state.turn()
        check(!state.showsArtwork && state.attempt == 1, "the next click tries again")
    }

    // MARK: Profile sharing (needs scripts/sync_test_server.mjs)

    private struct Upload: Decodable {
        let code: String
        let status: Int
        let profile: FriendProfile
    }

    private static func server(_ path: String) async -> Data {
        guard let base = FriendSyncService.testServerURL, let url = URL(string: base + path) else { return Data() }
        return (try? await URLSession.shared.data(from: url).0) ?? Data()
    }

    private static func uploads() async -> [Upload] {
        (try? JSONDecoder().decode([Upload].self, from: await server("/__log"))) ?? []
    }

    private static func onServer(_ code: String) async -> FriendProfile? {
        try? JSONDecoder().decode(FriendProfile.self, from: await server("/api/profile/\(code)"))
    }

    private static func settled() async {
        try? await Task.sleep(nanoseconds: 150_000_000)
        _ = await waitFor("the sync to finish") { !store.isPublishingProfile }
    }

    private static func isEmpty(_ p: FriendProfile?) -> Bool {
        guard let p else { return false }
        return p.roaming.isEmpty && p.nickname == "트레이너" && p.discoveredCount == 0 && p.shinyCount == 0
            && p.totalOwned == 0 && p.todayTokens == nil && p.totalTokens == nil && p.box == nil
    }

    /// The same text is checked in windows/tests/test_sharing.py.
    private static func testBoxCode() {
        let pets = [
            FriendRoamingPet(speciesId: 25, level: 12, gender: .male),
            FriendRoamingPet(speciesId: 6, level: 50, gender: .female, isShiny: true, activeFormId: "mega_0001"),
            FriendRoamingPet(speciesId: 132, level: 100),
        ]
        check(FriendBoxCode.encode(pets) == "25m12,6fs50~mega_0001,132n100", "a list is written: \(FriendBoxCode.encode(pets))")
        check(FriendBoxCode.decode("25m12,6fs50~mega_0001,132n100") == pets, "and read back")
        let bad = ",,~,m,25,25m,25m0,25m101,25x5,-25m5,99999m5,25ms,25m5s,~mega_0001,가m5,25m٣,25m7"
        check(FriendBoxCode.decode(bad) == [FriendRoamingPet(speciesId: 25, level: 7, gender: .male)], "damaged entries are skipped")
        check(FriendBoxCode.decode(String(repeating: "25m7,", count: 100_000)).count == 800, "an endless list is cut")
        let many = Array(repeating: pets[1], count: 1_000), text = FriendBoxCode.encode(many)
        check(text.count <= FriendBoxCode.maxLength && FriendBoxCode.decode(text).count > 200, "a long list is cut between two Pokémon")
    }

    /// Everything I own, shown to friends only after I agreed to it.
    private static func testBox() async {
        let party = store.state.owned
        func pet(_ id: Int, _ ep: Double, roaming: Bool, shiny: Bool = false, form: String? = nil) -> OwnedPokemon {
            var pet = OwnedPokemon(id: UUID(), speciesId: id, isShiny: shiny, hatchedAt: Date(), growthEP: ep, isRoaming: roaming)
            pet.activeFormId = form
            return pet
        }
        store.state.owned = [pet(10, 0, roaming: false), pet(25, 5_000, roaming: true), pet(6, 90_000, roaming: false, shiny: true, form: "mega_0001")]

        // Unless I choose otherwise, friends see the roaming party alone
        _ = await server("/__mode?reset=1")
        store.state.friendShare = FriendShareConfig()
        store.state.friendShare.sharingEnabled = true
        store.publishMyProfile()
        await settled()
        var seen = await onServer(store.state.friendShare.friendCode)
        check(store.state.friendShare.shareBox == nil && seen?.roaming.count == 1 && seen?.box == nil && seen?.hiddenCount == 2, "only the roaming party is shown at first")
        store.updateFriendShareConfig(nickname: "그린", shareBox: true, token: nil)
        store.publishMyProfile()
        await settled()
        seen = await onServer(store.state.friendShare.friendCode)
        check(seen?.boxPets.map(\.speciesId) == [6, 10] && seen?.boxPets.first?.isShiny == true && seen?.boxPets.first?.activeFormId == "mega_0001"
            && seen?.hiddenCount == 0, "the server passes the list on, highest level first")
        store.updateFriendShareConfig(nickname: "그린", shareBox: false, token: nil)
        store.publishMyProfile()
        await settled()
        seen = await onServer(store.state.friendShare.friendCode)
        check(seen?.box == nil && seen?.roaming.count == 1, "party only takes it back")
        let saved = try? JSONDecoder().decode(PersistedState.self, from: JSONEncoder().encode(store.state))
        check(saved?.friendShare.shareBox == false, "the choice is saved")
        store.startSharing()
        await settled()
        check(store.state.friendShare.shareBox == false, "starting again keeps the choice")
        var other = otherSave()
        other.friendShare.shareBox = true
        store.restoreCloudSave(other, gistId: "test")
        await settled()
        check(store.state.friendShare.shareBox == false, "a restored save does not change it")
        store.stopSharing()
        await settled()
        await freshShare(on: true)
        seen = await onServer(store.state.friendShare.friendCode)
        check(store.state.friendShare.shareBox != true && seen?.roaming.isEmpty == false && seen?.box == nil, "new sharing shows the roaming party only")
        store.stopSharing()
        await settled()
        check(isEmpty(await onServer(store.state.friendShare.friendCode)), "stopping takes the list down too")

        // With everything shown, the largest profile still fits
        store.state.owned = (0..<900).map { pet(6, 1e9, roaming: $0 < 30, shiny: true, form: "mega_0001") }
        store.state.friendShare.shareTokens = true
        store.updateFriendShareConfig(nickname: String(repeating: "가", count: 24), shareBox: true, token: nil)
        store.startSharing()
        await settled()
        seen = await onServer(store.state.friendShare.friendCode)
        let size = (try? JSONEncoder().encode(store.buildMyFriendProfile()).count) ?? 0
        check(await uploads().last?.status == 200 && seen?.roaming.count == 12 && (seen?.boxPets.count ?? 0) > 200 && size < 6_144, "900 Pokémon fit into \(size) bytes")
        check((seen?.hiddenCount ?? 0) > 0, "and the rest is counted")

        // A friend's list counts as seen
        store.state.friendShare.shareTokens = false
        store.stopSharing()
        await settled()
        store.state.owned = party
        store.state.discoveredSpeciesIds.subtract([150, 151])
        store.state.seenSpeciesIds.subtract([150, 151])
        let friend = FriendProfile(nickname: "레드", platform: "windows", updatedAt: 0, discoveredCount: 2, shinyCount: 0, totalOwned: 2,
                                   roaming: [FriendRoamingPet(speciesId: 150, level: 5)], box: "151n7")
        var put = URLRequest(url: URL(string: "\(FriendSyncService.workerBaseURL)/api/profile/RED234")!)
        put.httpMethod = "PUT"
        put.setValue("Bearer 0123456789abcdef", forHTTPHeaderField: "Authorization")
        put.httpBody = try? JSONEncoder().encode(friend)
        _ = try? await URLSession.shared.data(for: put)
        store.addFriend(sourceInput: "RED234")
        _ = await waitFor("the friend to load") { store.state.friends.first { $0.friendCode == "RED234" }?.cachedProfile != nil }
        check(store.state.seenSpeciesIds.isSuperset(of: [150, 151]), "a friend's whole list counts as seen")

        // The page over the Friends tab
        let ui = PopoverUIState()
        ui.selectedTab = .friends
        ui.friendBoxId = store.state.friends.first { $0.friendCode == "RED234" }?.id
        ui.openDetail(PokemonDetail(speciesId: 151, friendPet: FriendRoamingPet(speciesId: 151, level: 7)))
        ui.openDetail(PokemonDetail(speciesId: 150))
        ui.closeDetail()
        check(ui.detailStack.isEmpty && ui.friendBoxId != nil, "one step back from a detail page returns to the friend's list")
        ui.toggleSettings()
        check(ui.friendBoxId == nil, "changing tabs closes the list")
        store.state.friends.removeAll { $0.friendCode == "RED234" }
    }

    // MARK: Trades

    /// The other trainer, who talks to the server directly.
    private static let rival = (code: "RVL234", secret: "0123456789abcdef0123456789abcdef")

    private struct Row: Decodable { let id: String, status: String, from_code: String, reply: String?, from_done: Int }

    private static func rows() async -> [Row] { (try? JSONDecoder().decode([Row].self, from: await server("/__trades"))) ?? [] }

    private static func someone(_ speciesId: Int, level: Int = 30, shiny: Bool = false, everstone: Bool = false, forms: [String] = []) -> OwnedPokemon {
        OwnedPokemon(
            id: UUID(), speciesId: speciesId, isShiny: shiny, hatchedAt: Date(timeIntervalSince1970: 1_760_000_000),
            growthEP: PokemonCatalog.shared.epThreshold(for: speciesId, level: level) + 1, isRoaming: false, unlockedFormIds: forms,
            activeFormId: forms.first, isHoldingEverstone: everstone, gender: .male, nature: .jolly, friendship: 80, stepsWalked: 1234
        )
    }

    private static func traded() async {
        try? await Task.sleep(nanoseconds: 20_000_000)
        _ = await waitFor("the trades to settle") { !store.isTrading }
    }

    private static func rivalDoes(_ action: String, _ id: String, pet: OwnedPokemon? = nil, want: FriendRoamingPet? = nil) async -> TradeAnswer? {
        try? await FriendSyncService.shared.changeTrade(
            id, action, code: rival.code, secret: rival.secret, to: store.state.friendShare.friendCode, give: pet, want: want)
    }

    private static func startTrading(with party: [OwnedPokemon]) async {
        _ = await server("/__mode?reset=1")
        store.state.trades = []
        store.state.owned = party
        store.state.activeExpedition = nil
        await freshShare(on: true)
        var profile = store.buildMyFriendProfile()
        profile.nickname = "그린"
        _ = try? await FriendSyncService.shared.publishToWorker(profile, code: rival.code, secret: rival.secret)
        store.state.friends = [FriendEntry(id: UUID(), sourceUrl: "", gistId: nil, friendCode: rival.code, cachedProfile: profile)]
        await traded()
    }

    private static func testTrades() async {
        guard FriendSyncService.testServerURL?.hasPrefix("http://127.0.0.1:") == true else {
            check(false, "POKEROAM_SYNC_URL must point at scripts/sync_test_server.mjs")
            return
        }
        // The same text is checked in windows/tests/test_trades.py
        let text = #"{"id":"8B2A4A0E-5B0B-4E0C-9F43-0A6F4E0B7C11","speciesId":6,"isShiny":true,"hatchedAt":781692800.5,"growthEP":150000.5,"isRoaming":false,"unlockedFormIds":["mega_0001"],"activeFormId":"mega_0001","isHoldingEverstone":true,"gender":"male","nature":"jolly","friendship":80,"stepsWalked":1234,"masteryRewardClaimed":true,"level":LEVEL}"#.replacingOccurrences(of: "LEVEL", with: "\(OwnedPokemon(id: UUID(), speciesId: 6, isShiny: true, hatchedAt: Date(), growthEP: 150_000.5, isRoaming: false).level)")
        if let read = try? JSONDecoder().decode(TradedPokemon.self, from: Data(text.utf8)), let written = try? JSONEncoder().encode(read),
           let a = try? JSONSerialization.jsonObject(with: Data(text.utf8)) as? NSDictionary, let b = try? JSONSerialization.jsonObject(with: written) as? NSDictionary {
            check(a == b, "a Pokémon looks the same to the Windows app")
        } else {
            check(false, "a Pokémon from the Windows app can be read")
        }

        let mine = someone(6, level: 40, shiny: true, everstone: true, forms: ["mega_0001"]), other = someone(25)
        var roaming = mine
        roaming.isRoaming = true
        await startTrading(with: [other, roaming, someone(133)])
        let friend = store.state.friends[0].id
        store.state.inventory.rareCandies = 1
        store.state.inventory.everstones = 1
        store.state.inventory.evoItems["linking-cord"] = 1

        // I ask, my Pokémon stays here and as it is
        let want = someone(93, level: 28).looks
        store.offerTrade(mine.id, for: want, to: friend)
        check(store.isInTrade(mine.id) && store.state.trades.first?.step == .sending, "an offer is written down before it is sent")
        await traded()
        let id = store.state.trades.first?.id ?? ""
        check(store.state.trades.first?.step == .waiting, "an offer arrives")
        check(store.sendToProfessor(petId: mine.id) == nil && !store.useRareCandy(on: mine.id) && !store.toggleEverstone(on: mine.id)
            && !store.triggerManualEvolution(for: mine.id) && !store.startExpedition(destinationId: "viridian_forest", pokemonIds: [mine.id])
            && !store.tradablePokemon.contains { $0.id == mine.id }, "a promised Pokémon is locked")
        check(store.state.inventory.rareCandies == 1 && store.state.inventory.everstones == 1, "without using up items")
        store.offerTrade(mine.id, for: want, to: friend)
        check(store.state.trades.count == 1, "and cannot be promised twice")

        // The friend says yes with a Pokémon that has grown
        let coins = store.state.coins
        store.activeCeremony = nil
        let answer = await rivalDoes("accept", id, pet: someone(93, level: 35))
        check(answer?.pet?.speciesId == 6 && answer?.pet?.isShiny == true && answer?.pet?.unlockedFormIds == ["mega_0001"]
            && answer?.pet?.isHoldingEverstone == true && answer?.pet?.level == mine.level && answer?.pet?.nature == .jolly
            && answer?.pet?.stepsWalked == 1234, "the friend gets everything about my Pokémon")
        store.syncTrades()
        await traded()
        let new = store.state.owned[1]
        check(store.state.owned.count == 3 && !store.state.owned.contains { $0.id == mine.id } && new.isRoaming, "the new one takes its place")
        check(new.speciesId == 94 && new.level == 35 && new.friendship == 0 && new.nature == .jolly && new.gender == .male, "Haunter evolves by the trade alone")
        check(store.state.inventory.count(of: "linking-cord") == 1 && store.state.coins > coins && store.activeCeremony != nil,
              "without the Linking Cord")
        check(store.state.discoveredSpeciesIds.isSuperset(of: [93, 94]), "both are in the Pokédex")
        let row = await rows().first { $0.id == id }
        check(store.state.trades.isEmpty && row?.from_done == 1, "and the trade is closed")
        store.syncTrades()
        await traded()
        check(store.state.owned.count == 3 && store.state.owned[1] == new, "it happens once")

        // The Linking Cord still works for those who play alone
        let alone = someone(64)
        store.state.owned.append(alone)
        if let evolution = PokemonCatalog.shared.species(id: 64)?.eligibleItemEvolutions(for: .male).first {
            check(store.useEvoItem(on: alone.id, evolution: evolution) && store.state.owned.last?.speciesId == 65, "Kadabra evolves with the Linking Cord too")
        }
        for id in GameStore.evolvesWhenTraded {
            check(PokemonCatalog.shared.species(id: id)?.evolutions.contains { $0.itemId == "linking-cord" } == true, "#\(id) has both ways")
        }

        // A friend asks me
        let given = someone(93, everstone: true), offered = UUID().uuidString.lowercased()
        _ = await rivalDoes("offer", offered, pet: given, want: other.looks)
        let secondHand = someone(25, level: 60)
        store.state.owned.append(secondHand)
        store.syncTrades()
        await traded()
        check(store.tradeOffers.map(\.id) == [offered] && store.hasNewTradeOffer, "a friend's offer shows up")
        store.markTradeOffersSeen()
        store.syncTrades()
        await traded()
        check(!store.hasNewTradeOffer && store.tradeOffers.count == 1, "the sign goes away, the offer stays")
        if let offer = store.tradeOffers.first {
            check(store.petFor(offer)?.id == other.id, "of two that fit, the one with the lower level goes")
            store.acceptTrade(offer)
            check(store.isInTrade(other.id), "a yes is written down before it is sent")
        }
        await traded()
        check(store.state.owned[0].speciesId == 93 && store.state.owned[0].isHoldingEverstone && store.state.trades.isEmpty && store.tradeOffers.isEmpty,
              "the friend's Pokémon arrives, and its Everstone keeps it a Haunter")
        let reply = await rows().first { $0.id == offered }
        check(reply?.status == "accepted" && reply?.reply?.contains(other.id.uuidString) == true, "the server knows which one I gave")

        // No
        let refused = UUID().uuidString.lowercased()
        _ = await rivalDoes("offer", refused, pet: given, want: secondHand.looks)
        store.syncTrades()
        await traded()
        store.tradeOffers.first.map(store.declineTrade)
        try? await Task.sleep(nanoseconds: 100_000_000)
        await traded()
        check(await rows().first { $0.id == refused }?.status == "declined" && store.tradeOffers.isEmpty, "declining")
        let pets = store.state.owned
        for (action, what) in [("decline", "a no"), ("expire", "no answer for a week")] {
            store.offerTrade(secondHand.id, for: want, to: friend)
            await traded()
            if action == "expire" { _ = await server("/__age?days=8") } else { _ = await rivalDoes(action, store.state.trades[0].id) }
            store.syncTrades()
            await traded()
            check(store.state.trades.isEmpty && !store.isInTrade(secondHand.id) && store.state.owned == pets, "\(what) frees my Pokémon")
        }
        store.offerTrade(secondHand.id, for: want, to: friend)
        await traded()
        store.cancelTrade(store.state.trades[0].id)
        await traded()
        check(store.state.trades.isEmpty && store.state.owned == pets, "so does taking the offer back")

        // The friend was faster than my cancel
        store.offerTrade(secondHand.id, for: want, to: friend)
        await traded()
        _ = await rivalDoes("accept", store.state.trades[0].id, pet: someone(93, level: 29, everstone: true))
        store.cancelTrade(store.state.trades[0].id)
        await traded()
        check(store.state.trades.isEmpty && store.state.owned.count == pets.count && !store.state.owned.contains { $0.id == secondHand.id }
            && store.state.owned.last?.speciesId == 93, "too late to cancel means the trade counts")

        // Stopping to share
        let last = store.state.owned[2].id
        store.offerTrade(last, for: want, to: friend)
        await traded()
        let taken = store.state.trades[0].id
        store.stopSharing()
        await settled()
        await traded()
        check(await rows().first { $0.id == taken }?.status == "cancelled" && store.state.trades.isEmpty && store.tradeOffers.isEmpty,
              "without sharing nothing stays on offer")
        store.offerTrade(last, for: want, to: friend)
        check(store.state.trades.isEmpty, "and nothing can be offered")
        store.startSharing()
        await settled()

        // Strangers, and things this app does not know
        _ = await rivalDoes("offer", UUID().uuidString.lowercased(), pet: given, want: want)
        store.state.friends = []
        store.syncTrades()
        await traded()
        check(store.tradeOffers.isEmpty, "only friends on my list can ask")

        // A cloud save from another computer
        store.state.friends = [FriendEntry(id: friend, sourceUrl: "", gistId: nil, friendCode: rival.code)]
        let promised = store.state.owned[2].id
        store.offerTrade(promised, for: want, to: friend)
        await traded()
        let open = store.state.trades[0]
        let backup = store.cloudSaveData().flatMap { try? JSONDecoder().decode(PersistedState.self, from: $0) }
        check(backup?.trades.isEmpty == true, "a cloud save carries no open trades")
        var older = otherSave()
        older.owned = [someone(1), someone(4)]
        store.restoreCloudSave(older, gistId: "test")
        await settled()
        _ = await rivalDoes("accept", open.id, pet: someone(93, level: 28, everstone: true))
        store.syncTrades()
        await traded()
        check(store.state.owned.map(\.speciesId) == [1, 4, 93] && store.state.trades.isEmpty, "a trade made before restoring still arrives")
    }

    /// Requests that never arrive, answers that get lost and an app that is closed in between, in any order.
    /// At the end either both have changed or neither has.
    private static func testTradesWithBadConnection() async {
        var generator = SeededGenerator(seed: 20_261_228)
        var ends: [String: Int] = [:]
        for round in 0..<60 {
            let mine = someone(129), theirs = someone(133, everstone: true)
            if round % 20 == 0 { await startTrading(with: [mine]) } else { store.state.owned = [mine] }
            let iAsk = Bool.random(using: &generator)
            var id = UUID().uuidString.lowercased()
            _ = await server("/__mode?reset=1")
            if iAsk {
                _ = await server("/__mode?trade=\(["", "fail", "lose"].randomElement(using: &generator)!)")
                store.offerTrade(mine.id, for: theirs.looks, to: store.state.friends[0].id)
                id = store.state.trades[0].id
            } else {
                _ = await rivalDoes("offer", id, pet: theirs, want: mine.looks)
                store.syncTrades()
                await traded()
                _ = await server("/__mode?trade=\(["", "fail", "lose"].randomElement(using: &generator)!)")
                store.tradeOffers.first { $0.id == id }.map(store.acceptTrade)
            }
            var rivalGotMine = false
            for _ in 0..<5 {
                if Bool.random(using: &generator) { await traded() }
                switch Int.random(in: 0..<6, using: &generator) {
                case 0:  // The app is closed and opened again
                    await traded()
                    if let data = try? JSONEncoder().encode(store.state), let saved = try? JSONDecoder().decode(PersistedState.self, from: data) {
                        store.state = saved
                        store.tradeOffers = []
                    }
                case 1 where iAsk: store.cancelTrade(id)
                case 2 where iAsk:
                    _ = await server("/__mode")
                    if await rivalDoes("accept", id, pet: theirs)?.status == "accepted" { rivalGotMine = true }
                case 3 where !iAsk:
                    _ = await server("/__mode")
                    _ = await rivalDoes("cancel", id)
                default: break
                }
                _ = await server("/__mode?trade=\(["", "", "fail", "lose"].randomElement(using: &generator)!)")
                store.syncTrades()
            }
            await traded()
            _ = await server("/__mode")
            store.syncTrades()
            await traded()
            if iAsk, store.state.trades.first?.step == .waiting { store.cancelTrade(id) }
            await traded()
            store.syncTrades()
            await traded()
            let row = await rows().first { $0.id == id }
            let swapped = row?.status == "accepted"
            let owned = store.state.owned
            check(owned.count == 1 && owned[0].speciesId == (swapped ? 133 : 129) && (swapped || owned[0].id == mine.id), "round \(round): both or neither (\(row?.status ?? "no row"))")
            check(store.state.trades.isEmpty && (!iAsk || rivalGotMine == swapped), "round \(round): nothing left open")
            ends[row?.status ?? "none", default: 0] += 1
        }
        print("ends: \(ends)")
        check((ends["accepted"] ?? 0) >= 10 && (ends["cancelled"] ?? 0) >= 10, "both endings were tried")
        _ = await server("/__mode?reset=1")
    }

    private static func snapshotTrades() async {
        await startTrading(with: [someone(25, level: 24), someone(64, level: 31), someone(6, level: 52, shiny: true, everstone: true, forms: ["mega_0001"])]
            + (0..<14).map { someone(1 + $0 * 3, level: 5 + $0 * 2) })
        store.state.owned[0].isRoaming = true
        let friend = store.state.friends[0].id
        store.state.friends[0].cachedProfile?.roaming = [someone(93, level: 28).looks, someone(143, level: 40).looks]
        store.state.friends[0].cachedProfile?.canTrade = true
        store.activeCeremony = nil
        let ui = PopoverUIState()
        for lang in [AppLanguage.ko, .en] {
            store.updateSettings { $0.language = lang }
            ui.selectedTab = .friends
            store.state.trades = []
            store.friendStatusMessage = nil
            store.state.seenSpeciesIds.insert(93)
            ui.openDetail(PokemonDetail(speciesId: 93, friendPet: someone(93, level: 28).looks, friendId: friend))
            await draw("ui_trade_detail_\(lang)", MenuBarPopoverView(store: store, uiState: ui))
            ui.tradeDraft = TradeDraft(friendId: friend, want: someone(93, level: 28).looks)
            await draw("ui_trade_pick_\(lang)", MenuBarPopoverView(store: store, uiState: ui))
            ui.tradeDraft?.petId = store.state.owned[2].id
            await draw("ui_trade_chosen_\(lang)", MenuBarPopoverView(store: store, uiState: ui))
            ui.selectedTab = .friends
            store.tradeOffers = [TradeOffer(id: "a", friendCode: rival.code, give: someone(143, level: 40), want: store.state.owned[2].looks)]
            await draw("ui_trade_offer_\(lang)", MenuBarPopoverView(store: store, uiState: ui))
            ui.confirmTradeId = "a"
            store.state.trades = [PokemonTrade(id: "b", friendCode: rival.code, friendName: "그린", code: "", secret: "", pet: store.state.owned[0],
                                               wanted: someone(93, level: 28).looks, step: .waiting)]
            await draw("ui_trade_confirm_\(lang)", MenuBarPopoverView(store: store, uiState: ui))
            ui.selectedTab = .box
            await draw("ui_trade_party_\(lang)", MenuBarPopoverView(store: store, uiState: ui))
        }
        store.updateSettings { $0.language = .ko }
        store.state.trades = []
        store.tradeOffers = []
    }

    /// The same numbers in every run.
    private struct SeededGenerator: RandomNumberGenerator {
        var state: UInt64
        init(seed: UInt64) { state = seed }
        mutating func next() -> UInt64 {
            state &+= 0x9E37_79B9_7F4A_7C15
            var z = state
            z = (z ^ (z >> 30)) &* 0xBF58_476D_1CE4_E5B9
            z = (z ^ (z >> 27)) &* 0x94D0_49BB_1331_11EB
            return z ^ (z >> 31)
        }
    }

    /// Friends see what I changed without pressing Sync Now.
    private static func testAutoUpload() async {
        guard FriendSyncService.testServerURL?.hasPrefix("http://127.0.0.1:") == true else {
            check(false, "POKEROAM_SYNC_URL must point at scripts/sync_test_server.mjs")
            return
        }
        let owned = store.state.owned
        store.state.owned = [25, 133, 94, 6, 9].enumerated().map {
            OwnedPokemon(id: UUID(), speciesId: $1, isShiny: false, hatchedAt: Date(), growthEP: 5_000, isRoaming: $0 == 0)
        }
        try? await Task.sleep(nanoseconds: 3_500_000_000)
        await freshShare(on: true)
        let code = store.state.friendShare.friendCode
        func friendsSeeMine() async -> Bool {
            let mine = store.buildMyFriendProfile(), seen = await onServer(code)
            return seen?.roaming == mine.roaming && seen?.box == mine.box
        }
        func change(_ what: String, uploads count: Int = 1, _ action: () -> Void) async {
            _ = await server("/__mode?reset=1")
            action()
            try? await Task.sleep(nanoseconds: 3_500_000_000)
            await settled()
            let sent = await uploads().count, same = await friendsSeeMine()
            check(sent == count && same, "\(what): friends see it (\(sent) uploads)")
        }
        await change("four Pokémon and a new lead in a row") {
            for pet in store.state.owned.dropFirst() { store.toggleRoaming(for: pet.id) }
            store.setLeadPokemon(store.state.owned[4].id)
        }
        await change("another change right after an upload") { store.toggleRoaming(for: store.state.owned[1].id) }
        await change("a new form") { store.state.owned[store.state.owned.firstIndex { $0.speciesId == 6 }!].activeFormId = "mega_0001" }
        await change("a Pokémon that was sent away") { _ = store.sendToProfessor(petId: store.state.owned.last!.id) }
        await change("steps and coins", uploads: 0) {
            store.state.coins += 1
            store.state.owned[0].stepsWalked += 5
        }
        _ = await server("/__mode?reset=1")
        store.state.owned[0].growthEP += 50_000
        store.syncWithNetwork()
        await settled()
        let level = await friendsSeeMine()
        check(await uploads().count == 1 && level, "a new level goes up with the next check, however soon that is")

        // A change while an upload is on its way
        _ = await server("/__mode?delay=1500&reset=1")
        store.toggleRoaming(for: store.state.owned[0].id)
        _ = await waitFor("the upload to start") { store.isPublishingProfile }
        store.toggleRoaming(for: store.state.owned[0].id)
        try? await Task.sleep(nanoseconds: 7_500_000_000)
        await settled()
        let late = await friendsSeeMine()
        check(await uploads().count == 2 && late, "a change during an upload follows it")

        // Without a connection for a moment
        GameStore.publishRetry = 2
        await change("while the server fails", uploads: 0) { }
        _ = await server("/__mode?fail=1&reset=1")
        store.toggleRoaming(for: store.state.owned[0].id)
        try? await Task.sleep(nanoseconds: 3_500_000_000)
        let before = await friendsSeeMine()
        _ = await server("/__mode?reset=1")
        try? await Task.sleep(nanoseconds: 3_500_000_000)
        await settled()
        let after = await friendsSeeMine()
        check(!before && after, "a failed upload is tried again by itself")
        GameStore.publishRetry = 60

        store.stopSharing()
        await settled()
        _ = await server("/__mode?reset=1")
        store.toggleRoaming(for: store.state.owned[0].id)
        try? await Task.sleep(nanoseconds: 3_500_000_000)
        check(await uploads().isEmpty, "nothing goes up by itself after stopping")
        store.state.owned = owned
    }

    private static func testSharing() async {
        guard FriendSyncService.testServerURL?.hasPrefix("http://127.0.0.1:") == true else {
            check(false, "POKEROAM_SYNC_URL must point at scripts/sync_test_server.mjs")
            return
        }
        // Saves from before 2.0, where uploading was on without asking
        for (name, published) in [("used", #","lastPublishedAt":1766000000"#), ("never uploaded", "")] {
            let old = #"{"coins":77,"friendShare":{"nickname":"레드","friendCode":"ABC234","deviceSecret":"0123456789abcdef0123","autoPublish":true,"shareTokens":true\#(published)}}"#
            guard let decoded = try? JSONDecoder().decode(PersistedState.self, from: Data(old.utf8)),
                  let written = try? JSONEncoder().encode(decoded),
                  let json = try? JSONSerialization.jsonObject(with: written) as? [String: Any],
                  let share = json["friendShare"] as? [String: Any] else {
                check(false, "\(name): old save loads")
                continue
            }
            let mine = decoded.friendShare
            check(!mine.sharingEnabled, "\(name): an old save does not share")
            check(mine.friendCode == "ABC234" && mine.deviceSecret == "0123456789abcdef0123" && mine.nickname == "레드"
                && mine.shareTokens && decoded.coins == 77, "\(name): code, secret, name, choices and coins are kept")
            check((mine.lastPublishedAt != nil) == !published.isEmpty, "\(name): knows whether the server has a profile")
            check(share["autoPublish"] as? Bool == false && share["sharingEnabled"] as? Bool == false, "\(name): an older version reading it stays quiet")
        }

        // Its own party, so that the result does not depend on the save (a new one, or one with no Pokémon out)
        store.state.owned = [25, 133, 94].map {
            OwnedPokemon(id: UUID(), speciesId: $0, isShiny: false, hatchedAt: Date(), growthEP: 5_000, isRoaming: true)
        }

        // Nothing is uploaded before the start button, whatever else happens
        _ = await server("/__mode?reset=1")
        store.state.friendShare = FriendShareConfig()
        store.syncWithNetwork()
        store.publishMyProfile()
        store.updateFriendShareConfig(nickname: "그린", shareTokens: true, token: nil)
        store.publishMyProfile(force: false)
        store.toggleRoaming(for: store.roamingPokemon[0].id)
        store.addFriend(sourceInput: "ZZZ999")
        await settled()
        check(await uploads().isEmpty, "no upload before the start button")
        store.updateFriendShareConfig(nickname: "그린", shareTokens: false, token: nil)

        store.startSharing()
        await settled()
        var code = store.state.friendShare.friendCode
        var seen = await onServer(code)
        check(await uploads().count == 1 && seen?.nickname == "그린" && seen?.roaming.count == store.roamingPokemon.count, "start uploads the profile")
        check(seen?.todayTokens == nil && seen?.totalTokens == nil, "token counts stay private")
        check(store.state.friendShare.lastPublishedAt != nil, "the code can be shown")

        store.stopSharing()
        check(!store.state.friendShare.sharingEnabled, "stop works at once")
        await settled()
        check(isEmpty(await onServer(code)), "stop empties the server copy")
        check(store.state.friendShare.lastPublishedAt == nil, "nothing left to clear")
        let quiet = await uploads().count
        store.syncWithNetwork()
        store.publishMyProfile()
        await settled()
        check(await uploads().count == quiet, "no upload after stopping")

        // Stop while an upload is still on its way
        _ = await server("/__mode?delay=600&reset=1")
        store.startSharing()
        try? await Task.sleep(nanoseconds: 200_000_000)
        store.stopSharing()
        try? await Task.sleep(nanoseconds: 1_600_000_000)
        await settled()
        check(await uploads().map { $0.profile.roaming.isEmpty } == [false, true], "a running upload is followed by the clearing")
        check(isEmpty(await onServer(code)) && store.state.friendShare.lastPublishedAt == nil, "a late upload does not bring the profile back")

        // Change of mind while clearing
        store.startSharing()
        store.stopSharing()
        store.startSharing()
        try? await Task.sleep(nanoseconds: 2_600_000_000)
        await settled()
        seen = await onServer(code)
        check(store.state.friendShare.sharingEnabled && seen?.roaming.isEmpty == false, "the last choice wins")

        // The server is unreachable
        _ = await server("/__mode?fail=1&reset=1")
        store.stopSharing()
        await settled()
        check(!store.state.friendShare.sharingEnabled && store.state.friendShare.lastPublishedAt != nil, "a failed clearing is remembered")
        store.saveNow()
        let saved = try? JSONDecoder().decode(PersistedState.self, from: JSONEncoder().encode(store.state))
        check(saved?.friendShare.lastPublishedAt != nil && saved?.friendShare.sharingEnabled == false, "and survives a restart")
        _ = await server("/__mode?reset=1")
        store.clearSharedProfile()
        await settled()
        check(isEmpty(await onServer(code)) && store.state.friendShare.lastPublishedAt == nil, "clearing again works")

        // A first upload that fails keeps the choice, hides the code and can still be stopped
        store.state.friendShare = FriendShareConfig()
        _ = await server("/__mode?fail=1&reset=1")
        store.startSharing()
        await settled()
        check(store.state.friendShare.sharingEnabled && store.state.friendShare.lastPublishedAt == nil, "a failed start shows no code")
        store.stopSharing()
        await settled()
        check(store.state.friendShare.lastPublishedAt != nil, "a doubtful upload can be cleared later")
        _ = await server("/__mode?reset=1")

        // A profile that an older version uploaded can be emptied without turning sharing on
        store.state.friendShare = FriendShareConfig()
        store.startSharing()
        await settled()
        code = store.state.friendShare.friendCode
        store.state.friendShare.sharingEnabled = false
        store.clearSharedProfile()
        await settled()
        check(isEmpty(await onServer(code)) && !store.state.friendShare.sharingEnabled, "an old upload can be emptied while sharing stays off")

        // Someone else owns the code: sharing takes a new one, clearing must not
        store.state.friendShare.deviceSecret = FriendSyncService.generateDeviceSecret()
        store.state.friendShare.lastPublishedAt = 1
        _ = await server("/__mode?reset=1")
        store.clearSharedProfile()
        await settled()
        check(await uploads().map(\.status) == [403] && store.state.friendShare.friendCode == code, "clearing never claims another code")
        store.startSharing()
        await settled()
        check(store.state.friendShare.friendCode != code && store.state.friendShare.lastPublishedAt != nil, "sharing moves to a free code")
        store.state.friends.removeAll { $0.friendCode == "ZZZ999" }

        // With no Pokémon out, there is still a profile to share and to take down
        let party = store.state.owned
        for i in store.state.owned.indices { store.state.owned[i].isRoaming = false }
        store.publishMyProfile()
        await settled()
        seen = await onServer(store.state.friendShare.friendCode)
        check(seen?.roaming.isEmpty == true && seen?.totalOwned == party.count, "an empty party can be shared")
        store.stopSharing()
        await settled()
        check(isEmpty(await onServer(store.state.friendShare.friendCode)), "and emptied")
        store.state.owned = party
        await testRestoring()
    }

    /// A cloud save from another computer that shares under its own code, token counts included.
    private static func otherSave() -> PersistedState {
        var save = store.state
        save.friendShare = FriendShareConfig()
        save.friendShare.sharingEnabled = true
        save.friendShare.shareTokens = true
        return save
    }

    private static func freshShare(on: Bool) async {
        _ = await server("/__mode?reset=1")
        store.state.friendShare = FriendShareConfig()
        guard on else { return }
        store.startSharing()
        await settled()
        _ = await server("/__mode?reset=1")
    }

    private static func testRestoring() async {
        // What to share stays the way this computer has it
        await freshShare(on: false)
        var save = otherSave()
        store.restoreCloudSave(save, gistId: "test")
        await settled()
        check(await uploads().isEmpty && !store.state.friendShare.sharingEnabled && !store.state.friendShare.shareTokens
            && store.state.friendShare.friendCode == save.friendShare.friendCode, "a restored save does not turn sharing on")

        await freshShare(on: true)
        var old = store.state.friendShare
        save = otherSave()
        store.restoreCloudSave(save, gistId: "test")
        await settled()
        var new = await onServer(save.friendShare.friendCode)
        check(new?.roaming.isEmpty == false && new?.todayTokens == nil && new?.totalTokens == nil && !store.state.friendShare.shareTokens,
              "a restored save does not turn token sharing on")
        check(isEmpty(await onServer(old.friendCode)) && store.state.friendShare.abandonedProfiles.isEmpty, "the earlier code is emptied")
        store.updateFriendShareConfig(nickname: "그린", shareTokens: true, token: nil)
        save.friendShare.shareTokens = false
        store.restoreCloudSave(save, gistId: "test")
        await settled()
        new = await onServer(save.friendShare.friendCode)
        check(store.state.friendShare.shareTokens && new?.totalTokens != nil, "nor off")

        // The server is unreachable while the code changes
        await freshShare(on: true)
        old = store.state.friendShare
        _ = await server("/__mode?fail=1")
        save = otherSave()
        store.restoreCloudSave(save, gistId: "test")
        await settled()
        let waiting = [AbandonedProfile(code: old.friendCode, secret: old.deviceSecret)]
        let saved = try? JSONDecoder().decode(PersistedState.self, from: JSONEncoder().encode(store.state))
        check(saved?.friendShare.abandonedProfiles == waiting, "an earlier code that could not be emptied is remembered")
        store.syncWithNetwork()
        await settled()
        check(store.state.friendShare.abandonedProfiles == waiting, "and kept while it keeps failing")
        store.restoreCloudSave(otherSave(), gistId: "test")
        await settled()
        check(store.state.friendShare.abandonedProfiles.count == 2, "a second restore keeps both")
        check(await onServer(old.friendCode)?.roaming.isEmpty == false, "the earlier profile is still there")
        _ = await server("/__mode")
        store.syncWithNetwork()
        await settled()
        check(isEmpty(await onServer(old.friendCode)) && store.state.friendShare.abandonedProfiles.isEmpty, "the next sync empties it")

        // The save brings back a code that was still waiting: it is in use again, so it must not be emptied
        await freshShare(on: true)
        let first = store.state
        _ = await server("/__mode?fail=1")
        store.restoreCloudSave(otherSave(), gistId: "test")
        await settled()
        _ = await server("/__mode")
        save = first
        save.friendShare.lastPublishedAt = nil
        store.restoreCloudSave(save, gistId: "test")
        check(!store.state.friendShare.abandonedProfiles.contains { $0.code == first.friendShare.friendCode }
            && store.state.friendShare.lastPublishedAt != nil, "a code in use again is off the list")
        await settled()
        check(await onServer(first.friendShare.friendCode)?.roaming.isEmpty == false, "and keeps its profile")

        // Restoring the same code does not forget that the server still has a profile
        store.state.friendShare.sharingEnabled = false
        store.restoreCloudSave(save, gistId: "test")
        check(store.state.friendShare.lastPublishedAt != nil, "the clear button stays")

        // The list of earlier codes belongs to this computer
        await freshShare(on: false)
        let done = AbandonedProfile(code: "DNE234", secret: "0123456789abcdef")
        let mineToDo = AbandonedProfile(code: "TQD234", secret: "0123456789abcdef")
        store.state.friendShare.abandonedProfiles = [mineToDo]
        let backup = store.cloudSaveData().flatMap { try? JSONDecoder().decode(PersistedState.self, from: $0) }
        check(backup?.friendShare.abandonedProfiles == [] && backup?.friendShare.friendCode == store.state.friendShare.friendCode,
              "a backup does not carry the list")
        save = otherSave()
        save.friendShare.abandonedProfiles = [done]
        _ = await server("/__mode?fail=1")
        store.restoreCloudSave(save, gistId: "test")
        await settled()
        check(store.state.friendShare.abandonedProfiles == [mineToDo], "a backup neither adds to the list nor empties it")
        check(await uploads().map(\.code) == [mineToDo.code], "and starts no cleaning of its own")

        // A save brings one of the codes back while they are being emptied one by one
        for (sharing, back) in [(true, 1), (false, 1), (true, 0)] {
            await freshShare(on: false)
            let codes = [AbandonedProfile(code: "ABA234", secret: "0123456789abcdef"), AbandonedProfile(code: "BAB234", secret: "0123456789abcdef")]
            store.state.friendShare.sharingEnabled = sharing
            store.state.friendShare.abandonedProfiles = codes
            _ = await server("/__mode?delay=400")
            store.emptyAbandonedProfiles()
            try? await Task.sleep(nanoseconds: 150_000_000)
            save = otherSave()
            save.friendShare.friendCode = codes[back].code
            save.friendShare.deviceSecret = codes[back].secret
            store.restoreCloudSave(save, gistId: "test")
            try? await Task.sleep(nanoseconds: 2_200_000_000)
            await settled()
            let sent = await uploads().filter { $0.code == codes[back].code }.map { $0.profile.roaming.isEmpty }
            // Number 0 was already on its way when the save arrived, so a new upload has to follow it
            check(sent == (back == 0 ? [true, false] : sharing ? [false] : []), "code \(back) back in use, sharing \(sharing)")
            check(store.state.friendShare.abandonedProfiles.isEmpty, "code \(back), sharing \(sharing): the rest is done")
        }

        // Stop goes ahead of the codes that are still waiting
        await freshShare(on: true)
        store.state.friendShare.abandonedProfiles = [mineToDo, done]
        _ = await server("/__mode?delay=200")
        store.emptyAbandonedProfiles()
        store.stopSharing()
        try? await Task.sleep(nanoseconds: 1_100_000_000)
        await settled()
        check(await uploads().map(\.code) == [mineToDo.code, store.state.friendShare.friendCode, done.code], "stop does not wait for the whole list")

        // The code changes while an upload is on its way
        for stopped in [false, true] {
            await freshShare(on: false)
            _ = await server("/__mode?delay=500")
            store.startSharing()
            old = store.state.friendShare
            try? await Task.sleep(nanoseconds: 150_000_000)
            if stopped { store.stopSharing() }
            save = otherSave()
            save.friendShare.lastPublishedAt = 1_766_000_000
            store.restoreCloudSave(save, gistId: "test")
            try? await Task.sleep(nanoseconds: 1_900_000_000)
            await settled()
            let sent = await uploads()
            check(sent.filter { $0.code == old.friendCode }.map { $0.profile.roaming.isEmpty } == [false, true],
                  "stopped \(stopped): the late upload is followed by the clearing")
            check(isEmpty(await onServer(old.friendCode)) && store.state.friendShare.abandonedProfiles.isEmpty, "stopped \(stopped): nothing is left behind")
            check(sent.filter { $0.code == save.friendShare.friendCode }.map { $0.profile.roaming.isEmpty } == (stopped ? [] : [false]),
                  "stopped \(stopped): the new code is only touched when sharing")
        }
        _ = await server("/__mode?reset=1")
    }

    private static func snapshotSharing() async {
        let ui = PopoverUIState()
        ui.selectedTab = .friends
        for lang in [AppLanguage.ko, .en] {
            store.updateSettings { $0.language = lang }
            store.friendStatusMessage = nil
            for (name, on, published) in [("off", false, false), ("old", false, true), ("on", true, true), ("waiting", true, false)] {
                store.state.friendShare.sharingEnabled = on
                store.state.friendShare.lastPublishedAt = published ? 1_766_000_000 : nil
                store.state.friendShare.shareBox = on ? true : nil
                ui.showShareSetup = name == "on"
                await draw("ui_share_\(name)_\(lang)", MenuBarPopoverView(store: store, uiState: ui))
            }
            store.state.friendShare.abandonedProfiles = [AbandonedProfile(code: "ABC234", secret: "0123456789abcdef")]
            await draw("ui_share_earlier_\(lang)", MenuBarPopoverView(store: store, uiState: ui))
            store.state.friendShare.abandonedProfiles = []

            // A friend who shows everything, and one with an older version
            let friends = store.state.friends
            let box = (1...30).map { "\($0 * 7)\($0 % 2 == 0 ? "m" : "f")\($0 % 9 == 0 ? "s" : "")\(62 - $0 * 2)" }.joined(separator: ",")
            let roaming = [25, 133, 94].map { FriendRoamingPet(speciesId: $0, level: 30, gender: .male, isShiny: $0 == 94) }
            store.state.friends = [("그린", 34, "6ms71~mega_0001," + box), ("블루", 21, nil)].map { name, owned, box in
                FriendEntry(id: UUID(), sourceUrl: "", gistId: nil, friendCode: "ABC234", cachedProfile: FriendProfile(
                    nickname: name, platform: "windows", updatedAt: 1_766_000_000, discoveredCount: 40, shinyCount: 3, totalOwned: owned,
                    roaming: roaming, box: box))
            }
            store.state.friendShare.sharingEnabled = true
            store.state.friendShare.lastPublishedAt = 1_766_000_000
            store.state.friendShare.shareBox = nil
            ui.showShareSetup = false
            await draw("ui_box_friends_\(lang)", MenuBarPopoverView(store: store, uiState: ui))
            ui.friendBoxId = store.state.friends[0].id
            await draw("ui_box_list_\(lang)", MenuBarPopoverView(store: store, uiState: ui))
            store.state.seenSpeciesIds.insert(6)
            ui.openDetail(PokemonDetail(speciesId: 6, friendPet: store.state.friends[0].cachedProfile?.boxPets.first))
            await draw("ui_box_detail_\(lang)", MenuBarPopoverView(store: store, uiState: ui))
            ui.closeDetail()
            ui.friendBoxId = nil
            store.state.friends = friends
        }
        store.updateSettings { $0.language = .ko }
        ui.selectedTab = .home
        await draw("ui_share_home", MenuBarPopoverView(store: store, uiState: ui))
    }

    // MARK: Pure logic

    private static func testBalanceTables() {
        var tiers: [VisitorTier: Int] = [:]
        for _ in 0..<100_000 { tiers[MiniGameConfig.rollVisitorTier().tier, default: 0] += 1 }
        for rule in MiniGameConfig.visitorTiers {
            let share = Double(tiers[rule.tier] ?? 0) / 1_000
            check(abs(share - rule.weight) < 0.7, "visitor \(rule.tier) share \(share)% vs \(rule.weight)%")
        }
        var fish: [FishingCatch: Int] = [:]
        let table = MiniGameConfig.fishingTable.map { ($0.result, $0.weight) }
        for _ in 0..<100_000 { if let r = MiniGameConfig.pick(table) { fish[r, default: 0] += 1 } }
        for (result, weight) in table {
            check(abs(Double(fish[result] ?? 0) / 1_000 - weight) < 0.7, "fishing \(result) share")
        }
        for tier in VisitorTier.allCases {
            let pool = EventManager.visitorCandidates(tier: tier, excluding: [25, 150])
            check(pool.count > 20 && !pool.contains { $0.id == 25 || $0.id == 150 }, "visitor pool \(tier): \(pool.count)")
        }
        let near = MiniGameConfig.visitorSeconds(rule: MiniGameConfig.visitorTiers[3], distance: 100, difficulty: .hard)
        check(abs(near - 0.56) < 0.001, "sub-second limit is kept exactly: \(near)")
        // Grinding for an hour must stay in the range of normal play
        var today = 0.0, paid = 0
        for _ in 0..<120 {
            paid += MiniGameConfig.activePayout(earnedToday: today, amount: 6)
            today += 6
        }
        print("[INFO] 120 active rounds of 6 coins pay \(paid) coins")
        check(paid == 150, "daily brackets: \(paid)")
    }

    private static func testScheduler() {
        // A hundred simulated hours in one-second polls
        var t = 0.0
        var scheduler = EventScheduler(now: t, frequency: .normal)
        var fired: [Double] = []
        while t < 360_000 {
            t += 1
            if scheduler.isDue(now: t, frequency: .normal) {
                fired.append(t)
                scheduler.scheduleNext(now: t)
            }
        }
        let gaps = zip(fired.dropFirst(), fired).map(-)
        check(gaps.allSatisfy { $0 >= 3_000 && $0 <= 4_202 }, "event gaps within 50 to 70 minutes")
        check((85...120).contains(fired.count), "events in 100 hours: \(fired.count)")

        // Eight hours away: exactly one event is ready, and a new frequency does not take it away
        var away = EventScheduler(now: 0, frequency: .normal)
        check(away.isDue(now: 28_800, frequency: .normal) && away.isDue(now: 28_801, frequency: .low), "one event waits")
        away.scheduleNext(now: 28_801)
        check(!away.isDue(now: 28_801 + 5_990, frequency: .low), "no backlog after returning")
        var faster = EventScheduler(now: 0, frequency: .low)
        check(!faster.isDue(now: 1, frequency: .high) && faster.dueAt <= 2_101, "a higher frequency works at once")
    }

    private static func testSaveCompatibility() {
        // Save from before this feature: no miniGames / miniGameStats keys
        let old = #"{"version":1,"coins":77,"totalCoinsEarned":90,"settings":{"spriteScale":2.5,"language":"ko"}}"#
        let decoded = try? JSONDecoder().decode(PersistedState.self, from: Data(old.utf8))
        check(decoded?.coins == 77 && decoded?.settings.spriteScale == 2.5, "old save keeps its values")
        check(decoded?.settings.miniGames == MiniGameSettings(), "old save gets default mini-game settings")
        check(decoded?.miniGameStats == MiniGameStats(), "old save gets empty statistics")
        // Unknown values from a newer version must not wipe the whole save
        let odd = #"{"coins":5,"settings":{"miniGames":{"difficulty":"insane","frequency":3}},"miniGameStats":{"records":[]}}"#
        let tolerant = try? JSONDecoder().decode(PersistedState.self, from: Data(odd.utf8))
        check(tolerant?.coins == 5 && tolerant?.settings.miniGames.difficulty == .normal, "unknown values fall back")
    }

    private static func testRaceBalance() {
        for difficulty in MiniGameDifficulty.allCases {
            for active in [false, true] {
                var wins = 0
                var elapsed = 0.0
                for _ in 0..<100 {
                    var sim = RaceSimulation(playerBonus: 0, difficulty: difficulty)
                    while sim.player.finishTime == nil && sim.time < MiniGameConfig.raceTimeout {
                        let me = sim.player
                        if active && me.nextHurdle < sim.hurdles.count && sim.hurdles[me.nextHurdle] - me.distance < 49 {
                            sim.jump()
                        }
                        sim.step(dt: 1.0 / 30)
                    }
                    if sim.playerRank == 1 { wins += 1 }
                    elapsed += sim.time
                    check((9...14).contains(sim.time), "compact race duration")
                    check(active ? sim.player.streak == 5 : sim.actions == 0, "jump streak and idle actions")
                }
                check(active ? wins >= 95 : wins < 10, "timed jumps decide races")
                print("[INFO] race \(difficulty) active=\(active) wins=\(wins)% avg=\(elapsed/100)s")
            }
        }
    }

    // MARK: Events

    private static func testVisitors() async {
        for tier in VisitorTier.allCases {
            let rule = MiniGameConfig.visitorTiers.first { $0.tier == tier }!
            let key = "visitor.\(tier.rawValue)"

            // Success: exactly one payout even when clicked repeatedly
            guard let event = await start(.visitor, tier: tier) as? VisitorEvent else { continue }
            let layers = sublayerCount
            pump(0.4)
            if tier == .shiny || tier == .legendary { snapshot("visitor_\(tier.rawValue)_1", crop: box(event.position)) }
            check(event.wantsMouse(at: event.position), "\(key) clickable")
            let before = store.state.coins
            check(stage.handleMouseDown(at: event.position) == .consumed, "\(key) click consumed")
            _ = games.mouseDown(at: event.position)
            _ = event.mouseDown(at: event.position, now: now)
            let expected = MiniGameConfig.eventReward(
                MiniGameConfig.visitorBaseReward, multiplier: rule.rewardMultiplier, difficulty: .normal
            )
            check(store.state.coins - before == expected, "\(key) paid \(store.state.coins - before), expected \(expected)")
            pump(0.35)
            if tier == .shiny || tier == .legendary { snapshot("visitor_\(tier.rawValue)_2", crop: box(event.position)) }
            pump(4)
            check(games.events?.isActive == false, "\(key) ends")
            check(sublayerCount < layers, "\(key) layers removed")
            check(!store.state.owned.contains { $0.speciesId == 0 }, "party untouched")

            // Time-out: survives until the limit, gone afterwards, no coins
            guard let missed = await start(.visitor, tier: tier) as? VisitorEvent else { continue }
            let coins = store.state.coins
            pump(0.13 + missed.limitSeconds - 0.05)
            check(missed.wantsMouse(at: missed.position), "\(key) still catchable just before \(missed.limitSeconds)s")
            pump(0.25)
            check(!missed.wantsMouse(at: missed.position), "\(key) no longer catchable after the limit")
            check(games.mouseDown(at: missed.position) == .ignored, "\(key) late click ignored")
            pump(1)
            check(store.state.coins == coins, "\(key) time-out costs nothing")
            check(games.events?.isActive == false, "\(key) leaves")
            check(record(key).shown >= 2 && record(key).success >= 1, "\(key) statistics")
        }
    }

    private static func testDitto() async {
        for tell in DittoTell.allCases {
            guard let event = await start(.ditto, tell: tell) as? DittoEvent else { continue }
            pump(1.0)
            snapshot("ditto_\(tell.rawValue)", crop: box(event.position, 760, 480))
            guard games.events?.current != nil else { continue }
            let before = store.state.coins
            _ = event.mouseDown(at: event.position, now: now)
            _ = event.mouseDown(at: event.position, now: now)
            let expected = MiniGameConfig.eventReward(
                MiniGameConfig.dittoBaseReward, multiplier: MiniGameConfig.dittoRewardMultiplier(tell), difficulty: .normal
            )
            check(store.state.coins - before == expected, "ditto \(tell) paid \(store.state.coins - before) of \(expected)")
            pump(0.3)
            if tell == .face { snapshot("ditto_revealed", crop: box(event.position)) }
            pump(3)
            check(games.events?.isActive == false, "ditto \(tell) ends")
        }

        // Clicking the real one fails the event but still picks it up
        if await start(.ditto, tell: .tint) != nil {
            pump(0.6)
            let coins = store.state.coins
            let shown = record("ditto.tint").success
            let party = stage.availablePartyActors
            var hitOriginal = false
            for actor in party where !hitOriginal {
                let result = stage.handleMouseDown(at: actor.position)
                if result == .drag {
                    check(stage.isDraggingPet, "real Pokémon can still be dragged")
                    // Release through a normal drop
                    stage.simulateDrop(at: actor.position)
                }
                pump(0.1)
                hitOriginal = games.events?.current?.wantsMouse(at: actor.position) != true
            }
            pump(12)
            check(store.state.coins == coins && record("ditto.tint").success == shown, "wrong click pays nothing")
            check(games.events?.isActive == false, "ditto ends after a wrong click")
        }

        // Ignored
        if await start(.ditto, tell: .movement) != nil {
            let coins = store.state.coins
            pump(12)
            check(games.events?.isActive == false && store.state.coins == coins, "ignored ditto leaves without penalty")
        }
    }

    private static func testSnorlax() async {
        guard let event = await start(.snorlax) as? SnorlaxEvent else { return }
        pump(0.5)
        snapshot("snorlax_asleep", crop: box(event.position))
        let before = store.state.coins
        var clicks = 0
        while clicks < 20, store.state.coins == before {
            _ = games.mouseDown(at: event.position)
            clicks += 1
            pump(0.2)
            if clicks == 4 { snapshot("snorlax_gauge", crop: box(event.position)) }
        }
        check((6...8).contains(clicks), "snorlax wakes after \(clicks) clicks")
        check(store.state.coins - before == 20, "snorlax paid \(store.state.coins - before)")
        snapshot("snorlax_awake", crop: box(event.position))
        pump(4)
        check(games.events?.isActive == false, "snorlax leaves")

        if let second = await start(.snorlax) as? SnorlaxEvent {
            let coins = store.state.coins
            _ = games.mouseDown(at: second.position)
            pump(8)
            check(games.events?.isActive == false && store.state.coins == coins, "half-woken snorlax pays nothing")
        }
    }

    private static func testBalloon() async {
        for catches in [true, false] {
            guard let event = await start(.balloon) as? BalloonEvent else { return }
            let party = store.state.owned
            let target = stage.scriptedPetIds.first
            check(target != nil, "balloon reserved a Pokémon")
            let home = target.flatMap { stage.actor($0)?.position } ?? .zero
            pump(2.0)
            snapshot("balloon_\(catches ? "claw" : "claw2")", crop: box(CGPoint(x: home.x, y: home.y + 130), 460, 480))
            let before = store.state.coins
            if catches {
                check(games.mouseDown(at: event.clawPosition) == .consumed, "claw can be clicked")
                _ = games.mouseDown(at: event.clawPosition)
                check(store.state.coins - before == 25, "balloon paid \(store.state.coins - before)")
                pump(0.4)
                snapshot("balloon_escape", crop: box(CGPoint(x: home.x, y: home.y + 130), 460, 480))
            } else {
                pump(1.95)
                snapshot("balloon_lift", crop: box(CGPoint(x: home.x, y: home.y + 130), 460, 480))
            }
            pump(2.5)
            check(games.events?.isActive == false, "balloon leaves")
            check(stage.scriptedPetIds.isEmpty, "Pokémon is free again")
            if let target, let actor = stage.actor(target) {
                check(hypot(actor.position.x - home.x, actor.position.y - home.y) < 260, "Pokémon is back near its place")
            }
            if !catches { check(store.state.coins == before, "failed balloon costs nothing") }
            check(store.state.owned.map(\.id) == party.map(\.id), "party unchanged by the balloon")
            check(zip(store.state.owned, party).allSatisfy { $0.friendship >= $1.friendship }, "friendship not reduced")
        }
    }

    /// Nothing appears by itself: the menu bar mark goes up about once an hour and a click there starts the event.
    private static func testWaitingEvents() async {
        guard let events = games.events else { return }
        games.cancelAll()
        var marks: [Bool] = []
        events.onWaitingChange = { marks.append($0) }
        var kinds: Set<String> = []
        var waits: [Double] = []
        /// Lets an hour pass. The clock stands still while the next visitor is loading.
        func passTime() async {
            for _ in 0..<4_000 where !events.isWaiting {
                if events.isPlanning {
                    try? await Task.sleep(nanoseconds: 5_000_000)
                    pump(0.01)
                } else {
                    pump(4_300) { events.isWaiting || events.isPlanning }
                }
            }
        }
        for round in 0..<5 {
            let begin = now
            check(!events.startWaiting(), "nothing to start before the mark")
            await passTime()
            check(events.isWaiting && !events.isActive, "round \(round): an event waits")
            // The first wait began during the tests before this one
            if round > 0 { waits.append((now - begin) / 60) }
            if round == 0 {
                pump(1_800)
                check(events.isWaiting && !events.isActive && marks == [true], "it waits as long as the user likes")
                // Hidden or in a game the click opens the app as usual, and the event is still there afterwards
                store.toggleBossKey()
                check(!events.startWaiting(), "no event while hidden")
                store.toggleBossKey()
                pump(0.1)
                if let pet = stage.availablePartyActors.first {
                    games.startGame(.berry, petId: pet.petId)
                    _ = await waitFor("game over a waiting event") { games.game != nil }
                    check(!events.startWaiting(), "no event during a game")
                    games.endGame()
                }
                check(events.isWaiting && marks == [true], "the event is still waiting")
            }
            check(!stage.isRaisedForEvent, "the overlay stays on the desktop until the click")
            check(events.startWaiting(), "round \(round): the click starts it")
            check(!events.isWaiting && marks.last == false, "the mark goes away with the click")
            guard await waitFor("event after the click", { events.current != nil }), let event = events.current else { return }
            kinds.insert(String(describing: type(of: event)))
            pump(0.1)
            check(stage.isRaisedForEvent && stage.windowLevel == .floating, "the event is above app windows")
            if let target = event.target {
                check(games.shieldsMouse(at: CGPoint(x: target.x + 100, y: target.y)), "a near miss stays in the overlay")
                check(!games.shieldsMouse(at: CGPoint(x: target.x + 200, y: target.y)), "the rest of the screen is free")
            } else {
                check(false, "a fresh event can be clicked")
            }
            pump(20)
            check(!events.isActive && !stage.isRaisedForEvent && stage.windowLevel != .floating, "back on the desktop")
            check(!games.shieldsMouse(at: CGPoint(x: stage.stageBounds.midX, y: stage.stageBounds.midY)), "no shield left")
        }
        print("[INFO] waiting events: kinds \(kinds.sorted()), minutes "
            + waits.map { String(format: "%.0f", $0) }.joined(separator: " "))
        check(waits.allSatisfy { $0 > 49 && $0 < 72 }, "about an hour between events")
        check(stage.scriptedPetIds.isEmpty, "Pokémon free after the events")

        // The planned kind is switched off while it waits: another one takes its place, or none
        store.updateSettings { s in DesktopEventKind.allCases.forEach { s.miniGames.setEnabled($0, $0 == .balloon) } }
        await passTime()
        check(events.isWaiting, "balloon waits")
        store.updateSettings { $0.miniGames.setEnabled(.snorlax, true); $0.miniGames.setEnabled(.balloon, false) }
        pump(0.1)
        await passTime()
        check(events.startWaiting(), "the replacement starts")
        _ = await waitFor("replacement") { events.current != nil }
        check(events.current is SnorlaxEvent, "snorlax takes the balloon's place")
        games.cancelAll()
        await passTime()
        check(events.isWaiting, "one more waits")
        store.updateSettings { $0.miniGames.eventsEnabled = false }
        pump(0.1)
        check(!events.isWaiting && marks.last == false, "no mark when switched off")
        store.updateSettings { $0.miniGames = MiniGameSettings() }
        events.onWaitingChange = nil
        pump(5)
    }

    // MARK: Fishing

    private static func testFishing() async {
        games.openPond()
        guard let pond = games.fishing, let pet = stage.availablePartyActors.first else {
            check(false, "pond opens")
            return
        }
        let center = CGPoint(x: pond.frame.midX, y: pond.frame.midY)
        pump(0.2)
        snapshot("pond_empty", crop: box(center, 520, 280))

        // Real drag and drop path
        check(stage.handleMouseDown(at: pet.position) == .drag, "pick up a Pokémon")
        guard let dragged = stage.draggedId else { return }
        stage.simulateDrop(at: center)
        check(pond.fisherId == dragged && pond.isWaiting, "dropping on the pond starts fishing")
        pump(1)
        snapshot("pond_waiting", crop: box(center, 520, 280))

        for (base, coins) in [
            (MiniGameConfig.visitorBaseReward, [10, 25, 50, 150]), (MiniGameConfig.dittoBaseReward, [15, 21, 30]),
            (MiniGameConfig.snorlaxReward, [20]), (MiniGameConfig.balloonReward, [25]),
        ] {
            let factors = coins.count == 4 ? MiniGameConfig.visitorTiers.map(\.rewardMultiplier)
                : (coins.count == 3 ? [DittoTell.face, .tint, .glitch].map(MiniGameConfig.dittoRewardMultiplier) : [1])
            let paid = factors.map { MiniGameConfig.eventReward(base, multiplier: $0, difficulty: .normal) }
            check(paid == coins, "event rewards \(paid), the guide says \(coins)")
        }

        for result in FishingCatch.allCases {
            let rule = MiniGameConfig.fishingTable.first { $0.result == result }!
            pond.forceBite(now: now, result: result)
            pump(0.2)
            check(pond.isBiting, "bite \(result)")
            if result == .trash { snapshot("pond_bite", crop: box(center, 520, 280)) }
            let coins = store.state.coins
            let items = store.state.inventory.rareCandies + store.state.inventory.evoItems.values.reduce(0, +)
            check(games.mouseDown(at: center) == .consumed, "reel in \(result)")
            _ = games.mouseDown(at: center)
            check(store.state.coins - coins == Int(rule.coins), "fishing \(result) paid \(store.state.coins - coins)")
            let gained = store.state.inventory.rareCandies + store.state.inventory.evoItems.values.reduce(0, +) - items
            check(gained == (result == .rareItem ? 1 : 0), "fishing \(result) items \(gained)")
            try? await Task.sleep(nanoseconds: 60_000_000)
            pump(0.35)
            snapshot("pond_\(result.rawValue)", crop: box(center, 520, 280))
            pump(3)
            check(pond.isWaiting, "back to waiting after \(result)")
        }

        // Missed bite
        pond.forceBite(now: now, result: nil)
        let coins = store.state.coins
        pump(MiniGameConfig.fishingBiteSeconds + 1)
        check(pond.isWaiting && store.state.coins == coins, "missed bite has no penalty")
        testBiteInMenuBar(pond, at: center)

        // Lift the fisher out, then close the pond while another one fishes
        check(stage.handleMouseDown(at: stage.actor(dragged)?.position ?? .zero) == .drag, "lift the fisher out")
        check(pond.fisherId == nil, "fishing stops when lifted")
        stage.simulateDrop(at: CGPoint(x: center.x - 420, y: center.y + 300))
        check(stage.scriptedPetIds.isEmpty, "fisher roams again")
        pond.seatFisher(dragged, now: now)
        games.closePond()
        check(games.fishing == nil && stage.scriptedPetIds.isEmpty, "closing the pond releases the fisher")
        pump(3)
    }

    /// The menu bar shows a mark during a bite, and a click there lands the catch above the app windows.
    private static func testBiteInMenuBar(_ pond: FishingActivity, at center: CGPoint) {
        var marks: [Bool] = []
        games.onBiteChange = { marks.append($0) }
        defer { games.onBiteChange = nil }
        check(!games.reelIn(), "nothing to reel in before a bite")
        pond.forceBite(now: now, result: .bigFish)
        pump(MiniGameConfig.fishingBiteSeconds - 1)
        check(pond.isBiting && marks == [true], "the mark stays up for the whole bite")
        check(!stage.isRaisedForEvent, "a bite alone does not cover app windows")
        check(games.events?.startWaiting() == false, "a waiting event does not start over a bite")
        let coins = store.state.coins
        check(games.reelIn() && !games.reelIn(), "a click in the menu bar reels in once")
        check(store.state.coins - coins == 6, "the catch pays as usual: \(store.state.coins - coins)")
        pump(0.1)
        check(marks == [true, false], "the mark goes away with the catch")
        check(stage.isRaisedForEvent && stage.windowLevel == .floating, "the catch is above app windows")
        pump(6)
        check(pond.isWaiting && !stage.isRaisedForEvent && stage.windowLevel != .floating, "back on the desktop")

        // A click on the pond itself leaves the windows alone
        pond.forceBite(now: now, result: .trash)
        pump(0.2)
        check(games.mouseDown(at: center) == .consumed, "reel in on the desktop")
        pump(0.1)
        check(!stage.isRaisedForEvent, "a catch on the desktop stays there")
        pump(3)
        pond.forceBite(now: now, result: nil)
        pump(MiniGameConfig.fishingBiteSeconds + 1)
        check(marks == [true, false, true, false, true, false], "a missed bite takes its mark away")

        var mark = MenuBarMark()
        check(mark.sign == nil && mark.hint == nil, "no mark by default")
        mark.isEventWaiting = true
        check(mark.sign == "❗", "event mark")
        mark.isBiting = true
        check(mark.sign == "🎣" && mark.blinkSign == "❗" && mark.hint != nil, "a bite goes before a waiting event")
    }

    // MARK: Games

    private static func testBerryGame() async {
        // Bots: position error and share of ignored berries
        var line = "[INFO] berry:"
        for (name, error, attention) in [("idle", 0.0, 0.0), ("casual", 34.0, 0.7), ("good", 16.0, 0.92), ("perfect", 0.0, 1.0)] {
            var total = 0, coinsTotal = 0, best = 0
            let rounds = 6
            for round in 0..<rounds {
                guard let pet = stage.availablePartyActors.first else { return }
                let home = pet.position
                games.startGame(.berry, petId: pet.petId)
                guard await waitFor("berry game", { games.game is BerryCatchGame }),
                      let game = games.game as? BerryCatchGame else { return }
                let before = store.state.coins
                pump(MiniGameConfig.countdownSeconds + 0.1)
                let grab = CGPoint(x: game.arena.midX, y: game.arena.minY + 40)
                check(stage.handleMouseDown(at: grab) == .drag, "berry: grab the Pokémon")
                var ignored: Set<Int> = [], seen: Set<Int> = []
                var frame = 0
                while game.isPlaying {
                    frame += 1
                    // Go for the lowest good berry, dodge rotten ones
                    let goal = game.visibleBerries.filter { $0.kind != .rotten && $0.position.y > game.arena.minY + 50 }
                        .min { $0.position.y < $1.position.y }
                    if let goal, attention > 0 {
                        let id = Int(goal.position.x * 10)
                        if seen.insert(id).inserted && Double.random(in: 0..<1) > attention { ignored.insert(id) }
                        if !ignored.contains(id) {
                            let off = error == 0 ? 0 : Double.random(in: -error...error)
                            games.mouseDragged(to: CGPoint(x: goal.position.x + off, y: grab.y))
                        }
                    }
                    pump(1.0 / 30.0)
                    if name == "good", round == 0, frame == 210 { snapshot("berry_play", crop: game.arena.insetBy(dx: -30, dy: -20)) }
                }
                games.mouseUp(at: grab)
                total += game.score.points
                best = max(best, game.score.bestCombo)
                if name != "idle" { coinsTotal += max(game.score.points > 0 ? 1 : 0, game.score.coins) }
                let paid = store.state.coins - before
                if name == "idle" { check(paid == 0, "idle berry round pays nothing") }
                check(paid <= MiniGameConfig.berryMaxCoins, "berry payout \(paid)")
                if name == "good", round == 0 {
                    pump(0.5)
                    snapshot("berry_result", crop: game.arena.insetBy(dx: -30, dy: -20))
                }
                if name == "perfect", round == 0 {
                    // Play again without leaving, then quit in the middle of the round: no extra coins
                    let after = store.state.coins
                    let center = CGPoint(x: game.arena.midX, y: game.arena.midY + 34)
                    for dx in stride(from: -60.0, through: 60.0, by: 10) where !game.isPlaying {
                        _ = games.mouseDown(at: CGPoint(x: center.x + dx, y: center.y - 70))
                        if games.game == nil || game.isFinished { break }
                        pump(MiniGameConfig.countdownSeconds + 0.1)
                    }
                    check(game.isPlaying, "berry: play again restarts")
                    pump(2)
                    check(games.keyDown(53), "berry: ESC is handled")
                    pump(0.1)
                    check(games.game == nil && store.state.coins == after, "berry: quitting pays nothing")
                } else {
                    games.endGame()
                }
                check(stage.scriptedPetIds.isEmpty, "berry: Pokémon released")
                check(hypot(pet.position.x - home.x, pet.position.y - home.y) < 60, "berry: Pokémon back home")
                check(pet.rootLayer.superlayer === stage.stageLayer, "berry: Pokémon back on the desktop layer")
                pump(1)
            }
            line += "  \(name) \(total / rounds) pts, \(String(format: "%.1f", Double(coinsTotal) / Double(rounds))) coins, combo \(best)"
        }
        print(line)
    }

    private static func testRaceGame() async {
        guard let pet = stage.availablePartyActors.first else { return }
        games.startGame(.race, petId: pet.petId)
        guard await waitFor("race game", { games.game is RaceGame }), let race = games.game as? RaceGame else { return }
        let crop = race.track
        check(crop.height <= 48 && crop.maxY == stage.stageBounds.maxY, "small race at the top")
        check(!games.keyDown(126), "unrelated key ignored")
        check(games.keyDown(49) && race.simulation.actions == 0, "countdown does not jump")
        pump(1.0)
        snapshot("race_countdown", crop: crop)
        pump(0.5)
        check(race.isRunning, "race starts")
        let before = store.state.coins
        var frames = 0
        while race.isRunning, frames < 1_200 {
            frames += 1
            let me = race.simulation.player
            if me.nextHurdle < race.simulation.hurdles.count, race.simulation.hurdles[me.nextHurdle] - me.distance < 46 {
                _ = games.keyDown(49)
            }

            pump(1.0 / 30.0)
            if frames == 118 || frames == 160 { snapshot("race_run\(frames)", crop: crop) }
        }
        check(!race.isRunning && !games.keyDown(49), "race releases keys on finish")
        let paid = store.state.coins - before
        check((0...10).contains(paid) && race.simulation.actions >= 2, "race paid \(paid)")
        pump(0.9)
        snapshot("race_result", crop: crop)
        pump(0.8)
        check(games.game == nil && store.state.coins == before + paid, "result closes by itself without double pay")
        games.startGame(.race, petId: pet.petId)
        _ = await waitFor("race cancel") { games.game is RaceGame }
        check(games.keyDown(53), "Esc cancels race")
        pump(0.1)
        check(games.game == nil && !pet.rootLayer.isHidden && store.state.coins == before + paid, "Esc restores runner")
        check(stage.scriptedPetIds.isEmpty && pet.rootLayer.superlayer === stage.stageLayer, "race: Pokémon released")
        check(!games.keyDown(49), "keys are ignored without a game")
    }

    // MARK: Conflicts, soak, persistence

    private static func testConflicts() async {
        guard let pet = stage.availablePartyActors.first else { return }
        // A game cancels the running event and keeps new ones away
        _ = await start(.balloon)
        games.startGame(.berry, petId: pet.petId)
        _ = await waitFor("game over event") { games.game != nil }
        check(games.events?.isActive == false, "event cancelled by a game")
        games.events?.start(.visitor)
        try? await Task.sleep(nanoseconds: 80_000_000)
        check(games.events?.current == nil, "no event during a game")
        games.startGame(.race, petId: pet.petId)
        check(games.game is BerryCatchGame, "only one game at a time")

        // Boss key in the middle of a game
        store.toggleBossKey()
        check(games.game == nil && stage.scriptedPetIds.isEmpty, "boss key cancels the game")
        store.toggleBossKey()
        pump(1)

        // Second event while one is running
        _ = await start(.visitor, tier: .common)
        let first = games.events?.current
        games.events?.start(.snorlax)
        check(games.events?.current === first, "only one event at a time")
        games.cancelAll()

        // The target goes back to the box in the middle of an event / while fishing / while playing
        _ = await start(.balloon)
        if let id = stage.scriptedPetIds.first {
            store.toggleRoaming(for: id)
            pump(3)
            check(games.events?.isActive == false, "balloon leaves when its target is boxed")
            store.toggleRoaming(for: id)
        }
        _ = await waitFor("sprites after return") { stage.availablePartyActors.count == store.roamingPokemon.count }
        if let id = stage.availablePartyActors.first?.petId {
            games.openPond()
            games.fishing?.seatFisher(id, now: now)
            store.toggleRoaming(for: id)
            pump(1)
            check(games.fishing?.fisherId == nil, "pond is empty when the fisher is boxed")
            games.closePond()
            store.toggleRoaming(for: id)
        }
        _ = await waitFor("sprites after second return") { stage.availablePartyActors.count == store.roamingPokemon.count }
        if let id = stage.availablePartyActors.first?.petId {
            games.startGame(.race, petId: id)
            _ = await waitFor("race for boxing") { games.game != nil }
            store.toggleRoaming(for: id)
            pump(0.2)
            check(games.game == nil, "race ends when the runner is boxed")
            store.toggleRoaming(for: id)
        }
        _ = await waitFor("sprites after third return") { stage.availablePartyActors.count == store.roamingPokemon.count }
        // Evolution or hatching during fishing must not wake the fisher
        if let actor = stage.availablePartyActors.first {
            games.openPond()
            games.fishing?.seatFisher(actor.petId, now: now)
            stage.celebrateTokens(delta: 5_000_000)
            pump(1)
            check(actor.isScripted, "token celebration leaves the fisher alone")
            games.closePond()
        }
        // Effects switched off: no particles, coins still paid
        store.updateSettings { $0.miniGames.effectsEnabled = false }
        if let event = await start(.visitor, tier: .common) as? VisitorEvent {
            let before = store.state.coins
            _ = games.mouseDown(at: event.position)
            check(store.state.coins - before == 10, "reward without effects")
        }
        pump(4)
        store.updateSettings { $0.miniGames.effectsEnabled = true }
        let ten = (120..<130).map { MiniGameConfig.activePayout(earnedToday: Double($0), amount: 1) }
        check(ten.reduce(0,+) == 1, "small payouts retain exactly 10 percent")
        games.events?.start(.visitor)
        store.updateSettings { $0.miniGames.setEnabled(.visitor, false) }
        check(games.events?.isActive == false, "disable while loading")
        store.updateSettings { $0.miniGames.setEnabled(.visitor, true) }
        _ = await start(.visitor)
        // Switched off entirely
        store.updateSettings { $0.miniGames.eventsEnabled = false }
        check(games.events?.isActive == false, "disable live event")
        pump(1_500)
        check(games.events?.isActive == false, "no events when switched off")
        store.updateSettings { $0.miniGames.eventsEnabled = true }
    }

    private static func footprint() -> Double {
        var info = task_vm_info_data_t()
        var count = mach_msg_type_number_t(MemoryLayout<task_vm_info_data_t>.size / MemoryLayout<natural_t>.size)
        let kr = withUnsafeMutablePointer(to: &info) {
            $0.withMemoryRebound(to: integer_t.self, capacity: Int(count)) {
                task_info(mach_task_self_, task_flavor_t(TASK_VM_INFO), $0, &count)
            }
        }
        return kr == KERN_SUCCESS ? Double(info.phys_footprint) / 1_048_576 : 0
    }

    private static func testSoak() async {
        games.cancelAll()
        pump(3)
        let layers = sublayerCount
        func round(_ i: Int) async {
            let kind = DesktopEventKind.allCases[i % 4]
            games.events?.start(kind)
            for _ in 0..<200 where games.events?.isActive == true && games.events?.current == nil {
                try? await Task.sleep(nanoseconds: 2_000_000)
            }
            pump(Double.random(in: 0.1...2.5))
            if i % 3 == 0 { games.cancelAll() } else { pump(14) { games.events?.isActive == false } }
        }
        var marks: [Double] = [footprint()]
        for block in 0..<4 {
            for i in 0..<50 { await round(block * 50 + i) }
            marks.append(footprint())
        }
        pump(3)
        // The first block fills caches; a leak would keep growing afterwards
        let grown = marks[4] - marks[1]
        print("[INFO] soak: 200 events, memory " + marks.map { String(format: "%.1f", $0) }.joined(separator: " > ") + " MB")
        check(sublayerCount == layers, "layers after soak: \(sublayerCount), before: \(layers)")
        check(stage.scriptedPetIds.isEmpty, "nobody stuck after soak")
        check(grown < 40, "memory growth after soak: \(grown) MB")

        // Cost of the overlay loop with nothing going on, compared with an open pond
        func frameCost() -> Double {
            let start = CFAbsoluteTimeGetCurrent()
            pump(60)
            return (CFAbsoluteTimeGetCurrent() - start) / 1_800 * 1_000
        }
        let idle = frameCost()
        games.openPond()
        if let id = stage.availablePartyActors.first?.petId { games.fishing?.seatFisher(id, now: now) }
        let pond = frameCost()
        games.closePond()
        print(String(format: "[INFO] frame cost: idle %.3f ms, with pond %.3f ms", idle, pond))
        check(pond < idle + 0.35, "fishing adds little work: \(idle) -> \(pond)")
    }

    private static func testPersistence() {
        store.saveNow()
        let url = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
            .appendingPathComponent("PokeRoam/state.json")
        guard let data = try? Data(contentsOf: url),
              let saved = try? JSONDecoder().decode(PersistedState.self, from: data) else {
            check(false, "save can be read back")
            return
        }
        check(saved.coins == store.state.coins && saved.miniGameStats == store.state.miniGameStats, "coins and statistics saved")
        check(saved.settings.miniGames == store.state.settings.miniGames, "settings saved")
        check(saved.owned.count == store.state.owned.count, "party saved")
        for key in store.state.miniGameStats.records.keys.sorted() {
            let r = record(key)
            print("[INFO] \(key): shown \(r.shown), success \(r.success), coins \(r.coins)")
        }
    }
}
#endif
