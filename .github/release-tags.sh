#!/bin/bash
# release-tags.sh vX.Y.Z prints the tags of the image, one in a line. It fails unless package.blood and compose.yaml have that version.
# 1.2.3 is also 1.2, 1 and latest. 0.x promises nothing to 0, and 1.3.0-rc.1 is only itself.
version=${1#v}
[[ $1 =~ ^v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(-[0-9A-Za-z.-]+)?$ ]] || { echo "$1 is no version like v1.2.3" >&2; exit 1; }
major=${BASH_REMATCH[1]} minor=${BASH_REMATCH[2]} candidate=${BASH_REMATCH[4]}
grep -qxF "    version: \"$version\"" "$(dirname "$0")/../package.blood" || { echo "package.blood does not have the version $version" >&2; exit 1; }
# With the closing brace: a digest behind the version would start that image, whatever the version says.
grep -qF "/bloody-rss:$version}" "$(dirname "$0")/../compose.yaml" || { echo "compose.yaml does not have the version $version, without a digest" >&2; exit 1; }
echo "$version"
[ -n "$candidate" ] && exit
echo "$major.$minor"
[ "$major" = 0 ] || echo "$major"
echo latest
