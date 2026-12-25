#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Host unit tests for PenBlePressure.h (14B/15B Report 5, Report 2, P81c scaling)
and penDescriptor byte-level USB HID report descriptor validation."""
import pathlib
import re
import shutil
import subprocess
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent
source = (ROOT / "NativeHidInput.cpp").read_text(encoding="utf-8")

match = re.search(
    r"static const unsigned char penDescriptor\[\]\s*=\s*\{([^}]+)\};",
    source,
    re.S,
)
assert match, "penDescriptor[] not found in NativeHidInput.cpp"

for required_snippet in (
    "kIOHIDInputReportElementsKey",
    'extern "C" void native_hid_pen_ble_start(void)',
    'extern "C" bool native_hid_pen_ble_sample(',
    'extern "C" void native_hid_pen_ble_diag(',
    'extern "C" IOService *native_hid_pen_allocate(',
):
    assert required_snippet in source, f"missing required snippet: {required_snippet}"

c_harness = r"""
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include "PenBlePressure.h"

int main(void) {
    uint32_t p = 0, raw = 0;

    /* 1. 15-byte 0x05-prefixed M80p Report 5 (pressure = 0x08AB = 2219) */
    uint8_t r15[15] = {0x05, 0xAB, 0x08, 0};
    assert(sheng_pen_ble_decode_pressure_for_pid(SHENG_PEN_PID_FOCUS_M80P, 5, r15, sizeof(r15), &p, &raw) == 1);
    assert(raw == 2219u && p == 2219u);

    /* 2. Wrong Report ID prefix rejected */
    r15[0] = 0x04;
    assert(sheng_pen_ble_decode_pressure_for_pid(SHENG_PEN_PID_FOCUS_M80P, 5, r15, sizeof(r15), &p, &raw) == 0);

    /* 3. 14-byte unprefixed M80p Report 5 (pressure = 3000 = 0x0BB8) */
    uint8_t r14[14] = {0xB8, 0x0B, 0};
    assert(sheng_pen_ble_decode_pressure_for_pid(SHENG_PEN_PID_FOCUS_M80P, 5, r14, sizeof(r14), &p, &raw) == 1);
    assert(raw == 3000u && p == 3000u);

    /* 4. Critical edge case: 14-byte unprefixed payload with low byte == 0x05 (0x0105 = 261) */
    uint8_t r14_low5[14] = {0x05, 0x01, 0x99, 0x00, 0};
    assert(sheng_pen_ble_decode_pressure_for_pid(SHENG_PEN_PID_FOCUS_M80P, 5, r14_low5, sizeof(r14_low5), &p, &raw) == 1);
    assert(raw == 261u && p == 261u);

    /* 5. Short 2B/3B payloads and M80p ceiling clamp */
    uint8_t r2[2] = {0xFF, 0x1F};
    assert(sheng_pen_ble_decode_pressure_for_pid(SHENG_PEN_PID_FOCUS_M80P, 5, r2, sizeof(r2), &p, &raw) == 1);
    assert(p == 8191u);

    uint8_t r3[3] = {0x05, 0xFF, 0x3F};
    assert(sheng_pen_ble_decode_pressure_for_pid(SHENG_PEN_PID_FOCUS_M80P, 5, r3, sizeof(r3), &p, &raw) == 1);
    assert(raw == 16383u && p == 8191u);

    /* 6. P81c (16383 max) linear scaling */
    uint8_t rp81[15] = {0x05, 0x00, 0x20, 0};
    assert(sheng_pen_ble_decode_pressure_for_pid(SHENG_PEN_PID_FOCUS_PRO_P81C, 5, rp81, sizeof(rp81), &p, &raw) == 1);
    assert(raw == 8192u && p == 4095u);

    /* 7. Invalid inputs */
    assert(sheng_pen_ble_decode_pressure_for_pid(SHENG_PEN_PID_FOCUS_M80P, 2, r14, sizeof(r14), &p, &raw) == 0);
    assert(sheng_pen_ble_decode_pressure_for_pid(SHENG_PEN_PID_FOCUS_M80P, 5, r2, 1, &p, &raw) == 0);
    assert(sheng_pen_ble_decode_pressure_for_pid(SHENG_PEN_PID_FOCUS_M80P, 5, NULL, 14, &p, &raw) == 0);

    /* 8. Freshness helper */
    assert(sheng_pen_ble_fresh_pressure(4000, 1000, 1400, 500) == 4000u);
    assert(sheng_pen_ble_fresh_pressure(4000, 1000, 1500, 500) == 0u);
    assert(sheng_pen_ble_fresh_pressure(9999, 1000, 1100, 500) == 8191u);

    /* 9. Report 2 decoding (0x4E lower, 0x4B upper, 0x6E focus, release, unprefixed, multi-key) */
    uint32_t btns = 0, key = 0;
    uint8_t rLower[2] = {0x02, 0x4e};
    assert(sheng_pen_ble_decode_report2(rLower, sizeof(rLower), &btns, &key) == 1);
    assert(btns == SHENG_PEN_BTN_LOWER && key == SHENG_PEN_KEY_LOWER);

    uint8_t rUpper[2] = {0x02, 0x4b};
    assert(sheng_pen_ble_decode_report2(rUpper, sizeof(rUpper), &btns, &key) == 1);
    assert(btns == SHENG_PEN_BTN_UPPER && key == SHENG_PEN_KEY_UPPER);

    uint8_t rFocus[2] = {0x02, 0x6e};
    assert(sheng_pen_ble_decode_report2(rFocus, sizeof(rFocus), &btns, &key) == 1);
    assert(btns == SHENG_PEN_BTN_FOCUS && key == SHENG_PEN_KEY_FOCUS);

    uint8_t rRel[2] = {0x02, 0x00};
    assert(sheng_pen_ble_decode_report2(rRel, sizeof(rRel), &btns, &key) == 1);
    assert(btns == 0u && key == 0u);

    uint8_t rUnpref[1] = {0x4e};
    assert(sheng_pen_ble_decode_report2(rUnpref, sizeof(rUnpref), &btns, &key) == 1);
    assert(btns == SHENG_PEN_BTN_LOWER && key == SHENG_PEN_KEY_LOWER);

    uint8_t rMulti[3] = {0x02, 0x4e, 0x4b};
    assert(sheng_pen_ble_decode_report2(rMulti, sizeof(rMulti), &btns, &key) == 1);
    assert(btns == (SHENG_PEN_BTN_LOWER | SHENG_PEN_BTN_UPPER) && key == SHENG_PEN_KEY_LOWER);

    assert(sheng_pen_ble_decode_report2(NULL, 2, &btns, &key) == 0);
    assert(sheng_pen_ble_decode_report2(rLower, 0, &btns, &key) == 0);
    assert(sheng_pen_ble_decode_report2(rLower, 2, NULL, &key) == 0);

    puts("PASS: PenBlePressure.h C11 host tests");
    return 0;
}
"""

cpp_harness = f"""
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <vector>
#include "PenBlePressure.h"

