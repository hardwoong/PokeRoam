import AppKit
import SwiftUI

enum MainTab: String, CaseIterable {
    case home
    case box
    case games
    case shop
    case friends
    case dex
    case settings

    var label: String {
        switch self {
        case .home: return L("홈", "Home")
        case .box: return L("보유", "Party")
        case .games: return L("게임", "Games")
        case .shop: return L("상점", "Shop")
        case .friends: return L("친구", "Friends")
        case .dex: return L("도감", "Dex")
        case .settings: return L("설정", "Config")
        }
    }
}

extension MainTab {
    /// Tabs in the segmented bar. Settings open from the gear button in the header.
    static let bar: [MainTab] = allCases.filter { $0 != .settings }
}

enum ShopSubTab: String, CaseIterable {
    case general
    case evolution

    var label: String {
        switch self {
        case .general: return L("일반 상점", "General")
        case .evolution: return L("진화 상점", "Evolution")
        }
    }
}

@MainActor
final class PopoverUIState: ObservableObject {
    /// SwiftUI keeps drawing a closed popover, so its moving pictures stand still until it opens again.
    @Published private(set) var isOpen = true

    func follow(_ popover: NSPopover) {
        let center = NotificationCenter.default
        center.publisher(for: NSPopover.willShowNotification, object: popover).map { _ in true }
            .merge(with: center.publisher(for: NSPopover.didCloseNotification, object: popover).map { _ in false })
            .assign(to: &$isOpen)
    }

    @Published var selectedTab: MainTab = .home {
        didSet {
            if oldValue != .settings { tabBeforeSettings = oldValue }
            detailStack = []
            friendBoxId = nil
            tradeDraft = nil
            confirmTradeId = nil
            if selectedTab == .friends { GameStore.shared.friendsCameIntoView() }
            showsGuide = false
            showsPace = false
        }
    }
    @Published var showsGuide = false
    /// Unfolded section of the guide.
    @Published var guideSection: String? = nil
    /// Open detail pages, the last one on top. Going through evolutions swaps the top page,
    /// so one step back leaves them. Only the page of an owned Pokémon stays underneath.
    @Published private(set) var detailStack: [PokemonDetail] = []
    @Published var detailShowsShiny = false
    /// The friend whose Pokémon are listed on a page over the tabs.
    @Published var friendBoxId: UUID? = nil
    /// The page where I pick a Pokémon to give, over all others.
    @Published var tradeDraft: TradeDraft? = nil
    @Published var confirmTradeId: String? = nil

    func openDetail(_ detail: PokemonDetail) {
        guard detailStack.last != detail else { return }
        detailShowsShiny = false
        detailStack = detailStack.filter { $0.petId != nil } + [detail]
    }

    func closeDetail() {
        detailShowsShiny = false
        _ = detailStack.popLast()
    }

    private(set) var tabBeforeSettings: MainTab = .home

    /// The gear button opens the settings and goes back to the previous tab when pressed again.
    func toggleSettings(showingPace: Bool = false) {
        selectedTab = selectedTab == .settings && !showingPace ? tabBeforeSettings : .settings
        showsPace = showingPace
    }

    /// The growth pace is only listed after the gear was pressed with the Option key held down.
    @Published private(set) var showsPace = false

    @Published var shopSubTab: ShopSubTab = .general
    @Published var dexSearch: String = ""
    @Published var selectedGen: Int = 0
    @Published var friendNicknameInput: String = GameStore.shared.state.friendShare.nickname
    @Published var friendTokenInput: String = FriendSyncService.shared.loadToken()
    @Published var friendSourceInput: String = ""
    @Published var showShareSetup: Bool = false
    @Published var showFriendToken: Bool = false
    @Published var selectedExpeditionDestId: String = "viridian_forest"
    @Published var selectedExpeditionPetIds: [UUID] = []
    @Published var showAllDiary: Bool = false
    @Published var confirmReleasePetId: UUID? = nil
    @Published var selectedGamePetId: UUID? = nil
}

@MainActor
final class ThumbnailCache: ObservableObject {
    static let shared = ThumbnailCache()
    @Published var images: [String: NSImage] = [:]
    @Published var animatedThumbs: [String: AnimatedThumbnail] = [:]
    @Published var itemImages: [ItemSpriteKind: NSImage] = [:]
    @Published var evoItemImages: [String: NSImage] = [:]
    private var portraits: [String: AnimatedThumbnail] = [:]
    private var loadingKeys: Set<String> = []
    private var loadingAnimatedKeys: Set<String> = []
    private var loadingItems: Set<ItemSpriteKind> = []
    private var loadingEvoItems: Set<String> = []

    func image(for species: PokemonSpecies, isShiny: Bool, specialForm: PokemonSpecialForm? = nil) -> NSImage? {
        images[key(for: species, isShiny: isShiny, specialForm: specialForm)]
    }

    func animatedThumb(for species: PokemonSpecies, isShiny: Bool, specialForm: PokemonSpecialForm? = nil) -> AnimatedThumbnail? {
        animatedThumbs[key(for: species, isShiny: isShiny, specialForm: specialForm)]
    }

    /// Border-free version for the large picture on a detail page.
    func portrait(for species: PokemonSpecies, isShiny: Bool, specialForm: PokemonSpecialForm?) -> AnimatedThumbnail? {
        let k = key(for: species, isShiny: isShiny, specialForm: specialForm)
        if let done = portraits[k] { return done }
        guard let trimmed = animatedThumbs[k]?.trimmed() else { return nil }
        portraits[k] = trimmed
        return trimmed
    }

    func loadAnimatedIfNeeded(species: PokemonSpecies, isShiny: Bool, specialForm: PokemonSpecialForm? = nil) {
        let k = key(for: species, isShiny: isShiny, specialForm: specialForm)
        guard animatedThumbs[k] == nil, !loadingAnimatedKeys.contains(k) else { return }
        loadingAnimatedKeys.insert(k)
        Task {
            let anim = await SpriteManager.shared.animatedThumbnail(
                species: species,
                isShiny: isShiny,
                specialForm: specialForm
            )
            self.loadingAnimatedKeys.remove(k)
            if let anim {
                self.animatedThumbs[k] = anim
            }
        }
    }

    func itemImage(for kind: ItemSpriteKind) -> NSImage? {
        itemImages[kind]
    }

    func evoItemImage(for slug: String) -> NSImage? {
        evoItemImages[slug]
    }

    func loadItemIfNeeded(_ kind: ItemSpriteKind) {
        guard itemImages[kind] == nil, !loadingItems.contains(kind) else { return }
        loadingItems.insert(kind)
        Task {
            let img = await SpriteManager.shared.itemImage(kind: kind)
            self.loadingItems.remove(kind)
            if let img {
                self.itemImages[kind] = img
            }
        }
    }

    func loadEvoItemIfNeeded(_ slug: String) {
        guard evoItemImages[slug] == nil, !loadingEvoItems.contains(slug) else { return }
        loadingEvoItems.insert(slug)
        Task {
            let img = await SpriteManager.shared.evoItemImage(slug: slug)
            self.loadingEvoItems.remove(slug)
            if let img {
                self.evoItemImages[slug] = img
            }
        }
    }

    func loadIfNeeded(species: PokemonSpecies, isShiny: Bool, specialForm: PokemonSpecialForm? = nil) {
        let k = key(for: species, isShiny: isShiny, specialForm: specialForm)
        guard images[k] == nil, !loadingKeys.contains(k) else { return }
        loadingKeys.insert(k)
        Task {
            let img = await SpriteManager.shared.previewImage(
                species: species,
                isShiny: isShiny,
                specialForm: specialForm
            )
            self.loadingKeys.remove(k)
            if let img {
                self.images[k] = img
            }
        }
    }

    private func key(for species: PokemonSpecies, isShiny: Bool, specialForm: PokemonSpecialForm?) -> String {
        let ftag = (specialForm?.hasOwnArt == true) ? (specialForm?.formId ?? "base") : "base"
        return "\(species.id)-\(ftag)-\(isShiny)"
    }
}

struct ItemSpriteView: View {
    let kind: ItemSpriteKind
    var size: CGFloat = 24

    @ObservedObject private var cache = ThumbnailCache.shared

    var body: some View {
        Group {
            if let image = cache.itemImage(for: kind) {
                Image(nsImage: image)
                    .interpolation(kind == .gimmighoulCoin ? .high : .none)
                    .resizable()
                    .scaledToFit()
                    .frame(width: size, height: size)
            } else {
                Color.clear
                    .frame(width: size, height: size)
            }
        }
        .task(id: kind) {
            cache.loadItemIfNeeded(kind)
        }
    }
}

struct PokeballBadgeView: View {
    let caught: Bool
    var size: CGFloat = 12

    private static let colorImage: NSImage? = makePokeballImage(grayscale: false)
    private static let grayImage: NSImage? = makePokeballImage(grayscale: true)

    var body: some View {
        if let img = caught ? Self.colorImage : Self.grayImage {
            Image(nsImage: img)
                .interpolation(.none)
                .resizable()
                .scaledToFit()
                .frame(width: size, height: size)
                .opacity(caught ? 1.0 : 0.45)
        }
    }

    private static func makePokeballImage(grayscale: Bool) -> NSImage? {
        let grid = [
            ".....kkkkkk.....",
            "...kkrrrrrrkk...",
            "..krrRRRRRRrrk..",
            ".krRRrrrrrrRRrk.",
            ".krRrrrrrrrrRrk.",
            ".krrrkrrrrkrrrk.",
            ".kkkkkwwwwkkkkk.",
            ".kkkkkwWWwkkkkk.",
            ".kwwwkwwwwkwwwk.",
            ".kwWWwwwwwwWWwk.",
            ".kwWWwwwwwwWWwk.",
            "..kwwWWWWWWwwk..",
            "...kkwwwwwwkk...",
            ".....kkkkkk.....",
        ]
        let palette: [Character: (UInt8, UInt8, UInt8, UInt8)] = grayscale
            ? [
                ".": (0, 0, 0, 0),
                "k": (70, 75, 85, 255),
                "r": (135, 140, 150, 255),
                "R": (165, 170, 180, 255),
                "w": (190, 195, 205, 255),
                "W": (215, 220, 228, 255),
            ]
            : [
                ".": (0, 0, 0, 0),
                "k": (30, 32, 42, 255),
                "r": (229, 57, 53, 255),
                "R": (255, 110, 100, 255),
                "w": (235, 240, 246, 255),
                "W": (255, 255, 255, 255),
            ]
        let w = 16, h = grid.count
        var pixels = [UInt8](repeating: 0, count: w * h * 4)
        for (y, row) in grid.enumerated() {
            for (x, ch) in row.enumerated() {
                let c = palette[ch] ?? (0, 0, 0, 0)
                let o = (y * w + x) * 4
                pixels[o] = c.0; pixels[o + 1] = c.1; pixels[o + 2] = c.2; pixels[o + 3] = c.3
            }
        }
        let data = Data(pixels)
        guard let provider = CGDataProvider(data: data as CFData),
              let cg = CGImage(
                width: w,
                height: h,
                bitsPerComponent: 8,
                bitsPerPixel: 32,
                bytesPerRow: w * 4,
                space: CGColorSpaceCreateDeviceRGB(),
                bitmapInfo: CGBitmapInfo(rawValue: CGImageAlphaInfo.premultipliedLast.rawValue),
                provider: provider,
                decode: nil,
                shouldInterpolate: false,
                intent: .defaultIntent
              ) else {
            return nil
        }
        return NSImage(cgImage: cg, size: NSSize(width: w, height: h))
    }
}

struct EvoItemSpriteView: View {
    let slug: String
    var size: CGFloat = 24

    @ObservedObject private var cache = ThumbnailCache.shared

    var body: some View {
        Group {
            if let image = cache.evoItemImage(for: slug) {
                Image(nsImage: image)
                    .interpolation(.none)
                    .resizable()
                    .scaledToFit()
                    .frame(width: size, height: size)
            } else {
                Color.clear
                    .frame(width: size, height: size)
            }
        }
        .task(id: slug) {
            cache.loadEvoItemIfNeeded(slug)
        }
    }
}

private struct PopoverIsOpenKey: EnvironmentKey {
    static let defaultValue = true
}

extension EnvironmentValues {
    var popoverIsOpen: Bool {
        get { self[PopoverIsOpenKey.self] }
        set { self[PopoverIsOpenKey.self] = newValue }
    }
}

/// Draws its content again every `interval` seconds, as long as the popover is open.
struct OpenTimeline<Content: View>: View {
    let interval: TimeInterval
    @ViewBuilder let content: (Date) -> Content

    @Environment(\.popoverIsOpen) private var isOpen

    var body: some View {
        if isOpen {
            TimelineView(.periodic(from: .now, by: interval)) { content($0.date) }
        } else {
            content(.now)
        }
    }
}

struct PokemonThumbnailView: View {
    let species: PokemonSpecies
    let isShiny: Bool
    var specialForm: PokemonSpecialForm? = nil
    var size: CGFloat = 40
    var dimmed: Bool = false
    var animated: Bool = false
    /// Shows the first frame of the animated picture. For long lists.
    var still: Bool = false

    @ObservedObject private var cache = ThumbnailCache.shared

    var body: some View {
        ZStack {
            if !dimmed, animated, let anim = cache.animatedThumb(for: species, isShiny: isShiny, specialForm: specialForm) {
                if still {
                    picture(anim.frame(at: 0))
                } else {
                    OpenTimeline(interval: 0.08) { date in
                        picture(anim.frame(at: date.timeIntervalSinceReferenceDate))
                    }
                }
            } else if !dimmed, let image = cache.image(for: species, isShiny: isShiny, specialForm: specialForm) {
                picture(image)
            } else {
                RoundedRectangle(cornerRadius: 8)
                    .fill(Color.secondary.opacity(0.12))
                    .frame(width: size, height: size)
                    .overlay(
                        Text(dimmed ? "?" : "…")
                            .font(.caption)
                            .foregroundStyle(.secondary)
                    )
            }
        }
        .task(id: "\(species.id)-\(specialForm?.formId ?? "base")-\(isShiny)-\(dimmed)-\(animated)") {
            if !dimmed {
                if animated {
                    cache.loadAnimatedIfNeeded(species: species, isShiny: isShiny, specialForm: specialForm)
                } else {
                    cache.loadIfNeeded(species: species, isShiny: isShiny, specialForm: specialForm)
                }
            }
        }
    }

    @ViewBuilder private func picture(_ image: NSImage?) -> some View {
        if let image {
            Image(nsImage: image)
                .interpolation(.none)
                .resizable()
                .scaledToFit()
                .frame(width: size, height: size)
        }
    }
}

