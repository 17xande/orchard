"""Touch firmware personalities: one recipe output per personality, named as apple_z2 asks.

The iPhone 8 and 8 Plus IPSWs carry two touch firmware personalities each
(D20.mtprops: C1F5D,3 and C1F5D,4; D21.mtprops: C1F5E,3 and C1F5E,4), and the
unit's ADT names the one its controller needs (multi-touch
hid-merge-personality, which m1n1 passes on). apple_z2 loads
<apple,firmware-prefix>-<personality>.bin, and firmware-name when the
bootloader passes no personality.
"""
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

import kernel_source

ROOT = Path(__file__).resolve().parents[1]
DTS = 'arch/arm64/boot/dts/apple/'
# board: (recipe, mtprops personalities, device tree files that set its touchscreen, in include order)
BOARDS = {
    'd20': ('d20', ('C1F5D,3', 'C1F5D,4'), ('t8015-8.dtsi', 't8015-d20.dts')),
    'd201': ('d201', ('C1F5D,3', 'C1F5D,4'), ('t8015-8.dtsi', 't8015-d201.dts')),
    'd21': ('d21', ('C1F5E,3', 'C1F5E,4'), ('t8015-8.dtsi', 't8015-8plus.dtsi', 't8015-d21.dts')),
    'd211': ('d211', ('C1F5E,3', 'C1F5E,4'), ('t8015-8.dtsi', 't8015-8plus.dtsi', 't8015-d211.dts')),
}


def slug(personality):
    return personality.lower().replace(',', '-')


def touch_outputs(board):
    recipe = json.loads((ROOT / f'devices/{board}/firmware.json').read_text())
    return {row['steps'][0]['profile']: row['destination'].removeprefix('lib/firmware/')
            for row in recipe['outputs'] if row['steps'][0]['step'].startswith('z2fw-')}


def touchscreen_property(files, name):
    """The last value of a touchscreen string property across the board's device tree files."""
    value = None
    for file in files:
        text = kernel_source.read(DTS + file)
        for node in re.finditer(r'(?:&touchscreen|touchscreen:\s*[\w@-]+)\s*\{(.*?)\n\s*\};', text, re.S):
            found = re.search(rf'^\s*{re.escape(name)}\s*=\s*"([^"]+)";', node.group(1), re.M)
            if found:
                value = found.group(1)
    return value


class TouchPersonalities(unittest.TestCase):
    def test_every_personality_has_its_own_output(self):
        for board, (recipe, personalities, _) in BOARDS.items():
            with self.subTest(board=board):
                outputs = touch_outputs(recipe)
                self.assertEqual(sorted(outputs), sorted(personalities))
                prefixes = {name.removesuffix(f'-{slug(p)}.bin') for p, name in outputs.items()}
                self.assertEqual(len(prefixes), 1, outputs)
                for personality, name in outputs.items():
                    self.assertTrue(name.endswith(f'-{slug(personality)}.bin'), name)

    def test_device_tree_names_files_the_recipe_installs(self):
        for board, (recipe, _, files) in BOARDS.items():
            with self.subTest(board=board):
                outputs = touch_outputs(recipe)
                fallback = touchscreen_property(files, 'firmware-name')
                self.assertIn(fallback, outputs.values())
                prefix = touchscreen_property(files, 'apple,firmware-prefix')
                if prefix is None:
                    continue  # a kernel from before personality selection: firmware-name only
                for personality, name in outputs.items():
                    self.assertEqual(name, f'{prefix}-{slug(personality)}.bin')

    def test_name_selection_c(self):
        """Compile and run the driver's name selection on the host."""
        cc = shutil.which('cc')
        if not cc:
            self.skipTest('host C compiler unavailable')
        text = kernel_source.read('drivers/input/touchscreen/apple_z2.c')
        start = text.find('static const char *apple_z2_fw_name(')
        if start < 0:
            self.skipTest('kernel from before personality selection')
        end = text.index('\n}\n', start) + 3
        harness = r'''
#include <assert.h>
#include <ctype.h>
#include <errno.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define GFP_KERNEL 0
#define ERR_PTR(e) ((void *)(intptr_t)(e))
#define IS_ERR(p) ((uintptr_t)(p) >= (uintptr_t)-4095)
#define dev_info(...) ((void)0)
#define dev_err(...) ((void)0)
struct device { const char *prefix, *personality; };
static int device_property_read_string(struct device *dev, const char *name, const char **value) {
    const char *v = !strcmp(name, "apple,firmware-prefix") ? dev->prefix :
                    !strcmp(name, "apple,hid-merge-personality") ? dev->personality : NULL;
    if (!v) return -EINVAL;
    *value = v;
    return 0;
}
static char *devm_kasprintf(struct device *dev, int flags, const char *format, ...) {
    (void)dev; (void)flags;
    char *result = malloc(512);
    va_list args; va_start(args, format); vsnprintf(result, 512, format, args); va_end(args);
    return result;
}
''' + text[start:end] + r'''
static const char *pick(const char *prefix, const char *personality) {
    struct device dev = { prefix, personality };
    return apple_z2_fw_name(&dev, "apple/fallback.bin");
}
int main(void) {
    assert(!strcmp(pick("apple/dfrmtfw-d201", "C1F5D,4"), "apple/dfrmtfw-d201-c1f5d-4.bin"));
    assert(!strcmp(pick("apple/dfrmtfw-d201", "C1F5D,3"), "apple/dfrmtfw-d201-c1f5d-3.bin"));
    assert(!strcmp(pick("apple/dfrmtfw-d21", "C1F5E,3"), "apple/dfrmtfw-d21-c1f5e-3.bin"));
    /* A board without a prefix, or a boot without a personality: firmware-name. */
    assert(!strcmp(pick(NULL, "C1F5D,4"), "apple/fallback.bin"));
    assert(!strcmp(pick("apple/dfrmtfw-d201", NULL), "apple/fallback.bin"));
    /* Never a path out of the firmware directory, never an empty personality. */
    assert(IS_ERR(pick("apple/dfrmtfw-d201", "../../x")));
    assert(IS_ERR(pick("apple/dfrmtfw-d201", "")));
    return 0;
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / 'pick.c'
            source.write_text(harness)
            built = subprocess.run([cc, '-std=gnu11', '-Wall', '-Werror', '-o', str(Path(tmp) / 'pick'), str(source)],
                                   capture_output=True, text=True, timeout=60)
            self.assertEqual(built.returncode, 0, built.stderr)
            ran = subprocess.run([str(Path(tmp) / 'pick')], capture_output=True, text=True, timeout=10)
            self.assertEqual(ran.returncode, 0, ran.stderr)


if __name__ == '__main__':
    unittest.main()
