#!/bin/sh
dir="${0%/*}"
state="$dir/../.state"
input="$(cat)"
looked_enough() {
  asked="${input#*\"session_id\":\"}"
  [ -e "$state/reading/${asked%%\"*}.full" ]
}
case "$input" in
  *'"hook_event_name":"PreToolUse"'*)
    case "$input" in
      *'"tool_name":"Read"'*)
        case "$input" in *'"limit":'*|*'"offset":'*|*.png'"'*|*.jpg'"'*|*.md'"'*|*.json'"'*) exit 0 ;; esac
        looked_enough && exit 0
        file="${input#*\"file_path\":\"}"
        size="$(wc -c < "$(printf '%s' "${file%%\"*}" | tr -s '\\' '/')" 2>/dev/null)" && [ "$size" -lt 12000 ] && exit 0 ;;
      *'"tool_name":"Grep"'*)
        case "$input" in *'"output_mode":"content"'*) ;; *) exit 0 ;; esac
        looked_enough && exit 0 ;;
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
              *[Ss]cript*|*[Ss]hader*|*[Dd]elete*|*[Rr]emove*|*[Mm]ove*|*[Rr]ename*|*[Tt]rash*|*deletion*) hit=1 ;;
              *'"path"'*|*'"file_path"'*|*'"uri"'*|*'"file"'*|*'"filename"'*)
                case "$call" in *'"content'*|*'"code"'*|*'"text"'*|*'"new'*|*'"replacement"'*|*'"source"'*|*'"edits"'*) hit=1 ;; esac ;;
            esac ;;
        esac
        case "$input" in
          *[!A-Za-z0-9_-][Rr][Mm][!A-Za-z0-9_-]*|*'\n'[Rr][Mm][!A-Za-z0-9_-]*|*'\t'[Rr][Mm][!A-Za-z0-9_-]*) hit=1 ;;
          *[!A-Za-z0-9_-][Rr][Dd][!A-Za-z0-9_-]*|*'\n'[Rr][Dd][!A-Za-z0-9_-]*|*'\t'[Rr][Dd][!A-Za-z0-9_-]*) hit=1 ;;
          *[!A-Za-z0-9_-][Rr][Ii][!A-Za-z0-9_-]*|*'\n'[Rr][Ii][!A-Za-z0-9_-]*|*'\t'[Rr][Ii][!A-Za-z0-9_-]*) hit=1 ;;
          *[!A-Za-z0-9_-][Dd][Ee][Ll][!A-Za-z0-9_-]*|*'\n'[Dd][Ee][Ll][!A-Za-z0-9_-]*|*'\t'[Dd][Ee][Ll][!A-Za-z0-9_-]*) hit=1 ;;
          *[Rr][Ee][Mm][Oo][Vv][Ee]-[Ii][Tt][Ee][Mm]*|*[Rr][Mm][Dd][Ii][Rr]*|*[Ee][Rr][Aa][Ss][Ee]*|*[Uu][Nn][Ll][Ii][Nn][Kk]*|*[Ss][Hh][Rr][Ee][Dd]*|*[Rr][Ii][Mm][Rr][Aa][Ff]*|*[Rr][Mm][Tt][Rr][Ee][Ee]*|*[Rr][Mm][Ss][Yy][Nn][Cc]*|*[Rr][Mm]_[Rr]*) hit=1 ;;
          *[Dd][Ee][Ll][Ee][Tt][Ee]*|*[Tt][Rr][Aa][Ss][Hh]*|*remove*[Ss]ync*|*emptyDir*|*remove_*|*git*clean*|*robocopy*|*ROBOCOPY*|*Robocopy*) hit=1 ;;
          *[Mm][Kk][Ff][Ss]*|*[Ww][Ii][Pp][Ee][Ff][Ss]*|*[Dd][Ii][Ss][Kk][Pp][Aa][Rr][Tt]*|*[Ff][Oo][Rr][Mm][Aa][Tt]-[Vv][Oo][Ll][Uu][Mm][Ee]*|*[Cc][Ll][Ee][Aa][Rr]-[Dd][Ii][Ss][Kk]*|*[Ii][Nn][Ii][Tt][Ii][Aa][Ll][Ii][Zz][Ee]-[Dd][Ii][Ss][Kk]*|*[Ff][Oo][Rr][Mm][Aa][Tt]' '[A-Za-z]:*) hit=1 ;;
          *project.json*deletion*|*deletion*project.json*|*guards.deletion*) hit=1 ;;
          *'<<'*|*python*' -c '*|*node*' -e '*) hit=1 ;;
        esac
        if [ -z "$hit" ]; then
          case "$input" in
            *[!A-Za-z]cat' '*|*Get-Content*|*'git grep'*|*[!A-Za-z]rg' '*|*Select-String*|*'grep -r'*|*'grep -R'*|*'grep -'[A-Za-z][rR]*|*'grep -'[A-Za-z][A-Za-z][rR]*|*'grep --'*) looked_enough || hit=1 ;;
          esac
        fi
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
