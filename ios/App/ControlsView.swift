import SwiftUI

struct ControlsView: View {
    @Environment(Robot.self) private var robot
    @Environment(\.dismiss) private var dismiss
    @State private var link = ""
    @State private var linkBad = false

    var body: some View {
        @Bindable var robot = robot
        NavigationStack {
            Form {
                Section {
                    if robot.docked {
                        button("Take the phone off", "iphone.slash", "phone_off")
                    } else {
                        button("Put the phone on", "iphone.gen3", "phone_on")
                    }
                    if robot.reminding { button("OK, got it", "checkmark", "ok") }
                    if robot.mode == .mac { button("Come back", "arrow.uturn.backward", "recall") }
                    button("Start over", "arrow.counterclockwise", "reset")
                    Button(role: .destructive) { robot.act("stop"); dismiss() } label: {
                        Label { Text("Stop") } icon: { Image(systemName: "stop.fill").foregroundStyle(.red) }
                    }
                } header: { Text("Robot") } footer: {
                    Text(robot.mode == .mac ? "The buttons stand in for the dock's switch when there is no robot."
                                            : "Runs on this phone only. No robot moves.")
                }
                .disabled(robot.mode == .mac && !robot.connected)

                Section("Working on") {
                    NavigationLink { TaskList() } label: {
                        let t = robot.task
                        Text(t.isEmpty ? "Choose a task" : t).foregroundStyle(t.isEmpty ? .secondary : .primary)
                    }
                    .disabled(robot.mode == .mac && !robot.connected)
                }

                Section {
                    Picker("Run on", selection: $robot.mode) {
                        Text("This phone").tag(Robot.Mode.phone)
                        Text("Mac").tag(Robot.Mode.mac)
                    }
                    .pickerStyle(.segmented)
                    if robot.mode == .mac {
                        Label(robot.connected ? "Connected" : "Not connected",
                              systemImage: robot.connected ? "checkmark.circle.fill" : "exclamationmark.triangle.fill")
                            .foregroundStyle(robot.connected ? .green : .orange)
                        TextField("my-mac.local", text: $robot.address)
                            .textInputAutocapitalization(.never).autocorrectionDisabled().keyboardType(.URL)
                        SecureField("Access code", text: $robot.token)
                        HStack {
                            TextField("Or paste the link from the Mac", text: $link)
                                .textInputAutocapitalization(.never).autocorrectionDisabled()
                            Button("Use") {
                                if let l = Robot.parse(link: link) {
                                    robot.address = l.address; robot.token = l.token; link = ""; linkBad = false
                                } else { linkBad = true }
                            }.disabled(link.isEmpty)
                        }
                    }
                } header: { Text("Connection") } footer: {
                    if linkBad { Text("That link has no Mac address and access code.") }
                    else if robot.mode == .mac && !robot.problem.isEmpty { Text(robot.problem) }
                }
            }
            .navigationTitle("Five More Minutes").navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .confirmationAction) { Button("Done") { dismiss() } } }
        }
    }

    private func button(_ title: String, _ icon: String, _ action: String) -> some View {
        Button(title, systemImage: icon) { robot.act(action); dismiss() }
    }
}

struct TaskList: View {
    @Environment(Robot.self) private var robot
    @Environment(\.dismiss) private var dismiss
    @State private var custom = ""

    var body: some View {
        List {
            Section {
                TextField("Type something", text: $custom).onSubmit { pick(custom) }.submitLabel(.done)
                if !robot.task.isEmpty { Button("Clear") { pick("") } }
            }
            Section {
                if robot.loadingTasks { ProgressView() }
                ForEach(Array(robot.tasks.enumerated()), id: \.offset) { _, t in
                    Button { pick(t.title) } label: {
                        VStack(alignment: .leading, spacing: 2) {
                            Text(t.title).foregroundStyle(.primary)
                            let more = [t.parent, t.due.map { "due " + $0 }].compactMap { $0 }.joined(separator: " · ")
                            if !more.isEmpty { Text(more).font(.footnote).foregroundStyle(.secondary) }
                        }
                    }.tint(.primary)
                }
            } header: { Text("From Parcel") } footer: { Text(robot.tasksNote) }
        }
        .navigationTitle("Working on")
        .task { await robot.loadTasks() }
    }

    private func pick(_ title: String) {
        robot.setTask(title.trimmingCharacters(in: .whitespacesAndNewlines))
        dismiss()
    }
}
