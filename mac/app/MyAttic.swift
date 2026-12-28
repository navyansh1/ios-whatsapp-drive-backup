// My Attic for Mac: a small window around the backup tool. Connect the iPhone, press one button.
import SwiftUI
import AppKit
import MetalKit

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
    @Published var showSettings = false
    @Published var diskPath = ""
    @Published var appAddress: URL?
    @Published var newPlace: URL?                 // chosen folder without an archive, waiting for a yes
    private var chosen: URL?
    private var process: Process?
    private var activity: NSObjectProtocol?

    /// The downloaded app carries its own engine. One built by install.sh uses the engine installed beside the settings.
    private static let inside = Bundle.main.resourceURL.map { $0.appending(path: "engine") }.flatMap { FileManager.default.fileExists(atPath: $0.appending(path: "python/bin/python3").path) ? $0 : nil }
    private let support = FileManager.default.homeDirectoryForCurrentUser.appending(path: "Library/Application Support/WA Backup")
    private var engine: URL { Self.inside ?? support.appending(path: "engine") }
    private var python: URL { engine.appending(path: Self.inside == nil ? ".venv/bin/python" : "python/bin/python3") }
    @Published var looked = false                 // false until the iPhone and the disk were looked for once
    @Published var needsSetup = false
    @Published var account = ""                   // the connected Google account
    @Published var signingIn = false
    @Published var note = ""                      // what went wrong while connecting Google
    private let google = Google()
    @Published var automatic = false
    @Published var phoneHere = false
    @Published var diskHere = false
    @Published var lastBackup: Date?

    /// Looks for the iPhone and the disk every few seconds, away from the main thread.
    func watch() async {
        if let at = CommandLine.arguments.firstIndex(of: "--demo") { return demo(CommandLine.arguments.dropFirst(at + 1).first ?? "ready") }
        while !Task.isCancelled {
            let script = engine.appending(path: "auto_start.sh").path
            let seen = await Task.detached { Self.shell(script, "look") }.value.split(separator: " ")
            if seen.count == 3 {
                phoneHere = seen[0] == "1"; diskHere = seen[1] == "1"; looked = true
                if needsSetup { readDisk() }
                lastBackup = Double(seen[2]).flatMap { $0 > 0 ? Date(timeIntervalSince1970: $0) : nil }
            }
            startIfAsked()
            try? await Task.sleep(for: .seconds(3))
        }
    }
    #if SNAPSHOT
    /// Only in test builds: the app photographs its own window, which needs no screen recording permission.
    private func snapshot(to file: String) {
        Task {
            try? await Task.sleep(for: .seconds(2))
            guard let view = NSApp.windows.first(where: { $0.isVisible && Int($0.frame.width) == Int(ProcessInfo.processInfo.environment["WIDTH"] ?? "460") })?.contentView, let sheet = view.bitmapImageRepForCachingDisplay(in: view.bounds) else { print("no window"); exit(1) }
            view.cacheDisplay(in: view.bounds, to: sheet)
            if ProcessInfo.processInfo.environment["FLOWS"] != nil, let chip = Flow.chip {
                let painter = Flow.Painter(), screen = MTKView(frame: .zero, device: chip)
                screen.colorPixelFormat = .bgra8Unorm
                painter.prepare(screen)
                for name in ["sky", "water", "cloud"] { for dark in [true, false] {
                    let one = Flow.Painter(); one.prepare(screen)
                    one.show("look-\(name)-\(dark ? "dark" : "light")", Look.named(name, dark: dark).paperParts)
                    for time in [10, 14] { if let image = one.still(chip, at: Float(time), width: 460, height: 531) { try? NSBitmapImageRep(cgImage: image).representation(using: .png, properties: [:])?.write(to: URL(filePath: "\(file)-flow-\(name)-\(dark ? "dark" : "light")-\(time).png")) } }
                } }
            }
            try? sheet.representation(using: .png, properties: [:])?.write(to: URL(filePath: "\(file).png"))
            exit(0)
        }
    }
    #endif
    /// Made-up states for screenshots: open with --demo ready, running or done. Starts nothing.
    private func demo(_ state: String) {
        #if SNAPSHOT
        if let file = ProcessInfo.processInfo.environment["SNAPSHOT"] { snapshot(to: file) }
        #endif
        #if SNAPSHOT
        if ProcessInfo.processInfo.environment["SHEET"] == "settings" { showSettings = true }
        #endif
        phoneHere = true; diskHere = true; looked = true; diskPath = "/Volumes/Backup Disk/Archive"; lastBackup = .now.addingTimeInterval(-26 * 3600)
        if state == "setup" { needsSetup = true; phoneHere = false; diskHere = false; diskPath = ""; lastBackup = nil }
        if state == "running" { phase = .running; step = "phone"; text = t("Copying from the iPhone"); percent = 64 }
        if state == "done" {
            phase = .done; lastBackup = .now
            report = try? JSONDecoder().decode(Event.Report.self, from: Data(#"{"messages":184203,"chats":412,"files":21650,"size":18400000000,"never_on_phone":0}"#.utf8))
        }
    }
    var summary: String {
        switch phase {
        case .running: needsPasscode ? t("Enter the passcode on your iPhone") : text + (percent.map { " · \(Int($0))%" } ?? "")
        case .problem: text
        default: lastBackup.map { t("Last backup {0}", $0.formatted(.relative(presentation: .named).locale(Words.locale))) } ?? t("No backup finished yet")
        }
    }

    /// The background helper leaves a small file when the iPhone and the disk are both connected.
    func startIfAsked() {
        let request = support.appending(path: "start-now")
        guard FileManager.default.fileExists(atPath: request.path) else { return }
        try? FileManager.default.removeItem(at: request)
        if phase != .running { NSApp.activate(ignoringOtherApps: true); start() }
    }
    func readDisk() {
        let file = support.appending(path: "settings.json")
        let saved = (try? JSONSerialization.jsonObject(with: Data(contentsOf: file))) as? [String: Any]
        diskPath = saved?["disk_image"] as? String ?? ""
        appAddress = (saved?["app_url"] as? String).flatMap(URL.init(string:))
        account = saved?["drive_account"] as? String ?? ""
        needsSetup = (Google.client == nil ? ["firebase_project", "disk_image", "drive_account"] : ["disk_image", "drive_account"]).contains { (saved?[$0] as? String ?? "").isEmpty }
    }
    /// For example "Backup Disk" for an external disk, or the folder's name on this Mac.
    var diskName: String {
        let parts = diskPath.split(separator: "/").map(String.init)
        return parts.first == "Volumes" && parts.count > 1 ? parts[1] : parts.dropLast().last ?? t("Not chosen")
    }
    func chooseDisk() {
        let panel = NSOpenPanel()
        panel.canChooseDirectories = true; panel.canChooseFiles = true; panel.treatsFilePackagesAsDirectories = false
        panel.message = t("Choose the disk or folder for your backup"); panel.prompt = t("Use this")
        panel.directoryURL = URL(filePath: "/Volumes")
        guard panel.runModal() == .OK, let url = panel.url else { return }
        chosen = url; start(["disk", url.path])
    }
    /// The next open step of the setup: Google first, then the disk.
    func setUp() {
        guard Google.client != nil else { return openSetup() }
        if !account.isEmpty { return chooseDisk() }
        guard !signingIn else { return }
        signingIn = true; note = ""
        Task {
            do { if let answer = try await google.signIn() { start(["google"], input: answer) } } catch { note = t("Google Drive could not be connected. Please try again.") }
            signingIn = false
        }
    }
    /// For people who build the app themselves with their own Google project: a few questions in a Terminal window.
    func openSetup() {
        let note = support.appending(path: "Set up My Attic.command")
        try? FileManager.default.createDirectory(at: support, withIntermediateDirectories: true)
        let quoted = [python.path, engine.appending(path: "setup.py").path].map { "'" + $0.replacingOccurrences(of: "'", with: "'\\''") + "'" }.joined(separator: " ")
        let text = "#!/bin/zsh\nclear\nexport PATH=/opt/homebrew/bin:/usr/local/bin:$PATH PYTHONDONTWRITEBYTECODE=1\nexec \(quoted)\n"
        guard (try? Data(text.utf8).write(to: note)) != nil else { return fail("The setup could not be opened.", "") }
        try? FileManager.default.setAttributes([.posixPermissions: 0o755], ofItemAtPath: note.path)
        NSWorkspace.shared.open(note)
    }
    /// A hard drive is optional: the backup can also stay on this Mac, in your home folder, which iCloud leaves alone.
    func keepHere() {
        let place = FileManager.default.homeDirectoryForCurrentUser.appending(path: "My Attic Backup")
        try? FileManager.default.createDirectory(at: place, withIntermediateDirectories: true)
        start(["disk", place.path, "--create"])
    }
    func createArchive(at url: URL) { newPlace = nil; start(["disk", url.path, "--create"]) }
    func readAutomatic() { automatic = helper("status") == "on" }
    func setAutomatic(_ on: Bool) { _ = helper(on ? "on" : "off"); readAutomatic() }
    private func helper(_ action: String) -> String { Self.shell(engine.appending(path: "auto_start.sh").path, action) }
    nonisolated private static func shell(_ script: String, _ action: String) -> String {
        let task = Process(), output = Pipe()
        task.executableURL = URL(filePath: "/bin/zsh")
        task.arguments = [script, action]
        task.standardOutput = output
        task.standardError = FileHandle.nullDevice
        guard (try? task.run()) != nil else { return "" }
        task.waitUntilExit()
        return String(decoding: output.fileHandleForReading.readDataToEndOfFile(), as: UTF8.self).trimmingCharacters(in: .whitespacesAndNewlines)
    }
    var installed: Bool { FileManager.default.isExecutableFile(atPath: python.path) }

    func start(_ arguments: [String] = ["run"], input: String? = nil) {
        guard process == nil else { return }
        guard installed else { return fail("The backup tool is not installed yet. Run install.sh from the project folder.", "") }
        phase = .running; step = ""; percent = nil; code = ""; report = nil; needsPasscode = false
        text = arguments == ["password"] ? t("Unlock the iPhone and enter its passcode when it asks") : t("Starting")
        let task = Process(), output = Pipe(), feed = Pipe()
        task.executableURL = python
        task.arguments = ["-u", engine.appending(path: "wa_backup.py").path] + arguments + ["--json"]
        task.currentDirectoryURL = engine
        var environment = ProcessInfo.processInfo.environment
        environment["PATH"] = "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
        environment["PYTHONUTF8"] = "1"
        environment["PYTHONDONTWRITEBYTECODE"] = "1"      // nothing may change inside a signed app
        task.environment = environment
        task.standardOutput = output
        task.standardError = FileHandle.nullDevice
        task.standardInput = feed
        activity = ProcessInfo.processInfo.beginActivity(options: [.userInitiated, .idleSystemSleepDisabled], reason: "Backing up")
        do { try task.run() } catch { return fail(t("The backup tool could not start."), "") }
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
            if phase == .running { fail(t("The backup stopped before it was finished. Press the button to continue."), "") }
        }
    }

    func stop() { process?.interrupt() }

    private func fail(_ message: String, _ reason: String) { phase = .problem; text = message; code = reason; needsPasscode = false }

    private func receive(_ event: Event) {
        switch event.step {
        case "problem":
            if event.code == "create", let chosen { phase = .ready; newPlace = chosen } else if event.code == "google" { phase = .ready; note = Words.engine(event.text) } else { fail(Words.engine(event.text), event.code ?? "") }
        case "password": phase = .ready; start()
        case "settings": phase = .ready; readDisk()
        case "done": phase = .done; text = Words.engine(event.text); report = event.report
        default:
            step = event.step; text = Words.engine(event.text); percent = event.percent
            needsPasscode = event.passcode ?? false
        }
    }
}

