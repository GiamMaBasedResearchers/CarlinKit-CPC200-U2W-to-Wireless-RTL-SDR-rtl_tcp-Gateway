# Hardware Architecture, Benchmarks & Development Roadmap

This document provides a deep-dive technical overview of the **CarlinKit CPC200-U2W (i.MX6UL)** hardware architecture, power and bandwidth benchmarks against alternative wireless RTL-SDR gateway platforms, and the phased roadmap for upcoming software and hardware enhancements (`v1.1`, `v2.0`, and experimental multi-SDR / HackRF expansions).

---

## 1. Detailed Target Hardware & OS Architecture

While first-generation CPC200-U2W units relied on an Atmel AT91SAM9260 (ARM9), newer hardware revisions (such as units originally shipped with firmware `2022.01.24` / Green UI) are built around an NXP/Freescale i.MX6 UltraLite SoC running an embedded Linux environment:

* **SoC / CPU:** Freescale / NXP **i.MX6 UltraLite** (`MCIMX6G2`), single-core ARM Cortex-A7 (`armv7l`, rev 5, part `0xc07`) with **NEON** SIMD and **VFPv4** hardware floating-point support.
* **Kernel & OS:** Embedded Linux `3.14.52+g94d07bb` (`#92 SMP PREEMPT`, BusyBox userland).
* **Network & TCP Stack Tuning:** Pre-configured out of the box with **16 MB TCP send/receive buffers** (`rmem_max = 16777216`, `wmem_max = 16777216`), `tcp_tw_reuse`, and high network backlog (`65536`), originally tuned for low-latency H.264 video streaming and ideal for high-throughput I/Q sample delivery.
* **USB Subsystem:** Integrated **ChipIdea USB 2.0 Hi-Speed (480 Mbps)** OTG/Host controller (`ci_otg`, exposed via `usbfs` at `/dev/bus/usb/001`).
* **Wireless Combo Module:** Realtek Dual-Band **2.4 GHz / 5 GHz Wi-Fi** connected via 4-bit **SDIO (`mmc0`)** + **Bluetooth** connected via **UART (`/dev/ttymxc2` @ 115200 baud)** using `rtk_hciattach` (`rtk_h5`) and the BlueZ stack.
* **Storage & Memory Layout:**
  * **SPI NOR Flash (`/dev/root`, JFFS2 on `mtd2`):** `12.5 MB` total (`11.8 MB` used with static `rtl_tcp` installed; `~756 KB` free).
  * **System RAM (`128 MB` total):** `60.3 MB` allocated to `tmpfs` (`/tmp`, `~54.3 MB` free in RAM for runtime buffers, web assets, and on-demand decoders) + `60.2 MB` `devtmpfs`.
* **Built-In System Daemons:**
  * **SSH Server:** `dropbear -B` (port `22`, passwordless root access once unlocked).
  * **AP & DHCP:** `hostapd` (`/etc/hostapd.conf`) + `udhcpd` (`/etc/udhcpd.conf`) + `mdnsd`.
  * **Embedded Web Server:** **`boa`** HTTP daemon with CGI support (persistent source in `/etc/boa/www` and `/etc/boa/cgi-bin`, copied to `/tmp/boa/` at boot).
  * **CarPlay Daemon:** `/usr/sbin/ARMadb-driver` (`218.6 KB`, consumes `~43 MB` RAM). Required during the first ~20 seconds of boot to initialize the Wi-Fi Access Point before being terminated to free RAM and release the USB bus.

---

## 2. Hardware & Ecosystem Comparison: Wireless RTL-SDR Gateway Solutions

The table below compares the repurposed **CarlinKit CPC200-U2W** against traditional DIY wireless SDR gateway platforms and open-source GitHub implementations across bandwidth, power consumption (host-only, host + RTL-SDR by sample rate, and active Bias-T LNA), HackRF compatibility, and multi-RTL-SDR scalability:

