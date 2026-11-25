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
// Reopen feedback (two distinct duplicate-launch paths):
//   - LaunchServices NORMAL reopen (Spotlight / Finder / plain `open`
//     while running): LaunchServices delivers a reopen Apple Event to the
//     EXISTING process — handled by applicationShouldHandleReopen, which
//     activates the app and shows the "already running" alert;
//   - FORCED second instance (`open -n`, direct binary): detected via an
//     explicit "another PID with the same bundle id" check, which
//     forwards a distributed notification to the running instance (same
//     shared alert) and exits.
//
// The repo root is derived from the .app bundle path (the bundle lives in
// <repo>/packaging/menubar/, so the root is three levels up from the
// bundle) — no hardcoded absolute paths. Moving the bundle elsewhere
// (e.g. /Applications) breaks this derivation; see README.

import AppKit
import Foundation

private var globalDelegate: AppDelegate?
private var globalStatusItem: NSStatusItem?

private let bundleIdentifier = "local.neral.menubar"
private let duplicateLaunchNotification = Notification.Name(
    "local.neral.menubar.duplicateLaunch")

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

/// One-line diagnostic trace (lifecycle only — the launcher never touches
/// key material, nonces, or prompts, so nothing secret can enter this
/// file). Written to the app-support diagnostics dir.
private func trace(_ line: String) {
    NSLog("neral-menubar: %@", line)
    let dir = FileManager.default.homeDirectoryForCurrentUser
        .appendingPathComponent("Library/Application Support/"
            + "Neral Local/diagnostics")
    try? FileManager.default.createDirectory(at: dir,
        withIntermediateDirectories: true)
    let path = dir.appendingPathComponent("menubar.log")
    let stamp = ISO8601DateFormatter().string(from: Date())
    if let handle = try? FileHandle(forWritingTo: path) {
        handle.seekToEndOfFile()
        handle.write(Data("[\(stamp)] \(line)\n".utf8))
        try? handle.close()
    } else {
        try? "[\(stamp)] \(line)\n".write(to: path, atomically: true,
                                           encoding: .utf8)
    }
}

final class AppDelegate: NSObject, NSApplicationDelegate {
    var statusItem: NSStatusItem?
    private var child: Process?
    private var showingRunningAlert = false  // modal re-entrancy guard
    private var shuttingDown = false

    func applicationDidFinishLaunching(_ notification: Notification) {
        let item = NSStatusBar.system.statusItem(
            withLength: NSStatusItem.variableLength)
        if let image = NSImage(systemSymbolName: "brain",
                               accessibilityDescription: "Neral Local") {
            item.button?.image = image
        } else {
            item.button?.title = "NL"
        }
        item.button?.toolTip = "Neral Local (menu)"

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
        globalStatusItem = item  // extra strong retention for the lifetime

        // forced second instance (`open -n` / direct binary): the running
        // app receives this notice and shows the shared alert
        DistributedNotificationCenter.default().addObserver(
            self, selector: #selector(duplicateLaunchDetected(_:)),
            name: duplicateLaunchNotification, object: nil)

        // first launch: acknowledge visibly — this app has no window, so
        // the ONLY surface is the brain icon in the menu bar (it can sit
        // behind the notch or inside the » overflow on crowded bars)
        let defaults = UserDefaults.standard
        if !defaults.bool(forKey: "shownLaunchNote") {
            let a = NSAlert()
            a.messageText = "Neral Local is running in your menu bar"
            a.informativeText = "Look for the brain icon in the top-right "
                + "menu bar (it may be inside the » overflow if the bar is "
                + "crowded). Click it to set up, start, or open Neral Local."
            a.runModal()
            defaults.set(true, forKey: "shownLaunchNote")
        }
    }

    // MARK: normal duplicate-launch path (Spotlight / Finder / plain `open`)