/// The same three looks as the phone app.
struct Look {
    let ink, muted, paper, accent, onAccent: Color
    let dark: Bool
    let paperParts: SIMD3<Float>

    static let names = [("sky", "Blue sky"), ("water", "Clear water"), ("cloud", "Pastel")]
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
        return Look(ink: c(v.0), muted: c(v.1), paper: c(v.2), accent: c(v.3), onAccent: c(v.4), dark: dark, paperParts: SIMD3(Float(v.2 >> 16 & 255), Float(v.2 >> 8 & 255), Float(v.2 & 255)) / 255)
    }
    var glass: Color { .white.opacity(dark ? 0.12 : 0.66) }
    var edge: Color { .white.opacity(dark ? 0.24 : 0.85) }
}

func picture(_ name: String, _ type: String) -> Image {
    Image(nsImage: Bundle.main.url(forResource: name, withExtension: type).flatMap(NSImage.init(contentsOf:)) ?? NSImage())
}
extension Font {
    static func display(_ size: CGFloat) -> Font { Words.current == "hi" ? .system(size: size * 0.84, weight: .heavy) : .custom("MyAtticDisplay", fixedSize: size) }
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

struct Small: ButtonStyle {
    let look: Look
    func makeBody(configuration: Configuration) -> some View {
        configuration.label.font(.system(size: 13, weight: .semibold)).foregroundStyle(look.ink).padding(.horizontal, 14).frame(height: 30)
            .background(look.ink.opacity(0.09), in: Capsule()).scaleEffect(configuration.isPressed ? 0.95 : 1)
    }
}

struct ContentView: View {
    @EnvironmentObject private var backup: Backup
    @AppStorage("theme") private var theme = "sky"
    @AppStorage("language") private var language = ""
    @AppStorage("guided") private var guided = false             // the three pictures were seen
    @State private var showPrivacy = false
    @Environment(\.colorScheme) private var scheme
    @State private var password = ""
    @State private var again = ""
    @Environment(\.accessibilityReduceMotion) private var still
    private var look: Look { .named(theme, dark: scheme == .dark) }