struct MenuBarPopoverView: View {
    @ObservedObject var store: GameStore
    @ObservedObject var uiState: PopoverUIState
    @ObservedObject private var updater = AppUpdater.shared

    var body: some View {
        VStack(spacing: 0) {
            headerBar
            if let update = store.availableUpdate {
                updateBar(update.version)
                    .help(update.notes)
            }
            Divider()

            ZStack {
                // Kept alive under a detail page so going back returns to the same scroll position
                tabArea
                    .opacity(isTabVisible ? 1 : 0)
                    .allowsHitTesting(isTabVisible)
                    .accessibilityHidden(!isTabVisible)
                if let openFriend {
                    FriendBoxView(friend: openFriend, uiState: uiState)
                        .opacity(isPageOpen ? 0 : 1)
                        .disabled(isPageOpen)
                        .accessibilityHidden(isPageOpen)
                }
                if uiState.showsGuide {
                    GuideView(uiState: uiState)
                } else if let draft = uiState.tradeDraft {
                    TradePickView(store: store, uiState: uiState, draft: draft)
                } else if let detail = uiState.detailStack.last {
                    PokemonDetailView(store: store, uiState: uiState, detail: detail)
                }
            }
        }
        .frame(width: 390, height: 560)
        .overlay {
            if let ceremony = store.activeCeremony {
                CeremonyOverlayView(payload: ceremony, startedAt: store.ceremonyStartedAt) {
                    store.activeCeremony = nil
                }
            }
        }
        .environment(\.popoverIsOpen, uiState.isOpen)
    }

    private var openFriend: FriendEntry? { store.state.friends.first { $0.id == uiState.friendBoxId } }
    /// The guide or a detail page, which also cover a friend's list.
    private var isPageOpen: Bool { !uiState.detailStack.isEmpty || uiState.showsGuide || uiState.tradeDraft != nil }
    private var isTabVisible: Bool { openFriend == nil && !isPageOpen }

