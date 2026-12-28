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
            if lock.closed || (lock.isOn && phase != .active) { Cover(asking: lock.closed) { lock.open() }.transition(.opacity) }
        }
        .animation(.easeOut(duration: 0.35), value: lock.closed)
        .background(Color("Paper").ignoresSafeArea())
        .onChange(of: phase) { _, now in
            if now == .background { lock.close() }
            if now == .active { lock.open() }
        }
        .onAppear { lock.open() }
    }
}

/// What a locked app shows: the sky or water of your own look, flowing slowly, and nothing of the chats.
struct Cover: View {
    let asking: Bool, open: () -> Void
    @Environment(\.colorScheme) private var scheme
    @Environment(\.accessibilityReduceMotion) private var still

    private func picture(_ name: String) -> UIImage { UIImage(contentsOfFile: Files.web.appending(path: name).path) ?? UIImage() }
    private var face: String {
        let check = LAContext()
        _ = check.canEvaluatePolicy(.deviceOwnerAuthentication, error: nil)
        return check.biometryType == .faceID ? "faceid" : check.biometryType == .touchID ? "touchid" : "lock.open"
    }
    var body: some View {
        let sky = picture("look-\(UserDefaults.standard.string(forKey: "theme") ?? "sky")-\(scheme == .dark ? "dark" : "light").webp")
        ZStack {
            Color("Paper").overlay { Image(uiImage: sky).resizable().scaledToFill() }.clipped()
            Flow(picture: sky, still: still).id(scheme)
            Image(uiImage: picture("grain.png")).resizable(resizingMode: .tile).opacity(0.6)
        }
        .ignoresSafeArea()
        .overlay {
            Image(uiImage: picture("logo-\(UIApplication.shared.alternateIconName ?? "pool").webp"))
                .resizable().frame(width: 136, height: 136).clipShape(RoundedRectangle(cornerRadius: 31, style: .continuous))
                .shadow(color: .black.opacity(0.28), radius: 26, y: 16).offset(y: -46).accessibilityLabel(Text(verbatim: "My Attic"))
        }
        .overlay(alignment: .bottom) {
            if asking {
                Button(action: open) { Label("Unlock", systemImage: face).font(.system(size: 18, weight: .semibold)).padding(.horizontal, 22).frame(height: 44) }
                    .modifier(GlassButton()).padding(.bottom, 54)
            }
        }
    }
}
private struct GlassButton: ViewModifier {
    func body(content: Content) -> some View {
        if #available(iOS 26, *) { content.buttonStyle(.glass).buttonBorderShape(.capsule) } else { content.buttonStyle(.plain).padding(.vertical, 5).background(.ultraThinMaterial, in: Capsule()) }
    }
}
