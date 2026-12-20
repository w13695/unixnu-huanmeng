#!/usr/bin/env bash
# 把「不在 git 里」的本地输入还原到工作区。由 .github/workflows/build-stage.yml 调用。
#
# 两种来源：
#   1) secrets.UNIXNU_UNIQUE_CHIP_ID / secrets.INPUTS_REPO+INPUTS_TOKEN（小件、私有仓）
#   2) 私有仓结构约定（见下）
#
# 私有仓（INPUTS_REPO）应包含：
#   unixnu.local.toml                       -> UniXNU/unixnu.local.toml   （含 [build] out 与 unique_chip_id）
#   firmware/wcn7850/{amss.bin,m3.bin,board-2.bin} -> UniXNU-sheng/firmware/wcn7850/
#   cache-firmware/                         -> UniXNU-sheng/.cache/firmware/
#   policies/macos-27.3-26C5035r/           -> UniXNU-sheng/scripts/policies/macos-27.3-26C5035r/
#   uefi-Binaries-sheng/                    -> uefi-sheng/Binaries/sheng/
#
# 这些含芯片号/固件/苹果系统文件，只能放私有仓，绝不进公开仓库。
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
echo "workspace: $ROOT"

# ---- 1) unixnu.local.toml（唯一必需的小件） ----
TOML="$ROOT/UniXNU/unixnu.local.toml"
if [ ! -f "$TOML" ]; then
  {
    echo '[build]'
    echo 'out = "out"'
    if [ -n "${UNIXNU_UNIQUE_CHIP_ID:-}" ]; then
      echo
      echo '[device]'
      echo "unique_chip_id = \"${UNIXNU_UNIQUE_CHIP_ID}\""
    fi
  } > "$TOML"
  echo "wrote $TOML"
else
  echo "keep $TOML"
fi

# ---- 2) 私有仓大件 ----
if [ -n "${INPUTS_REPO:-}" ] && [ -n "${INPUTS_TOKEN:-}" ]; then
  tmp="$(mktemp -d)"
  trap 'rm -rf "$tmp"' EXIT
  echo "restoring from private repo: $INPUTS_REPO"
  git clone --depth 1 "https://x-access-token:${INPUTS_TOKEN}@github.com/${INPUTS_REPO}.git" "$tmp/in" >/dev/null

  put() { # put <src> <dst>
    if [ -e "$1" ]; then
      mkdir -p "$(dirname "$2")"
      rm -rf "$2"
      cp -R "$1" "$2"
      echo "  ok   ${2#$ROOT/}"
    fi
  }
  put "$tmp/in/unixnu.local.toml"                  "$TOML"
  put "$tmp/in/firmware/wcn7850"                   "$ROOT/UniXNU-sheng/firmware/wcn7850"
  put "$tmp/in/cache-firmware"                     "$ROOT/UniXNU-sheng/.cache/firmware"
  put "$tmp/in/policies/macos-27.3-26C5035r"       "$ROOT/UniXNU-sheng/scripts/policies/macos-27.3-26C5035r"
  put "$tmp/in/uefi-Binaries-sheng"                "$ROOT/uefi-sheng/Binaries/sheng"
else
  echo "INPUTS_REPO / INPUTS_TOKEN 未设置：只写了 unixnu.local.toml"
fi

# ---- 3) 自检（缺什么直接告诉构建哪一步会炸） ----
echo "--- inputs check ---"
check() { [ -e "$2" ] && echo "ok    $1" || echo "MISS  $1  ($2)"; }
check "unixnu.local.toml"        "$TOML"
check "wcn7850/amss.bin"         "$ROOT/UniXNU-sheng/firmware/wcn7850/amss.bin"
check "wcn7850/m3.bin"           "$ROOT/UniXNU-sheng/firmware/wcn7850/m3.bin"
check "wcn7850/board-2.bin"      "$ROOT/UniXNU-sheng/firmware/wcn7850/board-2.bin"
check "root policies"            "$ROOT/UniXNU-sheng/scripts/policies/macos-27.3-26C5035r"
check "uefi Binaries/sheng"      "$ROOT/uefi-sheng/Binaries/sheng/manifest.json"