    var body: some View {
        VStack(spacing: 0) {
            header.padding(.top, backup.phase == .ready ? (backup.needsSetup ? 26 : 50) : 22)
            Group {
                if backup.phase == .running { steps } else if let report = backup.report, backup.phase == .done { summary(report) }
            }
            .padding(.top, 26).transition(.move(edge: .bottom).combined(with: .opacity))
            Spacer(minLength: 16)
            buttons
            Spacer(minLength: 16)
            if backup.phase == .ready && backup.needsSetup { setupSteps } else { strip }
            if backup.phase == .ready { footer.padding(.top, 30) }     // the other screens need the room
        }
        .padding(.horizontal, 30).padding(.bottom, 30)
        .frame(width: 460, height: 588)               // the title bar adds the rest; the sky runs behind it
        .foregroundStyle(look.ink)
        .background(alignment: .bottom) { backdrop.frame(width: 460, height: 620).clipped() }
        .animation(.spring(duration: 0.5, bounce: 0.18), value: backup.phase)
        .animation(.easeInOut(duration: 0.8), value: theme)
        .overlay(alignment: .topTrailing) {
            Button { backup.readDisk(); backup.showSettings = true } label: {
                Image(systemName: "gearshape.fill").font(.system(size: 15)).frame(width: 36, height: 36).background(look.glass, in: Circle()).overlay(Circle().strokeBorder(look.edge))
            }
            .buttonStyle(.plain).foregroundStyle(look.ink).help(t("Settings")).accessibilityLabel(t("Settings")).disabled(backup.phase == .running)
            .padding(.trailing, 16).offset(y: -18)
        }
        .id(language)                                 // a new language redraws every text
        .overlay { if !guided && !language.isEmpty { Guide(look: look, theme: theme, end: t("Start")) { guided = true }.frame(maxWidth: .infinity, maxHeight: .infinity).background(alignment: .bottom) { backdrop.frame(width: 460, height: 620).clipped() }.transition(.opacity) } }
        .overlay { if language.isEmpty { LanguagePicker(look: look) { language = $0 }.frame(maxWidth: .infinity, maxHeight: .infinity).background(alignment: .bottom) { backdrop.frame(width: 460, height: 620).clipped() }.transition(.opacity) } }
        .animation(.easeInOut(duration: 0.4), value: language)
        .animation(.easeInOut(duration: 0.4), value: guided)
        .sheet(isPresented: $showPrivacy) { Privacy(look: look) { showPrivacy = false } }
        .sheet(isPresented: $backup.askPassword) { passwordSheet }
        .sheet(isPresented: $backup.showSettings) { settingsSheet }
        .alert(t("Start a new backup here?"), isPresented: Binding(get: { backup.newPlace != nil }, set: { if !$0 { backup.newPlace = nil } }), presenting: backup.newPlace) { url in
            Button(t("Create")) { backup.createArchive(at: url) }
            Button(t("Cancel"), role: .cancel) {}
        } message: { _ in Text(t("There is no backup here yet. The next one will copy and upload everything again. Your current backup stays where it is.")) }
        .onAppear {
            #if SNAPSHOT
            showPrivacy = ProcessInfo.processInfo.environment["SHEET"] == "privacy"
            #endif
            if !CommandLine.arguments.contains("--demo") { backup.readAutomatic(); backup.readDisk() }
        }
    }

