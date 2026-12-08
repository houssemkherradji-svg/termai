// List functions in the current program.
// Used by termai's `ghidra_analyze` tool via analyzeHeadless -postScript.

import ghidra.app.script.GhidraScript;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.FunctionIterator;

public class ListFunctions extends GhidraScript {
    @Override
    public void run() throws Exception {
        FunctionIterator functions = currentProgram.getFunctionManager().getFunctions(true);
        int count = 0;
        while (functions.hasNext() && count < 5000) {
            Function function = functions.next();
            println("FUNC " + function.getName() + " @ " + function.getEntryPoint());
            count++;
        }
        println("TOTAL_FUNCTIONS " + count);
    }
}
