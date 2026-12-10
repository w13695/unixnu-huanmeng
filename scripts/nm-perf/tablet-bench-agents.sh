#!/bin/zsh
# tablet-bench-agents.sh stop|restore|status
#
# Benchmark-time switch for background user agents on the tablet (the login user's gui/<uid> domain).
#   stop     launchctl disable + bootout each agent below; the disable persists across reboots (disabled.<uid>.plist
#            on the Data volume), so the agents stay off for every run until `restore`.
#   restore  launchctl enable each agent again; launchd starts them on demand or at the next login.
#   status   print which of them are disabled and which are running.
# Agreed with the user on 2026-12-10: off while benchmarking, back on for normal use. iCloud (cloudd), Find My,
# AirDrop/Handoff, Shortcuts (linkd) and Software Update are never touched. The system daemons trimmed for the
# same purpose live in the cd88bx kernel's boot policy (UniXNU-sheng 22423eb) and come back by booting an image
# without that policy.
set -u
HERE=${0:A:h}
SSHDIR=${HERE:h:h}/UniXNU/out/ssh
AGENTS=(com.apple.duetexpertd com.apple.photoanalysisd com.apple.mediaanalysisd com.apple.siriinferenced
        com.apple.siriknowledged com.apple.siriactionsd com.apple.biomesyncd com.apple.ndoagent
        com.apple.amsengagementd com.apple.financed com.apple.triald)
t() {
  timeout 60 ssh -i $SSHDIR/tablet_ed25519 -o IdentitiesOnly=yes -o UserKnownHostsFile=$SSHDIR/known_hosts \
    -o StrictHostKeyChecking=yes -o ConnectTimeout=8 -o BatchMode=yes \
    "$(<$SSHDIR/tablet-account)@$(<$SSHDIR/tablet-address)" "$@"
}
case ${1:-} in
  stop)    ACTION='launchctl disable gui/$U/$l && d=disabled || d=FAIL; launchctl bootout gui/$U/$l 2>/dev/null && r=stopped || r=not-running; echo "$l $d $r"' ;;
  restore) ACTION='launchctl enable gui/$U/$l && echo "$l enabled" || echo "$l FAIL"' ;;
  status)  ACTION='s=$(launchctl print-disabled gui/$U | grep -F "\"$l\"" | grep -o "disabled\|enabled"); launchctl print gui/$U/$l >/dev/null 2>&1 && r=loaded || r=not-loaded; echo "$l ${s:-default} $r"' ;;
  *) print -u2 "usage: tablet-bench-agents.sh stop|restore|status"; exit 2 ;;
esac
t "U=\$(id -u); for l in ${AGENTS[*]}; do $ACTION; done"
