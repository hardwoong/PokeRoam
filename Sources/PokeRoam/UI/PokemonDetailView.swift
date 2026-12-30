import SwiftUI

/// A page opened from the Pokédex (species only), from the party list (with one owned Pokémon),
/// or from a friend's list (with the looks of the friend's Pokémon).
struct PokemonDetail: Hashable {
    let speciesId: Int
    var petId: UUID? = nil
    var friendPet: FriendRoamingPet? = nil
    var friendId: UUID? = nil
}

struct PokemonDetailView: View {
    @ObservedObject var store: GameStore
    @ObservedObject var uiState: PopoverUIState
    let detail: PokemonDetail

    private enum Knowledge { case caught, seen, unknown }

    private var pet: OwnedPokemon? { store.state.owned.first { $0.id == detail.petId } }

    /// Follows the owned Pokémon if it evolves while its page is open.
    private var species: PokemonSpecies? { PokemonCatalog.shared.species(id: pet?.speciesId ?? detail.speciesId) }

    private func knowledge(_ id: Int) -> Knowledge {
        if store.state.discoveredSpeciesIds.contains(id) { return .caught }
        return store.state.seenSpeciesIds.contains(id) ? .seen : .unknown
    }

    var body: some View {
        VStack(spacing: 0) {
            HStack {
                PageBackButton { uiState.closeDetail() }
                Spacer()
            }
            .padding(.horizontal, 14)
            .padding(.vertical, 8)

            if let species {
                ScrollView {
                    VStack(spacing: 10) {
                        hero(species)
                        if let pet {
                            PetCareCard(store: store, uiState: uiState, pet: pet, species: species)
                            petCard(pet)
                        }
                        if let want = detail.friendPet, let friend = store.state.friends.first(where: { $0.id == detail.friendId }) {
                            TradeRequestButton(store: store, uiState: uiState, friend: friend, want: want)
                        }
                        entryCard(species)
                        evolutionCard(species)
                        expeditionCard(species)
                    }
                    .padding(.horizontal, 12)
                    .padding(.bottom, 12)
                }
                .id(detail)
            } else {
                Spacer()
            }
        }
    }

    // MARK: Top

    private func hero(_ species: PokemonSpecies) -> some View {
        let known = knowledge(species.id)
        let tint = color(species.types.first?.colorHex ?? 0x888888)
        let friendPet = detail.friendPet
        let form = pet?.activeSpecialForm ?? friendPet?.activeFormId.flatMap { species.specialForm(id: $0) }
        let gender = pet?.gender ?? friendPet?.gender ?? .genderless
        let canShowShiny = pet == nil && friendPet == nil && store.state.discoveredShinyIds.contains(species.id)
        let shiny = pet?.isShiny ?? friendPet?.isShiny ?? (canShowShiny && uiState.detailShowsShiny)
        return HStack(spacing: 14) {
            if known == .unknown {
                PokemonSilhouetteView(species: species, size: 92).pictureCard(tint)
            } else {
                PokemonFlipCard(species: species, isShiny: shiny, specialForm: form, tint: tint)
            }

            VStack(alignment: .leading, spacing: 5) {
                HStack(spacing: 5) {
                    Text("#\(species.dex)  \(L("\(species.generation)세대", "Gen \(species.generation)"))")
                        .font(.caption.monospacedDigit())
                        .foregroundStyle(.secondary)
                    if known != .unknown { PokeballBadgeView(caught: known == .caught, size: 12) }
                }
                HStack(spacing: 5) {
                    Text(known == .unknown ? "???" : (pet?.displayName ?? form?.displayName(for: species) ?? species.displayName))
                        .font(.title3.weight(.bold))
                        .lineLimit(1)
                        .minimumScaleFactor(0.7)
                    if known != .unknown, gender != .genderless {
                        Text(gender.symbol)
                            .font(.subheadline.weight(.bold))
                            .foregroundStyle(gender == .male ? .blue : .pink)
                    }
                    if shiny { Text("✨").font(.caption) }
                }
                if known != .unknown, let genus = PokedexText.of(species.id)?.genus {
                    Text(genus)
                        .font(.caption)
                        .foregroundStyle(.secondary)
                }
                HStack(spacing: 5) {
                    ForEach(species.types, id: \.self) { type in
                        chip(type.label, color(type.colorHex), filled: true)
                    }
                    chip(species.rarity.label, color(species.rarity.badgeColorHex))
                }
                if canShowShiny {
                    Button {
                        uiState.detailShowsShiny.toggle()
                    } label: {
                        chip(uiState.detailShowsShiny ? L("일반 모습 보기", "Show normal") : L("✨ 이로치 보기", "✨ Show shiny"), .orange)
                    }
                    .buttonStyle(.plain)
                }
            }
            Spacer(minLength: 0)
        }
        .padding(12)
        .background(LinearGradient(
            colors: [tint.opacity(0.22), tint.opacity(0.06)], startPoint: .topLeading, endPoint: .bottomTrailing
        ))
        .clipShape(RoundedRectangle(cornerRadius: 12))
    }

