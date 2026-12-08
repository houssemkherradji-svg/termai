# Reverse engineering workflow

Analyze only binaries you are allowed to inspect. Assume samples are malicious:
static analysis first, dynamic analysis only in an isolated VM with snapshots,
no network, and shared folders disabled.

## 1. Triage
- Hash and type: `file_info` tool, `sha256sum`, `file`
- Size, architecture, endianness, linked libraries.
- Detect packers/obfuscation: high entropy, few imports, `upx -l`.
- `strings_extract` for URLs, paths, registry keys, credentials, error messages.

## 2. ELF specifics
- Headers/segments/sections: `readelf -h -l -S`
- Dynamic deps: `readelf -d`, `ldd` (careful: never run untrusted with ldd)
- Symbols: `nm -C`, `readelf -s` (if not stripped)
- Imports: `objdump -T` (dynamic) / `objdump -t` (static)
- Hardening: PIE, NX, canary, RELRO (`checksec --file=`, if installed)

## 3. PE specifics
- Headers/sections/imports: `objdump -x`, `pefile` (Python)
- Signatures and resources: `osslsigncode`, `wrestool`
- Common packers: UPX, Themida; detect before unpacking.

## 4. Disassembly / decompilation
- Quick: `objdump -d -M intel binary` or the `disassemble` tool.
- Symbols/functions: focus on `main`, entry point, imports called.
- Ghidra: use `ghidra_analyze` for function listing, then open the GUI
  (`ghidra`) for decompilation and cross-references.
- Rename functions, add comments, follow data/strings xrefs.

## 5. Dynamic analysis (isolated only)
- `strace -f -s 200 ./sample` for syscalls.
- `ltrace` for library calls.
- `gdb` / `radare2` / `x64dbg` (Windows) for debugging.
- Monitor file, network and registry changes. Capture IOCs.

## 6. Reporting
Purpose, capabilities, network/file behaviour, persistence, IOCs (hashes,
domains, IPs, mutexes, paths), and confidence per conclusion.
