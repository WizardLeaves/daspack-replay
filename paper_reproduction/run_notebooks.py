"""Execute every notebook from a fresh kernel; stop immediately on any error."""
from pathlib import Path
import argparse
import os
import time
import nbformat
from nbclient import NotebookClient

HERE=Path(__file__).resolve().parent

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('patterns',nargs='*',default=['*.ipynb'])
    parser.add_argument('--timeout',type=int,default=3600)
    args=parser.parse_args()
    os.environ.setdefault('MPLCONFIGDIR',str(HERE/'.cache'/'matplotlib'))
    os.environ.setdefault('XDG_CACHE_HOME',str(HERE/'.cache'))
    os.environ.setdefault('IPYTHONDIR',str(HERE/'.cache'/'ipython'))
    # Keep the local kernel registration discoverable even without shell activation.
    import sys
    local_data=str(Path(sys.prefix)/'share'/'jupyter')
    os.environ['JUPYTER_PATH']=local_data+os.pathsep+os.environ.get('JUPYTER_PATH','')
    paths=sorted({p for pattern in args.patterns for p in HERE.glob(pattern)})
    if not paths:raise SystemExit('No notebooks matched')
    for path in paths:
        start=time.monotonic()
        print(f'Executing {path.name}',flush=True)
        nb=nbformat.read(path,as_version=4)
        client=NotebookClient(nb,timeout=args.timeout,kernel_name='daspack-repro',
                              resources={'metadata':{'path':str(HERE)}},allow_errors=False)
        try:
            client.execute()
        except BaseException:
            nbformat.write(nb,path)
            print(f'FAILED: {path.name}',flush=True)
            raise
        nbformat.validate(nb)
        nbformat.write(nb,path)
        print(f'OK {path.name} ({time.monotonic()-start:.1f}s)',flush=True)

if __name__=='__main__':main()
