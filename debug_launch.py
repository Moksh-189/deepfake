
import sys
import os
import traceback

log_file = os.path.join(os.getcwd(), "launch_debug.txt")

try:
    with open(log_file, "w") as f:
        f.write(f"Starting Debug Launch\n")
        f.write(f"Python: {sys.version}\n")
        f.write(f"CWD: {os.getcwd()}\n")
        
        # Append path
        sys.path.append(os.path.join(os.getcwd(), 'backend'))
        f.write("Path updated\n")
        
        try:
            import uvicorn
            f.write("Uvicorn imported\n")
            from backend.main import app
            f.write("App imported\n")
        except ImportError as e:
            f.write(f"Import Error: {e}\n")
            traceback.print_exc(file=f)
            sys.exit(1)
        except Exception as e:
            f.write(f"General Import Error: {e}\n")
            traceback.print_exc(file=f)
            sys.exit(1)

        f.write("Starting Uvicorn run...\n")
        f.flush()
        
        # Run Uvicorn
        uvicorn.run(app, host="0.0.0.0", port=8000)
        
except Exception as e:
    with open("launch_panic.txt", "w") as pf:
        pf.write(f"Panic: {e}")
