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
static bool g_verbose = false;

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

static void process_mouse_as_touch(UInputDevice& uinput,
                                   const std::vector<uint8_t>& report,
                                   bool& finger_active,
                                   int& abs_x, int& abs_y) {
    if (report.size() < 5) return;

    uint8_t buttons = report[1];
    int8_t dx = static_cast<int8_t>(report[2]);
    int8_t dy = static_cast<int8_t>(report[3]);

    // Start tracking finger at center when first movement detected
    if (!finger_active) {
        finger_active = true;
        abs_x = UInputDevice::MAX_X / 2;
        abs_y = UInputDevice::MAX_Y / 2;
    }

    // Accumulate relative deltas into absolute position
    abs_x += dx;
    abs_y += dy;

    // Clamp to touchpad bounds
    if (abs_x < 0) abs_x = 0;
    if (abs_x > UInputDevice::MAX_X) abs_x = UInputDevice::MAX_X;
    if (abs_y < 0) abs_y = 0;
    if (abs_y > UInputDevice::MAX_Y) abs_y = UInputDevice::MAX_Y;

    // Report as single-finger absolute contact
    uinput.send_event(EV_ABS, ABS_MT_SLOT, 0);
    uinput.send_event(EV_ABS, ABS_MT_TRACKING_ID, 0);
    uinput.send_event(EV_ABS, ABS_MT_POSITION_X, abs_x);
    uinput.send_event(EV_ABS, ABS_MT_POSITION_Y, abs_y);
    uinput.syn();

    // Button state (clickpad)
    uinput.send_event(EV_KEY, BTN_LEFT,   (buttons >> 0) & 1);
    uinput.send_event(EV_KEY, BTN_RIGHT,  (buttons >> 1) & 1);
    uinput.send_event(EV_KEY, BTN_MIDDLE, (buttons >> 2) & 1);
    uinput.send_event(EV_KEY, BTN_TOUCH, 1);
    uinput.send_event(EV_KEY, BTN_TOOL_FINGER, 1);
    uinput.syn();

    if (g_verbose) {
        fprintf(stderr, "[touch-sim] dx=%d dy=%d abs=(%d,%d) btns=0x%02x\n",
                dx, dy, abs_x, abs_y, buttons);
    }
}

static void release_finger(UInputDevice& uinput, bool& finger_active) {
    if (!finger_active) return;
    uinput.release_contact(0);
    uinput.send_event(EV_KEY, BTN_TOUCH, 0);
    uinput.send_event(EV_KEY, BTN_TOOL_FINGER, 0);
    uinput.syn();
    finger_active = false;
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

int main(int argc, char** argv) {
    for (int i = 1; i < argc; ++i) {
        if (std::strcmp(argv[i], "-v") == 0 || std::strcmp(argv[i], "--verbose") == 0) {
            g_verbose = true;
        }
    }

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
    unsigned long poll_count = 0;
    unsigned long read_ok = 0;
    unsigned long read_fail = 0;
    unsigned long event_mouse = 0;
    unsigned long event_touch = 0;

    // Virtual touch state: accumulate boot-protocol relative deltas
    bool finger_active = false;
    int vfinger_x = UInputDevice::MAX_X / 2;
    int vfinger_y = UInputDevice::MAX_Y / 2;
    unsigned int empty_count = 0;
    static constexpr unsigned int FINGER_TIMEOUT = 6;  // ~48ms at 8ms/poll

    while (g_running.load(std::memory_order_acquire)) {
        std::vector<uint8_t> raw = i2c.read_input_register();
        poll_count++;

        if (raw.size() < 2) {
            read_fail++;
            empty_count++;
            if (empty_count >= FINGER_TIMEOUT) {
                release_finger(uinput, finger_active);
            }
            if (g_verbose && (poll_count % 125 == 0)) {
                fprintf(stderr, "[i2c] poll=%lu ok=%lu fail=%lu (empty read)\n",
                        poll_count, read_ok, read_fail);
            }
            std::this_thread::sleep_for(std::chrono::milliseconds(8));
            continue;
        }

        read_ok++;

        if (g_verbose && (poll_count % 125 == 0)) {
            fprintf(stderr, "[i2c] poll=%lu ok=%lu fail=%lu raw_len=%zu ",
                    poll_count, read_ok, read_fail, raw.size());
            fprintf(stderr, "hex=");
            for (size_t i = 0; i < raw.size() && i < 16; ++i) {
                fprintf(stderr, "%02x ", raw[i]);
            }
            fprintf(stderr, "\n");
        }

        uint16_t data_len = static_cast<uint16_t>(
            raw[0] | (raw[1] << 8));

        if (data_len == 0 || raw.size() < 2UL + data_len) {
            empty_count++;
            if (empty_count >= FINGER_TIMEOUT) {
                release_finger(uinput, finger_active);
            }
            std::this_thread::sleep_for(std::chrono::milliseconds(8));
            continue;
        }

        std::vector<uint8_t> report(raw.begin() + 2, raw.begin() + 2 + data_len);

        if (report.empty()) {
            std::this_thread::sleep_for(std::chrono::milliseconds(8));
            continue;
        }

        uint8_t rid = report[0];

        empty_count = 0;  // valid report received, reset finger-lift timer

        if (rid == 0x01) {
            event_mouse++;
            process_mouse_as_touch(uinput, report, finger_active,
                                   vfinger_x, vfinger_y);
        } else if (rid == 0x04) {
            event_touch++;
            process_touch(uinput, report, touch_state);
            if (g_verbose) {
                fprintf(stderr, "[touch] cids=%zu\n", touch_state.fingers_by_cid.size());
            }
        } else if (g_verbose) {
            fprintf(stderr, "[hid] unknown report id=0x%02x len=%u\n", rid, data_len);
        }

        std::this_thread::sleep_for(std::chrono::milliseconds(8));
    }

    fprintf(stdout, "Stats: poll=%lu ok=%lu fail=%lu mouse=%lu touch=%lu\n",
            poll_count, read_ok, read_fail, event_mouse, event_touch);

    // Shutdown: release the virtual finger and any multi-touch contacts
    release_finger(uinput, finger_active);
    for (const auto& [cid, _] : touch_state.fingers_by_cid) {
        auto it = touch_state.cid_to_slot.find(cid);
        if (it != touch_state.cid_to_slot.end()) {
            uinput.release_contact(it->second);
        }
    }

    fprintf(stdout, "Touchpad driver stopped.\n");
    return 0;
}
