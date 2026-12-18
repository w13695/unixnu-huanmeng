#!/bin/zsh
# cp2077_matrix.sh <label> [--preset 1024x768|1024x724-q3] [--env-profile unplugged-ambient|cooler-or-ac]
#                  [--manage-agents] [--host <host|user@host>] [--screenshot] [--allow-driver-change]
#                  [--a 'VAR=VALUE ...'] [--a-pre CMD] [--b 'VAR=VALUE ...'] [--b-pre CMD] [--reps 3] [--cool 50]
#                  [--sustain-min 18] [--sustain-reps 3] [--sustain-group a|b] [--sample 2] [--ambient <c>]
#                  [--power-source input-meter|external-meter|battery-proxy|unknown] [--power-log <path>]
#                  [--continuous-command <remote fixed-route command>] [--dry-run]
#
# The measurement plan of docs/superpowers/plans/2026-12-17-sheng-perf-suite-desktop-cp2077-30fps-ecosystem-plan.md as one command:
#
#   1. --reps short CP2077 benchmarks per group, interleaved A B, B A, A B, ..., each after the GPU has cooled below --cool C, so
#      that both groups start from the same temperature and a drift of the tablet or the room hits both alike;
#   2. a sustained phase for both A and B when both groups are present. Each group gets --sustain-reps runs of at least
#      --sustain-min minutes, and each run retains the display/compositor and power evidence required for a combination verdict;
#   3. UniXNU/out/bench/<label>-matrix.md: the comparison with strict env_profile/preset/CDHash gates (cp2077_compare.py)
#      and the sustained runs in order.
#
# Without --b and --b-pre there is one group only: a baseline. A group is a set of environment variables for the game and, with
# --a-pre / --b-pre, a command run on the tablet before each of its runs (to set a sysctl, say; it must not ask for a password,
# and it has to set the state fully, because the other group's command ran before it).
#
# Runs are <label>-a1, -b1, ... and <label>-s-01, ... under UniXNU/out/bench/ (see cp2077_bench.sh). No profiling here: a run
# with P0-1 captures is not a score. --dry-run prints the runs and starts nothing. A full matrix takes over an hour; keep the
# tablet unlocked and do not plug or unplug the charger on the way.
set -u
set -o pipefail
HERE=${0:A:h}
ROOT=${UNIXNU_WORKSPACE:-${"$(git -C $HERE rev-parse --path-format=absolute --git-common-dir)":h}}
LABEL=${1:?usage: cp2077_matrix.sh <label> [--preset 1024x768|1024x724-q3] [--env-profile unplugged-ambient|cooler-or-ac] [--manage-agents] [--host HOST] [--screenshot] [--allow-driver-change] [--a ENVS] [--b ENVS] [--a-pre CMD] [--b-pre CMD] [--reps 3] [--cool 50] [--sustain-min 18] [--sustain-reps 3] [--sustain-group a|b] [--sample 2] [--ambient <c>] [--power-source <source>] [--power-log <path>] [--continuous-command <remote fixed-route command>] [--dry-run]}
shift
typeset -A ENVS PRE
ENVS=(a '' b '') PRE=(a '' b '')
GROUPS_USED=(a)
REPS=3 COOL=50 SUSTAIN=18 SUSTAIN_REPS=3 SUSTAIN_REPS_EXPLICIT=0 SUSTAIN_GROUP= SUSTAIN_GROUP_EXPLICIT=0 SAMPLE=2 AMBIENT= DRY=0
POWER_SOURCE=unknown POWER_LOG= CONTINUOUS_COMMAND=
PRESET=1024x768 ENV_PROFILE=unplugged-ambient MANAGE_AGENTS=0 HOST_ARG=${TABLET_HOST:-} SCREENSHOT=0 ALLOW_DRIVER_CHANGE=0
while (( $# )); do
  case $1 in
    --dry-run) DRY=1; shift; continue ;;
    --manage-agents) MANAGE_AGENTS=1; shift; continue ;;
    --screenshot) SCREENSHOT=1; shift; continue ;;
    --allow-driver-change) ALLOW_DRIVER_CHANGE=1; shift; continue ;;
    --a|--b|--a-pre|--b-pre|--reps|--cool|--sustain-min|--sustain-reps|--sustain-group|--sample|--ambient|--power-source|--power-log|--continuous-command|--preset|--env-profile|--host)
      (( $# > 1 )) || { print -u2 "$1 needs a value"; exit 2 } ;;
    *) print -u2 "unknown argument: $1"; exit 2 ;;
  esac
  case $1 in
    --a) ENVS[a]=$2 ;;
    --b) ENVS[b]=$2; GROUPS_USED=(a b) ;;
    --a-pre) PRE[a]=$2 ;;
    --b-pre) PRE[b]=$2; GROUPS_USED=(a b) ;;
    --reps) REPS=$2 ;;
    --cool) COOL=$2 ;;
    --sustain-min) SUSTAIN=$2 ;;
    --sustain-group) SUSTAIN_GROUP=$2; SUSTAIN_GROUP_EXPLICIT=1 ;;
    --sustain-reps) SUSTAIN_REPS=$2; SUSTAIN_REPS_EXPLICIT=1 ;;
    --sample) SAMPLE=$2 ;;
    --ambient) AMBIENT=$2 ;;
    --power-source) POWER_SOURCE=$2 ;;
    --power-log) POWER_LOG=$2 ;;
    --continuous-command) CONTINUOUS_COMMAND=$2 ;;
    --preset) PRESET=$2 ;;
    --env-profile) ENV_PROFILE=$2 ;;
    --host) HOST_ARG=$2 ;;
  esac
  shift 2