    private var tabArea: some View {
        VStack(spacing: 0) {
            // Nothing is highlighted while the settings are open
            Picker("", selection: Binding<MainTab?>(
                get: { uiState.selectedTab == .settings ? nil : uiState.selectedTab },
                set: { if let tab = $0 { uiState.selectedTab = tab } }
            )) {
                ForEach(MainTab.bar, id: \.self) { tab in
                    Text(tab.label).tag(MainTab?.some(tab))
                }
            }
            .pickerStyle(.segmented)
            .padding(.horizontal, 12)
            .padding(.vertical, 8)

            Group {
                switch uiState.selectedTab {
                case .home:
                    homeTab
                case .box:
                    boxTab
                case .games:
                    MiniGamesTab(store: store, uiState: uiState)
                case .shop:
                    shopTab
                case .friends:
                    friendsTab
                case .dex:
                    dexTab
                case .settings:
                    settingsTab
                }
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
        }
    }

    // MARK: - Header

    /// A row of its own under the header while a newer version is out.
    private func updateBar(_ version: String) -> some View {
        let title, detail: String
        switch updater.step {
        case .idle:
            title = L("새 버전이 나왔어요: v\(version)", "A new version is out: v\(version)")
            detail = L("받아서 앱을 다시 켜요. 저장 데이터는 그대로예요.", "Downloads it and restarts. Your save stays.")
        case .working:
            title = L("v\(version) 받는 중", "Downloading v\(version)")
            detail = L("다 받으면 앱이 다시 켜져요.", "The app restarts when it is done.")
        case .failed(.wrongPlace):
            title = L("앱을 응용 프로그램 폴더로 옮겨 주세요", "Move the app to the Applications folder")
            detail = L("옮긴 뒤 다시 켜면 버튼으로 업데이트돼요.", "Open it from there, and this button works.")
        case .failed:
            title = L("업데이트하지 못했어요", "The update did not work")
            detail = L("지금 앱은 그대로예요. 직접 받아 주세요.", "Nothing was changed. Please download it.")
        }
        return HStack(spacing: 8) {
            VStack(alignment: .leading, spacing: 1) {
                Text(title).font(.caption.weight(.semibold))
                Text(detail).font(.caption2).foregroundStyle(.secondary)
            }
            .lineLimit(1)
            Spacer()
            if updater.step == .working {
                ProgressView().controlSize(.small)
            } else {
                Button(updater.step == .idle ? L("업데이트", "Update") : L("직접 받기", "Download")) {
                    updater.update(to: version)
                }
                .font(.caption.weight(.semibold))
                .buttonStyle(.borderedProminent)
                .controlSize(.small)
                .tint(.green)
            }
        }
        .padding(.horizontal, 14)
        .padding(.vertical, 7)
        .background(Color.green.opacity(0.14))
    }

    private var headerBar: some View {
        HStack(spacing: 8) {
            VStack(alignment: .leading, spacing: 1) {
                HStack(spacing: 6) {
                    Text("PokeRoam")
                        .font(.headline)
                    Button {
                        uiState.showsGuide.toggle()
                    } label: {
                        Image(systemName: "book.fill")
                            .font(.system(size: 11))
                            .foregroundStyle(uiState.showsGuide ? Color.accentColor : Color.secondary)
                            .frame(width: 20, height: 18)
                            .contentShape(Rectangle())
                    }
                    .buttonStyle(.borderless)
                    .help(L("가이드 보기", "Open the guide"))
                    .accessibilityLabel(L("가이드", "Guide"))
                }
                Text(L(
                    "도감 \(store.state.discoveredSpeciesIds.count) / \(PokemonCatalog.shared.allSpecies.count) · 바탕화면 \(store.roamingPokemon.count + store.visitingGuests.count)마리",
                    "Dex \(store.state.discoveredSpeciesIds.count) / \(PokemonCatalog.shared.allSpecies.count) · Roaming \(store.roamingPokemon.count + store.visitingGuests.count)"
                ))
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }

            Spacer()

            HStack(spacing: 4) {
                ItemSpriteView(kind: .gimmighoulCoin, size: 14)
                Text("\(store.state.coins)")
                    .font(.caption.monospacedDigit().weight(.bold))
            }
            .padding(.horizontal, 8)
            .padding(.vertical, 3)
            .background(Color.yellow.opacity(0.18))
            .foregroundStyle(.orange)
            .clipShape(Capsule())
            .help(L("모으령의 코인 (토큰 1M당 +0.35코인)", "Gimmighoul Coins (+0.35 per 1M tokens)"))

            Button {
                store.toggleBossKey()
            } label: {
                HStack(spacing: 4) {
                    Image(systemName: store.state.settings.isHiddenByBossKey ? "eye.slash.fill" : "eye.fill")
                    Text(store.state.settings.isHiddenByBossKey ? L("숨김 중", "Hidden") : L("보스 키", "Boss Key"))
                        .font(.caption.weight(.semibold))
                }
                .padding(.horizontal, 8)
                .padding(.vertical, 4)
                .background(store.state.settings.isHiddenByBossKey ? Color.orange.opacity(0.2) : Color.secondary.opacity(0.14))
                .foregroundStyle(store.state.settings.isHiddenByBossKey ? .orange : .primary)
                .clipShape(Capsule())
            }
            .buttonStyle(.plain)
            .help(L("화면 공유용 전체 숨기기/보이기 (⌘⌥⇧P)", "Hide/show all desktop Pokémon (⌘⌥⇧P)"))

            Button {
                TokenTracker.shared.scanNow()
            } label: {
                Image(systemName: "arrow.clockwise")
            }
            .buttonStyle(.borderless)
            .help(L("토큰 로그 지금 새로고침", "Refresh token logs now"))

            Button {
                uiState.toggleSettings(showingPace: NSEvent.modifierFlags.contains(.option))
            } label: {
                Image(systemName: "gearshape.fill")
                    .foregroundStyle(uiState.selectedTab == .settings ? Color.accentColor : Color.secondary)
                    .frame(width: 20, height: 20)
                    .contentShape(Rectangle())
            }
            .buttonStyle(.borderless)
            .help(L("설정 (다시 누르면 돌아가기)", "Settings (press again to go back)"))
        }
        .padding(.horizontal, 14)
        .padding(.vertical, 10)
    }

    // MARK: - Home Tab

    private var homeTab: some View {
        ScrollView {
            VStack(spacing: 12) {
                eggCard
                if let exp = store.state.activeExpedition, exp.isComplete(), let dest = exp.destination {
                    HStack(spacing: 8) {
                        EvoItemSpriteView(slug: dest.spriteSlug, size: 18)
                        Text(L("\(dest.nameKo) 탐험 완료!", "\(dest.nameEn) complete!"))
                            .font(.caption.weight(.semibold))
                        Spacer()
                        Button {
                            _ = store.claimExpeditionReward()
                            uiState.selectedTab = .box
                        } label: {
                            HStack(spacing: 4) {
                                EvoItemSpriteView(slug: "nugget", size: 13)
                                Text(L("보상 받기", "Claim"))
                            }
                            .font(.caption2.weight(.bold))
                            .padding(.horizontal, 10)
                            .padding(.vertical, 4)
                            .background(Color.green.opacity(0.25))
                            .foregroundStyle(.green)
                            .clipShape(Capsule())
                        }
                        .buttonStyle(.plain)
                    }
                    .padding(10)
                    .background(Color.green.opacity(0.10))
                    .clipShape(RoundedRectangle(cornerRadius: 10))
                }
                tokenCard
                roamingPartyCard
                if !store.state.diary.isEmpty {
                    adventureDiaryCard
                } else if !store.recentEvents.isEmpty {
                    recentEventsCard
                }
            }
            .padding(.horizontal, 12)
            .padding(.bottom, 12)
        }
    }

    private var eggCard: some View {
        let egg = store.state.egg
        let pct = Int((egg.progress * 100.0).rounded(.down))
        let totalContrib = max(egg.timeContributedEP + egg.tokenContributedEP, 1)
        let tokenSharePct = Int(((egg.tokenContributedEP / totalContrib) * 100.0).rounded())

        return VStack(alignment: .leading, spacing: 8) {
            HStack(spacing: 6) {
                ItemSpriteView(kind: .pokemonEgg, size: 17)
                Text(L("부화 중인 알", "Incubating Egg"))
                    .font(.subheadline.weight(.semibold))
                Spacer()
                Text("\(pct)%")
                    .font(.subheadline.monospacedDigit().weight(.bold))
                    .foregroundStyle(Color.accentColor)
            }

            ProgressView(value: egg.progress)
                .progressViewStyle(.linear)

            HStack {
                Text("\(formatEP(egg.currentEP)) / \(formatEP(egg.targetEP)) EP")
                    .font(.caption.monospacedDigit())
                    .foregroundStyle(.secondary)
                Spacer()
                Text(L("시간 \(100 - tokenSharePct)% · 토큰 가속 \(tokenSharePct)%", "Time \(100 - tokenSharePct)% · Token Boost \(tokenSharePct)%"))
                    .font(.caption2)
                    .foregroundStyle(.secondary)
            }

            if !store.state.pendingEggs.isEmpty {
                Divider()
                HStack(spacing: 8) {
                    Text(L(
                        "✨ 부화 대기 알 \(store.state.pendingEggs.count)개 준비 완료!",
                        "✨ \(store.state.pendingEggs.count) Egg(s) ready to hatch!"
                    ))
                    .font(.caption.weight(.bold))
                    .foregroundStyle(.orange)
                    Spacer()
                    Button {
                        _ = store.hatchPendingEgg()
                    } label: {
                        Text(L("🥚 부화시키기!", "🥚 Hatch Now!"))
                            .font(.caption2.weight(.bold))
                            .padding(.horizontal, 10)
                            .padding(.vertical, 4)
                            .background(Color.orange.opacity(0.24))
                            .foregroundStyle(.orange)
                            .clipShape(Capsule())
                    }
                    .buttonStyle(.plain)
                }
            }
        }
        .padding(12)
        .background(Color.secondary.opacity(0.08))
        .clipShape(RoundedRectangle(cornerRadius: 10))
    }

    private var tokenCard: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack {
                Text(L("⚡ 오늘의 토큰 가속", "⚡ Today's Token Boost"))
                    .font(.subheadline.weight(.semibold))
                Spacer()
                Text(formatTokens(store.todayTotalTokens))
                    .font(.subheadline.monospacedDigit().weight(.bold))
            }

            let allProviders: [(title: String, value: Int64, tint: Color)] = [
                ("Claude Code", store.todayClaudeTokens, .orange),
                ("Antigravity (agy)", store.todayAntigravityTokens, .blue),
                ("Codex CLI", store.todayCodexTokens, .green),
                ("Gemini CLI", store.todayGeminiCliTokens, .purple),
                ("OpenCode", store.todayOpenCodeTokens, .teal),
                ("Cursor", store.todayCursorTokens, .pink),
            ]
            let active = allProviders.filter { $0.value > 0 }
            let shown = active.count >= 2 ? active : Array(allProviders.prefix(2))
            let gridCols = [GridItem(.flexible(), spacing: 8), GridItem(.flexible(), spacing: 8)]
            LazyVGrid(columns: gridCols, spacing: 8) {
                ForEach(shown, id: \.title) { item in
                    tokenPill(title: item.title, value: item.value, tint: item.tint)
                }
            }

            HStack {
                Text(L("추적 시작 후 성장에 반영: \(formatTokens(store.state.totalTokensTracked))", "Counted for growth since tracking began: \(formatTokens(store.state.totalTokensTracked))"))
                    .font(.caption2)
                    .foregroundStyle(.secondary)
                    .help(L(
                        "오늘 숫자는 자정부터 쓴 양이에요. 앱을 처음 켜기 전에 쓴 양은 성장에 반영되지 않아서, 첫날에는 오늘 숫자가 더 클 수 있어요.",
                        "Today's number counts from midnight. Tokens used before the first launch do not count for growth, so today's number can be larger on the first day."
                    ))
                Spacer()
                if let last = store.lastTokenScanDate {
                    Text(L("동기화 \(Self.timeFormatter.string(from: last))", "Synced \(Self.timeFormatter.string(from: last))"))
                        .font(.caption2)
                        .foregroundStyle(.secondary)
                }
            }
        }
        .padding(12)
        .background(Color.secondary.opacity(0.08))
        .clipShape(RoundedRectangle(cornerRadius: 10))
    }

    private func tokenPill(title: String, value: Int64, tint: Color) -> some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(title)
                .font(.caption2)
                .foregroundStyle(.secondary)
            Text(formatTokens(value))
                .font(.caption.monospacedDigit().weight(.semibold))
                .foregroundStyle(tint)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(8)
        .background(tint.opacity(0.1))
        .clipShape(RoundedRectangle(cornerRadius: 8))
    }

    private var roamingPartyCard: some View {
        let party = store.roamingPokemon
        let guests = store.visitingGuests
        return VStack(alignment: .leading, spacing: 8) {
            HStack {
                Text(L("🐾 바탕화면 활동 중 (\(party.count)/\(store.state.settings.maxRoamingCount))", "🐾 Roaming (\(party.count)/\(store.state.settings.maxRoamingCount))"))
                    .font(.subheadline.weight(.semibold))
                Text(L("· 도트 클릭 시 대표", "· Click sprite for Lead"))
                    .font(.caption2)
                    .foregroundStyle(.secondary)
                Spacer()
                if store.state.owned.count > party.count {
                    Button(L("보유함 보기", "View Party")) {
                        uiState.selectedTab = .box
                    }
                    .font(.caption)
                    .buttonStyle(.link)
                }
            }

            if party.isEmpty {
                Text(L("현재 바탕화면에 나와 있는 포켓몬이 없어요. 보유 탭에서 꺼내줄 수 있습니다.", "No Pokémon roaming right now. Send them out from the Party tab."))
                    .font(.caption)
                    .foregroundStyle(.secondary)
                    .padding(.vertical, 8)
            } else {
                ForEach(party) { pet in
                    if let species = PokemonCatalog.shared.species(id: pet.speciesId) {
                        petRow(pet: pet, species: species, compact: true)
                    }
                }
            }

            if !guests.isEmpty {
                Divider()
                    .padding(.vertical, 2)
                HStack {
                    Text(L("🤝 놀러온 친구 포켓몬 (\(guests.count)/\(GameStore.maxVisitingGuests))", "🤝 Visiting Friends (\(guests.count)/\(GameStore.maxVisitingGuests))"))
                        .font(.caption.weight(.semibold))
                        .foregroundStyle(.teal)
                    Spacer()
                }
                ForEach(guests) { guest in
                    if let sp = PokemonCatalog.shared.species(id: guest.pet.speciesId) {
                        visitingGuestRow(guest: guest, species: sp)
                    }
                }
            }
        }
        .padding(12)
        .background(Color.secondary.opacity(0.08))
        .clipShape(RoundedRectangle(cornerRadius: 10))
    }

    private func visitingGuestRow(guest: VisitingGuest, species: PokemonSpecies) -> some View {
        let sform = guest.pet.activeFormId.flatMap { species.specialForm(id: $0) }
        return HStack(spacing: 10) {
            PokemonThumbnailView(
                species: species,
                isShiny: guest.pet.isShiny,
                specialForm: sform,
                size: 40,
                animated: true
            )
            VStack(alignment: .leading, spacing: 2) {
                HStack(spacing: 4) {
                    Text(guest.friendNickname)
                        .font(.caption2.weight(.semibold))
                        .padding(.horizontal, 5)
                        .padding(.vertical, 1)
                        .background(Color.teal.opacity(0.22))
                        .foregroundStyle(.teal)
                        .clipShape(Capsule())
                    Text(sform?.displayName(for: species) ?? species.displayName)
                        .font(.subheadline.weight(.semibold))
                        .lineLimit(1)
                    if guest.pet.gender != .genderless {
                        Text(guest.pet.gender.symbol)
                            .font(.caption2.weight(.bold))
                            .foregroundStyle(guest.pet.gender == .male ? .blue : .pink)
                    }
                    if guest.pet.isShiny {
                        Text("✨").font(.caption)
                    }
                }
                HStack(spacing: 6) {
                    Text("Lv.\(guest.pet.level)")
                        .font(.caption2.monospacedDigit())
                        .foregroundStyle(.secondary)
                    Text(species.rarity.label)
                        .font(.caption2.weight(.medium))
                        .padding(.horizontal, 5)
                        .padding(.vertical, 1)
                        .background(colorFromHex(species.rarity.badgeColorHex).opacity(0.18))
                        .foregroundStyle(colorFromHex(species.rarity.badgeColorHex))
                        .clipShape(Capsule())
                }
            }
            Spacer()
            Button {
                store.toggleFriendVisiting(guest.friendId)
            } label: {
                Text(L("돌려보내기", "Send Home"))
                    .font(.caption2.weight(.semibold))
                    .padding(.horizontal, 8)
                    .padding(.vertical, 4)
                    .background(Color.orange.opacity(0.2))
                    .foregroundStyle(.orange)
                    .clipShape(Capsule())
            }
            .buttonStyle(.plain)
        }
        .padding(8)
        .background(Color.teal.opacity(0.08))
        .clipShape(RoundedRectangle(cornerRadius: 8))
    }

    private var adventureDiaryCard: some View {
        let limit = uiState.showAllDiary ? 20 : 5
        let entries = Array(store.state.diary.prefix(limit))
        return VStack(alignment: .leading, spacing: 6) {
            HStack {
                Text(L("📖 모험 일기", "📖 Adventure Diary"))
                    .font(.subheadline.weight(.semibold))
                Spacer()
                if store.state.diary.count > 5 {
                    Button(uiState.showAllDiary ? L("접기", "Show Less") : L("더 보기 (\(store.state.diary.count))", "More (\(store.state.diary.count))")) {
                        uiState.showAllDiary.toggle()
                    }
                    .font(.caption2)
                    .buttonStyle(.link)
                }
            }
            ForEach(entries) { entry in
                HStack(alignment: .top, spacing: 6) {
                    Text(entry.icon)
                        .font(.caption)
                    Text(entry.displayMessage)
                        .font(.caption)
                        .fixedSize(horizontal: false, vertical: true)
                    Spacer(minLength: 4)
                    Text(Self.timeFormatter.string(from: entry.date))
                        .font(.caption2.monospacedDigit())
                        .foregroundStyle(.secondary)
                }
            }
        }
        .padding(12)
        .background(Color.secondary.opacity(0.08))
        .clipShape(RoundedRectangle(cornerRadius: 10))
    }

    private var recentEventsCard: some View {
        VStack(alignment: .leading, spacing: 6) {
            Text(L("📜 최근 소식", "📜 Recent Activity"))
                .font(.subheadline.weight(.semibold))
            ForEach(store.recentEvents.prefix(4)) { ev in
                HStack {
                    Text(ev.message)
                        .font(.caption)
                        .lineLimit(1)
                    Spacer()
                    Text(Self.timeFormatter.string(from: ev.date))
                        .font(.caption2)
                        .foregroundStyle(.secondary)
                }
            }
        }
        .padding(12)
        .background(Color.secondary.opacity(0.08))
        .clipShape(RoundedRectangle(cornerRadius: 10))
    }

    // MARK: - Box (Owned) Tab

    private var boxTab: some View {
        ScrollView {
            VStack(spacing: 8) {
                expeditionCard

                HStack {
                    Text(L("보유 포켓몬 \(store.state.owned.count)마리", "Owned: \(store.state.owned.count)"))
                        .font(.caption)
                        .foregroundStyle(.secondary)
                    Spacer()
                    Text(L("활동 중 \(store.roamingPokemon.count) / 최대 \(store.state.settings.maxRoamingCount)", "Roaming \(store.roamingPokemon.count) / \(store.state.settings.maxRoamingCount)"))
                        .font(.caption)
                        .foregroundStyle(.secondary)
                }
                .padding(.horizontal, 4)

                ForEach(store.state.owned) { pet in
                    if let species = PokemonCatalog.shared.species(id: pet.speciesId) {
                        petRow(pet: pet, species: species, compact: false)
                    }
                }
            }
            .padding(.horizontal, 12)
            .padding(.bottom, 12)
        }
    }

    private var expeditionCard: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack(spacing: 6) {
                EvoItemSpriteView(slug: "town-map", size: 18)
                Text(L("보유함 탐험", "Box Expedition"))
                    .font(.subheadline.weight(.semibold))
                Spacer()
                if store.state.activeExpedition == nil {
                    Text(L("쉬는 포켓몬 최대 3마리", "Up to 3 rested Pokémon"))
                        .font(.caption2)
                        .foregroundStyle(.secondary)
                }
            }

            if let reward = store.lastExpeditionReward {
                HStack(spacing: 8) {
                    EvoItemSpriteView(slug: "nugget", size: 20)
                    VStack(alignment: .leading, spacing: 2) {
                        HStack(spacing: 5) {
                            Text(L("\(reward.destination.nameKo) 보상 획득!", "\(reward.destination.nameEn) Rewards!"))
                                .font(.caption.weight(.semibold))
                                .foregroundStyle(.green)
                            typeBonusLabel(reward.typeMatches)
                        }
                        let evoTxt = reward.evoItemIdEarned.flatMap { PokemonCatalog.evoItemById[$0]?.displayName }
                        let parts = [
                            "+\(reward.coinsEarned) \(L("코인", "Coins"))",
                            reward.eggEPBonus > 0 ? L("알 +\(Int(reward.eggEPBonus))EP", "Egg +\(Int(reward.eggEPBonus))EP") : nil,
                            evoTxt,
                            reward.rareCandyEarned ? L("이상한사탕 x1", "Rare Candy x1") : nil,
                        ].compactMap { $0 }.joined(separator: " · ")
                        Text(parts)
                            .font(.caption2)
                            .foregroundStyle(.secondary)
                    }
                    Spacer()
                    Button {
                        store.lastExpeditionReward = nil
                    } label: {
                        Image(systemName: "xmark.circle.fill")
                            .foregroundStyle(.secondary)
                    }
                    .buttonStyle(.plain)
                }
                .padding(8)
                .background(Color.green.opacity(0.10))
                .clipShape(RoundedRectangle(cornerRadius: 8))
            }

            if let exp = store.state.activeExpedition, let dest = exp.destination {
                OpenTimeline(interval: 1.0) { date in
                    let nowTs = date.timeIntervalSince1970
                    let prog = exp.progress(now: nowTs)
                    let done = exp.isComplete(now: nowTs)
                    let rem = Int(exp.remainingSeconds(now: nowTs))
                    let remText = String(format: "%02d:%02d:%02d", rem / 3600, (rem % 3600) / 60, rem % 60)

                    VStack(alignment: .leading, spacing: 6) {
                        HStack(spacing: 5) {
                            EvoItemSpriteView(slug: dest.spriteSlug, size: 18)
                            Text(dest.displayName)
                                .font(.caption.weight(.semibold))
                            typeBonusLabel(store.expeditionTypeMatches(dest, petIds: exp.pokemonIds))
                            Spacer()
                            Text(done ? L("완료!", "Ready!") : remText)
                                .font(.caption.monospacedDigit().weight(.semibold))
                                .foregroundStyle(done ? .green : Color.accentColor)
                        }
                        ProgressView(value: prog)
                            .progressViewStyle(.linear)
                            .tint(done ? .green : Color.accentColor)

                        HStack(spacing: 6) {
                            ForEach(exp.pokemonIds, id: \.self) { pid in
                                if let pet = store.state.owned.first(where: { $0.id == pid }),
                                   let sp = PokemonCatalog.shared.species(id: pet.speciesId) {
                                    HStack(spacing: 3) {
                                        PokemonThumbnailView(species: sp, isShiny: pet.isShiny, specialForm: pet.activeSpecialForm, size: 22)
                                        Text(pet.displayName)
                                            .font(.caption2)
                                            .lineLimit(1)
                                    }
                                    .padding(.horizontal, 6)
                                    .padding(.vertical, 2)
                                    .background(Color.secondary.opacity(0.12))
                                    .clipShape(Capsule())
                                }
                            }
                            Spacer()
                            if done {
                                Button {
                                    _ = store.claimExpeditionReward()
                                } label: {
                                    HStack(spacing: 4) {
                                        EvoItemSpriteView(slug: "nugget", size: 13)
                                        Text(L("보상 받기", "Claim"))
                                    }
                                    .font(.caption2.weight(.bold))
                                    .padding(.horizontal, 10)
                                    .padding(.vertical, 4)
                                    .background(Color.green.opacity(0.24))
                                    .foregroundStyle(.green)
                                    .clipShape(Capsule())
                                }
                                .buttonStyle(.plain)
                            } else {
                                Button {
                                    store.cancelExpedition()
                                } label: {
                                    Text(L("취소", "Cancel"))
                                        .font(.caption2)
                                        .foregroundStyle(.secondary)
                                }
                                .buttonStyle(.plain)
                            }
                        }
                    }
                }
            } else {
                // Destination selector with crisp PokéAPI pixel item icons
                LazyVGrid(columns: Array(repeating: GridItem(.flexible(), spacing: 5), count: 4), spacing: 5) {
                    ForEach(ExpeditionDestination.all) { dest in
                        expeditionDestinationButton(dest)
                    }
                }

                let pickedDest = ExpeditionDestination.byId[uiState.selectedExpeditionDestId]
                if let dest = pickedDest {
                    VStack(alignment: .leading, spacing: 2) {
                        Text(dest.displayDesc)
                        Text(L("타입이 맞으면 1마리당 코인 +10%, 진화 도구 확률 +5%p", "Each type match: +10% coins, +5%p Evo Item chance"))
                    }
                    .font(.caption2)
                    .foregroundStyle(.secondary)
                }

                let suits: (OwnedPokemon) -> Bool = { pet in
                    guard let dest = pickedDest, let sp = PokemonCatalog.shared.species(id: pet.speciesId) else { return false }
                    return dest.matches(sp)
                }
                let resting = store.expeditionEligiblePokemon
                // Pokémon that suit the destination come first
                let eligible = resting.filter(suits) + resting.filter { !suits($0) }
                if eligible.isEmpty {
                    Text(L("탐험 보낼 쉬는 포켓몬이 없어요. 아래에서 포켓몬을 [쉬기]로 전환하면 탐험을 보낼 수 있어요.", "No rested Pokémon available. Rest a Pokémon below to send it on an expedition."))
                        .font(.caption2)
                        .foregroundStyle(.secondary)
                } else {
                    ScrollView(.horizontal, showsIndicators: false) {
                        HStack(spacing: 6) {
                            ForEach(eligible) { pet in
                                if let sp = PokemonCatalog.shared.species(id: pet.speciesId) {
                                    let picked = uiState.selectedExpeditionPetIds.contains(pet.id)
                                    Button {
                                        if picked {
                                            uiState.selectedExpeditionPetIds.removeAll { $0 == pet.id }
                                        } else if uiState.selectedExpeditionPetIds.count < 3 {
                                            uiState.selectedExpeditionPetIds.append(pet.id)
                                        }
                                    } label: {
                                        HStack(spacing: 4) {
                                            PokemonThumbnailView(species: sp, isShiny: pet.isShiny, specialForm: pet.activeSpecialForm, size: 22)
                                            Text("\(pet.displayName) Lv.\(pet.level)")
                                                .font(.caption2.weight(picked ? .semibold : .regular))
                                            if suits(pet) {
                                                Text(L("타입 +10%", "Type +10%"))
                                                    .font(.system(size: 9, weight: .bold))
                                                    .foregroundStyle(.green)
                                            }
                                        }
                                        .padding(.horizontal, 7)
                                        .padding(.vertical, 3)
                                        .background(picked ? Color.teal.opacity(0.24) : Color.secondary.opacity(0.10))
                                        .overlay(
                                            Capsule().stroke(picked ? Color.teal : Color.clear, lineWidth: 1)
                                        )
                                        .clipShape(Capsule())
                                    }
                                    .buttonStyle(.plain)
                                }
                            }
                        }
                    }

                    let validSelected = uiState.selectedExpeditionPetIds.filter { id in
                        eligible.contains(where: { $0.id == id })
                    }
                    HStack {
                        Text(L("선택됨 \(validSelected.count)/3 (인원↑ 보상 보너스)", "Selected \(validSelected.count)/3 (more = bigger bonus)"))
                            .font(.caption2)
                            .foregroundStyle(.secondary)
                        if let dest = pickedDest {
                            typeBonusLabel(store.expeditionTypeMatches(dest, petIds: validSelected))
                        }
                        Spacer()
                        Button {
                            if store.startExpedition(destinationId: uiState.selectedExpeditionDestId, pokemonIds: validSelected) {
                                uiState.selectedExpeditionPetIds = []
                            }
                        } label: {
                            HStack(spacing: 4) {
                                EvoItemSpriteView(slug: "town-map", size: 13)
                                Text(L("탐험 출발", "Depart"))
                            }
                            .font(.caption2.weight(.bold))
                            .padding(.horizontal, 10)
                            .padding(.vertical, 4)
                            .background(validSelected.isEmpty ? Color.secondary.opacity(0.15) : Color.teal.opacity(0.24))
                            .foregroundStyle(validSelected.isEmpty ? Color.secondary : Color.teal)
                            .clipShape(Capsule())
                        }
                        .buttonStyle(.plain)
                        .disabled(validSelected.isEmpty)
                    }
                }
            }
        }
        .padding(10)
        .background(Color.secondary.opacity(0.08))
        .clipShape(RoundedRectangle(cornerRadius: 10))
    }

    @ViewBuilder
    private func typeBonusLabel(_ matches: Int) -> some View {
        if matches > 0 {
            Text(L("타입 보너스 코인 +\(matches * 10)%", "Type bonus +\(matches * 10)% coins"))
                .font(.caption2.weight(.semibold))
                .foregroundStyle(.green)
        }
    }

    private func expeditionDestinationButton(_ dest: ExpeditionDestination) -> some View {
        let selected = uiState.selectedExpeditionDestId == dest.id
        return Button {
            uiState.selectedExpeditionDestId = dest.id
        } label: {
            VStack(spacing: 2) {
                EvoItemSpriteView(slug: dest.spriteSlug, size: 22)
                Text(dest.displayName)
                    .font(.caption2.weight(.semibold))
                HStack(spacing: 2) {
                    Text(dest.durationLabel)
                    ItemSpriteView(kind: .gimmighoulCoin, size: 10)
                    Text("\(dest.minCoins)~")
                }
                .font(.system(size: 9.5))
                .foregroundStyle(.secondary)
                // One Text, so long English names shrink together instead of being cut
                dest.types.enumerated().reduce(Text("")) { line, item in
                    line + Text((item.offset == 0 ? "" : " ") + item.element.label)
                        .foregroundStyle(colorFromHex(item.element.colorHex))
                }
                .font(.system(size: 9.5, weight: .semibold))
            }
            .lineLimit(1)
            .minimumScaleFactor(0.75)
            .padding(.horizontal, 3)
            .padding(.vertical, 5)
            .frame(maxWidth: .infinity)
            .background(selected ? Color.accentColor.opacity(0.22) : Color.secondary.opacity(0.10))
            .overlay(
                RoundedRectangle(cornerRadius: 8)
                    .stroke(selected ? Color.accentColor : Color.clear, lineWidth: 1)
            )
            .clipShape(RoundedRectangle(cornerRadius: 8))
        }
        .buttonStyle(.plain)
    }

    private func petRow(pet: OwnedPokemon, species: PokemonSpecies, compact: Bool) -> some View {
        let activeForm = pet.activeSpecialForm
        let isLead = store.roamingPokemon.first?.id == pet.id
        return VStack(alignment: .leading, spacing: 6) {
            HStack(spacing: 10) {
                Button {
                    if !isLead {
                        store.setLeadPokemon(pet.id)
                    }
                } label: {
                    PokemonThumbnailView(
                        species: species,
                        isShiny: pet.isShiny,
                        specialForm: activeForm,
                        size: compact ? 42 : 46,
                        animated: true
                    )
                }
                .buttonStyle(.plain)
                .help(isLead
                    ? L("현재 대표 포켓몬 (파티 최상단 · 친구 방문 대표)", "Current Lead Pokémon (top of party & friend visits)")
                    : L("클릭해서 대표 포켓몬으로 지정", "Click to set as Lead Pokémon"))

                VStack(alignment: .leading, spacing: 3) {
                    HStack(spacing: 4) {
                        if let form = activeForm {
                            ItemSpriteView(kind: form.kind == .mega ? .megaStone : .maxSoup, size: 13)
                        }
                        Button {
                            uiState.openDetail(PokemonDetail(speciesId: pet.speciesId, petId: pet.id))
                        } label: {
                            HStack(spacing: 2) {
                                Text(pet.displayName)
                                    .font(.subheadline.weight(.semibold))
                                    .lineLimit(1)
                                    .truncationMode(.tail)
                                Image(systemName: "chevron.right")
                                    .font(.system(size: 8, weight: .bold))
                                    .foregroundStyle(.tertiary)
                            }
                            .contentShape(Rectangle())
                        }
                        .buttonStyle(.plain)
                        .help(L("상세 보기", "View details"))
                        if isLead {
                            HStack(spacing: 2) {
                                Image(systemName: "crown.fill")
                                    .font(.system(size: 8.5))
                                Text(L("대표", "Lead"))
                                    .font(.system(size: 9.5, weight: .bold))
                                    .lineLimit(1)
                            }
                            .fixedSize(horizontal: true, vertical: false)
                            .padding(.horizontal, 5)
                            .padding(.vertical, 1.5)
                            .background(Color.orange.opacity(0.22))
                            .foregroundStyle(.orange)
                            .clipShape(Capsule())
                        }
                        if pet.gender != .genderless {
                            Text(pet.gender.symbol)
                                .font(.caption2.weight(.bold))
                                .foregroundStyle(pet.gender == .male ? .blue : .pink)
                                .fixedSize(horizontal: true, vertical: false)
                        }
                        if pet.isShiny {
                            Text("✨")
                                .font(.caption)
                                .fixedSize(horizontal: true, vertical: false)
                        }
                        Spacer(minLength: 4)
                        Text(species.rarity.label)
                            .font(.caption2.weight(.medium))
                            .lineLimit(1)
                            .fixedSize(horizontal: true, vertical: false)
                            .padding(.horizontal, 6)
                            .padding(.vertical, 1)
                            .background(colorFromHex(species.rarity.badgeColorHex).opacity(0.18))
                            .foregroundStyle(colorFromHex(species.rarity.badgeColorHex))
                            .clipShape(Capsule())
                    }

                    HStack(spacing: 5) {
                        Text("Lv.\(pet.level)")
                            .font(.caption2.monospacedDigit().weight(.medium))
                            .foregroundStyle(.secondary)
                            .fixedSize(horizontal: true, vertical: false)
                        Text("·")
                            .font(.caption2)
                            .foregroundStyle(.secondary.opacity(0.6))
                        Text(pet.nature.displayName)
                            .font(.system(size: 10, weight: .medium))
                            .lineLimit(1)
                            .fixedSize(horizontal: true, vertical: false)
                            .foregroundStyle(.secondary)
                        Spacer(minLength: 4)
                        if let evo = pet.autoEvolutionDisplay {
                            Text(pet.isHoldingEverstone ? L("진화 잠금", "Evo Locked") : evo.label)
                                .font(.caption2.monospacedDigit())
                                .lineLimit(1)
                                .fixedSize(horizontal: true, vertical: false)
                                .foregroundStyle(pet.isHoldingEverstone ? .orange : .secondary)
                        } else if pet.level >= 100 {
                            Text("MAX ★")
                                .font(.caption2.monospacedDigit().weight(.semibold))
                                .fixedSize(horizontal: true, vertical: false)
                                .foregroundStyle(.green)
                        }
                    }

                    if let evo = pet.autoEvolutionDisplay {
                        let barTint: Color = pet.isHoldingEverstone
                            ? .gray
                            : (evo.tintKind == .friendship ? .pink : (evo.tintKind == .walk ? .teal : .accentColor))
                        ProgressView(value: evo.progress)
                            .progressViewStyle(.linear)
                            .tint(barTint)
                    } else {
                        ProgressView(value: pet.levelProgress)
                            .progressViewStyle(.linear)
                            .tint(.green)
                    }
                }

                if store.isOnExpedition(pet.id) {
                    HStack(spacing: 3) {
                        EvoItemSpriteView(slug: "town-map", size: 12)
                        Text(L("탐험 중", "Away"))
                    }
                    .font(.caption2.weight(.semibold))
                    .padding(.horizontal, 7)
                    .padding(.vertical, 4)
                    .background(Color.teal.opacity(0.18))
                    .foregroundStyle(.teal)
                    .clipShape(Capsule())
                } else {
                    Button {
                        store.toggleRoaming(for: pet.id)
                    } label: {
                        Text(pet.isRoaming ? L("쉬기", "Rest") : L("출동", "Roam"))
                            .font(.caption2.weight(.semibold))
                            .padding(.horizontal, 8)
                            .padding(.vertical, 4)
                            .background(pet.isRoaming ? Color.secondary.opacity(0.16) : Color.accentColor.opacity(0.2))
                            .foregroundStyle(pet.isRoaming ? .primary : Color.accentColor)
                            .clipShape(Capsule())
                    }
                    .buttonStyle(.plain)
                }
            }

            // Item usage, Evolution Items, Everstone & Mega/Gigantamax form controls
            // Only show actionable buttons (when item is owned or form is unlocked) to keep rows clean
            let usableItemEvos = species.eligibleItemEvolutions(for: pet.gender).filter { evo in
                guard let itemId = evo.itemId else { return false }
                return store.state.inventory.count(of: itemId) > 0
            }
            let visibleSpecialForms = species.specialForms.filter { form in
                let unlocked = pet.unlockedFormIds.contains(form.formId)
                let hasItem = form.kind == .mega
                    ? store.state.inventory.megaStones > 0
                    : store.state.inventory.maxSoups > 0
                return unlocked || hasItem
            }
            let canEvolveGimmighoul = (species.id == 999 && store.state.coins >= 999)
            let readyAutoEvo = store.state.settings.manualHatchAndEvo ? store.readyAutoEvolution(for: pet) : nil
            let canEquipEverstone = species.hasAnyEvolution(for: pet.gender) && !pet.isHoldingEverstone && store.state.inventory.everstones > 0
            let hasActions = readyAutoEvo != nil
                || !usableItemEvos.isEmpty
                || !visibleSpecialForms.isEmpty
                || (store.state.inventory.rareCandies > 0 && !pet.isMastered)
                || pet.isHoldingEverstone
                || canEquipEverstone
                || canEvolveGimmighoul
            if let trade = store.openTrades.first(where: { $0.pet.id == pet.id }) {
                Text(L("🔁 \(trade.friendName)님과 교환 중이에요. 끝날 때까지 이대로 있어요.", "🔁 In a trade with \(trade.friendName). It stays as it is until then."))
                    .font(.caption2)
                    .foregroundStyle(.indigo)
                    .lineLimit(1)
            } else if hasActions {
                ScrollView(.horizontal, showsIndicators: false) {
                    HStack(spacing: 6) {
                        if let readyEvo = readyAutoEvo,
                           let targetSp = PokemonCatalog.shared.species(id: readyEvo.toId) {
                            Button {
                                _ = store.triggerManualEvolution(for: pet.id)
                            } label: {
                                Text(L("✨ 진화! (→ \(targetSp.nameKo))", "✨ Evolve! (→ \(targetSp.nameEn))"))
                                    .font(.caption2.weight(.bold))
                                    .padding(.horizontal, 9)
                                    .padding(.vertical, 3.5)
                                    .background(Color.yellow.opacity(0.26))
                                    .foregroundStyle(.orange)
                                    .clipShape(Capsule())
                            }
                            .buttonStyle(.plain)
                        }
                        ForEach(Array(usableItemEvos.enumerated()), id: \.offset) { _, evo in
                            if let itemId = evo.itemId,
                               let itemDef = PokemonCatalog.evoItemById[itemId],
                               let targetSp = PokemonCatalog.shared.species(id: evo.toId) {
                                let ownedQty = store.state.inventory.count(of: itemId)
                                Button {
                                    store.useEvoItem(on: pet.id, evolution: evo)
                                } label: {
                                    HStack(spacing: 3) {
                                        EvoItemSpriteView(slug: itemId, size: 12)
                                        Text("\(itemDef.displayName) → \(targetSp.displayName)")
                                    }
                                    .font(.caption2.weight(.semibold))
                                    .padding(.horizontal, 7)
                                    .padding(.vertical, 3)
                                    .background(Color.mint.opacity(0.24))
                                    .foregroundStyle(Color.teal)
                                    .clipShape(Capsule())
                                }
                                .buttonStyle(.plain)
                                .help(L("클릭해서 \(targetSp.nameKo)(으)로 진화 (보유 \(ownedQty)개)", "Click to evolve into \(targetSp.nameEn) (Owned: \(ownedQty))"))
                            }
                        }
                        if pet.isHoldingEverstone || canEquipEverstone {
                            Button {
                                store.toggleEverstone(on: pet.id)
                            } label: {
                                HStack(spacing: 3) {
                                    ItemSpriteView(kind: .everstone, size: 12)
                                    Text(pet.isHoldingEverstone ? L("진화 잠금 해제", "Remove Everstone") : L("변함없는돌 장착", "Give Everstone"))
                                }
                                .font(.caption2.weight(.semibold))
                                .padding(.horizontal, 7)
                                .padding(.vertical, 3)
                                .background(pet.isHoldingEverstone ? Color.orange.opacity(0.24) : Color.secondary.opacity(0.18))
                                .foregroundStyle(pet.isHoldingEverstone ? .orange : .primary)
                                .clipShape(Capsule())
                            }
                            .buttonStyle(.plain)
                        }

                        if store.state.inventory.rareCandies > 0 && !pet.isMastered {
                            Button {
                                store.useRareCandy(on: pet.id)
                            } label: {
                                HStack(spacing: 3) {
                                    ItemSpriteView(kind: .rareCandy, size: 12)
                                    Text(L("사탕 +5Lv", "Candy +5Lv"))
                                }
                                .font(.caption2.weight(.semibold))
                                .padding(.horizontal, 7)
                                .padding(.vertical, 3)
                                .background(Color.blue.opacity(0.18))
                                .foregroundStyle(.blue)
                                .clipShape(Capsule())
                            }
                            .buttonStyle(.plain)
                        }

                        if canEvolveGimmighoul {
                            Button {
                                store.evolveGimmighoulWith999Coins(petId: pet.id)
                            } label: {
                                HStack(spacing: 3) {
                                    ItemSpriteView(kind: .gimmighoulCoin, size: 12)
                                    Text(L("999 타부자고 진화", "999 → Gholdengo"))
                                }
                                .font(.caption2.weight(.semibold))
                                .padding(.horizontal, 7)
                                .padding(.vertical, 3)
                                .background(Color.yellow.opacity(0.25))
                                .foregroundStyle(.orange)
                                .clipShape(Capsule())
                            }
                            .buttonStyle(.plain)
                        }

                        if !pet.unlockedFormIds.isEmpty && pet.activeFormId != nil {
                            Button {
                                store.setActiveForm(petId: pet.id, formId: nil)
                            } label: {
                                Text(L("일반 폼", "Base Form"))
                                    .font(.caption2.weight(.semibold))
                                    .padding(.horizontal, 7)
                                    .padding(.vertical, 3)
                                    .background(Color.secondary.opacity(0.16))
                                    .clipShape(Capsule())
                            }
                            .buttonStyle(.plain)
                        }

                        ForEach(visibleSpecialForms) { form in
                            let unlocked = pet.unlockedFormIds.contains(form.formId)
                            let isActive = pet.activeFormId == form.formId
                            let spriteKind: ItemSpriteKind = form.kind == .mega ? .megaStone : .maxSoup
                            let tint: Color = form.kind == .mega ? .purple : .red
                            let formLabel = form.displayName(for: species)

                            Button {
                                if unlocked {
                                    store.setActiveForm(petId: pet.id, formId: isActive ? nil : form.formId)
                                } else {
                                    store.unlockSpecialForm(petId: pet.id, form: form)
                                }
                            } label: {
                                let label = unlocked
                                    ? (isActive ? L("\(formLabel) 적용중", "\(formLabel) Active") : formLabel)
                                    : L("\(formLabel) 해금", "Unlock \(formLabel)")
                                HStack(spacing: 3) {
                                    ItemSpriteView(kind: spriteKind, size: 12)
                                    Text(label)
                                }
                                .font(.caption2.weight(.semibold))
                                .padding(.horizontal, 7)
                                .padding(.vertical, 3)
                                .background(isActive ? tint.opacity(0.32) : tint.opacity(0.16))
                                .foregroundStyle(tint)
                                .clipShape(Capsule())
                            }
                            .buttonStyle(.plain)
                            .help(unlocked ? L("클릭해서 폼 전환", "Click to switch form") : L("클릭해서 \(formLabel) 해금", "Click to unlock \(formLabel)"))
                        }
                    }
                }
            }
            if !compact && store.state.owned.count > 1 && !store.isOnExpedition(pet.id) && !store.isInTrade(pet.id) {
                let refund = species.rarity.releaseCoinRefund * (pet.isShiny ? 2 : 1)
                if uiState.confirmReleasePetId == pet.id {
                    HStack(spacing: 6) {
                        Text(L("박사님께 보낼까요? (+\(refund)코인)", "Send to Professor? (+\(refund) Coins)"))
                            .font(.caption2.weight(.medium))
                            .foregroundStyle(.orange)
                        Spacer()
                        Button(L("취소", "Cancel")) {
                            uiState.confirmReleasePetId = nil
                        }
                        .font(.caption2)
                        .buttonStyle(.plain)
                        .foregroundStyle(.secondary)
                        Button(L("보내기", "Confirm")) {
                            uiState.confirmReleasePetId = nil
                            _ = store.sendToProfessor(petId: pet.id)
                        }
                        .font(.caption2.weight(.bold))
                        .padding(.horizontal, 8)
                        .padding(.vertical, 2.5)
                        .background(Color.red.opacity(0.24))
                        .foregroundStyle(.red)
                        .clipShape(Capsule())
                        .buttonStyle(.plain)
                    }
                    .padding(.top, 2)
                }
            }
        }
        .padding(8)
        .background(Color.primary.opacity(0.04))
        .clipShape(RoundedRectangle(cornerRadius: 8))
        .contextMenu {
            if !isLead && !store.isOnExpedition(pet.id) {
                Button(L("👑 대표 포켓몬으로 지정", "👑 Set as Lead Pokémon")) {
                    store.setLeadPokemon(pet.id)
                }
            }
            if !store.isOnExpedition(pet.id) {
                Button(pet.isRoaming ? L("바탕화면에서 쉬기", "Rest from Desktop") : L("바탕화면으로 출동", "Send to Desktop")) {
                    store.toggleRoaming(for: pet.id)
                }
            }
            if store.state.owned.count > 1 && !store.isOnExpedition(pet.id) && !store.isInTrade(pet.id) {
                let refund = species.rarity.releaseCoinRefund * (pet.isShiny ? 2 : 1)
                Divider()
                Button(role: .destructive) {
                    if compact {
                        uiState.selectedTab = .box
                    }
                    uiState.confirmReleasePetId = pet.id
                } label: {
                    Text(L("박사님께 보내기 (+\(refund) 코인)", "Send to Professor (+\(refund) Coins)"))
                }
            }
        }
    }

    // MARK: - Shop Tab (Gimmighoul Coins)

    private var shopTab: some View {
        ScrollView {
            VStack(spacing: 10) {
                // Coin Balance Card
                VStack(alignment: .leading, spacing: 6) {
                    HStack(spacing: 6) {
                        ItemSpriteView(kind: .gimmighoulCoin, size: 18)
                        Text(L("모으령의 코인", "Gimmighoul Coins"))
                            .font(.subheadline.weight(.semibold))
                        Spacer()
                        Text(L("\(store.state.coins) 코인", "\(store.state.coins) Coins"))
                            .font(.title3.monospacedDigit().weight(.bold))
                            .foregroundStyle(.orange)
                    }
                    Text(L(
                        "토큰 1M당 +0.35 · 시간당 +0.5 · 부화 +15(이로치 +60) · 진화 +25 · 누적 \(store.state.totalCoinsEarned)코인",
                        "+0.35 / 1M tokens · +0.5/hr · Hatch +15 (Shiny +60) · Evo +25 · Total \(store.state.totalCoinsEarned)"
                    ))
                        .font(.caption2)
                        .foregroundStyle(.secondary)

                    ScrollView(.horizontal, showsIndicators: false) {
                        HStack(spacing: 6) {
                            invBadge(.megaStone, L("메가스톤", "Mega"), store.state.inventory.megaStones)
                            invBadge(.maxSoup, L("다이수프", "Soup"), store.state.inventory.maxSoups)
                            invBadge(.rareCandy, L("사탕", "Candy"), store.state.inventory.rareCandies)
                            invBadge(.everstone, L("변함없는돌", "Everstone"), store.state.inventory.everstones)
                        }
                    }
                    .padding(.top, 2)

                    if store.state.inventory.shinyCharms > 0 || store.state.nextEggRareBoost {
                        HStack(spacing: 6) {
                            if store.state.inventory.shinyCharms > 0 {
                                HStack(spacing: 3) {
                                    ItemSpriteView(kind: .shinyCharm, size: 14)
                                    Text(L(
                                        "빛나는 부적 \(store.state.inventory.shinyCharms)/4 (영구 1/\(store.currentShinyOddsDenominator))",
                                        "Shiny Charm \(store.state.inventory.shinyCharms)/4 (Perm 1/\(store.currentShinyOddsDenominator))"
                                    ))
                                }
                                .font(.caption2.weight(.semibold))
                                .padding(.horizontal, 7)
                                .padding(.vertical, 2)
                                .background(Color.yellow.opacity(0.2))
                                .foregroundStyle(.orange)
                                .clipShape(Capsule())
                            }
                            if store.state.nextEggRareBoost {
                                HStack(spacing: 3) {
                                    ItemSpriteView(kind: .pokemonEgg, size: 14)
                                    Text(L("다음 알 레어+ 부스터 활성", "Next Egg: Rare+ Active"))
                                }
                                .font(.caption2.weight(.semibold))
                                .padding(.horizontal, 7)
                                .padding(.vertical, 2)
                                .background(Color.blue.opacity(0.2))
                                .foregroundStyle(.blue)
                                .clipShape(Capsule())
                            }
                        }
                    }
                }
                .padding(12)
                .background(Color.yellow.opacity(0.08))
                .clipShape(RoundedRectangle(cornerRadius: 10))

                // Sub-tab Picker: 일반 상점 vs 진화 상점
                Picker("", selection: $uiState.shopSubTab) {
                    ForEach(ShopSubTab.allCases, id: \.self) { sub in
                        Text(sub.label).tag(sub)
                    }
                }
                .pickerStyle(.segmented)

                if uiState.shopSubTab == .general {
                    // General Shop Items (growth & egg boosters; Mega/Gmax live in Evolution Shop)
                    let generalItems: [ShopItem] = [.rareCandy, .everstone, .rareEggCharm, .shinyCharm]
                    ForEach(generalItems) { item in
                        generalShopRow(item: item, subtitleOverride: nil, highlight: false)
                    }

                    Text(L(
                        "구매한 이상한사탕·변함없는돌은 [홈] 또는 [보유] 탭에서 해당 포켓몬 아래 버튼으로 바로 사용할 수 있어요.",
                        "Use purchased Rare Candies & Everstones directly under each Pokémon in the Home or Party tab."
                    ))
                        .font(.caption2)
                        .foregroundStyle(.secondary)
                        .padding(.horizontal, 4)
                } else {
                    evolutionShopContent
                }
            }
            .padding(.horizontal, 12)
            .padding(.bottom, 12)
        }
    }

    private func generalShopRow(item: ShopItem, subtitleOverride: String?, highlight: Bool) -> some View {
        let shinyMaxed = (item == .shinyCharm && store.state.inventory.shinyCharms >= 4)
        let alreadyActive = shinyMaxed
            || (item == .rareEggCharm && store.state.nextEggRareBoost)
        let canAfford = store.state.coins >= item.price && !alreadyActive
        let ownedSpecialCount: Int = {
            switch item {
            case .megaStone: return store.state.inventory.megaStones
            case .maxSoup: return store.state.inventory.maxSoups
            case .rareCandy: return store.state.inventory.rareCandies
            case .everstone: return store.state.inventory.everstones
            case .shinyCharm: return store.state.inventory.shinyCharms
            default: return 0
            }
        }()
        let canSell = (item == .megaStone || item == .maxSoup || item == .rareCandy || item == .everstone) && ownedSpecialCount > 0
        let sellRefund = max(1, item.price / 2)

        return HStack(spacing: 10) {
            ItemSpriteView(kind: itemSpriteKind(for: item), size: 24)
                .frame(width: 36, height: 36)
                .background(Color.primary.opacity(0.05))
                .clipShape(RoundedRectangle(cornerRadius: 8))

            VStack(alignment: .leading, spacing: 2) {
                HStack(spacing: 5) {
                    Text(item.displayName)
                        .font(.subheadline.weight(.semibold))
                    if item == .shinyCharm && ownedSpecialCount > 0 {
                        Text(L("\(ownedSpecialCount)/4 (1/\(store.currentShinyOddsDenominator))", "\(ownedSpecialCount)/4 (1/\(store.currentShinyOddsDenominator))"))
                            .font(.caption2.monospacedDigit().weight(.semibold))
                            .padding(.horizontal, 5)
                            .padding(.vertical, 1)
                            .background(Color.yellow.opacity(0.22))
                            .foregroundStyle(.orange)
                            .clipShape(Capsule())
                    } else if ownedSpecialCount > 0 {
                        Text(L("보유 x\(ownedSpecialCount)", "Owned x\(ownedSpecialCount)"))
                            .font(.caption2.monospacedDigit().weight(.semibold))
                            .padding(.horizontal, 5)
                            .padding(.vertical, 1)
                            .background(Color.teal.opacity(0.18))
                            .foregroundStyle(.teal)
                            .clipShape(Capsule())
                    }
                }
                Text(subtitleOverride ?? item.displayDescription)
                    .font(.caption2)
                    .foregroundStyle(highlight ? .teal : .secondary)
                    .fixedSize(horizontal: false, vertical: true)
            }

            Spacer()

            VStack(alignment: .trailing, spacing: 4) {
                Button {
                    store.buyItem(item)
                } label: {
                    HStack(spacing: 3) {
                        if !alreadyActive {
                            ItemSpriteView(kind: .gimmighoulCoin, size: 13)
                        }
                        Text(shinyMaxed ? "MAX ★" : (alreadyActive ? L("적용중", "Active") : "\(item.price)"))
                    }
                    .font(.caption.monospacedDigit().weight(.bold))
                    .padding(.horizontal, 10)
                    .padding(.vertical, 5)
                    .background(canAfford ? Color.orange.opacity(0.24) : Color.secondary.opacity(0.14))
                    .foregroundStyle(canAfford ? .orange : .secondary)
                    .clipShape(Capsule())
                }
                .buttonStyle(.plain)
                .disabled(!canAfford)

                if canSell {
                    Button {
                        _ = store.sellShopItem(item)
                    } label: {
                        Text(L("판매 +\(sellRefund)", "Sell +\(sellRefund)"))
                            .font(.system(size: 9.5, weight: .semibold))
                            .padding(.horizontal, 8)
                            .padding(.vertical, 2.5)
                            .background(Color.secondary.opacity(0.16))
                            .foregroundStyle(.secondary)
                            .clipShape(Capsule())
                    }
                    .buttonStyle(.plain)
                    .help(L("보유 중인 \(item.nameKo) 1개를 \(sellRefund)코인에 되팔기", "Sell 1 \(item.nameEn) for \(sellRefund) coins"))
                }
            }
        }
        .padding(highlight ? 9 : 10)
        .background(highlight ? Color.primary.opacity(0.05) : Color.secondary.opacity(0.08))
        .clipShape(RoundedRectangle(cornerRadius: 10))
    }

    @ViewBuilder
    private var evolutionShopContent: some View {
        let recommendedEvo = store.recommendedEvoItemsForOwned()
        let megaTargets = ownedNamesNeedingSpecialForm(.mega)
        let gmaxTargets = ownedNamesNeedingSpecialForm(.gmax)
        let totalRecommended = recommendedEvo.count + (megaTargets.isEmpty ? 0 : 1) + (gmaxTargets.isEmpty ? 0 : 1)

        // Recommended section for currently owned Pokémon (includes Mega Stone, Max Soup, and 26 Evo Items!)
        VStack(alignment: .leading, spacing: 6) {
            HStack(spacing: 4) {
                Text(L("⭐ 지금 내 포켓몬에게 쓸 수 있는 아이템", "⭐ Usable on Your Pokémon Now"))
                    .font(.caption.weight(.bold))
                    .foregroundStyle(.teal)
                Spacer()
                if totalRecommended > 0 {
                    Text(L("\(totalRecommended)종", "\(totalRecommended)"))
                        .font(.caption2)
                        .foregroundStyle(.secondary)
                }
            }

            if totalRecommended == 0 {
                Text(L(
                    "현재 보유한 포켓몬 중 진화·특수폼 도구가 필요한 포켓몬이 없어요. 아래에서 미리 구매해 둘 수 있습니다.",
                    "None of your Pokémon need an evolution or special form item right now. You can stock up below."
                ))
                    .font(.caption2)
                    .foregroundStyle(.secondary)
                    .padding(.vertical, 4)
            } else {
                if !megaTargets.isEmpty {
                    generalShopRow(
                        item: .megaStone,
                        subtitleOverride: L("사용 가능: \(megaTargets.joined(separator: ", "))", "Usable on: \(megaTargets.joined(separator: ", "))"),
                        highlight: true
                    )
                }
                if !gmaxTargets.isEmpty {
                    generalShopRow(
                        item: .maxSoup,
                        subtitleOverride: L("사용 가능: \(gmaxTargets.joined(separator: ", "))", "Usable on: \(gmaxTargets.joined(separator: ", "))"),
                        highlight: true
                    )
                }
                ForEach(recommendedEvo) { item in
                    let targetNames = ownedNamesUsingEvoItem(item.id)
                    evoShopRow(item: item, subtitleOverride: L("사용 가능: \(targetNames.joined(separator: ", "))", "Usable on: \(targetNames.joined(separator: ", "))"), highlight: true)
                }
            }
        }
        .padding(10)
        .background(Color.teal.opacity(0.08))
        .clipShape(RoundedRectangle(cornerRadius: 10))

        // Special Forms (Mega Stone & Max Soup)
        VStack(alignment: .leading, spacing: 6) {
            Text(L("특수 진화 (메가진화 · 거다이맥스)", "Special Forms (Mega · Gigantamax)"))
                .font(.caption.weight(.bold))
                .foregroundStyle(.secondary)
                .padding(.horizontal, 4)
                .padding(.top, 2)
            generalShopRow(item: .megaStone, subtitleOverride: nil, highlight: false)
            generalShopRow(item: .maxSoup, subtitleOverride: nil, highlight: false)
        }

        // Full 26 Evolution Items grouped by category
        ForEach(EvoItemCategory.allCases, id: \.self) { category in
            let items = PokemonCatalog.allEvoItems.filter { $0.category == category }
            VStack(alignment: .leading, spacing: 6) {
                Text(category.title)
                    .font(.caption.weight(.bold))
                    .foregroundStyle(.secondary)
                    .padding(.horizontal, 4)
                    .padding(.top, 2)

                ForEach(items) { item in
                    evoShopRow(item: item, subtitleOverride: nil, highlight: false)
                }
            }
        }
    }

    private func ownedNamesNeedingSpecialForm(_ kind: SpecialFormKind) -> [String] {
        var names: [String] = []
        for pet in store.state.owned {
            guard let sp = PokemonCatalog.shared.species(id: pet.speciesId) else { continue }
            let hasLocked = sp.specialForms.contains { $0.kind == kind && !pet.unlockedFormIds.contains($0.formId) }
            let n = sp.displayName
            if hasLocked && !names.contains(n) {
                names.append(n)
            }
        }
        return names
    }

    private func ownedNamesUsingEvoItem(_ itemId: String) -> [String] {
        var names: [String] = []
        for pet in store.state.owned {
            guard let sp = PokemonCatalog.shared.species(id: pet.speciesId) else { continue }
            if sp.eligibleItemEvolutions(for: pet.gender).contains(where: { $0.itemId == itemId }) {
                let n = sp.displayName
                if !names.contains(n) {
                    names.append(n)
                }
            }
        }
        return names
    }

    private func evoShopRow(item: EvoShopItemDef, subtitleOverride: String?, highlight: Bool) -> some View {
        let canAfford = store.state.coins >= item.price
        let ownedCount = store.state.inventory.count(of: item.id)

        return HStack(spacing: 10) {
            EvoItemSpriteView(slug: item.id, size: 24)
                .frame(width: 36, height: 36)
                .background(Color.primary.opacity(0.05))
                .clipShape(RoundedRectangle(cornerRadius: 8))

            VStack(alignment: .leading, spacing: 2) {
                HStack(spacing: 5) {
                    Text(item.displayName)
                        .font(.subheadline.weight(.semibold))
                    if ownedCount > 0 {
                        Text(L("보유 x\(ownedCount)", "Owned x\(ownedCount)"))
                            .font(.caption2.monospacedDigit().weight(.semibold))
                            .padding(.horizontal, 5)
                            .padding(.vertical, 1)
                            .background(Color.teal.opacity(0.18))
                            .foregroundStyle(.teal)
                            .clipShape(Capsule())
                    }
                }
                Text(subtitleOverride ?? item.displayDescription)
                    .font(.caption2)
                    .foregroundStyle(highlight ? .teal : .secondary)
                    .fixedSize(horizontal: false, vertical: true)
            }

            Spacer()

            VStack(alignment: .trailing, spacing: 4) {
                Button {
                    store.buyEvoItem(item.id)
                } label: {
                    HStack(spacing: 3) {
                        ItemSpriteView(kind: .gimmighoulCoin, size: 13)
                        Text("\(item.price)")
                    }
                    .font(.caption.monospacedDigit().weight(.bold))
                    .padding(.horizontal, 10)
                    .padding(.vertical, 5)
                    .background(canAfford ? Color.orange.opacity(0.24) : Color.secondary.opacity(0.14))
                    .foregroundStyle(canAfford ? .orange : .secondary)
                    .clipShape(Capsule())
                }
                .buttonStyle(.plain)
                .disabled(!canAfford)

                if ownedCount > 0 {
                    let refund = max(1, item.price / 2)
                    Button {
                        _ = store.sellEvoItem(item.id)
                    } label: {
                        Text(L("판매 +\(refund)", "Sell +\(refund)"))
                            .font(.system(size: 9.5, weight: .semibold))
                            .padding(.horizontal, 8)
                            .padding(.vertical, 2.5)
                            .background(Color.secondary.opacity(0.16))
                            .foregroundStyle(.secondary)
                            .clipShape(Capsule())
                    }
                    .buttonStyle(.plain)
                    .help(L("보유 중인 \(item.nameKo) 1개를 \(refund)코인에 되팔기", "Sell 1 \(item.nameEn) for \(refund) coins"))
                }
            }
        }
        .padding(9)
        .background(highlight ? Color.primary.opacity(0.05) : Color.secondary.opacity(0.08))
        .clipShape(RoundedRectangle(cornerRadius: 10))
    }

    private func itemSpriteKind(for item: ShopItem) -> ItemSpriteKind {
        switch item {
        case .megaStone: return .megaStone
        case .maxSoup: return .maxSoup
        case .rareCandy: return .rareCandy
        case .everstone: return .everstone
        case .shinyCharm: return .shinyCharm
        case .rareEggCharm: return .pokemonEgg
        }
    }

    private func invBadge(_ kind: ItemSpriteKind, _ label: String, _ count: Int) -> some View {
        HStack(spacing: 3) {
            ItemSpriteView(kind: kind, size: 13)
            Text("\(label) x\(count)")
        }
        .font(.caption2.monospacedDigit().weight(.medium))
        .padding(.horizontal, 7)
        .padding(.vertical, 3)
        .background(Color.primary.opacity(0.06))
        .clipShape(Capsule())
    }

    // MARK: - Friends Tab (Cross-Platform Secret Gist)

    /// Saves the fields. They only go to the server while sharing is on.
    private func applyShareSettings(shareTokens: Bool? = nil, shareBox: Bool? = nil, savesPAT: Bool = false) {
        store.updateFriendShareConfig(
            nickname: uiState.friendNicknameInput,
            shareTokens: shareTokens,
            shareBox: shareBox,
            token: savesPAT && !uiState.friendTokenInput.isEmpty ? uiState.friendTokenInput : nil
        )
        if store.state.friendShare.sharingEnabled {
            store.publishMyProfile()
        } else if savesPAT {
            store.friendStatusMessage = L("이 컴퓨터에 저장했어요.", "Saved on this computer.")
        }
    }

    private func shareButton(_ title: String, tint: Color, staysEnabled: Bool = false, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            Text(title)
                .font(.caption.weight(.semibold))
                .padding(.horizontal, 10)
                .padding(.vertical, 5)
                .background(tint.opacity(0.22))
                .foregroundStyle(tint)
                .clipShape(Capsule())
        }
        .buttonStyle(.plain)
        .disabled(store.isPublishingProfile && !staysEnabled)
    }

    /// What goes into my profile. Shown next to the start button, and under Setup while sharing is on.
    @ViewBuilder private var shareFields: some View {
        HStack(spacing: 6) {
            Text(L("닉네임", "Name"))
                .font(.caption)
                .frame(width: 44, alignment: .leading)
            TextField(L("트레이너", "Trainer"), text: $uiState.friendNicknameInput)
                .textFieldStyle(.roundedBorder)
                .font(.caption)
                .onSubmit { applyShareSettings() }
        }
        Toggle(
            L("보유 포켓몬 모두 보여주기 (끄면 활동 파티만)", "Show all my Pokémon (off: roaming party only)"),
            isOn: Binding(
                get: { store.state.friendShare.shareBox ?? !store.state.friendShare.sharingEnabled },
                set: { applyShareSettings(shareBox: $0) }
            )
        )
        .font(.caption2)
        Toggle(
            L("오늘 사용량과 성장에 반영된 토큰도 친구에게 공유", "Also share today's tokens and tokens counted for growth"),
            isOn: Binding(
                get: { store.state.friendShare.shareTokens },
                set: { applyShareSettings(shareTokens: $0) }
            )
        )
        .font(.caption2)
    }

    /// My profile leaves this Mac only after the start button. The code appears once friends can find me with it.
    @ViewBuilder private var shareControls: some View {
        let share = store.state.friendShare
        if share.sharingEnabled {
            if let ts = share.lastPublishedAt {
                HStack(spacing: 8) {
                    Text(share.friendCode)
                        .font(.system(.title3, design: .monospaced).weight(.bold))
                        .foregroundStyle(.teal)
                        .padding(.horizontal, 10)
                        .padding(.vertical, 4)
                        .background(Color.teal.opacity(0.14))
                        .clipShape(RoundedRectangle(cornerRadius: 8))
                        .textSelection(.enabled)
                    shareButton(L("코드 복사", "Copy Code"), tint: .teal) {
                        NSPasteboard.general.clearContents()
                        NSPasteboard.general.setString(share.friendCode, forType: .string)
                        store.friendStatusMessage = L("친구 코드(\(share.friendCode))를 복사했어요!", "Copied Friend Code (\(share.friendCode))!")
                    }
                    Spacer()
                    Text(Self.timeFormatter.string(from: Date(timeIntervalSince1970: ts)))
                        .font(.caption2)
                        .foregroundStyle(.secondary)
                }
            } else {
                Text(L("프로필이 서버에 올라가면 친구 코드가 여기에 나와요.", "Your Friend Code appears here once your profile is on the server."))
                    .font(.caption)
            }
            HStack(spacing: 8) {
                shareButton(store.isPublishingProfile ? L("올리는 중…", "Uploading…") : L("지금 갱신", "Sync Now"), tint: .accentColor) {
                    applyShareSettings(savesPAT: true)
                }
                shareButton(L("공유 중지", "Stop Sharing"), tint: .orange, staysEnabled: true) { store.stopSharing() }
                Spacer()
            }
            if share.shareBox == nil {
                Divider()
                Text(L("보유 포켓몬도 친구에게 모두 보여줄까요? 지금은 활동 파티만 보여요.", "Show friends all your Pokémon? They only see your roaming party now."))
                    .font(.caption)
                    .fixedSize(horizontal: false, vertical: true)
                HStack(spacing: 8) {
                    shareButton(L("모두 보여주기", "Show All"), tint: .teal) { applyShareSettings(shareBox: true) }
                    shareButton(L("파티만", "Party Only"), tint: .secondary) { applyShareSettings(shareBox: false) }
                    Spacer()
                }
            }
        } else {
            Text(L(
                "친구가 내 코드로 내 포켓몬을 부를 수 있게 해요. 시작하기 전에는 내 프로필을 보내지 않아요.",
                "Lets friends invite your Pokémon with your code. Your profile is not sent until you start."
            ))
            .font(.caption)
            .fixedSize(horizontal: false, vertical: true)
            Text(L(
                "보내는 것: 닉네임, 운영체제(macOS), 내 포켓몬(종, 레벨, 성별, 이로치, 폼), 도감과 이로치와 보유 수. 코드를 아는 사람은 누구나 볼 수 있고, 켜 두는 동안 바뀌면 자동으로 갱신돼요.",
                "What is sent: your name, your system (macOS), your Pokémon (species, level, gender, shiny, form), and your Pokédex, shiny, and owned counts. Anyone with the code can see it, and it updates by itself while sharing is on."
            ))
            .font(.caption2)
            .foregroundStyle(.secondary)
            .fixedSize(horizontal: false, vertical: true)
            shareFields
            HStack(spacing: 8) {
                shareButton(L("내 프로필 공유 시작", "Start Sharing My Profile"), tint: .teal) {
                    store.updateFriendShareConfig(nickname: uiState.friendNicknameInput, token: nil)
                    store.startSharing()
                }
                Spacer()
            }
            if share.lastPublishedAt != nil {
                Divider()
                Text(L(
                    "전에 올린 프로필이 서버에 남아 있어요. 비우면 닉네임과 파티가 서버에서 지워져요. 친구 앱에는 새로고침하기 전까지 보일 수 있어요.",
                    "A profile uploaded earlier is still on the server. Clearing it removes your name and party there. Friends may still see it until their app refreshes."
                ))
                .font(.caption2)
                .foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)
                if share.gistId != nil {
                    Text(L("예전에 Gist로 공유한 프로필은 GitHub에서 직접 지워 주세요.", "A profile you once shared as a Gist has to be deleted on GitHub."))
                        .font(.caption2)
                        .foregroundStyle(.secondary)
                        .fixedSize(horizontal: false, vertical: true)
                }
                HStack(spacing: 8) {
                    shareButton(store.isPublishingProfile ? L("비우는 중…", "Clearing…") : L("서버 프로필 비우기", "Clear Server Profile"), tint: .orange) {
                        store.clearSharedProfile()
                    }
                    Spacer()
                }
            }
        }
    }

    /// Shown while a profile under an earlier code is still waiting to be emptied.
    @ViewBuilder private var abandonedNotice: some View {
        if !store.state.friendShare.abandonedProfiles.isEmpty {
            Divider()
            Text(L(
                "클라우드 세이브를 불러오기 전에 쓰던 코드의 프로필이 아직 서버에 남아 있어요. 비워질 때까지 자동으로 다시 시도해요.",
                "The profile under the code you used before loading the cloud save is still on the server. Clearing it is tried again automatically until it works."
            ))
            .font(.caption2)
            .foregroundStyle(.secondary)
            .fixedSize(horizontal: false, vertical: true)
            HStack(spacing: 8) {
                shareButton(L("지금 다시 비우기", "Try Clearing Now"), tint: .orange) { store.emptyAbandonedProfiles() }
                Spacer()
            }
        }
    }

    private var friendsTab: some View {
        ScrollView {
            VStack(spacing: 10) {
                TradeCardsView(store: store, uiState: uiState)
                // 1. My Friend Code Card (Zero-Setup Cloudflare Sync)
                VStack(alignment: .leading, spacing: 8) {
                    HStack {
                        Text(L("🤝 내 프로필 공유", "🤝 Share My Profile"))
                            .font(.subheadline.weight(.semibold))
                        Spacer()
                        Button(uiState.showShareSetup ? L("접기", "Hide") : L("설정", "Setup")) {
                            uiState.showShareSetup.toggle()
                        }
                        .font(.caption)
                        .buttonStyle(.link)
                    }

                    shareControls
                    abandonedNotice

                    if uiState.showShareSetup {
                        VStack(alignment: .leading, spacing: 6) {
                            if store.state.friendShare.sharingEnabled { shareFields }

                            Divider().padding(.vertical, 2)

                            HStack(spacing: 4) {
                                Text(L("클라우드 PAT", "Cloud PAT"))
                                    .font(.caption2)
                                    .foregroundStyle(.secondary)
                                if uiState.showFriendToken {
                                    TextField(L("(선택) 클라우드 세이브용 GitHub PAT", "(Optional) GitHub PAT for Cloud Save"), text: $uiState.friendTokenInput)
                                        .textFieldStyle(.roundedBorder)
                                        .font(.caption)
                                } else {
                                    SecureField(L("(선택) 클라우드 세이브용 GitHub PAT", "(Optional) GitHub PAT for Cloud Save"), text: $uiState.friendTokenInput)
                                        .textFieldStyle(.roundedBorder)
                                        .font(.caption)
                                }
                                Button {
                                    uiState.showFriendToken.toggle()
                                } label: {
                                    Image(systemName: uiState.showFriendToken ? "eye.slash" : "eye")
                                        .font(.caption)
                                }
                                .buttonStyle(.borderless)
                                .help(uiState.showFriendToken ? L("토큰 숨기기", "Hide token") : L("토큰 표시 (오타 확인)", "Show token"))

                                Button {
                                    if let clip = NSPasteboard.general.string(forType: .string) {
                                        uiState.friendTokenInput = clip.trimmingCharacters(in: .whitespacesAndNewlines)
                                    }
                                } label: {
                                    Image(systemName: "doc.on.clipboard")
                                        .font(.caption)
                                }
                                .buttonStyle(.borderless)
                                .help(L("클립보드에서 붙여넣기", "Paste from clipboard"))

                                Button(L("저장", "Save")) { applyShareSettings(savesPAT: true) }
                                    .font(.caption)
                                    .controlSize(.small)
                            }
                            Text(L(
                                "※ 클라우드 PAT는 세이브 백업에만 씁니다. 친구 기능에는 필요 없어요.",
                                "* The Cloud PAT is only for save backups. Friends work without it."
                            ))
                                .font(.caption2)
                                .foregroundStyle(.secondary)
                        }
                    }

                    if let msg = store.friendStatusMessage {
                        Text(msg)
                            .font(.caption2)
                            .foregroundStyle(.teal)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                }
                .padding(10)
                .background(Color.secondary.opacity(0.08))
                .clipShape(RoundedRectangle(cornerRadius: 10))

                // 2. Add Friend Bar
                HStack(spacing: 5) {
                    TextField(L("6자리 친구 코드 또는 Gist 주소 입력", "Enter 6-char Friend Code or Gist URL"), text: $uiState.friendSourceInput)
                        .textFieldStyle(.roundedBorder)
                        .font(.caption)
                    Button {
                        if let clip = NSPasteboard.general.string(forType: .string) {
                            uiState.friendSourceInput = clip.trimmingCharacters(in: .whitespacesAndNewlines)
                        }
                    } label: {
                        Image(systemName: "doc.on.clipboard")
                            .font(.caption)
                    }
                    .buttonStyle(.borderless)
                    .help(L("클립보드에서 붙여넣기", "Paste from clipboard"))
                    Button(L("추가", "Add")) {
                        let input = uiState.friendSourceInput
                        uiState.friendSourceInput = ""
                        store.addFriend(sourceInput: input)
                    }
                    .font(.caption.weight(.semibold))
                    .buttonStyle(.borderedProminent)
                    .controlSize(.small)
                    .disabled(uiState.friendSourceInput.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)

                    Button {
                        store.refreshAllFriends()
                    } label: {
                        Image(systemName: "arrow.clockwise")
                    }
                    .buttonStyle(.borderless)
                    .disabled(store.isRefreshingFriends)
                    .help(L("친구 파티 전체 새로고침", "Refresh all friends"))
                }

                // 3. Friends List
                HStack {
                    Text(L("친구 \(store.state.friends.count)명", "Friends (\(store.state.friends.count))"))
                        .font(.caption)
                        .foregroundStyle(.secondary)
                    Spacer()
                    Text(L("바탕화면 놀러오기 \(store.visitingGuests.count) / \(GameStore.maxVisitingGuests)", "Visiting \(store.visitingGuests.count) / \(GameStore.maxVisitingGuests)"))
                        .font(.caption)
                        .foregroundStyle(.teal)
                }
                .padding(.horizontal, 4)

                if store.state.friends.isEmpty {
                    Text(L(
                        "친구의 6자리 코드를 입력하면 친구의 파티·도감을 구경하고 대표 포켓몬을 내 바탕화면으로 초대할 수 있어요. (기존 GitHub Gist 주소도 지원)",
                        "Enter a friend's 6-char Friend Code to view their party & invite their Lead Pokémon onto your desktop. (Legacy Gist URLs also supported.)"
                    ))
                        .font(.caption)
                        .foregroundStyle(.secondary)
                        .padding(12)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .background(Color.secondary.opacity(0.06))
                        .clipShape(RoundedRectangle(cornerRadius: 10))
                } else {
                    ForEach(store.state.friends) { friend in
                        friendCard(friend)
                    }
                }
            }
            .padding(.horizontal, 12)
            .padding(.bottom, 12)
        }
    }

    private func friendCard(_ friend: FriendEntry) -> some View {
        let prof = friend.cachedProfile
        return VStack(alignment: .leading, spacing: 6) {
            HStack(spacing: 6) {
                Text(prof?.nickname ?? L("불러오는 중…", "Loading…"))
                    .font(.subheadline.weight(.semibold))
                if let plat = prof?.platform {
                    Text(plat == "windows" ? "Windows" : "macOS")
                        .font(.caption2)
                        .padding(.horizontal, 5)
                        .padding(.vertical, 1)
                        .background(Color.accentColor.opacity(0.16))
                        .foregroundStyle(Color.accentColor)
                        .clipShape(Capsule())
                }
                Spacer()
                if let prof {
                    Button {
                        store.toggleFriendVisiting(friend.id)
                    } label: {
                        Text(friend.isVisiting ? L("돌려보내기", "Send Home") : L("놀러오기", "Invite"))
                            .font(.caption2.weight(.semibold))
                            .padding(.horizontal, 8)
                            .padding(.vertical, 3)
                            .background(friend.isVisiting ? Color.orange.opacity(0.22) : Color.teal.opacity(0.22))
                            .foregroundStyle(friend.isVisiting ? .orange : .teal)
                            .clipShape(Capsule())
                    }
                    .buttonStyle(.plain)
                    .disabled(prof.roaming.isEmpty)
                }
                Button {
                    store.refreshFriend(id: friend.id)
                } label: {
                    Image(systemName: "arrow.clockwise")
                        .font(.caption)
                }
                .buttonStyle(.borderless)
                .help(L("이 친구 새로고침", "Refresh friend"))

                Button {
                    store.removeFriend(friend.id)
                } label: {
                    Image(systemName: "trash")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                }
                .buttonStyle(.borderless)
                .help(L("친구 삭제", "Remove friend"))
            }

            if let prof {
                HStack(spacing: 8) {
                    Text(L("도감 \(prof.discoveredCount)종 · ✨ \(prof.shinyCount)종 · 보유 \(prof.totalOwned)마리", "Dex \(prof.discoveredCount) · ✨ \(prof.shinyCount) · Owned \(prof.totalOwned)"))
                        .font(.caption2)
                        .foregroundStyle(.secondary)
                    Spacer()
                    Text(Self.timeFormatter.string(from: Date(timeIntervalSince1970: prof.updatedAt)))
                        .font(.caption2)
                        .foregroundStyle(.secondary)
                }

                if let todayTok = prof.todayTokens {
                    let totalPart = prof.totalTokens.map { L(", 성장 반영 \(formatTokens($0))", ", for growth \(formatTokens($0))") } ?? ""
                    Text(L("⚡ 오늘 \(formatTokens(todayTok))\(totalPart)", "⚡ Today \(formatTokens(todayTok))\(totalPart)"))
                        .font(.caption2.monospacedDigit().weight(.medium))
                        .foregroundStyle(.orange)
                }

                if prof.roaming.isEmpty {
                    Text(L("활동 중인 포켓몬이 없습니다.", "No roaming Pokémon."))
                        .font(.caption2)
                        .foregroundStyle(.secondary)
                } else {
                    ScrollView(.horizontal, showsIndicators: false) {
                        HStack(spacing: 6) {
                            ForEach(Array(prof.roaming.enumerated()), id: \.offset) { idx, rpet in
                                Button {
                                    uiState.openDetail(PokemonDetail(speciesId: rpet.speciesId, friendPet: rpet, friendId: friend.id))
                                } label: {
                                    FriendPetCell(pet: rpet)
                                        .frame(width: 68)
                                        .background(idx == 0 && friend.isVisiting ? Color.teal.opacity(0.18) : Color.primary.opacity(0.05))
                                        .clipShape(RoundedRectangle(cornerRadius: 8))
                                        .contentShape(Rectangle())
                                }
                                .buttonStyle(.plain)
                            }
                        }
                    }
                }

                if prof.box != nil, prof.totalOwned > 0 {
                    Button {
                        uiState.friendBoxId = friend.id
                    } label: {
                        HStack(spacing: 3) {
                            Text(L("보유 포켓몬 모두 보기 (\(prof.totalOwned)마리)", "See all Pokémon (\(prof.totalOwned))"))
                            Image(systemName: "chevron.right")
                        }
                        .font(.caption.weight(.semibold))
                        .frame(maxWidth: .infinity)
                        .padding(.vertical, 5)
                        .background(Color.accentColor.opacity(0.14))
                        .foregroundStyle(Color.accentColor)
                        .clipShape(RoundedRectangle(cornerRadius: 8))
                        .contentShape(Rectangle())
                    }
                    .buttonStyle(.plain)
                } else if prof.hiddenCount > 0 {
                    Text(FriendProfile.hiddenNote(prof.hiddenCount, isShared: false))
                        .font(.caption2)
                        .foregroundStyle(.secondary)
                        .fixedSize(horizontal: false, vertical: true)
                }
            } else if let err = friend.lastError {
                Text(err)
                    .font(.caption2)
                    .foregroundStyle(.orange)
            }
        }
        .padding(10)
        .background(Color.secondary.opacity(0.08))
        .clipShape(RoundedRectangle(cornerRadius: 10))
    }

    // MARK: - Pokédex Tab

    private var dexTab: some View {
        let filtered = filteredDexSpecies
        let columns = Array(repeating: GridItem(.flexible(), spacing: 8), count: 4)

        return VStack(spacing: 8) {
            HStack(spacing: 8) {
                TextField(L("이름 또는 번호 검색 (예: 피카츄, 0025)", "Search name or # (e.g. Pikachu, 0025)"), text: $uiState.dexSearch)
                    .textFieldStyle(.roundedBorder)
                    .font(.caption)
            }
            .padding(.horizontal, 12)

            ScrollView(.horizontal, showsIndicators: false) {
                HStack(spacing: 6) {
                    genChip(gen: 0, title: L("전체", "All"))
                    ForEach(1...9, id: \.self) { g in
                        genChip(gen: g, title: L("\(g)세대", "Gen \(g)"))
                    }
                }
                .padding(.horizontal, 12)
            }

            HStack(spacing: 8) {
                let discoveredInFilter = filtered.filter { store.state.discoveredSpeciesIds.contains($0.id) }.count
                let seenOnlyInFilter = filtered.filter {
                    !store.state.discoveredSpeciesIds.contains($0.id) && store.state.seenSpeciesIds.contains($0.id)
                }.count
                HStack(spacing: 4) {
                    PokeballBadgeView(caught: true, size: 12)
                    Text("\(discoveredInFilter) / \(filtered.count)")
                        .font(.caption.monospacedDigit())
                        .foregroundStyle(.secondary)
                }
                if seenOnlyInFilter > 0 {
                    HStack(spacing: 3) {
                        PokeballBadgeView(caught: false, size: 12)
                        Text("\(seenOnlyInFilter)")
                            .font(.caption.monospacedDigit())
                            .foregroundStyle(.secondary)
                    }
                    .help(L("친구에게서 본 포켓몬 (미포획)", "Seen with a friend (not caught)"))
                }
                Spacer()
                Text("✨ \(store.state.discoveredShinyIds.count)")
                    .font(.caption.monospacedDigit())
                    .foregroundStyle(.orange)
            }
            .padding(.horizontal, 14)

            ScrollView {
                LazyVGrid(columns: columns, spacing: 8) {
                    ForEach(filtered) { sp in
                        let discovered = store.state.discoveredSpeciesIds.contains(sp.id)
                        let seenOnly = !discovered && store.state.seenSpeciesIds.contains(sp.id)
                        let shinyFound = store.state.discoveredShinyIds.contains(sp.id)
                        let nameText = (discovered || seenOnly) ? sp.displayName : "???"
                        let nameColor: Color = discovered ? .primary : .secondary
                        let cardBg: Color = discovered
                            ? Color.accentColor.opacity(0.08)
                            : Color.secondary.opacity(0.06)
                        Button {
                            uiState.openDetail(PokemonDetail(speciesId: sp.id))
                        } label: {
                            VStack(spacing: 4) {
                                ZStack(alignment: .topTrailing) {
                                    PokemonThumbnailView(
                                        species: sp,
                                        isShiny: shinyFound,
                                        size: 46,
                                        dimmed: !(discovered || seenOnly)
                                    )
                                    .opacity(seenOnly ? 0.62 : 1.0)
                                    HStack(spacing: 2) {
                                        if shinyFound {
                                            Text("✨")
                                                .font(.system(size: 9))
                                        }
                                        if discovered || seenOnly {
                                            PokeballBadgeView(caught: discovered, size: 11)
                                        }
                                    }
                                }
                                Text("#\(sp.dex)")
                                    .font(.system(size: 9, design: .monospaced))
                                    .foregroundStyle(.secondary)
                                Text(nameText)
                                    .font(.caption2.weight(.medium))
                                    .lineLimit(1)
                                    .foregroundStyle(nameColor)
                            }
                            .frame(maxWidth: .infinity)
                            .padding(.vertical, 6)
                            .padding(.horizontal, 4)
                            .background(cardBg)
                            .clipShape(RoundedRectangle(cornerRadius: 8))
                            .contentShape(Rectangle())
                        }
                        .buttonStyle(.plain)
                        .help(seenOnly ? L("친구에게서 본 포켓몬 (미포획)", "Seen with a friend (not caught)") : "")
                    }
                }
                .padding(.horizontal, 12)
                .padding(.bottom, 12)
            }
        }
    }

    private func genChip(gen: Int, title: String) -> some View {
        Button {
            uiState.selectedGen = gen
        } label: {
            Text(title)
                .font(.caption2.weight(.semibold))
                .padding(.horizontal, 8)
                .padding(.vertical, 4)
                .background(uiState.selectedGen == gen ? Color.accentColor : Color.secondary.opacity(0.14))
                .foregroundStyle(uiState.selectedGen == gen ? .white : .primary)
                .clipShape(Capsule())
        }
        .buttonStyle(.plain)
    }

    private var filteredDexSpecies: [PokemonSpecies] {
        let q = uiState.dexSearch.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
        return PokemonCatalog.shared.allSpecies.filter { sp in
            if uiState.selectedGen != 0 && sp.generation != uiState.selectedGen { return false }
            if q.isEmpty { return true }
            return sp.nameKo.lowercased().contains(q)
                || sp.nameEn.lowercased().contains(q)
                || sp.dex.contains(q)
                || String(sp.id) == q
        }
    }

    // MARK: - Settings Tab

    private var settingsTab: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 14) {
                if uiState.showsPace {
                    VStack(alignment: .leading, spacing: 8) {
                        Text(L("성장 페이스", "Growth Pacing"))
                            .font(.subheadline.weight(.semibold))

                        Picker(L("진행 배율", "Pace"), selection: Binding(
                            get: { store.state.settings.growthPace },
                            set: { val in store.updateSettings { $0.growthPace = val } }
                        )) {
                            Text(L("0.5x (초장기전)", "0.5x (Slow)")).tag(0.5)
                            Text(L("1.0x (묵직함 · 기본)", "1.0x (Default)")).tag(1.0)
                            Text(L("1.5x (적당함)", "1.5x (Moderate)")).tag(1.5)
                            Text(L("2.5x (쾌속)", "2.5x (Fast)")).tag(2.5)
                        }
                        .font(.caption)

                        Text(L(
                            "기본 1배에서 시간당 1,200 EP, 토큰 100만 개당 450 EP를 얻어요. 선택한 배율은 부화와 레벨업에 모두 적용돼요.",
                            "At 1x, earn 1,200 EP per hour and 450 EP per million tokens. Pace applies to both hatching and leveling."
                        ))
                            .font(.caption2)
                            .foregroundStyle(.secondary)
                    }
                    .padding(12)
                    .background(Color.secondary.opacity(0.08))
                    .clipShape(RoundedRectangle(cornerRadius: 10))
                }

                VStack(alignment: .leading, spacing: 8) {
                    Text(L("언어 / Language", "Language / 언어"))
                        .font(.subheadline.weight(.semibold))
                    Picker("", selection: Binding(
                        get: { store.state.settings.language },
                        set: { val in store.updateSettings { $0.language = val } }
                    )) {
                        ForEach(AppLanguage.allCases) { lang in
                            Text(lang.displayLabel).tag(lang)
                        }
                    }
                    .pickerStyle(.segmented)
                }
                .padding(12)
                .background(Color.secondary.opacity(0.08))
                .clipShape(RoundedRectangle(cornerRadius: 10))

                VStack(alignment: .leading, spacing: 10) {
                    Text(L("화면 표시", "Display"))
                        .font(.subheadline.weight(.semibold))

                    HStack {
                        Text(L("도트 크기: \(String(format: "%.1fx", store.state.settings.spriteScale))", "Sprite Scale: \(String(format: "%.1fx", store.state.settings.spriteScale))"))
                            .font(.caption)
                        Spacer()
                        Slider(
                            value: Binding(
                                get: { store.state.settings.spriteScale },
                                set: { val in store.updateSettings { $0.spriteScale = val } }
                            ),
                            in: 1.5...3.0,
                            step: 0.25
                        )
                        .frame(width: 170)
                    }

                    HStack {
                        Text(L("이동 속도: \(String(format: "%.1fx", store.state.settings.walkSpeed))", "Walk Speed: \(String(format: "%.1fx", store.state.settings.walkSpeed))"))
                            .font(.caption)
                        Spacer()
                        Slider(
                            value: Binding(
                                get: { store.state.settings.walkSpeed },
                                set: { val in store.updateSettings { $0.walkSpeed = val } }
                            ),
                            in: 0.5...2.0,
                            step: 0.25
                        )
                        .frame(width: 170)
                    }

                    Stepper(
                        L("바탕화면 최대 마릿수: \(store.state.settings.maxRoamingCount)마리", "Max Roaming Pokémon: \(store.state.settings.maxRoamingCount)"),
                        value: Binding(
                            get: { store.state.settings.maxRoamingCount },
                            set: { val in store.updateSettings { $0.maxRoamingCount = val } }
                        ),
                        in: 1...30
                    )
                    .font(.caption)

                    Toggle(L("마우스 근처에 오면 반응 (♥ + 깡총)", "React to cursor nearby (♥ + Hop)"), isOn: Binding(
                        get: { store.state.settings.mouseReactionEnabled },
                        set: { val in store.updateSettings { $0.mouseReactionEnabled = val } }
                    ))
                    .font(.caption)

                    Toggle(L("마우스 올리면 이름·레벨 표시", "Show name & level on hover"), isOn: Binding(
                        get: { store.state.settings.showNameLabelsOnHover },
                        set: { val in store.updateSettings { $0.showNameLabelsOnHover = val } }
                    ))
                    .font(.caption)

                    Toggle(L("멀티 모니터 전체 돌아다니기", "Roam across all monitors"), isOn: Binding(
                        get: { store.state.settings.showAcrossAllScreens },
                        set: { val in store.updateSettings { $0.showAcrossAllScreens = val } }
                    ))
                    .font(.caption)

                    Toggle(L("항상 앱 창 위에 표시 (기본: 바탕화면만)", "Always on top of windows (default: desktop only)"), isOn: Binding(
                        get: { store.state.settings.alwaysOnTop },
                        set: { val in store.updateSettings { $0.alwaysOnTop = val } }
                    ))
                    .font(.caption)

                    Toggle(L("부화·진화 직접 눌러서 연출 보기 (경험치 무손실)", "Watch Hatch & Evolution ceremonies manually (zero XP loss)"), isOn: Binding(
                        get: { store.state.settings.manualHatchAndEvo },
                        set: { val in store.updateSettings { $0.manualHatchAndEvo = val } }
                    ))
                    .font(.caption)
                }
                .padding(12)
                .background(Color.secondary.opacity(0.08))
                .clipShape(RoundedRectangle(cornerRadius: 10))

                MiniGameSettingsCard(store: store)
                #if DEBUG
                MiniGameDebugCard(store: store)
                #endif

                VStack(alignment: .leading, spacing: 6) {
                    Text(L("단축키 & 프라이버시", "Shortcuts & Privacy"))
                        .font(.subheadline.weight(.semibold))
                    Text(L("• 보스 키 (전체 숨기기/보이기): ⌘ + ⌥ + ⇧ + P", "• Boss Key (hide/show all): ⌘ + ⌥ + ⇧ + P"))
                        .font(.caption)
                    Text(L(
                        "• 모든 토큰 통계는 로컬 파일만 읽기 전용으로 확인하며 외부 서버로 전송하지 않습니다. 스프라이트만 GitHub(PMDCollab)에서 캐시합니다.",
                        "• Token stats are scanned read-only from local logs and never sent to any server. Only sprites are cached from GitHub (PMDCollab)."
                    ))
                        .font(.caption2)
                        .foregroundStyle(.secondary)
                }
                .padding(12)
                .background(Color.secondary.opacity(0.08))
                .clipShape(RoundedRectangle(cornerRadius: 10))

                VStack(alignment: .leading, spacing: 8) {
                    HStack {
                        Text(L("☁️ 클라우드 세이브 동기화 (macOS ↔ Windows)", "☁️ Cloud Save Sync (macOS ↔ Windows)"))
                            .font(.subheadline.weight(.semibold))
                        Spacer()
                        if let ts = store.state.friendShare.lastCloudSyncAt {
                            Text(Self.timeFormatter.string(from: Date(timeIntervalSince1970: ts)))
                                .font(.caption2)
                                .foregroundStyle(.secondary)
                        }
                    }
                    Text(L(
                        "친구 공유 Gist와 분리된 전용 비공개 Gist(pokeroam_save.json)에 포켓몬·도감·코인·알 진행도를 백업합니다. 다른 PC에서 같은 GitHub 토큰으로 불러오면 로컬 토큰 기준선과 화면 설정은 유지한 채 이어할 수 있어요.",
                        "Backs up Pokémon, Pokédex, coins, and egg progress to a separate private Gist (pokeroam_save.json). Pull on another PC with the same GitHub token to continue seamlessly."
                    ))
                        .font(.caption2)
                        .foregroundStyle(.secondary)

                    HStack(spacing: 8) {
                        Button {
                            store.pushCloudSave()
                        } label: {
                            Text(store.isCloudSyncing ? L("동기화 중…", "Syncing…") : L("☁️ 클라우드에 백업", "☁️ Push Backup"))
                                .font(.caption.weight(.semibold))
                                .padding(.horizontal, 10)
                                .padding(.vertical, 5)
                                .background(Color.accentColor.opacity(0.22))
                                .foregroundStyle(Color.accentColor)
                                .clipShape(Capsule())
                        }
                        .buttonStyle(.plain)
                        .disabled(store.isCloudSyncing)

                        Button {
                            store.pullCloudSave()
                        } label: {
                            Text(L("⬇️ 클라우드에서 불러오기", "⬇️ Pull Backup"))
                                .font(.caption.weight(.semibold))
                                .padding(.horizontal, 10)
                                .padding(.vertical, 5)
                                .background(Color.teal.opacity(0.22))
                                .foregroundStyle(.teal)
                                .clipShape(Capsule())
                        }
                        .buttonStyle(.plain)
                        .disabled(store.isCloudSyncing)
                    }

                    if let msg = store.cloudSyncMessage {
                        Text(msg)
                            .font(.caption2)
                            .foregroundStyle(.teal)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                }
                .padding(12)
                .background(Color.secondary.opacity(0.08))
                .clipShape(RoundedRectangle(cornerRadius: 10))

                HStack {
                    Spacer()
                    Button(role: .destructive) {
                        store.saveNow()
                        NSApp.terminate(nil)
                    } label: {
                        Text(L("PokeRoam 종료", "Quit PokeRoam"))
                    }
                    .buttonStyle(.bordered)
                }
            }
            .padding(.horizontal, 12)
            .padding(.bottom, 12)
        }
    }

    // MARK: - Formatters

    private func formatTokens(_ count: Int64) -> String {
        if count >= 1_000_000_000 {
            return String(format: "%.2fB", Double(count) / 1_000_000_000.0)
        } else if count >= 1_000_000 {
            return String(format: "%.1fM", Double(count) / 1_000_000.0)
        } else if count >= 1_000 {
            return String(format: "%.1fK", Double(count) / 1_000.0)
        }
        return "\(count)"
    }

    private func formatEP(_ ep: Double) -> String {
        if ep >= 1_000 {
            return String(format: "%.1fK", ep / 1_000.0)
        }
        return "\(Int(ep))"
    }

    private func colorFromHex(_ hex: UInt32) -> Color {
        let r = Double((hex >> 16) & 0xFF) / 255.0
        let g = Double((hex >> 8) & 0xFF) / 255.0
        let b = Double(hex & 0xFF) / 255.0
        return Color(red: r, green: g, blue: b)
    }

    private static let timeFormatter: DateFormatter = {
        let df = DateFormatter()
        df.dateFormat = "HH:mm"
        return df
    }()
}
