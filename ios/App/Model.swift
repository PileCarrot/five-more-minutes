import SwiftUI

/// Subset of the Mac controller's /api/state that the app needs.
struct RobotState: Codable, Equatable {
    var state = "idle"
    var remaining_s: Double?
    var total_s: Double?
    var phone = false
    var note = ""
    var nudges = 0
    var reminder: String?
    var completed_sessions = 0
    var task: String?
    var mode: String?

    var isActive: Bool { ["grace", "departing", "focus", "returning"].contains(state) }
}

struct ParcelTask: Codable, Hashable {
    var title: String
    var parent: String?
    var due: String?
}

struct ParcelReply: Codable {
    var ok: Bool
    var error: String?
    var tasks: [ParcelTask]
}

enum Expression { case neutral, happy, calm, determined, sad, surprised, sleepy, dizzy }

/// Expression, colour and line for a state. Same table as fmm/face.html.
struct Look: Equatable {
    var face: Expression
    var color: Color
    var say: String
    var bounce = false
    var wander = false

    static let blue = Color(hex: 0x7FE7FF), soft = Color(hex: 0x8FB8FF)
    static let yellow = Color(hex: 0xFFD36E), green = Color(hex: 0x9DFFB0)

    static let nudge = Look(face: .surprised, color: Color(hex: 0xFFB37A), say: "Hey, focus time!")
    static let lost = Look(face: .dizzy, color: Color(hex: 0xFF7A7A), say: "Lost the Mac")

    static func of(_ s: RobotState) -> Look {
        switch s.reminder {
        case "stand": return Look(face: .surprised, color: yellow, say: "Stand up and walk a bit!", bounce: true)
        case "water": return Look(face: .happy, color: Color(hex: 0x7FD4FF), say: "Time for some water!", bounce: true)
        default: break
        }
        switch s.state {
        case "grace": return Look(face: .happy, color: blue, say: "OK, five more minutes", wander: true)
        case "departing": return Look(face: .determined, color: yellow, say: "Off I go!", bounce: true)
        case "focus": return Look(face: .calm, color: soft, say: "I'll wait over here")
        case "returning": return Look(face: .happy, color: green, say: "I'm back!", bounce: true)
        case "done": return Look(face: .happy, color: green, say: "Done! Nice work")
        case "interrupted": return Look(face: .sad, color: soft, say: "Oh… already?")
        case "stopped": return Look(face: .sleepy, color: blue, say: "Taking a break")
        default: return Look(face: .neutral, color: blue, say: "Put me on the dock", wander: true)
        }
    }
}

extension Color {
    init(hex: UInt32) {
        self.init(red: Double(hex >> 16 & 255) / 255, green: Double(hex >> 8 & 255) / 255, blue: Double(hex & 255) / 255)
    }
}
