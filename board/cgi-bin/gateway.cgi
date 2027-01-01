#!/bin/sh
export PATH=/tmp/bin:/bin:/sbin:/usr/bin:/usr/sbin

printf "Content-Type: application/json\r\nCache-Control: no-cache\r\n\r\n"

CONF=/etc/sdr.conf
[ -f "$CONF" ] || printf "PORT=14423\nRATE=1024000\n" > "$CONF"
. "$CONF"

urldecode() { printf '%b' "$(echo "$1" | sed 's/+/ /g;s/%/\\x/g')"; }
getp() { echo "$QUERY_STRING" | tr '&' '\n' | grep "^$1=" | head -n 1 | cut -d'=' -f2-; }
esc() { printf '%s' "$1" | sed 's/\\/\\\\/g; s/"/\\"/g; s/\r//g; s/\n/ /g'; }

ACT=$(getp action)
[ -z "$ACT" ] && ACT=telemetry

case "$ACT" in
  telemetry)
    read _ u1 n1 s1 i1 w1 q1 sq1 _ < /proc/stat
    usleep 150000 2>/dev/null || sleep 1
    read _ u2 n2 s2 i2 w2 q2 sq2 _ < /proc/stat
    t1=$((u1+n1+s1+i1+w1+q1+sq1))
    t2=$((u2+n2+s2+i2+w2+q2+sq2))
    dt=$((t2-t1)); di=$((i2-i1))
    [ "$dt" -gt 0 ] && CPU=$(((dt-di)*100/dt)) || CPU=0

    MT=$(awk '/MemTotal:/ {print $2}' /proc/meminfo)
    MF=$(awk '/MemFree:/ {print $2}' /proc/meminfo)
    MU=$((MT-MF)); MP=$((MU*100/MT))
    TR=$(cat /sys/class/thermal/thermal_zone0/temp 2>/dev/null || echo 0)
    TEMP=$((TR/1000))
    FR=$(cat /sys/devices/system/cpu/cpu0/cpufreq/cpuinfo_cur_freq 2>/dev/null || echo 0)
    FREQ=$((FR/1000))
    UP=$(cut -d'.' -f1 /proc/uptime)

    USB=0
    lsusb 2>/dev/null | grep -q '0bda:2838' && USB=1
    [ "$USB" -eq 0 ] && grep -qi '2838' /sys/bus/usb/devices/*/idProduct 2>/dev/null && USB=1

    SP=$(pidof rtl_tcp 2>/dev/null | awk '{print $1}')
    [ -n "$SP" ] && SR=1 || SR=0
    WP=$(ps | grep 'sdr_watchdog.sh' | grep -v grep | awk '{print $1}' | head -n 1)
    [ -n "$WP" ] && WR=1 || WR=0
    WIP=$(ifconfig wlan0 2>/dev/null | awk '/inet addr:/ {sub("addr:","",$2); print $2}')
    SIP=$(ifconfig sta0 2>/dev/null | awk '/inet addr:/ {sub("addr:","",$2); print $2}')

    printf '{"ok":true,"cpu":%s,"mem_used_kb":%s,"mem_tot_kb":%s,"mem_pct":%s,"temp":%s,"freq":%s,"uptime":%s,"usb":%s,"sdr_run":%s,"sdr_pid":"%s","sdr_port":%s,"sdr_rate":%s,"wd_run":%s,"wlan_ip":"%s","sta_ip":"%s"}\n' \
      "$CPU" "$MU" "$MT" "$MP" "$TEMP" "$FREQ" "$UP" "$USB" "$SR" "$SP" "$PORT" "$RATE" "$WR" "$WIP" "$SIP"
    ;;

  restart_sdr)
    NR=$(getp rate); NP=$(getp port)
    case "$NR" in ''|*[!0-9]*) NR="$RATE" ;; esac
    case "$NP" in ''|*[!0-9]*) NP="$PORT" ;; esac
    printf 'PORT=%s\nRATE=%s\n' "$NP" "$NR" > "$CONF"
    killall -9 rtl_tcp 2>/dev/null
    usleep 300000 2>/dev/null || sleep 1
    /usr/sbin/rtl_tcp -a 0.0.0.0 -p "$NP" -s "$NR" >/dev/null 2>&1 &
    usleep 500000 2>/dev/null || sleep 1
    SP=$(pidof rtl_tcp 2>/dev/null | awk '{print $1}')
    [ -n "$SP" ] && printf '{"ok":true,"pid":"%s"}\n' "$SP" || printf '{"ok":false,"err":"Failed to start rtl_tcp (check USB dongle)"}\n'
    ;;

  net_get)
    S=$(cat /etc/wifi_name 2>/dev/null || grep '^ssid=' /etc/hostapd.conf | cut -d'=' -f2-)
    P=$(riddleBoxCfg -g WifiPassword 2>/dev/null)
    [ -z "$P" ] && P=$(grep '^wpa_passphrase=' /etc/hostapd.conf | cut -d'=' -f2-)
    C=$(riddleBoxCfg -g WiFiChannel 2>/dev/null)
    [ -z "$C" ] && C=$(grep '^channel=' /etc/hostapd.conf | cut -d'=' -f2-)
    I=$(riddleBoxCfg -g BoxIp 2>/dev/null)
    [ -z "$I" ] && I=$(ifconfig wlan0 2>/dev/null | awk '/inet addr:/ {sub("addr:","",$2); print $2}')
    SIP=$(ifconfig sta0 2>/dev/null | awk '/inet addr:/ {sub("addr:","",$2); print $2}')
    printf '{"ok":true,"ssid":"%s","pass":"%s","chan":"%s","ip":"%s","sta_ip":"%s"}\n' "$(esc "$S")" "$(esc "$P")" "$C" "$I" "$SIP"
    ;;

  net_ap)
    NS=$(urldecode "$(getp ssid)"); NP=$(urldecode "$(getp pass)"); NC=$(getp chan); NI=$(getp ip)
    [ ${#NP} -lt 8 ] && printf '{"ok":false,"err":"WPA2 password must be at least 8 characters"}\n' && exit 0
    [ -n "$NS" ] && printf '%s' "$NS" > /etc/wifi_name && sed -i "s/^ssid=.*/ssid=$NS/" /etc/hostapd.conf
    [ -n "$NP" ] && riddleBoxCfg -s WifiPassword "$NP" >/dev/null 2>&1 && sed -i "s/^wpa_passphrase=.*/wpa_passphrase=$NP/" /etc/hostapd.conf
    if [ -n "$NC" ]; then
      riddleBoxCfg -s WiFiChannel "$NC" >/dev/null 2>&1
      [ "$NC" -le 14 ] 2>/dev/null && sed -i 's/^hw_mode=.*/hw_mode=g/' /etc/hostapd.conf || sed -i 's/^hw_mode=.*/hw_mode=a/' /etc/hostapd.conf
      sed -i "s/^channel=.*/channel=$NC/" /etc/hostapd.conf
    fi
    if [ -n "$NI" ]; then
      riddleBoxCfg -s BoxIp "$NI" >/dev/null 2>&1
      SUB=${NI%.*}
      sed -i "s/192\.168\..*\.100/${SUB}.100/" /etc/udhcpd.conf
      sed -i "s/192\.168\..*\.200/${SUB}.200/" /etc/udhcpd.conf
    fi
    sync
    (sleep 1; killall hostapd udhcpd 2>/dev/null; /script/start_bluetooth_wifi.sh >/dev/null 2>&1) &
    printf '{"ok":true,"msg":"AP configuration saved. Restarting Wi-Fi..."}\n'
    ;;

  net_sta)
    STASSID=$(urldecode "$(getp ssid)")
    STAPASS=$(urldecode "$(getp pass)")
    [ -z "$STASSID" ] && printf '{"ok":false,"err":"Target SSID is required"}\n' && exit 0
    ifconfig sta0 up 2>/dev/null
    if [ ! -x /tmp/bin/wpa_supplicant ] && [ -f /etc/wpa_bundle.tar.gz ]; then tar -xzf /etc/wpa_bundle.tar.gz -C /tmp/; chmod +x /tmp/bin/wpa_supplicant.bin /tmp/lib/ld-musl-armhf.so.1; printf "#!/bin/sh
