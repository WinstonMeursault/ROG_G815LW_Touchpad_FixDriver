#include <atomic>
#include <chrono>
#include <cmath>
#include <csignal>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <thread>
#include <vector>

#include "i2c_hid_device.h"
#include "uinput_device.h"

static std::atomic<bool> g_running{true};
static bool g_verbose = false;
static double g_sensitivity = 4.0;

static void signal_handler(int /*sig*/) {
    g_running.store(false, std::memory_order_release);
}

struct ButtonState {
    bool pressed = false;
    bool click_active = false;
    unsigned int hold_count = 0;
};
static constexpr unsigned int BTN_HOLD_FRAMES = 6;  // ~48ms sustained to accept

static void process_mouse_as_touch(UInputDevice& uinput,
                                   const std::vector<uint8_t>& report,
                                   bool& finger_active,
                                   int& abs_x, int& abs_y,
                                   ButtonState& btn_state) {
    if (report.size() < 5) return;

    uint8_t buttons = report[1];
    int8_t raw_dx = static_cast<int8_t>(report[2]);
    int8_t raw_dy = static_cast<int8_t>(report[3]);

    int dx = static_cast<int>(std::lround(raw_dx * g_sensitivity));
    int dy = static_cast<int>(std::lround(raw_dy * g_sensitivity));

    if (!finger_active) {
        finger_active = true;
        abs_x = UInputDevice::MAX_X / 2;
        abs_y = UInputDevice::MAX_Y / 2;
    }

    abs_x += dx;
    abs_y += dy;

    if (abs_x < 0) abs_x = 0;
    if (abs_x > UInputDevice::MAX_X) abs_x = UInputDevice::MAX_X;
    if (abs_y < 0) abs_y = 0;
    if (abs_y > UInputDevice::MAX_Y) abs_y = UInputDevice::MAX_Y;

    uinput.send_event(EV_ABS, ABS_MT_SLOT, 0);
    uinput.send_event(EV_ABS, ABS_MT_TRACKING_ID, 0);
    uinput.send_event(EV_ABS, ABS_MT_POSITION_X, abs_x);
    uinput.send_event(EV_ABS, ABS_MT_POSITION_Y, abs_y);
    uinput.syn();

    // Click logic: physical clickpad presses register BTN_LEFT at initial
    // touch or after sustained pressure. Tap-to-click from firmware fires
    // BTN_LEFT only at finger lift — it never sustains long enough.
    bool raw_left = (buttons >> 0) & 1;
    bool raw_right = (buttons >> 1) & 1;
    bool raw_middle = (buttons >> 2) & 1;

    if (!finger_active) {
        finger_active = true;
        abs_x = UInputDevice::MAX_X / 2;
        abs_y = UInputDevice::MAX_Y / 2;
        btn_state.click_active = raw_left;       // immediate if pressed at touch
        btn_state.hold_count = raw_left ? BTN_HOLD_FRAMES : 0;
    }

    if (raw_left) {
        btn_state.hold_count++;
        if (btn_state.hold_count >= BTN_HOLD_FRAMES) {
            btn_state.click_active = true;
        }
    } else {
        btn_state.hold_count = 0;
    }

    btn_state.pressed = btn_state.click_active && raw_left;

    uinput.send_event(EV_KEY, BTN_LEFT,   btn_state.pressed ? 1 : 0);
    uinput.send_event(EV_KEY, BTN_RIGHT,  raw_right);
    uinput.send_event(EV_KEY, BTN_MIDDLE, raw_middle);
    uinput.send_event(EV_KEY, BTN_TOUCH, 1);
    uinput.send_event(EV_KEY, BTN_TOOL_FINGER, 1);
    uinput.syn();

    if (g_verbose) {
        fprintf(stderr, "[touch-sim] raw=(%d,%d) scaled=(%d,%d) abs=(%d,%d) btns=0x%02x\n",
                raw_dx, raw_dy, dx, dy, abs_x, abs_y, buttons);
    }
}

static void release_finger(UInputDevice& uinput, bool& finger_active,
                            ButtonState& btn_state) {
    if (!finger_active) return;
    uinput.release_contact(0);
    if (btn_state.pressed) {
        uinput.send_event(EV_KEY, BTN_LEFT, 0);
    }
    btn_state.pressed = false;
    btn_state.click_active = false;
    btn_state.hold_count = 0;
    uinput.send_event(EV_KEY, BTN_TOUCH, 0);
    uinput.send_event(EV_KEY, BTN_TOOL_FINGER, 0);
    uinput.syn();
    finger_active = false;
}

int main(int argc, char** argv) {
    for (int i = 1; i < argc; ++i) {
        if (std::strcmp(argv[i], "-v") == 0 || std::strcmp(argv[i], "--verbose") == 0) {
            g_verbose = true;
        } else if ((std::strcmp(argv[i], "-s") == 0 || std::strcmp(argv[i], "--sensitivity") == 0)
                   && i + 1 < argc) {
            g_sensitivity = std::strtod(argv[++i], nullptr);
            if (g_sensitivity <= 0.0) {
                fprintf(stderr, "Invalid sensitivity value, using default %.1f\n", g_sensitivity);
                g_sensitivity = 4.0;
            }
        }
    }

    fprintf(stdout, "ASUS ROG Strix G18 Touchpad Driver v1.0.0\n");
    fprintf(stdout, "Sensitivity: %.1fx\n", g_sensitivity);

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

    unsigned long poll_count = 0;
    unsigned long read_ok = 0;
    unsigned long read_fail = 0;
    unsigned long event_count = 0;

    bool finger_active = false;
    int vfinger_x = UInputDevice::MAX_X / 2;
    int vfinger_y = UInputDevice::MAX_Y / 2;
    unsigned int empty_count = 0;
    ButtonState btn_debounce;
    static constexpr unsigned int FINGER_TIMEOUT = 6;

    while (g_running.load(std::memory_order_acquire)) {
        std::vector<uint8_t> raw = i2c.read_input_register();
        poll_count++;

        if (raw.size() < 2) {
            read_fail++;
            empty_count++;
            if (empty_count >= FINGER_TIMEOUT) {
                release_finger(uinput, finger_active, btn_debounce);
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
                release_finger(uinput, finger_active, btn_debounce);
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

        empty_count = 0;

        if (rid == 0x01) {
            event_count++;
            process_mouse_as_touch(uinput, report, finger_active,
                                   vfinger_x, vfinger_y, btn_debounce);
        } else if (g_verbose && rid != 0x04) {
            fprintf(stderr, "[hid] unknown report id=0x%02x len=%u\n", rid, data_len);
        }

        std::this_thread::sleep_for(std::chrono::milliseconds(8));
    }

    fprintf(stdout, "Stats: poll=%lu ok=%lu fail=%lu events=%lu\n",
            poll_count, read_ok, read_fail, event_count);

    release_finger(uinput, finger_active, btn_debounce);

    fprintf(stdout, "Touchpad driver stopped.\n");
    return 0;
}
