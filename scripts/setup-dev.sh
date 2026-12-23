#!/usr/bin/env bash
set -eu

root=$(cd -P -- "$(dirname -- "$0")/.." && pwd -P)
owner=EduuardoPerez
components=(financial-statement-processor financial-statement-sheets-sync financial-statement-orchestrator financial-statement-gmail)
results=('not started' 'not started' 'not started' 'not started')

summary() {
    for i in "${!components[@]}"; do
        printf '%s: %s\n' "${components[$i]}" "${results[$i]}"
    done
    printf 'Workspace: %s/reconciliation.code-workspace\n' "$root"
}
trap summary EXIT

for tool in git uv; do
    if ! command -v "$tool" >/dev/null; then
        printf 'Install %s and rerun setup.\n' "$tool" >&2
        exit 1
    fi
done

is_expected_checkout() (
    local path=$1 name=$2 top origin slug
    [[ -d "$path" && ! -L "$path" ]] || return 1
    top=$(git -C "$path" rev-parse --show-toplevel 2>/dev/null) || return 1
    [[ "$top" == "$path" ]] || return 1
    origin=$(git -C "$path" config --local --get remote.origin.url) || return 1
    git -C "$path" rev-parse --verify --quiet HEAD^{commit} >/dev/null || return 1
    shopt -s nocasematch
    case "$origin" in
        https://github.com/*) slug=${origin#https://github.com/} ;;
        git@github.com:*) slug=${origin#git@github.com:} ;;
        ssh://git@github.com/*) slug=${origin#ssh://git@github.com/} ;;
        ssh://git@github.com:22/*) slug=${origin#ssh://git@github.com:22/} ;;
        *) return 1 ;;
    esac
    slug=${slug%/}
    [[ "${slug%.git}" == "$owner/$name" ]]
)

for i in "${!components[@]}"; do
    name=${components[$i]}
    path=$root/$name
    if [[ -e "$path" || -L "$path" ]]; then
        if ! is_expected_checkout "$path" "$name"; then
            results[$i]='unexpected destination'
            printf 'Expected the checkout root for github.com/%s/%s at %s. Inspect this destination before retrying.\n' "$owner" "$name" "$path" >&2
            exit 1
        fi
    else
        results[$i]='clone failed'
        git clone "https://github.com/$owner/$name.git" "$path"
    fi
    results[$i]='dependency sync failed'
    sync_args=(--locked --all-groups)
    if [[ "$name" == financial-statement-gmail ]]; then
        sync_args+=(--no-editable)
    fi
    if ! (cd -- "$path" && uv sync "${sync_args[@]}"); then
        printf 'Dependency sync failed for %s. Resolve the uv error and rerun setup.\n' "$name" >&2
        exit 1
    fi
    results[$i]='ready'
done