| Platform / GitHub Reference Project | SoC / Hardware Specs | Max Stable Bandwidth | Estimated Power Draw *(Host Only)* | Total Power Draw *(Host + RTL-SDR by Bandwidth)* | Active LNA / Bias-T Support & Extra Draw | HackRF One Support *(20 MHz Rated)* | Multi-RTL-SDR *(2x / 4x Devices + USB Hub)* | Approx. Cost | Setup Difficulty | Key Notes & Trade-Offs |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **CarlinKit CPC200-U2W** *(This Project)* | NXP **i.MX6UL** (ARM Cortex-A7 `armv7l`), 128 MB RAM, USB 2.0 Hi-Speed, Dual-Band Wi-Fi (2.4/5 GHz) | **2.0 – 2.4 MSPS** | **~0.75 – 1.2 W** *(150 – 240 mA @ 5V)* | **1 MSPS:** ~2.0 W *(400 mA)*<br>**2.4 MSPS:** ~2.5 – 2.8 W *(500 – 560 mA)* | **Yes** *(4.5V Bias-T via CLI `-T 1` or SDR++ toggle; adds `+0.2 – 0.5 W` / `+40 – 100 mA`; requires 5V/2A PSU)* | **2 – 4 MSPS** *(via `SoapyRemote` in `/tmp` RAM + dedicated 5V/500mA external power)* | **Yes**, via compact externally-powered 4-port USB 2.0 hub board *(e.g., Zero4U-style hub w/ 5V JST/pad input, +$10–$15)*:<br>**2x** @ 2.0 MSPS or **4x** @ 1.0 MSPS | **\$15 – \$25** *(used / surplus)* | **Medium** *(USB firmware flash + static binary)* | Best price-to-performance ratio; pre-enclosed, dual-band 5 GHz Wi-Fi, and 16 MB kernel TCP buffers eliminate sample drops. |
| **Raspberry Pi Zero 2 W / Pi 3B+** *(osmocom/rtl-sdr + slepp/rtlmux)* | Broadcom BCM2710A1 (Quad-Core Cortex-A53), 512 MB–1 GB RAM, USB 2.0, Wi-Fi | **2.4 MSPS** | **~1.2 – 2.5 W** *(240 – 500 mA @ 5V)* | **1 MSPS:** ~2.5 W *(500 mA)*<br>**2.4 MSPS:** ~3.5 – 4.2 W *(700 – 840 mA)* | **Yes** *(4.5V Bias-T via `rtl_biast` or SDR client; adds `+0.2 – 0.5 W` / `+40 – 100 mA`)* | **4 – 8 MSPS** *(Pi Zero 2 W)*<br>**8 – 12 MSPS** *(Pi 3B+ / 4B)* | **Yes**, via powered 4-port USB 2.0 hub *(+$10–$15)*:<br>**2x** @ 2.4 MSPS or **4x** @ 1.0–2.0 MSPS | **\$20 – \$45** *(+ case, SD card, OTG adapter)* | **Easy** *(Standard `apt` / prebuilt ARM binaries)* | Easiest ecosystem and native multi-client support via `rtlmux`, but relies on microSD cards (prone to corruption on sudden power cuts). |
| **OpenWrt Travel Mini-Router** *(openwrt/packages rtl-sdr / bclswl0827/rtl-sdr_openwrt)* | MIPS / ARM SoC (650 MHz–1 GHz), 64–128 MB RAM, USB 2.0 Host, 2.4 GHz Wi-Fi | **1.024 – 2.048 MSPS** | **~1.5 – 2.5 W** *(300 – 500 mA @ 5V)* | **1 MSPS:** ~2.8 W *(560 mA)*<br>**2.0 MSPS:** ~3.8 – 4.1 W *(760 – 820 mA)* | **Yes** *(4.5V Bias-T via `rtl_biast`; adds `+0.2 – 0.5 W` / `+40 – 100 mA`; watch router USB port current limit)* | **2 – 4 MSPS** *(limited by 2.4 GHz Wi-Fi & MIPS CPU)* | **Limited** *(2.4 GHz Wi-Fi bottleneck)*, requires powered 4-port USB 2.0 hub *(+$10–$15)*:<br>**2x** @ 1.0 MSPS or **4x** @ 0.25–0.5 MSPS | **\$25 – \$35** | **Easy – Medium** *(OpenWrt `opkg` install)* | Very reliable SPI flash storage and built-in LuCI web UI, but budget travel routers usually lack 5 GHz Wi-Fi, limiting sustained throughput. |
| **ESP32-S3 MCU** *(hardcoreerik/esp-rtl-sdr / XTR1984/xtrsdr)* | Xtensa LX7 Dual-Core (240 MHz), 512 KB SRAM + 8 MB PSRAM, USB 1.1 Full-Speed (12 Mbps), 2.4 GHz Wi-Fi | **0.25 – 0.9 MSPS** *(experimental)* | **~0.4 – 0.8 W** *(80 – 160 mA @ 5V)* | **0.25 MSPS:** ~1.6 W *(320 mA)*<br>**0.9 MSPS:** ~2.1 – 2.3 W *(420 – 460 mA)* | **Limited** *(requires custom GPIO/lib call in ESP-IDF; adds `+0.2 – 0.5 W`; must power VBUS externally)* | **Not Supported** *(USB 1.1 12 Mbps bottleneck)* | **Not Supported** *(Single USB 1.1 OTG pipe, no USB hub host stack)* | **\$5 – \$12** | **Hard** *(Custom ESP-IDF USB Host firmware)* | Severely bottlenecked by USB 1.1 (12 Mbps) and small lwIP TCP buffers; prone to sample drops and audio stuttering at higher rates. |
| **ESP32-P4 High-Speed MCU** *(SAMS0N1TE/esp32p4-rtl-sdr-v4 / davidcoulson/esphome-rtl433)* | RISC-V Dual-Core (400 MHz), 32 MB PSRAM, USB 2.0 Hi-Speed (480 Mbps), external Wi-Fi/Eth | **2.0 – 2.4 MSPS** *(USB 2.0 capable)* | **~0.8 – 1.5 W** *(160 – 300 mA @ 5V, +Wi-Fi chip)* | **1 MSPS:** ~2.2 W *(440 mA)*<br>**2.4 MSPS:** ~3.0 – 3.3 W *(600 – 660 mA)* | **Limited** *(requires custom ESP-IDF driver modification; adds `+0.2 – 0.5 W`)* | **Experimental** *(USB 2.0 capable, no `SoapyRemote` port)* | **Experimental** *(Requires custom TinyUSB hub driver + powered 4-port USB 2.0 hub)* | **\$20 – \$30** | **Hard** *(Bare-metal ESP-IDF C firmware)* | Solves the USB 1.1 bottleneck of older ESP32s, but lacks a full Linux TCP/IP stack and requires an external Wi-Fi co-processor (ESP32-C6). |
---

