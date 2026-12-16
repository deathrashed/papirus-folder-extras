"""Launch the desktop app or run its generator without opening a window."""
import argparse
import sys

from . import __version__
from .install_app import APP_NAME


def main():
    if sys.argv[1:2] == ["--generate"]:
        from . import generate
        return generate.main(sys.argv[2:])

    parser = argparse.ArgumentParser(prog="papirus-folder-extras", description=__doc__, allow_abbrev=False,
                                     epilog="Use --generate --help for generator options.")
    parser.add_argument("--version", action="version", version=f"{APP_NAME} {__version__}")
    parser.add_argument("--install-desktop", action="store_true", help="Register in the application menu")
    options, _ = parser.parse_known_args()
    if options.install_desktop:
        from . import install_app
        return install_app.main()

    from . import gui
    return gui.main()


if __name__ == "__main__":
    sys.exit(main())
