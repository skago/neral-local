// LOCAL-P1-MVP S7 (OD-P1-LOCAL-03): macOS menu-bar launcher for
// Neral Local — the visual entry point for the onboarding/start flow.
//
// Menu-bar-only app (LSUIElement, .accessory activation policy):
//   - "Setup / Start Neral Local": launches the repo venv Python with
//     `python -m apps.cli.neral_cli.main` (the no-subcommand entry from
//     S6) as a background process; it opens the loopback onboarding page
//     when the Vault/provider is unready, or the main app when ready.
//   - "Open Neral Local": reads the Core descriptor
//     (~/Library/Application Support/Neral Local/runtime/instance.json:
//     pid/port/instance_id) and opens http://<instance_id>.localhost:<port>/
//     in the default browser; a "not running" alert when absent.
//   - "Quit": SIGTERMs the spawned CLI/Core process (if any), then exits.
//
// The repo root is derived from the .app bundle path (the bundle lives in
// <repo>/packaging/menubar/, so the root is three levels up from the
// bundle) — no hardcoded absolute paths.

import AppKit
import Foundation

private var globalDelegate: AppDelegate?

private func repoRoot() -> URL? {
    // <repo>/packaging/menubar/NeralLocalMenuBar.app -> <repo>
    let bundle = Bundle.main.bundleURL
    let root = bundle.deletingLastPathComponent().deletingLastPathComponent()
        .deletingLastPathComponent()
    let python = root.appendingPathComponent(".venv/bin/python")
    guard FileManager.default.fileExists(atPath: python.path) else {
        return nil
    }
    return root
}

private func alert(_ text: String) {
    let a = NSAlert()
    a.messageText = "Neral Local"
    a.informativeText = text
    a.runModal()
}

final class AppDelegate: NSObject, NSApplicationDelegate {
    private var statusItem: NSStatusItem?
    private var child: Process?

    func applicationDidFinishLaunching(_ notification: Notification) {
        let item = NSStatusBar.system.statusItem(
            withLength: NSStatusItem.variableLength)
        if let image = NSImage(systemSymbolName: "brain",
                               accessibilityDescription: "Neral Local") {
            item.button?.image = image
        } else {
            item.button?.title = "NL"
        }
        item.button?.toolTip = "Neral Local"

        let menu = NSMenu()
        menu.addItem(NSMenuItem(title: "Setup / Start Neral Local",
                                action: #selector(setupStart(_:)),
                                keyEquivalent: ""))
        menu.addItem(NSMenuItem(title: "Open Neral Local",
                                action: #selector(openApp(_:)),
                                keyEquivalent: "o"))
        menu.addItem(.separator())
        menu.addItem(NSMenuItem(title: "Quit",
                                action: #selector(quit(_:)),
                                keyEquivalent: "q"))
        menu.items.forEach { $0.target = self }
        item.menu = menu
        statusItem = item
    }

    @objc func setupStart(_ sender: Any?) {
        guard let root = repoRoot() else {
            alert("Could not find the Neral Local repository: this app must "
                  + "live in <repo>/packaging/menubar/ with <repo>/.venv "
                  + "present.")
            return
        }
        let python = root.appendingPathComponent(".venv/bin/python")
        let process = Process()
        process.executableURL = python
        process.arguments = ["-m", "apps.cli.neral_cli.main"]
        process.currentDirectoryURL = root
        var environment = ProcessInfo.processInfo.environment
        environment["PYTHONPATH"] = root.path
        process.environment = environment
        // the CLI/Core manages its own browser opening and logging
        process.standardOutput = FileHandle.nullDevice
        process.standardError = FileHandle.nullDevice
        do {
            try process.run()
            child = process
        } catch {
            alert("Failed to launch the Neral Local CLI: \(error)")
        }
    }

    @objc func openApp(_ sender: Any?) {
        let runtime = FileManager.default.homeDirectoryForCurrentUser
            .appendingPathComponent("Library/Application Support/"
                + "Neral Local/runtime/instance.json")
        guard let data = try? Data(contentsOf: runtime),
              let object = try? JSONSerialization.jsonObject(with: data)
                  as? [String: Any],
              let port = object["port"] as? Int,
              let instanceID = object["instance_id"] as? String else {
            alert("Neral Local is not running.\n\n"
                  + "Use \"Setup / Start Neral Local\" first.")
            return
        }
        let url = URL(string: "http://\(instanceID).localhost:\(port)/")
        NSWorkspace.shared.open(url!)
    }

    @objc func quit(_ sender: Any?) {
        if let child = child, child.isRunning {
            child.terminate()  // SIGTERM reaches the foreground Core
        }
        NSApplication.shared.terminate(self)
    }
}

@main
struct NeralLocalMenuBarApp {
    static func main() {
        let app = NSApplication.shared
        let delegate = AppDelegate()
        globalDelegate = delegate  // keep alive for the app lifetime
        app.delegate = delegate
        app.setActivationPolicy(.accessory)  // menu-bar-only, no Dock icon
        app.run()
    }
}
