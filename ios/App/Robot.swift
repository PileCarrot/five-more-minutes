import SwiftUI
import UIKit

/// Talks to the Mac controller (fmm) over HTTP, or runs the session on the phone.
@MainActor @Observable
final class Robot {
    enum Mode: String { case mac, phone }

    private(set) var state = RobotState()
    // Copies that change rarely: the controls watch these, so a running countdown
    // does not redraw the form under the user's finger.
    private(set) var docked = false
    private(set) var task = ""
    private(set) var reminding = false
    private(set) var connected = false
    private(set) var problem = ""
    private(set) var tasks: [ParcelTask] = []
    private(set) var tasksNote = ""
    private(set) var loadingTasks = false
    private(set) var look = Look.of(RobotState())

    var mode: Mode { didSet { UserDefaults.standard.set(mode.rawValue, forKey: "mode"); fresh() } }
    var address: String { didSet { UserDefaults.standard.set(address, forKey: "address"); fresh() } }
    var token: String { didSet { UserDefaults.standard.set(token, forKey: "token"); fresh() } }

    private var local = PhoneSession()
    private var nudgeUntil = Date.distantPast
    private var lastNudges: Int?
    private var misses = 0
    private let http: URLSession = {
        let c = URLSessionConfiguration.ephemeral
        c.timeoutIntervalForRequest = 3
        c.waitsForConnectivity = false
        return URLSession(configuration: c)
    }()
    /// Reading Parcel starts a process on the Mac and asks the cloud, so allow longer.
    private let slow: URLSession = {
        let c = URLSessionConfiguration.ephemeral
        c.timeoutIntervalForRequest = 30
        return URLSession(configuration: c)
    }()

    init() {
        let d = UserDefaults.standard
        mode = Mode(rawValue: d.string(forKey: "mode") ?? "") ?? .phone
        address = d.string(forKey: "address") ?? ""
        token = d.string(forKey: "token") ?? ""
        #if DEBUG
        // short timers for screenshots and tests: launch with -fast YES
        if d.bool(forKey: "fast") { local.grace = 5; local.focus = 10 }
        #endif
    }

    private func fresh() { connected = false; misses = 0; lastNudges = nil; problem = "" }

    // MARK: Loop

    func run() async {
        while !Task.isCancelled {
            await refresh()
            try? await Task.sleep(for: .milliseconds(500))
        }
    }

    private func refresh() async {
        if mode == .phone {
            local.tick(.now)
            accept(local.state)
            return
        }
        let asked = (address, token)
        do {
            let data = try await request("/api/state")
            let s = try JSONDecoder().decode(RobotState.self, from: data)
            guard mode == .mac, asked == (address, token) else { return }
            misses = 0
            put(\.connected, true); put(\.problem, "")
            accept(s)
        } catch {
            guard mode == .mac, asked == (address, token) else { return }
            misses += 1
            put(\.problem, Self.explain(error))
            // One lost packet is not a lost Mac.
            if misses >= 3 || !connected { put(\.connected, false); put(\.look, .lost) }
        }
    }

    private func accept(_ s: RobotState) {
        if let last = lastNudges, s.nudges > last { nudgeUntil = .now + 3 }
        lastNudges = s.nudges
        if s.state != state.state { feel(s.state) }
        put(\.state, s)
        put(\.docked, s.phone)
        put(\.task, s.task ?? "")
        put(\.reminding, s.reminder != nil)
        put(\.look, Date.now < nudgeUntil ? .nudge : Look.of(s))
    }

    /// Assign only on change; every assignment redraws the views that read it.
    private func put<V: Equatable>(_ key: ReferenceWritableKeyPath<Robot, V>, _ value: V) {
        if self[keyPath: key] != value { self[keyPath: key] = value }
    }

    private func feel(_ name: String) {
        switch name {
        case "done": UINotificationFeedbackGenerator().notificationOccurred(.success)
        case "interrupted": UINotificationFeedbackGenerator().notificationOccurred(.warning)
        case "grace", "departing": UIImpactFeedbackGenerator(style: .medium).impactOccurred()
        default: break
        }
    }

    // MARK: Actions

