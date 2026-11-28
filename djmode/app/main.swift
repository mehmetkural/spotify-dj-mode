import Cocoa
import SwiftUI
import Carbon.HIToolbox

// ---------- veri ----------
struct TrackInfo: Codable {
    var title: String?
    var artist: String?
    var bpm: Double?
    var key: String?
    var dur: Int?
}

struct StateResp: Codable {
    var needs_auth: Bool?
    var playing: Bool?
    var device: String?
    var progress: Int?
    var now: TrackInfo?
    var next: TrackInfo?
    var auto: Bool?
    var fade: Double?
    var busy: Bool?
    var volume: Int?
    var mode: String?
    var modes: [String]?
    var predicted: String?
    var last_mode: String?
}

@MainActor
final class Model: ObservableObject {
    @Published var s: StateResp?
    @Published var offline = false
    var fails = 0
    @Published var auto = false
    @Published var fade: Double = 1.5
    @Published var busy = false
    @Published var lastMsg = ""
    @Published var mode = "fade"
    @Published var predicted: String?

    let base = "http://127.0.0.1:8899"
    nonisolated(unsafe) static weak var shared: Model?
    private var timer: Timer?

    nonisolated init() {}

    func start() {
        poll()
        timer = Timer.scheduledTimer(withTimeInterval: 1.2, repeats: true) { [weak self] _ in
            Task { @MainActor in self?.poll() }
        }
        RunLoop.main.add(timer!, forMode: .common)
    }

    func poll() {
        guard let url = URL(string: base + "/api/state") else { return }
        URLSession.shared.dataTask(with: url) { data, _, err in
            Task { @MainActor in
                guard let data = data, err == nil else {
                    self.fails += 1
                    if self.fails >= 3 { self.offline = true }
                    return
                }
                do {
                    let r = try JSONDecoder().decode(StateResp.self, from: data)
                    self.s = r; self.offline = false; self.fails = 0
                    if let a = r.auto { self.auto = a }
                    if let f = r.fade { self.fade = f }
                    if let b = r.busy { self.busy = b }
                    if let mo = r.mode { self.mode = mo }
                    self.predicted = r.predicted
                } catch {
                    self.fails += 1
                    if self.fails >= 3 { self.offline = true }
                }
            }
        }.resume()
    }

    func transition() {
        var req = URLRequest(url: URL(string: base + "/api/next")!)
        req.httpMethod = "POST"
        busy = true
        URLSession.shared.dataTask(with: req) { data, _, _ in
            Task { @MainActor in
                self.busy = false
                if let d = data, let o = try? JSONSerialization.jsonObject(with: d) as? [String: Any],
                   let msg = o["last"] as? String { self.lastMsg = msg }
                self.poll()
            }
        }.resume()
    }

    func setMode(_ k: String) {
        guard let url = URL(string: base + "/api/mode?v=" + k) else { return }
        mode = k
        URLSession.shared.dataTask(with: url) { _, _, _ in }.resume()
    }

    func toggleAuto() {
        guard let url = URL(string: base + "/api/auto") else { return }
        URLSession.shared.dataTask(with: url) { _, _, _ in
            Task { @MainActor in self.poll() }
        }.resume()
    }

    func setFade(_ v: Double) {
        guard let url = URL(string: base + "/api/fade?v=\(v)") else { return }
        URLSession.shared.dataTask(with: url) { _, _, _ in }.resume()
    }

    func startServer() {
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/bin/bash")
        let root = UserDefaults.standard.string(forKey: "djRoot") ?? (NSHomeDirectory() + "/turkolar-bpm")
        p.arguments = ["-lc", "cd '\(root)' && \(AppDelegate.pythonPath) djmode/server.py >/tmp/djmode.log 2>&1 &"]
        try? p.run()
        DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) { self.poll() }
    }
}

