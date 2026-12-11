#!/bin/zsh
# tablet-power-policy.sh [--check | --apply | --revert]
#
# Battery-side idle-sleep policy for sheng (HANDOFF TODO-2). With the stock `pmset -b sleep 0`,
# `powernap 1` and `tcpkeepalive 1` the tablet never idle-sleeps on battery: a 2 h unplugged
# screen-off run averaged 1.955 W (5.4 %/h) with `[sleep] sleeps=0`, while a real platform sleep
# (lid) averaged ~0.73 W (~1.9 %/h) over 5.9 h on cd88ce5.
#
#   --check   (default) read-only: show the battery settings and what differs from the policy.
#   --apply   save the current battery settings under UniXNU/out/power-policy/, then set the policy.
#             Runs `sudo pmset` on the tablet through `ssh -t`, so you type the tablet password.
#   --revert  restore the battery settings saved by the last --apply (also via sudo).
#
# The AC side (-c) is left untouched. The tablet address comes from $TABLET_ADDR, else
# UniXNU/out/ssh/tablet-address (both stay out of git).
set -u
HERE=${0:A:h}
ROOT=${HERE:h}
SSHDIR=$ROOT/UniXNU/out/ssh
SAVE=$ROOT/UniXNU/out/power-policy
MODE=${1:---check}

# Policy: idle sleep 5 min after the last input (display sleeps at 2 min), no Power Nap
# dark wakes, no TCP keepalive wakes. Push/Find My will not reach the tablet while asleep.
typeset -A POLICY=(sleep 5 displaysleep 2 powernap 0 tcpkeepalive 0)

ADDR=${TABLET_ADDR:-$(<"$SSHDIR/tablet-address")}
KNOWN=$(<"$SSHDIR/tablet-address")
SSH=(ssh -i "$SSHDIR/tablet_ed25519" -o IdentitiesOnly=yes -o UserKnownHostsFile="$SSHDIR/known_hosts"
     -o HostKeyAlias="$KNOWN" -o StrictHostKeyChecking=yes -o ConnectTimeout=8)
TARGET="$(<"$SSHDIR/tablet-account")@$ADDR"

battery_settings() {
  "${SSH[@]}" -o BatchMode=yes "$TARGET" 'pmset -g custom' |
    awk '/^Battery Power:/{b=1; next} /^[A-Z].*:$/{b=0} b && NF==2 {print $1, $2}'
}

case $MODE in
  --check)
    cur=$(battery_settings) || { print -u2 "ssh failed"; exit 1 }
    drift=0
    for k v in ${(kv)POLICY}; do
      have=$(print -r -- "$cur" | awk -v k=$k '$1==k {print $2}')
      if [[ $have == $v ]]; then print "ok    $k=$have"; else print "DIFF  $k=${have:-unset} (policy $v)"; drift=1; fi
    done
    exit $drift ;;
  --apply)
    mkdir -p "$SAVE"
    battery_settings > "$SAVE/battery-before.txt" || { print -u2 "ssh failed"; exit 1 }
    args=()
    for k v in ${(kv)POLICY}; do args+=($k $v); done
    print "saved current battery settings to $SAVE/battery-before.txt"
    print "running on the tablet: sudo pmset -b ${args[*]}"
    "${SSH[@]}" -t "$TARGET" "sudo pmset -b ${args[*]}" && exec "$0" --check ;;
  --revert)
    [[ -s $SAVE/battery-before.txt ]] || { print -u2 "nothing saved in $SAVE"; exit 2 }
    args=()
    while read -r k v; do
      [[ -n ${POLICY[$k]-} ]] && args+=($k $v)
    done < "$SAVE/battery-before.txt"
    print "running on the tablet: sudo pmset -b ${args[*]}"
    "${SSH[@]}" -t "$TARGET" "sudo pmset -b ${args[*]}" ;;
  *) print -u2 "usage: ${0:t} [--check|--apply|--revert]"; exit 2 ;;
esac
