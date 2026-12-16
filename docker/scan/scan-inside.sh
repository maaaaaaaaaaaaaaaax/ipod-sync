#!/usr/bin/env bash
# Runs in the container: scan /source (read-only), write a report to /reports.
set -uo pipefail
report=/reports/scan-$(date +%Y-%m-%d_%H%M%S).txt

{
    echo "# Malware scan $(date -u '+%Y-%m-%d %H:%M UTC')"
    echo
    echo "## Files that don't belong on a music player (by name)"
    find /source -type f \( -iname autorun.inf -o -iname '*.exe' -o -iname '*.dll' -o -iname '*.scr' \
        -o -iname '*.com' -o -iname '*.bat' -o -iname '*.cmd' -o -iname '*.vbs' -o -iname '*.ps1' \
        -o -iname '*.js' -o -iname '*.jar' -o -iname '*.msi' -o -iname '*.lnk' -o -iname '*.apk' \) -print
    echo
    echo "## ClamAV"
} >"$report"

clamscan --recursive --infected --alert-exceeds-max=yes \
    --max-filesize=2000M --max-scansize=2000M --max-scantime=600000 \
    /source 2>&1 | tee -a "$report"
status=${PIPESTATUS[0]}

case $status in
    0) result="RESULT: ClamAV found nothing." ;;
    1) result="RESULT: ClamAV flagged files, see above. 'Heuristics.Limits.Exceeded' means too big to scan fully, not malware." ;;
    *) result="RESULT: the scan had errors (code $status) and may be incomplete." ;;
esac
printf '\n%s\n' "$result" | tee -a "$report"
echo "Report: reports/$(basename "$report")"
exit "$status"
