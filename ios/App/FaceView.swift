import SwiftUI

/// The robot's face, drawn like fmm/face.html. `u` is 1/100 of the usable width.
struct FaceView: View {
    let look: Look
    let u: CGFloat
    @Environment(\.accessibilityReduceMotion) private var still
    @State private var closed = false
    @State private var gaze = CGSize.zero

    var body: some View {
        TimelineView(.animation(paused: still)) { time in
            let t = time.date.timeIntervalSinceReferenceDate
            ZStack {
                HStack(spacing: 16 * u) { eye(left: true); eye(left: false) }
                    .offset(x: gaze.width * u, y: gaze.height * u - 14 * u)
                if look.face == .sad && !still { tear(t) }
                Mouth(curve: mouth.curve, round: mouth.round)
                    .stroke(look.face == .sleepy ? look.color.opacity(0.4) : look.color,
                            style: StrokeStyle(lineWidth: 2.4 * u, lineCap: .round))
                    .frame(width: mouth.size.width * u, height: mouth.size.height * u)
                    .offset(y: 20 * u)
            }
            .frame(width: 90 * u, height: 72 * u)
            .scaleEffect(look.face == .calm && !still ? 1.0175 + 0.0175 * sin(t * 2 * .pi / 5) : 1)
            .offset(y: look.bounce && !still ? -1.5 * u * (1 - cos(t * 2 * .pi / 0.9)) : 0)
        }
        .animation(.easeInOut(duration: 0.35), value: look)
        .task(id: look) { await blink() }
        .task(id: look) { await wander() }
        .accessibilityHidden(true)
    }

    // MARK: Eyes

    private var eyeSize: CGSize {
        switch look.face {
        case .calm: CGSize(width: 26, height: 9)
        case .sleepy: CGSize(width: 26, height: 4)
        case .determined, .sad: CGSize(width: 26, height: 26)
        case .surprised: CGSize(width: 28, height: 36)
        default: CGSize(width: 26, height: 32)
        }
    }

    @ViewBuilder private func eye(left: Bool) -> some View {
        if look.face == .dizzy {
            Image(systemName: "xmark").font(.system(size: 22 * u, weight: .bold)).foregroundStyle(look.color)
                .frame(width: 26 * u, height: 32 * u)
        } else {
            let w = eyeSize.width * u, h = eyeSize.height * u
            let tilt: Double = look.face == .determined ? 16 : look.face == .sad ? -18 : 0
            RoundedRectangle(cornerRadius: look.face == .surprised ? 18 * u : min(10 * u, h / 2))
                .fill(look.color)
                .overlay { // upper lid, turned in for determined and out for sad
                    Rectangle().fill(.black).frame(width: w * 1.5, height: h * 0.6)
                        .rotationEffect(.degrees(left ? tilt : -tilt))
                        .offset(y: tilt == 0 ? -h : -h * 0.5).blendMode(.destinationOut)
                }
                .overlay { // cheek rising from below makes ^ ^
                    Ellipse().fill(.black).frame(width: w * 1.3, height: h)
                        .offset(y: look.face == .happy ? h * 0.52 : h * 1.1).blendMode(.destinationOut)
                }
                .frame(width: w, height: h)
                .compositingGroup()
                .clipShape(RoundedRectangle(cornerRadius: look.face == .surprised ? 18 * u : min(10 * u, h / 2)))
                .scaleEffect(y: closed ? 0.08 : 1)
        }
    }

    private func tear(_ t: Double) -> some View {
        let p = (t / 2.4).truncatingRemainder(dividingBy: 1)
        return Ellipse().fill(Color(hex: 0x5AA9FF)).frame(width: 5 * u, height: 7 * u)
            .opacity(p < 0.15 ? p * 6 : (1 - p))
            .offset(x: -22 * u, y: 4 * u + 26 * u * p)
    }

    private var mouth: (curve: CGFloat, round: Bool, size: CGSize) {
        switch look.face {
        case .happy: (1, false, CGSize(width: 22, height: 8))
        case .neutral: (1, false, CGSize(width: 16, height: 3))
        case .calm: (1, false, CGSize(width: 12, height: 3))
        case .determined: (0, false, CGSize(width: 14, height: 3))
        case .sad: (-1, false, CGSize(width: 18, height: 6))
        case .dizzy: (-1, false, CGSize(width: 14, height: 4))
        case .sleepy: (1, false, CGSize(width: 10, height: 2))
        case .surprised: (0, true, CGSize(width: 10, height: 10))
        }
    }

    // MARK: Idle life

    private func blink() async {
        closed = false
        while !Task.isCancelled {
            try? await Task.sleep(for: .seconds(.random(in: 2.5...6)))
            guard !Task.isCancelled, !still, ![.sleepy, .dizzy, .calm].contains(look.face) else { continue }
            withAnimation(.easeOut(duration: 0.1)) { closed = true }
            try? await Task.sleep(for: .milliseconds(130))
            withAnimation(.easeOut(duration: 0.12)) { closed = false }
        }
    }

    private func wander() async {
        while !Task.isCancelled {
            let on = look.wander && !still
            withAnimation(.easeInOut(duration: 0.8)) {
                gaze = on ? CGSize(width: .random(in: -5...5), height: .random(in: -2...2)) : .zero
            }
            try? await Task.sleep(for: .seconds(.random(in: 1.5...4)))
        }
    }
}

/// 1 smile, 0 straight, -1 frown; `round` draws an O.
struct Mouth: Shape {
    var curve: CGFloat
    var round: Bool
    var animatableData: CGFloat { get { curve } set { curve = newValue } }

    func path(in r: CGRect) -> Path {
        if round { return Path(ellipseIn: r) }
        var p = Path()
        let edge = r.midY - curve * r.height / 2
        p.move(to: CGPoint(x: r.minX, y: edge))
        p.addQuadCurve(to: CGPoint(x: r.maxX, y: edge), control: CGPoint(x: r.midX, y: edge + 2 * curve * r.height))
        return p
    }
}