    private static let photographed: Bool = {
        #if SNAPSHOT
        true                                          // a photo of the window cannot see the graphics chip's drawing
        #else
        false
        #endif
    }()
    private var backdrop: some View {
        ZStack(alignment: .top) {
            look.paper
            if Flow.chip != nil && !Self.photographed {
                Flow(name: "look-\(theme)-\(scheme == .dark ? "dark" : "light")", paper: look.paperParts, still: still).frame(width: 460, height: 531)
            } else {
                picture("look-\(theme)-\(scheme == .dark ? "dark" : "light")", "webp").resizable().aspectRatio(contentMode: .fit).frame(width: 460)
            }
            picture("grain", "png").resizable(resizingMode: .tile).opacity(0.7)
        }
    }

    private var header: some View {
        VStack(spacing: 14) {
            ZStack {
                if backup.phase == .ready {
                    picture("icon-app", "png").resizable().frame(width: 148, height: 148).clipShape(RoundedRectangle(cornerRadius: 34, style: .continuous))
                        .shadow(color: .black.opacity(0.3), radius: 22, y: 14)
                } else {
                    Image(systemName: symbol).font(.system(size: 36, weight: .semibold)).foregroundStyle(look.accent)
                        .contentTransition(.symbolEffect(.replace)).symbolEffect(.pulse, isActive: backup.phase == .running)
                        .frame(width: 92, height: 92).modifier(Glass(look: look))
                }
            }
            .accessibilityHidden(true)
            if !title.isEmpty {                       // the icon already says the name
                Text(title).font(.display(40)).multilineTextAlignment(.center).fixedSize(horizontal: false, vertical: true).id(title).transition(.opacity)
            }
            Text(detail).font(.system(size: 15)).foregroundStyle(look.muted).multilineTextAlignment(.center)
                .frame(maxWidth: 350).fixedSize(horizontal: false, vertical: true).lineSpacing(3)
                .padding(.top, backup.phase == .ready ? 18 : 0)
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
        case .ready: ""
        case .running: backup.needsPasscode ? t("Look at your iPhone") : t("Backing up")
        case .done: t("All kept")
        case .problem: t("One thing first")
        }
    }
    private var detail: String {
        backup.phase == .ready ? (backup.needsSetup ? t("Two steps,\nthen a backup is one click.") : t("Connect your iPhone and your disk.\nOnly what’s new is copied."))
            : backup.phase == .done ? t("You can unplug the iPhone and eject the disk.") : backup.text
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
                        Text(t(item.1)).font(.system(size: 15, weight: index == current ? .semibold : .regular)).foregroundStyle(index <= current ? look.ink : look.muted)
                        if index == current { if let percent = backup.percent { bar(percent) } else { ProgressView().progressViewStyle(.linear).tint(look.accent) } }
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
        .accessibilityElement().accessibilityLabel(t("Progress")).accessibilityValue("\(Int(percent))%")
    }

