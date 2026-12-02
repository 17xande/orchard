"""The RAM tools list: where each static tool goes in a RAM payload, published beside the tools."""
import contextlib
import importlib.util
import io
import re
import sys
import tempfile
from pathlib import Path
import unittest
import unittest.mock

ROOT = Path(__file__).resolve().parents[1]
RECIPE = ROOT / 'boot/initramfs/recovery'
spec = importlib.util.spec_from_file_location('check_recovery_tools', RECIPE / 'check-tools.py')
checker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(checker)


def built_by_recipe():
    """The tool names build-tools-in-container puts into bin/."""
    script = (RECIPE / 'build-tools-in-container').read_text()
    names = set(re.findall(r'\$build/bin/([\w.-]+)"', script))
    for line in script.splitlines():
        if re.match(r'\s*cp ', line) and line.rstrip().endswith('"$build/bin/"'):
            names.update(Path(word).name for word in line.split()[1:-1])
    return names - {'ram-tools.toml'}


class RamTools(unittest.TestCase):
    def test_the_list_names_only_tools_the_recipe_builds(self):
        built = built_by_recipe()
        self.assertTrue({'busybox', 'dropbear', 'sfdisk', 'orchard-warm-restart'} <= built, built)
        listed = checker.ram_tools((RECIPE / 'ram-tools.toml').read_text(), built)
        self.assertEqual(listed['dropbear'], ('usr/sbin/dropbear', 0o755))
        self.assertEqual(listed['dropbearkey'], ('usr/bin/dropbearkey', 0o755))
        self.assertEqual(listed['orchard-warm-restart'], ('usr/sbin/orchard-warm-restart', 0o755))
        # BusyBox has a place of its own; the installer's tools stay out of RAM payloads.
        self.assertFalse({'busybox', 'orchard-write', 'orchard-install-usb'} & set(listed))

    def test_the_build_checks_and_publishes_the_list(self):
        script = (RECIPE / 'build-tools-in-container').read_text()
        self.assertIn('--ram-tools "$recipe/ram-tools.toml"', script)
        self.assertIn('cp "$recipe/ram-tools.toml" "$build/bin/ram-tools.toml"', script)
        contract = (ROOT / 'producers/contract.toml').read_text()
        self.assertIn('"boot/initramfs/recovery/ram-tools.toml"', contract)

    def test_bad_lists_are_refused(self):
        built = {'a', 'b'}
        for text, message in (
                ('schema = 2\n[tools.a]\npath = "usr/sbin/a"\nmode = 0o755\n', 'schema'),
                ('schema = 1\n', 'no \\[tools'),
                ('schema = 1\n[tools.c]\npath = "usr/sbin/c"\nmode = 0o755\n', 'not built'),
                ('schema = 1\n[tools.a]\npath = "usr/sbin/a"\n', 'path and mode'),
                ('schema = 1\n[tools.a]\npath = "../a"\nmode = 0o755\n', 'plain relative'),
                ('schema = 1\n[tools.a]\npath = "/usr/a"\nmode = 0o755\n', 'plain relative'),
                ('schema = 1\n[tools.a]\npath = "a"\nmode = 0o755\n', 'plain relative'),
                ('schema = 1\n[tools.a]\npath = "usr/a"\nmode = 0o644\n', 'executable mode'),
                ('schema = 1\n[tools.a]\npath = "usr/a"\nmode = 0o4755\n', 'executable mode'),
                ('schema = 1\n[tools.a]\npath = "usr/a"\nmode = 0o755\n'
                 '[tools.b]\npath = "usr/a"\nmode = 0o755\n', 'named twice')):
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, message):
                checker.ram_tools(text, built)

    def test_the_command_refuses_a_list_naming_a_tool_not_given(self):
        # The ELF check is the other tests'; here only the list is checked.
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            listing = directory / 'ram-tools.toml'
            listing.write_text('schema = 1\n[tools.missing]\npath = "usr/sbin/missing"\nmode = 0o755\n')
            tool = directory / 'busybox'
            tool.write_bytes(b'')
            with unittest.mock.patch.object(checker, 'check'), \
                    unittest.mock.patch.object(sys, 'argv', ['check-tools.py', '--arch', 'arm64',
                                                             '--ram-tools', str(listing), str(tool)]), \
                    contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exited:
                checker.main()
            self.assertEqual(exited.exception.code, 1)