done
case $PRESET in
  1024x768|a-768) PRESET=1024x768 ;;
  1024x724-q3|b-724|1024x724) PRESET=1024x724-q3 ;;
  *) print -u2 "unknown --preset: $PRESET (expected 1024x768 or 1024x724-q3)"; exit 2 ;;
esac
case $ENV_PROFILE in
  unplugged-ambient|cooler-or-ac) ;;
  *) print -u2 "unknown --env-profile: $ENV_PROFILE (expected unplugged-ambient or cooler-or-ac)"; exit 2 ;;
esac
if (( SUSTAIN_GROUP_EXPLICIT )); then
  (( ${GROUPS_USED[(Ie)$SUSTAIN_GROUP]} )) || { print -u2 "--sustain-group $SUSTAIN_GROUP is not one of: $GROUPS_USED"; exit 2 }
  (( ${#GROUPS_USED} == 1 )) || { print -u2 -- '--sustain-group cannot bypass the A+B combination evidence gate'; exit 2 }
else
  SUSTAIN_GROUP=${GROUPS_USED[1]}
fi
if (( ${#GROUPS_USED} == 1 && ! SUSTAIN_REPS_EXPLICIT )); then
  SUSTAIN_REPS=1
fi
[[ $SUSTAIN_REPS == <-> && $SUSTAIN_REPS -ge 1 ]] || { print -u2 '--sustain-reps must be a positive integer'; exit 2 }
case $POWER_SOURCE in
  input-meter|external-meter|battery-proxy|unknown) ;;
  *) print -u2 "unknown --power-source: $POWER_SOURCE"; exit 2 ;;
esac
if [[ -n $POWER_LOG && ! -s $POWER_LOG ]]; then
  print -u2 "--power-log is missing or empty: $POWER_LOG"; exit 2
fi
if (( SUSTAIN > 0 && ! DRY )); then
  [[ -n $CONTINUOUS_COMMAND ]] || { print -u2 -- '--continuous-command is required for the sustained fixed-route phase'; exit 2 }
  if (( ${#GROUPS_USED} == 2 )) && (( SUSTAIN < 18 )); then
    print -u2 -- 'combination sustained phase requires --sustain-min >= 18 minutes'; exit 2
  fi
  if (( ${#GROUPS_USED} == 2 )); then
    [[ $POWER_SOURCE == input-meter || $POWER_SOURCE == external-meter ]] || {
      print -u2 -- 'combination sustained phase requires input-meter or external-meter power evidence'; exit 2
    }
    [[ -n $POWER_LOG && -s $POWER_LOG ]] || {
      print -u2 -- 'combination sustained phase requires a non-empty --power-log'; exit 2
    }
  fi
fi
BENCH=$ROOT/UniXNU/out/bench
REPORT=$BENCH/$LABEL-matrix.md
[[ -e $REPORT ]] && { print -u2 "$REPORT exists; pick another label"; exit 2 }
if (( ! DRY )); then
  python3 "$ROOT/scripts/perf-suite/generate_component_manifest.py" --root "$ROOT" --check >/dev/null \
    || { print -u2 -- 'component manifest drift or missing; regenerate it before an A/B'; exit 2 }
  HOST_TMP=$(mktemp -d "${TMPDIR:-/tmp}/unixnu-perf.XXXXXX") \
    || { print -u2 -- 'host temporary directory is not writable; refusing the A/B'; exit 2 }
  print host-preflight > "$HOST_TMP/probe"
  rm -rf "$HOST_TMP"
fi

# run <group> <run label> <cool>
run() {
  local continuous=${4:-0}
  local command=($HERE/cp2077_bench.sh $2 --preset $PRESET --env-profile $ENV_PROFILE)
  (( MANAGE_AGENTS )) && command+=(--manage-agents)
  [[ -n $HOST_ARG ]] && command+=(--host $HOST_ARG)
  (( SCREENSHOT )) && command+=(--screenshot)
  (( $3 > 0 )) && command+=(--cool $3)
  (( SAMPLE > 0 )) && command+=(--sample $SAMPLE)
  [[ -n $AMBIENT ]] && command+=(--ambient $AMBIENT)
  command+=(--power-source $POWER_SOURCE)
  [[ -n $POWER_LOG ]] && command+=(--power-log $POWER_LOG)
  if (( continuous )); then
    command+=(--continuous-seconds $(( SUSTAIN * 60 )) --continuous-command "${CONTINUOUS_COMMAND:-<REQUIRED_FIXED_ROUTE_COMMAND>}")
  fi
  [[ -n ${PRE[$1]} ]] && command+=(--pre ${PRE[$1]})
  command+=(${(Q)${(z)ENVS[$1]}})
  print -r -- ${(q-)command}
  (( DRY )) || $command
}

typeset -A RUNS
RUNS=(a '' b '')
for (( i = 1; i <= REPS; ++i )); do
  order=($GROUPS_USED)
  (( i % 2 )) || order=(${(Oa)GROUPS_USED})
  for group in $order; do
    run $group $LABEL-$group$i $COOL
    RUNS[$group]+="${RUNS[$group]:+,}$BENCH/$LABEL-$group$i"
  done
done

SERIES_A=(); SERIES_B=()
SUSTAIN_GROUPS=($SUSTAIN_GROUP)
if (( SUSTAIN > 0 && ${#GROUPS_USED} == 2 && ! SUSTAIN_GROUP_EXPLICIT )); then
  SUSTAIN_GROUPS=(a b)
fi
if (( SUSTAIN > 0 )); then
  (( DRY )) && print "# each sustained group: $SUSTAIN_REPS runs of at least $SUSTAIN minutes:"
  for group in $SUSTAIN_GROUPS; do
    for (( i = 1; i <= SUSTAIN_REPS; ++i )); do
      name=$LABEL-s-$group-${(l:2::0:)i}
      run $group $name 0 1
      (( DRY )) && continue
      [[ $group == a ]] && SERIES_A+=($BENCH/$name) || SERIES_B+=($BENCH/$name)
      [[ -s $BENCH/$name/p1disp01.bin && -s $BENCH/$name/meta.json ]] || {
        print -u2 "$name gave no continuous display result; sustained phase failed"; exit 1
      }
    done
  done
fi
(( DRY )) && exit 0

{
  print "# CP2077 matrix $LABEL\n"
  for group in $GROUPS_USED; do
    print -r -- "- ${(U)group}: ${ENVS[$group]:-no variables}${PRE[$group]:+; before each run: ${PRE[$group]}}"
  done
  print "- preset: $PRESET; env_profile: $ENV_PROFILE; manage_agents: $MANAGE_AGENTS"
  print "- $REPS short runs per group, each started below ${COOL} C GPU; ambient ${AMBIENT:-unknown}; power source ${POWER_SOURCE}\n"
  short_compare=($HERE/cp2077_compare.py --group A=${RUNS[a]})
  (( ${GROUPS_USED[(Ie)b]} )) && short_compare+=(--group B=${RUNS[b]})
  (( ALLOW_DRIVER_CHANGE )) && short_compare+=(--allow-driver-change)
  python3 $short_compare
  sustained_rc=0
  if (( ${#SERIES_A} && ${#SERIES_B} )); then
    print '\n## Combination sustained evidence gate\n'
    sustained_compare=($HERE/cp2077_compare.py --group A=${(j:,:)SERIES_A} --group B=${(j:,:)SERIES_B} --require-evidence)
    (( ALLOW_DRIVER_CHANGE )) && sustained_compare+=(--allow-driver-change)
    python3 $sustained_compare || sustained_rc=$?
  elif (( ${#SERIES_A} || ${#SERIES_B} )); then
    print '\n## Sustained series\n'
    series=${SERIES_A:-$SERIES_B}
    python3 $HERE/cp2077_compare.py --group Sustained=${(j:,:)series}
  fi
  exit $sustained_rc
} | tee $REPORT