### Power Consumption Comparison (Total Draw at 5V: Host + RTL-SDR)

```mermaid
xychart-beta horizontal
    title "Total Power Draw by Gateway Platform & Sample Rate (Watts @ 5V)"
    x-axis ["ESP32-S3 (0.9 MSPS)", "CarlinKit U2W (1 MSPS)", "RPi Zero 2W (1 MSPS)", "CarlinKit U2W (2.4 MSPS)", "RPi Zero 2W / 3B+ (2.4 MSPS)", "OpenWrt Router (2 MSPS)"]
    y-axis "Power Consumption (Watts)" 0 --> 4.5
    bar [2.2, 2.0, 2.5, 2.65, 3.85, 3.95]
```


## 3. Phased Development Strategy

To keep the core `rtl_tcp` bridge lightweight, reliable, and easy to deploy, future developments are structured into three progressive milestones and a separate sibling repository for HackRF One:

* **Release `v1.0` — Minimal Headless Bridge *(Current Stable Release)*:**
  * Single static `armv7l` `rtl_tcp` binary (`~635 KB`) + autostart hook in `/script/start_main_service.sh`. Zero extra dependencies, compatible with desktop, Android, and iOS/iPadOS SDR clients.

* **Phase 1 / Release v1.1 — Smart Gateway & System Management — `[DONE]`:**
  * Implements **Roadmap Items 1, 6, 8, and 9** using only HTML5, JavaScript, and POSIX `/bin/sh` CGI scripts running on the onboard **`boa`** web server.
  * Delivers a browser-based control panel (CPU/RAM telemetry, one-click `rtl_tcp` restart, IP/Wi-Fi AP & Router Client configuration, SSH password management, Wi-Fi/Bluetooth environmental scanning, event-driven fast boot, and process watchdog) without touching C toolchains.