    private func summary(_ report: Event.Report) -> some View {
        VStack(alignment: .leading, spacing: 13) {
            HStack(alignment: .firstTextBaseline) {
                number(report.messages.formatted(.number.locale(Words.locale)), t("messages")); Spacer()
                number(report.files.formatted(.number.locale(Words.locale)), t("files")); Spacer()
                number(report.size.formatted(.byteCount(style: .file).locale(Words.locale)), t("in Drive"))
            }
            Rectangle().fill(look.ink.opacity(0.1)).frame(height: 1)
            Text(backup.appAddress == nil ? t("To read your chats, open My Attic on your iPhone and sign in with the same Google account.") : t("Every file was checked after upload. You can now clear this media in WhatsApp, under Settings → Storage and data → Manage storage."))
                .font(.system(size: 13)).foregroundStyle(look.muted).fixedSize(horizontal: false, vertical: true)
            if report.never_on_phone > 0 {
                Text(t("{0} older items were no longer on the phone, so they could not be saved.", report.never_on_phone.formatted(.number.locale(Words.locale))))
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
            Button(t("Stop")) { backup.stop() }.buttonStyle(Pill(look: look, quiet: true))
        } else if backup.code == "password" {
            Button(t("Enter backup password")) { backup.askPassword = true }.buttonStyle(Pill(look: look))
        } else {
            Button(backup.needsSetup ? (backup.signingIn ? t("Opening Google") : backup.account.isEmpty ? t("Sign in with Google") : t("Choose a disk")) : backup.phase == .problem ? t("Try again") : backup.phase == .done ? t("Back up again") : t("Back up now")) { backup.needsSetup ? backup.setUp() : backup.start() }
                .buttonStyle(Pill(look: look)).keyboardShortcut(.defaultAction)
            if backup.needsSetup && !backup.account.isEmpty && backup.diskPath.isEmpty && Google.client != nil {
                Button(t("Keep it on this Mac")) { backup.keepHere() }.buttonStyle(.plain).font(.system(size: 14, weight: .semibold)).foregroundStyle(look.accent).padding(.top, 14)
            }
        }
    }
    /// The two things a first backup needs. Each turns into a tick once it is done.
    private var setupSteps: some View {
        VStack(alignment: .leading, spacing: 15) {
            todo("person.crop.circle", backup.account.isEmpty ? "Google Drive" : backup.account, t("Your files go into your own Google Drive."), !backup.account.isEmpty)
            todo("externaldrive.fill", backup.diskPath.isEmpty ? t("Backup disk") : backup.diskName, t("A hard drive, or a folder on this Mac, with room for your whole iPhone."), !backup.diskPath.isEmpty)
            if !backup.note.isEmpty { Text(backup.note).font(.system(size: 13, weight: .medium)).fixedSize(horizontal: false, vertical: true) }
        }
        .padding(18).frame(maxWidth: .infinity, alignment: .leading).modifier(Glass(look: look)).animation(.spring(duration: 0.4), value: backup.account)
    }
    private func todo(_ symbol: String, _ name: String, _ detail: String, _ done: Bool) -> some View {
        HStack(spacing: 13) {
            Image(systemName: done ? "checkmark.circle.fill" : symbol).font(.system(size: 20)).frame(width: 28).foregroundStyle(look.accent).contentTransition(.symbolEffect(.replace))
            VStack(alignment: .leading, spacing: 2) {
                Text(name).font(.system(size: 14, weight: .semibold)).lineLimit(1).truncationMode(.middle)
                Text(detail).font(.system(size: 12)).foregroundStyle(look.muted).fixedSize(horizontal: false, vertical: true)
            }
        }
        .accessibilityElement(children: .combine)
    }
    /// A quiet line of facts: what is plugged in, and when the last backup finished.
    private var strip: some View {
        HStack(spacing: 0) {
            fact("iphone", "iPhone", backup.phoneHere ? t("Connected") : t("Not connected"), backup.phoneHere)
            fact("externaldrive.fill", backup.diskName, backup.diskHere ? t("Connected") : t("Not connected"), backup.diskHere)
            fact("clock.fill", t("Last backup"), backup.lastBackup.map { $0.formatted(.relative(presentation: .named).locale(Words.locale)) } ?? t("Not yet"), nil)
        }
        .padding(.leading, 16).padding(.trailing, 6).padding(.vertical, 14).modifier(Glass(look: look))
        .animation(.spring(duration: 0.4), value: [backup.phoneHere, backup.diskHere])
    }
    private func fact(_ symbol: String, _ name: String, _ state: String, _ here: Bool?) -> some View {
        HStack(spacing: 9) {
            Image(systemName: symbol).font(.system(size: 17)).frame(width: 24, height: 24).foregroundStyle(here == false ? look.muted.opacity(0.7) : look.accent)
            VStack(alignment: .leading, spacing: 2) {
                Text(name).font(.system(size: 13, weight: .semibold))
                Text(state).font(.system(size: 11)).foregroundStyle(look.muted)
            }
            .lineLimit(1).minimumScaleFactor(0.8)
            Spacer(minLength: 0)
        }
        .frame(maxWidth: .infinity, alignment: .leading).accessibilityElement(children: .combine)
    }

    private var settingsSheet: some View {
        VStack(alignment: .leading, spacing: 16) {
            Text(t("Settings")).font(.display(30))
            VStack(spacing: 0) {
                setting("externaldrive.fill", t("Backup disk"), backup.diskPath.isEmpty ? t("Not chosen") : (backup.diskPath as NSString).deletingLastPathComponent) {
                    Button(t("Change…")) { backup.showSettings = false; DispatchQueue.main.asyncAfter(deadline: .now() + 0.4) { backup.chooseDisk() } }.buttonStyle(Small(look: look))
                }
                line
                setting("lock.fill", t("iPhone backup password"), t("Kept in this Mac’s Keychain")) {
                    Button(t("Enter…")) { backup.showSettings = false; DispatchQueue.main.asyncAfter(deadline: .now() + 0.4) { backup.askPassword = true } }.buttonStyle(Small(look: look))
                }
                line
                setting("globe", t("Language"), Words.languages.first { $0.0 == Words.current }?.1 ?? "") {
                    Picker(t("Language"), selection: $language) { ForEach(Words.languages, id: \.0) { Text($0.1).tag($0.0) } }.labelsHidden().fixedSize()
                }
                line
                setting("bolt.fill", t("Start by itself"), t("When iPhone and disk are connected")) {
                    Toggle(t("Start by itself"), isOn: Binding(get: { backup.automatic }, set: { backup.setAutomatic($0) })).labelsHidden().toggleStyle(.switch).tint(look.accent)
                }
                line
                setting("questionmark.circle.fill", t("How it works"), t("Three small pictures")) {
                    Button(t("Show")) { backup.showSettings = false; guided = false }.buttonStyle(Small(look: look))
                }
                line
                setting("hand.raised.fill", t("Privacy policy"), t("My Attic collects nothing")) {
                    Button(t("Show")) { backup.showSettings = false; DispatchQueue.main.asyncAfter(deadline: .now() + 0.4) { showPrivacy = true } }.buttonStyle(Small(look: look))
                }
            }
            .modifier(Glass(look: look))
            HStack {
                Button { NSWorkspace.shared.open(URL(string: "https://navygeeks.in")!) } label: { HStack(spacing: 5) { Text(t("Made by {0}", "NavyGeeks")); Image(systemName: "arrow.up.right").font(.system(size: 11, weight: .bold)).foregroundStyle(look.accent) } }
                    .buttonStyle(.plain).font(.system(size: 13, weight: .semibold)).foregroundStyle(look.muted)
                Spacer(); Button(t("Done")) { backup.showSettings = false }.buttonStyle(Pill(look: look)).keyboardShortcut(.defaultAction) }
        }
        .padding(26).frame(width: 440).foregroundStyle(look.ink).background(look.paper)
    }
    private var line: some View { Rectangle().fill(look.ink.opacity(0.09)).frame(height: 1).padding(.leading, 52) }
    private func setting(_ symbol: String, _ name: String, _ detail: String, @ViewBuilder _ control: () -> some View) -> some View {
        HStack(spacing: 12) {
            Image(systemName: symbol).font(.system(size: 16)).frame(width: 24).foregroundStyle(look.accent)
            VStack(alignment: .leading, spacing: 2) {
                Text(name).font(.system(size: 14, weight: .semibold))
                Text(detail).font(.system(size: 12)).foregroundStyle(look.muted).lineLimit(1).truncationMode(.middle)
            }
            Spacer(minLength: 10)
            control()
        }
        .padding(.horizontal, 16).padding(.vertical, 13)
    }

    private var footer: some View {
        HStack {
            Spacer()
            ForEach(Look.names, id: \.0) { key, label in
                Button { theme = key } label: {
                    picture("look-\(key)-\(scheme == .dark ? "dark" : "light")", "webp").resizable().aspectRatio(contentMode: .fill).frame(width: 22, height: 22).clipShape(Circle())
                        .overlay(Circle().strokeBorder(look.edge)).padding(3).overlay(Circle().strokeBorder(theme == key ? look.accent : .clear, lineWidth: 2))
                }
                .buttonStyle(.plain).help(t(label)).accessibilityLabel(t(label)).accessibilityAddTraits(theme == key ? .isSelected : [])
            }
            Spacer()
        }
    }

    private var passwordSheet: some View {
        VStack(alignment: .leading, spacing: 14) {
            Text(t("Backup password")).font(.display(26))
            Text(t("If this iPhone already has one, enter that. Otherwise choose one and write it down: backups cannot be opened without it."))
                .foregroundStyle(look.muted).fixedSize(horizontal: false, vertical: true)
            SecureField(t("Password"), text: $password).textFieldStyle(.roundedBorder).controlSize(.large)
            SecureField(t("Type it again"), text: $again).textFieldStyle(.roundedBorder).controlSize(.large)
            HStack(spacing: 10) {
                Spacer()
                Button(t("Cancel"), role: .cancel) { close() }.buttonStyle(Pill(look: look, quiet: true))
                Button(t("Save")) { let value = password; close(); backup.start(["password"], input: value) }
                    .buttonStyle(Pill(look: look)).disabled(password.count < 8 || password != again)
            }
        }
        .padding(26).frame(width: 400).foregroundStyle(look.ink).background(look.paper)
    }
    private func close() { password = ""; again = ""; backup.askPassword = false }
}

@main
struct MyAtticApp: App {
    @StateObject private var backup = Backup()
    var body: some Scene {
        Window("My Attic", id: "main") { ContentView().environmentObject(backup).task { await backup.watch() } }
            .windowResizability(.contentSize).windowStyle(.hiddenTitleBar)
        MenuBarExtra { MenuItems().environmentObject(backup) } label: {
            Image(systemName: backup.phase == .running ? "arrow.triangle.2.circlepath" : backup.phase == .problem ? "exclamationmark.triangle" : "house.fill")
            if backup.phase == .running, let percent = backup.percent { Text("\(Int(percent))%") }
        }
    }
}

/// The icon in the Mac's menu bar, for following a backup while doing something else.
struct MenuItems: View {
    @EnvironmentObject private var backup: Backup
    @Environment(\.openWindow) private var openWindow
    @AppStorage("language") private var language = ""       // redraws the menu in a new language
    var body: some View {
        Text(backup.summary)
        Text("iPhone: \(backup.phoneHere ? t("Connected") : t("Not connected")) · \(t("Disk")): \(backup.diskHere ? t("Connected") : t("Not connected"))")
        Divider()
        if backup.phase == .running { Button(t("Stop")) { backup.stop() } } else { Button(t("Back up now")) { show(); backup.start() } }
        Button(t("Open window")) { show() }
        if let url = backup.appAddress { Button(t("Read my chats")) { NSWorkspace.shared.open(url) } }
        Divider()
        Button(t("Quit My Attic")) { NSApp.terminate(nil) }
    }
    private func show() { openWindow(id: "main"); NSApp.activate(ignoringOtherApps: true) }
}
