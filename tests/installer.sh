#!/usr/bin/env bash
set -euo pipefail

ROOT="$(CDPATH='' cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
installer="$ROOT/adopt-cos.sh"
tmp="$(mktemp -d)"
cleanup() { rm -rf "$tmp"; }
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
target="$tmp/project with spaces"
mkdir "$target"

fail() { printf 'installer test: %s\n' "$*" >&2; exit 1; }
refuses() {
  if "$installer" "$@" >"$tmp/refused" 2>&1; then
    fail "unexpected success: $*"
  fi
}

"$installer" --adopt --path="$target" --dry-run --harness
[[ ! -e "$target/docs" && ! -e "$target/.agents" ]] || fail "preview wrote files"
refuses --check --path "$target"
"$installer" --adopt --path="$target" --harness
"$installer" --check --path "$target" --harness
[[ ! -e "$target/docs/cos/shorthand.md" ]] || fail "fresh install wrote legacy file"
for copy in docs/cos .agents/skills/chief-of-staff .claude/skills/chief-of-staff; do
  skill="$target/$copy/SKILL.md"
  [[ "$(head -n 1 "$skill")" == '---' ]] || fail "front matter is not first in $copy"
  cmp "$target/docs/cos/SKILL.md" "$skill"
done

operating="$target/docs/cos/operating.md"
legacy_skill="$target/.agents/skills/chief-of-staff/SKILL.md"
legacy_shorthand="$target/docs/cos/shorthand.md"
legacy_stamp='<!-- COS:stamp version=0.1.0 source=bordenet/chief-of-staff -->'
cat >"$operating" <<OLD
$legacy_stamp
<!-- COS:portable:start -->
# Old workflow
<!-- COS:portable:end -->

<!-- COS:project:start -->
## Project queue
| M1 | keep this row |
<!-- COS:project:end -->
OLD
cp "$operating" "$tmp/old-operating"
awk '/<!-- COS:project:start -->/,/<!-- COS:project:end -->/' "$operating" >"$tmp/queue"
printf '%s\n---\nname: chief-of-staff\n---\nLegacy body.\n' "$legacy_stamp" >"$legacy_skill"
printf '%s\nLegacy shorthand.\n' "$legacy_stamp" >"$legacy_shorthand"
refuses --check --path "$target"
"$installer" --upgrade --path "$target"
cmp "$tmp/old-operating" "$operating"
if compgen -G "$operating.backup.*" >/dev/null; then fail "preview wrote a backup"; fi
"$installer" --upgrade --apply --path "$target"
awk '/<!-- COS:project:start -->/,/<!-- COS:project:end -->/' "$operating" >"$tmp/migrated"
cmp "$tmp/queue" "$tmp/migrated"
cmp "$target/docs/cos/SKILL.md" "$legacy_skill"
cmp "$tmp/old-operating" "$operating".backup.*
grep -q 'operating.md' "$legacy_shorthand" || fail "legacy path lacks pointer"
"$installer" --check --path "$target" --harness

printf '\nSame-version edits still count as drift.\n' >>"$legacy_skill"
refuses --check --path "$target"
"$installer" --upgrade --path "$target" --apply
backup_count="$(find "$target" -name '*.backup.*' | wc -l)"
"$installer" --upgrade --path "$target" --apply
[[ "$(find "$target" -name '*.backup.*' | wc -l)" == "$backup_count" ]] || fail "no-op wrote backups"

cp "$operating" "$tmp/current-operating"
for marker in portable:start portable:end project:start project:end; do
  awk -v marker="$marker" '$0 != "<!-- COS:" marker " -->"' "$tmp/current-operating" >"$operating"
  cp "$operating" "$tmp/broken"
  refuses --upgrade --path "$target" --apply
  grep -q 'markers' "$tmp/refused" || fail "no marker error for $marker"
  cmp "$tmp/broken" "$operating"
done
cp "$tmp/current-operating" "$operating"
printf '\nA note outside any section.\n' >>"$operating"
refuses --upgrade --path "$target" --apply
cp "$tmp/current-operating" "$operating"

printf 'Local instructions.\n' >"$legacy_skill"
cp "$legacy_skill" "$tmp/custom-skill"
rm "$target/docs/cos/packet.py"
refuses --upgrade --path "$target" --apply
cmp "$tmp/custom-skill" "$legacy_skill"
[[ ! -e "$target/docs/cos/packet.py" ]] || fail "installer wrote before preflight completed"

rm "$legacy_skill"
ln -s "$tmp/custom-skill" "$legacy_skill"
refuses --upgrade --path "$target" --apply
cmp "$tmp/custom-skill" "$legacy_skill"
mkdir "$tmp/redirected" "$tmp/other"
ln -s "$tmp/other" "$tmp/redirected/docs"
refuses --adopt --path "$tmp/redirected"
[[ ! -e "$tmp/other/cos" ]] || fail "installer followed a directory symlink"

failure_target="$tmp/failed install"
mkdir "$failure_target" "$tmp/bin"
cat >"$tmp/bin/mktemp" <<'MOCK'
#!/usr/bin/env bash
case "$1" in
  */.agents/skills/chief-of-staff/SKILL.md.tmp.*) exit 1 ;;
esac
exec "$COS_TEST_MKTEMP" "$@"
MOCK
chmod +x "$tmp/bin/mktemp"
COS_TEST_MKTEMP="$(command -v mktemp)" PATH="$tmp/bin:$PATH" \
  refuses --adopt --path "$failure_target" --harness
[[ -z "$(find "$failure_target" -type f -print)" ]] || fail "failed staging left installed files"
[[ ! -d "$failure_target/.cos-install.lock" ]] || fail "failed staging left the lock"

"$installer" --adopt --path "$failure_target" --harness
for file in docs/cos/SKILL.md .agents/skills/chief-of-staff/SKILL.md; do
  printf '\nLocal edit that needs a backup on upgrade.\n' >>"$failure_target/$file"
done
cp "$failure_target/docs/cos/SKILL.md" "$tmp/pre-upgrade"
COS_TEST_MKTEMP="$(command -v mktemp)" PATH="$tmp/bin:$PATH" \
  refuses --upgrade --path "$failure_target" --apply
cmp "$tmp/pre-upgrade" "$failure_target/docs/cos/SKILL.md"
[[ -z "$(find "$failure_target" -name '*.backup.*' -print)" ]] ||
  fail "failed staging left backups"

mkdir "$target/.cos-install.lock"
refuses --adopt --path "$target"
[[ -d "$target/.cos-install.lock" ]] || fail "installer removed a concurrent lock"
refuses --upgrade --apply --dry-run --path "$target"
refuses --adopt --upgrade --path "$target"
printf 'installer self-test: PASS\n'
