// My Attic for Mac: a small window around the backup tool. Connect the iPhone, press one button.
import SwiftUI
import AppKit

struct Event: Decodable {
    struct Report: Decodable { let messages: Int, chats: Int, files: Int, size: Int64, never_on_phone: Int }
    let step: String, text: String
    let percent: Double?, code: String?, passcode: Bool?, report: Report?
}

@MainActor
final class Backup: ObservableObject {
    enum Phase { case ready, running, done, problem }
    static let steps = [("disk", "Open the disk", "externaldrive.fill"), ("phone", "Copy from iPhone", "iphone"),
                        ("read", "Find what’s new", "bubble.left.and.text.bubble.right.fill"), ("upload", "Send to Google Drive", "icloud.and.arrow.up.fill")]

    @Published var phase = Phase.ready
    @Published var step = ""
    @Published var text = ""
    @Published var percent: Double?
    @Published var code = ""
    @Published var needsPasscode = false
    @Published var report: Event.Report?
    @Published var askPassword = false
    private var process: Process?
    private var activity: NSObjectProtocol?

    private var engine: URL {
        FileManager.default.homeDirectoryForCurrentUser.appending(path: "Library/Application Support/WA Backup/engine")
    }
    private var support: URL { engine.deletingLastPathComponent() }
    @Published var automatic = false

    /// The background helper leaves a small file when the iPhone and the disk are both connected.
    func startIfAsked() {
        let request = support.appending(path: "start-now")
        guard FileManager.default.fileExists(atPath: request.path) else { return }
        try? FileManager.default.removeItem(at: request)
        if phase != .running { NSApp.activate(ignoringOtherApps: true); start() }
    }
    func readAutomatic() { automatic = helper("status") == "on" }
    func setAutomatic(_ on: Bool) { _ = helper(on ? "on" : "off"); readAutomatic() }
    private func helper(_ action: String) -> String {
        let task = Process(), output = Pipe()
        task.executableURL = URL(filePath: "/bin/zsh")
        task.arguments = [engine.appending(path: "auto_start.sh").path, action]
        task.standardOutput = output
        task.standardError = FileHandle.nullDevice
        guard (try? task.run()) != nil else { return "" }
        task.waitUntilExit()
        return String(decoding: output.fileHandleForReading.readDataToEndOfFile(), as: UTF8.self).trimmingCharacters(in: .whitespacesAndNewlines)
    }
    var installed: Bool { FileManager.default.isExecutableFile(atPath: engine.appending(path: ".venv/bin/python").path) }

    func start(_ arguments: [String] = ["run"], input: String? = nil) {
        guard process == nil else { return }
        guard installed else { return fail("The backup tool is not installed yet. Run install.sh from the project folder.", "") }
        phase = .running; step = ""; percent = nil; code = ""; report = nil; needsPasscode = false
        text = input == nil ? "Starting" : "Unlock the iPhone and enter its passcode when it asks"
        let task = Process(), output = Pipe(), feed = Pipe()
        task.executableURL = engine.appending(path: ".venv/bin/python")
        task.arguments = ["-u", engine.appending(path: "wa_backup.py").path] + arguments + ["--json"]
        task.currentDirectoryURL = engine
        var environment = ProcessInfo.processInfo.environment
        environment["PATH"] = "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
        environment["PYTHONUTF8"] = "1"
        task.environment = environment
        task.standardOutput = output
        task.standardError = FileHandle.nullDevice
        task.standardInput = feed
        activity = ProcessInfo.processInfo.beginActivity(options: [.userInitiated, .idleSystemSleepDisabled], reason: "Backing up")
        do { try task.run() } catch { return fail("The backup tool could not start: \(error.localizedDescription)", "") }
        process = task
        if let input { feed.fileHandleForWriting.write(Data((input + "\n").utf8)) }
        try? feed.fileHandleForWriting.close()
        Task {
            do {
                for try await line in output.fileHandleForReading.bytes.lines {
                    if let event = try? JSONDecoder().decode(Event.self, from: Data(line.utf8)) { receive(event) }
                }
            } catch {}
            task.waitUntilExit()
            process = nil
            if let activity { ProcessInfo.processInfo.endActivity(activity) }
            if phase == .running { fail("The backup stopped before it was finished. Press the button to continue.", "") }
        }
    }

    func stop() { process?.interrupt() }

