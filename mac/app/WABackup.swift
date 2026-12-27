// WA Backup: a small window around the backup tool. Connect the iPhone, press one button.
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
    static let steps = [("disk", "Open the archive disk", "externaldrive"), ("phone", "Copy from the iPhone", "iphone"),
                        ("read", "Find what is new", "text.bubble"), ("upload", "Upload to Google Drive", "icloud.and.arrow.up")]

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

struct ContentView: View {
    @StateObject private var backup = Backup()
    @State private var password = ""
    @State private var again = ""

    var body: some View {
        VStack(spacing: 20) {
            header
            if backup.phase == .running { steps }
            if let report = backup.report, backup.phase == .done { summary(report) }
            Spacer(minLength: 0)
            buttons
            if backup.phase != .running {
                Toggle("Start by itself when the iPhone and disk are connected",
                       isOn: Binding(get: { backup.automatic }, set: { backup.setAutomatic($0) }))
                    .toggleStyle(.checkbox).font(.callout).foregroundStyle(.secondary)
            }
        }
        .padding(28)
        .frame(width: 440, height: 480)
        .sheet(isPresented: $backup.askPassword) { passwordSheet }
        .onAppear { backup.readAutomatic(); backup.startIfAsked() }
        .onReceive(Timer.publish(every: 2, on: .main, in: .common).autoconnect()) { _ in backup.startIfAsked() }
    }

    private var header: some View {
        VStack(spacing: 10) {
            Image(systemName: symbol).font(.system(size: 44)).foregroundStyle(backup.phase == .problem ? .orange : .teal)
                .frame(height: 54).accessibilityHidden(true)
            Text(title).font(.title2.bold())
            Text(detail).foregroundStyle(.secondary).multilineTextAlignment(.center).fixedSize(horizontal: false, vertical: true)
        }
    }
    private var symbol: String {
        switch backup.phase {
        case .ready: "iphone.and.arrow.forward"
        case .running: backup.needsPasscode ? "lock.iphone" : "arrow.triangle.2.circlepath"
        case .done: "checkmark.circle.fill"
        case .problem: "exclamationmark.triangle.fill"
        }
    }
    private var title: String {
        switch backup.phase {
        case .ready: "Back up WhatsApp"
        case .running: backup.needsPasscode ? "Look at your iPhone" : "Backing up"
        case .done: "Everything is backed up"
        case .problem: "Needs your attention"
        }
    }
    private var detail: String {
        backup.phase == .ready ? "Connect your iPhone and your archive disk, then press the button. Only new messages and media are added."
            : backup.phase == .done ? "You can unplug the iPhone and eject the disk." : backup.text
    }

    private var steps: some View {
        VStack(alignment: .leading, spacing: 14) {
            let current = Backup.steps.firstIndex { $0.0 == backup.step } ?? 0
            ForEach(Array(Backup.steps.enumerated()), id: \.offset) { index, item in
                HStack(spacing: 12) {
                    Image(systemName: index < current ? "checkmark.circle.fill" : item.2)
                        .foregroundStyle(index <= current ? .teal : .secondary).frame(width: 24)
                    VStack(alignment: .leading, spacing: 5) {
                        Text(item.1).foregroundStyle(index <= current ? .primary : .secondary)
                        if index == current, let percent = backup.percent { ProgressView(value: min(100, max(0, percent)), total: 100) }
                    }
                }
            }
        }
        .padding(18).frame(maxWidth: .infinity, alignment: .leading)
        .background(.quaternary.opacity(0.4), in: RoundedRectangle(cornerRadius: 12))
    }

    private func summary(_ report: Event.Report) -> some View {
        VStack(alignment: .leading, spacing: 10) {
            Label("\(report.messages.formatted()) messages in \(report.chats.formatted()) chats", systemImage: "text.bubble")
            Label("\(report.files.formatted()) photos, videos and files (\(ByteCountFormatter.string(fromByteCount: report.size, countStyle: .file)))", systemImage: "photo.on.rectangle")
            Divider()
            Text("Media that was on your iPhone during this backup is in Google Drive and was checked. It is safe to clear in WhatsApp → Settings → Storage and data → Manage storage. This app never deletes anything on your phone.")
                .font(.callout).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            if report.never_on_phone > 0 {
                Text("\(report.never_on_phone.formatted()) older items were already missing from the phone and could not be saved.")
                    .font(.callout).foregroundStyle(.secondary)
            }
        }
        .padding(18).frame(maxWidth: .infinity, alignment: .leading)
        .background(.quaternary.opacity(0.4), in: RoundedRectangle(cornerRadius: 12))
    }

    @ViewBuilder private var buttons: some View {
        if backup.phase == .running {
            Button("Stop") { backup.stop() }.controlSize(.large)
        } else if backup.code == "password" {
            Button("Enter backup password") { backup.askPassword = true }.buttonStyle(.borderedProminent).controlSize(.large)
        } else {
            Button(backup.phase == .problem ? "Try again" : backup.phase == .done ? "Back up again" : "Back up now") { backup.start() }
                .buttonStyle(.borderedProminent).controlSize(.large).keyboardShortcut(.defaultAction)
        }
    }

    private var passwordSheet: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text("iPhone backup password").font(.headline)
            Text("If this iPhone already has one, enter that. Otherwise choose one and write it down: backups cannot be opened without it.")
                .foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            SecureField("Password", text: $password)
            SecureField("Type it again", text: $again)
            HStack {
                Spacer()
                Button("Cancel", role: .cancel) { close() }
                Button("Save") { let value = password; close(); backup.start(["password"], input: value) }
                    .buttonStyle(.borderedProminent).disabled(password.count < 8 || password != again)
            }
        }
        .padding(22).frame(width: 380)
    }
    private func close() { password = ""; again = ""; backup.askPassword = false }
}

@main
struct WABackupApp: App {
    var body: some Scene {
        Window("WA Backup", id: "main") { ContentView() }.windowResizability(.contentSize)
    }
}