// ---------- arayüz ----------
struct Panel: View {
    @ObservedObject var m: Model

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            if m.offline {
                Text("Sunucu kapalı").font(.system(size: 14, weight: .semibold))
                Text("DJ Mode arka plan servisi çalışmıyor.").font(.system(size: 11)).foregroundStyle(.secondary)
                Button("Sunucuyu başlat") { m.startServer() }
                    .buttonStyle(.borderedProminent).controlSize(.small)
            } else if m.s?.needs_auth == true {
                Text("Spotify bağlı değil").font(.system(size: 14, weight: .semibold))
                Button("Spotify'a bağlan") {
                    if let u = URL(string: m.base + "/api/auth") {
                        URLSession.shared.dataTask(with: u).resume()
                    }
                }.buttonStyle(.borderedProminent).controlSize(.small)
            } else {
                nowBlock
                Divider().opacity(0.4)
                nextBlock
                HStack(spacing: 4) {
                    ForEach(["fade", "slam", "cut", "dip", "slow", "oto"], id: \.self) { k in
                        Button(k.uppercased()) { m.setMode(k) }
                            .buttonStyle(.plain)
                            .font(.system(size: 8.5, weight: .semibold))
                            .tracking(0.6)
                            .padding(.vertical, 4)
                            .frame(maxWidth: .infinity)
                            .background(m.mode == k ? Color.green.opacity(0.22) : Color.white.opacity(0.05))
                            .foregroundStyle(m.mode == k ? Color.green : Color.secondary)
                            .cornerRadius(5)
                    }
                }

                if m.mode == "oto" {
                    HStack(spacing: 4) {
                        Text("otomatik seçim:").font(.system(size: 9)).foregroundStyle(.secondary)
                        Text((m.predicted ?? "—").uppercased())
                            .font(.system(size: 9, weight: .bold)).foregroundStyle(.green)
                        Spacer()
                    }
                }

                Button(action: { m.transition() }) {
                    Text(m.busy ? "GEÇİŞ…" : "GEÇİŞ  →")
                        .font(.system(size: 15, weight: .bold))
                        .frame(maxWidth: .infinity).padding(.vertical, 7)
                }
                .buttonStyle(.borderedProminent).tint(.green)

                HStack(spacing: 8) {
                    Text("fade").font(.system(size: 10)).foregroundStyle(.secondary)
                    Slider(value: Binding(get: { m.fade },
                                          set: { m.fade = $0; m.setFade($0) }), in: 0.3...4)
                    Text(String(format: "%.1fs", m.fade)).font(.system(size: 10)).monospacedDigit()
                        .foregroundStyle(.secondary)
                    Toggle("AUTO", isOn: Binding(get: { m.auto }, set: { _ in m.toggleAuto() }))
                        .toggleStyle(.switch).controlSize(.mini).font(.system(size: 10))
                }
            }
            if !m.lastMsg.isEmpty {
                Text(m.lastMsg).font(.system(size: 9)).foregroundStyle(.tertiary)
            }
        }
        .padding(16)
        .frame(width: 310)
    }

    var nowBlock: some View {
        VStack(alignment: .leading, spacing: 1) {
            Text("ŞİMDİ ÇALIYOR").font(.system(size: 9, weight: .semibold)).tracking(1.2)
                .foregroundStyle(.secondary)
            Text(m.s?.now?.title ?? "—").font(.system(size: 15, weight: .semibold)).lineLimit(1)
            Text(m.s?.now?.artist ?? "").font(.system(size: 11)).foregroundStyle(.secondary).lineLimit(1)
            HStack(alignment: .firstTextBaseline, spacing: 4) {
                Text(m.s?.now?.bpm.map { String(format: "%.1f", $0) } ?? "?")
                    .font(.system(size: 26, weight: .bold, design: .rounded)).foregroundStyle(.green)
                Text("BPM").font(.system(size: 9)).foregroundStyle(.secondary)
                if let k = m.s?.now?.key, !k.isEmpty {
                    Text(k).font(.system(size: 9, weight: .medium))
                        .padding(.horizontal, 5).padding(.vertical, 1)
                        .background(Color.blue.opacity(0.18)).cornerRadius(4)
                }
            }
        }
    }

    var nextBlock: some View {
        VStack(alignment: .leading, spacing: 1) {
            Text("SIRADAKİ").font(.system(size: 9, weight: .semibold)).tracking(1.2)
                .foregroundStyle(.secondary)
            Text(m.s?.next?.title ?? "—").font(.system(size: 13, weight: .medium)).lineLimit(1)
            Text(m.s?.next?.artist ?? "").font(.system(size: 10)).foregroundStyle(.secondary).lineLimit(1)
            HStack(alignment: .firstTextBaseline, spacing: 4) {
                Text(m.s?.next?.bpm.map { String(format: "%.1f", $0) } ?? "?")
                    .font(.system(size: 18, weight: .semibold, design: .rounded))
                    .foregroundStyle(Color(red: 0.49, green: 0.83, blue: 0.99))
                Text("BPM").font(.system(size: 9)).foregroundStyle(.secondary)
                if let a = m.s?.now?.bpm, let b = m.s?.next?.bpm {
                    Text(String(format: "%+.1f", b - a)).font(.system(size: 10))
                        .foregroundStyle(.secondary).padding(.leading, 4)
                }
            }
        }
    }
}

