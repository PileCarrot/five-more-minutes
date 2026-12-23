import Foundation

/// The session on the phone alone, for when the Mac is not running. Same states as
/// fmm/controller.py, with a pretend robot that takes `travel` seconds each way.
/// Deadlines are dates, so time spent in the background still counts.
struct PhoneSession {
    var grace: Double = 300, focus: Double = 1500, travel: Double = 3
    private(set) var state = RobotState()
    private var deadline: Date?

    private mutating func go(_ name: String, _ seconds: Double?, from start: Date) {
        state.state = name
        state.total_s = ["grace", "focus"].contains(name) ? seconds : nil
        deadline = seconds.map { start.addingTimeInterval($0) }
    }

    mutating func tick(_ now: Date) {
        while let end = deadline, now >= end {
            switch state.state {
            case "grace": go("departing", travel, from: end)
            case "departing": go("focus", focus, from: end)
            case "focus": go("returning", travel, from: end)
            case "returning":
                state.completed_sessions += 1
                go("done", nil, from: end)
            default: deadline = nil
            }
        }
        state.remaining_s = state.total_s == nil ? nil : deadline.map { max(0, $0.timeIntervalSince(now)) }
    }

    mutating func act(_ name: String, _ now: Date) {
        tick(now)
        switch name {
        case "phone_on" where !state.phone:
            state.phone = true
            if ["idle", "interrupted", "done"].contains(state.state) { go("grace", grace, from: now) }
        case "phone_off" where state.phone:
            state.phone = false
            switch state.state {
            case "grace", "departing", "focus": go("interrupted", nil, from: now)
            case "returning":
                state.completed_sessions += 1
                go("idle", nil, from: now)
            case "done": go("idle", nil, from: now)
            default: break
            }
        case "stop": go("stopped", nil, from: now)
        case "reset": state.phone ? go("grace", grace, from: now) : go("idle", nil, from: now)
        default: break
        }
        tick(now)
    }

    mutating func setTask(_ title: String) { state.task = title }
    mutating func nudge() { state.nudges += 1 }
}
