import AppKit
import SwiftUI

// MARK: - Games tab

struct MiniGamesTab: View {
    @ObservedObject var store: GameStore
    @ObservedObject var uiState: PopoverUIState
    @ObservedObject private var games = MiniGameManager.shared

    private var party: [OwnedPokemon] { store.roamingPokemon }

    private var player: OwnedPokemon? {
        party.first(where: { $0.id == uiState.selectedGamePetId }) ?? party.first
    }

    private var isHidden: Bool { store.state.settings.isHiddenByBossKey }
    private var canPlay: Bool { player != nil && !isHidden && games.activeGame == nil && !games.isStarting }

    var body: some View {
        ScrollView {
            VStack(spacing: 12) {
                playerCard
                gameCard(
                    slug: "oran-berry", tint: .pink, title: MiniGameKind.berry.label,
                    how: L("좌우로 끌어서 떨어지는 열매를 받아요. 썩은 열매는 피하세요.", "Drag left and right to catch berries. Avoid rotten ones."),
                    reward: L("최대 \(MiniGameConfig.berryMaxCoins)", "up to \(MiniGameConfig.berryMaxCoins)"),
                    record: best("berry").map { L("최고 \($0)점", "Best \($0) pts") },
                    button: L("시작", "Play")
                ) { start(.berry) }
                gameCard(
                    slug: "quick-claw", tint: .blue, title: MiniGameKind.race.label,
                    how: L("Space로 점프하고 Esc로 종료해요. 장애물 위에서 점프 정점에 닿으면 가속해요.", "Press Space to jump and Esc to quit. Time jumps to boost."),
                    reward: L("최대 \(MiniGameConfig.raceRewards[0])", "up to \(MiniGameConfig.raceRewards[0])"),
                    // Preserve the original 4/3 scores for first and second place.
                    record: best("race").map { L("최고 \(5 - $0)등", "Best #\(5 - $0)") },
                    button: L("시작", "Play")
                ) { start(.race) }
                gameCard(
                    slug: "good-rod", tint: .teal, title: L("낚시", "Fishing"),
                    how: L("연못에 포켓몬을 끌어다 놓고, !가 뜨면 클릭하세요.", "Drop a Pokémon on the pond and click when ! appears."),
                    reward: L("틈틈이", "idle"),
                    record: catches > 0 ? L("\(catches)번 낚음", "\(catches) catches") : nil,
                    button: games.isPondOpen ? L("치우기", "Close") : L("연못 열기", "Open Pond")
                ) {
                    if games.isPondOpen { games.closePond() } else { games.openPond() }
                }
            }
            .padding(.horizontal, 12)
            .padding(.bottom, 12)
        }
    }

    private func best(_ key: String) -> Int? {
        store.state.miniGameStats.records[key].flatMap { $0.best > 0 ? $0.best : nil }
    }

    private var catches: Int { store.state.miniGameStats.records["fishing.bite"]?.success ?? 0 }

    private func start(_ kind: MiniGameKind) {
        guard let player else { return }
        games.startGame(kind, petId: player.id)
    }

    // MARK: Player

