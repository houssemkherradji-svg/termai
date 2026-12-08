# Ghidra notes

## Launch
- GUI: `ghidra` (if installed on PATH) or `$GHIDRA_HOME/ghidraRun`.
- Headless: `$GHIDRA_HOME/support/analyzeHeadless`.
- Requires a supported JDK (Ghidra 12.x needs JDK 25).

## Headless examples
Import and run a post-script:
```bash
analyzeHeadless /tmp/proj MyProject \
  -import ./binary \
  -scriptPath ./scripts \
  -postScript ListFunctions.java \
  -deleteProject
```

Ghidra 12.x runs Python scripts through **PyGhidra** (embedded CPython), which
may not be available in a plain install. **Java scripts** (`.java`) compile and
run out of the box with the JDK Ghidra already uses, so they are the most
portable choice for headless automation.

Process an existing program (no import):
```bash
analyzeHeadless /tmp/proj MyProject -process binary -noanalysis
```

Decompile functions from a Java script (works without PyGhidra):
```java
import ghidra.app.decompiler.*;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.listing.*;

public class DecompileAll extends GhidraScript {
    public void run() throws Exception {
        DecompInterface iface = new DecompInterface();
        iface.openProgram(currentProgram);
        for (Function f : currentProgram.getFunctionManager().getFunctions(true)) {
            DecompileResults r = iface.decompileFunction(f, 60, monitor);
            if (r.decompileCompleted()) {
                println("// " + f.getName());
                println(r.getDecompiledFunction().getC());
            }
        }
    }
}
```

## Useful GUI workflow
1. Auto-analyze on import.
2. Search > Program Text for strings, then follow references.
3. Rename functions/variables as understanding grows.
4. Use the Decompiler with "Edit Function Signature" to fix types.
5. Data Type Manager to define structs.
6. Cross-references (XREF) to find callers/callees.
7. Script Manager for batch tasks (Python/Java).

## Tips
- `L` to rename, `;` to comment, `Ctrl+Shift+F` search.
- Check the Symbol Tree for imports/exports and entry points.
- For stripped binaries, start from `entry`, `main` (via libc startup) and
  imported functions (e.g., `recv`, `CreateFileW`).
- Save the project; analyze large binaries with more memory if needed.