* **Phase 2 / Release v2.0 — Multi-User WebSDR, Remote VPN, Companion APK & Multi-RTL-SDR:**
  * Implements **Roadmap Items 2, 3, 4, 5, 7, 10a, 11,12 and 13** by cross-compiling compact static C/Go daemons (`rtl_mux` multiplexer, TCP-to-WebSocket bridge, on-demand `/tmp` RAM decoders, and WireGuard/Tailscale/ZeroTier remote VPN mesh) paired with a dedicated Android Companion APK / PWA, client-side JavaScript/WebAssembly DSP, `.plugin` feeder profiles, and multi-dongle USB hub support.

* **Phase 3 / Sibling Repository — `CarlinKit-CPC200-U2W-to-Wireless-HackRF-SoapyRemote-Gateway`:**
  * Dedicated repository for **Roadmap Item 10b** (`libhackrf` + `SoapySDR` + `SoapyHackRF` + `SoapyRemote` running in `/tmp` RAM), isolating the SoapySDR toolchain, external 500 mA power wiring, and 2–4 MSPS bandwidth tuning from the RTL-SDR codebase.


---

## 4. Complete Technical Roadmap (13 Planned Improvements)

1. **Web Dashboard (Status, Thermal Telemetry & Restart):**
   Leverage the built-in `boa` web server and CGI scripts (`/tmp/boa/cgi-bin`) to display CPU load, internal SoC temperature (`/sys/class/thermal/thermal_zone0/temp`), RAM usage, kernel uptime, and `rtl_tcp` status, and restart the service with a single click at zero extra memory overhead.

2. **Multi-User Multiplexer (`rtl_mux`, max 3 users, 1 Master):**
   Compile a lightweight TCP multiplexer in C to handle up to **3 concurrent clients**: the first connected client acts as **Master** (full control over frequency and gain), while the other 2 remain in **read-only** (listener) mode.

3. **Browser I/Q WebSocket + Client-Side Demodulation (JS/WASM):**
   Add a tiny static C TCP-to-WebSocket bridge to stream raw I/Q data to the browser, offloading DSP processing and audio demodulation to the client's CPU via JavaScript/WebAssembly.

4. **Ultra-Light RF Spectrum in the Browser:**
   Integrate a minimal spectrum analyzer and waterfall in HTML5 Canvas / WebGL (with low resolution or adjustable frame rate) into the web page to observe signals in real time without overloading either the dongle or the smartphone.

5. **Advanced Web Interface with Built-In Decoders (HTML/JS/WASM):**
   Serve a static web app (cached in `/tmp/boa/www`) featuring client-side analog demodulators (**WFM, NFM, AM, USB/LSB**) and lightweight browser-based digital decoders (**ADS-B, AIS, APRS, POCSAG, NAVTEX, WEFAX, SSTV, RTTY/PSK31, AX.25 Packet**, and **GRAVES 143.050 MHz** meteor scatter peak detection for **RMOB**) running entirely on the client's CPU without taxing the i.MX6UL.

