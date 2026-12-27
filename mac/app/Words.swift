// The app's own texts in eight languages. words.tsv has one row per text and one column per language.
import SwiftUI

enum Words {
    static let languages = [("en", "English"), ("es", "Español"), ("pt", "Português"), ("de", "Deutsch"), ("it", "Italiano"), ("fr", "Français"), ("tr", "Türkçe"), ("hi", "हिन्दी")]
    private static let rows: [[String]] = Bundle.main.url(forResource: "words", withExtension: "tsv").flatMap { try? String(contentsOf: $0, encoding: .utf8) }?
        .split(separator: "\n").map { $0.replacingOccurrences(of: "\\n", with: "\n").components(separatedBy: "\t") } ?? []
    private static let find = Dictionary(rows.map { ($0[0], $0) }, uniquingKeysWith: { first, _ in first })
    /// Texts with gaps, such as "Uploading {0} of {1} files", as patterns that recognise what the engine says.
    private static let patterns: [(NSRegularExpression, [String])] = rows.filter { $0[0].contains("{0}") }.compactMap { row in
        let pattern = NSRegularExpression.escapedPattern(for: row[0]).replacingOccurrences(of: #"\\\{\d\\?\}"#, with: "(.+)", options: .regularExpression)
        return (try? NSRegularExpression(pattern: "^\(pattern)$")).map { ($0, row) }
    }

    /// Picked on the first start; nil until then.
    static var chosen: String? { UserDefaults.standard.string(forKey: "language") }
    static var suggested: String { Locale.preferredLanguages.map { String($0.prefix(2)) }.first { code in languages.contains { $0.0 == code } } ?? "en" }
    static var current: String { chosen ?? suggested }
    static var locale: Locale { Locale(identifier: ["pt": "pt_BR", "hi": "hi_IN@numbers=latn"][current] ?? current) }

    static func say(_ text: String, _ values: [String]) -> String {
        let column = languages.firstIndex { $0.0 == current } ?? 0
        var said = find[text].flatMap { $0.indices.contains(column) ? $0[column] : nil } ?? text
        for (i, value) in values.enumerated() { said = said.replacingOccurrences(of: "{\(i)}", with: value) }
        return said
    }
    /// What the backup engine reports is in English, and is translated here.
    static func engine(_ text: String) -> String {
        if find[text] != nil { return say(text, []) }
        for (pattern, row) in patterns {
            guard let hit = pattern.firstMatch(in: text, range: NSRange(text.startIndex..., in: text)) else { continue }
            return say(row[0], (1..<hit.numberOfRanges).compactMap { Range(hit.range(at: $0), in: text).map { String(text[$0]) } })
        }
        return text
    }
}

func t(_ text: String, _ values: String...) -> String { Words.say(text, values) }

/// The very first screen.
struct LanguagePicker: View {
    let look: Look
    let done: (String) -> Void
    var body: some View {
        VStack(spacing: 22) {
            picture("icon-app", "png").resizable().frame(width: 112, height: 112).clipShape(RoundedRectangle(cornerRadius: 26, style: .continuous)).shadow(color: .black.opacity(0.3), radius: 18, y: 10).accessibilityHidden(true)
            Text(t("Choose your language")).font(.display(32)).multilineTextAlignment(.center)
            LazyVGrid(columns: [GridItem(.flexible(), spacing: 12), GridItem(.flexible())], spacing: 12) {
                ForEach(Words.languages.sorted { a, b in a.0 == Words.current && b.0 != Words.current }, id: \.0) { code, name in
                    Button { done(code) } label: { Text(name).frame(maxWidth: .infinity) }.buttonStyle(Pill(look: look, quiet: code != Words.current))
                }
            }
            Text(t("You can change it later in Settings.")).font(.system(size: 13)).foregroundStyle(look.muted)
        }
        .padding(.horizontal, 34).foregroundStyle(look.ink)
    }
}
