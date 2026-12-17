#!/bin/zsh
# cp2077_matrix.sh <label> [--preset 1024x768|1024x724-q3] [--env-profile unplugged-ambient|cooler-or-ac]
#                  [--manage-agents] [--host <host|user@host>] [--screenshot] [--allow-driver-change]
#                  [--a 'VAR=VALUE ...'] [--a-pre CMD] [--b 'VAR=VALUE ...'] [--b-pre CMD] [--reps 3] [--cool 50]
#                  [--sustain-min 18] [--sustain-group a|b] [--sample 2] [--ambient <c>] [--dry-run]
#
# The measurement plan of docs/superpowers/plans/2026-12-17-sheng-perf-suite-desktop-cp2077-30fps-ecosystem-plan.md as one command:
#
#   1. --reps short CP2077 benchmarks per group, interleaved A B, B A, A B, ..., each after the GPU has cooled below --cool C, so
#      that both groups start from the same temperature and a drift of the tablet or the room hits both alike;
#   2. one sustained phase: the group named by --sustain-group (a unless told otherwise) back to back, without cooling, until
#      --sustain-min minutes have passed. The first runs warm up, the last ones show the hot state. 0 leaves it out;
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
HERE=${0:A:h}
ROOT=${UNIXNU_WORKSPACE:-${"$(git -C $HERE rev-parse --path-format=absolute --git-common-dir)":h}}
LABEL=${1:?usage: cp2077_matrix.sh <label> [--preset 1024x768|1024x724-q3] [--env-profile unplugged-ambient|cooler-or-ac] [--manage-agents] [--host HOST] [--screenshot] [--allow-driver-change] [--a ENVS] [--b ENVS] [--a-pre CMD] [--b-pre CMD] [--reps 3] [--cool 50] [--sustain-min 18] [--sustain-group a|b] [--sample 2] [--ambient <c>] [--dry-run]}
shift
typeset -A ENVS PRE
ENVS=(a '' b '') PRE=(a '' b '')
GROUPS_USED=(a)
REPS=3 COOL=50 SUSTAIN=18 SUSTAIN_GROUP=a SAMPLE=2 AMBIENT= DRY=0
PRESET=1024x768 ENV_PROFILE=unplugged-ambient MANAGE_AGENTS=0 HOST_ARG=${TABLET_HOST:-} SCREENSHOT=0 ALLOW_DRIVER_CHANGE=0
while (( $# )); do
  case $1 in
    --dry-run) DRY=1; shift; continue ;;
    --manage-agents) MANAGE_AGENTS=1; shift; continue ;;
    --screenshot) SCREENSHOT=1; shift; continue ;;
    --allow-driver-change) ALLOW_DRIVER_CHANGE=1; shift; continue ;;
    --a|--b|--a-pre|--b-pre|--reps|--cool|--sustain-min|--sustain-group|--sample|--ambient|--preset|--env-profile|--host)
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
    --sustain-group) SUSTAIN_GROUP=$2 ;;
    --sample) SAMPLE=$2 ;;
    --ambient) AMBIENT=$2 ;;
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
(( ${GROUPS_USED[(Ie)$SUSTAIN_GROUP]} )) || { print -u2 "--sustain-group $SUSTAIN_GROUP is not one of: $GROUPS_USED"; exit 2 }
BENCH=$ROOT/UniXNU/out/bench
REPORT=$BENCH/$LABEL-matrix.md
[[ -e $REPORT ]] && { print -u2 "$REPORT exists; pick another label"; exit 2 }

# run <group> <run label> <cool>
run() {
  local command=($HERE/cp2077_bench.sh $2 --preset $PRESET --env-profile $ENV_PROFILE)
  (( MANAGE_AGENTS )) && command+=(--manage-agents)
  [[ -n $HOST_ARG ]] && command+=(--host $HOST_ARG)
  (( SCREENSHOT )) && command+=(--screenshot)
  (( $3 > 0 )) && command+=(--cool $3)
  (( SAMPLE > 0 )) && command+=(--sample $SAMPLE)
  [[ -n $AMBIENT ]] && command+=(--ambient $AMBIENT)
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

SERIES=()
if (( SUSTAIN > 0 )); then
  (( DRY )) && print "# back to back until $SUSTAIN minutes have passed:"
  START=$SECONDS
  for (( i = 1; i == 1 || SECONDS - START < SUSTAIN * 60; ++i )); do
    name=$LABEL-s-${(l:2::0:)i}
    run $SUSTAIN_GROUP $name 0
    (( DRY )) && break
    SERIES+=($BENCH/$name)
    [[ -s $BENCH/$name/frames.csv ]] || { print -u2 "$name gave no result; sustained phase ended"; break }
  done
fi
(( DRY )) && exit 0

compare=($HERE/cp2077_compare.py --group A=${RUNS[a]})
(( ${GROUPS_USED[(Ie)b]} )) && compare+=(--group B=${RUNS[b]})
(( ${#SERIES} )) && compare+=(--series "Sustained, group ${(U)SUSTAIN_GROUP}=${(j:,:)SERIES}")
(( ALLOW_DRIVER_CHANGE )) && compare+=(--allow-driver-change)
{
  print "# CP2077 matrix $LABEL\n"
  for group in $GROUPS_USED; do
    print -r -- "- ${(U)group}: ${ENVS[$group]:-no variables}${PRE[$group]:+; before each run: ${PRE[$group]}}"
  done
  print "- preset: $PRESET; env_profile: $ENV_PROFILE; manage_agents: $MANAGE_AGENTS"
  print "- $REPS short runs per group, each started below ${COOL} C GPU; ambient ${AMBIENT:-unknown}\n"
  python3 $compare
} | tee $REPORT
