#!/usr/bin/env bash
# Install or refresh the portable Chief-of-Staff kit into a project.
# Safe: text files only. Dry-run by default for --upgrade.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VERSION="$(tr -d '[:space:]' <"$ROOT/VERSION")"
TEMPLATE_DIR="$ROOT/templates/docs/cos"
HARNESS_CLAUDE="$ROOT/templates/harness/claude/skills/chief-of-staff/SKILL.md"
HARNESS_AGENTS="$ROOT/templates/harness/agents/skills/chief-of-staff/SKILL.md"

MODE=""
TARGET=""
DRY_RUN=false
APPLY=false
HARNESS=false
SELF_TEST=false

usage() {
  cat <<'EOF'
Usage:
  adopt-cos.sh --adopt --path <project> [--harness] [--dry-run]
  adopt-cos.sh --upgrade --path <project> [--apply] [--harness] [--dry-run]
  adopt-cos.sh --self-test

Installs or refreshes docs/cos/ from this repository's templates.
--upgrade previews by default; pass --apply to write.
--harness also installs .claude/skills and .agents/skills copies of SKILL.md.
EOF
}

die() { echo "error: $*" >&2; exit 1; }

while [[ $# -gt 0 ]]; do
  case "$1" in
    --adopt) MODE=adopt; shift ;;
    --upgrade) MODE=upgrade; shift ;;
    --path)
      TARGET="${2:-}"
      [[ -n "$TARGET" ]] || die "--path requires a directory"
      shift 2
      ;;
    --path=*) TARGET="${1#*=}"; shift ;;
    --dry-run) DRY_RUN=true; shift ;;
    --apply) APPLY=true; shift ;;
    --harness) HARNESS=true; shift ;;
    --self-test) SELF_TEST=true; shift ;;
    -h|--help) usage; exit 0 ;;
    *) die "unknown argument: $1" ;;
  esac
done

stamp_header() {
  printf '<!-- COS:stamp version=%s source=bordenet/chief-of-staff -->\n' "$VERSION"
}

extract_project_section() {
  local file="$1"
  if [[ -f "$file" ]] && grep -q '<!-- COS:project:start -->' "$file"; then
    awk '/<!-- COS:project:start -->/,/<!-- COS:project:end -->/' "$file"
  fi
}

write_file() {
  local dest="$1"
  local content="$2"
  if [[ "$DRY_RUN" == "true" ]]; then
    echo "dry-run: would write $dest ($(wc -l <<<"$content") lines)"
    return 0
  fi
  mkdir -p "$(dirname "$dest")"
  printf '%s' "$content" >"$dest"
  echo "wrote $dest"
}

install_portable_file() {
  local name="$1"
  local dest_dir="$2"
  local src="$TEMPLATE_DIR/$name"
  local dest="$dest_dir/$name"
  [[ -f "$src" ]] || die "missing template $src"
  local body
  body="$(cat "$src")"
  local out
  out="$(stamp_header)
$body
"
  write_file "$dest" "$out"
}

install_operating() {
  local dest_dir="$1"
  local dest="$dest_dir/operating.md"
  local portable
  portable="$(awk '/<!-- COS:portable:start -->/,/<!-- COS:portable:end -->/' "$TEMPLATE_DIR/operating.md")"
  local project
  project="$(extract_project_section "$dest")"
  if [[ -z "$project" ]]; then
    project="$(awk '/<!-- COS:project:start -->/,/<!-- COS:project:end -->/' "$TEMPLATE_DIR/operating.md")"
  fi
  local out
  out="$(stamp_header)
$portable

$project
"
  if [[ -f "$dest" && "$MODE" == "adopt" && "$DRY_RUN" != "true" ]]; then
    cp "$dest" "$dest.original"
    echo "backed up $dest -> $dest.original"
  fi
  if [[ -f "$dest" && "$MODE" == "upgrade" && "$APPLY" == "true" && "$DRY_RUN" != "true" ]]; then
    cp "$dest" "$dest.backup"
    echo "backed up $dest -> $dest.backup"
  fi
  write_file "$dest" "$out"
}