    private func fail(_ message: String, _ reason: String) { phase = .problem; text = message; code = reason; needsPasscode = false }

    private func receive(_ event: Event) {
        switch event.step {
        case "problem": fail(event.text, event.code ?? "")
        case "password": phase = .ready; start()
        case "done": phase = .done; text = event.text; report = event.report
        default:
            step = event.step; text = event.text; percent = event.percent
            needsPasscode = event.passcode ?? false
        }
    }
}

/// The same three looks as the phone app.
struct Look {
    let ink, muted, paper, accent, onAccent: Color
    let dark: Bool

    static let names = [("sky", "Blue sky"), ("water", "Clear water"), ("cloud", "Iridescent")]
    static func named(_ name: String, dark: Bool) -> Look {
        func c(_ hex: UInt32) -> Color { Color(red: Double(hex >> 16 & 255) / 255, green: Double(hex >> 8 & 255) / 255, blue: Double(hex & 255) / 255) }
        let v: (UInt32, UInt32, UInt32, UInt32, UInt32) = switch (name, dark) {
        case ("water", false): (0x07384f, 0x4a6f81, 0xf3fbfd, 0x07607f, 0xffffff)
        case ("water", true): (0xeafaff, 0x9cc3d1, 0x04212e, 0x8fe0f5, 0x04303f)
        case ("cloud", false): (0x2b2230, 0x695e74, 0xf6f3f8, 0x2b2230, 0xffffff)
        case ("cloud", true): (0xf7f1fa, 0xb8abc6, 0x17121f, 0xf6cdd7, 0x2b1d33)
        case (_, true): (0xeef6ff, 0xa3b9dd, 0x081a40, 0xa9d3ff, 0x0a2150)
        default: (0x10295c, 0x4c628d, 0xf6faff, 0x1f57cf, 0xffffff)
        }
        return Look(ink: c(v.0), muted: c(v.1), paper: c(v.2), accent: c(v.3), onAccent: c(v.4), dark: dark)
    }
    var glass: Color { .white.opacity(dark ? 0.12 : 0.66) }
    var edge: Color { .white.opacity(dark ? 0.24 : 0.85) }
}

func picture(_ name: String, _ type: String) -> Image {
    Image(nsImage: Bundle.main.url(forResource: name, withExtension: type).flatMap(NSImage.init(contentsOf:)) ?? NSImage())
}
extension Font {
    static func display(_ size: CGFloat) -> Font { .custom("MyAtticDisplay", fixedSize: size) }
}

struct Glass: ViewModifier {
    let look: Look
    func body(content: Content) -> some View {
        content.background(look.glass, in: RoundedRectangle(cornerRadius: 24, style: .continuous))
            .overlay(RoundedRectangle(cornerRadius: 24, style: .continuous).strokeBorder(look.edge, lineWidth: 1))
    }
}
struct Pill: ButtonStyle {
    let look: Look
    var quiet = false
    @Environment(\.isEnabled) private var enabled
    func makeBody(configuration: Configuration) -> some View {
        configuration.label.font(.system(size: 15, weight: .semibold)).foregroundStyle(quiet ? look.ink : look.onAccent)
            .padding(.horizontal, 28).frame(height: 46)
            .background(quiet ? look.glass : look.accent, in: Capsule())
            .overlay(Capsule().strokeBorder(quiet ? look.edge : .clear))
            .opacity(enabled ? 1 : 0.45).scaleEffect(configuration.isPressed ? 0.95 : 1)
            .animation(.spring(duration: 0.25), value: configuration.isPressed)
    }
}

struct ContentView: View {
    @StateObject private var backup = Backup()
    @AppStorage("theme") private var theme = "sky"
    @Environment(\.colorScheme) private var scheme
    @State private var password = ""
    @State private var again = ""
    @State private var drifting = false
    @Environment(\.accessibilityReduceMotion) private var still
    private var look: Look { .named(theme, dark: scheme == .dark) }

