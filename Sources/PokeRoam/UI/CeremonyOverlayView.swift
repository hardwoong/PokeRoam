import AppKit
import SwiftUI

/// Full-popover Pokémon-style Hatch & Evolution ceremony animation overlay.
struct CeremonyOverlayView: View {
    let payload: CeremonyPayload
    let startedAt: Date
    let onDismiss: () -> Void

    var body: some View {
        TimelineView(.animation(minimumInterval: 1.0 / 30.0)) { context in
            let elapsed = max(0, context.date.timeIntervalSince(startedAt))
            ZStack {
                Color.black.opacity(0.84)
                    .ignoresSafeArea()

                switch payload {
                case .hatch(let pet, let species, let coinBonus):
                    hatchContent(pet: pet, species: species, coinBonus: coinBonus, t: elapsed)
                case .evolution(let pet, let oldSp, let newSp, let coinBonus):
                    evolutionContent(pet: pet, oldSpecies: oldSp, newSpecies: newSp, coinBonus: coinBonus, t: elapsed)
                }
            }
        }
    }

    // MARK: - Hatch Ceremony (0~1.35s wobble -> 1.35~1.7s flash -> 1.7s+ reveal)

    @ViewBuilder
    private func hatchContent(pet: OwnedPokemon, species: PokemonSpecies, coinBonus: Int, t: TimeInterval) -> some View {
        let isRevealed = t >= 1.55
        let flashAlpha: Double = {
            if t < 1.30 { return 0 }
            if t < 1.55 { return (t - 1.30) / 0.25 }
            if t < 1.95 { return max(0, 1.0 - (t - 1.55) / 0.40) }
            return 0
        }()

        ZStack {
            VStack(spacing: 14) {
                if !isRevealed {
                    Text(L("어라…? 알의 상태가…!", "Oh? The Egg is hatching!"))
                        .font(.headline.weight(.bold))
                        .foregroundStyle(.white)

                    // Accelerating egg wobble
                    let freq = 7.0 + t * 8.0
                    let amp = 10.0 + min(t * 7.0, 9.0)
                    let angle = sin(t * freq) * amp
                    let scale = 1.0 + max(0, (t - 0.9) * 0.25)

                    ZStack {
                        Circle()
                            .fill(Color.yellow.opacity(0.18 + min(t * 0.16, 0.25)))
                            .frame(width: 120, height: 120)
                            .blur(radius: 10)
                        ItemSpriteView(kind: .pokemonEgg, size: 84)
                            .rotationEffect(.degrees(angle))
                            .scaleEffect(scale)
                    }
                    .frame(height: 130)

                    Text(L("두근두근…", "Crack… crack…"))
                        .font(.caption)
                        .foregroundStyle(.white.opacity(0.75))
                } else {
                    let popT = min(1.0, (t - 1.55) / 0.35)
                    let popScale = 0.72 + 0.28 * (1.0 - pow(1.0 - popT, 3))
                    let rarityColor = Color(
                        red: Double((species.rarity.badgeColorHex >> 16) & 0xFF) / 255.0,
                        green: Double((species.rarity.badgeColorHex >> 8) & 0xFF) / 255.0,
                        blue: Double(species.rarity.badgeColorHex & 0xFF) / 255.0
                    )

                    Text(pet.isShiny ? L("✨ 와!! 이로치 포켓몬 탄생!", "✨ WHOA!! A Shiny Pokémon hatched!") : L("🎉 알에서 부화했어요!", "🎉 It hatched!"))
                        .font(.headline.weight(.bold))
                        .foregroundStyle(pet.isShiny ? .yellow : .white)

                    ZStack {
                        Circle()
                            .fill(rarityColor.opacity(0.28))
                            .frame(width: 136, height: 136)
                            .blur(radius: 12)
                        Circle()
                            .stroke(pet.isShiny ? Color.yellow.opacity(0.8) : rarityColor.opacity(0.7), lineWidth: 2)
                            .frame(width: 112, height: 112)
                        PokemonThumbnailView(
                            species: species,
                            isShiny: pet.isShiny,
                            size: 88,
                            animated: true
                        )
                        .scaleEffect(popScale)
                    }
                    .frame(height: 136)

                    VStack(spacing: 6) {
                        HStack(spacing: 6) {
                            Text(species.displayName)
                                .font(.title3.weight(.bold))
                                .foregroundStyle(.white)
                            if pet.gender != .genderless {
                                Text(pet.gender.symbol)
                                    .font(.subheadline.weight(.bold))
                                    .foregroundStyle(pet.gender == .male ? .blue : .pink)
                            }
                            if pet.isShiny {
                                Text("✨")
                            }
                        }

                        HStack(spacing: 6) {
                            Text(species.rarity.label)
                                .font(.caption.weight(.bold))
                                .padding(.horizontal, 8)
                                .padding(.vertical, 2)
                                .background(rarityColor.opacity(0.28))
                                .foregroundStyle(rarityColor)
                                .clipShape(Capsule())
                            Text(pet.nature.displayName)
                                .font(.caption.weight(.semibold))
                                .padding(.horizontal, 8)
                                .padding(.vertical, 2)
                                .background(Color.white.opacity(0.14))
                                .foregroundStyle(.white)
                                .clipShape(Capsule())
                            Text("Lv.\(pet.level)")
                                .font(.caption.monospacedDigit().weight(.semibold))
                                .padding(.horizontal, 8)
                                .padding(.vertical, 2)
                                .background(Color.green.opacity(0.24))
                                .foregroundStyle(.green)
                                .clipShape(Capsule())
                        }

                        Text(L("모으령의 코인 +🪙\(coinBonus) 획득!", "Earned +🪙\(coinBonus) Gimmighoul Coins!"))
                            .font(.caption)
                            .foregroundStyle(.orange)
                            .padding(.top, 2)
                    }

                    Button {
                        onDismiss()
                    } label: {
                        Text(L("반가워! (확인)", "Welcome! (OK)"))
                            .font(.subheadline.weight(.bold))
                            .padding(.horizontal, 24)
                            .padding(.vertical, 8)
                            .background(Color.accentColor)
                            .foregroundStyle(.white)
                            .clipShape(Capsule())
                    }
                    .buttonStyle(.plain)
                    .padding(.top, 6)
                }
            }
            .padding(24)

            if flashAlpha > 0.01 {
                Color.white.opacity(flashAlpha)
                    .ignoresSafeArea()
                    .allowsHitTesting(false)
            }
        }
    }