install_harness() {
  local project="$1"
  [[ -f "$HARNESS_CLAUDE" && -f "$HARNESS_AGENTS" ]] || die "missing harness templates"
  local skill_body
  skill_body="$(stamp_header)
$(cat "$TEMPLATE_DIR/SKILL.md")
"
  write_file "$project/.claude/skills/chief-of-staff/SKILL.md" "$skill_body"
  write_file "$project/.agents/skills/chief-of-staff/SKILL.md" "$skill_body"
}

run_self_test() {
  local tmp
  tmp="$(mktemp -d)"
  cleanup_self_test() { rm -rf "${tmp:-}"; }
  trap cleanup_self_test EXIT
  mkdir -p "$tmp/project"
  # adopt
  "$ROOT/adopt-cos.sh" --adopt --path "$tmp/project" --harness
  [[ -f "$tmp/project/docs/cos/SKILL.md" ]] || die "self-test: SKILL missing"
  [[ -f "$tmp/project/docs/cos/shorthand.md" ]] || die "self-test: shorthand missing"
  [[ -f "$tmp/project/docs/cos/operating.md" ]] || die "self-test: operating missing"
  grep -q 'COS:stamp' "$tmp/project/docs/cos/shorthand.md" || die "self-test: stamp missing"
  grep -q 'COS:project:start' "$tmp/project/docs/cos/operating.md" || die "self-test: project section missing"
  # customize project section, then upgrade must preserve it
  cat >"$tmp/project/docs/cos/operating.md" <<EOF
<!-- COS:stamp version=0.0.0 source=bordenet/chief-of-staff -->
<!-- COS:portable:start -->
# old portable
<!-- COS:portable:end -->

<!-- COS:project:start -->
## Project queue
| Milestone | Outcome |
| --- | --- |
| DEMO | keep this row |
<!-- COS:project:end -->
EOF
  "$ROOT/adopt-cos.sh" --upgrade --path "$tmp/project" --apply
  grep -q 'DEMO' "$tmp/project/docs/cos/operating.md" || die "self-test: project section not preserved"
  grep -q "version=$VERSION" "$tmp/project/docs/cos/operating.md" || die "self-test: version not refreshed"
  grep -q 'Chief of Staff operating note' "$tmp/project/docs/cos/operating.md" || die "self-test: portable not refreshed"
  # dry-run upgrade must not change mtime content
  local before
  before="$(cat "$tmp/project/docs/cos/shorthand.md")"
  "$ROOT/adopt-cos.sh" --upgrade --path "$tmp/project"
  [[ "$(cat "$tmp/project/docs/cos/shorthand.md")" == "$before" ]] || die "self-test: dry-run mutated files"
  echo "self-test: PASS (version $VERSION)"
}

if [[ "$SELF_TEST" == "true" ]]; then
  run_self_test
  exit 0
fi

[[ -n "$MODE" ]] || die "specify --adopt or --upgrade (see --help)"
[[ -n "$TARGET" ]] || die "--path is required"
TARGET="$(cd "$TARGET" && pwd)"

if [[ "$MODE" == "upgrade" && "$APPLY" != "true" ]]; then
  DRY_RUN=true
fi

DEST_COS="$TARGET/docs/cos"
echo "chief-of-staff $VERSION → $TARGET ($MODE$([ "$DRY_RUN" = true ] && echo ', dry-run'))"

install_portable_file "SKILL.md" "$DEST_COS"
install_portable_file "shorthand.md" "$DEST_COS"
install_operating "$DEST_COS"

if [[ "$HARNESS" == "true" ]]; then
  install_harness "$TARGET"
fi

if [[ "$DRY_RUN" == "true" && "$MODE" == "upgrade" ]]; then
  echo "upgrade preview only. Re-run with --apply to write."
fi
