"""PyInstaller entry script for GroupMailer.exe.

PyInstaller needs a plain script, not a package's __main__ module (which uses
package-relative imports), so this just calls groupmailer.__main__:main.
"""

import sys

from groupmailer.__main__ import main

if __name__ == "__main__":
    sys.exit(main())
