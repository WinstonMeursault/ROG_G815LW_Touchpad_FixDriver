#include "uinput_device.h"

#include <cerrno>
#include <cstdio>
#include <cstring>
#include <fcntl.h>
#include <linux/input.h>
#include <sys/ioctl.h>
#include <unistd.h>

UInputDevice::UInputDevice() : fd_(-1) {}

UInputDevice::~UInputDevice() {
    destroy();
}

bool UInputDevice::create() {
    destroy();

    fd_ = ::open("/dev/uinput", O_WRONLY | O_NONBLOCK);
    if (fd_ < 0) {
        fprintf(stderr, "UInputDevice: failed to open /dev/uinput: %s\n",
                strerror(errno));
        return false;
    }

    // Enable event types
    enable_event_type(EV_KEY);
    enable_event_type(EV_ABS);
    enable_event_type(EV_REL);

    // Mouse buttons
    enable_key(BTN_LEFT);
    enable_key(BTN_RIGHT);
    enable_key(BTN_MIDDLE);
    // Touch support
    enable_key(BTN_TOUCH);
    enable_key(BTN_TOOL_FINGER);

    // Relative axes for mouse mode
    enable_rel(REL_X);
    enable_rel(REL_Y);
    enable_rel(REL_WHEEL);
    enable_rel(REL_HWHEEL);

    // Absolute axes for multi-touch
    enable_abs(ABS_MT_SLOT);
    enable_abs(ABS_MT_POSITION_X);
    enable_abs(ABS_MT_POSITION_Y);
    enable_abs(ABS_MT_TRACKING_ID);

    // Device properties
    ::ioctl(fd_, UI_SET_PROPBIT, INPUT_PROP_POINTER);
    ::ioctl(fd_, UI_SET_PROPBIT, INPUT_PROP_BUTTONPAD);

    // Set axis parameters
    set_abs_params(ABS_MT_SLOT, 0, MAX_CONTACTS - 1, 0, 0, 0);
    set_abs_params(ABS_MT_POSITION_X, 0, MAX_X, 0, 0, 0);
    set_abs_params(ABS_MT_POSITION_Y, 0, MAX_Y, 0, 0, 0);
    set_abs_params(ABS_MT_TRACKING_ID, -1, 65535, 0, 0, 0);

    // Device identity
    struct uinput_setup setup;
    memset(&setup, 0, sizeof(setup));
    setup.id.bustype = BUS_USB;
    setup.id.vendor = 0x0b05;   // ASUSTeK
    setup.id.product = 0x19b6;
    setup.id.version = 1;
    snprintf(setup.name, UINPUT_MAX_NAME_SIZE, "ASUS ROG Strix G18 Touchpad");
    setup.ff_effects_max = 0;

    if (::ioctl(fd_, UI_DEV_SETUP, &setup) < 0) {
        fprintf(stderr, "UInputDevice: UI_DEV_SETUP failed: %s\n",
                strerror(errno));
        destroy();
        return false;
    }

    if (::ioctl(fd_, UI_DEV_CREATE) < 0) {
        fprintf(stderr, "UInputDevice: UI_DEV_CREATE failed: %s\n",
                strerror(errno));
        destroy();
        return false;
    }

    return true;
}

bool UInputDevice::is_valid() const {
    return fd_ >= 0;
}

void UInputDevice::destroy() {
    if (fd_ >= 0) {
        ::ioctl(fd_, UI_DEV_DESTROY);
        ::close(fd_);
        fd_ = -1;
    }
}

void UInputDevice::send_event(uint16_t type, uint16_t code, int32_t value) {
    if (!is_valid()) return;

    struct input_event ev;
    memset(&ev, 0, sizeof(ev));
    ev.type = type;
    ev.code = code;
    ev.value = value;

    if (::write(fd_, &ev, sizeof(ev)) != sizeof(ev)) {
        fprintf(stderr, "UInputDevice: write event failed: %s\n", strerror(errno));
    }
}

void UInputDevice::syn() {
    send_event(EV_SYN, SYN_REPORT, 0);
}

void UInputDevice::release_contact(int slot) {
    if (slot < 0 || slot >= MAX_CONTACTS) return;
    if (!contact_active_[slot]) return;

    send_event(EV_ABS, ABS_MT_SLOT, slot);
    send_event(EV_ABS, ABS_MT_TRACKING_ID, -1);
    syn();
    contact_active_[slot] = false;
}

void UInputDevice::report_contact(int slot, int32_t x, int32_t y) {
    if (slot < 0 || slot >= MAX_CONTACTS) return;

    send_event(EV_ABS, ABS_MT_SLOT, slot);
    send_event(EV_ABS, ABS_MT_TRACKING_ID, slot);
    send_event(EV_ABS, ABS_MT_POSITION_X, x);
    send_event(EV_ABS, ABS_MT_POSITION_Y, y);
    syn();
    contact_active_[slot] = true;
}

void UInputDevice::enable_event_type(uint16_t type) {
    ::ioctl(fd_, UI_SET_EVBIT, type);
}

void UInputDevice::enable_key(uint16_t key) {
    ::ioctl(fd_, UI_SET_KEYBIT, key);
}

void UInputDevice::enable_rel(uint16_t rel) {
    ::ioctl(fd_, UI_SET_RELBIT, rel);
}

void UInputDevice::enable_abs(uint16_t abs) {
    ::ioctl(fd_, UI_SET_ABSBIT, abs);
}

void UInputDevice::set_abs_params(uint16_t axis, int32_t min, int32_t max,
                                   int32_t fuzz, int32_t flat,
                                   int32_t resolution) {
    struct uinput_abs_setup abs_setup;
    memset(&abs_setup, 0, sizeof(abs_setup));
    abs_setup.code = axis;
    abs_setup.absinfo.value = 0;
    abs_setup.absinfo.minimum = min;
    abs_setup.absinfo.maximum = max;
    abs_setup.absinfo.fuzz = fuzz;
    abs_setup.absinfo.flat = flat;
    abs_setup.absinfo.resolution = resolution;

    ::ioctl(fd_, UI_ABS_SETUP, &abs_setup);
}