    func applicationShouldHandleReopen(_ sender: NSApplication,
                                       hasVisibleWindows flag: Bool) -> Bool {
        trace("reopen event received (hasVisibleWindows=\(flag))")
        // LaunchServices re-launched the SAME process: there is no window
        // to restore — surface the visible "already running" feedback.
        showAlreadyRunningAlert()
        return false  // windowless accessory app: no AppKit window creation
    }

    // MARK: shared feedback

    private func showAlreadyRunningAlert() {
        // re-entrancy: rapid repeated opens must not stack modal alerts
        guard !showingRunningAlert else {
            trace("already-running alert suppressed (one is visible)")
            return
        }
        showingRunningAlert = true
        // accessory/LSUIElement apps must be brought to front or the
        // modal appears behind the frontmost app
        NSApplication.shared.activate(ignoringOtherApps: true)
        let a = NSAlert()
        a.messageText = "Neral Local is already running"
        a.informativeText = "Look for the brain icon in the top-right menu "
            + "bar and click it (if the bar is crowded, it may be inside "
            + "the » overflow). Use it to set up, start, open, or quit."
        a.window.level = .floating  // above other apps' windows
        trace("already-running alert shown")
        a.runModal()
        trace("already-running alert dismissed")
        showingRunningAlert = false
    }

    @objc func duplicateLaunchDetected(_ notification: Notification) {
        showAlreadyRunningAlert()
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
        // CLI/Core output (lifecycle JSON; never key material) goes to the
        // diagnostics dir — a silent failure taught us nothing once before
        let diagDir = FileManager.default.homeDirectoryForCurrentUser
            .appendingPathComponent("Library/Application Support/"
                + "Neral Local/diagnostics")
        try? FileManager.default.createDirectory(at: diagDir,
            withIntermediateDirectories: true)
        let cliLog = diagDir.appendingPathComponent("launcher-cli.log")
        if !FileManager.default.fileExists(atPath: cliLog.path) {
            try? "".write(to: cliLog, atomically: true, encoding: .utf8)
        }
        if let handle = try? FileHandle(forWritingTo: cliLog) {
            handle.seekToEndOfFile()
            process.standardOutput = handle
            process.standardError = handle
        }
        // visible failure feedback: a non-zero CLI exit (crash, exit 3 on
        // an uninitialized Vault, …) must never be invisible
        let current = self
        process.terminationHandler = { proc in
            DispatchQueue.main.async {
                guard !current.shuttingDown else { return }
                trace("launcher CLI exited with status "
                      + "\(proc.terminationStatus)")
                if proc.terminationStatus != 0 {
                    alert("The Neral Local CLI exited with status "
                          + "\(proc.terminationStatus). Its output is in "
                          + "~/Library/Application Support/Neral Local/"
                          + "diagnostics/launcher-cli.log")
                }
            }
        }
        do {
            try process.run()
            child = process
            trace("launcher CLI spawned (pid=\(process.processIdentifier))")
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
        shuttingDown = true
        if let child = child, child.isRunning {
            child.terminate()  // SIGTERM reaches the foreground Core
        }
        NSApplication.shared.terminate(self)
    }
}

@main
struct NeralLocalMenuBarApp {
    static func main() {
        // single-instance guard — explicit check: is there ANOTHER live
        // process with the same bundle id (PID != ours)? (count > 1 is
        // fragile and cannot arise on the normal reopen path anyway.)
        let currentPID = ProcessInfo.processInfo.processIdentifier
        let others = NSRunningApplication.runningApplications(
            withBundleIdentifier: bundleIdentifier).filter {
            $0.processIdentifier != currentPID
        }
        if let other = others.first {
            trace("instance already running (pid=\(other.processIdentifier)); "
                  + "forwarding duplicate-launch notice and exiting")
            DistributedNotificationCenter.default().postNotificationName(
                duplicateLaunchNotification, object: nil,
                deliverImmediately: true)
            exit(0)
        }
        let app = NSApplication.shared
        let delegate = AppDelegate()
        globalDelegate = delegate  // keep alive for the app lifetime
        app.delegate = delegate
        app.setActivationPolicy(.accessory)  // menu-bar-only, no Dock icon
        app.run()
    }
}
