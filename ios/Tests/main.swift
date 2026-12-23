import Foundation

func check(_ ok: Bool, _ what: String) { if !ok { print("FAIL: \(what)"); exit(1) } }
let t0 = Date(timeIntervalSinceReferenceDate: 0)
func at(_ s: Double) -> Date { t0.addingTimeInterval(s) }

var s = PhoneSession()
s.act("phone_on", t0)
check(s.state.state == "grace" && s.state.remaining_s == 300, "placing the phone starts five minutes")
s.tick(at(301)); check(s.state.state == "departing" && s.state.remaining_s == nil, "leaves after grace")
s.tick(at(304)); check(s.state.state == "focus" && s.state.remaining_s == 1499, "focus starts")
s.tick(at(1804)); check(s.state.state == "returning", "comes back")
s.tick(at(1900)); check(s.state.state == "done" && s.state.completed_sessions == 1, "done")
s.act("phone_off", at(1901)); check(s.state.state == "idle", "collecting the phone")

s = PhoneSession(); s.act("phone_on", t0); s.tick(at(9999))
check(s.state.state == "done" && s.state.completed_sessions == 1, "a long time in the background")

s = PhoneSession(); s.act("phone_on", t0); s.act("phone_off", at(600))
check(s.state.state == "interrupted" && s.state.completed_sessions == 0, "taken early")
s.act("phone_on", at(610)); check(s.state.state == "grace", "try again")
s.act("stop", at(611)); s.tick(at(9999)); check(s.state.state == "stopped", "stop holds")
s.act("reset", at(9999)); check(s.state.state == "grace", "reset with the phone on starts again")
print("phone session checks OK")
