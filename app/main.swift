// XVD.app: a window around xvd.py. Starts the backend, shows its page, stops it on quit.
import AppKit
import WebKit

let brewBin = "/opt/homebrew/bin"
let dayInSeconds: TimeInterval = 86_400

final class AppDelegate: NSObject, NSApplicationDelegate, NSWindowDelegate {
    private let server = Process()
    private let keepAlive = Pipe()  // the backend exits when this closes, even if the app crashes
    private let webView = WKWebView()
    private var window: NSWindow!
    private var pageLoaded = false
    private var quitting = false

    func applicationDidFinishLaunching(_ note: Notification) {
        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 960, height: 820),
                          styleMask: [.titled, .closable, .miniaturizable, .resizable],
                          backing: .buffered, defer: false)
        window.title = "XVD"
        window.appearance = NSAppearance(named: .darkAqua)
        window.contentMinSize = NSSize(width: 420, height: 480)
        window.isReleasedWhenClosed = false
        window.contentView = webView
        window.delegate = self
        window.center()
        window.setFrameAutosaveName("main")
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        startServer()
        updateDownloader()
    }

    private var environment: [String: String] {
        // Apps opened from Finder do not get the Homebrew folder in PATH.
        ProcessInfo.processInfo.environment.merging(
            ["PATH": "\(brewBin):/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin",
             "HOMEBREW_NO_INSTALL_CLEANUP": "1"]) { $1 }
    }

    private func startServer() {
        let python = ["\(brewBin)/python3", "/usr/bin/python3"]
            .first { FileManager.default.isExecutableFile(atPath: $0) } ?? "/usr/bin/python3"
        let log = Pipe()
        server.executableURL = URL(fileURLWithPath: python)
        server.arguments = [Bundle.main.path(forResource: "xvd", ofType: "py")!, "--app"]
        server.environment = environment
        server.standardInput = keepAlive
        server.standardError = log
        server.terminationHandler = { _ in
            DispatchQueue.main.async { self.serverStopped() }
        }
        // Keep reading after the address arrives, or the pipe fills and blocks the backend.
        log.fileHandleForReading.readabilityHandler = { handle in
            let data = handle.availableData
            if data.isEmpty { handle.readabilityHandler = nil; return }
            let text = String(decoding: data, as: UTF8.self)
            guard let range = text.range(of: #"http://localhost:\d+"#, options: .regularExpression),
                  let url = URL(string: String(text[range])) else { return }
            DispatchQueue.main.async {
                if self.pageLoaded { return }
                self.pageLoaded = true
                self.webView.load(URLRequest(url: url))
            }
        }
        do { try server.run() } catch { serverStopped() }
    }

    private func serverStopped() {
        if quitting { return }
        quitting = true
        let alert = NSAlert()
        alert.messageText = "XVD's downloader stopped"
        alert.informativeText = "Open XVD again to restart it. An interrupted download continues where it left off."
        alert.runModal()
        NSApp.terminate(nil)
    }

    /// Sites change often and old yt-dlp versions stop working, so refresh it at most once a day.
    private func updateDownloader() {
        let key = "lastDownloaderUpdate"
        let last = UserDefaults.standard.double(forKey: key)
        guard Date().timeIntervalSince1970 - last > dayInSeconds else { return }
        let brew = Process()
        brew.executableURL = URL(fileURLWithPath: "\(brewBin)/brew")
        brew.arguments = ["upgrade", "yt-dlp"]
        brew.environment = environment
        brew.standardOutput = FileHandle.nullDevice
        brew.standardError = FileHandle.nullDevice
        brew.terminationHandler = { process in
            if process.terminationStatus == 0 {
                UserDefaults.standard.set(Date().timeIntervalSince1970, forKey: key)
            }
        }
        do { try brew.run() } catch { NSLog("XVD: could not update yt-dlp: \(error)") }
    }

    func windowShouldClose(_ sender: NSWindow) -> Bool {
        NSApp.terminate(nil)
        return false
    }

    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        if quitting { return .terminateNow }
        // The page disables its Download button while a download runs.
        webView.evaluateJavaScript("document.getElementById('dlBtn').disabled") { busy, _ in
            var shouldQuit = true
            if busy as? Bool == true {
                let alert = NSAlert()
                alert.messageText = "A video is still downloading"
                alert.informativeText = "If you quit, download it again later with the same filename and it continues where it left off."
                alert.addButton(withTitle: "Keep Downloading")
                alert.addButton(withTitle: "Quit")
                shouldQuit = alert.runModal() == .alertSecondButtonReturn
            }
            self.quitting = shouldQuit
            NSApp.reply(toApplicationShouldTerminate: shouldQuit)
        }
        return .terminateLater
    }
}

func makeMenu() -> NSMenu {
    func submenu(_ title: String, _ items: [(String, Selector, String)]) -> NSMenuItem {
        let menu = NSMenu(title: title)
        items.forEach { menu.addItem(withTitle: $0.0, action: $0.1, keyEquivalent: $0.2) }
        let item = NSMenuItem()
        item.submenu = menu
        return item
    }
    let bar = NSMenu()
    bar.addItem(submenu("XVD", [("Hide XVD", #selector(NSApplication.hide(_:)), "h"),
                                ("Quit XVD", #selector(NSApplication.terminate(_:)), "q")]))
    // Without an Edit menu, Command-V does not work in the page.
    bar.addItem(submenu("Edit", [("Undo", Selector(("undo:")), "z"),
                                 ("Cut", #selector(NSText.cut(_:)), "x"),
                                 ("Copy", #selector(NSText.copy(_:)), "c"),
                                 ("Paste", #selector(NSText.paste(_:)), "v"),
                                 ("Select All", #selector(NSText.selectAll(_:)), "a")]))
    bar.addItem(submenu("Window", [("Minimize", #selector(NSWindow.performMiniaturize(_:)), "m"),
                                   ("Close", #selector(NSWindow.performClose(_:)), "w")]))
    return bar
}

let app = NSApplication.shared
let delegate = AppDelegate()
app.delegate = delegate
app.mainMenu = makeMenu()
app.run()