    var body: some View {
        VStack(spacing: 0) {
            header.padding(.top, 58)
            Group {
                if backup.phase == .running { steps } else if let report = backup.report, backup.phase == .done { summary(report) }
            }
            .padding(.top, 26).transition(.move(edge: .bottom).combined(with: .opacity))
            Spacer(minLength: 20)
            buttons
            footer.padding(.top, 22)
        }
        .padding(.horizontal, 30).padding(.bottom, 24)
        .frame(width: 460, height: 620)
        .foregroundStyle(look.ink)
        .background(backdrop)
        .ignoresSafeArea()
        .animation(.spring(duration: 0.5, bounce: 0.18), value: backup.phase)
        .animation(.easeInOut(duration: 0.35), value: theme)
        .sheet(isPresented: $backup.askPassword) { passwordSheet }
        .onAppear {
            backup.readAutomatic(); backup.startIfAsked()
            if !still { withAnimation(.easeInOut(duration: 16).repeatForever(autoreverses: true)) { drifting = true } }
        }
        .onReceive(Timer.publish(every: 2, on: .main, in: .common).autoconnect()) { _ in backup.startIfAsked() }
    }

    private var backdrop: some View {
        ZStack(alignment: .top) {
            look.paper
            picture("look-\(theme)-\(scheme == .dark ? "dark" : "light")", "webp").resizable().aspectRatio(contentMode: .fit).frame(width: 460)
                .scaleEffect(drifting ? 1.24 : 1.14, anchor: .top).offset(x: drifting ? 24 : -24, y: drifting ? -8 : -2)
                .id(theme + (scheme == .dark ? "d" : "l")).transition(.opacity)
            picture("grain", "png").resizable(resizingMode: .tile).opacity(0.7)
        }
    }

    private var header: some View {
        VStack(spacing: 14) {
            ZStack {
                if backup.phase == .ready {
                    picture("icon-app", "png").resizable().frame(width: 92, height: 92).clipShape(RoundedRectangle(cornerRadius: 21, style: .continuous))
                        .shadow(color: look.ink.opacity(0.35), radius: 16, y: 10)
                } else {
                    Image(systemName: symbol).font(.system(size: 36, weight: .semibold)).foregroundStyle(look.accent)
                        .contentTransition(.symbolEffect(.replace)).symbolEffect(.pulse, isActive: backup.phase == .running)
                        .frame(width: 92, height: 92).modifier(Glass(look: look))
                }
            }
            .accessibilityHidden(true)
            Text(title).font(.display(40)).multilineTextAlignment(.center).fixedSize(horizontal: false, vertical: true).id(title).transition(.opacity)
            Text(detail).font(.system(size: 15)).foregroundStyle(look.muted).multilineTextAlignment(.center)
                .frame(maxWidth: 350).fixedSize(horizontal: false, vertical: true)
        }
    }
    private var symbol: String {
        switch backup.phase {
        case .ready: "house.fill"
        case .running: backup.needsPasscode ? "lock.iphone" : "arrow.triangle.2.circlepath"
        case .done: "checkmark"
        case .problem: "exclamationmark"
        }
    }
    private var title: String {
        switch backup.phase {
        case .ready: "My Attic"
        case .running: backup.needsPasscode ? "Look at your iPhone" : "Backing up"
        case .done: "All kept"
        case .problem: "One thing first"
        }
    }
    private var detail: String {
        backup.phase == .ready ? "Connect your iPhone and your disk. Only what’s new is copied."
            : backup.phase == .done ? "You can unplug the iPhone and eject the disk." : backup.text
    }

    private var steps: some View {
        VStack(alignment: .leading, spacing: 17) {
            let current = Backup.steps.firstIndex { $0.0 == backup.step } ?? 0
            ForEach(Array(Backup.steps.enumerated()), id: \.offset) { index, item in
                HStack(spacing: 14) {
                    Image(systemName: index < current ? "checkmark.circle.fill" : item.2)
                        .contentTransition(.symbolEffect(.replace)).font(.system(size: 17)).frame(width: 26)
                        .foregroundStyle(index <= current ? look.accent : look.muted.opacity(0.6))
                    VStack(alignment: .leading, spacing: 8) {
                        Text(item.1).font(.system(size: 15, weight: index == current ? .semibold : .regular)).foregroundStyle(index <= current ? look.ink : look.muted)
                        if index == current, let percent = backup.percent { bar(percent) }
                    }
                }
            }
        }
        .padding(22).frame(maxWidth: .infinity, alignment: .leading).modifier(Glass(look: look))
        .animation(.spring(duration: 0.4), value: backup.step)
    }
    private func bar(_ percent: Double) -> some View {
        GeometryReader { space in
            Capsule().fill(look.accent.opacity(0.16))
                .overlay(alignment: .leading) { Capsule().fill(look.accent).frame(width: max(7, space.size.width * min(1, max(0, percent / 100)))) }
        }
        .frame(height: 7).animation(.easeOut(duration: 0.6), value: percent)
        .accessibilityElement().accessibilityLabel("Progress").accessibilityValue("\(Int(percent)) percent")
    }

