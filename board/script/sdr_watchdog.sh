#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
CONF=/etc/sdr.conf

while true; do
  [ -f "$CONF" ] && . "$CONF"
  [ -z "$PORT" ] && PORT=14423
  [ -z "$RATE" ] && RATE=1024000

  if ! pidof boa >/dev/null 2>&1; then
    mkdir -p /tmp/boa && cp -r /etc/boa/www /etc/boa/cgi-bin /tmp/boa/ 2>/dev/null && boa
  fi

  USB_OK=0
  lsusb 2>/dev/null | grep -q '0bda:2838' && USB_OK=1
  [ "$USB_OK" -eq 0 ] && grep -qi '2838' /sys/bus/usb/devices/*/idProduct 2>/dev/null && USB_OK=1

  if [ "$USB_OK" -eq 1 ] && ! pidof rtl_tcp >/dev/null 2>&1; then
    /usr/sbin/rtl_tcp -a 0.0.0.0 -p "$PORT" -s "$RATE" >/dev/null 2>&1 &
  fi

  # Green LED (GPIO 9): ON when SDR dongle and rtl_tcp are active, OFF otherwise
  if [ "$USB_OK" -eq 1 ] && pidof rtl_tcp >/dev/null 2>&1; then
    [ -d /sys/class/gpio/gpio9 ] && echo 1 > /sys/class/gpio/gpio9/value
  else
    [ -d /sys/class/gpio/gpio9 ] && echo 0 > /sys/class/gpio/gpio9/value
  fi

  sleep 5
done
