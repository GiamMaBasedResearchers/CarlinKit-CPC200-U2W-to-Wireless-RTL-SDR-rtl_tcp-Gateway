# CarlinKit CPC200-U2W to Wireless RTL-SDR (`rtl_tcp`) Gateway

<img width="1832" height="3238" alt="image" src="https://github.com/user-attachments/assets/46fb0473-99c7-467c-b96e-7241ff4f3464" />

Turn a CarlinKit CPC200-U2W (CarlinKit 3.0) wireless CarPlay adapter into a standalone, headless **Wi-Fi RTL-SDR (`rtl_tcp`) server**.

By unlocking root SSH access on the dongle's embedded Linux OS and cross-compiling a static `rtl_tcp` binary for its **ARMv7 (i.MX6UL)** processor, you can mount the dongle right next to your antenna (powered via a 5V USB supply or power bank) and stream raw I/Q radio data over Wi-Fi to **SDR++**, **SDR#**, **GQRX**, or **SDR Touch**—eliminating coaxial cable loss.

<img width="2772" height="1240" alt="image" src="https://github.com/user-attachments/assets/44183d27-6b84-437a-a4e1-6828bbf9a04a" />

---

### Release Overview
* **v1.0 (Core Headless Gateway):** Static ARMv7 `rtl_tcp` binary deployment on `192.168.50.2:14423` for external native SDR clients (SDR++, SDR#, GQRX, iOS/Android).
* **v1.1 (Embedded Web UI, CGI Control & Watchdog — `[DONE]`):** Added the `board/` firmware payload featuring a lightweight web dashboard (`www/index.html`, `www/sdr.js`), CGI control and streaming endpoints (`cgi-bin/gateway.cgi`, `cgi-bin/stream.cgi`), process supervisor (`script/sdr_watchdog.sh`), and automated startup orchestration (`script/start_main_service.sh`).

---

## 1. Target Hardware Specifications

While early CPC200-U2W revisions used an Atmel AT91SAM9260 (ARM9), newer hardware revisions (including units shipped with `2022.01.24` firmware) feature a significantly more capable SoC:

* **SoC / CPU:** Freescale / NXP **i.MX6 UltraLite** (ARM Cortex-A7, `armv7l`, NEON & VFPv4, USB 2.0 Hi-Speed Host)
* **Kernel:** Embedded Linux `3.14.52` (pre-configured with 16 MB TCP send/receive buffers)
* **Wi-Fi / BT:** Dual-Band 2.4 GHz / 5 GHz (Realtek 8822BS or Broadcom 4354S) + BT 4.1
* **Storage & Memory:** ~12.5 MB SPI Flash (`/dev/root`) / ~128 MB RAM (~60 MB `tmpfs`)
* **Default Network:** AP Mode at `192.168.50.2` (Default Wi-Fi password: `12345678`)

> **Performance Note:** Thanks to the i.MX6UL's USB 2.0 Hi-Speed controller and 16 MB kernel TCP buffers, the dongle easily sustains sample rates up to **2.4 MSPS** over Wi-Fi without dropping samples.

---

## 2. Prerequisites & Supported SDR Hardware

* A **CarlinKit CPC200-U2W** (tested on a unit originally running firmware `2022.01.24` with Green UI).
* An **RTL-SDR dongle** based on RTL2832U + R820T/R820T2:
  * **RTL-SDR Blog V3:** Fully supported out of the box, including **HF Direct Sampling (500 kHz – 24 MHz)** and software-controlled **4.5V Bias-T** for powering external LNAs and active antennas (e.g., L-Band Inmarsat/Iridium/GPS patch antennas).
  * **RTL-SDR Blog V4:** Requires recompiling `rtl_tcp` against the `rtlsdrblog/rtl-sdr-blog` fork to support the R828D tuner and built-in HF upconverter.
* A small **USB flash drive** (≤ 32 GB, formatted as **FAT32** with MBR partition table).
* A Linux environment (Ubuntu/Debian, WSL2, or Live USB) with `gcc-arm-linux-gnueabihf` (only needed if building from source).

---

## 3. Step-by-Step Guide

### Step 1: Unlock Root SSH Access via Custom Firmware

1. Download the unlocked custom firmware for the U2W from [ludwig-v/wireless-carplay-dongle-reverse-engineering](https://github.com/ludwig-v/wireless-carplay-dongle-reverse-engineering).
   * Depending on your hardware revision, use **`U2W_AUTOKIT_Update.img`** (from the `_AUTOKIT` directory—required even on some Green UI `2022.x` units) or **`U2W_Update.img`** (from the `LEGACY` directory).
2. Copy the `.img` file to the root directory of your FAT32 USB flash drive.
3. Plug the flash drive into the CarlinKit's female USB-A port and connect the dongle to a stable 5V USB power source.
4. Wait **2–4 minutes** while the status LED alternates **red and green**. Do not unplug power during flashing.
5. Once the LED returns solid and the dongle reboots, remove the USB flash drive.
6. Connect your PC to the CarlinKit Wi-Fi network (password: `12345678`) and verify root SSH access:

```bash
ssh root@192.168.50.2
```

---

### Step 2: Cross-Compile Static `rtl_tcp` for ARMv7 (`armv7l`)

Because the CarlinKit runs a minimal embedded rootfs with an older `glibc` and limited flash space (~1.2 MB free), `rtl_tcp` must be compiled **statically** (`-static`) with `libusb-1.0` embedded and stripped of debug symbols (~635 KB final size).

> **Pre-compiled Binary Available:** A ready-to-use, statically linked `rtl_tcp` binary (`armv7l`, stripped to ~635 KB) is included directly in the root of this repository. You can skip compilation and jump straight to **Step 3** unless you wish to build it from source.

On a Debian/Ubuntu host (or WSL2):

```bash
# 1. Install cross-compilation toolchain and build tools
sudo apt update && sudo apt install -y \
  git cmake build-essential gcc-arm-linux-gnueabihf g++-arm-linux-gnueabihf \
  autoconf libtool pkg-config

# 2. Cross-compile static libusb-1.0 (without udev)
git clone https://github.com/libusb/libusb.git
cd libusb
./autogen.sh \
  --host=arm-linux-gnueabihf \
  --prefix=/tmp/arm-sysroot \
  --enable-static \
  --disable-shared \
  --disable-udev
make -j$(nproc) && make install
cd ..

# 3. Cross-compile static librtlsdr / rtl_tcp
git clone https://github.com/osmocom/rtl-sdr.git
mkdir -p rtl-sdr/build && cd rtl-sdr/build
cmake .. \
  -DCMAKE_C_COMPILER=arm-linux-gnueabihf-gcc \
  -DCMAKE_INSTALL_PREFIX=/tmp/arm-sysroot \
  -DLIBUSB_INCLUDE_DIRS=/tmp/arm-sysroot/include/libusb-1.0 \
  -DLIBUSB_LIBRARIES=/tmp/arm-sysroot/lib/libusb-1.0.a \
  -DCMAKE_EXE_LINKER_FLAGS="-static -lpthread" \
  -DENABLE_ZEROCOPY=OFF
make -j$(nproc) rtl_tcp

# 4. Strip symbols to minimize binary footprint (~635 KB)
arm-linux-gnueabihf-strip src/rtl_tcp
```

---

### Step 3: Deploy and Configure Autostart

1. Copy the compiled `rtl_tcp` binary directly into the CarlinKit's persistent flash (`/usr/sbin/`):

```bash
scp rtl_tcp root@192.168.50.2:/usr/sbin/rtl_tcp
```

2. Log in via SSH (`ssh root@192.168.50.2`), set executable permissions, and verify free flash space:

```sh
chmod +x /usr/sbin/rtl_tcp
df -h /
```

3. Back up the original startup script and configure `rtl_tcp` to launch automatically at boot:

```sh
cp /script/start_main_service.sh /etc/start_main_service.sh.bak

cat << 'EOF' >> /script/start_main_service.sh

(
  sleep 20
  killall -9 ARMadb-driver 2>/dev/null
  /usr/sbin/rtl_tcp -a 0.0.0.0 -p 14423 -s 1024000 &
) &
EOF
```



<img width="2104" height="1163" alt="image" src="https://github.com/user-attachments/assets/483a6f8c-1a17-4a07-a785-7be3c8b2c3f7" />



> **Important Technical Caveat:** Do **not** comment out `runMainProcess ARMadb-driver` in `/script/start_main_service.sh`. On this firmware, `ARMadb-driver` initializes the Wi-Fi Access Point (`hostapd`). Waiting 20 seconds (`sleep 20`) allows the Wi-Fi AP to come up cleanly before terminating `ARMadb-driver` to free ~43 MB of RAM and release the USB host interface for `rtl_tcp`.

4. Power-cycle the dongle (unplug 5V power for 5 seconds and reconnect with the RTL-SDR attached).

---

### Step 3B: Deploy v1.1 Web Dashboard, CGI Gateway & Watchdog (`board/`)


<img width="1137" height="621" alt="image" src="https://github.com/user-attachments/assets/b0f88c8a-9fef-4d31-b895-d55681d97f23" />


If you want the full **v1.1** feature set—including browser-based control, live status telemetry, HTTP/CGI streaming, and automatic daemon recovery—deploy the `board/` directory structure onto the dongle's filesystem alongside `/usr/sbin/rtl_tcp`:

1. **Repository `board/` Layout:**
   * `board/cgi-bin/gateway.cgi` & `stream.cgi`: Backend CGI handlers for daemon control, configuration, and I/Q/audio web streaming.
   * `board/script/start_main_service.sh`: Boot orchestrator that initializes the Wi-Fi AP, releases `ARMadb-driver` RAM, and starts the SDR services.
   * `board/script/sdr_watchdog.sh`: Background supervisor that monitors `rtl_tcp` and restarts it automatically if a USB disconnect or hang occurs.
   * `board/www/index.html` & `sdr.js`: Client-side Web Dashboard served directly by the dongle's embedded HTTP server.


<img width="1141" height="867" alt="image" src="https://github.com/user-attachments/assets/513c5a6f-2a47-480c-9b40-35684c30b58d" />


2. **Copy `board/` files to the CarlinKit via SCP** (run from your local repository root):
   ```bash
   scp board/cgi-bin/* root@192.168.50.2:/www/cgi-bin/
   scp board/script/* root@192.168.50.2:/script/
   scp board/www/* root@192.168.50.2:/www/
   ```
   *(Note: Depending on your firmware's webroot path—typically `/www` or `/tmp/www`—verify the active HTTP document root with `ps | grep httpd` before copying).*


<img width="1180" height="907" alt="image" src="https://github.com/user-attachments/assets/d9d77616-995f-42a9-a464-662ac14f2c5d" />


3. **Set executable permissions on scripts and CGI binaries:**
   ```bash
   ssh root@192.168.50.2 "chmod +x /usr/sbin/rtl_tcp /script/start_main_service.sh /script/sdr_watchdog.sh /www/cgi-bin/*.cgi"
   ```


<img width="1157" height="575" alt="image" src="https://github.com/user-attachments/assets/20d0d9c7-54f0-4e08-8523-51cc692cc622" />


4. **Reboot or power-cycle** the dongle to initialize the watchdog and web interface.


<img width="1132" height="647" alt="image" src="https://github.com/user-attachments/assets/81d4b7a1-bed5-447f-9e9d-96d2ea6b257f" />


---

## 4. Connecting Your SDR Client

Because `rtl_tcp` uses a standard TCP/IP socket protocol, this gateway is natively cross-platform and works seamlessly across **Windows, Linux, macOS, Android, and iOS/iPadOS** (making it especially useful on iPhone and iPad, where direct USB RTL-SDR dongles are unsupported by iOS).

1. Wait ~20–25 seconds after powering on the CarlinKit for the Wi-Fi Access Point and `rtl_tcp` daemon to initialize.
2. Connect your device to the CarlinKit Wi-Fi network (default password: `12345678`).
   * *Mobile Tip (iOS & Android):* Disable mobile data, turn off *Wi-Fi Assist* (iOS), or tap *"Stay connected"* (Android) when prompted that the Wi-Fi network has no internet access, so traffic routes properly to `192.168.50.2`.
3. Open your preferred SDR client and select **`RTL-TCP`** (or **`RTL-SDR (TCP)`**) as the input source:
   * **Windows / Linux / macOS / Android:** [SDR++](https://github.com/AlexandreRouma/SDRPlusPlus), **SDR#**, **GQRX**, or **CubicSDR**
   * **iOS / iPadOS (iPhone & iPad):** **SDR Receiver**, **iSDR**, or **RTL-TCP**
4. Enter the gateway network details:
   * **Host / IP:** `192.168.50.2`
   * **Port:** `14423`
5. Click **Play / Start** and increase the **RF Gain** slider (e.g., `30–40 dB`, as `RTL-TCP` defaults to `0 dB` gain on initial connection).

> **Streaming Stability Note:** Unlike low-cost Wi-Fi microcontroller bridges that frequently suffer from audio dropouts or sample loss, this gateway leverages the CarlinKit kernel's pre-configured **16 MB TCP send/receive buffers** (`rmem_max` / `wmem_max`) and dual-band Wi-Fi radio, ensuring smooth, uninterrupted I/Q streaming at **1.024–2.4 MSPS** across desktop and mobile clients.

---

## 4B. Using the Embedded Web Dashboard (v1.1)

Once the `board/` payload is deployed, open `http://192.168.50.2` (or your router-assigned Client IP, e.g., `http://192.168.1.4`) in any desktop or mobile browser to manage the gateway across five tabs:

* **Telemetry & SDR:** Monitor CPU load, RAM usage, SoC temperature, CPU clock, uptime, and USB tuner status (`USB: DETECTED` vs. `USB: MISSING`), or restart `rtl_tcp` with a custom sample rate and TCP port.
* **SDR Spectrum:** Inspect real-time RF spectrum activity directly in the browser via `stream.cgi`.
* **Network (AP & Client):** Configure the standalone Access Point alongside Wi-Fi Client mode to connect the dongle to your home router for simultaneous LAN and Internet access.
* **RF & BT Scanner:** Run on-demand Wi-Fi access point and Bluetooth device/beacon scans using the onboard Realtek combo radio.
* **System & SSH:** Manage root credentials, inspect system status, and verify active watchdog supervision (`sdr_watchdog.sh`).

### Operational Tips & Hardware Behavior (v1.1)

* **Prefer 5 GHz Wi-Fi for High Sample Rates:** Connect your SDR client (or configure Wi-Fi Client mode) on **5 GHz** whenever possible. The 5 GHz band avoids 2.4 GHz congestion and provides much higher sustained throughput for **2.0–2.4 MSPS** I/Q streams.
* **Single-Radio Band Constraint During Scans:** Because the dongle uses a single dual-band Wi-Fi radio (`wlan0`/`wlan1` shared RF chain), if the **5 GHz** band is locked to an active router uplink (Client Mode), the **RF & BT Scanner** will currently scan **2.4 GHz Wi-Fi channels only** to avoid dropping the active 5 GHz connection.
* **Solid Red Status LED is Normal:** Once `start_main_service.sh` terminates `ARMadb-driver` to free ~43 MB of RAM and release the USB host bus, the chassis LED stays **solid red**. This simply indicates normal 5V power—not a boot or storage error.
* **USB Tuner Recovery (`USB: MISSING`):** If a sudden 5V power dip causes the RTL-SDR to drop off the USB bus while the SoC stays running, `sdr_watchdog.sh` monitors the daemon, or you can power-cycle the dongle for 5 seconds to re-enumerate the USB port.

---

## 5. Hardware, HF & L-Band Power Considerations

* **HF Bands (Direct Sampling on RTL-SDR V3):** Shortwave reception (500 kHz – 24 MHz) works natively over `rtl_tcp`. Enable **Direct Sampling (Q-Branch)** directly in your SDR client's source settings (remember to switch it back to *Disabled* for VHF/UHF/L-Band).
* **Bias-T & External LNA / Active Antennas (e.g., L-Band):** The included `rtl_tcp` binary supports remote Bias-T toggling (`4.5V` DC on the SMA port) via your SDR client (`Bias-T` checkbox in SDR++ / SDR#) or via CLI flag `-T 1` at startup. Ideal for mast-mounted LNAs and active L-Band patch antennas (1.5–1.7 GHz) without running extra power cables.
* **Power Supply & Current Draw:** Driving the dual-band Wi-Fi radio, an RTL-SDR V3, **and** an active LNA via Bias-T increases total current draw (~450–600 mA). Use a clean, regulated **5V / 2A** power supply (or a powered USB hub / USB Y-splitter cable) to prevent voltage drops, USB disconnects, or R820T2 PLL unlock errors.

* **Recovery:** If you ever need to revert the dongle back to standard wireless CarPlay mode, SSH into the device and run:

```sh
cp /etc/start_main_service.sh.bak /script/start_main_service.sh
rm -f /usr/sbin/rtl_tcp
```

Alternatively, place a different firmware version `.img` on a FAT32 USB flash drive to trigger a full bootloader reflash.

---

<img width="1832" height="3098" alt="image" src="https://github.com/user-attachments/assets/53f443d9-600a-4da2-9652-24a0fd875f25" />

<img width="1832" height="3379" alt="image" src="https://github.com/user-attachments/assets/101e1657-c7af-4fdb-8e51-7da4f8785ec7" />


## 6. Architecture, Benchmarks & Development Roadmap

For a deeper technical breakdown of the **i.MX6UL** hardware architecture, power consumption estimates by sample rate, side-by-side comparisons against Raspberry Pi, OpenWrt routers, and ESP32 MCUs, as well as the phased roadmap (`v1.1` Web Dashboard, `v2.0` Multi-User WebSDR & Autonomous Feeders, Multi-RTL-SDR arrays, and HackRF One support), see the dedicated documentation:

* **[Hardware Architecture, Benchmarks & Development Roadmap](./ARCHITECTURE_AND_ROADMAP.md)**

---

## Credits & References

* Firmware reverse engineering, custom images, and SSH access methods by [ludwig-v/wireless-carplay-dongle-reverse-engineering](https://github.com/ludwig-v/wireless-carplay-dongle-reverse-engineering).
* `rtl-sdr` / `rtl_tcp` userspace driver by [Osmocom](https://github.com/osmocom/rtl-sdr).


This application is for educational and navigation enthusiast purposes only. May contain errors or incomplete information.

This code provide from: "GiamMa-based researchers SDR R&D IoT" | @GiammaIoT2 License

This project is provided for research and educational purposes.
