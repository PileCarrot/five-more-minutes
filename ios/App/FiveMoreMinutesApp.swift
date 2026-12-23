import SwiftUI

@main
struct FiveMoreMinutesApp: App {
    @State private var robot = Robot()

    var body: some Scene {
        WindowGroup { HomeView().environment(robot).preferredColorScheme(.dark) }
    }
}

struct HomeView: View {
    @Environment(Robot.self) private var robot
    @Environment(\.scenePhase) private var phase
    @State private var showControls = false
    @State private var offer: Offer?

    struct Offer: Identifiable { let id = UUID(); let address: String; let token: String }

    var body: some View {
        GeometryReader { g in
            let wide = g.size.width > g.size.height
            let u = min(g.size.width / 100, g.size.height * (wide ? 0.0078 : 0.0055))
            VStack(spacing: 2.5 * u) {
                FaceView(look: robot.look, u: u)
                Text(robot.look.say)
                    .font(.system(size: 7 * u, weight: .semibold)).multilineTextAlignment(.center)
                    .minimumScaleFactor(0.6)
                if let task = robot.state.task, !task.isEmpty {
                    Text(task).font(.system(size: 4.6 * u)).opacity(0.7).lineLimit(2).multilineTextAlignment(.center)
                }
                if robot.look != .lost, let left = robot.state.remaining_s, let total = robot.state.total_s, total > 0 {
                    Text(Self.clock(left)).font(.system(size: 13 * u, weight: .light)).monospacedDigit().opacity(0.85)
                    ProgressView(value: min(1, max(0, 1 - left / total))).tint(robot.look.color).frame(width: 60 * u)
                }
            }
            .padding(.horizontal, 12)
            .frame(maxWidth: .infinity, maxHeight: .infinity)
        }
        .foregroundStyle(robot.look.color)
        .background(.black)
        .contentShape(Rectangle())
        .onTapGesture { showControls = true }
        .accessibilityElement(children: .combine)
        .accessibilityAddTraits(.isButton)
        .accessibilityHint("Opens the controls")
        .statusBarHidden()
        .persistentSystemOverlays(.hidden)
        .task { await robot.run() }
        .onAppear { UIApplication.shared.isIdleTimerDisabled = true }
        .onChange(of: phase) { _, now in if now == .background { robot.leftApp() } }
        .sheet(isPresented: $showControls) { ControlsView().environment(robot) }
        .onOpenURL { url in
            guard let link = Robot.parse(link: url.absoluteString) else { return }
            showControls = false
            offer = Offer(address: link.address, token: link.token)
        }
        // Any web page can open an fmm:// link, so never switch Macs without asking.
        .alert("Connect to this Mac?", isPresented: Binding(get: { offer != nil }, set: { if !$0 { offer = nil } }),
               presenting: offer) { o in
            Button("Connect") { robot.address = o.address; robot.token = o.token; robot.mode = .mac }
            Button("Cancel", role: .cancel) {}
        } message: { Text($0.address) }
    }

    static func clock(_ s: Double) -> String {
        let n = Int(s.rounded(.up))
        return String(format: "%02d:%02d", n / 60, n % 60)
    }
}
