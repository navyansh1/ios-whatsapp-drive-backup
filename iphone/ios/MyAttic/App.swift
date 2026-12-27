// My Attic for iPhone. The screens are the same ones as in the web app and live inside this app; everything
// underneath is the iPhone's own: the database, files, Google sign-in, sharing, Face ID and the app icon.
import LocalAuthentication
import SwiftUI

@main
struct MyAtticApp: App {
    var body: some Scene { WindowGroup { Root() } }
}

/// Face ID, if you switch it on in Settings.
@MainActor final class Lock: ObservableObject {
    static let shared = Lock()
    @Published var closed = UserDefaults.standard.bool(forKey: "lock")
    private var asking = false
    var isOn: Bool { UserDefaults.standard.bool(forKey: "lock") }

    func close() { if isOn { closed = true } }
    func open() {
        guard closed, !asking else { return }
        asking = true
        Task { if await Self.check(String(localized: "Open your chats")) { closed = false }; asking = false }
    }
    /// Switching it on or off asks for the face once, so nobody else can do it.
    func set(_ on: Bool) async -> Bool {
        guard await Self.check(on ? String(localized: "Lock My Attic") : String(localized: "Unlock My Attic")) else { return isOn }
        UserDefaults.standard.set(on, forKey: "lock")
        return on
    }
    private static func check(_ why: String) async -> Bool { (try? await LAContext().evaluatePolicy(.deviceOwnerAuthentication, localizedReason: why)) ?? false }
}

struct Root: View {
    @ObservedObject private var lock = Lock.shared
    @Environment(\.scenePhase) private var phase
    var body: some View {
        ZStack {
            Screens().ignoresSafeArea()
            if lock.closed || (lock.isOn && phase != .active) { cover }
        }
        .background(Color("Paper").ignoresSafeArea())
        .onChange(of: phase) { _, now in
            if now == .background { lock.close() }
            if now == .active { lock.open() }
        }
        .onAppear { lock.open() }
    }
    private var cover: some View {
        ZStack {
            Color("Paper").ignoresSafeArea()
            VStack(spacing: 26) {
                Image("Logo").resizable().frame(width: 132, height: 132).clipShape(RoundedRectangle(cornerRadius: 30, style: .continuous))
                Button("Open My Attic") { lock.open() }.font(.headline).buttonStyle(.borderedProminent).buttonBorderShape(.capsule).controlSize(.large).tint(Color("Accent"))
            }
        }
    }
}
