#!/usr/bin/env bash
# Install or refresh the portable Chief of Staff kit. Bash 3.2+.
set -euo pipefail

ROOT="$(CDPATH='' cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
VERSION="$(cat "$ROOT/VERSION")"
TEMPLATES="$ROOT/templates/docs/cos"
STAMP="<!-- COS:stamp version=$VERSION source=bordenet/chief-of-staff -->"
STAMP_PATTERN='^<!-- COS:stamp version=[0-9][^[:space:]]* source=bordenet/chief-of-staff -->$'

mode=
target=
dry_run=false
apply=false
harness=false

usage() {
  cat <<'USAGE'
Usage:
  adopt-cos.sh --adopt --path DIR [--harness] [--dry-run]
  adopt-cos.sh --upgrade --path DIR [--apply | --dry-run] [--harness]
  adopt-cos.sh --check --path DIR [--harness]
  adopt-cos.sh --self-test

--upgrade previews by default. --check writes nothing and exits 1 on drift.
--harness adds the Claude Code and .agents skill copies. Existing copies are
checked and refreshed even when --harness is omitted.
USAGE
}

die() { printf 'error: %s\n' "$*" >&2; exit 1; }

while [[ $# -gt 0 ]]; do
  case "$1" in
    --adopt|--upgrade|--check|--self-test)
      [[ -z "$mode" ]] || die "specify exactly one mode"
      mode="${1#--}"
      ;;
    --path)
      [[ $# -ge 2 && -n "$2" && "$2" != --* ]] || die "--path requires a directory"
      target="$2"
      shift
      ;;
    --path=*) target="${1#*=}" ;;
    --dry-run) dry_run=true ;;
    --apply) apply=true ;;
    --harness) harness=true ;;
    -h|--help) usage; exit 0 ;;
    *) die "unknown argument: $1" ;;
  esac
  shift
done

if [[ "$mode" == self-test ]]; then
  if [[ -n "$target" ]] || $apply || $dry_run || $harness; then
    die "--self-test takes no options"
  fi
  exec bash "$ROOT/tests/installer.sh"
fi

[[ -n "$mode" ]] || die "specify --adopt, --upgrade, or --check (see --help)"
[[ -n "$target" ]] || die "--path is required"
if $apply && { [[ "$mode" != upgrade ]] || $dry_run; }; then
  die "--apply requires --upgrade without --dry-run"
fi
if [[ "$mode" != adopt ]] && ! $apply; then
  dry_run=true
fi
target="$(CDPATH='' cd -- "$target" && pwd -P)" || die "cannot open target directory"