    private var playerCard: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack(spacing: 6) {
                Text(L("출전 포켓몬", "Your Player"))
                    .font(.subheadline.weight(.semibold))
                if let player {
                    Text(player.displayName)
                        .font(.caption)
                        .foregroundStyle(.secondary)
                        .lineLimit(1)
                }
                Spacer()
                let rate = store.activeGameRatePercent
                if rate < 100 {
                    Text(L("오늘 보상 \(rate)%", "Today \(rate)%"))
                        .font(.system(size: 9.5, weight: .semibold))
                        .padding(.horizontal, 5)
                        .padding(.vertical, 1.5)
                        .background(Color.orange.opacity(0.18))
                        .foregroundStyle(.orange)
                        .clipShape(Capsule())
                        .help(L(
                            "하루 기본 보상 60개까지 100%, 120개까지 50%, 이후 10%. 소수점은 오늘 안에 누적돼요. 낚시와 돌발 이벤트는 그대로예요.",
                            "Daily base coins 1–60 pay 100%, 61–120 pay 50%, then 10%. Fractions carry until midnight. Fishing and events are unaffected."
                        ))
                }
            }
            if party.isEmpty || isHidden {
                Text(isHidden
                    ? L("보스 키로 숨기는 동안에는 놀 수 없어요.", "Not available while hidden by the boss key.")
                    : L("바탕화면에 나와 있는 포켓몬이 있어야 놀 수 있어요.", "Send a Pokémon out to the desktop to play."))
                    .font(.caption2)
                    .foregroundStyle(.secondary)
            } else {
                LazyVGrid(columns: [GridItem(.adaptive(minimum: 40), spacing: 6)], alignment: .leading, spacing: 6) {
                    ForEach(party) { pet in petChip(pet) }
                }
            }
        }
        .padding(12)
        .background(Color.secondary.opacity(0.08))
        .clipShape(RoundedRectangle(cornerRadius: 10))
    }

    @ViewBuilder
    private func petChip(_ pet: OwnedPokemon) -> some View {
        if let sp = PokemonCatalog.shared.species(id: pet.speciesId) {
            let picked = pet.id == player?.id
            Button {
                uiState.selectedGamePetId = pet.id
            } label: {
                PokemonThumbnailView(species: sp, isShiny: pet.isShiny, specialForm: pet.activeSpecialForm, size: 32)
                    .padding(4)
                    .background(picked ? Color.teal.opacity(0.24) : Color.secondary.opacity(0.10))
                    .overlay(
                        RoundedRectangle(cornerRadius: 8)
                            .stroke(picked ? Color.teal : Color.clear, lineWidth: 1)
                    )
                    .clipShape(RoundedRectangle(cornerRadius: 8))
            }
            .buttonStyle(.plain)
            .help(pet.displayName)
        }
    }

    // MARK: Game rows

    private func gameCard(
        slug: String, tint: Color, title: String, how: String, reward: String, record: String?,
        button: String, action: @escaping () -> Void
    ) -> some View {
        HStack(spacing: 10) {
            EvoItemSpriteView(slug: slug, size: 30)
                .frame(width: 42, height: 42)
                .background(tint.opacity(0.14))
                .clipShape(RoundedRectangle(cornerRadius: 8))
            VStack(alignment: .leading, spacing: 3) {
                Text(title)
                    .font(.subheadline.weight(.semibold))
                Text(how)
                    .font(.caption2)
                    .foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)
                HStack(spacing: 3) {
                    ItemSpriteView(kind: .gimmighoulCoin, size: 11)
                    Text(reward)
                    if let record {
                        Text(record)
                            .foregroundStyle(tint)
                            .padding(.leading, 6)
                    }
                }
                .font(.caption2.weight(.semibold))
            }
            Spacer(minLength: 4)
            Button(action: action) {
                Text(button)
                    .font(.caption.weight(.semibold))
                    .padding(.horizontal, 11)
                    .padding(.vertical, 5)
                    .background(tint.opacity(0.24))
                    .clipShape(Capsule())
                    .contentShape(Capsule())
            }
            .buttonStyle(.plain)
            .disabled(!canPlay)
            .opacity(canPlay ? 1 : 0.45)
        }
        .padding(12)
        .background(Color.secondary.opacity(0.08))
        .clipShape(RoundedRectangle(cornerRadius: 10))
    }
}

// MARK: - Settings tab section

struct MiniGameSettingsCard: View {
    @ObservedObject var store: GameStore

    private var settings: MiniGameSettings { store.state.settings.miniGames }

    /// Small segmented control on the right, in proportion to the caption-sized rows around it.
    private func compactPicker<T: Hashable, Options: View>(
        _ title: String, selection: Binding<T>, @ViewBuilder options: () -> Options
    ) -> some View {
        HStack {
            Text(title).font(.caption)
            Spacer()
            Picker(title, selection: selection, content: options)
                .pickerStyle(.segmented)
                .labelsHidden()
                .controlSize(.small)
                .frame(width: 168)
        }
    }

