// The bar at the bottom of the main screens. From iOS 26 on it is the iPhone's own tab bar, made of Liquid Glass.
// Older iPhones show the bar that is part of the screens.
import UIKit
import WebKit

final class Stage: UIView, UITabBarDelegate {
    static var glass: Bool { if #available(iOS 26, *) { true } else { false } }
    private static let pictures = ["message", "photo", "star", "slider.horizontal.3"]
    let screens: WKWebView
    var picked: (Int) -> Void = { _ in }
    private let bar = UITabBar()
    private var shown = false

    init(_ screens: WKWebView) {
        self.screens = screens
        super.init(frame: .zero)
        addSubview(screens)
        guard Self.glass else { return }
        bar.delegate = self
        bar.alpha = 0
        bar.isHidden = true
        addSubview(bar)
    }
    required init?(coder: NSCoder) { fatalError("not used") }
    override func layoutSubviews() {
        super.layoutSubviews()
        screens.frame = bounds
        let tall = bar.sizeThatFits(CGSize(width: bounds.width, height: 0)).height
        bar.bounds = CGRect(x: 0, y: 0, width: bounds.width, height: tall)
        bar.center = CGPoint(x: bounds.midX, y: bounds.maxY - tall / 2)
    }

    /// The screens say which tab is open, what the tabs are called, and when another screen covers them.
    func set(names: [String], at: Int, shown now: Bool, accent: UIColor?) {
        guard Self.glass else { return }
        if bar.items?.map({ $0.title ?? "" }) != names {
            bar.items = names.enumerated().map { i, name in
                let picture = Self.pictures.indices.contains(i) ? Self.pictures[i] : "circle"
                return UITabBarItem(title: name, image: UIImage(systemName: picture), selectedImage: UIImage(systemName: picture + ".fill") ?? UIImage(systemName: picture))
            }
        }
        bar.tintColor = accent
        if let items = bar.items, items.indices.contains(at), bar.selectedItem !== items[at] { bar.selectedItem = items[at] }
        show(now)
    }
    func show(_ now: Bool) {
        guard now != shown else { return }
        shown = now
        bar.isHidden = false
        UIView.animate(springDuration: 0.34, bounce: 0) {
            self.bar.alpha = now ? 1 : 0
            self.bar.transform = now ? .identity : CGAffineTransform(translationX: -self.bounds.width * 0.24, y: 0)
        } completion: { _ in if !self.shown { self.bar.isHidden = true } }
    }
    func tabBar(_ tabBar: UITabBar, didSelect item: UITabBarItem) { if let at = tabBar.items?.firstIndex(of: item) { picked(at) } }
}

extension UIColor {
    /// Reads a colour such as #1f57cf.
    convenience init?(hex: String) {
        guard hex.count == 7, let n = Int(hex.dropFirst(), radix: 16) else { return nil }
        self.init(red: CGFloat(n >> 16 & 255) / 255, green: CGFloat(n >> 8 & 255) / 255, blue: CGFloat(n & 255) / 255, alpha: 1)
    }
}