    // MARK: My Pokémon

    private func petCard(_ pet: OwnedPokemon) -> some View {
        card(L("나와 함께한 기록", "Our Journey")) {
            VStack(alignment: .leading, spacing: 4) {
                HStack {
                    Text("Lv.\(pet.level)")
                        .font(.subheadline.monospacedDigit().weight(.bold))
                    Spacer()
                    Text(pet.level >= 100
                        ? L("최고 레벨 달성", "Max level reached")
                        : L("다음 레벨까지 \(expToNext(pet)) EP", "\(expToNext(pet)) EP to next level"))
                        .font(.caption2.monospacedDigit())
                        .foregroundStyle(.secondary)
                }
                ProgressView(value: pet.levelProgress).progressViewStyle(.linear).tint(.green)
            }
            if let evo = pet.autoEvolutionDisplay {
                VStack(alignment: .leading, spacing: 4) {
                    HStack {
                        Text(L("다음 진화", "Next evolution"))
                        Spacer()
                        Text(pet.isHoldingEverstone ? L("진화 잠금", "Evo Locked") : evo.label)
                            .monospacedDigit()
                            .foregroundStyle(pet.isHoldingEverstone ? .orange : .secondary)
                    }
                    .font(.caption2)
                    ProgressView(value: evo.progress).progressViewStyle(.linear)
                        .tint(pet.isHoldingEverstone ? .gray : (evo.tintKind == .friendship ? .pink : (evo.tintKind == .walk ? .teal : .accentColor)))
                }
            }
            LazyVGrid(columns: Array(repeating: GridItem(.flexible(), spacing: 8), count: 2), spacing: 8) {
                fact(L("성격", "Nature"), pet.nature.displayName)
                fact(L("친밀도", "Bond"), "\(Int(pet.friendship))%")
                fact(L("함께 걸은 걸음", "Steps walked"), L("\(pet.stepsWalked.formatted())걸음", "\(pet.stepsWalked.formatted())"))
                fact(L("태어난 날", "Hatched"), "\(birthday(pet.hatchedAt)) (\(daysTogether(pet.hatchedAt)))")
            }
        }
    }

    private func expToNext(_ pet: OwnedPokemon) -> String {
        let goal = PokemonCatalog.shared.epThreshold(for: pet.speciesId, level: pet.level + 1)
        return Int(max(0, goal - pet.growthEP).rounded(.up)).formatted()
    }

    private func birthday(_ date: Date) -> String {
        date.formatted(.dateTime.month().day().locale(Locale(identifier: L("ko_KR", "en_US"))))
    }