6. **Browser-Based Network & Security Management (AP & Router Client Mode):**
   Create a CGI panel to modify the IP address, Wi-Fi SSID and password (`/etc/hostapd.conf`), and root SSH password (`passwd`), as well as enable **Wi-Fi Client mode (`wpa_supplicant`)** to connect the gateway directly to a home modem/router with Internet access.

7. **Autonomous Feeders & Web-Importable Plugin Architecture:**
   Integrate ultra-lightweight C decoders (loaded on-demand into `/tmp` RAM using the 54 MB of free space so flash memory is untouched) paired with **browser-importable `.plugin` configuration files (JSON/INI)** to stream standard data in real time to major providers without recompiling:
   * **AIS (162 MHz):** `AIS-catcher` / `rtl_ais` to **MarineTraffic**, **VesselFinder**, **AISHub** (NMEA UDP/TCP).
   * **ADS-B (1090 MHz):** `readsb` / `dump1090` to **ADSBExchange**, **adsb.lol**, **Flightradar24**, **FlightAware** (Beast/AVR).
   * **Weather Radiosondes (400–406 MHz):** Lightweight RS41/DFM decoders to **SondeHub**.
   * **ISM Telemetry / Weather (433/868 MHz):** `rtl_433` to **CWOP / MADIS**, **APRS-IS**, and **MQTT brokers / HTTP Webhooks**.
   * **Aviation Datalink (HATC — VHF / HF / L-Band):** `acarsdec` (VHF ACARS), `dumpvdl2` (VDL Mode 2), `dumphfdl` (HF ACARS/HFDL on RTL-SDR V3), and `jaero` (L-Band Inmarsat SATCOM with Bias-T LNA) to **Airframes.io** and **AvioADSB** (JSON over UDP/TCP).
   * **Utility Smart Metering (868 MHz W-MBus & Onboard BLE):** `rtl_wmbus` / `wmbusmeters` (water, gas, and electricity meters) paired with onboard **Bluetooth Low Energy (BLE)** sensor scanning to **MQTT / Home Assistant**.
   * **Amateur Radio Propagation & Meteor Scatter (RX-Only):** `rtlsdr-wsprd` / `direwolf` feeding **WSPRnet**, **PSKReporter**, and **APRS-IS**, plus browser client-side decoders for **NAVTEX**, **WEFAX**, **SSTV**, **RTTY/PSK**, and **GRAVES (143.050 MHz)** meteor scatter (**RMOB**).

8. **Wi-Fi & Bluetooth Environmental Scanning (Wardriving / Recon):** Utilize the onboard Realtek Wi-Fi (`iw` / `iwlist`) and Bluetooth Classic/BLE (`hcitool scan` / `lescan`) combo chips to perform scans of surrounding Wi-Fi networks and Bluetooth devices/beacons directly from the web dashboard.
   * **Planned v2.0 Full-Band Scan Mode:** Add an optional user-confirmed **Full 2.4 + 5 GHz Sweep** that displays a warning banner in the web UI, temporarily disconnects the active 5 GHz router uplink for ~5–8 seconds to unlock all 5 GHz channels on the shared Realtek radio, caches the scan results in `/tmp`, and automatically reconnects to the router.

9. **Boot Optimization, Watchdog, Calibration & Hardware Stability:**
   Strip unused Bluetooth/CarPlay daemons, replace the fixed `sleep 20` delay with an event-driven Wi-Fi and USB readiness check, add an automatic restart watchdog, support per-dongle persistent **PPM frequency offset**, default **RF Gain**, and **Bias-T** profiles, and validate thermal and 5V power stability under continuous outdoor load.

