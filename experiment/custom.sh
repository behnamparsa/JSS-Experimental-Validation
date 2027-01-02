#!/usr/bin/env bash
# Run from the pinned Android project root on a fresh Linux runner.
set -euo pipefail
case "${PROJECT_KEY:?Missing PROJECT_KEY}" in
  migration)
    api=${API_LEVEL:?Missing MigrationCodelab matrix API}
    [[ "$api" == 26 || "$api" == 29 ]] || { echo "::error::Unexpected MigrationCodelab API"; exit 2; }
    abi=x86
    profile=default
    # Mirror the source workflow, which leaves the AVD profile unset.
    avd_args=()
    emulator_args=(-no-snapshot)
    ;;
  aegis)
    api=${API_LEVEL-31}
    [[ "$api" == 31 ]] || { echo "::error::Unexpected Aegis API"; exit 2; }
    abi=x86_64
    profile=pixel_3a
    avd_args=(--device "$profile")
    emulator_args=(-memory 4096 -camera-back none)
    ;;
  *) echo "::error::Unknown project"; exit 2 ;;
esac
sdk="${ANDROID_HOME:-${ANDROID_SDK_ROOT:?Android SDK required}}"
export PATH="$sdk/cmdline-tools/latest/bin:$sdk/platform-tools:$sdk/emulator:$PATH"
export ANDROID_AVD_HOME="${ANDROID_AVD_HOME:-$HOME/.android/avd}"
out="${GITHUB_WORKSPACE:?}/evidence"
mkdir -p "$ANDROID_AVD_HOME" "$out"
avd="jss_${PROJECT_KEY}_${api}_custom"
image="system-images;android-$api;default;$abi"
image_dir="system-images/android-$api/default/$abi"
serial=emulator-5554
log="${RUNNER_TEMP:?}/$avd.log"
test "$(uname -m)" = x86_64
sdkmanager --install 'build-tools;37.0.0' platform-tools "platforms;android-$api" </dev/null
sdkmanager --install emulator --channel=0 </dev/null
sdkmanager --install "$image" --channel=0 </dev/null
test -f "$sdk/$image_dir/system.img" || { echo "::error::Missing $image"; exit 1; }
avdmanager create avd --force -n "$avd" --package "$image" "${avd_args[@]}" <<< 'no'
ini="$ANDROID_AVD_HOME/$avd.avd/config.ini"
test -s "$ini"
sed -i -E '/^hw\.cpu\.ncore[[:space:]]*=/d' "$ini"
printf '\nhw.cpu.ncore=2\n' >> "$ini"
if [[ "$PROJECT_KEY" == aegis ]]; then
  sed -i -E '/^(hw\.ramSize|hw\.heapSize|disk\.dataPartition\.size)[[:space:]]*=/d' "$ini"
  printf 'hw.ramSize=4096M\nhw.heapSize=512M\ndisk.dataPartition.size=8G\n' >> "$ini"
  if grep -Eq '^hw\.device\.name[[:space:]]*=' "$ini"; then
    grep -Eiq '^hw\.device\.name[[:space:]]*=[[:space:]]*pixel[_ ]3a[[:space:]]*$' "$ini" ||
      { echo "::error::Unexpected Aegis AVD profile"; exit 1; }
  fi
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
"$sdk/emulator/emulator" -avd "$avd" -port 5554 -no-window -gpu swiftshader_indirect \
  -noaudio -no-boot-anim "${emulator_args[@]}" > "$log" 2>&1 &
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
if [[ "$PROJECT_KEY" == migration ]]; then
  ./gradlew connectedCheck --stacktrace
else
  # Match Aegis's log buffer setup and failure marker. Keep only the test report.
  mkdir -p artifacts/report
  adb logcat -c
  adb logcat -G 16M && adb logcat -g
  rc=0
  ./gradlew connectedCheck || { rc=$?; touch tests_failing; }
  if [[ -d app/build/reports/androidTests/connected ]]; then
    cp -r app/build/reports/androidTests/connected/. artifacts/report/
  elif (( rc == 0 )); then
    echo "::error::Aegis instrumentation report missing"
    exit 1
  fi
  if (( rc != 0 )); then exit "$rc"; fi
  test ! -f tests_failing
fi
