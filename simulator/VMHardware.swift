import AppKit
import Darwin

// Host side of the VM's hardware: QMP injects touches and real key events
// (the tablet's buttons). Nothing runs inside the guest for the simulator.
final class VMHardware {
    private let directory: String
    // QEMU's socket chardev accepts one QMP client at a time. Touch and
    // hardware keys must share this ordered connection, not compete for it.
    private let touchQueue = DispatchQueue(label: "org.orchard.simulator.input")
    private var touchFD: Int32 = -1 // accessed only on touchQueue

    init(directory: String) { self.directory = directory }
    private func connect(_ name: String) -> Int32 {
        let fd = socket(AF_UNIX, SOCK_STREAM, 0)
        guard fd >= 0 else { return -1 }
        var address = sockaddr_un()
        address.sun_len = UInt8(MemoryLayout<sockaddr_un>.size)
        address.sun_family = sa_family_t(AF_UNIX)
        let path = Array((directory + "/" + name).utf8) + [0]
        let fits = withUnsafeMutableBytes(of: &address.sun_path) { buffer -> Bool in
            guard path.count <= buffer.count else { return false }
            buffer.copyBytes(from: path)
            return true
        }
        guard fits else { close(fd); return -1 }
        let result = withUnsafePointer(to: &address) { p in
            p.withMemoryRebound(to: sockaddr.self, capacity: 1) { Darwin.connect(fd, $0, socklen_t(MemoryLayout<sockaddr_un>.size)) }
        }
        if result != 0 { close(fd); return -1 }
        return fd
    }
    func resetTouchConnection() {
        touchQueue.async { [weak self] in
            guard let self, self.touchFD >= 0 else { return }
            close(self.touchFD)
            self.touchFD = -1
        }
    }

    private func receiveInput() -> [String: Any]? {
        while true {
            var line = Data()
            var c: UInt8 = 0
            while line.count < 65536 {
                guard recv(touchFD, &c, 1, 0) == 1 else { return nil }
                if c == 10 { break }
                line.append(c)
            }
            guard let object = (try? JSONSerialization.jsonObject(with: line)) as? [String: Any] else { return nil }
            if object["event"] == nil { return object }
        }
    }

    private func sendInput(_ object: [String: Any]) -> Bool {
        guard var data = try? JSONSerialization.data(withJSONObject: object) else { return false }
        data.append(10)
        return data.withUnsafeBytes { buffer in
            var offset = 0
            while offset < buffer.count {
                let n = Darwin.send(touchFD, buffer.baseAddress!.advanced(by: offset), buffer.count - offset, MSG_NOSIGNAL)
                if n <= 0 { return false }
                offset += n
            }
            return true
        }
    }

    private func inputCommand(_ object: [String: Any]) -> Bool {
        guard sendInput(object), let reply = receiveInput() else { return false }
        if let error = reply["error"] { NSLog("Simulator QMP input failed: %@", String(describing: error)) }
        return reply["return"] != nil
    }

    private func ensureInputConnection() -> Bool {
        if touchFD >= 0 { return true }
        touchFD = connect("qmp.sock")
        guard touchFD >= 0 else { NSLog("Simulator hardware control unavailable"); return false }
        var timeout = timeval(tv_sec: 2, tv_usec: 0)
        _ = setsockopt(touchFD, SOL_SOCKET, SO_RCVTIMEO, &timeout, socklen_t(MemoryLayout<timeval>.size))
        guard receiveInput()?["QMP"] != nil, inputCommand(["execute": "qmp_capabilities"]) else {
            close(touchFD); touchFD = -1; return false
        }
        // Clear a possible stale finger after a disconnected client.
        let end: [String: Any] = ["type": "mtt", "data": ["type": "end", "slot": 0, "tracking-id": -1, "axis": "x", "value": 0]]
        _ = inputCommand(["execute": "input-send-event", "arguments": ["events": [end]]])
        return true
    }

    // QMP coordinates use the 0..32767 absolute input range.
    func touch(_ phase: String, x: CGFloat, y: CGFloat) {
        let px = Int(max(0, min(1, x)) * 32767)
        let py = Int(max(0, min(1, y)) * 32767)
        touchQueue.async { [weak self] in
            guard let self else { return }
            guard self.ensureInputConnection() else { return }
            let tracking = phase == "end" ? -1 : 0
            func mt(_ kind: String, _ axis: String, _ value: Int) -> [String: Any] {
                ["type": "mtt", "data": ["type": kind, "slot": 0, "tracking-id": tracking, "axis": axis, "value": value]]
            }
            var events: [[String: Any]] = [mt(phase, "x", 0)]
            if phase != "end" {
                events.append(["type": "btn", "data": ["button": "touch", "down": true]])
                events.append(mt("data", "x", px))
                events.append(mt("data", "y", py))
            } else {
                events.append(["type": "btn", "data": ["button": "touch", "down": false]])
            }
            if !self.inputCommand(["execute": "input-send-event", "arguments": ["events": events]]) {
                NSLog("Simulator touch input failed")
                close(self.touchFD); self.touchFD = -1
            }
        }
    }
    // Mouse mode, on the USB tablet: BUTTONS as in RFB (1 left, 4 right, 8/16 wheel up/down).
    private var pointerButtons: UInt8 = 0 // accessed only on touchQueue
    func pointer(x: CGFloat, y: CGFloat, buttons: UInt8) {
        let px = Int(max(0, min(1, x)) * 32767)
        let py = Int(max(0, min(1, y)) * 32767)
        touchQueue.async { [weak self] in
            guard let self, self.ensureInputConnection() else { return }
            var events: [[String: Any]] = [["type": "abs", "data": ["axis": "x", "value": px]],
                                           ["type": "abs", "data": ["axis": "y", "value": py]]]
            for (bit, name) in [(UInt8(1), "left"), (4, "right"), (8, "wheel-up"), (16, "wheel-down")]
            where (buttons ^ self.pointerButtons) & bit != 0 {
                events.append(["type": "btn", "data": ["button": name, "down": buttons & bit != 0]])
            }
            self.pointerButtons = buttons
            if !self.inputCommand(["execute": "input-send-event", "arguments": ["events": events]]) {
                close(self.touchFD); self.touchFD = -1
            }
        }
    }
    func key(_ name: String, down: Bool) {
        touchQueue.async { [weak self] in
            guard let self, self.ensureInputConnection() else { return }
            // The Power button is the machine's GPIO Power key, as on a tablet
            // the one key that wakes the system: QEMU presses and releases it.
            if name == "power" {
                if down, !self.inputCommand(["execute": "system_powerdown"]) { close(self.touchFD); self.touchFD = -1 }
                return
            }
            let event: [String: Any] = ["type": "key", "data": ["down": down, "key": ["type": "qcode", "data": name]]]
            if !self.inputCommand(["execute": "input-send-event", "arguments": ["events": [event]]]) {
                close(self.touchFD); self.touchFD = -1
            }
        }
    }
}
