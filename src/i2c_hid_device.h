#pragma once

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

class I2CHIDDevice {
public:
    static constexpr uint8_t I2C_ADDR = 0x15;
    static constexpr uint16_t INPUT_REG = 0x0003;
    static constexpr uint16_t CMD_REG = 0x0005;
    static constexpr size_t MAX_INPUT_LEN = 52;

    enum class Opcode : uint8_t {
        RESET = 0x01,
        GET_REPORT = 0x02,
        SET_REPORT = 0x03,
        GET_IDLE = 0x04,
        SET_IDLE = 0x05,
        GET_PROTOCOL = 0x06,
        SET_PROTOCOL = 0x07,
        SET_POWER = 0x08,
    };

    I2CHIDDevice();
    ~I2CHIDDevice();

    I2CHIDDevice(const I2CHIDDevice&) = delete;
    I2CHIDDevice& operator=(const I2CHIDDevice&) = delete;
    I2CHIDDevice(I2CHIDDevice&& other) noexcept;
    I2CHIDDevice& operator=(I2CHIDDevice&& other) noexcept;

    bool open(const std::string& dev_path);
    bool is_open() const;
    void close();

    void send_command(Opcode opcode, const std::vector<uint8_t>& data = {});
    std::vector<uint8_t> read_input_register();
    void reset();
    void set_power_on();

private:
    int fd_;
};
