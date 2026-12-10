#!/usr/bin/env bash
# Blocks a commit if any forbidden term appears in the files about to be committed
# (content or path). Terms come from scripts/forbidden_terms.txt (git-ignored, one term
# per line, '#' comments allowed) or, in CI, from the FORBIDDEN_TERMS env var.
# Usage: scripts/check_anonymization.sh [--all]   (--all scans every tracked file)
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"

TERMS_FILE="scripts/forbidden_terms.txt"
tmp_terms="$(mktemp)"; trap 'rm -f "$tmp_terms"' EXIT
if [[ -f "$TERMS_FILE" ]]; then
  grep -v '^\s*#' "$TERMS_FILE" | sed '/^\s*$/d' > "$tmp_terms"
elif [[ -n "${FORBIDDEN_TERMS:-}" ]]; then
  printf '%s\n' "$FORBIDDEN_TERMS" | sed '/^\s*$/d' > "$tmp_terms"
else
  echo "anonymization check: no $TERMS_FILE and no FORBIDDEN_TERMS; refusing to pass." >&2
  exit 1
fi
[[ -s "$tmp_terms" ]] || { echo "anonymization check: term list is empty." >&2; exit 1; }

if [[ "${1:-}" == "--all" ]]; then
  mapfile -t files < <(git ls-files)
else
  mapfile -t files < <(git diff --cached --name-only --diff-filter=ACMR)
fi
[[ ${#files[@]} -eq 0 ]] && exit 0

found=0
for f in "${files[@]}"; do
  [[ "$f" == "$TERMS_FILE" ]] && continue
  if printf '%s\n' "$f" | grep -qiF -f "$tmp_terms"; then
    echo "forbidden term in path: $f" >&2; found=1
  fi
  [[ -f "$f" ]] || continue
  if [[ "${1:-}" == "--all" ]]; then content_cmd=(cat -- "$f"); else content_cmd=(git show ":$f"); fi
  if hits="$("${content_cmd[@]}" | grep -naiF -f "$tmp_terms" | cut -c1-160)"; then
    echo "forbidden term in $f:" >&2; echo "$hits" | sed 's/^/    /' >&2; found=1
  fi
done
if [[ $found -ne 0 ]]; then
  echo "anonymization check FAILED: commit blocked." >&2; exit 1
fi
echo "anonymization check passed (${#files[@]} files)."