    // MARK: - Evolution Ceremony (0~1.85s accelerating blink -> 1.85~2.2s flash -> 2.2s+ reveal)

    @ViewBuilder
    private func evolutionContent(
        pet: OwnedPokemon,
        oldSpecies: PokemonSpecies,
        newSpecies: PokemonSpecies,
        coinBonus: Int,
        t: TimeInterval
    ) -> some View {
        let isRevealed = t >= 2.05
        let flashAlpha: Double = {
            if t < 1.80 { return 0 }
            if t < 2.05 { return (t - 1.80) / 0.25 }
            if t < 2.45 { return max(0, 1.0 - (t - 2.05) / 0.40) }
            return 0
        }()

        ZStack {
            VStack(spacing: 14) {
                if !isRevealed {
                    Text(L("어라…? \(oldSpecies.nameKo)의 상태가…!", "What? \(oldSpecies.nameEn) is evolving!"))
                        .font(.headline.weight(.bold))
                        .foregroundStyle(.white)

                    // Classic accelerating alternating blink between old and new species
                    let phase = Int((t * t * 7.5 + t * 3.0).rounded(.down))
                    let showNew = (phase % 2) == 1
                    let glowScale = 0.92 + 0.14 * sin(t * 14.0)

                    ZStack {
                        Circle()
                            .fill(Color.cyan.opacity(0.24 + min(t * 0.15, 0.3)))
                            .frame(width: 130, height: 130)
                            .blur(radius: 14)
                            .scaleEffect(glowScale)

                        if showNew {
                            PokemonThumbnailView(
                                species: newSpecies,
                                isShiny: pet.isShiny,
                                size: 86,
                                animated: true
                            )
                            .brightness(0.45)
                        } else {
                            PokemonThumbnailView(
                                species: oldSpecies,
                                isShiny: pet.isShiny,
                                size: 86,
                                animated: true
                            )
                            .brightness(0.35)
                        }
                    }
                    .frame(height: 136)

                    Text("✨ ✨ ✨")
                        .font(.subheadline)
                        .foregroundStyle(.cyan)
                } else {
                    let popT = min(1.0, (t - 2.05) / 0.35)
                    let popScale = 0.72 + 0.28 * (1.0 - pow(1.0 - popT, 3))

                    Text(L("✨ 진화 완료!", "✨ Evolution Complete!"))
                        .font(.headline.weight(.bold))
                        .foregroundStyle(.yellow)

                    ZStack {
                        Circle()
                            .fill(Color.yellow.opacity(0.25))
                            .frame(width: 140, height: 140)
                            .blur(radius: 14)
                        Circle()
                            .stroke(Color.yellow.opacity(0.75), lineWidth: 2)
                            .frame(width: 114, height: 114)
                        PokemonThumbnailView(
                            species: newSpecies,
                            isShiny: pet.isShiny,
                            size: 92,
                            animated: true
                        )
                        .scaleEffect(popScale)
                    }
                    .frame(height: 140)

                    VStack(spacing: 5) {
                        Text(L(
                            "축하합니다! \(oldSpecies.nameKo)은(는)\n\(newSpecies.nameKo)(으)로 진화했다!",
                            "Congratulations! \(oldSpecies.nameEn)\nevolved into \(newSpecies.nameEn)!"
                        ))
                        .font(.subheadline.weight(.bold))
                        .multilineTextAlignment(.center)
                        .foregroundStyle(.white)

                        Text(L("모으령의 코인 +🪙\(coinBonus) 획득!", "Earned +🪙\(coinBonus) Gimmighoul Coins!"))
                            .font(.caption)
                            .foregroundStyle(.orange)
                            .padding(.top, 2)
                    }

                    Button {
                        onDismiss()
                    } label: {
                        Text(L("멋지다! (확인)", "Awesome! (OK)"))
                            .font(.subheadline.weight(.bold))
                            .padding(.horizontal, 24)
                            .padding(.vertical, 8)
                            .background(Color.accentColor)
                            .foregroundStyle(.white)
                            .clipShape(Capsule())
                    }
                    .buttonStyle(.plain)
                    .padding(.top, 6)
                }
            }
            .padding(24)

            if flashAlpha > 0.01 {
                Color.white.opacity(flashAlpha)
                    .ignoresSafeArea()
                    .allowsHitTesting(false)
            }
        }
    }
}