static const uint8_t penDescriptor[] = {{ {match.group(1)} }};

int main() {{
    uint32_t usagePage = 0, reportSize = 0, reportCount = 0, reportId = 0;
    int32_t logMin = 0, logMax = 0, physMin = 0, physMax = 0;
    uint32_t unit = 0, unitExp = 0, totalInputBits = 0;
    int collectionDepth = 0;
    std::vector<uint32_t> localUsages;
    bool sawX = false, sawY = false, sawPressure = false, sawTiltX = false, sawTiltY = false;
    bool sawInRange = false, sawTip = false, sawBarrel = false, sawBarrel2 = false;

    size_t i = 0;
    while (i < sizeof(penDescriptor)) {{
        uint8_t b = penDescriptor[i++];
        unsigned sizeCode = b & 3u;
        unsigned len = (sizeCode == 3u) ? 4u : sizeCode;
        unsigned type = (b >> 2) & 3u;
        unsigned tag  = (b >> 4) & 0x0fu;
        assert(i + len <= sizeof(penDescriptor));
        uint32_t uval = 0;
        for (unsigned k = 0; k < len; ++k) uval |= static_cast<uint32_t>(penDescriptor[i + k]) << (8u * k);
        int32_t sval = static_cast<int32_t>(uval);
        if (len == 1 && (uval & 0x80u)) sval = static_cast<int32_t>(uval | 0xffffff00u);
        else if (len == 2 && (uval & 0x8000u)) sval = static_cast<int32_t>(uval | 0xffff0000u);
        i += len;

        if (type == 1) {{
            if (tag == 0) usagePage = uval;
            else if (tag == 1) logMin = sval;
            else if (tag == 2) logMax = sval;
            else if (tag == 3) physMin = sval;
            else if (tag == 4) physMax = sval;
            else if (tag == 5) unitExp = uval;
            else if (tag == 6) unit = uval;
            else if (tag == 7) reportSize = uval;
            else if (tag == 8) reportId = uval;
            else if (tag == 9) reportCount = uval;
        }} else if (type == 2) {{
            if (tag == 0) localUsages.push_back(uval);
        }} else if (type == 0) {{
            if (tag == 0x0a) {{
                ++collectionDepth;
            }} else if (tag == 0x0c) {{
                assert(collectionDepth > 0);
                --collectionDepth;
            }} else if (tag == 0x08) {{
                totalInputBits += reportSize * reportCount;
                for (uint32_t u : localUsages) {{
                    if (usagePage == 0x0d && u == 0x32) sawInRange = true;
                    if (usagePage == 0x0d && u == 0x42) sawTip = true;
                    if (usagePage == 0x0d && u == 0x44) sawBarrel = true;
                    if (usagePage == 0x0d && u == 0x5a) sawBarrel2 = true;
                    if (usagePage == 0x01 && u == 0x30) {{
                        sawX = true;
                        assert(logMin == 0 && logMax == 32767);
                        assert(physMin == 0 && physMax == 2621 && unit == 0x11 && unitExp == 0x0e);
                    }}
                    if (usagePage == 0x01 && u == 0x31) {{
                        sawY = true;
                        assert(logMin == 0 && logMax == 32767);
                        assert(physMin == 0 && physMax == 1747 && unit == 0x11 && unitExp == 0x0e);
                    }}
                    if (usagePage == 0x0d && u == 0x30) {{
                        sawPressure = true;
                        assert(logMin == 0 && logMax == 4095 && unit == 0 && physMax == 0);
                    }}
                    if (usagePage == 0x0d && u == 0x3d) {{
                        sawTiltX = true;
                        assert(logMin == -32767 && logMax == 32767 && physMin == -90 && physMax == 90 && unit == 0x14);
                        assert(reportSize == 16u && reportCount == 2u);
                    }}
                    if (usagePage == 0x0d && u == 0x3e) sawTiltY = true;
                }}
            }}
            localUsages.clear();
        }}
    }}

    assert(collectionDepth == 0);
    assert(reportId == 4u);
    assert(totalInputBits == 88u);
    assert(sawInRange && sawTip && sawBarrel && sawBarrel2);
    assert(sawX && sawY && sawPressure && sawTiltX && sawTiltY);
    std::printf("PASS: penDescriptor C++20 host tests (report_id=%u, 12 bytes)\\n", reportId);
    return 0;
}}
"""

cc = shutil.which("clang") or shutil.which("gcc") or shutil.which("cc")
cxx = shutil.which("clang++") or shutil.which("g++") or shutil.which("c++")
assert cc and cxx, "C/C++ compiler not found on PATH"

with tempfile.TemporaryDirectory() as tmp:
    tmp_path = pathlib.Path(tmp)
    c_src = tmp_path / "test_pen_ble.c"
    c_exe = tmp_path / "test_pen_ble_c"
    c_src.write_text(c_harness, encoding="utf-8")
    subprocess.run(
        [cc, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-Wpedantic",
         "-I", str(ROOT), str(c_src), "-o", str(c_exe)],
        check=True,
    )
    subprocess.run([str(c_exe)], check=True)

    cpp_src = tmp_path / "test_pen_ble.cpp"
    cpp_exe = tmp_path / "test_pen_ble_cpp"
    cpp_src.write_text(cpp_harness, encoding="utf-8")
    subprocess.run(
        [cxx, "-std=c++20", "-O2", "-Wall", "-Wextra", "-Werror",
         "-I", str(ROOT), str(cpp_src), "-o", str(cpp_exe)],
        check=True,
    )
    subprocess.run([str(cpp_exe)], check=True)
