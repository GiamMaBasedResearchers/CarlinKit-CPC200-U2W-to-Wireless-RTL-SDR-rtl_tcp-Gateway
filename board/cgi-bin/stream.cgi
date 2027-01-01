#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin

getp() { echo "$QUERY_STRING" | tr '&' '\n' | grep "^$1=" | head -n 1 | cut -d'=' -f2-; }

FREQ=$(getp freq)
GAIN=$(getp gain)
RATE=$(getp rate)

case "$FREQ" in ''|*[!0-9]*) FREQ=101000000 ;; esac
case "$GAIN" in ''|*[!0-9]*) GAIN=0 ;; esac
case "$RATE" in ''|*[!0-9]*) RATE=1024000 ;; esac

CUR_RATE=$(awk -F= '/^RATE=/{print $2}' /etc/sdr.conf 2>/dev/null)
if ! pidof rtl_tcp >/dev/null 2>&1 || [ "$CUR_RATE" != "$RATE" ]; then
  printf 'PORT=14423\nRATE=%s\n' "$RATE" > /etc/sdr.conf
  killall -9 rtl_tcp 2>/dev/null
  usleep 150000 2>/dev/null || sleep 1
  /usr/sbin/rtl_tcp -a 0.0.0.0 -p 14423 -s "$RATE" >/dev/null 2>&1 &
  usleep 450000 2>/dev/null || sleep 1
fi

send_cmd() {
  C=$1; V=$2
  B1=$(( (V >> 24) & 255 )); B2=$(( (V >> 16) & 255 ))
  B3=$(( (V >> 8) & 255 ));  B4=$(( V & 255 ))
  printf "\\$(printf '%03o' "$C")\\$(printf '%03o' "$B1")\\$(printf '%03o' "$B2")\\$(printf '%03o' "$B3")\\$(printf '%03o' "$B4")"
}

printf "Content-Type: application/octet-stream\r\nCache-Control: no-cache\r\n\r\n"

(
  send_cmd 2 "$RATE"
  send_cmd 1 "$FREQ"
  if [ "$GAIN" -eq 0 ]; then
    send_cmd 3 0
  else
    send_cmd 3 1
    send_cmd 4 "$GAIN"
  fi
  while sleep 2; do
    kill -0 $$ 2>/dev/null || exit 0
  done
) | nc 127.0.0.1 14423 2>/dev/null