    private func summary(_ report: Event.Report) -> some View {
        VStack(alignment: .leading, spacing: 13) {
            HStack(alignment: .firstTextBaseline) {
                number(report.messages.formatted(), "messages"); Spacer()
                number(report.files.formatted(), "files"); Spacer()
                number(ByteCountFormatter.string(fromByteCount: report.size, countStyle: .file), "in Drive")
            }
            Rectangle().fill(look.ink.opacity(0.1)).frame(height: 1)
            Text("Every file was checked after upload. You can now clear this media in WhatsApp, under Settings → Storage and data → Manage storage.")
                .font(.system(size: 13)).foregroundStyle(look.muted).fixedSize(horizontal: false, vertical: true)
            if report.never_on_phone > 0 {
                Text("\(report.never_on_phone.formatted()) older items were no longer on the phone, so they could not be saved.")
                    .font(.system(size: 13)).foregroundStyle(look.muted).fixedSize(horizontal: false, vertical: true)
            }
        }
        .padding(22).modifier(Glass(look: look))
    }
    private func number(_ value: String, _ label: String) -> some View {
        VStack(alignment: .leading, spacing: 2) { Text(value).font(.display(25)); Text(label).font(.system(size: 12)).foregroundStyle(look.muted) }
    }

    @ViewBuilder private var buttons: some View {
        if backup.phase == .running {
            Button("Stop") { backup.stop() }.buttonStyle(Pill(look: look, quiet: true))
        } else if backup.code == "password" {
            Button("Enter backup password") { backup.askPassword = true }.buttonStyle(Pill(look: look))
        } else {
            Button(backup.phase == .problem ? "Try again" : backup.phase == .done ? "Back up again" : "Back up now") { backup.start() }
                .buttonStyle(Pill(look: look)).keyboardShortcut(.defaultAction)
        }
    }
    private var footer: some View {
        HStack {
            Toggle("Start when both are connected", isOn: Binding(get: { backup.automatic }, set: { backup.setAutomatic($0) }))
                .toggleStyle(.switch).controlSize(.mini).tint(look.accent).font(.system(size: 12.5)).foregroundStyle(look.muted)
            Spacer()
            ForEach(Look.names, id: \.0) { key, label in
                Button { theme = key } label: {
                    picture("look-\(key)-\(scheme == .dark ? "dark" : "light")", "webp").resizable().aspectRatio(contentMode: .fill).frame(width: 22, height: 22).clipShape(Circle())
                        .overlay(Circle().strokeBorder(look.edge)).padding(3).overlay(Circle().strokeBorder(theme == key ? look.accent : .clear, lineWidth: 2))
                }
                .buttonStyle(.plain).help(label).accessibilityLabel(label).accessibilityAddTraits(theme == key ? .isSelected : [])
            }
        }
    }

    private var passwordSheet: some View {
        VStack(alignment: .leading, spacing: 14) {
            Text("Backup password").font(.display(26))
            Text("If this iPhone already has one, enter that. Otherwise choose one and write it down: backups cannot be opened without it.")
                .foregroundStyle(look.muted).fixedSize(horizontal: false, vertical: true)
            SecureField("Password", text: $password).textFieldStyle(.roundedBorder).controlSize(.large)
            SecureField("Type it again", text: $again).textFieldStyle(.roundedBorder).controlSize(.large)
            HStack(spacing: 10) {
                Spacer()
                Button("Cancel", role: .cancel) { close() }.buttonStyle(Pill(look: look, quiet: true))
                Button("Save") { let value = password; close(); backup.start(["password"], input: value) }
                    .buttonStyle(Pill(look: look)).disabled(password.count < 8 || password != again)
            }
        }
        .padding(26).frame(width: 400).foregroundStyle(look.ink).background(look.paper)
    }
    private func close() { password = ""; again = ""; backup.askPassword = false }
}

@main
struct MyAtticApp: App {
    var body: some Scene {
        Window("My Attic", id: "main") { ContentView() }.windowResizability(.contentSize).windowStyle(.hiddenTitleBar)
    }
}