CATALOG = RECIPE / 'ram-tools.toml'
USB_SESSION = ROOT / 'boot/session/usb-session'
SKIPPED_DIRS = {'.git', 'out', '.orchard-out', 'node_modules', 'target'}
SHELL_FENCES = {'', 'sh', 'shell', 'bash', 'zsh'}
PROMPT_FENCES = {'console', 'text'}


def catalog_tools():
    import tomllib
    return set(tomllib.loads(CATALOG.read_text())['tools'])


def examples():
    return sorted(path.parent for path in (ROOT / 'examples').glob('*/init'))


def strip_comment(line):
    """A shell line without its comment (a # at its start or after a blank)."""
    return re.sub(r'(^|\s)#.*', '', line)


def commands_in_markdown(text):
    """(line number, command line) a reader runs: shell code blocks, prompt lines
    of console blocks, and inline code after a `$ ` or `# ` prompt. Prose, and
    tool names in inline code without a prompt, are not commands."""
    commands, fence = [], None
    for number, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        if fence is None:
            opened = re.match(r'(`{3,}|~{3,})\s*([\w+-]*)', stripped)
            if opened:
                fence = (opened.group(1), opened.group(2).lower())
                continue
            commands += [(number, code) for code in re.findall(r'`[$#] ([^`]+)`', line)]
        elif stripped.startswith(fence[0]):
            fence = None
        elif fence[1] in SHELL_FENCES:
            commands.append((number, strip_comment(re.sub(r'^\s*\$ ', '', line))))
        elif fence[1] in PROMPT_FENCES and re.match(r'\s*[$#] ', line):
            commands.append((number, re.sub(r'^\s*[$#] ', '', line)))
    return commands


def commands_in_script(text):
    return [(number, strip_comment(line)) for number, line in enumerate(text.splitlines(), 1)]


def tools_in(commands, tools):
    """{tool: first line number} for each tool named as a word: not part of a
    path, a file name (wpa_supplicant.conf) or another word."""
    found = {}
    for number, line in commands:
        for tool in tools:
            if tool not in found and re.search(r'(?<![\w./-])' + re.escape(tool) + r'(?![\w./-])', line):
                found[tool] = number
    return found


def heading_sections(text):
    """(anchor, lines) for each part of a Markdown file, split at its headings."""
    sections, anchor, lines, fence = [], '', [], False
    for line in text.split('\n'):
        if line.strip().startswith(('```', '~~~')):
            fence = not fence
        heading = None if fence else re.match(r'#{1,6} (.+)', line)
        if heading:
            sections.append((anchor, lines))
            title = re.sub(r'[^\w\- ]', '', heading.group(1).strip().lower())
            anchor, lines = title.replace(' ', '-'), []
        lines.append(line)
    sections.append((anchor, lines))
    return sections


def section_text(text, keep):
    """The file's text with only the sections keep(anchor, text) accepts; the
    others are blanked, so line numbers stay those of the file."""
    out = []
    for anchor, lines in heading_sections(text):
        out.extend(lines if keep(anchor, '\n'.join(lines)) else [''] * len(lines))
    return '\n'.join(out)


def markdown_files():
    for path in sorted(ROOT.rglob('*.md')):
        relative = path.relative_to(ROOT)
        if SKIPPED_DIRS & set(relative.parts) or relative.parts[0] == 'examples' \
                or relative.name == 'CHANGELOG.md':
            continue
        yield path


def documents_of(example, names):
    """(path, text) of the Markdown an example's users follow: its README, the
    pages that README links to (only the linked section for a #anchor), and
    every page that names the example. A page that names several examples
    counts only in its sections that name this one."""
    readme = example / 'README.md'
    documents = {}
    if readme.is_file():
        text = readme.read_text()
        documents[readme] = text
        for target, anchor in re.findall(r'\]\(([^)#\s]+\.md)(?:#([^)\s]+))?\)', text):
            linked = (example / target).resolve()
            if linked.is_file() and ROOT in linked.parents:
                page = linked.read_text()
                documents[linked] = section_text(page, lambda a, _: a == anchor) if anchor else page
    word = lambda name: re.compile(r'(?<![\w-])' + re.escape(name) + r'(?![\w-])')
    this = word(example.name)
    others = [word(name) for name in names if name != example.name]
    for path in markdown_files():
        if path in documents:
            continue
        text = path.read_text()
        if not this.search(text):
            continue
        if any(other.search(text) for other in others):
            text = section_text(text, lambda _, part: bool(this.search(part)))
        documents[path] = text
    return documents


