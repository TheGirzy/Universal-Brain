#!/bin/sh
dir="${0%/*}"
state="$dir/../.state"
input="$(cat)"
case "$input" in
  *'"hook_event_name":"PreToolUse"'*)
    case "$input" in
      *'"tool_name":"Bash"'*|*'"tool_name":"PowerShell"'*|*'"tool_name":"mcp__'*)
        hit=""
        case "$input" in
          *'"tool_name":"mcp__'*)
            call="${input#*\"tool_name\":\"mcp__}"
            case "$call" in
              *'"tool_input"'*) ;;
              *) call="$input" ;;
            esac
            case "$call" in
              *[Ss]cript*|*[Ss]hader*|*[Dd]elete*|*[Rr]emove*|*[Mm]ove*|*[Rr]ename*) hit=1 ;;
              *'"path"'*|*'"file_path"'*|*'"uri"'*|*'"file"'*|*'"filename"'*)
                case "$call" in *'"content'*|*'"code"'*|*'"text"'*|*'"new'*|*'"replacement"'*|*'"source"'*|*'"edits"'*) hit=1 ;; esac ;;
            esac ;;
        esac
        for file in "$dir"/../skills/*/trigger.txt "$dir"/../skills/*/trigger.own.txt; do
          [ -f "$file" ] || continue
          while IFS=';' read -r kind word rest || [ -n "$kind" ]; do
            [ -n "$word" ] || continue
            case "$input" in *"$word"*) hit=1; break 2 ;; esac
          done < "$file"
        done
        [ -n "$hit" ] || exit 0 ;;
    esac ;;
  *'"hook_event_name":"PostToolUse"'*)
    [ -f "$dir/../../.git" ] || { set -- "$state"/runs/*.json; [ -e "$1" ] || exit 0; } ;;
esac
py=""
[ -f "$state/python" ] && read -r py < "$state/python"
if ! command -v "$py" >/dev/null 2>&1; then
  py=""
  for name in python3 python py; do
    if "$name" -c 'import sys; sys.exit(sys.version_info < (3, 10))' >/dev/null 2>&1; then
      py="$name"
      mkdir -p "$state" && printf '%s\n' "$py" > "$state/python"
      break
    fi
  done
fi
if [ -z "$py" ]; then
  case "$input" in *'"hook_event_name":"SessionStart"'*) echo "The Brain needs Python 3.10 or newer, and this computer has none in its path. Until then its guards and commands do not work. Tell the owner in one line." ;; esac
  exit 0
fi
printf '%s' "$input" | "$py" "$dir/hook.py" claude
