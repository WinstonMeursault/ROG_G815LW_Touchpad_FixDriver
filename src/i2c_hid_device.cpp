#include "i2c_hid_device.h"

#include <cerrno>
#include <cstring>
#include <fcntl.h>
#include <linux/i2c-dev.h>
#include <linux/i2c.h>
#include <sys/ioctl.h>
#include <unistd.h>

I2CHIDDevice::I2CHIDDevice() : fd_(-1) {}

I2CHIDDevice::I2CHIDDevice(I2CHIDDevice&& other) noexcept : fd_(other.fd_) {
    other.fd_ = -1;
}

I2CHIDDevice& I2CHIDDevice::operator=(I2CHIDDevice&& other) noexcept {
    if (this != &other) {
        close();
        fd_ = other.fd_;
        other.fd_ = -1;
    }
    return *this;
}

I2CHIDDevice::~I2CHIDDevice() {
    close();
}

bool I2CHIDDevice::open(const std::string& dev_path) {
    close();

    fd_ = ::open(dev_path.c_str(), O_RDWR);
    if (fd_ < 0) {
        fprintf(stderr, "I2CHIDDevice: failed to open %s: %s\n",
                dev_path.c_str(), strerror(errno));
        return false;
    }

    if (::ioctl(fd_, I2C_SLAVE, I2C_ADDR) < 0) {
        fprintf(stderr, "I2CHIDDevice: failed to set slave address 0x%02x: %s\n",
                I2C_ADDR, strerror(errno));
        close();
        return false;
    }

    return true;
}

bool I2CHIDDevice::is_open() const {
    return fd_ >= 0;
}

void I2CHIDDevice::close() {
    if (fd_ >= 0) {
        ::close(fd_);
        fd_ = -1;
    }
}

void I2CHIDDevice::send_command(Opcode opcode, const std::vector<uint8_t>& data) {
    if (!is_open()) return;

    uint16_t encoded = static_cast<uint16_t>(
        CMD_REG | (static_cast<uint16_t>(opcode) << 8)
    );

    if (data.empty()) {
        ::write(fd_, &encoded, sizeof(encoded));
    } else {
        std::vector<uint8_t> buf(sizeof(encoded) + data.size());
        std::memcpy(buf.data(), &encoded, sizeof(encoded));
        std::memcpy(buf.data() + sizeof(encoded), data.data(), data.size());
        ::write(fd_, buf.data(), buf.size());
    }
}

std::vector<uint8_t> I2CHIDDevice::read_input_register() {
    std::vector<uint8_t> buf(MAX_INPUT_LEN, 0);

    if (!is_open()) return buf;

    uint16_t reg = INPUT_REG;
    if (::write(fd_, &reg, sizeof(reg)) != static_cast<ssize_t>(sizeof(reg))) {
        return buf;
    }

    ssize_t n = ::read(fd_, buf.data(), MAX_INPUT_LEN);
    if (n < 0) {
        buf.resize(0);
    } else {
        buf.resize(static_cast<size_t>(n));
    }
    return buf;
}

void I2CHIDDevice::reset() {
    send_command(Opcode::RESET);
}

void I2CHIDDevice::set_power_on() {
    send_command(Opcode::SET_POWER, {0x00});
}