    /// The day it hatched counts as day 1.
    private func daysTogether(_ date: Date) -> String {
        let calendar = Calendar.current
        let days = calendar.dateComponents([.day], from: calendar.startOfDay(for: date), to: calendar.startOfDay(for: Date())).day ?? 0
        return L("\(max(0, days) + 1)일째", "day \(max(0, days) + 1)")
    }

    // MARK: Pokédex entry

    @ViewBuilder
    private func entryCard(_ species: PokemonSpecies) -> some View {
        let known = knowledge(species.id)
        card(L("도감 설명", "Pokédex Entry")) {
            if known == .caught, let entry = PokedexText.of(species.id) {
                Text(entry.text)
                    .font(.callout)
                    .fixedSize(horizontal: false, vertical: true)
                LazyVGrid(columns: Array(repeating: GridItem(.flexible(), spacing: 8), count: 2), spacing: 8) {
                    fact(L("키", "Height"), entry.heightLabel)
                    fact(L("몸무게", "Weight"), entry.weightLabel)
                }
            } else {
                Text(known == .seen
                    ? L("친구에게서 본 포켓몬이에요. 직접 만나면 설명이 열려요.", "Seen with a friend. Meet one yourself to read its entry.")
                    : L("아직 만나지 못한 포켓몬이에요. 알에서 태어나거나 진화하면 도감이 채워져요.", "Not met yet. Hatch or evolve one to fill in its entry."))
                    .font(.caption)
                    .foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
    }

    // MARK: Evolution

    @ViewBuilder
    private func evolutionCard(_ species: PokemonSpecies) -> some View {
        let root = PokemonCatalog.shared.lineRoot(of: species)
        card(L("진화", "Evolution")) {
            if root.evolutions.isEmpty {
                Text(L("진화하지 않는 포켓몬이에요.", "Does not evolve."))
                    .font(.caption)
                    .foregroundStyle(.secondary)
            } else {
                evolutionBranch(root, condition: nil, current: species.id)
                    .frame(maxWidth: .infinity)
            }
        }
    }

    /// One species, then an arrow, then everything it can become.
    private func evolutionBranch(_ species: PokemonSpecies, condition: String?, current: Int) -> AnyView {
        let next = species.evolutions.compactMap { evo in
            PokemonCatalog.shared.species(id: evo.toId).map { (evo: evo, species: $0) }
        }
        return AnyView(HStack(spacing: 4) {
            evolutionCell(species, condition: condition, current: current)
            if !next.isEmpty {
                Image(systemName: "chevron.right")
                    .font(.system(size: 9, weight: .bold))
                    .foregroundStyle(.tertiary)
                if next.count > 3 {
                    LazyVGrid(columns: Array(repeating: GridItem(.flexible(), spacing: 4), count: 3), spacing: 6) {
                        ForEach(next, id: \.evo.id) { evolutionCell($0.species, condition: $0.evo.conditionLabel, current: current) }
                    }
                } else {
                    VStack(spacing: 6) {
                        ForEach(next, id: \.evo.id) { evolutionBranch($0.species, condition: $0.evo.conditionLabel, current: current) }
                    }
                }
            }
        })
    }

    private func evolutionCell(_ species: PokemonSpecies, condition: String?, current: Int) -> some View {
        let known = knowledge(species.id)
        let isCurrent = species.id == current
        return Button {
            uiState.openDetail(PokemonDetail(speciesId: species.id))
        } label: {
            VStack(spacing: 2) {
                if known == .unknown {
                    PokemonSilhouetteView(species: species, size: 40)
                } else {
                    PokemonThumbnailView(species: species, isShiny: false, size: 40)
                }
                Text(known == .unknown ? "???" : species.displayName)
                    .font(.caption2.weight(isCurrent ? .bold : .medium))
                if let condition {
                    Text(species.evolvesFrom.map(GameStore.evolvesWhenTraded.contains) == true ? L("교환, 연결의 끈", "Trade, Linking Cord") : condition)
                        .font(.system(size: 9.5))
                        .foregroundStyle(.secondary)
                }
            }
            .lineLimit(1)
            .minimumScaleFactor(0.7)
            .frame(width: 80)
            .padding(.vertical, 5)
            .background(isCurrent ? Color.accentColor.opacity(0.16) : Color.clear)
            .clipShape(RoundedRectangle(cornerRadius: 8))
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .allowsHitTesting(!isCurrent)
    }

    // MARK: Expeditions

    private func expeditionCard(_ species: PokemonSpecies) -> some View {
        card(L("유리한 탐험지", "Good Expeditions")) {
            HStack(spacing: 6) {
                ForEach(ExpeditionDestination.all.filter { $0.matches(species) }) { dest in
                    HStack(spacing: 4) {
                        EvoItemSpriteView(slug: dest.spriteSlug, size: 16)
                        Text(dest.displayName).font(.caption2.weight(.medium))
                    }
                    .padding(.horizontal, 8)
                    .padding(.vertical, 4)
                    .background(Color.secondary.opacity(0.12))
                    .clipShape(Capsule())
                }
            }
        }
    }

    // MARK: Pieces

    private func card<Content: View>(_ title: String, @ViewBuilder content: () -> Content) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(title).font(.caption.weight(.semibold)).foregroundStyle(.secondary)
            content()
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(12)
        .background(Color.secondary.opacity(0.08))
        .clipShape(RoundedRectangle(cornerRadius: 10))
    }

    private func fact(_ title: String, _ value: String) -> some View {
        VStack(alignment: .leading, spacing: 1) {
            Text(title).font(.caption2).foregroundStyle(.secondary)
            Text(value).font(.caption.weight(.semibold)).lineLimit(1).minimumScaleFactor(0.8)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    private func chip(_ text: String, _ tint: Color, filled: Bool = false) -> some View {
        Text(text)
            .font(.caption2.weight(.semibold))
            .padding(.horizontal, 7)
            .padding(.vertical, 2)
            .background(tint.opacity(filled ? 1 : 0.20))
            .foregroundStyle(filled ? .white : tint)
            .clipShape(Capsule())
    }

    private func color(_ hex: UInt32) -> Color {
        Color(red: Double((hex >> 16) & 0xFF) / 255, green: Double((hex >> 8) & 0xFF) / 255, blue: Double(hex & 0xFF) / 255)
    }
}

private extension View {
    func pictureCard(_ tint: Color) -> some View {
        frame(width: 112, height: 112)
            .background(tint.opacity(0.20))
            .clipShape(RoundedRectangle(cornerRadius: 12))
    }
}

/// Which side of the card is up, and the official artwork on its back.
@MainActor
final class FlipCardState: ObservableObject {
    @Published var showsArtwork: Bool
    @Published private(set) var artwork: NSImage?
    @Published private(set) var failed = false
    /// Goes up to load again after a failure.
    @Published private(set) var attempt = 0

    init(showsArtwork: Bool = false) {
        self.showsArtwork = showsArtwork
    }

    func turn() {
        if failed { attempt += 1 }
        showsArtwork.toggle()
    }

    func load(species: PokemonSpecies, isShiny: Bool, specialForm: PokemonSpecialForm?) async {
        artwork = nil
        failed = false
        let picture = await SpriteManager.shared.officialArtwork(species: species, isShiny: isShiny, specialForm: specialForm)
        guard !Task.isCancelled else { return }
        artwork = picture
        failed = picture == nil
    }
}

/// The picture of a detail page. It starts with the pixel art, and a click turns it over like a card
/// to show the official artwork on the back.
struct PokemonFlipCard: View {
    let species: PokemonSpecies
    let isShiny: Bool
    let specialForm: PokemonSpecialForm?
    let tint: Color
    @StateObject var state = FlipCardState()
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    var body: some View {
        Button {
            withAnimation(reduceMotion ? nil : .easeInOut(duration: 0.45)) { state.turn() }
        } label: {
            CardTurn(
                angle: state.showsArtwork ? 180 : 0,
                front: PokemonPortraitView(species: species, isShiny: isShiny, specialForm: specialForm, size: 92).pictureCard(tint),
                back: back.pictureCard(tint)
            )
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .overlay(alignment: .bottomTrailing) {
            Image(systemName: "arrow.triangle.2.circlepath")
                .font(.system(size: 9, weight: .bold))
                .foregroundStyle(.secondary)
                .padding(6)
                .allowsHitTesting(false)
                .accessibilityHidden(true)
        }
        .help(L("눌러서 뒤집기", "Click to turn over"))
        .accessibilityLabel(state.showsArtwork ? L("공식 일러스트", "Official artwork") : L("도트 그림", "Pixel art"))
        .task(id: "\(species.id)-\(isShiny)-\(specialForm?.formId ?? "")-\(state.attempt)") {
            await state.load(species: species, isShiny: isShiny, specialForm: specialForm)
        }
    }

    @ViewBuilder
    private var back: some View {
        if let artwork = state.artwork {
            Image(nsImage: artwork)
                .resizable()
                .interpolation(.high)
                .scaledToFit()
                .frame(width: 104, height: 104)
        } else if state.failed {
            Text(L("그림이 없거나\n받지 못했어요", "No artwork,\nor no internet"))
                .font(.caption2)
                .foregroundStyle(.secondary)
                .multilineTextAlignment(.center)
        } else {
            ProgressView().controlSize(.small)
        }
    }
}

/// Two sides of a card. Only the one facing the viewer is visible while it turns.
struct CardTurn<Front: View, Back: View>: View, Animatable {
    var angle: Double
    let front: Front
    let back: Back

    nonisolated var animatableData: Double {
        get { angle }
        set { angle = newValue }
    }

    var body: some View {
        ZStack {
            front.opacity(angle < 90 ? 1 : 0)
            back.scaleEffect(x: -1).opacity(angle < 90 ? 0 : 1)
        }
        .rotation3DEffect(.degrees(angle), axis: (x: 0, y: 1, z: 0), perspective: 0.4)
    }
}

/// Large moving picture.
struct PokemonPortraitView: View {
    let species: PokemonSpecies
    let isShiny: Bool
    let specialForm: PokemonSpecialForm?
    let size: CGFloat

    @ObservedObject private var cache = ThumbnailCache.shared

    var body: some View {
        Group {
            if let anim = cache.portrait(for: species, isShiny: isShiny, specialForm: specialForm) {
                OpenTimeline(interval: 0.08) { date in
                    if let frame = anim.frame(at: date.timeIntervalSinceReferenceDate) {
                        Image(nsImage: frame)
                            .interpolation(.none)
                            .resizable()
                            .scaledToFit()
                    }
                }
            } else {
                ProgressView().controlSize(.small)
            }
        }
        .frame(width: size, height: size)
        .task(id: "\(species.id)-\(isShiny)-\(specialForm?.formId ?? "")") {
            cache.loadAnimatedIfNeeded(species: species, isShiny: isShiny, specialForm: specialForm)
        }
    }
}

/// Shape only, for Pokémon that have not been met yet.
struct PokemonSilhouetteView: View {
    let species: PokemonSpecies
    var size: CGFloat = 40

    @ObservedObject private var cache = ThumbnailCache.shared

    var body: some View {
        Group {
            if let image = cache.image(for: species, isShiny: false) {
                Image(nsImage: image)
                    .renderingMode(.template)
                    .interpolation(.none)
                    .resizable()
                    .scaledToFit()
                    .foregroundStyle(Color.primary.opacity(0.45))
            } else {
                Text("?").font(.title3).foregroundStyle(.secondary)
            }
        }
        .frame(width: size, height: size)
        .task(id: species.id) { cache.loadIfNeeded(species: species, isShiny: false) }
    }
}
