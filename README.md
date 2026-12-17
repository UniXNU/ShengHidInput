# ShengHidInput

XNU `IOHIDDevice` input driver for `sheng` touch, stylus, and physical buttons.

- Exposes multitouch panels, Xiaomi Focus Pen and Smart Pen Gen 2 (P81c) digitizer/BLE pressure with integer One Euro filtering, and a dedicated Consumer Control (`0x0C/0x01`) service for instant single-press power and volume lock/wake.

Build and interface details: [documentation](https://unixnu.com/drivers/sheng-hid-input). Component sources and dependencies: [catalog](https://unixnu.com/reference/components).