    private func bind<T>(_ path: WritableKeyPath<MiniGameSettings, T>) -> Binding<T> {
        Binding(
            get: { store.state.settings.miniGames[keyPath: path] },
            set: { value in store.updateSettings { $0.miniGames[keyPath: path] = value } }
        )
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text(L("돌발 이벤트 & 미니게임", "Desktop Events & Mini-games"))
                .font(.subheadline.weight(.semibold))

            Toggle(L("바탕화면 돌발 이벤트", "Random desktop events"), isOn: bind(\.eventsEnabled))
                .font(.caption)

            if settings.eventsEnabled {
                VStack(alignment: .leading, spacing: 6) {
                    ForEach(DesktopEventKind.allCases) { kind in
                        Toggle(kind.label, isOn: Binding(
                            get: { !store.state.settings.miniGames.disabledEvents.contains(kind.rawValue) },
                            set: { on in store.updateSettings { $0.miniGames.setEnabled(kind, on) } }
                        ))
                        .font(.caption)
                    }
                }
                .padding(.leading, 16)

                compactPicker(L("발생 빈도", "Frequency"), selection: bind(\.frequency)) {
                    ForEach(EventFrequency.allCases) { Text($0.label).tag($0) }
                }
            }

            compactPicker(L("난이도", "Difficulty"), selection: bind(\.difficulty)) {
                ForEach(MiniGameDifficulty.allCases) { Text($0.label).tag($0) }
            }

            Toggle(L("효과음", "Sound effects"), isOn: bind(\.soundEnabled))
                .font(.caption)
            Toggle(L("동전과 반짝임 이펙트", "Coin and sparkle effects"), isOn: bind(\.effectsEnabled))
                .font(.caption)

            let visitor = store.state.miniGameStats.successRate(prefix: "visitor")
            if visitor.shown > 0 {
                Text(L(
                    "지금까지 방문객 \(visitor.shown)마리 중 \(visitor.success)마리를 찾았어요 (\(visitor.success * 100 / visitor.shown)%)",
                    "Spotted \(visitor.success) of \(visitor.shown) visitors so far (\(visitor.success * 100 / visitor.shown)%)"
                ))
                .font(.caption2)
                .foregroundStyle(.secondary)
            }
        }
        .padding(12)
        .background(Color.secondary.opacity(0.08))
        .clipShape(RoundedRectangle(cornerRadius: 10))
    }
}

#if DEBUG
// MARK: - Developer panel (debug builds only)

struct MiniGameDebugCard: View {
    @ObservedObject var store: GameStore

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text("🛠 이벤트 강제 실행 (개발 빌드)")
                .font(.subheadline.weight(.semibold))
            row("방문객") {
                ForEach(VisitorTier.allCases) { tier in
                    button(tier.label) { events?.start(.visitor, tier: tier) }
                }
            }
            row("메타몽") {
                ForEach(DittoTell.allCases, id: \.self) { tell in
                    button(tell.rawValue) { events?.start(.ditto, tell: tell) }
                }
            }
            row("기타") {
                button("잠만보") { events?.start(.snorlax) }
                button("열기구") { events?.start(.balloon) }
                button("+100코인") { store.state.coins += 100 }
            }
            row("입질") {
                ForEach(FishingCatch.allCases, id: \.self) { result in
                    button(result.rawValue) {
                        MiniGameManager.shared.fishing?.forceBite(now: CACurrentMediaTime(), result: result)
                    }
                }
            }
            Text("이벤트는 2초 뒤에 나타납니다. 입질은 포켓몬이 연못에 앉아 있을 때만 됩니다.")
                .font(.caption2)
                .foregroundStyle(.secondary)
        }
        .padding(12)
        .background(Color.purple.opacity(0.10))
        .clipShape(RoundedRectangle(cornerRadius: 10))
    }

    private var events: EventManager? { MiniGameManager.shared.events }

    private func row<Content: View>(_ title: String, @ViewBuilder _ content: () -> Content) -> some View {
        HStack(spacing: 4) {
            Text(title).font(.caption2).frame(width: 40, alignment: .leading)
            content()
        }
    }

    /// Two seconds to close the popover and look at the desktop.
    private func button(_ title: String, _ action: @escaping () -> Void) -> some View {
        Button(title) {
            DispatchQueue.main.asyncAfter(deadline: .now() + 2, execute: action)
        }
        .font(.system(size: 9.5))
        .buttonStyle(.bordered)
        .controlSize(.mini)
    }
}
#endif