    func act(_ name: String) {
        if mode == .phone {
            local.act(name, .now)
            accept(local.state)
        } else {
            send("/api/action", ["action": name])
        }
    }

    func setTask(_ title: String) {
        if mode == .phone {
            local.setTask(title)
            accept(local.state)
        } else {
            send("/api/task", ["title": title])
        }
    }

    /// The user went to another app during focus: the same event an iPhone Shortcut sends.
    func leftApp() {
        guard ["focus", "departing"].contains(state.state) else { return }
        if mode == .phone { local.nudge() } else { send("/api/event", ["type": "app_open", "app": "another app"]) }
    }

    private func send(_ path: String, _ body: [String: String]) {
        // Finish the request even if the app has just gone to the background.
        let hold = UIApplication.shared.beginBackgroundTask()
        Task {
            do { _ = try await request(path, body: body); await refresh() } catch { problem = Self.explain(error) }
            UIApplication.shared.endBackgroundTask(hold)
        }
    }

    func loadTasks() async {
        guard mode == .mac else { tasksNote = "Parcel tasks come through the Mac."; return }
        loadingTasks = true
        defer { loadingTasks = false }
        do {
            let r = try JSONDecoder().decode(ParcelReply.self, from: try await request("/api/parcel", with: slow))
            tasks = r.tasks
            tasksNote = r.ok ? (r.tasks.isEmpty ? "No open tasks in Parcel." : "") : (r.error ?? "Parcel is not available.")
        } catch { tasksNote = Self.explain(error) }
    }

    // MARK: HTTP

    enum Failure: Error { case address, refused, status(Int) }

    private func request(_ path: String, body: [String: String]? = nil, with session: URLSession? = nil) async throws -> Data {
        guard let base = Self.baseURL(address), let url = URL(string: base + path) else { throw Failure.address }
        var r = URLRequest(url: url)
        r.setValue(token, forHTTPHeaderField: "X-Token")
        if let body {
            r.httpMethod = "POST"
            r.setValue("application/json", forHTTPHeaderField: "Content-Type")
            r.httpBody = try JSONEncoder().encode(body)
        }
        let (data, response) = try await (session ?? http).data(for: r)
        let code = (response as? HTTPURLResponse)?.statusCode ?? 0
        if code == 403 { throw Failure.refused }
        guard code == 200 else { throw Failure.status(code) }
        return data
    }

    /// "my-mac.local", "192.168.1.5:8766" or a full URL -> "http://host:port"
    static func baseURL(_ text: String) -> String? {
        var t = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !t.isEmpty else { return nil }
        if !t.contains("://") { t = "http://" + t }
        guard let u = URLComponents(string: t), let host = u.host, !host.isEmpty,
              u.scheme == "http" || u.scheme == "https" else { return nil }
        return "\(u.scheme!)://\(host):\(u.port ?? 8765)"
    }

    /// The link the Mac prints: fmm://connect?url=http://my-mac.local:8765&k=TOKEN,
    /// or the page address itself, http://…/?k=TOKEN.
    static func parse(link: String) -> (address: String, token: String)? {
        guard let c = URLComponents(string: link.trimmingCharacters(in: .whitespacesAndNewlines)) else { return nil }
        let q = Dictionary((c.queryItems ?? []).map { ($0.name, $0.value ?? "") }, uniquingKeysWith: { a, _ in a })
        if c.scheme == "fmm" {
            guard c.host == "connect", let base = baseURL(q["url"] ?? "") else { return nil }
            return (base, q["k"] ?? "")
        }
        guard c.scheme?.hasPrefix("http") == true, let k = q["k"], let base = baseURL(link) else { return nil }
        return (base, k)
    }

    private static func explain(_ error: Error) -> String {
        switch error {
        case Failure.address: return "Enter the address the Mac prints."
        case Failure.refused: return "The Mac answered, but the access code is wrong."
        case Failure.status(let code): return "The Mac answered with an error (\(code))."
        case let e as URLError where e.code == .appTransportSecurityRequiresSecureConnection:
            return "iOS blocked this address. Use the Mac's .local name."
        case is URLError: return "Can't reach the Mac. Same Wi-Fi or hotspot? Is fmm running with --lan?"
        default: return "Unexpected answer from the Mac."
        }
    }
}
