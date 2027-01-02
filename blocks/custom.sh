#!/usr/bin/env bash
# Run from the pinned Android project root on a fresh Linux runner.
set -euo pipefail
api=$API_LEVEL
abi=$AVD_ABI
profile=$AVD_PROFILE
avd_args=()
[[ "$profile" == default ]] || avd_args=(--device "$profile")
read -ra emulator_args <<< "$AVD_FLAGS"
sdk="${ANDROID_HOME:-${ANDROID_SDK_ROOT:?Android SDK required}}"
export PATH="$sdk/cmdline-tools/latest/bin:$sdk/platform-tools:$sdk/emulator:$PATH"
export ANDROID_AVD_HOME="${ANDROID_AVD_HOME:-$HOME/.android/avd}"
out="${GITHUB_WORKSPACE:?}/evidence"
mkdir -p "$ANDROID_AVD_HOME" "$out"
avd="jss_${PROJECT_KEY}_${api}_custom"
image="system-images;android-$api;$IMAGE_TARGET;$abi"
image_dir="system-images/android-$api/$IMAGE_TARGET/$abi"
serial=emulator-5554
log="${RUNNER_TEMP:?}/$avd.log"
test "$(uname -m)" = x86_64
sdkmanager --install 'build-tools;37.0.0' platform-tools "platforms;android-$api" </dev/null
if [[ "$PROJECT_KEY" == antennapod ]]; then
  # Match AntennaPod's upstream canary channel. A skipped licence can still return 0.
  [[ "$image/$SDK_CHANNEL" == 'system-images;android-36;aosp_atd;x86_64/3' ]]
  printf 'y\n' | sdkmanager --install emulator --channel="$SDK_CHANNEL"
  test -x "$sdk/emulator/emulator" || { echo "::error::Missing Android emulator"; exit 1; }
  printf 'y\n' | sdkmanager --install "$image" --channel="$SDK_CHANNEL"
  test -s "$sdk/$image_dir/system.img" || { echo "::error::Missing or empty $image"; exit 1; }
else
  sdkmanager --install emulator --channel="$SDK_CHANNEL" </dev/null
  sdkmanager --install "$image" --channel="$SDK_CHANNEL" </dev/null
  test -f "$sdk/$image_dir/system.img" || { echo "::error::Missing $image"; exit 1; }
fi
avdmanager create avd --force -n "$avd" --package "$image" "${avd_args[@]}" <<< 'no'
ini="$ANDROID_AVD_HOME/$avd.avd/config.ini"
test -s "$ini"
sed -i -E '/^hw\.cpu\.ncore[[:space:]]*=/d' "$ini"
printf '\nhw.cpu.ncore=2\n' >> "$ini"
if [[ -n "$AVD_DISK" ]]; then
  sed -i '/^disk.dataPartition.size=/d' "$ini"
  printf 'disk.dataPartition.size=%s\n' "$AVD_DISK" >> "$ini"
fi
grep -E '^(hw\.device\.name|hw\.cpu\.|hw\.ramSize|hw\.heapSize|vm\.heapSize|disk\.dataPartition\.size|abi\.type|tag\.id|image\.sysdir\.1)' \
  "$ini" > "$out/avd-settings.txt"
grep -Fq "$image_dir/" "$ini" || { echo "::error::Unexpected AVD image"; exit 1; }
for pkg in emulator "$image_dir"; do
  if test -f "$sdk/$pkg/source.properties"; then
    echo "[$pkg]"
    grep -E '^Pkg\.(Revision|Desc)' "$sdk/$pkg/source.properties" || true
  fi
done > "$out/sdk-versions.txt"

adb start-server
[[ -z "$(adb devices | awk 'NR>1 && NF {print $1}')" ]] ||
  { echo "::error::A device was already connected"; exit 1; }
"$sdk/emulator/emulator" -avd "$avd" -port 5554 "${emulator_args[@]}" > "$log" 2>&1 &
pid=$!
finish_emulator() {
  rc=$?
  trap - EXIT
  set +e
  timeout 10s adb -s "$serial" emu kill >/dev/null 2>&1
  for _ in {1..10}; do
    kill -0 "$pid" 2>/dev/null || break
    sleep 1
  done
  if kill -0 "$pid" 2>/dev/null; then
    kill -TERM "$pid" 2>/dev/null
    sleep 1
    kill -KILL "$pid" 2>/dev/null
  fi
  wait "$pid" 2>/dev/null
  grep -E 'Android emulator version|Found systemPath|PANIC[: ]|ERROR[ :|]|Boot completed' \
    "$log" | tail -n 30 > "$out/emulator-status.txt"
  if ((rc != 0)); then cat "$out/emulator-status.txt"; fi
  exit "$rc"
}
trap finish_emulator EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
device() { timeout 15s adb -s "$serial" "$@"; }
deadline=$((SECONDS + 600))
until [[ "$(device shell getprop sys.boot_completed 2>/dev/null | tr -d '\r' || true)" == 1 ]] &&
      device shell pm path android 2>/dev/null | grep -q '^package:'; do
  kill -0 "$pid" 2>/dev/null || { echo "::error::Emulator exited before boot"; exit 1; }
  (( SECONDS < deadline )) || { echo "::error::Emulator boot timed out"; exit 1; }
  sleep 2
done
device shell input keyevent 82
for setting in window_animation_scale transition_animation_scale animator_duration_scale; do
  device shell settings put global "$setting" 0.0
done
actual_api=$(device shell getprop ro.build.version.sdk | tr -d '\r')
actual_abi=$(device shell getprop ro.product.cpu.abi | tr -d '\r')
{
  echo "api_level=$actual_api"
  echo "abi=$actual_abi"
  echo "device_profile=$profile"
  echo "image=$image"
  for prop in ro.build.fingerprint ro.product.model dalvik.vm.heapsize; do
    echo "$prop=$(device shell getprop "$prop" | tr -d '\r')"
  done
  device shell df -k /data
} | tee "$out/device.txt"
[[ "$actual_api" == "$api" && "$actual_abi" == "$abi" ]] ||
  { echo "::error::Unexpected device API or ABI"; exit 1; }
export ANDROID_SERIAL="$serial"
[[ "$(adb devices | awk 'NR>1 && NF {print $1, $2}')" == "$serial device" ]] ||
  { echo "::error::Expected one connected device"; exit 1; }
bash -eo pipefail "$1"