exec /tmp/lib/ld-musl-armhf.so.1 --library-path /tmp/lib /tmp/bin/wpa_supplicant.bin "$@"
" > /tmp/bin/wpa_supplicant; chmod +x /tmp/bin/wpa_supplicant; fi
    if [ -x /tmp/bin/wpa_supplicant ]; then
      killall wpa_supplicant udhcpc 2>/dev/null
      printf 'ctrl_interface=/var/run/wpa_supplicant\nnetwork={\n ssid="%s"\n psk="%s"\n}\n' "$STASSID" "$STAPASS" > /etc/wpa_supplicant.conf
      /tmp/bin/wpa_supplicant -D nl80211,wext -i sta0 -c /etc/wpa_supplicant.conf -B >/dev/null 2>&1
      udhcpc -i sta0 -b -p /var/run/udhcpc.sta0.pid >/dev/null 2>&1; sleep 3
      SIP=$(ifconfig sta0 2>/dev/null | awk '/inet addr:/ {sub("addr:","",$2); print $2}')
      [ -n "$SIP" ] && printf '{"ok":true,"msg":"Connected to %s (IP: %s)"}\n' "$(esc "$STASSID")" "$SIP" || printf '{"ok":false,"err":"DHCP failed on sta0"}\n'
    else
      printf '{"ok":false,"err":"wpa_supplicant binary not installed on firmware"}\n'
    fi
    ;;

  scan_wifi)
    ifconfig sta0 up 2>/dev/null
    SV=$(ls /proc/net/rtl*/sta0/survey_info 2>/dev/null | head -n 1)
    if [ -n "$SV" ]; then
      echo 1 > "$SV" 2>/dev/null
      sleep 2
      IT=$(awk 'NR>1 && NF>=8 {
        b=$2; c=$3; r=$4; f=$8;
        band=((c+0)<=14 ? "2.4 GHz" : "5 GHz");
        s="";
        for(i=9;i<=NF;i++) s=(s==""?$i:s" "$i);
        gsub(/"/,"\\\"",s);
        if(s=="") s="<Hidden>";
        printf "%s{\"bssid\":\"%s\",\"ch\":\"%s\",\"band\":\"%s\",\"rssi\":\"%s\",\"sec\":\"%s\",\"ssid\":\"%s\"}",(n++?",":""),b,c,band,r,f,s
      }' "$SV")
      printf '{"ok":true,"nets":[%s]}\n' "$IT"
    else
      printf '{"ok":false,"err":"Realtek survey_info interface not found"}\n'
    fi
    ;;

  scan_bt)
    hciconfig hci0 up 2>/dev/null
    OUT=$(hcitool scan --length=4 --flush 2>/dev/null)
    IT=$(echo "$OUT" | awk 'NR>1 && NF>=2 {
      m=$1; s="";
      for(i=2;i<=NF;i++) s=(s==""?$i:s" "$i);
      gsub(/"/,"\\\"",s);
      if(s=="") s="Unknown Device";
      printf "%s{\"mac\":\"%s\",\"name\":\"%s\"}",(n++?",":""),m,s
    }')
    printf '{"ok":true,"devs":[%s]}\n' "$IT"
    ;;

  ssh_pass)
    NP=$(urldecode "$(getp pass)")
    [ ${#NP} -lt 6 ] && printf '{"ok":false,"err":"Minimum 6 characters required"}\n' && exit 0
    echo "root:$NP" | chpasswd >/dev/null 2>&1 && sed -i 's/dropbear -B/dropbear/g' /etc/init.d/rcS && sync && printf '{"ok":true,"msg":"SSH password updated and blank-password login disabled."}\n' || printf '{"ok":false,"err":"chpasswd failed"}\n'
    ;;

  reboot)
    printf '{"ok":true,"msg":"Rebooting system..."}\n'
    (sleep 1; sync; reboot) &
    ;;

  *)
    printf '{"ok":false,"err":"Invalid action"}\n'
    ;;
esac