// ---------- uygulama ----------
@MainActor
final class AppDelegate: NSObject, NSApplicationDelegate {
    var statusItem: NSStatusItem!
    var popover: NSPopover!
    let model = Model()
    nonisolated(unsafe) static var pythonPath = "/usr/bin/python3"

    func applicationDidFinishLaunching(_ n: Notification) {
        if FileManager.default.fileExists(atPath: NSHomeDirectory() + "/.dsh/dsh-runtimes/dsh-primary-runtime/dependencies/python/bin/python3") {
            AppDelegate.pythonPath = NSHomeDirectory() + "/.dsh/dsh-runtimes/dsh-primary-runtime/dependencies/python/bin/python3"
        } else {
            AppDelegate.pythonPath = "/usr/bin/python3"
        }

        statusItem = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
        statusItem.button?.title = "DJ"
        statusItem.button?.font = NSFont.systemFont(ofSize: 12, weight: .bold)
        statusItem.button?.action = #selector(togglePopover)
        statusItem.button?.target = self

        popover = NSPopover()
        popover.contentViewController = NSHostingController(rootView: Panel(m: model))
        popover.behavior = .transient

        Model.shared = model
        model.start()
        registerHotKey()

        // teshis: durum cubugu ogresi gercekten gorunuyor mu
        DispatchQueue.main.asyncAfter(deadline: .now() + 1.0) { [weak self] in
            guard let b = self?.statusItem.button, let w = b.window else { return }
            let info = """
            statusItem var: \(w.isVisible)
            frame: \(w.frame)
            screen: \(NSScreen.main?.frame ?? .zero)
            button: \(b.frame)
            """
            try? info.write(toFile: "/tmp/djmode_diag.txt", atomically: true, encoding: .utf8)
        }
        // ilk acilista paneli kendisi goster (pencere yok, kullanici gormesin diye)
        DispatchQueue.main.asyncAfter(deadline: .now() + 1.2) { [weak self] in
            guard let b = self?.statusItem.button, let p = self?.popover else { return }
            NSApp.activate(ignoringOtherApps: true)
            p.show(relativeTo: b.bounds, of: b, preferredEdge: .minY)
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) {
                let t = "popover gorunur: \(p.isShown) | app aktif: \(NSApp.isActive)"
                if let d = try? String(contentsOfFile: "/tmp/djmode_diag.txt", encoding: .utf8) {
                    try? (d + "\n" + t).write(toFile: "/tmp/djmode_diag.txt", atomically: true, encoding: .utf8)
                }
            }
        }
    }

    @objc func togglePopover() {
        guard let b = statusItem.button else { return }
        if popover.isShown { popover.performClose(nil) }
        else { popover.show(relativeTo: b.bounds, of: b, preferredEdge: .minY) }
    }

    func registerHotKey() {
        var spec = EventTypeSpec(eventClass: OSType(kEventClassKeyboard), eventKind: UInt32(kEventHotKeyPressed))
        InstallEventHandler(GetApplicationEventTarget(), { _, _, _ in
            Task { @MainActor in Model.shared?.transition() }
            return noErr
        }, 1, &spec, nil, nil)
        var ref: EventHotKeyRef?
        let hkID = EventHotKeyID(signature: OSType(0x444A4D4F), id: 1)
        RegisterEventHotKey(UInt32(kVK_RightArrow), UInt32(optionKey), hkID,
                            GetApplicationEventTarget(), 0, &ref)
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ s: NSApplication) -> Bool { false }
}

nonisolated(unsafe) var appDelegate: AppDelegate?

MainActor.assumeIsolated {
    let app = NSApplication.shared
    appDelegate = AppDelegate()
    app.delegate = appDelegate
    app.setActivationPolicy(.accessory)
    app.run()
}
