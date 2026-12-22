import SwiftUI

/// Opened with the book button next to the title. One section is unfolded at a time.
struct GuideView: View {
    @ObservedObject var uiState: PopoverUIState

    var body: some View {
        VStack(spacing: 0) {
            HStack {
                Button {
                    uiState.showsGuide = false
                } label: {
                    HStack(spacing: 3) {
                        Image(systemName: "chevron.left")
                        Text(L("뒤로", "Back"))
                    }
                    .font(.caption.weight(.semibold))
                    .padding(.vertical, 4)
                    .padding(.trailing, 8)
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .foregroundStyle(Color.accentColor)
                .keyboardShortcut(.cancelAction)
                Spacer()
                Button {
                    NSWorkspace.shared.open(GuideBook.webURL)
                } label: {
                    HStack(spacing: 3) {
                        Text(L("웹에서 크게 보기", "Read on the web"))
                        Image(systemName: "arrow.up.right")
                    }
                    .font(.caption2)
                    .padding(.vertical, 4)
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .foregroundStyle(.secondary)
            }
            .overlay { Text(L("가이드", "Guide")).font(.subheadline.weight(.semibold)) }
            .padding(.horizontal, 14)
            .padding(.vertical, 8)

            ScrollViewReader { reader in
                ScrollView {
                    VStack(spacing: 6) {
                        ForEach(GuideBook.sections) { section in
                            card(section).id(section.id)
                        }
                    }
                    .padding(.horizontal, 12)
                    .padding(.bottom, 12)
                }
                .onChange(of: uiState.guideSection) { _, opened in
                    if let opened { reader.scrollTo(opened, anchor: .top) }
                }
            }
        }
    }

    private func card(_ section: GuideSection) -> some View {
        let isOpen = uiState.guideSection == section.id
        return VStack(alignment: .leading, spacing: 0) {
            Button {
                uiState.guideSection = isOpen ? nil : section.id
            } label: {
                HStack(spacing: 10) {
                    EvoItemSpriteView(slug: section.icon, size: 24)
                    VStack(alignment: .leading, spacing: 1) {
                        Text(section.title).font(.caption.weight(.semibold))
                        Text(section.summary).font(.caption2).foregroundStyle(.secondary)
                    }
                    Spacer()
                    Image(systemName: "chevron.right")
                        .font(.caption2.weight(.semibold))
                        .foregroundStyle(.secondary)
                        .rotationEffect(.degrees(isOpen ? 90 : 0))
                }
                .padding(.horizontal, 12)
                .padding(.vertical, 8)
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .accessibilityValue(isOpen ? L("펼침", "Expanded") : L("접힘", "Collapsed"))

            if isOpen {
                VStack(alignment: .leading, spacing: 9) {
                    ForEach(Array(section.macItems.enumerated()), id: \.offset) { row($0.element) }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(.horizontal, 12)
                .padding(.top, 2)
                .padding(.bottom, 12)
            }
        }
        .background(Color.secondary.opacity(0.08))
        .clipShape(RoundedRectangle(cornerRadius: 10))
    }

    @ViewBuilder
    private func row(_ item: GuideSection.Item) -> some View {
        if item.live == "expeditions" {
            expeditions
        } else if let text = item.text {
            HStack(alignment: .top, spacing: 10) {
                if let image = item.image { picture(image).frame(width: 68, height: 68) }
                VStack(alignment: .leading, spacing: 2) {
                    if let value = item.value {
                        Text(text).font(.caption.weight(.semibold))
                        paragraph(value).foregroundStyle(.secondary)
                    } else {
                        paragraph(text)
                    }
                }
            }
        } else if let image = item.image {
            picture(image).padding(.top, 2)
        }
    }

    /// The texts mark important words with `**`.
    private func paragraph(_ text: String) -> some View {
        let options = AttributedString.MarkdownParsingOptions(interpretedSyntax: .inlineOnlyPreservingWhitespace)
        return Text((try? AttributedString(markdown: text, options: options)) ?? AttributedString(text))
            .font(.caption)
            .fixedSize(horizontal: false, vertical: true)
    }

    @ViewBuilder
    private func picture(_ name: String) -> some View {
        if let image = GuideBook.picture(name) {
            Image(nsImage: image).resizable().scaledToFit().clipShape(RoundedRectangle(cornerRadius: 8))
        }
    }

    private var expeditions: some View {
        VStack(spacing: 5) {
            ForEach(ExpeditionDestination.all) { dest in
                HStack(spacing: 8) {
                    EvoItemSpriteView(slug: dest.spriteSlug, size: 18)
                    Text(dest.displayName).font(.caption.weight(.semibold))
                    Text(dest.types.map(\.label).joined(separator: ", ")).font(.caption2).foregroundStyle(.secondary)
                    Spacer(minLength: 4)
                    Text(L("\(dest.durationLabel), \(dest.minCoins)~\(dest.maxCoins)코인", "\(dest.durationLabel), \(dest.minCoins) to \(dest.maxCoins)"))
                        .font(.caption2.monospacedDigit())
                        .foregroundStyle(.secondary)
                }
                .lineLimit(1)
            }
        }
    }
}