def needed_tools(example, tools, names):
    """{tool: where} for the catalog tools the example's steps and docs run."""
    import tomllib
    payload = tomllib.loads((example / 'orchard.toml').read_text()).get('payload', {})
    scripts = [example / 'init'] + sorted(
        path for path in (example / 'rootfs').rglob('*')
        if path.is_file() and path.read_bytes()[:2] == b'#!' and b'sh' in path.read_bytes().split(b'\n', 1)[0])
    if payload.get('transport', True):
        scripts.append(USB_SESSION)  # the USB session helper, on by default
    needed = {}
    for script in scripts:
        for tool, line in tools_in(commands_in_script(script.read_text()), tools).items():
            needed.setdefault(tool, f'{script.relative_to(ROOT)}:{line}')
    for path, text in documents_of(example, names).items():
        for tool, line in tools_in(commands_in_markdown(text), tools).items():
            needed.setdefault(tool, f'{path.relative_to(ROOT)}:{line}')
    return needed


class ExampleTools(unittest.TestCase):
    """Every RAM example carries the static tools its steps and docs use.

    Since orchard#392 each example names the static tools it carries
    (`[payload] tools = [...]`) instead of carrying all of them, and the first
    lists dropped `sfdisk` from hardware-check although docs/remove-ios.md sends
    users there to run it. These tests derive what each example needs from its
    files (the catalog tools its init, rootfs scripts and USB session run, and
    the commands its README, the pages that README links to and the pages that
    name the example tell users to run) so that removing a used tool fails
    here, for every example, present or future, without editing this file.
    """

    def test_every_example_names_tools_the_list_has(self):
        catalog = catalog_tools()
        self.assertTrue(examples())
        for example in examples():
            with self.subTest(example=example.name):
                project = example / 'orchard.toml'
                self.assertTrue(project.is_file(), f'{example.name} has no orchard.toml')
                import tomllib
                tools = tomllib.loads(project.read_text()).get('payload', {}).get('tools')
                self.assertIsInstance(tools, list, f'{example.name}: [payload] tools = [...] names its tools')
                self.assertEqual(len(tools), len(set(tools)), tools)
                self.assertFalse(set(tools) - catalog, f'not in ram-tools.toml: {set(tools) - catalog}')

    def test_every_example_carries_the_tools_it_uses(self):
        import tomllib
        catalog, names = catalog_tools(), [example.name for example in examples()]
        for example in examples():
            with self.subTest(example=example.name):
                payload = tomllib.loads((example / 'orchard.toml').read_text()).get('payload', {})
                needed = needed_tools(example, catalog, names)
                missing = {tool: where for tool, where in needed.items() if tool not in payload.get('tools', [])}
                self.assertFalse(missing, f'{example.name} uses these tools but its orchard.toml '
                                          f'[payload] tools lacks them (tool: where it is used): {missing}')

    def test_the_known_uses_are_found(self):
        catalog, names = catalog_tools(), [example.name for example in examples()]
        hardware_check = needed_tools(ROOT / 'examples/hardware-check', catalog, names)
        # The case that started this: only docs/remove-ios.md runs sfdisk there.
        self.assertEqual(hardware_check['sfdisk'].split(':')[0], 'docs/remove-ios.md')
        self.assertEqual(hardware_check['orchard-warm-restart'].split(':')[0], 'docs/bring-up/fast-restart.md')
        self.assertTrue({'dropbear', 'dropbearkey', 'iw', 'wpa_supplicant'} <= set(hardware_check))

    def test_only_commands_count(self):
        tools = {'sfdisk', 'iw', 'wpa_supplicant'}
        text = ('Prose naming sfdisk, `sfdisk` without a prompt, `/usr/sbin/iw`.\n'
                '```toml\ntools = ["sfdisk"]\n```\n'
                '```sh\n# sfdisk in a comment\ncat /etc/wpa_supplicant.conf\n```\n'
                '```console\n$ iw dev\niw output\n```\n')
        self.assertEqual(tools_in(commands_in_markdown(text), tools), {'iw': 10})
        self.assertEqual(tools_in(commands_in_markdown('Run `# sfdisk -l /dev/nvme0n1`.\n'), tools), {'sfdisk': 1})
        self.assertEqual(tools_in(commands_in_markdown('```\nblockdev --setrw x && sfdisk --delete x\n```\n'),
                                  tools), {'sfdisk': 2})


if __name__ == '__main__':
    unittest.main()