# Check each component before touching any destination. Refuse symlinked
# children even when they happen to point inside the project.
check_path() {
  local remaining="$1" path="$target"
  while [[ "$remaining" == */* ]]; do
    path="$path/${remaining%%/*}"
    [[ ! -L "$path" && ( ! -e "$path" || -d "$path" ) ]] ||
      die "expected a real directory at $path"
    remaining="${remaining#*/}"
  done
  path="$path/$remaining"
  [[ ! -L "$path" && ( ! -e "$path" || -f "$path" ) ]] ||
    die "expected a regular file at $path"
}

# Require exactly one of each block in order. Outside them only the stamp
# and whitespace are valid, so moving a marker cannot silently discard text.
extract_section() {
  awk -v wanted="$2" '
    {
      line = $0
      sub(/\r$/, "", line)
      if (line == "<!-- COS:portable:start -->" && state == 0) state = 1
      else if (line == "<!-- COS:portable:end -->" && state == 1) state = 2
      else if (line == "<!-- COS:project:start -->" && state == 2) state = 3
      else if (line == "<!-- COS:project:end -->" && state == 3) state = 4
      else if (line ~ /^[[:space:]]*<!-- COS:(portable|project):/) invalid = 1
      else if (state != 1 && state != 3 && line !~ /^[[:space:]]*$/ &&
               !(NR == 1 && line ~ /^<!-- COS:stamp /)) invalid = 1
      if ((wanted == "portable" && (state == 1 || line == "<!-- COS:portable:end -->")) ||
          (wanted == "project" && (state == 3 || line == "<!-- COS:project:end -->"))) print
    }
    END { if (state != 4 || invalid) exit 1 }
  ' "$1"
}

installed_version() {
  awk -v stamp="$STAMP_PATTERN" '
    NR == 1 { sub(/\r$/, ""); front_matter = ($0 == "---") }
    { sub(/\r$/, ""); sub(/^# /, "") }
    (NR == 1 || after_front_matter) {
      if ($0 ~ stamp) {
        sub(/^<!-- COS:stamp version=/, "")
        sub(/ .*/, "")
        print
      }
      if (NR != 1 || !front_matter) exit
    }
    NR > 1 && front_matter && $0 == "---" { after_front_matter = 1 }
  ' "$1"
}

paths=()
contents=()
original_checksums=()
drift=false
plan_file() {
  local relative="$1" content="$2" dest="$target/$1" installed=missing original=
  check_path "$relative"
  if [[ -f "$dest" ]]; then
    if cmp -s "$dest" <(printf '%s\n' "$content"); then
      printf 'current  %s (%s)\n' "$relative" "$VERSION"
      return
    fi
    if ! $dry_run; then original="$(cksum <"$dest")"; fi
    installed="$(installed_version "$dest")"
    if [[ -z "$installed" ]]; then
      printf 'drift    %s (unstamped, expected %s)\n' "$relative" "$VERSION"
      drift=true
      [[ "$mode" == check ]] && return
      die "refusing to replace unmanaged file $dest; move it aside after reviewing local content"
    fi
  fi
  if [[ "$installed" == "$VERSION" ]]; then
    printf 'drift    %s (content differs at %s)\n' "$relative" "$VERSION"
  else
    printf 'drift    %s (%s, expected %s)\n' "$relative" "$installed" "$VERSION"
  fi
  drift=true
  paths+=("$relative")
  contents+=("$content")
  original_checksums+=("$original")
}

prepare_file() {
  local index="$1" dest="$target/${paths[$1]}" suffix=backup
  check_path "${paths[$index]}"
  mkdir -p "$(dirname "$dest")"
  staged[index]="$(mktemp "$dest.tmp.XXXXXXXX")"
  if [[ -n "${original_checksums[$index]}" ]]; then
    [[ -f "$dest" ]] || die "$dest disappeared during the install"
    if [[ "$mode" == adopt ]]; then
      suffix=original
    fi
    backups[index]="$(mktemp "$dest.$suffix.XXXXXXXX")"
    cp -p "$dest" "${backups[$index]}"
    [[ "$(cksum <"${backups[$index]}")" == "${original_checksums[$index]}" ]] ||
      die "$dest changed during the install; review the file and rerun"
    cp -p "${backups[$index]}" "${staged[$index]}"
  fi
  printf '%s\n' "${contents[$index]}" >"${staged[$index]}"
}

verify_destination() {
  local index="$1" relative="${paths[$1]}" dest="$target/${paths[$1]}" latest_project
  check_path "$relative"
  if [[ -n "${backups[$index]:-}" ]]; then
    cmp -s "$dest" "${backups[$index]}" ||
      die "$relative changed during the install; review the file and rerun"
  elif [[ -e "$dest" ]]; then
    die "$relative appeared during the install; review the file and rerun"
  fi
  if [[ "$relative" == "$operating" && -f "$dest" ]]; then
    latest_project="$(extract_section "$dest" project)" &&
      [[ "$latest_project" == "$project" ]] ||
      die "$operating changed during the install; review the queue and rerun"
  fi
}

lock=
staged=()
backups=()
publishing=false
cleanup() {
  local index
  for index in "${!staged[@]}"; do
    if [[ -n "${staged[$index]}" ]]; then rm -f "${staged[$index]}"; fi
  done
  if ! $publishing; then
    for index in "${!backups[@]}"; do
      if [[ -n "${backups[$index]}" ]]; then rm -f "${backups[$index]}"; fi
    done
  fi
  if [[ -n "$lock" ]]; then rmdir "$lock"; fi
}

if ! $dry_run; then
  candidate_lock="$target/.cos-install.lock"
  mkdir "$candidate_lock" 2>/dev/null ||
    die "cannot lock $target; check for another installer or a stale $candidate_lock"
  lock="$candidate_lock"
  trap cleanup EXIT
  trap 'exit 130' INT
  trap 'exit 143' TERM
fi

printf 'Chief of Staff %s — %s (%s)\n' "$VERSION" "$target" "$mode"

operating=docs/cos/operating.md
check_path "$operating"
portable="$(extract_section "$TEMPLATES/operating.md" portable)" || die "invalid operating template"
if [[ -f "$target/$operating" ]]; then
  if ! project="$(extract_section "$target/$operating" project)"; then
    die "$operating has missing or invalid markers or text outside them; restore its boundaries before upgrading"
  fi
else
  project="$(extract_section "$TEMPLATES/operating.md" project)" || die "invalid operating template"
fi

# Front matter must start on line one for skill discovery. Stamp immediately
# after it, where the previous installer's leading stamp can also be migrated.
skill="$(awk -v stamp="$STAMP" '
  { print }
  NR > 1 && $0 == "---" && !stamped { print stamp; stamped = 1 }
  END { if (!stamped) exit 1 }
' "$TEMPLATES/SKILL.md")" || die "skill template has invalid front matter"
[[ "$skill" == '---'$'\n'* ]] || die "skill template must start with front matter"
packet_tool="$(cat "$TEMPLATES/packet.py")" || die "missing packet tool"

plan_file docs/cos/SKILL.md "$skill"
plan_file "$operating" "$STAMP
$portable

$project"
plan_file docs/cos/packet.py "# $STAMP
$packet_tool"

# Keep existing links working for installed 0.1.0 users.
legacy=docs/cos/shorthand.md
check_path "$legacy"
if [[ -f "$target/$legacy" ]]; then
  plan_file "$legacy" "$STAMP
# Chief of Staff shorthand

See [Chief of Staff](SKILL.md) for the request format and
[the operating guide](operating.md) for the workflow."
fi

for relative in .claude/skills/chief-of-staff/SKILL.md .agents/skills/chief-of-staff/SKILL.md; do
  if $harness || [[ -e "$target/$relative" || -L "$target/$relative" ]]; then
    plan_file "$relative" "$skill"
  fi
done

if [[ "$mode" == check ]]; then
  if $drift; then exit 1; fi
elif $dry_run; then
  printf 'Preview only. No files written.\n'
elif $drift; then
  for index in "${!paths[@]}"; do
    prepare_file "$index"
  done
  for index in "${!paths[@]}"; do
    verify_destination "$index"
  done
  publishing=true
  for index in "${!paths[@]}"; do
    verify_destination "$index"
    if [[ -n "${backups[$index]:-}" ]]; then
      printf 'saved   %s\n' "${backups[$index]}"
    fi
    dest="$target/${paths[$index]}"
    mv -f "${staged[$index]}" "$dest"
    unset 'staged[index]'
    printf 'wrote   %s\n' "$dest"
  done
fi
