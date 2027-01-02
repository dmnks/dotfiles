#!/usr/bin/env bash
set -euo pipefail

case ${1:-} in
    light) tint=9 ;;
    dark)  tint=5 ;;
    *) echo "Usage: wbr gradient light|dark IMAGE" >&2; exit 2 ;;
esac
[[ $# == 2 && -f $2 ]] || { echo "Expected a wallpaper file" >&2; exit 2; }

cache="${XDG_CACHE_HOME:-$HOME/.cache}/waybar"
file="$cache/$1.css"
# Keep the wallpaper identity in the CSS so switching to an older file works.
stamp="/* $(stat -Lc '%d:%i:%y:%s' -- "$2") */"
if [[ $file -nt $0 ]] && read -r first < "$file" && [[ $first == "$stamp" ]]; then
    exec cat "$file"
fi

mkdir -p "$cache"
tmp=$(mktemp "$file.XXXXXX")
trap 'rm -f "$tmp"' EXIT

# Blur the top strip and sample every 5%. Target 5:1 even with 20% hover.
magick "${2}[0]" -auto-orient -colorspace sRGB -alpha off \
    -resize '2560x1440^' -gravity center -extent 2560x1440 \
    -gravity north -crop 2560x84+0+0 +repage -resize '501x1!' \
    -virtual-pixel edge -blur 0x17 -fill white -colorize "$tint%" -depth 8 rgb:- |
od -An -v -tu1 -w3 |
awk -v stamp="$stamp" -v mode="$1" '
    function hover(x) { return ((0.2 + 0.8*x/255 + 0.055)/1.055)^2.4 }
    function adjust(fg,r,g,b) {
        if (fg == "black") return .2126*r + .7152*g + .0722*b < 157
        return .2126*hover(r) + .7152*hover(g) + .0722*hover(b) > .155
    }
    # Compare both foregrounds by the total RGB change needed across the bar.
    function sample(fg,r,g,b,  target) {
        target = fg == "black" ? 255 : 0
        while (adjust(fg,r,g,b)) {
            r += (target-r)*.01
            g += (target-g)*.01
            b += (target-b)*.01
        }
        cost[fg] += (r-$1)^2 + (g-$2)^2 + (b-$3)^2
        stops[fg] = stops[fg] sprintf(",\n    #%02x%02x%02x",r,g,b)
    }
    (NR-1)%25 == 0 {
        sample("black",$1,$2,$3)
        sample("white",$1,$2,$3)
    }
    END {
        if (NR != 501) exit 1
        fg = mode == "light" ? "black" : "white"
        if (cost["black"] != cost["white"])
            fg = cost["black"] < cost["white"] ? "black" : "white"
        print stamp
        print "@define-color foreground " fg ";"
        print "@define-color highlight alpha(@foreground, 0.2);"
        print "@define-color disabled alpha(@foreground, 0.3);"
        print "@define-color contour alpha(@foreground, 0.7);"
        print "@define-color shadow " (fg == "black" ? "alpha(white, 0.2);" : "alpha(black, 0.18);")
        print "window#waybar { background: linear-gradient(90deg" stops[fg] "); }"
    }
' > "$tmp"

mv "$tmp" "$file"
cat "$file"
