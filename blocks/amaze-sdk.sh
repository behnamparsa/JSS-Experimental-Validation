#!/usr/bin/env bash
# Match the upstream emulator action within the instrumentation step.
# sdkmanager can exit successfully even when it skips an unlicensed package.
set -euo pipefail
[[ "$PROJECT_KEY/$API_LEVEL/$IMAGE_TARGET/$AVD_ABI/$SDK_CHANNEL" == 'amazefilemanager/28/default/x86_64/3' ]]
sdk="${ANDROID_HOME:-${ANDROID_SDK_ROOT:?Android SDK required}}"
manager="$sdk/cmdline-tools/latest/bin/sdkmanager"
image="system-images/android-28/default/x86_64"
"$manager" --install 'build-tools;37.0.0' platform-tools 'platforms;android-28' </dev/null
printf 'y\n' | "$manager" --install emulator --channel=3
test -x "$sdk/emulator/emulator" || { echo '::error::Missing Android emulator'; exit 1; }
printf 'y\n' | "$manager" --install 'system-images;android-28;default;x86_64' --channel=3
test -s "$sdk/$image/system.img" || { echo '::error::Missing API 28 default x86_64 image'; exit 1; }
for pkg in emulator "$image"; do
  if [[ -f "$sdk/$pkg/source.properties" ]]; then
    echo "[$pkg]"
    grep -E '^Pkg\.(Revision|Desc)' "$sdk/$pkg/source.properties" || true
  fi
done
