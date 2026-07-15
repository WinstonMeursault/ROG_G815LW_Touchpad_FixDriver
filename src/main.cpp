#include <array>
#include <atomic>
#include <chrono>
#include <csignal>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <thread>
#include <unordered_map>
#include <vector>

#include "i2c_hid_device.h"
#include "uinput_device.h"

static std::atomic<bool> g_running{true};

static void signal_handler(int /*sig*/) {
    g_running.store(false, std::memory_order_release);
}

struct ActiveFinger {
    int x;
    int y;
};

struct TouchState {
    std::unordered_map<int, ActiveFinger> fingers_by_cid;
    std::unordered_map<int, int> cid_to_slot;
    std::array<bool, UInputDevice::MAX_CONTACTS> slot_in_use{};
};

static int allocate_slot(TouchState& state, int contact_id) {
    auto it = state.cid_to_slot.find(contact_id);
    if (it != state.cid_to_slot.end()) {
        return it->second;
    }

    for (int s = 0; s < UInputDevice::MAX_CONTACTS; ++s) {
        if (!state.slot_in_use[s]) {
            state.slot_in_use[s] = true;
            state.cid_to_slot[contact_id] = s;
            return s;
        }
    }

    return -1;
}

static void free_slot(TouchState& state, int contact_id) {
    auto it = state.cid_to_slot.find(contact_id);
    if (it != state.cid_to_slot.end()) {
        state.slot_in_use[it->second] = false;
        state.cid_to_slot.erase(it);
    }
}

static void process_mouse(UInputDevice& uinput, const std::vector<uint8_t>& report) {
    if (report.size() < 5) return;

    uint8_t buttons = report[1];

    uinput.send_event(EV_KEY, BTN_LEFT,   (buttons >> 0) & 1);
    uinput.send_event(EV_KEY, BTN_RIGHT,  (buttons >> 1) & 1);
    uinput.send_event(EV_KEY, BTN_MIDDLE, (buttons >> 2) & 1);

    int8_t rel_x = static_cast<int8_t>(report[2]);
    int8_t rel_y = static_cast<int8_t>(report[3]);
    int8_t wheel = static_cast<int8_t>(report[4]);

    if (rel_x != 0 || rel_y != 0) {
        uinput.send_event(EV_REL, REL_X, rel_x);
        uinput.send_event(EV_REL, REL_Y, rel_y);
    }

    if (wheel != 0) {
        uinput.send_event(EV_REL, REL_WHEEL, wheel);
    }

    uinput.syn();
}

static void process_touch(UInputDevice& uinput,
                          const std::vector<uint8_t>& report,
                          TouchState& state) {
    if (report.size() < 2) return;

    size_t offset = 1;
    int finger_idx = 0;

    std::unordered_map<int, ActiveFinger> new_fingers;

    while (offset + 4 < report.size() && finger_idx < UInputDevice::MAX_CONTACTS) {
        uint8_t flags = report[offset];
        bool tip = (flags >> 0) & 1;
        bool in_range = (flags >> 1) & 1;
        int contact_id = (flags >> 4) & 0x0f;

        uint16_t x = static_cast<uint16_t>(
            report[offset + 1] | (report[offset + 2] << 8));
        uint16_t y = static_cast<uint16_t>(
            report[offset + 3] | (report[offset + 4] << 8));

        if (in_range && tip) {
            new_fingers[contact_id] = {static_cast<int>(x), static_cast<int>(y)};
        }

        finger_idx++;
        offset += 5;
    }

    // Release contacts that disappeared
    for (const auto& [cid, finger] : state.fingers_by_cid) {
        if (new_fingers.find(cid) == new_fingers.end()) {
            auto it = state.cid_to_slot.find(cid);
            if (it != state.cid_to_slot.end()) {
                uinput.release_contact(it->second);
            }
            free_slot(state, cid);
        }
    }

    // Report new and continuing contacts
    for (const auto& [cid, finger] : new_fingers) {
        int slot = allocate_slot(state, cid);
        if (slot >= 0) {
            uinput.report_contact(slot, finger.x, finger.y);
        }
    }

    // Remove stale entries for contacts that were freed this frame
    for (auto it = state.fingers_by_cid.begin();
         it != state.fingers_by_cid.end(); ) {
        if (new_fingers.find(it->first) == new_fingers.end()) {
            it = state.fingers_by_cid.erase(it);
        } else {
            ++it;
        }
    }

    // Merge in new finger data
    for (const auto& [cid, finger] : new_fingers) {
        state.fingers_by_cid[cid] = finger;
    }

    bool has_touch = !new_fingers.empty();
    uinput.send_event(EV_KEY, BTN_TOUCH, has_touch ? 1 : 0);
    uinput.send_event(EV_KEY, BTN_TOOL_FINGER, has_touch ? 1 : 0);
    uinput.syn();
}

int main() {
    fprintf(stdout, "ASUS ROG Strix G18 Touchpad Driver v1.0.0\n");

    struct sigaction sa;
    memset(&sa, 0, sizeof(sa));
    sa.sa_handler = signal_handler;
    sigaction(SIGINT, &sa, nullptr);
    sigaction(SIGTERM, &sa, nullptr);

    I2CHIDDevice i2c;
    if (!i2c.open("/dev/i2c-1")) {
        fprintf(stderr, "FATAL: Cannot open I2C device. Is i2c-dev loaded?\n");
        return 1;
    }

    fprintf(stdout, "Initializing touchpad...\n");
    i2c.reset();
    std::this_thread::sleep_for(std::chrono::milliseconds(300));
    i2c.set_power_on();
    std::this_thread::sleep_for(std::chrono::milliseconds(200));

    UInputDevice uinput;
    if (!uinput.create()) {
        fprintf(stderr, "FATAL: Cannot create uinput device. Is uinput loaded?\n");
        return 1;
    }

    fprintf(stdout, "Touchpad ready. Resolution: %dx%d, %d contacts.\n",
            UInputDevice::MAX_X, UInputDevice::MAX_Y, UInputDevice::MAX_CONTACTS);
    fprintf(stdout, "Press Ctrl+C to stop.\n");

    TouchState touch_state;

    while (g_running.load(std::memory_order_acquire)) {
        std::vector<uint8_t> raw = i2c.read_input_register();

        if (raw.size() < 2) {
            std::this_thread::sleep_for(std::chrono::milliseconds(8));
            continue;
        }

        uint16_t data_len = static_cast<uint16_t>(
            raw[0] | (raw[1] << 8));

        if (data_len == 0 || raw.size() < 2UL + data_len) {
            std::this_thread::sleep_for(std::chrono::milliseconds(8));
            continue;
        }

        std::vector<uint8_t> report(raw.begin() + 2, raw.begin() + 2 + data_len);

        if (report.empty()) {
            std::this_thread::sleep_for(std::chrono::milliseconds(8));
            continue;
        }

        uint8_t rid = report[0];

        if (rid == 0x01) {
            process_mouse(uinput, report);
        } else if (rid == 0x04) {
            process_touch(uinput, report, touch_state);
        }

        std::this_thread::sleep_for(std::chrono::milliseconds(8));
    }

    // Shutdown: release all active contacts
    for (const auto& [cid, _] : touch_state.fingers_by_cid) {
        auto it = touch_state.cid_to_slot.find(cid);
        if (it != touch_state.cid_to_slot.end()) {
            uinput.release_contact(it->second);
        }
    }

    fprintf(stdout, "Touchpad driver stopped.\n");
    return 0;
}