10. **Multi-SDR Expansion (up to 4 RTL-SDRs) & HackRF One Support:**
    * **Multi-RTL-SDR Array (2× at 2 MHz or up to 4× at 1 MHz each):** Connect up to 4 RTL-SDR dongles via an externally powered USB 2.0 hub (using unique EEPROM serial numbers `00000001`–`00000004`), running dedicated `rtl_tcp` instances or feeders on separate ports (`14423`–`14426`). Four dongles at **1.024 MSPS** generate roughly **8.19 MB/s (~65 Mbps)** combined, staying well within the limits of the USB 2.0 bus and 5 GHz SDIO Wi-Fi (using only ~12 MB of total RAM), enabling simultaneous monitoring of 4 distinct bands (e.g., AIS + ADS-B + 433 MHz Weather + free tuning).
    * **HackRF One Support (2–4 MHz real bandwidth out of 20 MHz theoretical):** Cross-compile `libhackrf`, `SoapySDR`, `SoapyHackRF`, and `SoapyRemote` for `armv7l` (loaded into `/tmp` RAM) with a dedicated external power supply (500 mA), setting the sample rate between **2 MSPS and 4 MSPS** to avoid saturating the single-core Cortex-A7 CPU and the SDIO Wi-Fi bus (which has a real-world ceiling of ~7–12 MB/s compared to the 40 MB/s required at 20 MSPS).

11. **Secure Remote Access & Mesh VPN Tunneling (WireGuard / Tailscale / ZeroTier in `/tmp` RAM):**
    * Deploy statically compiled ARMv7 VPN clients loaded on-demand into `/tmp` RAM (**Tailscale**, **ZeroTier**, or userspace **WireGuard** / reverse SSH tunnel) to access the Web Dashboard and `rtl_tcp` securely over the Internet from anywhere—bypassing carrier-grade NAT (CGNAT) without router port-forwarding.
    * Include **Remote Bandwidth Profiles** (e.g., `256 kSPS` / `1.024 MSPS` presets) in the Web UI to ensure smooth I/Q and audio streaming over 4G/5G cellular links.

12. **Dedicated Android Companion App (APK) & Installable PWA:**
    * Provide a lightweight **Android APK** (alongside an offline-capable Progressive Web App manifest) featuring automatic mDNS/LAN gateway discovery, one-tap launch into native Android SDR clients (**SDR++**, **SDR Touch**), push alerts for hardware watchdog events (`USB: MISSING` or SoC thermal thresholds), saved frequency/PPM/Bias-T presets, and seamless switching between local Wi-Fi (`192.168.50.2` / LAN) and remote VPN endpoints.

13. **Wideband RF Sweep & Fast Channel Scanner (`rtl_power` in `/tmp` RAM):**
    * Integrate an on-demand wideband spectrum sweeper (using statically compiled `rtl_power` / `rtl_power_fftw` in `/tmp` RAM) capable of scanning from **24 MHz to 1766 MHz** (or custom sub-bands such as Airband, Marine VHF, UHF, and ISM) and rendering a panoramic heatmap/peak table directly in the browser.
    * Include a **Fast Frequency / Memory Scanner** with configurable step size, dwell time, and dBFS squelch threshold—automatically pausing `rtl_tcp` during the sweep and retuning to any detected active peak with a single click.


### Release v1.1 Implementation Status (`board/`)
  - **Item 1 (Telemetry & Watchdog Control):** `[DONE]` — Implemented in `index.html`, `sdr.js`, and `gateway.cgi`.
  - **Item 4 (Browser RF Spectrum):** `[DONE]` — Live spectrum tab integrated via `stream.cgi`.
  - **Item 6 (AP & Router Client Mode):** `[DONE]` — Dual AP + `wpa_supplicant` router uplink supported in the **Network** tab (note: when 5 GHz is occupied by the router uplink, active Wi-Fi scanning automatically restricts to 2.4 GHz to preserve link stability).
  - **Item 8 (Wi-Fi & Bluetooth Scanner):** `[DONE]` — Integrated in the **RF & BT Scanner** tab.
  - **Item 9 (Watchdog & Service Supervision):** `[DONE]` — Implemented via `script/sdr_watchdog.sh` and `script/start_main_service.sh` (chassis LED remains solid red after `ARMadb-driver` termination).

