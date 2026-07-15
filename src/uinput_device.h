#pragma once

#include <cstdint>
#include <linux/input-event-codes.h>
#include <linux/uinput.h>
#include <string>

class UInputDevice {
public:
    static constexpr int MAX_CONTACTS = 5;
    static constexpr int MAX_X = 4762;
    static constexpr int MAX_Y = 3099;

    UInputDevice();
    ~UInputDevice();

    UInputDevice(const UInputDevice&) = delete;
    UInputDevice& operator=(const UInputDevice&) = delete;

    bool create();
    bool is_valid() const;
    void destroy();

    void send_event(uint16_t type, uint16_t code, int32_t value);
    void syn();

    void release_contact(int slot);
    void report_contact(int slot, int32_t x, int32_t y);

private:
    int fd_;
    bool contact_active_[MAX_CONTACTS]{};

    void enable_event_type(uint16_t type);
    void enable_key(uint16_t key);
    void enable_rel(uint16_t rel);
    void enable_abs(uint16_t abs);
    void set_abs_params(uint16_t axis, int32_t min, int32_t max,
                        int32_t fuzz, int32_t flat, int32_t resolution);
};
